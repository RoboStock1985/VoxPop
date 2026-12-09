"""Process identity, the pid file and ``engine.lock`` (SPEC 4.4, 3.6).

Identity decides which processes are VoxPop's own, of one app home H. A process matches only if
it is owned by the same uid, is not the scanning process, is not a zombie, and then by role:

* engine: ``python -m voxpop_engine`` whose app home resolves to H (``--home``, else
  ``VOXPOP_HOME`` from its environ, else ``~/.local/share/voxpop`` with ``~`` from its HOME);
* GPU host / nq worker: module ``voxpop_engine.gpu_worker`` / ``voxpop_engine.nq_worker`` and
  ``VOXPOP_OWNER_HOME`` = H in its environ;
* model server: any command, ``VOXPOP_OWNER_HOME`` = H and an executable under
  ``<install home>/envs/``;
* any other child: any command with ``VOXPOP_OWNER_HOME`` = H.

The start-up sweep (SPEC 10.4.8, 4.5 step 7) is at the end of this module. It stops this app
home's processes from an earlier run: stale engines first (SIGTERM, up to 90 s), then the
children they left (SIGTERM, 10 s). It never kills a GPU lease holder: a lease-involved engine
fails the start (``StaleEngine``), and a lease-involved child is left to finish. Only lease-free
processes get SIGKILL, and each kill is logged. ``same_process`` is the pid-reuse guard it calls
before every signal.
"""
from __future__ import annotations

import fcntl
import logging
import os
import signal
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final, Literal

from . import lease
from .config import Paths

log = logging.getLogger(__name__)

ENGINE_MODULE: Final = "voxpop_engine"
GPU_HOST_MODULE: Final = "voxpop_engine.gpu_worker"
NQ_WORKER_MODULE: Final = "voxpop_engine.nq_worker"
DEFAULT_HOME: Final = "~/.local/share/voxpop"
HOME_ENV: Final = "VOXPOP_HOME"
OWNER_HOME_ENV: Final = "VOXPOP_OWNER_HOME"
PARENT_PID_ENV: Final = "VOXPOP_PARENT_PID"
LOCK_NAME: Final = "engine.lock"

# Python options that take a separate argument (python -W ignore -m ...).
_PYTHON_OPTS_WITH_ARG: Final = frozenset({"-W", "-X", "--check-hash-based-pycs"})

Role = Literal["engine", "gpu_host", "nq_worker", "model_server", "helper"]
CHILD_ROLES: Final = frozenset({"gpu_host", "nq_worker", "model_server", "helper"})


# ---------------------------------------------------------------------------
# engine.lock and engine.pid (SPEC 3.6)
# ---------------------------------------------------------------------------

class EngineLockHeld(RuntimeError):
    """Another engine holds ``engine.lock`` of this app home."""


def lock_path(paths: Paths) -> Path:
    return paths.app_home / LOCK_NAME


