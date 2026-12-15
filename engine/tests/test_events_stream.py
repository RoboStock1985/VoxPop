"""The event stream route and topics (SPEC §7.1, §7.2, §7.3 hello/gpu; §7.8 tests 4, 6, 7, 9).

The stream is driven straight through the ASGI interface (httpx's ASGI transport buffers a whole
response, so it can't read an endless stream). Fake engine only; no GPU, no sockets.
"""
from __future__ import annotations

import asyncio
import json
from typing import Any

import httpx
import pytest

from tests.test_app import BASE, PORT, make
from voxpop_engine import ids, records
from voxpop_engine.app import create_app
from voxpop_engine.routes import events as route


@pytest.fixture
def engine(paths: Any, db: Any) -> Any:
    return make(paths, db)


@pytest.fixture
def app(engine: Any) -> Any:
    return create_app(engine)


def add_segment(db: Any, position: float) -> str:
    _, chapter = records.ensure_booth(db)
    sid = ids.new_id("s")
    now = ids.now_iso()
    with db.write() as cx:
        cx.execute("INSERT INTO segments (id, chapter_id, position, created_at, updated_at)"
                   " VALUES (?, ?, ?, ?, ?)", (sid, chapter, position, now, now))
    return sid


def change(sid: str, state: str = "queued") -> dict[str, Any]:
    return {"id": sid, "state": state, "circled_take_id": None, "nq_verdict": None, "attempts": 0,
            "take_count": 0, "last_error": None, "text_rev": 1, "updated_at": "2026-01-01T00:00:00Z"}


class Sse:
    """One GET /api/v1/events driven through ASGI."""

    def __init__(self, app: Any, query: str = "", headers: dict[str, str] | None = None,
                 path: str = "/api/v1/events") -> None:
        self.status = 0
        self.headers: dict[str, str] = {}
        self.ended = asyncio.Event()
        self._chunks: asyncio.Queue[bytes | None] = asyncio.Queue()
        self._buffer = b""
        self._disconnect = asyncio.Event()
        raw = {"host": f"127.0.0.1:{PORT}", **(headers or {})}
        scope = {"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1",
                 "method": "GET", "scheme": "http", "path": path, "raw_path": path.encode(),
                 "query_string": query.encode(), "root_path": "",
                 "headers": [(k.encode(), v.encode()) for k, v in raw.items()],
                 "client": ("127.0.0.1", 50000), "server": ("127.0.0.1", PORT)}
        self._started = asyncio.Event()
        self._task = asyncio.ensure_future(app(scope, self._receive, self._send))

    async def _receive(self) -> dict[str, Any]:
        await self._disconnect.wait()
        return {"type": "http.disconnect"}

    async def _send(self, message: dict[str, Any]) -> None:
        if message["type"] == "http.response.start":
            self.status = message["status"]
            self.headers = {k.decode().lower(): v.decode() for k, v in message["headers"]}
            self._started.set()
        elif message["type"] == "http.response.body":
            if message.get("body"):
                await self._chunks.put(message["body"])
            if not message.get("more_body", False):
                await self._chunks.put(None)
                self.ended.set()

    async def start(self) -> Sse:
        await asyncio.wait_for(self._started.wait(), 5)
        return self

    async def frame(self, timeout: float = 5.0) -> tuple[str, Any] | None:
        """The next frame as ``(event, data)``, ``("keepalive", None)``, or None at the end."""
        while b"\n\n" not in self._buffer:
            chunk = await asyncio.wait_for(self._chunks.get(), timeout)
            if chunk is None:
                return None
            self._buffer += chunk
        raw, _, self._buffer = self._buffer.partition(b"\n\n")
        text = raw.decode()
        if text.startswith(":"):
            return "keepalive", None
        if text.startswith("retry:"):
            return "retry", text
        lines = text.split("\n")
        assert lines[0].startswith("event: ") and lines[1].startswith("data: ") and len(lines) == 2
        return lines[0][7:], json.loads(lines[1][6:])

    async def until(self, name: str, timeout: float = 5.0) -> Any:
        end = asyncio.get_running_loop().time() + timeout
        while True:
            item = await self.frame(max(0.01, end - asyncio.get_running_loop().time()))
            assert item is not None, f"stream ended before {name}"
            if item[0] == name:
                return item[1]

    async def close(self) -> None:
        self._disconnect.set()
        await asyncio.wait_for(asyncio.shield(self._task), 5)


