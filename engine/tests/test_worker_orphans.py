"""Workers never outlive their engine (unit worker-orphans; SPEC §8.3 step 4, §8.11.4, §4.6
step 3, §10.4.4 "The engine dies", §9.8.3).

On 2026-12-15 five fake ``gpu_worker --host chatterbox --home /tmp/vp-test-*`` processes were
still running about an hour after their tests. The cause: a fake ``hang`` (§9.5.3) blocks for
10**9 s ignoring cancel, SIGTERM and stdin, so once the test process that played its engine was
gone nothing could ever end it. Now a fake's long waits end once the engine is gone
(``protocol.sleep_unless_orphaned``), SIGTERM is handled again after a hang, a host also drains
when it sees its engine gone (``protocol.watch_engine``), and ``conftest`` fails a test whose
root still has processes after it, then cleans them up (§9.8.3).

Here a live fake engine is SIGKILLed with its workers idle, with its TTS host hung inside a
section, and with its CPU NQ worker hung in a check: every worker of its home is gone within
``DRAIN_DEADLINE_S`` and the lease is free, with nothing but the kernel's PDEATHSIG, stdin EOF and
the workers themselves involved. A stand-in engine whose hung host keeps its stdin open (no EOF,
SIGTERM ignored) is the hardest case.
"""
from __future__ import annotations

import fcntl
import json
import os
import signal
import sqlite3
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from tests.helpers import procs
from tests.helpers.live_engine import LiveEngine
from voxpop_engine import fake_device
from voxpop_engine import protocol as P

from test_gpu_worker_fake import (  # noqa: F401  (fixtures are re-used by name)
    EN, HOST, Host, _real_lease_guard, engine_fd, generate_fields, home, hosts, lease_dir)
from test_gpu_worker_faults import ENGINE_LAUNCHER, SubReaper, reaped_exit_code, wait_event

PORT = 8692
BASE = f"http://127.0.0.1:{PORT}"
LINE = "It was a bright cold day in April, and the clocks were striking thirteen."
# SPEC gives no number for "exits by itself promptly" (worker-orphans errata): a fake drain
# takes well under a second; this leaves room for a machine busy with other suites.
DRAIN_DEADLINE_S = 10.0


# -- helpers ---------------------------------------------------------------------------------

def call(method: str, path: str, body: Any = None) -> tuple[int, Any]:
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(BASE + path, data=data, method=method,
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, json.loads(r.read() or b"null")
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read() or b"null")


def perform(text: str) -> dict[str, Any]:
    status, body = call("POST", "/api/v1/booth/segments", {
        "text": text, "engine_key": "chatterbox", "model_key": "chatterbox-en",
        "voice": {"preset": "default"}})
    assert status == 202, body
    return body["work_item"]


def wait_for(pred: Any, what: str, timeout: float = 90.0) -> Any:
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        value = pred()
        if value:
            return value
        time.sleep(0.05)
    raise AssertionError(f"timed out waiting for {what}")


def db_rows(home: Path, sql: str, args: tuple[Any, ...] = ()) -> list[sqlite3.Row]:
    db = sqlite3.connect(f"file:{home / 'db' / 'voxpop.db'}?mode=ro", uri=True, timeout=10)
    db.row_factory = sqlite3.Row
    try:
        return db.execute(sql, args).fetchall()
    finally:
        db.close()


def state(pid: int) -> str | None:
    """The process state letter; None once the process is gone."""
    try:
        return Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[0]
    except (OSError, IndexError):
        return None


def alive(pid: int) -> bool:
    return state(pid) not in (None, "Z", "X")


def open_sections(home: Path, host: str) -> dict[str, int]:
    """``req_id -> pid`` of the ledger's sections (§9.6.4) entered by ``host`` and not exited."""
    path = fake_device.ledger_path(home)
    entries = fake_device.parse_ledger(path.read_text() if path.exists() else "")
    inside: dict[str, int] = {}
    for e in entries:
        if e.host != host:
            continue
        if e.kind == "enter":
            inside[e.req_id] = e.pid
        else:
            inside.pop(e.req_id, None)
    return inside


def lease_is_free(root: Path) -> bool:
    lock = root / "lease" / "nvidia0.lock"
    if not lock.exists():
        return True
    fd = os.open(lock, os.O_RDWR | os.O_CLOEXEC)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return False
        fcntl.flock(fd, fcntl.LOCK_UN)
        return True
    finally:
        os.close(fd)


def workers_of(e: LiveEngine) -> dict[int, str]:
    """``pid -> argv`` of the home's processes that aren't the engine."""
    assert e.proc is not None
    return {p.pid: " ".join(p.argv) for p in procs.find(e.home) if p.pid != e.proc.pid}


