"""The HTTP API core (SPEC §6.1-§6.3, §6.5, §6.15, §1.5, §5.4.4 item 3).

Holds the ``Engine`` (every long-lived part, plus the shutdown request), the error model, the
request rules every route shares, the public routes (health, session) and the static UI. Route
modules in ``routes/`` add the rest through ``register(app, engine)``.

Request rules (§6.2), enforced here so no route has to remember them:

* a request with a body must be ``application/json`` (415), at most 1 MiB (413), a JSON object
  (400); unknown fields are refused by ``Body`` models (400);
* a query parameter the route doesn't document is 400 (``reject_unknown_query``);
* a malformed id in a path is 404 (``path_id``);
* every JSON body and error carries ``Cache-Control: no-store``; success bodies are objects;
* once shutdown begins every route but ``GET /api/health`` and ``/api/v1/admin/*`` is 503.
"""
from __future__ import annotations

import asyncio
import base64
import json
import logging
import re
import threading
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Final

from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response
from pydantic import BaseModel, ConfigDict
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.routing import Match
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from . import config, ids
from .auth import ADMIN_PREFIX, AuthManager, AuthMiddleware, is_api_path, session_cookie_header
from .db import Database
from .events import EventBus
from .redact import new_error_ref, redact_text, unexpected_error_body

log = logging.getLogger(__name__)

API_VERSIONS: Final = ({"major": 1, "version": "1.0", "base": "/api/v1"},)
MAX_BODY_BYTES: Final = 1024 * 1024
MAX_MESSAGE_CHARS: Final = 1000
MAX_QUOTED_CHARS: Final = 32
DEFAULT_LIMIT: Final = 100
MAX_LIMIT: Final = 500
JSON_TYPE: Final = "application/json; charset=utf-8"
BODY_METHODS: Final = frozenset({"POST", "PUT", "PATCH", "DELETE"})

