"""Settle, the wedged GPU, sleep and resume, and incidents at engine start (SPEC §10.9.5,
§10.9.6, §10.9.8, §10.9.9).

The settle runs on a scripted device (``used_mb`` by seconds since the reap) or on the fake device
of §9.6.2 (``fake/device.json`` with ``settle`` true or false), with a manual clock that the
settle's sleep advances, so 120 s take no time. The procedure, the sleep watch and the start-up
check run on the scripted ports of ``test_incidents`` (one trace across the lane, the lease, the
hosts, settle and the canary). The lane here also holds queued ordinary work, which "runs" only
while nothing holds the lane, so the trace shows the canary going before any work. The
``gpu.wedged_at`` marker and the ``incidents`` rows are the real tables. Nothing here touches a
GPU, the real lease directory, a model or a paid API.
"""
from __future__ import annotations

import asyncio
import json
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest

from tests.test_incidents import (T0, W1, Lane, ManualClock, Trace, World, cuda, run, trigger,
                                  until)
from voxpop_engine import arbiter as arb
from voxpop_engine import evidence as ev
from voxpop_engine import fake_device as fd
from voxpop_engine import foreign_apps as fa
from voxpop_engine import incidents as inc
from voxpop_engine import lease
from voxpop_engine.gpu import Unreadable
from voxpop_engine.ids import new_id
from voxpop_engine.incidents import Detected, SettleResult

WORK = "w_0000000000000002:1"


@pytest.fixture(autouse=True)
def _real_lease_guard() -> Iterator[None]:
    real = lease.forbid_real_lease_dir()
    lease.clear_guard_hits()
    try:
        yield
    finally:
        hits = lease.guard_hits()
        lease.allow_paths(real)
        lease.clear_guard_hits()
    assert not hits, f"the real lease directory was touched: {hits}"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

class Device:
    """A scripted ``DeviceMemory``: ``curve(t)`` gives ``used_mb`` at ``t`` seconds after the
    settle started (None: a failed reading)."""

    def __init__(self, clock: ManualClock, curve: Callable[[float], int | None]) -> None:
        self.clock, self.curve = clock, curve
        self.start = clock.monotonic()
        self.reads: list[tuple[float, int | None]] = []

    def read(self) -> Any:
        t = round(self.clock.monotonic() - self.start, 6)
        used = self.curve(t)
        self.reads.append((t, used))
        if used is None:
            return Unreadable("scripted to fail")
        return {"total_mb": 32607, "used_mb": used, "free_mb": 32607 - used}


class Guard:
    def __init__(self, verdict: str) -> None:
        self.verdict, self.runs = verdict, 0

    def __call__(self) -> Any:
        self.runs += 1
        return type("GuardResult", (), {"verdict": self.verdict})()


def settler(clock: ManualClock, device: Any, *, guard: Any = None,
            history: inc.DeviceHistory | None = None, threaded: bool = False,
            results: list[SettleResult] | None = None) -> inc.VramSettle:
    async def sleep(seconds: float) -> None:
        clock.advance(seconds)
        await asyncio.sleep(0)

    return inc.VramSettle(device, history=history or inc.DeviceHistory(clock=clock),
                          guard=guard, clock=clock, sleep=sleep, threaded=threaded,
                          on_result=None if results is None else results.append)


def settle(clock: ManualClock, curve: Callable[[float], int | None], *, before_mb: int | None,
           host_mb: int | None, guard: Any = None) -> tuple[SettleResult, Device]:
    device = Device(clock, curve)
    s = settler(clock, device, guard=guard)
    return run(lambda: s.run(before_mb=before_mb, host_mb=host_mb)), device


class GatedLane(Lane):
    """The scripted lane, with queued ordinary work that runs (is traced) only while nothing
    holds the lane: not paused, recovering or wedged (§10.5.6)."""

    def __init__(self, trace: Trace) -> None:
        super().__init__(trace)
        self.work: list[str] = []

    def queue(self, req_id: str) -> None:
        self.work.append(req_id)
        self._dispatch()

    def _dispatch(self) -> None:
        while self.work and self.paused is None and self.recovering is None and not self.wedged:
            self.trace.append(("work", self.work.pop(0)))

    def begin_recovery(self, message: str = "Recovering from a GPU error", *,
                       canary_pending: bool = True) -> None:
        super().begin_recovery(message, canary_pending=canary_pending)
        self._dispatch()

    def end_recovery(self) -> None:
        super().end_recovery()
        self._dispatch()

    def pause(self, reason: str = "owner") -> None:
        super().pause(reason)
        self._dispatch()

    def resume(self) -> None:
        super().resume()
        self._dispatch()


def gated(w: World) -> GatedLane:
    lane = GatedLane(w.trace)
    w.lane = lane
    w.proc.lane = lane
    return lane


def flight(clock: ManualClock, timeout_s: float = 60.0) -> arb.InFlight:
    return arb.InFlight(host="tts-a", cmd="tts.generate", req_id="w_0000000000000001:1",
                        request_id="w_0000000000000001:1", since=clock.time(),
                        timeout_s=timeout_s, started=clock.monotonic())