def kill_engine_and_watch(e: LiveEngine, workers: dict[int, str]) -> float:
    """SIGKILL the engine (as the crash points do, §9.6.6), then the seconds until every worker
    is gone. Nothing here signals a worker."""
    assert e.proc is not None
    e.proc.send_signal(signal.SIGKILL)
    assert e.proc.wait(timeout=30) == -signal.SIGKILL
    t0 = time.monotonic()
    while time.monotonic() - t0 < DRAIN_DEADLINE_S and any(alive(p) for p in workers):
        time.sleep(0.05)
    left = {p: argv for p, argv in workers.items() if alive(p)}
    assert not left, (f"workers outlived their SIGKILLed engine by {DRAIN_DEADLINE_S} s: {left}"
                      f"\n{e.stderr()[-3000:]}")
    return time.monotonic() - t0


# -- a live engine dies: every worker drains and exits by itself -----------------------------

def test_idle_workers_exit_soon_after_their_engine_is_sigkilled() -> None:
    with LiveEngine(port=PORT) as e:
        e.wait_ready()
        home, root = e.home, e.root
        call("POST", "/api/v1/queue/resume", {})
        item = perform(LINE)
        wait_for(lambda: db_rows(home, "SELECT status FROM work_items WHERE id = ?",
                                 (item["id"],))[0]["status"] == "done", "the line")
        wait_for(lambda: db_rows(home, "SELECT COUNT(*) n FROM work_items WHERE kind = 'check'"
                                       " AND status = 'done'")[0]["n"] == 1, "its check")
        workers = workers_of(e)
        assert any("voxpop_engine.gpu_worker" in a for a in workers.values()), workers
        assert any("voxpop_engine.nq_worker" in a for a in workers.values()), workers
        kill_engine_and_watch(e, workers)
        procs.assert_none_left(str(home), clean_up=False)
        assert lease_is_free(root)


def test_a_hung_host_drains_and_frees_the_lease_once_its_engine_is_sigkilled() -> None:
    """§9.5.3's ``hang`` ignores cancel, SIGTERM and stdin; once the engine is gone it ends and
    the host drains (§4.6 step 3), so it can't hold the lease for ever (worker-orphans errata)."""
    with LiveEngine(port=PORT) as e:
        e.wait_ready()
        home, root = e.home, e.root
        call("POST", "/api/v1/queue/resume", {})
        item = perform(LINE + " {{fault:hang}}")

        def hung_section() -> int | None:
            return next((pid for req, pid in open_sections(home, HOST).items()
                         if req.startswith(item["id"] + ":")), None)

        host = wait_for(hung_section, "the host to hang inside its section")
        time.sleep(0.5)
        assert hung_section() == host and alive(host)
        assert not lease_is_free(root), "the hung host's section holds the lease"
        workers = workers_of(e)
        assert host in workers
        kill_engine_and_watch(e, workers)
        procs.assert_none_left(str(home), clean_up=False)
        assert lease_is_free(root)
        assert open_sections(home, HOST) == {}               # the section ended
        assert fake_device.replay_ledger(fake_device.ledger_path(home)) == []


def test_a_hung_cpu_nq_check_ends_once_its_engine_is_sigkilled() -> None:
    """The fake ASR's ``asr_hang`` is the CPU worker's hang; it too ends without an engine. (A
    bare ``{{fault:asr_hang}}`` token doesn't hang through the sidecar: errata, so a value.)"""
    with LiveEngine(port=PORT) as e:
        e.wait_ready()
        home = e.home
        call("POST", "/api/v1/queue/resume", {})
        first = perform(LINE)                       # loads the NQ model, so the next check
        wait_for(lambda: db_rows(home, "SELECT status FROM work_items WHERE kind = 'check'"
                                       " AND parent_item_id = ?", (first["id"],)), "a check")
        wait_for(lambda: db_rows(home, "SELECT status FROM work_items WHERE kind = 'check'"
                                       " AND parent_item_id = ?", (first["id"],))[0]["status"]
                 == "done", "the first check")      # goes straight into its hang
        item = perform(LINE + " {{fault:asr_hang=3600}}")
        wait_for(lambda: db_rows(home, "SELECT status FROM work_items WHERE id = ?",
                                 (item["id"],))[0]["status"] == "done", "the line")

        def check_dispatched() -> bool:
            rows = db_rows(home, "SELECT status FROM work_items WHERE kind = 'check'"
                                 " AND parent_item_id = ?", (item["id"],))
            return bool(rows) and rows[0]["status"] == "dispatched"

        wait_for(check_dispatched, "the hung check to start")
        time.sleep(1.5)
        assert check_dispatched(), "the check should still hang"
        workers = workers_of(e)
        assert any("voxpop_engine.nq_worker" in a for a in workers.values()), workers
        kill_engine_and_watch(e, workers)
        procs.assert_none_left(str(home), clean_up=False)


# -- a stand-in engine dies while its hung host's stdin stays open ----------------------------

