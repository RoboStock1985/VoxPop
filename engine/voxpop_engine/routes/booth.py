"""Booth, segment, take, audio, queue and work-item routes (SPEC §6.9, §6.10).

Reads from ``engine.parts``: ``flow`` (``scheduler.Flow``, with its scheduler built) and
``scheduler``; both fall back to ``flow.scheduler``. Optional: ``library`` (else built from
``engine.paths``), ``capabilities_dir`` (where the probe results live; default
``registry.DEFAULT_CAPABILITIES_DIR``).

Events this module publishes: ``segments.delta`` on topic ``booth`` when a line is made. The
``take`` and ``work_item`` events come from the flow and the scheduler's ``on_change`` (wired by
engine start-up).
"""
from __future__ import annotations

import asyncio
import logging
import os
from typing import Any, Final, Iterator

from fastapi import FastAPI, Query, Request
from fastapi.responses import Response, StreamingResponse

from .. import envs, library, registry, scheduler as sch, views
from ..app import (ApiError, BadRequest, Body, Conflict, Engine, NotFound, decode_cursor,
                   encode_cursor, error_response, page_limit, path_id)
from ..faults import FaultError, MARKER, normalise_faults

log = logging.getLogger(__name__)

WHEN_VALUES: Final = ("now", "after_chapter", "queue")
CHUNK: Final = 256 * 1024
_LINE_STATUS: Final = {"bad_request": 400, "text_too_long": 400, "param_not_supported": 400,
                       "engine_unavailable": 409, "switch_needed": 409, "conflict": 409}


class LineBody(Body):
    text: str
    engine_key: str
    model_key: str | None = None
    voice: dict[str, Any]
    params: dict[str, Any] | None = None
    seed: Any = None
    when: str | None = None
    fault: Any = None
    confirm: dict[str, Any] | None = None


# -- helpers -------------------------------------------------------------------------------------

def _flow(engine: Engine) -> sch.Flow:
    return engine.part("flow")


def _scheduler(engine: Engine) -> sch.Scheduler:
    found = engine.parts.get("scheduler") or getattr(engine.parts.get("flow"), "scheduler", None)
    if found is None:
        engine.part("scheduler")   # raises Unavailable
    return found


def _work(engine: Engine) -> dict[str, Any]:
    from .admin import _work as admin_work
    return admin_work(engine)


def _line_error(exc: sch.LineError) -> ApiError:
    return ApiError(str(exc), status=_LINE_STATUS.get(exc.code, 400), code=exc.code,
                    details=dict(exc.details))


def _fault_tokens(engine: Engine, fault: Any) -> str:
    """The body's ``fault`` field as ``{{fault:...}}`` tokens (§9.5.1); fake engines only."""
    if fault is None:
        return ""
    if not engine.fake:
        raise BadRequest("fault is accepted only when the engine runs --fake.",
                         details={"field": "fault"})
    listed = [fault] if isinstance(fault, dict) else fault
    if not isinstance(listed, list):
        raise BadRequest("fault must be a fault or a list of faults.", details={"field": "fault"})
    try:
        faults = normalise_faults(listed)
    except FaultError as exc:
        raise BadRequest(str(exc), details={"field": "fault"}) from None
    out = []
    for f in faults:
        token = f"{{{{fault:{f['name']}@{f['at']}"
        if "value" in f:
            token += f"={f['value']!r}"
        out.append(token + "}}")
    return "".join(out)


def _engine_checked(engine: Engine, engine_key: str) -> dict[str, Any]:
    if engine_key not in envs.engine_keys():
        raise BadRequest("There's no engine with that key.",
                         details={"field": "engine_key", "engine_key": engine_key[:60]})
    return envs.engine_view(engine.paths, engine_key, fake=engine.fake)


