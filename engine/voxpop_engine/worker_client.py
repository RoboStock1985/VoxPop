"""The engine-side client of one host process (SPEC §8.13, §8.11.2, §8.12.2, §8.2, §3.2).

A :class:`WorkerClient` starts one host on demand (``voxpop_engine.gpu_worker`` for a TTS host,
``voxpop_engine.nq_worker`` for the NQ worker), drives it over JSON lines (§8.4) and replaces it
on the next call after it exits. It keeps the sister app's design:

- **One command at a time, matched through a per-process FIFO.** Commands take turns in the
  client (a turnstile, so a client-side cancel can withdraw one that was never sent: it raises
  ``Cancelled(at="queued")``). Every event carries its ``req_id``, so each answer completes the
  command it names. A command whose caller gave up, or that made the host hung, stays in the
  FIFO until its terminal event arrives, so later answers still match (lesson G6); that late
  event is logged and passed to ``on_late``.
- **Bypass commands.** ``cancel``, ``ping`` and ``shutdown`` never wait for the turn; a host
  answers ``cancel`` and ``ping`` from its reader thread at once (§8.7.6, §8.7.7).
- **Sends never block.** stdin is an asyncio write-pipe transport: a write only buffers.
- **The stderr tail.** Every host stderr line goes to the engine log as ``[<host> <pid>] <line>``,
  redacted (§8.4); the last 20 are kept to explain an exit.
- **A fresh process on the next call** after one exits.

What changes from the sister app (§8.13):

- **No kill, anywhere.** A command that overruns its bound makes the host ``hung`` (§8.11.2): the
  caller gets ``WorkerError("hung")``, the host gets SIGUSR1 once for its stacks, and nothing
  else is sent to it. The client has no ``kill`` method; the only signals it can send are SIGTERM
  (a drain request: :meth:`WorkerClient.request_drain` and the start timeout) and SIGUSR1. The
  only automatic kill is §10's, outside this module.
- **The clocks of §8.11.2.** A leased command's clock starts at ``lease acquired`` and runs for
  the ``max_hold_s`` the host sent; a wait for the lease has no client clock (the host answers
  ``lease_timeout``); an unleased command runs on its ``limits`` bound from the moment the host
  can start it; a cancel whose target is outside a section has 10 s; ``ping`` 5 s;
  ``shutdown`` ``shutdown_s``. In fake mode the client's own bounds (start, the start grace,
  cancel, ping) are scaled by ``VOXPOP_FAKE_TIME_SCALE`` (§9.6.5), read when the client is made.
- ``done`` and ``models`` replace the sister app's events; an unexplained exit is ``exited``,
  not ``cuda``; the ``ready`` checks are §8.5's.
- **The lease handle at spawn.** A GPU process gets the engine's open file description of the
  lease file through ``pass_fds``, ``--lease-fd`` and ``VOXPOP_LEASE_FD`` (§10.3.2). The client
  never calls ``flock``: for a GPU process the caller holds the lease around ``start``, ``stop``
  and every leased command (§10).

Why not ``asyncio.create_subprocess_exec``: its transport SIGKILLs a child that is still running
when the transport is closed or garbage-collected, which would be a kill path. The host is
started with ``subprocess.Popen`` on the event-loop thread (§3.2: PDEATHSIG fires when the
thread that forked the child exits), its pipes are wrapped in asyncio pipe transports, and its
exit is watched through a pidfd (a waiter thread where pidfds are missing). Signals go through
the pidfd too, so a recycled pid is never signalled.
"""
from __future__ import annotations

import asyncio
import collections
import hashlib
import json
import math
import os
import signal
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Final, Literal, Protocol, runtime_checkable

from . import fake_device, hostenv, registry
from . import protocol as P
from .backends import MODELS_ENV
from .config import ENGINE_DIR, REPO_DIR, Paths
from .redact import redact_text

TTS_MODULE: Final = "voxpop_engine.gpu_worker"
NQ_MODULE: Final = "voxpop_engine.nq_worker"
NQ_HOST: Final = "nq"
FAKE_ENV: Final = "control"            # fake hosts run on the engine's own interpreter (§3.2)
CPU_NQ_OOM_SCORE_ADJ: Final = 500      # §10's table: the CPU NQ worker is an expendable helper
START_GRACE_S: Final = 10.0            # §8.11.2: from the start-timeout SIGTERM to `hung`
FAKE_START_FLOOR_S: Final = 5.0        # errata: a scaled fake start_s never goes below this
CANCEL_BOUND_S: Final = 10.0           # §8.11.2: a cancel whose target is outside a section
PING_BOUND_S: Final = 5.0              # §8.11.2
EXIT_READ_GRACE_S: Final = 2.0         # after an exit, for the readers to drain the pipes
SIGNALS_SENT: Final = frozenset({signal.SIGTERM, signal.SIGUSR1})   # never SIGKILL (§8.11.5)
REQUEST_COMMANDS: Final = ("load", "unload", "voice.prepare", "tts.generate", "asr.transcribe")
OPTIONS: Final = frozenset({"on_progress", "on_lease", "on_late", "lease_wait_s", "fault",
                            "max_hold_s", "audio_s", "req_id"})
CLIENT_REQ_PREFIX: Final = "c:"        # req ids the client mints (§1.2.3, §8.7's examples)
_COMMAND_PHASES: Final = frozenset({"send", "section", "cancel"})   # hung by a command's bound

State = Literal["stopped", "starting", "idle", "busy", "stopping", "hung"]
Callback = Callable[[dict[str, Any]], None]

_code_sha256: str | None = None


def engine_code_sha256() -> str:
    """The engine's ``code_sha256`` (§8.5, §8.15): computed once, at its first use, and kept for
    the life of the process. The engine calls this at start, so a host started from code edited
    later is refused with ``code_mismatch``."""
    global _code_sha256
    if _code_sha256 is None:
        _code_sha256 = P.code_sha256()
    return _code_sha256


def env_python(paths: Paths, env: str) -> Path:
    """A real host's interpreter: ``<install home>/envs/<env>/bin/python`` (§3.2)."""
    return paths.installs / "envs" / env / "bin" / "python"


def setup_command(env: str) -> str:
    """The command that builds environment ``env`` (§14.5), for ``not_installed``."""
    return f"bash {REPO_DIR.as_posix()}/setup/setup-engine.sh {env}"


def expected_env_lock(env: str) -> tuple[str | None, dict[str, str]]:
    """The lock §14 expects for ``env``: the SHA-256 of ``setup/envs/<env>/env.lock.json`` and
    its ``host_env`` settings (§14.8). ``(None, {})`` when the lock file is missing."""
    path = REPO_DIR / "setup" / "envs" / env / "env.lock.json"
    try:
        data = path.read_bytes()
    except OSError:
        return None, {}
    sha = hashlib.sha256(data).hexdigest()
    try:
        doc = json.loads(data)
    except ValueError:
        return sha, {}
    host_env = doc.get("host_env") if isinstance(doc, dict) else None
    if not isinstance(host_env, dict):
        return sha, {}
    return sha, {str(k): str(v) for k, v in host_env.items()}


def _time_scale(fake: bool) -> float:
    if not fake:
        return 1.0
    try:
        return fake_device.time_scale()
    except ValueError:
        return 1.0


