"""The GPU lane's states, switch costs and the guard's verdicts (SPEC §10.5.5, §10.5.6, §10.8.6).

Every lane state of §10.5.6 is reached through the arbiter's own loop with its reason, and the
precedence rule ("the first in this order is shown") is checked for every pair. Each verdict of
§10.8.6 leads to its action: ``clear`` proceeds; activity always waits; a remembered "proceed
while loaded" choice passes residency; ``unknown`` can be proceeded once, never remembered;
``not_measurable`` is ``shared`` with ``unknown``; anything else waits in ``waiting_card`` with one
notice per episode and a re-check every 30 s (shortened here).

Like ``test_arbiter.py``, the loop runs on stub hosts (a Tier 1 pool whose clients check that the
lease section is held through the sending host's OFD), a stub guard returning scripted verdicts,
the real admission rules over scripted memory readings, and a real lease client on the test's
temporary lease directory. "Another app" holding the lease is a raw ``flock`` from a separate
OFD. Nothing here touches a GPU, the real lease directory or a real host.
"""
from __future__ import annotations

import asyncio
import fcntl
import itertools
import json
import os
import time
from collections.abc import Awaitable, Callable, Iterator, Mapping
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from voxpop_engine import admission as adm
from voxpop_engine import arbiter as arb
from voxpop_engine import foreign_apps as fa
from voxpop_engine import gpu, interop
from voxpop_engine import guard as gd
from voxpop_engine import lease
from voxpop_engine.arbiter import CostTable, GpuRequest, Outcome, Span, Timers
from voxpop_engine.gpu import GpuReadings

# Re-checks shortened; residency and the warm bound at their real 600 s; §10.4.1's floors and
# caps at 1/100 (a tts.generate times out after 0.3 s, a load after 9 s).
FAST = Timers(min_residency_s=600.0, warm_bound_s=600.0, card_recheck_s=0.2,
              memory_recheck_s=0.2, scale=0.01)
# Re-checks that never come by themselves within a test: only the owner's action re-checks.
OWNER_PACED = replace(FAST, card_recheck_s=30.0)

CHATTERBOX = "chapterstream-chatterbox"
COMFY = "comfyui"
UNKNOWN = fa.UNKNOWN_KEY
SPEC_ORDER = ("wedged", "hung", "recovering", "paused", "switching", "waiting_memory",
              "waiting_card", "waiting_lease", "running", "idle")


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
# Requests, verdicts and the stubs
# ---------------------------------------------------------------------------

_ids = itertools.count()


