"""The TTS host under faults, cancels, lease waits and drains (SPEC §8.10, §8.11, §9.5.3, §9.7.1).

The fault, cancel and drain cases of §9.7.1 row 2's ``test_gpu_worker_fake.py`` inventory, in this
sibling file (plan D9). Real host processes (``gpu_worker --host chatterbox --fake``) run on a
temporary lease directory and the test plays the engine, using ``Host`` from the host-basics file.
Covered:

- cancel in every place of §8.11.1: queued, lease_wait, section (step), after_call (a library
  that swallows the stop), a finished command (nothing); no output file is left;
- ``oom`` (not fatal); ``cuda`` at generate, load and prepare (fatal, exit 2, the lease still
  held, the ledger section left open); ``crash`` (SIGKILL of itself, no event);
  ``hang`` (stacks on SIGUSR1, SIGTERM and cancel ignored until it ends);
- lease waits: ``waiting`` and ``holder`` events, ``lease_wait_s`` giving ``lease_timeout``, a
  cancelled wait never taking the lease, a wait ending with ``acquired``;
- drains: stdin EOF (idle, with a model, mid-generation with a queued command), SIGTERM and
  SIGINT, a drain waiting for another app's section, never calling ``LOCK_UN``;
- parent gone at start (exit 3); PDEATHSIG with stdin still open; an engine SIGKILLed.

Only processes these tests start are signalled, and only by these tests or the host itself. The
real lease directory is guarded (C10).
"""
from __future__ import annotations

import ctypes
import fcntl
import json
import os
import signal
import subprocess
import sys
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest

from voxpop_engine import fake_device, lease
from voxpop_engine import protocol as P
from voxpop_engine.lease import LeaseClient

from test_gpu_worker_fake import (  # noqa: F401  (fixtures are re-used by name)
    EN, ENGINE_DIR, HOST, MTL, NB, REAL_FLOCK, Host, _real_lease_guard, engine_fd,
    generate_fields, home, host_env, hosts, lease_dir, lease_states, ref_audio, start, voice)

SLOW = {"VOXPOP_FAKE_SEC_PER_SEC": "1.0"}      # wall time = audio time (about 4.5 s for TEXT)


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------

@pytest.fixture
def other_fd(lease_dir: Path, engine_fd: int) -> Iterator[int]:
    """Another open file description of the lock file: the sister app, or a second engine."""
    client = LeaseClient(lease_dir, fake=True)
    client.run_checks()
    fd = client.open_ofd()
    yield fd
    try:
        os.close(fd)
    except OSError:
        pass


def can_lock(fd: int) -> bool:
    """Try ``LOCK_EX`` on ``fd``; on success release it at once."""
    try:
        REAL_FLOCK(fd, NB)
    except BlockingIOError:
        return False
    REAL_FLOCK(fd, fcntl.LOCK_UN)
    return True


def lock(fd: int) -> None:
    REAL_FLOCK(fd, NB)


def unlock(fd: int) -> None:
    REAL_FLOCK(fd, fcntl.LOCK_UN)


def wait_for(predicate: Callable[[], bool], timeout: float, what: str,
             interval: float = 0.05) -> None:
    deadline = time.monotonic() + timeout
    while not predicate():
        assert time.monotonic() < deadline, f"timed out waiting for {what}"
        time.sleep(interval)


def pump(host: Host, predicate: Callable[[], bool], timeout: float, what: str) -> None:
    """Read host events until ``predicate()``."""
    deadline = time.monotonic() + timeout
    while not predicate():
        left = deadline - time.monotonic()
        assert left > 0, f"timed out waiting for {what}:\n{host.stderr}"
        assert not host._eof, f"the host's stdout closed while waiting for {what}:\n{host.stderr}"
        host._read(min(left, 0.2))


def wait_event(host: Host, req_id: str, ev: str, timeout: float = 30,
               **match: Any) -> dict[str, Any]:
    def found() -> dict[str, Any] | None:
        for e in host.events_for(req_id):
            if e["ev"] == ev and all(e.get(k) == v for k, v in match.items()):
                return e
        return None

    pump(host, lambda: found() is not None, timeout, f"{ev} {match} for {req_id}")
    event = found()
    assert event is not None
    return event


def exit_code(host: Host, timeout: float = 30) -> int:
    """The host's exit code; its remaining stdout and stderr are read first."""
    code = host.proc.wait(timeout)
    while not host._eof and host._read(5):
        pass
    host._err_thread.join(5)
    return code