def watcher(w: World, in_flight: Callable[[], Any] | None = None, **kw: Any) -> inc.SleepWatch:
    return inc.SleepWatch(lane=w.lane, procedure=w.proc, in_flight=in_flight, clock=w.clock,
                          poll_s=0.001, **kw)


def wsl_labels() -> list[str]:
    return [fa.BY_KEY[lease.SISTER_APP].label, fa.BY_KEY["chapterstream-chatterbox"].label]


# ---------------------------------------------------------------------------
# Settle (§10.9.5)
# ---------------------------------------------------------------------------

def test_the_settle_constants_are_spec_s() -> None:
    assert (inc.SETTLE_INTERVAL_S, inc.SETTLE_FLAT_READINGS, inc.SETTLE_FLAT_BAND_MB,
            inc.SETTLE_MIN_S, inc.SETTLE_RETURNED_SHARE, inc.SETTLE_DEADLINE_S) == (
        0.5, 4, 16, 2.0, 0.5, 120.0)
    assert (inc.SETTLE_SMALL_HOST_MB, inc.SETTLE_FAILED_READINGS, inc.BEFORE_READINGS) == (
        256, 3, 3)
    assert inc.SETTLE_DEADLINE_S == arb.SETTLE_DEADLINE_S        # the arbiter's cost bound
    assert set(ev.SETTLE_RESULTS) == {inc.SETTLED, inc.VRAM_NOT_FLAT, inc.VRAM_NOT_RETURNED,
                                      inc.SETTLE_NOT_MEASURABLE}


def test_flat_is_the_last_four_readings_within_16_mib_and_half_must_come_back() -> None:
    assert inc.is_flat([9000, 1000, 1016, 1008, 1004])           # only the last 4 count
    assert not inc.is_flat([1000, 1017, 1008, 1004])
    assert not inc.is_flat([1000, 1000, 1000])                   # 4 are needed
    assert inc.returned_enough(3800, 7600) and not inc.returned_enough(3799, 7600)
    assert inc.returned_enough(0, 255) and not inc.returned_enough(0, 256)
    assert inc.returned_enough(None, 7600) and inc.returned_enough(100, None)   # unknown


def test_before_mb_is_the_highest_of_the_last_three_readings_before_the_failure() -> None:
    clock = ManualClock()
    history = inc.DeviceHistory(clock=clock)
    for at, mb in ((T0 - 10, 12000), (T0 - 3, 9000), (T0 - 2, 9200), (T0 - 1, 9100),
                   (T0 + 3, 500)):
        history.add(mb, at)
    assert history.before(T0) == 9200          # 12,000 is older than the last three
    assert history.before(T0 - 2.5) == 12000
    assert history.before(T0 - 20) is None
    device = history.watch(Device(clock, lambda t: 1400 if t < 1 else None))
    device.read()                              # kept, at the clock's time (T0)
    clock.advance(1)
    assert isinstance(device.read(), Unreadable)   # a failed reading isn't kept
    assert history.before(T0 + 2, count=1) == 1400
    assert history.before(T0 + 2) == 9200 and history.before(T0 + 5) == 9100


def test_settled_once_flat_for_2_s_with_half_the_memory_back() -> None:
    curve = {0.0: 9200, 0.5: 5000, 1.0: 1400, 1.5: 1410, 2.0: 1395, 2.5: 1405}
    result, device = settle(ManualClock(), lambda t: curve.get(t, 1400), before_mb=9200,
                            host_mb=7600)
    assert [t for t, _ in device.reads] == [0.0, 0.5, 1.0, 1.5, 2.0, 2.5]   # every 0.5 s
    assert result == SettleResult("settled", before_mb=9200, after_mb=1405, released_mb=7795,
                                  host_mb=7600, seconds=2.5)
    assert result.ok and result.as_record()["seconds"] == 2.5


def test_a_card_flat_at_once_still_waits_for_the_2_s_minimum() -> None:
    result, device = settle(ManualClock(), lambda t: 1400, before_mb=9200, host_mb=7600)
    assert len(device.reads) == 5 and result.result == "settled" and result.seconds == 2.0


def test_hosts_under_256_mib_settle_on_flatness_alone() -> None:
    result, _ = settle(ManualClock(), lambda t: 9200, before_mb=9200, host_mb=200)
    assert (result.result, result.released_mb, result.seconds) == ("settled", 0, 2.0)
    unknown, _ = settle(ManualClock(), lambda t: 9200, before_mb=None, host_mb=7600)
    assert (unknown.result, unknown.released_mb) == ("settled", None)


def test_flat_but_not_back_runs_the_guard_and_another_app_makes_it_settled_unexplained() -> None:
    guard = Guard("shared")
    result, _ = settle(ManualClock(), lambda t: 9100, before_mb=9200, host_mb=7600, guard=guard)
    assert guard.runs == 1
    assert (result.result, result.vram_unexplained, result.guard, result.seconds) == (
        "settled", True, "shared", 2.0)
    assert result.released_mb == 100


