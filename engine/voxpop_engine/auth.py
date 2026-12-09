"""Localhost hardening (SPEC §5).

The engine listens on 127.0.0.1 only, but any web page the user opens in any browser can send
requests to localhost. So:

* **Host / Origin checks** on every request defeat DNS rebinding and cross-site requests: the
  ``Host`` header must name this port on 127.0.0.1 / localhost, and an ``Origin`` header, when a
  browser sends one, must be this engine's own origin. No CORS headers are ever sent.
* **Launcher secret**: the tray launcher writes a random secret as the first stdin line; admin
  calls carry it in ``X-VP-Launcher``. Only the launcher can call ``/api/v1/admin/*``. The
  engine proves it knows the secret through ``launch_token`` (SPEC §5.3.2) in ``/api/health``.
* **Nonce -> cookie**: the launcher registers a one-time nonce (single use, 120 s), opens Chrome
  at ``/#k=<nonce>`` and the page exchanges it at ``POST /api/v1/session`` for an ``HttpOnly;
  SameSite=Strict`` session cookie, which then authenticates fetch, ``<audio>``, EventSource and
  downloads alike. Sessions live in memory: an engine restart ends them.

``--dev-no-auth`` skips only the credential check; Host, Origin and Fetch Metadata checks and the
response headers apply in every mode (SPEC §5.2).
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
import re
import secrets
import threading
import time
from collections import OrderedDict
from collections.abc import Callable, MutableMapping
from typing import Any, Final

from starlette.datastructures import Headers
from starlette.requests import cookie_parser
from starlette.types import ASGIApp, Receive, Scope, Send

from .redact import register_secret, unregister_secret

log = logging.getLogger(__name__)

SESSION_COOKIE: Final = "vp_session"
LAUNCHER_HEADER: Final = "X-VP-Launcher"
NONCE_TTL_S: Final = 120.0
MAX_PENDING_NONCES: Final = 16     # the launcher registers one per window it opens
MAX_SESSIONS: Final = 64           # oldest sessions are forgotten beyond this
MIN_SECRET_LEN: Final = 43         # at least 256 bits (SPEC §5.3.1)
MAX_SECRET_LEN: Final = 128
# Unauthenticated API routes (method, path).
PUBLIC_ROUTES: Final = frozenset({("GET", "/api/health"), ("HEAD", "/api/health"),
                                  ("POST", "/api/v1/session")})
ADMIN_PREFIX: Final = "/api/v1/admin/"
LAUNCH_TOKEN_MESSAGE: Final = b"voxpop-launch-token-v1"
_SECRET_RE: Final = re.compile(r"^[A-Za-z0-9_-]{43,128}$")
_NONCE_RE: Final = re.compile(r"^[A-Za-z0-9_-]{22,128}$")
LOCAL_HOSTS: Final = ("127.0.0.1", "localhost")
FETCH_SITE_OK: Final = frozenset({"same-origin", "none"})
LOG_WINDOW_S: Final = 10.0
CSP: Final = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
              "img-src 'self' data: blob:; media-src 'self' blob:; font-src 'self'; "
              "connect-src 'self'; worker-src 'self' blob:; object-src 'none'; base-uri 'none'; "
              "form-action 'self'; frame-ancestors 'none'")
SECURITY_HEADERS: Final = (
    (b"x-content-type-options", b"nosniff"),
    (b"cross-origin-resource-policy", b"same-origin"),
    (b"referrer-policy", b"no-referrer"),
    (b"x-frame-options", b"DENY"),
    (b"content-security-policy", CSP.encode("ascii")),
)
_OWN_HEADERS: Final = frozenset(n for n, _ in SECURITY_HEADERS)


def is_api_path(path: str) -> bool:
    return path == "/api" or path.startswith("/api/")


def check_launcher_secret(secret: str) -> str:
    """Validate the launcher secret read from stdin; returns it or raises ValueError."""
    if not isinstance(secret, str) or not _SECRET_RE.fullmatch(secret):
        raise ValueError(f"the launcher secret must be {MIN_SECRET_LEN}-{MAX_SECRET_LEN} "
                         "characters of A-Z, a-z, 0-9, '-' or '_'")
    return secret


def launch_token(secret: str) -> str:
    """The first 16 bytes of HMAC-SHA256(secret, "voxpop-launch-token-v1"), base64url, 22 chars."""
    digest = hmac.new(secret.encode("utf-8"), LAUNCH_TOKEN_MESSAGE, hashlib.sha256).digest()
    return base64.urlsafe_b64encode(digest[:16]).rstrip(b"=").decode("ascii")


class AuthManager:
    """Nonces, sessions and the launcher secret, plus the Host/Origin rules for one port.

    Thread-safe (requests are handled on the event loop, but nothing here depends on that).
    """

    def __init__(self, *, launcher_secret: str | None, disabled: bool = False,
                 port: int | None = None, clock: Callable[[], float] = time.monotonic) -> None:
        self._secret = None if launcher_secret is None else check_launcher_secret(launcher_secret)
        self._launch_token = None if self._secret is None else launch_token(self._secret)
        if self._secret is not None:
            register_secret(self._secret)
            register_secret(self._launch_token)
        self.disabled = disabled
        self._clock = clock
        self._lock = threading.Lock()
        self._nonces: dict[str, float] = {}               # nonce -> expiry (clock time)
        self._sessions: OrderedDict[str, None] = OrderedDict()
        self._hosts: frozenset[str] = frozenset()
        self._origins: frozenset[str] = frozenset()
        if port is not None:
            self.set_port(port)

    # -- Host / Origin ------------------------------------------------------------------

    def set_port(self, port: int) -> None:
        """The port the engine actually bound (after any fallback)."""
        if isinstance(port, bool) or not isinstance(port, int) or not 0 < port < 65536:
            raise ValueError(f"port must be 1-65535, got {port!r}")
        self._hosts = frozenset(f"{host}:{port}" for host in LOCAL_HOSTS)
        self._origins = frozenset(f"http://{host}:{port}" for host in LOCAL_HOSTS)

    def host_allowed(self, host: str | None) -> bool:
        return host is not None and host.lower() in self._hosts

    def origin_allowed(self, origin: str) -> bool:
        return origin.lower() in self._origins

    @staticmethod
    def fetch_site_allowed(value: str | None) -> bool:
        return value is None or value.strip().lower() in FETCH_SITE_OK

    # -- launcher -------------------------------------------------------------------------

    @property
    def has_launcher(self) -> bool:
        return self._secret is not None

    @property
    def launch_token(self) -> str | None:
        """For ``/api/health``; None in dev mode (no secret)."""
        return None if self.disabled else self._launch_token

    def is_launcher(self, value: str | None) -> bool:
        """Constant-time comparison with the launcher secret."""
        if self._secret is None or value is None:
            return False
        return hmac.compare_digest(value.encode("utf-8", "replace"), self._secret.encode("utf-8"))

    # -- nonces and sessions ----------------------------------------------------------------

    def register_nonce(self, nonce: str) -> None:
        """Accept a one-time nonce from the launcher (valid for NONCE_TTL_S, single use)."""
        if not isinstance(nonce, str) or not _NONCE_RE.fullmatch(nonce):
            raise ValueError("nonce must be 22-128 characters of A-Z, a-z, 0-9, '-' or '_'")
        now = self._clock()
        with self._lock:
            self._purge_nonces(now)
            if len(self._nonces) >= MAX_PENDING_NONCES:
                oldest = min(self._nonces, key=self._nonces.__getitem__)
                del self._nonces[oldest]
                unregister_secret(oldest)
            self._nonces[nonce] = now + NONCE_TTL_S
        register_secret(nonce)

    def redeem_nonce(self, nonce: str) -> str | None:
        """Exchange a registered, unexpired nonce for a new session token (the nonce is used up).

        Returns None when the nonce is unknown, already used or expired.
        """
        if not isinstance(nonce, str):
            return None
        now = self._clock()
        with self._lock:
            self._purge_nonces(now)
            if self._nonces.pop(nonce, None) is None:
                return None
            unregister_secret(nonce)
            token = secrets.token_urlsafe(32)
            self._sessions[token] = None
            register_secret(token)
            while len(self._sessions) > MAX_SESSIONS:
                unregister_secret(self._sessions.popitem(last=False)[0])
            return token

    def is_session(self, token: str | None) -> bool:
        if not token:
            return False
        with self._lock:
            return token in self._sessions

    def _purge_nonces(self, now: float) -> None:
        for nonce in [n for n, expiry in self._nonces.items() if expiry <= now]:
            del self._nonces[nonce]
            unregister_secret(nonce)


def session_cookie_header(token: str) -> str:
    """The ``Set-Cookie`` value for a new session (SPEC §5)."""
    return f"{SESSION_COOKIE}={token}; HttpOnly; SameSite=Strict; Path=/"


class _RefusalLog:
    """At most one INFO line per (check, path) per LOG_WINDOW_S, then one line with the repeats."""

    def __init__(self, clock: Callable[[], float]) -> None:
        self._clock = clock
        self._seen: dict[tuple[str, str], tuple[float, int]] = {}

    def refused(self, method: str, path: str, status: int, check: str) -> None:
        now = self._clock()
        key = (check, path)
        start, suppressed = self._seen.get(key, (None, 0))
        if start is not None and now - start < LOG_WINDOW_S:
            self._seen[key] = (start, suppressed + 1)
            return
        if len(self._seen) > 256:
            self._seen.clear()
            suppressed = 0
        if suppressed:
            log.info("Refused %s %s (check: %s) %d more times in the last %.0f s", method, path,
                     check, suppressed, LOG_WINDOW_S)
        self._seen[key] = (now, 0)
        log.info("Refused %s %s with %d (check: %s)", method, path, status, check)


class AuthMiddleware:
    """ASGI middleware applying SPEC §5.2 to every HTTP request, in every mode.

    Pure ASGI (not BaseHTTPMiddleware) so streaming responses (SSE, audio) pass through
    untouched. With ``--dev-no-auth`` the credential check (4) is skipped; checks 1-3 and the
    response headers are not.
    """

    def __init__(self, app: ASGIApp, auth: AuthManager,
                 clock: Callable[[], float] = time.monotonic) -> None:
        self.app = app
        self.auth = auth
        self._refusals = _RefusalLog(clock)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def send_secured(message: MutableMapping[str, Any]) -> None:
            if message["type"] == "http.response.start":
                message = dict(message)
                message["headers"] = [
                    (n, v) for n, v in message.get("headers", [])
                    if n.lower() not in _OWN_HEADERS and n.lower() != b"server"
                    and not n.lower().startswith(b"access-control-")
                ] + list(SECURITY_HEADERS)
            await send(message)

        denied = self._check(scope)
        if denied is not None:
            await self._deny(scope, send_secured, *denied)
            return
        await self.app(scope, receive, send_secured)

    def _check(self, scope: Scope) -> tuple[int, str, str, str] | None:
        """``(status, code, message, check)`` for a refused request, else None."""
        headers = Headers(scope=scope)
        if not self.auth.host_allowed(headers.get("host")):
            return 403, "forbidden", "Host is not allowed", "host"
        origin = headers.get("origin")
        if origin is not None and not self.auth.origin_allowed(origin):
            return 403, "forbidden", "Origin is not allowed", "origin"
        if not self.auth.fetch_site_allowed(headers.get("sec-fetch-site")):
            return 403, "forbidden", "Cross-site requests are not allowed", "sec-fetch-site"
        if self.auth.disabled:
            return None
        path: str = scope["path"]
        if is_api_path(path) and headers.get("authorization") is not None:
            return (401, "unauthorized", "Outside-client tokens aren't enabled in this version.",
                    "credential")
        if is_api_path(path) and (scope["method"], path) not in PUBLIC_ROUTES:
            launcher = self.auth.is_launcher(headers.get(LAUNCHER_HEADER))
            if path.startswith(ADMIN_PREFIX):
                if not launcher:
                    return (401, "unauthorized", "This call is reserved for the VoxPop launcher",
                            "credential")
            elif not launcher:
                token = cookie_parser(headers.get("cookie", "")).get(SESSION_COOKIE)
                if not self.auth.is_session(token):
                    return (401, "unauthorized", "No session: open VoxPop from its desktop icon",
                            "credential")
        return None

    async def _deny(self, scope: Scope, send: Send, status: int, code: str, message: str,
                    check: str) -> None:
        # Never logs a header value (they are attacker-controlled).
        self._refusals.refused(scope["method"], scope["path"], status, check)
        body = json.dumps({"error": code, "message": message}).encode("utf-8")
        await send({"type": "http.response.start", "status": status,
                    "headers": [(b"content-type", b"application/json"),
                                (b"content-length", str(len(body)).encode("ascii")),
                                (b"cache-control", b"no-store")]})
        await send({"type": "http.response.body", "body": body})
