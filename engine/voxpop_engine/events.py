"""In-process event bus behind the UI's Server-Sent Events streams (SPEC §7).

Publishers (the scheduler, API handlers) call ``publish(event, data)`` and never wait. Every open
stream owns its own buffer and its own throttling windows, so a slow client harms nobody else.

Delivery kinds (§7.4), all per stream:

* **snapshot** (``work.summary``, ``gpu``, ``spend``, per-chapter ``chapter.progress``): at most one
  per window; an update inside the window is held and only the newest is delivered when it ends.
* **progress** (``work_item.progress``): the same per work item, 250 ms; a ``work_item`` event for
  that item discards a held progress update.
* **delta** (``segments.delta``): changes merge per line (latest value of every field) and are
  flushed every 250 ms. The merge is shared by all streams; each stream is served at the flush
  from the topics it has *then*, so a topic change applies from the next flush (§7.2).
* **state change** (``settings``, ``work_item``, ``take``, ``engine``, ``incident``,
  ``render.done``, anything unknown): delivered in publish order, never merged.
* **notice**: the first at once; repeats of the same (code, ref) within the next window are held
  and delivered as one notice whose ``count`` is their number.

A stream's buffer holds at most 512 state-change and notice events (§7.5). Past that it is emptied
and a fresh ``hello`` with ``resync: "overflow"`` is queued: dropping single events could leave a
line showing an old state, a full resync is always right.

Everything touching streams runs on the event loop thread; ``publish`` and ``close`` may be called
from other threads and are handed to the loop.
"""
from __future__ import annotations

import asyncio
import logging
import re
import secrets
import time
from collections import deque
from collections.abc import AsyncGenerator, Callable, Iterable
from typing import Any, Final

log = logging.getLogger(__name__)

MAX_STREAMS: Final = 16
MAX_TOPICS: Final = 64
BUFFER_LIMIT: Final = 512             # state-change + notice events held per stream (§7.5)
SNAPSHOT_INTERVAL_S: Final = 0.5
SPEND_INTERVAL_S: Final = 1.0
PROGRESS_INTERVAL_S: Final = 0.25
DELTA_INTERVAL_S: Final = 0.25
NOTICE_WINDOW_S: Final = 10.0
MAX_DELTA_CHANGES: Final = 500
SNAPSHOT_EVENTS: Final = frozenset({"work.summary", "gpu"})
FINISHED_STATES: Final = frozenset({"done", "failed", "cancelled", "quarantined"})
TOPIC_RE: Final = re.compile(
    r"^(booth|segment:s_[0-9a-f]{16}|chapter:c_[0-9a-f]{16}|lab:u_[0-9a-f]{16})$")

Event = tuple[str, dict[str, Any]]
HelloBuilder = Callable[["Stream", "str | None"], Event]


class TooManyStreams(Exception):
    """The 17th open stream (§7.1)."""


class _Window:
    """One throttled key's state: when it last fired, what is held, and the timer to release it."""
    __slots__ = ("last", "held", "timer", "count")

    def __init__(self) -> None:
        self.last: float | None = None
        self.held: tuple[str, dict[str, Any]] | None = None
        self.timer: asyncio.TimerHandle | None = None
        self.count = 0          # notices: repeats held


class Stream:
    """One client's buffer, topics and windows. Only touched on the event loop thread."""

    def __init__(self, owner: str, topics: Iterable[str], *, ui: bool) -> None:
        self.id = secrets.token_urlsafe(16)          # 22 base64url characters
        self.owner = owner
        self.ui = ui
        self.topics: set[str] = set(topics)
        self.items: deque[tuple[str, dict[str, Any], bool]] = deque()
        self.counted = 0
        self.ready = asyncio.Event()
        self.closed = False
        self.dropped = 0
        self.windows: dict[tuple[Any, ...], _Window] = {}
        self.last_gpu = 0.0
        self.hello: HelloBuilder | None = None

    def view(self) -> dict[str, Any]:
        return {"id": self.id, "topics": sorted(self.topics)}


