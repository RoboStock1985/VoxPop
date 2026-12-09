"""The GPU arbiter (SPEC §10.5.1-§10.5.4): requests, priority classes, order and fairness, and
the dispatch loop (lease -> guard -> admission -> send), one GPU-heavy command at a time.

The order rules are pure functions, tested at their exact bounds. The loop runs on stub hosts (a
Tier 1 pool whose clients check, at every send, that VoxPop's lease section is held through that
host's OFD and that the lease file really is locked), a stub guard returning scripted verdicts,
the real admission rules over scripted memory readings, and a real lease client on the test's
temporary lease directory. "Another app" holding the lease is a raw ``flock`` from a separate
OFD. Nothing here touches a GPU, the real lease directory or a real host.
"""
from __future__ import annotations

import asyncio
import fcntl
import itertools
import os
import random
import time
from collections.abc import Awaitable, Callable, Iterator, Mapping
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from voxpop_engine import admission as adm
from voxpop_engine import arbiter as arb
from voxpop_engine import guard as gd
from voxpop_engine import lease, protocol
from voxpop_engine.arbiter import (GpuRefused, GpuRequest, HostSnapshot, LastProduction,
                                   Outcome, Timers, hold_reason)

# Re-checks shortened; minimum residency and the warm bound at their real 600 s; §10.4.1's
# floors and caps at 1/100 (a tts.generate times out after 0.3 s, a load after 9 s).
FAST = Timers(min_residency_s=600.0, warm_bound_s=600.0, card_recheck_s=0.2,
              memory_recheck_s=0.2, scale=0.01)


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


@pytest.fixture
def lease_client(vp_root: Path) -> lease.LeaseClient:
    client = lease.LeaseClient(vp_root / "lease", fake=True)
    client.run_checks()
    return client


# ---------------------------------------------------------------------------
# Requests
# ---------------------------------------------------------------------------

_ids = itertools.count()


def req(host: str = "tts-a", *, cmd: str = "tts.generate", priority: str = "production",
        model: str = "m", **kw: Any) -> GpuRequest:
    command: dict[str, Any] = {"cmd": cmd}
    if cmd in arb.MODEL_COMMANDS:
        command["model_key"] = model
    if cmd == "tts.generate":
        command["text"] = "Hello there."
    if cmd == "unload":
        command["model_keys"] = [model]
    rid = kw.pop("id", None) or f"r{next(_ids)}"
    return GpuRequest(id=rid, host=host, command=command, priority=priority, **kw)


def stamped(r: GpuRequest, at: float, seq: int) -> GpuRequest:
    return replace(r, enqueued_at=at, seq=seq)


# ---------------------------------------------------------------------------
# Stubs: a Tier 1 host pool, its clients, the guard, memory readings
# ---------------------------------------------------------------------------

Behaviour = Callable[["StubClient", str, dict[str, Any]], Awaitable[Outcome]]


def done_event(req_id: str, cmd: str) -> Outcome:
    return Outcome("done", event={"ev": "done", "req_id": req_id, "cmd": cmd})


class StubClient:
    def __init__(self, pool: StubPool, host: str, fd: int) -> None:
        self.pool, self.host, self.fd = pool, host, fd

    async def send(self, req_id: str, command: Mapping[str, Any]) -> Outcome:
        return await self.pool.run(self, req_id, dict(command))

    def cancel(self, req_id: str) -> None:
        self.pool.cancels.append(req_id)
        event = self.pool.cancel_events.get(req_id)
        if event is not None:
            event.set()