def test_a_hung_host_drains_when_its_engine_dies_even_if_stdin_stays_open(
        home: Path, engine_fd: int, hosts: list[Host]) -> None:
    """The hardest case, as on 2026-12-15: the host is hung (SIGTERM ignored, so PDEATHSIG
    does nothing) and another process still holds its stdin's write end (no EOF). The hang ends
    once the engine is gone, and ``watch_engine`` drains the host: exit 4."""
    cmd = [sys.executable, "-m", "voxpop_engine.gpu_worker", "--host", HOST, "--home", str(home),
           "--fake", "--lease-fd", str(engine_fd)]
    cfg = json.dumps({"cmd": cmd, "fd": engine_fd, "inherit_stdin": True, "model": EN})
    engine = Host(home, engine_fd, argv=[sys.executable, "-c", ENGINE_LAUNCHER, cfg])
    hosts.append(engine)           # this test holds the host's stdin through the launcher's pipe
    host_pid = int(engine.ready["pid"])
    assert host_pid != engine.proc.pid
    try:
        with SubReaper():          # the orphan comes to this process, so its exit code can be read
            engine.done("load", model_key=EN)
            engine.take_lease()
            engine.send({"cmd": "tts.generate", "req_id": "gen:h",
                         **generate_fields(home, "h", fault=[{"name": "hang"}])})
            wait_event(engine, "gen:h", "lease", state="acquired")
            time.sleep(0.5)                                  # inside the hang
            os.kill(host_pid, signal.SIGTERM)                # ignored while hung (§9.5.3)
            time.sleep(0.3)
            assert alive(host_pid)
            engine.proc.kill()                               # the stand-in engine we started
            engine.proc.wait(10)
            code = reaped_exit_code(host_pid, DRAIN_DEADLINE_S)
            assert code == P.EXIT_DRAINED, (code, engine.stderr[-3000:])
    finally:
        engine.release_lease()
        if alive(host_pid):                                  # a host this test started
            os.kill(host_pid, signal.SIGKILL)
    while not engine._eof and engine._read(5):
        pass
    assert "the engine is gone" in engine.stderr, engine.stderr[-3000:]
    assert "drained" in engine.stderr, engine.stderr[-3000:]


# -- the clean-up check itself (conftest, §9.8.3) --------------------------------------------

def test_the_leftover_check_finds_a_roots_processes_and_kills_only_fake_ones(
        vp_root: Path) -> None:
    import conftest
    home = vp_root / "home"
    sleeper = "import time; time.sleep(120)"
    fake = subprocess.Popen([sys.executable, "-c", sleeper, "--home", str(home), "--fake"])
    real = subprocess.Popen([sys.executable, "-c", sleeper, "--home", str(home)])
    other = subprocess.Popen([sys.executable, "-c", sleeper, "--home", "/tmp/vp-test-elsewhere",
                              "--fake"])
    try:
        wait_for(lambda: len(conftest.leftover_processes([vp_root])) == 2, "the two processes", 10)
        assert {p for p, _, _ in conftest.leftover_processes([vp_root])} == {fake.pid, real.pid}
        left = conftest.settle_leftovers([vp_root], grace_s=0.2)
        assert {p for p, _, _ in left} == {fake.pid, real.pid}
        assert fake.wait(10) == -signal.SIGKILL           # the fake one only
        assert real.poll() is None and other.poll() is None
    finally:
        for p in (fake, real, other):
            if p.poll() is None:
                p.kill()
            p.wait(10)
    assert conftest.leftover_processes([vp_root]) == []


# -- the pieces --------------------------------------------------------------------------------

def test_the_orphan_aware_sleep_ends_early_only_without_an_engine() -> None:
    mine = {P.PARENT_PID_ENV: str(os.getppid())}
    gone = {P.PARENT_PID_ENV: str(os.getppid() + 100_000)}
    t0 = time.monotonic()
    assert P.sleep_unless_orphaned(0.3, environ=mine, poll_s=0.05) is False
    assert time.monotonic() - t0 >= 0.29
    t0 = time.monotonic()
    assert P.sleep_unless_orphaned(10**9, environ=gone, poll_s=0.05) is True
    assert time.monotonic() - t0 < 1.0
    assert P.sleep_unless_orphaned(0.0, environ={}) is False     # no pid: only ppid 1 counts


def test_the_engine_watch_calls_back_once_the_engine_is_gone() -> None:
    called: list[float] = []
    t0 = time.monotonic()
    thread = P.watch_engine(lambda: called.append(time.monotonic() - t0),
                            environ={P.PARENT_PID_ENV: str(os.getppid() + 100_000)}, poll_s=0.05)
    thread.join(timeout=5)
    assert len(called) == 1 and called[0] < 1.0
    stays: list[bool] = []
    env = {P.PARENT_PID_ENV: str(os.getppid())}
    thread = P.watch_engine(lambda: stays.append(True), environ=env, poll_s=0.05)
    time.sleep(0.3)
    assert thread.is_alive() and stays == []
    env[P.PARENT_PID_ENV] = str(os.getppid() + 100_000)     # now it is gone: the thread ends
    thread.join(timeout=5)
    assert not thread.is_alive() and stays == [True]