def put_topics(app: Any, stream_id: str, topics: list[str]) -> Any:
    async def go() -> httpx.Response:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=BASE) as c:
            return await c.put(f"/api/v1/events/streams/{stream_id}/topics",
                               json={"topics": topics})
    return go()


def fast(engine: Any) -> None:
    engine.events._delta_interval = 0.05


def test_stream_headers_retry_and_hello_first(app: Any, engine: Any) -> None:
    async def go() -> None:
        sse = await Sse(app).start()
        assert sse.status == 200
        assert sse.headers["content-type"] == "text/event-stream; charset=utf-8"
        assert sse.headers["cache-control"] == "no-store"
        assert sse.headers["x-accel-buffering"] == "no"
        assert (await sse.frame())[0] == "retry"
        engine.events.publish("settings", {"settings": {"x": 1}})
        name, hello = await sse.frame()
        assert name == "hello"
        assert len(hello["stream"]["id"]) == 22 and hello["stream"]["topics"] == []
        assert hello["stream"]["resync"] is None and hello["state"]["app"] == "voxpop"
        assert (await sse.frame())[0] == "settings"      # published after the snapshot
        assert engine.events.ui_clients == 1
        await sse.close()
        assert engine.events.ui_clients == 0 and engine.events.stream_count == 0
    asyncio.run(go())


def test_topics_filter_dedupe_and_apply_from_the_next_flush(app: Any, engine: Any) -> None:
    fast(engine)
    s1, s2 = add_segment(engine.db, 1), add_segment(engine.db, 2)

    async def go() -> None:
        sse = await Sse(app, f"topics=segment:{s1}").start()
        await sse.until("retry")
        hello = await sse.until("hello")
        assert hello["stream"]["topics"] == [f"segment:{s1}"]
        engine.events.publish("segments.delta", {"topic": "booth", "changes": [
            change(s1), change(s2)]})
        d = await sse.until("segments.delta")
        assert d["topic"] == f"segment:{s1}" and [c["id"] for c in d["changes"]] == [s1]
        # Two topics cover s1: it arrives once, under the segment topic; s2 under booth.
        r = await put_topics(app, hello["stream"]["id"], ["booth", f"segment:{s1}"])
        assert r.status_code == 200
        assert r.json() == {"stream": {"id": hello["stream"]["id"],
                                       "topics": sorted(["booth", f"segment:{s1}"])}}
        engine.events.publish("segments.delta", {"topic": "booth", "changes": [
            change(s1, "rendering"), change(s2, "rendering")]})
        got = {}
        for _ in range(2):
            d = await sse.until("segments.delta")
            got[d["topic"]] = [c["id"] for c in d["changes"]]
        assert got == {f"segment:{s1}": [s1], "booth": [s2]}
        # No topics: nothing is delivered.
        await put_topics(app, hello["stream"]["id"], [])
        engine.events.publish("segments.delta", {"topic": "booth", "changes": [change(s1)]})
        engine.events.publish("settings", {"settings": {}})
        assert (await sse.frame())[0] == "settings"
        await sse.close()
    asyncio.run(go())


def test_takes_go_to_booth_and_segment_topics_only(app: Any, engine: Any) -> None:
    s1 = add_segment(engine.db, 1)

    async def go() -> None:
        booth = await Sse(app, "topics=booth").start()
        line = await Sse(app, f"topics=segment:{s1}").start()
        none = await Sse(app).start()
        for s in (booth, line, none):
            await s.until("hello")
        engine.events.publish("take", {"take": {"id": "t_1", "segment_id": s1}})
        engine.events.publish("work_item", {"work_item": {"id": "w_1", "state": "done"}})
        for s in (booth, line):
            assert (await s.frame())[0] == "take"          # 7.8 test 6: take before work_item
            assert (await s.frame())[0] == "work_item"
        assert (await none.frame())[0] == "work_item"
        for s in (booth, line, none):
            await s.close()
    asyncio.run(go())