def _check_params(engine: Engine, view: dict[str, Any], model_key: str | None,
                  params: dict[str, Any] | None) -> None:
    """§0 rule 12: a param the capability manifest doesn't show to have an effect is refused."""
    if not params:
        return
    key = model_key or next(m["key"] for m in view["models"] if m["default"])
    try:
        model = registry.get_model(key)
        offered = set(registry.manifest(key, engine.parts.get("capabilities_dir"),
                                        fake=engine.fake)["offered_params"])
    except registry.RegistryError:
        return                                  # perform_line names the bad model_key
    for name in params:
        if model.param(name) is not None and name not in offered:
            raise ApiError(f"{name} has no measured effect on {key}, so it is not offered.",
                           status=400, code="param_not_supported",
                           details={"field": "params", "param": name})


def _page(engine: Engine, sql: str, args: tuple, order: str, cursor_cols: str, limit: int,
          cursor: str | None, count_sql: str, count_args: tuple) -> tuple[list[Any], str | None, int]:
    """Newest-first keyset page: rows, next_cursor, total. ``cursor_cols`` is a SQL tuple of the
    sort key (``created_at, rowid``); the cursor carries the last row's values."""
    position = decode_cursor(cursor)
    where = ""
    extra: tuple = ()
    if position is not None:
        if not isinstance(position, list) or len(position) != 2:
            raise BadRequest("That cursor isn't valid. Start again from the first page.")
        where = f" AND ({cursor_cols}) < (?, ?)"
        extra = tuple(position)
    rows = engine.db.read(f"{sql}{where} ORDER BY {order} LIMIT ?", (*args, *extra, limit + 1))
    total = engine.db.read(count_sql, count_args)[0][0]
    more = len(rows) > limit
    rows = rows[:limit]
    nxt = None
    if more and rows:
        last = rows[-1]
        nxt = encode_cursor([last["k1"], last["k2"]])
    return rows, nxt, int(total)


def _delta(db: Any, segment: dict[str, Any]) -> dict[str, Any]:
    v = views.segment_view(db, segment)
    return {"id": v["id"], "state": v["state"], "circled_take_id": v["circled_take_id"],
            "nq_verdict": v["nq_verdict"], "attempts": v["attempts"], "take_count": v["take_count"],
            "last_error": v["last_error"], "text_rev": v["text_rev"], "updated_at": v["updated_at"]}


# -- audio ---------------------------------------------------------------------------------------

def parse_range(header: str, size: int) -> tuple[int, int] | None:
    """The inclusive ``(start, end)`` of a single ``bytes=`` range; None means ignore the header
    (several ranges, another unit, garbage); ValueError means 416 (RFC 9110)."""
    unit, _, spec = header.partition("=")
    if unit.strip().lower() != "bytes" or "," in spec:
        return None
    first, dash, last = (p.strip() for p in spec.partition("-"))
    if not dash or not (first or last) or not all(p == "" or p.isascii() and p.isdigit()
                                                   for p in (first, last)):
        return None
    if first == "":
        length = int(last)
        if length == 0 or size == 0:
            raise ValueError("empty suffix")
        return max(0, size - length), size - 1
    start = int(first)
    if start >= size:
        raise ValueError("past the end")
    end = int(last) if last else size - 1
    if end < start:
        return None
    return start, min(end, size - 1)


def _etag_matches(header: str, etag: str) -> bool:
    for part in header.split(","):
        part = part.strip()
        if part == "*" or part.removeprefix("W/") == etag:
            return True
    return False


def _read_range(path: Any, start: int, end: int) -> Iterator[bytes]:
    with open(path, "rb") as f:
        f.seek(start)
        left = end - start + 1
        while left > 0:
            chunk = f.read(min(CHUNK, left))
            if not chunk:
                break
            left -= len(chunk)
            yield chunk


def _mark_missing(engine: Engine, take_id: str) -> None:
    from ..ids import now_iso
    when = now_iso()
    with engine.db.write() as cx:
        cx.execute("UPDATE takes SET file_state = 'missing', file_state_at = ? WHERE id = ?"
                   " AND file_state = 'present'", (when, take_id))


