"""The arbiter, the host pool and the incident procedure wired together, on fake hosts (SPEC
§10.5.4 end to end, §10.9.2 wired to the pool, §10.11.2 tests 13 and 14).

Real ``gpu_worker --fake`` hosts (Chatterbox and the GPU ``nq`` host) run on the test's temporary
lease directory. The GPU side is ``host_pool.wire_gpu``: the real ``GpuArbiter``, ``HostPool``,
``IncidentProcedure`` with ``ArbiterCanary``, ``SleepWatch`` and the engine's ``EngineLease``,
with the real settle (``VramSettle`` over the fake device that the fake hosts' reservations fill)
and a guard stub that always says clear. Engine-side timers run at ``SCALE``; the hosts keep their
default bounds.

Every test checks the section ledger (§9.6.4): no two processes are ever inside a section at
once, and every process is inside one only while VoxPop holds the GPU lease (each lease section
the engine held is recorded at its release, with its start).

- Tier 1 switches, priorities and a transcription across both hosts: at most one host process.
- A ``cuda`` fault in ``tts.generate`` walks §10.9.2 in order: the failing section's lease held
  through the reap and the settle, the item requeued, the lease released for the back-off, the
  canary (its own ``canary`` section) in a fresh host before the next work, then the work.
- §10.11.2 test 13: suspend stops dispatch (the command in flight finishes); resume tears the
  host down under the engine's own lease, settles, and runs the canary before the next command.
- §10.11.2 test 14: a cancel during a lease wait ends it within 1.1 s and deletes the waiter
  note; a cancel in a section releases the lease only after the host's ``cancelled``.
- A command past its timeout makes the lane ``hung`` (nothing else is dispatched), the host gets
  SIGUSR1 only, and its late answer ends the ``hung`` record ``recovered_by_itself``.
- §8.7.3: ``voice_unknown`` sends the request's ``voice.prepare``, then the generation once more
  under a fresh ``req_id``; a second ``voice_unknown`` is ``internal``; the canary in a fresh host
  prepares the trigger's voice the same way.
"""
from __future__ import annotations

import asyncio
import fcntl
import json
import os
import signal
import time
from collections.abc import Awaitable, Callable, Iterator
from typing import Any

import pytest

from voxpop_engine import arbiter as arb
from voxpop_engine import evidence as ev
from voxpop_engine import fake_device as fd
from voxpop_engine import host_pool as HP
from voxpop_engine import incidents as inc
from voxpop_engine import lease as ls
from voxpop_engine import worker_client as WC
from voxpop_engine.arbiter import GpuRequest, GpuResult
from voxpop_engine.config import Paths

from test_arbiter import StubGuard
from test_gpu_worker_fake import _real_lease_guard  # noqa: F401  (autouse: the real lease is guarded)
from test_host_pool import EN, TEXT, V3, Sampler, SignalSpy, alive, gen, until

SCALE = 0.1            # the engine's GPU-safety timers (§9.6.5): back-off 3 s, settle 0.2-12 s
W1 = "w_1"


# ---------------------------------------------------------------------------
# Fixtures and the test's engine
# ---------------------------------------------------------------------------

