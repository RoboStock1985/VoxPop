"""The GPU stack, the flow and the scheduler's events in the live engine (unit ``engine-wiring``;
SPEC §4.5 steps 13-14, §4.6, §6.9, §7.2-§7.3, §8.13, §10.6.1, §10.9.9).

``build(...)`` runs at start-up step 13, before the engine listens and outside the event loop:

* the lease client and its start-up checks (§10.2.2), and whether the sister app shares the lock
  file (§10.8.7);
* the readings, fake under ``--fake`` (§9.6), shared by admission, the settle, the guard and the
  evidence trail through one ``DeviceHistory`` (settle's "before" readings) that also keeps the
  last good reading for the statuses;
* the evidence trail (§10.10: kernel log, rolling record, lease log, incident notes, notices and
  alerts) and the version record (§10.10.5);
* the foreign-GPU guard (§10.8; a fake engine's idle baseline is the fake card's, see the errata)
  and admission (§10.7.3) with budgets from the registry;
* ``host_pool.wire_gpu``: the pool (one client per host, Tier 1), the arbiter, the incident
  procedure with its canary, the sleep watch and the engine's lease port;
* the work store, and the ``Flow`` over the pool with its scheduler (the queue starts paused).

Nothing starts there: no host, no CUDA context, no thread, no task. ``GpuWiring.start()`` runs on
the serving loop before ``VP_READY``: the trail's threads, ``procedure.at_start`` (§10.9.9), the
stack, the scheduler, the sweep's leftovers (§10.4.8) and the publisher. ``GpuWiring.shutdown()``
(from ``Engine.stop_services``) stops the publisher and the trail; the drain in ``__main__``
closes the stack (§4.6 step 4).

The events (§7.2-§7.4):

* ``work_item``, with the WorkItemView, for every change of an ``interactive`` item;
* ``segments.delta`` for every change of a line's items or takes (state, takes, verdict, circled
  take), on ``booth`` for a Booth line (the bus serves ``segment:<id>`` subscribers from it) and
  ``chapter:<id>`` otherwise;
* ``take``, with the TakeView, when a take is made and when its NQ verdict lands;
* ``work_item.progress`` for an interactive item's own GPU section: while it waits for the lease
  (``wait.reason`` ``waiting_lease``, with the holder) and when the lease is acquired (``wait``
  null, ``progress`` 0). That one is §9.10 step 2's "lease acquired";
* ``gpu`` and ``work.summary``, coalesced: on lane, lease, section, host and queue changes, and
  ``gpu`` at least every 2 s while a host is alive or the lane is busy;
* the stack's notices through the notice board, which keeps the alerts for the admin status.
"""
from __future__ import annotations

import asyncio
import json
import logging
import sqlite3
import time
from collections.abc import Mapping
from typing import Any, Final

from . import admission as adm
from . import arbiter as arb
from . import evidence as ev
from . import fake_device, foreign_apps, gpu, helpers, lifecycle, registry, settings, views
from . import guard as gd
from . import host_pool as hp
from . import incidents as inc
from . import lease as ls
from . import scheduler as sch

log = logging.getLogger(__name__)

TICK_S: Final = 0.25              # the publisher's pace (the bus throttles to 500 ms anyway)
GPU_BUSY_EVERY_S: Final = 2.0     # §7.3: `gpu` at least this often while a host is alive or busy
LEFTOVERS_POLL_S: Final = 1.0     # §10.4.8: the sweep's leftovers are polled about every second
WAITING_LEASE: Final = "waiting_lease"
VERSIONS_SETTING: Final = "gpu.versions"
_IDLE_LANES: Final = frozenset({"idle", "paused", "wedged"})

# How a section record (the arbiter's or the pool's teardown) ends in the lease log (§10.10.4).
_LOG_OUTCOMES: Final[Mapping[str, str]] = {
    "done": "released", "error": "released", "exit": "incident", "cancelled": "cancelled",
    "stopped": "cancelled", arb.WAITING_CARD: "released", arb.WAITING_MEMORY: "released",
    "withdrawn": "withdrawn", "left_running": "hung", hp.STUCK: "incident",
    inc.SETTLE_FAILED: "incident", hp.HUNG_STOPPED: "incident"}


# ---------------------------------------------------------------------------
# Small pieces
# ---------------------------------------------------------------------------

