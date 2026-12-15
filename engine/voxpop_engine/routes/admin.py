"""The launcher's routes (SPEC §6.6; the Admin class is §5.3.4).

Every route here sits under ``/api/v1/admin/`` and is refused without ``X-VP-Launcher`` by the auth
middleware, so none of them checks a credential. They keep answering while the engine shuts down.

``GET /api/v1/admin/status`` is built from memory only (§6.6, reuse note §3.6): the launcher polls
it every 2 s, so it never touches the database. The queue count comes from a ``QueueTracker``
(stored as ``engine.parts["queue_tracker"]``) fed by ``WorkStore.on_change``; the close behaviour
is cached from the settings events.

Optional parts, each duck-typed, so the routes work in tests and before every unit is wired:

``scheduler``      ``paused``, ``pause(reason)``, ``resume()``, ``store`` (a ``WorkStore``)
``arbiter``        ``lane.as_status()``, ``in_flight``, ``paused``
``windows_memory`` ``admission.WindowsMemory``
``sleep_watch``    ``incidents.SleepWatch``
``gpu_status``     callable -> GpuStatus (shared with ``routes/state.py``)
``unload_idle``    callable, sync or async: unloads idle hosts, never a busy one (§10)
``admin_gpu``      callable -> ``{"voxpop_vram_mb", "device_used_mb", "device_total_mb"}``
``admin_alerts``   callable -> list of alerts, newest first (§7.7)
``admin_drain``    callable -> ``{"leased_sections", "bound_s"}``; else the arbiter's in-flight
``admin_eta``      callable -> seconds or None
"""
from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable, Iterable, Mapping
from typing import Any, Final, Literal

from fastapi import FastAPI

from .. import chip, settings, views
from ..app import BadRequest, Body, Engine

log = logging.getLogger(__name__)

NONCE_EXPIRES_IN_S: Final = 120
_LEFT: Final = frozenset({"queued", "waiting", "dispatched", "check_before_resend"})
_RUNNING: Final = frozenset({"dispatched", "check_before_resend"})


class QueueTracker:
    """In-memory counts of work items by status, so the status route needs no query.

    ``seed`` reads the table once (at start-up); ``on_change(item)`` follows every change. Wire it
    with ``attach(store)``, which chains any ``on_change`` the store already has.
    """

    def __init__(self) -> None:
        self._status: dict[str, str] = {}
        self._counts: dict[str, int] = {}

    def seed(self, rows: Iterable[Mapping[str, Any]]) -> None:
        self._status.clear()
        self._counts.clear()
        for r in rows:
            self.on_change(r)

    def on_change(self, item: Mapping[str, Any]) -> None:
        wid, new = item["id"], item["status"]
        old = self._status.pop(wid, None)
        if old is not None:
            self._counts[old] -= 1
        if new in _LEFT:               # finished items drop out: memory stays bounded
            self._status[wid] = new
            self._counts[new] = self._counts.get(new, 0) + 1

    def attach(self, store: Any) -> None:
        previous = getattr(store, "on_change", None)

        def chained(item: dict[str, Any]) -> None:
            self.on_change(item)
            if previous is not None:
                previous(item)
        store.on_change = chained

    @property
    def left(self) -> int:
        return len(self._status)

    @property
    def running(self) -> int:
        return sum(self._counts.get(s, 0) for s in _RUNNING)

    @property
    def queued(self) -> int:
        return self._counts.get("queued", 0) + self._counts.get("waiting", 0)


def _tracker(engine: Engine) -> QueueTracker:
    return engine.parts.setdefault("queue_tracker", QueueTracker())


def _call(engine: Engine, name: str, default: Any = None) -> Any:
    fn = engine.parts.get(name)
    if not callable(fn):
        return default
    try:
        return fn()
    except Exception:
        log.exception("The %s part failed.", name)
        return default


def _lane_state(engine: Engine) -> str:
    arbiter = engine.parts.get("arbiter")
    try:
        return str(arbiter.lane.as_status()["state"]) if arbiter is not None else "idle"
    except Exception:
        return "idle"


def _drain(engine: Engine) -> dict[str, Any]:
    given = _call(engine, "admin_drain")
    if isinstance(given, Mapping):
        return {"leased_sections": int(given.get("leased_sections") or 0),
                "bound_s": given.get("bound_s")}
    arbiter = engine.parts.get("arbiter")
    in_flight = 1 if getattr(arbiter, "in_flight", None) is not None else 0
    return {"leased_sections": in_flight, "bound_s": None}


def _paused(engine: Engine) -> tuple[bool, str | None]:
    sched = engine.parts.get("scheduler")
    if sched is None:
        return False, None
    paused = bool(sched.paused)
    reason = getattr(sched, "pause_reason", None)
    if reason is None or callable(reason):          # stand-ins without the property
        reason = getattr(sched, "_pause_reason", None)
    return paused, (reason if paused else None)