def test_flat_but_not_back_with_no_other_app_is_vram_not_returned_at_120_s() -> None:
    guard = Guard("clear")
    result, device = settle(ManualClock(), lambda t: 9100, before_mb=9200, host_mb=7600,
                            guard=guard)
    assert guard.runs == 1 and len(device.reads) == 241           # 0 s to 120 s
    assert (result.result, result.after_mb, result.released_mb, result.seconds, result.guard) == (
        "vram_not_returned", 9100, 100, 120.0, "clear")
    assert not result.ok and not result.vram_unexplained
    # Memory a slow driver gives back later still settles (errata).
    slow = Guard("clear")
    late, _ = settle(ManualClock(), lambda t: 9100 if t < 30 else 1400, before_mb=9200,
                     host_mb=7600, guard=slow)
    assert (late.result, late.seconds, slow.runs) == ("settled", 31.5, 1)
    # No guard wired: nothing explains the memory.
    bare, _ = settle(ManualClock(), lambda t: 9100, before_mb=9200, host_mb=7600)
    assert (bare.result, bare.guard) == ("vram_not_returned", "not_measurable")


def test_memory_still_moving_at_120_s_is_vram_not_flat() -> None:
    guard = Guard("shared")
    result, device = settle(ManualClock(), lambda t: 9200 if int(t * 2) % 2 == 0 else 5000,
                            before_mb=9200, host_mb=7600, guard=guard)
    assert (result.result, result.seconds, guard.runs) == ("vram_not_flat", 120.0, 0)
    assert len(device.reads) == 241


def test_three_failed_readings_in_a_row_hold_the_full_120_s_then_not_measurable() -> None:
    curve = {0.0: None, 0.5: None, 1.0: 9000, 1.5: None, 2.0: None, 2.5: None}
    result, device = settle(ManualClock(), lambda t: curve.get(t, 1400), before_mb=9200,
                            host_mb=7600)
    assert len(device.reads) == 6                    # two failures, then a reading, then three
    assert (result.result, result.seconds, result.after_mb, result.released_mb) == (
        "not_measurable", 120.0, 9000, 200)
    assert result.ok                                 # the procedure goes on (§10.9.5 step 6)


def test_the_fake_device_settles_after_its_delay_or_never(vp_root: Path) -> None:
    home, procs = vp_root / "home", vp_root / "proc"
    procs.mkdir()
    clock = ManualClock()
    fd.write_device(home, foreign_used_mb=1600, settle=True, settle_s=0.5)
    fd.write_reservation(home, 7600, pid=4242, proc_root=procs)   # a fake host that has exited
    history = inc.DeviceHistory(clock=clock)
    history.add(9200, T0 - 1)
    device = fd.FakeDeviceMemory(home, clock=clock, proc_root=procs, env={})
    results: list[SettleResult] = []
    s = settler(clock, device, history=history, threaded=True, results=results)
    first = run(lambda: s(inc.PlannedStop(id="stop.test", detected_at=T0, host_mb=7600)))
    assert (first.result, first.before_mb, first.after_mb, first.released_mb, first.seconds) == (
        "settled", 9200, 1600, 7600, 2.0)
    assert history.before(clock.time()) == 1600      # the settle's readings are kept too

    fd.write_device(home, foreign_used_mb=1600, settle=False)
    fd.write_reservation(home, 7600, pid=4243, proc_root=procs)
    history.add(9200, clock.time())
    again = run(lambda: s(inc.PlannedStop(id="stop.test", detected_at=clock.time(),
                                          host_mb=7600)))
    assert (again.result, again.after_mb, again.released_mb, again.seconds) == (
        "vram_not_returned", 9200, 0, 120.0)
    assert results == [first, again]                 # every settle goes to the lease log


# ---------------------------------------------------------------------------
# The wedged GPU (§10.9.6) and the acceptance: a settle that never comes
# ---------------------------------------------------------------------------

