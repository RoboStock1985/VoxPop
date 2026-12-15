"""The take writer (SPEC §13.5.1 steps 1-8, §13.3, §13.4.2-§13.4.5, §12.5.2, §12.7 item 3, §9.6.6).

It runs in a thread when a host returns a ``tts.generate`` result, after the GPU lane has moved on.
``TakeWriter.write`` checks the item's dispatch, reads and encodes the host's float32 WAV into a
24-bit FLAC ``.part`` at the native rate, hashes it, registers a ``file_intents`` row, renames the
file into place, and then commits the recipe, the take, the NQ check item, the mirror item and the
item's ``done`` in one transaction (``states.complete_generate``). The row is committed only after
the file is complete and renamed (file first, row second, §13.4.2). Nothing is stored for a bad or
mismatched result: the item fails with ``bad_audio`` or ``provenance_mismatch`` (raised as
``scheduler.WorkError``, which the scheduler turns into ``failed``).

Provenance is recorded as run (§13.3.2): the recipe is built from the work item, the host's
``ready`` and the result, never the request alone.
"""
from __future__ import annotations

import asyncio
import hashlib
import logging
import os
import secrets
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Final, Mapping

import numpy as np

from . import audio, faults, library, states
from .db import Database
from .ids import canonical_json, new_id, now_iso
from .scheduler import WorkError

log = logging.getLogger("voxpop.takes")

PEAK_BINS: Final = 600
ENCODE_GAIN_VERSION: Final = 1
#: §12.5.2: the result must agree with what was expected on these.
MISMATCH_FIELDS: Final = ("model_key", "model_rev", "device", "precision", "sample_rate")
_DEVICES: Final = ("cuda", "cpu", "cloud")


@dataclass(frozen=True)
class TakeOutcome:
    """``stored`` (a current take, NQ check queued), ``stale`` (older text revision: kept, never
    circled) or ``late`` (the dispatch no longer matches: the files are deleted, nothing stored)."""
    outcome: str
    take_id: str | None = None
    path: str | None = None
    check_item_id: str | None = None
    mirror_item_id: str | None = None

    @property
    def stored(self) -> bool:
        return self.outcome in ("stored", "stale")

    def result_json(self) -> dict[str, Any]:
        return {"take_id": self.take_id, "outcome": self.outcome}


def peaks_blob(data: np.ndarray, bins: int = PEAK_BINS) -> bytes:
    """§13.4.5: N = min(600, frames) equal bins; per bin the lowest then the highest sample as
    signed bytes ``round(x * 127)`` clamped to +-127; 2N bytes."""
    frames = int(data.shape[0])
    if frames == 0:
        return b""
    mono_lo = data.min(axis=1) if data.ndim == 2 else data
    mono_hi = data.max(axis=1) if data.ndim == 2 else data
    n = min(bins, frames)
    edges = (np.arange(n, dtype=np.int64) * frames) // n          # strictly increasing since n <= frames
    lo = np.minimum.reduceat(mono_lo, edges)
    hi = np.maximum.reduceat(mono_hi, edges)

    def q(x: np.ndarray) -> np.ndarray:
        return np.clip(np.rint(x.astype(np.float64) * 127.0), -127, 127).astype(np.int8)

    out = np.empty(2 * n, dtype=np.int8)
    out[0::2], out[1::2] = q(lo), q(hi)
    return out.tobytes()


def _sha256_file(path: Path) -> tuple[str, int]:
    h, n = hashlib.sha256(), 0
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
            n += len(block)
    return h.hexdigest(), n


def _device(value: Any, ready: Mapping[str, Any]) -> str | None:
    """``cuda:0`` -> ``cuda``; the fake's ``fake`` -> the ready's device."""
    if not isinstance(value, str):
        return None
    base = value.split(":")[0]
    if base == "fake":
        base = str(ready.get("device") or "cpu")
    return base


def _int(value: Any) -> int | None:
    return None if value is None else int(round(float(value)))


