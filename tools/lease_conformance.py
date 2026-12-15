"""tools/lease_conformance.py: lease v1's C3, C5 and C7 across both implementations (SPEC 11.3).

Dev-only. Runs VoxPop's lease client (``engine/voxpop_engine/lease.py``) against the patched
LyreBird ``gpu_lease.py`` in the throwaway clone that ``tools/lyrebird_patch.sh prepare`` made
(SPEC 11.4), on a temporary lease directory. Inside WSL, from Git Bash on Windows:

    MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh \\
        ../tools/lease_conformance.py --clone /tmp/vp-lyrebird-patch-current

How it works:

* Each implementation runs in its own **agent** process: this script started again as
  ``agent --impl voxpop`` or ``agent --impl lyrebird``. The LyreBird agent loads only the clone's
  ``engine/lyrebird_engine/gpu_lease.py`` (standard library only), by path, and nothing of
  VoxPop's; by default it runs under the clone's throwaway environment's Python. The script and
  its agents talk JSON lines over stdin and stdout. Times are ``time.monotonic()``, which is one
  clock for every process on the machine.
* **C3:** two OFDs of the lease file, one opened by each implementation, exclude each other: in one
  process (``agent --impl both``) and across processes. Each side's own ``acquire`` and a raw
  ``LOCK_EX | LOCK_NB`` are refused while the other side holds the lease, and each side reads the
  other's holder note.
* **C5:** both apps ask at once, each for 5 sections of 0.3 s, asking again as soon as it releases.
  The sections must alternate strictly, never overlap, and hand over within 2.0 s.
* **C7:** one app tears a stand-in worker down while the other waits, in both directions. The
  stand-in gets the holder's OFD through ``pass_fds``, as both apps' workers do, and drains as
  they do (``LOCK_EX`` on that fd on ``shutdown``, never ``LOCK_UN``). The teardown is the
  implementation's own sequence: ``acquire`` (``teardown``) before ``shutdown``, the reap,
  ``set_purpose("settle")``, its own settle (LyreBird's ``gpu_lease.settle``, VoxPop's
  ``incidents.VramSettle``) over a simulated card, then ``release``. The lease must be held from
  before ``shutdown`` until the reap and the settle have passed (``/proc/locks`` is sampled every
  2 ms), and the waiting app must get it only after that, having read the holder's ``teardown``
  and ``settle`` notes through its own implementation.
* **C10:** nothing opens the real lease directory: every agent arms an audit hook that refuses it,
  and the real directory's fingerprint must not change.

When C3, C5 and C7 all pass, the SHA-256 of the ``gpu_lease.py`` they passed on goes into the
clone's ``.git/vp-conformance``, which ``lyrebird_patch.sh make-diff`` quotes in the owner's diff.

Exit status: 0 when every check passes, 1 when one fails, 2 when the run can't start.
"""
from __future__ import annotations

import argparse
import asyncio
import contextlib
import fcntl
import hashlib
import importlib.util
import json
import logging
import os
import pwd
import queue
import shutil
import stat
import subprocess
import sys
import tempfile
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
VOXPOP = HERE.parent
ENGINE_DIR = VOXPOP / "engine"
CURRENT_ALIASES = ("/tmp/vp-lyrebird-patch-current", "/var/tmp/vp-lyrebird-patch-current")
LB_MODULE = Path("engine") / "lyrebird_engine" / "gpu_lease.py"
STATE_FILE = Path(".git") / "vp-patch-state"
CONFORMANCE_FILE = Path(".git") / "vp-conformance"   # read by lyrebird_patch.sh make-diff
LOCK_NAME = "nvidia0.lock"

APPS = ("voxpop", "lyrebird")
LABEL = {"voxpop": "VoxPop", "lyrebird": "LyreBird"}
TURN_WINDOW_S = 2.0            # §10.3.7: handovers within this
CANCEL_WITHIN_S = 1.1          # C6: a cancelled wait ends within this
SAMPLE_S = 0.002               # C7: /proc/locks is read this often while the teardown holds
CARD_BASE_MB = 1024            # the simulated card: in use without the worker,
WORKER_MB = 4096               # the worker's memory,
RETURN_RAMP_S = 0.3            # which comes back over this long after the reap
CALL_TIMEOUT_S = 60.0


class Failed(Exception):
    """A conformance check failed."""


# ---------------------------------------------------------------------------
# C10: no process of this run may open the real lease directory
# ---------------------------------------------------------------------------

def real_lease_dir() -> str:
    """The real directory, from the password database (never ``$HOME``)."""
    return os.path.join(pwd.getpwuid(os.getuid()).pw_dir, ".local", "state", "gpu-lease")


def _inside(path: str, root: str) -> bool:
    return path == root or path.startswith(root.rstrip("/") + "/")


# Audited events that open or change a path, and which of their arguments are paths.
_GUARDED: dict[str, tuple[int, ...]] = {
    "open": (0,), "os.listdir": (0,), "os.scandir": (0,), "os.mkdir": (0,), "os.rmdir": (0,),
    "os.remove": (0,), "os.rename": (0, 1), "os.chmod": (0,), "os.chown": (0,),
    "os.link": (0, 1), "os.symlink": (1,), "os.truncate": (0,), "os.utime": (0,),
    "shutil.rmtree": (0,), "os.chdir": (0,)}


def arm_guard() -> None:
    """An audit hook that refuses, before it happens, any open or change under the real lease
    directory, also through a symlinked path (C10)."""
    real = real_lease_dir()
    real_resolved = os.path.realpath(real)
    local = threading.local()

    def hook(event: str, args: tuple[Any, ...]) -> None:
        indexes = _GUARDED.get(event)
        if indexes is None or getattr(local, "busy", False):
            return
        local.busy = True
        try:
            for index in indexes:
                value = args[index] if index < len(args) else None
                if not isinstance(value, (str, bytes, os.PathLike)):
                    continue                    # an fd: no path to check
                try:
                    path = os.path.abspath(os.fsdecode(value))
                except (TypeError, ValueError):
                    continue
                if _inside(path, real) or _inside(os.path.realpath(path), real_resolved):
                    raise PermissionError(f"lease conformance: {event} on {path} refused: the "
                                          f"real GPU lease directory {real} is never used here")
        finally:
            local.busy = False
    sys.addaudithook(hook)


