"""EventBus tests (SPEC §7.4, §7.5; §7.8 tests 1, 2, 3, 5, 8): fan-out, hello-first ordering,
per-stream throttling and coalescing, overflow resync, thread safety. Short real intervals."""
from __future__ import annotations

import asyncio
import threading
from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Any

import pytest

from voxpop_engine.events import MAX_DELTA_CHANGES, EventBus, Stream, TooManyStreams

Event = tuple[str, dict[str, Any]]


def run[T](coro_fn: Callable[[], Awaitable[T]], timeout: float = 10.0) -> T:
    async def main() -> T:
        return await asyncio.wait_for(coro_fn(), timeout)
    return asyncio.run(main())


async def take(stream: AsyncIterator[Event | None], n: int) -> list[Event | None]:
    return [await anext(stream) for _ in range(n)]


def hello(stream: Stream, resync: str | None) -> Event:
    return "hello", {"stream": {**stream.view(), "resync": resync}, "state": {}}


def chg(i: str, state: str = "queued") -> dict[str, Any]:
    return {"id": i, "state": state}


def test_publish_reaches_every_stream_in_order_and_counts_clients() -> None:
    async def scenario() -> None:
        bus = EventBus()
        a, b = bus.subscribe(), bus.subscribe(ui=False)
        fa, fb = asyncio.ensure_future(anext(a)), asyncio.ensure_future(anext(b))
        await asyncio.sleep(0)
        assert bus.stream_count == 2 and bus.ui_clients == 1
        bus.publish("settings", {"n": 1})
        bus.publish("engine", {"n": 2})
        assert await fa == ("settings", {"n": 1}) and await fb == ("settings", {"n": 1})
        assert await anext(a) == ("engine", {"n": 2})
        await a.aclose()
        await b.aclose()
        assert bus.stream_count == 0
    run(scenario)


def test_hello_comes_before_everything_published_afterwards() -> None:
    async def scenario() -> None:
        bus = EventBus()
        seen: list[int] = []

        def build(stream: Stream, resync: str | None) -> Event:
            seen.append(bus.stream_count)        # already registered when the snapshot is taken
            return hello(stream, resync)

        stream = bus.subscribe(hello=build)
        name, data = await anext(stream)
        assert name == "hello" and data["stream"]["resync"] is None and seen == [1]
        assert len(data["stream"]["id"]) == 22
        bus.publish("settings", {"n": 1})
        assert await anext(stream) == ("settings", {"n": 1})
        await stream.aclose()
    run(scenario)


def test_the_17th_stream_is_refused() -> None:
    async def scenario() -> None:
        bus = EventBus()
        opened = [bus.open() for _ in range(16)]
        with pytest.raises(TooManyStreams):
            bus.open()
        bus.release(opened[0])
        bus.open()
    run(scenario)


def test_idle_yields_none_and_gpu_tick_is_built_when_none_came() -> None:
    async def scenario() -> None:
        bus = EventBus()
        stream = bus.subscribe(idle_s=0.05)
        assert await anext(stream) is None
        assert await anext(stream) is None
        await stream.aclose()
        ticks = bus.subscribe(tick_s=0.05, on_tick=lambda: ("gpu", {"gpu": 1}))
        assert await anext(ticks) == ("gpu", {"gpu": 1})
        assert await anext(ticks) == ("gpu", {"gpu": 1})
        await ticks.aclose()
    run(scenario)


def test_close_sends_bye_after_what_is_buffered_then_ends_every_stream() -> None:
    async def scenario() -> None:
        bus = EventBus()
        stream = bus.subscribe()
        pending = asyncio.ensure_future(anext(stream))
        await asyncio.sleep(0)
        bus.publish("settings", {"n": 1})
        bus.publish("settings", {"n": 2})
        bus.close()
        bus.close()
        assert await pending == ("settings", {"n": 1})
        assert [i async for i in stream] == [("settings", {"n": 2}),
                                             ("bye", {"reason": "shutdown"})]
        assert bus.ui_clients == 0
        bus.publish("settings", {"n": 3})
        assert [i async for i in bus.subscribe()] == []
        assert bus.closed
    run(scenario)


