"""Lease v1 locking (SPEC §10.3.1-§10.3.7, §10.12; §11.3 C3, C5, C6), on temporary lease dirs.

C3: two OFDs of the lock file exclude each other, inside one process and across processes, while
every fd of one OFD (dup, pass_fds) shares its lock until the last one closes. C5: two processes,
one playing VoxPop and one the sister app, both asking all the time, alternate sections with
every handover inside the 2.0 s window. C6: a cancelled wait, in this process or another, ends
within 1.1 s, deletes its waiter note and never takes the lease. Also: the poll gaps, the events
a wait publishes, withdrawal, timeouts, release, the turn-taking rule's limits,
``arbiter_overlap``, and that waits never run on the event loop.

Every test runs with the C10 guard armed on the real lease directory (as in
test_lease_files.py); every child process arms it too. The sister app is played through
``lease.SISTER_APP``, so its name is never written here (copy hygiene). Only processes these
tests start are signalled.
"""
from __future__ import annotations

import asyncio
import fcntl
import itertools
import json
import logging
import os
import select
import signal
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest

from voxpop_engine import lease
from voxpop_engine.lease import LeaseClient, LeaseError, Note

ENGINE_DIR = Path(__file__).resolve().parents[1]
SISTER = lease.SISTER_APP
NB = fcntl.LOCK_EX | fcntl.LOCK_NB
SLACK_S = 0.3      # scheduling slack for timing checks on a busy machine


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
# Child processes
# ---------------------------------------------------------------------------

CHILD = r'''
import fcntl, json, os, sys, time
from voxpop_engine import lease
lease.forbid_real_lease_dir()

def say(**fields):
    print(json.dumps(fields), flush=True)

directory, mode, args = sys.argv[1], sys.argv[2], sys.argv[3:]
lock = os.path.join(directory, lease.LOCK_NAME)
if mode == "hold":                  # another app: its own OFD, no note, until stdin closes
    fd = os.open(lock, os.O_RDWR | os.O_CLOEXEC)
    fcntl.flock(fd, fcntl.LOCK_EX)
    say(pid=os.getpid())
    sys.stdin.read()
elif mode == "idle":                # a live process for notes to name (or to keep a passed fd)
    say(pid=os.getpid())
    sys.stdin.read()
elif mode == "probe":               # C3: an OFD of its own, and the OFD passed to it
    own = os.open(lock, os.O_RDWR | os.O_CLOEXEC)
    try:
        fcntl.flock(own, fcntl.LOCK_EX | fcntl.LOCK_NB)
        mine = "acquired"
    except BlockingIOError:
        mine = "blocked"
    fcntl.flock(int(args[0]), fcntl.LOCK_EX | fcntl.LOCK_NB)    # raises unless shared
    say(pid=os.getpid(), own=mine, passed="acquired")
    sys.stdin.read()
elif mode == "client":              # an app's client; it holds a section when given host, purpose
    client = lease.LeaseClient(directory, fake=True, app=args[0])
    client.run_checks()
    fd = client.open_ofd()
    if len(args) > 1:
        assert client.try_acquire(fd, host=args[1], purpose=args[2])
    say(pid=os.getpid())
    for line in iter(sys.stdin.readline, ""):
        word, _, rest = line.strip().partition(" ")
        ok = True
        if word == "take":
            host, purpose = rest.split()
            ok = client.try_acquire(fd, host=host, purpose=purpose)
        elif word == "purpose":
            client.set_purpose(rest)
        elif word == "release":
            client.release(fd)
        say(done=word, ok=ok)
    if client.section is not None:
        client.release(fd)
elif mode == "alternate":           # C5: one app asking for the lease all the time
    app, rounds, hold = args[0], int(args[1]), float(args[2])
    client = lease.LeaseClient(directory, fake=True, app=app)
    client.run_checks()
    fd = client.open_ofd()
    client.read_state()             # warm up holder identification (its imports) before timing
    say(ready=os.getpid())
    sys.stdin.readline()
    asked = time.monotonic()
    sections = []
    for _ in range(rounds):
        result = client.start_wait(fd, host="h-" + app, purpose="probe").result(60)
        assert result.acquired, result
        time.sleep(hold)
        ended = time.monotonic()
        client.release(fd)
        sections.append({"begun": result.section.started, "ended": ended,
                         "yield_s": result.yield_s})
    say(app=app, asked=asked, sections=sections)
elif mode == "cancel":              # C6 in another process: a VoxPop wait, cancelled on request
    client = lease.LeaseClient(directory, fake=True)
    client.run_checks()
    fd = client.open_ofd()
    events = []
    wait = client.start_wait(fd, host="chatterbox", purpose="tts.generate",
                             on_event=events.append)
    while not events:
        time.sleep(0.005)
    say(state=events[0]["state"], holder=events[0]["holder"])
    sys.stdin.readline()
    asked = time.monotonic()
    wait.cancel()
    result = wait.result(10)
    say(outcome=result.outcome, ended_s=time.monotonic() - asked, attempts=result.attempts,
        note=os.path.exists(lease.waiter_note_path(directory)), held=client.section is not None)
'''