def req(host: str = "a", *, cmd: str = "tts.generate", priority: str = "production",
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


def app(key: str) -> gd.FoundApp:
    if key == UNKNOWN:
        return gd.FoundApp.unknown()
    row = fa.BY_KEY[key]
    return gd.FoundApp(app=row.key, label=row.label, hint=row.hint, residency=row.residency,
                       evidence=("process",))


def verdict(kind: gd.Verdict = gd.CLEAR, apps: tuple[str, ...] = (), *,
            activity: bool | None = False,
            foreign_mb: int | None = None, reason: str | None = None) -> gd.GuardResult:
    found = tuple(app(k) for k in apps)
    return gd.GuardResult(
        verdict=kind, checked_at=lease.instant(), trigger=gd.TRIGGER_CONTEXT,
        foreign_mb=foreign_mb if foreign_mb is not None else (0 if kind == gd.CLEAR else None),
        activity=activity, baseline_at="2026-12-08T10:02:11.000Z", apps=found, reason=reason,
        reasons=(reason,) if reason else (), sharing="not_running", voxpop_mb=0,
        mean_used_mb=None, mean_util_pct=None, samples=(), compute_apps=(),
        unmatched_compute=(), wsl_used_mb=None, wsl_matches=frozenset())


def done_event(req_id: str, cmd: str) -> Outcome:
    return Outcome("done", event={"ev": "done", "req_id": req_id, "cmd": cmd})


Behaviour = Callable[["Client", str, dict[str, Any]], Awaitable[Outcome]]


def gated(gate: asyncio.Event) -> Behaviour:
    async def behaviour(client: Client, req_id: str, command: dict[str, Any]) -> Outcome:
        await gate.wait()
        return done_event(req_id, command["cmd"])
    return behaviour


async def cuda(client: Client, req_id: str, command: dict[str, Any]) -> Outcome:
    return Outcome.from_event({"ev": "error", "req_id": req_id, "cmd": command["cmd"],
                               "code": "cuda", "fatal": True,
                               "message": "CUDA error: an illegal memory access"})


class Client:
    def __init__(self, pool: Pool, host: str, fd: int) -> None:
        self.pool, self.host, self.fd = pool, host, fd

    async def send(self, req_id: str, command: Mapping[str, Any]) -> Outcome:
        return await self.pool.run(self, req_id, dict(command))

    def cancel(self, req_id: str) -> None:
        self.pool.cancels.append(req_id)


class Pool:
    """Tier 1: at most one host alive. Every send is checked: the lease section must be held
    through the sending host's OFD and no other command may be in flight."""

    def __init__(self, client: lease.LeaseClient) -> None:
        self.lease = client
        self.alive: str | None = None
        self.loaded: dict[str, set[str]] = {}
        self.loads: dict[str, float] = {}
        self.context: set[str] = set()
        self.fds: dict[str, int] = {}
        self.sent: list[tuple[str, str, str]] = []
        self.script: dict[str, Behaviour] = {}
        self.cancels: list[str] = []
        self.switches: list[tuple[str, str]] = []
        self.violations: list[str] = []
        self.ready_gate: asyncio.Event | None = None
        self.in_flight = 0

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
        return []

    def warm(self, host: str, *models: str) -> None:
        """``host`` alive with ``models`` loaded (and its context made) just now."""
        self.alive = host
        self.loaded[host] = set(models)
        self.loads[host] = time.monotonic()
        self.context.add(host)

    async def ensure_ready(self, host: str) -> Client:
        if self.ready_gate is not None:
            await self.ready_gate.wait()
        if self.alive != host:
            if self.alive is not None:
                self.switches.append((self.alive, host))
                self.loaded.pop(self.alive, None)
                self.loads.pop(self.alive, None)
                self.context.discard(self.alive)
            self.alive = host
            self.loaded[host] = set()
        if host not in self.fds:
            self.fds[host] = self.lease.open_ofd()
        return Client(self, host, self.fds[host])

    async def run(self, client: Client, req_id: str, command: dict[str, Any]) -> Outcome:
        cmd = command["cmd"]
        self.in_flight += 1
        self.sent.append((client.host, req_id, cmd))
        try:
            section = self.lease.section
            if section is None or section.fd != client.fd or self.in_flight > 1:
                self.violations.append(f"{req_id} ({cmd}) outside its own lease section")
            behaviour = self.script.get(req_id) or self.script.get(cmd)
            if behaviour is not None:
                outcome = await behaviour(client, req_id, command)
            else:
                await asyncio.sleep(0.005)
                outcome = done_event(req_id, cmd)
            if outcome.kind == "done" and cmd == "load":
                self.loaded[client.host].add(command["model_key"])
                self.loads[client.host] = time.monotonic()
                self.context.add(client.host)
            return outcome
        finally:
            self.in_flight -= 1

    def own(self) -> list[str]:
        return [rid for _, rid, _ in self.sent if not rid.startswith(arb.LIFECYCLE_PREFIX)]

    def close(self) -> None:
        for fd in self.fds.values():
            os.close(fd)
        self.fds.clear()


class Guard:
    """Scripted verdicts (``clear`` once they run out; an exception is raised); records each
    run and whether VoxPop held the lease through it."""

    def __init__(self, client: lease.LeaseClient, results: Any = ()) -> None:
        self.lease = client
        self.results = list(results)
        self.calls: list[dict[str, Any]] = []

    def run(self, trigger: str = gd.TRIGGER_CONTEXT, *, previous_holder: str | None = None,
            voxpop_mb: int = 0) -> gd.GuardResult:
        self.calls.append({"trigger": trigger, "held": self.lease.section is not None,
                           "at": time.monotonic()})
        item = self.results.pop(0) if self.results else verdict()
        if isinstance(item, BaseException):
            raise item
        return replace(item, trigger=trigger)

    def lease_status_fields(self) -> dict[str, str]:
        return {fa.SHARING_FIELD: "not_running"}


class Device:
    def __init__(self, free_mb: int = 28000, total_mb: int = 32607) -> None:
        self.free, self.total = free_mb, total_mb

    def read(self) -> Any:
        return {"total_mb": self.total, "used_mb": self.total - self.free, "free_mb": self.free}

    def versions(self) -> Any:
        raise AssertionError("admission never reads versions")


class Ram:
    def mem_available_mb(self) -> int:
        return 64000


class Harness:
    def __init__(self, client: lease.LeaseClient, *, results: Any = (),
                 timers: Timers = FAST, decisions: Mapping[str, Any] | None = None,
                 guard: Any = None, **kw: Any) -> None:
        self.lease = client
        self.pool = Pool(client)
        self.guard = guard if guard is not None else Guard(client, results)
        self.device = Device()
        self.decisions: dict[str, Any] = dict(decisions or {})
        self.lanes: list[dict[str, Any]] = []
        self.sections: list[dict[str, Any]] = []
        self.notices: list[dict[str, Any]] = []
        self.arbiter = arb.GpuArbiter(
            lease=client, hosts=self.pool, guard=self.guard,
            admit=arb.RuleAdmission(adm.Admission(self.device, system=Ram()), self.budget),
            timers=timers, decisions=lambda: self.decisions, on_lane=self.lanes.append,
            on_section=self.sections.append, on_notice=self.notices.append, **kw)

    @staticmethod
    def budget(step: arb.Step) -> arb.Budget:
        return arb.Budget(need_mb=4000, ram_peak_mb=8000, gen_increment_mb=1024)

    def states(self) -> list[str]:
        return [lane["state"] for lane in self.lanes]

    def card_notices(self) -> list[dict[str, Any]]:
        return [n for n in self.notices if n["code"] == arb.NOTICE_CARD_SHARED]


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


def hold_lease(client: lease.LeaseClient, *, note_app: str | None = None) -> int:
    """Another app holds the lease: an OFD of its own, locked. With ``note_app``, a holder note
    as that app writes it (§10.2.3) names it."""
    fd = os.open(client.lock_path, os.O_RDWR | os.O_CLOEXEC)
    fcntl.flock(fd, fcntl.LOCK_EX)
    if note_app is not None:
        pid = os.getpid()
        note = lease.Note(app=note_app, pid=pid, pid_start_ticks=lease.start_ticks(pid) or 0,
                          purpose="generate", since=lease.instant(), host="audiocraft")
        lease.holder_note_path(client.directory).write_bytes(note.to_bytes())
    return fd


def let_go(fd: int) -> None:
    fcntl.flock(fd, fcntl.LOCK_UN)
    os.close(fd)


# ---------------------------------------------------------------------------
# §10.5.6: the states, their order, and the precedence rule
# ---------------------------------------------------------------------------

def test_the_states_their_order_and_the_pause_reasons_are_the_specs() -> None:
    assert arb.LANE_STATES == SPEC_ORDER
    assert arb.PAUSE_REASONS == ("owner", "restart", "breaker", "canary_failed", "oom",
                                 "versions_changed", "suspend", "quit", "lease_problem",
                                 "wedged_previous_run")
    assert set(arb.PAUSE_MESSAGES) == set(arb.PAUSE_REASONS)
    assert all(arb.PAUSE_MESSAGES.values())


def test_when_several_states_apply_the_first_in_order_is_shown() -> None:
    for i, first in enumerate(SPEC_ORDER):
        for later in SPEC_ORDER[i:]:
            assert arb.shown_state([later, first]) == first
        assert arb.shown_state(SPEC_ORDER[i:]) == first
    assert arb.shown_state([]) == arb.IDLE
    with pytest.raises(ValueError):
        arb.shown_state(["busy"])


# ---------------------------------------------------------------------------
# §10.8.6: verdict -> action, as a pure function
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    ("kind", "apps", "activity", "remembered", "once", "proceed", "reason", "used", "spent",
     "waiting_for"), [
        # clear: proceed
        (gd.CLEAR, (), False, (), (), True, arb.CARD_CLEAR, (), (), ()),
        # shared with activity: wait, always; no choice covers another app computing
        (gd.SHARED, (CHATTERBOX,), True, (CHATTERBOX,), (CHATTERBOX,), False, arb.CARD_ACTIVITY,
         (), (), (CHATTERBOX,)),
        (gd.SHARED, (UNKNOWN,), True, (), (UNKNOWN,), False, arb.CARD_ACTIVITY, (), (),
         (UNKNOWN,)),
        # shared, residency only, every app remembered: proceed, the choices recorded
        (gd.SHARED, (CHATTERBOX, COMFY), False, (CHATTERBOX, COMFY), (), True,
         arb.CARD_REMEMBERED, (CHATTERBOX, COMFY), (), ()),
        # shared otherwise: wait for the apps nothing covers
        (gd.SHARED, (CHATTERBOX, COMFY), False, (CHATTERBOX,), (), False, arb.CARD_SHARED, (),
         (), (COMFY,)),
        (gd.SHARED, (CHATTERBOX,), False, (), (), False, arb.CARD_SHARED, (), (),
         (CHATTERBOX,)),
        # unknown is never remembered, only proceeded once
        (gd.SHARED, (UNKNOWN,), False, (UNKNOWN,), (), False, arb.CARD_SHARED, (), (),
         (UNKNOWN,)),
        (gd.SHARED, (UNKNOWN,), False, (), (UNKNOWN,), True, arb.CARD_REMEMBERED, (UNKNOWN,),
         (UNKNOWN,), ()),
        (gd.SHARED, (CHATTERBOX, UNKNOWN), False, (CHATTERBOX,), (UNKNOWN,), True,
         arb.CARD_REMEMBERED, (CHATTERBOX, UNKNOWN), (UNKNOWN,), ()),
        # a remembered app's one-off proceed isn't spent
        (gd.SHARED, (CHATTERBOX,), False, (CHATTERBOX,), (CHATTERBOX,), True,
         arb.CARD_REMEMBERED, (CHATTERBOX,), (), ()),
        # a shared verdict naming nobody waits for unknown
        (gd.SHARED, (), False, (), (), False, arb.CARD_SHARED, (), (), (UNKNOWN,)),
        # not_measurable: as shared, with the app unknown
        (gd.NOT_MEASURABLE, (), None, (CHATTERBOX,), (), False, arb.CARD_NOT_MEASURABLE, (), (),
         (UNKNOWN,)),
        (gd.NOT_MEASURABLE, (CHATTERBOX, UNKNOWN), False, (CHATTERBOX,), (), False,
         arb.CARD_NOT_MEASURABLE, (), (), (UNKNOWN,)),
        (gd.NOT_MEASURABLE, (CHATTERBOX,), None, (CHATTERBOX,), (UNKNOWN,), True,
         arb.CARD_REMEMBERED, (CHATTERBOX, UNKNOWN), (UNKNOWN,), ()),
        (gd.NOT_MEASURABLE, (), True, (), (UNKNOWN,), False, arb.CARD_ACTIVITY, (), (),
         (UNKNOWN,)),
    ])
def test_each_verdict_leads_to_its_action(kind: str, apps: tuple[str, ...],
                                          activity: bool | None, remembered: tuple[str, ...],
                                          once: tuple[str, ...], proceed: bool, reason: str,
                                          used: tuple[str, ...], spent: tuple[str, ...],
                                          waiting_for: tuple[str, ...]) -> None:
    action = arb.card_action(kind, activity=activity, apps=apps, remembered=remembered,
                             once=once)
    assert (action.proceed, action.reason, action.used, action.once, action.waiting_for) == (
        proceed, reason, used, spent, waiting_for)
    if kind != gd.CLEAR:
        assert action.apps and (kind != gd.NOT_MEASURABLE or UNKNOWN in action.apps)
    with pytest.raises(ValueError):
        arb.card_action("maybe", activity=False, apps=())