def serve_audio(engine: Engine, request: Request, take: Any) -> Response:
    lib = engine.parts.get("library") or library.Library(engine.paths)
    path = None
    try:
        path = lib.resolve(take["path"])
        size = os.stat(path).st_size if take["file_state"] == "present" else None
    except (OSError, ValueError):
        size = None
    if size is None:
        _mark_missing(engine, take["id"])
        raise ApiError("This take's audio file is missing.", status=404, code="file_missing",
                       details={"take_id": take["id"]})
    etag = f'"{take["audio_sha256"]}"'
    base = {"Accept-Ranges": "bytes", "ETag": etag,
            "Cache-Control": "private, max-age=31536000, immutable",
            "Content-Disposition": f'inline; filename="{take["id"]}.flac"'}
    headers = request.headers
    if_none = headers.get("if-none-match")
    if if_none is not None and _etag_matches(if_none, etag):
        return Response(status_code=304, headers=base)
    span = None
    wanted = headers.get("range")
    if wanted is not None and headers.get("if-range", etag) == etag:
        try:
            span = parse_range(wanted, size)
        except ValueError:
            resp = error_response(416, "range_not_satisfiable",
                                  "That byte range is past the end of the file.", {"size": size})
            resp.headers["Content-Range"] = f"bytes */{size}"
            return resp
    status, start, end = 200, 0, size - 1
    if span is not None:
        status, (start, end) = 206, span
        base["Content-Range"] = f"bytes {start}-{end}/{size}"
    length = end - start + 1
    base["Content-Length"] = str(length)
    if request.method == "HEAD":
        return Response(status_code=status, headers=base, media_type="audio/flac")
    return StreamingResponse(_read_range(path, start, end), status_code=status, headers=base,
                             media_type="audio/flac")


# -- routes --------------------------------------------------------------------------------------