def read_message(proc: subprocess.Popen[str], timeout: float = 30) -> dict[str, Any]:
    assert proc.stdout is not None
    ready, _, _ = select.select([proc.stdout], [], [], timeout)
    if not ready:
        raise AssertionError(f"no message from child {proc.pid} within {timeout} s")
    line = proc.stdout.readline()
    if not line:
        raise AssertionError(f"child {proc.pid} ended without a message (exit {proc.wait(10)})")
    return json.loads(line)


class Children:
    """Child processes these tests start. Each plays one role (see ``CHILD``)."""

    def __init__(self) -> None:
        self.procs: list[subprocess.Popen[str]] = []

    def start(self, directory: Path, mode: str, *args: str,
              pass_fds: tuple[int, ...] = ()) -> tuple[subprocess.Popen[str], dict[str, Any]]:
        env = {k: v for k, v in os.environ.items()
               if k not in ("VOXPOP_OWNER_HOME", "VOXPOP_PARENT_PID")}   # never "ours"
        proc = subprocess.Popen([sys.executable, "-c", CHILD, str(directory), mode, *args],
                                cwd=ENGINE_DIR, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                text=True, env=env, pass_fds=pass_fds)
        self.procs.append(proc)
        return proc, read_message(proc)

    def tell(self, proc: subprocess.Popen[str], line: str) -> dict[str, Any]:
        assert proc.stdin is not None
        proc.stdin.write(line + "\n")
        proc.stdin.flush()
        return read_message(proc)

    def stop(self, proc: subprocess.Popen[str]) -> None:
        if proc.stdin is not None and not proc.stdin.closed:
            try:
                proc.stdin.close()
            except OSError:
                pass
        try:
            proc.wait(10)
        except subprocess.TimeoutExpired:
            proc.kill()            # this test's own child
            proc.wait(10)
        if proc.stdout is not None:
            proc.stdout.close()

    def stop_all(self) -> None:
        for proc in self.procs:
            self.stop(proc)


@pytest.fixture
def children() -> Iterator[Children]:
    kids = Children()
    try:
        yield kids
    finally:
        kids.stop_all()


@pytest.fixture
def lease_dir(vp_root: Path) -> Path:
    return vp_root / "lease"


def make_client(directory: Path, **kw: Any) -> LeaseClient:
    client = LeaseClient(directory, fake=True, **kw)
    client.run_checks()
    return client


def wait_until(condition: Callable[[], Any], timeout: float = 10, what: str = "") -> None:
    deadline = time.monotonic() + timeout
    while not condition():
        if time.monotonic() > deadline:
            raise AssertionError(f"timed out after {timeout} s waiting for {what or condition}")
        time.sleep(0.005)


def sister_waiter(directory: Path, pid: int) -> Note:
    """A live waiter note of the sister app naming ``pid`` (a child that never tries)."""
    ticks = lease.start_ticks(pid)
    assert ticks is not None
    note = Note(app=SISTER, pid=pid, pid_start_ticks=ticks, purpose="generate",
                since=lease.instant())
    lease.write_waiter_note(directory, note)
    return note


def dead_pid() -> int:
    done = subprocess.run([sys.executable, "-c", "import os; print(os.getpid())"],
                          capture_output=True, text=True, check=True, timeout=30)
    return int(done.stdout)


# ---------------------------------------------------------------------------
# §10.12 constants and the poll schedule
# ---------------------------------------------------------------------------

def test_constants_are_section_10_12s() -> None:
    assert (lease.POLL_START_S, lease.POLL_GROWTH, lease.POLL_MAX_S) == (0.1, 1.5, 1.0)
    assert (lease.TURN_WINDOW_S, lease.TURN_CHECK_S, lease.HOLDER_RECHECK_S) == (2.0, 0.1, 1.0)
    # The window is twice the longest poll gap, so a waiter always gets a try inside it.
    assert lease.TURN_WINDOW_S == 2 * lease.POLL_MAX_S
    assert lease.CANCEL_WITHIN_S == 1.1 and lease.WAIT_THREAD == "vp-lease"


def test_poll_delays_start_at_0_1_grow_x1_5_and_stop_at_1_0() -> None:
    first = list(itertools.islice(lease.poll_delays(), 9))
    assert first == pytest.approx([0.1, 0.15, 0.225, 0.3375, 0.50625, 0.759375, 1.0, 1.0, 1.0])
    assert next(lease.poll_delays()) == 0.1      # every new wait starts again at 0.1 s


# ---------------------------------------------------------------------------
# C3: OFDs (§10.3.1, §10.3.2)
# ---------------------------------------------------------------------------