def test_remembered_choices_come_from_the_setting_and_never_name_unknown() -> None:
    chosen = "2026-12-08T18:00:00.000Z"
    decisions = {COMFY: arb.PROCEED_UNPROVEN, "qwen-llm": arb.DECISION_WAIT,
                 CHATTERBOX: chosen,                       # §10.8.6's {app: instant} form
                 UNKNOWN: arb.PROCEED_UNPROVEN, "": arb.PROCEED_UNPROVEN, "odd": 3}
    assert arb.remembered_apps(decisions) == {COMFY, CHATTERBOX}
    assert arb.proceed_choices(decisions) == {CHATTERBOX: chosen, COMFY: None}
    assert arb.remembered_apps(None) == frozenset() and arb.proceed_choices({}) == {}


def test_the_waiting_card_words() -> None:
    # SPEC §10.8.6's own example: one app, its memory
    assert arb.card_message(gd.SHARED, [CHATTERBOX], foreign_mb=10035) == (
        "Waiting for the GPU: ChapterStream's Chatterbox has about 9.8 GB loaded")
    # several apps: their total
    assert arb.card_message(gd.SHARED, [CHATTERBOX, COMFY, UNKNOWN], foreign_mb=12800) == (
        "Waiting for the GPU: ChapterStream's Chatterbox, ComfyUI and another app have about "
        "12.5 GB loaded")
    assert arb.card_message(gd.SHARED, [UNKNOWN], foreign_mb=3000) == (
        "Waiting for the GPU: another app has about 2.9 GB loaded")
    assert arb.card_message(gd.SHARED, [CHATTERBOX], foreign_mb=200, activity=True) == (
        "Waiting for the GPU: ChapterStream's Chatterbox is computing on it")
    assert arb.card_message(gd.SHARED, [COMFY], foreign_mb=0) == (
        "Waiting for the GPU: ComfyUI is on the card")
    # not_measurable: the reason
    assert arb.card_message(gd.NOT_MEASURABLE, [UNKNOWN], reason=gd.CANT_READ_WINDOWS) == (
        "Waiting for the GPU: VoxPop can't read the card from Windows")
    assert arb.card_message(gd.NOT_MEASURABLE, [UNKNOWN], reason=gd.NO_BASELINE) == (
        "Waiting for the GPU: The card's idle baseline isn't measured yet")
    assert arb.card_message(None, [UNKNOWN], error="timed out") == (
        "Waiting for the GPU: VoxPop couldn't run its GPU check (timed out)")
    assert arb.gb_text(10035) == "9.8"


def test_the_waiting_lease_words_name_the_holder() -> None:
    assert arb.lease_message({"app": fa.SISTER_KEY, "pid": 5123}) == (
        f"Waiting for the GPU: {fa.SISTER_LABEL} is using it")
    assert arb.lease_message({"app": lease.APP, "earlier_run": True}) == (
        "Waiting for the GPU: a VoxPop host from an earlier run is using it")
    assert arb.lease_message({"app": "other", "host": "python3"}) == (
        "Waiting for the GPU: another app (python3) is using it")
    assert arb.lease_message({"app": "unknown", "pid": None}) == (
        "Waiting for the GPU: another app is using it")
    assert arb.lease_message(None) == "Waiting for the GPU: another app is using it"


def test_the_card_notice_has_a_button_per_app_with_its_hint() -> None:
    action = arb.card_action(gd.SHARED, activity=False, apps=(CHATTERBOX, UNKNOWN))
    notice = arb.card_notice(action, "Waiting for the GPU: x", (app(CHATTERBOX),), req_id="r1")
    # §10.10.7's kind: info, to the tray after 15 minutes as card_shared:<req id>
    assert (notice["code"], notice["level"], notice["req_id"]) == ("card_shared", "info", "r1")
    assert notice["message"].startswith("Waiting for the GPU: x. ")
    assert notice["apps"] == [
        {"app": CHATTERBOX, "label": "ChapterStream's Chatterbox",
         "hint": "Stop ChapterStream's GPU services", "action": arb.PROCEED_UNPROVEN},
        {"app": UNKNOWN, "label": fa.UNKNOWN.label, "hint": fa.UNKNOWN.hint,
         "action": arb.PROCEED_ONCE}]
    busy = arb.card_notice(arb.card_action(gd.SHARED, activity=True, apps=(CHATTERBOX,)), "m")
    assert [b["action"] for b in busy["apps"]] == [None]       # activity: nothing to proceed
    assert "computing" in busy["message"]


# ---------------------------------------------------------------------------
# §10.5.6: every state reached through the loop, with its reason
# ---------------------------------------------------------------------------

def test_idle_and_running_with_their_reasons(lease_client: lease.LeaseClient) -> None:
    h = Harness(lease_client)
    gate = asyncio.Event()
    h.pool.script["held"] = gated(gate)
    seen: dict[str, Any] = {}

    async def main() -> None:
        seen["before"] = h.arbiter.lane.as_status()
        h.arbiter.start()
        assert (await h.arbiter.run(req(id="warm"))).ok
        await until(lambda: h.arbiter.lane.state == arb.IDLE)
        before = len(h.lanes)
        held = h.arbiter.submit(req(id="held"))
        rest = [h.arbiter.submit(req(id=f"n{n}")) for n in range(3)]
        await until(lambda: h.arbiter.in_flight is not None
                    and h.arbiter.in_flight.req_id == "held")
        seen["running"] = h.arbiter.status()
        gate.set()
        assert all(r.ok for r in await asyncio.gather(held, *rest))
        await until(lambda: h.arbiter.lane.state == arb.IDLE)
        seen["batch"] = h.states()[before:]
        seen["idle"] = h.arbiter.lane.as_status()
        # work held by a §10.5.3 rule: idle, the message naming the hold
        switch = h.arbiter.submit(req("b", model="n", switch="queue", id="later"))
        await until(lambda: h.arbiter.lane.message is not None)
        seen["held"] = h.arbiter.lane.as_status()
        h.arbiter.cancel("later")
        await switch
        await h.arbiter.close()

    run(main)
    h.pool.close()
    assert seen["before"]["state"] == arb.IDLE and seen["before"]["message"] is None
    assert seen["before"]["canary_pending"] is False
    assert seen["running"]["lane"]["state"] == arb.RUNNING
    assert seen["running"]["in_flight"]["req_id"] == "held"
    # consecutive lines don't flicker through idle: running until the queue is empty
    assert seen["batch"] == [arb.RUNNING, arb.IDLE]
    assert seen["idle"]["message"] is None and seen["idle"]["retry_at"] is None
    assert seen["held"]["state"] == arb.IDLE
    assert seen["held"]["message"] == "Work for b waits for a's minimum residency"
    assert h.pool.violations == []


def test_waiting_lease_names_the_holder_until_the_lease_is_acquired(
        lease_client: lease.LeaseClient) -> None:
    h = Harness(lease_client)
    h.pool.warm("a", "m")
    other = hold_lease(lease_client, note_app=fa.SISTER_KEY)
    seen: dict[str, Any] = {}

    async def main() -> arb.GpuResult:
        nonlocal other
        h.arbiter.start()
        future = h.arbiter.submit(req(id="one", work_item_id="w_1"))
        await until(lambda: h.arbiter.lane.state == arb.WAITING_LEASE)
        seen["lane"] = h.arbiter.lane.as_status()
        seen["lease"] = h.arbiter.gpu_status()["lease"]
        seen["eta"] = h.arbiter.announce(req(priority="interactive"))
        let_go(other)
        other = -1
        result = await future
        await h.arbiter.close()
        return result

    try:
        result = run(main)
    finally:
        if other >= 0:
            let_go(other)
        h.pool.close()
    assert result.ok
    assert seen["lane"]["message"] == f"Waiting for the GPU: {fa.SISTER_LABEL} is using it"
    status = seen["lease"]
    assert status["held"] and not status["ours"] and status["holder"]["app"] == fa.SISTER_KEY
    assert {k: status["waiting"][k] for k in ("host", "purpose", "work_item_id")} == {
        "host": "a", "purpose": "tts.generate", "work_item_id": "w_1"}
    # while another app holds the lease the estimate is null and the reason names it
    assert seen["eta"].eta_s is None
    assert seen["eta"].reason == f"{fa.SISTER_LABEL} holds the GPU lease"
    # waiting_lease ends when the lease is acquired
    states = h.states()
    assert states[states.index(arb.WAITING_LEASE) + 1] == arb.RUNNING
    assert h.arbiter.lease_status()["waiting"] is None