def test_snapshot_gives_one_at_once_and_the_newest_held_value_late() -> None:
    async def scenario() -> None:
        bus = EventBus(snapshot_interval_s=0.2)
        stream = bus.subscribe()
        pending = asyncio.ensure_future(anext(stream))
        await asyncio.sleep(0)
        for i in range(10):
            bus.publish("gpu", {"gpu": i})
        assert await pending == ("gpu", {"gpu": 0})
        loop = asyncio.get_running_loop()
        started = loop.time()
        assert await anext(stream) == ("gpu", {"gpu": 9})
        assert loop.time() - started >= 0.15
        bus.publish("work.summary", {"work": 1})      # its own window
        assert await anext(stream) == ("work.summary", {"work": 1})
        await stream.aclose()
    run(scenario)


def test_chapter_progress_is_per_chapter() -> None:
    async def scenario() -> None:
        bus = EventBus(snapshot_interval_s=5)
        stream = bus.subscribe()
        pending = asyncio.ensure_future(anext(stream))
        await asyncio.sleep(0)
        bus.publish("chapter.progress", {"chapter_id": "c_a", "n": 1})
        bus.publish("chapter.progress", {"chapter_id": "c_b", "n": 1})
        assert (await pending)[1]["chapter_id"] == "c_a"
        assert (await anext(stream))[1]["chapter_id"] == "c_b"
        await stream.aclose()
    run(scenario)


def test_a_finishing_work_item_discards_its_held_progress() -> None:
    async def scenario() -> None:
        bus = EventBus(progress_interval_s=0.1)
        stream = bus.subscribe(idle_s=0.3)
        pending = asyncio.ensure_future(anext(stream))
        await asyncio.sleep(0)
        bus.publish("work_item.progress", {"id": "w_a", "progress": 0.1})
        bus.publish("work_item.progress", {"id": "w_a", "progress": 0.9})   # held
        bus.publish("work_item", {"work_item": {"id": "w_a", "state": "done"}})
        assert (await pending)[1]["progress"] == 0.1
        assert (await anext(stream))[0] == "work_item"
        assert await anext(stream) is None          # the stale 0.9 never arrives
        bus.publish("work_item.progress", {"id": "w_a", "progress": 0.0})
        assert (await anext(stream))[1]["progress"] == 0.0
        await stream.aclose()
    run(scenario)


def test_deltas_merge_per_line_with_the_latest_value_and_chunk_at_500() -> None:
    async def scenario() -> None:
        bus = EventBus(delta_interval_s=0.05)
        stream = bus.subscribe(topics=["booth"])
        pending = asyncio.ensure_future(anext(stream))
        await asyncio.sleep(0)
        for state in ("queued", "rendering", "pass"):
            bus.publish("segments.delta", {"topic": "booth", "changes": [chg("s_1", state)]})
        name, data = await pending
        assert name == "segments.delta" and data == {"topic": "booth",
                                                     "changes": [chg("s_1", "pass")]}
        bus.publish("segments.delta", {"topic": "booth", "changes": [
            chg(f"s_{i}") for i in range(MAX_DELTA_CHANGES + 5)]})
        sizes = [len((await anext(stream))[1]["changes"]) for _ in range(2)]
        assert sizes == [MAX_DELTA_CHANGES, 5]
        await stream.aclose()
    run(scenario)