def test_a_settle_that_never_comes_wedges_the_gpu_and_the_next_start_runs_the_canary_first(
        vp_root: Path, db: Any) -> None:
    # This run: a CUDA host dies while idle and the card never gives its memory back.
    home, procs = vp_root / "home", vp_root / "proc"
    procs.mkdir()
    fd.write_device(home, foreign_used_mb=1600, settle=False)
    fd.write_reservation(home, 7600, pid=4242, proc_root=procs)
    marker = inc.DbWedgeMarker(db)
    labels = wsl_labels()
    w = World(vp_root / "run1", rows=inc.DbIncidentRows(db), wedged_at=marker,
              wsl_apps=lambda: labels, host_vram={"tts-a": 7600, "nq": 0}.get)
    history = inc.DeviceHistory(clock=w.clock)
    history.add(9200, T0 - 1)
    results: list[SettleResult] = []
    w.proc.settle = settler(w.clock, history.watch(fd.FakeDeviceMemory(
        home, clock=w.clock, proc_root=procs, env={})), history=history, guard=Guard("clear"),
        threaded=True, results=results)
    w.items.add(W1, text="Hello.", engine_key="chatterbox")

    async def main() -> inc.Incident:
        first = await w.proc.handle(Detected(
            kind="host_died", host="tts-a", in_section=False, cuda_initialized=True,
            in_flight=(W1,), error={"code": "exited", "message": "signal 11"}))
        await asyncio.sleep(0.01)
        assert w.proc.resume() is False                    # nothing resumes a wedge
        await w.proc.close()
        return first

    first = run(main)
    assert w.trace == [("lane", "recovering", inc.RECOVERING_MESSAGE),
                       ("lease", "waiting"), ("lease", "taken"),
                       ("host", "reaped", "tts-a"), ("host", "stop", "nq"),
                       ("host", "reaped", "nq"), ("lane", "wedge")]
    assert w.lane.wedged and w.proc.phase == inc.PHASE_WEDGED
    assert w.lease.held() and ("lease", "released") not in w.trace   # the lease is kept
    assert first.host_mb == 7600 and first.stopped == ["tts-a", "nq"]
    [settled] = results
    assert (settled.result, settled.before_mb, settled.after_mb, settled.released_mb,
            settled.host_mb, settled.seconds, settled.guard) == (
        "vram_not_returned", 9200, 9200, 0, 7600, 120.0, "clear")
    assert [(r.kind, r.outcome) for r in w.proc.records] == [("host_died", "wedged"),
                                                            ("settle_failed", "wedged")]
    failed = w.proc.records[1]
    assert w.note(failed)["settle"] == settled.as_record()
    assert w.note(first)["steps"][-2]["detail"]["guard"] == "clear"   # the settle step
    [notice] = w.notices("gpu_wedged")
    assert f"also stops {labels[0]}, {labels[1]} and every other WSL program" in notice["message"]
    assert marker.get() == ev.instant(failed.detected_at)            # gpu.wedged_at
    assert w.items.items[W1].status == "dispatched"                  # left for the next start
    rows = {r["id"]: dict(r) for r in db.read("SELECT * FROM incidents")}
    assert {r["state"] for r in rows.values()} == {"wedged"}

    # The next start, ten minutes later, after the owner restarted WSL: paused, canary owed.
    w2 = World(vp_root / "run2", rows=inc.DbIncidentRows(db), wedged_at=marker)
    lane = gated(w2)
    w2.clock.advance(600)
    found = inc.start_rows(db, w2.clock.time())
    check = inc.start_check(now=w2.clock.time(), queued_work=True, wedged_at=marker.get(),
                            rows=found, notes_dir=w.notes.dir)
    assert (check.pause_reason, check.reasons, check.canary_why) == (
        "wedged_previous_run", ("wedged_previous_run", "restart"), ("wedged",))
    assert check.breaker_history == (T0,)        # the host_died; settle_failed isn't a device one
    assert check.open_incidents == ()

    async def next_start() -> None:
        w2.proc.at_start(check, found)
        lane.queue(WORK)                         # the queue, restored at start
        assert lane.paused == "wedged_previous_run" and lane.work == [WORK]
        await asyncio.sleep(0.01)
        assert ("canary", "waiting") not in w2.trace
        assert w2.proc.resume() is True          # the owner resumes: the canary first
        await until(lambda: ("canary", "waiting") in w2.trace)
        assert lane.work == [WORK]
        w2.canary.submit(trigger())
        await w2.idle()
        await w2.proc.close()

    run(next_start)
    canary_id = w2.canary.sent[0].id
    assert w2.trace == [("lane", "pause", "wedged_previous_run"),
                        ("lane", "recovering", inc.CANARY_PENDING_MESSAGE),
                        ("lane", "resume"), ("canary", "waiting"),
                        ("lane", "recovering", inc.CANARY_RUNNING_MESSAGE),
                        ("canary", "run", canary_id), ("lane", "end_recovery"),
                        ("work", WORK)]
    assert w2.canary.fresh[0] >= T0 + 600        # in a host started after the start
    assert marker.get() is None                  # the canary proved the GPU again


def test_the_wedge_marker_is_the_setting_gpu_wedged_at(db: Any) -> None:
    marker = inc.DbWedgeMarker(db)
    assert marker.get() is None
    marker.set("2026-12-09T00:02:00.000Z")
    marker.set("2026-12-09T00:03:00.000Z")       # an upsert
    rows = db.read("SELECT key, value_json FROM settings WHERE key = 'gpu.wedged_at'")
    assert [(r["key"], json.loads(r["value_json"])) for r in rows] == [
        ("gpu.wedged_at", "2026-12-09T00:03:00.000Z")]
    assert marker.get() == "2026-12-09T00:03:00.000Z"
    marker.clear()
    assert marker.get() is None and inc.MemoryWedgeMarker("x").get() == "x"


