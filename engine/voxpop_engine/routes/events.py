"""The event stream and its topics (SPEC §7.1, §7.2).

``GET /api/v1/events`` opens a Server-Sent Events stream; ``PUT /api/v1/events/streams/{id}/topics``
replaces its topics. The bus (``..events``) does the buffering, throttling and ordering; this module
is the HTTP side: headers, frames, the 16-stream limit, topic checks and stream ownership.
"""
from __future__ import annotations

import json
import math
from collections.abc import AsyncIterator
from typing import Any, Final

from fastapi import FastAPI, Query, Request
from fastapi.responses import StreamingResponse
from starlette.background import BackgroundTask
from starlette.requests import cookie_parser

from ..app import ApiError, BadRequest, Body, Engine, NotFound, _clean
from ..auth import LAUNCHER_HEADER, SESSION_COOKIE
from ..events import MAX_TOPICS, TOPIC_RE, Stream, TooManyStreams
from . import state as state_routes

KEEPALIVE_S: Final = 15.0       # a comment after this long with no frame (§7.1)
GPU_TICK_S: Final = 10.0        # a `gpu` event at least this often (§7.3)
RETRY_MS: Final = 2000
KEEPALIVE_FRAME: Final = b": keepalive\n\n"
LAUNCHER_OWNER: Final = "launcher"
DEV_OWNER: Final = "dev"


class TopicsBody(Body):
    topics: list[str]


def _scrub(value: Any) -> Any:
    """Redact every string (§5.4.4) and turn NaN/Infinity into null (§1.4.2)."""
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, dict):
        return {k: _scrub(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_scrub(v) for v in value]
    return _clean(value)


def frame(event: str, data: dict[str, Any]) -> bytes:
    body = json.dumps(_scrub(data), ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    return f"event: {event}\ndata: {body}\n\n".encode()


def owner_of(request: Request, engine: Engine) -> str:
    """Who opened a stream: the session, the launcher, or ``dev`` with auth disabled."""
    if engine.auth.disabled:
        return DEV_OWNER
    if engine.auth.is_launcher(request.headers.get(LAUNCHER_HEADER)):
        return LAUNCHER_OWNER
    token = cookie_parser(request.headers.get("cookie", "")).get(SESSION_COOKIE)
    return f"session:{token}" if token else DEV_OWNER


def parse_topics(engine: Engine, raw: list[str]) -> list[str]:
    """Validated, de-duplicated topics. Malformed or too many is 400; a missing record is 404."""
    topics = list(dict.fromkeys(raw))
    if len(topics) > MAX_TOPICS:
        raise BadRequest(f"A stream can have at most {MAX_TOPICS} topics.",
                         details={"field": "topics", "limit": MAX_TOPICS})
    for topic in topics:
        if not TOPIC_RE.match(topic):
            raise BadRequest("That isn't a topic name.", details={"field": "topics"})
    for topic in topics:
        kind, _, record = topic.partition(":")
        table = {"segment": "segments", "chapter": "chapters"}.get(kind)
        if kind == "lab":      # Lab runs arrive in M4: none exists yet
            raise NotFound("There's no Lab run with that id.")
        if table is not None and not engine.db.read(f"SELECT 1 FROM {table} WHERE id = ?",
                                                    (record,)):
            raise NotFound(f"There's no {kind} with that id.")
    return topics


def register(app: FastAPI, engine: Engine) -> None:
    bus = engine.events

    def hello(stream: Stream, resync: str | None) -> tuple[str, dict[str, Any]]:
        return "hello", {"stream": {**stream.view(), "resync": resync},
                         "state": state_routes.state_view(engine)}

    def gpu_event() -> tuple[str, dict[str, Any]]:
        return "gpu", {"gpu": state_routes._gpu(engine, state_routes.settings_view(engine))}

    @app.get("/api/v1/events")
    async def get_events(request: Request, topics: str | None = Query(None)) -> StreamingResponse:
        wanted = parse_topics(engine, [t for t in topics.split(",")] if topics else [])
        try:
            stream = bus.open(owner=owner_of(request, engine), topics=wanted,
                              ui=owner_of(request, engine) != LAUNCHER_OWNER, hello=hello)
        except TooManyStreams:
            raise ApiError("Too many event streams are open.", status=503,
                           code="too_many_streams") from None

        async def frames() -> AsyncIterator[bytes]:
            yield f"retry: {RETRY_MS}\n\n".encode()
            async for item in bus.run(stream, idle_s=KEEPALIVE_S, tick_s=GPU_TICK_S,
                                      on_tick=gpu_event):
                yield KEEPALIVE_FRAME if item is None else frame(*item)

        return StreamingResponse(
            frames(), media_type="text/event-stream; charset=utf-8",
            headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
            background=BackgroundTask(bus.release, stream))

    @app.put("/api/v1/events/streams/{stream_id}/topics")
    async def put_topics(stream_id: str, request: Request, body: TopicsBody) -> dict[str, Any]:
        stream = bus.get_stream(stream_id)
        if stream is None or stream.owner != owner_of(request, engine):
            raise NotFound("There's no event stream with that id.")
        bus.set_topics(stream, parse_topics(engine, body.topics))
        return {"stream": stream.view()}


__all__ = ["register", "frame"]
