"""States, completion transactions and measurements (SPEC §12.6, §12.7 items 3-4, §12.4.6).

* ``segment_state`` / ``recompute_segment_state``: the derived ``segments.state`` (§12.6.1).
* ``complete_generate``: the generate result, a compare-and-set on the dispatch (§12.7 item 3).
* ``update_perf`` / ``get_perf``: the ``perf_stats`` rules (§12.4.6).

Functions named ``*_cx`` take an open connection and join the caller's transaction; the others
take a :class:`~voxpop_engine.db.Database` and run in one write transaction (re-entrant).
"""
from __future__ import annotations

import json
import math
import sqlite3
import statistics
from dataclasses import dataclass
from typing import Any, Final, Mapping

from .db import Database
from .ids import canonical_json, new_id, now_iso
from .records import ensure_recipe

# -- segment state (§12.6.1) -----------------------------------------------------------------

#: Work item statuses that count as "in the queue or on the card" for a check item (row 5).
ACTIVE_STATUSES: Final = ("queued", "waiting", "dispatched", "check_before_resend")
_QUEUED_STATUSES: Final = ("queued", "waiting", "check_before_resend")
_UNRESOLVED_FLAGS: Final = ("open", "fixed")


def segment_state(cx: sqlite3.Connection, segment_id: str) -> str:
    """The state the segment should have, computed from its inputs; the first matching row wins."""
    seg = cx.execute(
        "SELECT s.id, s.text_rev, s.removed_at, s.circled_take_id,"
        "       COALESCE(b.narrate, 1) AS block_narrate, c.narrate AS chapter_narrate"
        "  FROM segments s JOIN chapters c ON c.id = s.chapter_id"
        "  LEFT JOIN blocks b ON b.id = s.block_id WHERE s.id = ?", (segment_id,)).fetchone()
    if seg is None:
        raise KeyError(f"no segment {segment_id}")
    if seg["removed_at"] is not None:                                            # 1
        return "removed"
    if not seg["block_narrate"] or not seg["chapter_narrate"]:                   # 2
        return "skipped"
    rev = seg["text_rev"]
    gen = cx.execute(
        "SELECT status FROM work_items WHERE segment_id = ? AND kind = 'generate' AND text_rev = ?"
        " ORDER BY attempt DESC, seq DESC", (segment_id, rev)).fetchall()
    statuses = [r["status"] for r in gen]
    if "dispatched" in statuses:                                                 # 3
        return "rendering"
    if any(s in _QUEUED_STATUSES for s in statuses):   # 4
        return "queued"
    marks = ",".join("?" * len(ACTIVE_STATUSES))
    if cx.execute(                                                               # 5
            "SELECT 1 FROM work_items w JOIN takes t ON t.id = w.take_id"
            f" WHERE w.kind = 'check' AND t.segment_id = ? AND t.text_rev = ? AND w.status IN ({marks})"
            " LIMIT 1", (segment_id, rev, *ACTIVE_STATUSES)).fetchone():
        return "checking"
    has_take = cx.execute("SELECT 1 FROM takes WHERE segment_id = ? AND text_rev = ? LIMIT 1",
                          (segment_id, rev)).fetchone() is not None
    if not has_take:
        if statuses and statuses[0] in ("failed", "quarantined"):                # 6 (last = highest attempt)
            return "failed"
        return "pending"                                                         # 7
    circled = None
    if seg["circled_take_id"] is not None:
        circled = cx.execute("SELECT text_rev, nq_state FROM takes WHERE id = ?",
                             (seg["circled_take_id"],)).fetchone()
    if circled is not None and circled["text_rev"] == rev:
        if circled["nq_state"] == "pass":
            marks = ",".join("?" * len(_UNRESOLVED_FLAGS))
            unresolved = cx.execute(
                f"SELECT 1 FROM flags WHERE segment_id = ? AND state IN ({marks}) LIMIT 1",
                (segment_id, *_UNRESOLVED_FLAGS)).fetchone()
            if unresolved is None:                                               # 8
                return "pass"
        elif circled["nq_state"] == "retry":                                     # 9
            return "failed"
    return "listen"                                                              # 10