def fingerprint(path: str) -> str:
    try:
        st = os.lstat(path)
    except FileNotFoundError:
        return "absent"
    return f"{st.st_dev}:{st.st_ino} {st.st_mtime_ns} {st.st_ctime_ns}"


# ---------------------------------------------------------------------------
# The two implementations, behind one small interface (agents only)
# ---------------------------------------------------------------------------

def _holder_dict(app: Any, pid: Any, purpose: Any) -> dict[str, Any]:
    return {"app": app, "pid": pid, "purpose": purpose}


class SimCard:
    """The simulated card a settle reads: the worker's memory is in use until the agent has
    reaped it, then comes back over ``RETURN_RAMP_S``."""

    def __init__(self, reaped_at: float | None) -> None:
        self.reaped_at = reaped_at

    def used_mb(self) -> int:
        if self.reaped_at is None:
            return CARD_BASE_MB + WORKER_MB
        left = max(0.0, 1.0 - (time.monotonic() - self.reaped_at) / RETURN_RAMP_S)
        return CARD_BASE_MB + round(WORKER_MB * left)

    def query(self) -> dict[str, int]:        # LyreBird: gpu.query_gpu's shape
        used = self.used_mb()
        return {"total_mb": 32607, "used_mb": used, "free_mb": 32607 - used}

    def read(self) -> dict[str, int]:         # VoxPop: a DeviceMemory reading
        return self.query()


class VoxPopSide:
    """VoxPop's ``LeaseClient`` (fake mode: it refuses the real directory)."""
    app = "voxpop"

    def __init__(self, directory: str, engine_dir: str) -> None:
        if engine_dir not in sys.path:
            sys.path.insert(0, engine_dir)
        from voxpop_engine import incidents
        from voxpop_engine import lease as vp
        self.vp, self.incidents = vp, incidents   # imported now, not inside a teardown's hold
        self.client = vp.LeaseClient(directory, fake=True)
        self.identity = tuple(self.client.run_checks())

    def held_fd(self) -> int | None:
        section = self.client.section
        return section.fd if section is not None else None

    def open(self) -> int:
        return self.client.open_ofd()

    def close(self, fd: int) -> None:
        self.client.close_ofd(fd)

    def acquire(self, fd: int, host: str, purpose: str, cancel: threading.Event,
                on_holder: Callable[[dict[str, Any] | None], None]) -> tuple[bool, dict[str, Any]]:
        def on_event(event: dict[str, Any]) -> None:
            if event.get("state") in ("waiting", "holder"):
                h = event.get("holder")
                on_holder(None if h is None else _holder_dict(h.get("app"), h.get("pid"),
                                                              h.get("purpose")))
        result = self.client.acquire(fd, host=host, purpose=purpose, cancel=cancel,
                                     on_event=on_event)
        return result.acquired, {"outcome": result.outcome, "wait_s": result.wait_s,
                                 "yield_s": result.yield_s, "attempts": result.attempts,
                                 "foreign_holders": [dict(f) for f in result.foreign_holders]}

    def release(self, fd: int) -> float:
        return float(self.client.release(fd))

    def set_purpose(self, purpose: str) -> None:
        self.client.set_purpose(purpose)

    def holder(self) -> dict[str, Any] | None:
        state = self.client.read_state()
        if not state.held or state.holder is None:
            return None
        h = state.holder
        return _holder_dict(h.get("app"), h.get("pid"), h.get("purpose"))

    def settle(self, card: SimCard, scale: float) -> dict[str, Any]:
        async def run() -> Any:
            settle = self.incidents.VramSettle(card, threaded=False, scale=scale)
            return await settle.run(before_mb=CARD_BASE_MB + WORKER_MB, host_mb=WORKER_MB)
        result = asyncio.run(run())
        return {"outcome": result.result, "settled": result.result == "settled",
                "duration_s": result.seconds, "after_mb": result.after_mb}


