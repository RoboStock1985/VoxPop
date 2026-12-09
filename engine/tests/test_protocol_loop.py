"""The host loop (SPEC §8.3, §8.7.6-§8.7.8, §8.10, §8.11; §10.3.2-§10.3.3, §10.4.5-§10.4.6).

In-process: :class:`HostLoop` runs on the test's main thread (signal handlers run there) with a
dummy backend, while the test script runs on a helper thread, writing commands into a pipe and
reading events from another. The lease is a temporary lease directory; the test plays the engine
through the same open file description (OFD) it gives the host, and the other app through a child
process holding its own OFD. Checked:

- ``ping`` answered within 1 s mid-command (step loop and one long call);
- every cancel case of §8.11.1: queued, waiting for the lease, at a step, after a call, while
  writing, finished, and a stop swallowed by a library;
- §8.10 and §10.3.2: a section on the engine's lease is a no-op ``LOCK_EX``; lease events against
  a held test lease; ``lease_wait_s``; ``lease_error``; the synchronise point before each terminal
  event of a section; the host never calls ``LOCK_UN``;
- drains on stdin EOF, SIGTERM, SIGINT and a broken event pipe (exit 4), taking ``LOCK_EX`` and
  waiting out another app's section first; ``shutdown`` (exit 0) never locks; ``cuda`` exits 2;
- in real processes: stdout claimed, SIGTERM and PDEATHSIG drains, SIGUSR1 stacks, parent gone
  (exit 3), a refused lease fd (exit 1), and the lease fd closed in forks and not inherited.

The real lease directory is guarded (C10). Only processes these tests start are signalled.
"""
from __future__ import annotations

import errno
import fcntl
import json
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
from voxpop_engine import protocol as P
from voxpop_engine.lease import LeaseClient

ENGINE_DIR = Path(__file__).resolve().parents[1]
REAL_FLOCK = fcntl.flock          # the engine's own calls bypass the spy
NB = fcntl.LOCK_EX | fcntl.LOCK_NB
MODEL = "chatterbox-en"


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
# A journal, a dummy backend and the harness
# ---------------------------------------------------------------------------

class Journal:
    """Backend calls, flock calls and sent events, in the order they happened."""

    def __init__(self) -> None:
        self.items: list[tuple[Any, ...]] = []
        self._lock = threading.Lock()

    def add(self, *item: Any) -> None:
        with self._lock:
            self.items.append(item)

    def index(self, pred: Callable[[tuple[Any, ...]], bool]) -> int:
        with self._lock:
            for i, item in enumerate(self.items):
                if pred(item):
                    return i
        raise AssertionError(f"no such journal item in {self.items}")

    def flocks(self, fd: int) -> list[tuple[int, str]]:
        with self._lock:
            return [(op, result) for kind, *rest in self.items if kind == "flock"
                    for f, op, result in [rest] if f == fd]


def event_at(journal: Journal, ev: str, req_id: str | None) -> int:
    return journal.index(lambda i: i[:3] == ("event", ev, req_id))


class JournalWriter(P.ProtocolWriter):
    def __init__(self, out: int, journal: Journal, **kw: Any) -> None:
        super().__init__(out, **kw)
        self.journal = journal

    def emit(self, event: Any) -> bool:
        ok = super().emit(event)
        if ok:
            self.journal.add("event", event.get("ev"), event.get("req_id"))
        return ok


@pytest.fixture
def journal(monkeypatch: pytest.MonkeyPatch) -> Journal:
    """Records every ``fcntl.flock`` call the code under test makes."""
    j = Journal()

    def spy(fd: int, op: int) -> None:
        try:
            REAL_FLOCK(fd, op)
        except OSError as exc:
            j.add("flock", fd, op, type(exc).__name__)
            raise
        j.add("flock", fd, op, "ok")

    monkeypatch.setattr(fcntl, "flock", spy)
    return j


class Dummy(P.HostBackend):
    """A TTS backend with no model: ``load`` makes a (pretend) CUDA context; ``tts.generate`` runs
    ``steps`` steps (``mode="step"``) or one long call (``mode="call"``), then writes a file."""

    def __init__(self, journal: Journal, *, mode: str = "step", steps: int = 40,
                 step_s: float = 0.02, call_s: float = 0.0, write_s: float = 0.0,
                 fail: BaseException | None = None, swallow: bool = False,
                 context: bool = False) -> None:
        self.journal = journal
        self.mode, self.steps, self.step_s, self.call_s = mode, steps, step_s, call_s
        self.write_s, self.fail, self.swallow = write_s, fail, swallow
        self.context = context
        self.loaded: dict[str, float] = {}
        self.started: list[str] = []
        self.steps_done = 0
        self.freed: list[str] = []
        self.discarded: list[str] = []

    def cancel_mode(self, command: P.Command) -> str:
        return self.mode

    def synchronize(self) -> None:
        self.journal.add("sync")

    def has_cuda_context(self) -> bool:
        return self.context

    def status(self) -> dict[str, Any]:
        return {"loaded": [{"model_key": k, "vram_mb": v, "voices_cached": 0}
                           for k, v in sorted(self.loaded.items())],
                "vram_reserved_mb": float(sum(self.loaded.values()))}

    def unload_all(self) -> list[str]:
        keys = sorted(self.loaded)
        self.loaded.clear()
        self.journal.add("unload_all", tuple(keys))
        return keys

    def free_memory(self, error: P.HostError) -> None:
        self.freed.append(error.code)
        self.journal.add("free_memory")

    def discard(self, ctx: P.CommandContext, payload: Any) -> None:
        self.discarded.append(ctx.req_id)

    def handle(self, ctx: P.CommandContext) -> dict[str, Any]:
        self.started.append(ctx.req_id)
        self.journal.add("handle", ctx.cmd, ctx.req_id)
        if ctx.cmd == "load":
            self.context = True
            already = ctx["model_key"] in self.loaded
            self.loaded[ctx["model_key"]] = 1000.0
            ctx.gpu_done()
            return {"model_key": ctx["model_key"], "already_loaded": already, "evicted": [],
                    "load_s": 0.0, "warmup_s": 0.0, "vram_model_mb": 1000.0,
                    "vram_reserved_mb": 1000.0, "vram_method": "fake", "rss_mb": None,
                    "rss_peak_mb": None, "model_rev": "0" * 40, "device": "cuda",
                    "precision": "fp32"}
        assert ctx.cmd == "tts.generate", ctx.cmd
        if self.mode == "step":
            for i in range(self.steps):
                try:
                    ctx.step()
                except P.CommandCancelled:
                    if self.swallow:     # a library that turns the stop into its own error
                        raise RuntimeError("the sampler stopped unexpectedly") from None
                    raise
                time.sleep(self.step_s)
                self.steps_done += 1
                ctx.progress((i + 1) / self.steps)
        else:
            self.journal.add("call_start")
            time.sleep(self.call_s)
            self.journal.add("call_end")
        if self.fail is not None:
            raise self.fail
        ctx.gpu_done()
        path = ctx.output(ctx["out_wav"])
        with open(path, "wb") as f:
            f.write(b"RIFF")
            if self.write_s:
                f.flush()
                self.journal.add("writing")
                time.sleep(self.write_s)
            f.write(b"\0" * 40)
        self.journal.add("wrote", path)
        return {"out_wav": path, "sample_rate": 24000, "channels": 1, "frames": 24000,
                "duration": 1.0, "text_chars": len(ctx["text"]), "gen_s": 0.1, "rtf": 0.1,
                "vram_peak_mb": None, "vram_reserved_mb": 1000.0, "vram_method": "fake",
                "rss_mb": None, "rss_peak_mb": None, "seed_used": ctx["seed"],
                "model_rev": "0" * 40, "device": "cuda", "precision": "fp32",
                "params_resolved": dict(ctx.command.params_resolved or {}), "notes": []}


