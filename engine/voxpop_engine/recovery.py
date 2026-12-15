"""Start-up recovery (SPEC §13.5.2 steps 1-7, §4.5 step 12, §12.11).

``recover(db, lib)`` runs after the database opens and before the scheduler or any host starts:

1. resolve every ``file_intents`` row (adopt the files and apply the rows, or call them lost);
2. requeue interrupted items (local ones keep their ``dispatch_n``; paid ones are held);
3. finish purges left in ``purging``;
4. sweep ``*.<8 hex>.part`` files and the empty placeholders they claimed (no age limit);
5. empty ``tmp/``;
6. recompute the state of every segment steps 1 and 2 touched;
7. say whether the queue must start paused (``restart_recovery``) and build the notice.

Nothing here touches a GPU, a host or a paid API.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import shutil
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Final, Iterator, Mapping

from . import audio, library, nq, states, takes
from .db import Database
from .ids import now_iso

log = logging.getLogger(__name__)

PAUSE_REASON: Final = "restart_recovery"
NOTICE_CODE: Final = "restart_recovery"
INTERRUPTED_MESSAGE: Final = "Interrupted by an engine restart"
_PART_NAME: Final = re.compile(r"^(?P<final>.+)\.[0-9a-f]{8}\.part$")


@dataclass
class RecoveryReport:
    adopted: list[str] = field(default_factory=list)        # take ids (and nq_words check ids)
    adopted_takes: list[str] = field(default_factory=list)
    lost_intents: list[str] = field(default_factory=list)   # "<kind>:<record_id>"
    deferred_intents: list[str] = field(default_factory=list)  # kinds nothing here applies yet
    requeued: list[str] = field(default_factory=list)       # item ids back to queued (interrupted)
    reset_waiting: list[str] = field(default_factory=list)  # waiting -> queued (not interruptions)
    cancelled: list[str] = field(default_factory=list)      # cancel was asked for before the stop
    held: list[str] = field(default_factory=list)           # paid -> check_before_resend
    purges_finished: list[str] = field(default_factory=list)
    purges_pending: list[str] = field(default_factory=list)
    parts_swept: list[str] = field(default_factory=list)
    tmp_swept: int = 0
    segments: list[str] = field(default_factory=list)

    @property
    def changed(self) -> bool:
        """Steps 1-3 changed something that the owner should hear about (§13.5.2 step 7)."""
        return bool(self.adopted or self.lost_intents or self.requeued or self.held
                    or self.cancelled or self.purges_finished)

    @property
    def paused(self) -> bool:
        return self.changed

    @property
    def pause_reason(self) -> str | None:
        return PAUSE_REASON if self.changed else None

    def notice(self) -> dict[str, Any] | None:
        if not self.changed:
            return None
        bits = []
        if self.adopted_takes:
            bits.append(f"{len(self.adopted_takes)} take(s) finished just before the stop and were kept")
        if self.requeued:
            bits.append(f"{len(self.requeued)} interrupted item(s) were queued again")
        if self.held:
            bits.append(f"{len(self.held)} paid item(s) are held to be checked before re-sending")
        if self.lost_intents:
            bits.append(f"{len(self.lost_intents)} unfinished write(s) were discarded")
        msg = "VoxPop was stopped while working: " + "; ".join(bits or ["state was repaired"]) + \
              ". The queue is paused until you resume it."
        return {"level": "warn", "code": NOTICE_CODE, "message": msg,
                "adopted": list(self.adopted_takes), "requeued": list(self.requeued),
                "held": list(self.held)}


# -- file helpers -------------------------------------------------------------------------

def _sha_size(path: Path) -> tuple[str, int]:
    h, n = hashlib.sha256(), 0
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
            n += len(chunk)
    return h.hexdigest(), n


def _matches(path: Path, sha: str, size: int) -> bool:
    try:
        if not path.is_file() or path.stat().st_size != size:
            return False
        return _sha_size(path)[0] == sha
    except OSError:
        return False


def _unlink(path: Path) -> None:
    try:
        path.unlink()
    except FileNotFoundError:
        pass
    except OSError as exc:
        log.warning("recovery: could not delete %s: %s", path, exc)


def _loads(text: str | None, default: Any) -> Any:
    try:
        return json.loads(text or "")
    except ValueError:
        return default


# -- step 1: intents ----------------------------------------------------------------------

def _resolve_files(lib: library.Library, files: list[Mapping[str, Any]]) -> tuple[bool, list[Path]]:
    """True when every file is in its final place (a matching ``.part`` is renamed there).
    Also returns every path (final and part) the intent names."""
    ready, paths = True, []
    for f in files:
        try:
            final = lib.resolve(f["path"])
            part = lib.resolve(f["part"]) if f.get("part") else None
            sha, size = f["sha256"], int(f["bytes"])
        except (KeyError, ValueError, TypeError):
            ready = False
            continue
        paths.append(final)
        if part is not None:
            paths.append(part)
        if _matches(final, sha, size):
            continue
        if part is not None and _matches(part, sha, size):
            try:
                final.parent.mkdir(parents=True, exist_ok=True)
                os.replace(part, final)
                library._fsync_dir(final.parent)
                continue
            except OSError as exc:
                log.warning("recovery: could not rename %s: %s", part, exc)
        ready = False
    return ready, paths


@contextmanager
def _adopted_column() -> Iterator[None]:
    """``adopted`` is immutable after the insert (trigger), but ``states.TAKE_COLUMNS`` doesn't list
    it, so ``complete_generate`` refuses it. Recovery runs alone, before any worker thread, so it
    adds the name for the one call. (Follow-up: add ``adopted`` to ``states.TAKE_COLUMNS``.)"""
    original = states.TAKE_COLUMNS
    if "adopted" not in original:
        states.TAKE_COLUMNS = (*original, "adopted")
    try:
        yield
    finally:
        states.TAKE_COLUMNS = original


def _apply_take(db: Database, lib: library.Library, intent: Mapping[str, Any],
                apply: Mapping[str, Any], files: list[Mapping[str, Any]], report: RecoveryReport) -> bool:
    take = dict(apply["take"])
    path = lib.resolve(take["path"])
    data, _rate = audio.read_audio(path)
    take["peaks"] = takes.peaks_blob(data)
    item_id = apply.get("item") or intent["work_item_id"]
    n = apply.get("dispatch_n", intent["dispatch_n"])
    take["adopted"] = "crash"
    with _adopted_column(), db.write() as cx:
        c = states.complete_generate(db, item_id, n, take, apply["recipe"], {"adopted": "crash"},
                                     check_lane="cpu")
        if not c.applied:
            return False
        seg = cx.execute("SELECT segment_id FROM work_items WHERE id = ?", (item_id,)).fetchone()
    report.adopted_takes.append(c.take_id)
    if seg:
        report.segments.append(seg["segment_id"])
    return True


def _apply_nq_words(db: Database, intent: Mapping[str, Any], apply: Mapping[str, Any],
                    report: RecoveryReport) -> bool:
    row = dict(apply["nq_check"])
    with db.write() as cx:
        outcome = nq.apply_check_cx(cx, row, dispatch_n=intent["dispatch_n"])
        seg = cx.execute("SELECT segment_id FROM takes WHERE id = ?", (row["take_id"],)).fetchone()
    if outcome != "stored":
        return False
    if seg:
        report.segments.append(seg["segment_id"])
    return True


def _drop_intent(db: Database, intent: Mapping[str, Any]) -> None:
    with db.write() as cx:
        cx.execute("DELETE FROM file_intents WHERE id = ?", (intent["id"],))


def resolve_intents(db: Database, lib: library.Library, report: RecoveryReport) -> None:
    for intent in db.read("SELECT * FROM file_intents ORDER BY id"):
        tag = f"{intent['kind']}:{intent['record_id']}"
        files = _loads(intent["files_json"], [])
        apply = _loads(intent["apply_json"], {})
        ready, paths = _resolve_files(lib, files if isinstance(files, list) else [])
        adopted = False
        if ready and intent["kind"] in ("take", "nq_words"):
            try:
                if intent["kind"] == "take":
                    adopted = _apply_take(db, lib, intent, apply, files, report)
                else:
                    adopted = _apply_nq_words(db, intent, apply, report)
            except Exception:
                log.exception("recovery: could not apply %s; treating it as lost", tag)
                adopted = False
            if adopted:
                report.adopted.append(intent["record_id"])
                with db.write() as cx:           # the apply deletes its own intent; make sure
                    cx.execute("DELETE FROM file_intents WHERE id = ?", (intent["id"],))
                continue
        elif ready:
            # Kinds that later units own (render, export, mirror ...): files are in place, the
            # rows are theirs to apply. Leave the intent.
            report.deferred_intents.append(tag)
            continue
        for p in paths:
            _unlink(p)
        _drop_intent(db, intent)
        report.lost_intents.append(tag)


# -- step 2: interrupted items --------------------------------------------------------------

def requeue_interrupted(db: Database, report: RecoveryReport) -> None:
    when = now_iso()
    with db.write() as cx:
        rows = cx.execute("SELECT id, paid, segment_id, cancel_requested_at FROM work_items"
                          " WHERE status = 'dispatched' ORDER BY seq").fetchall()
        for r in rows:
            if r["cancel_requested_at"]:
                cx.execute("UPDATE work_items SET status = 'cancelled', finished_at = ?, updated_at = ?,"
                           " error_message = ? WHERE id = ?", (when, when, INTERRUPTED_MESSAGE, r["id"]))
                report.cancelled.append(r["id"])
            elif r["paid"]:
                cx.execute("UPDATE work_items SET status = 'check_before_resend', updated_at = ?,"
                           " error_message = ? WHERE id = ?", (when, INTERRUPTED_MESSAGE, r["id"]))
                report.held.append(r["id"])
            else:
                cx.execute("UPDATE work_items SET status = 'queued', updated_at = ?, error_message = ?,"
                           " started_at = NULL, wait_reason = NULL WHERE id = ?",
                           (when, INTERRUPTED_MESSAGE, r["id"]))
                report.requeued.append(r["id"])
            if r["segment_id"]:
                report.segments.append(r["segment_id"])
        for r in cx.execute("SELECT id, segment_id FROM work_items WHERE status = 'waiting'").fetchall():
            cx.execute("UPDATE work_items SET status = 'queued', wait_reason = NULL, updated_at = ?"
                       " WHERE id = ?", (when, r["id"]))
            report.reset_waiting.append(r["id"])
            if r["segment_id"]:
                report.segments.append(r["segment_id"])


# -- step 3: purges ---------------------------------------------------------------------------

def finish_purges(db: Database, lib: library.Library, report: RecoveryReport) -> None:
    for t in db.read("SELECT id, path, mirror_path FROM takes WHERE file_state = 'purging'"):
        failed = False
        for stored in (t["path"], t["mirror_path"]):
            if not stored:
                continue
            try:
                p = lib.resolve(stored)
                for q in (p, p.with_name(p.name + ".json")):   # the mirror's sidecar
                    q.unlink(missing_ok=True)
            except (OSError, ValueError) as exc:
                log.warning("recovery: purge of take %s: %s", t["id"], exc)
                failed = True
        if failed:
            report.purges_pending.append(t["id"])
            continue
        when = now_iso()
        with db.write() as cx:
            cx.execute("UPDATE takes SET file_state = 'purged', file_state_at = ?, mirror_state = 'none',"
                       " mirror_path = NULL WHERE id = ? AND file_state = 'purging'", (when, t["id"]))
        report.purges_finished.append(t["id"])


# -- steps 4 and 5: sweeps ----------------------------------------------------------------------

def sweep_parts(lib: library.Library, report: RecoveryReport) -> None:
    roots = [lib.root_dir(library.ROOT_WORK)]
    base = lib.root_dir(library.ROOT_LIBRARY)
    roots += [base / name for name in library.LIBRARY_FOLDERS]
    for root in roots:
        if not root.is_dir():
            continue
        for part in sorted(root.rglob("*.part")):
            m = _PART_NAME.match(part.name)
            if m is None or not part.is_file():
                continue
            _unlink(part)
            report.parts_swept.append(str(part))
            placeholder = part.with_name(m["final"])
            try:
                if placeholder.is_file() and placeholder.stat().st_size == 0:
                    placeholder.unlink()
                    report.parts_swept.append(str(placeholder))
            except OSError:
                pass
    if report.parts_swept:
        log.info("recovery: removed %d leftover .part file(s)/placeholder(s)", len(report.parts_swept))


def sweep_tmp(tmp_dir: Path, report: RecoveryReport) -> None:
    if not tmp_dir.is_dir():
        return
    for child in tmp_dir.iterdir():
        try:
            if child.is_dir() and not child.is_symlink():
                shutil.rmtree(child)
            else:
                child.unlink()
            report.tmp_swept += 1
        except OSError as exc:
            log.warning("recovery: could not remove %s: %s", child, exc)


# -- the whole of it -----------------------------------------------------------------------------

def recover(db: Database, lib: library.Library, *,
            publish: Callable[[dict[str, Any]], None] | None = None) -> RecoveryReport:
    """Run §13.5.2 steps 1-7. ``publish`` gets the notice (§7) when something changed."""
    report = RecoveryReport()
    resolve_intents(db, lib, report)                   # 1
    requeue_interrupted(db, report)                    # 2
    finish_purges(db, lib, report)                     # 3
    sweep_parts(lib, report)                           # 4
    sweep_tmp(lib.paths.tmp_dir, report)               # 5
    for sid in dict.fromkeys(report.segments):         # 6
        try:
            states.recompute_segment_state(db, sid)
        except Exception:
            log.exception("recovery: could not recompute segment %s", sid)
    report.segments = list(dict.fromkeys(report.segments))
    notice = report.notice()                           # 7
    if notice is not None:
        log.warning("recovery: %s", notice["message"])
        if publish is not None:
            try:
                publish(notice)
            except Exception:
                log.exception("recovery: publishing the notice failed")
    return report