def send_generate(host: Host, name: str, home: Path, req_id: str, **fields: Any) -> None:
    host.send({"cmd": "tts.generate", "req_id": req_id,
               **generate_fields(home, name, **fields)})


def tmp_files(home: Path) -> list[str]:
    return sorted(p.name for p in (home / "tmp").iterdir())


def ledger(home: Path) -> list[fake_device.LedgerEntry]:
    return fake_device.parse_ledger(fake_device.ledger_path(home).read_text())


def kinds(home: Path, req_id: str) -> list[str]:
    return [e.kind for e in ledger(home) if e.req_id == req_id]


# ---------------------------------------------------------------------------
# Cancel (§8.11.1)
# ---------------------------------------------------------------------------

def test_cancel_a_queued_command_never_starts_it(start: Any, home: Path) -> None:
    host = start(**SLOW)
    host.done("load", model_key=EN)
    host.take_lease()
    try:
        send_generate(host, "a", home, "gen:a")
        wait_event(host, "gen:a", "lease", state="acquired")
        send_generate(host, "b", home, "gen:b")
        host.send({"cmd": "cancel", "req_id": "x:1", "target": "gen:b"})
        answer = host.terminal("x:1", 5)
        assert (answer["ev"], answer["target"], answer["found"]) == ("done", "gen:b", True)
        cancelled = host.terminal("gen:b", 5)
        assert (cancelled["ev"], cancelled["cmd"], cancelled["at"]) == (
            "cancelled", "tts.generate", "queued")
        assert host.terminal("gen:a", 30)["ev"] == "done"       # the running one is untouched
    finally:
        host.release_lease()
    assert lease_states(host.events_for("gen:b")) == []          # never reached the lease
    assert kinds(home, "gen:b") == []
    assert tmp_files(home) == ["a.wav"]
    assert host.close() == P.EXIT_OK


def test_cancel_while_waiting_for_the_lease_never_takes_it(start: Any, home: Path,
                                                           engine_fd: int, other_fd: int,
                                                           lease_dir: Path) -> None:
    host = start()
    host.done("load", model_key=EN)
    lock(other_fd)                                    # another app is in its section
    try:
        send_generate(host, "w", home, "gen:w")
        waiting = wait_event(host, "gen:w", "lease", state="waiting")
        assert waiting["waited_s"] >= 0
        host.send({"cmd": "cancel", "req_id": "x:1", "target": "gen:w"})
        cancelled = host.terminal("gen:w", 5)
        assert (cancelled["ev"], cancelled["at"]) == ("cancelled", "lease_wait")
        assert "acquired" not in lease_states(host.events_for("gen:w"))
        assert kinds(home, "gen:w") == []
        ping = host.done("ping")
        assert (ping["state"], ping["lease_held"]) == ("idle", False)
        assert not can_lock(engine_fd)                # the other app still holds it, untouched
    finally:
        unlock(other_fd)
    assert can_lock(engine_fd)                        # and the host never took it
    assert tmp_files(home) == []
    assert host.close() == P.EXIT_OK


def test_cancel_in_a_section_stops_at_the_next_step_and_leaves_no_output(start: Any,
                                                                         home: Path) -> None:
    host = start(**SLOW)
    host.done("load", model_key=EN)
    host.take_lease()
    try:
        send_generate(host, "s", home, "gen:s")
        wait_event(host, "gen:s", "lease", state="acquired")
        time.sleep(0.4)
        sent = time.monotonic()
        host.send({"cmd": "cancel", "req_id": "x:1", "target": "gen:s"})
        cancelled = host.terminal("gen:s", 10)
        assert time.monotonic() - sent < 2.0          # the next step, not the end of the call
        assert (cancelled["ev"], cancelled["at"]) == ("cancelled", "section")
    finally:
        host.release_lease()
    assert tmp_files(home) == []                      # no output file, no .part
    assert kinds(home, "gen:s") == ["enter", "exit"]  # the section ended normally
    assert host.done("ping")["state"] == "idle"
    again = host.done("tts.generate", **generate_fields(home, "s2"))
    assert Path(again["out_wav"]).exists()            # the host is fine afterwards
    assert host.close() == P.EXIT_OK