def test_a_shared_verdict_waits_for_the_card_with_one_notice_and_checks_again(
        lease_client: lease.LeaseClient) -> None:
    shared = verdict(gd.SHARED, (CHATTERBOX,), foreign_mb=10035)
    h = Harness(lease_client, results=[shared, shared, shared])
    seen: dict[str, Any] = {}

    async def main() -> arb.GpuResult:
        h.arbiter.start()
        future = h.arbiter.submit(req(id="one"))
        await until(lambda: h.arbiter.lane.state == arb.WAITING_CARD)
        seen["lane"] = h.arbiter.lane.as_status()
        seen["released"] = lease_client.section is None
        seen["guard"] = h.arbiter.gpu_status()["guard"]
        result = await future
        await h.arbiter.close()
        return result

    result = run(main)
    h.pool.close()
    assert result.ok
    lane = seen["lane"]
    assert lane["message"] == ("Waiting for the GPU: ChapterStream's Chatterbox has about "
                               "9.8 GB loaded")
    assert lane["retry_at"] is not None and lane["pause_reason"] is None and seen["released"]
    assert seen["guard"]["verdict"] == gd.SHARED and seen["guard"]["foreign_mb"] == 10035
    assert seen["guard"]["apps"][0]["remembered"] is False
    # checked again every card_recheck_s (30 s by default), the lease released in between
    assert arb.Timers().card_recheck_s == 30.0 == gd.RECHECK_S
    assert len(h.guard.calls) == 4 and all(c["held"] for c in h.guard.calls)
    gaps = [b["at"] - a["at"] for a, b in itertools.pairwise(h.guard.calls)]
    assert all(gap >= FAST.card_recheck_s - 0.02 for gap in gaps)
    assert [s["guard_verdict"] for s in h.sections] == [gd.SHARED] * 3 + [gd.CLEAR,
                                                                          arb.GUARD_SKIPPED]
    assert [s["outcome"] for s in h.sections[:3]] == [arb.WAITING_CARD] * 3
    # one notice for the whole episode, with a button per app and its hint
    [notice] = h.card_notices()
    assert notice["apps"] == [{"app": CHATTERBOX, "label": "ChapterStream's Chatterbox",
                               "hint": "Stop ChapterStream's GPU services",
                               "action": arb.PROCEED_UNPROVEN}]
    assert notice["req_id"] == "one" and notice["message"].startswith(lane["message"])
    # the clear verdict ended the episode
    states = h.states()
    last = len(states) - 1 - states[::-1].index(arb.WAITING_CARD)
    assert arb.WAITING_CARD not in states[last + 1:] and states[last + 1] == arb.RUNNING
    assert h.pool.own() == ["one"] and h.pool.violations == []


def test_a_remembered_choice_passes_residency_and_is_recorded(
        lease_client: lease.LeaseClient) -> None:
    shared = verdict(gd.SHARED, (CHATTERBOX,), foreign_mb=10035)
    h = Harness(lease_client, results=[shared], decisions={CHATTERBOX: arb.PROCEED_UNPROVEN})
    seen: dict[str, Any] = {}

    async def main() -> None:
        h.arbiter.start()
        assert (await h.arbiter.run(req(id="one"))).ok
        seen["in_use"] = h.arbiter.proceeded_unproven
        seen["card"] = h.arbiter.card_record()
        seen["guard"] = h.arbiter.guard_status()
        # the next guard run (a new host's context) says clear: no choice is in use any more
        assert (await h.arbiter.run(req("b", model="n", switch="now", id="two"))).ok
        seen["after"] = h.arbiter.card_record()
        await h.arbiter.close()

    run(main)
    h.pool.close()
    assert arb.WAITING_CARD not in h.states() and h.card_notices() == []
    first = h.sections[0]
    assert first["guard_verdict"] == arb.GUARD_PROCEEDED_UNPROVEN
    assert first["proceeded_unproven"] == [CHATTERBOX]
    assert first["guard"][0]["action"] == {"proceed": True, "reason": arb.CARD_REMEMBERED,
                                           "used": [CHATTERBOX], "once": [],
                                           "waiting_for": []}
    assert h.sections[1]["guard_verdict"] == arb.GUARD_SKIPPED
    assert h.sections[1]["proceeded_unproven"] == []
    assert seen["in_use"] == (CHATTERBOX,)
    assert seen["card"] == {"verdict": gd.SHARED, "apps": [CHATTERBOX], "foreign_mb": 10035,
                            "proceed_while_loaded": {CHATTERBOX: None},
                            "used_unproven": [CHATTERBOX]}
    assert seen["guard"]["apps"][0]["remembered"] is True
    assert seen["after"]["verdict"] == gd.CLEAR and seen["after"]["used_unproven"] == []


def test_activity_always_waits_even_with_a_remembered_choice(
        lease_client: lease.LeaseClient) -> None:
    computing = verdict(gd.SHARED, (CHATTERBOX,), activity=True, foreign_mb=10035)
    resident = verdict(gd.SHARED, (CHATTERBOX,), foreign_mb=10035)
    h = Harness(lease_client, results=[computing, computing, resident], timers=OWNER_PACED,
                decisions={CHATTERBOX: arb.PROCEED_UNPROVEN})
    seen: dict[str, Any] = {}

    async def main() -> arb.GpuResult:
        h.arbiter.start()
        future = h.arbiter.submit(req(id="one"))
        await until(lambda: h.arbiter.lane.state == arb.WAITING_CARD)
        seen["first"] = h.arbiter.lane.message
        assert h.arbiter.proceed_once(CHATTERBOX)   # not even a one-off covers activity
        await until(lambda: len(h.sections) == 2)
        seen["second"] = (h.arbiter.lane.state, future.done())
        h.arbiter.recheck_now()                     # it stopped computing: residency only
        result = await future
        await h.arbiter.close()
        return result

    result = run(main)
    h.pool.close()
    assert result.ok
    assert seen["first"] == "Waiting for the GPU: ChapterStream's Chatterbox is computing on it"
    assert seen["second"] == (arb.WAITING_CARD, False)
    assert [s["guard"][0]["action"]["reason"] for s in h.sections[:3]] == [
        arb.CARD_ACTIVITY, arb.CARD_ACTIVITY, arb.CARD_REMEMBERED]
    assert [s["guard_verdict"] for s in h.sections[:3]] == [
        gd.SHARED, gd.SHARED, arb.GUARD_PROCEEDED_UNPROVEN]
    [notice] = h.card_notices()
    assert [b["action"] for b in notice["apps"]] == [None]
    assert "computing" in notice["message"]


