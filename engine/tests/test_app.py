"""API core (SPEC §6.1-§6.3, §6.5, §6.15, §6.17 tests 2, 6 (503 part), 7)."""
from __future__ import annotations

import asyncio
import dataclasses
import json
import time
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi import FastAPI, Query

from voxpop_engine import app as app_mod
from voxpop_engine.app import (Body, Conflict, Engine, build_engine, create_app, decode_cursor,
                               encode_cursor, page_limit, path_id)
from voxpop_engine.auth import AuthManager

PORT = 8641
BASE = f"http://127.0.0.1:{PORT}"
SECRET = "s" * 43


class Thing(Body):
    name: str
    size: int = 1


def make(paths: Any, db: Any, *, disabled: bool = True, secret: str | None = None) -> Engine:
    if paths.ui_dist.joinpath("index.html").is_file() and not getattr(paths, "_vp_empty", False):
        paths = dataclasses.replace(paths, ui_dist=paths.app_home / "no-ui-dist")
    auth = AuthManager(launcher_secret=secret, disabled=disabled, port=PORT)
    return build_engine(paths, db, fake=True, auth=auth)


def demo_routes(app: FastAPI, engine: Engine) -> None:
    @app.post("/api/v1/things")
    async def post_thing(body: Thing) -> dict[str, Any]:
        return {"thing": {"name": body.name, "size": body.size}}

    @app.get("/api/v1/things")
    async def list_things(limit: str | None = Query(None),
                          cursor: str | None = Query(None)) -> dict[str, Any]:
        return {"things": [], "limit": page_limit(limit), "position": decode_cursor(cursor),
                "next_cursor": None}

    @app.get("/api/v1/things/{thing_id}")
    async def get_thing(thing_id: str) -> dict[str, Any]:
        path_id(thing_id, "t", "thing")
        return {"thing": {"id": thing_id}}

    @app.get("/api/v1/conflict")
    async def conflict() -> dict[str, Any]:
        raise Conflict("Not in this state.", details={"state": "x"})

    @app.get("/api/v1/boom")
    async def boom() -> dict[str, Any]:
        raise RuntimeError("secret detail sk-ant-abcdefghijklmnop")

    @app.get("/api/v1/list")
    async def not_object() -> Any:
        return [1]

    @app.get("/api/v1/admin/status")
    async def admin_status() -> dict[str, Any]:
        return {"ok": True}


def client(app: FastAPI) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app, raise_app_exceptions=False),
                             base_url=BASE)


def run(coro: Any) -> Any:
    return asyncio.run(coro)


@pytest.fixture
def engine(paths: Any, db: Any) -> Engine:
    return make(paths, db)


@pytest.fixture
def app(engine: Engine) -> FastAPI:
    return create_app(engine, extra_routes=[demo_routes])


def call(app: FastAPI, method: str, url: str, **kw: Any) -> httpx.Response:
    async def go() -> httpx.Response:
        async with client(app) as c:
            return await c.request(method, url, **kw)
    return run(go())


def assert_error(r: httpx.Response, status: int, code: str) -> dict[str, Any]:
    assert r.status_code == status, r.text
    body = r.json()
    assert body["error"] == code and isinstance(body["message"], str) and "details" in body
    assert r.headers["cache-control"] == "no-store"
    assert r.headers["content-type"] == "application/json; charset=utf-8"
    return body


# -- §6.17 test 2: requests ---------------------------------------------------------------------

def test_unknown_body_field_is_400(app: FastAPI) -> None:
    r = call(app, "POST", "/api/v1/things", json={"name": "a", "bogus": 1})
    body = assert_error(r, 400, "bad_request")
    assert "bogus" in body["message"] and "1" not in body["message"].replace("bogus", "")


def test_good_post_and_headers(app: FastAPI) -> None:
    r = call(app, "POST", "/api/v1/things", json={"name": "a"})
    assert r.status_code == 200 and r.json() == {"thing": {"name": "a", "size": 1}}
    assert r.headers["content-type"] == "application/json; charset=utf-8"
    assert r.headers["cache-control"] == "no-store"


def test_unknown_query_param_is_400(app: FastAPI) -> None:
    assert_error(call(app, "GET", "/api/v1/things?bogus=1"), 400, "bad_request")
    assert call(app, "GET", "/api/v1/things?limit=5").json()["limit"] == 5
    assert_error(call(app, "GET", "/api/health?x=1"), 400, "bad_request")


def test_wrong_content_type_is_415(app: FastAPI) -> None:
    r = call(app, "POST", "/api/v1/things", content=b'{"name":"a"}',
             headers={"content-type": "text/plain"})
    assert assert_error(r, 415, "unsupported_media_type")["details"] == {
        "expected": "application/json"}
    r = call(app, "POST", "/api/v1/things", content=b'{"name":"a"}')
    assert r.status_code == 415
    ok = call(app, "POST", "/api/v1/things", content=b'{"name":"a"}',
              headers={"content-type": "application/json; charset=utf-8"})
    assert ok.status_code == 200
    bad = call(app, "POST", "/api/v1/things", content=b'{"name":"a"}',
               headers={"content-type": "application/json; charset=latin-1"})
    assert bad.status_code == 415


