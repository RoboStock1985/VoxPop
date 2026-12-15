"""Launcher routes (SPEC §6.6, §5.3.4, §6.17 tests 6 and 8)."""
from __future__ import annotations

import time
from typing import Any

import pytest

from tests.test_app import call, make
from voxpop_engine.admission import WindowsMemory
from voxpop_engine.app import create_app
from voxpop_engine.routes.admin import QueueTracker
from voxpop_engine.scheduler import Scheduler, WorkStore

SECRET = "s" * 43
H = {"X-VP-Launcher": SECRET}
NONCE = "n" * 30


@pytest.fixture
def engine(paths: Any, db: Any) -> Any:
    return make(paths, db, disabled=False, secret=SECRET)


@pytest.fixture
def app(engine: Any) -> Any:
    return create_app(engine)


ROUTES = [("POST", "/api/v1/admin/nonces", {"nonce": NONCE}),
          ("GET", "/api/v1/admin/status", None),
          ("POST", "/api/v1/admin/host", {"win_free_ram_mb": 1, "win_total_ram_mb": 2}),
          ("POST", "/api/v1/admin/power", {"event": "resume"}),
          ("POST", "/api/v1/admin/queue", {"action": "pause"}),
          ("POST", "/api/v1/admin/unload", {}),
          ("POST", "/api/v1/admin/shutdown", {"mode": "graceful"})]


@pytest.mark.parametrize("method,url,body", ROUTES)
def test_needs_launcher_header(app: Any, method: str, url: str, body: Any) -> None:
    r = call(app, method, url, json=body)
    assert r.status_code == 401 and r.json()["error"] == "unauthorized"
    r = call(app, method, url, json=body, headers={"X-VP-Launcher": "x" * 43})
    assert r.status_code == 401


def test_nonce(app: Any, engine: Any) -> None:
    r = call(app, "POST", "/api/v1/admin/nonces", json={"nonce": NONCE}, headers=H)
    assert r.status_code == 200 and r.json() == {"ok": True, "expires_in_s": 120}
    assert engine.auth.redeem_nonce(NONCE) is not None
    r = call(app, "POST", "/api/v1/admin/nonces", json={"nonce": "bad!"}, headers=H)
    assert r.status_code == 400 and r.json()["error"] == "bad_request"


def test_status_idle_shape(app: Any) -> None:
    s = call(app, "GET", "/api/v1/admin/status", headers=H).json()["status"]
    assert s["ui_clients"] == 0 and s["busy"] is False and s["close_behaviour"] == "keep_running"
    assert s["work"] == {"paused": False, "paused_reason": None, "left": 0, "eta_s": None}
    assert s["gpu"]["lane_state"] == "idle" and s["alerts"] == []
    assert s["drain"] == {"leased_sections": 0, "bound_s": None}
    assert len(s["tooltip"]) <= 63


def test_status_follows_queue_and_settings(app: Any, engine: Any) -> None:
    store = WorkStore(engine.db)
    engine.parts["queue_tracker"].attach(store)
    item = store.enqueue(kind="canary", lane="gpu", origin="system", reason="x")
    s = call(app, "GET", "/api/v1/admin/status", headers=H).json()["status"]
    assert s["busy"] is True and s["work"]["left"] == 1
    store.dispatch(item["id"])
    store.finish(item["id"], {})
    s = call(app, "GET", "/api/v1/admin/status", headers=H).json()["status"]
    assert s["busy"] is False and s["work"]["left"] == 0
    r = call(app, "PATCH", "/api/v1/settings", json={"close_behaviour": "ask"}, headers=H)
    assert r.status_code == 200
    s = call(app, "GET", "/api/v1/admin/status", headers=H).json()["status"]
    assert s["close_behaviour"] == "ask"


def test_status_fast_with_10000_items_and_no_database(app: Any, engine: Any,
                                                      monkeypatch: pytest.MonkeyPatch) -> None:
    tracker: QueueTracker = engine.parts["queue_tracker"]
    for i in range(10_000):
        tracker.on_change({"id": f"w{i}", "status": "queued"})

    def boom(*a: Any, **k: Any) -> Any:
        raise AssertionError("the status route queried the database")
    monkeypatch.setattr(engine.db, "read", boom)
    monkeypatch.setattr(engine.db, "write", boom)
    call(app, "GET", "/api/v1/admin/status", headers=H)      # warm up
    t = time.perf_counter()
    r = call(app, "GET", "/api/v1/admin/status", headers=H)
    took = time.perf_counter() - t
    assert r.json()["status"]["work"]["left"] == 10_000
    assert took < 0.05, took


