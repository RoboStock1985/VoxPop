"""The scheduler's work items, lanes, pause, cancel and quarantine (SPEC §12.6.2, §10.5.2, §16.4,
§6.9, §10.9.3, §4.6 step 1).

* :class:`WorkStore`: every change of a work item's ``status`` goes through :data:`TRANSITIONS`
  (§12.6.2); anything else raises :class:`TransitionError`. A transition and the segment state
  it implies (§12.6.1) commit together. It is also the database's ``incidents.WorkItems``
  (``requeue`` and ``quarantine`` for §10.9.3).
* :class:`Scheduler`: dispatches queued items by priority and ``seq``. The ``gpu`` lane goes through
  the arbiter (§10), the ``cpu`` lane (CPU NQ, §16.4) through a runner coroutine, beside any TTS
  host. Pause stops admission (running items finish); cancel never kills a host and has no
  watchdog (§8.17).

Nothing here loads a model: the command for an item (``build_request``), the result's application
(``apply``, §12.7) and the CPU work (``runners``) are passed in.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import sqlite3
import unicodedata
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Awaitable, Callable, Final, Iterator, Mapping

from . import arbiter as arb
from . import incidents as inc
from . import states
from .db import Database
from .ids import canonical_json, new_id, now_iso

log = logging.getLogger("voxpop.scheduler")

# -- §12.6.2 ----------------------------------------------------------------------------------

QUEUED, WAITING, DISPATCHED, DONE, FAILED, CANCELLED, QUARANTINED, CHECK = (
    "queued", "waiting", "dispatched", "done", "failed", "cancelled", "quarantined",
    "check_before_resend")
FINAL: Final = frozenset({DONE, FAILED, CANCELLED, QUARANTINED})
TRANSITIONS: Final = frozenset({
    (QUEUED, WAITING), (WAITING, QUEUED), (QUEUED, DISPATCHED),
    (DISPATCHED, DONE), (DISPATCHED, QUEUED), (DISPATCHED, QUARANTINED), (DISPATCHED, FAILED),
    (QUEUED, CANCELLED), (WAITING, CANCELLED), (DISPATCHED, CANCELLED),
    (DISPATCHED, CHECK), (CHECK, DONE), (CHECK, QUEUED), (CHECK, CANCELLED),
})
#: §10.9.3: the item is quarantined at its second incident.
INFRA_LIMIT: Final = 2

LANES: Final = ("gpu", "cloud", "cpu", "io")
WAIT_LANE_PAUSED: Final = "lane_paused"
WAIT_BACKOFF: Final = "backoff"
#: §10.5.2's classes as the table's ``priority`` (higher runs first).
PRIORITY_VALUE: Final[Mapping[str, int]] = {
    c: len(arb.PRIORITIES) - r for c, r in arb.PRIORITIES.items()}
_PRIORITY_NAME: Final = {v: k for k, v in PRIORITY_VALUE.items()}
ITEM_COLUMNS: Final = (
    "kind", "lane", "origin", "reason", "project_id", "chapter_id", "segment_id", "take_id",
    "render_id", "voice_id", "lab_run_id", "engine_key", "model_key", "host_key", "text_rev",
    "attempt", "retry_step", "seed", "params_json", "paid", "est_cost_usd_micro", "not_before_at",
    "parent_item_id", "infra_attempts", "incident_ids_json")


class SchedulerError(Exception):
    """A request the queue can't honour. ``code`` is the §1.5 error code a route maps it to."""
    code = "bad_request"


class TransitionError(SchedulerError):
    code = "conflict"


class NotFound(SchedulerError):
    code = "not_found"