def test_c3_two_ofds_exclude_each_other_inside_one_process(lease_dir: Path) -> None:
    client = make_client(lease_dir)
    a, b = client.open_ofd(), client.open_ofd()
    try:
        fcntl.flock(a, NB)
        with pytest.raises(BlockingIOError):
            fcntl.flock(b, NB)
        fcntl.flock(a, NB)                    # again on the holding OFD: at once, no change
        with pytest.raises(BlockingIOError):
            fcntl.flock(b, NB)
        fcntl.flock(a, fcntl.LOCK_UN)
        fcntl.flock(b, NB)
        with pytest.raises(BlockingIOError):
            fcntl.flock(a, NB)
        fcntl.flock(b, fcntl.LOCK_UN)
        # The same through the client: one section at a time, whichever OFD asks.
        assert client.try_acquire(a, host="chatterbox", purpose="tts.generate")
        assert not client.try_acquire(b, host="kokoro", purpose="load")
        client.release(a)
        assert client.try_acquire(b, host="kokoro", purpose="load")
        assert not client.try_acquire(a, host="chatterbox", purpose="tts.generate")
        client.release(b)
    finally:
        client.close_ofd(a)
        client.close_ofd(b)


def test_c3_every_fd_of_one_ofd_shares_its_lock(lease_dir: Path) -> None:
    client = make_client(lease_dir)
    a, other = client.open_ofd(), client.open_ofd()
    dup = os.dup(a)
    try:
        fcntl.flock(a, NB)
        fcntl.flock(dup, NB)                  # the same OFD through another fd: at once
        with pytest.raises(BlockingIOError):
            fcntl.flock(other, NB)
        fcntl.flock(dup, fcntl.LOCK_UN)       # LOCK_UN through any fd frees it for every fd
        fcntl.flock(other, NB)
        with pytest.raises(BlockingIOError):
            fcntl.flock(a, NB)
        fcntl.flock(other, fcntl.LOCK_UN)
    finally:
        for fd in (a, other, dup):
            os.close(fd)


def test_c3_two_ofds_exclude_each_other_across_processes(lease_dir: Path,
                                                         children: Children) -> None:
    client = make_client(lease_dir)
    fd = client.open_ofd()
    holder, _ = children.start(lease_dir, "hold")       # another process, its own OFD
    assert not client.try_acquire(fd, host="chatterbox", purpose="tts.generate")
    result = client.acquire(fd, host="chatterbox", purpose="tts.generate", timeout_s=0.3)
    assert result.outcome == "timeout" and result.section is None and client.section is None
    children.stop(holder)                                # its exit closes its OFD's last fd
    assert client.try_acquire(fd, host="chatterbox", purpose="tts.generate")
    # This process holds now. A child's own OFD is refused, while the OFD passed to it (as a
    # host gets its lease fd) shares the lock: its LOCK_EX is a no-op that succeeds (§10.3.2).
    probe, info = children.start(lease_dir, "probe", str(fd), pass_fds=(fd,))
    assert (info["own"], info["passed"]) == ("blocked", "acquired")
    children.stop(probe)                                 # this process's fd still holds it
    other = client.open_ofd()
    with pytest.raises(BlockingIOError):
        fcntl.flock(other, NB)
    client.release(fd)
    fcntl.flock(other, NB)
    fcntl.flock(other, fcntl.LOCK_UN)
    client.close_ofd(other)
    client.close_ofd(fd)


def test_c3_the_lock_lasts_until_its_last_fd_closes_sigkill_included(
        lease_dir: Path, children: Children) -> None:
    client = make_client(lease_dir)
    fd = client.open_ofd()
    fcntl.flock(fd, NB)
    keeper, _ = children.start(lease_dir, "idle", pass_fds=(fd,))   # a second reference
    os.close(fd)                       # the taker's own fd goes; the keeper's keeps the lock
    other = client.open_ofd()
    try:
        with pytest.raises(BlockingIOError):
            fcntl.flock(other, NB)
        keeper.send_signal(signal.SIGKILL)       # this test's own child
        keeper.wait(10)
        fcntl.flock(other, NB)                   # the kernel released it at the last close
        fcntl.flock(other, fcntl.LOCK_UN)
    finally:
        os.close(other)


# ---------------------------------------------------------------------------
# Acquire (§10.3.4)
# ---------------------------------------------------------------------------

def test_acquire_at_once_when_free(lease_dir: Path) -> None:
    client = make_client(lease_dir)
    fd = client.open_ofd()
    events: list[dict[str, Any]] = []
    result = client.acquire(fd, host="chatterbox", purpose="load", on_event=events.append)
    assert result.acquired and result.outcome in lease.WAIT_OUTCOMES
    assert (result.attempts, result.yield_s, result.overlap, result.foreign_holders) == (
        1, 0.0, False, ())
    assert result.section == client.section and result.section is not None
    assert result.section.fd == fd and result.section.host == "chatterbox"
    assert events == [{"state": "acquired", "waited_s": round(result.wait_s, 3)}]
    note = lease.read_holder_note(lease_dir)
    assert note is not None and (note.pid, note.purpose) == (os.getpid(), "load")
    assert not lease.waiter_note_path(lease_dir).exists() and client.waiting is None
    again = client.acquire(fd, host="chatterbox", purpose="load")   # the holding fd: no change
    assert again.acquired and again.section == result.section
    assert lease.read_holder_note(lease_dir) == note
    client.release(fd)
    client.close_ofd(fd)