class Harness:
    """One in-process host: stdin and stdout are pipes; :meth:`drive` runs the loop on the main
    thread and ``script(h)`` on a helper thread, and returns the loop's exit code."""

    def __init__(self, backend: Dummy, tmp_dir: Path, *, lease_fd: int | None = None,
                 signals: bool = False, environ: dict[str, str] | None = None) -> None:
        self.backend = backend
        self.journal = backend.journal
        self.tmp_dir = tmp_dir
        self.stdin_r, self.stdin_w = os.pipe()
        self.out_r, self.out_w = os.pipe()
        self.logs: list[str] = []
        self.writer = JournalWriter(self.out_w, self.journal, log=self.logs.append)
        self.parser = P.CommandParser.for_host("chatterbox", fake=True, tmp_dir=tmp_dir)
        self.lease = None if lease_fd is None else P.HostLease(lease_fd, host="chatterbox",
                                                                log=self.logs.append)
        self.signals = P.HostSignals() if signals else None
        self.loop = P.HostLoop(backend, self.writer, self.parser, host="chatterbox",
                               lease=self.lease, signals=self.signals,
                               environ={} if environ is None else environ, log=self.logs.append)
        self.events: list[tuple[float, dict[str, Any]]] = []
        self.sent: dict[str, float] = {}
        self._cond = threading.Condition()
        self._stop = threading.Event()
        self._collector = threading.Thread(target=self._collect, daemon=True)
        self._collector.start()

    # -- the wire ------------------------------------------------------------------------------

    def _collect(self) -> None:
        buf = b""
        while not self._stop.is_set():
            ready, _, _ = select.select([self.out_r], [], [], 0.02)
            if not ready:
                continue
            chunk = os.read(self.out_r, 65536)
            if not chunk:
                break
            *lines, buf = (buf + chunk).split(b"\n")
            now = time.monotonic()
            with self._cond:
                self.events.extend((now, P.decode_event(line)) for line in lines if line.strip())
                self._cond.notify_all()

    def send(self, cmd: str, req_id: str, **fields: Any) -> None:
        self.sent[req_id] = time.monotonic()
        os.write(self.stdin_w, P.encode_line({"cmd": cmd, "req_id": req_id, **fields}))

    def generate(self, req_id: str, **fields: Any) -> str:
        out = str(self.tmp_dir / f"{req_id.replace(':', '_')}.wav")
        self.send("tts.generate", req_id, model_key=MODEL, text="Hello there.", language="en",
                  seed=7, out_wav=out, **fields)
        return out

    def wait(self, pred: Callable[[dict[str, Any]], bool], timeout: float = 10.0,
             what: str = "an event") -> dict[str, Any]:
        deadline = time.monotonic() + timeout
        with self._cond:
            while True:
                for _, ev in self.events:
                    if pred(ev):
                        return ev
                left = deadline - time.monotonic()
                if left <= 0:
                    raise AssertionError(f"timed out waiting for {what}; got "
                                         f"{[e for _, e in self.events]}; log {self.logs}")
                self._cond.wait(min(left, 0.05))

    def terminal(self, req_id: str, timeout: float = 10.0) -> dict[str, Any]:
        return self.wait(lambda e: e.get("req_id") == req_id and e["ev"] in P.TERMINAL_EVENTS,
                         timeout, f"the terminal event of {req_id}")

    def arrival(self, event: dict[str, Any]) -> float:
        with self._cond:
            return next(t for t, e in self.events if e is event)

    def of(self, req_id: str) -> list[dict[str, Any]]:
        with self._cond:
            return [e for _, e in self.events if e.get("req_id") == req_id]

    def close_stdin(self) -> None:
        if self.stdin_w is not None:
            os.close(self.stdin_w)
            self.stdin_w = None  # type: ignore[assignment]

    def stop_collecting(self) -> None:
        self._stop.set()
        self._collector.join(5)

    # -- running -------------------------------------------------------------------------------

    def drive(self, script: Callable[[Harness], None], ready: dict[str, Any] | None = None) -> int:
        failure: list[BaseException] = []

        def body() -> None:
            try:
                script(self)
            except BaseException as exc:      # let the loop drain, then fail the test
                failure.append(exc)
                self.close_stdin()

        helper = threading.Thread(target=body, name="test-script", daemon=True)
        if self.signals is not None:
            self.signals.install(dump=False)
        try:
            helper.start()
            code = self.loop.run(self.stdin_r, ready=ready)
            helper.join(30)
        finally:
            if self.signals is not None:
                self.signals.restore()
            self.close_stdin()
            if self.loop.reader is not None:
                self.loop.reader.join(10)
            os.close(self.out_w)
            self._collector.join(10)
            self._stop.set()
            for fd in (self.out_r, self.stdin_r):
                try:
                    os.close(fd)
                except OSError:
                    pass
        if failure:
            raise failure[0]
        assert not helper.is_alive(), "the test script is still running"
        return code


@pytest.fixture
def tmp_dir(vp_root: Path) -> Path:
    path = vp_root / "home" / "tmp"
    path.mkdir(parents=True, exist_ok=True)
    return path


@pytest.fixture
def lease_dir(vp_root: Path) -> Path:
    return vp_root / "lease"


@pytest.fixture
def engine_fd(lease_dir: Path) -> Iterator[int]:
    """The engine's OFD for one host (§10.3.2), which the host shares."""
    client = LeaseClient(lease_dir, fake=True)
    client.run_checks()
    fd = client.open_ofd()
    yield fd
    try:
        os.close(fd)
    except OSError:
        pass


def held_elsewhere(lease_dir: Path) -> bool:
    """Whether a fresh OFD is refused the lease (some other OFD holds it)."""
    fd = os.open(lease_dir / lease.LOCK_NAME, os.O_RDWR | os.O_CLOEXEC)
    try:
        REAL_FLOCK(fd, NB)
    except BlockingIOError:
        return True
    finally:
        os.close(fd)
    return False


HOLD = r'''
import fcntl, os, sys
fd = os.open(sys.argv[1], os.O_RDWR | os.O_CLOEXEC)
fcntl.flock(fd, fcntl.LOCK_EX)
print(os.getpid(), flush=True)
sys.stdin.read()
'''