def recompute_segment_state_cx(cx: sqlite3.Connection, segment_id: str) -> str:
    """Store the computed state (only when it changed) and return it."""
    new = segment_state(cx, segment_id)
    cx.execute("UPDATE segments SET state = ? WHERE id = ? AND state <> ?", (new, segment_id, new))
    return new


def recompute_segment_state(db: Database, segment_id: str) -> str:
    with db.write() as cx:
        return recompute_segment_state_cx(cx, segment_id)


def recompute_chapter_cx(cx: sqlite3.Connection, chapter_id: str) -> int:
    """Recompute every segment of a chapter; returns how many states changed."""
    changed = 0
    for r in cx.execute("SELECT id, state FROM segments WHERE chapter_id = ?", (chapter_id,)).fetchall():
        if recompute_segment_state_cx(cx, r["id"]) != r["state"]:
            changed += 1
    return changed


def state_mismatches(db: Database) -> list[tuple[str, str, str]]:
    """``(segment_id, stored, recomputed)`` for every segment whose stored state is wrong (read-only)."""
    out = []
    with db.write() as cx:   # one consistent snapshot; nothing is written
        for r in cx.execute("SELECT id, state FROM segments").fetchall():
            want = segment_state(cx, r["id"])
            if want != r["state"]:
                out.append((r["id"], r["state"], want))
    return out


def chapter_counts(db: Database, chapter_id: str) -> dict[str, int]:
    """Segments per state for a chapter (the chapter counts of §7)."""
    rows = db.read("SELECT state, count(*) AS n FROM segments WHERE chapter_id = ? GROUP BY state",
                   (chapter_id,))
    return {r["state"]: r["n"] for r in rows}


# -- measurements (§12.4.6) ------------------------------------------------------------------

EMA_WEIGHT: Final = 0.3            # SPEC §12.4.6
WINDOW_MAX: Final = 64
RISE_AT_ONCE: Final = frozenset({"vram_peak_mb", "rss_load_peak_mb"})


def update_perf_cx(cx: sqlite3.Connection, engine_key: str, model_key: str | None,
                   voice_id: str | None, metric: str, value: float,
                   now: str | None = None) -> dict[str, Any] | None:
    """Fold one reading into ``perf_stats``. Returns the new row, or None when the reading is unusable
    (not finite, or negative). ``None`` for model or voice means "any" and is stored as ``''``."""
    if not engine_key or not metric:
        raise ValueError("engine_key and metric are required")
    if isinstance(value, bool) or not isinstance(value, (int, float)) \
            or not math.isfinite(value) or value < 0:
        return None
    v = float(value)
    mk, vid = model_key or "", voice_id or ""
    row = cx.execute("SELECT ema, window_json, samples FROM perf_stats WHERE engine_key = ? AND model_key = ?"
                     " AND voice_id = ? AND metric = ?", (engine_key, mk, vid, metric)).fetchone()
    if row is None or row["ema"] is None:
        ema = v
        window: list[float] = []
        samples = 0 if row is None else row["samples"]
    else:
        prev = row["ema"]
        ema = v if (metric in RISE_AT_ONCE and v > prev) else EMA_WEIGHT * v + (1 - EMA_WEIGHT) * prev
        window = json.loads(row["window_json"])
        samples = row["samples"]
    window = (window + [v])[-WINDOW_MAX:]
    median = float(statistics.median(window))
    samples += 1
    when = now or now_iso()
    cx.execute(
        "INSERT INTO perf_stats (engine_key, model_key, voice_id, metric, ema, median, samples,"
        " window_json, updated_at) VALUES (?,?,?,?,?,?,?,?,?)"
        " ON CONFLICT (engine_key, model_key, voice_id, metric) DO UPDATE SET ema = excluded.ema,"
        " median = excluded.median, samples = excluded.samples, window_json = excluded.window_json,"
        " updated_at = excluded.updated_at",
        (engine_key, mk, vid, metric, ema, median, samples, json.dumps(window), when))
    return {"ema": ema, "median": median, "samples": samples, "window": window}