class EventBus:
    """Fan-out of ``(event, data)`` pairs to streams (see the module docstring)."""

    def __init__(self, *, buffer_limit: int = BUFFER_LIMIT, max_streams: int = MAX_STREAMS,
                 snapshot_interval_s: float = SNAPSHOT_INTERVAL_S,
                 spend_interval_s: float = SPEND_INTERVAL_S,
                 progress_interval_s: float = PROGRESS_INTERVAL_S,
                 delta_interval_s: float = DELTA_INTERVAL_S,
                 notice_window_s: float = NOTICE_WINDOW_S,
                 clock: Callable[[], float] | None = None,
                 call_later: Callable[..., Any] | None = None) -> None:
        """``clock`` (monotonic seconds) and ``call_later(delay, fn, *args)`` (returns a handle
        with ``cancel()``) let tests drive every window with a fake clock (§9)."""
        if buffer_limit < 1:
            raise ValueError("buffer_limit must be at least 1")
        self._now: Callable[[], float] = clock or time.monotonic
        self._call_later: Callable[..., Any] = call_later or self._loop_call_later
        self._limit = buffer_limit
        self._max_streams = max_streams
        self._intervals = {"snapshot": snapshot_interval_s, "spend": spend_interval_s,
                           "progress": progress_interval_s}
        self._delta_interval = delta_interval_s
        self._notice_window = notice_window_s
        self._streams: dict[str, Stream] = {}
        self._loop: asyncio.AbstractEventLoop | None = None
        self._closed = False
        self._delta: dict[str, dict[str, dict[str, Any]]] = {}
        self._delta_timer: asyncio.TimerHandle | None = None

    @staticmethod
    def _loop_call_later(delay: float, fn: Callable[..., Any], *args: Any) -> asyncio.TimerHandle:
        return asyncio.get_running_loop().call_later(delay, fn, *args)

    # -- properties ---------------------------------------------------------------------------

    @property
    def ui_clients(self) -> int:
        """Open streams opened with a session cookie (the launcher uses it to see the window)."""
        return sum(1 for s in self._streams.values() if s.ui)

    @property
    def stream_count(self) -> int:
        return len(self._streams)

    @property
    def closed(self) -> bool:
        return self._closed

    def get_stream(self, stream_id: str) -> Stream | None:
        return self._streams.get(stream_id)

    # -- publishing ---------------------------------------------------------------------------

    def publish(self, event: str, data: dict[str, Any]) -> None:
        """Queue ``event`` for the streams it concerns. Never blocks; callable from any thread."""
        if self._on_loop_thread():
            self._publish(event, data)
            return
        loop = self._loop
        if loop is None or loop.is_closed():
            return  # no loop has ever served a stream, so nobody can be listening
        try:
            loop.call_soon_threadsafe(self._publish, event, data)
        except RuntimeError:
            log.debug("event %s published after the event loop closed; dropped", event)

    def close(self) -> None:
        """Send ``bye`` to every stream and end them after they deliver what they hold.

        Idempotent. Later publishes are ignored and new streams are refused.
        """
        if self._on_loop_thread() or self._loop is None or self._loop.is_closed():
            self._close()
            return
        try:
            self._loop.call_soon_threadsafe(self._close)
        except RuntimeError:
            self._close()

    def _on_loop_thread(self) -> bool:
        try:
            running = asyncio.get_running_loop()
        except RuntimeError:
            return False
        self._loop = running
        return True

    def _publish(self, event: str, data: dict[str, Any]) -> None:
        if self._closed:
            return
        if event == "segments.delta":
            self._merge_delta(data)
            return
        if event == "work_item":
            item = data.get("work_item")
            if isinstance(item, dict) and isinstance(item.get("id"), str):
                finished = item.get("state") in FINISHED_STATES
                for stream in self._streams.values():
                    self._discard_progress(stream, item["id"], forget=finished)
        for stream in list(self._streams.values()):
            self._route(stream, event, data)

    # -- routing and throttling, per stream ---------------------------------------------------

    def _route(self, stream: Stream, event: str, data: dict[str, Any]) -> None:
        if stream.closed:
            return
        if event == "take":
            take = data.get("take")
            sid = take.get("segment_id") if isinstance(take, dict) else None
            if "booth" in stream.topics or f"segment:{sid}" in stream.topics:
                self._push(stream, event, data, counted=True)
            return
        if event in SNAPSHOT_EVENTS or event == "chapter.progress":
            key = (event, data.get("chapter_id")) if event == "chapter.progress" else (event,)
            self._throttle(stream, key, event, data, self._intervals["snapshot"])
        elif event == "spend":
            self._throttle(stream, (event,), event, data, self._intervals["spend"])
        elif event == "work_item.progress":
            self._throttle(stream, ("progress", str(data.get("id"))), event, data,
                           self._intervals["progress"])
        elif event == "notice":
            self._notice(stream, data)
        else:
            self._push(stream, event, data, counted=True)

    def _throttle(self, stream: Stream, key: tuple[Any, ...], event: str, data: dict[str, Any],
                  interval: float) -> None:
        win = stream.windows.setdefault(key, _Window())
        now = self._now()
        if win.last is None or now - win.last >= interval:
            self._cancel(win)
            win.last = now
            self._push(stream, event, data, counted=False)
            return
        win.held = (event, data)
        if win.timer is None:
            delay = max(0.0, interval - (now - win.last))
            win.timer = self._call_later(
                delay, self._release_held, stream, key)

    def _release_held(self, stream: Stream, key: tuple[Any, ...]) -> None:
        win = stream.windows.get(key)
        if win is None:
            return
        win.timer = None
        held, win.held = win.held, None
        if held is None or stream.closed:
            return
        win.last = self._now()
        self._push(stream, held[0], held[1], counted=False)

    @staticmethod
    def _cancel(win: _Window) -> None:
        if win.timer is not None:
            win.timer.cancel()
            win.timer = None
        win.held = None

    def _discard_progress(self, stream: Stream, item_id: str, *, forget: bool) -> None:
        key = ("progress", item_id)
        win = stream.windows.get(key)
        if win is None:
            return
        self._cancel(win)
        if forget:
            del stream.windows[key]

    def _notice(self, stream: Stream, data: dict[str, Any]) -> None:
        ref = data.get("ref")
        key = ("notice", data.get("code"),
               (ref.get("type"), ref.get("id")) if isinstance(ref, dict) else None)
        win = stream.windows.setdefault(key, _Window())
        now = self._now()
        if win.last is None or now - win.last >= self._notice_window:
            self._cancel(win)
            win.last, win.count = now, 0
            self._push(stream, "notice", {**data, "count": data.get("count") or 1}, counted=True)
            return
        win.count += 1
        win.held = ("notice", data)
        if win.timer is None:
            delay = max(0.0, self._notice_window - (now - win.last))
            win.timer = self._call_later(
                delay, self._release_notice, stream, key)

    def _release_notice(self, stream: Stream, key: tuple[Any, ...]) -> None:
        win = stream.windows.get(key)
        if win is None:
            return
        win.timer = None
        held, win.held = win.held, None
        count, win.count = win.count, 0
        if held is None or stream.closed:
            return
        win.last = self._now()
        self._push(stream, "notice", {**held[1], "count": count}, counted=True)

    # -- deltas -------------------------------------------------------------------------------

    def _merge_delta(self, data: dict[str, Any]) -> None:
        topic = data.get("topic")
        changes = data.get("changes")
        if not isinstance(topic, str) or not isinstance(changes, list):
            return
        bucket = self._delta.setdefault(topic, {})
        for change in changes:
            if isinstance(change, dict) and isinstance(change.get("id"), str):
                bucket[change["id"]] = {**bucket.get(change["id"], {}), **change}
        if self._delta and self._delta_timer is None:
            self._delta_timer = self._call_later(
                self._delta_interval, self._flush_delta)

    def _flush_delta(self) -> None:
        self._delta_timer = None
        pending, self._delta = self._delta, {}
        if self._closed:
            return
        for stream in list(self._streams.values()):
            if stream.closed or not stream.topics:
                continue
            out: dict[str, list[dict[str, Any]]] = {}
            for topic, changes in pending.items():
                for line_id, change in changes.items():
                    own = f"segment:{line_id}"
                    key = own if own in stream.topics else topic if topic in stream.topics else None
                    if key is not None:
                        out.setdefault(key, []).append(change)
            for key, lst in out.items():
                for i in range(0, len(lst), MAX_DELTA_CHANGES):
                    self._push(stream, "segments.delta",
                               {"topic": key, "changes": lst[i:i + MAX_DELTA_CHANGES]},
                               counted=False)

    # -- buffers ------------------------------------------------------------------------------

    def _push(self, stream: Stream, event: str, data: dict[str, Any], *, counted: bool) -> None:
        if stream.closed:
            return
        if counted and stream.counted >= self._limit:
            self._overflow(stream)
            return
        stream.items.append((event, data, counted))
        if counted:
            stream.counted += 1
        if event == "gpu":
            stream.last_gpu = self._now()
        stream.ready.set()

    def _overflow(self, stream: Stream) -> None:
        lost = len(stream.items) + 1
        stream.items.clear()
        stream.counted = 0
        for win in stream.windows.values():
            self._cancel(win)
            win.count = 0
        stream.windows.clear()
        if stream.dropped == 0:
            log.warning("An event-stream client is not keeping up; it will be resynchronised")
        stream.dropped += lost
        if stream.hello is not None:
            name, payload = stream.hello(stream, "overflow")
            stream.items.append((name, payload, False))
        stream.ready.set()

    def _close(self) -> None:
        if self._closed:
            return
        self._closed = True
        if self._delta_timer is not None:
            self._delta_timer.cancel()
            self._delta_timer = None
        self._delta.clear()
        for stream in self._streams.values():
            for win in stream.windows.values():
                self._cancel(win)
            stream.windows.clear()
            stream.items.append(("bye", {"reason": "shutdown"}, False))
            stream.closed = True
            stream.ready.set()

    # -- streams ------------------------------------------------------------------------------

    def open(self, *, owner: str = "dev", topics: Iterable[str] = (), ui: bool = True,
             hello: HelloBuilder | None = None) -> Stream:
        """Register a stream and queue its ``hello``. Raises ``TooManyStreams`` past 16.

        The ``hello`` snapshot is built right after registration with no await in between, so
        every event published after it was taken is delivered after it.
        """
        self._on_loop_thread()
        if len(self._streams) >= self._max_streams and not self._closed:
            raise TooManyStreams
        stream = Stream(owner, topics, ui=ui)
        stream.last_gpu = self._now()
        stream.hello = hello
        if self._closed:
            stream.closed = True
            return stream
        self._streams[stream.id] = stream
        if hello is not None:
            name, payload = hello(stream, None)
            stream.items.append((name, payload, False))
            stream.ready.set()
        return stream

    def set_topics(self, stream: Stream, topics: Iterable[str]) -> None:
        """Replace a stream's topics; applies from the next flush."""
        stream.topics = set(topics)

    def release(self, stream: Stream) -> None:
        """Forget a stream (its client went away)."""
        self._streams.pop(stream.id, None)
        for win in stream.windows.values():
            self._cancel(win)
        stream.windows.clear()
        stream.closed = True
        if stream.dropped:
            log.warning("An event-stream client disconnected after missing %d event(s)",
                        stream.dropped)

    async def run(self, stream: Stream, *, idle_s: float | None = None,
                  tick_s: float | None = None,
                  on_tick: Callable[[], Event] | None = None
                  ) -> AsyncGenerator[Event | None, None]:
        """Yield the stream's events until the bus closes or the consumer stops iterating.

        ``None`` is yielded after ``idle_s`` with no frame (the route sends a keepalive comment).
        With ``tick_s`` and ``on_tick``, a ``gpu`` event is built whenever none was delivered for
        ``tick_s`` (§7.3: at least every 10 s). The stream is released when this ends.
        """
        last_frame = self._now()
        try:
            while True:
                if stream.items:
                    name, data, counted = stream.items.popleft()
                    if counted:
                        stream.counted -= 1
                    last_frame = self._now()
                    yield name, data
                    continue
                if stream.closed:
                    return
                stream.ready.clear()
                now = self._now()
                waits = []
                if idle_s is not None:
                    waits.append(last_frame + idle_s - now)
                if tick_s is not None and on_tick is not None:
                    waits.append(stream.last_gpu + tick_s - now)
                try:
                    if waits:
                        await asyncio.wait_for(stream.ready.wait(), max(0.0, min(waits)))
                    else:
                        await stream.ready.wait()
                except TimeoutError:
                    now = self._now()
                    if tick_s is not None and on_tick is not None \
                            and now >= stream.last_gpu + tick_s:
                        name, data = on_tick()
                        self._route(stream, name, data)
                        stream.last_gpu = now
                        continue
                    if idle_s is not None and now >= last_frame + idle_s:
                        last_frame = now
                        yield None
        finally:
            self.release(stream)

    async def subscribe(self, *, idle_s: float | None = None, owner: str = "dev",
                        topics: Iterable[str] = (), ui: bool = True,
                        hello: HelloBuilder | None = None,
                        tick_s: float | None = None, on_tick: Callable[[], Event] | None = None
                        ) -> AsyncGenerator[Event | None, None]:
        """``open`` and ``run`` in one generator (the stream registers on first iteration)."""
        if self._closed:
            return
        stream = self.open(owner=owner, topics=topics, ui=ui, hello=hello)
        inner = self.run(stream, idle_s=idle_s, tick_s=tick_s, on_tick=on_tick)
        try:
            async for item in inner:
                yield item
        finally:
            await inner.aclose()