class StubPool:
    """At most one host alive (Tier 1); each host has one OFD for the test's life. Every send is
    checked: the lease section must be held through the sending host's OFD, the lease file must
    really be locked, the host must be the live one, and no other command may be in flight."""

    def __init__(self, client: lease.LeaseClient, rng: random.Random | None = None) -> None:
        self.lease = client
        self.rng = rng
        self.alive: str | None = None
        self.loaded: dict[str, set[str]] = {}
        self.loads: dict[str, float] = {}
        self.context: set[str] = set()
        self.fds: dict[str, int] = {}
        self.sent: list[tuple[str, str, str]] = []      # (host, req_id, cmd), in send order
        self.in_flight = 0
        self.max_in_flight = 0
        self.violations: list[str] = []
        self.switches: list[tuple[str, str]] = []
        self.script: dict[str, Behaviour] = {}          # by req_id, then by cmd
        self.cancels: list[str] = []
        self.cancel_events: dict[str, asyncio.Event] = {}
        self.idle: list[adm.IdleModel] = []

    def current(self) -> str | None:
        return self.alive

    def models(self, host: str) -> frozenset[str] | None:
        return frozenset(self.loaded[host]) if host == self.alive else None

    def last_load_at(self, host: str) -> float | None:
        return self.loads.get(host) if host == self.alive else None

    def has_context(self, host: str) -> bool:
        return host == self.alive and host in self.context

    def vram_mb(self) -> int:
        return 4000 if self.alive in self.context else 0

    def idle_models(self, host: str, exclude: Any = ()) -> list[adm.IdleModel]:
        skip = set(exclude)
        return [m for m in self.idle if m.key not in skip and m.key in self.loaded.get(host, ())]

    async def ensure_ready(self, host: str) -> StubClient:
        if self.in_flight:
            self.violations.append(f"ensure_ready({host}) while a command was in flight")
        if self.alive != host:
            if self.alive is not None:          # a Tier 1 switch: the current host goes first
                self.switches.append((self.alive, host))
                self.loaded.pop(self.alive, None)
                self.loads.pop(self.alive, None)
                self.context.discard(self.alive)
            self.alive = host
            self.loaded[host] = set()
        if host not in self.fds:
            self.fds[host] = self.lease.open_ofd()
        return StubClient(self, host, self.fds[host])

    async def run(self, client: StubClient, req_id: str, command: dict[str, Any]) -> Outcome:
        cmd = command["cmd"]
        self.in_flight += 1
        self.max_in_flight = max(self.max_in_flight, self.in_flight)
        self.sent.append((client.host, req_id, cmd))
        try:
            self._check(client, cmd, req_id)
            behaviour = self.script.get(req_id) or self.script.get(cmd)
            if behaviour is not None:
                outcome = await behaviour(client, req_id, command)
            else:
                await asyncio.sleep(self.rng.uniform(0, 0.01) if self.rng else 0.005)
                outcome = done_event(req_id, cmd)
            self._check(client, cmd, req_id)    # still held at the end of the call
            if outcome.kind == "done":
                self._apply(client.host, command)
            return outcome
        finally:
            self.in_flight -= 1

    def _check(self, client: StubClient, cmd: str, req_id: str) -> None:
        section = self.lease.section
        if section is None or section.fd != client.fd:
            self.violations.append(f"{req_id} ({cmd}) without the lease held through "
                                   f"{client.host}'s OFD")
        if client.host != self.alive:
            self.violations.append(f"{req_id} ({cmd}) sent to {client.host}, which isn't alive")
        probe = os.open(self.lease.lock_path, os.O_RDWR | os.O_CLOEXEC)
        try:
            fcntl.flock(probe, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            pass
        else:
            self.violations.append(f"{req_id} ({cmd}): the lease file wasn't locked")
            fcntl.flock(probe, fcntl.LOCK_UN)
        finally:
            os.close(probe)

    def _apply(self, host: str, command: dict[str, Any]) -> None:
        if command["cmd"] == "load":
            self.loaded[host].add(command["model_key"])
            self.loads[host] = time.monotonic()
            self.context.add(host)
        elif command["cmd"] == "unload":
            self.loaded[host].difference_update(command["model_keys"])

    def own(self) -> list[str]:
        """The requests' own commands, in send order (lifecycle steps left out)."""
        return [rid for _, rid, _ in self.sent if not rid.startswith(arb.LIFECYCLE_PREFIX)]

    def close(self) -> None:
        for fd in self.fds.values():
            os.close(fd)


def guard_result(verdict: str, trigger: str) -> gd.GuardResult:
    apps = () if verdict == gd.CLEAR else (gd.FoundApp.unknown(),)
    reason = gd.NO_BASELINE if verdict == gd.NOT_MEASURABLE else None
    return gd.GuardResult(
        verdict=verdict, checked_at=lease.instant(), trigger=trigger,
        foreign_mb=9800 if verdict == gd.SHARED else None, activity=False, baseline_at=None,
        apps=apps, reason=reason, reasons=(reason,) if reason else (), sharing="not_running",
        voxpop_mb=0, mean_used_mb=None, mean_util_pct=None, samples=(), compute_apps=(),
        unmatched_compute=(), wsl_used_mb=None, wsl_matches=frozenset())


class StubGuard:
    """Scripted verdicts (clear once they run out); records each run and whether the lease was
    held through it (§10.8.1: the guard runs while VoxPop holds the lease)."""

    def __init__(self, client: lease.LeaseClient, verdicts: Any = ()) -> None:
        self.lease = client
        self.verdicts = list(verdicts)
        self.calls: list[dict[str, Any]] = []

    def run(self, trigger: str = gd.TRIGGER_CONTEXT, *, previous_holder: str | None = None,
            voxpop_mb: int = 0) -> gd.GuardResult:
        self.calls.append({"trigger": trigger, "previous_holder": previous_holder,
                           "voxpop_mb": voxpop_mb, "held": self.lease.section is not None,
                           "at": time.monotonic()})
        return guard_result(self.verdicts.pop(0) if self.verdicts else gd.CLEAR, trigger)

    def triggers(self) -> list[str]:
        return [c["trigger"] for c in self.calls]


class Device:
    """The card as admission reads it (MiB)."""

    def __init__(self, free_mb: int = 28000, total_mb: int = 32607) -> None:
        self.free, self.total = free_mb, total_mb

    def read(self) -> dict[str, int]:
        return {"total_mb": self.total, "used_mb": self.total - self.free, "free_mb": self.free}

    def versions(self) -> Any:
        raise AssertionError("admission never reads versions")


class Ram:
    def mem_available_mb(self) -> int:
        return 64000


class Harness:
    def __init__(self, client: lease.LeaseClient, *, verdicts: Any = (),
                 timers: Timers = FAST, rng: random.Random | None = None,
                 budget: Callable[[Harness, arb.Step], arb.Budget] | None = None,
                 **kw: Any) -> None:
        self.lease = client
        self._budget = budget
        self.pool = StubPool(client, rng)
        self.guard = StubGuard(client, verdicts)
        self.device = Device()
        self.admission = adm.Admission(self.device, system=Ram())
        self.lanes: list[dict[str, Any]] = []
        self.sections: list[dict[str, Any]] = []
        self.notices: list[dict[str, Any]] = []
        self.lease_events: list[dict[str, Any]] = []
        self.hung: list[arb.InFlight] = []
        self.arbiter = arb.GpuArbiter(
            lease=client, hosts=self.pool, guard=self.guard,
            admit=arb.RuleAdmission(self.admission, self.budget), timers=timers,
            on_lane=self.lanes.append, on_section=self.sections.append,
            on_notice=self.notices.append, on_lease_event=self.lease_events.append,
            on_hung=self.hung.append, **kw)

    def budget(self, step: arb.Step) -> arb.Budget:
        if self._budget is not None:
            return self._budget(self, step)
        return arb.Budget(need_mb=4000, ram_peak_mb=8000, gen_increment_mb=1024)

    def states(self) -> list[str]:
        return [lane["state"] for lane in self.lanes]


def run(main: Callable[[], Awaitable[Any]], timeout: float = 30.0) -> Any:
    async def bounded() -> Any:
        return await asyncio.wait_for(main(), timeout)
    return asyncio.run(bounded())


async def until(cond: Callable[[], bool], timeout: float = 10.0) -> None:
    deadline = time.monotonic() + timeout
    while not cond():
        if time.monotonic() > deadline:
            raise AssertionError("condition not reached in time")
        await asyncio.sleep(0.005)


def hold_lease(client: lease.LeaseClient) -> int:
    """Another app holds the lease: an OFD of its own, locked, with no notes."""
    fd = os.open(client.lock_path, os.O_RDWR | os.O_CLOEXEC)
    fcntl.flock(fd, fcntl.LOCK_EX)
    return fd


def let_go(fd: int) -> None:
    fcntl.flock(fd, fcntl.LOCK_UN)
    os.close(fd)


def our_waiter_note(client: lease.LeaseClient) -> bool:
    return any(n.app == lease.APP for n in lease.read_waiter_notes(client.directory))


# ---------------------------------------------------------------------------
# §10.5.1-§10.5.2: requests and priority classes
# ---------------------------------------------------------------------------

def test_priority_classes_and_ranks() -> None:
    assert dict(arb.PRIORITIES) == {"recovery": 0, "interactive": 1, "production": 2,
                                    "background": 3}
    assert req(priority="interactive").rank == 1
    assert req(cmd="load").model_key == "m" and req(cmd="unload").model_key is None


@pytest.mark.parametrize("change, code", [
    ({"priority": "urgent"}, "bad_request"),
    ({"switch": "later"}, "bad_request"),
    ({"id": "Bad Id"}, "bad_request"),
    ({"id": "arb:load:1"}, "bad_request"),
    ({"host": ""}, "bad_request"),
    ({"expected_s": -1}, "bad_request"),
    ({"long_call": "yes"}, "bad_request"),
    ({"chapter_id": 7}, "bad_request"),
])
def test_bad_requests_are_refused(change: dict[str, Any], code: str) -> None:
    with pytest.raises(GpuRefused) as caught:
        arb.check_request(replace(req(), **change))
    assert caught.value.code == code


def test_commands_the_arbiter_dispatches() -> None:
    for cmd in ("load", "unload", "voice.prepare", "tts.generate", "asr.transcribe"):
        arb.check_request(req(cmd=cmd))
    for cmd in ("cancel", "ping", "shutdown"):
        with pytest.raises(GpuRefused):
            arb.check_request(req(cmd=cmd))
    with pytest.raises(GpuRefused):         # the arbiter sets req_id
        arb.check_request(replace(req(), command={"cmd": "load", "model_key": "m",
                                                  "req_id": "x"}))
    with pytest.raises(GpuRefused):         # a model command needs its model
        arb.check_request(replace(req(), command={"cmd": "tts.generate", "text": "Hi."}))


def test_gpu_call_too_long_is_refused_before_dispatch() -> None:
    arb.check_request(req(cmd="voice.prepare", expected_s=180))
    with pytest.raises(GpuRefused) as caught:
        arb.check_request(req(cmd="voice.prepare", expected_s=180.5))
    assert caught.value.code == "gpu_call_too_long"
    # tts.generate's default: 2.0 s per audio second, characters ÷ 15 (600 s at 4,500 chars)
    long_text = {"cmd": "tts.generate", "model_key": "m", "text": "x" * 4500}
    arb.check_request(replace(req(), command=long_text))
    with pytest.raises(GpuRefused):
        arb.check_request(replace(req(), command={**long_text, "text": "x" * 4502}))
    # the scale applies to the cap and the defaults alike
    arb.check_request(req(cmd="load"), scale=0.01)
    with pytest.raises(GpuRefused):
        arb.check_request(req(cmd="load", expected_s=10), scale=0.01)


# ---------------------------------------------------------------------------
# §10.4.1: the timeout a send gets
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("cmd, expected, timeout", [
    ("load", 10, 120), ("load", 100, 300), ("load", 400, 900), ("load", None, 900),
    ("voice.prepare", 5, 30), ("voice.prepare", 50, 150), ("voice.prepare", 70, 180),
    ("tts.generate", 1, 30), ("tts.generate", 150, 450), ("tts.generate", 300, 600),
    ("asr.transcribe", 20, 60), ("asr.transcribe", None, 600),
    ("unload", 1, 30), ("unload", 60, 120),
])
def test_timeout_is_three_times_expected_clamped(cmd: str, expected: float | None,
                                                 timeout: float) -> None:
    assert arb.timeout_s(cmd, expected) == timeout


def test_default_expected_and_scaled_timers() -> None:
    assert arb.default_expected_s({"cmd": "load"}) == 600
    assert arb.default_expected_s({"cmd": "unload"}) == 60
    assert arb.default_expected_s({"cmd": "tts.generate", "text": "x" * 150}) == 20.0
    assert arb.default_expected_s({"cmd": "asr.transcribe", "audio": "/a.flac"}) is None
    assert arb.timeout_s("load", None, scale=0.01) == pytest.approx(9.0)
    assert arb.timeout_s("tts.generate", 0.01, scale=0.01) == pytest.approx(0.3)
    half = Timers.scaled(0.5)
    assert (half.min_residency_s, half.warm_bound_s, half.card_recheck_s,
            half.memory_recheck_s, half.scale) == (300.0, 300.0, 15.0, 5.0, 0.5)
    assert Timers() == Timers.scaled(1.0)
    for bad in (0, 1.5, -1):
        with pytest.raises(ValueError):
            Timers.scaled(bad)


# ---------------------------------------------------------------------------
# §10.5.3: order and fairness, at their bounds
# ---------------------------------------------------------------------------

WARM_A = HostSnapshot(current="a", models={"a": frozenset({"m", "warm"})}, last_load_at={"a": 0.0})


def test_order_is_rank_then_age() -> None:
    rows = [("bg", "background", 1.0), ("p2", "production", 3.0), ("p1", "production", 2.0),
            ("i1", "interactive", 5.0), ("rc", "recovery", 9.0)]
    waiting = [stamped(req("a", priority=p, id=i), at, n) for n, (i, p, at) in enumerate(rows)]
    assert [r.id for r in arb.ordered(waiting, WARM_A, 100.0)] == ["rc", "i1", "p1", "p2", "bg"]
    assert arb.pick(waiting, WARM_A, 100.0).id == "rc"
    # the same enqueued_at: submission order decides
    twins = [stamped(req("a", id="t2"), 5.0, 2), stamped(req("a", id="t1"), 5.0, 1)]
    assert [r.id for r in arb.ordered(twins, WARM_A, 10.0)] == ["t1", "t2"]
    assert arb.pick([], WARM_A, 10.0) is None


def test_warm_before_cold_until_the_cold_one_has_waited_ten_minutes() -> None:
    needs_load = stamped(req("a", model="cold", id="needs-load"), 1000.0, 0)
    needs_switch = stamped(req("b", model="x", id="needs-switch", switch="now"), 1000.5, 1)
    warm = stamped(req("a", model="warm", id="warm"), 1001.0, 2)
    assert WARM_A.is_warm(warm)
    assert not WARM_A.is_warm(needs_load) and not WARM_A.is_warm(needs_switch)
    waiting = [needs_load, needs_switch, warm]
    assert [r.id for r in arb.ordered(waiting, WARM_A, 1599.9)] == [
        "warm", "needs-load", "needs-switch"]
    # at exactly 600 s of waiting the cold one goes by its age again
    assert [r.id for r in arb.ordered(waiting, WARM_A, 1600.0)] == [
        "needs-load", "warm", "needs-switch"]
    assert [r.id for r in arb.ordered(waiting, WARM_A, 1600.5)] == [
        "needs-load", "needs-switch", "warm"]
    # the preference is within a rank only: a cold interactive passes a warm production
    cold_interactive = stamped(req("a", model="cold", priority="interactive", id="ci"), 1500, 3)
    assert arb.pick([warm, cold_interactive], WARM_A, 1501.0).id == "ci"
    # no host alive: every request is cold, and age decides
    nothing = HostSnapshot()
    assert not nothing.is_warm(warm)
    assert [r.id for r in arb.ordered([warm, needs_load], nothing, 1001.0)] == [
        "needs-load", "warm"]


def test_a_switch_waits_for_the_minimum_residency() -> None:
    snap = HostSnapshot(current="a", models={"a": frozenset({"m"})}, last_load_at={"a": 1000.0})
    queued = stamped(req("b", priority="interactive", switch="queue", id="q"), 1001, 0)
    after = stamped(req("b", priority="interactive", switch="after_chapter", id="ac"), 1001, 1)
    unset = stamped(req("b", priority="interactive", id="unset"), 1001, 2)
    now_ = stamped(req("b", priority="interactive", switch="now", id="now"), 1002, 3)
    recovery = stamped(req("b", priority="recovery", id="rec"), 1003, 4)
    prod = stamped(req("a", id="prod"), 1004, 5)
    for r in (queued, after, unset):
        assert hold_reason(r, [r], snap, 1599.9) == arb.HOLD_RESIDENCY
    assert hold_reason(queued, [queued], snap, 1600.0) is None
    assert hold_reason(now_, [now_], snap, 1001.0) is None
    assert hold_reason(recovery, [recovery], snap, 1001.0) is None
    # while it is held, the current host's work goes ahead of it
    assert arb.pick([queued, prod], snap, 1100.0).id == "prod"
    assert arb.pick([queued, now_, prod], snap, 1100.0).id == "now"
    assert arb.pick([queued], snap, 1100.0) is None
    assert arb.residency_ends([queued, prod], snap) == 1600.0
    assert arb.residency_ends([prod], snap) is None
    # residency only holds a switch: not the current host's own cold work, nor a first start
    other_model = stamped(req("a", model="n", id="n"), 1005, 6)
    assert hold_reason(other_model, [other_model], snap, 1100.0) is None
    assert hold_reason(queued, [queued], HostSnapshot(), 1100.0) is None
    # a host alive with nothing loaded yet isn't inside a residency
    fresh = HostSnapshot(current="a", models={"a": frozenset()})
    assert hold_reason(queued, [queued], fresh, 1100.0) is None


def test_after_chapter_waits_for_the_chapter_to_finish() -> None:
    last = LastProduction("a", "ch1")
    switch = stamped(req("b", priority="interactive", switch="after_chapter", id="sw"), 10, 0)
    same = stamped(req("a", chapter_id="ch1", id="p1"), 5, 1)
    other = stamped(req("a", chapter_id="ch2", id="p2"), 6, 2)
    elsewhere = stamped(req("c", chapter_id="ch1", switch="now", id="p3"), 7, 3)
    now = 10_000.0                          # long past the residency
    waiting = [switch, same, other, elsewhere]
    assert hold_reason(switch, waiting, WARM_A, now, last_production=last) == \
        arb.HOLD_AFTER_CHAPTER
    assert arb.pick(waiting, WARM_A, now, last_production=last).id == "p1"
    # the chapter's last request on the current host has gone: the switch goes first
    assert arb.pick([switch, other, elsewhere], WARM_A, now, last_production=last).id == "sw"
    # nothing to wait for: no chapter recorded, or the last production was on another host
    for nothing in (None, LastProduction("a", None), LastProduction("c", "ch1")):
        assert hold_reason(switch, waiting, WARM_A, now, last_production=nothing) is None
    # `queue` and `now` don't wait for the chapter
    for choice in ("queue", "now"):
        r = replace(switch, switch=choice)
        assert hold_reason(r, waiting, WARM_A, now, last_production=last) is None
    # it needs no switch once its host is the current one
    on_b = HostSnapshot(current="b", models={"b": frozenset()}, last_load_at={"b": 0.0})
    assert hold_reason(switch, waiting, on_b, now, last_production=LastProduction("b", "ch1")) \
        is None


def test_a_long_call_waits_while_interactive_work_waits() -> None:
    long_call = stamped(req("a", priority="background", long_call=True, expected_s=200,
                            id="long"), 1, 0)
    interactive = stamped(req("a", priority="interactive", id="i"), 2, 1)
    background = stamped(req("a", priority="background", id="bg"), 3, 2)
    assert hold_reason(long_call, [long_call, interactive], WARM_A, 10.0) == arb.HOLD_LONG_CALL
    assert hold_reason(long_call, [long_call, background], WARM_A, 10.0) is None
    assert arb.pick([long_call, background], WARM_A, 10.0).id == "long"
    # two interactive long calls don't hold each other back
    a = stamped(replace(long_call, priority="interactive", id="la"), 1, 3)
    b = stamped(replace(long_call, priority="interactive", id="lb"), 2, 4)
    assert arb.pick([a, b], WARM_A, 10.0).id == "la"


# ---------------------------------------------------------------------------
# §10.5.4: the dispatch loop on stub hosts
# ---------------------------------------------------------------------------

def test_at_most_one_command_in_flight(lease_client: lease.LeaseClient) -> None:
    """Acceptance: 60 requests over three hosts, every class, arriving while others run."""
    rng = random.Random(20261209)
    h = Harness(lease_client, rng=rng)
    hosts = ("tts-a", "tts-b", "nq")

    async def main() -> list[arb.GpuResult]:
        h.arbiter.start()
        futures = []
        for n in range(60):
            host = rng.choice(hosts)
            futures.append(h.arbiter.submit(req(
                host, model=f"{host}-{rng.choice('xy')}", priority=rng.choice(list(arb.PRIORITIES)),
                switch="now", chapter_id=rng.choice(("c1", "c2", None)), id=f"r{n}")))
            if rng.random() < 0.3:
                await asyncio.sleep(rng.uniform(0, 0.02))
        results = await asyncio.gather(*futures)
        await h.arbiter.close()
        return results

    results = run(main)
    h.pool.close()
    assert all(r.ok for r in results), [r.outcome for r in results if not r.ok]
    assert h.pool.max_in_flight == 1
    assert h.pool.violations == []
    assert sorted(h.pool.own()) == sorted(f"r{n}" for n in range(60))
    assert h.pool.switches                  # hosts did switch under Tier 1
    # every send was its own section, each acquired once and released once
    acquired = [e for e in h.lease_events if e["state"] == "acquired"]
    released = [e for e in h.lease_events if e["state"] == "released"]
    assert len(acquired) == len(released) == len(h.pool.sent) == h.arbiter.sections
    assert all(protocol.event_problems(e) == [] for e in h.lease_events)
    assert lease_client.section is None and not our_waiter_note(lease_client)
    assert h.arbiter.in_flight is None


def test_dispatch_follows_priority_and_nothing_preempts(lease_client: lease.LeaseClient) -> None:
    h = Harness(lease_client)
    gate = asyncio.Event()

    async def blocker(client: StubClient, req_id: str, command: dict[str, Any]) -> Outcome:
        await gate.wait()
        return done_event(req_id, command["cmd"])

    h.pool.script["block"] = blocker

    async def main() -> list[arb.GpuResult]:
        h.arbiter.start()
        first = h.arbiter.submit(req("a", id="block"))
        await until(lambda: h.arbiter.in_flight is not None
                    and h.arbiter.in_flight.req_id == "block")
        futures = [h.arbiter.submit(r) for r in (
            req("a", priority="background", id="bg"),
            req("a", model="n", id="p-cold"),          # needs a load
            req("a", id="p-warm"),
            req("a", priority="interactive", id="i"),
            req("a", priority="recovery", id="rc"))]
        await asyncio.sleep(0.05)
        assert h.arbiter.in_flight.req_id == "block"   # still running: nothing pre-empts
        gate.set()
        results = await asyncio.gather(first, *futures)
        await h.arbiter.close()
        return results

    results = run(main)
    h.pool.close()
    assert all(r.ok for r in results)
    assert h.pool.own() == ["block", "rc", "i", "p-warm", "p-cold", "bg"]
    assert h.pool.cancels == []
    loads = [rid for _, rid, cmd in h.pool.sent if cmd == "load"]
    assert len(loads) == 2                  # m for the first request, n for p-cold
    assert h.pool.sent.index(("a", loads[1], "load")) == h.pool.sent.index(("a", "p-cold",
                                                                            "tts.generate")) - 1
    assert h.pool.max_in_flight == 1 and h.pool.violations == []


def test_a_cold_request_loads_its_model_first_in_its_own_section(
        lease_client: lease.LeaseClient) -> None:
    h = Harness(lease_client)

    async def main() -> arb.GpuResult:
        h.arbiter.start()
        result = await h.arbiter.run(req("a", id="g"))
        await h.arbiter.close()
        return result

    result = run(main)
    h.pool.close()
    assert result.ok and result.cmd == "tts.generate"
    assert h.pool.sent == [("a", "arb:load:1", "load"), ("a", "g", "tts.generate")]
    assert [s["cmd"] for s in h.sections] == ["load", "tts.generate"]
    assert [s["request_id"] for s in h.sections] == ["g", "g"]
    assert [s["admission"]["need_mb"] for s in h.sections] == [4000, 1024]
    # the guard ran once, before the context was created, while the lease was held
    assert h.guard.triggers() == [gd.TRIGGER_CONTEXT] and h.guard.calls[0]["held"]
    states = [e["state"] for e in h.lease_events]
    assert states == ["acquired", "released", "acquired", "released"]
    assert result.held_s > 0 and result.lease_wait_s >= 0


def test_a_lower_rank_arrival_withdraws_the_lease_wait(lease_client: lease.LeaseClient) -> None:
    h = Harness(lease_client)
    other_app = hold_lease(lease_client)
    kept: list[bool] = []

    async def main() -> list[arb.GpuResult]:
        nonlocal other_app
        h.arbiter.start()
        production = h.arbiter.submit(req("a", id="p"))
        await until(lambda: h.arbiter.lane.state == arb.WAITING_LEASE)
        interactive = h.arbiter.submit(req("a", priority="interactive", id="i"))
        await until(lambda: any(e["state"] == "waiting" and e["req_id"] == "arb:load:2"
                                for e in h.lease_events))
        kept.append(our_waiter_note(lease_client))   # kept across the withdrawal
        assert not production.done()
        let_go(other_app)
        other_app = -1
        results = await asyncio.gather(interactive, production)
        await h.arbiter.close()
        return results

    try:
        results = run(main)
    finally:
        if other_app >= 0:
            let_go(other_app)
        h.pool.close()
    assert all(r.ok for r in results) and kept == [True]
    waiting = [e["req_id"] for e in h.lease_events if e["state"] == "waiting"]
    assert waiting[0] == "arb:load:1" and "arb:load:2" in waiting
    assert h.pool.sent == [("a", "arb:load:2", "load"), ("a", "i", "tts.generate"),
                           ("a", "p", "tts.generate")]
    assert h.guard.triggers() == [gd.TRIGGER_CONTEXT]
    assert not our_waiter_note(lease_client) and lease_client.section is None
    assert results[1].lease_wait_s > 0      # the withdrawn wait counts for the request


def test_the_guard_runs_for_context_and_handover_only(lease_client: lease.LeaseClient) -> None:
    h = Harness(lease_client)

    async def main() -> None:
        h.arbiter.start()
        assert (await h.arbiter.run(req("a", id="one"))).ok
        assert h.guard.triggers() == [gd.TRIGGER_CONTEXT]
        assert (await h.arbiter.run(req("a", id="two"))).ok
        assert h.guard.triggers() == [gd.TRIGGER_CONTEXT]      # warm, no handover: no guard
        # another app takes a turn while VoxPop waits: a handover
        other_app = hold_lease(lease_client)
        three = h.arbiter.submit(req("a", id="three"))
        await until(lambda: h.arbiter.lane.state == arb.WAITING_LEASE)
        let_go(other_app)
        assert (await three).ok
        assert h.guard.triggers() == [gd.TRIGGER_CONTEXT, gd.TRIGGER_HANDOVER]
        # another app's note write between VoxPop's sections changes the directory's mtime
        await asyncio.sleep(0.05)
        stray = lease_client.directory / "nvidia0.wait.other.json"
        stray.write_text("{}")
        stray.unlink()
        assert (await h.arbiter.run(req("a", id="four"))).ok
        assert h.guard.triggers() == [gd.TRIGGER_CONTEXT, gd.TRIGGER_HANDOVER,
                                      gd.TRIGGER_HANDOVER]
        assert (await h.arbiter.run(req("a", id="five"))).ok
        assert len(h.guard.calls) == 3
        await h.arbiter.close()

    try:
        run(main)
    finally:
        h.pool.close()
    assert all(c["held"] for c in h.guard.calls)
    assert [c["previous_holder"] for c in h.guard.calls] == [None, None, None]
    assert h.guard.calls[1]["voxpop_mb"] == 4000       # the live host's VRAM
    handovers = [s["handover"] for s in h.sections]
    assert handovers[0] is True             # nothing of VoxPop's own to compare with yet
    assert handovers[1:] == [False, False, True, True, False]


def test_a_guard_that_isnt_clear_releases_and_waits_for_the_card(
        lease_client: lease.LeaseClient) -> None:
    h = Harness(lease_client, verdicts=[gd.SHARED, gd.NOT_MEASURABLE])
    seen: list[tuple[str, bool, int]] = []

    async def main() -> arb.GpuResult:
        h.arbiter.start()
        future = h.arbiter.submit(req("a", id="one"))
        await until(lambda: h.arbiter.lane.state == arb.WAITING_CARD)
        seen.append((h.arbiter.lane.message or "", lease_client.section is None,
                     len(h.pool.sent)))
        await until(lambda: len(h.guard.calls) == 2)
        await until(lambda: h.arbiter.lane.state == arb.WAITING_CARD
                    and gd.NO_BASELINE in (h.arbiter.lane.message or ""))
        seen.append((h.arbiter.lane.message or "", lease_client.section is None,
                     len(h.pool.sent)))
        result = await future
        await h.arbiter.close()
        return result

    result = run(main)
    h.pool.close()
    assert result.ok
    assert seen[0][0].startswith("Waiting for the GPU:") and seen[0][1:] == (True, 0)
    assert seen[1][1:] == (True, 0)
    assert h.guard.triggers() == [gd.TRIGGER_CONTEXT] * 3
    gaps = [b["at"] - a["at"] for a, b in itertools.pairwise(h.guard.calls)]
    assert all(gap >= FAST.card_recheck_s - 0.01 for gap in gaps)
    status = h.lanes[h.states().index(arb.WAITING_CARD)]
    assert status["retry_at"] is not None
    assert [s["outcome"] for s in h.sections][:2] == [arb.WAITING_CARD, arb.WAITING_CARD]
    # each attempt was a new step with a new req_id; only the third was sent
    assert [(host, cmd) for host, _, cmd in h.pool.sent] == [("a", "load"),
                                                            ("a", "tts.generate")]
    assert h.pool.sent[0][1] == "arb:load:3" and h.pool.own() == ["one"]


def test_a_covered_verdict_proceeds(lease_client: lease.LeaseClient) -> None:
    h = Harness(lease_client, verdicts=[gd.SHARED], covers=lambda r: r.verdict == gd.SHARED)

    async def main() -> arb.GpuResult:
        h.arbiter.start()
        result = await h.arbiter.run(req("a", id="one"))
        await h.arbiter.close()
        return result

    assert run(main).ok
    h.pool.close()
    assert arb.WAITING_CARD not in h.states() and len(h.guard.calls) == 1


def test_an_admission_refusal_releases_and_waits_for_memory(
        lease_client: lease.LeaseClient) -> None:
    h = Harness(lease_client)
    h.device.free = 2000                    # 4,000 MiB + 3,072 MiB headroom don't fit
    seen: list[tuple[bool, int]] = []

    async def main() -> arb.GpuResult:
        h.arbiter.start()
        future = h.arbiter.submit(req("a", id="one"))
        await until(lambda: h.arbiter.lane.state == arb.WAITING_MEMORY)
        seen.append((lease_client.section is None, len(h.pool.sent)))
        await until(lambda: sum(s["outcome"] == arb.WAITING_MEMORY for s in h.sections) >= 2)
        h.device.free = 28000
        result = await future
        await h.arbiter.close()
        return result

    result = run(main)
    h.pool.close()
    assert result.ok and seen == [(True, 0)]
    refused = [s for s in h.sections if s["outcome"] == arb.WAITING_MEMORY]
    assert refused[0]["admission"]["refused"].startswith("Waiting for GPU memory")
    assert [n["code"] for n in h.notices] == [adm.NOTICE_MEMORY_SHORT]     # once per episode
    # the shortfall isn't VoxPop's own: the guard ran once in the episode
    assert h.guard.triggers().count(gd.TRIGGER_SHORTFALL) == 1
    assert h.arbiter.memory_wait.active is False
    status = h.lanes[h.states().index(arb.WAITING_MEMORY)]
    assert status["retry_at"] is not None and "GPU memory" in status["message"]


def test_a_refusal_unloads_the_idle_models_that_cover_it(lease_client: lease.LeaseClient) -> None:
    def budget(harness: Harness, step: arb.Step) -> arb.Budget:
        idle = tuple(harness.pool.idle_models(step.host,
                                              exclude=[step.request.model_key or ""]))
        return arb.Budget(need_mb=4000, ram_peak_mb=8000, idle=idle, own_mb=6000)

    h = Harness(lease_client, budget=budget)
    h.pool.idle = [adm.IdleModel("old", 6000, 1.0)]

    async def main() -> None:
        h.arbiter.start()
        assert (await h.arbiter.run(req("a", model="old", id="first"))).ok
        h.device.free = 5000                # short by 2,072 MiB; "old" holds 6,000
        future = h.arbiter.submit(req("a", model="new", id="second"))
        await until(lambda: any(cmd == "unload" for _, _, cmd in h.pool.sent))
        h.device.free = 11000               # the unload freed it
        assert (await future).ok
        await h.arbiter.close()

    run(main)
    h.pool.close()
    unload = next(i for i, (_, _, cmd) in enumerate(h.pool.sent) if cmd == "unload")
    assert h.pool.sent[unload][1].startswith("arb:unload:")
    assert h.pool.loaded["a"] == {"new"}
    assert gd.TRIGGER_SHORTFALL not in h.guard.triggers()     # VoxPop's own models explain it
    assert h.pool.max_in_flight == 1 and h.pool.violations == []


def test_cancel_while_queued_waiting_or_in_flight(lease_client: lease.LeaseClient) -> None:
    h = Harness(lease_client)

    async def cancellable(client: StubClient, req_id: str, command: dict[str, Any]) -> Outcome:
        event = h.pool.cancel_events.setdefault(req_id, asyncio.Event())
        await event.wait()
        return Outcome("cancelled", event={"ev": "cancelled", "req_id": req_id,
                                           "cmd": command["cmd"], "at": "section"})

    h.pool.script["long"] = cancellable
    other_app = -1

    async def main() -> dict[str, arb.GpuResult]:
        nonlocal other_app
        h.arbiter.start()
        assert (await h.arbiter.run(req("a", id="warm"))).ok
        long = h.arbiter.submit(req("a", id="long"))
        await until(lambda: h.arbiter.in_flight is not None
                    and h.arbiter.in_flight.req_id == "long")
        queued = h.arbiter.submit(req("a", id="queued"))
        assert h.arbiter.cancel("queued")
        out = {"queued": await queued}
        assert h.arbiter.cancel("long")
        out["long"] = await long
        assert lease_client.section is None
        other_app = hold_lease(lease_client)
        waits = h.arbiter.submit(req("a", id="waits"))
        await until(lambda: h.arbiter.lane.state == arb.WAITING_LEASE)
        assert our_waiter_note(lease_client)
        assert h.arbiter.cancel("waits")
        out["waits"] = await waits
        out["note_left"] = our_waiter_note(lease_client)   # type: ignore[assignment]
        assert not h.arbiter.cancel("waits") and not h.arbiter.cancel("nobody")
        await h.arbiter.close()
        return out

    try:
        out = run(main)
    finally:
        if other_app >= 0:
            let_go(other_app)
        h.pool.close()
    assert out["queued"].outcome.kind == "cancelled" and out["queued"].cancelled_at == "queued"
    assert out["long"].outcome.kind == "cancelled" and out["long"].cancelled_at == "section"
    assert out["waits"].outcome.kind == "cancelled"
    assert out["waits"].cancelled_at == "lease_wait"
    assert out["note_left"] is False
    assert h.pool.cancels == ["long"]
    assert h.pool.own() == ["warm", "long"]


def test_a_timeout_marks_the_lane_hung_and_keeps_the_lease(
        lease_client: lease.LeaseClient) -> None:
    h = Harness(lease_client)
    during: list[tuple[bool, list[str]]] = []

    async def slow(client: StubClient, req_id: str, command: dict[str, Any]) -> Outcome:
        await asyncio.sleep(0.8)            # its timeout is the scaled floor, 0.3 s
        return done_event(req_id, command["cmd"])

    h.pool.script["slow"] = slow

    async def main() -> list[arb.GpuResult]:
        h.arbiter.start()
        assert (await h.arbiter.run(req("a", id="warm"))).ok
        slow_f = h.arbiter.submit(req("a", id="slow", expected_s=0.01))
        await until(lambda: h.arbiter.in_flight is not None
                    and h.arbiter.in_flight.req_id == "slow")
        next_f = h.arbiter.submit(req("a", priority="recovery", id="next"))
        await until(lambda: h.arbiter.lane.state == arb.HUNG)
        during.append((lease_client.section is not None, h.pool.own()))
        results = await asyncio.gather(slow_f, next_f)
        await h.arbiter.close()
        return results

    slow_r, next_r = run(main)
    h.pool.close()
    assert during == [(True, ["warm", "slow"])]   # the lease held; nothing else dispatched
    assert [f.req_id for f in h.hung] == ["slow"] and h.hung[0].timeout_s == pytest.approx(0.3)
    assert slow_r.ok and slow_r.overrun_s is not None and slow_r.overrun_s > 0.3
    assert next_r.ok and h.pool.own() == ["warm", "slow", "next"]
    assert h.states().index(arb.HUNG) < len(h.states()) - 1


def test_a_fatal_error_or_an_exit_goes_to_the_incident_hook_with_the_lease_held(
        lease_client: lease.LeaseClient) -> None:
    seen: list[tuple[str, str | None, str, bool, str]] = []

    async def on_incident(flight: arb.InFlight, outcome: Outcome) -> None:
        seen.append((flight.req_id, outcome.code, outcome.kind,
                     lease_client.section is not None, h.arbiter.lane.state))

    h = Harness(lease_client, on_incident=on_incident)

    async def cuda(client: StubClient, req_id: str, command: dict[str, Any]) -> Outcome:
        return Outcome.from_event({"ev": "error", "req_id": req_id, "cmd": command["cmd"],
                                   "code": "cuda", "fatal": True,
                                   "message": "CUDA error: an illegal memory access"})

    async def broken(client: StubClient, req_id: str, command: dict[str, Any]) -> Outcome:
        raise BrokenPipeError("the host's stdin closed")

    h.pool.script["boom"] = cuda
    h.pool.script["gone"] = broken

    async def main() -> list[arb.GpuResult]:
        h.arbiter.start()
        assert (await h.arbiter.run(req("a", id="warm"))).ok
        results = [await h.arbiter.run(req("a", id="boom")),
                   await h.arbiter.run(req("a", id="gone")),
                   await h.arbiter.run(req("a", id="after"))]
        await h.arbiter.close()
        return results

    boom, gone, after = run(main)
    h.pool.close()
    assert seen == [("boom", "cuda", "error", True, arb.RECOVERING),
                    ("gone", None, "exit", True, arb.RECOVERING)]
    assert boom.outcome.fatal and boom.outcome.incident and not boom.ok
    assert gone.outcome.kind == "exit" and "connection failed" in (gone.outcome.message or "")
    assert after.ok and lease_client.section is None


def test_a_non_fatal_error_ends_the_request_only(lease_client: lease.LeaseClient) -> None:
    h = Harness(lease_client)

    async def bad_output(client: StubClient, req_id: str, command: dict[str, Any]) -> Outcome:
        return Outcome.from_event({"ev": "error", "req_id": req_id, "cmd": command["cmd"],
                                   "code": "bad_output", "fatal": False, "message": "silence"})

    async def failed_load(client: StubClient, req_id: str, command: dict[str, Any]) -> Outcome:
        return Outcome("error", code="load", message="weights missing")

    h.pool.script["bad"] = bad_output

    async def main() -> list[arb.GpuResult]:
        h.arbiter.start()
        results = [await h.arbiter.run(req("a", id="bad"))]
        h.pool.script["load"] = failed_load
        results.append(await h.arbiter.run(req("a", model="n", id="cold")))
        await h.arbiter.close()
        return results

    bad, cold = run(main)
    h.pool.close()
    assert bad.outcome.code == "bad_output" and bad.cmd == "tts.generate"
    assert cold.outcome.code == "load" and cold.cmd == "load"   # its model's load failed
    assert h.pool.own() == ["bad"] and lease_client.section is None


def test_a_switch_waits_for_residency_while_the_current_host_works(
        lease_client: lease.LeaseClient) -> None:
    timers = replace(FAST, min_residency_s=0.6)
    h = Harness(lease_client, timers=timers)
    held: list[str] = []

    async def main() -> float:
        h.arbiter.start()
        assert (await h.arbiter.run(req("a", id="warm"))).ok
        loaded_at = h.pool.loads["a"]
        switch = h.arbiter.submit(req("b", model="n", priority="interactive", switch="queue",
                                      id="switch"))
        work = [h.arbiter.submit(req("a", id=f"p{n}")) for n in range(3)]
        assert all(r.ok for r in await asyncio.gather(*work))
        await until(lambda: h.arbiter.lane.message is not None
                    and "residency" in h.arbiter.lane.message)
        held.append(h.arbiter.lane.state)
        assert not switch.done()
        result = await switch
        switched_at = time.monotonic()
        await h.arbiter.close()
        assert result.ok
        return switched_at - loaded_at

    waited = run(main)
    h.pool.close()
    assert held == [arb.IDLE]
    assert waited >= 0.6
    assert h.pool.switches == [("a", "b")]
    assert h.pool.own() == ["warm", "p0", "p1", "p2", "switch"]
    assert arb.SWITCHING in h.states()


def test_after_chapter_finishes_the_chapter_first(lease_client: lease.LeaseClient) -> None:
    h = Harness(lease_client, timers=replace(FAST, min_residency_s=0.0))
    gate = asyncio.Event()

    async def gated(client: StubClient, req_id: str, command: dict[str, Any]) -> Outcome:
        await gate.wait()
        return done_event(req_id, command["cmd"])

    h.pool.script["c1-0"] = gated

    async def main() -> None:
        h.arbiter.start()
        first = h.arbiter.submit(req("a", chapter_id="c1", id="c1-0"))
        await until(lambda: h.arbiter.in_flight is not None
                    and h.arbiter.in_flight.req_id == "c1-0")
        rest = [h.arbiter.submit(req("a", chapter_id=c, id=i))
                for c, i in (("c1", "c1-1"), ("c1", "c1-2"), ("c2", "c2-0"))]
        switch = h.arbiter.submit(req("b", model="n", priority="interactive",
                                      switch="after_chapter", id="switch"))
        gate.set()
        assert all(r.ok for r in await asyncio.gather(first, switch, *rest))
        await h.arbiter.close()

    run(main)
    h.pool.close()
    # the interactive switch goes as soon as chapter c1 is done, before c2's production
    assert h.pool.own() == ["c1-0", "c1-1", "c1-2", "switch", "c2-0"]


def test_oom_is_retried_once_then_fails_and_three_in_a_row_pause(
        lease_client: lease.LeaseClient) -> None:
    h = Harness(lease_client)
    h.pool.idle = [adm.IdleModel("spare", 3000, 1.0)]

    async def oom(client: StubClient, req_id: str, command: dict[str, Any]) -> Outcome:
        return Outcome.from_event({"ev": "error", "req_id": req_id, "cmd": command["cmd"],
                                   "code": "oom", "fatal": False,
                                   "message": "CUDA out of memory"})

    async def main() -> list[arb.GpuResult]:
        h.arbiter.start()
        assert (await h.arbiter.run(req("a", model="spare", id="spare"))).ok
        assert (await h.arbiter.run(req("a", id="warm"))).ok
        results = []
        for n in range(3):
            h.pool.script[f"w{n}"] = oom
            results.append(await h.arbiter.run(req("a", id=f"w{n}", work_item_id=f"wi{n}")))
        assert h.arbiter.paused == adm.OOM_PAUSE_REASON
        later = h.arbiter.submit(req("a", id="later"))
        await asyncio.sleep(0.1)
        assert not later.done() and h.arbiter.lane.state == arb.PAUSED
        h.arbiter.resume()
        results.append(await later)
        await h.arbiter.close()
        return results

    *failed, later = run(main)
    h.pool.close()
    for result in failed:
        assert result.outcome.code == "oom"
        assert (result.outcome.message or "").startswith("Out of GPU memory: needs about")
    assert later.ok
    own = h.pool.own()
    assert own == ["spare", "warm", "w0", "w0", "w1", "w1", "w2", "w2", "later"]
    # the first oom unloaded the idle model before the retry (inside the failed section)
    first_retry = [rid for _, rid, _ in h.pool.sent].index("w0")
    assert h.pool.sent[first_retry + 1][2] == "unload"
    assert h.guard.triggers().count(gd.TRIGGER_OOM) == 3
    assert [n["code"] for n in h.notices] == [adm.NOTICE_GPU_PAUSED]
    assert h.arbiter.oom.streak == 0        # resuming starts the run again


def test_pause_cancels_a_lease_wait_and_resume_continues(lease_client: lease.LeaseClient) -> None:
    h = Harness(lease_client)
    other_app = -1

    async def main() -> arb.GpuResult:
        nonlocal other_app
        h.arbiter.start()
        assert (await h.arbiter.run(req("a", id="warm"))).ok
        other_app = hold_lease(lease_client)
        future = h.arbiter.submit(req("a", id="one"))
        await until(lambda: h.arbiter.lane.state == arb.WAITING_LEASE)
        h.arbiter.pause()
        await until(lambda: h.arbiter.lane.state == arb.PAUSED and not our_waiter_note(
            lease_client))
        let_go(other_app)
        other_app = -1
        await asyncio.sleep(0.1)
        assert not future.done() and h.pool.own() == ["warm"]   # it kept its place
        assert h.arbiter.status()["queue"][0]["id"] == "one"
        h.arbiter.resume()
        result = await future
        await h.arbiter.close()
        return result

    try:
        result = run(main)
    finally:
        if other_app >= 0:
            let_go(other_app)
        h.pool.close()
    assert result.ok and h.pool.own() == ["warm", "one"]
    assert h.lanes[h.states().index(arb.PAUSED)]["pause_reason"] == "owner"
    with pytest.raises(ValueError):
        h.arbiter.pause("bored")


def test_submission_rules_and_shutdown(lease_client: lease.LeaseClient) -> None:
    h = Harness(lease_client)

    async def main() -> list[arb.GpuResult]:
        h.arbiter.pause()                   # nothing runs: requests stay queued
        h.arbiter.start()
        first = h.arbiter.submit(req("a", id="same"))
        with pytest.raises(GpuRefused):     # ids are unique for the engine's life
            h.arbiter.submit(req("a", id="same"))
        second = h.arbiter.submit(req("a", priority="interactive", id="other"))
        assert [r.id for r in h.arbiter.waiting()] == ["other", "same"]
        assert h.arbiter.status()["in_flight"] is None
        await h.arbiter.close()
        with pytest.raises(GpuRefused) as caught:
            h.arbiter.submit(req("a", id="late"))
        assert caught.value.code == "shutting_down"
        return [await first, await second]

    results = run(main)
    h.pool.close()
    assert [(r.outcome.kind, r.cancelled_at) for r in results] == [("cancelled", "queued")] * 2
    assert h.pool.sent == []


def test_outcomes_from_terminal_events() -> None:
    done = Outcome.from_event({"ev": "done", "req_id": "x", "cmd": "load"})
    assert done.kind == "done" and not done.incident
    cancelled = Outcome.from_event({"ev": "cancelled", "req_id": "x", "cmd": "load",
                                    "at": "section"})
    assert cancelled.kind == "cancelled"
    lease_error = Outcome.from_event({"ev": "error", "req_id": "x", "code": "lease_error",
                                      "fatal": True, "message": "m"})
    assert lease_error.incident and lease_error.code == "lease_error"
    assert Outcome("exit").incident
    with pytest.raises(ValueError):
        Outcome.from_event({"ev": "progress"})
    with pytest.raises(ValueError):
        Outcome("finished")                 # type: ignore[arg-type]