def register(app: FastAPI, engine: Engine) -> None:
    db = engine.db

    @app.post("/api/v1/booth/segments", status_code=202)
    async def post_segment(body: LineBody) -> dict[str, Any]:
        flow = _flow(engine)
        tokens = _fault_tokens(engine, body.fault)
        view = await asyncio.to_thread(_engine_checked, engine, body.engine_key)
        if not view["installed"] or view["health"]["state"] == "fail":
            raise ApiError(f"{view['label']} isn't ready: {view['health']['reason']}", status=409,
                           code="engine_unavailable", details={"engine_key": body.engine_key})
        voice = body.voice
        if len(voice) != 1 or next(iter(voice)) not in ("preset", "voice_id") \
                or not isinstance(next(iter(voice.values())), str):
            raise BadRequest("voice is an object with exactly one of preset or voice_id.",
                             details={"field": "voice"})
        if body.when is not None and body.when not in WHEN_VALUES:
            raise BadRequest("when is now, after_chapter or queue.", details={"field": "when"})
        if body.confirm is not None:
            raise BadRequest("confirm is for paid engines; this engine is free.",
                             details={"field": "confirm"})
        if not isinstance(body.text, str) or not body.text.strip():
            raise BadRequest("The text has nothing to say.", details={"field": "text"})
        if MARKER in body.text and not engine.fake:
            raise BadRequest("Fault tokens work only in fake mode.", details={"field": "text"})
        _check_params(engine, view, body.model_key, body.params)
        try:
            segment, item = flow.perform_line(
                text=body.text + tokens, engine_key=body.engine_key, model_key=body.model_key,
                voice=voice, params=body.params, seed=body.seed)
        except sch.LineError as exc:
            raise _line_error(exc) from None
        engine.events.publish("segments.delta", {"topic": "booth",
                                                 "changes": [_delta(db, segment)]})
        return {"segment": views.segment_view(db, segment), "work_item": views.work_item_view(item)}

    @app.get("/api/v1/booth/segments")
    async def list_booth(limit: str | None = Query(None),
                         cursor: str | None = Query(None)) -> dict[str, Any]:
        n = page_limit(limit)
        join = (" FROM segments s JOIN chapters c ON c.id = s.chapter_id"
                " JOIN projects p ON p.id = c.project_id WHERE p.kind = 'booth'")
        rows, nxt, total = _page(
            engine, f"SELECT s.*, s.rowid AS k1, s.rowid AS k2{join}", (), "s.rowid DESC",
            "s.rowid, s.rowid", n, cursor, f"SELECT COUNT(*){join}", ())
        return views.collection("segments", [views.segment_view(db, r) for r in rows],
                                total=total, next_cursor=nxt)

    def one_segment(segment_id: str) -> Any:
        path_id(segment_id, "s", "line")
        rows = db.read("SELECT * FROM segments WHERE id = ?", (segment_id,))
        if not rows:
            raise NotFound("There's no line with that id.")
        return rows[0]

    @app.get("/api/v1/segments/{segment_id}")
    async def get_segment(segment_id: str) -> dict[str, Any]:
        return {"segment": views.segment_view(db, one_segment(segment_id))}

    @app.get("/api/v1/segments/{segment_id}/takes")
    async def list_takes(segment_id: str, limit: str | None = Query(None),
                         cursor: str | None = Query(None)) -> dict[str, Any]:
        one_segment(segment_id)
        n = page_limit(limit)
        rows, nxt, total = _page(
            engine, "SELECT *, created_at AS k1, rowid AS k2 FROM takes WHERE segment_id = ?",
            (segment_id,), "created_at DESC, rowid DESC", "created_at, rowid", n, cursor,
            "SELECT COUNT(*) FROM takes WHERE segment_id = ?", (segment_id,))
        return views.collection("takes", [views.take_view(db, r) for r in rows],
                                total=total, next_cursor=nxt)

    def one_take(take_id: str) -> Any:
        path_id(take_id, "t", "take")
        rows = db.read("SELECT * FROM takes WHERE id = ?", (take_id,))
        if not rows:
            raise NotFound("There's no take with that id.")
        return rows[0]

    @app.get("/api/v1/takes/{take_id}")
    async def get_take(take_id: str) -> dict[str, Any]:
        return {"take": views.take_view(db, one_take(take_id))}

    @app.api_route("/api/v1/takes/{take_id}/audio", methods=["GET", "HEAD"])
    async def get_audio(take_id: str, request: Request) -> Response:
        return serve_audio(engine, request, one_take(take_id))

    @app.get("/api/v1/queue")
    async def get_queue() -> dict[str, Any]:
        return {"work": _work(engine)}

    @app.post("/api/v1/queue/pause")
    async def pause_queue(body: Body) -> dict[str, Any]:
        _scheduler(engine).pause("owner")
        return {"work": _work(engine)}

    @app.post("/api/v1/queue/resume")
    async def resume_queue(body: Body) -> dict[str, Any]:
        _scheduler(engine).resume()
        return {"work": _work(engine)}

    def one_item(work_item_id: str) -> Any:
        path_id(work_item_id, "w", "work item")
        rows = db.read("SELECT * FROM work_items WHERE id = ?", (work_item_id,))
        if not rows:
            raise NotFound("There's no work item with that id.")
        return rows[0]

    @app.get("/api/v1/work-items/{work_item_id}")
    async def get_work_item(work_item_id: str) -> dict[str, Any]:
        return {"work_item": views.work_item_view(one_item(work_item_id))}

    @app.post("/api/v1/work-items/{work_item_id}/cancel", status_code=202)
    async def cancel_work_item(work_item_id: str, body: Body) -> dict[str, Any]:
        one_item(work_item_id)
        try:
            item = _scheduler(engine).cancel(work_item_id)
        except sch.TransitionError as exc:
            raise Conflict(str(exc), details={"work_item_id": work_item_id}) from None
        return {"work_item": views.work_item_view(item)}
