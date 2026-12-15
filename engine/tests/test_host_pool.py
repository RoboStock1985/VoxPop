"""The GPU host pool against fake hosts (SPEC §8.13, §10.6.1-§10.6.2, §10.3.5, §10.4.1-§10.4.4).

Real ``gpu_worker --fake`` and ``nq_worker --fake`` processes run on a temporary lease directory;
the worker-client tests' stand-in host plays a host that ignores ``shutdown``. The test plays the
arbiter where one is needed (a section held through the host's OFD around each send), except in
the last test, which runs the real ``GpuArbiter`` over the pool.

What is proved: one client per host key; under Tier 1 at most one GPU host process is ever
alive (a /proc sampler); each spawn gets a fresh OFD and the old one is closed; spawn -> ready
holds no lease; a teardown is one section (``teardown``, then ``settle``) released after the
reap; an idle host unloads after the scaled idle time, never while the lane wants it or VoxPop
holds the lease; a hung host gets no signal but SIGUSR1 (a signal spy on every way to signal),
its late answer clears it, and Keep waiting raises the notice again; Stop it is the only kill
and only follows the owner's click; a teardown past its timeout is hung (state ``D``: wedged,
the lease kept); a failed settle wedges with the lease kept; Tier 2 is refused before a probe;
the incident procedure's port; and quit leaves a hung host running.
"""
from __future__ import annotations

import ast
import asyncio
import fcntl
import inspect
import os
import signal
import subprocess
import time
from collections.abc import Awaitable, Callable, Iterator
from pathlib import Path
from typing import Any

import pytest

from voxpop_engine import arbiter as arb
from voxpop_engine import host_pool as HP
from voxpop_engine import incidents as inc
from voxpop_engine import protocol as P
from voxpop_engine import worker_client as WC
from voxpop_engine.config import Paths
from voxpop_engine.lease import LeaseClient

from test_arbiter import StubGuard
from test_gpu_worker_fake import _real_lease_guard  # noqa: F401  (autouse: the real lease is guarded)
from test_worker_client import standin

EN = "chatterbox-en"
MTL = "chatterbox-mtl-v2"
V3 = "faster-whisper-large-v3"
SHORT = "Hi."
TEXT = "It was a bright cold day in April, and the clocks were striking thirteen."


# ---------------------------------------------------------------------------
# Fixtures and the test's engine
# ---------------------------------------------------------------------------