def test_a_wait_publishes_waiting_holder_and_acquired(lease_dir: Path,
                                                     children: Children) -> None:
    sister, info = children.start(lease_dir, "client", SISTER, "audiocraft", "load")
    client = make_client(lease_dir)
    fd = client.open_ofd()
    events: list[dict[str, Any]] = []
    wait = client.start_wait(fd, host="chatterbox", purpose="tts.generate",
                             on_event=events.append)
    wait_until(lambda: events, what="the waiting event")
    first = events[0]
    assert first["state"] == "waiting" and 0 <= first["waited_s"] < 1.0
    assert first["holder"] is not None
    assert {k: first["holder"][k] for k in ("app", "pid", "host", "purpose", "source")} == {
        "app": SISTER, "pid": info["pid"], "host": "audiocraft", "purpose": "load",
        "source": "note"}
    note = lease.read_note(lease.waiter_note_path(lease_dir), holder=False)
    assert note is not None and note == client.waiting
    assert (note.app, note.pid, note.purpose) == (lease.APP, os.getpid(), "tts.generate")
    # The holder changes: re-identified within about 1.0 s and published once.
    children.tell(sister, "purpose generate")
    wait_until(lambda: len(events) >= 2, 5, "the holder event")
    assert events[1]["state"] == "holder" and events[1]["holder"]["purpose"] == "generate"
    assert events[1]["waited_s"] >= first["waited_s"]
    time.sleep(1.5)                               # an unchanged holder publishes nothing
    assert len(events) == 2 and not wait.done
    children.tell(sister, "release")
    result = wait.result(5)
    assert result.acquired and result.attempts >= 3 and result.section == client.section
    assert events[-1] == {"state": "acquired", "waited_s": round(result.wait_s, 3)}
    assert all(e["state"] == "holder" for e in events[2:-1])
    assert not lease.waiter_note_path(lease_dir).exists() and client.waiting is None
    holder = lease.read_holder_note(lease_dir)
    assert holder is not None
    assert (holder.pid, holder.host, holder.purpose) == (os.getpid(), "chatterbox",
                                                         "tts.generate")
    # What the lease log's foreign_holders gets (§10.10.4).
    assert [(h["app"], h["pid"], h["purpose"]) for h in result.foreign_holders] == [
        (SISTER, info["pid"], "load"), (SISTER, info["pid"], "generate")]
    assert all(h["seen_s"] > 0 for h in result.foreign_holders)
    assert sum(h["seen_s"] for h in result.foreign_holders) <= result.wait_s
    client.release(fd)
    client.close_ofd(fd)


def test_poll_gaps_grow_to_1_s_and_every_new_wait_starts_at_0_1_s(
        lease_dir: Path, children: Children, monkeypatch: pytest.MonkeyPatch) -> None:
    client = make_client(lease_dir)
    fd = client.open_ofd()
    children.start(lease_dir, "hold")
    tries: list[float] = []
    real = client.try_acquire

    def counted(*args: Any, **kwargs: Any) -> bool:
        tries.append(time.monotonic())
        return real(*args, **kwargs)

    monkeypatch.setattr(client, "try_acquire", counted)
    client.read_state()              # warm up holder identification (its imports) before timing
    result = client.acquire(fd, host="chatterbox", purpose="tts.generate", timeout_s=3.6)
    assert result.outcome == "timeout" and result.section is None
    assert result.attempts == len(tries) >= 8
    assert not lease.waiter_note_path(lease_dir).exists() and client.waiting is None
    gaps = [b - a for a, b in zip(tries, tries[1:])]
    expected = list(itertools.islice(lease.poll_delays(), 7))      # 0.1 s ... 1.0 s
    for gap, want in zip(gaps, expected):
        assert want - 0.005 <= gap <= want + SLACK_S, (gaps, expected)
    assert max(gaps) <= lease.POLL_MAX_S + SLACK_S
    # One last try at the deadline, then the wait ends.
    assert 3.6 - 0.005 <= tries[-1] - tries[0] <= 3.6 + SLACK_S
    tries.clear()
    again = client.acquire(fd, host="chatterbox", purpose="tts.generate", timeout_s=0.3)
    assert again.outcome == "timeout"
    assert 0.1 - 0.005 <= tries[1] - tries[0] <= 0.1 + SLACK_S
    client.close_ofd(fd)