def test_oversized_body_is_413(app: FastAPI) -> None:
    big = json.dumps({"name": "x" * (1024 * 1024)}).encode()
    assert_error(call(app, "POST", "/api/v1/things", content=big,
                      headers={"content-type": "application/json"}), 413, "too_large")

    async def chunks() -> Any:  # chunked: no Content-Length to check
        for _ in range(17):
            yield b" " * (64 * 1024)
    r = call(app, "POST", "/api/v1/things", content=chunks(),
             headers={"content-type": "application/json"})
    assert_error(r, 413, "too_large")
    just = json.dumps({"name": "x" * (1024 * 1024 - 100)}).encode()
    assert call(app, "POST", "/api/v1/things", content=just,
                headers={"content-type": "application/json"}).status_code == 200


def test_body_must_be_an_object(app: FastAPI) -> None:
    for raw in (b"[1]", b'"s"', b"3", b"null", b"{", b"\xff"):
        r = call(app, "POST", "/api/v1/things", content=raw,
                 headers={"content-type": "application/json"})
        assert_error(r, 400, "bad_request")


def test_malformed_id_is_404(app: FastAPI) -> None:
    for bad in ("nope", "t_123", "x_0123456789abcdef", "t_0123456789ABCDEF", "t_%20"):
        assert_error(call(app, "GET", f"/api/v1/things/{bad}"), 404, "not_found")
    assert call(app, "GET", "/api/v1/things/t_0123456789abcdef").status_code == 200


def test_cursor_and_limit(app: FastAPI) -> None:
    cur = encode_cursor({"after": "t_0123456789abcdef", "n": 3})
    assert decode_cursor(cur) == {"after": "t_0123456789abcdef", "n": 3}
    assert decode_cursor(None) is None
    assert call(app, "GET", f"/api/v1/things?cursor={cur}").json()["position"]["n"] == 3
    assert_error(call(app, "GET", "/api/v1/things?cursor=!!!"), 400, "bad_request")
    for limit in ("0", "501", "abc", "1.5", "-1"):
        assert_error(call(app, "GET", f"/api/v1/things?limit={limit}"), 400, "bad_request")
    assert call(app, "GET", "/api/v1/things?limit=500").json()["limit"] == 500
    assert call(app, "GET", "/api/v1/things").json()["limit"] == 100


def test_error_shapes(app: FastAPI) -> None:
    body = assert_error(call(app, "GET", "/api/v1/conflict"), 409, "conflict")
    assert body["details"] == {"state": "x"}
    assert_error(call(app, "GET", "/api/v1/nothing"), 404, "not_found")
    assert_error(call(app, "DELETE", "/api/v1/things/t_0123456789abcdef"), 405,
                 "method_not_allowed")


def test_unexpected_error_hides_text(app: FastAPI) -> None:
    body = assert_error(call(app, "GET", "/api/v1/boom"), 500, "internal")
    ref = body["details"]["ref"]
    assert len(ref) == 8 and ref in body["message"]
    assert "secret detail" not in json.dumps(body) and "sk-ant" not in json.dumps(body)
    assert_error(call(app, "GET", "/api/v1/list"), 500, "internal")  # arrays aren't bodies


def test_message_redaction(app: FastAPI, engine: Engine) -> None:
    r = app_mod.error_response(400, "bad_request", "bad key sk-ant-abcdefghijklmnop here",
                               {"url": "http://x/y?key=abc"})
    body = json.loads(r.body)
    assert "sk-ant" not in body["message"] and "[redacted]" in body["message"]
    assert "abc" not in body["details"]["url"]
    long = app_mod.error_response(400, "bad_request", "x" * 5000)
    assert len(json.loads(long.body)["message"]) <= 1000
    assert app_mod.describe_value("a" * 40) == "a value of 40 characters"
    assert app_mod.describe_value("abc") == "'abc'"


# -- §6.5 health and session ------------------------------------------------------------------

def test_health_shape_dev(app: FastAPI) -> None:
    r = call(app, "GET", "/api/health")
    assert r.status_code == 200
    assert r.json() == {"ok": True, "app": "voxpop", "version": "0.0.1", "state": "ready",
                        "api": [{"major": 1, "version": "1.0", "base": "/api/v1"}],
                        "launch_token": None}
    assert call(app, "HEAD", "/api/health").status_code == 200


def test_health_needs_no_credential_and_has_launch_token(paths: Any, db: Any) -> None:
    eng = make(paths, db, disabled=False, secret=SECRET)
    app = create_app(eng)
    r = call(app, "GET", "/api/health")
    assert r.status_code == 200
    from voxpop_engine.auth import launch_token
    assert r.json()["launch_token"] == launch_token(SECRET)
    assert call(app, "GET", "/api/v1/nothing").status_code == 401


