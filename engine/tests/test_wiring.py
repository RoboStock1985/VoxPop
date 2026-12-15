"""The GPU stack, the flow and the scheduler's events wired into the engine (unit
``engine-wiring``; SPEC §4.5 steps 13-14, §4.6, §6.9, §7.2-§7.3, §10.6.1, §9.10 steps 1-2).

In-process: ``wiring.build`` over a test home makes every part and starts nothing; the hooks map
the scheduler's, the flow's and the stack's events onto the bus; the publisher coalesces ``gpu``
and ``work.summary``; the scheduler keeps unsent work queued at quit; the drain reads the real
pool's ``wedged`` and gives running work its bounded finish; ``unload_idle`` tears a real fake
host down under the lease. Live: one line on a ``--fake`` engine goes through the GPU stack, its
events reach SSE on ``booth`` and ``segment:<id>``, and SIGTERM closes the stack. Fake workers
only: no model, no real lease, no paid call.
"""
from __future__ import annotations

import asyncio
import fcntl
import json
import os
import threading
import time
import urllib.error
import urllib.request
from types import SimpleNamespace
from typing import Any

import pytest

from tests.helpers import procs
from tests.helpers.live_engine import LiveEngine
from voxpop_engine import __main__ as m
from voxpop_engine import arbiter as arb
from voxpop_engine import fake_device, foreign_apps, wiring
from voxpop_engine import lease as ls
from voxpop_engine import scheduler as sch
from voxpop_engine import worker_client as WC

from test_gpu_worker_fake import _real_lease_guard  # noqa: F401  (autouse: the real lease is guarded)

LINE = "It was a bright cold day in April, and the clocks were striking thirteen."
PORT = 8693


class Bus:
    """The event bus as the wiring sees it: ``publish`` and ``ui_clients``."""

    def __init__(self) -> None:
        self.events: list[tuple[str, dict[str, Any]]] = []
        self.ui_clients = 0

    def publish(self, event: str, data: dict[str, Any]) -> None:
        self.events.append((event, data))

    def named(self, name: str) -> list[dict[str, Any]]:
        return [d for e, d in self.events if e == name]


@pytest.fixture
def built(paths: Any, db: Any, library: Any) -> Any:
    bus = Bus()
    w = wiring.build(paths, db, library, bus, fake=True, checks={}, pause_reason="restart",
                     scale=0.1)
    yield w, bus
    w.trail.stop()


def _engine(w: Any, db: Any) -> Any:
    eng = SimpleNamespace(db=db, parts=w.parts(), fake=True)
    w.attach(eng)
    return eng


# -- build: the parts, nothing started ------------------------------------------------------------

def test_build_makes_every_part_and_starts_nothing(built: Any, paths: Any) -> None:
    w, _ = built
    parts = w.parts()
    for name in ("flow", "scheduler", "gpu_stack", "gpu_status", "unload_idle", "arbiter",
                 "windows_memory", "sleep_watch", "guard", "admin_alerts", "admin_gpu"):
        assert parts[name] is not None, name
    assert callable(parts["gpu_status"]) and callable(parts["unload_idle"])
    assert parts["flow"].scheduler is parts["scheduler"] and parts["flow"].pool is w.stack.pool
    assert parts["arbiter"] is w.stack.arbiter and parts["sleep_watch"] is w.stack.sleep
    assert parts["scheduler"].arbiter is w.stack.arbiter
    assert parts["scheduler"].store is w.store and w.store.on_change == w.item_changed
    assert w.checks["lease_checks"]["state"] == "ok"
    assert w.checks["version_record"]["state"] == "ok"      # fake: every version is `fake`
    assert w.scheduler.paused and w.scheduler.status()["pause_reason"] == "restart"
    assert w.stack.arbiter._task is None and w.scheduler._loop_task is None
    assert w.trail.kernel.status == "not_started"
    assert w.stack.pool.current() is None and procs.find(str(paths.app_home)) == []
    assert w.guard.lease_status_fields()[foreign_apps.SHARING_FIELD] in (
        "not_running", "no_patch", "not_measurable")
    assert not w.live