class LastReading:
    """A ``DeviceMemory`` that keeps its last good reading and when it was taken: the GPU and
    admin statuses show it without querying the card (§6.6: the admin status never waits)."""

    def __init__(self, device: Any) -> None:
        self.device = device
        self.last: dict[str, Any] | None = None
        self.at: float | None = None

    def read(self) -> Any:
        reading = self.device.read()
        if isinstance(reading, Mapping):
            self.last, self.at = dict(reading), time.time()
        return reading

    def versions(self) -> Any:
        return self.device.versions()


class GuardPort:
    """The arbiter's guard (``arbiter.GuardPort``): ``run`` is the guard's; the lease status's
    sharing field (§10.8.7) is the last one known. ``guard.Guard`` holds its lock for the ~4 s of
    a run, and the GPU status is built on the event loop, which must never wait for it."""

    def __init__(self, guard: gd.Guard) -> None:
        self.guard = guard
        self._fields: dict[str, str] = {foreign_apps.SHARING_FIELD: "not_measurable"}

    def run(self, trigger: str = gd.TRIGGER_CONTEXT, *, previous_holder: str | None = None,
            voxpop_mb: int = 0) -> gd.GuardResult:
        try:
            return self.guard.run(trigger, previous_holder=previous_holder, voxpop_mb=voxpop_mb)
        finally:
            self._refresh()

    def check_sharing(self) -> str:
        try:
            return self.guard.check_sharing()
        finally:
            self._refresh()

    def lease_status_fields(self) -> dict[str, str]:
        return dict(self._fields)

    def _refresh(self) -> None:
        try:
            self._fields = dict(self.guard.lease_status_fields())
        except Exception:  # noqa: BLE001 - the last known value stays
            log.exception("The lease-sharing state couldn't be read.")


def fake_baseline(clock: Any) -> dict[str, Any]:
    """A fake engine's idle baseline (§10.8.3 over §9.6): the fake card as it starts, empty and
    idle, on the fixed driver ``fake``. A fault test that scripts ``foreign_used_mb`` or
    ``windows_util_pct`` then reads as another app's memory or activity."""
    return {"measured_at": views.instant(clock.time()), "used_mb": 0, "util_p95_pct": 0,
            "driver_version": fake_device.FAKE_VERSION}


def stored_setting(db: Any, key: str) -> Any:
    """A stored value of the ``settings`` table read as is (for the internal keys ``gpu.*``,
    which ``settings.get_settings`` doesn't list); None when absent or not JSON."""
    try:
        rows = db.read("SELECT value_json FROM settings WHERE key = ?", (key,))
        return json.loads(rows[0]["value_json"]) if rows else None
    except (ValueError, sqlite3.Error):
        return None


def segment_delta(db: Any, segment: Mapping[str, Any]) -> tuple[str, dict[str, Any]]:
    """``(topic, SegmentDelta)`` for a ``segments`` row (§7.3): ``booth`` for a Booth line, else
    its chapter's topic."""
    v = views.segment_view(db, segment)
    topic = "booth" if v["space"] == "booth" else f"chapter:{v['chapter_id']}"
    return topic, {"id": v["id"], "state": v["state"], "circled_take_id": v["circled_take_id"],
                   "nq_verdict": v["nq_verdict"], "attempts": v["attempts"],
                   "take_count": v["take_count"], "last_error": v["last_error"],
                   "text_rev": v["text_rev"], "updated_at": v["updated_at"]}


def holder_view(holder: Mapping[str, Any] | None) -> dict[str, Any] | None:
    """§10.3.8's holder as GpuStatus's lease holder (§6.16): ``{app, pid, host_key, purpose,
    since}``."""
    if not isinstance(holder, Mapping):
        return None
    pid = holder.get("pid")
    return {"app": holder.get("app"), "pid": pid if isinstance(pid, int) else None,
            "host_key": holder.get("host", holder.get("host_key")),
            "purpose": holder.get("purpose"), "since": views.instant(holder.get("since"))}