@pytest.fixture(autouse=True)
def _clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Hosts get the default fake pace and bounds; the workers' ``code_sha256`` is taken afresh
    (other work may edit worker code meanwhile)."""
    for name in ("VOXPOP_FAKE_TIME_SCALE", "VOXPOP_FAKE_SEC_PER_SEC", "VOXPOP_FAKE_CRASH_AT",
                 "CUDA_VISIBLE_DEVICES"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(WC, "_code_sha256", None)


@pytest.fixture
def lease(paths: Paths) -> ls.LeaseClient:
    assert paths.lease_dir is not None
    client = ls.LeaseClient(paths.lease_dir, fake=True)
    client.run_checks()
    return client


@pytest.fixture(autouse=True)
def _no_leftover_hosts(paths: Paths) -> Iterator[None]:
    """Every host a test starts is gone when it ends (§9.1 rule 6)."""
    yield
    left = Sampler(paths.app_home).scan()
    assert left == [], f"host processes left running: {left}"


Hold = tuple[float, float, str, "str | None"]      # started, released (monotonic s), purpose, host


class Rig:
    """``wire_gpu`` over fake hosts, with recorders on the lease, the pool and the settle."""

    def __init__(self, paths: Paths, lease: ls.LeaseClient, monkeypatch: pytest.MonkeyPatch,
                 *, scale: float = SCALE) -> None:
        self.paths, self.lease = paths, lease
        self.lines: list[str] = []
        self.lanes: list[dict[str, Any]] = []
        self.lease_events: list[dict[str, Any]] = []
        self.sections: list[dict[str, Any]] = []
        self.notices: list[dict[str, Any]] = []
        self.published: list[dict[str, Any]] = []
        self.holds: list[Hold] = []
        self.reaps: list[tuple[str, int | None, float, str | None]] = []
        self.stops: list[tuple[str, str | None, int | None]] = []
        self.settles: list[tuple[str, str | None, int | None]] = []
        self.outcomes: list[tuple[str, str, float]] = []
        self.force: dict[str, list[arb.Outcome]] = {}     # req_id -> answers sent instead
        self.device_reads = 0

        real_release = lease.release

        def release(fd_: int) -> float:
            section = lease.section
            held = real_release(fd_)
            if section is not None:
                self.holds.append((section.started, time.monotonic(), section.purpose,
                                   section.host))
            return held

        monkeypatch.setattr(lease, "release", release)
        self.items = inc.MemoryWorkItems()
        self.board = ev.NoticeBoard(publish=lambda topic, payload: self.published.append(payload))
        self.notes = ev.IncidentNotes(paths.app_home / "logs", notices=self.board)
        self.history = inc.DeviceHistory()
        self.device = self.history.watch(fd.FakeDeviceMemory(paths.app_home))
        vram = inc.VramSettle(self.device, history=self.history, scale=scale)

        async def settle(subject: Any) -> inc.SettleResult:
            section = lease.section
            self.settles.append((str(subject.id), None if section is None else section.purpose,
                                 None if section is None else section.fd))
            return await vram(subject)

        self.guard = StubGuard(lease)
        self.stack = HP.wire_gpu(
            paths, lease=lease, guard=self.guard, admit=lambda step: None, settle=settle,
            items=self.items, notes=self.notes, fake=True, scale=scale,
            on_lane=self.lanes.append, on_lease_event=self.lease_events.append,
            on_section=self.sections.append, on_notice=self.notices.append,
            last_user_action=time.time, log_line=self.lines.append, canary_poll_s=0.02)
        self.arbiter, self.pool, self.proc = self.stack.arbiter, self.stack.pool, \
            self.stack.procedure
        pool = self.pool
        real_reap, real_stop, real_send = pool.reap, pool.send_stop, pool._send

        async def reap(host: str) -> inc.HostReaped:
            pid = (pool.host_info(host) or {}).get("pid")
            out = await real_reap(host)
            section = lease.section
            self.reaps.append((host, pid, time.monotonic(),
                               None if section is None else section.purpose))
            return out

        async def send_stop(host: str) -> bool:
            section = lease.section
            self.stops.append((host, None if section is None else section.purpose,
                               None if section is None else section.fd))
            return await real_stop(host)

        async def send(proxy: HP.PoolHostClient, req_id: str, command: Any) -> arb.Outcome:
            forced = self.force.get(req_id)
            if forced:                                    # the host's answer, scripted
                outcome = forced.pop(0)
            else:
                outcome = await real_send(proxy, req_id, command)
            self.outcomes.append((req_id, outcome.kind, time.monotonic()))
            return outcome

        monkeypatch.setattr(pool, "reap", reap)
        monkeypatch.setattr(pool, "send_stop", send_stop)
        monkeypatch.setattr(pool, "_send", send)
        self.sampler = Sampler(paths.app_home)

    # -- running ---------------------------------------------------------------------------------

    def run(self, main: Callable[[], Awaitable[Any]], timeout: float = 240) -> Any:
        async def go() -> Any:
            self.stack.start()
            self.sampler.start()
            reader = asyncio.ensure_future(self._read_device())
            try:
                return await asyncio.wait_for(main(), timeout)
            finally:
                reader.cancel()
                await self.sampler.stop()
                await self.close()
        return asyncio.run(go())

    async def _read_device(self) -> None:
        """The engine's rolling reading (§10.10.2), which gives settle its ``before_mb``."""
        while True:
            await asyncio.to_thread(self.device.read)
            self.device_reads += 1
            await asyncio.sleep(0.05)

    async def close(self) -> None:
        try:
            await asyncio.wait_for(self.stack.close(), 90)
        except Exception:  # noqa: BLE001 - cleanup goes on
            pass
        clients = [e.client for e in self.pool._hosts.values()]
        for client in clients:
            pid = client.pid
            if pid is None:
                continue
            try:
                os.kill(pid, signal.SIGKILL)        # only a host this test started
            except ProcessLookupError:
                pass
            await until(lambda: client.pid is None, 10, raise_=False)
        section = self.lease.section
        if section is not None:
            self.lease.release(section.fd)
        for entry in self.pool._hosts.values():
            if entry.fd is not None:
                try:
                    os.close(entry.fd)
                except OSError:
                    pass
                entry.fd = None
        for fd_ in self.pool._retired:
            try:
                os.close(fd_)
            except OSError:
                pass
        self.stack.lease.close()

    # -- requests --------------------------------------------------------------------------------

    def tts(self, rid: str, *, text: str = "Hi.", priority: str = arb.PRODUCTION,
            **kw: Any) -> GpuRequest:
        fields = {k: kw.pop(k) for k in ("fault",) if k in kw}
        return GpuRequest(id=rid, host="chatterbox", command=gen(self.paths, rid, text=text,
                                                                 **fields),
                          priority=priority, **kw)

    # -- what happened ---------------------------------------------------------------------------

    def ledger(self) -> list[fd.LedgerEntry]:
        path = fd.ledger_path(self.paths.app_home)
        return fd.parse_ledger(path.read_text()) if path.exists() else []

    def check_ledger(self, crashed: dict[int, int] | None = None) -> list[fd.LedgerEntry]:
        """No two processes inside a section at once, and each inside one only while VoxPop
        held the lease (§9.6.4, PLAN §6 Rule 1). A crashed process's open section ends at its
        reap."""
        entries = self.ledger()
        assert fd.replay_ledger(entries, crashed=crashed) == []
        spans = [(int(a * 1e9), int(b * 1e9)) for a, b, _, _ in self.holds]

        def covered(start: int, end: int) -> bool:
            return any(a <= start and end <= b for a, b in spans)

        inside: dict[int, fd.LedgerEntry] = {}
        for e in entries:
            if e.kind == "enter":
                inside[e.pid] = e
                continue
            start = inside.pop(e.pid)
            assert covered(start.ns, e.ns), f"{start} .. {e} outside every lease section"
        for pid, e in inside.items():
            assert crashed is not None and pid in crashed, f"{e} never left its section"
            assert covered(e.ns, crashed[pid]), f"{e} outside every lease section"
        return entries

    def info(self, host: str) -> dict[str, Any]:
        info = self.pool.host_info(host)
        assert info is not None, host
        return info

    def pids_of(self, req_id: str) -> set[int]:
        return {e.pid for e in self.ledger() if e.req_id == req_id}

    def first(self, req_id: str, kind: str = "enter") -> int:
        return next(e.ns for e in self.ledger() if e.req_id == req_id and e.kind == kind)

    def canary_ids(self) -> list[str]:
        return [s["request_id"] for s in self.sections
                if s.get("priority") == arb.RECOVERY and s.get("req_id") == s.get("request_id")]

    def purposes(self) -> list[str]:
        return [p for _, _, p, _ in self.holds]


