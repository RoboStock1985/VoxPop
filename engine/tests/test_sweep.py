"""The start-up sweep (SPEC 10.4.8; 4.5 step 7; 10.11.2 tests 10 and 11), on fakes.

Two kinds of test:

* ``World``: a fake ``/proc`` built from ``fixtures/sweep/<name>.json``, with a fake clock and a
  fake ``kill`` that acts on it as each fixture process says (``on_term``). Each process states
  what the sweep must do to it (``expect``). No real signal is sent: ``os.kill`` itself fails
  during these tests, because fixture pids may be real processes on this machine.
* Real processes: dummy ``voxpop_engine`` modules in a temporary folder (an engine, a GPU host,
  an NQ worker) holding a real ``flock`` on a lock file in the test's own lease directory. The
  sweep scans the real ``/proc``, matches only this test's app home, and may signal only the
  pids this test started.

The sister app's names are built from fragments (tests/test_hygiene.py scans for them).
"""
from __future__ import annotations

import json
import logging
import os
import shutil
import signal
import subprocess
import sys
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from voxpop_engine import config, lease, lifecycle

FIXTURES = Path(__file__).parent / "fixtures" / "sweep"
SISTER = "lyre" + "bird"
SISTER_REPO = "Music" + "Prompter"
SISTER_ENV_PREFIX = "L" + "B_"
TERM, KILL = signal.SIGTERM, signal.SIGKILL
EXPECT = {"none": [], "term": [TERM], "kill": [TERM, KILL]}
LOGGER = "voxpop_engine.lifecycle"
STALE_TEXT = ("A previous VoxPop engine (pid 600) is still finishing GPU work. Wait a few minutes "
              "and start VoxPop again. If it doesn't stop, WSL may need a restart, which you run.")


@pytest.fixture
def lock_file(paths: config.Paths) -> Path:
    """The lease lock file of this test's own (fake) lease directory."""
    assert paths.lease_dir is not None
    paths.lease_dir.mkdir(parents=True, exist_ok=True)
    lock = paths.lease_dir / lease.LOCK_NAME
    lock.touch()
    return lock


def identity_of(path: Path) -> tuple[int, int]:
    st = path.stat()
    return st.st_dev, st.st_ino