def lease_log_fields(record: Mapping[str, Any], *, hung: bool = False) -> dict[str, Any]:
    """``LeaseLog.section``'s arguments from a section record: the arbiter's (one command) or the
    pool's (a teardown, ``cmd`` ``teardown``)."""
    wait = record.get("wait") or {}
    req_id = record.get("req_id")
    cmd = str(record.get("cmd") or "unknown")
    purpose = cmd
    if (record.get("priority") == arb.RECOVERY
            and not str(req_id or "").startswith(arb.LIFECYCLE_PREFIX)):
        purpose = arb.CANARY_PURPOSE
    guard = record.get("guard_verdict")
    outcome = "hung" if hung else _LOG_OUTCOMES.get(str(record.get("outcome")), "released")
    held = record.get("held_s")
    return {"host": str(record.get("host") or ""), "purpose": purpose, "req_id": req_id,
            "wait_s": float(wait.get("wait_s") or 0.0),
            "hold_s": float(held) if isinstance(held, (int, float)) else None,
            "guard": guard if guard in ev.LEASE_GUARDS else "skipped", "outcome": outcome,
            "work_item_id": record.get("work_item_id"),
            "yield_s": float(wait.get("yield_s") or 0.0),
            "foreign_holders": list(wait.get("foreign_holders") or ()),
            "proceeded_unproven": list(record.get("proceeded_unproven") or ()),
            "admission": record.get("admission"), "settle": record.get("settle")}


# ---------------------------------------------------------------------------
# The wiring
# ---------------------------------------------------------------------------