def test_two_thousand_changes_in_ten_flushes_make_few_events() -> None:
    async def scenario() -> int:
        bus = EventBus(delta_interval_s=0.05)
        stream = bus.subscribe(topics=["chapter:c_0123456789abcdef"])
        got = 0

        async def reader() -> None:
            nonlocal got
            async for item in stream:
                if item and item[0] == "segments.delta":
                    got += 1

        task = asyncio.ensure_future(reader())
        await asyncio.sleep(0)
        loop = asyncio.get_running_loop()
        end = loop.time() + 0.5
        n = 0
        while loop.time() < end:
            bus.publish("segments.delta", {"topic": "chapter:c_0123456789abcdef",
                                           "changes": [chg(f"s_{n % 50}")]})
            n += 1
            await asyncio.sleep(0.001)
        await asyncio.sleep(0.15)
        bus.close()
        await task
        return got
    assert run(scenario) <= 12      # 0.5 s of 50 ms flushes, never one event per change


def test_overflow_empties_the_buffer_and_queues_a_resync_hello() -> None:
    async def scenario() -> None:
        bus = EventBus(buffer_limit=3)
        stream = bus.subscribe(hello=hello)
        first = await anext(stream)
        assert first[1]["stream"]["resync"] is None
        bus.publish("gpu", {"gpu": 1})              # snapshots don't count, but are cleared
        for n in range(4):                          # the reader is not reading
            bus.publish("settings", {"n": n})
        nxt = await anext(stream)
        assert nxt[0] == "hello" and nxt[1]["stream"]["resync"] == "overflow"
        bus.publish("settings", {"n": 99})
        assert await anext(stream) == ("settings", {"n": 99})   # nothing from before
        await stream.aclose()
    run(scenario)


def test_snapshots_deltas_and_progress_do_not_count_toward_overflow() -> None:
    async def scenario() -> None:
        bus = EventBus(buffer_limit=2, snapshot_interval_s=0, progress_interval_s=0)
        stream = bus.subscribe(hello=hello)
        await anext(stream)
        for n in range(50):
            bus.publish("gpu", {"gpu": n})
            bus.publish("work_item.progress", {"id": "w", "progress": n})
        assert (await anext(stream))[0] == "gpu"
        await stream.aclose()
    run(scenario)


def test_notices_collapse_to_one_at_once_and_one_with_the_count() -> None:
    async def scenario() -> None:
        bus = EventBus(notice_window_s=0.2)
        stream = bus.subscribe()
        pending = asyncio.ensure_future(anext(stream))
        await asyncio.sleep(0)
        for _ in range(5):
            bus.publish("notice", {"code": "disk_low", "ref": None, "message": "m"})
        bus.publish("notice", {"code": "other", "ref": None, "message": "m"})
        assert (await pending)[1]["count"] == 1
        assert (await anext(stream))[1]["code"] == "other"
        loop = asyncio.get_running_loop()
        started = loop.time()
        late = await anext(stream)
        assert late[1]["code"] == "disk_low" and late[1]["count"] == 4
        assert loop.time() - started >= 0.15
        await stream.aclose()
    run(scenario)


def test_publishers_never_block_on_a_client_that_does_not_read() -> None:
    async def scenario() -> None:
        bus = EventBus(buffer_limit=8)
        stream = bus.subscribe(hello=hello)
        await anext(stream)
        for n in range(10_000):
            bus.publish("settings", {"n": n})
        assert (await anext(stream))[1]["stream"]["resync"] == "overflow"
        await stream.aclose()
    run(scenario)


def test_publish_from_another_thread_is_delivered_on_the_loop() -> None:
    async def scenario() -> None:
        bus = EventBus()
        stream = bus.subscribe()
        pending = asyncio.ensure_future(anext(stream))
        await asyncio.sleep(0)
        threading.Thread(target=bus.publish, args=("settings", {"n": 1})).start()
        assert await pending == ("settings", {"n": 1})
        await stream.aclose()
    run(scenario)


def test_publish_without_any_loop_or_stream_is_harmless() -> None:
    bus = EventBus()
    bus.publish("settings", {"n": 1})
    bus.close()
    assert bus.closed


def test_invalid_buffer_limit_is_rejected() -> None:
    with pytest.raises(ValueError):
        EventBus(buffer_limit=0)