def load_lyrebird_module(clone: str) -> Any:
    """The clone's ``gpu_lease.py`` alone, by path: standard library only, no package import."""
    path = os.path.join(clone, LB_MODULE)
    spec = importlib.util.spec_from_file_location("lb_gpu_lease", path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module           # dataclasses look their module up
    spec.loader.exec_module(module)
    return module


class LyreBirdSide:
    """The patch's ``gpu_lease.GpuLease`` (fake mode: it refuses the real directory)."""
    app = "lyrebird"

    def __init__(self, directory: str, clone: str) -> None:
        self.lb = load_lyrebird_module(clone)
        self.lease = self.lb.GpuLease(directory, fake=True)
        self.identity = tuple(self.lease.check())

    def held_fd(self) -> int | None:
        held = self.lease._held                   # noqa: SLF001 - the conformance probe's guard
        return held.fd if held is not None else None

    def open(self) -> int:
        return self.lease.open()

    def close(self, fd: int) -> None:
        self.lease.close(fd)

    def acquire(self, fd: int, host: str, purpose: str, cancel: threading.Event,
                on_holder: Callable[[dict[str, Any] | None], None]) -> tuple[bool, dict[str, Any]]:
        def on_wait(note: Any) -> None:
            on_holder(None if note is None else _holder_dict(note.app, note.pid, note.purpose))
        got = self.lease.acquire(fd, host=host, purpose=purpose, cancel=cancel, on_wait=on_wait)
        return bool(got), {"outcome": "acquired" if got else "cancelled"}

    def release(self, fd: int) -> float:
        return float(self.lease.release(fd))

    def set_purpose(self, purpose: str) -> None:
        self.lease.set_purpose(purpose)

    def holder(self) -> dict[str, Any] | None:
        note = self.lease.holder()
        return None if note is None else _holder_dict(note.app, note.pid, note.purpose)

    def settle(self, card: SimCard, scale: float) -> dict[str, Any]:
        result = self.lb.settle(card.query, before_mb=CARD_BASE_MB + WORKER_MB,
                                worker_mb=WORKER_MB,
                                interval_s=self.lb.SETTLE_INTERVAL_S * scale,
                                min_s=self.lb.SETTLE_MIN_S * scale,
                                deadline_s=self.lb.SETTLE_DEADLINE_S * scale)
        return {"outcome": result.outcome, "settled": result.settled,
                "duration_s": result.duration_s, "after_mb": result.after_mb}


# ---------------------------------------------------------------------------
# The stand-in worker: holds the engine's OFD through pass_fds and drains like both apps' workers
# ---------------------------------------------------------------------------

WORKER_CODE = r'''
import fcntl, json, os, stat, sys, time
fd = int(sys.argv[1])
st = os.fstat(fd)
path = os.readlink(f"/proc/self/fd/{fd}")
def say(**kw):
    sys.stdout.write(json.dumps(kw) + "\n")
    sys.stdout.flush()
say(ev="ready", pid=os.getpid(), regular=stat.S_ISREG(st.st_mode), name=os.path.basename(path))
context = False
while True:
    line = sys.stdin.readline()
    if not line:
        break                                  # stdin EOF drains too
    cmd = line.strip()
    if cmd == "load":
        context = True
        say(ev="loaded", t=time.monotonic())
    elif cmd == "shutdown":
        break
report = {"ev": "draining", "t_recv": time.monotonic(), "context": context}
if context:
    # Is the lease held right now? A fresh OFD of our own can't take it if so.
    probe = os.open(path, os.O_RDWR | os.O_CLOEXEC)
    try:
        fcntl.flock(probe, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        report["held"] = True
    else:
        report["held"] = False
        fcntl.flock(probe, fcntl.LOCK_UN)
    os.close(probe)
    # The drain: LOCK_EX on the inherited fd (one try, then polling), never LOCK_UN. While the
    # engine holds the lease through this same OFD it succeeds at once.
    delay = 0.1
    while True:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            break
        except BlockingIOError:
            time.sleep(delay)
            delay = min(delay * 1.5, 1.0)
    report["t_locked"] = time.monotonic()
say(**report)
time.sleep(0.2)                                # the CUDA context's teardown
'''


class Worker:
    """The agent's stand-in worker process."""

    def __init__(self, fd: int) -> None:
        self.proc = subprocess.Popen(
            [sys.executable, "-I", "-B", "-c", WORKER_CODE, str(fd)], pass_fds=(fd,),
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1)
        self.lines: queue.Queue[dict[str, Any] | None] = queue.Queue()
        self.reaped_at: float | None = None
        threading.Thread(target=self._read, name="conformance-worker", daemon=True).start()

    def _read(self) -> None:
        assert self.proc.stdout is not None
        for line in self.proc.stdout:
            with contextlib.suppress(ValueError):
                self.lines.put(json.loads(line))
        self.lines.put(None)

    def expect(self, ev: str, timeout: float = 10.0) -> dict[str, Any]:
        deadline = time.monotonic() + timeout
        while True:
            msg = self.lines.get(timeout=max(0.01, deadline - time.monotonic()))
            if msg is None:
                raise RuntimeError(f"the stand-in worker exited before '{ev}'")
            if msg.get("ev") == ev:
                return msg

    def send(self, cmd: str) -> float:
        assert self.proc.stdin is not None
        self.proc.stdin.write(cmd + "\n")
        self.proc.stdin.flush()
        return time.monotonic()


# ---------------------------------------------------------------------------
# The agent process
# ---------------------------------------------------------------------------

def agent_main(args: argparse.Namespace) -> int:
    sys.dont_write_bytecode = True
    logging.basicConfig(stream=sys.stderr, level=logging.INFO if args.verbose else logging.WARNING,
                        format=f"[{args.impl} agent] %(levelname)s %(name)s: %(message)s")
    arm_guard()
    sides: dict[str, Any] = {}
    if args.impl in ("voxpop", "both"):
        sides["voxpop"] = VoxPopSide(args.dir, args.engine)
    if args.impl in ("lyrebird", "both"):
        sides["lyrebird"] = LyreBirdSide(args.dir, args.clone)
    out_lock = threading.Lock()
    workers: dict[int, Worker] = {}
    cancels: dict[int, threading.Event] = {}

    def send(msg: dict[str, Any]) -> None:
        with out_lock:
            sys.stdout.write(json.dumps(msg) + "\n")
            sys.stdout.flush()

    def side_of(req: dict[str, Any]) -> Any:
        app = req.get("app") or (next(iter(sides)) if len(sides) == 1 else None)
        if app not in sides:
            raise ValueError(f"no side {app!r} in this agent")
        return sides[app]

    def acquire(side: Any, req: dict[str, Any], rid: int) -> dict[str, Any] | None:
        cancel = threading.Event()
        holders: list[dict[str, Any]] = []

        def on_holder(h: dict[str, Any] | None) -> None:
            entry = {"t": time.monotonic(), "holder": h}
            holders.append(entry)
            if req.get("bg"):
                send({"ev": "holder", "id": rid, **entry})

        def run() -> dict[str, Any]:
            t0 = time.monotonic()
            got, extra = side.acquire(req["fd"], req.get("host", "conformance"),
                                      req["purpose"], cancel, on_holder)
            return {"acquired": got, "t0": t0, "t": time.monotonic(), "holders": holders,
                    **extra}
        if req.get("cancel_after") is not None:
            timer = threading.Timer(float(req["cancel_after"]), cancel.set)
            timer.daemon = True
            timer.start()
        if not req.get("bg"):
            return run()
        cancels[rid] = cancel

        def background() -> None:
            try:
                send({"ev": "done", "id": rid, "ok": True, **run()})
            except Exception as exc:  # noqa: BLE001 - reported to the script
                send({"ev": "done", "id": rid, "ok": False, "error": f"{type(exc).__name__}: {exc}"})
        threading.Thread(target=background, name=f"conformance-acquire-{rid}", daemon=True).start()
        return None

    def loop(side: Any, req: dict[str, Any], rid: int) -> None:
        """C5: ``n`` sections of ``hold_s``, asking again as soon as each is released."""
        def background() -> None:
            sections = []
            try:
                for _ in range(int(req["n"])):
                    t_ask = time.monotonic()
                    got, extra = side.acquire(req["fd"], req.get("host", "conformance"),
                                              req.get("purpose", "generate"), threading.Event(),
                                              lambda h: None)
                    t_acq = time.monotonic()
                    if not got:
                        raise RuntimeError("a C5 wait ended without the lease")
                    time.sleep(float(req["hold_s"]))
                    t_rel0 = time.monotonic()
                    side.release(req["fd"])
                    sections.append({"app": side.app, "t_ask": t_ask, "t_acq": t_acq,
                                     "t_rel0": t_rel0, "t_rel": time.monotonic(),
                                     "yield_s": extra.get("yield_s")})
                send({"ev": "done", "id": rid, "ok": True, "sections": sections})
            except Exception as exc:  # noqa: BLE001 - reported to the script
                send({"ev": "done", "id": rid, "ok": False, "sections": sections,
                      "error": f"{type(exc).__name__}: {exc}"})
        threading.Thread(target=background, name=f"conformance-loop-{rid}", daemon=True).start()

    def handle(req: dict[str, Any], rid: int) -> dict[str, Any] | None:
        op = req["op"]
        if op == "init":
            return {"apps": list(sides),
                    "identity": {app: list(s.identity) for app, s in sides.items()},
                    "pid": os.getpid(), "python": sys.executable,
                    "module": {app: getattr(getattr(s, "lb", None) or getattr(s, "vp"), "__file__")
                               for app, s in sides.items()}}
        side = side_of(req)
        if op == "open":
            return {"fd": side.open()}
        if op == "close":
            side.close(req["fd"])
            return {}
        if op == "probe":                       # a raw LOCK_EX | LOCK_NB through a free OFD
            fd = req["fd"]
            if any(s.held_fd() == fd for s in sides.values()):
                raise ValueError("probing the fd that holds the lease would release it")
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                return {"free": False}
            fcntl.flock(fd, fcntl.LOCK_UN)
            return {"free": True}
        if op == "acquire":
            return acquire(side, req, rid)
        if op == "cancel":
            cancels[req["wait"]].set()
            return {}
        if op == "loop":
            loop(side, req, rid)
            return None
        if op == "release":
            t0 = time.monotonic()
            held = side.release(req["fd"])
            return {"t0": t0, "held_s": held}
        if op == "set_purpose":
            side.set_purpose(req["purpose"])
            return {}
        if op == "holder":
            return {"holder": side.holder()}
        if op == "notes":
            return {"names": sorted(os.listdir(args.dir))}
        if op == "spawn_worker":
            worker = Worker(req["fd"])
            ready = worker.expect("ready")
            workers[ready["pid"]] = worker
            return {"pid": ready["pid"], "ready": ready}
        if op == "worker":
            worker = workers[req["pid"]]
            t_sent = worker.send(req["cmd"])
            if req["cmd"] == "load":
                worker.expect("loaded")
            return {"t_sent": t_sent}
        if op == "reap":
            worker = workers[req["pid"]]
            returncode = worker.proc.wait(timeout=30)
            worker.reaped_at = time.monotonic()
            report = worker.expect("draining", timeout=5)
            return {"t_reaped": worker.reaped_at, "returncode": returncode, "report": report}
        if op == "settle":
            worker = workers[req["pid"]]
            t0 = time.monotonic()
            result = side.settle(SimCard(worker.reaped_at), float(req.get("scale", 1.0)))
            return {"t0": t0, **result}
        raise ValueError(f"unknown op {op!r}")

    while True:
        line = sys.stdin.readline()
        if not line:
            break
        req = json.loads(line)
        rid = req.get("id", 0)
        if req.get("op") == "exit":
            send({"id": rid, "ok": True, "t": time.monotonic()})
            break
        try:
            result = handle(req, rid)
            send({"id": rid, "ok": True, "t": time.monotonic(), **(result or {"started": True})})
        except Exception as exc:  # noqa: BLE001 - reported to the script
            send({"id": rid, "ok": False, "t": time.monotonic(),
                  "error": f"{type(exc).__name__}: {exc}"})
    for worker in workers.values():
        if worker.proc.poll() is None:
            with contextlib.suppress(Exception):
                assert worker.proc.stdin is not None
                worker.proc.stdin.close()
            with contextlib.suppress(Exception):
                worker.proc.wait(timeout=5)
    return 0


# ---------------------------------------------------------------------------
# The script's side: agents, checks and the tests
# ---------------------------------------------------------------------------

class Agent:
    """One agent process, driven over JSON lines."""

    def __init__(self, name: str, impl: str, python: str, lease_dir: str, clone: str,
                 verbose: bool) -> None:
        self.name = name
        argv = [python, "-I", "-B", str(Path(__file__).resolve()), "agent", "--impl", impl,
                "--dir", lease_dir, "--clone", clone, "--engine", str(ENGINE_DIR)]
        if verbose:
            argv.append("--verbose")
        self.proc = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     text=True, bufsize=1, cwd=str(ENGINE_DIR))
        self.replies: queue.Queue[dict[str, Any] | None] = queue.Queue()
        self.events: queue.Queue[dict[str, Any] | None] = queue.Queue()
        self.n = 0
        threading.Thread(target=self._read, name=f"agent-{name}", daemon=True).start()
        self.info = self.call("init")

    def _read(self) -> None:
        assert self.proc.stdout is not None
        for line in self.proc.stdout:
            try:
                msg = json.loads(line)
            except ValueError:
                print(f"  [{self.name}] {line.rstrip()}", file=sys.stderr)
                continue
            (self.events if "ev" in msg else self.replies).put(msg)
        self.replies.put(None)
        self.events.put(None)

    def send(self, op: str, **kw: Any) -> int:
        self.n += 1
        assert self.proc.stdin is not None
        self.proc.stdin.write(json.dumps({"id": self.n, "op": op, **kw}) + "\n")
        self.proc.stdin.flush()
        return self.n

    def call(self, op: str, timeout: float = CALL_TIMEOUT_S, **kw: Any) -> dict[str, Any]:
        rid = self.send(op, **kw)
        deadline = time.monotonic() + timeout
        while True:
            try:
                msg = self.replies.get(timeout=max(0.01, deadline - time.monotonic()))
            except queue.Empty:
                raise Failed(f"the {self.name} agent did not answer '{op}' within {timeout:.0f} s")
            if msg is None:
                raise Failed(f"the {self.name} agent exited during '{op}' (exit status "
                             f"{self.proc.wait()})")
            if msg.get("id") == rid:
                break
        if not msg.get("ok"):
            raise Failed(f"the {self.name} agent's '{op}' failed: {msg.get('error')}")
        return msg

    def event(self, rid: int, ev: str, timeout: float) -> dict[str, Any]:
        """The next event ``ev`` of request ``rid``; other events are kept in ``seen``."""
        deadline = time.monotonic() + timeout
        while True:
            try:
                msg = self.events.get(timeout=max(0.01, deadline - time.monotonic()))
            except queue.Empty:
                raise Failed(f"the {self.name} agent sent no '{ev}' within {timeout:.1f} s")
            if msg is None:
                raise Failed(f"the {self.name} agent exited while waiting for '{ev}'")
            if msg.get("id") == rid and msg.get("ev") == ev:
                return msg

    def close(self) -> None:
        if self.proc.poll() is None:
            with contextlib.suppress(Exception):
                self.call("exit", timeout=10)
            with contextlib.suppress(Exception):
                assert self.proc.stdin is not None
                self.proc.stdin.close()
            try:
                self.proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self.proc.kill()                # this run's own agent
                self.proc.wait()


