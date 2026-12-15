"""GPU, host, guard and incident routes (SPEC §6.11).

Parts (all duck-typed, read at request time so tests and later units can wire them late):

``gpu_stack``   ``host_pool.GpuStack``: ``gpu_status()``, ``pool``, ``procedure``, ``arbiter``
``guard``       ``guard.Guard``: ``run(trigger)`` (a sync call, so it runs in a thread)
``unload_idle`` callable, sync or async (shared with the admin route)
``gpu_status``  callable -> GpuStatus; this module installs one over ``gpu_stack`` when none is set
``incident_folder`` optional callable ``(incident_id) -> WSL path or None``; else the folder under
                the logs directory when it exists
"""
from __future__ import annotations

import asyncio
import logging
from pathlib import Path
from typing import Any, Literal

from fastapi import FastAPI, Query

from .. import evidence, foreign_apps, guard as guard_mod, host_pool, interop, settings, views
from ..app import (BadRequest, Body, Conflict, Engine, NotFound, decode_cursor, encode_cursor,
                   page_limit, path_id)

log = logging.getLogger(__name__)


class Empty(Body):
    pass


class GuardDecisionIn(Body):
    app: str
    decision: Literal["wait", "proceed_unproven"]


class HostDecisionIn(Body):
    decision: Literal["keep_waiting", "stop"]


def _stack(engine: Engine) -> Any | None:
    return engine.parts.get("gpu_stack")


def _idle_view() -> dict[str, Any]:
    return views.gpu_status_view({}, nq={"placement": None, "host_state": "absent",
                                         "judge_id": None})


def _last_incident_id(engine: Engine) -> str | None:
    rows = engine.db.read("SELECT id FROM incidents ORDER BY opened_at DESC, id DESC LIMIT 1")
    return rows[0]["id"] if rows else None


def _part_value(engine: Engine, name: str) -> Any:
    """A callable part's value, or None when absent or failing (a status never fails)."""
    fn = engine.parts.get(name)
    if not callable(fn):
        return None
    try:
        return fn()
    except Exception:  # noqa: BLE001
        log.exception("The %s part failed.", name)
        return None


def gpu_view(engine: Engine) -> dict[str, Any]:
    """GpuStatus over the stack. Optional parts (engine-wiring): ``gpu_device`` (the last
    device reading, never a new query) and ``kernel_log`` (``readable`` or ``unavailable``)."""
    stack = _stack(engine)
    if stack is None:
        return _idle_view()
    current = settings.get_settings(engine.db)
    device = _part_value(engine, "gpu_device")
    status = stack.gpu_status(device=device) if device is not None else stack.gpu_status()
    hosts_info = {h.get("host"): {"fake": engine.fake} for h in status.get("hosts") or ()}
    return views.gpu_status_view(
        status, hosts_info=hosts_info, nq={"placement": current.get("nq_placement"),
                                           "host_state": "absent", "judge_id": None},
        last_incident_id=_last_incident_id(engine),
        kernel_log=_part_value(engine, "kernel_log") or "unavailable")


def _folder(engine: Engine, incident_id: str) -> Path | None:
    supplier = engine.parts.get("incident_folder")
    if callable(supplier):
        found = supplier(incident_id)
        return Path(found) if found else None
    path = engine.paths.log_dir / evidence.INCIDENTS_DIR / incident_id
    return path if path.is_dir() else None


def _incident(engine: Engine, row: Any) -> dict[str, Any]:
    folder = _folder(engine, row["id"])
    return views.incident_view(dict(row), folder=str(folder) if folder else None)