@pytest.fixture(autouse=True)
def _clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Hosts get the default fake pace and scale unless a test sets them; the engine's
    ``code_sha256`` is taken afresh in each test (other work may edit worker code meanwhile)."""
    for name in ("VOXPOP_FAKE_TIME_SCALE", "VOXPOP_FAKE_SEC_PER_SEC", "VOXPOP_FAKE_CRASH_AT",
                 "CUDA_VISIBLE_DEVICES"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(WC, "_code_sha256", None)


@pytest.fixture
def lease(paths: Paths) -> LeaseClient:
    assert paths.lease_dir is not None
    client = LeaseClient(paths.lease_dir, fake=True)
    client.run_checks()
    return client


def scale(monkeypatch: pytest.MonkeyPatch, value: float) -> None:
    """VOXPOP_FAKE_TIME_SCALE for pools, clients and hosts made from now on (§9.6.5)."""
    monkeypatch.setenv("VOXPOP_FAKE_TIME_SCALE", str(value))


def pid_of_pidfd(pidfd: int) -> int | None:
    try:
        for line in Path(f"/proc/self/fdinfo/{pidfd}").read_text().splitlines():
            if line.startswith("Pid:"):
                return int(line.split()[1])
    except (OSError, ValueError):
        pass
    return None


class SignalSpy:
    """Records every signal sent from this process, by every route (§10.4.4): ``os.kill`` (which
    ``Popen.send_signal`` uses), ``os.killpg``, and ``signal.pidfd_send_signal`` where the
    interpreter has it (the engine's standalone CPython has no pidfd functions)."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.sent: list[tuple[int | None, str]] = []
        real_kill, real_killpg = os.kill, os.killpg
        real_pidfd = getattr(signal, "pidfd_send_signal", None)

        def name(sig: int) -> str:
            return signal.Signals(sig).name if sig else "0"

        def kill(pid: int, sig: int) -> None:
            self.sent.append((pid, name(sig)))
            real_kill(pid, sig)

        def killpg(pgid: int, sig: int) -> None:
            self.sent.append((-pgid, name(sig)))
            real_killpg(pgid, sig)

        monkeypatch.setattr(os, "kill", kill)
        monkeypatch.setattr(os, "killpg", killpg)
        if real_pidfd is not None:
            def pidfd_send_signal(pidfd: int, sig: int, *args: Any, **kwargs: Any) -> None:
                self.sent.append((pid_of_pidfd(pidfd), name(sig)))
                real_pidfd(pidfd, sig, *args, **kwargs)

            monkeypatch.setattr(signal, "pidfd_send_signal", pidfd_send_signal)
        assert subprocess.Popen.send_signal.__code__.co_names.count("kill") >= 1   # via os.kill

    def to(self, pid: int | None) -> list[str]:
        return [sig for target, sig in self.sent if target == pid]


class Sampler:
    """Scans /proc every 10 ms for this test's GPU host processes (Tier 1: at most one)."""

    def __init__(self, home: Path) -> None:
        self.home = str(home)
        self.max = 0
        self.seen: set[tuple[int, str]] = set()
        self._task: asyncio.Task[None] | None = None

    def scan(self) -> list[tuple[int, str]]:
        found = []
        for name in os.listdir("/proc"):
            if not name.isdigit():
                continue
            try:
                raw = Path(f"/proc/{name}/cmdline").read_bytes()
            except OSError:
                continue
            args = [a.decode("utf-8", "replace") for a in raw.split(b"\0") if a]
            if "--home" not in args or args[args.index("--home") + 1] != self.home:
                continue
            if "voxpop_engine.gpu_worker" in args:
                found.append((int(name), args[args.index("--host") + 1]))
            elif "voxpop_engine.nq_worker" in args and "cuda" in args:
                found.append((int(name), "nq"))
        return found

    async def _run(self) -> None:
        while True:
            found = self.scan()
            self.max = max(self.max, len(found))
            self.seen.update(found)
            await asyncio.sleep(0.01)

    def start(self) -> None:
        self._task = asyncio.get_running_loop().create_task(self._run())

    async def stop(self) -> None:
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass

    def hosts(self) -> set[str]:
        return {host for _, host in self.seen}


class Settle:
    """The settle port: records each planned stop and whether the lease was held (and how)."""

    def __init__(self, lease: LeaseClient, results: Any = ()) -> None:
        self.lease = lease
        self.results = list(results)
        self.calls: list[dict[str, Any]] = []

    async def __call__(self, stop: inc.PlannedStop) -> inc.SettleResult:
        section = self.lease.section
        self.calls.append({"stop": stop, "purpose": None if section is None else section.purpose})
        return inc.SettleResult(self.results.pop(0) if self.results else inc.SETTLED)


class Lab:
    """A pool with recording hooks; plays the arbiter's sections; always ends its hosts."""

    def __init__(self, paths: Paths, lease: LeaseClient, monkeypatch: pytest.MonkeyPatch, *,
                 settle_results: Any = (), stand_in: dict[str, Any] | None = None,
                 **pool_kw: Any) -> None:
        self.paths = paths
        self.lease = lease
        self.lines: list[str] = []
        self.notices: list[dict[str, Any]] = []
        self.hung: list[dict[str, Any]] = []
        self.incidents: list[tuple[HP.HostGone, Any]] = []
        self.wedges: list[tuple[str, str | None, dict[str, Any], Any]] = []
        self.sections: list[dict[str, Any]] = []
        self.changes = 0
        self.wanted: set[str] = set()
        self.settle = Settle(lease, settle_results)
        self.waits: list[tuple[str, str]] = []
        real_wait = lease.start_wait

        def start_wait(fd: int, *, host: str, purpose: str, **kw: Any) -> Any:
            self.waits.append((host, purpose))
            return real_wait(fd, host=host, purpose=purpose, **kw)

        monkeypatch.setattr(lease, "start_wait", start_wait)
        def stand_in_factory(host: str, handle: Any) -> WC.WorkerClient:
            client = WC.WorkerClient(paths, host=host, fake=True, device="cuda",
                                     log=self.lines.append, lease=handle)
            if host == "chatterbox" and stand_in is not None:
                client._argv = standin(host=host, device="cuda", **stand_in)  # type: ignore[method-assign,assignment]
            return client

        factory = stand_in_factory if stand_in is not None else None
        self.pool = HP.HostPool(paths, lease=lease, fake=True, log_line=self.lines.append,
                                settle=self.settle, wanted=lambda host: host in self.wanted,
                                on_change=self._changed, on_notice=self.notices.append,
                                on_hung=self.hung.append, on_incident=self._incident,
                                on_wedge=self._wedge, on_section=self.sections.append,
                                client_factory=factory, **pool_kw)

    def _changed(self) -> None:
        self.changes += 1

    async def _incident(self, gone: HP.HostGone) -> None:
        section = self.lease.section
        self.incidents.append((gone, None if section is None else section.purpose))

    def _wedge(self, kind: str, host: str | None, detail: dict[str, Any], settle: Any) -> None:
        self.wedges.append((kind, host, detail, settle))

    def log(self, *fragments: str) -> list[str]:
        return [line for line in self.lines if all(f in line for f in fragments)]

    async def run(self, proxy: HP.PoolHostClient, command: dict[str, Any], req_id: str, *,
                  keep: bool = False) -> arb.Outcome:
        """The arbiter's section: the lease through the host's OFD, the send, and the release
        after the terminal event (kept after an incident, as the arbiter keeps it for its
        hook)."""
        assert self.lease.try_acquire(proxy.fd, host=proxy.host, purpose=command["cmd"])
        outcome = await proxy.send(req_id, command)
        if not keep and not outcome.incident:
            self.release()
        return outcome

    def release(self) -> None:
        section = self.lease.section
        if section is not None:
            self.lease.release(section.fd)

    def lock_fds(self) -> list[int]:
        """This process's open fds on this test's lease file."""
        target = str(self.lease.lock_path)
        out = []
        for name in os.listdir("/proc/self/fd"):
            try:
                if os.readlink(f"/proc/self/fd/{name}") == target:
                    out.append(int(name))
            except OSError:
                continue
        return sorted(out)

    async def close(self) -> None:
        self.release()
        try:
            await asyncio.wait_for(self.pool.close(), 60)
        except Exception:  # noqa: BLE001 - cleanup goes on
            pass
        self.release()
        clients = [e.client for e in self.pool._hosts.values()]
        if self.pool._cpu is not None:
            clients.append(self.pool._cpu)
        for client in clients:
            pid = client.pid
            if pid is None:
                continue
            try:
                os.kill(pid, signal.SIGKILL)        # only a host this test started
            except ProcessLookupError:
                pass
            await until(lambda: client.pid is None, 10, raise_=False)
        self.release()
        for entry in self.pool._hosts.values():
            if entry.fd is not None:
                try:
                    os.close(entry.fd)
                except OSError:
                    pass
                entry.fd = None
        for fd in self.pool._retired:
            try:
                os.close(fd)
            except OSError:
                pass


async def until(predicate: Callable[[], Any], timeout: float, what: str = "",
                *, raise_: bool = True) -> bool:
    deadline = time.monotonic() + timeout
    while not predicate():
        if time.monotonic() > deadline:
            if raise_:
                raise AssertionError(f"timed out waiting for {what}")
            return False
        await asyncio.sleep(0.02)
    return True


def run(lab: Lab, main: Callable[[], Awaitable[Any]], timeout: float = 120) -> Any:
    async def go() -> Any:
        try:
            return await asyncio.wait_for(main(), timeout)
        finally:
            await lab.close()
    return asyncio.run(go())


def gen(paths: Paths, name: str, *, text: str = SHORT, **extra: Any) -> dict[str, Any]:
    return {"cmd": "tts.generate", "model_key": EN, "voice_key": None, "text": text,
            "language": "en-GB", "seed": 1234567, "params": {},
            "out_wav": str(paths.tmp_dir / f"{name}.wav"), **extra}


def load(model_key: str = EN, **extra: Any) -> dict[str, Any]:
    return {"cmd": "load", "model_key": model_key, **extra}


def alive(pid: int | None) -> bool:
    return pid is not None and HP.process_alive(pid)


def holder_purpose(lease: LeaseClient) -> str | None:
    section = lease.section
    return None if section is None else section.purpose


# ---------------------------------------------------------------------------
# Tier 1 (§10.6.1), one client per host (§8.13), the teardown section (§10.3.5)
# ---------------------------------------------------------------------------

def test_tier1_keeps_at_most_one_gpu_host_alive_with_one_client_per_host(
        paths: Paths, lease: LeaseClient, monkeypatch: pytest.MonkeyPatch) -> None:
    lab = Lab(paths, lease, monkeypatch)

    async def main() -> None:
        pool = lab.pool
        sampler = Sampler(paths.app_home)
        sampler.start()
        chat = await pool.ensure_ready("chatterbox")
        client = pool.client("chatterbox")
        pid1 = client.pid
        assert pid1 is not None and (pool.current(), pool.models("chatterbox")) == \
            ("chatterbox", frozenset())
        assert lease.section is None and lab.waits == []        # spawn -> ready: no lease
        assert pool.host_state("chatterbox") == HP.READY and not pool.has_context("chatterbox")
        assert os.readlink(f"/proc/{pid1}/fd/{chat.fd}").endswith("/nvidia0.lock")
        assert lab.lock_fds() == [chat.fd]
        assert await pool.ensure_ready("chatterbox") is chat    # alive and ready: the same one

        out = await lab.run(chat, load(), "t:load-en")
        assert (out.kind, out.event and out.event["cmd"]) == ("done", "load")
        assert pool.models("chatterbox") == {EN} and pool.has_context("chatterbox")
        assert pool.last_load_at("chatterbox") is not None and pool.vram_mb() > 0
        assert pool.host_state("chatterbox") == HP.IDLE
        host_mb = pool.host_vram("chatterbox")

        nq = await pool.ensure_ready("nq")                      # the Tier 1 switch
        assert not alive(pid1) and client.returncode == P.EXIT_OK
        assert (pool.current(), pool.models("chatterbox"), pool.models("nq")) == \
            ("nq", None, frozenset())
        assert lab.waits == [("chatterbox", HP.PURPOSE_TEARDOWN)]
        [call] = lab.settle.calls
        assert call["purpose"] == HP.PURPOSE_SETTLE              # the settle under the lease
        stop = call["stop"]
        assert (stop.hosts, stop.host, stop.host_mb) == (("chatterbox",), "chatterbox", host_mb)
        assert stop.id.startswith("stop.switch.chatterbox.")
        [section] = lab.sections
        assert (section["cmd"], section["reason"], section["outcome"], section["returncode"]) == \
            ("teardown", HP.SWITCH, "done", 0)
        assert section["settle"]["result"] == inc.SETTLED and section["held_s"] > 0
        assert lease.section is None                             # released after the settle
        assert lab.lock_fds() == [nq.fd]                         # the old OFD is closed
        assert (await lab.run(nq, load(V3), "t:load-v3")).kind == "done"

        chat2 = await pool.ensure_ready("chatterbox")            # and back
        assert pool.client("chatterbox") is client               # one client per host key
        assert chat2.gen == chat.gen + 1 and client.pid not in (None, pid1)
        assert pool.current() == "chatterbox" and lab.lock_fds() == [chat2.fd]
        assert [r["reason"] for r in lab.sections] == [HP.SWITCH, HP.SWITCH]
        await sampler.stop()
        assert sampler.max == 1 and sampler.hosts() == {"chatterbox", "nq"}
        assert lab.incidents == [] and lab.wedges == [] and lab.notices == []

    run(lab, main)


def test_status_follows_section_10_5_6(paths: Paths, lease: LeaseClient,
                                       monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("VOXPOP_FAKE_SEC_PER_SEC", "1.0")       # TEXT takes about 4.5 s
    lab = Lab(paths, lease, monkeypatch)

    async def main() -> None:
        pool = lab.pool
        assert pool.status() == [] and pool.current() is None
        chat = await pool.ensure_ready("chatterbox")
        [ready] = pool.status()
        assert set(ready) == {"host", "pid", "state", "cuda_context", "models", "vram_mb",
                              "rss_mb", "loaded_at", "idle_unload_at", "earlier_run"}
        assert (ready["host"], ready["state"], ready["cuda_context"], ready["vram_mb"],
                ready["earlier_run"]) == ("chatterbox", HP.READY, False, 0, False)
        assert ready["pid"] == pool.client("chatterbox").pid and ready["loaded_at"]
        await lab.run(chat, load(), "t:load")
        task = asyncio.ensure_future(lab.run(chat, gen(paths, "s", text=TEXT), "t:gen"))
        await until(lambda: pool.host_state("chatterbox") == HP.BUSY, 10, "busy")
        [busy] = pool.status()
        assert busy["state"] == HP.BUSY and busy["cuda_context"] is True
        assert (await task).kind == "done"
        [idle] = pool.status()
        assert idle["state"] == HP.IDLE and idle["vram_mb"] > 0 and idle["rss_mb"]
        [model] = idle["models"]
        assert model["model_key"] == EN and model["last_used_at"]
        assert idle["idle_unload_at"] is not None
        assert pool.tier() == {"mode": "tier1", "pairs": []}

    run(lab, main)


# ---------------------------------------------------------------------------
# Idle unload (§10.6.1)
# ---------------------------------------------------------------------------

def test_an_idle_host_unloads_after_the_scaled_idle_time(paths: Paths, lease: LeaseClient,
                                                        monkeypatch: pytest.MonkeyPatch) -> None:
    lab = Lab(paths, lease, monkeypatch, scale=0.05, idle_unload_s=60)   # 3 s, rechecks 1.5 s

    async def main() -> None:
        pool = lab.pool
        assert pool.idle_unload_s == pytest.approx(3.0)
        chat = await pool.ensure_ready("chatterbox")
        await lab.run(chat, load(), "t:load")
        pid = pool.client("chatterbox").pid
        last = time.monotonic()
        unload_at = pool.idle_unload_at("chatterbox")
        assert unload_at is not None and unload_at - time.time() == pytest.approx(3.0, abs=0.5)
        await until(lambda: not alive(pid), 15, "the idle unload")
        took = time.monotonic() - last
        assert 2.8 <= took <= 6.0, took
        await until(lambda: pool.current() is None, 5, "the reap")
        assert lab.waits == [("chatterbox", HP.PURPOSE_TEARDOWN)]
        assert [r["reason"] for r in lab.sections] == [HP.IDLE_UNLOAD]
        assert lab.sections[0]["outcome"] == "done" and lab.sections[0]["returncode"] == 0
        assert lab.settle.calls[0]["stop"].id.startswith("stop.idle.chatterbox.")
        assert lease.section is None and lab.lock_fds() == [] and lab.changes > 0
        assert lab.log("asked to shut down")                    # shutdown, never a signal

        # Not while the lane wants it, nor while VoxPop holds the lease; then it goes.
        chat = await pool.ensure_ready("chatterbox")
        pid = pool.client("chatterbox").pid
        lab.wanted.add("chatterbox")
        await asyncio.sleep(4.5)
        assert alive(pid) and pool.current() == "chatterbox"
        assert lease.try_acquire(chat.fd, host="chatterbox", purpose="tts.generate")
        lab.wanted.clear()
        pool.poke()
        await asyncio.sleep(2.0)
        assert alive(pid)                                       # a section is held
        lab.release()
        await until(lambda: len(lab.sections) == 2, 8, "the idle unload after the section")
        assert [r["reason"] for r in lab.sections] == [HP.IDLE_UNLOAD, HP.IDLE_UNLOAD]
        assert not alive(pid) and lab.sections[1]["outcome"] == "done"

    run(lab, main)


def test_work_for_an_idle_host_withdraws_its_unload_while_it_waits_for_the_lease(
        paths: Paths, lease: LeaseClient, monkeypatch: pytest.MonkeyPatch) -> None:
    lab = Lab(paths, lease, monkeypatch, scale=0.05, idle_unload_s=20)   # 1 s

    async def main() -> None:
        pool = lab.pool
        chat = await pool.ensure_ready("chatterbox")
        pid = pool.client("chatterbox").pid
        other = os.open(lease.lock_path, os.O_RDWR | os.O_CLOEXEC)     # another app's hold
        fcntl.flock(other, fcntl.LOCK_EX)
        try:
            await until(lambda: lab.waits, 5, "the idle unload's lease wait")
            assert lab.waits == [("chatterbox", HP.PURPOSE_TEARDOWN)]
            again = await asyncio.wait_for(pool.ensure_ready("chatterbox"), 5)
            assert again is chat and alive(pid)                  # withdrawn, the host kept
            assert [r["outcome"] for r in lab.sections] == ["withdrawn"]
        finally:
            fcntl.flock(other, fcntl.LOCK_UN)
            os.close(other)

    run(lab, main)


# ---------------------------------------------------------------------------
# Hung hosts (§10.4.2): no signal but SIGUSR1; Keep waiting; Stop it
# ---------------------------------------------------------------------------

def test_a_hung_command_gets_no_signal_but_sigusr1_and_its_late_answer_clears_it(
        paths: Paths, lease: LeaseClient, monkeypatch: pytest.MonkeyPatch) -> None:
    scale(monkeypatch, 0.2)                     # the host's max_hold_s for SHORT: about 2 s
    spy = SignalSpy(monkeypatch)
    lab = Lab(paths, lease, monkeypatch)

    async def main() -> None:
        pool = lab.pool
        chat = await pool.ensure_ready("chatterbox")
        await lab.run(chat, load(), "t:load")
        pid = pool.client("chatterbox").pid
        task = asyncio.ensure_future(lab.run(chat, gen(paths, "h", fault=[
            {"name": "hang", "value": 4.0}]), "t:h"))
        await until(lambda: pool.hung("chatterbox") is not None, 10, "hung")
        hung = pool.hung("chatterbox")
        assert hung is not None and (hung.cmd, hung.req_id, hung.pid) == ("tts.generate", "t:h",
                                                                         pid)
        assert hung.used_gpu and hung.in_section and hung.stacks_dumped and hung.threads
        assert {t["state"] for t in hung.threads} <= set("RSDTtZXIPWK")
        assert pool.host_state("chatterbox") == HP.HUNG and alive(pid)
        assert holder_purpose(lease) == "tts.generate"           # the lease stays held
        [notice] = lab.notices
        assert (notice["level"], notice["code"], notice["host"]) == ("error", "host_hung",
                                                                     "chatterbox")
        assert notice["alert_key"].startswith("host_hung:chatterbox:")
        assert notice["message"] == "The Chatterbox host hasn't answered for 1 min."
        assert [a["action"] for a in notice["actions"]] == [HP.KEEP_WAITING, HP.STOP_HUNG]
        assert notice["actions"][1]["label"] == HP.STOP_LABEL
        await until(lambda: lab.log("most recent call first"), 10, "the stack dump")
        evidence = pool.hung_evidence("chatterbox")
        assert evidence is not None and evidence["stacks_dumped"] and evidence["stderr"]
        pool.mark_hung(arb.InFlight("chatterbox", "tts.generate", "t:h", "t:h", time.time(), 1.0,
                                    time.monotonic()))            # the arbiter's timeout too
        assert pool.hung("chatterbox") is hung and len(lab.notices) == 1   # one episode
        out = await asyncio.wait_for(task, 15)                  # it answers by itself
        assert (out.kind, out.event and out.event["req_id"]) == ("done", "t:h")
        assert [e["state"] for e in lab.hung] == [HP.HUNG_STARTED, HP.HUNG_RECOVERED]
        assert pool.hung("chatterbox") is None and pool.host_state("chatterbox") == HP.IDLE
        assert spy.to(pid) == ["SIGUSR1"]                       # nothing but the stack dump
        assert alive(pid) and lab.incidents == [] and lab.wedges == []
        assert (await lab.run(chat, gen(paths, "ok"), "t:ok")).kind == "done"

    run(lab, main)


def test_stop_it_is_the_only_kill_and_only_after_the_owners_click(
        paths: Paths, lease: LeaseClient, monkeypatch: pytest.MonkeyPatch) -> None:
    scale(monkeypatch, 0.1)                     # max_hold_s about 1 s; teardown timeout 6 s
    spy = SignalSpy(monkeypatch)
    lab = Lab(paths, lease, monkeypatch)

    async def main() -> None:
        pool = lab.pool
        chat = await pool.ensure_ready("chatterbox")
        await lab.run(chat, load(), "t:load")
        pid = pool.client("chatterbox").pid
        task = asyncio.ensure_future(lab.run(chat, gen(paths, "h", fault=[{"name": "hang"}]),
                                             "t:h", keep=True))
        await until(lambda: pool.hung("chatterbox") is not None, 10, "hung")
        hung = pool.hung("chatterbox")
        assert hung is not None
        pool.keep_waiting("chatterbox")                          # one more period, then again
        await until(lambda: len(lab.notices) == 2, 5, "the notice again")
        await asyncio.sleep(1.0)                                 # nobody clicked Stop it
        assert spy.to(pid) == ["SIGUSR1"] and alive(pid) and not task.done()
        with pytest.raises(HP.PoolError) as refused:
            await pool.ensure_ready("nq")                        # the slot is taken: hung
        assert refused.value.code == "hung" and alive(pid)

        assert await pool.stop_hung("chatterbox") == "gone"     # the owner's click
        assert spy.to(pid) == ["SIGUSR1", "SIGTERM", "SIGKILL"]  # the hang ignores SIGTERM
        out = await asyncio.wait_for(task, 10)
        assert (out.kind, out.code, out.fatal) == ("exit", inc.STOPPED_BY_OWNER, True)
        assert out.incident and not alive(pid)
        assert holder_purpose(lease) == HP.PURPOSE_TEARDOWN      # held until the incident ends
        assert [e["state"] for e in lab.hung] == [HP.HUNG_STARTED, HP.HUNG_KEEP_WAITING,
                                                  HP.HUNG_STOPPED]
        assert lab.incidents == []          # the arbiter's hook has it, through the outcome
        assert pool.gpu_hosts() == ["chatterbox"]
        reaped = await pool.reap("chatterbox")
        assert (reaped.stuck, reaped.detail["signal"]) == (False, "SIGKILL")
        assert pool.gpu_hosts() == []
        lab.release()
        pool.close_released_fds()
        assert lab.lock_fds() == []
        with pytest.raises(HP.PoolError) as again:
            await pool.stop_hung("chatterbox")
        assert again.value.code == "not_hung"

    run(lab, main)


def test_quit_tears_hosts_down_but_leaves_a_hung_one_running(
        paths: Paths, lease: LeaseClient, monkeypatch: pytest.MonkeyPatch) -> None:
    scale(monkeypatch, 0.1)                     # the fake load (0.5 s) fits its bound (1 s)
    spy = SignalSpy(monkeypatch)
    lab = Lab(paths, lease, monkeypatch)

    async def main() -> None:
        pool = lab.pool
        chat = await pool.ensure_ready("chatterbox")
        await lab.run(chat, load(), "t:load")
        pid = pool.client("chatterbox").pid
        task = asyncio.ensure_future(lab.run(chat, gen(paths, "h", fault=[{"name": "hang"}]),
                                             "t:h", keep=True))
        await until(lambda: pool.hung("chatterbox") is not None, 10, "hung")
        left = await pool.close()
        assert left == [{"host": "chatterbox", "pid": pid}]
        assert alive(pid) and spy.to(pid) == ["SIGUSR1"]
        task.cancel()
        with pytest.raises(HP.PoolError) as closing:
            await pool.ensure_ready("chatterbox")
        assert closing.value.code == "closing"

    run(lab, main)


# ---------------------------------------------------------------------------
# A teardown past its timeout (§10.4.1, §10.4.4): hung, or stuck in state D
# ---------------------------------------------------------------------------

STUBBORN = {"ignore_shutdown": True,
            "set": {"limits": {**P.default_limits(True), "shutdown_s": 0.5}}}


def test_a_teardown_past_its_timeout_is_hung_and_never_signalled_to_stop(
        paths: Paths, lease: LeaseClient, monkeypatch: pytest.MonkeyPatch) -> None:
    scale(monkeypatch, 0.02)                    # teardown timeout: clamp(1.5 s, 1.2 s, 6 s)
    spy = SignalSpy(monkeypatch)
    lab = Lab(paths, lease, monkeypatch, stand_in=STUBBORN)

    async def main() -> None:
        pool = lab.pool
        await pool.ensure_ready("chatterbox")
        pid = pool.client("chatterbox").pid
        assert pool.teardown_timeout("chatterbox") == pytest.approx(1.5)
        switch = asyncio.ensure_future(pool.ensure_ready("nq"))
        await until(lambda: pool.hung("chatterbox") is not None, 10, "the hung teardown")
        hung = pool.hung("chatterbox")
        assert hung is not None and (hung.phase, hung.cmd) == ("teardown", "shutdown")
        assert lab.notices[0]["actions"][1]["label"] == HP.STOP_LABEL_NO_GPU
        await asyncio.sleep(1.0)
        assert not switch.done() and alive(pid)
        assert holder_purpose(lease) == HP.PURPOSE_TEARDOWN      # the teardown section holds
        assert spy.to(pid) == ["SIGUSR1"]                       # no SIGTERM, no SIGKILL
        assert pool.host_state("chatterbox") == HP.HUNG and pool.current() == "chatterbox"

        assert await pool.stop_hung("chatterbox") == "gone"     # the stand-in drains on SIGTERM
        nq = await asyncio.wait_for(switch, 30)
        assert spy.to(pid) == ["SIGUSR1", "SIGTERM"] and not alive(pid)
        [(gone, purpose)] = lab.incidents
        assert (gone.kind, gone.host, gone.in_section, gone.cuda_initialized, gone.returncode) == \
            (inc.STOPPED_BY_OWNER, "chatterbox", True, False, P.EXIT_DRAINED)
        assert purpose == HP.PURPOSE_TEARDOWN                    # the hook ran under the lease
        assert lab.settle.calls == []                            # the procedure settles
        assert [r["outcome"] for r in lab.sections] == [HP.HUNG_STOPPED]
        assert pool.current() == "nq" and lease.section is None and lab.lock_fds() == [nq.fd]

    run(lab, main)


def test_a_teardown_stuck_in_state_d_wedges_the_gpu_and_keeps_the_lease(
        paths: Paths, lease: LeaseClient, monkeypatch: pytest.MonkeyPatch) -> None:
    scale(monkeypatch, 0.02)
    spy = SignalSpy(monkeypatch)
    lab = Lab(paths, lease, monkeypatch, stand_in=STUBBORN)
    real_state = HP.process_state

    async def main() -> None:
        pool = lab.pool
        await pool.ensure_ready("chatterbox")
        pid = pool.client("chatterbox").pid
        monkeypatch.setattr(HP, "process_state",
                            lambda p, root=HP.ls.PROC: "D" if p == pid else real_state(p, root))
        with pytest.raises(HP.PoolError) as stuck:
            await asyncio.wait_for(pool.ensure_ready("nq"), 20)
        assert stuck.value.code == "stuck_host"
        [(kind, host, detail, settle)] = lab.wedges
        assert (kind, host, detail["state"], settle) == (inc.STUCK_HOST, "chatterbox", "D", None)
        assert pool.wedged == inc.STUCK_HOST and pool.host_state("chatterbox") == HP.STUCK
        assert holder_purpose(lease) == HP.PURPOSE_TEARDOWN      # the lease is kept
        assert alive(pid) and "SIGTERM" not in spy.to(pid) and "SIGKILL" not in spy.to(pid)
        with pytest.raises(HP.PoolError) as wedged:
            await pool.ensure_ready("chatterbox")
        assert wedged.value.code == "wedged"
        assert [p for p, _ in Sampler(paths.app_home).scan()] == []   # no nq host started

    run(lab, main)


def test_a_failed_settle_wedges_the_gpu_and_keeps_the_lease(
        paths: Paths, lease: LeaseClient, monkeypatch: pytest.MonkeyPatch) -> None:
    lab = Lab(paths, lease, monkeypatch, settle_results=[inc.VRAM_NOT_FLAT])

    async def main() -> None:
        pool = lab.pool
        chat = await pool.ensure_ready("chatterbox")
        await lab.run(chat, load(), "t:load")
        pid = pool.client("chatterbox").pid
        with pytest.raises(HP.PoolError) as failed:
            await pool.ensure_ready("nq")
        assert failed.value.code == "settle_failed" and not alive(pid)
        [(kind, host, detail, settle)] = lab.wedges
        assert (kind, host, detail["settle"]) == (inc.SETTLE_FAILED, "chatterbox",
                                                  inc.VRAM_NOT_FLAT)
        assert settle.result == inc.VRAM_NOT_FLAT
        assert holder_purpose(lease) == HP.PURPOSE_SETTLE        # VoxPop keeps holding it
        assert [r["outcome"] for r in lab.sections] == [inc.SETTLE_FAILED]
        with pytest.raises(HP.PoolError) as wedged:
            await pool.ensure_ready("nq")
        assert wedged.value.code == "wedged" and pool.current() is None

    run(lab, main)


def test_stop_it_on_a_host_hung_at_start_takes_the_lease_and_raises_the_incident(
        paths: Paths, lease: LeaseClient, monkeypatch: pytest.MonkeyPatch) -> None:
    """No section and no teardown waits on it: Stop it takes the lease through the host's OFD,
    and the ``stopped_by_owner`` incident goes to ``on_incident`` with that hold."""
    scale(monkeypatch, 0.02)                    # start bound 5 s (floor); teardown timeout 6 s
    spy = SignalSpy(monkeypatch)
    lab = Lab(paths, lease, monkeypatch, stand_in={"ready": False, "ignore_sigterm": True})

    async def main() -> None:
        pool = lab.pool
        with pytest.raises(HP.PoolError) as hung_start:
            await pool.ensure_ready("chatterbox")
        assert hung_start.value.code == "hung"
        pid = pool.client("chatterbox").pid
        hung = pool.hung("chatterbox")
        assert hung is not None and hung.phase == "start" and not hung.used_gpu and alive(pid)
        assert lab.notices[0]["actions"][1]["label"] == HP.STOP_LABEL_NO_GPU
        assert spy.to(pid) == ["SIGTERM", "SIGUSR1"]  # §8.11.2's start drain request, the stacks
        assert lease.section is None and pool.gpu_hosts() == ["chatterbox"]

        assert await pool.stop_hung("chatterbox") == "gone"
        assert spy.to(pid) == ["SIGTERM", "SIGUSR1", "SIGTERM", "SIGKILL"] and not alive(pid)
        [(gone, purpose)] = lab.incidents
        assert (gone.kind, gone.in_section, gone.signal) == (inc.STOPPED_BY_OWNER, True,
                                                             "SIGKILL")
        assert purpose == HP.PURPOSE_TEARDOWN                    # Stop it's own hold
        assert lab.waits == [("chatterbox", HP.PURPOSE_TEARDOWN)]
        assert lease.section is None and pool.gpu_hosts() == [] and lab.lock_fds() == []
        assert [e["state"] for e in lab.hung] == [HP.HUNG_STARTED, HP.HUNG_STOPPED]

    run(lab, main)


def test_the_canary_gets_a_fresh_host_and_an_earlier_runs_host_holds_the_slot(
        paths: Paths, lease: LeaseClient, monkeypatch: pytest.MonkeyPatch) -> None:
    leftover = subprocess.Popen(["sleep", "60"])            # stands for an earlier run's host
    lab = Lab(paths, lease, monkeypatch, leftovers=lambda: [leftover.pid])

    async def main() -> None:
        pool = lab.pool
        starting = asyncio.ensure_future(pool.ensure_ready("chatterbox"))
        await asyncio.sleep(1.5)
        assert not starting.done() and pool.current() is None       # the slot is occupied
        [earlier] = pool.status()
        assert (earlier["pid"], earlier["earlier_run"], earlier["state"]) == \
            (leftover.pid, True, HP.DRAINING)
        leftover.terminate()                                    # a process this test started
        leftover.wait(10)
        chat = await asyncio.wait_for(starting, 20)
        pid = pool.client("chatterbox").pid
        await pool.ensure_fresh("chatterbox", time.time() - 3600)   # started after: kept
        assert pool.client("chatterbox").pid == pid and lab.sections == []
        await pool.ensure_fresh("chatterbox", time.time() + 1)      # started before: torn down
        assert not alive(pid) and [r["reason"] for r in lab.sections] == [HP.FRESH]
        fresh = await pool.ensure_ready("chatterbox")
        assert fresh.gen == chat.gen + 1

    try:
        run(lab, main)
    finally:
        if leftover.poll() is None:
            leftover.kill()
            leftover.wait(10)


# ---------------------------------------------------------------------------
# Outcomes, deaths and the incident procedure's port (§10.9.2)
# ---------------------------------------------------------------------------

def test_sends_map_terminal_events_to_outcomes(paths: Paths, lease: LeaseClient,
                                               monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("VOXPOP_FAKE_SEC_PER_SEC", "1.0")
    lab = Lab(paths, lease, monkeypatch)

    async def main() -> None:
        pool = lab.pool
        chat = await pool.ensure_ready("chatterbox")
        assert (await lab.run(chat, load(), "t:load")).kind == "done"
        failed = await lab.run(chat, load(MTL, fault=[{"name": "load_fail"}]), "t:fail")
        assert (failed.kind, failed.code, failed.fatal, failed.incident) == \
            ("error", "load", False, False)
        assert pool.models("chatterbox") == {EN}
        idle = pool.idle_models("chatterbox")
        assert [m.key for m in idle] == [EN] and pool.idle_models("chatterbox", [EN]) == ()

        task = asyncio.ensure_future(lab.run(chat, gen(paths, "c", text=TEXT), "t:c"))
        await until(lambda: pool.host_state("chatterbox") == HP.BUSY, 10, "busy")
        assert pool.idle_models("chatterbox") == ()               # its model is in use
        await asyncio.sleep(0.5)
        chat.cancel("t:c")
        cancelled = await asyncio.wait_for(task, 15)
        assert cancelled.kind == "cancelled" and cancelled.event
        assert cancelled.event["at"] == "section"

        pid = pool.client("chatterbox").pid
        crashed = await lab.run(chat, gen(paths, "x", text=TEXT, fault=[
            {"name": "crash", "value": 0.25}]), "t:x")
        assert (crashed.kind, crashed.code, crashed.fatal) == ("exit", "exited", True)
        await until(lambda: pool.current() is None, 5, "the exit")
        assert not alive(pid) and lab.incidents == []           # the arbiter's hook has it
        assert pool.gpu_hosts() == ["chatterbox"]
        lab.release()
        stale = await chat.send("t:after", gen(paths, "y"))      # nothing sent, nothing started
        assert (stale.kind, stale.code) == ("exit", "exited") and pool.current() is None
        assert pool.client("chatterbox").pid is None
        fresh = await pool.ensure_ready("chatterbox")
        assert fresh.gen == chat.gen + 1 and pool.gpu_hosts() == ["chatterbox"]
        assert lab.lock_fds() == [fresh.fd]

    run(lab, main)


def test_an_idle_host_that_dies_goes_to_the_incident_procedure(
        paths: Paths, lease: LeaseClient, monkeypatch: pytest.MonkeyPatch) -> None:
    lab = Lab(paths, lease, monkeypatch)

    async def main() -> None:
        pool = lab.pool
        chat = await pool.ensure_ready("chatterbox")
        await lab.run(chat, load(), "t:load")
        pid = pool.client("chatterbox").pid
        assert pid is not None
        os.kill(pid, signal.SIGKILL)                # a host this test started dies by itself
        await until(lambda: lab.incidents, 10, "the incident")
        [(gone, purpose)] = lab.incidents
        assert (gone.kind, gone.host, gone.pid, gone.in_section, gone.cuda_initialized,
                gone.signal) == (inc.HOST_DIED, "chatterbox", pid, False, True, "SIGKILL")
        assert purpose is None                      # outside a section: the procedure takes it
        assert pool.gpu_hosts() == ["chatterbox"] and pool.current() is None
        assert await pool.send_stop("chatterbox") is False
        reaped = await pool.reap("chatterbox")
        assert (reaped.host, reaped.stuck, reaped.detail["signal"]) == ("chatterbox", False,
                                                                         "SIGKILL")
        assert pool.gpu_hosts() == [] and lab.lock_fds() == []

    run(lab, main)


def test_the_incident_procedures_port_stops_and_reaps_under_its_hold(
        paths: Paths, lease: LeaseClient, monkeypatch: pytest.MonkeyPatch) -> None:
    lab = Lab(paths, lease, monkeypatch)

    async def main() -> None:
        pool = lab.pool
        chat = await pool.ensure_ready("chatterbox")
        await lab.run(chat, load(), "t:load")
        pid = pool.client("chatterbox").pid
        assert lease.try_acquire(chat.fd, host="chatterbox", purpose="tts.generate")
        assert pool.gpu_hosts() == ["chatterbox"]
        assert await pool.send_stop("chatterbox") is True
        reaped = await pool.reap("chatterbox")
        assert (reaped.stuck, reaped.detail["returncode"]) == (False, P.EXIT_OK)
        assert not alive(pid) and pool.gpu_hosts() == []
        assert holder_purpose(lease) == "tts.generate"           # neither took nor released
        assert lab.waits == [] and lab.settle.calls == [] and lab.incidents == []
        assert lab.lock_fds() == [chat.fd]                       # kept while it holds the lease
        lab.release()
        nq = await pool.ensure_ready("nq")
        assert lab.lock_fds() == [nq.fd]                         # closed once released

    run(lab, main)


def test_the_cpu_nq_worker_runs_beside_a_gpu_host(paths: Paths, lease: LeaseClient,
                                                 monkeypatch: pytest.MonkeyPatch) -> None:
    lab = Lab(paths, lease, monkeypatch)

    async def main() -> None:
        pool = lab.pool
        await pool.ensure_ready("chatterbox")
        cpu = pool.cpu_nq()
        assert pool.cpu_nq() is cpu and cpu.lease is None and cpu.device == "cpu"
        ready = await cpu.start()
        assert (ready["device"], ready["lease"]) == ("cpu", False)
        assert pool.current() == "chatterbox" and pool.gpu_hosts() == ["chatterbox"]
        assert len(Sampler(paths.app_home).scan()) == 1         # not a GPU host
        gpu_pid, cpu_pid = pool.client("chatterbox").pid, cpu.pid
        assert await pool.close() == []
        assert not alive(gpu_pid) and not alive(cpu_pid) and lab.lock_fds() == []

    run(lab, main)


# ---------------------------------------------------------------------------
# Tier 2 (§10.6.2), timeouts (§10.4.1) and the module's one kill (§10.4.4)
# ---------------------------------------------------------------------------

def test_tier2_is_refused_before_a_probe(paths: Paths, lease: LeaseClient) -> None:
    pool = HP.HostPool(paths, lease=lease, fake=True)
    assert pool.tier() == {"mode": HP.TIER1, "pairs": []}
    assert pool.residency_probe_passed() is False
    with pytest.raises(HP.PoolError) as before:
        pool.enable_tier2()
    assert before.value.code == "conflict" and "residency probe" in before.value.message
    with pytest.raises(HP.PoolError) as unprobed:
        pool.enable_tier2([{"envs": ["chatterbox", "nq"], "state": "tier1"}])
    assert unprobed.value.code == "conflict"
    with pytest.raises(HP.PoolError) as later:
        pool.enable_tier2([{"envs": ["chatterbox", "nq"], "state": HP.PAIR_MONITORED}])
    assert later.value.code == "not_built"
    with pytest.raises(HP.PoolError) as unknown:
        asyncio.run(pool.ensure_ready("zonos3"))
    assert unknown.value.code == "unknown_host"


@pytest.mark.parametrize(("expected", "scale_", "timeout"), [
    (None, 1.0, 300.0),         # 3 x 120 s, capped at 300 s
    (120.0, 1.0, 300.0),        # a real host's shutdown_s
    (10.0, 1.0, 60.0),          # a fake host's: 30 s, raised to the 60 s floor
    (0.5, 0.05, 3.0),           # scaled: the floor is 3 s
    (4.0, 0.05, 12.0),
    (None, 0.02, 6.0),
])
def test_the_teardown_timeout_is_section_10_4_1s(expected: float | None, scale_: float,
                                                 timeout: float) -> None:
    assert HP.teardown_timeout_s(expected, scale=scale_) == pytest.approx(timeout)


def test_the_idle_unload_time_is_scaled_and_settable(paths: Paths, lease: LeaseClient,
                                                     monkeypatch: pytest.MonkeyPatch) -> None:
    assert HP.HostPool(paths, lease=lease, fake=True).idle_unload_s == HP.IDLE_UNLOAD_S
    scale(monkeypatch, 0.01)
    pool = HP.HostPool(paths, lease=lease, fake=True)
    assert (pool.scale, pool.idle_unload_s) == (0.01, pytest.approx(6.0))
    pool.set_idle_unload_s(1200)
    assert pool.idle_unload_s == pytest.approx(12.0)
    with pytest.raises(ValueError):
        pool.set_idle_unload_s(0)
    assert HP.HostPool(paths, lease=lease, fake=False).scale == 1.0


def _calls_by_function(tree: ast.AST) -> dict[str, set[str]]:
    """Each function's names and attributes, by the function that uses them."""
    out: dict[str, set[str]] = {}
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            names = out.setdefault(node.name, set())
            for inner in ast.walk(node):
                if isinstance(inner, ast.Attribute):
                    names.add(inner.attr)
                elif isinstance(inner, ast.Name):
                    names.add(inner.id)
    return out


def test_the_pools_one_kill_is_the_owners_stop_it() -> None:
    """§10.4.4: no kill on a timeout. SIGKILL and ``os.kill`` appear only in the Stop it
    helper, SIGTERM is only the client's drain request from Stop it, and nothing else that
    signals, locks or unlocks is used."""
    tree = ast.parse(inspect.getsource(HP))
    used = _calls_by_function(tree)
    where = {name: sorted(f for f, names in used.items() if name in names)
             for name in ("SIGKILL", "kill", "pidfd_send_signal", "request_drain",
                          "dump_stacks", "killpg", "terminate", "SIGTERM", "SIGINT", "flock",
                          "LOCK_UN", "create_subprocess_exec", "send_signal")}
    assert where["SIGKILL"] == ["_owner_sigkill"]
    assert where["kill"] == ["_owner_sigkill"]
    assert where["pidfd_send_signal"] == ["_owner_sigkill"]
    assert where["request_drain"] == ["_owner_kill"]
    assert where["dump_stacks"] == ["_mark_hung"]
    assert where["SIGTERM"] == []
    for name in ("killpg", "terminate", "SIGINT", "flock", "LOCK_UN", "create_subprocess_exec",
                 "send_signal"):
        assert where[name] == [], name
    callers = sorted(f for f, names in used.items() if "_owner_kill" in names and f != "_owner_kill")
    assert callers == ["stop_hung"]
    assert sorted(f for f, names in used.items() if "stop_hung" in names) == []


# ---------------------------------------------------------------------------
# The real arbiter over the pool (§10.5.4 with fake hosts)
# ---------------------------------------------------------------------------

def test_the_arbiter_dispatches_through_the_pool_with_a_tier1_switch(
        paths: Paths, lease: LeaseClient, monkeypatch: pytest.MonkeyPatch) -> None:
    lab = Lab(paths, lease, monkeypatch)

    async def main() -> None:
        pool = lab.pool
        guard = StubGuard(lease)
        sections: list[dict[str, Any]] = []
        arbiter = arb.GpuArbiter(lease=lease, hosts=pool, guard=guard, admit=lambda step: None,
                                 timers=arb.Timers.scaled(0.05), on_section=sections.append,
                                 on_hung=pool.mark_hung)
        lab.wanted = _Wanting(arbiter)  # type: ignore[assignment]
        sampler = Sampler(paths.app_home)
        sampler.start()
        arbiter.start()
        try:
            command = {k: v for k, v in gen(paths, "a1").items()}
            r1 = arb.GpuRequest(id="a1", host="chatterbox", command=command,
                                priority=arb.INTERACTIVE)
            res1 = await asyncio.wait_for(arbiter.run(r1), 60)
            assert res1.ok and res1.cmd == "tts.generate", res1
            assert Path(command["out_wav"]).exists()
            r2 = arb.GpuRequest(id="a2", host="nq", command=load(V3),
                                priority=arb.INTERACTIVE, switch=arb.SWITCH_NOW)
            res2 = await asyncio.wait_for(arbiter.run(r2), 60)
            assert res2.ok, res2
            assert pool.current() == "nq" and pool.models("nq") == {V3}
            assert guard.triggers() == ["context", "context"]   # each host's first load
            assert [(s["host"], s["cmd"]) for s in sections] == [
                ("chatterbox", "load"), ("chatterbox", "tts.generate"), ("nq", "load")]
            assert [r["reason"] for r in lab.sections] == [HP.SWITCH]
            assert lease.section is None
        finally:
            await arbiter.close()
            await sampler.stop()
        assert sampler.max == 1

    run(lab, main)


class _Wanting:
    """``wanted`` over the arbiter's queue, as the engine wires it."""

    def __init__(self, arbiter: arb.GpuArbiter) -> None:
        self.arbiter = arbiter

    def __contains__(self, host: object) -> bool:
        return any(r.host == host for r in self.arbiter.waiting())

    def clear(self) -> None:
        pass


@pytest.fixture(autouse=True)
def _no_leftover_hosts(paths: Paths) -> Iterator[None]:
    """Every host a test starts is gone when it ends (§9.1 rule 6)."""
    yield
    left = Sampler(paths.app_home).scan()
    assert left == [], f"host processes left running: {left}"
