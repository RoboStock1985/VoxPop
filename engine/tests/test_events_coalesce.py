"""Event coalescing, throttling, slow clients, notices and alerts, with a fake clock
(SPEC §7.4, §7.5, §7.7; §7.8 tests 1, 2, 3, 5, 8, 9)."""
from __future__ import annotations

import asyncio
import json
from collections.abc import Awaitable, Callable
from typing import Any

from voxpop_engine.evidence import NoticeBoard
from voxpop_engine.events import EventBus, Stream

TOPIC = "chapter:c_0123456789abcdef"


class FakeClock:
    """Monotonic fake time plus a timer queue that ``advance`` fires in order."""

    def __init__(self) -> None:
        self.now = 1000.0
        self.timers: list[Any] = []

    def monotonic(self) -> float:
        return self.now

    def time(self) -> float:
        return 1_800_000_000.0 + self.now

    def call_later(self, delay: float, fn: Callable[..., Any], *args: Any) -> Any:
        clock = self

        class Handle:
            def __init__(self) -> None:
                self.when = clock.now + delay
                self.live = True

            def cancel(self) -> None:
                self.live = False

        handle = Handle()
        self.timers.append((handle, fn, args))
        return handle

    def advance(self, seconds: float) -> None:
        end = self.now + seconds
        while True:
            due = [t for t in self.timers if t[0].live and t[0].when <= end]
            if not due:
                break
            handle, fn, args = min(due, key=lambda t: t[0].when)
            self.timers.remove((handle, fn, args))
            self.now = max(self.now, handle.when)
            fn(*args)
        self.now = end


def scenario(fn: Callable[[FakeClock, EventBus], Awaitable[None]], **kw: Any) -> None:
    async def main() -> None:
        clock = FakeClock()
        bus = EventBus(clock=clock.monotonic, call_later=clock.call_later, **kw)
        await fn(clock, bus)
    asyncio.run(main())


def hello(stream: Stream, resync: str | None) -> tuple[str, dict[str, Any]]:
    return "hello", {"stream": {**stream.view(), "resync": resync}, "state": {}}


def drain(stream: Stream) -> list[tuple[str, dict[str, Any]]]:
    out = [(n, d) for n, d, _ in stream.items]
    stream.items.clear()
    stream.counted = 0
    return out


def test_ten_gpu_publishes_in_100ms_give_one_now_and_the_tenth_at_500ms() -> None:
    async def go(clock: FakeClock, bus: EventBus) -> None:
        stream = bus.open(hello=hello)
        drain(stream)
        for i in range(10):
            bus.publish("gpu", {"n": i})
            clock.advance(0.01)
        assert drain(stream) == [("gpu", {"n": 0})]
        clock.advance(0.399)
        assert drain(stream) == []
        clock.advance(0.002)
        assert drain(stream) == [("gpu", {"n": 9})]
        clock.advance(5)
        assert drain(stream) == []
    scenario(go)


def test_spend_is_one_second_and_chapter_progress_is_per_chapter() -> None:
    async def go(clock: FakeClock, bus: EventBus) -> None:
        stream = bus.open()
        for i in range(3):
            bus.publish("spend", {"n": i})
            bus.publish("chapter.progress", {"chapter_id": "a", "n": i})
            bus.publish("chapter.progress", {"chapter_id": "b", "n": i})
        assert [d["n"] for _, d in drain(stream)] == [0, 0, 0]
        clock.advance(0.6)
        assert sorted((n, d.get("chapter_id")) for n, d in drain(stream)) == [
            ("chapter.progress", "a"), ("chapter.progress", "b")]
        clock.advance(0.5)
        assert drain(stream) == [("spend", {"n": 2})]
    scenario(go)


def test_three_changes_to_one_line_in_250ms_make_one_merged_change() -> None:
    async def go(clock: FakeClock, bus: EventBus) -> None:
        stream = bus.open(topics=[TOPIC])
        bus.publish("segments.delta", {"topic": TOPIC, "changes": [{"id": "s1", "state": "q"}]})
        clock.advance(0.1)
        bus.publish("segments.delta", {"topic": TOPIC, "changes": [{"id": "s1", "text": "t"}]})
        clock.advance(0.1)
        bus.publish("segments.delta", {"topic": TOPIC, "changes": [{"id": "s1", "state": "d"}]})
        assert drain(stream) == []
        clock.advance(0.06)
        assert drain(stream) == [("segments.delta", {
            "topic": TOPIC, "changes": [{"id": "s1", "state": "d", "text": "t"}]})]
    scenario(go)


