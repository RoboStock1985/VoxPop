"""State, settings and engine routes (SPEC §6.7, §6.8).

``state_view`` is the ``StateView`` that ``GET /api/v1/state`` and every ``hello`` carry.
Optional parts: ``gpu_status`` (a callable returning §6.16's GpuStatus, supplied by the GPU
routes unit); without it the GPU reads as idle and empty.
"""
from __future__ import annotations

import asyncio
import logging
import time
from datetime import datetime
from typing import Any, Final

from fastapi import FastAPI

from .. import config, envs, registry, settings, views
from ..app import (BadRequest, Body, Conflict, Engine, NotFound)

log = logging.getLogger(__name__)

API_VERSION: Final = "1.0"


def _running(engine: Engine) -> set[str]:
    return engine.parts.setdefault("engine_checks_running", set())


def settings_view(engine: Engine) -> dict[str, Any]:
    return settings.get_settings(engine.db)


def engines_view(engine: Engine) -> list[dict[str, Any]]:
    return envs.engine_views(engine.paths, fake=engine.fake, running=_running(engine))


def _gpu(engine: Engine, current: dict[str, Any]) -> dict[str, Any]:
    supplier = engine.parts.get("gpu_status")
    if callable(supplier):
        return supplier()
    return views.gpu_status_view({}, nq={"placement": current.get("nq_placement"),
                                          "host_state": "absent", "judge_id": None})


def chip_view(engine: Engine, gpu: dict[str, Any] | None = None) -> dict[str, Any]:
    """The status chip (§18.8), composed from the engine's own state: the queue and its pause,
    the lane and who holds the lease, the device reading. Rows the engine can't see yet (hung
    hosts, incidents, the checker) join as their parts do."""
    from .. import chip
    from . import admin
    gpu = gpu if gpu is not None else _gpu(engine, settings_view(engine))
    q = admin._tracker(engine)
    paused, reason = admin._paused(engine)
    lane = gpu.get("lane") or {}
    lease = None
    holder = (gpu.get("lease") or {}).get("holder")
    if lane.get("state") == "waiting_lease" and holder:
        since = holder.get("since")
        held_s = 0.0
        if since:
            try:
                held_s = max(0.0, time.time() - datetime.fromisoformat(
                    str(since).replace("Z", "+00:00")).timestamp())
            except ValueError:
                pass
        lease = {"app": holder.get("app"), "pid": holder.get("pid"),
                 "purpose": holder.get("purpose") or "GPU work", "held_s": held_s,
                 "since_at": since}
    dev = gpu.get("device") or {}
    drain = admin._drain(engine)
    work = chip.Work(count=q.left) if q.running or drain["leased_sections"] else None
    inputs = chip.ChipInputs(
        device_used_mb=dev.get("used_mb"), device_total_mb=dev.get("total_mb"),
        stopping=engine.stopping, gpu_section_in_flight=drain["leased_sections"] > 0,
        paused_user=paused and reason in ("owner", "user"),
        paused_restart=paused and reason == "restart",
        lines_waiting=q.queued if paused else 0, lease=lease, rendering=work)
    return chip.compose(inputs)


def state_view(engine: Engine) -> dict[str, Any]:
    current = settings_view(engine)
    return {"app": "voxpop", "version": config.VERSION, "api_version": API_VERSION,
            "fake": engine.fake,
            "auth": "dev_no_auth" if engine.auth.disabled else "launcher",
            "settings": current, "work": views.work_summary(engine.db),
            "gpu": _gpu(engine, current), "chip": chip_view(engine), "engines": engines_view(engine),
            "chapters": [], "spend": None}


class SettingsPatch(Body):
    model_config = {"extra": "allow"}   # unknown keys are refused by settings.update_settings


def register(app: FastAPI, engine: Engine) -> None:
    @app.get("/api/v1/state")
    async def get_state() -> dict[str, Any]:
        return {"state": state_view(engine)}

    @app.get("/api/v1/settings")
    async def get_settings() -> dict[str, Any]:
        return {"settings": settings_view(engine)}

    @app.patch("/api/v1/settings")
    async def patch_settings(body: SettingsPatch) -> dict[str, Any]:
        patch = dict(body.model_extra or {})
        if not patch:
            raise BadRequest("Send at least one setting to change.", details={"field": ""})
        try:
            before = settings_view(engine)
            new = settings.update_settings(engine.db, patch)
        except settings.SettingsError as exc:
            error = Conflict if exc.code == "conflict" else BadRequest
            raise error(str(exc), details=dict(exc.details)) from None
        if new != before:
            engine.events.publish("settings", {"settings": new})
        return {"settings": new}

    @app.get("/api/v1/engines")
    async def list_engines() -> dict[str, Any]:
        return {"engines": engines_view(engine)}

    def one(engine_key: str) -> dict[str, Any]:
        if engine_key not in envs.engine_keys():
            raise NotFound("There's no engine with that key.")
        return envs.engine_view(engine.paths, engine_key, fake=engine.fake,
                                running=engine_key in _running(engine))

    @app.get("/api/v1/engines/{engine_key}")
    async def get_engine(engine_key: str) -> dict[str, Any]:
        return {"engine": one(engine_key)}

    @app.post("/api/v1/engines/{engine_key}/check", status_code=202)
    async def check_engine(engine_key: str, body: Body) -> dict[str, Any]:
        view = one(engine_key)
        running = _running(engine)
        if engine_key not in running:
            running.add(engine_key)
            view["health"]["running"] = True
            task = asyncio.create_task(_run_check(engine, engine_key))
            engine.parts.setdefault("background_tasks", set()).add(task)
            task.add_done_callback(engine.parts["background_tasks"].discard)
        return {"engine": view}


async def _run_check(engine: Engine, engine_key: str) -> None:
    """The health check in a worker thread (files only, never the GPU); then an ``engine`` event."""
    running = _running(engine)
    try:
        _, env_key = envs._host_env(engine_key)
        health = None
        if not engine.fake:
            health = await asyncio.to_thread(envs.health_check, engine.paths,
                                             env_key or engine_key)
        running.discard(engine_key)
        view = envs.engine_view(engine.paths, engine_key, fake=engine.fake, health=health)
        engine.events.publish("engine", {"engine": view})
    except Exception:
        running.discard(engine_key)
        log.exception("engine check failed for %s", engine_key)