def test_host_report(app: Any, engine: Any) -> None:
    engine.parts["windows_memory"] = WindowsMemory()
    r = call(app, "POST", "/api/v1/admin/host", headers=H,
             json={"win_free_ram_mb": 8000, "win_total_ram_mb": 32000})
    assert r.status_code == 200 and r.json() == {"ok": True}
    assert engine.parts["windows_memory"].reading().state == "ok"
    r = call(app, "POST", "/api/v1/admin/host", headers=H,
             json={"win_free_ram_mb": -1, "win_total_ram_mb": 32000})
    assert r.status_code == 400
    assert call(app, "POST", "/api/v1/admin/host", headers=H,
                json={"win_free_ram_mb": 1, "win_total_ram_mb": 2, "x": 1}).status_code == 400


def test_queue_pause_resume_and_power(app: Any, engine: Any) -> None:
    r = call(app, "POST", "/api/v1/admin/queue", json={"action": "pause"}, headers=H)
    assert r.status_code == 503 or r.status_code >= 400    # no scheduler part yet
    engine.parts["scheduler"] = Scheduler(engine.db, start_paused=False)
    r = call(app, "POST", "/api/v1/admin/queue", json={"action": "pause"}, headers=H)
    assert r.status_code == 200 and r.json()["work"]["paused"] is True
    s = call(app, "GET", "/api/v1/admin/status", headers=H).json()["status"]
    assert s["work"]["paused"] is True and s["work"]["paused_reason"] == "owner"
    r = call(app, "POST", "/api/v1/admin/queue", json={"action": "resume"}, headers=H)
    assert r.json()["work"]["paused"] is False
    assert call(app, "POST", "/api/v1/admin/queue", json={"action": "x"}, headers=H).status_code == 400
    r = call(app, "POST", "/api/v1/admin/power", json={"event": "suspend"}, headers=H)
    assert r.status_code == 202 and r.json()["work"]["paused"] is True


def test_power_uses_sleep_watch(app: Any, engine: Any) -> None:
    calls: list[Any] = []

    class Watch:
        def suspend(self) -> None:
            calls.append("suspend")

        def resume(self, source: str = "x") -> bool:
            calls.append(("resume", source))
            return True
    engine.parts["sleep_watch"] = Watch()
    call(app, "POST", "/api/v1/admin/power", json={"event": "suspend"}, headers=H)
    call(app, "POST", "/api/v1/admin/power", json={"event": "resume"}, headers=H)
    assert calls == ["suspend", ("resume", "launcher")]


def test_unload_calls_part(app: Any, engine: Any) -> None:
    done: list[int] = []
    engine.parts["unload_idle"] = lambda: done.append(1)
    r = call(app, "POST", "/api/v1/admin/unload", json={}, headers=H)
    assert r.status_code == 202 and "lane" in r.json()["gpu"] and done == [1]
    assert call(app, "POST", "/api/v1/admin/unload", json={"a": 1}, headers=H).status_code == 400


def test_shutdown_then_status_still_answers(app: Any, engine: Any) -> None:
    r = call(app, "POST", "/api/v1/admin/shutdown", json={"mode": "session_ending"}, headers=H)
    assert r.status_code == 202 and r.json()["ok"] is True and "leased_sections" in r.json()["drain"]
    assert engine.stopping and engine.exit_reason == "session_ending"
    assert engine.parts["shutdown_mode"] == "session_ending"
    assert call(app, "GET", "/api/v1/state", headers=H).status_code == 503
    h = call(app, "GET", "/api/health").json()
    assert h["state"] == "stopping"
    s = call(app, "GET", "/api/v1/admin/status", headers=H)
    assert s.status_code == 200 and "stopping" in s.json()["status"]["tooltip"].lower() or "shutting" in s.json()["status"]["tooltip"].lower()
    assert call(app, "POST", "/api/v1/admin/shutdown", json={"mode": "bad"}, headers=H).status_code == 400