class Run:
    """One run: the clone, the temporary root, the pythons and the results."""

    def __init__(self, clone: str, root: str, lb_python: str, verbose: bool) -> None:
        self.clone, self.root, self.lb_python, self.verbose = clone, root, lb_python, verbose
        self.results: list[tuple[str, bool, str]] = []
        self.agents: list[Agent] = []

    def lease_dir(self, name: str) -> str:
        return os.path.join(self.root, name, "lease")

    def agent(self, name: str, impl: str, lease_dir: str) -> Agent:
        python = self.lb_python if impl == "lyrebird" else sys.executable
        agent = Agent(name, impl, python, lease_dir, self.clone, self.verbose)
        self.agents.append(agent)
        return agent

    def close_agents(self) -> None:
        while self.agents:
            self.agents.pop().close()

    def check(self, name: str, test: Callable[[], str]) -> None:
        print(f"{name} ...", flush=True)
        try:
            detail = test()
            ok = True
        except Failed as exc:
            ok, detail = False, str(exc)
        except Exception as exc:  # noqa: BLE001 - a crash is a failure, with its reason
            ok, detail = False, f"{type(exc).__name__}: {exc}"
        finally:
            self.close_agents()
        self.results.append((name, ok, detail))
        print(f"  {'PASS' if ok else 'FAIL'}: {detail}", flush=True)