def test_a_leftover_still_in_state_d_wedges_the_gpu(vp_root: Path, db: Any) -> None:
    marker = inc.MemoryWedgeMarker()
    w = World(vp_root, rows=inc.DbIncidentRows(db), wedged_at=marker, wsl_apps=wsl_labels)

    async def main() -> inc.Incident | None:
        rec = w.proc.wedge("stuck_host", host="tts-a", pid=4321,
                           detail={"state": "D", "role": "host"})
        assert w.proc.wedge("stuck_host", host="nq") is None     # wedged already: one record
        with pytest.raises(ValueError):
            w.proc.wedge("cuda_error")
        assert w.proc.resume() is False
        return rec

    rec = run(main)
    assert rec is not None and (rec.kind, rec.outcome, rec.host) == ("stuck_host", "wedged",
                                                                     "tts-a")
    assert w.trace == [("lane", "wedge")]        # no lease is taken or released
    note = w.note(rec)
    assert (note["pid"], note["outcome"], note["device_incident"]) == (4321, "wedged", False)
    assert note["steps"] == [{"at": ev.instant(T0), "step": "wedged",
                              "detail": {"host": "tts-a", "pid": 4321, "state": "D",
                                         "role": "host", "record": rec.id}}]
    assert len(w.notices("gpu_wedged")) == 1 and marker.get() == ev.instant(T0)
    [row] = db.read("SELECT kind, state FROM incidents")
    assert (row["kind"], row["state"]) == ("stuck_host", "wedged")


def test_a_planned_teardown_that_does_not_settle_wedges_with_the_lease_kept(
        vp_root: Path) -> None:
    flat = SettleResult("vram_not_flat", before_mb=9200, after_mb=8800, host_mb=7600,
                        seconds=120.0)
    w = World(vp_root, alive=("tts-a",), dead=(), settle=(flat,),
              wedged_at=(marker := inc.MemoryWedgeMarker()), host_vram=lambda h: 7600)
    ok = run(lambda: w.proc.tear_down_hosts("sleep"))
    assert ok is False and w.proc.phase == inc.PHASE_WEDGED
    assert w.trace == [("lease", "waiting"), ("lease", "taken"), ("host", "stop", "tts-a"),
                       ("host", "reaped", "tts-a"), ("settle", "stop.sleep"), ("lane", "wedge")]
    assert w.lease.held() and marker.get() is not None
    [rec] = w.proc.records
    assert (rec.kind, rec.host, w.note(rec)["settle"]["result"]) == (
        "settle_failed", "tts-a", "vram_not_flat")
    assert w.note(rec)["steps"][0]["detail"] == {"settle": "vram_not_flat", "reason": "sleep",
                                                 "hosts": ["tts-a"], "record": rec.id}
    assert run(lambda: w.proc.tear_down_hosts("sleep")) is False   # wedged: nothing more

    stuck = World(vp_root / "stuck", alive=("tts-a",), dead=(), stuck=("tts-a",))
    assert run(lambda: stuck.proc.tear_down_hosts("sleep")) is False
    assert ("settle", "stop.sleep") not in stuck.trace and stuck.lease.held()
    assert [(r.kind, r.outcome) for r in stuck.proc.records] == [("stuck_host", "wedged")]


# ---------------------------------------------------------------------------
# Sleep and resume (§10.9.8)
# ---------------------------------------------------------------------------

def test_suspend_stops_dispatch_and_resume_tears_down_then_runs_the_canary_first(
        vp_root: Path) -> None:
    w = World(vp_root, alive=("tts-a",), dead=())
    lane = gated(w)
    running: dict[str, Any] = {"flight": flight(w.clock)}
    watch = watcher(w, lambda: running["flight"])

    async def main() -> None:
        watch.suspend()
        lane.queue(WORK)                             # queued during the sleep: it waits
        w.clock.t += 3600.0                          # Windows sleeps: only the wall clock moves
        assert watch.resume("launcher") is True
        assert watch.resume("launcher") is False     # one resume at a time
        await asyncio.sleep(0.02)
        assert watch.state == inc.RESUMING
        assert ("host", "stop", "tts-a") not in w.trace   # waiting for the command in flight
        running["flight"] = None                     # it ends
        await watch.wait()
        assert watch.state == inc.AWAKE and lane.work == [WORK]
        w.canary.submit(trigger())
        await w.idle()
        await w.proc.close()

    run(main)
    canary_id = w.canary.sent[0].id
    assert w.trace == [("lane", "pause", "suspend"), ("lane", "pause", "suspend"),
                       ("lease", "waiting"), ("lease", "taken"),
                       ("host", "stop", "tts-a"), ("host", "reaped", "tts-a"),
                       ("settle", "stop.sleep"), ("lease", "released"),
                       ("lane", "recovering", "Checking the GPU after sleep"),
                       ("lane", "resume"), ("canary", "waiting"),
                       ("lane", "recovering", inc.CANARY_RUNNING_MESSAGE),
                       ("canary", "run", canary_id), ("lane", "end_recovery"), ("work", WORK)]
    assert w.canary.fresh == [T0 + 3600.0]           # a host started after the resume
    assert watch.resumes == [{"source": "launcher", "at": T0 + 3600.0,
                              "outcome": "canary_pending"}]
    assert w.proc.breakers.commands_since_restart == 1   # B3 counts from the canary