def test_put_refusals(app: Any, engine: Any) -> None:
    s1 = add_segment(engine.db, 1)

    async def go() -> None:
        sse = await Sse(app).start()
        sid = (await sse.until("hello"))["stream"]["id"]
        other = engine.events.open(owner="session:someone-else")
        r = await put_topics(app, other.id, ["booth"])
        assert r.status_code == 404 and r.json()["error"] == "not_found"
        r = await put_topics(app, "x" * 22, ["booth"])
        assert r.status_code == 404
        many = [f"segment:s_{i:016x}" for i in range(65)]
        r = await put_topics(app, sid, many)
        assert r.status_code == 400 and r.json()["error"] == "bad_request"
        assert (await put_topics(app, sid, [f"segment:{s1}", "booth"] * 40)).status_code == 200
        r = await put_topics(app, sid, ["nonsense"])
        assert r.status_code == 400
        r = await put_topics(app, sid, ["segment:s_0123456789abcdef"])
        assert r.status_code == 404
        r = await put_topics(app, sid, ["chapter:c_0123456789abcdef"])
        assert r.status_code == 404
        assert (await put_topics(app, sid, ["booth", "booth"])).json()["stream"]["topics"] == ["booth"]
        await sse.close()
    asyncio.run(go())


def test_connect_with_a_bad_topic_is_refused(app: Any) -> None:
    async def go() -> None:
        assert (await Sse(app, "topics=nonsense").start()).status == 400
        assert (await Sse(app, "topics=segment:s_0123456789abcdef").start()).status == 404
        assert (await Sse(app, "nope=1").start()).status == 400
    asyncio.run(go())


def test_keepalive_and_gpu_tick_while_idle(app: Any, engine: Any, monkeypatch: Any) -> None:
    monkeypatch.setattr(route, "KEEPALIVE_S", 0.2)
    monkeypatch.setattr(route, "GPU_TICK_S", 0.5)

    async def go() -> None:
        sse = await Sse(app).start()
        await sse.until("hello")
        assert await sse.frame() == ("keepalive", None)
        gpu = await sse.until("gpu")
        assert "lane_state" in json.dumps(gpu) or "gpu" in gpu
        await sse.close()
    asyncio.run(go())


def test_bye_at_shutdown_and_the_17th_stream(app: Any, engine: Any) -> None:
    async def go() -> None:
        streams = [await Sse(app).start() for _ in range(16)]
        extra = await Sse(app).start()
        assert extra.status == 503
        body = json.loads((await extra._chunks.get()))
        assert body["error"] == "too_many_streams"
        assert body["message"] == "Too many event streams are open."
        assert engine.events.ui_clients == 16
        engine.request_shutdown("test")
        for s in streams:
            await s.until("hello")
            assert await s.until("bye") == {"reason": "shutdown"}
            assert await s.frame() is None
            await asyncio.wait_for(s.ended.wait(), 5)
    asyncio.run(go())


def test_a_planted_key_never_appears_in_a_frame(app: Any, engine: Any) -> None:
    key = "sk-ant-abcdefghijklmnopqrstuvwx"

    async def go() -> None:
        sse = await Sse(app).start()
        await sse.until("hello")
        engine.events.publish("notice", {"level": "warn", "code": "x", "message": f"bad {key}",
                                         "ref": None, "alert_key": None, "count": 1,
                                         "at": "2026-01-01T00:00:00Z"})
        engine.events.publish("work.summary", {"work": {"x": float("nan")}})
        n = await sse.until("notice")
        assert key not in json.dumps(n)
        assert (await sse.until("work.summary")) == {"work": {"x": None}}
        await sse.close()
    asyncio.run(go())
