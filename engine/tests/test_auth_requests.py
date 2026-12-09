"""Request checks and response headers (SPEC §5.2; §5.6 tests 1 and 6).

The middleware is driven over httpx's ASGI transport against a small Starlette app with one
route of each class (public, app, admin, audio, event stream, static file), in real and in
dev (--dev-no-auth) mode. No engine, no model, no GPU.
"""
from __future__ import annotations

import asyncio
import logging
import re
from collections.abc import Iterator
from pathlib import Path

import httpx
import pytest
from starlette.applications import Starlette
from starlette.responses import JSONResponse, Response, StreamingResponse
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from voxpop_engine.auth import (
    CSP,
    LAUNCHER_HEADER,
    SECURITY_HEADERS,
    SESSION_COOKIE,
    AuthManager,
    AuthMiddleware,
)

SECRET = "launcher-secret-" + "a1b2c3d4" * 4
PORT = 8642
BASE = f"http://127.0.0.1:{PORT}"
REPO = Path(__file__).resolve().parents[2]


async def _sse(request):  # type: ignore[no-untyped-def]
    async def gen():  # type: ignore[no-untyped-def]
        yield b"event: hello\ndata: {}\n\n"
    return StreamingResponse(gen(), media_type="text/event-stream")


def _app(static_dir: Path) -> Starlette:
    def ok(request):  # type: ignore[no-untyped-def]
        # A misbehaving route that tries to open CORS and name a server: the middleware strips both.
        return JSONResponse({"ok": True}, headers={"Access-Control-Allow-Origin": "*",
                                                    "Server": "evil", "X-Frame-Options": "ALLOWALL"})

    def audio(request):  # type: ignore[no-untyped-def]
        return Response(b"RIFF", media_type="audio/wav")

    def boom(request):  # type: ignore[no-untyped-def]
        return JSONResponse({"error": "not_found", "message": "no"}, status_code=404)

    return Starlette(routes=[
        Route("/api/health", ok),
        Route("/api/v1/session", ok, methods=["POST"]),
        Route("/api/v1/state", ok),
        Route("/api/v1/takes/t_1/audio", audio),
        Route("/api/v1/events", _sse),
        Route("/api/v1/missing", boom),
        Route("/api/v1/admin/status", ok),
        Mount("/", StaticFiles(directory=static_dir, html=True)),
    ])


@pytest.fixture(params=["real", "dev"])
def mode(request: pytest.FixtureRequest) -> str:
    return request.param


@pytest.fixture
def app(tmp_path: Path, mode: str) -> Iterator[AuthMiddleware]:
    (tmp_path / "index.html").write_text("<!doctype html><title>x</title>", encoding="utf-8")
    auth = AuthManager(launcher_secret=None if mode == "dev" else SECRET, port=PORT,
                       disabled=mode == "dev")
    yield AuthMiddleware(_app(tmp_path), auth)


def run(app, method: str, path: str, headers: dict[str, str] | None = None,  # type: ignore[no-untyped-def]
        mode: str = "real") -> httpx.Response:
    hdrs = {} if mode == "dev" else {LAUNCHER_HEADER: SECRET}
    hdrs.update(headers or {})

    async def go() -> httpx.Response:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url=BASE) as client:
            return await client.request(method, path, headers=hdrs)
    return asyncio.run(go())


ROUTES = [("GET", "/api/health"), ("POST", "/api/v1/session"), ("GET", "/api/v1/state"),
          ("GET", "/api/v1/takes/t_1/audio"), ("GET", "/api/v1/events"), ("GET", "/api/v1/admin/status"),
          ("GET", "/api/v1/missing"), ("GET", "/"), ("GET", "/index.html"), ("GET", "/nope.js")]

BAD = [
    {"Host": "evil.example"},
    {"Host": f"evil.example:{PORT}"},
    {"Host": f"127.0.0.1:{PORT + 1}"},
    {"Host": "127.0.0.1"},
    {"Origin": "http://evil.example"},
    {"Origin": f"http://127.0.0.1:{PORT + 1}"},
    {"Origin": f"https://127.0.0.1:{PORT}"},
    {"Origin": "null"},
    {"Sec-Fetch-Site": "cross-site"},
    {"Sec-Fetch-Site": "same-site"},
]
GOOD = [{}, {"Sec-Fetch-Site": "same-origin"}, {"Sec-Fetch-Site": "none"},
        {"Host": f"LOCALHOST:{PORT}"}, {"Origin": f"http://localhost:{PORT}"},
        {"Origin": f"http://127.0.0.1:{PORT}", "Sec-Fetch-Site": "same-origin"}]


@pytest.mark.parametrize(("method", "path"), ROUTES)
def test_bad_host_origin_fetch_site_are_refused(app, mode: str, method: str, path: str) -> None:  # type: ignore[no-untyped-def]
    for headers in BAD:
        response = run(app, method, path, headers, mode)
        assert response.status_code == 403, (headers, response.status_code)
        assert response.json()["error"] == "forbidden"
        assert headers_ok(response)