class GpuWiring:
    """What ``build`` made, the hooks between it and the event bus, and its life cycle (see the
    module docstring). ``parts()`` is what goes into ``engine.parts``."""

    def __init__(self, paths: Any, db: Any, lib: Any, bus: Any, *, fake: bool,
                 scale: float) -> None:
        self.paths, self.db, self.lib, self.bus = paths, db, lib, bus
        self.fake, self.scale = fake, scale
        self.engine: Any = None
        self.live = False                # events are published once the engine serves
        self.checks: dict[str, Any] = {}
        self.leftovers = lifecycle.Leftovers(())
        self.queued_at_start = False
        self.lease_problem: ls.LeaseProblem | None = None
        self.versions_record: dict[str, Any] | None = None
        self.version_changes: list[dict[str, str]] = []
        self.start_check: inc.StartCheck | None = None
        self._gpu_dirty = True
        self._summary_dirty = True
        self._last_gpu = 0.0
        self._chip_key: tuple[str, ...] | None = None
        self._tasks: list[asyncio.Task[None]] = []
        self._trail_started = False
        self._started = False
        # Set by ``build``.
        self.lease: ls.LeaseClient
        self.readings: gpu.GpuReadings
        self.device: LastReading
        self.history: inc.DeviceHistory
        self.board: ev.NoticeBoard
        self.trail: ev.EvidenceTrail
        self.guard: GuardPort
        self.windows_memory: adm.WindowsMemory
        self.store: sch.WorkStore
        self.stack: hp.GpuStack
        self.flow: sch.Flow
        self.scheduler: sch.Scheduler

    # -- engine.parts ------------------------------------------------------------------------

    def parts(self) -> dict[str, Any]:
        """The parts for ``engine.parts`` (routes-admin, routes-gpu, routes-booth, the drain)."""
        return {"gpu_wiring": self, "flow": self.flow, "scheduler": self.scheduler,
                "gpu_stack": self.stack, "arbiter": self.stack.arbiter,
                "sleep_watch": self.stack.sleep, "windows_memory": self.windows_memory,
                "guard": self.guard, "notice_board": self.board,
                "gpu_status": self.gpu_status, "unload_idle": self.unload_idle,
                "gpu_device": self.device_status, "kernel_log": self.kernel_log_state,
                "admin_gpu": self.admin_gpu, "admin_alerts": self.board.alerts}

    def attach(self, engine: Any) -> None:
        """Know the engine (the GPU status and the work summary are its routes' views), and
        follow the ``settings`` events: a new ``idle_unload_s`` reaches the pool."""
        self.engine = engine
        inner = self.bus.publish

        def watching(event: str, data: dict[str, Any]) -> Any:
            if event == "settings":
                self._settings_changed(data.get("settings"))
            return inner(event, data)
        self.bus.publish = watching

    def _settings_changed(self, new: Any) -> None:
        if not isinstance(new, Mapping):
            return
        value = new.get("idle_unload_s")
        pool = self.stack.pool
        try:
            if isinstance(value, (int, float)) and abs(value * pool.scale - pool.idle_unload_s) > 1e-6:
                pool.set_idle_unload_s(value)
                log.info("Idle unload is now %s s.", value)
        except Exception:  # noqa: BLE001
            log.exception("The idle unload setting couldn't be applied.")

    # -- life cycle --------------------------------------------------------------------------

    async def start(self) -> None:
        """On the serving loop, before ``VP_READY``: the trail's threads (and the kernel log's
        check), §10.9.9's start decision, the stack, the scheduler, the leftovers' poll and the
        publisher. Nothing puts work on the GPU: the queue is paused."""
        if self._started:
            return
        self._started = True
        self.live = True
        try:
            status = await asyncio.to_thread(self.trail.start)
            self._trail_started = True
        except Exception as exc:  # noqa: BLE001 - the trail is evidence, never fatal
            log.exception("The evidence trail didn't start.")
            status = f"unavailable: {type(exc).__name__}"
        self.checks["kernel_log"] = ({"state": "ok", "reason": None} if status == "available"
                                     else {"state": "failed", "reason": status})
        now = time.time()
        rows = await asyncio.to_thread(inc.start_rows, self.db, now, scale=self.scale)
        wedged_at = inc.DbWedgeMarker(self.db).get()
        check = inc.start_check(now=now, queued_work=self.queued_at_start, wedged_at=wedged_at,
                                versions_changed=bool(self.version_changes),
                                lease_problem=self.lease_problem is not None, rows=rows,
                                notes_dir=self.trail.notes.dir if self.trail.notes else None,
                                scale=self.scale)
        self.start_check = check
        procedure = self.stack.procedure
        try:
            procedure.at_start(check, rows)
        except Exception:  # noqa: BLE001 - a GPU-side start problem pauses the lane, never the engine
            log.exception("The GPU lane's start decision failed; the lane starts paused, and a "
                          "test line runs before the first GPU work.")
            procedure.owe_canary()
            self.stack.arbiter.pause("owner")
        if self.lease_problem is not None:
            self.board.notify("gpu_paused", "warn", self.lease_problem.notice)
        if self.version_changes:
            self.board.notify("gpu_paused", "warn", ev.versions_notice(self.version_changes))
        if check.reasons:
            log.info("The GPU lane starts paused (%s)%s.", ", ".join(check.reasons),
                     "; a test line runs first" if check.canary_owed else "")
        self.stack.start()
        for item in self.leftovers.wedged:
            self._wedge_leftover(item)
        self.scheduler.start()
        loop = asyncio.get_running_loop()
        self._tasks = [loop.create_task(self._publisher(), name="vp-publish")]
        if self.leftovers.running:
            self._tasks.append(loop.create_task(self._poll_leftovers(), name="vp-leftovers"))

    async def shutdown(self) -> None:
        """``Engine.stop_services``: the publisher and the leftovers' poll end, then the trail's
        threads. The stack itself is closed by the drain (§4.6 step 4)."""
        tasks, self._tasks = self._tasks, []
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
        if self._trail_started:
            self._trail_started = False
            try:
                await asyncio.to_thread(self.trail.stop)
            except Exception:  # noqa: BLE001
                log.exception("The evidence trail didn't stop cleanly.")
        self.live = False

    # -- parts' callables --------------------------------------------------------------------

    def gpu_status(self) -> dict[str, Any]:
        """§6.16's GpuStatus (``GET /api/v1/gpu``, the ``gpu`` event, ``hello``)."""
        from .routes import gpu as gpu_routes
        if self.engine is not None:
            return gpu_routes.gpu_view(self.engine)
        return views.gpu_status_view(self.stack.gpu_status(device=self.device_status()))

    async def unload_idle(self) -> list[str]:
        """``POST /api/v1/gpu/unload`` and the admin route: idle hosts unload now (§10.6.1)."""
        done = await self.stack.pool.unload_idle()
        self._gpu_dirty = True
        return done

    def device_status(self) -> dict[str, Any] | None:
        """The last good device reading (§10.7.1) with its time, or None before the first."""
        last = self.device.last
        if last is None:
            return None
        return {**last, "at": self.device.at,
                "memory_pressure": adm.memory_pressure(last)}

    def kernel_log_state(self) -> str:
        """GpuStatus's ``kernel_log``: ``readable`` while the kernel log reader runs."""
        try:
            return "readable" if self.trail.kernel.status == "available" else "unavailable"
        except Exception:  # noqa: BLE001
            return "unavailable"

    def admin_gpu(self) -> dict[str, Any]:
        """AdminStatus's GPU figures (§6.6), from memory only."""
        last = self.device.last or {}
        return {"voxpop_vram_mb": self.stack.pool.vram_mb(),
                "device_used_mb": last.get("used_mb"), "device_total_mb": last.get("total_mb")}

    def budget(self, step: arb.Step) -> arb.Budget:
        """§10.7.3's figures for a step: the registry's VRAM guess (no perf store in M0), RAM
        from no weights (2 GiB, until the model manifest's weights are read), the host's own
        VRAM and its idle models (§10.7.2)."""
        model_key = step.command.get("model_key") or step.request.model_key
        pool = self.stack.pool
        try:
            guess = registry.get_model(str(model_key)).vram_budget_mb
        except Exception:  # noqa: BLE001 - a model the registry doesn't know: no figure
            guess = 0
        try:
            idle = tuple(pool.idle_models(step.host, exclude=(model_key,) if model_key else ()))
            own = pool.host_vram(step.host) or 0
        except Exception:  # noqa: BLE001 - read off the loop: a changing pool counts as unknown
            idle, own = (), 0
        return arb.Budget(need_mb=adm.need_mb(guess), ram_peak_mb=adm.default_ram_peak_mb(0),
                          evictable_mb=sum(m.vram_mb for m in idle), idle=idle, own_mb=own,
                          engine=str(model_key or step.host))

    # -- hooks: the scheduler and the flow ---------------------------------------------------

    def publish(self, event: str, data: dict[str, Any]) -> None:
        if not self.live:
            return
        try:
            self.bus.publish(event, data)
        except Exception:  # noqa: BLE001 - a publisher never breaks what it reports
            log.exception("Publishing %s failed.", event)

    def item_changed(self, item: dict[str, Any]) -> None:
        """``WorkStore.on_change``: ``work_item`` for an interactive item, the line's delta, and
        the work summary."""
        self._summary_dirty = True
        if not self.live:
            return
        try:
            if item.get("priority_class") == arb.INTERACTIVE:
                self.publish("work_item", {"work_item": views.work_item_view(item)})
            if item.get("segment_id"):
                self._delta(str(item["segment_id"]))
        except Exception:  # noqa: BLE001
            log.exception("The events of work item %s couldn't be built.", item.get("id"))

    def flow_event(self, kind: str, payload: dict[str, Any]) -> None:
        """The flow's ``publish``: its ``take`` becomes §7.3's ``{"take": TakeView}`` and the
        line's delta (a new take, or its verdict and the circled take)."""
        if not self.live:
            return
        if kind != "take":
            self.publish(kind, payload)
            return
        try:
            rows = self.db.read("SELECT * FROM takes WHERE id = ?", (payload.get("take_id"),))
            if not rows:
                return
            self.publish("take", {"take": views.take_view(self.db, rows[0])})
            self._delta(str(rows[0]["segment_id"]))
        except Exception:  # noqa: BLE001
            log.exception("The take event for %s couldn't be built.", payload.get("take_id"))

    def _delta(self, segment_id: str) -> None:
        rows = self.db.read("SELECT * FROM segments WHERE id = ?", (segment_id,))
        if rows:
            topic, change = segment_delta(self.db, rows[0])
            self.publish("segments.delta", {"topic": topic, "changes": [change]})

    # -- hooks: the GPU stack ----------------------------------------------------------------

    def lane_changed(self, status: dict[str, Any]) -> None:
        self._gpu_dirty = self._summary_dirty = True

    def lease_event(self, event: dict[str, Any]) -> None:
        """The arbiter's lease events (§8.10, §10.3.8): the GPU status changes; the lease log
        hears a long wait (§10.10.4); an interactive item's own section shows its wait and the
        lease acquired as ``work_item.progress``."""
        self._gpu_dirty = True
        state = event.get("state")
        rid = str(event.get("req_id") or "")
        request = self._request_of(rid)
        interactive = request is not None and request.priority == arb.INTERACTIVE
        try:
            if state in ("waiting", "holder"):
                waited = event.get("waited_s")
                self.trail.lease_log.check_wait(
                    rid, interactive=interactive,
                    waited_s=float(waited) if isinstance(waited, (int, float)) else 0.0,
                    holder=event.get("holder"))
            elif state in ("acquired", "released"):
                self.trail.lease_log.end_wait(rid)
        except Exception:  # noqa: BLE001
            log.exception("The lease log couldn't follow %s.", rid)
        if not interactive or request is None or request.work_item_id is None \
                or state not in ("waiting", "holder", "acquired"):
            return
        wait: dict[str, Any] | None = None
        progress: float | None = 0.0
        if state != "acquired":
            waited = event.get("waited_s")
            since = time.time() - (float(waited) if isinstance(waited, (int, float)) else 0.0)
            wait = {"reason": WAITING_LEASE, "holder": holder_view(event.get("holder")),
                    "since": views.instant(since), "eta_s": None}
            progress = None
        self.publish("work_item.progress", {"id": request.work_item_id, "state": sch.DISPATCHED,
                                            "progress": progress, "eta_s": None, "wait": wait})

    def _request_of(self, rid: str) -> arb.GpuRequest | None:
        """The request whose own command ``rid`` is (``<id>`` or a retry's ``<id>.r<n>``); None
        for the arbiter's lifecycle steps and the pool's sections."""
        if not rid or rid.startswith((arb.LIFECYCLE_PREFIX, hp.POOL_REQ_PREFIX)):
            return None
        base = rid.rsplit(".r", 1)[0] if ".r" in rid else rid
        try:
            return self.stack.arbiter.request(base)
        except Exception:  # noqa: BLE001
            return None

    def section(self, record: dict[str, Any]) -> None:
        """One lease section ended (the arbiter's or a teardown): the lease log's line."""
        self._gpu_dirty = True
        try:
            flight = self.stack.arbiter.in_flight
            hung = (not record.get("held_s") and flight is not None
                    and flight.req_id == record.get("req_id"))
            self.trail.lease_log.section(**lease_log_fields(record, hung=hung))
        except Exception:  # noqa: BLE001 - evidence, never fatal
            log.exception("The lease log line for %s couldn't be written.", record.get("req_id"))

    def notice(self, notice: dict[str, Any]) -> None:
        """A notice of the arbiter or the pool: an alert when it names one (kept for the admin
        status, §7.7); a repeat of a raised alert, or any other, as a plain notice."""
        code = str(notice.get("code") or "gpu")
        level = notice.get("level")
        level = level if level in ev.NOTICE_LEVELS else "warn"
        message = str(notice.get("message") or code)
        ref = notice.get("ref") if isinstance(notice.get("ref"), Mapping) else None
        key = notice.get("alert_key")
        try:
            if isinstance(key, str) and key:
                try:
                    if self.board.alert(key, message, level=level, ref=ref) is not None:
                        return
                except ValueError:
                    key = None
            self.board.notice(code, level, message, ref=ref,
                              alert_key=key if isinstance(key, str) else None)
        except Exception:  # noqa: BLE001
            log.exception("The %s notice couldn't be published.", code)
        self._gpu_dirty = True

    # -- background tasks --------------------------------------------------------------------

    async def _publisher(self) -> None:
        while True:
            await asyncio.sleep(TICK_S)
            try:
                self.tick()
            except Exception:  # noqa: BLE001 - the next tick tries again
                log.exception("Publishing the GPU status failed.")

    def tick(self) -> None:
        """One publisher step: ``gpu`` when it changed or is due (§7.3), ``work.summary`` when
        the queue or the lane changed."""
        now = time.monotonic()
        if self._gpu_dirty or (self._busy() and now - self._last_gpu >= GPU_BUSY_EVERY_S):
            self._gpu_dirty, self._last_gpu = False, now
            self.publish("gpu", {"gpu": self.gpu_status()})
        if self._summary_dirty and self.engine is not None:
            self._summary_dirty = False
            from .routes.admin import _work
            self.publish("work.summary", {"work": _work(self.engine)})
        if self.engine is not None:
            self._publish_chip()

    def _publish_chip(self) -> None:
        """``chip`` when its state, reason, text or actions changed (§18.8.1, §7)."""
        from .routes.state import chip_view
        try:
            chip = chip_view(self.engine)
        except Exception:  # noqa: BLE001 - the next tick tries again
            log.exception("Composing the status chip failed.")
            return
        key = tuple(str(chip.get(k)) for k in ("state", "reason", "text", "detail", "actions", "gpu_text"))
        if key != self._chip_key:
            self._chip_key = key
            self.publish("chip", {"chip": chip})

    def _busy(self) -> bool:
        arbiter = self.stack.arbiter
        return (self.stack.pool.current() is not None or arbiter.in_flight is not None
                or arbiter.lane.state not in _IDLE_LANES or bool(self.leftovers.finishing))

    async def _poll_leftovers(self) -> None:
        """§10.4.8: until the sweep's leftovers have exited, poll them about every second; one
        newly in state D wedges the lane (§10.9.6)."""
        while self.leftovers.running:
            await asyncio.sleep(LEFTOVERS_POLL_S)
            try:
                newly = await asyncio.to_thread(self.leftovers.poll)
            except Exception:  # noqa: BLE001
                log.exception("Polling the earlier run's processes failed.")
                continue
            for item in newly:
                self._wedge_leftover(item)
            self._gpu_dirty = True
        self.stack.pool.poke()
        self.stack.arbiter.poke()
        self._gpu_dirty = True

    def _wedge_leftover(self, item: Any) -> None:
        info = item.info
        self.stack.procedure.wedge(inc.STUCK_HOST, pid=info.pid, detail={
            "pid": info.pid, "role": getattr(info, "role", None), "state": "D",
            "earlier_run": True})


