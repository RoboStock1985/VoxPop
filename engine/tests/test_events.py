"""EventBus tests (SPEC §8, §11): fan-out, hello-first ordering, keepalive ticks, bounded
buffers that drop the oldest (superseded first), job.progress throttling and thread safety."""
from __future__ import annotations

import asyncio
import threading
from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Any

import pytest

from voxpop_engine.events import EventBus

Event = tuple[str, dict[str, Any]]


def run[T](coro_fn: Callable[[], Awaitable[T]], timeout: float = 10.0) -> T:
    async def main() -> T:
        return await asyncio.wait_for(coro_fn(), timeout)
    return asyncio.run(main())


async def take(stream: AsyncIterator[Event | None], n: int) -> list[Event | None]:
    out: list[Event | None] = []
    for _ in range(n):
        out.append(await anext(stream))
    return out


def test_publish_reaches_every_subscriber_in_order_and_counts_clients() -> None:
    async def scenario() -> None:
        bus = EventBus()
        assert bus.ui_clients == 0
        a, b = bus.subscribe(), bus.subscribe()
        # Subscriptions register on first iteration: start both, then publish.
        first_a = asyncio.ensure_future(anext(a))
        first_b = asyncio.ensure_future(anext(b))
        await asyncio.sleep(0)
        assert bus.ui_clients == 2
        bus.publish("queue", {"n": 1})
        bus.publish("notice", {"n": 2})
        assert await first_a == ("queue", {"n": 1})
        assert await first_b == ("queue", {"n": 1})
        assert await anext(a) == ("notice", {"n": 2})
        assert await anext(b) == ("notice", {"n": 2})
        await a.aclose()
        assert bus.ui_clients == 1
        await b.aclose()
        assert bus.ui_clients == 0
    run(scenario)


def test_first_event_comes_before_everything_published_afterwards() -> None:
    async def scenario() -> None:
        bus = EventBus()
        snapshots: list[int] = []

        def hello() -> Event:
            snapshots.append(bus.ui_clients)  # already registered when the snapshot is taken
            return ("hello", {"state": "now"})

        stream = bus.subscribe(first=hello)
        assert await anext(stream) == ("hello", {"state": "now"})
        assert snapshots == [1]
        bus.publish("job", {"job": {"id": "j_1", "status": "queued"}})
        assert await anext(stream) == ("job", {"job": {"id": "j_1", "status": "queued"}})
        await stream.aclose()
    run(scenario)


def test_idle_ticks_yield_none_without_ending_the_stream() -> None:
    async def scenario() -> None:
        bus = EventBus()
        stream = bus.subscribe(idle_s=0.05)
        assert await anext(stream) is None
        assert await anext(stream) is None
        bus.publish("gpu", {"free_mb": 1})
        assert await anext(stream) == ("gpu", {"free_mb": 1})
        await stream.aclose()
    run(scenario)


def test_close_delivers_what_is_buffered_then_ends_every_stream() -> None:
    async def scenario() -> None:
        bus = EventBus()
        stream = bus.subscribe()
        pending = asyncio.ensure_future(anext(stream))
        await asyncio.sleep(0)
        bus.publish("notice", {"n": 1})
        bus.publish("notice", {"n": 2})
        bus.close()
        assert await pending == ("notice", {"n": 1})
        assert [item async for item in stream] == [("notice", {"n": 2})]
        assert bus.ui_clients == 0
        bus.publish("notice", {"n": 3})  # ignored after close
        late = [item async for item in bus.subscribe()]
        assert late == []
        assert bus.closed
    run(scenario)


def test_slow_client_loses_oldest_events_superseded_ones_first() -> None:
    async def scenario() -> None:
        bus = EventBus(queue_size=3)
        stream = bus.subscribe()
        pending = asyncio.ensure_future(anext(stream))
        await asyncio.sleep(0)
        bus.publish("notice", {"n": 0})        # taken by the waiting reader at once
        assert await pending == ("notice", {"n": 0})
        bus.publish("notice", {"n": 1})
        bus.publish("gpu", {"n": 2})           # superseded type: dropped first
        bus.publish("notice", {"n": 3})
        bus.publish("notice", {"n": 4})        # buffer full: 'gpu' goes
        bus.publish("notice", {"n": 5})        # full again, nothing superseded: oldest goes
        assert await take(stream, 3) == [("notice", {"n": 3}), ("notice", {"n": 4}),
                                         ("notice", {"n": 5})]
        await stream.aclose()
    run(scenario)