def _is_num(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _fail(future: asyncio.Future[Any], exc: BaseException) -> None:
    """Fail ``future`` once; marked retrieved, so a caller that already left never warns."""
    if not future.done():
        future.set_exception(exc)
        future.exception()


def _retrieve(task: asyncio.Future[Any]) -> None:
    if not task.cancelled():
        task.exception()


def _signal_name(returncode: int | None) -> str | None:
    if returncode is None or returncode >= 0:
        return None
    try:
        return signal.Signals(-returncode).name
    except ValueError:
        return f"signal {-returncode}"


def _audio_seconds(path: Any) -> float | None:
    """An ``asr.transcribe`` input's duration from its header (as the NQ worker reads it)."""
    if not isinstance(path, str):
        return None
    try:
        import soundfile as sf
        return float(sf.info(path).duration)
    except Exception:  # noqa: BLE001 - unreadable input: the host refuses it
        return None


# ---------------------------------------------------------------------------
# Public types
# ---------------------------------------------------------------------------

@runtime_checkable
class LeaseHandle(Protocol):
    """The engine's open file description of the lease file for one GPU host (§10.3.2).

    The client reads ``fd`` at each spawn and passes it to that process. The pool opens a fresh
    OFD for each host process and closes it once that process is reaped and the lease released
    (§10.3.6). The client never locks, unlocks or closes it."""

    @property
    def fd(self) -> int: ...


@dataclass(frozen=True)
class LeaseFd:
    """The simplest :class:`LeaseHandle`: an fd the caller owns."""
    fd: int


class WorkerError(Exception):
    """A start, command or stop failed (§8.12): a host's own code (§8.12.1, passed through) or
    one the client raises (§8.12.2). ``fatal``: the process is gone or about to go, and the next
    call starts a new one."""

    def __init__(self, code: str, message: str, *, fatal: bool = False, req_id: str | None = None,
                 details: Mapping[str, Any] | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.fatal = fatal
        self.req_id = req_id
        self.details: dict[str, Any] = dict(details or {})

    def __repr__(self) -> str:
        return (f"WorkerError(code={self.code!r}, fatal={self.fatal}, req_id={self.req_id!r}, "
                f"message={self.message!r})")


class Cancelled(Exception):
    """The command was cancelled (§8.11.1). ``at`` is ``queued``, ``lease_wait``, ``section`` or
    ``after_call``; ``queued`` also when the client withdrew it before sending."""

    def __init__(self, req_id: str, at: str) -> None:
        super().__init__(f"{req_id} was cancelled ({at})")
        self.req_id = req_id
        self.at = at


# ---------------------------------------------------------------------------
# Internals
# ---------------------------------------------------------------------------

class _Turnstile:
    """Commands take turns in arrival order; one still waiting can be withdrawn."""

    def __init__(self) -> None:
        self._held = False
        self._waiters: collections.deque[asyncio.Future[None]] = collections.deque()

    async def enter(self, ticket: asyncio.Future[None]) -> None:
        if not self._held and not self._waiters:
            self._held = True
            return
        self._waiters.append(ticket)
        try:
            await ticket
        except BaseException:
            if ticket in self._waiters:
                self._waiters.remove(ticket)
            elif ticket.done() and not ticket.cancelled() and ticket.exception() is None:
                self.leave()          # handed the turn while leaving: pass it on
            raise

    def leave(self) -> None:
        while self._waiters:
            ticket = self._waiters.popleft()
            if not ticket.done():
                ticket.set_result(None)
                return
        self._held = False

    def withdraw(self, ticket: asyncio.Future[None], exc: BaseException) -> bool:
        if ticket not in self._waiters:
            return False
        self._waiters.remove(ticket)
        _fail(ticket, exc)
        return True


@dataclass(eq=False)
class _Command:
    """One command, from its caller's request to its terminal event."""
    cmd: str
    req_id: str
    line: bytes
    future: asyncio.Future[dict[str, Any]]
    ticket: asyncio.Future[None] | None = None
    model_key: str | None = None
    text_chars: int = 0
    audio_s: float | None = None
    hold_cap_s: float | None = None
    on_progress: Callback | None = None
    on_lease: Callback | None = None
    on_late: Callback | None = None
    internal: bool = False          # sent by the client for itself (cancel, shutdown)
    sent: bool = False
    cancel_requested: bool = False
    abandoned: bool = False         # its caller stopped waiting
    in_section: bool = False        # `lease acquired` seen
    clock: str | None = None        # send | lease_wait | section
    bound_s: float | None = None
    timer: asyncio.TimerHandle | None = None
    cancel_timer: asyncio.TimerHandle | None = None
    hung_at: float | None = None

    @property
    def ordered(self) -> bool:
        """Run by the host's main thread in arrival order (all but ``cancel`` and ``ping``)."""
        return self.cmd not in P.READER_COMMANDS

    @property
    def waited_for(self) -> bool:
        return not (self.internal or self.abandoned or self.future.done())


@dataclass(eq=False)
class _Process:
    """One host process and everything the client tracks about it."""
    popen: subprocess.Popen[bytes]
    argv: list[str]
    lease_fd: int | None
    first_event: asyncio.Future[dict[str, Any]]
    limits: dict[str, float]
    expected_env_lock: str | None = None
    exited: asyncio.Event = field(default_factory=asyncio.Event)
    stdout_done: asyncio.Event = field(default_factory=asyncio.Event)
    stderr_done: asyncio.Event = field(default_factory=asyncio.Event)
    outstanding: collections.deque[_Command] = field(default_factory=collections.deque)
    used_ids: set[str] = field(default_factory=set)
    stderr_tail: collections.deque[str] = field(
        default_factory=lambda: collections.deque(maxlen=P.STDERR_TAIL_LINES))
    stdin: asyncio.WriteTransport | None = None
    transports: list[asyncio.BaseTransport] = field(default_factory=list)
    tasks: list[asyncio.Task[Any]] = field(default_factory=list)
    pidfd: int | None = None
    ready_info: dict[str, Any] | None = None
    models: dict[str, Mapping[str, Any]] = field(default_factory=dict)
    returncode: int | None = None
    exit_seen: bool = False
    doomed: bool = False            # it reported a fatal error and exits next
    stopping: str | None = None     # shutdown | drain | refused | start_timeout
    hung: str | None = None         # the phase that made it hung
    usr1_sent: bool = False
    missed_pings: list[float] = field(default_factory=list)

    @property
    def pid(self) -> int:
        return self.popen.pid


# ---------------------------------------------------------------------------
# The client
# ---------------------------------------------------------------------------

class WorkerClient:
    """Starts, drives and replaces one host process (§8.13). See the module docstring.

    Every method runs on the engine's event loop; hosts are spawned from that thread (§3.2).
    Command options (``**opts``): ``on_progress``, ``on_lease`` and ``on_late`` (each called with
    the event), ``lease_wait_s``, ``fault`` (fake mode only), ``req_id`` (minted when absent),
    ``max_hold_s`` (§10's cap on a section's bound) and ``audio_s`` (an ``asr.transcribe``
    input's length, for its unleased bound; read from the file's header when absent).
    ``on_late`` gets the terminal event of a command that made the host hung or whose caller
    gave up, or ``{"ev": "exited", "req_id", "cmd", "returncode", "exit", "signal", "stderr",
    "in_section"}`` when the process ends first.
    """

    def __init__(self, paths: Paths, *, host: str, fake: bool, device: Literal["cuda", "cpu"],
                 log: Callable[[str], None], lease: LeaseHandle | None) -> None:
        if host not in registry.HOSTS:
            raise ValueError(f"unknown host {host!r}; hosts: {sorted(registry.HOSTS)}")
        if device not in P.READY_DEVICES:
            raise ValueError(f"device must be 'cuda' or 'cpu', not {device!r}")
        if device == "cpu" and host != NQ_HOST:
            raise ValueError(f"{host} is a GPU host; only the NQ worker has a CPU placement")
        if device == "cuda" and lease is None:
            raise ValueError(f"the {host} host is a GPU process and needs its lease handle (§10.3.2)")
        if device == "cpu" and lease is not None:
            raise ValueError("the CPU NQ worker never gets a lease fd (§10.3.2)")
        self.paths = paths
        self.host = host
        self.fake = bool(fake)
        self.device: Literal["cuda", "cpu"] = device
        self.lease = lease
        self.cpu_nq = host == NQ_HOST and device == "cpu"
        self.env_name = FAKE_ENV if self.fake else host
        self.time_scale = _time_scale(self.fake)
        self.loaded: dict[str, dict[str, Any]] = {}
        self._log_sink = log
        self._proc: _Process | None = None
        self._last: _Process | None = None
        self._starting: asyncio.Task[dict[str, Any]] | None = None
        self._turnstile = _Turnstile()
        self._pending: dict[str, _Command] = {}
        self._minted = 0

    # -- public state ------------------------------------------------------------------------

    @property
    def state(self) -> State:
        proc = self._proc
        if proc is None or proc.returncode is not None:
            return "starting" if self._starting is not None else "stopped"
        if proc.hung is not None:
            return "hung"
        if proc.stopping is not None or proc.doomed:
            return "stopping"
        if proc.ready_info is None:
            return "starting"
        return "busy" if any(c.ordered and not c.internal for c in proc.outstanding) else "idle"

    @property
    def pid(self) -> int | None:
        proc = self._proc
        return None if proc is None else proc.pid

    @property
    def ready_info(self) -> dict[str, Any] | None:
        proc = self._proc
        return None if proc is None else proc.ready_info

    @property
    def stderr_tail(self) -> list[str]:
        """The last host stderr lines (redacted): the live process's, else the last one's."""
        proc = self._proc or self._last
        return [] if proc is None else list(proc.stderr_tail)

    @property
    def returncode(self) -> int | None:
        """The exit code of the last process that exited."""
        return None if self._last is None else self._last.returncode

    @property
    def missed_pings(self) -> list[float]:
        """Wall times of pings the live process didn't answer within the bound (§8.11.2)."""
        proc = self._proc
        return [] if proc is None else list(proc.missed_pings)

    # -- commands ----------------------------------------------------------------------------

    async def start(self) -> dict[str, Any]:
        """The host's checked ``ready`` event, starting a process if none runs (§8.5).

        Raises ``WorkerError``: ``not_installed``, ``start_timeout``, ``protocol_mismatch``,
        ``wrong_mode``, ``code_mismatch``, ``env_mismatch``, ``cuda_at_start``, ``exited``, a
        host's own start-up error, or ``hung``. For a GPU process the caller holds the lease."""
        proc = await self._ensure_started()
        assert proc.ready_info is not None
        return proc.ready_info

    async def load(self, model_key: str, *, evict: Sequence[str] = (), **opts: Any) -> dict[str, Any]:
        """``load`` (§8.7.1); the ``done`` event."""
        fields: dict[str, Any] = {"model_key": model_key}
        if evict:
            fields["evict"] = list(evict)
        return await self._request("load", fields, opts)

    async def unload(self, model_keys: Sequence[str] | None = None, **opts: Any) -> dict[str, Any]:
        """``unload`` (§8.7.2); None unloads every model."""
        fields: dict[str, Any] = {} if model_keys is None else {"model_keys": list(model_keys)}
        return await self._request("unload", fields, opts)

    async def prepare_voice(self, cmd: Mapping[str, Any], **opts: Any) -> dict[str, Any]:
        """``voice.prepare`` (§8.7.3): ``cmd`` holds its fields."""
        return await self._request("voice.prepare", _fields(cmd, "voice.prepare"), opts)

    async def generate(self, cmd: Mapping[str, Any], **opts: Any) -> dict[str, Any]:
        """``tts.generate`` (§8.7.4): ``cmd`` holds its fields."""
        return await self._request("tts.generate", _fields(cmd, "tts.generate"), opts)

    async def transcribe(self, cmd: Mapping[str, Any], **opts: Any) -> dict[str, Any]:
        """``asr.transcribe`` (§8.7.5): ``cmd`` holds its fields."""
        return await self._request("asr.transcribe", _fields(cmd, "asr.transcribe"), opts)

    async def request(self, command: Mapping[str, Any], **opts: Any) -> dict[str, Any]:
        """Any of :data:`REQUEST_COMMANDS` given whole, ``cmd`` included (for the pool and the
        arbiter, which hold commands as §8 dicts)."""
        name = command.get("cmd")
        if name not in REQUEST_COMMANDS:
            raise ValueError(f"cmd must be one of {REQUEST_COMMANDS}, not {name!r}")
        return await self._request(name, _fields(command, name), opts)

    async def cancel(self, req_id: str) -> bool:
        """Cancel ``req_id`` (§8.11.1) without waiting for it; False when it isn't outstanding.

        One still waiting in the client is never sent and raises ``Cancelled(at="queued")``.
        One sent gets a ``cancel`` (bypassing the turn); its own call then ends with the host's
        terminal event. Outside a section the host has 10 s to end it, else it is ``hung``."""
        pending = self._pending.get(req_id)
        if pending is not None and not pending.sent:
            pending.cancel_requested = True
            if pending.ticket is not None:
                self._turnstile.withdraw(pending.ticket, Cancelled(req_id, "queued"))
            self._log(f"{pending.cmd} {req_id} cancelled before it was sent")
            return True
        proc = self._proc
        command = self._outstanding(proc, req_id) if proc is not None else None
        if proc is None or command is None or command.internal or not command.ordered:
            return False
        if not command.cancel_requested:
            self._send_cancel(proc, command)
        return True

    async def ping(self) -> dict[str, Any] | None:
        """The host's ``ping`` answer (§8.7.7), bypassing the turn. None when no process is
        ready (it never starts one) or it doesn't answer within 5 s: a miss is logged and
        recorded (:attr:`missed_pings`), and isn't a failure by itself (§8.11.2)."""
        proc = self._proc
        if proc is None or proc.ready_info is None or proc.exit_seen or proc.stdin is None:
            return None
        command = self._make_command("ping", {}, {})
        self._send(proc, command)
        bound = PING_BOUND_S * self.time_scale
        try:
            return await asyncio.wait_for(asyncio.shield(command.future), bound)
        except TimeoutError:
            command.abandoned = True
            proc.missed_pings.append(time.time())
            self._log(f"ping {command.req_id} had no answer within {bound:g} s; recorded, not a "
                      "failure by itself", proc)
            return None
        except WorkerError:
            return None
        except asyncio.CancelledError:
            command.abandoned = True
            raise

    async def stop(self) -> int | None:
        """``shutdown`` (§8.7.8), then wait up to ``shutdown_s`` for the exit; the exit code, or
        None when no process ran. Never kills: past the bound the host is ``hung`` and
        ``WorkerError("hung")`` is raised. A hung host is sent nothing (the same error). For a
        GPU process the caller holds the lease."""
        task = self._starting
        if task is not None:
            try:
                await asyncio.shield(task)
            except WorkerError:
                pass
        proc = self._proc
        if proc is None:
            return None
        if proc.hung is not None:
            raise self._hung_refusal(proc, None, "shutdown")
        if proc.stopping is None and not proc.doomed:
            proc.stopping = "shutdown"
            self._send(proc, self._make_command("shutdown", {}, {}, internal=True))
            self._log("asked to shut down", proc)
        bound = proc.limits["shutdown_s"]
        if not await self._exit_within(proc, bound):
            raise self._hang(proc, None, "shutdown", bound)
        return proc.returncode

    async def wait_exit(self, timeout: float | None = None) -> int | None:
        """Wait for the live process to exit and return its exit code; sends nothing. With no
        live process, the last one's code (None if there was none). None after ``timeout``."""
        proc = self._proc or self._last
        if proc is None:
            return None
        if timeout is None:
            await proc.exited.wait()
        elif not await self._exit_within(proc, timeout):
            return None
        return proc.returncode

    def request_drain(self) -> None:
        """Ask the live process to drain (§8.11.4) with SIGTERM. Never a kill."""
        proc = self._proc
        if proc is None or proc.exit_seen:
            return
        if proc.stopping is None:
            proc.stopping = "drain"
        self._log("asked to drain (SIGTERM)", proc)
        self._signal(proc, signal.SIGTERM)

    def dump_stacks(self) -> None:
        """SIGUSR1: the host writes every thread's stack to stderr (§8.11.5)."""
        proc = self._proc
        if proc is not None and not proc.exit_seen:
            self._signal(proc, signal.SIGUSR1)

    # -- requests ------------------------------------------------------------------------------

    def _make_command(self, cmd: str, fields: Mapping[str, Any], opts: Mapping[str, Any], *,
                      internal: bool = False) -> _Command:
        unknown = set(opts) - OPTIONS
        if unknown:
            raise TypeError(f"unknown option(s): {', '.join(sorted(unknown))}")
        req_id = opts.get("req_id") or fields.get("req_id") or self._mint()
        if not isinstance(req_id, str) or not P.REQ_ID_RE.fullmatch(req_id):
            raise WorkerError("bad_request", f"req_id must be 1-64 characters of [a-z0-9_.:-], "
                                             f"not {req_id!r}")
        payload: dict[str, Any] = {"cmd": cmd, **{k: v for k, v in fields.items() if k != "req_id"},
                                   "req_id": req_id}
        for name in ("on_progress", "on_lease", "on_late"):
            if opts.get(name) is not None and not callable(opts[name]):
                raise TypeError(f"{name} must be callable")
        if opts.get("on_progress") is not None:
            payload["progress"] = True
        wait = opts.get("lease_wait_s")
        if wait is not None:
            if not (_is_num(wait) and wait >= 0):
                raise ValueError(f"lease_wait_s must be a number of seconds or None, not {wait!r}")
            payload["lease_wait_s"] = float(wait)
        fault = opts.get("fault")
        if fault is not None:
            if not self.fake:
                raise WorkerError("bad_request", "faults are honoured only in fake mode (§9.5)",
                                  req_id=req_id)
            payload["fault"] = [dict(f) for f in fault]
        cap = opts.get("max_hold_s")
        if cap is not None and not (_is_num(cap) and cap > 0):
            raise ValueError(f"max_hold_s must be a positive number of seconds, not {cap!r}")
        audio_s = opts.get("audio_s")
        if audio_s is not None and not (_is_num(audio_s) and audio_s >= 0):
            raise ValueError(f"audio_s must be a number of seconds, not {audio_s!r}")
        if cmd == "asr.transcribe" and audio_s is None:
            audio_s = _audio_seconds(fields.get("audio"))
        try:
            line = P.encode_line(payload)
        except P.EventError as exc:
            raise WorkerError("bad_request", f"{cmd} {exc}", req_id=req_id) from None
        text = fields.get("text")
        model_key = fields.get("model_key")
        return _Command(cmd=cmd, req_id=req_id, line=line,
                        future=asyncio.get_running_loop().create_future(),
                        model_key=model_key if isinstance(model_key, str) else None,
                        text_chars=len(text) if isinstance(text, str) else 0,
                        audio_s=None if audio_s is None else float(audio_s),
                        hold_cap_s=None if cap is None else float(cap),
                        on_progress=opts.get("on_progress"), on_lease=opts.get("on_lease"),
                        on_late=opts.get("on_late"), internal=internal)

    def _mint(self) -> str:
        used = self._proc.used_ids if self._proc is not None else set()
        while True:
            self._minted += 1
            req_id = f"{CLIENT_REQ_PREFIX}{self._minted}"
            if req_id not in used and req_id not in self._pending:
                return req_id

    async def _request(self, cmd: str, fields: Mapping[str, Any],
                       opts: Mapping[str, Any]) -> dict[str, Any]:
        command = self._make_command(cmd, fields, opts)
        req_id = command.req_id
        if req_id in self._pending:
            raise WorkerError("bad_request", f"req_id {req_id!r} is already waiting to be sent",
                              req_id=req_id)
        command.ticket = asyncio.get_running_loop().create_future()
        self._pending[req_id] = command
        try:
            await self._turnstile.enter(command.ticket)
            try:
                if command.cancel_requested:
                    raise Cancelled(req_id, "queued")
                live = self._proc
                if live is not None and live.hung is not None:
                    raise self._hung_refusal(live, req_id, f"{cmd} {req_id}")
                proc = await self._ensure_started()
                if command.cancel_requested:
                    raise Cancelled(req_id, "queued")
                if req_id in proc.used_ids:
                    raise WorkerError("bad_request", f"req_id {req_id!r} was already used with "
                                                     "this host process", req_id=req_id)
                self._send(proc, command)
                del self._pending[req_id]
                try:
                    return await command.future
                except asyncio.CancelledError:
                    # The caller gave up: stop the host's work, keep the command in line (G6).
                    command.abandoned = True
                    if (command in proc.outstanding and command.cmd in P.CANCELLABLE_COMMANDS
                            and not command.cancel_requested and not proc.exit_seen):
                        self._send_cancel(proc, command)
                    raise
            finally:
                self._turnstile.leave()
        finally:
            if self._pending.get(req_id) is command:
                del self._pending[req_id]

    def _send(self, proc: _Process, command: _Command) -> None:
        """Queue one command line for the host: never blocks (§8.13). A write that fails leaves
        the command outstanding; the process's exit then fails it with ``exited``."""
        proc.used_ids.add(command.req_id)
        proc.outstanding.append(command)
        command.sent = True
        self._write(proc, command.line)
        if command.ordered and self._head(proc) is command:
            self._start_clock(proc, command)

    def _write(self, proc: _Process, line: bytes) -> None:
        stdin = proc.stdin
        if stdin is None or stdin.is_closing():
            self._log(f"can't send {line[:80]!r}: its input is closed", proc)
            return
        try:
            stdin.write(line)
        except (ConnectionError, RuntimeError, OSError) as exc:
            self._log(f"can't send {line[:80]!r}: {exc}", proc)

    def _send_cancel(self, proc: _Process, target: _Command) -> None:
        target.cancel_requested = True
        self._send(proc, self._make_command("cancel", {"target": target.req_id}, {}, internal=True))
        if not target.in_section and target.hung_at is None:
            bound = CANCEL_BOUND_S * self.time_scale
            loop = asyncio.get_running_loop()
            target.cancel_timer = loop.call_later(bound, self._expired, proc, target, "cancel", bound)

    @staticmethod
    def _outstanding(proc: _Process | None, req_id: Any) -> _Command | None:
        if proc is None or not isinstance(req_id, str):
            return None
        return next((c for c in proc.outstanding if c.req_id == req_id), None)

    @staticmethod
    def _head(proc: _Process) -> _Command | None:
        return next((c for c in proc.outstanding if c.ordered), None)

    # -- clocks (§8.11.2) ------------------------------------------------------------------------

    def _limits_for(self, proc: _Process, model_key: str | None) -> dict[str, float]:
        merged = dict(proc.limits)
        model = proc.models.get(model_key) if model_key else None
        limits = model.get("limits") if model is not None else None
        if isinstance(limits, Mapping):
            merged.update({k: float(v) for k, v in limits.items() if _is_num(v)})
        return merged

    def _command_bound(self, proc: _Process, command: _Command) -> float:
        """A command's bound from ``ready.limits`` and its model's ``limits`` (§8.11.2), the
        same formulas a host uses for ``max_hold_s``."""
        lim = self._limits_for(proc, command.model_key)
        if command.cmd == "tts.generate":
            return lim["generate_base_s"] + lim["generate_s_per_char"] * command.text_chars
        if command.cmd == "asr.transcribe":
            return (lim["transcribe_base_s"]
                    + lim["transcribe_s_per_audio_s"] * (command.audio_s or 0.0))
        key = {"load": "load_s", "voice.prepare": "prepare_s", "unload": "unload_s"}
        return lim[key.get(command.cmd, "shutdown_s")]

    def _start_clock(self, proc: _Process, command: _Command) -> None:
        """The unleased clock of the command the host can start now (§8.11.2: from its send, or
        from the end of the command before it). ``shutdown``'s bound is :meth:`stop`'s."""
        if command.clock is None and command.hung_at is None and command.cmd != "shutdown":
            self._arm(proc, command, self._command_bound(proc, command), "send")

    def _arm(self, proc: _Process, command: _Command, bound: float, clock: str) -> None:
        self._disarm(command, cancel_too=False)
        command.clock, command.bound_s = clock, bound
        loop = asyncio.get_running_loop()
        command.timer = loop.call_later(bound, self._expired, proc, command, clock, bound)

    @staticmethod
    def _disarm(command: _Command, *, cancel_too: bool = True) -> None:
        if command.timer is not None:
            command.timer.cancel()
            command.timer = None
        if cancel_too and command.cancel_timer is not None:
            command.cancel_timer.cancel()
            command.cancel_timer = None

    def _expired(self, proc: _Process, command: _Command, phase: str, bound: float) -> None:
        if proc.exit_seen or command not in proc.outstanding or command.hung_at is not None:
            return
        self._hang(proc, command, phase, bound)

    def _hang(self, proc: _Process, command: _Command | None, phase: str,
              bound: float) -> WorkerError:
        """§8.11.2's ``hung``: raise to the caller, mark the host, SIGUSR1 once, nothing else."""
        what = f"{command.cmd} {command.req_id}" if command is not None else phase
        details: dict[str, Any] = {"phase": phase, "bound_s": round(bound, 3), "pid": proc.pid,
                                   "missed_pings": len(proc.missed_pings)}
        if command is not None:
            command.hung_at = asyncio.get_running_loop().time()
            self._disarm(command)
            details.update(cmd=command.cmd, in_section=command.in_section)
        if proc.hung is None:
            proc.hung = phase
        self._log(f"hung: {what} had no answer within its {phase} bound of {bound:g} s "
                  "(§8.11.2); it is never killed, and nothing more is sent to it", proc)
        if not proc.usr1_sent:
            proc.usr1_sent = self._signal(proc, signal.SIGUSR1)
            self._log("sent SIGUSR1 for its stacks", proc)
        error = WorkerError("hung", f"The {self.host} host didn't answer {what} within "
                                    f"{bound:g} s; it is hung.",
                            req_id=None if command is None else command.req_id, details=details)
        if command is not None and command.waited_for:
            _fail(command.future, error)
        return error

    def _hung_refusal(self, proc: _Process, req_id: str | None, what: str) -> WorkerError:
        return WorkerError("hung", f"The {self.host} host is hung ({proc.hung}); {what} was not "
                                   "sent.", req_id=req_id,
                           details={"phase": proc.hung, "pid": proc.pid, "refused": True})

    # -- process lifecycle ---------------------------------------------------------------------

    async def _ensure_started(self) -> _Process:
        """The ready process, starting one when none runs (a fresh process on the next call
        after one exits)."""
        while True:
            task = self._starting
            if task is None:
                proc = self._proc
                if proc is None:
                    task = asyncio.get_running_loop().create_task(
                        self._start_process(), name=f"vp-host-{self.host}-start")
                    task.add_done_callback(_retrieve)
                    self._starting = task
                elif proc.hung is not None:
                    raise self._hung_refusal(proc, None, "the command")
                elif proc.stopping is not None or proc.doomed:
                    await self._exit_or_hang(proc, proc.limits["shutdown_s"], "exit")
                    continue
                elif proc.ready_info is not None:
                    return proc
                else:   # alive, not ready and not starting: its start was abandoned
                    raise WorkerError("internal", f"the {self.host} host is in no usable state",
                                      fatal=True)
            await asyncio.shield(task)

    async def _start_process(self) -> dict[str, Any]:
        try:
            proc = await self._spawn()
            return await self._await_ready(proc)
        finally:
            self._starting = None

    def _python(self) -> str:
        if self.fake:
            return sys.executable
        python = env_python(self.paths, self.env_name)
        if not python.exists():
            raise WorkerError("not_installed",
                              f"The {self.env_name} environment isn't installed. In WSL run: "
                              f"{setup_command(self.env_name)}", fatal=True,
                              details={"env": self.env_name, "python": str(python)})
        return str(python)

    def _lease_fd(self) -> int | None:
        if self.lease is None:
            return None
        fd = self.lease.fd
        if not isinstance(fd, int) or isinstance(fd, bool) or fd < 0:
            raise WorkerError("internal", f"the lease handle has no usable fd ({fd!r})", fatal=True)
        return fd

    def _argv(self, python: str, lease_fd: int | None) -> list[str]:
        """§8.2's command line: ``-s``, the module, ``--home``, and the placement's options."""
        nq = self.host == NQ_HOST
        argv = [python, "-s", "-m", NQ_MODULE if nq else TTS_MODULE]
        if not nq:
            argv += ["--host", self.host]
        argv += ["--home", str(self.paths.app_home)]
        if nq:
            argv += ["--device", self.device]
        if self.fake:
            argv.append("--fake")
        if lease_fd is not None:
            argv += ["--lease-fd", str(lease_fd)]
        if self.cpu_nq:
            argv += ["--oom-score-adj", str(CPU_NQ_OOM_SCORE_ADJ)]
        return argv

    def _environment(self, lease_fd: int | None, host_env: Mapping[str, str]) -> dict[str, str]:
        """Built from nothing (§8.2, §5.4.5) by ``hostenv.build``, plus the model cache and the
        lease fd. Real mode adds the lock's ``host_env`` and drops the fake-only variables."""
        lock_env = dict(host_env)
        if self.host == NQ_HOST and not self.cpu_nq:
            # §14.8's table: the nq lock's CUDA_VISIBLE_DEVICES="" is for CPU mode only, where
            # hostenv sets it anyway; a GPU nq host must see the card (w1-nq-probe; decided by
            # Claude 2026-12-16, owner to review).
            lock_env.pop("CUDA_VISIBLE_DEVICES", None)
        extra = {**lock_env, MODELS_ENV: str(self.paths.models_dir)}
        if lease_fd is not None:
            extra[P.LEASE_FD_ENV] = str(lease_fd)
        try:
            env = hostenv.build(self.paths, self.env_name, self.host, cpu=self.cpu_nq, extra=extra)
        except hostenv.EnvNotAllowed as exc:
            raise WorkerError(exc.code, str(exc), fatal=True, details={"names": exc.names}) from None
        except OSError as exc:
            raise WorkerError("internal", f"can't prepare the {self.host} host's environment: "
                                          f"{exc}", fatal=True) from exc
        if lease_fd is None:
            env.pop(P.LEASE_FD_ENV, None)
        if not self.fake:
            for name in [n for n in env if n.startswith("VOXPOP_FAKE_")]:
                del env[name]
        return env

    async def _spawn(self) -> _Process:
        loop = asyncio.get_running_loop()
        python = self._python()
        lease_fd = self._lease_fd()
        env_lock, host_env = (None, {}) if self.fake else expected_env_lock(self.env_name)
        env = self._environment(lease_fd, host_env)
        argv = self._argv(python, lease_fd)
        try:
            self.paths.tmp_dir.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise WorkerError("internal", f"can't create {self.paths.tmp_dir}: {exc}",
                              fatal=True) from exc
        try:
            # On the loop thread (§3.2); a new session, so no terminal signal reaches it (§8.2).
            popen = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     stderr=subprocess.PIPE, cwd=ENGINE_DIR, env=env,
                                     pass_fds=() if lease_fd is None else (lease_fd,),
                                     close_fds=True, start_new_session=True, bufsize=0)
        except (OSError, ValueError) as exc:
            raise WorkerError("internal", f"can't start the {self.host} host: {exc}",
                              fatal=True) from exc
        proc = _Process(popen=popen, argv=argv, lease_fd=lease_fd,
                        first_event=loop.create_future(),
                        limits=P.default_limits(self.fake, self.time_scale),
                        expected_env_lock=env_lock)
        self._proc = proc
        self.loaded = {}
        self._watch_exit(proc, loop)
        try:
            await self._connect(proc, loop)
        except BaseException as exc:
            # Nobody can talk to it: close its stdin, so it drains (it has no CUDA context
            # before ready); its exit is still watched. Never a kill.
            proc.stopping = "drain"
            for transport in proc.transports:       # those made so far leave the selector first
                try:
                    transport.close()
                except Exception:  # noqa: BLE001
                    pass
            for pipe in (popen.stdin, popen.stdout, popen.stderr):
                try:
                    if pipe is not None:
                        pipe.close()
                except OSError:
                    pass
            if isinstance(exc, Exception):
                raise WorkerError("internal", f"can't connect to the {self.host} host: {exc}",
                                  fatal=True) from exc
            raise
        mode = "fake" if self.fake else "real"
        lease_text = f", lease fd {lease_fd}" if lease_fd is not None else ""
        self._log(f"starting ({mode} mode, {self.device}{lease_text})", proc)
        return proc

    async def _connect(self, proc: _Process, loop: asyncio.AbstractEventLoop) -> None:
        popen = proc.popen
        assert popen.stdin is not None and popen.stdout is not None and popen.stderr is not None
        out = asyncio.StreamReader(limit=P.MAX_LINE_BYTES, loop=loop)
        err = asyncio.StreamReader(limit=P.MAX_LINE_BYTES, loop=loop)
        t_out, _ = await loop.connect_read_pipe(
            lambda: asyncio.StreamReaderProtocol(out, loop=loop), popen.stdout)
        proc.transports.append(t_out)
        t_err, _ = await loop.connect_read_pipe(
            lambda: asyncio.StreamReaderProtocol(err, loop=loop), popen.stderr)
        proc.transports.append(t_err)
        t_in, _ = await loop.connect_write_pipe(asyncio.Protocol, popen.stdin)
        proc.transports.append(t_in)
        proc.stdin = t_in
        pid = proc.pid
        proc.tasks += [loop.create_task(self._read_stdout(proc, out), name=f"vp-host-{pid}-stdout"),
                       loop.create_task(self._read_stderr(proc, err), name=f"vp-host-{pid}-stderr")]

    async def _await_ready(self, proc: _Process) -> dict[str, Any]:
        """§8.5: ``ready`` within ``start_s``, checked; on a failed check ``shutdown`` and the
        exit before the code is raised. A start timeout asks for a drain (SIGTERM). In fake mode
        the scaled ``start_s`` has a floor: no time scale shrinks Python's own start-up."""
        start_s = proc.limits["start_s"]
        if self.fake:
            start_s = max(start_s, FAKE_START_FLOOR_S)
        try:
            first = await asyncio.wait_for(asyncio.shield(proc.first_event), start_s)
        except TimeoutError:
            proc.stopping = "start_timeout"
            self._log(f"sent no ready within {start_s:g} s; asking it to drain (SIGTERM)", proc)
            self._signal(proc, signal.SIGTERM)
            grace = START_GRACE_S * self.time_scale
            if await self._exit_within(proc, grace):
                raise WorkerError("start_timeout", f"The {self.host} host didn't start within "
                                                   f"{start_s:g} s.", fatal=True,
                                  details=self._exit_details(proc)) from None
            raise self._hang(proc, None, "start", start_s + grace) from None
        if first.get("ev") == "error":       # a refused start-up: it exits 1 next (§8.11.3)
            proc.doomed = True
            error = _host_error(first, fatal=True)
            self._log(f"refused to start: {error.code}: {error.message}", proc)
            await self._exit_or_hang(proc, proc.limits["shutdown_s"], "start")
            error.details.update(self._exit_details(proc))
            raise error
        problem = P.check_ready(first, host=self.host, fake=self.fake, device=self.device,
                                code_sha256=engine_code_sha256(),
                                registry_sha256=registry.registry_sha256(self.host, fake=self.fake),
                                env_lock_sha256=proc.expected_env_lock, cpu_nq=self.cpu_nq)
        self._adopt(proc, first)
        if problem is not None:
            code, message = problem
            proc.stopping = "refused"
            self._log(f"refused: {code}: {message}; sending shutdown", proc)
            self._send(proc, self._make_command("shutdown", {}, {}, internal=True))
            bound = proc.limits["shutdown_s"]
            if not await self._exit_within(proc, bound):
                error = self._hang(proc, None, "shutdown", bound)
                error.details["refused"] = code
                raise error
            raise WorkerError(code, message, fatal=True, details=self._exit_details(proc))
        proc.ready_info = first
        self._log(f"ready (env {first.get('env')}, python {first.get('python')})", proc)
        return first

    def _adopt(self, proc: _Process, ready: Mapping[str, Any]) -> None:
        """The host's own bounds and models, as far as they are well formed."""
        limits = ready.get("limits")
        if isinstance(limits, Mapping):
            proc.limits.update({k: float(v) for k, v in limits.items()
                                if isinstance(k, str) and _is_num(v) and v > 0})
        models = ready.get("models")
        if isinstance(models, list):
            proc.models = {m["model_key"]: m for m in models
                           if isinstance(m, Mapping) and isinstance(m.get("model_key"), str)}

    async def _exit_within(self, proc: _Process, bound: float) -> bool:
        if proc.exited.is_set():
            return True
        try:
            await asyncio.wait_for(proc.exited.wait(), bound)
        except TimeoutError:
            return False
        return True

    async def _exit_or_hang(self, proc: _Process, bound: float, phase: str) -> None:
        if not await self._exit_within(proc, bound):
            raise self._hang(proc, None, phase, bound)

    def _exit_details(self, proc: _Process) -> dict[str, Any]:
        rc = proc.returncode
        return {"returncode": rc, "exit": P.describe_exit(rc), "signal": _signal_name(rc),
                "stderr": proc.stderr_tail[-1] if proc.stderr_tail else None}

    # -- signals ----------------------------------------------------------------------------------

    def _signal(self, proc: _Process, sig: signal.Signals) -> bool:
        """Send SIGTERM or SIGUSR1 to the live process: through its pidfd, so a recycled pid is
        never signalled. There is deliberately no way to send anything else."""
        if sig not in SIGNALS_SENT:
            raise ValueError(f"the worker client never sends {sig!r} (§8.13)")
        if proc.exit_seen:
            return False
        try:
            if proc.pidfd is not None:
                signal.pidfd_send_signal(proc.pidfd, sig)
            else:
                proc.popen.send_signal(sig)
        except ProcessLookupError:
            return False
        except OSError as exc:
            self._log(f"can't send {sig.name}: {exc}", proc)
            return False
        return True

    # -- exit -------------------------------------------------------------------------------------

    def _watch_exit(self, proc: _Process, loop: asyncio.AbstractEventLoop) -> None:
        try:
            proc.pidfd = os.pidfd_open(proc.pid)
        except (AttributeError, OSError):
            proc.pidfd = None
        if proc.pidfd is not None:
            loop.add_reader(proc.pidfd, self._pidfd_readable, proc, loop)
            return
        threading.Thread(target=self._wait_in_thread, args=(proc, loop), daemon=True,
                         name=f"vp-host-{proc.pid}-wait").start()

    def _pidfd_readable(self, proc: _Process, loop: asyncio.AbstractEventLoop) -> None:
        returncode = proc.popen.poll()
        if returncode is None:
            return                          # not yet; the pidfd stays watched
        if proc.pidfd is not None:
            loop.remove_reader(proc.pidfd)
        self._exit_noticed(proc, loop, returncode)

    def _wait_in_thread(self, proc: _Process, loop: asyncio.AbstractEventLoop) -> None:
        returncode = proc.popen.wait()
        try:
            loop.call_soon_threadsafe(self._exit_noticed, proc, loop, returncode)
        except RuntimeError:
            pass                            # the loop is closed: nobody is left to tell

    def _exit_noticed(self, proc: _Process, loop: asyncio.AbstractEventLoop,
                      returncode: int) -> None:
        if proc.exit_seen:
            return
        proc.exit_seen = True
        self._disarm_all(proc)
        proc.tasks.append(loop.create_task(self._finish_exit(proc, returncode),
                                           name=f"vp-host-{proc.pid}-exit"))

    async def _finish_exit(self, proc: _Process, returncode: int) -> None:
        for done in (proc.stdout_done, proc.stderr_done):    # events written before the exit
            if not done.is_set():
                try:
                    await asyncio.wait_for(done.wait(), EXIT_READ_GRACE_S)
                except TimeoutError:
                    pass                    # a child of the host still holds the pipe
        self._on_exit(proc, returncode)

    @staticmethod
    def _disarm_all(proc: _Process) -> None:
        for command in proc.outstanding:
            WorkerClient._disarm(command)

    def _on_exit(self, proc: _Process, returncode: int) -> None:
        """The process is gone: fail what it left unanswered (``exited``), forget it."""
        proc.returncode = returncode
        try:
            self._release(proc)
            self._fail_outstanding(proc, returncode)
        finally:
            proc.outstanding.clear()
            if self._proc is proc:
                self._proc = None
                self.loaded = {}
            self._last = proc
            proc.exited.set()

    @staticmethod
    def _release(proc: _Process) -> None:
        """Stop the readers and close the pipes and the pidfd of a process that has exited."""
        WorkerClient._disarm_all(proc)
        current = asyncio.current_task()
        for task in proc.tasks:
            if task is not current and not task.done():
                task.cancel()
        for transport in proc.transports:
            if transport.is_closing():
                continue                    # a pipe transport closes itself at EOF or EPIPE
            try:
                if isinstance(transport, asyncio.WriteTransport):
                    transport.abort()
                else:
                    transport.close()
            except Exception:  # noqa: BLE001 - nothing is left to tell
                pass
        if proc.pidfd is not None:
            try:
                os.close(proc.pidfd)
            except OSError:
                pass
            proc.pidfd = None

    def _fail_outstanding(self, proc: _Process, returncode: int) -> None:
        details = self._exit_details(proc)
        detail = details["exit"] + (f"; last log line: {details['stderr']}"
                                    if details["stderr"] else "")
        _fail(proc.first_event, WorkerError(
            "exited", f"The {self.host} host exited during start-up ({detail}).", fatal=True,
            details=details))
        for command in list(proc.outstanding):
            if command.internal:
                continue
            if not command.waited_for:      # hung, or its caller gave up: tell on_late
                self._log(f"exited without answering {command.cmd} {command.req_id}, whose "
                          "caller had stopped waiting", proc)
                if command.on_late is not None:
                    self._call(command.on_late, {
                        "ev": "exited", "req_id": command.req_id, "cmd": command.cmd,
                        **details, "in_section": command.in_section}, "on_late", proc)
                continue
            _fail(command.future, WorkerError(
                "exited", f"The {self.host} host exited without answering {command.cmd} "
                          f"({detail}).", fatal=True, req_id=command.req_id,
                details={**details, "cmd": command.cmd, "in_section": command.in_section,
                         "requested": proc.stopping}))
        if proc.stopping == "shutdown" and returncode == P.EXIT_OK:
            self._log(f"stopped ({P.describe_exit(returncode)})", proc)
        elif proc.doomed:
            self._log(f"exited after a fatal error ({detail})", proc)
        elif proc.stopping is not None:
            self._log(f"exited ({detail}) after {proc.stopping}", proc)
        else:
            self._log(f"exited unexpectedly ({detail})", proc)

    # -- reading ----------------------------------------------------------------------------------

    async def _read_stdout(self, proc: _Process, reader: asyncio.StreamReader) -> None:
        try:
            while True:
                try:
                    line = await reader.readline()
                except ValueError:          # over 1 MiB (§8.4); the reader skipped past it
                    self._log("sent an event line over 1 MiB; ignored", proc)
                    continue
                if not line:
                    return
                if P.is_blank(line):
                    continue
                try:
                    event = P.decode_event(line)
                except P.FramingError as exc:
                    self._log(f"broke the protocol (a line that {exc}): {line[:200]!r}", proc)
                    continue
                try:
                    self._on_event(proc, event)
                except Exception as exc:  # noqa: BLE001 - a bug here must not stop the reader
                    self._log(f"internal error handling {line[:200]!r}: "
                              f"{type(exc).__name__}: {exc}", proc)
        finally:
            proc.stdout_done.set()

    async def _read_stderr(self, proc: _Process, reader: asyncio.StreamReader) -> None:
        try:
            while True:
                try:
                    line = await reader.readline()
                except ValueError:
                    self._log("a log line over 1 MiB was dropped", proc)
                    continue
                if not line:
                    return
                text = line.decode("utf-8", "replace").rstrip("\r\n")
                if not text.strip():
                    continue
                proc.stderr_tail.append(redact_text(text))
                self._emit(P.stderr_log_line(self.host, proc.pid, text))
        finally:
            proc.stderr_done.set()

    def _on_event(self, proc: _Process, event: dict[str, Any]) -> None:
        if not proc.first_event.done():     # ready, or a start-up error (checked by the start)
            proc.first_event.set_result(event)
            return
        ev = event["ev"]
        if ev == "ready":
            self._log("sent a second ready; ignored", proc)
            return
        if ev == "models":
            self._on_models(proc, event)
            return
        req_id = event.get("req_id")
        command = self._outstanding(proc, req_id)
        if ev in P.TERMINAL_EVENTS:
            if command is not None:
                self._finish(proc, command, event)
                return
            if ev == "error":               # §8.8 rule 4: answers no command; logged
                self._log(f"error answering no command: {event.get('code')}: "
                          f"{event.get('message')}", proc)
                if event.get("fatal") is True:
                    proc.doomed = True
            else:
                self._log(f"{ev} for {req_id!r} answers no outstanding command; ignored", proc)
        elif ev == "progress":
            if command is not None and command.on_progress is not None and command.waited_for:
                self._call(command.on_progress, event, "on_progress", proc)
        elif ev == "lease":
            if command is None:
                self._log(f"lease {event.get('state')} for {req_id!r}, which isn't outstanding",
                          proc)
            else:
                self._on_lease(proc, command, event)
        else:
            self._log(f"sent an unknown event {ev!r}; ignored", proc)

    def _on_models(self, proc: _Process, event: dict[str, Any]) -> None:
        loaded = event.get("loaded")
        if not isinstance(loaded, list) or self._proc is not proc:
            return
        self.loaded = {m["model_key"]: {"vram_mb": m.get("vram_mb"),
                                        "voices_cached": m.get("voices_cached")}
                       for m in loaded
                       if isinstance(m, Mapping) and isinstance(m.get("model_key"), str)}

    def _on_lease(self, proc: _Process, command: _Command, event: dict[str, Any]) -> None:
        state = event.get("state")
        if state == "waiting":
            # The engine takes the lease before a leased send (§10.3.2), so a host that waits
            # means the engine didn't, or another app took it: worth a line in the log.
            self._log(f"{command.cmd} {command.req_id} is waiting for the lease (holder "
                      f"{_holder_text(event.get('holder'))}); the engine should hold it before "
                      "sending (§10.3.2)", proc)
            if not command.in_section and command.hung_at is None:
                self._disarm(command, cancel_too=False)
                command.clock = "lease_wait"    # no client clock while waiting (§8.11.2)
        elif state == "acquired":
            command.in_section = True
            if command.hung_at is None:
                hold = event.get("max_hold_s")
                bound = float(hold) if _is_num(hold) and hold > 0 else \
                    self._command_bound(proc, command)
                if command.hold_cap_s is not None:
                    bound = min(bound, command.hold_cap_s)
                self._arm(proc, command, bound, "section")
                if command.cancel_timer is not None:     # in a section only its bound applies
                    command.cancel_timer.cancel()
                    command.cancel_timer = None
        elif state == "released":
            command.in_section = False
        if command.on_lease is not None and command.waited_for:
            self._call(command.on_lease, event, "on_lease", proc)

    def _finish(self, proc: _Process, command: _Command, event: dict[str, Any]) -> None:
        """``command``'s terminal event: its outcome, or a late answer (§8.11.2 item 4)."""
        proc.outstanding.remove(command)
        self._disarm(command)
        ev = event["ev"]
        if ev == "error" and event.get("fatal") is True:
            proc.doomed = True              # it exits next; the following call replaces it
        if command.internal:
            if ev == "error":
                self._log(f"{command.cmd} {command.req_id} failed: {event.get('code')}: "
                          f"{event.get('message')}", proc)
        elif command.hung_at is not None or not command.waited_for:
            self._late(proc, command, event)
        elif ev == "done":
            command.future.set_result(event)
        elif ev == "cancelled":
            _fail(command.future, Cancelled(command.req_id, str(event.get("at"))))
        else:
            _fail(command.future, _host_error(event))
        head = self._head(proc)
        if head is not None:
            self._start_clock(proc, head)

    def _late(self, proc: _Process, command: _Command, event: dict[str, Any]) -> None:
        loop = asyncio.get_running_loop()
        overrun = "" if command.hung_at is None else \
            f", {loop.time() - command.hung_at:.1f} s after it was marked hung"
        outcome = event["ev"] + (f" {event.get('code')}" if event["ev"] == "error" else "")
        self._log(f"late answer to {command.cmd} {command.req_id}: {outcome}{overrun}", proc)
        if command.on_late is not None:
            self._call(command.on_late, event, "on_late", proc)
        if (command.hung_at is not None and proc.hung in _COMMAND_PHASES
                and not any(c.hung_at is not None for c in proc.outstanding)):
            proc.hung = None
            proc.usr1_sent = False
            self._log("answered by itself; no longer hung", proc)

    # -- logging ----------------------------------------------------------------------------------

    def _call(self, callback: Callback, event: dict[str, Any], name: str,
              proc: _Process) -> None:
        try:
            callback(event)
        except Exception as exc:  # noqa: BLE001 - a caller's bug must not break supervision
            self._log(f"{name} callback failed: {type(exc).__name__}: {exc}", proc)

    def _log(self, message: str, proc: _Process | None = None) -> None:
        who = f"{self.host} host" + (f" {proc.pid}" if proc is not None else "")
        self._emit(redact_text(f"{who}: {message}"))

    def _emit(self, line: str) -> None:
        try:
            self._log_sink(line)
        except Exception:  # noqa: BLE001 - a broken log sink must not break supervision
            pass


def _fields(cmd: Mapping[str, Any], name: str) -> dict[str, Any]:
    given = cmd.get("cmd")
    if given is not None and given != name:
        raise ValueError(f"expected a {name} command, got cmd {given!r}")
    return {k: v for k, v in cmd.items() if k != "cmd"}


def _host_error(event: Mapping[str, Any], *, fatal: bool | None = None) -> WorkerError:
    """A host's ``error`` event as a ``WorkerError`` carrying its own code (§8.12.1)."""
    code = event.get("code") if isinstance(event.get("code"), str) else "internal"
    message = event.get("message") if isinstance(event.get("message"), str) else \
        "the host reported an error without a message"
    details = event.get("details") if isinstance(event.get("details"), Mapping) else {}
    req_id = event.get("req_id") if isinstance(event.get("req_id"), str) else None
    return WorkerError(code, message, fatal=bool(event.get("fatal") is True) if fatal is None
                       else fatal, req_id=req_id, details=details)


def _holder_text(holder: Any) -> str:
    if not isinstance(holder, Mapping):
        return "unknown"
    parts = [f"{k}={holder[k]}" for k in ("app", "pid", "purpose") if k in holder]
    return ", ".join(parts) or "unknown"