def test_unknown_can_only_be_proceeded_once(lease_client: lease.LeaseClient) -> None:
    unknown = verdict(gd.SHARED, (UNKNOWN,), foreign_mb=3000)
    h = Harness(lease_client, results=[unknown] * 4, timers=OWNER_PACED,
                decisions={UNKNOWN: arb.PROCEED_UNPROVEN, COMFY: arb.PROCEED_UNPROVEN})
    seen: dict[str, Any] = {}

    async def main() -> None:
        h.arbiter.start()
        one = h.arbiter.submit(req(id="one"))
        await until(lambda: h.arbiter.lane.state == arb.WAITING_CARD)
        seen["message"] = h.arbiter.lane.message
        seen["remembered"] = h.arbiter.guard_status()["apps"][0]["remembered"]
        assert not h.arbiter.proceed_once(COMFY)    # not what this episode waits for
        assert h.arbiter.proceed_once()             # "Proceed once (unproven)"
        assert (await one).ok
        seen["card"] = h.arbiter.card_record()
        # the next check finds it again: the one-off is spent and was never remembered
        two = h.arbiter.submit(req("b", model="n", switch="now", id="two"))
        await until(lambda: h.arbiter.lane.state == arb.WAITING_CARD)
        await asyncio.sleep(0.05)
        seen["two waits"] = not two.done()
        assert h.arbiter.proceed_once(UNKNOWN)
        assert (await two).ok
        await h.arbiter.close()

    run(main)
    h.pool.close()
    assert seen["message"] == "Waiting for the GPU: another app has about 2.9 GB loaded"
    assert seen["remembered"] is False and seen["two waits"] is True
    assert h.arbiter.remembered() == {COMFY}        # a stored "unknown" choice never counts
    assert len(h.guard.calls) == 4
    proceeded = [s for s in h.sections if s["guard_verdict"] == arb.GUARD_PROCEEDED_UNPROVEN]
    assert [s["proceeded_unproven"] for s in proceeded] == [[UNKNOWN], [UNKNOWN]]
    assert [s["guard"][0]["action"]["once"] for s in proceeded] == [[UNKNOWN], [UNKNOWN]]
    assert seen["card"]["used_unproven"] == [UNKNOWN]
    assert seen["card"]["proceed_while_loaded"] == {COMFY: None}
    # one notice per episode: two episodes, two notices; unknown's button is "Proceed once"
    notices = h.card_notices()
    assert len(notices) == 2
    assert all([b["action"] for b in n["apps"]] == [arb.PROCEED_ONCE] for n in notices)


def test_not_measurable_waits_as_shared_with_unknown_and_its_reason(
        lease_client: lease.LeaseClient) -> None:
    unreadable = verdict(gd.NOT_MEASURABLE, (CHATTERBOX, UNKNOWN), activity=None,
                         reason=gd.CANT_READ_WINDOWS)
    broken = RuntimeError("nvidia-smi.exe timed out")
    h = Harness(lease_client, results=[unreadable, broken, broken], timers=OWNER_PACED,
                decisions={CHATTERBOX: arb.PROCEED_UNPROVEN})
    seen: list[str | None] = []

    async def main() -> arb.GpuResult:
        h.arbiter.start()
        future = h.arbiter.submit(req(id="one"))
        await until(lambda: h.arbiter.lane.state == arb.WAITING_CARD)
        seen.append(h.arbiter.lane.message)
        h.arbiter.recheck_now()                     # the guard can't run at all now
        await until(lambda: len(h.sections) == 2)
        seen.append(h.arbiter.lane.message)
        assert h.arbiter.proceed_once()             # unknown, once
        result = await future
        await h.arbiter.close()
        return result

    result = run(main)
    h.pool.close()
    assert result.ok
    assert seen == ["Waiting for the GPU: VoxPop can't read the card from Windows",
                    "Waiting for the GPU: VoxPop couldn't run its GPU check "
                    "(nvidia-smi.exe timed out)"]
    actions = [s["guard"][0]["action"] for s in h.sections[:3]]
    assert [a["reason"] for a in actions] == [arb.CARD_NOT_MEASURABLE, arb.CARD_NOT_MEASURABLE,
                                              arb.CARD_REMEMBERED]
    assert actions[0]["waiting_for"] == [UNKNOWN]   # the remembered app is covered; unknown not
    assert [s["guard_verdict"] for s in h.sections[:3]] == [
        gd.NOT_MEASURABLE, gd.NOT_MEASURABLE, arb.GUARD_PROCEEDED_UNPROVEN]
    assert h.sections[1]["guard"][0]["error"] == "nvidia-smi.exe timed out"
    assert len(h.card_notices()) == 1


def test_waiting_memory_with_its_reason_comes_before_waiting_card(
        lease_client: lease.LeaseClient) -> None:
    # the context check is clear; admission then refuses, and the shortfall's guard run finds
    # another app: both apply, and waiting_memory is shown
    h = Harness(lease_client, results=[verdict(), verdict(gd.SHARED, (COMFY,), foreign_mb=6000)])
    h.device.free = 2000
    seen: dict[str, Any] = {}

    async def main() -> arb.GpuResult:
        h.arbiter.start()
        future = h.arbiter.submit(req(id="one"))
        await until(lambda: h.arbiter.lane.state == arb.WAITING_MEMORY)
        await until(lambda: len(h.card_notices()) == 1)
        seen["lane"] = h.arbiter.lane.as_status()
        h.device.free = 28000
        result = await future
        await h.arbiter.close()
        return result

    result = run(main)
    h.pool.close()
    assert result.ok
    lane = seen["lane"]
    assert lane["state"] == arb.WAITING_MEMORY and "GPU memory" in lane["message"]
    assert lane["retry_at"] is not None
    assert arb.WAITING_CARD not in h.states()       # hidden behind waiting_memory throughout
    assert [n["code"] for n in h.notices] == [adm.NOTICE_MEMORY_SHORT, arb.NOTICE_CARD_SHARED]
    assert h.sections[0]["outcome"] == arb.WAITING_MEMORY
    assert h.arbiter.memory_wait.active is False


def test_switching_until_the_new_host_has_loaded(lease_client: lease.LeaseClient) -> None:
    h = Harness(lease_client)
    h.pool.warm("a", "m")
    gate = asyncio.Event()
    other = -1
    seen: dict[str, Any] = {}

    async def main() -> arb.GpuResult:
        nonlocal other
        h.arbiter.start()
        assert (await h.arbiter.run(req(id="warm"))).ok
        await until(lambda: h.arbiter.lane.state == arb.IDLE)
        other = hold_lease(lease_client)
        h.pool.script["load"] = gated(gate)
        future = h.arbiter.submit(req("b", model="n", switch="now", id="switch"))
        await until(lambda: h.arbiter.lease_status()["waiting"] is not None)
        seen["waiting"] = (h.arbiter.lane.as_status(), h.arbiter.lease_status()["waiting"])
        let_go(other)
        other = -1
        await until(lambda: h.arbiter.in_flight is not None)
        assert h.arbiter.in_flight is not None
        seen["loading"] = (h.arbiter.lane.state, h.arbiter.in_flight.cmd,
                           h.arbiter.in_flight.host)
        gate.set()
        result = await future
        await h.arbiter.close()
        return result

    try:
        result = run(main)
    finally:
        if other >= 0:
            let_go(other)
        h.pool.close()
    assert result.ok and h.pool.switches == [("a", "b")]
    lane, waiting = seen["waiting"]
    # both apply while another app holds the lease; switching comes first
    assert lane["state"] == arb.SWITCHING and lane["message"] == "Switching the GPU from a to b"
    assert waiting["host"] == "b" and waiting["purpose"] == "load"
    assert seen["loading"] == (arb.SWITCHING, "load", "b")   # until the new host has loaded
    assert h.states() == [arb.RUNNING, arb.IDLE, arb.SWITCHING, arb.RUNNING, arb.IDLE]


def test_recovering_until_the_canary_passes(lease_client: lease.LeaseClient) -> None:
    during: list[dict[str, Any]] = []

    async def on_incident(flight: arb.InFlight, outcome: Outcome) -> None:
        h.arbiter.begin_recovery()      # the incident procedure takes the lane (§10.9.2)
        during.append(h.arbiter.lane.as_status())

    h = Harness(lease_client, on_incident=on_incident)
    h.pool.script["boom"] = cuda
    seen: dict[str, Any] = {}

    async def main() -> None:
        h.arbiter.start()
        assert (await h.arbiter.run(req(id="warm"))).ok
        boom = await h.arbiter.run(req(id="boom"))
        assert boom.outcome.incident
        seen["after"] = h.arbiter.lane.as_status()
        later = h.arbiter.submit(req(id="later"))
        await asyncio.sleep(0.1)
        seen["later waits"] = not later.done()
        h.arbiter.pause()                           # recovering comes before paused
        seen["paused"] = h.arbiter.lane.as_status()
        h.arbiter.resume()
        canary = await h.arbiter.run(req(priority="recovery", id="canary"))
        assert canary.ok
        await asyncio.sleep(0.05)
        seen["canary ran"] = (h.arbiter.lane.state, later.done())
        h.arbiter.end_recovery()                    # the canary passed
        assert (await later).ok
        seen["end"] = h.arbiter.lane.as_status()
        await h.arbiter.close()

    run(main)
    h.pool.close()
    assert during[0]["state"] == arb.RECOVERING and during[0]["canary_pending"] is True
    assert during[0]["message"] == "The a host failed: CUDA error: an illegal memory access"
    assert seen["after"]["state"] == arb.RECOVERING
    assert seen["after"]["message"] == "Recovering from a GPU error"
    assert seen["later waits"] is True
    assert seen["paused"]["state"] == arb.RECOVERING and seen["paused"]["pause_reason"] == "owner"
    assert seen["canary ran"] == (arb.RECOVERING, False)
    assert seen["end"]["canary_pending"] is False and seen["end"]["state"] != arb.RECOVERING
    assert h.pool.own() == ["warm", "boom", "canary", "later"]