def test_the_backstop_finds_the_clock_jump_when_no_event_comes(vp_root: Path) -> None:
    w = World(vp_root, alive=(), dead=())
    watch = watcher(w)

    async def main() -> None:
        assert watch.check() is False
        w.clock.t += 29.0
        assert watch.check() is False                # under 30 s: a clock adjustment
        w.clock.advance(5.0)
        assert watch.check() is False                # both clocks moved
        w.clock.t += 31.0
        assert watch.check() is True                 # the VM was suspended
        await watch.wait()
        assert w.lane.paused is None and w.lane.recovering == inc.SLEEP_CANARY_MESSAGE
        assert watch.resume("launcher") is False     # the launcher's late event: the same one
        assert watch.check() is False                # and the backstop doesn't see it twice
        w.canary.submit(trigger())
        await w.idle()
        await w.proc.close()

    run(main)
    assert [(r["source"], r["outcome"]) for r in watch.resumes] == [("backstop",
                                                                     "canary_pending")]
    assert w.trace[0] == ("lane", "pause", "suspend")   # paused at once: the event was lost


def test_the_backstop_runs_every_check_interval(vp_root: Path) -> None:
    w = World(vp_root, alive=(), dead=())
    watch = watcher(w, check_s=0.002)

    async def main() -> None:
        watch.start()
        await asyncio.sleep(0.02)
        assert watch.resumes == []
        w.clock.t += 120.0
        await until(lambda: bool(watch.resumes))
        await watch.wait()
        await watch.close()
        await w.proc.close()

    run(main)
    assert watch.resumes[0]["source"] == "backstop"
    assert inc.SLEEP_CHECK_S == 5.0 and inc.SLEEP_JUMP_S == 30.0


def test_a_lane_paused_before_the_sleep_stays_paused_with_the_canary_owed(
        vp_root: Path) -> None:
    w = World(vp_root, alive=("tts-a",), dead=())
    lane = gated(w)
    watch = watcher(w)

    async def main() -> None:
        lane.pause("owner")
        watch.suspend()
        assert lane.paused == "suspend"
        assert watch.resume() is True
        await watch.wait()
        assert lane.paused == "owner" and lane.recovering is None
        assert w.proc.canary_owed and w.proc.phase == inc.PHASE_IDLE
        lane.queue(WORK)
        assert w.proc.resume() is True               # the owner resumes: the canary first
        await until(lambda: ("canary", "waiting") in w.trace)
        assert lane.work == [WORK]
        w.canary.submit(trigger())
        await w.idle()
        await w.proc.close()

    run(main)
    assert ("host", "reaped", "tts-a") in w.trace and ("lease", "released") in w.trace
    tail = w.trace[w.trace.index(("lane", "pause", "owner"), 1):]
    assert [t[:2] for t in tail] == [
        ("lane", "pause"), ("lane", "recovering"), ("lane", "resume"), ("canary", "waiting"),
        ("lane", "recovering"), ("canary", "run"), ("lane", "end_recovery"), ("work", WORK)]
    assert watch.resumes[0]["outcome"] == "paused"


def test_a_breaker_pause_survives_the_sleep(vp_root: Path) -> None:
    w = World(vp_root, alive=(), dead=("tts-a",), attended=False)
    watch = watcher(w)

    async def main() -> None:
        await w.proc.handle(cuda(item=None))
        w.clock.advance(60)
        await w.proc.handle(cuda(item=None))         # B2: twice in an hour, unattended
        assert w.lane.paused == "breaker" and w.proc.phase == inc.PHASE_PAUSED
        watch.suspend()
        watch.resume()
        await watch.wait()
        assert w.lane.paused == "breaker" and w.proc.phase == inc.PHASE_PAUSED
        assert w.proc.canary_owed and ("canary", "waiting") not in w.trace
        await w.proc.close()

    run(main)


def test_a_breaker_that_trips_during_the_resume_keeps_the_lane_paused(vp_root: Path) -> None:
    w = World(vp_root, alive=(), dead=("tts-a",), attended=False)
    running: dict[str, Any] = {"flight": flight(w.clock)}
    watch = watcher(w, lambda: running["flight"])

    async def main() -> inc.Incident:
        await w.proc.handle(cuda(item=None))         # earlier tonight: recovering
        watch.suspend()
        w.clock.t += 600.0
        watch.resume()
        await asyncio.sleep(0.02)
        hit = await w.proc.handle(cuda(item=None))   # the command in flight fails: B2
        running["flight"] = None
        await watch.wait()
        await w.proc.close()
        return hit

    hit = run(main)
    assert hit.tripped == "b2" and w.proc.phase == inc.PHASE_PAUSED
    assert w.lane.paused == "breaker" and w.proc.canary_owed
    assert watch.resumes[0]["outcome"] == "paused"