class EngineLock:
    """An exclusive ``flock`` on ``<app home>/engine.lock``, held until ``release``.

    The file is never deleted. The descriptor is non-inheritable, so a child outliving the
    engine cannot keep the lock.
    """

    def __init__(self, path: Path) -> None:
        self.path = path
        self._fd: int | None = None

    def acquire(self) -> None:
        if self._fd is not None:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(self.path, os.O_RDWR | os.O_CREAT | os.O_CLOEXEC, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            os.close(fd)
            raise EngineLockHeld(f"another engine holds {self.path}") from exc
        self._fd = fd

    @property
    def held(self) -> bool:
        return self._fd is not None

    def release(self) -> None:
        if self._fd is not None:
            os.close(self._fd)  # closing drops the flock
            self._fd = None

    def __enter__(self) -> EngineLock:
        self.acquire()
        return self

    def __exit__(self, *exc: object) -> None:
        self.release()


def acquire_engine_lock(paths: Paths) -> EngineLock:
    """Take the app home's engine lock or raise EngineLockHeld."""
    lock = EngineLock(lock_path(paths))
    lock.acquire()
    return lock


def write_pidfile(paths: Paths, pid: int | None = None) -> None:
    """Write ``paths.pid_file`` (``<pid>\\n``) through ``.part`` and rename.

    Call it once the lock is held.
    """
    value = os.getpid() if pid is None else pid
    target = paths.pid_file
    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_name(target.name + ".part")
    part.write_text(f"{value}\n", encoding="ascii")
    os.replace(part, target)


def remove_pidfile(paths: Paths, pid: int | None = None) -> bool:
    """Remove the pid file if it still names ``pid`` (default: this process)."""
    value = os.getpid() if pid is None else pid
    try:
        recorded = paths.pid_file.read_text(encoding="ascii").strip()
    except FileNotFoundError:
        return False
    except OSError as exc:
        log.warning("Cannot read the pid file %s: %s", paths.pid_file, exc)
        return False
    if recorded != str(value):
        log.warning("Pid file %s names pid %s, not %d; leaving it", paths.pid_file, recorded, value)
        return False
    paths.pid_file.unlink(missing_ok=True)
    return True


# ---------------------------------------------------------------------------
# Process identity (SPEC 4.4)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ProcessInfo:
    """One matched process."""
    pid: int
    role: Role
    cmdline: str
    start_ticks: int   # /proc/<pid>/stat field 22: guards against pid reuse before signalling
    orphan: bool = False   # child roles only


def python_module(argv: Sequence[str]) -> str | None:
    """The module a ``python [options] -m <module> ...`` command line runs, else None.

    Interpreter options are skipped; ``-c``, ``-`` or a script path mean no module runs.
    """
    if not argv or not Path(argv[0]).name.startswith("python"):
        return None
    index = 1
    while index < len(argv):
        arg = argv[index]
        if arg == "-m":
            return argv[index + 1] if index + 1 < len(argv) else None
        if arg.startswith("-m"):
            return arg[2:]
        if arg == "-" or not arg.startswith("-") or arg.startswith("-c"):
            return None
        index += 2 if arg in _PYTHON_OPTS_WITH_ARG else 1
    return None


def _option(argv: Sequence[str], name: str) -> str | None:
    """Value of ``--name X`` / ``--name=X`` (the last occurrence wins)."""
    value = None
    for index, arg in enumerate(argv):
        if arg == name and index + 1 < len(argv):
            value = argv[index + 1]
        elif arg.startswith(name + "="):
            value = arg[len(name) + 1:]
    return value


def _same_path(a: str | Path, b: str | Path) -> bool:
    return os.path.realpath(a) == os.path.realpath(b)


def _under(path: str | Path, root: str | Path) -> bool:
    p, r = os.path.realpath(path), os.path.realpath(root)
    return p == r or p.startswith(r.rstrip("/") + "/")


def _environ(proc: Path) -> dict[str, str]:
    env: dict[str, str] = {}
    for entry in (proc / "environ").read_bytes().split(b"\0"):
        key, sep, value = entry.partition(b"=")
        if sep:
            env[key.decode("utf-8", "replace")] = value.decode("utf-8", "replace")
    return env


def _stat_fields(proc: Path) -> list[str]:
    """Fields of /proc/<pid>/stat after the command name (which may contain spaces)."""
    text = (proc / "stat").read_bytes().decode("ascii", "replace")
    return text[text.rindex(")") + 2:].split()


def _engine_home(proc: Path, argv: Sequence[str], env: Mapping[str, str]) -> str:
    """The app home an engine process uses."""
    home = _option(argv, "--home") or env.get(HOME_ENV) or DEFAULT_HOME
    if home.startswith("~"):
        user_home = env.get("HOME") or os.path.expanduser("~")
        home = user_home + home[1:]
    if not os.path.isabs(home):  # relative to that process's working directory
        home = os.path.join(os.readlink(proc / "cwd"), home)
    return home


def _alive(pid: int, proc_root: Path) -> bool:
    try:
        return _stat_fields(proc_root / str(pid))[0] not in ("Z", "X")
    except (OSError, ValueError, IndexError):
        return False


def _is_orphan(env: Mapping[str, str], ppid: int, proc_root: Path) -> bool:
    parent = env.get(PARENT_PID_ENV, "").strip()
    if parent.isdigit():
        return int(parent) != ppid or not _alive(ppid, proc_root)
    return ppid == 1


def _classify(proc: Path, paths: Paths, proc_root: Path) -> ProcessInfo | None:
    argv = [a.decode("utf-8", "replace") for a in (proc / "cmdline").read_bytes().split(b"\0") if a]
    if not argv:
        return None
    fields = _stat_fields(proc)
    if fields[0] in ("Z", "X"):
        return None
    ppid, start_ticks = int(fields[1]), int(fields[19])
    env = _environ(proc)
    module = python_module(argv)
    role: Role
    if module == ENGINE_MODULE:
        if not _same_path(_engine_home(proc, argv, env), paths.app_home):
            return None
        role = "engine"
    else:
        owner = env.get(OWNER_HOME_ENV)
        if not owner or not os.path.isabs(owner) or not _same_path(owner, paths.app_home):
            return None
        if module == GPU_HOST_MODULE:
            role = "gpu_host"
        elif module == NQ_WORKER_MODULE:
            role = "nq_worker"
        else:
            try:
                exe = os.readlink(proc / "exe")
            except OSError:
                exe = ""
            role = ("model_server" if exe and _under(exe, paths.installs / "envs")
                    else "helper")
    return ProcessInfo(pid=int(proc.name), role=role, cmdline=" ".join(argv),
                       start_ticks=start_ticks,
                       orphan=role != "engine" and _is_orphan(env, ppid, proc_root))


def find_processes(paths: Paths, *, proc_root: Path = Path("/proc"),
                   self_pid: int | None = None) -> list[ProcessInfo]:
    """Every process of this app home (engines and children), same uid, not this process.

    Non-orphan children are included; the caller picks by ``role`` and ``orphan``.
    """
    me = os.getpid() if self_pid is None else self_pid
    uid = os.getuid()
    found: list[ProcessInfo] = []
    for proc in proc_root.iterdir():
        if not proc.name.isdigit() or int(proc.name) == me:
            continue
        try:
            if proc.stat().st_uid != uid:
                continue
            info = _classify(proc, paths, proc_root)
        except (FileNotFoundError, ProcessLookupError, PermissionError):
            continue  # exited while we looked, or not ours to inspect
        except (OSError, ValueError, IndexError) as exc:
            log.warning("Cannot inspect process %s: %s", proc.name, exc)
            continue
        if info is not None:
            found.append(info)
    return found


def same_process(info: ProcessInfo, proc_root: Path = Path("/proc")) -> bool:
    """Still the process that was matched (not exited, pid not reused)?"""
    try:
        fields = _stat_fields(proc_root / str(info.pid))
    except (OSError, ValueError, IndexError):
        return False
    return fields[0] not in ("Z", "X") and int(fields[19]) == info.start_ticks


# ---------------------------------------------------------------------------
# The start-up sweep (SPEC 10.4.8, 4.5 step 7)
# ---------------------------------------------------------------------------

ENGINE_WAIT_S: Final = 90.0      # a stale engine: SIGTERM, then up to 90 s, checked every second
CHILD_GRACE_S: Final = 10.0      # a lease-free leftover: SIGTERM, then 10 s before SIGKILL
STATE_D_LIMIT_S: Final = 60.0    # still in state D this long after SIGTERM: the lane is wedged
KILL_WAIT_S: Final = 2.0         # after SIGKILL
POLL_S: Final = 1.0
PROGRESS_EVERY_S: Final = 15.0   # a VP_STARTING sweep line at least every 30 s (4.5 step 7)

# A candidate's lease state: it (or a descendant) holds the GPU lease; it (or a descendant) has
# the lease file open while another process holds the lease, so killing it would tear its CUDA
# context down inside another app's section; or neither.
LEASE_HOLDER: Final = "holder"
LEASE_WAITING: Final = "waiting"
LEASE_FREE: Final = "free"

STALE_ENGINE_MESSAGE: Final = (
    "A previous VoxPop engine (pid {pid}) is still finishing GPU work. Wait a few minutes and "
    "start VoxPop again. If it doesn't stop, WSL may need a restart, which you run.")
FINISHING_TEXT: Final = "a VoxPop host from an earlier run (pid {pid}) is finishing"


class StaleEngine(RuntimeError):
    """Start-up fails with ``VP_ERROR`` code ``stale_engine`` (SPEC 10.4.8 step 1): an engine of
    this app home is still running, and lease-involved, after the wait. It is never killed."""

    code: str = "stale_engine"

    def __init__(self, pid: int) -> None:
        self.pid = pid
        self.message = STALE_ENGINE_MESSAGE.format(pid=pid)
        super().__init__(self.message)


@dataclass(frozen=True)
class SweepTimes:
    engine_wait_s: float = ENGINE_WAIT_S
    child_grace_s: float = CHILD_GRACE_S
    state_d_s: float = STATE_D_LIMIT_S
    kill_wait_s: float = KILL_WAIT_S
    poll_s: float = POLL_S
    progress_every_s: float = PROGRESS_EVERY_S


# -- lease involvement (read-only /proc, SPEC 10.3.8) ------------------------------------------

def _child_map(proc_root: Path) -> dict[int, list[int]]:
    """ppid -> pids, over this user's processes."""
    uid = os.getuid()
    children: dict[int, list[int]] = {}
    try:
        entries = list(proc_root.iterdir())
    except OSError:
        return children
    for proc in entries:
        if not proc.name.isdigit():
            continue
        try:
            if proc.stat().st_uid != uid:
                continue
            ppid = int(_stat_fields(proc)[1])
        except (OSError, ValueError, IndexError):
            continue
        children.setdefault(ppid, []).append(int(proc.name))
    return children


def _subtree(pid: int, children: Mapping[int, Sequence[int]]) -> list[int]:
    """``pid`` and all its descendants."""
    found, seen = [pid], {pid}
    index = 0
    while index < len(found):
        for child in children.get(found[index], ()):
            if child not in seen:
                seen.add(child)
                found.append(child)
        index += 1
    return found


def _lease_fds(pid: int, proc_root: Path) -> list[tuple[tuple[int, int] | None, bool]]:
    """Each fd of ``pid`` on a file named like the lease lock file (a deleted one included):
    ``(identity, held)``. ``held``: its fdinfo lists a held exclusive ``flock`` (the lock of that
    fd's OFD). ``identity`` is ``(st_dev, st_ino)``, None if it cannot be read."""
    proc = proc_root / str(pid)
    try:
        fds = os.listdir(proc / "fd")
    except OSError:
        return []
    found: list[tuple[tuple[int, int] | None, bool]] = []
    for fd in fds:
        try:
            name = os.path.basename(os.readlink(proc / "fd" / fd))
        except OSError:
            continue
        if name != lease.LOCK_NAME and not name.startswith(lease.LOCK_NAME + " "):
            continue
        try:
            text = (proc / "fdinfo" / fd).read_text(encoding="ascii", errors="replace")
        except OSError:
            text = ""
        held = False
        for row in text.splitlines():
            line = lease.parse_lock_line(row[5:]) if row.startswith("lock:") else None
            if (line is not None and line.kind == "FLOCK" and line.access == "WRITE"
                    and not line.blocked):
                held = True
        try:
            st = os.stat(proc / "fd" / fd)
            identity: tuple[int, int] | None = (st.st_dev, st.st_ino)
        except OSError:
            identity = None
        found.append((identity, held))
    return found


def _lease_held(identity: tuple[int, int], proc_root: Path) -> bool:
    try:
        return lease.find_holders(identity, proc_root) is not None
    except OSError as exc:
        log.warning("Cannot tell whether the GPU lease is held (%s); assuming it is", exc)
        return True


def lease_involvement(pid: int, proc_root: Path = Path("/proc")) -> str:
    """``LEASE_HOLDER`` if ``pid`` or a descendant holds the GPU lease (the holder processes of
    SPEC 10.3.8, found through fdinfo); ``LEASE_WAITING`` if one of them has the lease file open
    while another process holds the lease (or that can't be told); else ``LEASE_FREE``.

    Any lock file named like the lease's counts, so the real and the fake lease, and a replaced
    or deleted lock file, are all covered. Reads ``/proc`` only.
    """
    fds = [fd for p in _subtree(pid, _child_map(proc_root)) for fd in _lease_fds(p, proc_root)]
    if any(held for _, held in fds):
        return LEASE_HOLDER
    for identity in {identity for identity, _ in fds}:
        if identity is None or _lease_held(identity, proc_root):
            return LEASE_WAITING
    return LEASE_FREE


def _in_state_d(pid: int, proc_root: Path) -> bool:
    try:
        return _stat_fields(proc_root / str(pid))[0] == "D"
    except (OSError, ValueError, IndexError):
        return False


# -- what the sweep leaves running -------------------------------------------------------------

@dataclass(eq=False)
class Leftover:
    """A process that got SIGTERM from the sweep."""
    info: ProcessInfo
    terminated_at: float     # the sweep's clock when SIGTERM was sent
    lease: str = LEASE_FREE  # LEASE_* when last checked
    killed: bool = False     # got SIGKILL, lease-free at that moment
    wedged: bool = False     # still in state D STATE_D_LIMIT_S after SIGTERM


def _note_state_d(item: Leftover, now: float, limit: float, proc_root: Path) -> bool:
    """Mark ``item`` wedged when it is in state D ``limit`` seconds after SIGTERM (once)."""
    if item.wedged or now - item.terminated_at < limit or not _in_state_d(item.info.pid,
                                                                          proc_root):
        return False
    item.wedged = True
    log.warning("%s %d is still in state D %g s after SIGTERM: the GPU lane is wedged "
                "(SPEC 10.9.6)", item.info.role, item.info.pid, now - item.terminated_at)
    return True


class Leftovers:
    """The processes the sweep left running: lease-involved ones left to finish, and any that
    survived SIGKILL. The engine polls this after start-up.

    * ``finishing``: left to finish their GPU work. While there is one, it occupies the Tier 1
      slot (SPEC 10.6.1) and the GPU status shows ``status_texts()``.
    * ``wedged``: in state D ``STATE_D_LIMIT_S`` after SIGTERM; each puts the GPU lane in
      ``wedged`` (SPEC 10.9.6). Latched, even after the process exits.
    """

    def __init__(self, items: Sequence[Leftover], *, proc_root: Path = Path("/proc"),
                 clock: Callable[[], float] = time.monotonic,
                 state_d_s: float = STATE_D_LIMIT_S) -> None:
        self._running = list(items)
        self._wedged = [item for item in items if item.wedged]
        self._proc_root, self._clock, self._state_d_s = proc_root, clock, state_d_s

    def poll(self) -> list[Leftover]:
        """Forget the ones that have exited; return the ones wedged since the last poll."""
        now = self._clock()
        self._running = [item for item in self._running
                         if same_process(item.info, self._proc_root)]
        newly = [item for item in self._running
                 if _note_state_d(item, now, self._state_d_s, self._proc_root)]
        self._wedged.extend(newly)
        return newly

    @property
    def running(self) -> list[Leftover]:
        return list(self._running)

    @property
    def finishing(self) -> list[Leftover]:
        return [item for item in self._running if not item.killed and item.lease != LEASE_FREE]

    @property
    def wedged(self) -> list[Leftover]:
        return list(self._wedged)

    @property
    def occupies_tier1(self) -> bool:
        return bool(self.finishing)

    def status_texts(self) -> list[str]:
        return [FINISHING_TEXT.format(pid=item.info.pid) for item in self.finishing]


@dataclass
class SweepResult:
    engines: list[ProcessInfo]       # stale engines of this app home found (each got SIGTERM)
    children: list[ProcessInfo]      # children of an earlier run found (each got SIGTERM)
    killed: list[ProcessInfo]        # got SIGKILL, lease-free at that moment; each logged
    leftovers: Leftovers = field(default_factory=lambda: Leftovers(()))

    @property
    def wedged(self) -> bool:
        return bool(self.leftovers.wedged)


# -- the sweep ---------------------------------------------------------------------------------

class _Sweep:
    def __init__(self, paths: Paths, *, proc_root: Path, self_pid: int | None,
                 progress: Callable[[str], None] | None, times: SweepTimes,
                 kill: Callable[[int, int], None], clock: Callable[[], float],
                 sleep: Callable[[float], None]) -> None:
        self.paths, self.proc_root, self.self_pid = paths, proc_root, self_pid
        self.progress, self.times = progress, times
        self.kill, self.clock, self.sleep = kill, clock, sleep
        self.killed: list[ProcessInfo] = []

    def run(self) -> SweepResult:
        survivors: list[Leftover] = []
        engines = [p for p in self._find() if p.role == "engine"]
        if engines:
            survivors += self._engines(engines)
        # The children of the engines just stopped are orphans now.
        children = [p for p in self._find() if p.role != "engine" and p.orphan]
        if children:
            survivors += self._children(children)
        leftovers = Leftovers(survivors, proc_root=self.proc_root, clock=self.clock,
                              state_d_s=self.times.state_d_s)
        return SweepResult(engines=engines, children=children, killed=list(self.killed),
                           leftovers=leftovers)

    def _find(self) -> list[ProcessInfo]:
        found = find_processes(self.paths, proc_root=self.proc_root, self_pid=self.self_pid)
        return sorted(found, key=lambda info: info.pid)

    def _say(self, message: str) -> None:
        if self.progress is not None:
            self.progress(message)

    # step 1
    def _engines(self, engines: Sequence[ProcessInfo]) -> list[Leftover]:
        items = self._terminate(engines, "a stale engine of this app home")
        if not items:
            return []
        pids = ", ".join(str(item.info.pid) for item in items)
        wait = self.times.engine_wait_s
        noun = "engine" if len(items) == 1 else "engines"

        def label(waited: float) -> str:
            text = f"Waiting for a previous VoxPop {noun} (pid {pids}) to stop"
            return text if waited < 1 else f"{text} ({waited:.0f} s of {wait:g} s)"

        remaining = self._wait(items, wait, label)
        survivors: list[Leftover] = []
        holders: list[Leftover] = []
        for item in remaining:
            item.lease = lease_involvement(item.info.pid, self.proc_root)
            if item.lease == LEASE_HOLDER:
                log.warning("Stale engine %d is still running %g s after SIGTERM and is "
                            "lease-involved (lease %s): not killed; the start fails: %s",
                            item.info.pid, wait, item.lease, item.info.cmdline)
                holders.append(item)
            else:
                survivors += self._kill(item, f"still running {wait:g} s after SIGTERM")
        if holders:
            raise StaleEngine(holders[0].info.pid)
        return survivors

    # step 2
    def _children(self, children: Sequence[ProcessInfo]) -> list[Leftover]:
        items = self._terminate(children, "left by an earlier run")
        if not items:
            return []
        self._say(f"Stopping {len(items)} VoxPop "
                  f"{'process' if len(items) == 1 else 'processes'} left by an earlier run")
        survivors: list[Leftover] = []
        free: list[Leftover] = []
        for item in items:
            item.lease = lease_involvement(item.info.pid, self.proc_root)
            if item.lease == LEASE_FREE:
                free.append(item)
            else:
                self._leave(item)
                survivors.append(item)
        grace = self.times.child_grace_s
        for item in self._wait(free, grace):
            item.lease = lease_involvement(item.info.pid, self.proc_root)
            if item.lease == LEASE_FREE:
                survivors += self._kill(item, f"still running {grace:g} s after SIGTERM")
            else:
                self._leave(item)
                survivors.append(item)
        return survivors

    def _leave(self, item: Leftover) -> None:
        info = item.info
        log.warning("Leaving %s %d from an earlier run to finish its GPU work (lease %s): no "
                    "kill; %s: %s", info.role, info.pid, item.lease,
                    FINISHING_TEXT.format(pid=info.pid), info.cmdline)

    def _signal(self, info: ProcessInfo, sig: int) -> bool:
        if not same_process(info, self.proc_root):
            return False
        try:
            self.kill(info.pid, sig)
        except ProcessLookupError:
            return False
        except PermissionError as exc:
            log.warning("Not allowed to signal %s %d: %s", info.role, info.pid, exc)
            return False
        return True

    def _terminate(self, infos: Sequence[ProcessInfo], why: str) -> list[Leftover]:
        items = []
        for info in infos:
            if self._signal(info, signal.SIGTERM):
                log.warning("Sent SIGTERM to %s %d (%s): %s", info.role, info.pid, why,
                            info.cmdline)
                items.append(Leftover(info, terminated_at=self.clock()))
        return items

    def _wait(self, items: Sequence[Leftover], timeout: float,
              label: Callable[[float], str] | None = None) -> list[Leftover]:
        """Wait until all have exited; returns those still running after ``timeout``."""
        start = self.clock()
        deadline, next_say = start + timeout, start
        remaining = list(items)
        while remaining:
            remaining = [item for item in remaining if same_process(item.info, self.proc_root)]
            now = self.clock()
            for item in remaining:
                _note_state_d(item, now, self.times.state_d_s, self.proc_root)
            if not remaining or now >= deadline:
                break
            if label is not None and now >= next_say:
                self._say(label(now - start))
                next_say = now + self.times.progress_every_s
            self.sleep(max(0.0, min(self.times.poll_s, deadline - now)))
        return remaining

    def _kill(self, item: Leftover, reason: str) -> list[Leftover]:
        """SIGKILL a lease-free process (checked by the caller just before); returns it if it
        survives (stuck in state D)."""
        info = item.info
        if not self._signal(info, signal.SIGKILL):
            return []
        item.killed = True
        self.killed.append(info)
        log.warning("Killed %s %d with SIGKILL (lease %s; %s): %s", info.role, info.pid,
                    item.lease, reason, info.cmdline)
        if self._wait([item], self.times.kill_wait_s):
            log.error("%s %d survived SIGKILL (stuck in the kernel or driver?)", info.role,
                      info.pid)
            return [item]
        return []


def sweep(paths: Paths, *, proc_root: Path = Path("/proc"), self_pid: int | None = None,
          progress: Callable[[str], None] | None = None, times: SweepTimes = SweepTimes(),
          kill: Callable[[int, int], None] | None = None,
          clock: Callable[[], float] | None = None,
          sleep: Callable[[float], None] | None = None) -> SweepResult:
    """The start-up sweep (SPEC 10.4.8; 4.5 step 7, before the database is opened).

    1. Each stale engine of this app home gets SIGTERM, then up to ``engine_wait_s`` (90 s),
       checked every ``poll_s``; ``progress`` gets a message at least every
       ``progress_every_s``. One still running then gets SIGKILL unless it (or a descendant)
       holds the GPU lease: then nothing is killed and ``StaleEngine`` is raised.
    2. Each orphaned child of an earlier run (host, NQ worker, model server, helper) gets
       SIGTERM. Lease-involved ones are left to finish (``result.leftovers.finishing``);
       lease-free ones get ``child_grace_s`` (10 s), then SIGKILL if still lease-free.
    3. One in state D ``state_d_s`` (60 s) after SIGTERM is reported wedged, during the engine
       wait or later through ``result.leftovers.poll()``.

    Every signal is preceded by the pid-reuse check (``same_process``) and every SIGKILL by the
    lease check; every SIGTERM and SIGKILL is logged at WARNING. ``kill``, ``clock`` and
    ``sleep`` default to ``os.kill``, ``time.monotonic`` and ``time.sleep`` (tests inject fakes).
    """
    return _Sweep(paths, proc_root=proc_root,
                  self_pid=os.getpid() if self_pid is None else self_pid, progress=progress,
                  times=times, kill=kill if kill is not None else os.kill,
                  clock=clock if clock is not None else time.monotonic,
                  sleep=sleep if sleep is not None else time.sleep).run()