def test_start_runs_everything_and_a_failed_start_decision_only_pauses_the_lane(
        built: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    w, bus = built

    def broken(check: Any, rows: Any) -> None:
        raise RuntimeError("an incidents row the procedure can't read")
    monkeypatch.setattr(w.stack.procedure, "at_start", broken)

    async def go() -> None:
        await w.start()
        try:
            assert w.live and w.checks["kernel_log"]["state"] == "ok"
            assert w.start_check is not None and w.start_check.pause_reason is None
            assert w.stack.arbiter.paused == "owner" and w.stack.procedure.canary_owed
            assert w.stack.arbiter._task is not None and w.scheduler._loop_task is not None
            await asyncio.sleep(0.6)                      # the publisher's first ticks
            assert bus.named("gpu") and bus.named("gpu")[0]["gpu"]["lane"]["state"] == "paused"
        finally:
            await w.scheduler.shutdown(timeout=1.0)
            await w.stack.close()
            await w.shutdown()
        assert w._tasks == [] and not w.live

    asyncio.run(go())


def test_a_fake_engine_has_the_fake_cards_idle_baseline(built: Any) -> None:
    w, _ = built
    stored = w.guard.guard._baseline()
    assert stored["driver_version"] == "fake" and stored["used_mb"] == 0
    from voxpop_engine import guard as gd
    baseline, why = gd.parse_baseline(stored, driver_version="fake")
    assert baseline is not None and why is None


# -- the scheduler's and the stack's events -------------------------------------------------------

def test_an_interactive_line_publishes_work_item_and_booth_delta(built: Any) -> None:
    w, bus = built
    w.live = True
    segment, item = w.flow.perform_line(text=LINE, voice={"preset": "default"})
    states = [d["work_item"]["state"] for d in bus.named("work_item")
              if d["work_item"]["id"] == item["id"]]
    assert states == ["queued", "waiting"]            # the queue is paused at start
    view = bus.named("work_item")[0]["work_item"]
    assert view["priority"] == "interactive" and view["segment_id"] == segment["id"]
    deltas = bus.named("segments.delta")
    assert deltas and all(d["topic"] == "booth" for d in deltas)
    change = deltas[-1]["changes"][0]
    assert change["id"] == segment["id"] and set(change) == {
        "id", "state", "circled_take_id", "nq_verdict", "attempts", "take_count", "last_error",
        "text_rev", "updated_at"}


def test_production_items_have_no_per_item_events(built: Any) -> None:
    w, bus = built
    w.live = True
    w.scheduler.store.enqueue(kind="canary", lane="gpu", origin="system", reason="test")
    assert bus.named("work_item") == [] and bus.named("segments.delta") == []


def test_nothing_is_published_before_the_engine_serves(built: Any) -> None:
    w, bus = built
    w.flow.perform_line(text=LINE, voice={"preset": "default"})
    w.lease_event({"ev": "lease", "req_id": "w_0123456789abcdef:1", "state": "acquired"})
    assert bus.events == []


def test_lease_events_show_the_wait_and_the_lease_acquired(built: Any,
                                                          monkeypatch: pytest.MonkeyPatch) -> None:
    w, bus = built
    w.live = True
    _, item = w.flow.perform_line(text=LINE, voice={"preset": "default"})
    req = arb.GpuRequest(id=f"{item['id']}:1", host="chatterbox",
                         command={"cmd": "tts.generate", "model_key": "chatterbox-en"},
                         priority=arb.INTERACTIVE, work_item_id=item["id"])
    monkeypatch.setattr(w.stack.arbiter, "request", lambda rid: req if rid == req.id else None)
    bus.events.clear()
    holder = {"app": "other-app", "pid": 4321, "host": "musicgen", "purpose": "generate",
              "since": "2026-12-10T10:00:00.000Z", "source": "note", "earlier_run": False}
    w.lease_event({"ev": "lease", "req_id": "arb:load:1", "state": "acquired"})   # lifecycle step
    w.lease_event({"ev": "lease", "req_id": req.id, "state": "waiting", "holder": holder,
                   "waited_s": 1.5})
    w.lease_event({"ev": "lease", "req_id": req.id + ".r2", "state": "acquired",
                   "waited_s": 2.0, "max_hold_s": 235.0})                       # a retry's id
    w.lease_event({"ev": "lease", "req_id": req.id, "state": "released", "held_s": 1.0})
    progress = bus.named("work_item.progress")
    assert len(progress) == 2
    waiting, acquired = progress
    assert waiting["id"] == item["id"] and waiting["state"] == "dispatched"
    assert waiting["progress"] is None and waiting["wait"]["reason"] == "waiting_lease"
    assert waiting["wait"]["holder"] == {"app": "other-app", "pid": 4321, "host_key": "musicgen",
                                         "purpose": "generate",
                                         "since": "2026-12-10T10:00:00.000Z"}
    assert acquired == {"id": item["id"], "state": "dispatched", "progress": 0.0, "eta_s": None,
                        "wait": None}
    assert w._gpu_dirty


def test_lease_events_of_production_requests_have_no_progress(built: Any,
                                                              monkeypatch: pytest.MonkeyPatch
                                                              ) -> None:
    w, bus = built
    w.live = True
    req = arb.GpuRequest(id="w_0123456789abcdef:1", host="chatterbox",
                         command={"cmd": "tts.generate"}, priority=arb.PRODUCTION,
                         work_item_id="w_0123456789abcdef")
    monkeypatch.setattr(w.stack.arbiter, "request", lambda rid: req)
    w.lease_event({"ev": "lease", "req_id": req.id, "state": "acquired"})
    assert bus.named("work_item.progress") == []


def test_the_publisher_coalesces_gpu_and_work_summary(built: Any, db: Any) -> None:
    w, bus = built
    _engine(w, db)
    w.live = True
    w.tick()
    gpu = bus.named("gpu")
    assert len(gpu) == 1 and gpu[0]["gpu"]["lane"]["lane"] == "gpu"
    assert gpu[0]["gpu"]["kernel_log"] in ("readable", "unavailable")
    summary = bus.named("work.summary")
    assert len(summary) == 1 and summary[0]["work"]["paused"] is True
    w.tick()
    assert len(bus.named("gpu")) == 1 and len(bus.named("work.summary")) == 1   # nothing changed
    w.lane_changed({"state": "running"})
    w.tick()
    assert len(bus.named("gpu")) == 2 and len(bus.named("work.summary")) == 2


def test_a_settings_event_reaches_the_pools_idle_unload(built: Any, db: Any) -> None:
    w, bus = built
    _engine(w, db)
    bus_publish = w.bus.publish
    bus_publish("settings", {"settings": {"idle_unload_s": 120}})
    assert w.stack.pool.idle_unload_s == pytest.approx(120 * 0.1)
    assert bus.named("settings")                          # still delivered


def test_notices_become_alerts_once_then_plain_notices(built: Any) -> None:
    w, bus = built
    w.live = True
    key = "host_hung:chatterbox:20261210-120000Z"
    hung = {"level": "error", "code": "host_hung", "alert_key": key,
            "message": "The Chatterbox host hasn't answered for 5 min.", "host": "chatterbox"}
    w.notice(hung)
    w.notice(hung)
    w.notice({"level": "warning", "code": "card_shared", "message": "Waiting for the GPU"})
    notices = bus.named("notice")
    assert [n["alert_key"] for n in notices] == [key, key, None]
    assert [a["key"] for a in w.board.alerts()] == [key]          # kept once, for the admin
    assert notices[2]["level"] == "warn" and set(notices[0]) == {
        "level", "code", "message", "ref", "alert_key", "count", "at"}


def test_section_records_map_onto_lease_log_lines() -> None:
    arbiter_record = {
        "request_id": "w_0123456789abcdef:1", "req_id": "w_0123456789abcdef:1",
        "host": "chatterbox", "cmd": "tts.generate", "priority": "interactive",
        "work_item_id": "w_0123456789abcdef",
        "wait": {"outcome": "acquired", "wait_s": 0.25, "yield_s": 0.0, "attempts": 1,
                 "foreign_holders": []},
        "handover": False, "previous_holder": None, "guard": [], "guard_verdict": "clear",
        "proceeded_unproven": [], "admission": {"ok": True}, "outcome": "done", "code": None,
        "held_s": 1.5, "overrun_s": None}
    line = wiring.lease_log_fields(arbiter_record)
    assert (line["purpose"], line["outcome"], line["guard"]) == ("tts.generate", "released",
                                                                 "clear")
    assert line["wait_s"] == 0.25 and line["hold_s"] == 1.5
    assert line["work_item_id"] == "w_0123456789abcdef"
    assert wiring.lease_log_fields(arbiter_record, hung=True)["outcome"] == "hung"
    canary = {**arbiter_record, "req_id": "canary-1", "priority": arb.RECOVERY,
              "outcome": "exit", "guard_verdict": "weird"}
    line = wiring.lease_log_fields(canary)
    assert (line["purpose"], line["outcome"], line["guard"]) == ("canary", "incident", "skipped")
    teardown = {"req_id": "pool:teardown:1", "host": "chatterbox", "cmd": "teardown",
                "reason": "quit", "pid": 42, "wait": {"wait_s": 0.0, "yield_s": 0.0,
                                                       "attempts": 1},
                "settle": {"result": "settled"}, "outcome": "done", "returncode": 0,
                "held_s": 0.6}
    line = wiring.lease_log_fields(teardown)
    assert (line["purpose"], line["outcome"], line["settle"]) == ("teardown", "released",
                                                                  {"result": "settled"})
    withdrawn = {**teardown, "wait": None, "outcome": "withdrawn", "held_s": 0.0}
    assert wiring.lease_log_fields(withdrawn)["outcome"] == "withdrawn"


# -- the scheduler at the owner's resume and at quit ----------------------------------------------

class StubLane:
    """The arbiter as the scheduler sees it: a pause, the queue, and requests run on demand."""

    def __init__(self, paused: str | None = None) -> None:
        self.paused = paused
        self.resumed = 0
        self.pending: dict[str, tuple[arb.GpuRequest, asyncio.Future[arb.GpuResult]]] = {}

    def pause(self, reason: str = "owner") -> None:
        self.paused = reason

    def resume(self) -> None:
        self.resumed += 1
        self.paused = None

    def waiting(self) -> list[arb.GpuRequest]:
        return [r for r, f in self.pending.values() if not f.done()]

    def cancel(self, rid: str) -> bool:
        return False

    async def run(self, request: arb.GpuRequest) -> arb.GpuResult:
        future: asyncio.Future[arb.GpuResult] = asyncio.get_running_loop().create_future()
        self.pending[request.id] = (request, future)
        return await future

    def close(self) -> None:
        """As ``GpuArbiter.close``: requests not yet sent end ``cancelled`` at ``queued``."""
        for request, future in self.pending.values():
            if not future.done():
                future.set_result(arb.GpuResult(
                    request, arb.Outcome("cancelled", message="The engine is shutting down."),
                    request.cmd, cancelled_at="queued"))


def _request(item: dict[str, Any]) -> arb.GpuRequest:
    return arb.GpuRequest(id=sch.req_id(item), host="chatterbox",
                          command={"cmd": "tts.generate", "model_key": "chatterbox-en"},
                          priority=arb.PRODUCTION, work_item_id=item["id"])


def test_the_owners_resume_reaches_a_lane_paused_for_restart(db: Any) -> None:
    resumed: list[str] = []
    lane = StubLane(paused="restart")
    s = sch.Scheduler(db, arbiter=lane, build_request=_request, pause_reason="recovered",
                      resume_lane=lambda: resumed.append("procedure"))
    assert s.paused and s.status()["pause_reason"] == "recovered"
    s.resume()
    assert resumed == ["procedure"] and lane.resumed == 0 and not s.paused
    breaker = StubLane(paused="breaker")
    s2 = sch.Scheduler(db, arbiter=breaker, build_request=_request, resume_lane=lambda: None)
    s2.resume()
    assert breaker.paused == "breaker"                  # the procedure's pause is left alone
    owner = StubLane(paused="owner")
    s3 = sch.Scheduler(db, arbiter=owner, build_request=_request)
    s3.resume()
    assert owner.resumed == 1                           # without a hook, the arbiter directly


def test_at_quit_work_never_sent_stays_queued(db: Any) -> None:
    async def go() -> tuple[str, float]:
        lane = StubLane()
        s = sch.Scheduler(db, arbiter=lane, build_request=_request, start_paused=False)
        item = s.store.enqueue(kind="canary", lane="gpu", origin="system", reason="test")
        assert [i["id"] for i in s.tick()] == [item["id"]]
        await asyncio.sleep(0.01)
        assert s.store.get(item["id"])["status"] == "dispatched" and lane.waiting()
        t0 = time.monotonic()
        await s.shutdown(timeout=5.0)                   # queued in the arbiter: not waited for
        waited = time.monotonic() - t0
        assert lane.paused == "quit" and s.paused
        lane.close()
        await s.shutdown()                              # stop_services' second call
        return s.store.get(item["id"])["status"], waited

    status, waited = asyncio.run(go())
    assert status == "queued" and waited < 1.0


def test_at_quit_running_work_gets_its_bounded_finish(db: Any) -> None:
    async def go() -> str:
        lane = StubLane()
        s = sch.Scheduler(db, arbiter=lane, build_request=_request, start_paused=False)
        item = s.store.enqueue(kind="canary", lane="gpu", origin="system", reason="test")
        s.tick()
        await asyncio.sleep(0.01)
        request, future = lane.pending[sch.req_id(s.store.get(item["id"]))]
        lane.pending.clear()                            # sent: no longer in the arbiter's queue

        async def answer() -> None:
            await asyncio.sleep(0.2)
            future.set_result(arb.GpuResult(request, arb.Outcome("done", event={"ev": "done"}),
                                            request.cmd))
        asyncio.get_running_loop().create_task(answer())
        await s.shutdown(timeout=5.0)
        return s.store.get(item["id"])["status"]

    assert asyncio.run(go()) == "done"


# -- the drain ------------------------------------------------------------------------------------

class _Sched:
    paused = False

    def __init__(self) -> None:
        self.timeouts: list[float] = []

    def pause(self, reason: str) -> None:
        self.paused = True

    async def shutdown(self, timeout: float = 10.0) -> None:
        self.timeouts.append(timeout)


def _drain_engine(wedged: Any, *, mode: str | None = None) -> Any:
    arbiter = SimpleNamespace(in_flight=None, hosts_hung=(), paused=None,
                              pause=lambda reason: None)

    class Pool:
        def hung(self, host: str) -> None:
            return None

        def gpu_hosts(self) -> list[str]:
            return []

        async def close(self) -> list[dict[str, Any]]:
            return []

    pool = Pool()
    pool.wedged = wedged                                # HostPool's is a property, not a method

    class Stack:
        async def close(self) -> list[dict[str, Any]]:
            return await pool.close()

    stack = Stack()
    stack.arbiter, stack.pool = arbiter, pool           # type: ignore[attr-defined]
    sched = _Sched()
    parts: dict[str, Any] = {"gpu_stack": stack, "scheduler": sched}
    if mode is not None:
        parts["shutdown_mode"] = mode
    return SimpleNamespace(parts=parts, stdin_eof=threading.Event()), sched


@pytest.fixture
def quiet(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(m, "emit", lambda tag, body: True)


def test_the_drain_reads_the_real_pools_wedged_property(quiet: None) -> None:
    engine, _ = _drain_engine("settle_failed")
    assert asyncio.run(m.Drain(engine, poll_s=0.01).run()) == ([], True)
    engine, _ = _drain_engine(None)
    assert asyncio.run(m.Drain(engine, poll_s=0.01).run()) == ([], False)


def test_the_drain_gives_running_work_its_finish_except_on_eof_or_session_end(
        quiet: None) -> None:
    engine, sched = _drain_engine(None)
    asyncio.run(m.Drain(engine, poll_s=0.01, cpu_finish_s=3.0).run())
    assert sched.timeouts == [3.0]
    engine, sched = _drain_engine(None, mode="session_ending")
    asyncio.run(m.Drain(engine, poll_s=0.01, cpu_finish_s=3.0).run())
    assert sched.timeouts == [0.0]
    engine, sched = _drain_engine(None)
    engine.stdin_eof.set()
    asyncio.run(m.Drain(engine, poll_s=0.01, cpu_finish_s=3.0).run())
    assert sched.timeouts == [0.0]


# -- unload_idle on a real fake host --------------------------------------------------------------

def test_unload_idle_tears_an_idle_host_down_under_the_lease(
        paths: Any, db: Any, library: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("VOXPOP_FAKE_TIME_SCALE", "VOXPOP_FAKE_SEC_PER_SEC", "VOXPOP_FAKE_CRASH_AT"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(WC, "_code_sha256", None)
    w = wiring.build(paths, db, library, Bus(), fake=True, checks={}, scale=0.1)

    async def go() -> list[str]:
        try:
            await w.stack.pool.ensure_ready("chatterbox")     # the spawn holds no lease
            assert w.stack.pool.current() == "chatterbox"
            done = await w.unload_idle()
            assert w.stack.pool.current() is None
            return done
        finally:
            await w.stack.close()

    try:
        assert asyncio.run(go()) == ["chatterbox"]
    finally:
        w.trail.stop()
        procs.assert_none_left(str(paths.app_home))
    lines = [json.loads(x) for p in sorted((paths.app_home / "logs").glob("lease-*.jsonl"))
             for x in p.read_text().splitlines() if x.strip()]
    teardown = [x for x in lines if x["purpose"] == "teardown" and x["host"] == "chatterbox"]
    assert teardown and teardown[0]["outcome"] == "released" and teardown[0]["settle"]


# -- live: one line through the GPU stack, its events on SSE, and the quit ----------------------

def _call(method: str, path: str, body: Any = None) -> tuple[int, Any]:
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(f"http://127.0.0.1:{PORT}{path}", data=data, method=method,
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, json.loads(r.read() or b"null")
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read() or b"null")


class Sse:
    """One event stream read on a thread: ``(event, data)`` in arrival order."""

    def __init__(self, topics: str) -> None:
        self.events: list[tuple[str, dict[str, Any]]] = []
        self._resp = urllib.request.urlopen(
            f"http://127.0.0.1:{PORT}/api/v1/events?topics={topics}", timeout=120)
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self) -> None:
        name = ""
        try:
            for raw in self._resp:
                line = raw.decode("utf-8").rstrip("\n")
                if line.startswith("event: "):
                    name = line[7:]
                elif line.startswith("data: ") and name:
                    self.events.append((name, json.loads(line[6:])))
        except (OSError, ValueError, AttributeError):   # closed under the reader
            pass

    def wait(self, pred: Any, timeout: float = 60.0) -> None:
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            if any(pred(e, d) for e, d in list(self.events)):
                return
            time.sleep(0.05)
        raise AssertionError(f"event not seen; got {[e for e, _ in self.events]}")

    def index(self, pred: Any) -> int:
        return next(i for i, (e, d) in enumerate(self.events) if pred(e, d))

    def close(self) -> None:
        try:
            self._resp.close()
        except OSError:
            pass


def test_live_line_goes_through_the_gpu_stack_and_its_events_reach_sse() -> None:
    with LiveEngine(port=PORT) as eng:
        eng.wait_ready()
        booth = Sse("booth")
        own: Sse | None = None
        try:
            assert _call("POST", "/api/v1/queue/resume", {})[0] == 200
            status, body = _call("POST", "/api/v1/booth/segments", {
                "text": LINE, "engine_key": "chatterbox", "model_key": "chatterbox-en",
                "voice": {"preset": "default"}})
            assert status == 202, body                   # no longer 503: the flow is wired
            sid, wid = body["segment"]["id"], body["work_item"]["id"]
            own = Sse(f"segment:{sid}")
            booth.wait(lambda e, d: e == "take" and d["take"]["nq"]["verdict"] == "pass", 90)
            booth.wait(lambda e, d: e == "segments.delta" and any(
                c["id"] == sid and c["nq_verdict"] == "pass" for c in d["changes"]), 10)

            # §9.10 step 2: queued, lease acquired, take created, NQ checked
            def item(state: str) -> Any:
                return lambda e, d: (e == "work_item" and d["work_item"]["id"] == wid
                                     and d["work_item"]["state"] == state)
            queued = booth.index(item("queued"))
            acquired = booth.index(lambda e, d: e == "work_item.progress" and d["id"] == wid
                                   and d["wait"] is None)
            made = booth.index(lambda e, d: e == "take" and d["take"]["segment_id"] == sid)
            done = booth.index(item("done"))
            checked = booth.index(lambda e, d: e == "take" and d["take"]["nq"]["verdict"] == "pass")
            assert queued < acquired < made < done < checked
            assert booth.events[made][1]["take"]["nq"]["verdict"] == "not_run"
            deltas = [c for e, d in booth.events if e == "segments.delta" and d["topic"] == "booth"
                      for c in d["changes"] if c["id"] == sid]
            assert deltas[-1]["take_count"] == 1 and deltas[-1]["state"] == "pass"
            gpu = [d["gpu"] for e, d in booth.events if e == "gpu"]
            assert any(g["lane"]["state"] == "running" and g["lease"]["state"] == "ours"
                       for g in gpu)
            assert any(e == "work.summary" for e, _ in booth.events)

            # the line's own topic gets its takes and deltas
            own.wait(lambda e, d: e == "take" and d["take"]["nq"]["verdict"] == "pass", 30)
            own.wait(lambda e, d: e == "segments.delta" and d["topic"] == f"segment:{sid}", 10)

            # the ledger: one enter/exit pair for the generation, every section under the lease
            entries = fake_device.parse_ledger(fake_device.ledger_path(eng.home).read_text())
            assert [e.kind for e in entries if e.req_id.startswith(wid)] == ["enter", "exit"]
            assert fake_device.replay_ledger(entries) == []

            status, body = _call("GET", "/api/v1/gpu")
            assert status == 200 and [h["host_key"] for h in body["gpu"]["hosts"]] == ["chatterbox"]
            assert body["gpu"]["hosts"][0]["fake"] is True and body["gpu"]["device"] is not None
        finally:
            booth.close()
            if own is not None:
                own.close()

        # the quit closes the stack: the live host is torn down under the lease (§4.6 step 4)
        assert eng.stop_signal() == 0
        assert eng.lines[-1][:2] == ("VP_EXIT", {"reason": "signal", "wedged": False})
        phases = [b["phase"] for t, b, _ in eng.lines if t == "VP_STOPPING"]
        assert "stopping_hosts" in phases and phases[-1] == "closing"
        procs.assert_none_left(str(eng.home))
        fd = os.open(eng.root / "lease" / ls.LOCK_NAME, os.O_RDWR)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        finally:
            os.close(fd)
        lines = [json.loads(x) for p in sorted((eng.home / "logs").glob("lease-*.jsonl"))
                 for x in p.read_text().splitlines() if x.strip()]
        assert any(x["purpose"] == "teardown" and x["host"] == "chatterbox" for x in lines)
        assert any(x["purpose"] == "tts.generate" and x["work_item_id"] == wid for x in lines)
        assert "The drain failed" not in eng.stderr()