def admin_status(engine: Engine, close_behaviour: str) -> dict[str, Any]:
    """AdminStatus from memory only."""
    q = _tracker(engine)
    drain = _drain(engine)
    paused, reason = _paused(engine)
    left = q.left
    busy = left > 0 or drain["leased_sections"] > 0
    eta = _call(engine, "admin_eta")
    gpu = {"lane_state": _lane_state(engine), "voxpop_vram_mb": None, "device_used_mb": None,
           "device_total_mb": None}
    gpu.update({k: v for k, v in (_call(engine, "admin_gpu", {}) or {}).items() if k in gpu})
    work_chip = chip.Work(count=left) if q.running or drain["leased_sections"] else None
    inputs = chip.ChipInputs(
        device_used_mb=gpu["device_used_mb"], device_total_mb=gpu["device_total_mb"],
        stopping=engine.stopping, gpu_section_in_flight=drain["leased_sections"] > 0,
        paused_user=paused and reason in ("owner", "user"),
        paused_restart=paused and reason == "restart",
        lines_waiting=q.queued if paused else 0, rendering=work_chip)
    alerts = [views.alert_view(a) for a in (_call(engine, "admin_alerts", []) or [])]
    return {"ui_clients": engine.events.ui_clients, "busy": busy,
            "close_behaviour": close_behaviour,
            "tooltip": chip.admin_tooltip(chip.compose(inputs)),
            "work": {"paused": paused, "paused_reason": reason, "left": left,
                     "eta_s": eta},
            "gpu": gpu, "drain": drain, "alerts": alerts}


# -- bodies --------------------------------------------------------------------------------------

class NonceIn(Body):
    nonce: str


class HostIn(Body):
    win_free_ram_mb: int
    win_total_ram_mb: int


class PowerIn(Body):
    event: Literal["suspend", "resume"]


class QueueIn(Body):
    action: Literal["pause", "resume"]


class UnloadIn(Body):
    pass


class ShutdownIn(Body):
    mode: Literal["graceful", "session_ending"]


# -- the routes ----------------------------------------------------------------------------------

def _work(engine: Engine) -> dict[str, Any]:
    arbiter = engine.parts.get("arbiter")
    lane = None
    try:
        lane = arbiter.lane.as_status() if arbiter is not None else None
    except Exception:
        pass
    paused, reason = _paused(engine)
    return views.work_summary(engine.db, gpu_lane=lane, paused=paused, paused_reason=reason)


def register(app: FastAPI, engine: Engine) -> None:
    tracker = _tracker(engine)
    cache = {"close_behaviour": "keep_running"}

    # Start-up reads (the status route itself never does).
    try:
        rows = engine.db.read("SELECT id, status FROM work_items WHERE status IN"
                              " ('queued','waiting','dispatched','check_before_resend')")
        tracker.seed(rows)
        cache["close_behaviour"] = settings.get_settings(engine.db)["close_behaviour"]
    except Exception:
        log.warning("Admin status start-up read failed; counts start at zero.", exc_info=True)
    sched = engine.parts.get("scheduler")
    if sched is not None and getattr(sched, "store", None) is not None:
        tracker.attach(sched.store)

    publish = engine.events.publish

    def watching(event: str, data: dict[str, Any]) -> Any:
        if event == "settings":
            value = (data.get("settings") or {}).get("close_behaviour")
            if isinstance(value, str):
                cache["close_behaviour"] = value
        return publish(event, data)
    engine.events.publish = watching  # type: ignore[method-assign]

    @app.post("/api/v1/admin/nonces")
    async def post_nonce(body: NonceIn) -> dict[str, Any]:
        try:
            engine.auth.register_nonce(body.nonce)
        except ValueError as exc:
            raise BadRequest(str(exc), details={"field": "nonce"}) from None
        return {"ok": True, "expires_in_s": NONCE_EXPIRES_IN_S}

    @app.get("/api/v1/admin/status")
    async def get_status() -> dict[str, Any]:
        return {"status": admin_status(engine, cache["close_behaviour"])}

    @app.post("/api/v1/admin/host")
    async def post_host(body: HostIn) -> dict[str, Any]:
        memory = engine.parts.get("windows_memory")
        if memory is not None:
            try:
                memory.report(body.win_free_ram_mb, body.win_total_ram_mb)
            except ValueError as exc:
                raise BadRequest(str(exc), details={}) from None
        return {"ok": True}

    @app.post("/api/v1/admin/power", status_code=202)
    async def post_power(body: PowerIn) -> dict[str, Any]:
        watch = engine.parts.get("sleep_watch")
        if watch is not None:
            watch.suspend() if body.event == "suspend" else watch.resume("launcher")
        elif body.event == "suspend" and engine.parts.get("scheduler") is not None:
            engine.parts["scheduler"].pause("sleep")
        return {"work": _work(engine)}

    @app.post("/api/v1/admin/queue")
    async def post_queue(body: QueueIn) -> dict[str, Any]:
        scheduler = engine.part("scheduler")
        scheduler.pause("owner") if body.action == "pause" else scheduler.resume()
        return {"work": _work(engine)}

    @app.post("/api/v1/admin/unload", status_code=202)
    async def post_unload(body: UnloadIn) -> dict[str, Any]:
        unload = engine.parts.get("unload_idle")
        if callable(unload):
            result = unload()
            if asyncio.iscoroutine(result):
                await result
        supplier: Callable[[], dict[str, Any]] | None = engine.parts.get("gpu_status")
        gpu = supplier() if callable(supplier) else views.gpu_status_view(
            {}, nq={"placement": None, "host_state": "absent", "judge_id": None})
        return {"gpu": gpu}

    @app.post("/api/v1/admin/shutdown", status_code=202)
    async def post_shutdown(body: ShutdownIn) -> dict[str, Any]:
        engine.parts["shutdown_mode"] = body.mode
        scheduler = engine.parts.get("scheduler")
        if scheduler is not None:
            try:
                scheduler.pause("quit")
            except Exception:
                log.exception("Pausing the queue for shutdown failed.")
        engine.request_shutdown("launcher" if body.mode == "graceful" else "session_ending")
        return {"ok": True, "drain": _drain(engine)}