def kill_messages(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [r.getMessage() for r in caplog.records
            if r.name == LOGGER and r.levelno == logging.WARNING and "SIGKILL" in r.getMessage()]


# ---------------------------------------------------------------------------------------------
# The fake /proc world
# ---------------------------------------------------------------------------------------------

class World:
    """A fake /proc built from a fixture, with a fake clock; signals act as the fixture says."""

    def __init__(self, base: Path, name: str, paths: config.Paths, lock: Path) -> None:
        dev, ino = identity_of(lock)
        self.identity = (dev, ino)
        self.lock_id = f"{os.major(dev):02x}:{os.minor(dev):02x}:{ino}"
        text = (FIXTURES / f"{name}.json").read_text(encoding="utf-8")
        for key, value in {"{APP}": str(paths.app_home), "{INSTALL}": str(paths.installs),
                           "{SISTER}": SISTER, "{SISTER_REPO}": SISTER_REPO,
                           "{SB_}": SISTER_ENV_PREFIX}.items():
            text = text.replace(key, value)
        spec = json.loads(text)
        self.paths, self.lock = paths, lock
        self.root = base / f"proc-{name}"
        self.root.mkdir()
        self.self_pid: int = spec.get("self_pid", -1)
        self.procs: dict[int, dict[str, Any]] = {p["pid"]: p for p in spec["procs"]}
        self.proc_locks: list[int] = list(spec.get("proc_locks", []))
        self.now = 0.0
        self.exit_at: dict[int, float] = {}
        self.signals: list[tuple[float, int, int]] = []   # (time, pid, signal)
        self.progress: list[tuple[float, str]] = []
        for p in spec["procs"]:
            self._materialise(p)
        self._write_locks()

    # -- building -----------------------------------------------------------------------------

    def _materialise(self, p: dict[str, Any]) -> None:
        d = self.root / str(p["pid"])
        d.mkdir()
        (d / "cmdline").write_bytes(b"".join(a.encode() + b"\0" for a in p["argv"]))
        (d / "environ").write_bytes(b"".join(f"{k}={v}".encode() + b"\0"
                                             for k, v in p["env"].items()))
        self._write_stat(p)
        os.symlink(p.get("cwd", "/"), d / "cwd")
        os.symlink(p.get("exe", "/usr/bin/python3"), d / "exe")
        (d / "fd").mkdir()
        (d / "fdinfo").mkdir()
        os.symlink("/dev/null", d / "fd" / "0")
        (d / "fdinfo" / "0").write_text("pos:\t0\nflags:\t0100002\nmnt_id:\t25\nino:\t5\n")
        if "lease" in p:
            self.set_lease(p["pid"], **p["lease"])

    def _write_stat(self, p: dict[str, Any]) -> None:
        # fields 3 (state) and 4 (ppid) ... 22 (start ticks); the name has a space
        rest = ([p.get("state", "S"), str(p["ppid"])] + ["0"] * 17
                + [str(p.get("ticks", 1000 + p["pid"])), "0"])
        (self.root / str(p["pid"]) / "stat").write_text(
            f"{p['pid']} (py thon) " + " ".join(rest) + "\n")

    def _write_locks(self) -> None:
        lines = [f"{n}: FLOCK  ADVISORY  WRITE {pid} {self.lock_id} 0 EOF"
                 for n, pid in enumerate(self.proc_locks, 1)]
        lines.append(f"{len(lines) + 1}: POSIX  ADVISORY  WRITE 77 00:1f:12 0 EOF")
        (self.root / "locks").write_text("\n".join(lines) + "\n")

    def set_lease(self, pid: int, held: bool, taker: int | None = None, fd: int | None = None,
                  deleted: bool = False) -> None:
        """Give ``pid`` an fd on the lease lock file; ``held``: its OFD holds the lock."""
        p = self.procs[pid]
        fd = fd if fd is not None else p.get("lease", {}).get("fd", 5)
        d = self.root / str(pid)
        link = d / "fd" / str(fd)
        if link.is_symlink():
            link.unlink()
        os.symlink(str(self.lock) + (" (deleted)" if deleted else ""), link)
        info = f"pos:\t0\nflags:\t02100002\nmnt_id:\t30\nino:\t{self.identity[1]}\n"
        if held:
            info += (f"lock:\t1: FLOCK  ADVISORY  WRITE {pid if taker is None else taker} "
                     f"{self.lock_id} 0 EOF\n")
        (d / "fdinfo" / str(fd)).write_text(info)

    def release_lease(self) -> None:
        """Nobody holds the lease (the fds stay open)."""
        for pid, p in self.procs.items():
            if "lease" in p and self.alive(pid):
                self.set_lease(pid, held=False)
        self.proc_locks = []
        self._write_locks()

    # -- looking ------------------------------------------------------------------------------

    def alive(self, pid: int) -> bool:
        return (self.root / str(pid)).is_dir()

    def sent(self, pid: int) -> list[int]:
        return [sig for _, p, sig in self.signals if p == pid]

    def when(self, pid: int, sig: int) -> float:
        return next(t for t, p, s in self.signals if p == pid and s == sig)

    def expectations_met(self) -> None:
        for pid, p in self.procs.items():
            if "expect" in p:
                assert self.sent(pid) == EXPECT[p["expect"]], f"pid {pid}: {p.get('note')}"

    # -- the sweep's kill, clock, sleep and progress ------------------------------------------

    def kill(self, pid: int, sig: int) -> None:
        if not self.alive(pid):
            raise ProcessLookupError(pid)
        self.signals.append((self.now, pid, sig))
        p = self.procs[pid]
        if sig == KILL:
            if p.get("state", "S") != "D":
                self._exit(pid)
            return
        if sig != TERM:
            return
        on_term = p.get("on_term", "exit")
        if on_term == "ignore":
            return
        if on_term == "D":
            p["state"] = "D"
            self._write_stat(p)
        elif on_term == "reuse":   # it exited and a new process got its pid
            p["ticks"] = 777_777
            self._write_stat(p)
        else:
            self.exit_at[pid] = self.now + (0.0 if on_term == "exit" else float(on_term))
            self._run_due()

    def clock(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        assert seconds >= 0
        self.now += seconds
        self._run_due()

    def say(self, message: str) -> None:
        self.progress.append((self.now, message))

    def _run_due(self) -> None:
        for pid, at in sorted(self.exit_at.items(), key=lambda item: item[1]):
            if at <= self.now + 1e-9:
                self._exit(pid)

    def _exit(self, pid: int) -> None:
        shutil.rmtree(self.root / str(pid))
        self.exit_at.pop(pid, None)
        for p in self.procs.values():
            if p["ppid"] == pid and self.alive(p["pid"]):
                p["ppid"] = 1   # reparented
                self._write_stat(p)
        if pid in self.proc_locks:
            self.proc_locks.remove(pid)
            self._write_locks()

    def sweep(self, **kwargs: Any) -> lifecycle.SweepResult:
        return lifecycle.sweep(self.paths, proc_root=self.root, self_pid=self.self_pid,
                               progress=self.say, kill=self.kill, clock=self.clock,
                               sleep=self.sleep, **kwargs)


@pytest.fixture
def world(tmp_path: Path, paths: config.Paths, lock_file: Path,
          monkeypatch: pytest.MonkeyPatch) -> Any:
    def refuse(pid: int, sig: int) -> None:
        raise AssertionError(f"a real signal {sig} to pid {pid}: fixture pids may be real")

    monkeypatch.setattr(os, "kill", refuse)

    def make(name: str) -> World:
        return World(tmp_path, name, paths, lock_file)
    return make


# ---------------------------------------------------------------------------------------------
# Test 11: the sweep fixtures
# ---------------------------------------------------------------------------------------------

def test_sister_app_and_other_apps_never_match(world: Any) -> None:
    w = world("sister")
    assert lifecycle.find_processes(w.paths, proc_root=w.root, self_pid=-1) == []
    holders = lease.find_holders(w.identity, w.root)
    assert holders is not None and holders.pids == (201,)   # the sister worker is in a section
    result = w.sweep()
    assert result.engines == [] and result.children == [] and result.killed == []
    assert w.signals == [] and w.progress == [] and w.now == 0.0
    assert not result.leftovers.occupies_tier1 and not result.wedged
    w.expectations_met()


def test_holder_gets_sigterm_only_and_lease_free_leftover_is_killed_after_10_s(
        world: Any, caplog: pytest.LogCaptureFixture) -> None:
    w = world("leftovers")
    with caplog.at_level(logging.WARNING, logger=LOGGER):
        result = w.sweep()
    w.expectations_met()
    assert sorted(i.pid for i in result.children) == [400, 401, 402, 403]
    assert {(i.pid, i.role) for i in result.children} >= {(402, "nq_worker"), (403, "helper")}
    assert [i.pid for i in result.killed] == [402]
    assert w.when(402, TERM) == 0.0 and w.when(402, KILL) == pytest.approx(10.0)
    assert w.now == pytest.approx(10.0)   # lease-involved ones are not waited for
    assert [m for _, m in w.progress] == ["Stopping 4 VoxPop processes left by an earlier run"]

    kills = kill_messages(caplog)
    assert len(kills) == 1
    for part in ("nq_worker 402", "lease free", "still running 10 s after SIGTERM",
                 "-m voxpop_engine.nq_worker"):
        assert part in kills[0]

    left = result.leftovers
    assert [(i.info.pid, i.lease) for i in left.finishing] == [(400, "holder"), (401, "waiting")]
    assert left.occupies_tier1
    assert left.status_texts() == [
        "a VoxPop host from an earlier run (pid 400) is finishing",
        "a VoxPop host from an earlier run (pid 401) is finishing"]
    w.sleep(15.0)                         # t = 25: 400 is still draining
    assert left.poll() == [] and [i.info.pid for i in left.finishing] == [400, 401]
    w.sleep(5.0)                          # t = 30: it has exited by itself
    left.poll()
    assert [i.info.pid for i in left.finishing] == [401]
    assert w.sent(400) == [TERM] and w.sent(401) == [TERM]


def test_descendant_holding_the_lease_makes_its_ancestor_lease_involved(world: Any) -> None:
    w = world("descendant")
    assert lifecycle.lease_involvement(500, w.root) == lifecycle.LEASE_HOLDER
    assert lifecycle.lease_involvement(501, w.root) == lifecycle.LEASE_HOLDER
    assert lifecycle.lease_involvement(502, w.root) == lifecycle.LEASE_FREE
    result = w.sweep()
    w.expectations_met()
    assert [i.pid for i in result.killed] == [502]
    assert [i.info.pid for i in result.leftovers.finishing] == [500]


def test_lease_involvement_with_a_deleted_lock_file(world: Any) -> None:
    w = world("killed_engine")
    w.set_lease(601, held=True, taker=0, deleted=True)
    assert lifecycle.lease_involvement(601, w.root) == lifecycle.LEASE_HOLDER
    w.set_lease(601, held=False, deleted=True)    # can't tell whether it is held: assume so
    assert lifecycle.lease_involvement(601, w.root) == lifecycle.LEASE_WAITING
    w.set_lease(601, held=False)                  # the lease is free
    assert lifecycle.lease_involvement(601, w.root) == lifecycle.LEASE_FREE


def test_reused_pid_is_never_signalled_again(world: Any) -> None:
    w = world("leftovers")
    w.procs[402]["on_term"] = "reuse"
    result = w.sweep()
    assert w.sent(402) == [TERM]   # same cmdline, other start ticks: no SIGKILL
    assert result.killed == []


def test_leftover_in_state_d_60_s_after_sigterm_wedges_the_lane(
        world: Any, caplog: pytest.LogCaptureFixture) -> None:
    w = world("leftovers")
    w.procs[402]["on_term"] = "D"
    with caplog.at_level(logging.WARNING, logger=LOGGER):
        result = w.sweep()
    assert w.sent(402) == [TERM, KILL]            # lease-free, so killed; stuck in D
    assert w.now == pytest.approx(12.0)           # 10 s grace, then 2 s waiting after SIGKILL
    assert any("survived SIGKILL" in r.getMessage() for r in caplog.records)
    left = result.leftovers
    assert [i.info.pid for i in left.running if i.killed] == [402]
    assert 402 not in [i.info.pid for i in left.finishing]
    w.sleep(59.0 - w.now)
    assert left.poll() == [] and not result.wedged
    w.sleep(1.0)                                  # 60 s after its SIGTERM
    assert [i.info.pid for i in left.poll()] == [402]
    assert result.wedged and left.poll() == []    # latched, reported once


# ---------------------------------------------------------------------------------------------
# Step 1: stale engines
# ---------------------------------------------------------------------------------------------

def test_lease_involved_stale_engine_is_never_killed_and_fails_the_start(world: Any) -> None:
    w = world("engine")
    with pytest.raises(lifecycle.StaleEngine) as caught:
        w.sweep()
    assert caught.value.code == "stale_engine" and caught.value.pid == 600
    assert caught.value.message == STALE_TEXT == str(caught.value)
    assert w.signals == [(0.0, 600, TERM)]        # SIGTERM only; its host is never signalled
    assert w.now == pytest.approx(90.0)           # it was waited for 90 s
    times = [t for t, _ in w.progress]            # a VP_STARTING line at least every 30 s
    assert times[0] == 0.0 and 90.0 - times[-1] <= 30.0
    assert all(b - a <= 30.0 for a, b in zip(times, times[1:]))
    assert w.progress[0][1] == "Waiting for a previous VoxPop engine (pid 600) to stop"


def test_lease_free_stale_engine_is_killed_after_90_s_then_its_host_after_10_s(
        world: Any, caplog: pytest.LogCaptureFixture) -> None:
    w = world("engine")
    w.release_lease()
    with caplog.at_level(logging.WARNING, logger=LOGGER):
        result = w.sweep()
    assert w.signals == [(0.0, 600, TERM), (90.0, 600, KILL), (90.0, 601, TERM),
                         (100.0, 601, KILL)]
    assert [(i.pid, i.role) for i in result.killed] == [(600, "engine"), (601, "gpu_host")]
    kills = kill_messages(caplog)
    assert len(kills) == 2 and all("lease free" in m for m in kills)
    assert "engine 600" in kills[0] and "still running 90 s after SIGTERM" in kills[0]
    assert "-m voxpop_engine --home" in kills[0]


def test_engine_that_stops_leaves_its_holding_host_to_finish(world: Any) -> None:
    w = world("engine")
    w.procs[600]["on_term"] = 5.0
    result = w.sweep()
    assert w.signals == [(0.0, 600, TERM), (5.0, 601, TERM)]
    assert result.killed == []
    assert [(i.info.pid, i.lease) for i in result.leftovers.finishing] == [(601, "holder")]


def test_engine_in_state_d_wedges_the_lane(world: Any) -> None:
    w = world("engine")
    w.release_lease()
    w.procs[600]["on_term"] = "D"
    result = w.sweep()
    assert w.sent(600) == [TERM, KILL]            # lease-free at 90 s, but stuck
    assert w.sent(601) == []                      # its engine still exists: not an orphan
    assert result.wedged and [i.info.pid for i in result.leftovers.wedged] == [600]
    assert result.leftovers.wedged[0].killed


# ---------------------------------------------------------------------------------------------
# Test 10: the engine was SIGKILLed mid-section
# ---------------------------------------------------------------------------------------------

def test_host_of_a_killed_engine_gets_sigterm_only_and_is_waited_for(world: Any) -> None:
    w = world("killed_engine")
    assert lease.find_lease_lock(w.identity, w.root) is None       # /proc/locks hides it
    holders = lease.find_holders(w.identity, w.root)
    assert holders is not None and holders.pids == (601,)         # fdinfo shows it
    result = w.sweep()
    w.expectations_met()
    assert w.now == 0.0 and result.killed == []
    left = result.leftovers
    assert left.occupies_tier1
    assert left.status_texts() == ["a VoxPop host from an earlier run (pid 601) is finishing"]
    w.sleep(19.0)
    left.poll()
    assert left.occupies_tier1                    # still draining, still holding the lease
    w.sleep(1.0)
    left.poll()
    assert not left.occupies_tier1 and left.running == []
    assert w.sent(601) == [TERM]


# ---------------------------------------------------------------------------------------------
# Real processes (tests 10 and 11)
# ---------------------------------------------------------------------------------------------

DUMMY_ENGINE = r'''
import fcntl, os, subprocess, sys, time
fd = os.open(os.environ.pop("DUMMY_LOCK"), os.O_RDWR)
fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)          # in a section: the engine holds the lease
env = dict(os.environ, VOXPOP_OWNER_HOME=os.environ["DUMMY_HOME"],
           VOXPOP_PARENT_PID=str(os.getpid()))
host = subprocess.Popen([sys.executable, "-m", "voxpop_engine.gpu_worker"], pass_fds=(fd,),
                        env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE)
assert host.stdout.readline() == b"ready\n"
print(f"ready {host.pid}", flush=True)
while True:
    time.sleep(0.05)
'''

DUMMY_WORKER = r'''
import fcntl, os, signal, time
lock = os.environ.get("DUMMY_LOCK")
if lock:                                                  # its own OFD, holding the lease
    fd = os.open(lock, os.O_RDWR)
    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
stopping = []
if os.environ.get("DUMMY_ON_TERM") == "ignore":
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
else:
    signal.signal(signal.SIGTERM, lambda *_: stopping.append(1))
print("ready", flush=True)
while not stopping:
    time.sleep(0.02)
time.sleep(float(os.environ.get("DUMMY_DRAIN_S", "0")))  # the drain keeps the lease until exit
marker = os.environ.get("DUMMY_MARKER")
if marker:
    with open(marker, "w") as out:
        out.write("drained")
os._exit(0)
'''

FAST = lifecycle.SweepTimes(engine_wait_s=5.0, child_grace_s=1.0, kill_wait_s=5.0, poll_s=0.05)


class Recorder:
    """The sweep's ``kill``: records, and signals only pids this test started."""

    def __init__(self, allowed: set[int]) -> None:
        self.allowed = allowed
        self.sent: list[tuple[int, int]] = []
        self.at: dict[tuple[int, int], float] = {}

    def __call__(self, pid: int, sig: int) -> None:
        assert pid in self.allowed, f"signal {sig} to pid {pid}, which this test did not start"
        self.sent.append((pid, sig))
        self.at[(pid, sig)] = time.monotonic()
        os.kill(pid, sig)


class Dummies:
    def __init__(self, folder: Path) -> None:
        self.folder = folder
        self.children: list[subprocess.Popen[bytes]] = []
        self.adopted: list[tuple[int, int]] = []   # (pid, start ticks) of grandchildren

    def start(self, module: str, env: dict[str, str], *args: str) -> subprocess.Popen[bytes]:
        base = {k: v for k, v in os.environ.items()
                if k not in ("VOXPOP_HOME", "VOXPOP_OWNER_HOME", "VOXPOP_PARENT_PID")}
        p = subprocess.Popen([sys.executable, "-m", module, *args], cwd=self.folder,
                             env={**base, **env}, stdin=subprocess.DEVNULL,
                             stdout=subprocess.PIPE)
        self.children.append(p)
        return p

    def adopt(self, pid: int) -> None:
        ticks = lease.start_ticks(pid)
        assert ticks is not None
        self.adopted.append((pid, ticks))

    def recorder(self) -> Recorder:
        return Recorder({p.pid for p in self.children} | {pid for pid, _ in self.adopted})

    def cleanup(self) -> None:
        for pid, ticks in self.adopted:
            if lease.process_matches(pid, ticks):
                os.kill(pid, KILL)
        for p in self.children:
            if p.poll() is None:
                p.kill()
            p.wait(timeout=10)
            if p.stdout is not None:
                p.stdout.close()


@pytest.fixture
def dummies(tmp_path: Path) -> Iterator[Dummies]:
    pkg = tmp_path / "dummy" / "voxpop_engine"
    pkg.mkdir(parents=True)
    (pkg / "__init__.py").write_text("")
    (pkg / "__main__.py").write_text(DUMMY_ENGINE)
    (pkg / "gpu_worker.py").write_text(DUMMY_WORKER)
    (pkg / "nq_worker.py").write_text(DUMMY_WORKER)
    d = Dummies(tmp_path / "dummy")
    try:
        yield d
    finally:
        d.cleanup()


def test_real_host_of_a_sigkilled_engine_drains_with_sigterm_only(
        paths: config.Paths, dummies: Dummies, lock_file: Path, tmp_path: Path) -> None:
    marker = tmp_path / "drained"
    engine = dummies.start("voxpop_engine", {
        "DUMMY_LOCK": str(lock_file), "DUMMY_HOME": str(paths.app_home),
        "DUMMY_DRAIN_S": "1.0", "DUMMY_MARKER": str(marker)}, "--home", str(paths.app_home))
    assert engine.stdout is not None
    ready, host_pid = engine.stdout.readline().split()
    assert ready == b"ready"
    host = int(host_pid)
    dummies.adopt(host)
    found = {i.pid: i.role for i in lifecycle.find_processes(paths)}
    assert found == {engine.pid: "engine", host: "gpu_host"}

    engine.kill()                                 # SIGKILLed mid-section
    engine.wait(timeout=10)
    holders = lease.find_holders(identity_of(lock_file))
    assert holders is not None and host in holders.pids   # the host's OFD keeps the lease

    signals = dummies.recorder()
    result = lifecycle.sweep(paths, kill=signals, times=FAST)
    assert signals.sent == [(host, TERM)]
    assert result.engines == [] and [i.pid for i in result.children] == [host]
    assert result.killed == []
    left = result.leftovers
    assert [(i.info.pid, i.lease) for i in left.finishing] == [(host, "holder")]

    deadline = time.monotonic() + 20              # the next engine waits for it to exit
    while time.monotonic() < deadline:
        left.poll()
        if not left.occupies_tier1:
            break
        time.sleep(0.05)
    assert not left.occupies_tier1
    assert marker.read_text() == "drained"        # it drained and exited by itself
    assert lease.find_holders(identity_of(lock_file)) is None
    assert signals.sent == [(host, TERM)]         # never SIGKILL


def test_real_lease_free_orphan_is_killed_after_its_grace_and_holder_is_not(
        paths: config.Paths, dummies: Dummies, lock_file: Path,
        caplog: pytest.LogCaptureFixture) -> None:
    gone = subprocess.Popen([sys.executable, "-c", "pass"])
    gone.wait(timeout=10)                         # an engine pid that has gone
    marks = {"VOXPOP_OWNER_HOME": str(paths.app_home), "VOXPOP_PARENT_PID": str(gone.pid),
             "DUMMY_ON_TERM": "ignore"}
    free = dummies.start("voxpop_engine.nq_worker", marks)
    holder = dummies.start("voxpop_engine.gpu_worker", {**marks, "DUMMY_LOCK": str(lock_file)})
    for p in (free, holder):
        assert p.stdout is not None and p.stdout.readline() == b"ready\n"

    signals = dummies.recorder()
    with caplog.at_level(logging.WARNING, logger=LOGGER):
        result = lifecycle.sweep(paths, kill=signals, times=FAST)
    assert sorted(signals.sent) == sorted([(free.pid, TERM), (holder.pid, TERM),
                                           (free.pid, KILL)])
    assert signals.at[(free.pid, KILL)] - signals.at[(free.pid, TERM)] >= FAST.child_grace_s
    assert free.wait(timeout=10) == -KILL
    assert holder.poll() is None                  # the lease holder runs on: SIGTERM only
    assert [i.pid for i in result.killed] == [free.pid]
    assert [(i.info.pid, i.lease) for i in result.leftovers.finishing] == [(holder.pid, "holder")]
    kills = kill_messages(caplog)
    assert len(kills) == 1
    for part in (f"nq_worker {free.pid}", "lease free", "after SIGTERM",
                 "-m voxpop_engine.nq_worker"):
        assert part in kills[0]