def test_a_zero_timeout_tries_once_and_writes_no_note(lease_dir: Path, children: Children,
                                                      monkeypatch: pytest.MonkeyPatch) -> None:
    client = make_client(lease_dir)
    fd = client.open_ofd()
    children.start(lease_dir, "hold")
    written: list[Note] = []
    monkeypatch.setattr(lease, "write_waiter_note", lambda directory, note: written.append(note))
    events: list[dict[str, Any]] = []
    result = client.acquire(fd, host="chatterbox", purpose="load", timeout_s=0,
                            on_event=events.append)
    assert (result.outcome, result.attempts, written, events) == ("timeout", 1, [], [])
    assert client.waiting is None and client.section is None
    client.close_ofd(fd)


def test_arbiter_overlap_is_logged_and_waits_like_any_other_wait(
        lease_dir: Path, caplog: pytest.LogCaptureFixture) -> None:
    client = make_client(lease_dir)
    a, b = client.open_ofd(), client.open_ofd()
    assert client.acquire(a, host="chatterbox", purpose="tts.generate").acquired
    events: list[dict[str, Any]] = []
    with caplog.at_level(logging.ERROR, logger="voxpop_engine.lease"):
        wait = client.start_wait(b, host="kokoro", purpose="load", on_event=events.append)
        wait_until(lambda: events, what="the waiting event")
    assert events[0]["state"] == "waiting"
    overlap = [r.getMessage() for r in caplog.records if "arbiter_overlap" in r.getMessage()]
    assert len(overlap) == 1 and "chatterbox" in overlap[0] and "kokoro" in overlap[0]
    client.release(a)          # VoxPop never yields to itself: the wait takes it next
    result = wait.result(5)
    assert result.acquired and result.overlap and result.section is not None
    assert result.section.fd == b and result.foreign_holders == ()   # the holder was ours
    client.release(b)
    client.close_ofd(a)
    client.close_ofd(b)


def test_waits_run_on_their_own_thread_never_on_the_event_loop(lease_dir: Path) -> None:
    client = make_client(lease_dir)
    fd = client.open_ofd()
    seen: list[str] = []

    async def main() -> lease.WaitResult:
        with pytest.raises(LeaseError, match="event loop"):
            client.acquire(fd, host="chatterbox", purpose="load")
        loop = asyncio.get_running_loop()
        done: asyncio.Future[lease.WaitResult] = loop.create_future()
        wait = client.start_wait(
            fd, host="chatterbox", purpose="load",
            on_event=lambda event: seen.append(threading.current_thread().name),
            on_done=lambda w: loop.call_soon_threadsafe(done.set_result, w.result()))
        assert wait.thread.name == lease.WAIT_THREAD
        return await asyncio.wait_for(done, 10)

    result = asyncio.run(main())
    assert result.acquired and seen == [lease.WAIT_THREAD]
    client.release(fd)
    client.close_ofd(fd)


def test_a_failing_listener_never_breaks_a_wait(lease_dir: Path, children: Children,
                                                caplog: pytest.LogCaptureFixture) -> None:
    def broken(event: dict[str, Any]) -> None:
        raise RuntimeError("listener broke")

    client = make_client(lease_dir)
    fd = client.open_ofd()
    note = lease.waiter_note_path(lease_dir)
    with caplog.at_level(logging.ERROR, logger="voxpop_engine.lease"):
        assert client.acquire(fd, host="chatterbox", purpose="load", on_event=broken).acquired
        client.release(fd)
        children.start(lease_dir, "hold")
        wait = client.start_wait(fd, host="chatterbox", purpose="load", on_event=broken)
        wait_until(note.exists, what="the waiter note")
        wait.cancel()
        assert wait.result(5).outcome == "cancelled"
    assert not note.exists() and client.waiting is None
    assert "listener failed" in caplog.text
    client.close_ofd(fd)


def test_bad_wait_arguments_are_refused(lease_dir: Path) -> None:
    unchecked = LeaseClient(lease_dir, fake=True)
    with pytest.raises(LeaseError):
        unchecked.acquire(-1, host="chatterbox", purpose="load")   # the checks haven't run
    client = make_client(lease_dir)
    fd = client.open_ofd()
    for kwargs in ({"host": "x" * 41, "purpose": "load"},
                   {"host": "chatterbox", "purpose": ""},
                   {"host": "chatterbox", "purpose": "load", "timeout_s": -1},
                   {"host": "chatterbox", "purpose": "load", "timeout_s": float("nan")}):
        with pytest.raises(ValueError):
            client.acquire(fd, **kwargs)
        with pytest.raises(ValueError):
            client.start_wait(fd, **kwargs)
    assert client.section is None and lease.read_holder_note(lease_dir) is None
    client.close_ofd(fd)


# ---------------------------------------------------------------------------
# C6: cancel (§10.3.4, §10.4.3)
# ---------------------------------------------------------------------------

