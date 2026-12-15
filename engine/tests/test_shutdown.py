"""§4.6 steps 1-6: the drain, the hung phase, hosts stopped under the engine's hold, close and
``VP_EXIT`` (§10.4.7, §3.8 rows 3-4, §4.14).

The drain's logic runs in-process against stand-ins for the arbiter, the pool and the stack (a
real ``sleep`` process plays a host that must never be signalled). The three shutdown paths
(admin route, stdin EOF, SIGTERM) and a closed stdout run on live fake engines (8691-8693).
"""
from __future__ import annotations

import asyncio
import json
import os
import signal
import subprocess
import time
import urllib.request
from types import SimpleNamespace
from typing import Any

import pytest

from voxpop_engine import __main__ as m
from voxpop_engine.arbiter import InFlight
from voxpop_engine.host_pool import HungHost

from tests.helpers.live_engine import ENGINE_DIR, SECRET, LiveEngine


# -- stand-ins ----------------------------------------------------------------------------------

class Arbiter:
    def __init__(self) -> None:
        self.in_flight: InFlight | None = None
        self.hung_hosts: dict[str, HungHost] = {}
        self.paused: list[str] = []
        self.closed = False

    @property
    def hosts_hung(self) -> tuple[str, ...]:
        return tuple(self.hung_hosts)

    def pause(self, reason: str) -> None:
        self.paused.append(reason)

    async def close(self) -> None:
        self.closed = True


class Pool:
    def __init__(self, arbiter: Arbiter) -> None:
        self.arbiter = arbiter
        self.closing = 0.0
        self.left: list[dict[str, Any]] = []
        self.closed = False
        self.wedge: str | None = None

    def hung(self, host: str) -> HungHost | None:
        return self.arbiter.hung_hosts.get(host)

    def wedged(self) -> str | None:
        return self.wedge

    def gpu_hosts(self) -> list[str]:
        return []

    async def close(self) -> list[dict[str, Any]]:
        await asyncio.sleep(self.closing)
        self.closed = True
        return list(self.left)


class _Closer:
    async def close(self) -> None:
        pass


def make(closing: float = 0.0) -> tuple[Any, Arbiter, Pool]:
    arbiter = Arbiter()
    pool = Pool(arbiter)
    pool.closing = closing
    lease = SimpleNamespace(close=lambda: None)

    class Stack:
        sleep = procedure = _Closer()

        async def close(self) -> list[dict[str, Any]]:
            await arbiter.close()
            return await pool.close()

    stack = Stack()
    stack.arbiter, stack.pool, stack.lease = arbiter, pool, lease     # type: ignore[attr-defined]
    engine = SimpleNamespace(parts={"gpu_stack": stack}, stdin_eof=__import__("threading").Event())
    return engine, arbiter, pool


def flight(host: str = "chatterbox", remaining: float = 30.0) -> InFlight:
    now = time.time()
    return InFlight(host=host, cmd="tts.generate", req_id="r1", request_id="q1",
                    since=now + remaining - 100.0, timeout_s=100.0, started=time.monotonic())


@pytest.fixture
def lines(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, dict[str, Any]]]:
    out: list[tuple[str, dict[str, Any]]] = []
    monkeypatch.setattr(m, "emit", lambda tag, body: out.append((tag, body)) or True)
    return out


def hung_host(pid: int | None, bound: float = 60.0, waits: int = 0) -> HungHost:
    return HungHost(host="chatterbox", pid=pid, phase="command", since=time.time() - 5,
                    bound_s=bound, waits=waits)


# -- the drain ----------------------------------------------------------------------------------

def test_the_current_line_finishes_and_nothing_new_is_admitted(lines: Any) -> None:
    engine, arbiter, pool = make()
    arbiter.in_flight = flight()

    async def go() -> Any:
        async def finish() -> None:
            await asyncio.sleep(0.4)
            arbiter.in_flight = None
        asyncio.get_running_loop().create_task(finish())
        return await m.Drain(engine, poll_s=0.02).run()

    left, wedged = asyncio.run(go())
    assert left == [] and wedged is False
    assert arbiter.paused == ["quit"] and pool.closed
    drains = [b for t, b in lines if t == "VP_STOPPING"]
    assert drains[0]["phase"] == "draining" and drains[0]["sections"][0]["host"] == "chatterbox"
    assert drains[0]["deadline_at"] and drains[-1]["phase"] == "stopping_hosts"