def test_a_command_still_running_at_its_timeout_is_left_to_the_hang_procedure(
        vp_root: Path) -> None:
    w = World(vp_root, alive=("tts-a",), dead=())
    stuck = flight(w.clock, timeout_s=60.0)
    watch = watcher(w, lambda: stuck)

    async def main() -> None:
        watch.suspend()
        watch.resume()
        await asyncio.sleep(0.02)
        assert watch.state == inc.RESUMING
        w.clock.advance(61.0)                        # past its timeout: the host is hung
        await watch.wait()

    run(main)
    assert watch.resumes[0]["outcome"] == "hung" and watch.state == inc.AWAKE
    assert w.lane.paused == "suspend" and w.proc.canary_owed
    assert not any(t[0] in ("host", "lease") for t in w.trace)   # no signal, no teardown


def test_an_error_from_the_command_in_flight_after_resume_starts_the_incident_procedure(
        vp_root: Path) -> None:
    w = World(vp_root, alive=("nq",), dead=("tts-a",))
    running: dict[str, Any] = {"flight": flight(w.clock)}
    watch = watcher(w, lambda: running["flight"])

    async def main() -> inc.Incident:
        watch.suspend()
        watch.resume()
        await asyncio.sleep(0.02)
        first = await w.proc.handle(cuda(item=None))   # the arbiter's incident hook
        running["flight"] = None
        await watch.wait()
        w.canary.submit(trigger())
        await w.idle()
        await w.proc.close()
        return first

    first = run(main)
    assert first.outcome == "recovered" and len(w.canary.sent) == 1   # one canary for both
    assert ("settle", first.id) in w.trace and ("settle", "stop.sleep") not in w.trace
    assert w.trace.count(("host", "reaped", "nq")) == 1
    assert w.lane.paused is None and watch.resumes[0]["outcome"] == "canary_pending"


def test_asleep_again_before_the_resume_ended(vp_root: Path) -> None:
    w = World(vp_root, alive=("tts-a",), dead=())
    running: dict[str, Any] = {"flight": flight(w.clock)}
    watch = watcher(w, lambda: running["flight"])

    async def main() -> None:
        watch.suspend()
        watch.resume()
        await asyncio.sleep(0.02)
        watch.suspend()                              # Windows sleeps again
        assert watch.state == inc.SUSPENDED and w.lane.paused == "suspend"
        running["flight"] = None
        await watch.wait()                           # the teardown finishes; still paused
        assert w.lane.paused == "suspend" and w.proc.canary_owed
        assert watch.resumes[-1]["outcome"] == "suspended"
        assert watch.resume() is True                # the next resume goes on
        await watch.wait()
        w.canary.submit(trigger())
        await w.idle()
        await w.proc.close()

    run(main)
    assert w.trace.count(("host", "reaped", "tts-a")) == 1 and w.lane.paused is None
    assert [r["outcome"] for r in watch.resumes] == ["suspended", "canary_pending"]


# ---------------------------------------------------------------------------
# At engine start (§10.9.9)
# ---------------------------------------------------------------------------

def _row(kind: str, opened_at: float, state: str = "recovered") -> dict[str, Any]:
    return {"id": new_id("i"), "kind": kind, "state": state, "opened_at": ev.instant(opened_at)}


def test_start_check_picks_the_pause_reason_and_whether_the_canary_is_owed(
        tmp_path: Path) -> None:
    assert set(inc.START_PAUSE_REASONS) <= set(arb.PAUSE_REASONS)
    nothing = inc.start_check(now=T0)
    assert (nothing.pause_reason, nothing.reasons, nothing.canary_owed) == (None, (), False)
    queued = inc.start_check(now=T0, queued_work=True)
    assert (queued.pause_reason, queued.canary_owed) == ("restart", False)
    every = inc.start_check(now=T0, queued_work=True, wedged_at="2026-12-08T23:00:00.000Z",
                            versions_changed=True, lease_problem=True)
    assert every.reasons == ("wedged_previous_run", "lease_problem", "versions_changed",
                             "restart")
    assert every.pause_reason == "wedged_previous_run"
    assert every.canary_why == ("wedged", "versions_changed")
    lease_only = inc.start_check(now=T0, lease_problem=True)
    assert (lease_only.pause_reason, lease_only.canary_owed) == ("lease_problem", False)

    left_open = _row("cuda_error", T0 - 7200, state="open")    # open, but outside the hour
    recent = _row("cuda_error", T0 - 300)
    hung = _row("hung", T0 - 60)                                # not a device incident
    quiet = _row("host_died", T0 - 120)                         # its note: no CUDA context
    unknown = _row("host_died", T0 - 90)                        # no note: counted
    old = _row("server_error", T0 - 3601)
    note_dir = tmp_path / quiet["id"]
    note_dir.mkdir()
    (note_dir / ev.INCIDENT_FILE).write_text(json.dumps({"device_incident": False}),
                                             encoding="utf-8")
    check = inc.start_check(now=T0, rows=[left_open, recent, hung, quiet, unknown, old],
                            notes_dir=tmp_path)
    assert check.pause_reason is None and check.canary_why == ("open_incident",)
    assert check.open_incidents == (left_open["id"],)
    assert check.breaker_history == (T0 - 300, T0 - 90)
    assert inc.device_incident_of(quiet, tmp_path) is False
    assert inc.device_incident_of(unknown, tmp_path) is True
    assert inc.device_incident_of({"kind": "canary_failed"}) is False