def update_perf(db: Database, engine_key: str, model_key: str | None, voice_id: str | None,
                metric: str, value: float, now: str | None = None) -> dict[str, Any] | None:
    with db.write() as cx:
        return update_perf_cx(cx, engine_key, model_key, voice_id, metric, value, now)


def get_perf(db: Database, engine_key: str, model_key: str | None, voice_id: str | None,
             metric: str) -> dict[str, Any] | None:
    rows = db.read("SELECT ema, median, samples, window_json FROM perf_stats WHERE engine_key = ?"
                   " AND model_key = ? AND voice_id = ? AND metric = ?",
                   (engine_key, model_key or "", voice_id or "", metric))
    if not rows:
        return None
    r = rows[0]
    return {"ema": r["ema"], "median": r["median"], "samples": r["samples"],
            "window": json.loads(r["window_json"])}


# -- queue helpers ----------------------------------------------------------------------------

def next_seq(cx: sqlite3.Connection) -> int:
    """The next enqueue order. Inside the write lock, MAX(seq)+1 is race-free (the queue unit may keep
    an in-memory counter that starts at MAX(seq), §12.6.2)."""
    return cx.execute("SELECT COALESCE(MAX(seq), 0) + 1 FROM work_items").fetchone()[0]


# -- generate completion (§12.7 item 3) -------------------------------------------------------

#: Columns the caller supplies for the take; the rest come from the item (§12.7 item 3).
TAKE_COLUMNS: Final = (
    "spoken_text", "spoken_sha256", "engine_text", "passes_json", "generative", "cost_usd_micro",
    "billed_chars", "provider_request_ids_json", "requested_at", "path", "audio_sha256", "bytes",
    "sample_rate", "channels", "bit_depth", "frames", "duration_s", "peak_dbfs", "rms_dbfs", "qc_json",
    "peaks", "gen_s", "rtf", "vram_peak_mb", "rss_mb", "created_at")
_REQUIRED_TAKE: Final = ("spoken_text", "spoken_sha256", "path", "audio_sha256", "bytes", "sample_rate",
                         "frames", "duration_s")


@dataclass(frozen=True)
class Completion:
    #: ``stored`` (a current take, NQ check queued), ``stale`` (older text_rev: kept, never circled),
    #: ``late`` (the dispatch no longer matches), ``duplicate`` (this dispatch was already applied).
    outcome: str
    take_id: str | None = None
    check_item_id: str | None = None
    mirror_item_id: str | None = None

    @property
    def applied(self) -> bool:
        return self.outcome in ("stored", "stale")


def _queue_item(cx: sqlite3.Connection, *, kind: str, lane: str, item: sqlite3.Row, take_id: str,
                reason: str, now: str, paid: int = 0) -> str:
    wid = new_id("w")
    cx.execute(
        "INSERT INTO work_items (id, kind, lane, status, origin, reason, priority, seq, project_id,"
        " chapter_id, segment_id, take_id, voice_id, engine_key, model_key, host_key, text_rev, paid,"
        " parent_item_id, created_at, updated_at) VALUES (?,?,?,'queued',?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (wid, kind, lane, item["origin"], reason, item["priority"], next_seq(cx), item["project_id"],
         item["chapter_id"], item["segment_id"], take_id, item["voice_id"], item["engine_key"],
         item["model_key"], item["host_key"], item["text_rev"], paid, item["id"], now, now))
    return wid