def test_paused_for_each_reason(lease_client: lease.LeaseClient) -> None:
    h = Harness(lease_client)
    seen: list[dict[str, Any]] = []

    async def main() -> None:
        h.arbiter.start()
        await asyncio.sleep(0.02)
        for reason in arb.PAUSE_REASONS:
            h.arbiter.pause(reason)
            seen.append(h.arbiter.lane.as_status())
            h.arbiter.resume()
            seen.append(h.arbiter.lane.as_status())
        h.arbiter.pause("restart")                  # queued work stays queued while paused
        waiting = h.arbiter.submit(req(id="queued"))
        await asyncio.sleep(0.05)
        assert not waiting.done() and h.arbiter.lane.state == arb.PAUSED
        h.arbiter.resume()
        assert (await waiting).ok
        await h.arbiter.close()
        with pytest.raises(ValueError):
            h.arbiter.pause("bored")

    run(main)
    h.pool.close()
    paused, resumed = seen[::2], seen[1::2]
    assert [(s["state"], s["pause_reason"], s["message"]) for s in paused] == [
        (arb.PAUSED, reason, arb.PAUSE_MESSAGES[reason]) for reason in arb.PAUSE_REASONS]
    assert all(s["state"] == arb.IDLE and s["pause_reason"] is None for s in resumed)


def test_hung_comes_before_paused_and_ends_when_the_host_answers(
        lease_client: lease.LeaseClient) -> None:
    h = Harness(lease_client)

    async def slow(client: Client, req_id: str, command: dict[str, Any]) -> Outcome:
        await asyncio.sleep(0.8)            # its timeout is the scaled floor, 0.3 s
        return done_event(req_id, command["cmd"])

    h.pool.script["slow"] = slow
    seen: dict[str, Any] = {}

    async def main() -> arb.GpuResult:
        h.arbiter.start()
        assert (await h.arbiter.run(req(id="warm"))).ok
        future = h.arbiter.submit(req(id="slow", expected_s=0.01))
        await until(lambda: h.arbiter.lane.state == arb.HUNG)
        seen["hung"] = h.arbiter.lane.as_status()
        h.arbiter.pause()
        seen["hung, paused"] = h.arbiter.lane.as_status()
        result = await future
        seen["answered"] = h.arbiter.lane.as_status()
        h.arbiter.resume()
        await h.arbiter.close()
        return result

    result = run(main)
    h.pool.close()
    assert result.ok and result.overrun_s is not None
    assert seen["hung"]["message"] == "The a host hasn't answered for 0.3 s"
    assert seen["hung, paused"]["state"] == arb.HUNG
    assert seen["hung, paused"]["pause_reason"] == "owner"
    assert seen["answered"]["state"] == arb.PAUSED


def test_wedged_stops_dispatch_and_keeps_the_lease(lease_client: lease.LeaseClient) -> None:
    async def on_incident(flight: arb.InFlight, outcome: Outcome) -> None:
        h.arbiter.begin_recovery()
        h.arbiter.wedge()                   # VRAM never settled (§10.9.5's settle_failed)

    h = Harness(lease_client, on_incident=on_incident)
    h.pool.script["boom"] = cuda
    seen: dict[str, Any] = {}

    async def main() -> list[arb.GpuResult]:
        h.arbiter.start()
        assert (await h.arbiter.run(req(id="warm"))).ok
        assert (await h.arbiter.run(req(id="boom"))).outcome.incident
        seen["wedged"] = h.arbiter.lane.as_status()
        seen["held"] = lease_client.section is not None
        later = h.arbiter.submit(req(priority="recovery", id="later"))
        await asyncio.sleep(0.1)
        h.arbiter.end_recovery()
        h.arbiter.pause()
        h.arbiter.resume()                  # a wedged lane stays wedged
        await asyncio.sleep(0.05)
        seen["still"] = (h.arbiter.lane.as_status(), later.done(), h.arbiter.wedged)
        await h.arbiter.close()
        return [await later]

    try:
        [later] = run(main)
    finally:
        section = lease_client.section
        if section is not None:
            lease_client.release(section.fd)
        h.pool.close()
    assert seen["wedged"]["state"] == arb.WEDGED
    assert seen["wedged"]["message"] == arb.WEDGED_MESSAGE == "The GPU needs a WSL restart"
    assert seen["held"] is True             # the lease stays held (§10.11.2 test 3)
    lane, done, wedged = seen["still"]
    assert lane["state"] == arb.WEDGED and not done and wedged
    assert later.outcome.kind == "cancelled" and later.cancelled_at == "queued"
    assert h.pool.own() == ["warm", "boom"]


# ---------------------------------------------------------------------------
# §10.5.6: the GPU status
# ---------------------------------------------------------------------------

def test_the_gpu_status_has_every_part(lease_client: lease.LeaseClient) -> None:
    h = Harness(lease_client)
    gate = asyncio.Event()
    h.pool.script["held"] = gated(gate)
    device = {"total_mb": 32607, "used_mb": 14540, "free_mb": 18067,
              "at": "2026-12-08T18:15:00.000Z"}
    hosts = [{"host": "a", "pid": 4321, "state": "busy", "cuda_context": True, "models": [],
              "vram_mb": 4000, "rss_mb": 5200, "loaded_at": None, "idle_unload_at": None,
              "earlier_run": False}]
    incidents = {"open": [], "last_24h": 1, "quarantined_items": 0}
    seen: dict[str, Any] = {}

    async def main() -> None:
        seen["empty"] = h.arbiter.gpu_status()
        h.arbiter.start()
        future = h.arbiter.submit(req(id="held"))
        await until(lambda: h.arbiter.in_flight is not None
                    and h.arbiter.in_flight.req_id == "held")
        seen["busy"] = h.arbiter.gpu_status(device=device, hosts=hosts, incidents=incidents,
                                            tier={"mode": "tier1", "pairs": []})
        state = await asyncio.to_thread(lease_client.read_state)
        seen["read"] = h.arbiter.gpu_status(lease_state=state)["lease"]
        gate.set()
        assert (await future).ok
        await h.arbiter.close()

    run(main)
    h.pool.close()
    empty = seen["empty"]
    assert list(empty) == ["lane", "lease", "guard", "device", "hosts", "in_flight", "tier",
                           "incidents"]
    assert list(empty["lane"]) == ["state", "pause_reason", "message", "since", "retry_at",
                                   "canary_pending"]
    assert empty["lease"] == {"held": False, "ours": False, "holder": None, "waiting": None,
                              "other_waiters": [], fa.SHARING_FIELD: "not_running"}
    assert empty["guard"] == {"verdict": None, "checked_at": None, "foreign_mb": None,
                              "activity": None, "baseline_at": None, "reason": None,
                              "apps": []}
    assert empty["device"] is None and empty["hosts"] == [] and empty["in_flight"] is None
    assert empty["tier"] == {"mode": "tier1", "pairs": []}
    assert empty["incidents"] == {"open": [], "last_24h": 0, "quarantined_items": 0}
    busy = seen["busy"]
    assert busy["lane"]["state"] == arb.RUNNING
    assert {k: busy["in_flight"][k] for k in ("host", "command", "req_id")} == {
        "host": "a", "command": "tts.generate", "req_id": "held"}
    assert busy["in_flight"]["since"] < busy["in_flight"]["timeout_at"]
    holder = busy["lease"]["holder"]
    assert busy["lease"]["held"] and busy["lease"]["ours"]
    assert (holder["app"], holder["host"], holder["purpose"]) == (lease.APP, "a", "tts.generate")
    assert busy["guard"]["verdict"] == gd.CLEAR       # the context check before the first load
    assert busy["device"] == device and busy["hosts"] == hosts and busy["incidents"] == incidents
    assert seen["read"]["held"] and seen["read"]["ours"] and seen["read"]["waiting"] is None
    assert seen["read"][fa.SHARING_FIELD] == "not_running"