def expect(cond: bool, message: str) -> None:
    if not cond:
        raise Failed(message)


def other(app: str) -> str:
    return "lyrebird" if app == "voxpop" else "voxpop"


# -- C3 ------------------------------------------------------------------------------------------

def refused_both_ways(holder: Agent, holder_app: str, fd_h: int, waiter: Agent, waiter_app: str,
                      fd_w: int) -> list[str]:
    """``holder_app`` holds the lease through ``fd_h``: ``waiter_app``'s OFD ``fd_w`` is refused
    a raw try and its implementation's acquire, which ends on cancel with its waiter note gone,
    and it reads the holder's note."""
    notes: list[str] = []
    probe = waiter.call("probe", app=waiter_app, fd=fd_w)
    expect(not probe["free"], f"{LABEL[waiter_app]}'s OFD took the lease while "
                              f"{LABEL[holder_app]} held it (raw LOCK_EX|LOCK_NB)")
    got = waiter.call("acquire", app=waiter_app, fd=fd_w, purpose="load", cancel_after=0.3)
    expect(not got["acquired"], f"{LABEL[waiter_app]}'s acquire got the lease while "
                                f"{LABEL[holder_app]} held it")
    ended = got["t"] - got["t0"] - 0.3
    expect(ended < CANCEL_WITHIN_S, f"{LABEL[waiter_app]}'s cancelled wait took {ended:.2f} s to "
                                    "end")
    names = waiter.call("notes", app=waiter_app)["names"]
    expect(f"nvidia0.wait.{waiter_app}.json" not in names,
           f"{LABEL[waiter_app]}'s waiter note was left after its cancelled wait")
    seen = [h["holder"] for h in got["holders"] if h["holder"] is not None]
    expect(any(h["app"] == holder_app for h in seen),
           f"{LABEL[waiter_app]}'s wait did not identify {LABEL[holder_app]} as the holder "
           f"(saw {seen})")
    h = waiter.call("holder", app=waiter_app)["holder"]
    expect(h is not None and h["app"] == holder_app and h["purpose"] == "load",
           f"{LABEL[waiter_app]} read the holder as {h}, not {LABEL[holder_app]} (load)")
    holder_probe = holder.call("holder", app=holder_app)["holder"]
    expect(holder_probe is not None and holder_probe["app"] == holder_app,
           f"{LABEL[holder_app]} does not see its own holder note as live ({holder_probe})")
    notes.append(f"{LABEL[waiter_app]} refused while {LABEL[holder_app]} held")
    return notes


