"""The GPU host pool: one client per host, Tier 1 residency, idle unload and hung hosts.

SPEC §8.13, §10.6.1-§10.6.2, §10.3.2-§10.3.6, §10.4.1-§10.4.4. :class:`HostPool` replaces the
sister app's ``WorkerPool``: one :class:`~.worker_client.WorkerClient` per GPU host key, and under
Tier 1 at most one VoxPop GPU host process alive at a time. It is the arbiter's ``HostPool``
(``ensure_ready``, ``current``, ``models``, ``last_load_at``, ``has_context``, ``vram_mb``,
``idle_models``) and hands it :class:`PoolHostClient` objects (``HostClient``: ``host``, ``fd``,
``send``, ``cancel``). It is also the incident procedure's ``HostsPort`` (``gpu_hosts``,
``send_stop``, ``reap``).

* **One OFD per host process** (§10.3.2). Each spawn gets a fresh open file description of the
  lease file (``LeaseClient.open_ofd``), passed with ``pass_fds``. The engine keeps its fd until
  the process has been reaped and the lease released (§10.3.6), then closes it. Between processes
  the client's lease handle has no fd, so a client can never respawn a host on its own.
* **Spawn -> ready holds no lease** (§10.3.5's table). A host creates no CUDA context before its
  first ``load``, and that load is the start's section (the arbiter's).
* **Teardown** (a Tier 1 switch, an idle unload, quit) is one section: the lease through the
  host's own OFD (purpose ``teardown``), ``shutdown``, the exit, then ``settle`` (§10.9.5), and the
  release. A host that doesn't exit within the teardown timeout (§10.4.1) is hung, or stuck if it
  is in state ``D``, which wedges the GPU with the lease kept. Nothing is ever signalled to stop
  it.
* **Idle unload** (§10.6.1). A host that has had no GPU command for ``idle_unload_s`` (600 s,
  scaled by ``VOXPOP_FAKE_TIME_SCALE``), with no queued request for it (``wanted``), is torn
  down. It never starts while VoxPop is in a lease section or waiting for the lease.
* **Hung hosts** (§10.4.2). Nothing is killed on a timeout. The host gets SIGUSR1 (from its
  client's own hung, or from here when the arbiter's timeout comes first). Its threads' states
  and wait channels and its stderr tail are kept, and the owner gets a notice with Keep waiting
  and Stop it. Keep waiting adds one timeout period. A late answer clears it.
* **Stop it** (the owner's click only) is this module's one kill (§10.4.4). It takes the lease on
  the host's OFD if VoxPop doesn't hold it, then sends SIGTERM, waits the teardown timeout, sends
  SIGKILL and waits 10 s. If the process is gone, the stop is a device incident
  (``stopped_by_owner``); if not, the host is stuck and the GPU wedged.
* **Tier 2** (§10.6.2) is refused: no host pair has passed the residency probe in M0.

Everything runs on the engine's event loop, the lease waits on ``vp-lease`` threads. Choices
made where SPEC is silent or contradicts itself: ``docs/build/spec-errata/host-pool.md``.
"""
from __future__ import annotations

import asyncio
import collections
import itertools
import logging
import math
import os
import signal
import time
from collections.abc import Awaitable, Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Final

from . import admission as adm
from . import arbiter as arb
from . import fake_device
from . import incidents as inc
from . import lease as ls
from . import protocol as P
from . import registry
from . import worker_client as wc
from .config import Paths
from .gpu import Clock, SystemClock

log = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

TIER1: Final = "tier1"
TIER2: Final = "tier2"
PAIR_MONITORED: Final = "monitored"     # §10.6.2: a pair that has passed the residency probe

IDLE_UNLOAD_S: Final = 600.0            # §10.6.1, §10.12: the `idle_unload_s` setting's default
IDLE_RECHECK_S: Final = 30.0            # an idle host that can't go yet is looked at again
TEARDOWN_LIMIT: Final = arb.StepLimit(120.0, 60.0, 300.0)   # §10.4.1: `shutdown` sent -> exited
KILL_WAIT_S: Final = 10.0               # §10.4.2 step 7, §10.12: after SIGKILL (Stop it)
LEFTOVER_POLL_S: Final = 1.0            # §10.4.8: an earlier run's host occupies the slot
STATE_D: Final = "D"                    # uninterruptible sleep: stuck in the driver (§10.9.1)
STDERR_KEEP: Final = 500                # §10.10.6: the affected host's last 500 stderr lines

PURPOSE_TEARDOWN: Final = "teardown"
PURPOSE_SETTLE: Final = "settle"
POOL_REQ_PREFIX: Final = "pool:"        # ids of the pool's own sections in the lease log

# Why the pool stops a host.
SWITCH: Final = "switch"                # a Tier 1 switch (§10.6.1)
IDLE_UNLOAD: Final = "idle"             # an idle unload (§10.6.1)
QUIT: Final = "quit"                    # the engine shuts down (§10.4.7)
FRESH: Final = "fresh"                  # a host older than a canary allows (§10.9.7)
INCIDENT: Final = "incident"            # the incident procedure's step 3 (send_stop, §10.9.2)
OWNER: Final = "owner"                  # the owner's Stop it, when no other path waits on it
STOP_REASONS: Final = (SWITCH, IDLE_UNLOAD, QUIT, FRESH)

# §10.5.6's host states.
STARTING: Final = "starting"
READY: Final = "ready"                  # alive, no CUDA context yet
LOADING: Final = "loading"
IDLE: Final = "idle"
BUSY: Final = "busy"
DRAINING: Final = "draining"
HUNG: Final = "hung"
STUCK: Final = "stuck"
HOST_STATES: Final = (STARTING, READY, LOADING, IDLE, BUSY, DRAINING, HUNG, STUCK)

# §10.4.2 step 4's notice (alert `host_hung`, §10.10.7) and its two choices (§18's actions).
NOTICE_HOST_HUNG: Final = "host_hung"
KEEP_WAITING: Final = "keep_waiting"
STOP_HUNG: Final = "stop_hung"
KEEP_WAITING_LABEL: Final = "Keep waiting"
STOP_LABEL: Final = "Stop it (may need a WSL restart, which you run)"
STOP_LABEL_NO_GPU: Final = "Stop it (it hasn't used the GPU)"

# What ``on_hung`` hears: an episode starts, the owner keeps waiting, and how it ends.
HUNG_STARTED: Final = "hung"
HUNG_KEEP_WAITING: Final = "keep_waiting"
HUNG_RECOVERED: Final = "recovered_by_itself"
HUNG_STOPPED: Final = "stopped_by_owner"
HUNG_STUCK: Final = "stuck"
HUNG_EXITED: Final = "exited"

HOST_LABELS: Final[Mapping[str, str]] = {"chatterbox": "Chatterbox", "nq": "NQ"}


# ---------------------------------------------------------------------------
# Pure helpers
# ---------------------------------------------------------------------------

def teardown_timeout_s(expected_s: float | None = None, *, scale: float = 1.0) -> float:
    """§10.4.1's teardown timeout (``shutdown`` sent -> the process exited):
    ``clamp(3 × expected_s, 60 s, 300 s)``, the floor and the cap scaled like every GPU-safety
    timer (§9.6.5). ``expected_s`` is the bound the host reported in ``ready`` (``shutdown_s``,
    §8.11.2; a fake host's is already scaled), else the default 120 s."""
    limit = TEARDOWN_LIMIT
    default = limit.default_expected_s if limit.default_expected_s is not None else 120.0
    floor, cap = limit.floor_s * scale, limit.max_hold_s * scale
    expected = default * scale if expected_s is None else float(expected_s)
    return min(max(3.0 * expected, floor), cap)


def host_label(host: str) -> str:
    return HOST_LABELS.get(host, host)


def _stat_state(text: str) -> str | None:
    """The state field of a ``/proc/<pid>/stat`` line (the field after ``(comm)``)."""
    close = text.rfind(")")
    if close < 0:
        return None
    fields = text[close + 1:].split()
    return fields[0] if fields else None


def process_state(pid: int, proc_root: Path = ls.PROC) -> str | None:
    """The process's state (``R``, ``S``, ``D``, ``Z``...), or None when it is gone. Only reads
    ``/proc`` (§1.8.10)."""
    try:
        text = (proc_root / str(pid) / "stat").read_text(errors="replace")
    except OSError:
        return None
    return _stat_state(text)


def process_alive(pid: int, proc_root: Path = ls.PROC) -> bool:
    state = process_state(pid, proc_root)
    return state is not None and state not in ("Z", "X")


def thread_evidence(pid: int, proc_root: Path = ls.PROC) -> list[dict[str, Any]]:
    """§10.4.2 step 3: each thread's state and wait channel, from ``/proc/<pid>/task/*/stat`` and
    ``/proc/<pid>/task/*/wchan``. Empty when the process is gone."""
    base = proc_root / str(pid) / "task"
    try:
        tids = sorted(int(name) for name in os.listdir(base) if name.isdigit())
    except OSError:
        return []
    out: list[dict[str, Any]] = []
    for tid in tids:
        task = base / str(tid)
        try:
            state = _stat_state(task.joinpath("stat").read_text(errors="replace"))
        except OSError:
            continue
        try:
            wchan: str | None = task.joinpath("wchan").read_text(errors="replace").strip() or None
        except OSError:
            wchan = None
        out.append({"tid": tid, "state": state, "wchan": wchan})
    return out


def _signal_name(returncode: int | None) -> str | None:
    if returncode is None or returncode >= 0:
        return None
    try:
        return signal.Signals(-returncode).name
    except ValueError:
        return f"signal {-returncode}"


def _exit_text(returncode: int | None) -> str:
    if returncode is None:
        return "unknown"
    try:
        return P.describe_exit(returncode)
    except Exception:  # noqa: BLE001 - only words for a log line
        return f"exit {returncode}"


def _retrieve(task: asyncio.Future[Any]) -> None:
    """Mark a background task's outcome as seen (its errors are logged where they matter)."""
    if not task.cancelled():
        task.exception()


def _int_mb(value: Any) -> int | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        return None
    return max(0, int(round(value)))


# ---------------------------------------------------------------------------
# What the pool reports
# ---------------------------------------------------------------------------