@pytest.mark.parametrize(("method", "path"), ROUTES)
def test_good_requests_pass(app, mode: str, method: str, path: str) -> None:  # type: ignore[no-untyped-def]
    for headers in GOOD:
        response = run(app, method, path, headers, mode)
        assert response.status_code != 403, (headers, path)
        assert response.status_code != 401


def test_checks_come_before_credentials(app, mode: str) -> None:  # type: ignore[no-untyped-def]
    # Without any credential, a cross-site request is 403, not 401; a clean one is 401 (real mode).
    response = httpx.Response(0)
    async def go() -> tuple[httpx.Response, httpx.Response]:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url=BASE) as c:
            return (await c.get("/api/v1/state", headers={"Sec-Fetch-Site": "cross-site"}),
                    await c.get("/api/v1/state"))
    cross, plain = asyncio.run(go())
    assert cross.status_code == 403
    assert plain.status_code == (200 if mode == "dev" else 401)
    del response


def test_a_session_cookie_cannot_cross_sites(tmp_path: Path) -> None:
    auth = AuthManager(launcher_secret=SECRET, port=PORT)
    auth.register_nonce("n" * 22)
    token = auth.redeem_nonce("n" * 22)
    assert token
    (tmp_path / "index.html").write_text("x", encoding="utf-8")
    app = AuthMiddleware(_app(tmp_path), auth)

    async def go(site: str) -> int:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url=BASE,
                                     cookies={SESSION_COOKIE: token}) as c:
            return (await c.get("/api/v1/state", headers={"Sec-Fetch-Site": site})).status_code
    assert asyncio.run(go("same-origin")) == 200
    assert asyncio.run(go("same-site")) == 403
    assert asyncio.run(go("cross-site")) == 403


# -- headers (§5.6 test 6) ------------------------------------------------------------------------

def headers_ok(response: httpx.Response) -> bool:
    for name, value in SECURITY_HEADERS:
        if response.headers.get_list(name.decode()) != [value.decode()]:
            return False
    return (not any(h.lower().startswith("access-control-") for h in response.headers)
            and "server" not in response.headers)


@pytest.mark.parametrize(("method", "path"), ROUTES)
def test_every_response_carries_the_headers(app, mode: str, method: str, path: str) -> None:  # type: ignore[no-untyped-def]
    response = run(app, method, path, None, mode)
    assert headers_ok(response), (path, dict(response.headers))


def test_header_values_match_the_spec(app, mode: str) -> None:  # type: ignore[no-untyped-def]
    h = run(app, "GET", "/api/v1/state", None, mode).headers
    assert h["x-content-type-options"] == "nosniff"
    assert h["cross-origin-resource-policy"] == "same-origin"
    assert h["referrer-policy"] == "no-referrer"
    assert h["x-frame-options"] == "DENY"          # a route's own value is replaced
    assert h["content-security-policy"] == CSP
    assert "frame-ancestors 'none'" in CSP and "script-src 'self';" in CSP


def test_unauthorised_and_error_responses_carry_the_headers(tmp_path: Path) -> None:
    (tmp_path / "index.html").write_text("x", encoding="utf-8")
    app = AuthMiddleware(_app(tmp_path), AuthManager(launcher_secret=SECRET, port=PORT))
    assert headers_ok(run(app, "GET", "/api/v1/state", {LAUNCHER_HEADER: "wrong"}))
    assert run(app, "GET", "/api/v1/state", {LAUNCHER_HEADER: "wrong"}).status_code == 401


def test_built_index_html_has_no_inline_script() -> None:
    index = REPO / "ui" / "dist" / "index.html"
    if not index.exists():
        pytest.skip("ui/dist is not built")
    html = index.read_text(encoding="utf-8")
    for tag in re.findall(r"<script\b[^>]*>(.*?)</script>", html, flags=re.S | re.I):
        assert tag.strip() == "", "inline script in index.html"
    assert not re.search(r"<script\b(?![^>]*\bsrc=)", html, flags=re.I)


# -- logging --------------------------------------------------------------------------------------

def test_refusals_are_logged_once_per_window_without_header_values(
        tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    (tmp_path / "index.html").write_text("x", encoding="utf-8")
    now = [100.0]
    app = AuthMiddleware(_app(tmp_path), AuthManager(launcher_secret=SECRET, port=PORT),
                         clock=lambda: now[0])
    caplog.set_level(logging.INFO, logger="voxpop_engine.auth")
    for _ in range(5):
        run(app, "GET", "/api/v1/state", {"Origin": "http://secret-evil.example"})
    assert len([r for r in caplog.records if "Refused" in r.message]) == 1
    now[0] += 11
    run(app, "GET", "/api/v1/state", {"Origin": "http://secret-evil.example"})
    messages = [r.getMessage() for r in caplog.records]
    assert len(messages) == 3 and "4 more times" in messages[1]
    assert not any("evil" in m for m in messages)
    assert all("origin" in m for m in messages)