def test_c3_one_process(run: Run) -> str:
    lease_dir = run.lease_dir("c3-one")
    both = run.agent("both", "both", lease_dir)
    ids = both.info["identity"]
    expect(ids["voxpop"] == ids["lyrebird"],
           f"the two implementations see different lease identities: {ids}")
    fd_v = both.call("open", app="voxpop")["fd"]
    fd_l = both.call("open", app="lyrebird")["fd"]
    expect(fd_v != fd_l, "both implementations returned the same fd")
    got = both.call("acquire", app="lyrebird", fd=fd_l, purpose="load")
    expect(got["acquired"], "LyreBird could not take a free lease")
    refused_both_ways(both, "lyrebird", fd_l, both, "voxpop", fd_v)
    both.call("release", app="lyrebird", fd=fd_l)
    got = both.call("acquire", app="voxpop", fd=fd_v, purpose="load")
    expect(got["acquired"] and got["t"] - got["t0"] < 1.0,
           "VoxPop did not get the lease at once after LyreBird released it")
    refused_both_ways(both, "voxpop", fd_v, both, "lyrebird", fd_l)
    both.call("release", app="voxpop", fd=fd_v)
    for app, fd in (("voxpop", fd_v), ("lyrebird", fd_l)):
        expect(both.call("probe", app=app, fd=fd)["free"],
               f"the lease is not free through {LABEL[app]}'s OFD after both released")
    both.call("close", app="voxpop", fd=fd_v)
    both.call("close", app="lyrebird", fd=fd_l)
    return (f"one process (pid {both.info['pid']}), identity {tuple(ids['voxpop'])}: each "
            "implementation's OFD was refused (raw try and acquire) while the other's held the "
            "lease, each read the other's holder note, and each got it once the other released")


def test_c3_processes(run: Run) -> str:
    lease_dir = run.lease_dir("c3-procs")
    agents = {"voxpop": run.agent("voxpop", "voxpop", lease_dir),
              "lyrebird": run.agent("lyrebird", "lyrebird", lease_dir)}
    ids = {app: a.info["identity"][app] for app, a in agents.items()}
    expect(ids["voxpop"] == ids["lyrebird"], f"different lease identities: {ids}")
    fds = {app: a.call("open")["fd"] for app, a in agents.items()}
    for first in APPS:
        second = other(first)
        got = agents[first].call("acquire", fd=fds[first], purpose="load")
        expect(got["acquired"] and got["t"] - got["t0"] < 1.0,
               f"{LABEL[first]} did not get the free lease at once")
        refused_both_ways(agents[first], first, fds[first], agents[second], second, fds[second])
        agents[first].call("release", fd=fds[first])
    for app, a in agents.items():
        expect(a.call("probe", fd=fds[app])["free"], f"the lease is not free for {LABEL[app]}")
        a.call("close", fd=fds[app])
    return (f"VoxPop pid {agents['voxpop'].info['pid']} and LyreBird pid "
            f"{agents['lyrebird'].info['pid']}: each was refused while the other held the lease")


# -- C5 ------------------------------------------------------------------------------------------

def test_c5(run: Run, n: int, hold_s: float) -> str:
    lease_dir = run.lease_dir("c5")
    agents = {"voxpop": run.agent("voxpop", "voxpop", lease_dir),
              "lyrebird": run.agent("lyrebird", "lyrebird", lease_dir)}
    fds = {app: a.call("open")["fd"] for app, a in agents.items()}
    rids = {app: a.send("loop", fd=fds[app], n=n, hold_s=hold_s, purpose="generate")
            for app, a in agents.items()}
    for app, a in agents.items():               # the replies that the loops started
        msg = a.replies.get(timeout=CALL_TIMEOUT_S)
        expect(msg is not None and msg.get("ok"), f"{LABEL[app]}'s loop did not start: {msg}")
    timeout = 2 * n * (hold_s + TURN_WINDOW_S) + 10
    done = {app: a.event(rids[app], "done", timeout) for app, a in agents.items()}
    for app, msg in done.items():
        expect(msg.get("ok"), f"{LABEL[app]}'s sections failed: {msg.get('error')}")
    sections = sorted((s for msg in done.values() for s in msg["sections"]),
                      key=lambda s: s["t_acq"])
    expect(len(sections) == 2 * n, f"expected {2 * n} sections, got {len(sections)}")
    order = [s["app"] for s in sections]
    handovers = []
    for prev, nxt in zip(sections, sections[1:]):
        expect(nxt["t_acq"] > prev["t_rel0"],
               f"sections overlap: {LABEL[nxt['app']]} got the lease "
               f"{prev['t_rel0'] - nxt['t_acq']:.3f} s before {LABEL[prev['app']]} released it")
        expect(nxt["app"] != prev["app"],
               "the sections did not alternate: " + " ".join(LABEL[a][0] for a in order))
        handovers.append(nxt["t_acq"] - prev["t_rel"])
    worst = max(handovers)
    expect(worst < TURN_WINDOW_S, f"a handover took {worst:.2f} s (more than {TURN_WINDOW_S} s)")
    yields = [s["yield_s"] for s in sections if s.get("yield_s")]
    for app, a in agents.items():
        a.call("close", fd=fds[app])
    return (f"{2 * n} sections of {hold_s} s alternated strictly ("
            + " ".join(LABEL[a][0] for a in order)
            + f"), none overlapped; handovers {min(handovers):.2f}-{worst:.2f} s (< "
            f"{TURN_WINDOW_S} s); VoxPop yielded its turn {len(yields)} times")


# -- C7 ------------------------------------------------------------------------------------------