class PoolError(Exception):
    """The pool can't do what was asked. ``code``: ``wedged``, ``stuck_host``, ``settle_failed``,
    ``hung``, ``closing``, ``unknown_host``, ``not_hung``, ``conflict`` (Tier 2 before a probe, or
    a second Stop it), ``not_built``, ``host_unavailable``, or the client's code (§8.12.2) when a
    host didn't start."""

    def __init__(self, code: str, message: str, *, host: str | None = None,
                 details: Mapping[str, Any] | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.host = host
        self.details: dict[str, Any] = dict(details or {})


@dataclass
class HungHost:
    """One hung episode of a host (§10.4.2): what the notice, the ``hung`` incident record and the
    owner's choices need. ``phase`` is the clock that expired (the client's ``section``, ``send``,
    ``cancel``, ``start`` or ``shutdown``; ``command`` for the arbiter's timeout; ``teardown`` for
    the pool's). ``bound_s`` is one "Keep waiting" period. ``used_gpu``: a GPU command was sent
    to this process, so stopping it may need a WSL restart."""
    host: str
    pid: int | None
    phase: str
    since: float                         # wall clock: when it was marked hung
    bound_s: float
    cmd: str | None = None
    req_id: str | None = None
    used_gpu: bool = True
    in_section: bool = False
    threads: list[dict[str, Any]] = field(default_factory=list)
    stderr: list[str] = field(default_factory=list)
    stacks_dumped: bool = False
    waits: int = 0                       # "Keep waiting" choices so far
    notices: int = 0
    stopping: bool = False               # the owner chose Stop it
    ended: str | None = None

    def as_record(self) -> dict[str, Any]:
        return {"host": self.host, "pid": self.pid, "phase": self.phase, "cmd": self.cmd,
                "req_id": self.req_id, "since": ls.instant(self.since),
                "bound_s": round(self.bound_s, 3), "used_gpu": self.used_gpu,
                "in_section": self.in_section, "threads": [dict(t) for t in self.threads],
                "stderr": list(self.stderr), "stacks_dumped": self.stacks_dumped,
                "waits": self.waits, "stopping": self.stopping, "ended": self.ended}


def hung_notice(hung: HungHost, *, now: float | None = None) -> dict[str, Any]:
    """§10.4.2 step 4: "The <engine> host hasn't answered for <n> min. [Keep waiting] [Stop it
    (may need a WSL restart, which you run)]"; for a host that never used the GPU the second
    button says "Stop it (it hasn't used the GPU)". The alert key is §10.10.7's
    ``host_hung:<host key>:<YYYYMMDD-HHMMSSZ>``."""
    now = time.time() if now is None else now
    waited = hung.bound_s + max(0.0, now - hung.since)
    minutes = max(1, int(round(waited / 60.0)))
    stamp = time.strftime("%Y%m%d-%H%M%SZ", time.gmtime(hung.since))
    return {"level": "error", "code": NOTICE_HOST_HUNG,
            "alert_key": f"{NOTICE_HOST_HUNG}:{hung.host}:{stamp}",
            "host": hung.host, "pid": hung.pid,
            "message": f"The {host_label(hung.host)} host hasn't answered for {minutes} min.",
            "actions": [{"action": KEEP_WAITING, "label": KEEP_WAITING_LABEL, "default": True},
                        {"action": STOP_HUNG,
                         "label": STOP_LABEL if hung.used_gpu else STOP_LABEL_NO_GPU,
                         "danger": True}]}


@dataclass(frozen=True)
class HostGone:
    """A host gone outside the arbiter's own sections: the incident procedure's input (§10.9.2).
    ``kind`` is ``host_died`` (an idle host exited by itself, ``in_section`` False: the procedure
    takes the lease) or ``stopped_by_owner`` (the owner's Stop it; the pool holds the lease
    through the host's OFD until ``on_incident`` returns, then releases it)."""
    kind: str
    host: str
    pid: int | None
    returncode: int | None
    exit: str
    signal: str | None
    stderr: tuple[str, ...]
    cuda_initialized: bool
    in_section: bool
    detected_at: float
    cmd: str | None = None
    req_id: str | None = None


# ---------------------------------------------------------------------------
# One host
# ---------------------------------------------------------------------------

class _LeaseFdHandle:
    """The client's ``LeaseHandle``: the OFD of the process being spawned, -1 when none is open
    (the client then refuses to start one: no host ever starts on a stale OFD)."""

    def __init__(self) -> None:
        self.current: int | None = None

    @property
    def fd(self) -> int:
        return -1 if self.current is None else self.current


class PoolHostClient:
    """The arbiter's ``HostClient`` for one host process (one spawn of ``host``). ``fd`` is the
    engine's OFD for that process; a client of a process that has gone sends nothing."""

    def __init__(self, pool: HostPool, host: str, gen: int, fd: int) -> None:
        self._pool = pool
        self.host = host
        self.gen = gen
        self.fd = fd

    async def send(self, req_id: str, command: Mapping[str, Any]) -> arb.Outcome:
        """Send one command and return its terminal event's ``Outcome``; ``exit`` when the host
        process ended first. After a ``hung`` it waits for the late answer, with no limit."""
        return await self._pool._send(self, req_id, command)

    def cancel(self, req_id: str) -> None:
        """Send ``cancel`` for ``req_id`` (§10.4.3); the command's ``send`` then ends."""
        self._pool._cancel(self, req_id)

    def __repr__(self) -> str:
        return f"PoolHostClient(host={self.host!r}, gen={self.gen}, fd={self.fd})"


@dataclass(eq=False)
class _Host:
    key: str
    client: wc.WorkerClient
    handle: _LeaseFdHandle
    gen: int = 0
    fd: int | None = None                 # the engine's OFD for the live or unreaped process
    pid: int | None = None
    proxy: PoolHostClient | None = None
    started_at: float | None = None       # wall clock: ready
    ready_mono: float = 0.0
    last_used: float = 0.0                # monotonic: the last GPU command's end, or a claim
    recheck_at: float = 0.0               # monotonic: an idle host that couldn't go yet
    last_load_at: float | None = None     # monotonic
    model_used: dict[str, float] = field(default_factory=dict)
    context: bool = False                 # a load ended `done` on this process
    used_gpu: bool = False                # a GPU command was sent to this process
    reserved_mb: int | None = None
    rss_mb: float | None = None
    inflight: dict[str, tuple[str, str | None]] = field(default_factory=dict)  # req_id -> cmd, model
    stopping: str | None = None           # why the pool (or the procedure) is stopping it
    owner_stop: bool = False              # the owner's Stop it ended (or is ending) it
    owner_took: bool = False              # Stop it took the lease itself: released at the reap
    hung: HungHost | None = None
    stuck: bool = False
    unreaped: bool = False                # it exited and nobody has reaped it yet
    ended: str | None = None              # how the last process ended: died | stopped
    reported_gen: int = 0                 # a send already gave the arbiter this process's end
    watcher: asyncio.Task[None] | None = None
    idle_wait: ls.LeaseWait | None = None
    renotice: asyncio.TimerHandle | None = None
    stuck_evt: asyncio.Event = field(default_factory=asyncio.Event)
    stderr_lines: collections.deque[str] = field(
        default_factory=lambda: collections.deque(maxlen=STDERR_KEEP))   # this process's stderr

    @property
    def alive(self) -> bool:
        """A process is running (or has exited and its client hasn't finished with it)."""
        return self.client.pid is not None


# ---------------------------------------------------------------------------
# The pool
# ---------------------------------------------------------------------------

class HostPool:
    """VoxPop's GPU hosts under Tier 1 (§10.6.1). See the module docstring.

    Hooks (all optional, all called on the event loop):

    * ``settle(planned_stop)``: §10.9.5's settle for a planned teardown (``incidents.VramSettle``
      over the device), awaited with the lease held (purpose ``settle``). Without one the lease
      is released at the reap.
    * ``wanted(host)``: the GPU lane has queued work for ``host`` (the arbiter's ``waiting()``);
      an idle host it wants is never unloaded. An error counts as wanted.
    * ``leftovers()``: pids of VoxPop hosts left by an earlier run that are finishing (§10.4.8);
      they occupy the Tier 1 slot until they exit.
    * ``on_change()``: the hosts changed by themselves (an idle unload, an exit): the arbiter's
      ``poke``.
    * ``on_notice(notice)``: §10.4.2's ``host_hung`` notice.
    * ``on_hung(event)``: a hung episode's start and end (``state``: ``hung``, ``keep_waiting``,
      ``recovered_by_itself``, ``stopped_by_owner``, ``stuck``, ``exited``), for the ``hung``
      incident record.
    * ``on_incident(gone)``: a host gone outside the arbiter's sections (:class:`HostGone`), for
      ``IncidentProcedure.handle``; awaited when it returns an awaitable.
    * ``on_wedge(kind, host, detail, settle)``: ``stuck_host`` or ``settle_failed`` (§10.9.6):
      ``IncidentProcedure.wedge``. The lease stays held.
    * ``on_section(record)``: one record per teardown section, for the lease log (§10.10.4).
    """

    def __init__(self, paths: Paths, *, lease: ls.LeaseClient, fake: bool,
                 log_line: Callable[[str], None] | None = None,
                 clock: Clock | None = None, scale: float | None = None,
                 idle_unload_s: float = IDLE_UNLOAD_S,
                 settle: Callable[[inc.PlannedStop], Awaitable[inc.SettleResult]] | None = None,
                 wanted: Callable[[str], bool] | None = None,
                 leftovers: Callable[[], Iterable[int]] | None = None,
                 on_change: Callable[[], None] | None = None,
                 on_notice: Callable[[dict[str, Any]], None] | None = None,
                 on_hung: Callable[[dict[str, Any]], None] | None = None,
                 on_incident: Callable[[HostGone], Awaitable[None] | None] | None = None,
                 on_wedge: Callable[[str, str | None, dict[str, Any],
                                     inc.SettleResult | None], None] | None = None,
                 on_section: Callable[[dict[str, Any]], None] | None = None,
                 client_factory: Callable[[str, wc.LeaseHandle], wc.WorkerClient] | None = None,
                 proc_root: Path = ls.PROC) -> None:
        if scale is None:
            try:
                scale = fake_device.time_scale() if fake else 1.0
            except ValueError:
                scale = 1.0
        if not (isinstance(scale, (int, float)) and 0 < scale <= 1):
            raise ValueError(f"scale must satisfy 0 < scale <= 1, got {scale!r}")
        self.paths = paths
        self.fake = bool(fake)
        self.scale = float(scale)
        self._lease = lease
        self._clock: Clock = clock or SystemClock()
        self._log_line = log_line or (lambda line: log.info("%s", line))
        self._settle = settle
        self._wanted = wanted
        self._leftovers = leftovers
        self._on_change = on_change
        self._on_notice = on_notice
        self._on_hung = on_hung
        self._on_incident = on_incident
        self._on_wedge = on_wedge
        self._on_section = on_section
        self._factory = client_factory
        self._proc_root = proc_root
        self._idle_s = 0.0
        self._idle_wake = asyncio.Event()
        self.set_idle_unload_s(idle_unload_s)

        self._hosts: dict[str, _Host] = {}
        self._lock = asyncio.Lock()           # spawns and teardowns, one at a time
        self._retired: list[int] = []         # OFDs to close once the lease isn't held through them
        self._wedged: str | None = None
        self._closing = False
        self._closing_evt = asyncio.Event()
        self._idle_task: asyncio.Task[None] | None = None
        self._cpu: wc.WorkerClient | None = None
        self._sections = itertools.count(1)
        self._stops = itertools.count(1)

    # -- settings ----------------------------------------------------------------------------

    @property
    def idle_unload_s(self) -> float:
        """The idle unload's span in seconds, scaled (§9.6.5)."""
        return self._idle_s

    def set_idle_unload_s(self, seconds: float) -> None:
        """Apply the ``idle_unload_s`` setting (unscaled seconds)."""
        if isinstance(seconds, bool) or not isinstance(seconds, (int, float)) or not seconds > 0:
            raise ValueError(f"idle_unload_s must be a positive number of seconds, not {seconds!r}")
        self._idle_s = float(seconds) * self.scale
        self._idle_wake.set()

    def teardown_timeout(self, host: str) -> float:
        """§10.4.1's teardown timeout for ``host``'s live process."""
        entry = self._hosts.get(host)
        return self._teardown_timeout(entry) if entry is not None else \
            teardown_timeout_s(None, scale=self.scale)

    # -- the arbiter's HostPool ----------------------------------------------------------------

    def current(self) -> str | None:
        """The GPU host alive now (Tier 1: at most one), or None."""
        return next((e.key for e in self._hosts.values() if e.alive), None)

    def models(self, host: str) -> frozenset[str] | None:
        """The models ``host`` has loaded, or None when it isn't alive."""
        entry = self._hosts.get(host)
        if entry is None or not entry.alive:
            return None
        return frozenset(entry.client.loaded)

    def last_load_at(self, host: str) -> float | None:
        """Monotonic time (the pool's clock, shared with the arbiter) of ``host``'s last load."""
        entry = self._hosts.get(host)
        return None if entry is None or not entry.alive else entry.last_load_at

    def has_context(self, host: str) -> bool:
        """Has ``host``'s process created its CUDA context (a load done)?"""
        entry = self._hosts.get(host)
        return entry is not None and entry.alive and entry.context

    def vram_mb(self) -> int:
        """VRAM of VoxPop's live hosts with a context (the guard's ``voxpop_mb``, §10.7.2)."""
        return sum(self.host_vram(key) or 0 for key in self._hosts)

    def host_vram(self, host: str) -> int | None:
        """A live host's VRAM (§10.7.2): its reservation as it reports it (or its models'
        figures) plus its CUDA context (600 MiB until measured); 0 without a context, None when
        it isn't alive."""
        entry = self._hosts.get(host)
        if entry is None or not entry.alive:
            return None
        if not (entry.context or entry.used_gpu):
            return 0
        reserved = entry.reserved_mb
        if reserved is None:
            reserved = sum(_int_mb(v.get("vram_mb")) or 0 for v in entry.client.loaded.values())
        return adm.host_vram_mb(reserved)

    def idle_models(self, host: str, exclude: Iterable[str] = ()) -> Sequence[adm.IdleModel]:
        """``host``'s loaded models that no command uses, ``exclude`` left out, least recently
        used first."""
        entry = self._hosts.get(host)
        if entry is None or not entry.alive:
            return ()
        busy = {model for _, model in entry.inflight.values() if model}
        skip = set(exclude) | busy
        out = [adm.IdleModel(key, _int_mb(info.get("vram_mb")) or 0,
                             entry.model_used.get(key, entry.ready_mono))
               for key, info in entry.client.loaded.items() if key not in skip]
        return tuple(sorted(out, key=lambda m: (m.last_used, m.key)))

    async def ensure_ready(self, host: str) -> PoolHostClient:
        """``host`` alive and ready (§10.6.1). Under Tier 1 any other live host is torn down
        first (§10.3.5), and an earlier run's host still finishing is waited for (§10.4.8). The
        spawn itself holds no lease. Raises :class:`PoolError`."""
        entry = self._entry(host)
        self._refuse_if_unusable(host)
        entry.last_used = self._now()          # a claim counts as use for the idle unload
        self._withdraw_idle(entry)
        async with self._lock:
            self._refuse_if_unusable(host)
            self._reap_dead()
            for other in [e for e in self._hosts.values() if e is not entry and e.alive]:
                log.info("Switching the GPU from the %s host to the %s host (Tier 1): tearing "
                         "the %s host down first.", other.key, host, other.key)
                if await self._teardown(other, SWITCH) != "done" or other.alive:
                    self._refuse_if_unusable(host)
                    raise PoolError("host_unavailable", f"The {other.key} host didn't stop, so "
                                    f"the {host} host can't start (Tier 1).", host=host)
            await self._wait_leftovers()
            self._refuse_if_unusable(host)
            if entry.hung is not None:
                raise PoolError("hung", f"The {host} host is hung.", host=host)
            if entry.alive and (entry.stopping is not None or entry.client.state == "stopping"):
                # A doomed process (a fatal error) exits by itself; it is reaped before a new one.
                await self._exited_within(entry, self._teardown_timeout(entry))
                if entry.alive:
                    raise PoolError("host_unavailable", f"The {host} host is still stopping.",
                                    host=host)
                self._reaped(entry)
            if not entry.alive:
                await self._spawn(entry)
            elif entry.proxy is None:
                await self._finish_start(entry)     # a start a cancelled call left running
            entry.last_used = self._now()
            assert entry.proxy is not None
            return entry.proxy

    # -- the incident procedure's HostsPort -----------------------------------------------------

    def gpu_hosts(self) -> Sequence[str]:
        """Every GPU host alive, or exited and not yet reaped (the pool still has its OFD)."""
        return [e.key for e in self._hosts.values() if e.alive or e.unreaped or e.fd is not None]

    async def send_stop(self, host: str) -> bool:
        """Start a live host's teardown (``shutdown``) under the caller's hold; never takes the
        lease. False when it is already dead."""
        entry = self._hosts.get(host)
        if entry is None or not entry.alive:
            return False
        if entry.stopping is None:
            entry.stopping = INCIDENT
        if entry.hung is not None or entry.client.state == "hung":
            log.warning("The %s host is hung: nothing can be sent to it. It is reaped when it "
                        "answers or you stop it.", host)
            return True
        task = asyncio.ensure_future(entry.client.stop())
        task.add_done_callback(_retrieve)
        self._changed()
        return True

    async def reap(self, host: str) -> inc.HostReaped:
        """Wait for ``host``'s exit: within the teardown timeout, else it is stuck (state ``D``)
        or hung, and then waits for it to answer or for the owner's Stop it. Never takes the
        lease and never signals."""
        entry = self._hosts.get(host)
        if entry is None:
            return inc.HostReaped(host)
        pid = entry.pid
        if entry.alive:
            result = await self._await_exit(entry, self._teardown_timeout(entry),
                                            phase="teardown", cmd="shutdown", wait_hung=True)
            if result == "stuck":
                return inc.HostReaped(host, stuck=True, detail={
                    "pid": pid, "state": STATE_D, "threads": thread_evidence(pid or 0,
                                                                            self._proc_root)})
            if result == "closing":
                return inc.HostReaped(host, stuck=True, detail={"pid": pid,
                                                                "left_running": True})
        rc = entry.client.returncode
        detail = {"pid": pid, "returncode": rc, "exit": _exit_text(rc),
                  "signal": _signal_name(rc), "stopped_by_owner": entry.owner_stop}
        self._reaped(entry)
        return inc.HostReaped(host, detail=detail)

    # -- hung hosts (§10.4.2) ---------------------------------------------------------------------

    def mark_hung(self, flight: arb.InFlight) -> None:
        """The arbiter's ``on_hung``: a command passed its timeout. SIGUSR1 (unless the client
        has sent it for this episode), the evidence and the notice; nothing else."""
        entry = self._hosts.get(flight.host)
        if entry is None or not entry.alive:
            return
        self._mark_hung(entry, phase="command", bound_s=flight.timeout_s, cmd=flight.cmd,
                        req_id=flight.req_id, in_section=flight.cmd in P.LEASED_COMMANDS)

    def hung(self, host: str) -> HungHost | None:
        entry = self._hosts.get(host)
        return None if entry is None else entry.hung

    def hung_evidence(self, host: str) -> dict[str, Any] | None:
        """The hung episode's record with fresh evidence: the threads re-read and the stderr tail
        as it is now (the stacks SIGUSR1 asked for arrive after the signal)."""
        entry = self._hosts.get(host)
        if entry is None or entry.hung is None:
            return None
        hung = entry.hung
        if hung.pid is not None:
            hung.threads = thread_evidence(hung.pid, self._proc_root) or hung.threads
        hung.stderr = list(entry.client.stderr_tail)
        return hung.as_record()

    def keep_waiting(self, host: str) -> HungHost:
        """The owner's Keep waiting: one more timeout period, then the notice again if the host
        still hasn't answered. Nothing is sent; can be repeated."""
        entry = self._entry(host)
        hung = entry.hung
        if hung is None:
            raise PoolError("not_hung", f"The {host} host isn't hung.", host=host)
        hung.waits += 1
        self._cancel_renotice(entry)
        loop = asyncio.get_running_loop()
        entry.renotice = loop.call_later(hung.bound_s, self._renotice, entry, hung)
        self._hung_event(hung, HUNG_KEEP_WAITING)
        return hung

    async def stop_hung(self, host: str) -> str:
        """The owner's Stop it (§10.4.2 step 7), and only that: the lease on the host's OFD if
        VoxPop doesn't hold it, SIGTERM, the teardown timeout, SIGKILL, 10 s. Returns ``gone``
        (a ``stopped_by_owner`` device incident: through the arbiter's ``exit`` outcome for a
        command in flight, else ``on_incident`` with the lease held) or ``stuck`` (the GPU is
        wedged and the lease kept)."""
        entry = self._entry(host)
        hung = entry.hung
        if hung is None or not entry.alive:
            raise PoolError("not_hung", f"The {host} host isn't hung.", host=host)
        if hung.stopping:
            raise PoolError("conflict", f"The {host} host is already being stopped.", host=host)
        hung.stopping = True
        entry.owner_stop = True
        self._cancel_renotice(entry)
        took = False
        fd = entry.fd
        section = self._lease.section
        if section is None and fd is not None:
            took = await self._take(entry, PURPOSE_TEARDOWN) is not None
            if entry.hung is not hung or not entry.alive:    # it answered while we waited
                entry.owner_stop = False
                if took:
                    self._release(entry, fd)
                raise PoolError("not_hung", f"The {host} host answered; it wasn't stopped.",
                                host=host)
        elif section is not None and section.fd == fd:
            self._set_purpose(PURPOSE_TEARDOWN)
        elif section is not None:
            log.warning("Stopping the %s host while VoxPop holds the GPU lease through another "
                        "OFD (%s); its drain waits for it.", host, section.host)
        entry.owner_took = took                 # released once the host is reaped
        # Who carries on once it is gone, decided before the kill: the command's send (an `exit`
        # for the arbiter's incident hook), the pool's teardown or the procedure's reap, or this.
        carried = bool(entry.inflight) or entry.stopping is not None
        if not carried:
            entry.stopping = OWNER
        gone = await self._owner_kill(entry)
        if not gone:
            entry.stuck = True
            entry.stuck_evt.set()
            self._end_hung(entry, HUNG_STUCK)
            self._wedge(inc.STUCK_HOST, host, {"pid": entry.pid, "reason": "stop_hung",
                                               "threads": thread_evidence(entry.pid or 0,
                                                                          self._proc_root)})
            return "stuck"
        self._end_hung(entry, HUNG_STOPPED)
        if carried:
            return "gone"
        entry.unreaped = True
        # The hold Stop it took lasts until the memory has settled (§10.4.2 step 7): the
        # incident procedure's reap (§10.9.2 step 3) must not release it, so it is released here
        # once the procedure's hook has returned (arbiter-hosts errata).
        held_fd = fd if entry.owner_took else None
        entry.owner_took = False
        await self._call_incident(self._gone(entry, inc.STOPPED_BY_OWNER, in_section=True,
                                             cmd=hung.cmd, req_id=hung.req_id))
        if self._wedged is None:
            if held_fd is not None:
                self._release(entry, held_fd)
            self._reaped(entry)
        return "gone"

    # -- tiers (§10.6) ------------------------------------------------------------------------

    def tier(self) -> dict[str, Any]:
        """The GPU status's ``tier`` (§10.5.6): Tier 1, no pair records (M0)."""
        return {"mode": TIER1, "pairs": []}

    def residency_probe_passed(self) -> bool:
        """Whether a host pair has passed the residency probe (§10.6.2): never in M0, so
        ``keep_models_loaded`` stays refused (``settings.update_settings``)."""
        return False

    def enable_tier2(self, pairs: Iterable[Mapping[str, Any]] = ()) -> None:
        """Tier 2 (§10.6.2) is refused: ``conflict`` before any pair has passed the probe, and
        ``not_built`` after (it arrives with the probe, M4)."""
        if not any(p.get("state") == PAIR_MONITORED for p in pairs):
            raise PoolError("conflict", "Keeping models loaded between jobs needs a pair of host "
                                        "environments that has passed the residency probe; none "
                                        "has, so VoxPop keeps one GPU host at a time.")
        raise PoolError("not_built", "Keeping models loaded between jobs arrives with the "
                                     "residency probe (M4); VoxPop keeps one GPU host at a time.")

    # -- status ----------------------------------------------------------------------------------

    def status(self) -> list[dict[str, Any]]:
        """The GPU status's ``hosts`` (§10.5.6), with an earlier run's finishing hosts."""
        out = [self._host_status(e) for e in self._hosts.values()
               if e.alive or e.unreaped or e.stuck]
        for pid in self._live_leftovers():
            out.append({"host": None, "pid": pid, "state": DRAINING, "cuda_context": None,
                        "models": [], "vram_mb": None, "rss_mb": None, "loaded_at": None,
                        "idle_unload_at": None, "earlier_run": True,
                        "message": f"A VoxPop host from an earlier run (pid {pid}) is finishing"})
        return out

    def host_state(self, host: str) -> str | None:
        entry = self._hosts.get(host)
        if entry is None or not (entry.alive or entry.stuck):
            return None
        return self._state(entry)

    def idle_unload_at(self, host: str) -> float | None:
        """Wall-clock time when ``host`` would be unloaded if nothing uses it, or None."""
        entry = self._hosts.get(host)
        if entry is None or not entry.alive or entry.hung is not None or entry.stuck \
                or entry.stopping is not None:
            return None
        return self._wall(max(entry.last_used + self._idle_s, entry.recheck_at))

    def host_info(self, host: str) -> dict[str, Any] | None:
        """What the incident wiring needs about ``host``'s process (§10.9.1)."""
        entry = self._hosts.get(host)
        if entry is None:
            return None
        return {"host": host, "pid": entry.pid if entry.alive or entry.unreaped else None,
                "gen": entry.gen, "fd": entry.fd, "cuda_initialized": entry.used_gpu or entry.context,
                "context": entry.context, "stderr": self._stderr(entry),
                "returncode": entry.client.returncode, "owner_stop": entry.owner_stop}

    def client(self, host: str) -> wc.WorkerClient:
        """The one ``WorkerClient`` for ``host`` (§8.13)."""
        return self._entry(host).client

    @property
    def wedged(self) -> str | None:
        return self._wedged

    def poke(self) -> None:
        """Look at the idle hosts again (the lane's queue changed)."""
        self._idle_wake.set()

    def close_released_fds(self) -> None:
        """Close the OFDs of reaped hosts that a section was still holding the lease through
        (§10.3.6: after releasing, the engine closes its fd). The arbiter's wiring calls it after
        releasing a section whose host died; the next ``ensure_ready`` does it anyway."""
        self._close_retired()

    def set_wedged(self, kind: str) -> None:
        """The GPU was declared wedged elsewhere (the incident procedure, §10.9.6): no GPU host
        starts again in this engine's life, and nothing the pool holds is released."""
        if self._wedged is None:
            self._wedged = kind
            log.error("The GPU is wedged (%s): no GPU host starts again.", kind)
            self._changed()

    async def ensure_fresh(self, host: str, since: float) -> None:
        """``ArbiterCanary``'s ``fresh(host, since)`` (§10.9.7): the canary runs in a host
        started after ``since`` (wall clock), so a live host started before it is torn down
        first, as a teardown section. Raises :class:`PoolError`."""
        async with self._lock:
            for entry in [e for e in self._hosts.values() if e.alive]:
                if entry.started_at is not None and entry.started_at >= since \
                        and entry.proxy is not None:
                    continue
                log.info("The %s host started before the incident: tearing it down so the "
                         "test line runs in a fresh host.", entry.key)
                if await self._teardown(entry, FRESH) != "done" or entry.alive:
                    raise PoolError("host_unavailable", f"The {entry.key} host didn't stop, so "
                                    f"the test line can't run in a fresh {host} host.", host=host)

    def cpu_nq(self) -> wc.WorkerClient:
        """The CPU NQ worker's client (§16): outside Tier 1 and the arbiter, never a lease fd; it
        runs beside any GPU host (§10.6.1)."""
        if self._cpu is None:
            self._cpu = wc.WorkerClient(self.paths, host=wc.NQ_HOST, fake=self.fake, device="cpu",
                                        log=self._log_line, lease=None)
        return self._cpu

    async def unload_idle(self) -> list[str]:
        """§6's "unload idle models now" (``POST /api/v1/gpu/unload``): every host that nothing
        uses is torn down at once, as §10.6.1's idle unload without its wait. A busy host, one
        the lane has queued work for, or one in a section or a lease wait is never touched.
        Returns the hosts torn down."""
        done: list[str] = []
        for entry in list(self._hosts.values()):
            if entry.proxy is None or not self._idle_ready(entry):
                continue
            async with self._lock:
                if not self._idle_ready(entry, locked=True):
                    continue
                log.info("Unloading the idle %s host now (the owner asked).", entry.key)
                try:
                    result = await self._teardown(entry, IDLE_UNLOAD, cancellable=True)
                except PoolError as exc:
                    log.error("Unloading the idle %s host failed: %s", entry.key, exc)
                    continue
            if result == "done":
                done.append(entry.key)
        if done:
            self._changed()
        return done

    async def close(self) -> list[dict[str, Any]]:
        """Quit (§10.4.7): every host torn down under the lease, one at a time. A hung host, or
        one that hangs in its teardown, is left running and never killed: the list returned is
        ``VP_EXIT``'s ``left_running``."""
        self._closing = True
        self._closing_evt.set()
        for entry in self._hosts.values():
            self._withdraw_idle(entry)          # an idle unload still waiting for the lease
            self._cancel_renotice(entry)
        self._idle_wake.set()
        task, self._idle_task = self._idle_task, None
        if task is not None and not task.done():
            # An idle teardown already under way finishes its section (a hang ends at once:
            # quit leaves it running); the loop then ends.
            await asyncio.shield(task)
        left: list[dict[str, Any]] = []
        async with self._lock:
            for entry in list(self._hosts.values()):
                if not entry.alive:
                    if entry.fd is not None:
                        self._reaped(entry)
                    continue
                if entry.hung is not None or entry.stuck:
                    left.append({"host": entry.key, "pid": entry.pid})
                    continue
                try:
                    result = await self._teardown(entry, QUIT, wait_hung=False)
                except PoolError as exc:
                    log.error("The %s host couldn't be stopped at quit: %s", entry.key, exc)
                    left.append({"host": entry.key, "pid": entry.pid})
                    continue
                if result != "done":
                    left.append({"host": entry.key, "pid": entry.pid})
        if self._cpu is not None and self._cpu.pid is not None:
            try:
                await self._cpu.stop()
            except wc.WorkerError as exc:
                log.warning("The CPU NQ worker didn't stop: %s", exc)
                left.append({"host": wc.NQ_HOST, "pid": self._cpu.pid, "device": "cpu"})
        for entry in self._hosts.values():
            if entry.watcher is not None and not entry.watcher.done() and not entry.alive:
                entry.watcher.cancel()
        self._close_retired()
        if left:
            log.warning("Left running at quit (never killed): %s", left)
        return left

    # -- internals: entries -----------------------------------------------------------------------

    def _entry(self, host: str) -> _Host:
        entry = self._hosts.get(host)
        if entry is not None:
            return entry
        if host not in registry.HOSTS:
            raise PoolError("unknown_host", f"Unknown host {host!r}; hosts: "
                                            f"{sorted(registry.HOSTS)}.", host=host)
        handle = _LeaseFdHandle()
        if self._factory is not None:
            client = self._factory(host, handle)
        else:
            client = wc.WorkerClient(self.paths, host=host, fake=self.fake, device="cuda",
                                     log=lambda line: self._host_log(host, line), lease=handle)
        entry = _Host(key=host, client=client, handle=handle)
        self._hosts[host] = entry
        return entry

    def _host_log(self, host: str, line: str) -> None:
        """The client's log sink: every line goes to the engine log, and the host's own stderr
        lines (``[<host> <pid>] ...``, §8.4) are also kept, the last 500 of this process, for an
        incident note's ``host-stderr.txt`` (§10.10.6; the client keeps only 20)."""
        entry = self._hosts.get(host)
        if entry is not None and line.startswith(f"[{host} "):
            end = line.find("] ")
            entry.stderr_lines.append(line[end + 2:] if end >= 0 else line)
        self._log_line(line)

    def _stderr(self, entry: _Host) -> list[str]:
        return list(entry.stderr_lines) or list(entry.client.stderr_tail)

    def _refuse_if_unusable(self, host: str) -> None:
        if self._wedged is not None:
            raise PoolError("wedged", "The GPU needs a WSL restart; VoxPop starts no GPU host.",
                            host=host)
        if self._closing:
            raise PoolError("closing", "The engine is shutting down.", host=host)

    def _now(self) -> float:
        return self._clock.monotonic()

    def _wall(self, mono: float) -> float:
        return self._clock.time() - (self._clock.monotonic() - mono)

    def _teardown_timeout(self, entry: _Host) -> float:
        expected: float | None = None
        info = entry.client.ready_info
        limits = info.get("limits") if isinstance(info, Mapping) else None
        value = limits.get("shutdown_s") if isinstance(limits, Mapping) else None
        if isinstance(value, (int, float)) and not isinstance(value, bool) and value > 0:
            expected = float(value)
        return teardown_timeout_s(expected, scale=self.scale)

    def _state(self, entry: _Host) -> str:
        if entry.stuck:
            return STUCK
        if entry.hung is not None:
            return HUNG
        state = entry.client.state
        if entry.stopping is not None or state == "stopping":
            return DRAINING
        if state == "starting" or entry.proxy is None:
            return STARTING
        if any(cmd == "load" for cmd, _ in entry.inflight.values()):
            return LOADING
        if entry.inflight or state == "busy":
            return BUSY
        return IDLE if entry.context else READY

    def _host_status(self, entry: _Host) -> dict[str, Any]:
        models = [{"model_key": key, "vram_mb": _int_mb(info.get("vram_mb")),
                   "last_used_at": ls.instant(self._wall(entry.model_used[key]))
                   if key in entry.model_used else None}
                  for key, info in sorted(entry.client.loaded.items())]
        unload_at = self.idle_unload_at(entry.key)
        return {"host": entry.key, "pid": entry.pid if entry.alive or entry.stuck else None,
                "state": self._state(entry) if entry.alive or entry.stuck else DRAINING,
                "cuda_context": entry.context, "models": models,
                "vram_mb": self.host_vram(entry.key), "rss_mb": entry.rss_mb,
                "loaded_at": ls.instant(entry.started_at) if entry.started_at else None,
                "idle_unload_at": ls.instant(unload_at) if unload_at is not None else None,
                "earlier_run": False}

    # -- internals: spawn and the exit watcher ---------------------------------------------------

    async def _spawn(self, entry: _Host) -> None:
        """A fresh OFD (§10.3.2), then the client's start: spawn -> ``ready``, unleased."""
        fd = self._lease.open_ofd()
        entry.gen += 1
        entry.fd = fd
        entry.handle.current = fd
        entry.pid = None
        entry.proxy = None
        entry.context = entry.used_gpu = entry.stuck = entry.owner_stop = entry.unreaped = False
        entry.owner_took = False
        entry.stopping = entry.ended = None
        entry.reserved_mb = entry.rss_mb = None
        entry.last_load_at = None
        entry.model_used.clear()
        entry.inflight.clear()
        entry.stderr_lines.clear()
        entry.stuck_evt = asyncio.Event()
        await self._finish_start(entry)

    async def _finish_start(self, entry: _Host) -> None:
        fd = entry.fd
        assert fd is not None
        try:
            await entry.client.start()
        except wc.WorkerError as exc:
            if entry.client.state == "hung":     # a start that ignored the drain request
                entry.pid = entry.client.pid
                self._watch(entry)
                self._mark_hung(entry, phase="start", bound_s=float(exc.details.get("bound_s")
                                                                    or 0.0), in_section=False)
                raise PoolError("hung", f"The {entry.key} host didn't start and is hung.",
                                host=entry.key, details=exc.details) from exc
            log.error("The %s host didn't start: %s: %s", entry.key, exc.code, exc.message)
            self._reaped(entry)
            raise PoolError(exc.code, exc.message, host=entry.key, details=exc.details) from exc
        except BaseException:
            if not entry.alive:
                self._reaped(entry)
            raise
        entry.pid = entry.client.pid
        entry.started_at = self._clock.time()
        entry.ready_mono = entry.last_used = self._now()
        entry.recheck_at = 0.0
        entry.proxy = PoolHostClient(self, entry.key, entry.gen, fd)
        self._watch(entry)
        self._ensure_idle_task()
        log.info("The %s host is ready (pid %s, lease fd %d).", entry.key, entry.pid, fd)
        self._changed()

    def _watch(self, entry: _Host) -> None:
        task = asyncio.get_running_loop().create_task(self._watch_exit(entry, entry.gen),
                                                      name=f"vp-pool-{entry.key}-exit")
        task.add_done_callback(_retrieve)
        entry.watcher = task

    async def _watch_exit(self, entry: _Host, gen: int) -> None:
        await entry.client.wait_exit()
        if entry.gen != gen:
            return
        entry.handle.current = None             # the client can never respawn on this OFD
        rc = entry.client.returncode
        if entry.hung is not None and not entry.owner_stop:
            self._end_hung(entry, HUNG_EXITED)
        if entry.stopping is not None:
            entry.ended = "stopped"
            return                              # the teardown or the reap waiting on it goes on
        entry.unreaped = True                   # until reaped (gpu_hosts lists it)
        if entry.owner_stop:
            entry.ended = "stopped"             # Stop it, or the command's send, goes on
            self._changed()
            return
        entry.ended = "died"
        section = self._lease.section
        if entry.inflight or entry.reported_gen == gen or (section is not None
                                                           and section.fd == entry.fd):
            log.warning("The %s host (pid %s) exited during a GPU section (%s): the arbiter's "
                        "incident hook handles it.", entry.key, entry.pid, _exit_text(rc))
            self._changed()
            return
        log.warning("The %s host (pid %s) exited by itself while idle (%s).", entry.key,
                    entry.pid, _exit_text(rc))
        self._changed()
        await self._call_incident(self._gone(entry, inc.HOST_DIED, in_section=False))

    def _gone(self, entry: _Host, kind: str, *, in_section: bool, cmd: str | None = None,
              req_id: str | None = None) -> HostGone:
        rc = entry.client.returncode
        return HostGone(kind=kind, host=entry.key, pid=entry.pid, returncode=rc,
                        exit=_exit_text(rc), signal=_signal_name(rc),
                        stderr=tuple(self._stderr(entry)),
                        cuda_initialized=entry.used_gpu or entry.context, in_section=in_section,
                        detected_at=self._clock.time(), cmd=cmd, req_id=req_id)

    def _reaped(self, entry: _Host) -> None:
        """The process is gone and nobody waits on it: forget it, and close its OFD once the
        lease isn't held through it (§10.3.6)."""
        entry.unreaped = False
        entry.stopping = None
        entry.owner_stop = False
        entry.handle.current = None
        entry.proxy = None
        entry.inflight.clear()
        if entry.hung is not None:
            self._end_hung(entry, HUNG_STOPPED if entry.hung.stopping else HUNG_EXITED)
        if entry.owner_took:
            entry.owner_took = False
            if self._wedged is None:
                self._release(entry, entry.fd)
        fd, entry.fd = entry.fd, None
        if fd is not None:
            self._retired.append(fd)
        self._close_retired()

    def _reap_dead(self) -> None:
        """Forget processes that have gone and that no path is waiting on (a stop under way
        reaps its own)."""
        for entry in self._hosts.values():
            if not entry.alive and (entry.unreaped or entry.fd is not None) and not entry.stuck \
                    and entry.stopping is None:
                self._reaped(entry)
        self._close_retired()

    def _close_retired(self) -> None:
        keep: list[int] = []
        for fd in self._retired:
            section = self._lease.section
            if section is not None and section.fd == fd:
                keep.append(fd)                 # still holding the lease: closed after release
                continue
            try:
                self._lease.close_ofd(fd)
            except (OSError, ls.LeaseError) as exc:
                log.warning("Could not close the lease fd %d: %s", fd, exc)
        self._retired = keep

    async def _wait_leftovers(self) -> None:
        """§10.4.8 step 2: an earlier run's host still finishing occupies the Tier 1 slot."""
        said = False
        while True:
            pids = self._live_leftovers()
            if not pids:
                return
            if not said:
                log.info("A VoxPop host from an earlier run (pid %s) is finishing; no new host "
                         "starts until it exits.", ", ".join(map(str, pids)))
                said = True
            if self._closing:
                raise PoolError("closing", "The engine is shutting down.")
            await asyncio.sleep(LEFTOVER_POLL_S * self.scale)

    def _live_leftovers(self) -> list[int]:
        if self._leftovers is None:
            return []
        try:
            pids = list(self._leftovers())
        except Exception:  # noqa: BLE001 - unknown: the safe side waits a little
            log.exception("The earlier run's hosts couldn't be listed.")
            return []
        return [p for p in pids if isinstance(p, int) and process_alive(p, self._proc_root)]

    # -- internals: the lease ------------------------------------------------------------------

    async def _take(self, entry: _Host, purpose: str, *,
                    cancellable: bool = False) -> ls.WaitResult | None:
        """Wait for the lease through ``entry``'s OFD on a ``vp-lease`` thread (§10.3.4). None
        when the wait was withdrawn (an idle unload whose host is wanted again)."""
        fd = entry.fd
        if fd is None:
            raise PoolError("host_unavailable", f"The {entry.key} host has no lease fd.",
                            host=entry.key)
        loop = asyncio.get_running_loop()
        finished: asyncio.Future[None] = loop.create_future()

        def settle() -> None:
            if not finished.done():
                finished.set_result(None)

        def done(_: ls.LeaseWait) -> None:
            loop.call_soon_threadsafe(settle)

        wait = self._lease.start_wait(fd, host=entry.key, purpose=purpose, on_done=done)
        if cancellable:
            entry.idle_wait = wait
        try:
            await asyncio.shield(finished)
        except asyncio.CancelledError:
            wait.cancel()
            await asyncio.shield(finished)
            if wait.result(0).acquired:
                self._release(entry, fd)
            raise
        finally:
            if entry.idle_wait is wait:
                entry.idle_wait = None
        result = wait.result(0)
        return result if result.acquired else None

    def _withdraw_idle(self, entry: _Host) -> None:
        wait = entry.idle_wait
        if wait is not None:
            log.info("Work for the %s host arrived: its idle unload is withdrawn.", entry.key)
            wait.cancel()

    def _set_purpose(self, purpose: str) -> None:
        try:
            self._lease.set_purpose(purpose)
        except ls.LeaseError as exc:
            log.warning("The GPU lease's purpose couldn't be set to %s: %s", purpose, exc)

    def _release(self, entry: _Host, fd: int | None) -> float:
        section = self._lease.section
        if fd is None or section is None or section.fd != fd:
            return 0.0
        held = self._lease.release(fd)
        self._close_retired()
        return held

    # -- internals: teardown (§10.3.5) --------------------------------------------------------------

    async def _teardown(self, entry: _Host, reason: str, *, wait_hung: bool = True,
                        cancellable: bool = False) -> str:
        """One teardown section: the lease through the host's OFD (``teardown``), ``shutdown``,
        the exit within §10.4.1's teardown timeout, ``settle`` (§10.9.5) and the release.
        Returns ``done``, ``withdrawn`` (an idle unload whose host is wanted again) or
        ``left_running`` (quit: it hung). Raises ``PoolError``: ``stuck_host`` or
        ``settle_failed`` (wedged, the lease kept), ``hung`` (it was hung already)."""
        host = entry.key
        if not entry.alive:
            self._reaped(entry)
            return "done"
        if entry.hung is not None:
            raise PoolError("hung", f"The {host} host is hung; it is torn down only when it "
                                    "answers or you stop it.", host=host)
        fd = entry.fd
        record: dict[str, Any] = {
            "req_id": f"{POOL_REQ_PREFIX}teardown:{next(self._sections)}", "host": host,
            "cmd": "teardown", "reason": reason, "pid": entry.pid, "wait": None,
            "settle": None, "outcome": None, "returncode": None, "held_s": 0.0}
        took = False
        section = self._lease.section
        if section is not None and section.fd == fd:
            self._set_purpose(PURPOSE_TEARDOWN)     # the caller already holds it through this OFD
        else:
            waited = await self._take(entry, PURPOSE_TEARDOWN, cancellable=cancellable)
            if waited is None:
                record["outcome"] = "withdrawn"
                self._section_record(record)
                return "withdrawn"
            record["wait"] = {"wait_s": waited.wait_s, "yield_s": waited.yield_s,
                              "attempts": waited.attempts}
            took = True
        entry.stopping = reason
        self._changed()
        host_mb = self.host_vram(host)
        sent_at = self._clock.time()
        stop = asyncio.ensure_future(entry.client.stop())    # `shutdown`: never a signal
        stop.add_done_callback(_retrieve)
        result = await self._await_exit(entry, self._teardown_timeout(entry), phase="teardown",
                                        cmd="shutdown", wait_hung=wait_hung)
        record["returncode"] = entry.client.returncode
        if result == "stuck":
            record["outcome"] = STUCK
            self._section_record(record)
            self._wedge(inc.STUCK_HOST, host, {"pid": record["pid"], "reason": reason,
                                               "state": STATE_D,
                                               "threads": thread_evidence(record["pid"] or 0,
                                                                          self._proc_root)})
            raise PoolError("stuck_host", f"The {host} host is stuck in the GPU driver.",
                            host=host)
        if result != "exited":                      # quit: it hung; never killed (§10.4.7)
            record["outcome"] = "left_running"
            self._section_record(record)
            return "left_running"
        if entry.owner_stop:                        # the owner's Stop it ended the hang
            record["outcome"] = HUNG_STOPPED
            entry.unreaped = True
            await self._call_incident(self._gone(entry, inc.STOPPED_BY_OWNER, in_section=True,
                                                 cmd="shutdown"))
            if took and self._wedged is None:
                record["held_s"] = self._release(entry, fd)
            self._section_record(record)
            if self._wedged is None:
                self._reaped(entry)
            return "done"
        self._set_purpose(PURPOSE_SETTLE)
        settled = await self._settle_planned(entry, reason, sent_at, host_mb)
        record["settle"] = settled.as_record() if settled is not None else None
        if settled is not None and not settled.ok:
            record["outcome"] = inc.SETTLE_FAILED
            self._section_record(record)
            self._wedge(inc.SETTLE_FAILED, host, {"reason": reason, "settle": settled.result},
                        settle=settled)
            raise PoolError("settle_failed", f"The GPU memory didn't settle after the {host} "
                                             "host stopped.", host=host)
        if took:
            record["held_s"] = self._release(entry, fd)
        record["outcome"] = "done"
        self._section_record(record)
        self._reaped(entry)
        log.info("The %s host is stopped (%s).", host, reason)
        self._changed()
        return "done"

    async def _settle_planned(self, entry: _Host, reason: str, sent_at: float,
                              host_mb: int | None) -> inc.SettleResult | None:
        """§10.9.5's "Planned stops settle too", with the lease held (purpose ``settle``)."""
        if self._settle is None:
            return None
        stop = inc.PlannedStop(id=f"stop.{reason}.{entry.key}.{next(self._stops)}",
                               detected_at=sent_at, host_mb=host_mb, hosts=(entry.key,),
                               host=entry.key)
        try:
            return await self._settle(stop)
        except Exception:  # noqa: BLE001 - unmeasured, as §10.9.5 step 6
            log.exception("The settle after stopping the %s host failed to run.", entry.key)
            return inc.SettleResult(inc.SETTLE_NOT_MEASURABLE)

    async def _exited_within(self, entry: _Host, timeout: float) -> bool:
        if not entry.alive:
            return True
        await entry.client.wait_exit(timeout)
        return not entry.alive

    async def _await_exit(self, entry: _Host, timeout: float, *, phase: str,
                          cmd: str | None = None, wait_hung: bool) -> str:
        """The exit within ``timeout``: ``exited``. Past it, a process in state ``D`` is
        ``stuck``; any other is hung (§10.4.2: SIGUSR1, the evidence, the notice), and with
        ``wait_hung`` it is then waited for with no limit, until it exits by itself
        (``exited``), the owner's Stop it ends it (``exited`` or ``stuck``) or the engine quits
        (``closing``). Without ``wait_hung``: ``hung``."""
        if await self._exited_within(entry, timeout):
            return "exited"
        pid = entry.client.pid
        if pid is not None and process_state(pid, self._proc_root) == STATE_D:
            log.error("The %s host (pid %d) didn't exit within %.1f s and is in state D: stuck in "
                      "the GPU driver.", entry.key, pid, timeout)
            entry.stuck = True
            return "stuck"
        self._mark_hung(entry, phase=phase, bound_s=timeout, cmd=cmd, in_section=True)
        if not wait_hung:
            return "hung"
        exit_wait = asyncio.ensure_future(entry.client.wait_exit())
        stuck_wait = asyncio.ensure_future(entry.stuck_evt.wait())
        closing = asyncio.ensure_future(self._closing_evt.wait())
        try:
            await asyncio.wait((exit_wait, stuck_wait, closing),
                               return_when=asyncio.FIRST_COMPLETED)
        finally:
            for waiter in (exit_wait, stuck_wait, closing):
                waiter.cancel()
        if entry.stuck:
            return "stuck"
        if entry.alive:
            return "closing"
        if entry.hung is not None and not entry.owner_stop:
            self._end_hung(entry, HUNG_RECOVERED)
        return "exited"

    # -- internals: hung hosts ----------------------------------------------------------------------

    def _mark_hung(self, entry: _Host, *, phase: str, bound_s: float, cmd: str | None = None,
                   req_id: str | None = None, in_section: bool = False) -> HungHost:
        """§10.4.2 steps 1-4. Nothing is killed: SIGUSR1 once for the stacks (the client sends
        its own when its clock made it hung), the threads' states and wait channels, the stderr
        tail, the notice."""
        if entry.hung is not None:
            return entry.hung
        client = entry.client
        pid = client.pid
        dumped = client.state == "hung"     # the client's hung sent SIGUSR1 (§8.11.2)
        if not dumped and pid is not None:
            client.dump_stacks()
            dumped = True
        hung = HungHost(host=entry.key, pid=pid, phase=phase, since=self._clock.time(),
                        bound_s=max(float(bound_s or 0.0), 0.0) or self._teardown_timeout(entry),
                        cmd=cmd, req_id=req_id, used_gpu=entry.used_gpu or entry.context,
                        in_section=in_section,
                        threads=thread_evidence(pid, self._proc_root) if pid else [],
                        stderr=list(client.stderr_tail), stacks_dumped=dumped)
        entry.hung = hung
        log.warning("The %s host (pid %s) is hung: %s %s had no answer within %.1f s (%s). It is "
                    "never killed for this; it got SIGUSR1 for its stacks.", entry.key, pid,
                    cmd or phase, req_id or "", hung.bound_s, phase)
        self._notify(entry, hung)
        self._hung_event(hung, HUNG_STARTED)
        self._changed()
        return hung

    def _notify(self, entry: _Host, hung: HungHost) -> None:
        hung.notices += 1
        if self._on_notice is None:
            return
        try:
            self._on_notice(hung_notice(hung, now=self._clock.time()))
        except Exception:  # noqa: BLE001
            log.exception("The hung-host notice for %s could not be delivered.", entry.key)

    def _renotice(self, entry: _Host, hung: HungHost) -> None:
        entry.renotice = None
        if entry.hung is hung and not hung.stopping:
            self._notify(entry, hung)

    def _cancel_renotice(self, entry: _Host) -> None:
        if entry.renotice is not None:
            entry.renotice.cancel()
            entry.renotice = None

    def _end_hung(self, entry: _Host, how: str) -> None:
        hung, entry.hung = entry.hung, None
        self._cancel_renotice(entry)
        if hung is None:
            return
        hung.ended = how
        log.warning("The %s host's hung episode ended: %s.", entry.key, how)
        self._hung_event(hung, how)
        self._changed()

    def _hung_event(self, hung: HungHost, state: str) -> None:
        if self._on_hung is None:
            return
        try:
            self._on_hung({"state": state, **hung.as_record()})
        except Exception:  # noqa: BLE001
            log.exception("A hung-host event for %s could not be delivered.", hung.host)

    async def _owner_kill(self, entry: _Host) -> bool:
        """§10.4.2 step 7, after the owner's click: SIGTERM, the teardown timeout, SIGKILL (the
        one kill here, §10.4.4), 10 s. True when the process is gone."""
        client = entry.client
        pid = client.pid
        if pid is None:
            return True
        # Opened while the client still tracks the (unreaped) process, so a recycled pid is
        # never signalled.
        try:
            pidfd: int | None = os.pidfd_open(pid)
        except (AttributeError, OSError):
            pidfd = None
        ticks = ls.start_ticks(pid, self._proc_root)
        timeout = self._teardown_timeout(entry)
        try:
            log.warning("Stopping the hung %s host (pid %d) on the owner's choice: SIGTERM, then "
                        "SIGKILL if it is still there after %.0f s.", entry.key, pid, timeout)
            client.request_drain()                                       # SIGTERM
            if await self._exited_within(entry, timeout):
                return True
            log.warning("The %s host (pid %d) is still there %.0f s after SIGTERM: SIGKILL, on "
                        "the owner's Stop it.", entry.key, pid, timeout)
            self._owner_sigkill(pid, pidfd, ticks)
            # Not scaled: a SIGKILLed process normally goes at once, and a short wait would wedge
            # the GPU for nothing (errata).
            return await self._exited_within(entry, KILL_WAIT_S)
        finally:
            if pidfd is not None:
                os.close(pidfd)

    def _owner_sigkill(self, pid: int, pidfd: int | None, ticks: int | None) -> None:
        try:
            if pidfd is not None:
                signal.pidfd_send_signal(pidfd, signal.SIGKILL)
            elif ticks is not None and ls.process_matches(pid, ticks, self._proc_root):
                os.kill(pid, signal.SIGKILL)
            else:
                log.warning("Not sending SIGKILL to pid %d: it can't be confirmed as the host.",
                            pid)
        except ProcessLookupError:
            pass

    # -- internals: the arbiter's commands ----------------------------------------------------------

    async def _send(self, proxy: PoolHostClient, req_id: str,
                    command: Mapping[str, Any]) -> arb.Outcome:
        entry = self._hosts.get(proxy.host)
        cmd = str(command.get("cmd"))
        if entry is None or entry.gen != proxy.gen or not entry.alive \
                or entry.client.pid != entry.pid:
            return self._gone_outcome(entry, proxy, cmd)
        model = command.get("model_key")
        model_key = model if isinstance(model, str) else None
        loop = asyncio.get_running_loop()
        late: asyncio.Future[dict[str, Any]] = loop.create_future()

        def on_late(event: dict[str, Any]) -> None:
            if not late.done():
                late.set_result(dict(event))

        opts: dict[str, Any] = {"req_id": req_id, "on_late": on_late}
        if cmd in P.LEASED_COMMANDS:
            opts["max_hold_s"] = arb.max_hold_s(cmd, scale=self.scale)   # §10's cap
            entry.used_gpu = True
        entry.inflight[req_id] = (cmd, model_key)
        try:
            try:
                event = await entry.client.request(command, **opts)
                outcome = arb.Outcome.from_event(event)
            except wc.Cancelled as exc:
                outcome = arb.Outcome("cancelled", event={"ev": "cancelled", "req_id": req_id,
                                                          "cmd": cmd, "at": exc.at})
            except wc.WorkerError as exc:
                if exc.code == "hung" and not exc.details.get("refused"):
                    details = exc.details
                    self._mark_hung(entry, phase=str(details.get("phase") or "section"),
                                    bound_s=float(details.get("bound_s") or 0.0), cmd=cmd,
                                    req_id=req_id, in_section=bool(details.get("in_section")))
                    outcome = self._late_outcome(entry, await late)
                else:
                    outcome = self._error_outcome(entry, exc, cmd, req_id)
            except (ValueError, TypeError) as exc:
                outcome = arb.Outcome("error", code="bad_request", message=str(exc))
        finally:
            entry.inflight.pop(req_id, None)
        if outcome.incident:
            entry.reported_gen = proxy.gen      # the arbiter's incident hook has this one
        self._after(entry, cmd, model_key, outcome)
        return outcome

    def _gone_outcome(self, entry: _Host | None, proxy: PoolHostClient, cmd: str) -> arb.Outcome:
        """A command for a process that has gone: an ``exit`` when it died (an incident), else an
        error (a planned stop came first); nothing is sent, so no new process starts."""
        died = entry is not None and entry.gen == proxy.gen and entry.ended != "stopped"
        log.warning("Not sending %s: the %s host process it was for (spawn %d) has gone.", cmd,
                    proxy.host, proxy.gen)
        if died:
            return arb.Outcome("exit", fatal=True, code="exited",
                               message=f"The {proxy.host} host exited before {cmd} was sent.")
        return arb.Outcome("error", code="host_unavailable",
                           message=f"The {proxy.host} host was stopped before {cmd} was sent.")

    def _late_outcome(self, entry: _Host, event: Mapping[str, Any]) -> arb.Outcome:
        if event.get("ev") == "exited":
            owner = entry.owner_stop
            return arb.Outcome("exit", event=dict(event), fatal=True,
                               code=inc.STOPPED_BY_OWNER if owner else "exited",
                               message=(f"The owner stopped the hung {entry.key} host."
                                        if owner else f"The {entry.key} host exited "
                                        f"({event.get('exit')})."))
        if entry.hung is not None and not entry.owner_stop:
            self._end_hung(entry, HUNG_RECOVERED)
        return arb.Outcome.from_event(event)

    def _error_outcome(self, entry: _Host, exc: wc.WorkerError, cmd: str,
                       req_id: str) -> arb.Outcome:
        gone = exc.code == "exited" or (exc.fatal and not entry.alive)
        if gone:
            owner = entry.owner_stop
            return arb.Outcome("exit", fatal=True,
                               code=inc.STOPPED_BY_OWNER if owner else "exited",
                               event={"ev": "error", "req_id": req_id, "cmd": cmd,
                                      "code": exc.code, "message": exc.message, "fatal": True,
                                      "details": dict(exc.details)},
                               message=(f"The owner stopped the hung {entry.key} host."
                                        if owner else exc.message))
        return arb.Outcome("error", code=exc.code, fatal=exc.fatal, message=exc.message,
                           event={"ev": "error", "req_id": req_id, "cmd": cmd, "code": exc.code,
                                  "message": exc.message, "fatal": exc.fatal,
                                  "details": dict(exc.details)})

    def _after(self, entry: _Host, cmd: str, model_key: str | None,
               outcome: arb.Outcome) -> None:
        now = self._now()
        entry.last_used = now
        if model_key is not None:
            entry.model_used[model_key] = now
        if cmd == "load" and outcome.kind == "done":
            entry.context = True
            entry.last_load_at = now
        event = outcome.event or {}
        reserved = _int_mb(event.get("vram_reserved_mb"))
        if reserved is not None:
            entry.reserved_mb = reserved
        rss = event.get("rss_mb")
        if isinstance(rss, (int, float)) and not isinstance(rss, bool):
            entry.rss_mb = float(rss)
        if entry.hung is not None and outcome.kind != "exit" and not entry.owner_stop:
            self._end_hung(entry, HUNG_RECOVERED)      # it answered by itself (§10.4.2 step 6)
        self._idle_wake.set()

    def _cancel(self, proxy: PoolHostClient, req_id: str) -> None:
        entry = self._hosts.get(proxy.host)
        if entry is None or entry.gen != proxy.gen or not entry.alive:
            return
        task = asyncio.ensure_future(entry.client.cancel(req_id))
        task.add_done_callback(_retrieve)

    # -- internals: idle unload (§10.6.1) ---------------------------------------------------------

    def _ensure_idle_task(self) -> None:
        if self._idle_task is None or self._idle_task.done():
            self._idle_task = asyncio.get_running_loop().create_task(self._idle_loop(),
                                                                     name="vp-pool-idle")

    def _recheck_s(self) -> float:
        return max(0.05, min(IDLE_RECHECK_S * self.scale, self._idle_s))

    async def _idle_loop(self) -> None:
        try:
            while not self._closing:
                now = self._now()
                target: _Host | None = None
                next_at: float | None = None
                for entry in self._hosts.values():
                    if not entry.alive or entry.hung is not None or entry.stuck \
                            or entry.stopping is not None or entry.proxy is None:
                        continue
                    at = max(entry.last_used + self._idle_s, entry.recheck_at)
                    if at <= now:
                        if self._idle_ready(entry):
                            target = entry
                            break
                        entry.recheck_at = at = now + self._recheck_s()
                    next_at = at if next_at is None else min(next_at, at)
                if target is not None:
                    await self._idle_unload(target)
                    continue
                self._idle_wake.clear()
                if self._closing:
                    break
                timeout = None if next_at is None else max(0.0, next_at - self._now())
                try:
                    await asyncio.wait_for(self._idle_wake.wait(), timeout)
                except TimeoutError:
                    pass
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001 - logged; the next spawn starts the loop again
            log.exception("The idle-unload loop failed.")

    def _idle_ready(self, entry: _Host, *, locked: bool = False) -> bool:
        """Nothing uses ``entry`` now and nothing is about to: no command in flight, VoxPop in
        no lease section and no lease wait, no spawn or teardown under way, and the lane has no
        queued request for it."""
        if self._wedged is not None or self._closing or not entry.alive:
            return False
        if entry.inflight or entry.hung is not None or entry.stuck or entry.stopping is not None:
            return False
        if entry.client.state != "idle":
            return False
        if not locked and self._lock.locked():
            return False
        if self._lease.section is not None or self._lease.waiting is not None:
            return False
        if self._wanted is not None:
            try:
                if self._wanted(entry.key):
                    return False
            except Exception:  # noqa: BLE001 - unknown: the safe side keeps the host
                log.exception("Whether the lane wants the %s host couldn't be read.", entry.key)
                return False
        return True

    async def _idle_unload(self, entry: _Host) -> None:
        async with self._lock:
            if self._now() < entry.last_used + self._idle_s or \
                    not self._idle_ready(entry, locked=True):
                return
            log.info("The %s host has had no GPU command for %.0f s: tearing it down (idle "
                     "unload).", entry.key, self._now() - entry.last_used)
            try:
                result = await self._teardown(entry, IDLE_UNLOAD, cancellable=True)
            except PoolError as exc:
                log.error("The idle unload of the %s host failed: %s", entry.key, exc)
                return
            if result == "withdrawn":
                entry.last_used = self._now()
        self._changed()

    # -- internals: hooks ---------------------------------------------------------------------------

    def _changed(self) -> None:
        self._idle_wake.set()
        if self._on_change is None:
            return
        try:
            self._on_change()
        except Exception:  # noqa: BLE001
            log.exception("The host pool's change hook failed.")

    def _wedge(self, kind: str, host: str | None, detail: dict[str, Any],
               settle: inc.SettleResult | None = None) -> None:
        """§10.9.6: no GPU host starts for the rest of this engine's life; the lease stays held."""
        if self._wedged is not None:
            log.error("Another %s on a wedged GPU (host %s).", kind, host)
            return
        self._wedged = kind
        log.error("The GPU is wedged (%s, host %s): no GPU host starts again until WSL is "
                  "restarted. The GPU lease stays held.", kind, host)
        self._changed()
        if self._on_wedge is None:
            return
        try:
            self._on_wedge(kind, host, detail, settle)
        except Exception:  # noqa: BLE001
            log.exception("The wedge hook failed (%s).", kind)

    async def _call_incident(self, gone: HostGone) -> None:
        if self._on_incident is None:
            log.warning("No incident procedure is wired for %s on the %s host.", gone.kind,
                        gone.host)
            return
        try:
            result = self._on_incident(gone)
            if isinstance(result, Awaitable):
                await result
        except Exception:  # noqa: BLE001
            log.exception("The incident hook failed for %s on the %s host.", gone.kind,
                          gone.host)

    def _section_record(self, record: dict[str, Any]) -> None:
        if self._on_section is None:
            return
        try:
            self._on_section(dict(record))
        except Exception:  # noqa: BLE001
            log.exception("A teardown section record could not be delivered.")


# ---------------------------------------------------------------------------
# Wiring: the arbiter, the pool and the incident procedure together (arbiter-hosts)
# ---------------------------------------------------------------------------

HUNG_OUTCOMES: Final[Mapping[str, str]] = {      # how a hung episode's end ends its `hung` record
    HUNG_RECOVERED: inc.RECOVERED_BY_ITSELF,     # §10.4.2 step 6
    HUNG_EXITED: inc.RECOVERED_BY_ITSELF,        # it ended by itself (a death has its own record)
    HUNG_STOPPED: inc.RELEASED_BY_OWNER,         # the owner's Stop it (its own device incident)
    HUNG_STUCK: inc.WEDGED,                      # Stop it found it stuck in the driver
}


def _engine_key(model_key: str | None) -> str | None:
    if model_key is None:
        return None
    try:
        return registry.get_model(model_key).engine
    except Exception:  # noqa: BLE001 - an unknown model: no engine named
        return None


@dataclass(eq=False)
class GpuStack:
    """VoxPop's GPU side as ``wire_gpu`` builds it: the host pool (§8.13, §10.6), the arbiter
    (§10.5), the incident procedure (§10.9) with its canary port, the sleep watch (§10.9.8) and
    the engine's own lease port. ``hung`` holds the open ``hung`` records by host (§10.4.2).
    ``start()`` once the engine's start-up checks have run (after ``procedure.at_start``);
    ``close()`` at shutdown returns ``VP_EXIT``'s ``left_running``."""
    pool: HostPool
    arbiter: arb.GpuArbiter
    procedure: inc.IncidentProcedure
    canary: inc.ArbiterCanary
    sleep: inc.SleepWatch
    lease: inc.EngineLease
    hung: dict[str, inc.Incident] = field(default_factory=dict)

    def start(self) -> None:
        """Start the dispatch loop and the sleep backstop (§10.9.8)."""
        self.arbiter.start()
        self.sleep.start()

    def gpu_status(self, *, lease_state: ls.LeaseState | None = None,
                   device: Mapping[str, Any] | None = None) -> dict[str, Any]:
        """§10.5.6's GPU status with the pool's ``hosts`` and ``tier`` and the procedure's
        ``incidents``."""
        return self.arbiter.gpu_status(lease_state=lease_state, device=device,
                                       hosts=self.pool.status(), tier=self.pool.tier(),
                                       incidents=self.procedure.status())

    async def close(self) -> list[dict[str, Any]]:
        """Shutdown: the sleep watch and the procedure's back-off or canary task end, the arbiter
        stops (queued requests end ``cancelled``; a command in flight is waited for), then the
        pool tears every host down. A hung host is left running, never killed."""
        await self.sleep.close()
        await self.procedure.close()
        await self.arbiter.close()
        left = await self.pool.close()
        self.lease.close()
        return left


def wire_gpu(paths: Paths, *, lease: ls.LeaseClient, guard: arb.GuardPort,
             admit: Callable[[arb.Step], adm.Decision | None],
             settle: Callable[[Any], Awaitable[inc.SettleResult]],
             items: inc.WorkItems, notes: Any, fake: bool,
             clock: Clock | None = None, scale: float | None = None,
             timers: arb.Timers | None = None,
             rows: inc.IncidentRows | None = None, wedged_at: inc.WedgeMarker | None = None,
             breakers: inc.Breakers | None = None,
             covers: Callable[[Any], bool] | None = None,
             decisions: Callable[[], Mapping[str, Any]] | None = None,
             costs: arb.CostBook | None = None, oom: adm.OomTracker | None = None,
             on_lane: Callable[[dict[str, Any]], None] | None = None,
             on_lease_event: Callable[[dict[str, Any]], None] | None = None,
             on_section: Callable[[dict[str, Any]], None] | None = None,
             on_notice: Callable[[dict[str, Any]], None] | None = None,
             last_user_action: Callable[[], float | str | None] | None = None,
             device: Callable[[], Mapping[str, Any]] | None = None,
             versions: Callable[[], Mapping[str, Any]] | None = None,
             nq_audio: Callable[[], str | Path | None] | None = None,
             wsl_apps: Callable[[], Sequence[str]] | None = None,
             quarantined_items: Callable[[], int] | None = None,
             leftovers: Callable[[], Iterable[int]] | None = None,
             idle_unload_s: float = IDLE_UNLOAD_S, canary_dir: str | Path | None = None,
             canary_poll_s: float = 0.25, log_line: Callable[[str], None] | None = None,
             client_factory: Callable[[str, wc.LeaseHandle], wc.WorkerClient] | None = None,
             proc_root: Path = ls.PROC) -> GpuStack:
    """Build the GPU side and wire its parts to each other (``arbiter-hosts``; the choices are in
    ``docs/build/spec-errata/arbiter-hosts.md``):

    * the arbiter dispatches through the pool (``hosts=pool``); its timeout marks the host hung
      (``on_hung=pool.mark_hung``); its incident hook runs ``procedure.handle`` with the failing
      section's lease held, the request found by id, and the host's pid, CUDA state and last 500
      stderr lines from the pool; each section record goes to the procedure (B3), then the pool
      closes a dead host's released fd, then ``on_section`` (the lease log);
    * the pool asks the arbiter's queue before an idle unload (``wanted``) and pokes it when
      hosts change by themselves; an idle host's death or the owner's Stop it goes to
      ``procedure.handle``; a planned stop that doesn't settle, or a host stuck in the driver,
      to ``procedure.wedge``; its teardown sections go to ``on_section``, and the arbiter adopts
      the lease directory's mtime after them (§10.8.1's handover test);
    * a hung episode (§10.4.2) shows ``hung`` on the lane and stops dispatch until it ends, and
      is a ``hung`` record;
    * the procedure stops and reaps through the pool, settles through ``settle`` (the same port
      the pool's planned stops use), takes the lease through the engine's own OFD when no section
      holds it (``EngineLease``), runs the canary as a ``recovery`` request in a fresh host
      (``pool.ensure_fresh``), and wedges the pool with the lane;
    * the sleep watch pauses the lane on suspend and, on resume, waits for the command in flight,
      tears every host down under the lease and runs the canary first.

    ``admit`` is the arbiter's admission (``RuleAdmission`` over live readings). ``settle`` is
    ``incidents.VramSettle`` over the device the rolling record and admission read. ``notes`` is
    ``evidence.IncidentNotes``. The guard's ``busy`` should be ``stack.arbiter.busy``."""
    if scale is None:
        try:
            scale = fake_device.time_scale() if fake else 1.0
        except ValueError:
            scale = 1.0
    timers = timers if timers is not None else arb.Timers.scaled(scale)
    clock = clock or SystemClock()
    holder: dict[str, GpuStack] = {}

    def stack() -> GpuStack:
        return holder["stack"]

    # -- the pool's hooks ----------------------------------------------------------------------

    def wanted(host: str) -> bool:
        return any(r.host == host for r in stack().arbiter.waiting())

    def changed() -> None:
        if "stack" in holder:
            stack().arbiter.poke()

    def pool_section(record: dict[str, Any]) -> None:
        if record.get("wait") is not None or record.get("outcome") == "withdrawn":
            # The pool's own lease writes (its section, or a withdrawn wait's note): the
            # arbiter's next section doesn't follow another app's (§10.8.1's handover test).
            stack().arbiter.own_lease_write()
        if on_section is not None:
            on_section(record)

    async def gone(g: HostGone) -> None:
        code = inc.STOPPED_BY_OWNER if g.kind == inc.STOPPED_BY_OWNER else "exited"
        message = (f"The owner stopped the hung {g.host} host." if g.kind == inc.STOPPED_BY_OWNER
                   else f"The {g.host} host exited by itself ({g.exit}).")
        await stack().procedure.handle(inc.Detected(
            kind=g.kind, host=g.host, in_section=g.in_section,
            cuda_initialized=g.cuda_initialized, detected_at=g.detected_at, pid=g.pid,
            command=g.cmd, req_id=g.req_id, error={"code": code, "message": message},
            host_stderr=list(g.stderr) or None))

    def wedge(kind: str, host: str | None, detail: dict[str, Any],
              settled: inc.SettleResult | None) -> None:
        pid = detail.get("pid")
        stack().procedure.wedge(kind, host=host, pid=pid if isinstance(pid, int) else None,
                                detail=detail, settle=settled)

    def hung_event(event: dict[str, Any]) -> None:
        s = stack()
        host = str(event.get("host"))
        state = event.get("state")
        if state == HUNG_STARTED:
            bound = event.get("bound_s")
            waited = (f" for {arb.duration_text(float(bound))}"
                      if isinstance(bound, (int, float)) and bound > 0 else "")
            s.arbiter.set_host_hung(host, f"The {host} host hasn't answered{waited}")
            if host not in s.hung:
                s.hung[host] = s.procedure.record(
                    inc.HUNG, host=host, pid=event.get("pid"), command=event.get("cmd"),
                    req_id=event.get("req_id"), stacks_dumped=bool(event.get("stacks_dumped")),
                    host_stderr=list(event.get("stderr") or ()) or None)
            return
        if state == HUNG_KEEP_WAITING:
            rec = s.hung.get(host)
            if rec is not None:
                s.procedure.add_step(rec, "owner_action", "Keep waiting")
            return
        s.arbiter.set_host_hung(host, None)
        rec = s.hung.pop(host, None)
        if rec is None or state not in HUNG_OUTCOMES:
            return
        if state in (HUNG_STOPPED, HUNG_STUCK):
            s.procedure.add_step(rec, "owner_action", "Stop it")
        info = s.pool.host_info(host) or {}
        stderr = info.get("stderr") or list(event.get("stderr") or ())
        s.procedure.finish(rec, HUNG_OUTCOMES[str(state)], host_stderr=stderr or None)

    pool = HostPool(paths, lease=lease, fake=fake, log_line=log_line, clock=clock, scale=scale,
                    idle_unload_s=idle_unload_s, settle=settle, wanted=wanted,
                    leftovers=leftovers, on_change=changed, on_notice=on_notice,
                    on_hung=hung_event, on_incident=gone, on_wedge=wedge,
                    on_section=pool_section, client_factory=client_factory,
                    proc_root=proc_root)

    # -- the arbiter's hooks -------------------------------------------------------------------

    def arbiter_section(record: dict[str, Any]) -> None:
        stack().procedure.on_section(record)
        pool.close_released_fds()
        if on_section is not None:
            on_section(record)

    async def incident(flight: arb.InFlight, outcome: arb.Outcome) -> None:
        s = stack()
        info = pool.host_info(flight.host) or {}
        request = s.arbiter.request(flight.request_id)
        pid = info.get("pid")
        await s.procedure.handle(inc.detected_from(
            flight, outcome, request=request,
            stopped_by_owner=outcome.code == inc.STOPPED_BY_OWNER,
            cuda_initialized=bool(info.get("cuda_initialized")) if info else None,
            pid=pid if isinstance(pid, int) else None,
            pid_start_ticks=ls.start_ticks(pid, proc_root) if isinstance(pid, int) else None,
            engine_key=_engine_key(request.model_key if request is not None else None),
            host_stderr=info.get("stderr") or None))

    arbiter = arb.GpuArbiter(lease=lease, hosts=pool, guard=guard, admit=admit, timers=timers,
                             clock=clock, covers=covers, decisions=decisions, costs=costs,
                             oom=oom, on_lane=on_lane, on_lease_event=on_lease_event,
                             on_section=arbiter_section, on_notice=on_notice,
                             on_hung=pool.mark_hung, on_incident=incident)

    # -- the procedure, its canary and lease, and the sleep watch ------------------------------

    engine_lease = inc.EngineLease(lease, host=lambda: next(iter(pool.gpu_hosts()), None),
                                   on_write=arbiter.own_lease_write)
    # The canary's working files: a host writes only inside <app home>/tmp/ (§8.7.4, §8.9.1);
    # its audio is kept as canary.flac in the incident's directory (§10.9.7).
    if canary_dir is None:
        canary_dir = paths.tmp_dir / "canary"
    canary = inc.ArbiterCanary(arbiter, poll_s=canary_poll_s, fresh=pool.ensure_fresh)
    procedure = inc.IncidentProcedure(
        lane=arbiter, lease=engine_lease, hosts=pool, settle=settle, items=items, notes=notes,
        canary=canary, rows=rows, breakers=breakers, clock=clock,
        last_user_action=last_user_action, lease_status=arbiter.lease_status,
        card=arbiter.card_record, device=device, versions=versions, nq_audio=nq_audio,
        wsl_apps=wsl_apps, quarantined_items=quarantined_items, host_vram=pool.host_vram,
        wedged_at=wedged_at, canary_dir=canary_dir, scale=scale, fake=fake,
        on_wedge=pool.set_wedged)
    sleep = inc.SleepWatch(lane=arbiter, procedure=procedure,
                           in_flight=lambda: arbiter.in_flight, clock=clock, scale=scale)
    built = GpuStack(pool=pool, arbiter=arbiter, procedure=procedure, canary=canary,
                     sleep=sleep, lease=engine_lease)
    holder["stack"] = built
    return built