SWALLOW_LAUNCHER = r'''
import sys
from voxpop_engine import gpu_worker

class Swallow:
    """A library that swallows the stop exception: the call runs to its end."""
    def __init__(self, ctx):
        self._ctx = ctx
    def __getattr__(self, name):
        return getattr(self._ctx, name)
    def step(self):
        pass

real = gpu_worker.FakeAdapter.generate
gpu_worker.FakeAdapter.generate = lambda self, model, job, ctx, faults: real(
    self, model, job, Swallow(ctx), faults)
gpu_worker.main(sys.argv[1:])
'''


def test_cancel_after_the_call_discards_the_output(home: Path, engine_fd: int,
                                                   hosts: list[Host]) -> None:
    argv = [sys.executable, "-c", SWALLOW_LAUNCHER, "--host", HOST, "--home", str(home),
            "--fake", "--lease-fd", str(engine_fd)]
    host = Host(home, engine_fd, env=SLOW, argv=argv)
    hosts.append(host)
    host.done("load", model_key=EN)
    host.take_lease()
    try:
        send_generate(host, "c", home, "gen:c")
        wait_event(host, "gen:c", "lease", state="acquired")
        time.sleep(0.3)
        host.send({"cmd": "cancel", "req_id": "x:1", "target": "gen:c"})
        cancelled = host.terminal("gen:c", 30)         # cancel wins after the library call
        assert (cancelled["ev"], cancelled["at"]) == ("cancelled", "after_call")
    finally:
        host.release_lease()
    assert tmp_files(home) == []
    assert kinds(home, "gen:c") == ["enter", "exit"]
    assert host.done("ping")["state"] == "idle"
    assert host.close() == P.EXIT_OK


def test_cancel_of_a_finished_or_unknown_command_does_nothing(start: Any, home: Path) -> None:
    host = start()
    host.done("load", model_key=EN)
    done = host.done("tts.generate", **generate_fields(home, "f"), req_id="gen:f")
    answer = host.done("cancel", target="gen:f")
    assert answer["found"] is False
    assert host.done("cancel", target="never:1")["found"] is False
    assert [e["ev"] for e in host.events_for("gen:f")] == ["lease", "done"]
    assert Path(done["out_wav"]).exists()
    assert host.close() == P.EXIT_OK


# ---------------------------------------------------------------------------
# Faults (§9.5.3): oom, cuda, crash, hang
# ---------------------------------------------------------------------------

def test_oom_is_an_error_but_not_fatal(start: Any, home: Path) -> None:
    host = start()
    host.done("load", model_key=EN)
    events = host.run("tts.generate", **generate_fields(
        home, "o", fault=[{"name": "oom", "at": "generate"}]))
    assert [e["ev"] for e in events] == ["lease", "error"]
    error = events[-1]
    assert (error["code"], error["fatal"]) == ("oom", False)
    assert P.event_problems(error) == []
    assert tmp_files(home) == []
    assert kinds(home, events[0]["req_id"]) == ["enter", "exit"]
    assert host.proc.poll() is None
    ping = host.done("ping")
    assert [m["model_key"] for m in ping["loaded"]] == [EN]      # still loaded
    assert Path(host.done("tts.generate", **generate_fields(home, "o2"))["out_wav"]).exists()
    assert host.close() == P.EXIT_OK


def cuda_case(where: str, home: Path, ref: str) -> tuple[str, str, dict[str, Any]]:
    """(preparation, cmd, fields) of a command that hits a fatal ``cuda`` fault at ``where``."""
    if where == "load":
        return "", "load", {"model_key": EN, "fault": [{"name": "cuda", "at": "load",
                                                          "value": 0.5}]}
    if where == "prepare":
        return "load", "voice.prepare", {
            "model_key": EN, "voice_key": voice(1), "ref_audio": [ref],
            "fault": [{"name": "cuda", "at": "prepare", "value": 0.5}]}
    return "load", "tts.generate", generate_fields(
        home, "cu", fault=[{"name": "cuda", "at": "generate", "value": 0.5}])