class LockSampler:
    """Reads ``/proc/locks`` every ``SAMPLE_S`` and records whether the lease is held."""

    def __init__(self, identity: tuple[int, int]) -> None:
        sys.path.insert(0, str(ENGINE_DIR))
        from voxpop_engine import lease as vp
        self.find = vp.find_lease_lock
        self.identity = identity
        self.samples: list[tuple[float, bool]] = []
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, name="lock-sampler", daemon=True)

    def __enter__(self) -> LockSampler:
        self._thread.start()
        return self

    def __exit__(self, *exc: Any) -> None:
        self._stop.set()
        self._thread.join(5)

    def _run(self) -> None:
        while not self._stop.is_set():
            held = self.find(self.identity) is not None
            self.samples.append((time.monotonic(), held))
            self._stop.wait(SAMPLE_S)

    def gaps(self, start: float, end: float) -> tuple[int, list[float]]:
        inside = [(t, held) for t, held in self.samples if start <= t <= end]
        return len(inside), [t for t, held in inside if not held]


def test_c7(run: Run, holder_app: str, scale: float) -> str:
    waiter_app = other(holder_app)
    lease_dir = run.lease_dir(f"c7-{holder_app}")
    holder = run.agent(holder_app, holder_app, lease_dir)
    waiter = run.agent(waiter_app, waiter_app, lease_dir)
    identity = tuple(holder.info["identity"][holder_app])
    H, W = LABEL[holder_app], LABEL[waiter_app]

    # The holder's worker has used the GPU: a load section, then the lease is free again.
    fd_h = holder.call("open")["fd"]
    pid = holder.call("spawn_worker", fd=fd_h)["pid"]
    expect(holder.call("acquire", fd=fd_h, purpose="load", host="conformance-worker")["acquired"],
           f"{H} could not take the free lease for the load")
    holder.call("worker", pid=pid, cmd="load")
    holder.call("release", fd=fd_h)

    # Teardown: the lease first, then the waiter starts waiting, then shutdown.
    got = holder.call("acquire", fd=fd_h, purpose="teardown", host="conformance-worker")
    expect(got["acquired"], f"{H} could not take the lease for the teardown")
    t_hold = got["t"]
    fd_w = waiter.call("open")["fd"]
    with LockSampler(identity) as sampler:
        wait_id = waiter.send("acquire", fd=fd_w, purpose="load", bg=True)
        started = waiter.replies.get(timeout=CALL_TIMEOUT_S)
        expect(started is not None and started.get("ok"), f"{W}'s wait did not start: {started}")
        first = waiter.event(wait_id, "holder", 5.0)
        expect(first["holder"] is not None and first["holder"]["app"] == holder_app
               and first["holder"]["purpose"] == "teardown",
               f"{W}'s wait saw the holder as {first['holder']}, not {H} (teardown)")
        t_sent = holder.call("worker", pid=pid, cmd="shutdown")["t_sent"]
        reaped = holder.call("reap", pid=pid)
        holder.call("set_purpose", purpose="settle")
        settle = holder.call("settle", pid=pid, scale=scale)
        released = holder.call("release", fd=fd_h)
        holder.call("close", fd=fd_h)
        done = waiter.event(wait_id, "done", 10.0)
    expect(done.get("ok") and done["acquired"], f"{W}'s wait ended without the lease: {done}")
    t_reaped, t_release0, t_acquired = reaped["t_reaped"], released["t0"], done["t"]
    report = reaped["report"]
    count, gaps = sampler.gaps(t_hold, t_release0)

    expect(t_hold < t_sent, f"{H} sent shutdown before it held the lease")
    expect(report.get("context") and report.get("held") is True,
           f"when the worker got shutdown the lease was not held: {report}")
    expect(report.get("t_locked", 1e9) - report["t_recv"] < 0.1,
           f"the worker's LOCK_EX on its inherited OFD did not succeed at once: {report}")
    expect(reaped["returncode"] == 0, f"the worker exited with {reaped['returncode']}")
    expect(settle["settled"], f"{H}'s settle ended '{settle['outcome']}'")
    min_settle = 2.0 * scale
    expect(settle["duration_s"] >= min_settle - 0.01,
           f"{H}'s settle took {settle['duration_s']:.2f} s, under its {min_settle:.1f} s minimum")
    expect(settle["t0"] >= t_reaped and settle["t"] <= t_release0,
           f"{H}'s settle did not run between the reap and the release")
    expect(count >= 100, f"only {count} /proc/locks samples while {H} held the lease")
    expect(not gaps, f"/proc/locks showed the lease free {len(gaps)} times while {H} held it for "
                     f"its teardown (first at +{gaps[0] - t_hold:.3f} s)" if gaps else "")
    expect(t_acquired > t_release0,
           f"{W} got the lease {t_release0 - t_acquired:.3f} s before {H} released it")
    expect(t_acquired - released["t"] < 1.5,
           f"{W} got the lease only {t_acquired - released['t']:.2f} s after {H} released it")
    seen = {(h["holder"]["app"], h["holder"]["purpose"]) for h in done["holders"]
            if h["holder"] is not None}
    wanted = {(holder_app, "teardown")}
    if settle["duration_s"] >= 2.0:             # the waiter re-reads the holder every 1.0 s
        wanted.add((holder_app, "settle"))
    expect(wanted <= seen, f"{W}'s wait saw the holder notes {sorted(seen)}, not {sorted(wanted)}")
    waiter.call("release", fd=fd_w)
    waiter.call("close", fd=fd_w)
    return (f"{H} held the lease from {t_sent - t_hold:.3f} s before shutdown; the worker drained "
            f"on the shared OFD; reaped at +{t_reaped - t_hold:.2f} s; settle "
            f"'{settle['outcome']}' in {settle['duration_s']:.2f} s; released at "
            f"+{t_release0 - t_hold:.2f} s, with no gap in {count} /proc/locks samples; {W} "
            f"read {H}'s notes ({', '.join(sorted(p for _, p in seen))}) and got the lease "
            f"{t_acquired - released['t']:.2f} s after the release")


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------