class WorkError(Exception):
    """A runner's final failure that isn't infrastructure (§12.6.2 ``failed``)."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code, self.message = code, message


def req_id(item: Mapping[str, Any]) -> str:
    """§1.2.3: ``<id>:<dispatch_n>``."""
    return f"{item['id']}:{item['dispatch_n']}"


def priority_class(value: int) -> str:
    return _PRIORITY_NAME.get(value, "production")


def _view(row: sqlite3.Row | None) -> dict[str, Any] | None:
    if row is None:
        return None
    d = dict(row)
    d["incident_ids"] = json.loads(d["incident_ids_json"])
    d["priority_class"] = priority_class(d["priority"])
    d["req_id"] = req_id(d) if d["dispatch_n"] else None
    return d


class WorkStore:
    """§12.6.2 over the ``work_items`` table. Also ``incidents.WorkItems``."""

    def __init__(self, db: Database, *, on_change: Callable[[dict[str, Any]], None] | None = None,
                 ) -> None:
        self.db = db
        self.on_change = on_change
        self._held: list[dict[str, Any]] | None = None
        # §12.6.2: seq comes from an in-memory counter that starts at MAX(seq).
        self._seq = int(db.read("SELECT COALESCE(MAX(seq), 0) AS m FROM work_items")[0]["m"])

    # -- reading ---------------------------------------------------------------------------

    def get(self, work_item_id: str) -> dict[str, Any] | None:
        return _view(next(iter(self.db.read("SELECT * FROM work_items WHERE id = ?",
                                            (work_item_id,))), None))

    def require(self, work_item_id: str) -> dict[str, Any]:
        item = self.get(work_item_id)
        if item is None:
            raise NotFound(f"No work item {work_item_id}.")
        return item

    def runnable(self, lane: str, limit: int = 1) -> list[dict[str, Any]]:
        """Queued items of ``lane``, §10.5.2's priority first, then enqueue order."""
        rows = self.db.read("SELECT * FROM work_items WHERE lane = ? AND status = 'queued'"
                            " ORDER BY priority DESC, seq LIMIT ?", (lane, limit))
        return [_view(r) for r in rows]  # type: ignore[misc]

    def counts(self) -> dict[str, int]:
        rows = self.db.read("SELECT status, COUNT(*) AS n FROM work_items GROUP BY status")
        return {r["status"]: r["n"] for r in rows}

    # -- transitions -----------------------------------------------------------------------

    def _move(self, work_item_id: str, to: str, *, expect: tuple[str, ...] | None = None,
              expect_n: int | None = None, **sets: Any) -> dict[str, Any]:
        """Move an item along §12.6.2 in one transaction. ``expect``: statuses it must be in
        (else :class:`TransitionError`); ``expect_n``: a compare-and-set on ``dispatch_n``."""
        when = now_iso()
        with self.db.write() as cx:
            row = cx.execute("SELECT * FROM work_items WHERE id = ?", (work_item_id,)).fetchone()
            if row is None:
                raise NotFound(f"No work item {work_item_id}.")
            frm = row["status"]
            if (frm, to) not in TRANSITIONS or (expect is not None and frm not in expect):
                raise TransitionError(f"Work item {work_item_id} is {frm}; it can't become {to}.")
            if expect_n is not None and row["dispatch_n"] != expect_n:
                raise TransitionError(f"Work item {work_item_id} was dispatched again.")
            cols: dict[str, Any] = {"status": to, "updated_at": when}
            if to in FINAL:
                cols["finished_at"] = when
            if frm == WAITING or to == WAITING:
                cols["wait_reason"] = None
            cols.update(sets)
            names = list(cols)
            cx.execute(f"UPDATE work_items SET {', '.join(f'{n} = ?' for n in names)} WHERE id = ?",
                       [*cols.values(), work_item_id])
            if row["segment_id"] is not None:
                states.recompute_segment_state_cx(cx, row["segment_id"])
            new = cx.execute("SELECT * FROM work_items WHERE id = ?", (work_item_id,)).fetchone()
        item = _view(new)
        self._changed(item)  # type: ignore[arg-type]
        return item  # type: ignore[return-value]

    @contextmanager
    def batch(self) -> Iterator[sqlite3.Connection]:
        """One transaction for the caller's own rows and the items it enqueues (§6.9: the line and
        its item commit together). ``on_change`` fires for each item only after the commit."""
        self._held = []
        try:
            with self.db.write() as cx:
                yield cx
        except BaseException:
            self._held = None
            raise
        held, self._held = self._held, None
        for item in held:
            self._changed(item)

    def announce(self, work_item_id: str) -> None:
        """Tell ``on_change`` about an item that a result's application moved (the take writer and
        the NQ check commit their item's ``done`` themselves)."""
        item = self.get(work_item_id)
        if item is not None:
            self._changed(item)

    def _changed(self, item: dict[str, Any]) -> None:
        if self._held is not None:
            self._held.append(item)
            return
        if self.on_change is not None:
            try:
                self.on_change(item)
            except Exception:
                log.exception("on_change failed for %s", item["id"])

    def enqueue(self, *, priority: str = arb.PRODUCTION, **fields: Any) -> dict[str, Any]:
        """(new) -> ``queued`` (§12.6.2). ``kind``, ``lane``, ``origin`` and ``reason`` are
        required; ``priority`` is a §10.5.2 class."""
        if priority not in PRIORITY_VALUE:
            raise SchedulerError(f"Unknown priority class {priority!r}.")
        unknown = [k for k in fields if k not in ITEM_COLUMNS]
        if unknown:
            raise SchedulerError(f"Unknown work item fields {unknown}.")
        if fields.get("lane") not in LANES:
            raise SchedulerError(f"Unknown lane {fields.get('lane')!r}.")
        when, wid = now_iso(), new_id("w")
        with self.db.write() as cx:
            self._seq = max(self._seq, states.next_seq(cx) - 1) + 1
            cols = {**fields, "id": wid, "status": QUEUED, "priority": PRIORITY_VALUE[priority],
                    "seq": self._seq, "created_at": when, "updated_at": when}
            names = list(cols)
            cx.execute(f"INSERT INTO work_items ({','.join(names)}) VALUES ({','.join('?' * len(names))})",
                       list(cols.values()))
            if fields.get("segment_id"):
                states.recompute_segment_state_cx(cx, fields["segment_id"])
        item = self.require(wid)
        self._changed(item)
        return item

    def wait(self, work_item_id: str, reason: str, not_before_at: str | None = None) -> dict[str, Any]:
        """``queued`` -> ``waiting`` with ``wait_reason`` (an open list)."""
        sets: dict[str, Any] = {}
        if not_before_at is not None:
            sets["not_before_at"] = not_before_at
        item = self._move(work_item_id, WAITING, **sets)
        with self.db.write() as cx:
            cx.execute("UPDATE work_items SET wait_reason = ? WHERE id = ?", (reason, work_item_id))
        return self.require(item["id"])

    def unwait(self, work_item_id: str) -> dict[str, Any]:
        """``waiting`` -> ``queued``: the reason has cleared."""
        return self._move(work_item_id, QUEUED)

    def dispatch(self, work_item_id: str) -> dict[str, Any]:
        """``queued`` -> ``dispatched``: commits before the command is sent (PLAN §18)."""
        with self.db.write() as cx:
            row = cx.execute("SELECT dispatch_n, started_at FROM work_items WHERE id = ?",
                             (work_item_id,)).fetchone()
        if row is None:
            raise NotFound(f"No work item {work_item_id}.")
        sets: dict[str, Any] = {"dispatch_n": row["dispatch_n"] + 1}
        if row["started_at"] is None:
            sets["started_at"] = now_iso()
        return self._move(work_item_id, DISPATCHED, **sets)

    def finish(self, work_item_id: str, result: Mapping[str, Any] | None = None, *,
               dispatch_n: int | None = None) -> dict[str, Any]:
        """``dispatched`` or ``check_before_resend`` -> ``done`` (its result has been applied)."""
        return self._move(work_item_id, DONE, expect_n=dispatch_n,
                          result_json=canonical_json(dict(result)) if result is not None else None)

    def fail(self, work_item_id: str, code: str, message: str, *,
             dispatch_n: int | None = None) -> dict[str, Any]:
        """``dispatched`` -> ``failed``: a final failure that isn't infrastructure."""
        return self._move(work_item_id, FAILED, expect_n=dispatch_n,
                          error_code=code, error_message=message)

    def mark_cancelled(self, work_item_id: str, *, dispatch_n: int | None = None) -> dict[str, Any]:
        return self._move(work_item_id, CANCELLED, expect_n=dispatch_n)

    def undispatch(self, work_item_id: str, *, dispatch_n: int | None = None) -> dict[str, Any]:
        """``dispatched`` -> ``queued``, unchanged otherwise: the engine stopped before the
        item's command was sent (§4.6 step 1: queued work stays queued). No attempt is spent."""
        return self._move(work_item_id, QUEUED, expect=(DISPATCHED,), expect_n=dispatch_n)

    def check_before_resend(self, work_item_id: str) -> dict[str, Any]:
        """Start-up recovery found a paid item in flight (§13.5.2)."""
        return self._move(work_item_id, CHECK)

    def resolve_check(self, work_item_id: str, to: str, result: Mapping[str, Any] | None = None,
                      ) -> dict[str, Any]:
        """``check_before_resend`` -> ``done``, ``queued`` or ``cancelled``."""
        if to not in (DONE, QUEUED, CANCELLED):
            raise TransitionError(f"check_before_resend can't become {to}.")
        sets = {"result_json": canonical_json(dict(result))} if result is not None else {}
        return self._move(work_item_id, to, expect=(CHECK,), **sets)

    def request_cancel(self, work_item_id: str) -> dict[str, Any]:
        """§6.9: ``queued``/``waiting`` -> ``cancelled`` at once; ``dispatched`` only gets
        ``cancel_requested_at`` (it finishes at the segment boundary and its take is kept).
        A finished item is a conflict."""
        item = self.require(work_item_id)
        if item["status"] in (QUEUED, WAITING):
            return self._move(work_item_id, CANCELLED)
        if item["status"] in (DISPATCHED, CHECK):
            when = now_iso()
            with self.db.write() as cx:
                cx.execute("UPDATE work_items SET cancel_requested_at = COALESCE(cancel_requested_at, ?),"
                           " updated_at = ? WHERE id = ?", (when, when, work_item_id))
            if item["status"] == CHECK:
                return self.resolve_check(work_item_id, CANCELLED)
            item = self.require(work_item_id)
            self._changed(item)
            return item
        raise TransitionError(f"Work item {work_item_id} is already {item['status']}.")

    def pause_queued(self, lane: str | None = None) -> int:
        """Every queued item of the lane (or all lanes) waits with ``lane_paused``."""
        return self._bulk(QUEUED, WAITING, lane, "wait_reason = ?", (WAIT_LANE_PAUSED,))

    def resume_queued(self, lane: str | None = None) -> int:
        return self._bulk(WAITING, QUEUED, lane, "wait_reason = NULL", (),
                          where="wait_reason = 'lane_paused'")

    def _bulk(self, frm: str, to: str, lane: str | None, set_sql: str, set_args: tuple,
              where: str = "1") -> int:
        when = now_iso()
        with self.db.write() as cx:
            args: list[Any] = [lane] if lane else []
            sel = f"SELECT id, segment_id FROM work_items WHERE status = ? AND {where}" + (
                " AND lane = ?" if lane else "")
            rows = cx.execute(sel, [frm, *args]).fetchall()
            for r in rows:
                cx.execute(f"UPDATE work_items SET status = ?, updated_at = ?, {set_sql} WHERE id = ?",
                           [to, when, *set_args, r["id"]])
            for sid in {r["segment_id"] for r in rows if r["segment_id"]}:
                states.recompute_segment_state_cx(cx, sid)
        for r in rows:
            self._changed(self.require(r["id"]))
        return len(rows)

    def release_backoff(self, now: str | None = None) -> int:
        """``waiting`` for ``backoff`` -> ``queued`` once ``not_before_at`` has passed."""
        due = [r["id"] for r in self.db.read(
            "SELECT id FROM work_items WHERE status = 'waiting' AND wait_reason = ?"
            " AND (not_before_at IS NULL OR not_before_at <= ?)", (WAIT_BACKOFF, now or now_iso()))]
        for wid in due:
            self._move(wid, QUEUED)
        return len(due)

    # -- incidents.WorkItems (§10.9.3) -----------------------------------------------------

    def item(self, work_item_id: str) -> inc.ItemInfo | None:
        it = self.get(work_item_id)
        if it is None:
            return None
        text = None
        if it["segment_id"] is not None and it["text_rev"] is not None:
            rows = self.db.read("SELECT spoken_text FROM segment_texts WHERE segment_id = ?"
                                " AND text_rev = ?", (it["segment_id"], it["text_rev"]))
            text = rows[0]["spoken_text"] if rows else None
        return inc.ItemInfo(it["id"], it["infra_attempts"], tuple(it["incident_ids"]),
                            it["engine_key"], text)

    def _with_incident(self, work_item_id: str, incident_id: str) -> tuple[int, str]:
        it = self.require(work_item_id)
        return it["infra_attempts"] + 1, canonical_json([*it["incident_ids"], incident_id])

    def requeue(self, work_item_id: str, incident_id: str) -> None:
        """``dispatched`` -> ``queued`` in its old place (same ``seq``, inputs and attempt)."""
        n, ids = self._with_incident(work_item_id, incident_id)
        self._move(work_item_id, QUEUED, expect=(DISPATCHED,), infra_attempts=n, incident_ids_json=ids)

    def quarantine(self, work_item_id: str, incident_id: str, why: inc.Quarantine) -> None:
        """``dispatched`` -> ``quarantined``; never dispatched again automatically."""
        n, ids = self._with_incident(work_item_id, incident_id)
        self._move(work_item_id, QUARANTINED, expect=(DISPATCHED,), infra_attempts=n,
                   incident_ids_json=ids, error_code=why.code, error_message=why.message)

    def infra_failure(self, work_item_id: str, incident_id: str, *, engine_key: str | None = None,
                      text: str | None = None) -> str:
        """The item was in flight at an incident: requeue it at the first, quarantine it at the
        second (§10.9.3). Returns the status it ended in."""
        info = self.item(work_item_id)
        if info is None:
            raise NotFound(f"No work item {work_item_id}.")
        if info.infra_incidents + 1 >= INFRA_LIMIT:
            self.quarantine(work_item_id, incident_id, inc.Quarantine(
                (*info.incident_ids, incident_id), engine_key or info.engine_key,
                inc.text_excerpt(text if text is not None else info.text)))
            return QUARANTINED
        self.requeue(work_item_id, incident_id)
        return QUEUED

    def retry_quarantined(self, work_item_id: str) -> dict[str, Any]:
        """The owner retries a quarantined item. A final state is never left, so this is a new
        item that carries the incidents (one more quarantines it again at once). *Decided:* a
        generate item takes the next ``attempt`` (the unique index allows one live item per
        attempt) and keeps the planned ``seed``."""
        old = self.require(work_item_id)
        if old["status"] != QUARANTINED:
            raise TransitionError(f"Work item {work_item_id} is {old['status']}, not quarantined.")
        fields = {k: old[k] for k in ITEM_COLUMNS if k in old and old[k] is not None}
        fields.update(parent_item_id=old["id"], infra_attempts=old["infra_attempts"],
                      incident_ids_json=old["incident_ids_json"])
        if old["kind"] == "generate":
            top = self.db.read("SELECT MAX(attempt) AS a FROM work_items WHERE segment_id = ?"
                               " AND text_rev = ? AND kind = 'generate'",
                               (old["segment_id"], old["text_rev"]))[0]["a"]
            fields["attempt"] = (top or old["attempt"]) + 1
        fields.pop("not_before_at", None)
        return self.enqueue(priority=priority_class(old["priority"]), **fields)