@pytest.mark.parametrize("where", ["generate", "load", "prepare"])
def test_cuda_is_fatal_exit_2_holding_the_lease(where: str, start: Any, home: Path,
                                                engine_fd: int, other_fd: int,
                                                ref_audio: str) -> None:
    host = start(**SLOW)
    setup, cmd, fields = cuda_case(where, home, ref_audio)
    if setup:
        host.done(setup, model_key=EN)
    req_id = "bad:1"
    host.take_lease()
    host.send({"cmd": cmd, "req_id": req_id, **fields})
    error = host.terminal(req_id, 30)
    assert (error["ev"], error["code"], error["fatal"]) == ("error", "cuda", True)
    assert P.event_problems(error) == []
    assert exit_code(host) == P.EXIT_FATAL_CUDA                # at once, with no drain
    assert host.events[-1] is error                            # nothing follows the error
    assert "released" not in lease_states(host.events_for(req_id))
    assert tmp_files(home) == []
    # The section is left open and the lease is still held: by the engine's side of the shared
    # open file description, since the host never unlocks (§8.12.1, §10.3.6).
    assert kinds(home, req_id) == ["enter"]
    assert not can_lock(other_fd)
    unlock(engine_fd)                                          # the engine's own release
    assert can_lock(other_fd)


def test_crash_kills_the_host_with_no_event(start: Any, home: Path, engine_fd: int,
                                            other_fd: int) -> None:
    host = start(**SLOW)
    host.done("load", model_key=EN)
    host.take_lease()
    send_generate(host, "k", home, "gen:k", fault=[{"name": "crash", "value": 0.3}])
    wait_event(host, "gen:k", "lease", state="acquired")
    assert exit_code(host) == -signal.SIGKILL                  # it SIGKILLed itself
    assert [e["ev"] for e in host.events_for("gen:k")] == ["lease"]   # no terminal event
    assert tmp_files(home) == []
    assert kinds(home, "gen:k") == ["enter"]                   # never wrote an exit
    assert not can_lock(other_fd)                              # the engine's OFD still holds
    unlock(engine_fd)
    assert can_lock(other_fd)
    # The ledger replays clean once the killed pid's death closes its section (§9.6.4).
    assert fake_device.replay_ledger(ledger(home), crashed={host.proc.pid: time.monotonic_ns()}) == []


def test_hang_ignores_cancel_and_sigterm_and_dumps_stacks_on_sigusr1(start: Any,
                                                                     home: Path) -> None:
    host = start()
    host.done("load", model_key=EN)
    host.take_lease()
    try:
        send_generate(host, "h", home, "gen:h", fault=[{"name": "hang", "value": 3.0}])
        wait_event(host, "gen:h", "lease", state="acquired")
        hung_from = time.monotonic()
        time.sleep(0.3)
        os.kill(host.proc.pid, signal.SIGUSR1)         # the one signal a hung host answers
        wait_for(lambda: "most recent call first" in host.stderr, 5, "a stack dump")
        assert "sleep" in host.stderr or "_hang" in host.stderr
        os.kill(host.proc.pid, signal.SIGTERM)         # ignored while hung
        host.send({"cmd": "cancel", "req_id": "x:1", "target": "gen:h"})
        time.sleep(1.0)
        assert host.proc.poll() is None
        assert not [e for e in host.events_for("gen:h") if e["ev"] in P.TERMINAL_EVENTS]
        end = host.terminal("gen:h", 15)               # only when the hang is over
        assert time.monotonic() - hung_from >= 2.5
        assert (end["ev"], end["at"]) == ("cancelled", "section")   # then the cancel wins
    finally:
        host.release_lease()
    assert host.proc.poll() is None                    # SIGTERM never drained it
    assert tmp_files(home) == []
    assert host.close() == P.EXIT_OK


# ---------------------------------------------------------------------------
# Lease waits (§8.10 items 3 and 4)
# ---------------------------------------------------------------------------