def test_session_route(paths: Any, db: Any) -> None:
    eng = make(paths, db, disabled=False, secret=SECRET)
    app = create_app(eng)
    nonce = "n" * 22
    eng.auth.register_nonce(nonce)
    r = call(app, "POST", "/api/v1/session", json={"nonce": nonce})
    assert r.status_code == 200 and r.json() == {"ok": True}
    cookie = r.headers["set-cookie"]
    assert "HttpOnly" in cookie and "SameSite=Strict" in cookie
    again = call(app, "POST", "/api/v1/session", json={"nonce": nonce})
    assert_error(again, 401, "unauthorized")
    assert_error(call(app, "POST", "/api/v1/session", json={"nonce": nonce, "x": 1}), 400,
                 "bad_request")
    dev = create_app(make(paths, db))
    assert call(dev, "POST", "/api/v1/session", json={"nonce": "whatever"}).json() == {"ok": True}


# -- §6.17 test 7: health with a failing database -----------------------------------------------

def test_health_within_100ms_with_broken_database(paths: Any) -> None:
    class BrokenDb:
        def __getattr__(self, name: str) -> Any:
            raise RuntimeError("database unavailable")

    eng = build_engine(paths, BrokenDb(), fake=True,  # type: ignore[arg-type]
                       auth=AuthManager(launcher_secret=None, disabled=True, port=PORT))
    app = create_app(eng)
    call(app, "GET", "/api/health")  # warm up
    start = time.perf_counter()
    r = call(app, "GET", "/api/health")
    assert r.status_code == 200 and r.json()["ok"] is True
    assert time.perf_counter() - start < 0.1


# -- §6.17 test 6: shutdown (503 part) ----------------------------------------------------------

def test_stopping_answers_503_except_health_and_admin(app: FastAPI, engine: Engine) -> None:
    assert call(app, "GET", "/api/v1/things?limit=1").status_code == 200
    engine.request_shutdown("test")
    assert engine.exit_reason == "test" and engine.stopping
    for method, url in (("GET", "/api/v1/things"), ("POST", "/api/v1/session"),
                        ("GET", "/api/v1/nothing"), ("GET", "/")):
        assert_error(call(app, method, url, **({"json": {"nonce": "x"}} if method == "POST"
                                              else {})), 503, "unavailable")
    h = call(app, "GET", "/api/health")
    assert h.status_code == 200 and h.json()["state"] == "stopping" and h.json()["ok"] is False
    assert call(app, "GET", "/api/v1/admin/status").status_code == 200
    engine.request_shutdown("second")
    assert engine.exit_reason == "test"  # the first reason wins


def test_stop_services_stops_parts_and_events(paths: Any, db: Any) -> None:
    stopped: list[str] = []

    class Part:
        async def shutdown(self) -> None:
            stopped.append("part")

    eng = build_engine(paths, db, fake=True, part=Part(),
                       auth=AuthManager(launcher_secret=None, disabled=True, port=PORT))
    run(eng.stop_services())
    assert stopped == ["part"] and eng.events.closed
    with pytest.raises(app_mod.Unavailable):
        eng.part("missing")


# -- §6.15 static UI ----------------------------------------------------------------------------

def test_static_ui(paths: Any, db: Any, tmp_path: Path) -> None:
    dist = paths.app_home / "ui-dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<html>app</html>")
    (dist / "assets" / "a-1.js").write_text("x")
    (dist / "robots.txt").write_text("r")
    eng = make(paths, db)
    eng.paths = dataclasses.replace(paths, ui_dist=dist)
    app = create_app(eng)
    a = call(app, "GET", "/assets/a-1.js")
    assert a.headers["cache-control"] == "public, max-age=31536000, immutable"
    assert call(app, "GET", "/robots.txt").headers["cache-control"] == "no-cache"
    root = call(app, "GET", "/")
    assert root.text == "<html>app</html>" and root.headers["cache-control"] == "no-cache"
    assert call(app, "GET", "/some/route").text == "<html>app</html>"
    assert_error(call(app, "GET", "/missing.js"), 404, "not_found")
    assert_error(call(app, "GET", "/../../etc/passwd.txt"), 404, "not_found")
    assert_error(call(app, "POST", "/anything"), 405, "method_not_allowed")
    assert_error(call(app, "GET", "/api/v1/unknown"), 404, "not_found")
    assert call(app, "HEAD", "/").status_code == 200
    assert call(app, "GET", "/").headers["x-content-type-options"] == "nosniff"


def test_ui_not_built(paths: Any, db: Any) -> None:
    app = create_app(make(paths, db))
    r = call(app, "GET", "/")
    assert r.status_code == 200 and "UI not built" in r.text and "setup\\install.ps1" in r.text


def test_no_docs_routes(app: FastAPI) -> None:
    for url in ("/docs", "/redoc", "/openapi.json"):
        r = call(app, "GET", url)
        assert "UI not built" in r.text and "swagger" not in r.text.lower()
