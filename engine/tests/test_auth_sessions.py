"""Credentials, nonces, sessions, launch token and dev mode (SPEC §5.3; §5.6 tests 2-5).

Driven over httpx's ASGI transport against a small Starlette app with the session route wired the
way the real app wires it, with a fake clock. No engine, no model, no GPU.
"""
from __future__ import annotations

import asyncio
import os
import secrets
import subprocess
import sys
from pathlib import Path

import httpx
import pytest
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route

from voxpop_engine import __main__ as m
from voxpop_engine import credentials
from voxpop_engine.auth import (
    LAUNCHER_HEADER,
    MAX_PENDING_NONCES,
    MAX_SESSIONS,
    NONCE_TTL_S,
    SESSION_COOKIE,
    AuthManager,
    AuthMiddleware,
    launch_token,
    session_cookie_header,
)
from voxpop_engine.paid import guard

SECRET = "0123456789abcdef" * 4
VECTOR = "k4TgV8sg9kdyIwh6qDSzVA"
PORT = 8642
BASE = f"http://127.0.0.1:{PORT}"
ENGINE_DIR = Path(__file__).resolve().parent.parent


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def nonce() -> str:
    return secrets.token_urlsafe(16)  # 22 characters


def make_app(auth: AuthManager) -> AuthMiddleware:
    async def session(request: Request) -> JSONResponse:
        body = await request.json()
        token = auth.redeem_nonce(body.get("nonce", "")) if not auth.disabled else None
        if auth.disabled:
            return JSONResponse({"ok": True})
        if token is None:
            return JSONResponse({"error": "unauthorized", "message": "expired"}, status_code=401)
        response = JSONResponse({"ok": True})
        response.headers["set-cookie"] = session_cookie_header(token)
        return response

    async def register(request: Request) -> JSONResponse:
        auth.register_nonce((await request.json())["nonce"])
        return JSONResponse({"ok": True})

    async def ok(request: Request) -> JSONResponse:
        return JSONResponse({"ok": True, "launch_token": auth.launch_token})

    app = Starlette(routes=[
        Route("/api/health", ok, methods=["GET", "HEAD"]),
        Route("/api/v1/session", session, methods=["POST"]),
        Route("/api/v1/admin/nonces", register, methods=["POST"]),
        Route("/api/v1/state", ok),
        Route("/api/v1/other", ok),
    ])
    return AuthMiddleware(app, auth, clock=auth._clock)


def call(app: AuthMiddleware, method: str, path: str, headers: dict[str, str] | None = None,
         cookie: str | None = None, json: object = None) -> httpx.Response:
    async def go() -> httpx.Response:
        transport = httpx.ASGITransport(app=app)
        cookies = {SESSION_COOKIE: cookie} if cookie else None
        async with httpx.AsyncClient(transport=transport, base_url=BASE, cookies=cookies) as c:
            return await c.request(method, path, headers=headers, json=json)
    return asyncio.run(go())


def sign_in(app: AuthMiddleware, n: str) -> str | None:
    r = call(app, "POST", "/api/v1/session", json={"nonce": n})
    if r.status_code != 200:
        assert r.status_code == 401
        return None
    cookie = r.headers["set-cookie"]
    assert cookie == f"{SESSION_COOKIE}={r.cookies[SESSION_COOKIE]}; HttpOnly; SameSite=Strict; Path=/"
    return r.cookies[SESSION_COOKIE]


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
def auth(clock: Clock) -> AuthManager:
    return AuthManager(launcher_secret=SECRET, port=PORT, clock=clock)


@pytest.fixture
def app(auth: AuthManager) -> AuthMiddleware:
    return make_app(auth)


L = {LAUNCHER_HEADER: SECRET}
ADMIN = ("POST", "/api/v1/admin/nonces")
APP_ROUTES = [("GET", "/api/v1/state"), ("GET", "/api/v1/other")]


# -- §5.6 test 2: credentials ----------------------------------------------------------------

def test_no_credential_or_a_wrong_one_gives_401(app: AuthMiddleware) -> None:
    for method, path in [ADMIN, *APP_ROUTES]:
        body = {"nonce": nonce()}
        assert call(app, method, path, json=body).status_code == 401
        assert call(app, method, path, {LAUNCHER_HEADER: SECRET[:-1] + "x"},
                    json=body).status_code == 401
        assert call(app, method, path, {LAUNCHER_HEADER: ""}, json=body).status_code == 401
        assert call(app, method, path, cookie="stale-session", json=body).status_code == 401


def test_authorization_header_is_refused_on_every_api_route(app: AuthMiddleware) -> None:
    for method, path in [ADMIN, *APP_ROUTES, ("GET", "/api/health"),
                         ("POST", "/api/v1/session")]:
        for extra in ({"Authorization": "Bearer vpc_" + "a" * 43}, {**L, "Authorization": "x"}):
            r = call(app, method, path, extra, json={"nonce": nonce()})
            assert r.status_code == 401, (path, extra)
            assert "Outside-client tokens aren't enabled" in r.json()["message"]