# ---------------------------------------------------------------------------
# §10.5.5: switch costs and announced waits
# ---------------------------------------------------------------------------

MEASURED = CostTable(measured={("teardown", "a", None): [4.0, 5.0, 6.0],
                               ("settle", "a", None): [2.0, 3.0],
                               ("spawn", "b", None): [10.0, 12.0],
                               ("load", "b", "n"): [60.0, 70.0, 80.0]})


def test_a_part_ranges_from_its_median_to_its_90th_percentile() -> None:
    window = arb.CostPart(measured=tuple(float(v) for v in range(10, 101, 10)))
    assert arb.span_of(window) == Span(55.0, 90.0, arb.SOURCE_MEASURED)
    assert arb.span_of(arb.CostPart(bound_s=600.0)) == Span(600.0, 600.0, arb.SOURCE_BOUNDS)
    assert arb.span_of(arb.CostPart((25.0,), bound_s=600.0)) == Span(25.0, 25.0, "measured")
    assert arb.span_of(None) == Span(None, None, arb.SOURCE_NONE)
    assert arb.add_spans([Span(1.0, 2.0, "measured"), Span(0.5, 1.0, "measured")]) == Span(
        1.5, 3.0, "measured")
    assert arb.add_spans([Span(1.0, 2.0, "measured"), Span(3.0, 3.0, "bounds")]) == Span(
        4.0, 5.0, "bounds")
    assert arb.add_spans([Span(1.0, 2.0, "measured"), Span(None, None, "none")]) == Span(
        None, None, "none")


def test_switch_s_is_teardown_settle_spawn_and_load() -> None:
    # medians 5 + 2.5 + 11 + 70; 90th percentiles 6 + 3 + 12 + 80
    assert arb.switch_cost(MEASURED, from_host="a", to_host="b", model_key="n") == Span(
        88.5, 101.0, arb.SOURCE_MEASURED)
    # before there are measurements: the host bounds (§8.11.2) and settle's 120 s deadline
    limits = {"start_s": 60, "load_s": 600, "shutdown_s": 120}
    bounds = CostTable(limits={"a": limits, "b": limits})
    assert arb.switch_cost(bounds, from_host="a", to_host="b", model_key="n") == Span(
        900.0, 900.0, arb.SOURCE_BOUNDS)
    bounds.measured[("load", "b", "n")] = [25.0]    # a measured part replaces its bound
    assert arb.switch_cost(bounds, from_host="a", to_host="b", model_key="n") == Span(
        325.0, 325.0, arb.SOURCE_BOUNDS)
    # nothing at all known about the new host: unknown
    assert arb.switch_cost(CostTable(limits={"a": limits}), from_host="a", to_host="b",
                           model_key="n") == Span(None, None, arb.SOURCE_NONE)
    # a pending first-start compile (ZONOS3) adds to the new host's start
    compiling = CostTable(measured=MEASURED.measured, compile_pending={"b": 400.0})
    assert arb.switch_cost(compiling, from_host="a", to_host="b", model_key="n") == Span(
        488.5, 501.0, arb.SOURCE_BOUNDS)
    assert arb.switch_cost(MEASURED, from_host="a", to_host="b", model_key=None) == Span(
        18.5, 21.0, arb.SOURCE_MEASURED)
    assert arb.start_cost(MEASURED, "b", "n", alive=True) == Span(70.0, 80.0, "measured")
    assert arb.start_cost(MEASURED, "b", None, alive=True) == arb.ZERO_SPAN


def test_announce_a_switch_with_its_cost_what_it_pauses_and_the_choices(
        lease_client: lease.LeaseClient) -> None:
    h = Harness(lease_client, costs=MEASURED)
    h.pool.warm("a", "m")
    seen: dict[str, arb.Announcement] = {}

    async def main() -> None:
        h.arbiter.pause()                           # the queue stays as it is
        h.arbiter.start()
        for rid, chapter in (("p1", "ch1"), ("p2", "ch1"), ("p3", "ch2")):
            h.arbiter.submit(req(id=rid, chapter_id=chapter, expected_s=1.0))
        h.arbiter.submit(req(priority="background", id="bg", expected_s=1.0))
        seen["interactive"] = h.arbiter.announce(req("b", model="n", priority="interactive"))
        seen["production"] = h.arbiter.announce(req("b", model="n"))
        await h.arbiter.close()

    run(main)
    h.pool.close()
    a = seen["interactive"]
    assert a.kind == arb.WAIT_SWITCH and a.announce
    assert a.cost == Span(88.5, 101.0, arb.SOURCE_MEASURED)
    assert a.choices == ("now", "after_chapter", "queue")
    pauses = [{"kind": "render", "host": "a", "chapter_id": "ch1", "requests": 2},
              {"kind": "render", "host": "a", "chapter_id": "ch2", "requests": 1},
              {"kind": "background", "host": "a", "chapter_id": None, "requests": 1}]
    assert [dict(p) for p in a.pauses] == pauses
    # interactive work goes before production: only its own switch is ahead of it
    assert a.eta_s == pytest.approx(88.5) and a.reason is None
    assert a.wait() == {"kind": "switch", "min_s": 88.5, "max_s": 101.0, "source": "measured",
                        "pauses": pauses, "choices": ["now", "after_chapter", "queue"],
                        "eta_s": 88.5, "reason": None}
    # production work waits behind the warm production requests queued before it
    assert seen["production"].eta_s == pytest.approx(3.0 + 88.5)


def test_announce_the_wait_behind_the_command_in_flight_and_the_queue(
        lease_client: lease.LeaseClient) -> None:
    h = Harness(lease_client)
    gate = asyncio.Event()
    h.pool.script["long"] = gated(gate)
    seen: dict[str, Any] = {}

    async def main() -> None:
        h.arbiter.start()
        assert (await h.arbiter.run(req(id="warm"))).ok
        seen["ready"] = h.arbiter.announce(req(priority="interactive"))
        long = h.arbiter.submit(req(id="long", expected_s=2.0))
        await until(lambda: h.arbiter.in_flight is not None
                    and h.arbiter.in_flight.req_id == "long")
        ahead = [h.arbiter.submit(req(priority="interactive", id=f"i{n}", expected_s=0.5))
                 for n in range(2)]
        seen["queue"] = h.arbiter.announce(req(priority="interactive", expected_s=0.5))
        assert h.arbiter.in_flight is not None
        seen["elapsed"] = time.monotonic() - h.arbiter.in_flight.started
        gate.set()
        assert all(r.ok for r in await asyncio.gather(long, *ahead))
        await h.arbiter.close()

    run(main)
    h.pool.close()
    ready = seen["ready"]
    assert (ready.kind, ready.cost, ready.eta_s, ready.announce) == (arb.WAIT_NONE, None, 0.0,
                                                                     False)
    assert ready.wait()["min_s"] is None and ready.wait()["source"] == arb.SOURCE_NONE
    queue = seen["queue"]
    assert queue.kind == arb.WAIT_QUEUE and not queue.announce and queue.cost is None
    # what remains of the command in flight + the two interactive requests ahead
    assert queue.eta_s == pytest.approx(2.0 - seen["elapsed"] + 0.5 + 0.5, abs=0.1)