def probe_locked(lease: ls.LeaseClient) -> bool:
    """The lease file is locked by someone (a probe OFD's ``LOCK_NB`` fails)."""
    probe = os.open(lease.lock_path, os.O_RDWR | os.O_CLOEXEC)
    try:
        fcntl.flock(probe, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        return True
    else:
        fcntl.flock(probe, fcntl.LOCK_UN)
        return False
    finally:
        os.close(probe)


def hold_lease(lease: ls.LeaseClient) -> int:
    """Another app holds the lease: an OFD of its own, locked, with no notes."""
    fd_ = os.open(lease.lock_path, os.O_RDWR | os.O_CLOEXEC)
    fcntl.flock(fd_, fcntl.LOCK_EX)
    return fd_


def let_go(fd_: int) -> None:
    fcntl.flock(fd_, fcntl.LOCK_UN)
    os.close(fd_)


def subsequence(items: list[Any], wanted: list[Any]) -> bool:
    it = iter(items)
    return all(any(x == w for x in it) for w in wanted)


# ---------------------------------------------------------------------------
# §10.5.4 end to end: one process in a section at a time, across switches
# ---------------------------------------------------------------------------

def test_the_ledger_never_shows_two_processes_in_a_section(
        paths: Paths, lease: ls.LeaseClient, monkeypatch: pytest.MonkeyPatch) -> None:
    rig = Rig(paths, lease, monkeypatch)
    results: dict[str, GpuResult] = {}

    async def main() -> None:
        a = rig.arbiter
        first = await a.run(rig.tts("a1", priority=arb.INTERACTIVE))
        assert first.ok, first
        wav = first.outcome.event and first.outcome.event.get("out_wav")
        assert isinstance(wav, str) and os.path.exists(wav)
        switch = await a.run(GpuRequest(id="n1", host="nq", priority=arb.INTERACTIVE,
                                        command={"cmd": "load", "model_key": V3},
                                        switch=arb.SWITCH_NOW))
        assert switch.ok, switch
        # Slowed (the fake ASR takes ~20 ms at the default pace), so the burst queues behind it.
        heard = a.submit(GpuRequest(
            id="n2", host="nq", priority=arb.PRODUCTION, switch=arb.SWITCH_NOW,
            command={"cmd": "asr.transcribe", "model_key": V3, "audio": wav, "language": "en",
                     "out_json": str(paths.tmp_dir / "n2.json"),
                     "fault": [{"name": "asr_slow", "value": 60}]}))
        await until(lambda: a.in_flight is not None or heard.done(), 30, "n2 in flight")
        assert not heard.done(), heard.result().outcome
        # Queued behind it, in every class: back to Chatterbox (a switch), then its warm work.
        burst = [a.submit(rig.tts(f"b{i}", priority=p, switch=arb.SWITCH_NOW))
                 for i, p in enumerate((arb.BACKGROUND, arb.PRODUCTION, arb.INTERACTIVE,
                                        arb.PRODUCTION))]
        for future in [heard, *burst]:
            result = await future
            results[result.request.id] = result

    rig.run(main)
    assert all(r.ok for r in results.values()), results
    entries = rig.check_ledger()
    assert rig.sampler.max == 1 and rig.sampler.hosts() == {"chatterbox", "nq"}
    own = [e.req_id for e in entries if e.kind == "enter" and not e.req_id.startswith("arb:")
           and e.req_id != "teardown"]
    assert own[:3] == ["a1", "n1", "n2"]
    assert own[3:] == ["b2", "b1", "b3", "b0"]        # interactive, production by age, background
    assert len({e.pid for e in entries}) >= 3          # Chatterbox, nq, Chatterbox again
    teardowns = [s for s in rig.sections if s.get("cmd") == "teardown"]
    assert [(s["host"], s["reason"], s["outcome"]) for s in teardowns] == [
        ("chatterbox", HP.SWITCH, "done"), ("nq", HP.SWITCH, "done"),
        ("chatterbox", HP.QUIT, "done")]                 # the last at the stack's close
    assert all(s["settle"]["result"] == inc.SETTLED for s in teardowns)
    assert all(c["held"] for c in rig.guard.calls) and rig.guard.triggers() == ["context"] * 3
    assert rig.proc.records == [] and lease.section is None
    assert rig.arbiter.lane.state == arb.IDLE


# ---------------------------------------------------------------------------
# §10.9.2 wired to the pool: a `cuda` fault walks the incident procedure
# ---------------------------------------------------------------------------

def test_a_cuda_fault_walks_the_incident_procedure_through_the_pool(
        paths: Paths, lease: ls.LeaseClient, monkeypatch: pytest.MonkeyPatch) -> None:
    rig = Rig(paths, lease, monkeypatch)
    rig.items.add(W1, text="Chapter one, line one.", engine_key="chatterbox")
    seen: dict[str, Any] = {}

    async def main() -> None:
        a = rig.arbiter
        assert (await a.run(rig.tts("warm"))).ok
        seen["pid"] = rig.info("chatterbox")["pid"]
        boom = await a.run(rig.tts("boom", text=TEXT, work_item_id=W1,
                                   fault=[{"name": "cuda"}]))
        seen["boom"] = boom
        await until(lambda: rig.proc.phase == inc.PHASE_BACKOFF, 10, "the back-off")
        seen["backoff"] = (lease.section, a.lane.state, a.lane.canary_pending,
                           rig.pool.current(), list(rig.pool.gpu_hosts()))
        # The scheduler resubmits the requeued item, and other work arrives.
        retry = a.submit(rig.tts("retry", work_item_id=W1))
        later = a.submit(rig.tts("later", priority=arb.INTERACTIVE))
        await asyncio.sleep(0.5)
        seen["held back"] = (retry.done(), later.done(), rig.pids_of("retry"))
        seen["retry"], seen["later"] = await retry, await later
        await until(lambda: rig.proc.phase == inc.PHASE_IDLE, 10, "the end of the recovery")
        seen["end"] = a.lane.as_status()

    rig.run(main)
    boom = seen["boom"]
    assert boom.outcome.incident and boom.outcome.code in ("cuda", "exited"), boom
    assert seen["retry"].ok and seen["later"].ok
    assert seen["held back"] == (False, False, set())
    section, state, canary_pending, current, hosts = seen["backoff"]
    assert section is None and state == arb.RECOVERING and canary_pending
    assert current is None and hosts == []                # every host stopped and reaped

    [record] = rig.proc.records
    assert (record.kind, record.device_incident, record.host) == \
        (inc.CUDA_ERROR, True, "chatterbox")
    assert [s for s in record.steps if s != "host_stop_sent"] == [
        "admission_stopped", "host_reaped", "settle", "requeued", "breaker", "backoff",
        "canary", "resumed"]
    assert record.outcome == inc.RECOVERED and record.requeued == [W1]
    assert record.settle is not None and record.settle.result == inc.SETTLED
    assert record.canary is not None and record.canary.passed
    assert rig.items.items[W1].status == "queued" and rig.items.items[W1].infra_incidents == 1
    note = json.loads((rig.notes.dir / record.id / ev.INCIDENT_FILE).read_text())
    assert note["outcome"] == "recovered" and note["error"]["code"] == "cuda"
    assert (rig.notes.dir / record.id / "canary.flac").exists()
    assert [w["work_item_id"] for w in note["in_flight"]] == [W1]

    # Steps 1-6 ran under the failing section's lease; the back-off released it.
    [(host, pid, reaped_at, purpose)] = rig.reaps
    assert (host, pid, purpose) == ("chatterbox", seen["pid"], "tts.generate")
    assert [(s, p) for s, p, _ in rig.settles if not s.startswith("stop.quit.")] == \
        [(record.id, "tts.generate")]
    assert all(p == "tts.generate" for _, p, _ in rig.stops)
    # The canary ran first, in its own section, in a fresh host; then the work.
    [canary] = rig.canary_ids()
    assert "canary" in rig.purposes()
    assert rig.pids_of(canary) and rig.pids_of(canary).isdisjoint({seen["pid"]})
    assert rig.first(canary, "exit") < rig.first("later") < rig.first("retry")
    assert rig.pids_of("retry") == rig.pids_of(canary)
    assert seen["end"]["state"] != arb.RECOVERING and seen["end"]["canary_pending"] is False
    assert rig.proc.breakers.commands_since_restart == 3     # the canary, then the two
    rig.check_ledger(crashed={seen["pid"]: int(reaped_at * 1e9)})


# ---------------------------------------------------------------------------
# §10.11.2 test 13: suspend, then resume
# ---------------------------------------------------------------------------

def test_13_suspend_stops_dispatch_and_resume_tears_down_then_runs_the_canary_first(
        paths: Paths, lease: ls.LeaseClient, monkeypatch: pytest.MonkeyPatch) -> None:
    rig = Rig(paths, lease, monkeypatch)
    seen: dict[str, Any] = {}

    async def main() -> None:
        a, watch = rig.arbiter, rig.stack.sleep
        assert (await a.run(rig.tts("warm"))).ok
        pid = seen["pid"] = rig.info("chatterbox")["pid"]
        seen["host_fd"] = rig.info("chatterbox")["fd"]
        running = a.submit(rig.tts("running", text=TEXT))
        await until(lambda: a.in_flight is not None and a.in_flight.request_id == "running",
                    30, "running in flight")
        watch.suspend()                                   # Windows suspends
        seen["suspended"] = a.lane.as_status()
        queued = a.submit(rig.tts("queued"))
        seen["running"] = await running                   # the command in flight finishes
        await asyncio.sleep(0.5)
        seen["during"] = (queued.done(), rig.pids_of("queued"), a.lane.as_status(), alive(pid))
        assert watch.resume("launcher") is True           # Windows resumes
        await watch.wait()
        seen["engine_fd"] = rig.stack.lease._fd          # its own OFD (closed at the end)
        seen["queued"] = await queued
        await until(lambda: not a.lane.canary_pending and a.lane.state != arb.RECOVERING, 10,
                    "the canary's end")

    rig.run(main)
    pid = seen["pid"]
    assert seen["suspended"]["state"] == arb.PAUSED or seen["suspended"]["pause_reason"] == \
        inc.SUSPEND_REASON
    assert seen["suspended"]["pause_reason"] == inc.SUSPEND_REASON
    assert seen["running"].ok
    done, pids, lane, still = seen["during"]
    assert (done, pids, lane["state"], lane["pause_reason"], still) == \
        (False, set(), arb.PAUSED, inc.SUSPEND_REASON, True)
    assert seen["queued"].ok
    assert rig.stack.sleep.resumes == [{"source": "launcher", "at": pytest.approx(
        rig.stack.sleep.resumes[0]["at"]), "outcome": "canary_pending"}]
    # The resume tore the host down under the engine's own lease, then settled it.
    engine_fd = seen["engine_fd"]
    assert isinstance(engine_fd, int) and engine_fd != seen["host_fd"]     # not the host's OFD
    [(host, purpose, fd_)] = rig.stops
    assert (host, purpose, fd_) == ("chatterbox", "teardown", engine_fd)
    [(reaped, reaped_pid, _, held)] = rig.reaps
    assert (reaped, reaped_pid, held) == ("chatterbox", pid, "teardown")
    assert [(s, p, f) for s, p, f in rig.settles if not s.startswith("stop.quit.")] == [
        ("stop.sleep", "teardown", engine_fd)]
    assert rig.stack.lease._fd is None                    # closed at the stack's close
    assert not alive(pid)
    # The canary ran before the next command, in a fresh host.
    [canary] = rig.canary_ids()
    assert rig.first(canary, "exit") < rig.first("queued")
    assert pid not in rig.pids_of(canary) and rig.pids_of("queued") == rig.pids_of(canary)
    messages = [lane["message"] for lane in rig.lanes if lane["state"] == arb.RECOVERING]
    assert inc.SLEEP_CANARY_MESSAGE in messages
    assert rig.proc.records == [] and rig.stack.lease.takes == 1
    assert rig.proc.breakers.commands_since_restart == 2      # the canary, then "queued"
    rig.check_ledger()


# ---------------------------------------------------------------------------
# §10.11.2 test 14: cancel during a lease wait, and during a section
# ---------------------------------------------------------------------------

def test_14_cancel_ends_a_lease_wait_within_1_1_s_and_a_section_only_after_cancelled(
        paths: Paths, lease: ls.LeaseClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("VOXPOP_FAKE_SEC_PER_SEC", "1.0")       # generation in real time
    rig = Rig(paths, lease, monkeypatch)
    waiter = ls.waiter_note_path(lease.directory)
    seen: dict[str, Any] = {}

    async def main() -> None:
        a = rig.arbiter
        other = hold_lease(lease)                         # another app holds the lease
        try:
            waiting = a.submit(rig.tts("w1"))
            await until(lambda: waiter.exists() and a.lane.state == arb.WAITING_LEASE, 30,
                        "the lease wait")
            started = time.monotonic()
            assert a.cancel("w1") is True
            seen["wait"] = await asyncio.wait_for(waiting, 5)
            await until(lambda: not waiter.exists(), 1.1, "the waiter note deleted")
            seen["wait_s"] = time.monotonic() - started
            seen["after_wait"] = (a.lane.state, lease.section, rig.pids_of("w1"))
        finally:
            let_go(other)

        long = a.submit(rig.tts("long", text=TEXT * 3))
        await until(lambda: rig.pids_of("long"), 60, "the host inside its section")
        a.cancel("long")
        seen["right_after"] = (lease.section is not None, probe_locked(lease))
        seen["long"] = await asyncio.wait_for(long, 60)
        seen["next"] = await a.run(rig.tts("next"))

    rig.run(main)
    wait = seen["wait"]
    assert (wait.outcome.kind, wait.cancelled_at) == ("cancelled", "lease_wait")
    assert seen["wait_s"] <= 1.1
    state, section, pids = seen["after_wait"]
    assert state != arb.WAITING_LEASE and section is None and pids == set()
    assert seen["right_after"] == (True, True)            # still held after the cancel
    long = seen["long"]
    assert (long.outcome.kind, long.cancelled_at) == ("cancelled", "section"), long
    [(_, kind, answered_at)] = [o for o in rig.outcomes if o[0] == "long"]
    assert kind == "cancelled"
    [(begun, released, purpose, host)] = [h for h in rig.holds if h[2] == "tts.generate"
                                          and h[0] <= rig.first("long") / 1e9 <= h[1]]
    assert (purpose, host) == ("tts.generate", "chatterbox")
    assert answered_at <= released                        # released only after `cancelled`
    assert rig.first("long", "exit") / 1e9 <= released
    events = [(e["req_id"], e["state"]) for e in rig.lease_events if e["req_id"] == "long"]
    assert events == [("long", "acquired"), ("long", "released")]
    assert seen["next"].ok
    rig.check_ledger()


# ---------------------------------------------------------------------------
# §10.4.2 wired: a hung command stops the lane until it answers
# ---------------------------------------------------------------------------

def test_a_hung_command_stops_the_lane_and_its_late_answer_ends_the_hung_record(
        paths: Paths, lease: ls.LeaseClient, monkeypatch: pytest.MonkeyPatch) -> None:
    spy = SignalSpy(monkeypatch)
    rig = Rig(paths, lease, monkeypatch)
    seen: dict[str, Any] = {}

    async def main() -> None:
        a = rig.arbiter
        assert (await a.run(rig.tts("warm"))).ok
        seen["pid"] = rig.info("chatterbox")["pid"]
        # Blocks 5 s inside its section, past the 3 s timeout (30 s floor x SCALE), then answers.
        slow = a.submit(rig.tts("slow", fault=[{"name": "hang", "value": 5.0}]))
        await until(lambda: a.lane.state == arb.HUNG, 30, "the hung lane")
        seen["hung"] = (a.lane.as_status(), a.hosts_hung, dict(rig.stack.hung))
        after = a.submit(rig.tts("after", priority=arb.INTERACTIVE))
        await asyncio.sleep(0.3)
        seen["held"] = (after.done(), rig.pids_of("after"))
        seen["slow"], seen["after"] = await slow, await after

    rig.run(main)
    lane, hosts_hung, records = seen["hung"]
    assert lane["state"] == arb.HUNG and hosts_hung == ("chatterbox",)
    assert seen["held"] == (False, set())
    assert seen["slow"].ok and seen["slow"].overrun_s is not None and seen["after"].ok
    assert rig.first("slow", "exit") < rig.first("after")
    assert spy.to(seen["pid"]) == ["SIGUSR1"]             # nothing but the stacks
    [record] = rig.proc.records
    assert (record.kind, record.device_incident, record.outcome, record.host) == \
        (inc.HUNG, False, inc.RECOVERED_BY_ITSELF, "chatterbox")
    assert records == {"chatterbox": record} and rig.stack.hung == {}
    assert (rig.notes.dir / record.id / "host-stderr.txt").exists()
    assert rig.arbiter.hosts_hung == () and rig.arbiter.lane.state != arb.HUNG
    rig.check_ledger()


# ---------------------------------------------------------------------------
# §8.7.3 wired: `voice_unknown` prepares the voice, then the generation runs once more
# ---------------------------------------------------------------------------

VOICE = "v_1:0123456789abcdef"


def test_voice_unknown_prepares_the_voice_then_retries_once_and_the_canary_does_too(
        paths: Paths, lease: ls.LeaseClient, monkeypatch: pytest.MonkeyPatch) -> None:
    rig = Rig(paths, lease, monkeypatch)
    rig.items.add(W1, text="Chapter one, line one.", engine_key="chatterbox")
    seen: dict[str, Any] = {}
    lost = arb.Outcome("error", code="voice_unknown", message="voice not prepared (scripted)")

    async def main() -> None:
        a = rig.arbiter
        warm = await a.run(rig.tts("warm"))
        ref = str(paths.tmp_dir / "ref.wav")
        os.replace(str((warm.outcome.event or {})["out_wav"]), ref)
        prepare = {"cmd": "voice.prepare", "model_key": EN, "voice_key": VOICE,
                   "ref_audio": [ref]}

        def voiced(rid: str, **kw: Any) -> GpuRequest:
            fields = {k: kw.pop(k) for k in ("text", "fault") if k in kw}
            return GpuRequest(id=rid, host="chatterbox", priority=arb.PRODUCTION,
                              command=gen(paths, rid, voice_key=VOICE, **fields),
                              prepare=prepare, **kw)

        seen["pid"] = rig.info("chatterbox")["pid"]
        seen["v1"] = await a.run(voiced("v1"))           # the host's cache is empty
        assert seen["v1"].ok, seen["v1"].outcome
        seen["v2"] = await a.run(voiced("v2"))           # held now: straight through
        seen["bare"] = await a.run(GpuRequest(           # no prepare: the error stands
            id="bare", host="chatterbox", priority=arb.PRODUCTION,
            command=gen(paths, "bare", voice_key="v_2:0123456789abcdef")))
        rig.force["twice"] = [lost]                      # lost again right after its prepare
        rig.force["twice.r2"] = [lost]                   # (the retry's own req_id, §1.2.3)
        seen["twice"] = await a.run(voiced("twice"))
        # A device incident: the canary runs in a fresh host, in the next request's voice.
        boom = await a.run(voiced("boom", text=TEXT, work_item_id=W1, fault=[{"name": "cuda"}]))
        assert boom.outcome.incident, boom
        await until(lambda: rig.proc.phase == inc.PHASE_BACKOFF, 10, "the back-off")
        retry = a.submit(voiced("retry", work_item_id=W1))
        await until(lambda: retry.done() or rig.proc.phase == inc.PHASE_PAUSED, 60, "the retry")
        assert rig.proc.phase != inc.PHASE_PAUSED, [(r.kind, r.canary) for r in rig.proc.records]
        seen["retry"] = await retry
        await until(lambda: rig.proc.phase == inc.PHASE_IDLE, 10, "the end of the recovery")

    rig.run(main)
    by_request: dict[str, list[tuple[str, str, str | None]]] = {}
    for s in rig.sections:
        if "request_id" in s:
            by_request.setdefault(s["request_id"], []).append(
                (s["cmd"], s["outcome"], s["code"]))
    prepare_step = ("voice.prepare", "done", None)
    assert seen["v1"].ok and by_request["v1"] == [
        ("tts.generate", "error", "voice_unknown"), prepare_step, ("tts.generate", "done", None)]
    first, prep, again = [s["req_id"] for s in rig.sections if s.get("request_id") == "v1"]
    assert (first, again) == ("v1", "v1.r2") and prep.startswith(arb.LIFECYCLE_PREFIX)
    assert seen["v2"].ok and by_request["v2"] == [("tts.generate", "done", None)]
    bare = seen["bare"]
    assert (bare.outcome.kind, bare.outcome.code) == ("error", "voice_unknown")
    twice = seen["twice"]
    assert (twice.outcome.kind, twice.outcome.code, twice.cmd) == \
        ("error", "internal", "tts.generate")
    assert by_request["twice"] == [("tts.generate", "error", "voice_unknown"), prepare_step,
                                   ("tts.generate", "error", "voice_unknown")]
    # The canary: a fresh host (its load), its voice prepared after `voice_unknown`, then it passes.
    [record] = rig.proc.records
    assert record.outcome == inc.RECOVERED and record.canary is not None and record.canary.passed
    [canary] = [rid for rid in by_request if rid.startswith("canary.")]
    assert by_request[canary] == [("load", "done", None),
                                  ("tts.generate", "error", "voice_unknown"), prepare_step,
                                  ("tts.generate", "done", None)]
    purposes = [p for _, _, p, _ in rig.holds]
    assert subsequence(purposes, ["load", "canary", "voice.prepare", "canary", "tts.generate"])
    canary_pids = rig.pids_of(canary) | rig.pids_of(f"{canary}.r2")
    assert canary_pids and seen["pid"] not in canary_pids
    assert rig.pids_of("v1") == set() and rig.pids_of("v1.r2") == {seen["pid"]}
    assert seen["retry"].ok and by_request["retry"] == [("tts.generate", "done", None)]
    rig.check_ledger(crashed={pid: int(t * 1e9) for _, pid, t, _ in rig.reaps if pid})


def test_prepare_goes_only_with_a_voiced_generation_of_the_same_model_and_voice(
        paths: Paths) -> None:
    prepare = {"cmd": "voice.prepare", "model_key": EN, "voice_key": VOICE,
               "ref_audio": ["/tmp/ref.wav"]}

    def req(command: dict[str, Any], prep: Any) -> GpuRequest:
        return GpuRequest(id="r1", host="chatterbox", command=command, priority=arb.PRODUCTION,
                          prepare=prep)

    arb.check_request(req(gen(paths, "r1", voice_key=VOICE), prepare))
    for command, prep in [
            (gen(paths, "r1"), prepare),                                  # no voice named
            (gen(paths, "r1", voice_key="v_2:0123456789abcdef"), prepare),  # another voice
            (gen(paths, "r1", voice_key=VOICE), {**prepare, "model_key": "chatterbox-mtl-v2"}),
            (gen(paths, "r1", voice_key=VOICE), {**prepare, "req_id": "x"}),
            (gen(paths, "r1", voice_key=VOICE), {**prepare, "cmd": "load"}),
            ({"cmd": "load", "model_key": EN}, prepare)]:
        with pytest.raises(arb.GpuRefused) as refused:
            arb.check_request(req(command, prep))
        assert refused.value.code == "bad_request"
    # The canary carries the trigger's prepare (its faults dropped), or the trigger itself.
    trigger = req(gen(paths, "r1", voice_key=VOICE), {**prepare, "fault": [{"name": "cuda"}]})
    canary = inc.canary_request(trigger, out_dir=paths.tmp_dir)
    assert canary.prepare == prepare and canary.command["voice_key"] == VOICE
    arb.check_request(canary)
    own = GpuRequest(id="p1", host="chatterbox", command=prepare, priority=arb.PRODUCTION)
    assert inc.canary_request(own, out_dir=paths.tmp_dir).prepare == prepare
    plain = req(gen(paths, "r1"), None)
    assert inc.canary_request(plain, out_dir=paths.tmp_dir).prepare is None