# ---------------------------------------------------------------------------
# Building it (start-up step 13)
# ---------------------------------------------------------------------------

def build(paths: Any, db: Any, lib: Any, bus: Any, *, fake: bool, checks: dict[str, Any],
          pause_reason: str = "restart", leftovers: lifecycle.Leftovers | None = None,
          scale: float | None = None, readings: gpu.GpuReadings | None = None,
          guard_samples: int = gd.SAMPLES) -> GpuWiring:
    """Start-up step 13 (§4.5): build the GPU side, the flow and the scheduler over the opened
    database, outside the event loop (see the module docstring). ``checks`` is step 13's dict;
    the lease checks and the version record are added to it, and the kernel log's at
    ``start()``. ``pause_reason`` is the queue's. ``leftovers`` is the sweep's (§10.4.8)."""
    if scale is None:
        try:
            scale = fake_device.time_scale() if fake else 1.0
        except ValueError:
            scale = 1.0
    w = GpuWiring(paths, db, lib, bus, fake=fake, scale=scale)
    w.checks = checks
    if leftovers is not None:
        w.leftovers = leftovers

    # The lease (§10.2.2): checks 1-3 now; a failure pauses the lane (lease_problem).
    w.lease = ls.LeaseClient(paths.lease_dir, fake=fake)
    try:
        w.lease.run_checks()
        checks["lease_checks"] = {"state": "ok", "reason": None}
    except ls.LeaseProblem as exc:
        w.lease_problem = exc
        checks["lease_checks"] = {"state": "failed", "reason": exc.message}
        log.warning("GPU lease check %d failed: %s", exc.check, exc.message)

    # The readings, one history for admission, the settle and the statuses (§10.7.1, §10.9.5).
    raw = readings or gpu.readings_for(paths.app_home, fake=fake,
                                       env=None if fake else helpers.tool_environment(paths))
    w.history = inc.DeviceHistory(clock=raw.clock)
    w.device = LastReading(w.history.watch(raw.device))
    w.readings = gpu.GpuReadings(device=w.device, windows=raw.windows, clock=raw.clock)

    # The evidence trail and its notices (§10.10, §7.7). Building it runs nothing.
    w.board = ev.NoticeBoard(publish=lambda event, data: w.publish(event, data),
                             ui_clients=lambda: bus.ui_clients, clock=raw.clock)
    holder: dict[str, hp.GpuStack] = {}

    def lease_status() -> Mapping[str, Any]:
        state = w.lease.read_state()
        return holder["stack"].arbiter.lease_status(state) if "stack" in holder else \
            state.as_status()

    def voxpop_status() -> Mapping[str, Any]:
        if "stack" not in holder:
            return {"section": None, "hosts": []}
        stack = holder["stack"]
        flight = stack.arbiter.in_flight
        try:
            hosts = stack.pool.status()
        except RuntimeError:            # the pool changed under this thread: next time
            hosts = []
        return {"section": flight.as_status() if flight is not None else None, "hosts": hosts}

    w.trail = ev.evidence_for(paths.app_home, fake=fake, readings=w.readings,
                              env=None if fake else helpers.tool_environment(paths),
                              lease_status=lease_status, voxpop_status=voxpop_status,
                              notices=w.board)

    # The version record (§10.10.5): compared with the stored one; a change pauses the lane.
    try:
        w.versions_record = w.trail.versions()
        w.version_changes = ev.version_changes(stored_setting(db, VERSIONS_SETTING),
                                               w.versions_record)
        checks["version_record"] = ({"state": "changed", "reason": ev.versions_notice(
            w.version_changes)} if w.version_changes else {"state": "ok", "reason": None})
    except Exception as exc:  # noqa: BLE001 - a failed query is a check that failed
        log.exception("The version record couldn't be read.")
        checks["version_record"] = {"state": "failed", "reason": type(exc).__name__}

    # The guard (§10.8), with the sister app's sharing checked now (§10.8.7). The stored baseline
    # is read on every run (one measured in a GPU window counts at once); a fake engine without
    # one uses the fake card's.
    fake_idle = fake_baseline(raw.clock) if fake else None

    def baseline() -> object:
        found = stored_setting(db, gd.BASELINE_SETTING)
        return found if found is not None else fake_idle

    def identity() -> tuple[int, int] | None:
        try:
            return w.lease.identity
        except ls.LeaseError:
            return None

    real_guard = gd.Guard(w.readings,
                          gd.scan_for(paths.app_home, fake=fake, lease_identity=identity),
                          baseline=baseline, lease_identity=identity,
                          busy=lambda: "stack" in holder and holder["stack"].arbiter.busy(),
                          on_notice=lambda key, text: w.board.notify(key, "warn", text),
                          samples=guard_samples,
                          interval_s=gd.SAMPLE_INTERVAL_S * (scale if fake else 1.0))
    w.guard = GuardPort(real_guard)
    try:
        w.guard.check_sharing()
    except Exception:  # noqa: BLE001 - unknown sharing reads as not measurable
        log.exception("Whether the sister app shares the lease couldn't be checked.")

    # Admission (§10.7.3) and the settle (§10.9.5) over the same device.
    w.windows_memory = adm.WindowsMemory(raw.clock)
    admission = adm.Admission(w.device, windows=w.windows_memory, clock=raw.clock)
    settle = inc.VramSettle(w.device, history=w.history,
                            guard=lambda: w.guard.run(gd.TRIGGER_SETTLE, voxpop_mb=0),
                            clock=raw.clock, scale=scale)

    # The work items, then the GPU stack over them (arbiter-hosts' ``wire_gpu``).
    w.queued_at_start = bool(db.read("SELECT COUNT(*) FROM work_items WHERE status IN"
                                     " ('queued', 'waiting')")[0][0])
    w.store = sch.WorkStore(db, on_change=w.item_changed)
    current = settings.get_settings(db)
    w.stack = hp.wire_gpu(
        paths, lease=w.lease, guard=w.guard, admit=arb.RuleAdmission(admission, w.budget),
        settle=settle, items=w.store, notes=w.trail.notes, fake=fake, scale=scale,
        rows=inc.DbIncidentRows(db), wedged_at=inc.DbWedgeMarker(db),
        decisions=lambda: settings.get_settings(db)["gpu_guard_decisions"],
        on_lane=w.lane_changed, on_lease_event=w.lease_event, on_section=w.section,
        on_notice=w.notice, device=w.device_status, versions=lambda: w.versions_record or {},
        wsl_apps=lambda: _apps(holder),
        quarantined_items=lambda: int(db.read("SELECT COUNT(*) FROM work_items"
                                              " WHERE status = 'quarantined'")[0][0]),
        leftovers=lambda: [item.info.pid for item in w.leftovers.finishing],
        idle_unload_s=float(current["idle_unload_s"]))
    holder["stack"] = w.stack

    # The flow over the pool (§6.9), with its scheduler; the queue starts paused (PLAN §9.5).
    w.flow = sch.Flow(db, lib, paths, pool=w.stack.pool, fake=fake, publish=w.flow_event,
                      nq_placement=str(current["nq_placement"]))
    w.scheduler = w.flow.build_scheduler(w.stack.arbiter, store=w.store, start_paused=True,
                                         pause_reason=pause_reason,
                                         resume_lane=w.stack.procedure.resume)
    return w


def _apps(holder: Mapping[str, hp.GpuStack]) -> list[str]:
    """The apps the guard last found (the incident note's ``wsl_apps``), without the guard's
    lock (``arbiter.last_guard``)."""
    stack = holder.get("stack")
    last = stack.arbiter.last_guard if stack is not None else None
    return list(last.app_keys) if last is not None else []


__all__ = ["GpuWiring", "GuardPort", "LastReading", "build", "fake_baseline", "holder_view",
           "lease_log_fields", "segment_delta", "stored_setting"]
