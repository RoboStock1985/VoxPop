"""State, settings and engine routes (SPEC §6.7, §6.8)."""
from __future__ import annotations

import asyncio
from typing import Any

import httpx
import pytest

from tests.test_app import call, make
from voxpop_engine.app import create_app


@pytest.fixture
def engine(paths: Any, db: Any) -> Any:
    return make(paths, db)


@pytest.fixture
def app(engine: Any) -> Any:
    return create_app(engine)


def test_state_shape(app: Any) -> None:
    r = call(app, "GET", "/api/v1/state")
    assert r.status_code == 200
    s = r.json()["state"]
    assert (s["app"], s["api_version"], s["fake"], s["auth"]) == ("voxpop", "1.0", True, "dev_no_auth")
    assert s["settings"]["close_behaviour"] == "keep_running"
    assert s["work"]["counts"]["queued"] == 0 and s["gpu"]["lane"]["lane"] == "gpu"
    assert [e["key"] for e in s["engines"]] == ["chatterbox"]
    assert s["chapters"] == [] and s["spend"] is None


def test_settings_get_and_patch_publishes(app: Any, engine: Any) -> None:
    got: list[Any] = []
    engine.events.publish = lambda ev, data: got.append((ev, data))
    r = call(app, "PATCH", "/api/v1/settings", json={"idle_unload_s": 120, "notify_desktop": False})
    assert r.status_code == 200 and r.json()["settings"]["idle_unload_s"] == 120
    assert got and got[0][0] == "settings" and got[0][1]["settings"]["notify_desktop"] is False
    assert call(app, "GET", "/api/v1/settings").json()["settings"]["idle_unload_s"] == 120


def test_patch_with_one_bad_key_changes_nothing(app: Any) -> None:
    r = call(app, "PATCH", "/api/v1/settings", json={"idle_unload_s": 120, "nq_placement": "moon"})
    assert r.status_code == 400 and r.json()["error"] == "bad_request"
    assert r.json()["details"]["field"] == "nq_placement"
    s = call(app, "GET", "/api/v1/settings").json()["settings"]
    assert s["idle_unload_s"] == 600 and s["nq_placement"] == "cpu"


@pytest.mark.parametrize("patch,field", [({"nope": 1}, "nope"),
                                         ({"gpu_guard_decisions": {}}, "gpu_guard_decisions"),
                                         ({"idle_unload_s": 5}, "idle_unload_s")])
def test_patch_refusals(app: Any, patch: Any, field: str) -> None:
    r = call(app, "PATCH", "/api/v1/settings", json=patch)
    assert r.status_code == 400 and r.json()["details"]["field"] == field


def test_keep_models_loaded_is_conflict(app: Any) -> None:
    r = call(app, "PATCH", "/api/v1/settings", json={"keep_models_loaded": True})
    assert r.status_code == 409 and r.json()["error"] == "conflict"


def test_empty_patch_is_400(app: Any) -> None:
    assert call(app, "PATCH", "/api/v1/settings", json={}).status_code == 400


def test_engines_list_and_one(app: Any) -> None:
    r = call(app, "GET", "/api/v1/engines")
    assert [e["key"] for e in r.json()["engines"]] == ["chatterbox"]
    e = call(app, "GET", "/api/v1/engines/chatterbox").json()["engine"]
    assert e["fake"] and e["installed"]
    assert call(app, "GET", "/api/v1/engines/zzz").status_code == 404


def test_check_is_202_and_publishes_engine_event(app: Any, engine: Any) -> None:
    got: list[Any] = []
    engine.events.publish = lambda ev, data: got.append((ev, data))

    async def go() -> httpx.Response:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),
                                     base_url="http://127.0.0.1:8641") as c:
            r = await c.post("/api/v1/engines/chatterbox/check", json={})
            for _ in range(50):
                if got:
                    break
                await asyncio.sleep(0.02)
            return r
    r = asyncio.run(go())
    assert r.status_code == 202 and r.json()["engine"]["health"]["running"] is True
    assert got[0][0] == "engine" and got[0][1]["engine"]["health"]["running"] is False