def test_c6_a_cancelled_wait_ends_at_once_and_deletes_its_note(lease_dir: Path,
                                                               children: Children) -> None:
    """Cancelled early, while the gaps grow, and in the middle of a 1.0 s gap."""
    client = make_client(lease_dir)
    fd = client.open_ofd()
    children.start(lease_dir, "hold")
    note = lease.waiter_note_path(lease_dir)
    for offset in (0.0, 0.6, 2.6):
        events: list[dict[str, Any]] = []
        wait = client.start_wait(fd, host="chatterbox", purpose="tts.generate",
                                 on_event=events.append)
        wait_until(lambda ev=events: ev, what="the waiting event")
        time.sleep(offset)
        assert note.exists() and not wait.done
        asked = time.monotonic()
        wait.cancel()
        result = wait.result(10)
        took = time.monotonic() - asked
        assert took < lease.CANCEL_WITHIN_S, f"a cancel {offset} s in took {took:.3f} s"
        assert result.outcome == "cancelled" and result.section is None
        assert not note.exists() and client.waiting is None and client.section is None
    probe = client.open_ofd()          # the other app still holds it: the lease was never taken
    with pytest.raises(BlockingIOError):
        fcntl.flock(probe, NB)
    client.close_ofd(probe)
    client.close_ofd(fd)


def test_c6_a_cancelled_wait_in_another_process_ends_within_1_1_s(
        lease_dir: Path, children: Children) -> None:
    holder = make_client(lease_dir, app=SISTER)       # this process plays the sister app
    fd = holder.open_ofd()
    assert holder.try_acquire(fd, host="audiocraft", purpose="generate")
    proc, info = children.start(lease_dir, "cancel")  # a VoxPop engine waiting for it
    assert info["state"] == "waiting"
    assert (info["holder"]["app"], info["holder"]["pid"]) == (SISTER, os.getpid())
    note = lease.waiter_note_path(lease_dir)
    written = lease.read_note(note, holder=False)
    assert written is not None and (written.app, written.pid) == (lease.APP, proc.pid)
    time.sleep(2.6)                                   # its poll gap has reached 1.0 s
    assert proc.stdin is not None
    asked = time.monotonic()
    proc.stdin.write("cancel\n")
    proc.stdin.flush()
    while note.exists():
        assert time.monotonic() - asked < lease.CANCEL_WITHIN_S, "the waiter note outlived 1.1 s"
        time.sleep(0.002)
    gone = time.monotonic() - asked
    out = read_message(proc)
    assert out["outcome"] == "cancelled" and out["ended_s"] < lease.CANCEL_WITHIN_S
    assert out["note"] is False and out["held"] is False and out["attempts"] >= 7
    assert gone < lease.CANCEL_WITHIN_S
    note_now = lease.read_holder_note(lease_dir)       # never taken: still this process's
    assert note_now is not None and note_now.app == SISTER and holder.section is not None
    holder.release(fd)
    holder.close_ofd(fd)


def test_a_withdrawn_wait_keeps_its_note_for_the_wait_that_follows(
        lease_dir: Path, children: Children) -> None:
    client = make_client(lease_dir)
    fd = client.open_ofd()
    children.start(lease_dir, "hold")
    path = lease.waiter_note_path(lease_dir)
    events: list[dict[str, Any]] = []
    first = client.start_wait(fd, host="chatterbox", purpose="tts.generate",
                              on_event=events.append)
    wait_until(lambda: events, what="the waiting event")
    kept = lease.read_note(path, holder=False)
    assert kept is not None
    first.withdraw()
    first.cancel()                                 # too late: the first ending wins
    assert first.result(lease.CANCEL_WITHIN_S).outcome == "withdrawn"
    assert lease.read_note(path, holder=False) == kept and client.waiting == kept
    # The wait that follows at once goes on under the same note: the other app sees one wait.
    second = client.start_wait(fd, host="kokoro", purpose="load")
    time.sleep(0.3)
    assert lease.read_note(path, holder=False) == kept and not second.done
    second.cancel()
    assert second.result(lease.CANCEL_WITHIN_S).outcome == "cancelled"
    assert not path.exists() and client.waiting is None
    client.close_ofd(fd)


def test_a_wait_cancelled_before_its_first_try_never_takes_the_lease(lease_dir: Path) -> None:
    client = make_client(lease_dir)
    fd = client.open_ofd()
    cancel = lease.WaitCancel()
    cancel.cancel()
    result = client.acquire(fd, host="chatterbox", purpose="load", cancel=cancel)
    assert (result.outcome, result.attempts, result.section) == ("cancelled", 0, None)
    plain = threading.Event()                      # a plain event works as a cancel too
    plain.set()
    assert client.acquire(fd, host="chatterbox", purpose="load", cancel=plain).outcome == (
        "cancelled")
    assert client.section is None and lease.read_holder_note(lease_dir) is None
    fcntl.flock(fd, NB)                            # still free
    fcntl.flock(fd, fcntl.LOCK_UN)
    client.close_ofd(fd)


# ---------------------------------------------------------------------------
# Release (§10.3.6)
# ---------------------------------------------------------------------------