def test_a_wait_reports_the_holder_then_acquires_when_it_is_released(
        start: Any, home: Path, engine_fd: int, other_fd: int, lease_dir: Path) -> None:
    host = start()
    host.done("load", model_key=EN)
    lock(other_fd)
    try:
        send_generate(host, "q", home, "gen:q")
        waiting = wait_event(host, "gen:q", "lease", state="waiting")
        assert waiting["holder"]["pid"] == os.getpid()   # found from the lock, no note yet
        assert waiting["holder"]["purpose"] is None
        ticks = lease.start_ticks(os.getpid())
        assert ticks is not None
        lease.write_holder_note(lease_dir, lease.Note(
            app=lease.SISTER_APP, pid=os.getpid(), pid_start_ticks=ticks, purpose="generate",
            since=lease.instant(), host="worker"))
        holder = wait_event(host, "gen:q", "lease", timeout=10, state="holder")
        assert holder["holder"]["app"] == lease.SISTER_APP
        assert holder["holder"]["pid"] == os.getpid()
        assert holder["waited_s"] > 0
        assert not [e for e in host.events_for("gen:q") if e["ev"] in P.TERMINAL_EVENTS]
    finally:
        unlock(other_fd)
        lease.delete_holder_note(lease_dir)
    acquired = wait_event(host, "gen:q", "lease", state="acquired")
    assert 0 < acquired["waited_s"] < 10
    done = host.terminal("gen:q", 30)
    assert done["ev"] == "done" and done["lease_wait_s"] == acquired["waited_s"]
    assert [e["state"] for e in host.events_for("gen:q") if e["ev"] == "lease"][:2] == [
        "waiting", "holder"]
    unlock(engine_fd)                                  # the engine's release after the terminal
    assert host.close() == P.EXIT_OK


def test_lease_wait_s_ends_a_wait_with_lease_timeout(start: Any, home: Path, engine_fd: int,
                                                     other_fd: int) -> None:
    host = start()
    host.done("load", model_key=EN)
    lock(other_fd)
    try:
        send_generate(host, "t", home, "gen:t", lease_wait_s=0.6)
        error = host.terminal("gen:t", 10)
        assert (error["ev"], error["code"], error["fatal"]) == ("error", "lease_timeout", False)
        assert error["details"]["waited_s"] >= 0.6
        assert [s for s in lease_states(host.events_for("gen:t"))] == ["waiting"]
        assert host.proc.poll() is None
        assert host.done("ping")["lease_held"] is False
    finally:
        unlock(other_fd)
    assert can_lock(engine_fd)
    assert tmp_files(home) == []
    assert host.close() == P.EXIT_OK


# ---------------------------------------------------------------------------
# Drain (§8.11.4)
# ---------------------------------------------------------------------------

def test_stdin_eof_drains_a_host_with_a_model_and_never_unlocks(
        start: Any, home: Path, engine_fd: int, other_fd: int, lease_dir: Path) -> None:
    host = start()
    host.done("load", model_key=EN)
    assert host.proc.stdin is not None
    host.proc.stdin.close()                            # the engine died without a shutdown
    assert exit_code(host) == P.EXIT_DRAINED
    assert "draining" in host.stderr
    shutdown = [e for e in host.events if e["ev"] == "models"][-1]
    assert (shutdown["reason"], shutdown["loaded"]) == ("shutdown", [])   # unloaded everything
    assert host.events[-1]["ev"] == "models"
    # It took the lease for the teardown (engine gone) and never unlocked it: the shared open
    # file description still holds it, and its holder note is deleted.
    assert not can_lock(other_fd)
    assert lease.read_holder_note(lease_dir) is None
    unlock(engine_fd)
    assert can_lock(other_fd)
    assert kinds(home, gpu_worker_teardown()) == ["enter", "exit"]


def gpu_worker_teardown() -> str:
    from voxpop_engine import gpu_worker
    return gpu_worker.TEARDOWN_SECTION


def test_a_drain_with_no_cuda_context_exits_at_once_and_takes_no_lease(
        start: Any, home: Path, other_fd: int) -> None:
    host = start()                                     # nothing loaded: no context exists
    assert host.proc.stdin is not None
    host.proc.stdin.close()
    assert exit_code(host, 10) == P.EXIT_DRAINED
    assert [e["ev"] for e in host.events] == ["ready"]
    assert can_lock(other_fd)
    assert not fake_device.ledger_path(home).exists() or ledger(home) == []


def test_stdin_eof_mid_generation_stops_it_and_refuses_the_queue(
        start: Any, home: Path, engine_fd: int, other_fd: int) -> None:
    host = start(**SLOW)
    host.done("load", model_key=EN)
    host.take_lease()
    send_generate(host, "d1", home, "gen:1")
    wait_event(host, "gen:1", "lease", state="acquired")
    send_generate(host, "d2", home, "gen:2")           # queued behind it
    time.sleep(0.3)
    assert host.proc.stdin is not None
    host.proc.stdin.close()
    assert exit_code(host) == P.EXIT_DRAINED
    first = host.terminal("gen:1", 1)
    assert (first["ev"], first["at"]) == ("cancelled", "section")   # §8.11.1, then the drain
    second = host.terminal("gen:2", 1)
    assert (second["ev"], second["code"], second["fatal"]) == ("error", "shutting_down", False)
    assert tmp_files(home) == []
    assert kinds(home, "gen:1") == ["enter", "exit"]
    assert not can_lock(other_fd)                      # still held: the drain never unlocks
    unlock(engine_fd)
    assert can_lock(other_fd)