UI_NOT_BUILT_HTML: Final = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>VoxPop</title>
<style>body{background:#0b0c1a;color:#e8e8f0;font:16px system-ui,sans-serif;margin:3rem}
code{color:#3ee6e6}</style></head>
<body><h1>VoxPop</h1><p>UI not built — run <code>setup\\install.ps1</code></p></body></html>
"""


# ---------------------------------------------------------------------------
# Errors (SPEC §1.5)
# ---------------------------------------------------------------------------

class ApiError(Exception):
    """VoxPop's own error type: an HTTP status, a stable code, a message VoxPop wrote."""

    status: int = 500
    code: str = "internal"

    def __init__(self, message: str, *, details: dict[str, Any] | None = None,
                 status: int | None = None, code: str | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.details = details or {}
        if status is not None:
            self.status = status
        if code is not None:
            self.code = code


def _kind(status: int, code: str) -> type[ApiError]:
    return type(code.title().replace("_", ""), (ApiError,), {"status": status, "code": code})


BadRequest = _kind(400, "bad_request")
Unauthorized = _kind(401, "unauthorized")
Forbidden = _kind(403, "forbidden")
NotFound = _kind(404, "not_found")
FileMissing = _kind(404, "file_missing")
MethodNotAllowed = _kind(405, "method_not_allowed")
Conflict = _kind(409, "conflict")
TooLarge = _kind(413, "too_large")
UnsupportedMediaType = _kind(415, "unsupported_media_type")
RangeNotSatisfiable = _kind(416, "range_not_satisfiable")
Unavailable = _kind(503, "unavailable")

_STATUS_CODES: Final = {400: "bad_request", 401: "unauthorized", 403: "forbidden",
                        404: "not_found", 405: "method_not_allowed", 409: "conflict",
                        413: "too_large", 415: "unsupported_media_type",
                        416: "range_not_satisfiable", 503: "unavailable"}
_STATUS_MESSAGES: Final = {404: "There's nothing at that address.",
                           405: "That method isn't allowed here."}


def _clean(value: Any) -> Any:
    """Redact every string inside a details value."""
    if isinstance(value, str):
        return redact_text(value)
    if isinstance(value, dict):
        return {k: _clean(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_clean(v) for v in value]
    return value


def describe_value(text: str) -> str:
    """A submitted value for a message: quoted if short after redaction, else described."""
    shown = redact_text(text)
    if len(shown) <= MAX_QUOTED_CHARS:
        return repr(shown)
    return f"a value of {len(text)} characters"


class Utf8JSONResponse(JSONResponse):
    """``application/json; charset=utf-8``; a success body must be an object (§6.2)."""

    media_type = JSON_TYPE

    def render(self, content: Any) -> bytes:
        if not isinstance(content, dict):
            raise TypeError("a JSON response body must be an object")
        return json.dumps(content, ensure_ascii=False, allow_nan=False,
                          separators=(",", ":")).encode("utf-8")


def error_response(status: int, code: str, message: str,
                   details: dict[str, Any] | None = None) -> Response:
    message = redact_text(message)
    if len(message) > MAX_MESSAGE_CHARS:
        message = message[:MAX_MESSAGE_CHARS - 1] + "…"
    return Utf8JSONResponse({"error": code, "message": message, "details": _clean(details or {})},
                            status_code=status, headers={"Cache-Control": "no-store"})


def _validation_message(exc: RequestValidationError) -> str:
    """Field paths and rules only, never the input (§5.4.4 item 4)."""
    parts = []
    for error in exc.errors():
        location = ".".join(str(p) for p in error.get("loc", ()) if p not in ("body", "query"))
        rule = str(error.get("msg", "invalid"))
        parts.append(f"{location}: {rule}" if location else rule)
    return "; ".join(parts) or "The request isn't valid."


def _install_error_handlers(app: FastAPI) -> None:
    async def api_error(_: Request, exc: Exception) -> Response:
        assert isinstance(exc, ApiError)
        return error_response(exc.status, exc.code, exc.message, exc.details)

    async def validation(_: Request, exc: Exception) -> Response:
        assert isinstance(exc, RequestValidationError)
        return error_response(400, "bad_request", _validation_message(exc))

    async def http_error(_: Request, exc: Exception) -> Response:
        assert isinstance(exc, StarletteHTTPException)
        code = _STATUS_CODES.get(exc.status_code, "bad_request" if exc.status_code < 500
                                 else "internal")
        return error_response(exc.status_code, code,
                              _STATUS_MESSAGES.get(exc.status_code, "The request was refused."))

    app.add_exception_handler(ApiError, api_error)
    app.add_exception_handler(RequestValidationError, validation)
    app.add_exception_handler(StarletteHTTPException, http_error)


class InternalErrorMiddleware:
    """An unexpected exception becomes a 500 with a ref and no exception text (§5.4.4 item 3)."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        started = False

        async def tracking_send(message: Message) -> None:
            nonlocal started
            if message["type"] == "http.response.start":
                started = True
            await send(message)

        try:
            await self.app(scope, receive, tracking_send)
        except Exception:
            ref = new_error_ref()
            log.exception("Unhandled error in %s %s (ref %s)", scope.get("method"),
                          scope.get("path"), ref)
            if started:
                raise
            message, details = unexpected_error_body(ref)
            await error_response(500, "internal", message, details)(scope, receive, send)


# ---------------------------------------------------------------------------
# Request rules (SPEC §6.2)
# ---------------------------------------------------------------------------

class Body(BaseModel):
    """Base of every request model: an unknown field is an error (§1.4.2)."""

    model_config = ConfigDict(extra="forbid")


_JSON_CT_RE: Final = re.compile(
    r"^application/json\s*(;\s*charset\s*=\s*\"?utf-8\"?\s*)?$", re.IGNORECASE)


class RequestRulesMiddleware:
    """Shutdown 503, body type/size/shape, and ``Cache-Control: no-store`` on API JSON.

    The body is read here (at most 1 MiB) and replayed to the route, so every route gets the same
    answers. Applies to ``/api/`` paths only; ``raw_body_prefixes`` lists upload routes (M1a+) that
    state their own type and limit.
    """

    def __init__(self, app: ASGIApp, engine: Engine,
                 raw_body_prefixes: Iterable[str] = ()) -> None:
        self.app = app
        self.engine = engine
        self.raw_body_prefixes = tuple(raw_body_prefixes)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        path: str = scope["path"]
        api = is_api_path(path)

        async def reply(response: Response) -> None:
            await response(scope, receive, send)

        if self.engine.stopping and path != "/api/health" and not path.startswith(ADMIN_PREFIX):
            await reply(error_response(503, "unavailable",
                                       "VoxPop is shutting down. Open it again from its icon."))
            return

        async def send_cached(message: Message) -> None:
            if api and message["type"] == "http.response.start":
                headers = list(message.get("headers", []))
                names = {n.lower() for n, _ in headers}
                json_body = any(n.lower() == b"content-type"
                                and v.lower().startswith(b"application/json") for n, v in headers)
                if json_body and b"cache-control" not in names:
                    headers.append((b"cache-control", b"no-store"))
                    message = {**message, "headers": headers}
            await send(message)

        if (not api or scope["method"] not in BODY_METHODS
                or path.startswith(self.raw_body_prefixes or ("\0",))):
            await self.app(scope, receive, send_cached)
            return

        chunks: list[bytes] = []
        size = 0
        declared = _header(scope, b"content-length")
        if declared is not None and declared.isdigit() and int(declared) > MAX_BODY_BYTES:
            await reply(error_response(413, "too_large", "The request body is over 1 MiB.",
                                       {"limit_bytes": MAX_BODY_BYTES}))
            return
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            chunk = message.get("body", b"")
            size += len(chunk)
            if size > MAX_BODY_BYTES:
                await reply(error_response(413, "too_large", "The request body is over 1 MiB.",
                                           {"limit_bytes": MAX_BODY_BYTES}))
                return
            chunks.append(chunk)
            if not message.get("more_body", False):
                break
        body = b"".join(chunks)
        if body:
            content_type = _header(scope, b"content-type") or ""
            if not _JSON_CT_RE.match(content_type.strip()):
                await reply(error_response(415, "unsupported_media_type",
                                           "This route takes application/json.",
                                           {"expected": "application/json"}))
                return
            try:
                parsed = json.loads(body.decode("utf-8"))
            except (UnicodeDecodeError, ValueError):
                await reply(error_response(400, "bad_request", "The body isn't valid JSON."))
                return
            if not isinstance(parsed, dict):
                await reply(error_response(400, "bad_request", "The body must be a JSON object."))
                return
        replayed = False

        async def replay() -> Message:
            nonlocal replayed
            if not replayed:
                replayed = True
                return {"type": "http.request", "body": body, "more_body": False}
            return await receive()

        await self.app(scope, replay, send_cached)


def _header(scope: Scope, name: bytes) -> str | None:
    for key, value in scope.get("headers", []):
        if key.lower() == name:
            return value.decode("latin-1")
    return None


def _declared_query_names(dependant: Any) -> set[str]:
    names = {p.alias or p.name for p in dependant.query_params}
    for sub in dependant.dependencies:
        names |= _declared_query_names(sub)
    return names


async def reject_unknown_query(request: Request) -> None:
    """App-level dependency: a query parameter the route doesn't declare is 400 (§6.2).

    Declared means a FastAPI ``Query`` parameter on the route or its dependencies.
    """
    if not is_api_path(request.url.path):
        return
    route = request.scope.get("route")
    dependant = getattr(route, "dependant", None)
    if dependant is None:
        return
    unknown = sorted(set(request.query_params.keys()) - _declared_query_names(dependant))
    if unknown:
        raise BadRequest("This route doesn't take that query parameter.",
                         details={"params": [describe_value(u) for u in unknown]})


def path_id(value: str, prefix: str, what: str = "record") -> str:
    """A path id of the right kind; a malformed or wrong-prefix id is 404 (§1.2.1, §6.2)."""
    if not ids.is_valid_id(value, prefix):
        raise NotFound(f"There's no {what} with that id.")
    return value


def query_bool(value: str | None, name: str, default: bool = False) -> bool:
    if value is None:
        return default
    if value == "true":
        return True
    if value == "false":
        return False
    raise BadRequest(f"{name} must be true or false.")


def query_int(value: str | None, name: str, default: int, *, low: int = 0,
              high: int | None = None) -> int:
    """Base-10 integer (digits, optional leading minus) within ``low``..``high``."""
    if value is None:
        return default
    if not re.fullmatch(r"-?[0-9]{1,18}", value):
        raise BadRequest(f"{name} must be a whole number in base 10.")
    number = int(value)
    if number < low or (high is not None and number > high):
        raise BadRequest(f"{name} must be {low} or more" if high is None
                         else f"{name} must be from {low} to {high}.")
    return number


def page_limit(value: str | None) -> int:
    """``limit``: 1 to 500, default 100 (§6.2)."""
    return query_int(value, "limit", DEFAULT_LIMIT, low=1, high=MAX_LIMIT)


def encode_cursor(position: Any) -> str:
    """An opaque cursor for ``next_cursor``: base64url of canonical JSON."""
    raw = json.dumps(position, separators=(",", ":"), sort_keys=True).encode("utf-8")
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def decode_cursor(cursor: str | None) -> Any | None:
    """The position inside a cursor; None for no cursor; a damaged cursor is 400."""
    if cursor is None:
        return None
    try:
        padded = cursor + "=" * (-len(cursor) % 4)
        return json.loads(base64.b64decode(padded, altchars=b"-_", validate=True).decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        raise BadRequest("That cursor isn't valid. Start again from the first page.") from None


# ---------------------------------------------------------------------------
# The engine
# ---------------------------------------------------------------------------

@dataclass(eq=False)
class Engine:
    """Everything the API needs, created once per process by ``build_engine``.

    ``parts`` holds the longer-lived services later units add (scheduler, arbiter, library,
    registry ...) under their own names; route modules read them with ``engine.part(name)``.
    """
    paths: config.Paths
    db: Database
    events: EventBus
    auth: AuthManager
    fake: bool
    parts: dict[str, Any] = field(default_factory=dict)
    exit_reason: str | None = None
    _shutdown_requested: asyncio.Event = field(default_factory=asyncio.Event)
    _loop: asyncio.AbstractEventLoop | None = None
    _stopping: bool = False
    stdin_eof: threading.Event = field(default_factory=threading.Event)

    def part(self, name: str) -> Any:
        try:
            return self.parts[name]
        except KeyError:
            raise Unavailable(f"The {name} isn't running yet.") from None

    @property
    def stopping(self) -> bool:
        return self._stopping

    def bind_loop(self) -> None:
        """Remember the serving event loop (``request_shutdown`` may come from other threads)."""
        self._loop = asyncio.get_running_loop()

    def request_shutdown(self, reason: str) -> None:
        """Begin a graceful shutdown; the first reason wins. Callable from any thread."""
        self._stopping = True
        self.events.close()     # every stream gets `bye` and ends (§7.1)
        loop = self._loop
        try:
            running: asyncio.AbstractEventLoop | None = asyncio.get_running_loop()
        except RuntimeError:
            running = None
        if loop is not None and running is not loop and not loop.is_closed():
            loop.call_soon_threadsafe(self._set_shutdown, reason)
        else:
            self._set_shutdown(reason)

    def _set_shutdown(self, reason: str) -> None:
        if self.exit_reason is None:
            self.exit_reason = reason
            log.info("Shutdown requested (%s)", reason)
        else:
            log.info("Shutdown already under way (%s); ignoring %s", self.exit_reason, reason)
        self._shutdown_requested.set()

    async def wait_for_shutdown(self) -> str:
        await self._shutdown_requested.wait()
        return self.exit_reason or "shutdown"

    async def stop_services(self) -> None:
        """Stop what ``parts`` holds (anything with ``async shutdown()``), then end SSE streams."""
        self._stopping = True
        for part in list(self.parts.values()):
            stop = getattr(part, "shutdown", None)
            if stop is not None:
                result = stop()
                if asyncio.iscoroutine(result):
                    await result
        self.events.close()


def build_engine(paths: config.Paths, db: Database, *, fake: bool, auth: AuthManager,
                 events: EventBus | None = None, **parts: Any) -> Engine:
    """Assemble an Engine over an opened database. Later units pass their parts as keywords."""
    return Engine(paths=paths, db=db, events=events or EventBus(), auth=auth, fake=fake,
                  parts=dict(parts))


# ---------------------------------------------------------------------------
# The application
# ---------------------------------------------------------------------------

class NonceBody(Body):
    nonce: str


def create_app(engine: Engine, *, extra_routes: Iterable[Callable[[FastAPI, Engine], None]] = (),
               raw_body_prefixes: Iterable[str] = ()) -> FastAPI:
    """The FastAPI app for ``engine``. No documentation routes (§6.1)."""
    from contextlib import asynccontextmanager
    from .routes import register_all

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> Any:
        engine.bind_loop()
        try:
            yield
        finally:
            await engine.stop_services()

    app = FastAPI(title="VoxPop engine", version=config.VERSION, lifespan=lifespan,
                  docs_url=None, redoc_url=None, openapi_url=None,
                  default_response_class=Utf8JSONResponse,
                  dependencies=[Depends(reject_unknown_query)])
    _install_error_handlers(app)
    app.add_middleware(InternalErrorMiddleware)
    app.add_middleware(RequestRulesMiddleware, engine=engine, raw_body_prefixes=raw_body_prefixes)
    app.add_middleware(AuthMiddleware, auth=engine.auth)  # outermost: refuse early

    @app.api_route("/api/health", methods=["GET", "HEAD"])
    async def health() -> dict[str, Any]:
        # No database, no GPU, no disk: it must answer within 100 ms (§6.5).
        state = "stopping" if engine.stopping else "ready"
        return {"ok": state == "ready", "app": "voxpop", "version": config.VERSION,
                "state": state, "api": list(API_VERSIONS),
                "launch_token": engine.auth.launch_token}

    @app.post("/api/v1/session")
    async def session(body: NonceBody) -> Response:
        if engine.auth.disabled:
            return Utf8JSONResponse({"ok": True})
        token = engine.auth.redeem_nonce(body.nonce)
        if token is None:
            raise Unauthorized("This sign-in link has expired or was already used. "
                               "Open VoxPop from its desktop icon or tray.")
        return Utf8JSONResponse({"ok": True}, headers={"Set-Cookie": session_cookie_header(token)})

    register_all(app, engine, extra_routes)

    # Static UI: registered last, it matches every remaining path (§6.15).
    @app.api_route("/{path:path}", methods=["GET", "HEAD", "POST", "PUT", "PATCH", "DELETE"],
                   include_in_schema=False)
    async def static_ui(path: str, request: Request) -> Response:
        if is_api_path("/" + path):
            for route in app.routes:
                if route is not static_route and route.matches(request.scope)[0] == Match.PARTIAL:
                    raise MethodNotAllowed(f"{request.method} isn't allowed here.")
            raise NotFound("There's no API route at that address.")
        if request.method not in ("GET", "HEAD"):
            raise MethodNotAllowed(f"{request.method} isn't allowed here.")
        dist = engine.paths.ui_dist
        index = dist / "index.html"
        if not index.is_file():
            return HTMLResponse(UI_NOT_BUILT_HTML, headers={"Cache-Control": "no-cache"})
        if path:
            root = dist.resolve()
            candidate = (dist / path).resolve()
            if candidate.is_relative_to(root) and candidate.is_file():
                cache = ("public, max-age=31536000, immutable" if path.startswith("assets/")
                         else "no-cache")
                return FileResponse(candidate, headers={"Cache-Control": cache})
            if "." in Path(path).name:
                raise NotFound("That file wasn't found.")
        return FileResponse(index, headers={"Cache-Control": "no-cache"})

    static_route = app.routes[-1]
    return app