def test_release_gives_held_s_starts_the_turn_window_and_frees_the_lock(
        lease_dir: Path) -> None:
    client = make_client(lease_dir)
    fd, other = client.open_ofd(), client.open_ofd()
    assert client.released_at is None
    assert client.acquire(fd, host="chatterbox", purpose="tts.generate").acquired
    with pytest.raises(LeaseError):
        client.release(other)                      # only the holding fd releases
    with pytest.raises(LeaseError):
        client.close_ofd(fd)                       # the holding fd is never just closed
    time.sleep(0.2)
    before = time.monotonic()
    held_s = client.release(fd)
    released_at = client.released_at
    assert 0.2 <= held_s < 0.2 + SLACK_S + 0.5
    assert released_at is not None and before <= released_at <= time.monotonic()
    assert lease.read_holder_note(lease_dir) is None and client.section is None
    fcntl.flock(other, NB)                         # free for any OFD
    fcntl.flock(other, fcntl.LOCK_UN)
    client.close_ofd(fd)
    client.close_ofd(other)


# ---------------------------------------------------------------------------
# Turn-taking (§10.3.7) and C5
# ---------------------------------------------------------------------------

def test_turn_taking_yields_to_a_live_waiter_for_at_most_2_s(lease_dir: Path,
                                                            children: Children) -> None:
    client = make_client(lease_dir)
    fd = client.open_ofd()
    _, idle = children.start(lease_dir, "idle")
    assert client.acquire(fd, host="chatterbox", purpose="tts.generate").acquired
    sister_waiter(lease_dir, idle["pid"])          # the other app waits, but never tries
    client.release(fd)
    released_at = client.released_at
    assert released_at is not None and [n.app for n in client.yield_to()] == [SISTER]
    result = client.acquire(fd, host="chatterbox", purpose="tts.generate")
    assert result.acquired and result.attempts == 1 and result.section is not None
    gap = result.section.started - released_at
    assert lease.TURN_WINDOW_S <= gap < lease.TURN_WINDOW_S + SLACK_S
    assert result.yield_s == pytest.approx(gap, abs=0.1)
    client.release(fd)
    client.close_ofd(fd)


def test_turn_taking_ends_when_the_other_apps_waiter_note_goes(lease_dir: Path,
                                                               children: Children) -> None:
    client = make_client(lease_dir)
    fd = client.open_ofd()
    _, idle = children.start(lease_dir, "idle")
    assert client.acquire(fd, host="chatterbox", purpose="tts.generate").acquired
    sister_waiter(lease_dir, idle["pid"])
    client.release(fd)
    released_at = client.released_at
    assert released_at is not None
    timer = threading.Timer(0.5, lease.delete_waiter_note, args=(lease_dir, SISTER))
    timer.start()
    try:
        result = client.acquire(fd, host="chatterbox", purpose="tts.generate")
    finally:
        timer.join()
    assert result.acquired and result.attempts == 1 and result.section is not None
    gap = result.section.started - released_at     # checked every 0.1 s
    assert 0.5 <= gap < 0.5 + lease.TURN_CHECK_S + SLACK_S
    client.release(fd)
    client.close_ofd(fd)


def test_turn_taking_ends_when_the_holder_note_names_that_app(lease_dir: Path,
                                                              children: Children) -> None:
    client = make_client(lease_dir)
    fd = client.open_ofd()
    sister, info = children.start(lease_dir, "client", SISTER)     # holds nothing yet
    assert client.acquire(fd, host="chatterbox", purpose="tts.generate").acquired
    client.release(fd)
    released_at = client.released_at
    assert released_at is not None
    sister_waiter(lease_dir, info["pid"])                  # one of its hosts waits...
    assert [n.app for n in client.yield_to()] == [SISTER]
    assert children.tell(sister, "take audiocraft generate")["ok"]   # ...another takes its turn
    assert client.yield_to() == []
    events: list[dict[str, Any]] = []
    asked = time.monotonic()
    assert asked - released_at < lease.TURN_WINDOW_S / 2     # the window is still open
    wait = client.start_wait(fd, host="chatterbox", purpose="tts.generate",
                             on_event=events.append)
    wait_until(lambda: events, what="the waiting event")
    assert events[0]["state"] == "waiting" and events[0]["holder"]["app"] == SISTER
    wait.cancel()
    result = wait.result(5)
    assert result.outcome == "cancelled" and result.yield_s == 0.0   # no yielding at all
    client.close_ofd(fd)