def test_announce_a_load_a_reload_and_a_first_start_compile(
        lease_client: lease.LeaseClient) -> None:
    costs = CostTable(measured={("load", "a", "m2"): [20.0, 30.0]},
                      limits={"a": {"start_s": 60, "load_s": 600, "shutdown_s": 120},
                              "z": {"start_s": 60, "load_s": 600}},
                      compile_pending={"z": 400.0})
    h = Harness(lease_client, costs=costs)
    held = lease.LeaseState(held=True, ours=False,
                            holder={"app": fa.SISTER_KEY, "pid": 5123, "source": "note"})
    seen: dict[str, arb.Announcement] = {}

    async def main() -> None:
        h.arbiter.start()
        seen["cold"] = h.arbiter.announce(req("a"))         # nothing alive: spawn, then load
        h.pool.warm("a", "m")
        seen["reload"] = h.arbiter.announce(req("a", model="m2"))  # e.g. after an idle unload
        h.pool.alive = None
        seen["compile"] = h.arbiter.announce(req("z", model="zm"))
        seen["unknown"] = h.arbiter.announce(req("q"))
        seen["held"] = h.arbiter.announce(req("a"), lease_state=held)
        await h.arbiter.close()

    run(main)
    h.pool.close()
    cold = seen["cold"]
    assert (cold.kind, cold.cost, cold.eta_s) == (arb.WAIT_LOAD, Span(660.0, 660.0, "bounds"),
                                                  660.0)
    assert cold.announce and cold.choices == () and cold.pauses == ()
    reload = seen["reload"]
    assert (reload.kind, reload.cost, reload.eta_s) == (arb.WAIT_LOAD, Span(25.0, 30.0,
                                                                            "measured"), 25.0)
    compiling = seen["compile"]
    assert compiling.kind == arb.WAIT_COMPILE and compiling.announce
    assert compiling.cost == Span(1060.0, 1060.0, arb.SOURCE_BOUNDS)
    unknown = seen["unknown"]
    assert unknown.kind == arb.WAIT_LOAD and unknown.cost == Span(None, None, "none")
    assert unknown.eta_s is None and unknown.reason == "VoxPop has no figures yet for starting q"
    assert seen["held"].eta_s is None
    assert seen["held"].reason == f"{fa.SISTER_LABEL} holds the GPU lease"
    with pytest.raises(arb.GpuRefused):
        h.arbiter.announce(req(cmd="cancel"))


# ---------------------------------------------------------------------------
# §10.11.2 test 12 on the arbiter: the real guard on a ChapterStream fixture
# ---------------------------------------------------------------------------

GUARD_FIX = Path(__file__).parent / "fixtures" / "guard"
TABLES: dict[str, Any] = json.loads((GUARD_FIX / "tables.json").read_text(encoding="utf-8"))
SCENARIOS: dict[str, Any] = json.loads((GUARD_FIX / "scenarios.json").read_text(
    encoding="utf-8"))
IDENTITY = (2049, 424242)


class GuardClock:
    """The guard's five samples, 1 s apart, without waiting."""

    def __init__(self) -> None:
        self.now = 1000.0

    def monotonic(self) -> float:
        return self.now

    def time(self) -> float:
        return 1_765_000_000.0 + self.now

    def sleep(self, seconds: float) -> None:
        self.now += seconds


class Card:
    """The card as nvidia-smi.exe shows it to the guard (scripted)."""

    def __init__(self) -> None:
        self.used_mb, self.util_pct = SCENARIOS["baseline"]["used_mb"], 3

    def sample(self) -> Any:
        return gpu.WindowsSample(used_mb=self.used_mb, total_mb=32607, util_pct=self.util_pct)

    def compute_apps(self) -> Any:
        return []

    def versions(self) -> Any:
        return gpu.WindowsVersions(name="NVIDIA GeForce RTX 5090",
                                   driver_version=SCENARIOS["driver_version"],
                                   vbios_version="98.02.2E.00.01")

    def open_stream(self, interval_ms: int = 3000) -> Any:
        raise AssertionError("the guard never opens the stream")


class WslDevice:
    def read(self) -> Any:
        return gpu.GpuMemory(total_mb=32607, used_mb=4000, free_mb=28607)

    def versions(self) -> Any:
        return gpu.WslVersions(smi_version="fake", driver_version=SCENARIOS["driver_version"],
                               cuda_version="13.0")


def test_the_real_guard_on_a_chapterstream_fixture(lease_client: lease.LeaseClient,
                                                   monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError(f"a real tool was started: {args!r}")
    monkeypatch.setattr(interop, "run_powershell", refuse)
    monkeypatch.setattr(gpu, "run_helper", refuse)

    rows = TABLES["base"] + TABLES["tables"]["cs_chatterbox_pool"]
    card = Card()
    baseline = SCENARIOS["baseline"]
    real = gd.Guard(GpuReadings(device=WslDevice(), windows=card, clock=GuardClock()),
                    gd.FakeProcessScan(lambda: rows, lease_identity=IDENTITY),
                    baseline=lambda: baseline, lease_identity=IDENTITY,
                    busy=lambda: h.arbiter.busy())
    h = Harness(lease_client, guard=real, timers=OWNER_PACED,
                decisions={UNKNOWN: arb.PROCEED_UNPROVEN})
    seen: dict[str, Any] = {}

    async def waits(future: asyncio.Future[arb.GpuResult], key: str) -> None:
        await until(lambda: h.arbiter.lane.state == arb.WAITING_CARD)
        await asyncio.sleep(0.05)
        seen[key] = (h.arbiter.lane.message, future.done())

    async def main() -> None:
        nonlocal rows
        h.arbiter.start()
        # ChapterStream's Chatterbox holds 10,035 MiB: waiting_card
        card.used_mb = baseline["used_mb"] + 10035
        one = h.arbiter.submit(req("a", id="one"))
        await waits(one, "shared")
        # the owner remembers "proceed while ChapterStream's Chatterbox is loaded"
        h.decisions[CHATTERBOX] = arb.PROCEED_UNPROVEN
        h.arbiter.recheck_now()
        assert (await one).ok
        seen["card"] = h.arbiter.card_record()
        # it starts computing: activity always waits, the choice notwithstanding
        card.util_pct = 60
        two = h.arbiter.submit(req("b", model="n", switch="now", id="two"))
        await waits(two, "activity")
        card.util_pct = 3
        h.arbiter.recheck_now()
        assert (await two).ok
        # memory no app explains: unknown, proceeded once at a time, never remembered
        rows = list(TABLES["base"])
        card.used_mb = baseline["used_mb"] + 3000
        three = h.arbiter.submit(req("a", id="three", switch="now"))
        await waits(three, "unknown")
        assert h.arbiter.proceed_once()
        assert (await three).ok
        four = h.arbiter.submit(req("b", model="n", id="four", switch="now"))
        await waits(four, "unknown again")
        assert h.arbiter.proceed_once()
        assert (await four).ok
        await h.arbiter.close()

    run(main)
    h.pool.close()
    assert seen["shared"] == ("Waiting for the GPU: ChapterStream's Chatterbox has about 9.8 GB "
                              "loaded", False)
    assert seen["card"] == {"verdict": gd.SHARED, "apps": [CHATTERBOX], "foreign_mb": 10035,
                            "proceed_while_loaded": {CHATTERBOX: None},
                            "used_unproven": [CHATTERBOX]}
    assert seen["activity"] == ("Waiting for the GPU: ChapterStream's Chatterbox is computing "
                                "on it", False)
    assert seen["unknown"] == ("Waiting for the GPU: another app has about 2.9 GB loaded", False)
    assert seen["unknown again"] == seen["unknown"]
    verdicts = [(s["request_id"], s["guard_verdict"], s["proceeded_unproven"])
                for s in h.sections if s["guard"]]
    assert verdicts == [
        ("one", gd.SHARED, []), ("one", arb.GUARD_PROCEEDED_UNPROVEN, [CHATTERBOX]),
        ("two", gd.SHARED, []), ("two", arb.GUARD_PROCEEDED_UNPROVEN, [CHATTERBOX]),
        ("three", gd.SHARED, []), ("three", arb.GUARD_PROCEEDED_UNPROVEN, [UNKNOWN]),
        ("four", gd.SHARED, []), ("four", arb.GUARD_PROCEEDED_UNPROVEN, [UNKNOWN])]
    assert len(h.card_notices()) == 4               # one per episode
    assert h.pool.own() == ["one", "two", "three", "four"] and h.pool.violations == []