class TakeWriter:
    """``TakeWriter(db, lib).write(item_id, dispatch_n, event, ready, ...)``.

    * ``tmp_dir``: when given, the host's ``out_wav`` must lie inside it.
    * ``crash``: the ``take.*`` crash points (§9.6.6); defaults to ``VOXPOP_FAKE_CRASH_AT``.
    * ``disk``: a ``disk.DiskMonitor``; at the ``floor`` level every file write waits (§13.10), up
      to ``disk_wait_s``, then the item fails with ``write_failed``.
    * ``publish``: called with a ``take.created`` event dict after the commit (§9.6.6).
    """

    def __init__(self, db: Database, lib: library.Library, *, tmp_dir: Path | None = None,
                 crash: faults.CrashPoints | None = None, disk: Any = None,
                 disk_wait_s: float = 600.0, sleep: Callable[[float], None] = time.sleep,
                 publish: Callable[[dict[str, Any]], None] | None = None) -> None:
        self.db, self.lib = db, lib
        self.tmp_dir = Path(tmp_dir) if tmp_dir is not None else None
        self.crash = crash if crash is not None else faults.CrashPoints.from_env()
        self.disk, self.disk_wait_s, self._sleep = disk, disk_wait_s, sleep
        self.publish = publish

    # -- the pipeline (§13.5.1) ------------------------------------------------------------

    def write(self, item_id: str, dispatch_n: int, event: Mapping[str, Any],
              ready: Mapping[str, Any], *, expected: Mapping[str, Any] | None = None,
              sent_text: str | None = None, voice_ref_sha256: str | None = None,
              provider_voice_id: str | None = None, runtime: Mapping[str, Any] | None = None,
              fault: Any = None) -> TakeOutcome:
        """Store the take for a ``tts.generate`` result, or raise ``WorkError`` (``bad_audio``,
        ``provenance_mismatch``, ``write_failed``) so the item fails.

        ``event`` is the host's ``done`` fields (§8.9.3); ``ready`` its ``ready`` event; ``expected``
        what the engine asked for (any of ``model_key``, ``model_rev``, ``device``, ``precision``,
        ``sample_rate``); ``sent_text`` the text that was sent (``engine_text`` when it differs from the
        spoken text); ``fault`` the injected fault of a fake take."""
        out_wav = self._host_file(event, "out_wav")
        out_json = self._host_file(event, "out_json")

        # 1. the item must be dispatched with this dispatch_n
        item = self._item(item_id)
        if item is None or item["status"] != "dispatched" or item["dispatch_n"] != dispatch_n:
            return self._late(item_id, dispatch_n, [out_wav, out_json])

        project_id, chapter_id = self._ids(item)
        take_id = new_id("t")
        stored = library.Library.work_take(project_id, chapter_id, take_id)
        final = self.lib.resolve(stored)
        part = final.with_name(f"{final.name}.{secrets.token_hex(4)}.part")
        part_stored = self.lib.to_stored(part)

        try:
            # 2 + 4. read and check the host's output, encode to the .part, fsync, hash
            self._wait_for_disk()
            final.parent.mkdir(parents=True, exist_ok=True)
            enc = self._encode(out_wav, part)
            library._fsync_file(part)
            sha, size = _sha256_file(part)
            data, rate = audio.read_audio(part)
            # 3. provenance: as run, never as requested
            recipe = self._recipe(item, event, ready, expected or {}, rate, voice_ref_sha256,
                                  provider_voice_id, runtime)
            if enc["frames"] != event.get("frames", enc["frames"]):
                raise WorkError("bad_audio", f"the result says {event.get('frames')} frames, "
                                f"the file holds {enc['frames']}")
            row = self._take_row(item, event, enc, take_id, stored, sha, size, data, sent_text, fault)
            self.crash.reach("take.part_written")
            # 5. register the intent
            self._intent(take_id, item, dispatch_n, part_stored, stored, sha, size, row, recipe)
            # 6. rename; fsync the folder
            if not library._link_no_clobber(part, final):
                raise OSError(f"{final.name} already exists")
            part.unlink(missing_ok=True)
            library._fsync_dir(final.parent)
        except WorkError:
            self._cleanup(part, final, None)
            raise
        except OSError as exc:
            self._cleanup(part, final, take_id)
            raise WorkError("write_failed", f"{type(exc).__name__}: {exc}"[:300]) from exc
        self.crash.reach("take.file_placed")

        # 7. the completion transaction
        try:
            with self.db.write():
                c = states.complete_generate(self.db, item_id, dispatch_n, row, recipe,
                                             self._result_json(event), check_lane="cpu")
                self.crash.reach("take.in_transaction")
        except Exception as exc:
            self._cleanup(part, final, take_id)
            log.exception("take %s: the completion transaction failed", take_id)
            raise WorkError("internal_error", f"{type(exc).__name__}: {exc}"[:300]) from exc
        self.crash.reach("take.committed")
        if not c.applied:
            self._cleanup(part, final, take_id)
            log.warning("late_result: item %s dispatch %s was not applied (%s)", item_id,
                        dispatch_n, c.outcome)
            self._remove([out_wav, out_json])
            return TakeOutcome("late")
        if self.publish is not None:
            try:
                self.publish({"type": "take.created", "take_id": c.take_id, "segment_id": item["segment_id"],
                              "work_item_id": item_id, "outcome": c.outcome})
            except Exception:
                log.exception("publishing take.created failed")
        # 8. delete the host's output
        self._remove([out_wav, out_json])
        return TakeOutcome(c.outcome, c.take_id, stored, c.check_item_id, c.mirror_item_id)

    async def apply(self, item: Mapping[str, Any], result: Any, *,
                    context: Callable[[Mapping[str, Any], Any], Mapping[str, Any]]) -> dict[str, Any] | None:
        """``Scheduler.apply`` for a generate item: ``context(item, result)`` returns the keyword
        arguments of :meth:`write` plus ``ready``. Runs in a thread; returns the item's result_json."""
        ctx = dict(context(item, result))
        ready = ctx.pop("ready")
        event = dict(result.outcome.event or {})
        out = await asyncio.to_thread(self.write, item["id"], item["dispatch_n"], event, ready, **ctx)
        return out.result_json()

    # -- steps -----------------------------------------------------------------------------

    def _item(self, item_id: str) -> Mapping[str, Any] | None:
        rows = self.db.read("SELECT * FROM work_items WHERE id = ?", (item_id,))
        return rows[0] if rows else None

    def _ids(self, item: Mapping[str, Any]) -> tuple[str, str]:
        project_id, chapter_id = item["project_id"], item["chapter_id"]
        if project_id is None or chapter_id is None:
            rows = self.db.read("SELECT c.id c, c.project_id p FROM segments s JOIN chapters c"
                                " ON c.id = s.chapter_id WHERE s.id = ?", (item["segment_id"],))
            if not rows:
                raise WorkError("internal_error", "the item's segment has no chapter")
            project_id, chapter_id = project_id or rows[0]["p"], chapter_id or rows[0]["c"]
        return project_id, chapter_id

    def _host_file(self, event: Mapping[str, Any], key: str) -> Path | None:
        value = event.get(key)
        if not value:
            if key == "out_wav":
                raise WorkError("bad_audio", "the result names no audio file")
            return None
        path = Path(value)
        if self.tmp_dir is not None:
            try:
                path.resolve().relative_to(self.tmp_dir.resolve())
            except ValueError:
                raise WorkError("bad_audio", "the result's file is outside the host's tmp folder") from None
        return path

    def _late(self, item_id: str, dispatch_n: int, files: list[Path | None]) -> TakeOutcome:
        log.warning("late_result: item %s dispatch %s is not dispatched with that number", item_id,
                    dispatch_n)
        self._remove(files)
        return TakeOutcome("late")

    @staticmethod
    def _remove(files: list[Path | None]) -> None:
        for f in files:
            if f is not None:
                try:
                    f.unlink(missing_ok=True)
                except OSError:
                    pass            # maintenance sweeps it (§13.5.1 step 8)

    def _wait_for_disk(self) -> None:
        if self.disk is None:
            return
        deadline = time.monotonic() + self.disk_wait_s
        while self.disk.status(max_age=0).writes_wait:
            if time.monotonic() >= deadline:
                raise OSError("no disk space: writes are held at the 5 GB floor")
            self._sleep(1.0)

    @staticmethod
    def _encode(src: Path, part: Path) -> dict[str, Any]:
        try:
            return audio.encode_take(src, part)
        except audio.BadAudio as exc:
            part.unlink(missing_ok=True)
            raise WorkError("bad_audio", str(exc)[:300]) from exc

    def _recipe(self, item: Mapping[str, Any], event: Mapping[str, Any], ready: Mapping[str, Any],
                expected: Mapping[str, Any], file_rate: int, voice_ref_sha256: str | None,
                provider_voice_id: str | None, runtime: Mapping[str, Any] | None) -> dict[str, Any]:
        got = {"model_key": event.get("model_key", item["model_key"]),
               "model_rev": event.get("model_rev"),
               "device": _device(event.get("device"), ready),
               "precision": event.get("precision"),
               "sample_rate": event.get("sample_rate", file_rate)}
        bad = [f"{k}: asked {expected[k]!r}, ran {got[k]!r}"
               for k in MISMATCH_FIELDS if k in expected and expected[k] != got[k]]
        if got["sample_rate"] != file_rate:
            bad.append(f"sample_rate: the result says {got['sample_rate']!r}, the file is {file_rate}")
        if got["device"] not in _DEVICES or not isinstance(got["precision"], str) \
                or not got["precision"]:
            bad.append(f"device/precision missing or unknown: {got['device']!r}, {got['precision']!r}")
        if bad:
            raise WorkError("provenance_mismatch", "; ".join(bad)[:300])
        host_key = item["host_key"] or ready.get("host")
        rt = dict(runtime) if runtime else {}
        for k_ready, k_rt in (("python", "python"), ("torch", "torch")):
            rt.setdefault(k_rt, ready.get(k_ready))
        for k in ("cuda", "cudnn", "driver", "gpu"):
            rt.setdefault(k, None)
        host_version = ready.get("host_version") or \
            f"{ready.get('app_version', '0')}+{host_key}.{ready.get('adapter_version', 1)}"
        params = event.get("params_resolved")
        if not isinstance(params, dict):
            params = _loads(item["params_json"])
        return {"schema": 1, "engine_key": item["engine_key"], "model_key": got["model_key"],
                "model_rev": got["model_rev"], "weights_sha256": event.get("weights_sha256"),
                "provider_model_id": None, "host_key": host_key, "host_version": host_version,
                "patch_set": ready.get("patch_set"), "env_key": ready.get("env"),
                "env_lock_sha256": ready.get("env_lock_sha256"), "runtime": rt,
                "device": got["device"], "precision": got["precision"], "voice_id": item["voice_id"],
                "voice_ref_sha256": voice_ref_sha256, "provider_voice_id": provider_voice_id,
                "params": params, "sample_rate": file_rate, "fake": bool(ready.get("fake"))}

    def _take_row(self, item: Mapping[str, Any], event: Mapping[str, Any], enc: Mapping[str, Any],
                  take_id: str, stored: str, sha: str, size: int, data: np.ndarray,
                  sent_text: str | None, fault: Any) -> dict[str, Any]:
        texts = self.db.read("SELECT spoken_text, spoken_sha256 FROM segment_texts"
                             " WHERE segment_id = ? AND text_rev = ?",
                             (item["segment_id"], item["text_rev"]))
        if not texts:
            raise WorkError("internal_error", "the item's text revision does not exist")
        spoken, spoken_sha = texts[0]["spoken_text"], texts[0]["spoken_sha256"]
        qc = dict(enc["qc"])
        passes_names = qc.pop("passes", [])
        qc["fault"] = fault
        notes = event.get("notes")
        if notes:
            qc["notes"] = list(notes)
        passes = [{"pass": "encode_gain", "version": ENCODE_GAIN_VERSION, "generative": False,
                   "params": {"gain_db": qc["encode_gain_db"]}} for _ in passes_names]
        gen_s = event.get("gen_s")
        return {
            "id": take_id, "spoken_text": spoken, "spoken_sha256": spoken_sha,
            "engine_text": sent_text if sent_text is not None and sent_text != spoken else None,
            "passes_json": canonical_json(passes), "generative": int(any(p["generative"] for p in passes)),
            "path": stored, "audio_sha256": sha, "bytes": size, "sample_rate": enc["sample_rate"],
            "channels": enc["channels"], "bit_depth": 24, "frames": enc["frames"],
            "duration_s": enc["duration_s"], "peak_dbfs": enc["peak_dbfs"], "rms_dbfs": enc["rms_dbfs"],
            "qc_json": canonical_json(qc), "peaks": peaks_blob(data),
            "gen_s": gen_s, "rtf": event.get("rtf"), "vram_peak_mb": _int(event.get("vram_peak_mb")),
            "rss_mb": _int(event.get("rss_mb")), "created_at": now_iso()}

    @staticmethod
    def _result_json(event: Mapping[str, Any]) -> dict[str, Any]:
        return {k: v for k, v in event.items() if k not in ("out_wav", "out_json")}

    def _intent(self, take_id: str, item: Mapping[str, Any], dispatch_n: int, part: str, final: str,
                sha: str, size: int, row: Mapping[str, Any], recipe: Mapping[str, Any]) -> None:
        apply_json = {"take": {k: v for k, v in row.items() if k != "peaks"},
                      "recipe": recipe, "item": item["id"], "dispatch_n": dispatch_n}
        files = [{"path": final, "part": part, "sha256": sha, "bytes": size}]
        with self.db.write() as cx:
            cx.execute("INSERT INTO file_intents (kind, record_id, work_item_id, dispatch_n, files_json,"
                       " apply_json, created_at) VALUES ('take',?,?,?,?,?,?)",
                       (take_id, item["id"], dispatch_n, canonical_json(files),
                        canonical_json(apply_json), now_iso()))

    def _cleanup(self, part: Path, final: Path, take_id: str | None) -> None:
        """Nothing stored: remove the .part, the placed file (no row points at it) and the intent."""
        part.unlink(missing_ok=True)
        if take_id is not None:
            final.unlink(missing_ok=True)
            with self.db.write() as cx:
                cx.execute("DELETE FROM file_intents WHERE kind = 'take' AND record_id = ?", (take_id,))


def _loads(text: str | None) -> dict[str, Any]:
    import json
    try:
        v = json.loads(text or "{}")
    except ValueError:
        return {}
    return v if isinstance(v, dict) else {}