def test_a_wait_cancelled_or_timed_out_while_yielding_never_tries(
        lease_dir: Path, children: Children) -> None:
    client = make_client(lease_dir)
    fd = client.open_ofd()
    _, idle = children.start(lease_dir, "idle")
    assert client.acquire(fd, host="chatterbox", purpose="tts.generate").acquired
    sister_waiter(lease_dir, idle["pid"])
    client.release(fd)
    timed = client.acquire(fd, host="chatterbox", purpose="tts.generate", timeout_s=0.3)
    assert (timed.outcome, timed.attempts) == ("timeout", 0)
    assert 0.2 <= timed.yield_s < 0.3 + SLACK_S
    wait = client.start_wait(fd, host="chatterbox", purpose="tts.generate")
    time.sleep(0.35)                               # still yielding: the window is 2.0 s
    assert not wait.done
    asked = time.monotonic()
    wait.cancel()
    result = wait.result(10)
    assert time.monotonic() - asked < lease.CANCEL_WITHIN_S
    assert (result.outcome, result.attempts, result.section) == ("cancelled", 0, None)
    assert not lease.waiter_note_path(lease_dir).exists() and client.waiting is None
    assert lease.read_holder_note(lease_dir) is None
    client.close_ofd(fd)


def test_concurrent_waits_of_one_client_share_its_waiter_note(lease_dir: Path,
                                                              children: Children) -> None:
    client = make_client(lease_dir)
    a, b = client.open_ofd(), client.open_ofd()
    children.start(lease_dir, "hold")
    note = lease.waiter_note_path(lease_dir)
    first = client.start_wait(a, host="chatterbox", purpose="tts.generate")
    wait_until(note.exists, what="the waiter note")
    second = client.start_wait(b, host="kokoro", purpose="load")
    time.sleep(0.3)
    first.cancel()                                 # deletes the app's one note...
    assert first.result(lease.CANCEL_WITHIN_S).outcome == "cancelled"
    wait_until(note.exists, 3, "the note written again")   # ...the other wait writes it again
    assert not second.done
    second.cancel()
    assert second.result(lease.CANCEL_WITHIN_S).outcome == "cancelled"
    assert not note.exists() and client.waiting is None
    client.close_ofd(a)
    client.close_ofd(b)


def test_turn_taking_ignores_this_apps_notes_dead_notes_and_a_first_acquire(
        lease_dir: Path, children: Children) -> None:
    client = make_client(lease_dir)
    fd = client.open_ofd()
    _, idle = children.start(lease_dir, "idle")
    sister_waiter(lease_dir, idle["pid"])
    first = client.acquire(fd, host="chatterbox", purpose="tts.generate")
    assert first.acquired and first.yield_s == 0.0       # nothing released yet: no yielding
    lease.delete_waiter_note(lease_dir, SISTER)
    ticks = lease.start_ticks(idle["pid"])
    assert ticks is not None
    # This app's own live waiter note (a probe, say): VoxPop never yields to itself.
    lease.write_waiter_note(lease_dir, Note(app=lease.APP, pid=idle["pid"], pid_start_ticks=ticks,
                                            purpose="probe", since=lease.instant()))
    # The other app's note naming a dead process isn't live.
    lease.write_waiter_note(lease_dir, Note(app=SISTER, pid=dead_pid(), pid_start_ticks=1,
                                            purpose="generate", since=lease.instant()))
    client.release(fd)
    assert client.yield_to() == []
    again = client.acquire(fd, host="chatterbox", purpose="tts.generate")
    assert again.acquired and again.attempts == 1 and again.yield_s == 0.0
    client.release(fd)
    client.close_ofd(fd)


def test_c5_sections_alternate_across_processes(lease_dir: Path, children: Children) -> None:
    """Two processes, VoxPop and the sister app, each asking again as soon as it releases.

    Sections last 0.3 s: longer than the yielding app's 0.1 s check plus a try, so its waiter
    note is down before the other app releases again (see the erratum on short sections)."""
    rounds, hold = 5, 0.3
    procs = [children.start(lease_dir, "alternate", app, str(rounds), str(hold))[0]
             for app in (lease.APP, SISTER)]
    for proc in procs:
        assert proc.stdin is not None
        proc.stdin.write("go\n")
        proc.stdin.flush()
    reports = [read_message(proc, 120) for proc in procs]
    both_asking = max(r["asked"] for r in reports)
    seq = sorted((s["begun"], s["ended"], r["app"]) for r in reports for s in r["sections"])
    assert len(seq) == 2 * rounds
    done = {lease.APP: 0, SISTER: 0}
    checked = 0
    for (begun, ended, app), (next_begun, _, next_app) in zip(seq, seq[1:]):
        assert next_begun >= ended, f"two sections at once: {seq}"
        done[app] += 1
        other = SISTER if app == lease.APP else lease.APP
        if begun >= both_asking and done[app] < rounds and done[other] < rounds:
            checked += 1
            assert next_app == other, f"{app} took the lease twice while {other} asked: {seq}"
            handover = next_begun - ended
            assert handover < lease.TURN_WINDOW_S, f"a handover took {handover:.3f} s"
    assert checked >= rounds, seq
    # The releasing app did yield (§10.3.7), rather than winning by luck.
    assert any(s["yield_s"] > 0.01 for r in reports for s in r["sections"])