def test_launcher_header_opens_admin_and_app_routes(app: AuthMiddleware) -> None:
    assert call(app, *ADMIN, L, json={"nonce": nonce()}).status_code == 200
    for method, path in APP_ROUTES:
        assert call(app, method, path, L).status_code == 200


def test_a_session_opens_app_routes_only(app: AuthMiddleware, auth: AuthManager) -> None:
    n = nonce()
    auth.register_nonce(n)
    cookie = sign_in(app, n)
    assert cookie
    for method, path in APP_ROUTES:
        assert call(app, method, path, cookie=cookie).status_code == 200
    assert call(app, *ADMIN, cookie=cookie, json={"nonce": nonce()}).status_code == 401


def test_public_routes_need_no_credential(app: AuthMiddleware) -> None:
    assert call(app, "GET", "/api/health").status_code == 200
    assert call(app, "HEAD", "/api/health").status_code == 200
    assert call(app, "POST", "/api/v1/session", json={"nonce": nonce()}).status_code == 401  # app's


def test_unknown_api_paths_need_a_credential(app: AuthMiddleware) -> None:
    for path in ("/api/v1/nothing", "/api/whatever", "/api/v1/admin"):
        assert call(app, "GET", path).status_code == 401


def test_dev_mode_skips_credentials_and_sets_no_cookie() -> None:
    auth = AuthManager(launcher_secret=None, disabled=True, port=PORT)
    app = make_app(auth)
    for method, path in [ADMIN, *APP_ROUTES]:
        assert call(app, method, path, json={"nonce": nonce()}).status_code == 200
    r = call(app, "POST", "/api/v1/session", json={"nonce": "whatever"})
    assert r.status_code == 200 and r.json() == {"ok": True} and "set-cookie" not in r.headers


# -- §5.6 test 3: nonces and sessions -------------------------------------------------------

def test_nonce_registered_over_http_is_single_use(app: AuthMiddleware) -> None:
    n = nonce()
    assert call(app, *ADMIN, L, json={"nonce": n}).status_code == 200
    assert sign_in(app, n)
    assert sign_in(app, n) is None


def test_nonce_refused_after_120_seconds(app: AuthMiddleware, clock: Clock) -> None:
    fresh, stale = nonce(), nonce()
    call(app, *ADMIN, L, json={"nonce": fresh})
    call(app, *ADMIN, L, json={"nonce": stale})
    clock.now += NONCE_TTL_S - 0.5
    assert sign_in(app, fresh)
    clock.now += 1.0
    assert sign_in(app, stale) is None
    assert NONCE_TTL_S == 120


def test_a_17th_nonce_drops_the_oldest(auth: AuthManager, app: AuthMiddleware,
                                       clock: Clock) -> None:
    ns = []
    for _ in range(MAX_PENDING_NONCES + 1):
        ns.append(nonce())
        auth.register_nonce(ns[-1])
        clock.now += 1
    assert MAX_PENDING_NONCES == 16
    assert sign_in(app, ns[0]) is None
    assert all(sign_in(app, n) for n in ns[1:])


def test_a_65th_session_forgets_the_oldest(auth: AuthManager, app: AuthMiddleware) -> None:
    assert MAX_SESSIONS == 64
    tokens = []
    for _ in range(MAX_SESSIONS + 1):
        n = nonce()
        auth.register_nonce(n)
        tokens.append(sign_in(app, n))
    assert len(set(tokens)) == 65 and all(len(t) == 43 for t in tokens)
    assert call(app, "GET", "/api/v1/state", cookie=tokens[0]).status_code == 401
    assert call(app, "GET", "/api/v1/state", cookie=tokens[1]).status_code == 200
    assert call(app, "GET", "/api/v1/state", cookie=tokens[-1]).status_code == 200


def test_sessions_do_not_expire_when_idle(auth: AuthManager, app: AuthMiddleware,
                                          clock: Clock) -> None:
    n = nonce()
    auth.register_nonce(n)
    cookie = sign_in(app, n)
    clock.now += 7 * 24 * 3600
    assert call(app, "GET", "/api/v1/state", cookie=cookie).status_code == 200


def test_an_engine_restart_ends_every_session(auth: AuthManager, app: AuthMiddleware,
                                              clock: Clock) -> None:
    n = nonce()
    auth.register_nonce(n)
    cookie = sign_in(app, n)
    assert call(app, "GET", "/api/v1/state", cookie=cookie).status_code == 200
    restarted = make_app(AuthManager(launcher_secret=SECRET, port=PORT, clock=clock))
    assert call(restarted, "GET", "/api/v1/state", cookie=cookie).status_code == 401