def test_publishers_never_block_on_a_client_that_does_not_read() -> None:
    async def scenario() -> None:
        bus = EventBus(queue_size=8)
        stream = bus.subscribe()
        pending = asyncio.ensure_future(anext(stream))
        await asyncio.sleep(0)
        for n in range(10_000):  # all published before the reader gets a chance to run
            bus.publish("notice", {"n": n})
        received = [await pending, *await take(stream, 7)]
        assert [item[1]["n"] for item in received if item] == list(range(9_992, 10_000))
        await stream.aclose()
    run(scenario)


def test_job_progress_is_throttled_and_the_newest_value_is_delivered_late() -> None:
    async def scenario() -> None:
        bus = EventBus(progress_interval_s=0.2)
        stream = bus.subscribe(idle_s=1.0)
        pending = asyncio.ensure_future(anext(stream))
        await asyncio.sleep(0)
        for i in range(10):
            bus.publish("job.progress", {"id": "j_a", "progress": i / 10})
        assert await pending == ("job.progress", {"id": "j_a", "progress": 0.0})
        loop = asyncio.get_running_loop()
        started = loop.time()
        late = await anext(stream)
        assert late == ("job.progress", {"id": "j_a", "progress": 0.9})
        assert loop.time() - started >= 0.15   # held back until the window ended
        # Another job has its own window.
        bus.publish("job.progress", {"id": "j_b", "progress": 0.5})
        assert await anext(stream) == ("job.progress", {"id": "j_b", "progress": 0.5})
        await stream.aclose()
    run(scenario)


def test_at_most_four_progress_events_per_second_per_job() -> None:
    async def scenario() -> list[Event | None]:
        bus = EventBus()  # default: 0.25 s window
        stream = bus.subscribe(idle_s=0.05)
        received: list[Event | None] = []

        async def reader() -> None:
            async for item in stream:
                if item is not None:
                    received.append(item)

        task = asyncio.ensure_future(reader())
        await asyncio.sleep(0)
        loop = asyncio.get_running_loop()
        end = loop.time() + 1.0
        i = 0
        while loop.time() < end:
            bus.publish("job.progress", {"id": "j_x", "progress": min(1.0, i / 1000)})
            i += 1
            await asyncio.sleep(0.005)
        await asyncio.sleep(0.3)
        bus.close()
        await task
        return received
    received = run(scenario)
    # ~1 s of updates every 5 ms: 4-5 windows plus the trailing value, never 200.
    assert 3 <= len(received) <= 6


def test_a_status_change_discards_held_progress_for_that_job() -> None:
    async def scenario() -> None:
        bus = EventBus(progress_interval_s=0.1)
        stream = bus.subscribe(idle_s=0.3)
        pending = asyncio.ensure_future(anext(stream))
        await asyncio.sleep(0)
        bus.publish("job.progress", {"id": "j_a", "progress": 0.1})
        bus.publish("job.progress", {"id": "j_a", "progress": 0.9})  # held back
        bus.publish("job", {"job": {"id": "j_a", "status": "done"}})
        assert await pending == ("job.progress", {"id": "j_a", "progress": 0.1})
        assert await anext(stream) == ("job", {"job": {"id": "j_a", "status": "done"}})
        assert await anext(stream) is None  # the stale 0.9 never arrives
        # The finished job's window is forgotten: a new progress event passes at once.
        bus.publish("job.progress", {"id": "j_a", "progress": 0.0})
        assert await anext(stream) == ("job.progress", {"id": "j_a", "progress": 0.0})
        await stream.aclose()
    run(scenario)


def test_publish_from_another_thread_is_delivered_on_the_loop() -> None:
    async def scenario() -> None:
        bus = EventBus()
        stream = bus.subscribe()
        pending = asyncio.ensure_future(anext(stream))
        await asyncio.sleep(0)
        loop_thread = threading.get_ident()
        seen_on: list[int] = []
        original = bus._deliver  # observe which thread delivers

        def spy(event: str, data: dict[str, Any]) -> None:
            seen_on.append(threading.get_ident())
            original(event, data)

        bus._deliver = spy  # type: ignore[method-assign]
        worker = threading.Thread(target=bus.publish, args=("take", {"take": {"id": "t_1"}}))
        worker.start()
        worker.join()
        assert await pending == ("take", {"take": {"id": "t_1"}})
        assert seen_on == [loop_thread]
        await stream.aclose()
    run(scenario)


def test_publish_without_any_loop_or_subscriber_is_harmless() -> None:
    bus = EventBus()
    bus.publish("notice", {"message": "nobody listens"})
    bus.publish("job.progress", {"id": "j_a", "progress": 0.5})
    bus.close()
    assert bus.ui_clients == 0


def test_invalid_queue_size_is_rejected() -> None:
    with pytest.raises(ValueError):
        EventBus(queue_size=0)