@pytest.mark.parametrize("sig", [signal.SIGTERM, signal.SIGINT])
def test_a_signal_drains_an_idle_host_with_a_model(sig: signal.Signals, start: Any, home: Path,
                                                   other_fd: int) -> None:
    host = start()
    host.done("load", model_key=EN)
    os.kill(host.proc.pid, sig)                        # our own host
    assert exit_code(host) == P.EXIT_DRAINED
    assert f"received {sig.name}; draining" in host.stderr
    shutdown = [e for e in host.events if e["ev"] == "models"][-1]
    assert (shutdown["reason"], shutdown["loaded"]) == ("shutdown", [])
    assert not can_lock(other_fd)                      # it took the lease and never unlocked


def test_sigterm_mid_generation_ends_it_as_cancelled_then_drains(
        start: Any, home: Path, engine_fd: int, other_fd: int) -> None:
    host = start(**SLOW)
    host.done("load", model_key=EN)
    host.take_lease()
    send_generate(host, "m", home, "gen:m")
    wait_event(host, "gen:m", "lease", state="acquired")
    time.sleep(0.3)
    os.kill(host.proc.pid, signal.SIGTERM)
    assert exit_code(host) == P.EXIT_DRAINED
    cancelled = host.terminal("gen:m", 1)
    assert (cancelled["ev"], cancelled["at"]) == ("cancelled", "section")
    assert tmp_files(home) == []
    assert not can_lock(other_fd)
    unlock(engine_fd)


def test_a_drain_waits_for_another_apps_section_before_tearing_down(
        start: Any, home: Path, engine_fd: int, other_fd: int) -> None:
    host = start()
    host.done("load", model_key=EN)
    lock(other_fd)                                     # the sister app's section
    try:
        os.kill(host.proc.pid, signal.SIGTERM)
        wait_for(lambda: "waiting for the GPU lease before tearing down" in host.stderr,
                 5, "the drain's lease wait")
        time.sleep(1.5)
        assert host.proc.poll() is None                # no time limit: it keeps waiting
        assert [e["reason"] for e in host.events if e["ev"] == "models"] == ["load"]   # not yet
    finally:
        unlock(other_fd)
    assert exit_code(host, 20) == P.EXIT_DRAINED       # now it takes the lease and tears down
    assert [e for e in host.events if e["ev"] == "models"][-1]["loaded"] == []
    assert not can_lock(other_fd)                      # held through the shared OFD, not unlocked
    unlock(engine_fd)


# ---------------------------------------------------------------------------
# The parent: gone at start, PDEATHSIG, an engine SIGKILLed (§8.3 steps 4-5)
# ---------------------------------------------------------------------------

def test_a_host_whose_parent_is_already_gone_exits_3(home: Path, engine_fd: int) -> None:
    other_pid = str(os.getpid() + 1)                   # not this test, the host's real parent
    host = Host(home, engine_fd, env={"VOXPOP_PARENT_PID": other_pid}, wait_ready=False)
    try:
        assert exit_code(host, 20) == P.EXIT_ORPHANED
        assert not [e for e in host.events if e["ev"] == "ready"]
    finally:
        if host.proc.poll() is None:
            host.proc.kill()
            host.proc.wait(10)


ENGINE_LAUNCHER = r'''
import json, os, subprocess, sys, time
cfg = json.loads(sys.argv[1])
os.environ["VOXPOP_PARENT_PID"] = str(os.getpid())        # this process plays the engine
stdin = None if cfg["inherit_stdin"] else subprocess.PIPE
child = subprocess.Popen(cfg["cmd"], pass_fds=(cfg["fd"],), stdin=stdin)
if stdin is not None:        # this engine owns the pipe: it loads a model itself
    child.stdin.write((json.dumps({"cmd": "load", "req_id": "e:1", "model_key": cfg["model"]})
                       + chr(10)).encode())
    child.stdin.flush()
time.sleep(600)
'''