def test_two_thousand_line_changes_in_ten_seconds_make_at_most_41_deltas() -> None:
    async def go(clock: FakeClock, bus: EventBus) -> None:
        stream = bus.open(topics=[TOPIC])
        got = 0
        for i in range(2000):
            bus.publish("segments.delta", {"topic": TOPIC, "changes": [
                {"id": f"s{i % 300}", "n": i}]})
            clock.advance(0.005)
            got += sum(1 for n, _ in drain(stream) if n == "segments.delta")
        clock.advance(0.3)
        got += sum(1 for n, _ in drain(stream) if n == "segments.delta")
        assert 1 <= got <= 41
    scenario(go)


def test_a_finishing_work_item_discards_its_held_progress() -> None:
    async def go(clock: FakeClock, bus: EventBus) -> None:
        stream = bus.open()
        bus.publish("work_item.progress", {"id": "w1", "n": 1})
        bus.publish("work_item.progress", {"id": "w1", "n": 2})
        bus.publish("work_item.progress", {"id": "w2", "n": 2})
        bus.publish("work_item", {"work_item": {"id": "w1", "state": "done"}})
        clock.advance(1)
        got = drain(stream)
        assert ("work_item.progress", {"id": "w1", "n": 2}) not in got
        names = [(n, d.get("id")) for n, d in got]
        assert names.index(("work_item.progress", "w1")) < names.index(("work_item", None))
        assert ("work_item.progress", "w2") in names
        assert sum(1 for n, d in got if n == "work_item.progress" and d["id"] == "w1") == 1
        bus.publish("work_item.progress", {"id": "w1", "n": 3})
        clock.advance(1)
        assert ("work_item.progress", {"id": "w1", "n": 3}) in drain(stream)  # forgotten, new run
    scenario(go)


def test_a_stream_that_never_reads_gets_an_overflow_hello_and_no_old_state() -> None:
    async def go(clock: FakeClock, bus: EventBus) -> None:
        stream = bus.open(hello=hello)
        other = bus.open(hello=hello)
        for i in range(600):
            bus.publish("settings", {"n": i})
            if i % 100 == 0:
                drain(other)
        assert stream.dropped > 0
        got = drain(stream)
        assert got[0][0] == "hello" and got[0][1]["stream"]["resync"] == "overflow"
        assert all(n == "hello" or d["n"] > 511 for n, d in got)
        assert not [1 for n, d in got if n == "settings" and d["n"] < 512]
        bus.publish("settings", {"n": 1000})
        assert drain(stream)[-1] == ("settings", {"n": 1000})
    scenario(go)


def test_five_identical_notices_give_one_now_and_one_with_count_4_at_10s() -> None:
    async def go(clock: FakeClock, bus: EventBus) -> None:
        stream = bus.open()
        note = {"level": "warn", "code": "disk_low", "ref": None, "message": "m"}
        for _ in range(5):
            bus.publish("notice", dict(note))
            clock.advance(1)
        bus.publish("notice", {**note, "code": "other"})
        first = drain(stream)
        assert [(n, d["code"], d["count"]) for n, d in first] == [
            ("notice", "disk_low", 1), ("notice", "other", 1)]
        clock.advance(4.9)
        assert drain(stream) == []
        clock.advance(0.2)
        late = drain(stream)
        assert [(d["code"], d["count"]) for _, d in late] == [("disk_low", 4)]
    scenario(go)


def test_a_notice_with_another_ref_is_not_a_repeat() -> None:
    async def go(clock: FakeClock, bus: EventBus) -> None:
        stream = bus.open()
        for i in ("a", "b"):
            bus.publish("notice", {"code": "x", "ref": {"type": "chapter", "id": i}})
        assert len(drain(stream)) == 2
    scenario(go)


def test_a_planted_key_never_reaches_a_frame_or_the_alerts() -> None:
    key = "sk-ant-abcdefghijklmnopqrstuvwx"

    async def go(clock: FakeClock, bus: EventBus) -> None:
        stream = bus.open(hello=hello)
        board = NoticeBoard(publish=bus.publish, ui_clients=lambda: bus.ui_clients, clock=clock)
        board.notice("x", "warn", f"bad {key}")
        board.alert("host_hung:h1:20260101-000000Z", f"stuck {key}", title=f"T {key}")
        board.notify("gpu_wedged", "error", f"wedged {key}")
        frames = drain(stream)
        assert [n for n, _ in frames].count("notice") == 3
        assert key not in json.dumps(frames) and key not in json.dumps(board.alerts())
        alert = next(d for n, d in frames if d.get("alert_key"))
        assert alert["alert_key"].startswith(("host_hung:", "gpu_wedged:"))
    scenario(go)