def test_a_slow_host_is_never_signalled_and_stdin_eof_leaves_it_running(
        lines: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    sent: list[tuple[int, int]] = []
    real_kill = os.kill
    monkeypatch.setattr(os, "kill", lambda pid, sig: sent.append((pid, sig)) or real_kill(pid, sig))
    host = subprocess.Popen(["sleep", "60"])
    try:
        engine, arbiter, pool = make()
        arbiter.in_flight = flight(remaining=5.0)

        async def go() -> Any:
            async def eof() -> None:
                await asyncio.sleep(0.3)        # slow, but inside its deadline: still waited for
                assert arbiter.in_flight is not None
                engine.stdin_eof.set()
            asyncio.get_running_loop().create_task(eof())
            return await m.Drain(engine, poll_s=0.02).run()

        left, _ = asyncio.run(go())
        assert [x["host"] for x in left] == ["chatterbox"]
        assert arbiter.closed is False          # the arbiter would wait for it forever
        assert pool.closed and host.poll() is None
        assert not [s for s in sent if s[0] == host.pid]
    finally:
        host.kill()
        host.wait()


def test_hung_phase_waits_for_the_owner_and_keep_waiting_extends_the_deadline(lines: Any) -> None:
    engine, arbiter, pool = make()
    arbiter.in_flight = flight(remaining=-5.0)
    rec = hung_host(None, bound=60.0)
    arbiter.hung_hosts["chatterbox"] = rec
    before = m.stopping_payload(engine, "hung")
    assert before["hung"][0]["host"] == "chatterbox" and before["hung"][0]["bound_s"] == 60.0

    async def go() -> Any:
        async def owner() -> None:
            await asyncio.sleep(0.3)
            rec.waits += 1                      # Keep waiting: one more period
            await asyncio.sleep(1.3)
            arbiter.hung_hosts.clear()          # it answered
            arbiter.in_flight = None
        asyncio.get_running_loop().create_task(owner())
        return await m.Drain(engine, poll_s=0.02, reminder_s=0.2).run()

    left, _ = asyncio.run(go())
    after_deadlines = [b["deadline_at"] for t, b in lines if b["phase"] == "hung"]
    assert len(set(after_deadlines)) == 2 and after_deadlines[-1] > after_deadlines[0]
    from voxpop_engine import lease as ls
    assert ls.parse_instant(after_deadlines[-1]) is not None
    assert left == [] and pool.closed


def test_stdin_eof_in_the_hung_phase_lists_the_host_and_still_stops_the_others(lines: Any) -> None:
    engine, arbiter, pool = make()
    arbiter.in_flight = flight(remaining=-5.0)
    arbiter.hung_hosts["chatterbox"] = hung_host(4321)
    pool.left = [{"host": "chatterbox", "pid": 4321}]

    async def go() -> Any:
        asyncio.get_running_loop().call_later(0.2, engine.stdin_eof.set)
        return await m.Drain(engine, poll_s=0.02).run()

    left, _ = asyncio.run(go())
    assert left == [{"host": "chatterbox", "pid": 4321}] and pool.closed
    assert [b["phase"] for t, b in lines][-1] == "stopping_hosts"


def test_a_started_teardown_finishes_after_eof_but_is_bounded(lines: Any) -> None:
    engine, _, pool = make(closing=0.3)
    engine.stdin_eof.set()
    left, _ = asyncio.run(m.Drain(engine, poll_s=0.02, settle_after_eof_s=5.0).run())
    assert pool.closed and left == []
    engine, _, pool = make(closing=30.0)
    engine.stdin_eof.set()
    t0 = time.monotonic()
    asyncio.run(m.Drain(engine, poll_s=0.02, settle_after_eof_s=0.3).run())
    assert not pool.closed and time.monotonic() - t0 < 5


def test_a_wedged_pool_is_reported(lines: Any) -> None:
    engine, _, pool = make()
    pool.wedge = "settle_failed"
    assert asyncio.run(m.Drain(engine, poll_s=0.02).run())[1] is True


def test_no_gpu_stack_still_drains(lines: Any) -> None:
    engine = SimpleNamespace(parts={}, stdin_eof=__import__("threading").Event())
    assert asyncio.run(m.Drain(engine).run()) == ([], False)
    assert m.drain_seconds(engine) is None


def test_drain_seconds_counts_the_remaining_command() -> None:
    engine, arbiter, _ = make()
    arbiter.in_flight = flight(remaining=40.0)
    assert 30 < m.drain_seconds(engine) <= 41


# -- live engines: VP_EXIT on each path ---------------------------------------------------------

def _post_shutdown(eng: LiveEngine) -> int:
    req = urllib.request.Request(f"http://127.0.0.1:{eng.port}/api/v1/admin/shutdown",
                                 data=json.dumps({"mode": "graceful"}).encode(), method="POST",
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=10) as r:
        return r.status


def _last(eng: LiveEngine) -> tuple[str, dict[str, Any]]:
    return eng.lines[-1][0], eng.lines[-1][1]


def test_admin_shutdown_ends_in_vp_exit_0() -> None:
    with LiveEngine(port=8691) as eng:
        eng.wait_ready()
        assert _post_shutdown(eng) == 202
        assert eng.proc.wait(timeout=60) == 0
        eng._drain()
        assert _last(eng) == ("VP_EXIT", {"reason": "shutdown", "wedged": False})
        phases = [b["phase"] for t, b, _ in eng.lines if t == "VP_STOPPING"]
        assert phases and phases[-1] == "closing"


def test_stdin_eof_ends_in_vp_exit_0() -> None:
    eng = LiveEngine(port=8692, dev=False).start(stdin=SECRET.encode() + b"\n")
    try:
        eng.wait_ready()
        assert eng.finish() == 0
        assert _last(eng) == ("VP_EXIT", {"reason": "stdin_eof", "wedged": False})
    finally:
        eng.kill()


def test_sigterm_ends_in_vp_exit_0() -> None:
    with LiveEngine(port=8693) as eng:
        eng.wait_ready()
        assert eng.stop_signal(signal.SIGTERM) == 0
        assert _last(eng) == ("VP_EXIT", {"reason": "signal", "wedged": False})


def test_a_closed_stdout_does_not_stop_the_shutdown() -> None:
    eng = LiveEngine(port=8691)
    proc = subprocess.Popen(eng.cmd, cwd=ENGINE_DIR, env=eng.env, stdin=subprocess.PIPE,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        while True:
            line = proc.stdout.readline()
            assert line, "the engine ended before VP_READY (another process on its port?)"
            if line.startswith(b"VP_READY"):
                break
        proc.stdout.close()
        proc.send_signal(signal.SIGTERM)
        assert proc.wait(timeout=60) == 0
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait()
        for f in (proc.stdin, proc.stderr):
            f and f.close()