def complete_generate(db: Database, item_id: str, dispatch_n: int, take: Mapping[str, Any],
                      recipe: Mapping[str, Any], result: Mapping[str, Any] | None = None, *,
                      check_lane: str = "cpu", now: str | None = None) -> Completion:
    """Apply a generate result in one transaction: compare-and-set the item, store the take, queue the
    NQ check (current revision) and the mirror item (paid take), delete the take's file intent.

    A late result (the dispatch no longer matches) and a duplicate (the same dispatch applied twice)
    change nothing; the caller (§13.5.1) deletes the files and logs ``late_result``.
    """
    missing = [c for c in _REQUIRED_TAKE if take.get(c) is None]
    if missing:
        raise ValueError(f"take is missing {missing}")
    unknown = [c for c in take if c not in TAKE_COLUMNS and c != "id"]
    if unknown:
        raise ValueError(f"unknown take columns {unknown}")
    when = now or now_iso()
    with db.write() as cx:
        cur = cx.execute(
            "UPDATE work_items SET status = 'done', finished_at = ?, updated_at = ?, result_json = ?"
            " WHERE id = ? AND kind = 'generate' AND status = 'dispatched' AND dispatch_n = ?",
            (when, when, canonical_json(dict(result)) if result is not None else None, item_id, dispatch_n))
        if cur.rowcount != 1:
            row = cx.execute("SELECT status, dispatch_n FROM work_items WHERE id = ?", (item_id,)).fetchone()
            if row is None:
                raise KeyError(f"no work item {item_id}")
            dup = row["status"] == "done" and row["dispatch_n"] == dispatch_n
            return Completion("duplicate" if dup else "late")
        item = cx.execute("SELECT * FROM work_items WHERE id = ?", (item_id,)).fetchone()
        seg = cx.execute("SELECT text_rev FROM segments WHERE id = ?", (item["segment_id"],)).fetchone()
        rid = ensure_recipe(db, dict(recipe))
        take_id = take.get("id") or new_id("t")
        cols = {k: v for k, v in take.items() if k != "id"}
        cols.setdefault("created_at", when)
        cols.update(id=take_id, segment_id=item["segment_id"], text_rev=item["text_rev"],
                    attempt=item["attempt"], retry_step=item["retry_step"] or 1, source="render",
                    recipe_id=rid, seed=item["seed"], work_item_id=item_id,
                    req_id=f"{item_id}:{item['dispatch_n']}", paid=item["paid"])
        names = list(cols)
        cx.execute(f"INSERT INTO takes ({','.join(names)}) VALUES ({','.join('?' * len(names))})",
                   [cols[n] for n in names])
        check_id = mirror_id = None
        stale = item["text_rev"] != seg["text_rev"]
        if not stale:
            check_id = _queue_item(cx, kind="check", lane=check_lane, item=item, take_id=take_id,
                                   reason="nq_check", now=when)
        if item["paid"]:
            mirror_id = _queue_item(cx, kind="mirror", lane="io", item=item, take_id=take_id,
                                    reason="mirror", now=when, paid=1)
            cx.execute("UPDATE takes SET mirror_state = 'pending' WHERE id = ?", (take_id,))
        if not stale:
            recompute_segment_state_cx(cx, item["segment_id"])
        cx.execute("DELETE FROM file_intents WHERE kind = 'take' AND record_id = ?", (take_id,))
        # measurements ride along: each finished generate (§12.4.6)
        gen_s, dur = cols.get("gen_s"), cols["duration_s"]
        eng, mod, vid = item["engine_key"], item["model_key"], item["voice_id"]
        if gen_s is not None:
            n_chars = len(cols["spoken_text"])
            if n_chars:
                update_perf_cx(cx, eng, mod, vid, "sec_per_char", gen_s / n_chars, when)
            update_perf_cx(cx, eng, mod, vid, "rtf", gen_s / dur, when)
        update_perf_cx(cx, eng, mod, None, "bytes_per_s", cols["bytes"] / dur, when)
        if cols.get("vram_peak_mb") is not None:
            update_perf_cx(cx, eng, mod, None, "vram_peak_mb", cols["vram_peak_mb"], when)
    return Completion("stale" if stale else "stored", take_id, check_id, mirror_id)