def test_token_formats() -> None:
    a = AuthManager(launcher_secret=SECRET)
    n = nonce()
    a.register_nonce(n)
    token = a.redeem_nonce(n)
    assert token and len(token) == 43
    for short in ("x" * 21, "x" * 129, "bad nonce " * 3):
        with pytest.raises(ValueError):
            a.register_nonce(short)
    a.register_nonce("n" * 22)
    for bad in ("x" * 42, "x" * 129, "y" * 42 + "!"):
        with pytest.raises(ValueError):
            AuthManager(launcher_secret=bad)
    AuthManager(launcher_secret="x" * 43)
    AuthManager(launcher_secret="x" * 128)


def test_live_credentials_are_registered_with_the_redactor(auth: AuthManager) -> None:
    from voxpop_engine.redact import redact_text
    n = nonce()
    auth.register_nonce(n)
    assert n not in redact_text(f"pending {n}")
    token = auth.redeem_nonce(n)
    text = redact_text(f"{SECRET} {auth.launch_token} {token}")
    assert SECRET not in text and auth.launch_token not in text and token not in text


# -- §5.6 test 4: launch token --------------------------------------------------------------

def test_launch_token_vector_and_health(app: AuthMiddleware, auth: AuthManager) -> None:
    assert launch_token(SECRET) == VECTOR and len(VECTOR) == 22
    assert auth.launch_token == VECTOR
    assert call(app, "GET", "/api/health").json()["launch_token"] == VECTOR


def test_launch_token_is_null_in_dev_mode() -> None:
    auth = AuthManager(launcher_secret=None, disabled=True, port=PORT)
    assert auth.launch_token is None
    assert call(make_app(auth), "GET", "/api/health").json()["launch_token"] is None


def test_launch_token_and_secret_never_reach_stdout(tmp_path: Path) -> None:
    cmd = [sys.executable, "-m", "voxpop_engine", "--fake", "--home", str(tmp_path / "home"),
           "--library", str(tmp_path / "lib"), "--launcher-stdin", "--ports", "8685"]
    env = {**os.environ, "HOME": str(tmp_path), "VOXPOP_HOME": str(tmp_path / "install")}
    for k in [k for k in env if k.startswith("VOXPOP_") and k != "VOXPOP_HOME"]:
        del env[k]
    p = subprocess.run(cmd, cwd=ENGINE_DIR, env=env, input=SECRET.encode() + b"\n",
                       capture_output=True, timeout=90)
    assert b"VP_READY" in p.stdout
    for stream in (p.stdout, p.stderr):
        assert SECRET.encode() not in stream and VECTOR.encode() not in stream


# -- §5.6 test 5: dev mode ------------------------------------------------------------------

def _refused(*argv: str) -> None:
    with pytest.raises(m.StartupError) as e:
        m.parse_args(list(argv))
    assert e.value.code == "startup"


@pytest.mark.parametrize("port", range(8680, 8686))
def test_dev_mode_refused_on_desktop_ports(port: int) -> None:
    _refused("--dev-no-auth", "--fake", "--port", str(port))


def test_dev_mode_refused_with_launcher_stdin_and_bind_wsl_ip() -> None:
    assert m.parse_args(["--dev-no-auth", "--fake", "--port", "8691"]).candidates == [8691]
    _refused("--dev-no-auth", "--fake", "--port", "8691", "--launcher-stdin")
    _refused("--dev-no-auth", "--fake", "--port", "8691", "--bind-wsl-ip")


def test_without_dev_mode_the_launcher_is_required() -> None:
    _refused("--fake", "--port", "8691")


def test_dev_mode_leaves_a_planted_key_file_unopened(tmp_path: Path,
                                                     monkeypatch: pytest.MonkeyPatch) -> None:
    keys = tmp_path / "secrets" / "keys.json"
    keys.parent.mkdir()
    keys.write_text('{"schema": 1, "anthropic": "sk-ant-planted-key-0000000000"}', encoding="utf-8")
    touched: list[object] = []

    def trap(self: Path, *a: object, **k: object) -> None:
        touched.append(self)
        raise AssertionError(f"touched {self}")
    for name in ("lstat", "stat", "read_text", "read_bytes", "open", "exists", "is_file"):
        monkeypatch.setattr(Path, name, trap)
    assert credentials.key_file_state(tmp_path, dev=True)[0] == "disabled"
    assert credentials.key_file_state(tmp_path, fake=True)[0] == "disabled"
    assert touched == []


def test_paid_constructors_raise_in_dev_mode() -> None:
    guard.install()
    try:
        assert guard.active()
        with pytest.raises(guard.PaidCallRefused):
            guard.check("anthropic")
        for mod, cls in guard.GUARDED:
            try:
                klass = getattr(__import__(mod), cls)
            except (ImportError, AttributeError):
                continue
            with pytest.raises(guard.PaidCallRefused):
                klass(api_key="not-a-key")
    finally:
        guard.uninstall()