class SubReaper:
    """Make this test process the reaper of orphans, so it can read a drained host's exit code
    after its parent (the stand-in engine) is SIGKILLed."""
    PR_SET_CHILD_SUBREAPER = 36

    def __enter__(self) -> "SubReaper":
        libc = ctypes.CDLL(None, use_errno=True)
        if libc.prctl(self.PR_SET_CHILD_SUBREAPER, 1, 0, 0, 0) != 0:
            pytest.skip("PR_SET_CHILD_SUBREAPER is unavailable")
        self.libc = libc
        return self

    def __exit__(self, *exc: object) -> None:
        self.libc.prctl(self.PR_SET_CHILD_SUBREAPER, 0, 0, 0, 0)


def reaped_exit_code(pid: int, timeout: float) -> int:
    deadline = time.monotonic() + timeout
    while True:
        got, status = os.waitpid(pid, os.WNOHANG)
        if got == pid:
            return os.waitstatus_to_exitcode(status)
        assert time.monotonic() < deadline, f"host {pid} did not exit after its engine died"
        time.sleep(0.05)


def run_engine_kill(home: Path, engine_fd: int, hosts: list[Host], *, inherit_stdin: bool,
                    other_fd: int, lease_dir: Path) -> Host:
    """Start a stand-in engine that starts a host, load a model, SIGKILL the engine, and check
    the host drains: exit 4, models unloaded, lease not unlocked, holder note gone."""
    cmd = [sys.executable, "-m", "voxpop_engine.gpu_worker", "--host", HOST, "--home", str(home),
           "--fake", "--lease-fd", str(engine_fd)]
    cfg = json.dumps({"cmd": cmd, "fd": engine_fd, "inherit_stdin": inherit_stdin, "model": EN})
    engine = Host(home, engine_fd, argv=[sys.executable, "-c", ENGINE_LAUNCHER, cfg])
    hosts.append(engine)
    host_pid = int(engine.ready["pid"])
    assert host_pid != engine.proc.pid
    try:
        if inherit_stdin:        # the test holds the host's stdin: no EOF when the engine dies
            engine.done("load", model_key=EN)
        else:                    # the engine's pipe: its death gives EOF as well as PDEATHSIG
            pump(engine, lambda: any(e["ev"] == "models" and e["reason"] == "load"
                                     for e in engine.events), 30, "the engine's load")
        engine.proc.kill()                              # the stand-in engine, which we started
        engine.proc.wait(10)
        code = reaped_exit_code(host_pid, 30)
        while not engine._eof and engine._read(5):
            pass
        assert code == P.EXIT_DRAINED
        return engine
    finally:
        try:
            os.kill(host_pid, 0)
        except OSError:
            pass
        else:                                           # a host this test started
            os.kill(host_pid, signal.SIGKILL)


def test_pdeathsig_drains_a_host_whose_engine_dies_with_stdin_still_open(
        home: Path, engine_fd: int, other_fd: int, lease_dir: Path, hosts: list[Host]) -> None:
    with SubReaper():
        engine = run_engine_kill(home, engine_fd, hosts, inherit_stdin=True,
                                 other_fd=other_fd, lease_dir=lease_dir)
    assert engine.proc.stdin is not None and not engine.proc.stdin.closed   # never saw EOF
    assert "received SIGTERM; draining" in engine.stderr                    # PDEATHSIG's signal
    shutdown = [e for e in engine.events if e["ev"] == "models"][-1]
    assert (shutdown["reason"], shutdown["loaded"]) == ("shutdown", [])
    assert not can_lock(other_fd)                       # drained without unlocking
    assert lease.read_holder_note(lease_dir) is None    # the teardown note is deleted
    unlock(engine_fd)
    assert can_lock(other_fd)


def test_an_engine_sigkilled_takes_its_host_with_it_by_draining(
        home: Path, engine_fd: int, other_fd: int, lease_dir: Path, hosts: list[Host]) -> None:
    with SubReaper():
        engine = run_engine_kill(home, engine_fd, hosts, inherit_stdin=False,
                                 other_fd=other_fd, lease_dir=lease_dir)
    assert "draining" in engine.stderr                  # EOF and PDEATHSIG both mean a drain
    assert lease.read_holder_note(lease_dir) is None
    assert not [e for e in engine.events if e["ev"] == "error"]
    assert not can_lock(other_fd)
    unlock(engine_fd)