def find_clone(given: str) -> Path:
    path = Path(given)
    if not path.exists() and path.name == "vp-lyrebird-patch-current":
        for alias in CURRENT_ALIASES:          # /tmp is emptied when the distro stops
            if Path(alias).exists():
                path = Path(alias)
                break
    clone = path.resolve()
    if not (clone / LB_MODULE).is_file():
        raise SystemExit(f"lease_conformance: no {LB_MODULE} in {clone}: run "
                         "'tools/lyrebird_patch.sh prepare' first")
    return clone


def clone_state(clone: Path) -> dict[str, str]:
    state: dict[str, str] = {}
    with contextlib.suppress(OSError):
        for line in (clone / STATE_FILE).read_text().splitlines():
            key, _, value = line.partition("=")
            state[key] = value
    return state


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="cmd")
    agent = sub.add_parser("agent", help="(internal) one implementation's agent process")
    agent.add_argument("--impl", choices=("voxpop", "lyrebird", "both"), required=True)
    agent.add_argument("--dir", required=True)
    agent.add_argument("--clone", required=True)
    agent.add_argument("--engine", required=True)
    agent.add_argument("--verbose", action="store_true")
    parser.add_argument("--clone", default=CURRENT_ALIASES[0],
                        help="the throwaway clone (default: %(default)s)")
    parser.add_argument("--only", default="C3,C5,C7", help="tests to run (default: %(default)s)")
    parser.add_argument("--sections", type=int, default=5, help="C5: sections per app")
    parser.add_argument("--section-s", type=float, default=0.3, help="C5: seconds per section")
    parser.add_argument("--settle-scale", type=float, default=1.0,
                        help="C7: settle timings x this (1.0: the SPEC's 0.5 s and 2 s)")
    parser.add_argument("--lb-python", help="the LyreBird agent's Python (default: the clone's "
                                            "throwaway environment, else this one)")
    parser.add_argument("--keep", action="store_true", help="keep the temporary directory")
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args(argv)
    if args.cmd == "agent":
        return agent_main(args)

    clone = find_clone(args.clone)
    state = clone_state(clone)
    lb_python = args.lb_python
    if lb_python is None:
        env_python = Path(state.get("env", "/nonexistent")) / "bin" / "python"
        lb_python = str(env_python) if os.access(env_python, os.X_OK) else sys.executable
    wanted = {t.strip().upper() for t in args.only.split(",") if t.strip()}
    unknown = wanted - {"C3", "C5", "C7"}
    if unknown:
        parser.error(f"unknown tests {sorted(unknown)}: choose from C3, C5 and C7")
    if args.sections < 2 or args.section_s < 0.3:
        parser.error("C5 needs at least 2 sections of at least 0.3 s each")

    sys.path.insert(0, str(ENGINE_DIR))
    from voxpop_engine import lease as vp
    vp.forbid_real_lease_dir()                   # C10 in this process too
    real = real_lease_dir()
    before = (fingerprint(real), fingerprint(os.path.join(real, LOCK_NAME)))
    root = tempfile.mkdtemp(prefix="vp-lease-conformance-")
    print(f"lease conformance: VoxPop {ENGINE_DIR / 'voxpop_engine' / 'lease.py'}\n"
          f"  against {clone / LB_MODULE} (parts {state.get('parts', '?')}, base "
          f"{state.get('base', '?')[:7]})\n  LyreBird agent python {lb_python}\n"
          f"  temporary lease directories under {root}", flush=True)
    run = Run(str(clone), root, lb_python, args.verbose)
    try:
        if "C3" in wanted:
            run.check("C3 two OFDs exclude each other, in one process",
                      lambda: test_c3_one_process(run))
            run.check("C3 two OFDs exclude each other, across processes",
                      lambda: test_c3_processes(run))
        if "C5" in wanted:
            run.check("C5 both apps asking: sections alternate within 2.0 s",
                      lambda: test_c5(run, args.sections, args.section_s))
        if "C7" in wanted:
            for app in APPS:
                run.check(f"C7 {LABEL[app]} tears its worker down while {LABEL[other(app)]} "
                          "waits", lambda app=app: test_c7(run, app, args.settle_scale))
    finally:
        run.close_agents()
        after = (fingerprint(real), fingerprint(os.path.join(real, LOCK_NAME)))
        touched = before != after
        run.results.append(("C10 the real lease directory was not touched", not touched,
                            f"{real}: {before} -> {after}" if touched else f"{real}: {after[0]}"))
        if args.keep:
            print(f"kept {root}")
        else:
            shutil.rmtree(root, ignore_errors=True)
    failed = [name for name, ok, _ in run.results if not ok]
    print()
    for name, ok, detail in run.results:
        print(f"{'PASS' if ok else 'FAIL'}  {name}")
    if failed:
        print(f"\nlease conformance FAILED: {len(failed)} of {len(run.results)} checks")
        return 1
    if wanted == {"C3", "C5", "C7"}:
        record_pass(clone, len(run.results))
    print(f"\nlease conformance passed: {len(run.results)} checks across VoxPop's lease client "
          "and the patched gpu_lease.py")
    return 0


def record_pass(clone: Path, checks: int) -> None:
    """Note in the clone's ``.git/vp-conformance`` which ``gpu_lease.py`` passed (by SHA-256), for
    ``lyrebird_patch.sh make-diff``'s cover text. The clone is VoxPop's own throwaway one."""
    digest = hashlib.sha256((clone / LB_MODULE).read_bytes()).hexdigest()
    target = clone / CONFORMANCE_FILE
    if not target.parent.is_dir():
        return
    tmp = target.with_name(target.name + ".tmp")
    tmp.write_text(f"{digest} {checks} of {checks} checks passed (C3 twice, C5, C7 both ways, "
                   "C10)\n", encoding="utf-8")
    tmp.replace(target)


if __name__ == "__main__":
    sys.exit(main())