def register(app: FastAPI, engine: Engine) -> None:
    if not callable(engine.parts.get("gpu_status")):
        engine.parts["gpu_status"] = lambda: gpu_view(engine)

    def status() -> dict[str, Any]:
        supplier = engine.parts.get("gpu_status")
        return supplier() if callable(supplier) else gpu_view(engine)

    @app.get("/api/v1/gpu")
    async def get_gpu() -> dict[str, Any]:
        return {"gpu": status()}

    @app.post("/api/v1/gpu/unload", status_code=202)
    async def post_unload(body: Empty) -> dict[str, Any]:
        unload = engine.parts.get("unload_idle")
        if callable(unload):
            result = unload()
            if asyncio.iscoroutine(result):
                await result
        return {"gpu": status()}

    @app.post("/api/v1/gpu/lane/resume", status_code=202)
    async def post_resume(body: Empty) -> dict[str, Any]:
        stack = engine.part("gpu_stack")
        arbiter = stack.arbiter
        lane = arbiter.lane
        if arbiter.wedged or lane.state == "wedged":
            raise Conflict("The GPU needs a WSL restart before it can work again.",
                           details={"lane": lane.state})
        if arbiter.paused is None and lane.pause_reason is None and lane.state != "paused":
            raise Conflict("The GPU lane isn't paused.", details={"lane": lane.state})
        stack.procedure.resume()
        return {"gpu": status()}

    @app.post("/api/v1/gpu/guard/check", status_code=202)
    async def post_guard_check(body: Empty) -> dict[str, Any]:
        guard = engine.part("guard")
        try:
            await asyncio.to_thread(guard.run, guard_mod.TRIGGER_REQUESTED)
        except Exception:
            log.exception("The foreign-GPU guard check failed.")
        return {"gpu": status()}

    @app.post("/api/v1/gpu/guard/decisions")
    async def post_guard_decision(body: GuardDecisionIn) -> dict[str, Any]:
        keys = {a.key for a in foreign_apps.APPS} | {foreign_apps.UNKNOWN_KEY}
        if body.app not in keys:
            raise BadRequest("That isn't an app the guard knows.",
                             details={"field": "app", "known": sorted(keys)})
        try:
            settings.set_guard_decision(engine.db, body.app, body.decision)
        except settings.SettingsError as exc:
            raise BadRequest(str(exc), details=dict(exc.details)) from None
        engine.events.publish("settings", {"settings": settings.get_settings(engine.db)})
        return {"gpu": status()}

    @app.post("/api/v1/hosts/{host_key}/decision", status_code=202)
    async def post_host_decision(host_key: str, body: HostDecisionIn) -> dict[str, Any]:
        pool = engine.part("gpu_stack").pool
        if pool.hung(host_key) is None:
            raise Conflict("That host isn't hung.", details={"host": host_key})
        try:
            if body.decision == "keep_waiting":
                pool.keep_waiting(host_key)
            else:
                await pool.stop_hung(host_key)
        except host_pool.PoolError as exc:
            if exc.code in ("not_hung", "conflict"):
                raise Conflict(exc.message, details={"host": host_key}) from None
            raise
        return {"gpu": status()}

    @app.get("/api/v1/incidents")
    async def list_incidents(state: str | None = Query(None), limit: str | None = Query(None),
                             cursor: str | None = Query(None)) -> dict[str, Any]:
        if state not in (None, "open", "closed"):
            raise BadRequest("state must be open or closed.", details={"field": "state"})
        size = page_limit(limit)
        where, args = "", []
        if state is not None:
            where = "WHERE closed_at IS " + ("NULL" if state == "open" else "NOT NULL")
        total = engine.db.read(f"SELECT COUNT(*) AS n FROM incidents {where}", tuple(args))[0]["n"]
        position = decode_cursor(cursor)
        clause = where
        if position is not None:
            if not (isinstance(position, list) and len(position) == 2
                    and all(isinstance(p, str) for p in position)):
                raise BadRequest("That cursor isn't valid. Start again from the first page.")
            clause += (" AND" if where else "WHERE") + " (opened_at, id) < (?, ?)"
            args += position
        rows = engine.db.read(f"SELECT * FROM incidents {clause} "
                              "ORDER BY opened_at DESC, id DESC LIMIT ?", (*args, size + 1))
        more = len(rows) > size
        rows = rows[:size]
        nxt = encode_cursor([rows[-1]["opened_at"], rows[-1]["id"]]) if more else None
        return views.collection("incidents", [_incident(engine, r) for r in rows],
                                total=total, next_cursor=nxt)

    def one(incident_id: str) -> Any:
        path_id(incident_id, "i", "incident")
        rows = engine.db.read("SELECT * FROM incidents WHERE id = ?", (incident_id,))
        if not rows:
            raise NotFound("There's no incident with that id.")
        return rows[0]

    @app.get("/api/v1/incidents/{incident_id}")
    async def get_incident(incident_id: str) -> dict[str, Any]:
        return {"incident": _incident(engine, one(incident_id))}

    @app.post("/api/v1/incidents/{incident_id}/reveal")
    async def reveal_incident(incident_id: str, body: Empty) -> dict[str, Any]:
        row = one(incident_id)
        folder = _folder(engine, row["id"])
        if folder is None:
            raise Conflict("That incident has no folder to show.")
        await asyncio.to_thread(interop.reveal_in_explorer, folder)
        return {"ok": True, "path_win": views.folder_win(str(folder))}