def test_the_last_runs_incidents_count_for_the_breakers(vp_root: Path, db: Any) -> None:
    rows = inc.DbIncidentRows(db)
    for at in (T0 - 300, T0 - 120):
        rows.save(inc.incident_row(inc.Incident(
            id=new_id("i"), kind="cuda_error", device_incident=True, detected_at=at,
            outcome="recovered", ended_at=at + 40), fake=True))
    w = World(vp_root, alive=(), dead=("tts-a",), rows=rows)
    found = inc.start_rows(db, T0)
    check = inc.start_check(now=T0, rows=found, notes_dir=w.notes.dir)
    assert check.breaker_history == (T0 - 300, T0 - 120) and not check.canary_owed

    async def main() -> inc.Incident:
        w.proc.at_start(check, found)
        hit = await w.proc.handle(cuda(item=None))
        await w.proc.close()
        return hit

    hit = run(main)
    assert hit.tripped == "b1" and w.lane.paused == "breaker"    # the 3rd within 10 minutes


def test_incidents_the_last_run_left_open_end_with_this_runs_canary(vp_root: Path,
                                                                    db: Any) -> None:
    # The last run: an incident, then the engine stopped while the canary was owed.
    w1 = World(vp_root, alive=(), dead=("tts-a",), rows=inc.DbIncidentRows(db))

    async def last_run() -> inc.Incident:
        first = await w1.proc.handle(cuda(item=None))
        await until(lambda: w1.proc.phase == inc.PHASE_CANARY_PENDING)
        await w1.proc.close()
        return first

    first = run(last_run)
    assert w1.note(first)["outcome"] == "open"

    # This run: nothing queued, so the lane isn't paused, but the canary still goes first.
    w2 = World(vp_root, alive=(), dead=(), rows=inc.DbIncidentRows(db))
    lane = gated(w2)
    w2.clock.advance(1800)
    found = inc.start_rows(db, w2.clock.time())
    check = inc.start_check(now=w2.clock.time(), rows=found, notes_dir=w2.notes.dir)
    assert check.open_incidents == (first.id,) and check.pause_reason is None

    async def this_run() -> None:
        w2.proc.at_start(check, found)
        assert w2.proc.status()["open"] == [first.id]
        lane.queue(WORK)
        assert lane.recovering == inc.CANARY_PENDING_MESSAGE and lane.work == [WORK]
        w2.canary.submit(trigger())
        await w2.idle()
        await w2.proc.close()

    run(this_run)
    assert w2.trace[-3:] == [("canary", "run", w2.canary.sent[0].id), ("lane", "end_recovery"),
                             ("work", WORK)]
    note = w1.note(first)                            # the same note, ended by this run
    assert note["outcome"] == "recovered" and note["canary"]["result"] == "pass"
    assert [s["step"] for s in note["steps"]][-2:] == ["canary", "resumed"]
    [row] = db.read("SELECT state, canary_state, vram_used_mb FROM incidents")
    assert (row["state"], row["canary_state"], row["vram_used_mb"]) == ("recovered", "pass", 9200)
    assert w2.proc.status()["open"] == []


def test_an_open_incident_without_its_note_keeps_its_row(vp_root: Path, db: Any) -> None:
    rows = inc.DbIncidentRows(db)
    lost = inc.Incident(id=new_id("i"), kind="server_error", device_incident=True,
                        detected_at=T0 - 600, host="tts-a")
    rows.save({**inc.incident_row(lost, fake=True), "vram_used_mb": 9100,
               "lease_json": json.dumps({"held": True})})
    w = World(vp_root, alive=(), dead=(), rows=rows)
    found = inc.start_rows(db, T0)
    check = inc.start_check(now=T0, rows=found, queued_work=True)

    async def main() -> None:
        w.proc.at_start(check, found)
        assert w.lane.paused == "restart"
        assert w.proc.resume() is True
        w.canary.submit(trigger())
        await w.idle()
        await w.proc.close()

    run(main)
    [row] = db.read("SELECT state, vram_used_mb, lease_json, kernel_log FROM incidents")
    assert (row["state"], row["vram_used_mb"], json.loads(row["lease_json"]),
            row["kernel_log"]) == ("recovered", 9100, {"held": True}, "fake")