# -- the scheduler ----------------------------------------------------------------------------

Runner = Callable[[dict[str, Any]], Awaitable[Mapping[str, Any] | None]]
Applier = Callable[[dict[str, Any], "arb.GpuResult"], Awaitable[Mapping[str, Any] | None]]


class Scheduler:
    """Dispatches work items. ``build_request(item) -> GpuRequest`` makes the GPU command (with
    the voice's ``prepare``, §8.7.3); ``apply(item, result)`` applies a GPU result (§12.7) and
    returns the item's ``result_json``; ``runners[lane]`` runs CPU work. The queue starts paused
    after a restart (PLAN §9.5), and the owner resumes it."""

    def __init__(self, db: Database, *, arbiter: arb.GpuArbiter | None = None,
                 build_request: Callable[[dict[str, Any]], arb.GpuRequest] | None = None,
                 apply: Applier | None = None, runners: Mapping[str, Runner] | None = None,
                 store: WorkStore | None = None, start_paused: bool = True,
                 gpu_depth: int = 2, cpu_slots: int = 1,
                 mid_call_cancel_kinds: frozenset[str] = frozenset(),
                 on_change: Callable[[dict[str, Any]], None] | None = None,
                 pause_reason: str = "restart",
                 resume_lane: Callable[[], Any] | None = None) -> None:
        """``pause_reason``: the queue's reason when it starts paused. ``resume_lane``: how the
        owner's resume reaches a GPU lane paused for ``owner`` or ``restart`` (the engine's
        wiring passes the incident procedure's ``resume``, which runs an owed canary first);
        without it the arbiter is resumed directly."""
        self.store = store or WorkStore(db, on_change=on_change)
        self.arbiter, self.build_request, self.apply = arbiter, build_request, apply
        self.runners = dict(runners or {})
        self.slots = {"gpu": gpu_depth, "cpu": cpu_slots}
        self.mid_call_cancel_kinds = mid_call_cancel_kinds
        self.resume_lane = resume_lane
        self._paused = start_paused
        self._pause_reason: str | None = pause_reason if start_paused else None
        self._closing = False
        self._tasks: dict[str, asyncio.Task[None]] = {}
        self._lane_of: dict[str, str] = {}
        self._wake = asyncio.Event()
        self._loop_task: asyncio.Task[None] | None = None
        if start_paused:
            self.store.pause_queued()

    # -- queue control (§6.9, §4.6 step 1) --------------------------------------------------

    @property
    def paused(self) -> bool:
        return self._paused

    @property
    def pause_reason(self) -> str | None:
        """Why the queue is paused (``restart``, ``owner``, ``quit`` ...), or None."""
        return self._pause_reason if self._paused else None

    def status(self) -> dict[str, Any]:
        return {"paused": self._paused, "pause_reason": self._pause_reason,
                "counts": self.store.counts(), "in_flight": sorted(self._tasks)}

    def pause(self, reason: str = "owner") -> None:
        """Stop admission: queued items wait (``lane_paused``); running items finish."""
        self._paused, self._pause_reason = True, reason
        self.store.pause_queued()
        if self.arbiter is not None and self.arbiter.paused is None:
            try:
                self.arbiter.pause("quit" if reason == "quit" else "owner")
            except ValueError:  # pragma: no cover
                pass
        self._wake.set()

    def resume(self) -> None:
        """The owner resumes the queue. A GPU lane paused by the owner, or for ``restart`` (work
        was queued when the engine started, §10.5.6), resumes with it; the incident procedure's
        pauses (a breaker, a failed canary, ...) are left for the lane's own resume."""
        if self._closing:
            return
        self._paused, self._pause_reason = False, None
        if self.arbiter is not None and self.arbiter.paused in ("owner", "restart"):
            if self.resume_lane is not None:
                self.resume_lane()
            else:
                self.arbiter.resume()
        self.store.resume_queued()
        self._wake.set()

    def enqueue(self, **fields: Any) -> dict[str, Any]:
        item = self.store.enqueue(**fields)
        if self._paused:
            item = self.store.wait(item["id"], WAIT_LANE_PAUSED)
        self._wake.set()
        return item

    def cancel(self, work_item_id: str) -> dict[str, Any]:
        """§6.9: never kills a host, and there is no watchdog (§8.17). A running item finishes at
        its segment boundary and its take is kept; an item still waiting inside the arbiter is
        withdrawn; kinds in ``mid_call_cancel_kinds`` get the engine's per-step hook."""
        item = self.store.request_cancel(work_item_id)
        if item["status"] == DISPATCHED and self.arbiter is not None and item["lane"] == "gpu":
            rid = item["req_id"]
            queued = {r.id for r in self.arbiter.waiting()}
            if rid in queued or item["kind"] in self.mid_call_cancel_kinds:
                self.arbiter.cancel(rid)
        self._wake.set()
        return item

    # -- the loop --------------------------------------------------------------------------

    def start(self) -> None:
        if self._loop_task is None:
            self._loop_task = asyncio.get_running_loop().create_task(self._loop())

    async def close(self) -> None:
        """Stop dispatching; running tasks are awaited, never cancelled (§4.6 step 2)."""
        self._closing = True
        self.pause("quit")
        if self._loop_task is not None:
            self._loop_task.cancel()
            await asyncio.gather(self._loop_task, return_exceptions=True)
        if self._tasks:
            await asyncio.gather(*self._tasks.values(), return_exceptions=True)

    async def shutdown(self, timeout: float = 10.0) -> None:
        """§4.6 steps 1-2 for the engine's quit: dispatch stops (the queue pauses with ``quit``)
        and the items running get up to ``timeout`` seconds to finish; nothing is cancelled. A
        GPU item whose request is still queued in the arbiter isn't waited for: the arbiter's
        close ends it and it goes back to ``queued``. Safe to call again (``stop_services``)."""
        if not self._closing:
            self._closing = True
            self.pause("quit")
        if self._loop_task is not None:
            self._loop_task.cancel()
            await asyncio.gather(self._loop_task, return_exceptions=True)
            self._loop_task = None
        queued: set[str] = set()
        if self.arbiter is not None:
            try:
                queued = {r.id for r in self.arbiter.waiting()}
            except Exception:  # noqa: BLE001 - unknown: wait for everything, bounded
                log.exception("The GPU queue couldn't be read at shutdown.")
        items = {i: self.store.get(i) for i in list(self._tasks)}
        wanted = [t for i, t in list(self._tasks.items())
                  if items.get(i) is None or req_id(items[i]) not in queued]
        if wanted:
            done, pending = await asyncio.wait(wanted, timeout=timeout)
            if pending:
                log.warning("%d work item(s) were still running %.0f s into the quit; they are "
                            "left to the next start's recovery.", len(pending), timeout)

    async def _loop(self) -> None:
        while True:
            self.tick()
            self._wake.clear()
            try:
                await asyncio.wait_for(self._wake.wait(), timeout=1.0)
            except asyncio.TimeoutError:
                pass

    def _running(self, lane: str) -> int:
        return sum(1 for i in self._tasks if self._lane_of.get(i) == lane)

    def tick(self) -> list[dict[str, Any]]:
        """Dispatch what can be dispatched now; returns the items dispatched."""
        if self._closing:
            return []
        self.store.release_backoff()
        sent: list[dict[str, Any]] = []
        if self._paused:
            return sent
        for lane, slots in self.slots.items():
            if lane == "gpu" and (self.arbiter is None or self.build_request is None):
                continue
            if lane != "gpu" and lane not in self.runners:
                continue
            free = slots - self._running(lane)
            while free > 0:
                cands = self.store.runnable(lane, 1)
                if not cands:
                    break
                item = cands[0]
                if not self._due(item):
                    self.store.wait(item["id"], WAIT_BACKOFF)
                    continue
                item = self.store.dispatch(item["id"])
                task = asyncio.get_running_loop().create_task(self._run(item))
                self._lane_of[item["id"]] = lane
                self._tasks[item["id"]] = task
                task.add_done_callback(lambda _t, i=item["id"]: self._done(i))
                sent.append(item)
                free -= 1
        return sent

    @staticmethod
    def _due(item: Mapping[str, Any]) -> bool:
        nb = item.get("not_before_at")
        return nb is None or nb <= now_iso()

    def _done(self, item_id: str) -> None:
        self._tasks.pop(item_id, None)
        self._lane_of.pop(item_id, None)
        self._wake.set()

    async def _run(self, item: dict[str, Any]) -> None:
        n = item["dispatch_n"]
        try:
            if item["lane"] == "gpu":
                await self._run_gpu(item)
            else:
                result = await self.runners[item["lane"]](item)
                self._finish(item, result)
        except WorkError as e:
            self._settle(item, lambda: self.store.fail(item["id"], e.code, e.message, dispatch_n=n))
        except arb.GpuRefused as e:
            if self._closing and e.code == "shutting_down":
                self._settle(item, lambda: self.store.undispatch(item["id"], dispatch_n=n))
                return
            self._settle(item, lambda: self.store.fail(item["id"], e.code, str(e), dispatch_n=n))
        except Exception as e:
            log.exception("work item %s crashed in the scheduler", item["id"])
            self._settle(item, lambda: self.store.fail(
                item["id"], "internal_error", f"{type(e).__name__}: {e}"[:300], dispatch_n=n))

    def _settle(self, item: dict[str, Any], move: Callable[[], Any]) -> None:
        try:
            move()
        except TransitionError:
            pass  # already moved (a requeue or a cancel got there first)

    def _finish(self, item: dict[str, Any], result: Mapping[str, Any] | None) -> None:
        try:
            self.store.finish(item["id"], result, dispatch_n=item["dispatch_n"])
        except TransitionError:
            # The result's application (§12.7) made it ``done`` in its own transaction: only the
            # event is left, and it comes after the ``take`` event (§6.9).
            now = self.store.get(item["id"])
            if now is not None and now["status"] == DONE and now["dispatch_n"] == item["dispatch_n"]:
                self.store.announce(item["id"])

    async def _run_gpu(self, item: dict[str, Any]) -> None:
        assert self.arbiter is not None and self.build_request is not None
        n = item["dispatch_n"]
        request = self.build_request(item)
        result = await self.arbiter.run(request)
        out = result.outcome
        if out.incident:
            return        # §10.9: the procedure requeues or quarantines it; never failed here
        if result.ok:
            applied = await self.apply(item, result) if self.apply else dict(out.event or {})
            self._finish(item, applied)
        elif out.kind == "cancelled":
            current = self.store.get(item["id"])
            if current and current["cancel_requested_at"]:
                self._settle(item, lambda: self.store.mark_cancelled(item["id"], dispatch_n=n))
            elif self._closing and result.cancelled_at == "queued":
                # The engine is quitting and the command was never sent: it stays queued (§4.6).
                self._settle(item, lambda: self.store.undispatch(item["id"], dispatch_n=n))
            else:
                self._settle(item, lambda: self.store.fail(
                    item["id"], "cancelled_by_engine", "The engine withdrew the request.",
                    dispatch_n=n))
        else:
            self._settle(item, lambda: self.store.fail(
                item["id"], out.code or "host_error", (out.message or "The host failed.")[:300],
                dispatch_n=n))

    async def idle(self, timeout: float = 5.0) -> None:
        """Wait until nothing is in flight (tests)."""
        if self._tasks:
            await asyncio.wait_for(asyncio.gather(*list(self._tasks.values())), timeout)