class Holder:
    """Another app: a child holding the lease through its own OFD until released."""

    def __init__(self, lease_dir: Path) -> None:
        self.proc = subprocess.Popen([sys.executable, "-c", HOLD, str(lease_dir / lease.LOCK_NAME)],
                                     stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        assert self.proc.stdout is not None
        self.pid = int(self.proc.stdout.readline())
        self.released_at: float | None = None

    def release(self) -> None:
        if self.proc.poll() is None:
            assert self.proc.stdin is not None
            self.proc.stdin.close()
            self.proc.wait(10)
            self.released_at = time.monotonic()


@pytest.fixture
def holders() -> Iterator[list[Holder]]:
    made: list[Holder] = []
    try:
        yield made
    finally:
        for h in made:
            h.release()


# ---------------------------------------------------------------------------
# ping (§8.7.7)
# ---------------------------------------------------------------------------

def test_ping_is_answered_within_1_s_mid_command(tmp_dir: Path, engine_fd: int,
                                                  journal: Journal) -> None:
    backend = Dummy(journal, steps=100, step_s=0.02)
    h = Harness(backend, tmp_dir, lease_fd=engine_fd)
    pings: list[dict[str, Any]] = []

    def script(h: Harness) -> None:
        h.send("load", "l:1", model_key=MODEL)
        assert h.terminal("l:1")["ev"] == "done"
        h.generate("g:1", progress=True)
        h.wait(lambda e: e["ev"] == "progress" and e["req_id"] == "g:1" and e["frac"] > 0,
               what="progress")
        for n in range(3):
            h.send("ping", f"p:{n}")
            ev = h.terminal(f"p:{n}", timeout=5)
            assert h.arrival(ev) - h.sent[f"p:{n}"] < 1.0
            pings.append(ev)
            time.sleep(0.2)
        assert h.terminal("g:1")["ev"] == "done"
        h.send("ping", "p:idle")
        pings.append(h.terminal("p:idle"))
        h.send("shutdown", "s:1")

    assert h.drive(script) == P.EXIT_OK
    for ev in pings[:3]:
        assert not P.event_problems(ev)
        assert ev["state"] == "in_section" and ev["lease_held"] is True
        assert ev["running"]["req_id"] == "g:1" and ev["running"]["cmd"] == "tts.generate"
        assert ev["running"]["last_progress_s"] is not None
        assert ev["running"]["last_progress_s"] < 0.5
        assert ev["loaded"] == [{"model_key": MODEL, "vram_mb": 1000.0, "voices_cached": 0}]
        assert ev["vram_reserved_mb"] == 1000.0 and ev["rss_mb"] > 0
    assert pings[0]["running"]["since_s"] < pings[2]["running"]["since_s"]
    idle = pings[3]
    assert (idle["state"], idle["running"], idle["lease_held"]) == ("idle", None, False)


def test_ping_is_answered_during_one_long_call(tmp_dir: Path, engine_fd: int,
                                               journal: Journal) -> None:
    backend = Dummy(journal, mode="call", call_s=2.0)
    h = Harness(backend, tmp_dir, lease_fd=engine_fd)

    def script(h: Harness) -> None:
        h.generate("g:1")
        h.wait(lambda e: e["ev"] == "lease" and e["state"] == "acquired", what="acquired")
        time.sleep(0.6)
        h.send("ping", "p:1")
        ev = h.terminal("p:1", timeout=5)
        assert h.arrival(ev) - h.sent["p:1"] < 1.0
        assert ev["state"] == "in_section" and ev["running"]["since_s"] >= 0.5
        assert ev["running"]["last_progress_s"] is None      # no step, no progress yet
        assert h.terminal("g:1")["ev"] == "done"
        h.send("shutdown", "s:1")

    assert h.drive(script) == P.EXIT_OK


# ---------------------------------------------------------------------------
# Cancel (§8.7.6, §8.11.1)
# ---------------------------------------------------------------------------

def test_cancel_at_a_step_stops_the_section_and_synchronises_first(
        tmp_dir: Path, engine_fd: int, lease_dir: Path, journal: Journal) -> None:
    backend = Dummy(journal, steps=200, step_s=0.02)
    h = Harness(backend, tmp_dir, lease_fd=engine_fd)
    out: list[str] = []
    timing: dict[str, float] = {}

    def script(h: Harness) -> None:
        out.append(h.generate("g:1", progress=True))
        h.wait(lambda e: e["ev"] == "progress" and e["frac"] > 0, what="progress")
        h.send("cancel", "c:1", target="g:1")
        assert h.terminal("c:1") == {"ev": "done", "req_id": "c:1", "cmd": "cancel",
                                     "target": "g:1", "found": True}
        end = h.terminal("g:1", timeout=5)
        timing["s"] = h.arrival(end) - h.sent["c:1"]
        h.send("shutdown", "s:1")

    assert h.drive(script) == P.EXIT_OK
    assert h.of("g:1")[-1] == {"ev": "cancelled", "req_id": "g:1", "cmd": "tts.generate",
                               "at": "section"}
    assert timing["s"] < 1.0
    assert 0 < backend.steps_done < 200
    assert not os.path.exists(out[0])
    sync = journal.index(lambda i: i == ("sync",))
    assert sync < event_at(journal, "cancelled", "g:1")
    # the section took the lease through the shared OFD and the host never unlocked it
    assert journal.flocks(engine_fd) == [(NB, "ok")]
    assert held_elsewhere(lease_dir)


def test_cancel_of_a_queued_command_ends_it_at_once_and_it_never_starts(
        tmp_dir: Path, engine_fd: int, journal: Journal) -> None:
    backend = Dummy(journal, steps=60, step_s=0.02)
    h = Harness(backend, tmp_dir, lease_fd=engine_fd)

    def script(h: Harness) -> None:
        h.generate("g:1")
        h.wait(lambda e: e["ev"] == "lease" and e["req_id"] == "g:1", what="g:1's section")
        out2 = h.generate("g:2")
        h.send("cancel", "c:1", target="g:2")
        assert h.terminal("c:1")["found"] is True
        ev = h.terminal("g:2", timeout=2)
        assert ev == {"ev": "cancelled", "req_id": "g:2", "cmd": "tts.generate", "at": "queued"}
        assert not any(e["ev"] == "done" for e in h.of("g:1"))      # still running
        assert h.terminal("g:1")["ev"] == "done"
        assert not os.path.exists(out2)
        h.send("shutdown", "s:1")

    assert h.drive(script) == P.EXIT_OK
    assert backend.started == ["g:1"]
    assert h.of("g:2") == [{"ev": "cancelled", "req_id": "g:2", "cmd": "tts.generate",
                            "at": "queued"}]


def test_cancel_while_waiting_for_the_lease_never_takes_it(
        tmp_dir: Path, engine_fd: int, lease_dir: Path, journal: Journal,
        holders: list[Holder]) -> None:
    holder = Holder(lease_dir)
    holders.append(holder)
    backend = Dummy(journal)
    h = Harness(backend, tmp_dir, lease_fd=engine_fd)
    waited: dict[str, Any] = {}

    def script(h: Harness) -> None:
        h.generate("g:1")
        waiting = h.wait(lambda e: e["ev"] == "lease" and e["state"] == "waiting",
                         what="lease waiting")
        waited["event"] = waiting
        h.send("ping", "p:1")
        waited["ping"] = h.terminal("p:1")
        time.sleep(0.5)
        h.send("cancel", "c:1", target="g:1")
        end = h.terminal("g:1", timeout=5)
        waited["cancel_s"] = h.arrival(end) - h.sent["c:1"]
        holder.release()
        h.send("shutdown", "s:1")

    assert h.drive(script) == P.EXIT_OK
    assert h.of("g:1")[-1] == {"ev": "cancelled", "req_id": "g:1", "cmd": "tts.generate",
                               "at": "lease_wait"}
    assert waited["cancel_s"] < 1.0
    assert waited["event"]["holder"]["pid"] == holder.pid
    assert (waited["ping"]["state"], waited["ping"]["lease_held"]) == ("waiting_lease", False)
    assert backend.started == []
    assert ("sync",) not in journal.items[:event_at(journal, "cancelled", "g:1")]   # no GPU work
    assert all(result == "BlockingIOError" for _, result in journal.flocks(engine_fd))
    assert not held_elsewhere(lease_dir)          # free once the other app let go: never taken


def test_cancel_during_a_call_model_discards_its_output_after_the_call(
        tmp_dir: Path, engine_fd: int, journal: Journal) -> None:
    backend = Dummy(journal, mode="call", call_s=0.8)
    h = Harness(backend, tmp_dir, lease_fd=engine_fd)
    out: list[str] = []

    def script(h: Harness) -> None:
        out.append(h.generate("g:1"))
        h.wait(lambda e: e["ev"] == "lease" and e["state"] == "acquired", what="acquired")
        time.sleep(0.2)
        h.send("cancel", "c:1", target="g:1")
        assert h.terminal("c:1")["found"] is True
        h.terminal("g:1")
        h.send("shutdown", "s:1")

    assert h.drive(script) == P.EXIT_OK
    assert h.of("g:1")[-1]["at"] == "after_call"
    call_end = journal.index(lambda i: i == ("call_end",))
    assert call_end < journal.index(lambda i: i == ("sync",)) < event_at(journal, "cancelled", "g:1")
    assert not any(i[0] == "wrote" for i in journal.items)     # discarded before it was written
    assert not os.path.exists(out[0])


def test_cancel_while_writing_completes_the_write_then_deletes_the_file(
        tmp_dir: Path, engine_fd: int, journal: Journal) -> None:
    backend = Dummy(journal, steps=3, step_s=0.01, write_s=0.6)
    h = Harness(backend, tmp_dir, lease_fd=engine_fd)
    out: list[str] = []
    seen: dict[str, Any] = {}

    def script(h: Harness) -> None:
        out.append(h.generate("g:1"))
        deadline = time.monotonic() + 5
        while ("writing",) not in journal.items:
            assert time.monotonic() < deadline, "the backend never started writing"
            time.sleep(0.01)
        h.send("ping", "p:1")
        seen["ping"] = h.terminal("p:1")
        h.send("cancel", "c:1", target="g:1")
        assert h.terminal("c:1")["found"] is True
        h.terminal("g:1")
        h.send("shutdown", "s:1")

    assert h.drive(script) == P.EXIT_OK
    assert seen["ping"]["state"] == "writing"
    assert h.of("g:1")[-1]["at"] == "after_call"
    assert journal.index(lambda i: i[0] == "wrote") < event_at(journal, "cancelled", "g:1")
    assert not os.path.exists(out[0]) and backend.discarded == ["g:1"]


def test_cancel_of_a_finished_or_unknown_command_finds_nothing(
        tmp_dir: Path, engine_fd: int, journal: Journal) -> None:
    backend = Dummy(journal, steps=2, step_s=0.0)
    h = Harness(backend, tmp_dir, lease_fd=engine_fd)

    def script(h: Harness) -> None:
        out = h.generate("g:1")
        assert h.terminal("g:1")["ev"] == "done"
        h.send("cancel", "c:1", target="g:1")
        assert h.terminal("c:1")["found"] is False
        h.send("cancel", "c:2", target="g:never")
        assert h.terminal("c:2")["found"] is False
        assert os.path.exists(out)
        h.send("shutdown", "s:1")

    assert h.drive(script) == P.EXIT_OK
    assert [e["ev"] for e in h.of("g:1")].count("done") == 1


def test_cancel_wins_when_a_library_swallows_the_stop(tmp_dir: Path, engine_fd: int,
                                                      journal: Journal) -> None:
    backend = Dummy(journal, steps=200, step_s=0.02, swallow=True)
    h = Harness(backend, tmp_dir, lease_fd=engine_fd)

    def script(h: Harness) -> None:
        h.generate("g:1")
        h.wait(lambda e: e["ev"] == "lease" and e["state"] == "acquired", what="acquired")
        time.sleep(0.1)
        h.send("cancel", "c:1", target="g:1")
        h.terminal("g:1")
        h.send("shutdown", "s:1")

    assert h.drive(script) == P.EXIT_OK
    assert h.of("g:1")[-1] == {"ev": "cancelled", "req_id": "g:1", "cmd": "tts.generate",
                               "at": "section"}


# ---------------------------------------------------------------------------
# The lease inside a host (§8.10, §10.3.2)
# ---------------------------------------------------------------------------

def test_a_section_on_the_engines_lease_is_a_no_op_lock_ex(
        tmp_dir: Path, engine_fd: int, lease_dir: Path, journal: Journal) -> None:
    REAL_FLOCK(engine_fd, NB)         # the engine takes the lease before sending (§10.3.2)
    backend = Dummy(journal, steps=3, step_s=0.0)
    h = Harness(backend, tmp_dir, lease_fd=engine_fd)

    def script(h: Harness) -> None:
        h.generate("g:1", progress=True)
        h.terminal("g:1")
        REAL_FLOCK(engine_fd, fcntl.LOCK_UN)      # ... and releases after the terminal event
        h.send("shutdown", "s:1")

    assert h.drive(script) == P.EXIT_OK
    kinds = [(e["ev"], e.get("state")) for e in h.of("g:1")]
    assert kinds[0] == ("lease", "acquired") and kinds[-1] == ("done", None)
    acquired, done = h.of("g:1")[0], h.of("g:1")[-1]
    limits = P.default_limits(True)
    assert acquired["waited_s"] == 0.0
    assert acquired["max_hold_s"] == pytest.approx(
        limits["generate_base_s"] + limits["generate_s_per_char"] * len("Hello there."))
    assert done["lease_wait_s"] == 0.0 and done["lease_hold_s"] >= 0
    progress = [e["frac"] for e in h.of("g:1") if e["ev"] == "progress"]
    assert progress[0] == 0.0 and progress[-1] == 1.0
    assert journal.flocks(engine_fd) == [(NB, "ok")]
    assert journal.index(lambda i: i == ("sync",)) < event_at(journal, "done", "g:1")
    assert not held_elsewhere(lease_dir)


def test_lease_events_against_a_held_test_lease(tmp_dir: Path, engine_fd: int,
                                                lease_dir: Path, journal: Journal,
                                                holders: list[Holder]) -> None:
    holder = Holder(lease_dir)
    holders.append(holder)
    backend = Dummy(journal, steps=3, step_s=0.0)
    h = Harness(backend, tmp_dir, lease_fd=engine_fd)

    def script(h: Harness) -> None:
        h.generate("g:1")
        h.wait(lambda e: e["ev"] == "lease" and e["state"] == "waiting", what="waiting")
        time.sleep(1.3)
        holder.release()
        assert h.terminal("g:1")["ev"] == "done"
        REAL_FLOCK(engine_fd, fcntl.LOCK_UN)
        h.send("shutdown", "s:1")

    assert h.drive(script) == P.EXIT_OK
    events = h.of("g:1")
    states = [e["state"] for e in events if e["ev"] == "lease"]
    assert states[0] == "waiting" and states[-1] == "acquired"
    assert set(states[1:-1]) <= {"holder"}     # sent only if the holder changed
    assert "released" not in states            # the engine releases (§10.3.2)
    waiting = events[0]
    assert waiting["holder"]["pid"] == holder.pid and waiting["waited_s"] < 0.5
    acquired = next(e for e in events if e.get("state") == "acquired")
    assert acquired["waited_s"] >= 1.2
    assert events[-1]["ev"] == "done" and events[-1]["lease_wait_s"] == acquired["waited_s"]
    assert journal.flocks(engine_fd)[-1] == (NB, "ok")
    assert fcntl.LOCK_UN not in [op for op, _ in journal.flocks(engine_fd)]
    assert not P.event_problems(waiting) and not P.event_problems(acquired)


def test_lease_wait_s_ends_with_lease_timeout_and_never_takes_the_lease(
        tmp_dir: Path, engine_fd: int, lease_dir: Path, journal: Journal,
        holders: list[Holder]) -> None:
    holder = Holder(lease_dir)
    holders.append(holder)
    backend = Dummy(journal)
    h = Harness(backend, tmp_dir, lease_fd=engine_fd)

    def script(h: Harness) -> None:
        h.generate("g:1", lease_wait_s=0.3)
        end = h.terminal("g:1", timeout=5)
        assert 0.25 <= h.arrival(end) - h.sent["g:1"] < 1.5
        holder.release()
        h.send("shutdown", "s:1")

    assert h.drive(script) == P.EXIT_OK
    end = h.of("g:1")[-1]
    assert (end["ev"], end["code"], end["fatal"]) == ("error", "lease_timeout", False)
    assert end["details"]["waited_s"] >= 0.3
    assert backend.started == []
    assert not held_elsewhere(lease_dir)


def test_lease_error_drains_without_further_lease_calls(
        tmp_dir: Path, engine_fd: int, journal: Journal, monkeypatch: pytest.MonkeyPatch) -> None:
    def broken(fd: int, op: int) -> None:
        journal.add("flock", fd, op, "EBADF")
        raise OSError(errno.EBADF, "Bad file descriptor")

    monkeypatch.setattr(fcntl, "flock", broken)
    backend = Dummy(journal, context=True)
    backend.loaded[MODEL] = 1000.0
    h = Harness(backend, tmp_dir, lease_fd=engine_fd)

    def script(h: Harness) -> None:
        h.generate("g:1")
        h.terminal("g:1")

    assert h.drive(script) == P.EXIT_DRAINED
    end = h.of("g:1")[-1]
    assert (end["code"], end["fatal"]) == ("lease_error", True)
    assert len(journal.flocks(engine_fd)) == 1            # no lease call after the failure
    assert ("unload_all", (MODEL,)) in journal.items


# ---------------------------------------------------------------------------
# Drain (§8.11.4, §8.11.5, §10.4.5, §10.4.6) and shutdown (§8.7.8)
# ---------------------------------------------------------------------------

def test_stdin_eof_drains_takes_lock_ex_and_never_unlocks(
        tmp_dir: Path, engine_fd: int, lease_dir: Path, journal: Journal,
        monkeypatch: pytest.MonkeyPatch) -> None:
    notes: list[lease.Note] = []
    real_write = lease.write_holder_note

    def spy(directory: Any, note: lease.Note) -> None:
        notes.append(note)
        real_write(directory, note)

    monkeypatch.setattr(lease, "write_holder_note", spy)
    backend = Dummy(journal)
    h = Harness(backend, tmp_dir, lease_fd=engine_fd)

    def script(h: Harness) -> None:
        h.send("load", "l:1", model_key=MODEL)
        assert h.terminal("l:1")["ev"] == "done"
        REAL_FLOCK(engine_fd, fcntl.LOCK_UN)       # the engine's release after the section
        h.close_stdin()                            # the engine is gone

    assert h.drive(script) == P.EXIT_DRAINED
    ops = journal.flocks(engine_fd)
    assert ops == [(NB, "ok"), (NB, "ok")] and fcntl.LOCK_UN not in [op for op, _ in ops]
    second = [i for i, item in enumerate(journal.items) if item[0] == "flock"][-1]
    assert second < journal.index(lambda i: i[0] == "unload_all")
    assert ("unload_all", (MODEL,)) in journal.items
    models = [e for _, e in h.events if e["ev"] == "models"]
    assert models and models[-1]["reason"] == "shutdown" and models[-1]["loaded"] == []
    assert held_elsewhere(lease_dir)               # still held: only the exit ends it
    assert [(n.pid, n.purpose, n.host) for n in notes] == [(os.getpid(), "teardown", "chatterbox")]
    assert lease.read_holder_note(lease_dir) is None    # deleted just before the exit
    assert any("stdin closed without shutdown" in line for line in h.logs)


@pytest.mark.parametrize("sig", [signal.SIGTERM, signal.SIGINT])
def test_a_signal_mid_command_drains_and_refuses_later_commands(
        sig: signal.Signals, tmp_dir: Path, engine_fd: int, lease_dir: Path,
        journal: Journal) -> None:
    backend = Dummy(journal, steps=300, step_s=0.02)
    h = Harness(backend, tmp_dir, lease_fd=engine_fd, signals=True)
    out: list[str] = []

    def script(h: Harness) -> None:
        h.send("load", "l:1", model_key=MODEL)
        h.terminal("l:1")
        out.append(h.generate("g:1"))
        h.wait(lambda e: e["ev"] == "lease" and e["req_id"] == "g:1", what="g:1's section")
        h.generate("g:2")                               # queued behind g:1
        time.sleep(0.1)
        os.kill(os.getpid(), sig)
        h.terminal("g:1", timeout=5)
        h.send("ping", "p:1")
        h.wait(lambda e: e.get("req_id") == "p:1", what="the ping")
        h.send("load", "l:2", model_key=MODEL)
        h.terminal("l:2")

    assert h.drive(script) == P.EXIT_DRAINED
    assert h.of("g:1")[-1]["at"] == "section" and not os.path.exists(out[0])
    for req_id in ("g:2", "l:2"):
        end = h.of(req_id)[-1]
        assert (end["ev"], end["code"]) == ("error", "shutting_down"), end
    ping = h.of("p:1")[-1]
    assert ping["ev"] == "done" and ping["state"] == "draining"
    ops = journal.flocks(engine_fd)
    assert len(ops) == 3 and all(op == NB for op, _ in ops)     # load, g:1, the drain's LOCK_EX
    assert journal.index(lambda i: i == ("unload_all", (MODEL,))) > \
        event_at(journal, "cancelled", "g:1")
    assert held_elsewhere(lease_dir)
    assert lease.read_holder_note(lease_dir) is None      # the engine is alive: no note
    assert any(signal.Signals(sig).name in line for line in h.logs)


def test_a_drain_waits_out_another_apps_section_before_tearing_down(
        tmp_dir: Path, engine_fd: int, lease_dir: Path, journal: Journal,
        holders: list[Holder]) -> None:
    backend = Dummy(journal)
    h = Harness(backend, tmp_dir, lease_fd=engine_fd)
    marks: dict[str, float] = {}

    def script(h: Harness) -> None:
        h.send("load", "l:1", model_key=MODEL)
        h.terminal("l:1")
        REAL_FLOCK(engine_fd, fcntl.LOCK_UN)
        holder = Holder(lease_dir)
        holders.append(holder)
        try:
            h.close_stdin()
            time.sleep(1.0)
            marks["still_loaded"] = float(bool(backend.loaded))
        finally:
            holder.release()      # a failure here must not leave the drain waiting

    assert h.drive(script) == P.EXIT_DRAINED
    assert marks["still_loaded"] == 1.0          # no teardown during the other app's section
    assert ("unload_all", (MODEL,)) in journal.items
    ops = journal.flocks(engine_fd)
    assert ops[-1] == (NB, "ok") and "BlockingIOError" in [r for _, r in ops]
    assert fcntl.LOCK_UN not in [op for op, _ in ops]
    assert held_elsewhere(lease_dir)


def test_a_host_without_a_cuda_context_drains_at_once_without_lease_calls(
        tmp_dir: Path, engine_fd: int, journal: Journal) -> None:
    backend = Dummy(journal)
    h = Harness(backend, tmp_dir, lease_fd=engine_fd)
    assert h.drive(lambda h: h.close_stdin()) == P.EXIT_DRAINED
    assert journal.flocks(engine_fd) == [] and not any(i[0] == "unload_all" for i in journal.items)


def test_a_broken_event_pipe_drains(tmp_dir: Path, engine_fd: int, journal: Journal) -> None:
    backend = Dummy(journal, steps=400, step_s=0.01)
    h = Harness(backend, tmp_dir, lease_fd=engine_fd)

    def script(h: Harness) -> None:
        h.send("load", "l:1", model_key=MODEL)
        h.terminal("l:1")
        h.generate("g:1", progress=True)
        h.wait(lambda e: e["ev"] == "progress" and e["req_id"] == "g:1", what="progress")
        h.stop_collecting()
        os.close(h.out_r)          # the engine closed the event pipe
        h.out_r = os.open(os.devnull, os.O_RDONLY)   # keep the fd number's clean-up harmless

    assert h.drive(script) == P.EXIT_DRAINED
    assert h.writer.broken
    assert any("event pipe is closed" in line for line in h.logs)
    assert ("unload_all", (MODEL,)) in journal.items
    assert 0 < backend.steps_done < 400


def test_shutdown_unloads_answers_and_exits_0_without_lease_calls(
        tmp_dir: Path, engine_fd: int, lease_dir: Path, journal: Journal) -> None:
    backend = Dummy(journal)
    h = Harness(backend, tmp_dir, lease_fd=engine_fd)

    def script(h: Harness) -> None:
        h.send("load", "l:1", model_key=MODEL)
        h.terminal("l:1")
        h.send("shutdown", "s:1")             # the engine holds the lease meanwhile
        assert h.terminal("s:1") == {"ev": "done", "req_id": "s:1", "cmd": "shutdown",
                                     "unloaded": [MODEL]}
        h.send("load", "l:2", model_key=MODEL)
        h.close_stdin()                       # EOF after shutdown changes nothing

    assert h.drive(script) == P.EXIT_OK
    assert journal.flocks(engine_fd) == [(NB, "ok")]           # the load's section only
    assert ("unload_all", (MODEL,)) in journal.items
    models = h.of("s:1")[0]
    assert (models["ev"], models["reason"], models["loaded"]) == ("models", "shutdown", [])
    late = h.of("l:2")
    assert late == [] or late[-1]["code"] == "shutting_down"


def test_a_cuda_error_exits_2_at_once_holding_what_it_holds(
        tmp_dir: Path, engine_fd: int, lease_dir: Path, journal: Journal) -> None:
    backend = Dummy(journal, steps=2, step_s=0.0,
                    fail=RuntimeError("CUDA error: an illegal memory access was encountered"))
    h = Harness(backend, tmp_dir, lease_fd=engine_fd)

    def script(h: Harness) -> None:
        h.send("load", "l:1", model_key=MODEL)
        h.terminal("l:1")
        h.generate("g:1")
        h.terminal("g:1")

    assert h.drive(script) == P.EXIT_FATAL_CUDA
    end = h.of("g:1")[-1]
    assert (end["ev"], end["code"], end["fatal"]) == ("error", "cuda", True)
    assert not any(i[0] == "unload_all" for i in journal.items)
    assert held_elsewhere(lease_dir)


def test_oom_frees_memory_before_its_error_and_the_host_stays_up(
        tmp_dir: Path, engine_fd: int, journal: Journal) -> None:
    class OutOfMemoryError(RuntimeError):
        pass

    backend = Dummy(journal, steps=2, step_s=0.0,
                    fail=OutOfMemoryError("CUDA out of memory. Tried to allocate 2.00 GiB"))
    h = Harness(backend, tmp_dir, lease_fd=engine_fd)

    def script(h: Harness) -> None:
        h.generate("g:1")
        end = h.terminal("g:1")
        assert (end["code"], end["fatal"]) == ("oom", False)
        h.send("ping", "p:1")
        assert h.terminal("p:1")["state"] == "idle"
        h.send("shutdown", "s:1")

    assert h.drive(script) == P.EXIT_OK
    assert backend.freed == ["oom"]
    error_at = event_at(journal, "error", "g:1")
    assert journal.index(lambda i: i == ("free_memory",)) < journal.index(
        lambda i: i == ("sync",)) < error_at


def test_bad_commands_are_answered_by_the_reader_and_the_loop_goes_on(
        tmp_dir: Path, engine_fd: int, journal: Journal) -> None:
    backend = Dummy(journal, steps=2, step_s=0.0)
    h = Harness(backend, tmp_dir, lease_fd=engine_fd)

    def script(h: Harness) -> None:
        os.write(h.stdin_w, b"{not json\n")
        h.wait(lambda e: e["ev"] == "error" and e["req_id"] is None, what="the framing error")
        h.send("tts.generate", "g:1", model_key="nope", text="x", language="en", seed=1,
               out_wav=str(h.tmp_dir / "x.wav"))
        assert h.terminal("g:1")["code"] == "bad_request"
        h.send("shutdown", "s:1")

    assert h.drive(script) == P.EXIT_OK


def test_ready_goes_first_and_a_signal_before_ready_exits_4(tmp_dir: Path,
                                                            journal: Journal) -> None:
    ready = P.ready_event(**READY_FIELDS)
    h = Harness(Dummy(journal), tmp_dir)

    def script(h: Harness) -> None:
        h.send("ping", "p:1")
        h.terminal("p:1")
        h.send("shutdown", "s:1")

    assert h.drive(script, ready=ready) == P.EXIT_OK
    assert [e["ev"] for _, e in h.events][0] == "ready"

    early = Harness(Dummy(journal), tmp_dir, signals=True)
    early.signals.signum = signal.SIGTERM        # as if it came between steps 3 and 9
    assert early.drive(lambda h: None, ready=ready) == P.EXIT_DRAINED
    assert early.events == []


# ---------------------------------------------------------------------------
# Start-up checks, in this process (§8.3, §10.3.3)
# ---------------------------------------------------------------------------

def test_the_lease_fd_check_refuses_what_is_not_a_lease_file(
        engine_fd: int, vp_root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    assert P.check_lease_fd(engine_fd, fake=True) == engine_fd
    assert P.check_lease_fd(str(engine_fd), fake=False) == engine_fd
    other = vp_root / "home" / "other.lock"
    other.write_bytes(b"")
    fd = os.open(other, os.O_RDWR | os.O_CLOEXEC)
    r, w = os.pipe()
    try:
        for bad in (None, "x", -1, 987654, fd, r):
            with pytest.raises(P.StartupError) as caught:
                P.check_lease_fd(bad, fake=True)
            assert caught.value.reason == P.LEASE_FD_INVALID
        monkeypatch.setattr(lease, "is_real_lease_dir", lambda path: True)
        with pytest.raises(P.StartupError, match="real lease file"):
            P.check_lease_fd(engine_fd, fake=True)
        assert P.check_lease_fd(engine_fd, fake=False) == engine_fd
    finally:
        for f in (fd, r, w):
            os.close(f)


def test_parent_is_gone_follows_voxpop_parent_pid() -> None:
    assert not P.parent_is_gone({})
    assert not P.parent_is_gone({P.PARENT_PID_ENV: str(os.getppid())})
    assert P.parent_is_gone({P.PARENT_PID_ENV: str(os.getppid() + 1)})
    assert not P.parent_is_gone({P.PARENT_PID_ENV: "not-a-pid"})
    assert P.engine_pid({P.PARENT_PID_ENV: "4242"}) == 4242
    assert P.engine_pid({}) == os.getppid()


def test_oom_score_adj_values_are_checked() -> None:
    P.write_oom_score_adj(None)
    for bad in ("x", -1, 1001, True):
        with pytest.raises(P.StartupError):
            P.write_oom_score_adj(bad)


# ---------------------------------------------------------------------------
# Real host processes (§8.3, §8.11.3, §8.11.5)
# ---------------------------------------------------------------------------

READY_FIELDS: dict[str, Any] = dict(
    host="chatterbox", env="control", pid=1, fake=True, code_sha256="0" * 64,
    registry_sha256="0" * 64, env_lock_sha256=None, python="3", torch=None,
    torch_imported=False, cuda_available=None, cuda_initialized=False, device="cuda",
    cuda_visible_devices=None, lease=True, oom_score_adj=0, tasks=["tts"],
    limits=P.default_limits(True), models=[], app_version="0.0.0")

HOST = r'''
import json, os, sys
from voxpop_engine import lease, protocol as P
lease.forbid_real_lease_dir()
mode, fd_arg, tmp = sys.argv[1], sys.argv[2], sys.argv[3]
start = P.start_host(fake=True, lease_fd=None if fd_arg == "-" else fd_arg,
                     oom_score_adj=500 if mode == "oom" else None)
print("a stray print that must land in the log")
os.system("echo a child process writing to its stdout")
if mode == "probe":
    import multiprocessing, subprocess
    fd = start.lease_fd
    child = os.fork()
    if child == 0:
        try:
            os.fstat(fd)
            os._exit(1)
        except OSError:
            os._exit(0)
    _, status = os.waitpid(child, 0)
    run = subprocess.run([sys.executable, "-c", "import os, sys; os.fstat(int(sys.argv[1]))",
                          str(fd)], close_fds=False, capture_output=True)
    sys.stderr.write("PROBE " + json.dumps({
        "fork_closed": os.waitstatus_to_exitcode(status) == 0,
        "exec_inherited": run.returncode == 0, "inheritable": os.get_inheritable(fd),
        "start_method": multiprocessing.get_start_method(),
        "pdeathsig": start.pdeathsig}) + "\n")
    P.exit_now(0)

class Backend(P.HostBackend):
    def __init__(self):
        self.loaded = []
    def has_cuda_context(self):
        return bool(self.loaded) or os.environ.get("TEST_CONTEXT") == "1"
    def status(self):
        return {"loaded": [{"model_key": k, "vram_mb": 1.0, "voices_cached": 0}
                           for k in self.loaded], "vram_reserved_mb": float(len(self.loaded))}
    def unload_all(self):
        keys, self.loaded = self.loaded, []
        return keys
    def handle(self, ctx):
        self.loaded = [ctx["model_key"]]
        ctx.gpu_done()
        return {"model_key": ctx["model_key"], "already_loaded": False, "evicted": [],
                "load_s": 0.0, "warmup_s": 0.0, "vram_model_mb": 1.0, "vram_reserved_mb": 1.0,
                "vram_method": "fake", "rss_mb": None, "rss_peak_mb": None,
                "model_rev": "0" * 40, "device": "cuda", "precision": "fp32"}

fields = json.loads(os.environ["TEST_READY"])
fields["pid"] = os.getpid()
ready = P.ready_event(**fields)
P.serve(start, Backend(), P.CommandParser.for_host("chatterbox", fake=True, tmp_dir=tmp),
        host="chatterbox", ready=ready)
'''


def host_env(**extra: str) -> dict[str, str]:
    env = dict(os.environ, TEST_READY=json.dumps(READY_FIELDS))
    env.pop(P.PARENT_PID_ENV, None)
    env.update(extra)
    return env


def spawn_host(mode: str, fd: int | None, tmp: Path, **env: str) -> subprocess.Popen[bytes]:
    return subprocess.Popen(
        [sys.executable, "-c", HOST, mode, "-" if fd is None else str(fd), str(tmp)],
        cwd=ENGINE_DIR, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        pass_fds=() if fd is None else (fd,), env=host_env(**env),
        bufsize=0)    # unbuffered, so select() sees every line read_event hasn't read yet


def read_event(proc: subprocess.Popen[bytes], timeout: float = 30) -> dict[str, Any]:
    assert proc.stdout is not None
    ready, _, _ = select.select([proc.stdout], [], [], timeout)
    assert ready, "the host sent nothing"
    line = proc.stdout.readline()
    assert line, f"the host closed stdout: {proc.stderr.read().decode() if proc.stderr else ''}"
    return P.decode_event(line)


def finish(proc: subprocess.Popen[bytes], timeout: float = 30) -> tuple[int, bytes, bytes]:
    out, err = proc.communicate(timeout=timeout)
    return proc.returncode, out, err


def test_a_host_process_claims_stdout_and_drains_on_sigterm(
        tmp_dir: Path, engine_fd: int, lease_dir: Path) -> None:
    proc = spawn_host("serve", engine_fd, tmp_dir)
    try:
        ready = read_event(proc)
        assert ready["ev"] == "ready" and ready["pid"] == proc.pid
        proc.stdin.write(P.encode_line({"cmd": "load", "req_id": "l:1", "model_key": MODEL}))
        proc.stdin.flush()
        events = [read_event(proc), read_event(proc)]
        assert [e["ev"] for e in events] == ["lease", "done"]
        REAL_FLOCK(engine_fd, fcntl.LOCK_UN)       # the engine's release
        proc.send_signal(signal.SIGTERM)
        proc.wait(30)                              # stdin stays open: only the signal drains
        code, out, err = finish(proc)
    finally:
        if proc.poll() is None:
            proc.terminate()
            proc.wait(10)
    assert code == P.EXIT_DRAINED, err.decode()
    lines = [line for line in out.splitlines() if line.strip()]
    assert all(P.decode_event(line)["ev"] for line in lines)        # every stdout line is JSON
    assert P.decode_event(lines[-1])["reason"] == "shutdown"        # the drain's models event
    log = err.decode()
    assert "a stray print that must land in the log" in log
    assert "a child process writing to its stdout" in log
    assert "received SIGTERM; draining" in log and "exit 4 (EXIT_DRAINED)" in log
    assert held_elsewhere(lease_dir)        # the drain's LOCK_EX, never unlocked
    assert lease.read_holder_note(lease_dir) is None


def test_a_host_process_dumps_stacks_on_sigusr1_and_shuts_down_with_0(
        tmp_dir: Path, engine_fd: int) -> None:
    proc = spawn_host("oom", engine_fd, tmp_dir)
    try:
        assert read_event(proc)["ev"] == "ready"
        with open(f"/proc/{proc.pid}/oom_score_adj", encoding="ascii") as f:
            assert f.read().strip() == "500"
        proc.send_signal(signal.SIGUSR1)
        time.sleep(0.3)
        proc.stdin.write(P.encode_line({"cmd": "ping", "req_id": "p:1"}))
        proc.stdin.flush()
        assert read_event(proc)["state"] == "idle"       # still serving: nothing else happened
        proc.stdin.write(P.encode_line({"cmd": "shutdown", "req_id": "s:1"}))
        proc.stdin.flush()
        code, out, err = finish(proc)
    finally:
        if proc.poll() is None:
            proc.terminate()
            proc.wait(10)
    assert code == P.EXIT_OK
    assert P.decode_event(out.splitlines()[-1])["cmd"] == "shutdown"
    assert "Thread 0x" in err.decode() or "Current thread" in err.decode()


def test_a_host_whose_parent_is_already_gone_exits_3(tmp_dir: Path, engine_fd: int) -> None:
    proc = spawn_host("serve", engine_fd, tmp_dir, **{P.PARENT_PID_ENV: str(os.getpid() + 7)})
    code, out, err = finish(proc)
    assert code == P.EXIT_ORPHANED and out == b"", err.decode()


def test_a_refused_lease_fd_exits_1_with_a_fatal_error(tmp_dir: Path, vp_root: Path) -> None:
    other = vp_root / "home" / "nvidia0.lock.bak"
    other.write_bytes(b"")
    fd = os.open(other, os.O_RDWR | os.O_CLOEXEC)
    try:
        for given in (fd, None):
            code, out, err = finish(spawn_host("serve", given, tmp_dir))
            assert code == P.EXIT_STARTUP_FAILED, err.decode()
            event = P.decode_event(out.splitlines()[0])
            assert (event["ev"], event["code"], event["fatal"]) == ("error", "internal", True)
            assert event["details"] == {"reason": P.LEASE_FD_INVALID}
    finally:
        os.close(fd)


def test_the_lease_fd_is_closed_in_forks_and_never_inherited(tmp_dir: Path,
                                                              engine_fd: int) -> None:
    code, out, err = finish(spawn_host("probe", engine_fd, tmp_dir))
    assert code == 0, err.decode()
    probe = json.loads(err.decode().split("PROBE ", 1)[1].splitlines()[0])
    assert probe == {"fork_closed": True, "exec_inherited": False, "inheritable": False,
                     "start_method": "spawn", "pdeathsig": True}


MIDDLE = r'''
import os, subprocess, sys
stdin_fd, lease_fd, log = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3]
env = dict(os.environ, VOXPOP_PARENT_PID=str(os.getpid()))
with open(log, "ab") as err:
    proc = subprocess.Popen(sys.argv[4:], stdin=stdin_fd, stdout=subprocess.DEVNULL, stderr=err,
                            pass_fds=(lease_fd,), env=env)
print(proc.pid, flush=True)
sys.stdin.readline()
os._exit(0)          # the engine dies; the host's PDEATHSIG fires
'''


def test_pdeathsig_sends_sigterm_so_a_host_whose_engine_dies_drains(
        tmp_dir: Path, engine_fd: int, vp_root: Path) -> None:
    log = vp_root / "home" / "host.log"
    r, w = os.pipe()      # the host's stdin stays open: only the signal can start the drain
    try:
        middle = subprocess.Popen(
            [sys.executable, "-c", MIDDLE, str(r), str(engine_fd), str(log),
             sys.executable, "-c", HOST, "serve", str(engine_fd), str(tmp_dir)],
            cwd=ENGINE_DIR, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            pass_fds=(r, engine_fd), env=host_env())
        assert middle.stdout is not None and middle.stdin is not None
        host_pid = int(middle.stdout.readline())
        deadline = time.monotonic() + 30
        while "a stray print" not in (log.read_text() if log.exists() else ""):
            assert time.monotonic() < deadline, "the host never finished starting"
            time.sleep(0.05)      # printed after start_host: PDEATHSIG and handlers are armed
        middle.stdin.write(b"go\n")
        middle.stdin.flush()
        middle.wait(10)
        while "exits:" not in log.read_text():
            assert time.monotonic() < deadline, log.read_text()
            time.sleep(0.05)
    finally:
        os.close(r)
        os.close(w)
    text = log.read_text()
    assert f"host {host_pid}: received SIGTERM; draining" in text
    assert f"host {host_pid} exits: exit 4 (EXIT_DRAINED)" in text
