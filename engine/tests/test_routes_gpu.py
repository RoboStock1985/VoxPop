"""GPU, host, guard and incident routes (SPEC §6.11), with fake parts only."""
from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest

from tests.test_app import assert_error, call, make
from voxpop_engine import host_pool, ids, interop
from voxpop_engine.app import create_app


@pytest.fixture
def engine(paths: Any, db: Any) -> Any:
    return make(paths, db)


@pytest.fixture
def app(engine: Any) -> Any:
    return create_app(engine)


def add_incident(db: Any, opened: str, closed: str | None = None) -> str:
    iid = ids.new_id("i")
    with db.write() as cx:
        cx.execute("INSERT INTO incidents (id, kind, state, summary, opened_at, closed_at, "
                   "kernel_log) VALUES (?, 'oom', ?, 'x', ?, ?, 'fake')",
                   (iid, "closed" if closed else "open", opened, closed))
    return iid


class FakePool:
    def __init__(self, hung: set[str]) -> None:
        self._hung, self.calls = hung, []

    def hung(self, host: str) -> Any:
        return object() if host in self._hung else None

    def keep_waiting(self, host: str) -> None:
        self.calls.append(("keep", host))

    async def stop_hung(self, host: str) -> str:
        self.calls.append(("stop", host))
        return "gone"


def fake_stack(*, paused: str | None = None, state: str = "idle", hung: Any = ()) -> Any:
    lane = SimpleNamespace(state=state, pause_reason=paused)
    arbiter = SimpleNamespace(lane=lane, paused=paused, wedged=state == "wedged")
    resumed: list[int] = []
    procedure = SimpleNamespace(resume=lambda: resumed.append(1) or False)
    stack = SimpleNamespace(arbiter=arbiter, procedure=procedure, pool=FakePool(set(hung)),
                            resumed=resumed,
                            gpu_status=lambda: {"lane": {"state": state, "pause_reason": paused}})
    return stack


def test_gpu_without_stack_is_idle(app: Any) -> None:
    r = call(app, "GET", "/api/v1/gpu")
    assert r.status_code == 200
    assert r.json()["gpu"]["lane"]["lane"] == "gpu"


def test_gpu_with_stack_and_state_shares_it(app: Any, engine: Any) -> None:
    engine.parts["gpu_stack"] = fake_stack(paused="owner", state="paused")
    g = call(app, "GET", "/api/v1/gpu").json()["gpu"]
    assert g["lane"]["state"] == "paused"
    assert call(app, "GET", "/api/v1/state").json()["state"]["gpu"]["lane"]["state"] == "paused"


def test_unload_runs_the_hook(app: Any, engine: Any) -> None:
    seen: list[int] = []
    engine.parts["unload_idle"] = lambda: seen.append(1)
    r = call(app, "POST", "/api/v1/gpu/unload", json={})
    assert r.status_code == 202 and "gpu" in r.json() and seen == [1]


def test_resume_refusals_and_success(app: Any, engine: Any) -> None:
    assert_error(call(app, "POST", "/api/v1/gpu/lane/resume", json={}), 503, "unavailable")
    engine.parts["gpu_stack"] = fake_stack()
    assert_error(call(app, "POST", "/api/v1/gpu/lane/resume", json={}), 409, "conflict")
    engine.parts["gpu_stack"] = fake_stack(paused="owner", state="wedged")
    assert_error(call(app, "POST", "/api/v1/gpu/lane/resume", json={}), 409, "conflict")
    stack = fake_stack(paused="breaker", state="paused")
    engine.parts["gpu_stack"] = stack
    r = call(app, "POST", "/api/v1/gpu/lane/resume", json={})
    assert r.status_code == 202 and stack.resumed == [1]


def test_guard_check_runs_guard(app: Any, engine: Any) -> None:
    triggers: list[str] = []
    engine.parts["guard"] = SimpleNamespace(run=lambda t: triggers.append(t))
    r = call(app, "POST", "/api/v1/gpu/guard/check", json={})
    assert r.status_code == 202 and triggers == ["requested"]


def test_guard_decisions(app: Any, engine: Any) -> None:
    r = call(app, "POST", "/api/v1/gpu/guard/decisions",
             json={"app": "comfyui", "decision": "proceed_unproven"})
    assert r.status_code == 200 and "gpu" in r.json()
    from voxpop_engine import settings
    assert settings.get_settings(engine.db)["gpu_guard_decisions"] == {"comfyui": "proceed_unproven"}
    assert_error(call(app, "POST", "/api/v1/gpu/guard/decisions",
                      json={"app": "nope", "decision": "wait"}), 400, "bad_request")
    assert_error(call(app, "POST", "/api/v1/gpu/guard/decisions",
                      json={"app": "comfyui", "decision": "later"}), 400, "bad_request")


def test_host_decision(app: Any, engine: Any) -> None:
    stack = fake_stack(hung={"tts"})
    engine.parts["gpu_stack"] = stack
    assert_error(call(app, "POST", "/api/v1/hosts/asr/decision", json={"decision": "stop"}),
                 409, "conflict")
    assert call(app, "POST", "/api/v1/hosts/tts/decision",
                json={"decision": "keep_waiting"}).status_code == 202
    assert call(app, "POST", "/api/v1/hosts/tts/decision",
                json={"decision": "stop"}).status_code == 202
    assert stack.pool.calls == [("keep", "tts"), ("stop", "tts")]

    async def raced(host: str) -> str:
        raise host_pool.PoolError("not_hung", "It answered.", host=host)
    stack.pool.stop_hung = raced
    assert_error(call(app, "POST", "/api/v1/hosts/tts/decision", json={"decision": "stop"}),
                 409, "conflict")


def test_incidents_list_get_and_reveal(app: Any, engine: Any, monkeypatch: Any) -> None:
    a = add_incident(engine.db, "2026-01-01T00:00:00.000Z", "2026-01-01T01:00:00.000Z")
    b = add_incident(engine.db, "2026-01-02T00:00:00.000Z")
    c = add_incident(engine.db, "2026-01-03T00:00:00.000Z")
    body = call(app, "GET", "/api/v1/incidents").json()
    assert [i["id"] for i in body["incidents"]] == [c, b, a] and body["total"] == 3
    page = call(app, "GET", "/api/v1/incidents?limit=2").json()
    assert [i["id"] for i in page["incidents"]] == [c, b] and page["next_cursor"]
    rest = call(app, "GET", f"/api/v1/incidents?limit=2&cursor={page['next_cursor']}").json()
    assert [i["id"] for i in rest["incidents"]] == [a] and rest["next_cursor"] is None
    openn = call(app, "GET", "/api/v1/incidents?state=open").json()
    assert [i["id"] for i in openn["incidents"]] == [c, b] and openn["total"] == 2
    assert_error(call(app, "GET", "/api/v1/incidents?state=x"), 400, "bad_request")
    assert call(app, "GET", f"/api/v1/incidents/{a}").json()["incident"]["id"] == a
    assert_error(call(app, "GET", "/api/v1/incidents/i_nothere"), 404, "not_found")
    assert_error(call(app, "POST", f"/api/v1/incidents/{a}/reveal", json={}), 409, "conflict")
    folder = engine.paths.log_dir / "incidents" / a
    folder.mkdir(parents=True)
    shown: list[Any] = []
    monkeypatch.setattr(interop, "reveal_in_explorer", lambda p: shown.append(p))
    r = call(app, "POST", f"/api/v1/incidents/{a}/reveal", json={})
    assert r.status_code == 200 and r.json()["ok"] is True and shown == [folder]
    assert r.json()["path_win"]