# -- the flow of one line (SPEC §6.9, §16.1, §15.8-§15.9) --------------------------------------

class LineError(SchedulerError):
    """A line the engine refuses to perform (§6.9's table). ``code`` is the route's error code and
    ``details`` its ``details`` object."""

    def __init__(self, code: str, message: str, **details: Any) -> None:
        super().__init__(message)
        self.code = code
        self.details = details


#: §16.1: ``nq_placement`` ``cpu`` runs the check on the CPU lane, ``gpu`` on the GPU lane.
CHECK_LANES: Final = {"cpu": "cpu", "gpu": "gpu"}
JUDGE_MODEL: Final = "faster-whisper-large-v3"
_PLACEMENT_KEY: Final = {"cpu": "cpu_int8", "gpu": "gpu_fp16"}


class Flow:
    """Perform a line, make its take, check it, and record the verdict (§6.9).

    ``perform_line`` writes the line and its ``generate`` item in one transaction. The scheduler
    built by :meth:`build_scheduler` asks the flow for the GPU command (:meth:`build_request`),
    hands it the host's result (:meth:`apply`: the take writer for a ``generate``, the NQ gate
    for a GPU ``check``) and runs the CPU ``check`` (:meth:`run_check`). Events go to
    ``publish(kind, payload)``: ``take`` once the take exists (before the item's ``done``), and
    ``take`` again when the verdict lands.
    """

    def __init__(self, db: Database, lib: Any, paths: Any, *, pool: Any, fake: bool = True,
                 publish: Callable[[str, dict[str, Any]], None] | None = None,
                 nq_placement: str = "cpu", judge_model: str = JUDGE_MODEL,
                 writer: Any = None, **writer_options: Any) -> None:
        if nq_placement not in CHECK_LANES:
            raise ValueError(f"nq_placement must be one of {sorted(CHECK_LANES)}, not {nq_placement!r}")
        from . import takes            # takes imports this module (WorkError)
        self.db, self.lib, self.paths, self.pool = db, lib, paths, pool
        self.fake, self.nq_placement, self.judge_model = fake, nq_placement, judge_model
        self._publish = publish
        self.writer = writer or takes.TakeWriter(
            db, lib, tmp_dir=paths.tmp_dir, publish=self._take_created, **writer_options)
        self.scheduler: Scheduler | None = None

    # -- wiring ----------------------------------------------------------------------------

    def build_scheduler(self, arbiter: arb.GpuArbiter, *, on_change: Callable[[dict[str, Any]], None]
                        | None = None, start_paused: bool = False, **options: Any) -> "Scheduler":
        """The scheduler with this flow's request builder, applier and CPU runner. With the GPU
        placement no CPU runner exists, so a check made at the CPU lane waits to be moved."""
        runners = {"cpu": self.run_check} if self.nq_placement == "cpu" else {}
        self.scheduler = Scheduler(self.db, arbiter=arbiter, build_request=self.build_request,
                                   apply=self.apply, runners=runners, on_change=on_change,
                                   start_paused=start_paused, **options)
        return self.scheduler

    def publish(self, kind: str, payload: dict[str, Any]) -> None:
        if self._publish is not None:
            try:
                self._publish(kind, payload)
            except Exception:
                log.exception("publishing %s failed", kind)

    # -- performing a line (§6.9) ---------------------------------------------------------

    def perform_line(self, *, text: str, engine_key: str = "chatterbox", model_key: str | None = None,
                     voice: Mapping[str, Any] | None = None, params: Mapping[str, Any] | None = None,
                     seed: int | None = None, origin: str = "booth",
                     priority: str = arb.INTERACTIVE) -> tuple[dict[str, Any], dict[str, Any]]:
        """Refuse a bad line, or write the Booth line and its ``generate`` item in one transaction.
        Returns ``(segment row, work item)``. Fault tokens stay in the stored text as typed (§0
        rule 5) and are removed wherever the text is read for speaking (§9.5.1)."""
        from . import faults, records, registry, seeds
        assert self.scheduler is not None, "build_scheduler first"
        typed = unicodedata.normalize("NFC", text)
        try:
            clean, _ = faults.strip_faults(typed)
        except faults.FaultError as exc:
            raise LineError("bad_request", str(exc), field="text") from None
        if not self.fake and faults.has_fault_token(typed):
            raise LineError("bad_request", "Fault tokens work only in fake mode.", field="text")
        if not clean.strip():
            raise LineError("bad_request", "The text has nothing to say.", field="text")
        try:
            model = registry.get_model(model_key or _default_model(engine_key))
        except registry.ParamError as exc:
            raise LineError("bad_request", str(exc), field="model_key") from None
        if model.engine != engine_key or model.task != "tts":
            raise LineError("bad_request", f"{model.model_key} is not a model of {engine_key}.",
                            field="model_key")
        if model.lab_only:                                                    # §15.9
            raise LineError("bad_request", f"{model.model_key} is for the Lab only.",
                            field="model_key")
        limit = registry.capability_facts(model.model_key).get("safe_chars", model.max_chars)
        if len(clean) > limit:                                                # §15.8
            raise LineError("text_too_long", f"The text is {len(clean)} characters; "
                            f"{model.model_key} takes at most {limit}.", field="text",
                            limit_chars=limit)
        voice = dict(voice or {})
        if set(voice) != {"preset"} or voice["preset"] != "default":
            raise LineError("bad_request", "M0 has one voice: {\"preset\": \"default\"}.", field="voice")
        given = {} if params is None else dict(params)
        try:
            if "seed" in given:
                raise registry.ParamError("the seed goes in the seed field", "params")
            model.validate_params(given)
        except registry.ParamError as exc:
            code = "param_not_supported" if "unknown param" in str(exc) else "bad_request"
            raise LineError(code, str(exc), field="params", param=exc.key) from None
        if seed is not None and (isinstance(seed, bool) or not isinstance(seed, int)
                                 or not seeds.SEED_MIN <= seed <= seeds.SEED_MAX):
            raise LineError("bad_request", "seed is an integer in the engine's seed range.",
                            field="seed")

        project_id, chapter_id = records.ensure_booth(self.db)
        sid, when = new_id("s"), now_iso()
        with self.scheduler.store.batch() as cx:
            if seed is None:       # §15.5: the scheduled seed, attempt 1 of this line
                seed = seeds.seed_for(records.project_base_seed(self.db, project_id), sid, 1, model.seed)
            pos = cx.execute("SELECT COALESCE(MAX(position), 0) + 1 FROM segments WHERE chapter_id = ?",
                             (chapter_id,)).fetchone()[0]
            cx.execute("INSERT INTO segments (id, chapter_id, position, created_at, updated_at)"
                       " VALUES (?,?,?,?,?)", (sid, chapter_id, pos, when, when))
            cx.execute("INSERT INTO segment_texts (segment_id, text_rev, manuscript_text, spoken_text,"
                       " spoken_sha256, reason, created_at) VALUES (?,?,?,?,?,?,?)",
                       (sid, 1, typed, clean, hashlib.sha256(clean.encode()).hexdigest(), "new", when))
            item = self.scheduler.enqueue(
                kind="generate", lane="gpu", origin=origin, reason="perform", priority=priority,
                project_id=project_id, chapter_id=chapter_id, segment_id=sid, engine_key=engine_key,
                model_key=model.model_key, host_key=model.engine, text_rev=1, attempt=1, seed=seed,
                params_json=canonical_json(given))
        segment = dict(self.db.read("SELECT * FROM segments WHERE id = ?", (sid,))[0])
        return segment, self.scheduler.store.require(item["id"])

    # -- the GPU command (§6.9, §9.5.2, §16.1) ------------------------------------------------

    def build_request(self, item: dict[str, Any]) -> arb.GpuRequest:
        if item["kind"] == "check":
            return self._check_request(item)
        from . import faults, registry
        rid = req_id(item)
        manuscript, spoken, language = self._text_of(item)
        placed: list[dict[str, Any]] = []
        if self.fake:
            _, found = faults.strip_faults(manuscript)
            by_stage = faults.place_faults(found, model_loaded=True)
            placed = by_stage["load"] + by_stage["generate"]
        command: dict[str, Any] = {
            "cmd": "tts.generate", "model_key": item["model_key"], "voice_key": None,
            "text": spoken, "language": language, "seed": item["seed"],
            "params": json.loads(item["params_json"] or "{}"),
            "out_wav": str(self.paths.tmp_dir / f"{rid.replace(':', '-')}.wav")}
        if placed:
            command["fault"] = placed
        model = registry.get_model(item["model_key"])
        return arb.GpuRequest(id=rid, host=model.engine, command=command,
                              priority=item["priority_class"], work_item_id=item["id"],
                              chapter_id=item["chapter_id"])

    def _text_of(self, item: Mapping[str, Any]) -> tuple[str, str, str]:
        rows = self.db.read(
            "SELECT t.manuscript_text, t.spoken_text, p.language FROM segment_texts t"
            " JOIN segments s ON s.id = t.segment_id JOIN chapters c ON c.id = s.chapter_id"
            " JOIN projects p ON p.id = c.project_id WHERE t.segment_id = ? AND t.text_rev = ?",
            (item["segment_id"], item["text_rev"]))
        if not rows:
            raise WorkError("internal_error", "the item's text revision does not exist")
        return rows[0]["manuscript_text"], rows[0]["spoken_text"], rows[0]["language"]

    def _take_of(self, item: Mapping[str, Any]) -> sqlite3.Row:
        rows = self.db.read("SELECT * FROM takes WHERE id = ?", (item["take_id"],))
        if not rows:
            raise WorkError("internal_error", "the check's take does not exist")
        return rows[0]

    def _check_command(self, item: Mapping[str, Any], take: sqlite3.Row) -> dict[str, Any]:
        rid = req_id(item)
        language = (self.db.read("SELECT language FROM projects WHERE id = ?",
                                 (item["project_id"],)) or [{"language": "en"}])[0]["language"]
        return {"cmd": "asr.transcribe", "model_key": self.judge_model,
                "audio": str(self.lib.resolve(take["path"])), "language": language.split("-")[0],
                "out_json": str(self.paths.tmp_dir / f"{rid.replace(':', '-')}.json")}

    def _check_request(self, item: dict[str, Any]) -> arb.GpuRequest:
        command = self._check_command(item, self._take_of(item))
        return arb.GpuRequest(id=req_id(item), host="nq", command=command,
                              priority=item["priority_class"], work_item_id=item["id"],
                              chapter_id=item["chapter_id"])

    # -- applying a result --------------------------------------------------------------------

    async def apply(self, item: dict[str, Any], result: "arb.GpuResult") -> Mapping[str, Any] | None:
        """``Scheduler.apply``: a ``generate`` result becomes a take; a GPU ``check`` result a
        verdict."""
        if item["kind"] == "check":
            return await self._record_check(item, result.outcome.event or {}, None)
        out = await self.writer.apply(item, result, context=self._context)
        if self.nq_placement == "gpu":
            # §16.1: the take writer queues the check at the CPU lane; the GPU placement moves it
            # (no CPU runner exists in this flow, so nothing dispatched it meanwhile).
            with self.db.write() as cx:
                cx.execute("UPDATE work_items SET lane = 'gpu', updated_at = ? WHERE parent_item_id = ?"
                           " AND kind = 'check' AND status = 'queued' AND lane = 'cpu'",
                           (now_iso(), item["id"]))
        if self.scheduler is not None:        # the items the take brought (check, mirror)
            for r in self.db.read("SELECT id FROM work_items WHERE parent_item_id = ? ORDER BY seq",
                                  (item["id"],)):
                self.scheduler.store.announce(r["id"])
        return out

    def _context(self, item: Mapping[str, Any], result: Any) -> dict[str, Any]:
        from . import faults, registry
        model = registry.get_model(item["model_key"])
        manuscript, spoken, _ = self._text_of(item)
        injected = faults.strip_faults(manuscript)[1] if self.fake else []
        expected = {"model_key": model.model_key, "sample_rate": model.sample_rate,
                    "model_rev": registry.FAKE_MODEL_REV if self.fake else model.model_rev}
        client = self.pool.client(item["host_key"])
        return {"ready": dict(client.ready_info or {}), "expected": expected, "sent_text": spoken,
                "fault": injected or None}

    _STATE_RANK: Final = {"pass": 0, "listen": 1, "retry": 2, "not_run": 3}

    def _rank(self, cx: sqlite3.Connection, take_id: str) -> tuple[int, float]:
        row = cx.execute("SELECT t.nq_state, json_extract(c.components_json, '$.wer') AS wer"
                         " FROM takes t LEFT JOIN nq_checks c ON c.id = t.nq_check_id WHERE t.id = ?",
                         (take_id,)).fetchone()
        return self._STATE_RANK.get(row["nq_state"], 3), 1.0 if row["wer"] is None else float(row["wer"])

    def _circle_best(self, take_id: str) -> bool:
        """§12.7 item 4, M0's best-take rule (PLAN §10 item 2): a take of the line's current text
        is circled when the line has none, or when it ranks strictly better (its verdict, then its
        word error rate); a worse later attempt never replaces a better one, and the owner's circle
        is never taken. Returns whether this take is now circled."""
        with self.db.write() as cx:
            t = cx.execute("SELECT t.segment_id, t.text_rev, s.text_rev AS cur, s.circled_take_id,"
                           " s.circled_by FROM takes t JOIN segments s ON s.id = t.segment_id"
                           " WHERE t.id = ?", (take_id,)).fetchone()
            if t is None or t["text_rev"] != t["cur"] or t["circled_by"] == "owner":
                return False
            old = t["circled_take_id"]
            if old == take_id:
                return True
            if old is not None:
                old_text_rev = cx.execute("SELECT text_rev FROM takes WHERE id = ?", (old,)).fetchone()
                if old_text_rev["text_rev"] == t["cur"] and \
                        self._rank(cx, take_id) >= self._rank(cx, old):
                    return False
            state = cx.execute("SELECT nq_state FROM takes WHERE id = ?", (take_id,)).fetchone()[0]
            when = now_iso()
            cx.execute("UPDATE segments SET circled_take_id = ?, circled_by = 'nq', circled_reason = ?,"
                       " circled_at = ?, updated_at = ? WHERE id = ?",
                       (take_id, f"best take by NQ gate v0: {state}", when, when, t["segment_id"]))
            states.recompute_segment_state_cx(cx, t["segment_id"])
            return True

    def _take_created(self, event: Mapping[str, Any]) -> None:
        """The writer's after-commit hook: the ``take`` event, before the item's ``done`` (§6.9)."""
        self.publish("take", self._take_event(event["take_id"]))

    def _take_event(self, take_id: str) -> dict[str, Any]:
        t = self.db.read("SELECT t.id, t.segment_id, t.nq_state, t.nq_score, t.nq_check_id,"
                         " s.circled_take_id FROM takes t JOIN segments s ON s.id = t.segment_id WHERE t.id = ?",
                         (take_id,))[0]
        return {"take_id": t["id"], "segment_id": t["segment_id"], "nq_state": t["nq_state"],
                "nq_score": t["nq_score"], "nq_check_id": t["nq_check_id"],
                "circled": t["circled_take_id"] == t["id"]}

    # -- the check (§16) ----------------------------------------------------------------------

    async def run_check(self, item: dict[str, Any]) -> Mapping[str, Any] | None:
        """The ``cpu`` lane's runner: transcribe the take on the CPU NQ worker and record the
        verdict. A worker failure is a ``not_run`` check, not a failed item (§16.5)."""
        from . import worker_client as wc
        take = self._take_of(item)
        command = self._check_command(item, take)
        client = self.pool.cpu_nq()
        started = now_iso()
        try:
            if self.judge_model not in client.loaded:
                await client.load(self.judge_model)
            done = await client.transcribe({**command, "req_id": req_id(item)})
        except wc.WorkerError as exc:
            return await self._record_check(item, None, (exc.code, str(exc)), started=started,
                                            ready=client.ready_info)
        except wc.Cancelled as exc:
            raise WorkError("cancelled", str(exc)) from None
        return await self._record_check(item, done, None, started=started, ready=client.ready_info)

    async def _record_check(self, item: Mapping[str, Any], done: Mapping[str, Any] | None,
                            error: tuple[str, str] | None, *, started: str | None = None,
                            ready: Mapping[str, Any] | None = None) -> Mapping[str, Any] | None:
        from . import nq
        doc: dict[str, Any] | None = None
        if error is None and done is not None:
            try:
                doc = _read_result_file(done)
            except ValueError as exc:
                error = ("bad_output", str(exc))
        finished = now_iso()
        ready = dict(ready or {})
        judge = None
        if doc is None:
            placement = _PLACEMENT_KEY[self.nq_placement]
            reported = (ready.get("judges") or {}).get(self.judge_model)
            judge = (nq.fake_judge(self.judge_model) if self.fake else
                     nq.judge_from_report(reported) if reported else
                     nq.no_judge(self.judge_model, placement))
        res = await asyncio.to_thread(
            nq.check_take, self.db, self.lib, item["take_id"], result=doc, error=error, judge=judge,
            started_at=started or item.get("started_at"), finished_at=finished,
            env_lock_sha256=ready.get("env_lock_sha256"), work_item_id=item["id"],
            dispatch_n=item["dispatch_n"])
        if res.stored:
            await asyncio.to_thread(self._circle_best, item["take_id"])
            self.publish("take", self._take_event(item["take_id"]))
        return {"check_id": res.check_id, "outcome": res.outcome, "state": res.verdict.state}


def _default_model(engine_key: str) -> str:
    return {"chatterbox": "chatterbox-en"}.get(engine_key, engine_key)


def _read_result_file(done: Mapping[str, Any]) -> dict[str, Any]:
    """An ``asr.transcribe`` result document: read, verified against ``out_json_sha256``, and
    deleted (§8.7.5). ``ValueError`` when it can't be trusted."""
    path = Path(str(done.get("out_json") or ""))
    try:
        data = path.read_bytes()
    except OSError as exc:
        raise ValueError(f"the result file can't be read: {exc}") from None
    finally:
        path.unlink(missing_ok=True)
    if hashlib.sha256(data).hexdigest() != done.get("out_json_sha256"):
        raise ValueError("the result file doesn't match its sha256")
    try:
        doc = json.loads(data)
    except ValueError:
        raise ValueError("the result file isn't JSON") from None
    if not isinstance(doc, dict):
        raise ValueError("the result file isn't an object")
    return doc
