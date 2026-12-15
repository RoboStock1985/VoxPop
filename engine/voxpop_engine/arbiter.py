"""The GPU arbiter (SPEC §10.5.1-§10.5.4): requests, priority classes, their order, and the
dispatch loop that sends at most one GPU-heavy command at a time across all of VoxPop's hosts
(PLAN §6 Rule 1). It replaces the sister app's ``WorkerPool`` and the GPU half of its scheduler.

The loop runs on the engine's event loop (§3.5), one request at a time (§10.5.4):

1. the next request by §10.5.3's order (``pick``); none -> the lane is idle until work arrives;
2. its host alive and ready (``HostPool.ensure_ready``; a Tier 1 switch tears the current host
   down first, §10.6.1). A cold request's model is loaded first, as its own section;
3. the lease on that host's OFD (``LeaseClient.start_wait``, on a ``vp-lease`` thread). A request
   of a lower rank arriving meanwhile withdraws the wait (the request keeps its place) and the
   loop restarts with the new one;
4. the guard where §10.8.1 requires it (a host's first ``load``, a handover from another app, or
   a re-check still owed). Not clear and not covered -> release, lane ``waiting_card``, re-check
   in 30 s;
5. admission (§10.7.3). Refused -> release, lane ``waiting_memory``, re-check in 10 s;
6. send; the command's timeout starts (§10.4.1). Its terminal event releases the lease (§10.3.6);
   a fatal error or an exit goes to the incident hook (§10.9) with the lease still held; a timeout
   marks the lane ``hung`` (§10.4.2) and keeps the lease until the host answers;
7. the turn-taking check (§10.3.7) is the next ``acquire``'s own: within 2.0 s of a release it
   yields to another app's live waiter note before trying.

Nothing pre-empts: a sent command is never cancelled to make room; only waiting requests are
reordered (PLAN §6 Rule 2). The hosts are reached only through ``HostPool`` and ``HostClient``:
``host_pool.wire_gpu`` wires the real pool (§8.13, §10.6; arbiter-hosts), and the core's tests use
stub clients. Choices this module makes where SPEC is silent are in
``docs/build/spec-errata/arbiter-core.md`` (and ``arbiter-hosts.md`` for the wiring's: a hung host
of the pool's stops all dispatch, ``own_lease_write``, the canary's ``canary`` section, and
§8.7.3's ``voice_unknown`` -> the request's ``prepare`` as a lifecycle step -> the generation once
more under ``<id>.r2``).

The lane, switch costs and the guard's verdicts (§10.5.5, §10.5.6, §10.8.6; arbiter-lane):

* every lane state is a condition with its own reason (``wedge``, a hung host, ``begin_recovery``
  or a running incident hook, ``pause``, a Tier 1 switch, a ``waiting_memory`` or ``waiting_card``
  episode, a lease wait, a command in flight); the lane shows the first that applies in
  ``LANE_STATES``' order (``shown_state``). ``gpu_status()`` builds §10.5.6's GPU status;
* a guard verdict leads to ``card_action``'s action: ``clear`` proceeds; activity always waits;
  residency proceeds only when every app listed has a remembered "proceed while loaded" choice
  (``unknown`` never has one) or a one-off ``proceed_once``; anything else releases the lease,
  shows ``waiting_card`` with one notice per episode, and checks again every 30 s;
* ``switch_cost`` and ``announce`` give §10.5.5's switch costs (medians to 90th percentiles, the
  host bounds before there are measurements), what a switch would pause, and the wait estimate.

Choices made there are in ``docs/build/spec-errata/arbiter-lane.md``.
"""
from __future__ import annotations

import asyncio
import itertools
import logging
import math
import statistics
import sys
from collections.abc import Awaitable, Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from types import MappingProxyType
from typing import Any, Final, Literal, Protocol

from . import admission as adm
from . import foreign_apps as fa
from . import guard as gd
from . import lease as ls
from . import protocol
from .gpu import Clock, SystemClock

log = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

# §10.5.2: the priority classes and their ranks; the lowest rank runs first.
RECOVERY: Final = "recovery"
INTERACTIVE: Final = "interactive"
PRODUCTION: Final = "production"
BACKGROUND: Final = "background"
PRIORITIES: Final[Mapping[str, int]] = MappingProxyType(
    {RECOVERY: 0, INTERACTIVE: 1, PRODUCTION: 2, BACKGROUND: 3})

# §10.5.1 `switch`: the owner's choice for a request that needs a Tier 1 switch (§10.5.5).
SWITCH_NOW: Final = "now"
SWITCH_AFTER_CHAPTER: Final = "after_chapter"
SWITCH_QUEUE: Final = "queue"
SWITCH_CHOICES: Final = (SWITCH_NOW, SWITCH_AFTER_CHAPTER, SWITCH_QUEUE)

# The GPU-heavy commands: each is sent inside its own lease section (§8.7, §10.3).
GPU_COMMANDS: Final = protocol.LEASED_COMMANDS
MODEL_COMMANDS: Final = frozenset({"load", "voice.prepare", "tts.generate", "asr.transcribe"})

MIN_RESIDENCY_S: Final = 600.0      # §10.5.3, §10.6.1: since the current host's last load
WARM_BOUND_S: Final = 600.0         # §10.5.3: a cold request waits behind warm ones at most this
LONG_CALL_S: Final = 120.0          # §10.5.1: a long_call's expected_s is over this (M4+)
CARD_RECHECK_S: Final = gd.RECHECK_S        # §10.5.4, §10.8.6: 30 s
MEMORY_RECHECK_S: Final = adm.RECHECK_S     # §10.5.4, §10.7.3: 10 s

# §10.5.6 lane states, each with the condition that raises it (see ``GpuArbiter._conditions``).
IDLE: Final = "idle"
RUNNING: Final = "running"
WAITING_LEASE: Final = "waiting_lease"
WAITING_CARD: Final = "waiting_card"
WAITING_MEMORY: Final = "waiting_memory"
SWITCHING: Final = "switching"
RECOVERING: Final = "recovering"
PAUSED: Final = "paused"
HUNG: Final = "hung"
WEDGED: Final = "wedged"
LANE_STATES: Final = (WEDGED, HUNG, RECOVERING, PAUSED, SWITCHING, WAITING_MEMORY, WAITING_CARD,
                      WAITING_LEASE, RUNNING, IDLE)     # §10.5.6's display order
PAUSE_REASONS: Final = ("owner", "restart", "breaker", "canary_failed", "oom", "versions_changed",
                        "suspend", "quit", "lease_problem", "wedged_previous_run")
# The paused lane's words, one per `pause_reason` (§10.5.6; the chip has its own, §18.8.3).
PAUSE_MESSAGES: Final[Mapping[str, str]] = MappingProxyType({
    "owner": "GPU work is paused",
    "restart": "GPU work queued before VoxPop started waits until you resume it",
    "breaker": "GPU work is paused after repeated GPU errors",
    "canary_failed": "GPU work is paused: the test line after a GPU error failed",
    "oom": "GPU work is paused: work items in a row ran out of GPU memory",
    "versions_changed": "GPU work is paused: the GPU driver or CUDA versions changed",
    "suspend": "Paused for sleep",
    "quit": "GPU work is paused: VoxPop is shutting down",
    "lease_problem": "GPU work is paused: VoxPop can't use the GPU lease safely",
    "wedged_previous_run": "GPU work is paused: the GPU needed a WSL restart when VoxPop last ran",
})
WEDGED_MESSAGE: Final = "The GPU needs a WSL restart"

# §10.8.6: what VoxPop does with a guard verdict (``card_action``'s reasons).
CARD_CLEAR: Final = "clear"                 # proceed
CARD_REMEMBERED: Final = "remembered"       # proceed: every app has a remembered or one-off choice
CARD_COVERED: Final = "covered"             # proceed: the ``covers`` hook allowed it (residency)
CARD_ACTIVITY: Final = "activity"           # wait, always
CARD_SHARED: Final = "shared"               # wait: an app no choice covers
CARD_NOT_MEASURABLE: Final = "not_measurable"   # wait: as shared, with the app `unknown`
PROCEED_UNPROVEN: Final = "proceed_unproven"    # a remembered choice (`gpu_guard_decisions`, §6.7)
DECISION_WAIT: Final = "wait"
PROCEED_ONCE: Final = "proceed_once"        # the notice's button for `unknown` ("Proceed once")
NOTICE_CARD_SHARED: Final = "card_shared"   # the waiting_card episode's one notice (§10.10.7)
# §10.10.4: the lease log's `guard` for a section (the arbiter's section record `guard_verdict`).
GUARD_SKIPPED: Final = "skipped"
GUARD_PROCEEDED_UNPROVEN: Final = "proceeded_unproven"

# §10.5.5: the parts of a switch's cost, and §6.12's wait kinds.
COST_TEARDOWN: Final = "teardown"   # the current host's shutdown to exit (host bound `shutdown_s`)
COST_SETTLE: Final = "settle"       # until its VRAM settles (bound: §10.12's 120 s deadline)
COST_SPAWN: Final = "spawn"         # the new host's spawn to `ready` (host bound `start_s`)
COST_COMPILE: Final = "compile"     # a first start's compile (ZONOS3); None when none is pending
COST_LOAD: Final = "load"           # the model's load (host bound `load_s`)
COST_PARTS: Final = (COST_TEARDOWN, COST_SETTLE, COST_SPAWN, COST_COMPILE, COST_LOAD)
SETTLE_DEADLINE_S: Final = 120.0    # §10.12 (settle's bound before it is measured)
SOURCE_MEASURED: Final = "measured"
SOURCE_BOUNDS: Final = "bounds"
SOURCE_NONE: Final = "none"
WAIT_NONE: Final = "none"
WAIT_LOAD: Final = "load"
WAIT_SWITCH: Final = "switch"
WAIT_COMPILE: Final = "compile"
WAIT_QUEUE: Final = "queue"
WAIT_KINDS: Final = (WAIT_NONE, WAIT_LOAD, WAIT_SWITCH, WAIT_COMPILE, WAIT_QUEUE)

# §10.5.3: why a request that is next by rank and age still waits.
HOLD_RESIDENCY: Final = "residency"
HOLD_AFTER_CHAPTER: Final = "after_chapter"
HOLD_LONG_CALL: Final = "long_call"

LIFECYCLE_PREFIX: Final = "arb:"    # req_ids of the arbiter's own steps (a model's load, unloads)
REQ_ID_MAX: Final = 64              # §1.2.3: a req_id is at most 64 characters
OUTCOMES: Final = ("done", "error", "cancelled", "exit")
CANARY_PURPOSE: Final = "canary"    # §10.9.7: a `recovery` request's own command is its own section


@dataclass(frozen=True)
class StepLimit:
    """One row of §10.4.1's table. ``default_expected_s`` None: it scales with the request."""
    default_expected_s: float | None
    floor_s: float
    max_hold_s: float


STEP_LIMITS: Final[Mapping[str, StepLimit]] = MappingProxyType({
    "load": StepLimit(600.0, 120.0, 900.0),
    "voice.prepare": StepLimit(60.0, 30.0, 180.0),
    "tts.generate": StepLimit(None, 30.0, 600.0),      # 2.0 s per audio second, characters ÷ 15
    "asr.transcribe": StepLimit(None, 30.0, 600.0),    # 1.0 s per audio second (the caller's)
    "unload": StepLimit(60.0, 30.0, 120.0),
})
TTS_S_PER_AUDIO_S: Final = 2.0
TTS_CHARS_PER_AUDIO_S: Final = 15.0


class GpuRefused(Exception):
    """A request refused at submission: ``code`` is ``bad_request``, ``gpu_call_too_long``
    (§10.4.1) or ``shutting_down``."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


# ---------------------------------------------------------------------------
# Timers and timeouts (§10.4.1, §9.6.5)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Timers:
    """The arbiter's timers. ``scale`` multiplies §10.4.1's floors, caps and default expected
    times. Under ``--fake`` the engine uses ``Timers.scaled(fake_device.time_scale())``."""
    min_residency_s: float = MIN_RESIDENCY_S
    warm_bound_s: float = WARM_BOUND_S
    card_recheck_s: float = CARD_RECHECK_S
    memory_recheck_s: float = MEMORY_RECHECK_S
    scale: float = 1.0

    def __post_init__(self) -> None:
        for name in ("min_residency_s", "warm_bound_s"):
            value = getattr(self, name)
            if not (isinstance(value, (int, float)) and math.isfinite(value) and value >= 0):
                raise ValueError(f"{name} must be 0 or more seconds, got {value!r}")
        for name in ("card_recheck_s", "memory_recheck_s", "scale"):
            value = getattr(self, name)
            if not (isinstance(value, (int, float)) and math.isfinite(value) and value > 0):
                raise ValueError(f"{name} must be positive, got {value!r}")

    @classmethod
    def scaled(cls, scale: float) -> Timers:
        """Every timer times ``scale`` (VOXPOP_FAKE_TIME_SCALE: 0 < scale <= 1)."""
        if not (isinstance(scale, (int, float)) and 0 < scale <= 1):
            raise ValueError(f"scale must satisfy 0 < scale <= 1, got {scale!r}")
        return cls(MIN_RESIDENCY_S * scale, WARM_BOUND_S * scale, CARD_RECHECK_S * scale,
                   MEMORY_RECHECK_S * scale, scale)


def default_expected_s(command: Mapping[str, Any], *, scale: float = 1.0) -> float | None:
    """§10.4.1's default ``expected_s`` for a command, before the perf store or the host's
    bound give one; None when it depends on audio only the caller knows (``asr.transcribe``)."""
    cmd = command.get("cmd")
    limit = STEP_LIMITS[str(cmd)]
    if limit.default_expected_s is not None:
        return limit.default_expected_s * scale
    text = command.get("text")
    if cmd == "tts.generate" and isinstance(text, str):
        return TTS_S_PER_AUDIO_S * len(text) / TTS_CHARS_PER_AUDIO_S * scale
    return None


def max_hold_s(cmd: str, *, scale: float = 1.0) -> float:
    """§10.4.1's maximum hold for a step (the cap on its timeout)."""
    return STEP_LIMITS[cmd].max_hold_s * scale


def timeout_s(cmd: str, expected_s: float | None, *, scale: float = 1.0) -> float:
    """``clamp(3 × expected_s, floor_s, max_hold_s)`` (§10.4.1); the cap when nothing is known."""
    limit = STEP_LIMITS[cmd]
    floor, cap = limit.floor_s * scale, limit.max_hold_s * scale
    if expected_s is None:
        return cap
    return min(max(3.0 * expected_s, floor), cap)


# ---------------------------------------------------------------------------
# Requests (§10.5.1)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class GpuRequest:
    """One request for the GPU lane (§10.5.1). ``command`` is the §8 command without ``req_id``
    (``{"cmd": "tts.generate", "model_key": ..., ...}``); the arbiter sends it with the request
    ``id`` as its ``req_id``. ``enqueued_at`` (monotonic) and ``seq`` are stamped at submission;
    a given ``enqueued_at`` is kept, so a requeued request can keep its place. ``prepare`` (a
    ``tts.generate`` naming a voice): the ``voice.prepare`` command for that voice, without
    ``req_id``; when the host answers ``voice_unknown`` (a restarted host's cache is empty) it is
    sent as a lifecycle step and the generation is retried once (§8.7.3)."""
    id: str
    host: str
    command: Mapping[str, Any]
    priority: str
    enqueued_at: float | None = None
    work_item_id: str | None = None
    chapter_id: str | None = None
    expected_s: float | None = None
    switch: str | None = None
    long_call: bool = False
    prepare: Mapping[str, Any] | None = None
    seq: int = field(default=-1, compare=False)

    @property
    def cmd(self) -> str:
        return str(self.command.get("cmd"))

    @property
    def model_key(self) -> str | None:
        key = self.command.get("model_key")
        return key if isinstance(key, str) else None

    @property
    def rank(self) -> int:
        return PRIORITIES[self.priority]


def _is_seconds(value: object) -> bool:
    return (isinstance(value, (int, float)) and not isinstance(value, bool)
            and math.isfinite(value) and value >= 0)


def _opt_text(value: object) -> bool:
    return value is None or (isinstance(value, str) and 0 < len(value) <= 128
                             and value.isprintable())


def check_request(r: GpuRequest, *, scale: float = 1.0) -> None:
    """Raise ``GpuRefused`` unless ``r`` is a request the arbiter can dispatch."""
    def bad(message: str) -> GpuRefused:
        return GpuRefused("bad_request", message)

    if not (isinstance(r.id, str) and protocol.REQ_ID_RE.fullmatch(r.id)):
        raise bad(f"A GPU request id must match {protocol.REQ_ID_RE.pattern}, got {r.id!r}.")
    if r.id.startswith(LIFECYCLE_PREFIX):
        raise bad(f"GPU request ids starting {LIFECYCLE_PREFIX!r} are the arbiter's own.")
    if not (isinstance(r.host, str) and 0 < len(r.host) <= ls.TEXT_MAX and r.host.isprintable()):
        raise bad(f"Bad host key {r.host!r}.")
    if r.priority not in PRIORITIES:
        raise bad(f"Unknown priority class {r.priority!r}; expected one of {list(PRIORITIES)}.")
    if not isinstance(r.command, Mapping) or r.cmd not in GPU_COMMANDS:
        raise bad(f"The arbiter dispatches only {sorted(GPU_COMMANDS)}, got {r.cmd!r}.")
    if "req_id" in r.command:
        raise bad("The arbiter sets the command's req_id; leave it out.")
    if r.cmd in MODEL_COMMANDS and r.model_key is None:
        raise bad(f"{r.cmd} needs a model_key.")
    if r.switch is not None and r.switch not in SWITCH_CHOICES:
        raise bad(f"switch must be one of {list(SWITCH_CHOICES)} or null, got {r.switch!r}.")
    if not isinstance(r.long_call, bool):
        raise bad("long_call must be true or false.")
    if r.expected_s is not None and not _is_seconds(r.expected_s):
        raise bad(f"expected_s must be 0 or more seconds, got {r.expected_s!r}.")
    if r.enqueued_at is not None and not (isinstance(r.enqueued_at, (int, float))
                                          and math.isfinite(r.enqueued_at)):
        raise bad(f"Bad enqueued_at {r.enqueued_at!r}.")
    if not (_opt_text(r.work_item_id) and _opt_text(r.chapter_id)):
        raise bad("work_item_id and chapter_id must be short strings or null.")
    if r.prepare is not None:
        p = r.prepare
        if r.cmd != "tts.generate" or not isinstance(r.command.get("voice_key"), str):
            raise bad("prepare goes only with a tts.generate that names a voice_key.")
        if (not isinstance(p, Mapping) or p.get("cmd") != "voice.prepare" or "req_id" in p
                or p.get("model_key") != r.model_key
                or p.get("voice_key") != r.command.get("voice_key")):
            raise bad("prepare must be the voice.prepare command (without req_id) for the "
                      "request's model_key and voice_key.")
    expected = r.expected_s if r.expected_s is not None else default_expected_s(r.command,
                                                                                scale=scale)
    cap = max_hold_s(r.cmd, scale=scale)
    if expected is not None and expected > cap:
        raise GpuRefused("gpu_call_too_long",
                         f"{r.cmd} is expected to take about {expected:.0f} s, over the "
                         f"{cap:.0f} s a GPU section may last.")


# ---------------------------------------------------------------------------
# Order and fairness (§10.5.3), as pure functions
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class HostSnapshot:
    """The hosts as the order sees them: ``current`` is Tier 1's live GPU host (or None),
    ``models`` maps each live host to the models it has loaded, and ``last_load_at`` each host to
    the monotonic time of its last ``load``."""
    current: str | None = None
    models: Mapping[str, frozenset[str]] = field(default_factory=dict)
    last_load_at: Mapping[str, float] = field(default_factory=dict)

    def alive(self, host: str) -> bool:
        return host in self.models

    def needs_switch(self, r: GpuRequest) -> bool:
        """Tier 1: another host is alive, so ``r``'s host can start only after it is torn down."""
        return self.current is not None and r.host != self.current

    def is_warm(self, r: GpuRequest) -> bool:
        """Its host is alive with the model loaded: neither a load nor a switch is needed."""
        if self.needs_switch(r) or not self.alive(r.host):
            return False
        return r.model_key is None or r.model_key in self.models[r.host]


@dataclass(frozen=True)
class LastProduction:
    """The host and chapter of the last ``production`` command dispatched (``after_chapter``)."""
    host: str
    chapter_id: str | None


def _enqueued(r: GpuRequest) -> float:
    return r.enqueued_at if r.enqueued_at is not None else 0.0


def order_key(r: GpuRequest, snap: HostSnapshot, now: float,
              timers: Timers = Timers()) -> tuple[int, bool, float, int]:
    """Lowest rank first; within a rank a warm request before a cold one, unless the cold one has
    waited at least ``warm_bound_s``; then ``enqueued_at`` (and submission order)."""
    cold = not snap.is_warm(r) and now - _enqueued(r) < timers.warm_bound_s
    return (r.rank, cold, _enqueued(r), r.seq)


def hold_reason(r: GpuRequest, waiting: Sequence[GpuRequest], snap: HostSnapshot, now: float,
                timers: Timers = Timers(), last_production: LastProduction | None = None
                ) -> str | None:
    """Why ``r`` must wait although it may be next (§10.5.3), or None when it may go."""
    others = [w for w in waiting if w.id != r.id]
    if r.long_call and any(w.priority == INTERACTIVE and not w.long_call for w in others):
        return HOLD_LONG_CALL
    if snap.needs_switch(r):
        if r.priority != RECOVERY and r.switch != SWITCH_NOW:
            loaded_at = snap.last_load_at.get(snap.current or "")
            if loaded_at is not None and now - loaded_at < timers.min_residency_s:
                return HOLD_RESIDENCY
        if (r.switch == SWITCH_AFTER_CHAPTER and last_production is not None
                and last_production.host == snap.current
                and last_production.chapter_id is not None
                and any(w.priority == PRODUCTION and w.host == snap.current
                        and w.chapter_id == last_production.chapter_id for w in others)):
            return HOLD_AFTER_CHAPTER
    return None


def ordered(waiting: Iterable[GpuRequest], snap: HostSnapshot, now: float,
            timers: Timers = Timers()) -> list[GpuRequest]:
    """The waiting requests in §10.5.3's order, holds not applied."""
    return sorted(waiting, key=lambda r: order_key(r, snap, now, timers))


def pick(waiting: Sequence[GpuRequest], snap: HostSnapshot, now: float,
         timers: Timers = Timers(), last_production: LastProduction | None = None
         ) -> GpuRequest | None:
    """The next request (§10.5.3): the first in order that no rule holds back."""
    for r in ordered(waiting, snap, now, timers):
        if hold_reason(r, waiting, snap, now, timers, last_production) is None:
            return r
    return None


def residency_ends(waiting: Sequence[GpuRequest], snap: HostSnapshot,
                   timers: Timers = Timers()) -> float | None:
    """When the current host's minimum residency ends, if a waiting request needs a switch;
    the loop looks again then."""
    if snap.current is None or snap.current not in snap.last_load_at:
        return None
    if not any(snap.needs_switch(r) for r in waiting):
        return None
    return snap.last_load_at[snap.current] + timers.min_residency_s


# ---------------------------------------------------------------------------
# The host side (stub clients until arbiter-hosts) and the other ports
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Outcome:
    """How a sent command ended: its terminal event (§8.8: ``done``, ``error``, ``cancelled``),
    or ``exit`` when the host process ended or its pipe broke first."""
    kind: Literal["done", "error", "cancelled", "exit"]
    event: Mapping[str, Any] | None = None
    code: str | None = None
    fatal: bool = False
    message: str | None = None

    def __post_init__(self) -> None:
        if self.kind not in OUTCOMES:
            raise ValueError(f"Unknown outcome {self.kind!r}.")

    @classmethod
    def from_event(cls, event: Mapping[str, Any]) -> Outcome:
        ev = event.get("ev")
        if ev in ("done", "cancelled"):
            return cls(ev, event=dict(event))
        if ev == "error":
            code = event.get("code")
            return cls("error", event=dict(event), code=code if isinstance(code, str) else None,
                       fatal=bool(event.get("fatal")), message=event.get("message"))
        raise ValueError(f"Not a terminal event: {ev!r}.")

    @property
    def incident(self) -> bool:
        """A fatal error or an exit: the incident procedure runs (§10.9)."""
        return self.kind == "exit" or (self.kind == "error" and self.fatal)


class HostClient(Protocol):
    """One GPU host as the arbiter reaches it (§8.13). ``fd`` is the engine's OFD of the lease
    file for this host (§10.3.2): the arbiter takes the lease through it before every send."""
    host: str
    fd: int

    async def send(self, req_id: str, command: Mapping[str, Any]) -> Outcome:
        """Send one command and return its terminal event; ``exit`` if the host died first."""
        ...

    def cancel(self, req_id: str) -> None:
        """Send ``cancel`` for ``req_id`` (§8); the host then answers ``cancelled``."""
        ...


class HostPool(Protocol):
    """The GPU hosts (host-pool; Tier 1 in M0)."""

    def current(self) -> str | None:
        """The GPU host alive now (Tier 1: at most one), or None."""
        ...

    def models(self, host: str) -> frozenset[str] | None:
        """The models ``host`` has loaded, or None when it isn't alive."""
        ...

    def last_load_at(self, host: str) -> float | None:
        """Monotonic time of ``host``'s last ``load``, or None."""
        ...

    def has_context(self, host: str) -> bool:
        """Has ``host`` created its CUDA context (its first load done)?"""
        ...

    def vram_mb(self) -> int:
        """VRAM of VoxPop's live hosts with a context (the guard's ``voxpop_mb``)."""
        ...

    def idle_models(self, host: str, exclude: Iterable[str] = ()) -> Sequence[adm.IdleModel]:
        """``host``'s loaded models that no command uses, ``exclude`` left out."""
        ...

    async def ensure_ready(self, host: str) -> HostClient:
        """``host`` alive and ready; a Tier 1 switch tears the current host down first."""
        ...


class GuardPort(Protocol):
    """``guard.Guard``: blocking (about 5 s of samples), so it runs in a worker thread."""

    def run(self, trigger: str = gd.TRIGGER_CONTEXT, *, previous_holder: str | None = None,
            voxpop_mb: int = 0) -> gd.GuardResult:
        ...


@dataclass(frozen=True)
class Step:
    """One command the arbiter sends for a request: the request's own, or a lifecycle step
    (``lifecycle``) such as its model's ``load`` or an eviction's ``unload``."""
    request: GpuRequest
    req_id: str
    command: Mapping[str, Any]
    expected_s: float | None = None
    lifecycle: bool = False

    @property
    def cmd(self) -> str:
        return str(self.command.get("cmd"))

    @property
    def host(self) -> str:
        return self.request.host


@dataclass(frozen=True)
class Budget:
    """The figures admission needs for a step (registry guess, perf store, the pool)."""
    need_mb: int = 0
    ram_peak_mb: int = 0
    evictable_mb: int = 0
    gen_increment_mb: int = adm.DEFAULT_GEN_INCREMENT_MB
    idle: tuple[adm.IdleModel, ...] = ()
    own_mb: int = 0
    engine: str = "the model"


class RuleAdmission:
    """§10.7.3's rule for a step over ``admission.Admission``'s live readings. ``budget(step)``
    gives the figures. Commands without a rule (``unload``) are not checked (None)."""

    def __init__(self, admission: adm.Admission, budget: Callable[[Step], Budget]) -> None:
        self.admission = admission
        self.budget = budget

    def __call__(self, step: Step) -> adm.Decision | None:
        rule = adm.rule_for(step.cmd)
        if rule is None:
            return None
        b = self.budget(step)
        if rule == adm.LOAD:
            return self.admission.check_load(need_mb=b.need_mb, ram_peak_mb=b.ram_peak_mb,
                                             evictable_mb=b.evictable_mb, idle=b.idle,
                                             own_mb=b.own_mb, engine=b.engine)
        return self.admission.check_generate(gen_increment_mb=b.gen_increment_mb, idle=b.idle,
                                             own_mb=b.own_mb, engine=b.engine)


# ---------------------------------------------------------------------------
# What the arbiter reports
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class GpuResult:
    """How a request ended. ``cmd`` is the step that ended it: its own command, or ``load`` when
    its model's load failed. ``cancelled_at``: ``queued``, ``lease_wait`` (the lease, the guard
    or admission) or the host's own ``at`` (§8). ``overrun_s``: it answered after its timeout."""
    request: GpuRequest
    outcome: Outcome
    cmd: str
    cancelled_at: str | None = None
    lease_wait_s: float = 0.0
    held_s: float = 0.0
    overrun_s: float | None = None

    @property
    def ok(self) -> bool:
        return self.outcome.kind == "done"


@dataclass(frozen=True)
class InFlight:
    """The command in flight (§10.5.6 ``in_flight``). ``expected_s`` is what its timeout was
    computed from (None: unknown), for the wait estimate (§10.5.5)."""
    host: str
    cmd: str
    req_id: str
    request_id: str
    since: float          # wall clock
    timeout_s: float
    started: float        # monotonic
    expected_s: float | None = None

    def as_status(self) -> dict[str, Any]:
        return {"host": self.host, "command": self.cmd, "req_id": self.req_id,
                "since": ls.instant(self.since),
                "timeout_at": ls.instant(self.since + self.timeout_s)}


@dataclass(frozen=True)
class Lane:
    """The GPU lane's state (§10.5.6); ``since`` and ``retry_at`` are wall-clock seconds.
    ``pause_reason`` is set whenever the lane is paused, also while a state that comes first
    (``wedged``, ``hung``, ``recovering``) is shown; ``canary_pending``: ordinary work waits for
    a canary to pass (§10.9.2, §10.9.7)."""
    state: str = IDLE
    message: str | None = None
    pause_reason: str | None = None
    since: float = 0.0
    retry_at: float | None = None
    canary_pending: bool = False

    def as_status(self) -> dict[str, Any]:
        return {"state": self.state, "pause_reason": self.pause_reason, "message": self.message,
                "since": ls.instant(self.since),
                "retry_at": None if self.retry_at is None else ls.instant(self.retry_at),
                "canary_pending": self.canary_pending}


def _foreign_evidence(result: ls.WaitResult) -> bool:
    """Did this wait see another app hold, or wait for, the lease? A foreign holder identified;
    a turn-taking yield (another app's live waiter note); or a failed try that wasn't this
    engine's own overlap."""
    return (bool(result.foreign_holders) or result.yield_s > 0
            or (result.attempts > 1 and not result.overlap))


# ---------------------------------------------------------------------------
# Lane states (§10.5.6) and the guard's verdicts (§10.8.6), as pure functions
# ---------------------------------------------------------------------------

def shown_state(states: Iterable[str]) -> str:
    """The state the lane shows when several apply (§10.5.6): the first in ``LANE_STATES``'
    order; ``idle`` when none does."""
    applying = set(states)
    unknown = applying.difference(LANE_STATES)
    if unknown:
        raise ValueError(f"Unknown lane states {sorted(unknown)}.")
    return next((s for s in LANE_STATES if s in applying), IDLE)


def remembered_apps(decisions: Mapping[str, Any] | None) -> frozenset[str]:
    """The apps with a remembered "proceed while loaded" choice (§10.8.6). ``decisions`` is the
    ``gpu_guard_decisions`` setting (app key -> ``wait`` or ``proceed_unproven``, §6.7); an
    instant (§10.8.6's ``{app key: instant chosen}`` form) also counts as proceed. ``unknown`` is
    never remembered."""
    out: set[str] = set()
    for app, value in (decisions or {}).items():
        if not isinstance(app, str) or not app or app == fa.UNKNOWN_KEY:
            continue
        if value == PROCEED_UNPROVEN or ls.parse_instant(value) is not None:
            out.add(app)
    return frozenset(out)


def proceed_choices(decisions: Mapping[str, Any] | None) -> dict[str, str | None]:
    """The remembered choices in force, app -> the instant chosen (None when the setting doesn't
    keep one): the incident note's ``proceed_while_loaded`` (§10.10.6)."""
    chosen = remembered_apps(decisions)
    return {app: ls.parse_instant((decisions or {})[app]) for app in sorted(chosen)}


@dataclass(frozen=True)
class CardAction:
    """What VoxPop does with one guard verdict (§10.8.6). ``apps``: the verdict's apps (never
    empty unless it is ``clear``); ``used``: the apps passed on a remembered or one-off choice
    (the lease log's ``proceeded_unproven``); ``once``: the one-off choices this spends;
    ``waiting_for``: the apps nothing covers (or all of them, for activity)."""
    proceed: bool
    reason: str
    apps: tuple[str, ...] = ()
    used: tuple[str, ...] = ()
    once: tuple[str, ...] = ()
    waiting_for: tuple[str, ...] = ()

    def as_record(self) -> dict[str, Any]:
        return {"proceed": self.proceed, "reason": self.reason, "used": list(self.used),
                "once": list(self.once), "waiting_for": list(self.waiting_for)}


def card_action(verdict: str, *, activity: bool | None, apps: Iterable[str],
                remembered: Iterable[str] = (), once: Iterable[str] = ()) -> CardAction:
    """§10.8.6's table. ``clear`` proceeds. Activity waits, always: a remembered choice covers
    residency, never another app computing. Otherwise every app listed needs a remembered
    "proceed while loaded" choice (``remembered``; never ``unknown``) or a one-off proceed
    (``once``); then it proceeds, and anything else waits. ``not_measurable`` is ``shared`` with
    the app ``unknown``, so only a one-off proceed can pass it."""
    keys = tuple(dict.fromkeys(a for a in apps if a))
    if verdict == gd.CLEAR:
        return CardAction(True, CARD_CLEAR, keys)
    if verdict not in (gd.SHARED, gd.NOT_MEASURABLE):
        raise ValueError(f"Unknown guard verdict {verdict!r}.")
    if verdict == gd.NOT_MEASURABLE and fa.UNKNOWN_KEY not in keys:
        keys += (fa.UNKNOWN_KEY,)
    if not keys:                    # a verdict that isn't clear always names someone
        keys = (fa.UNKNOWN_KEY,)
    if activity:
        return CardAction(False, CARD_ACTIVITY, keys, waiting_for=keys)
    kept = frozenset(remembered) - {fa.UNKNOWN_KEY}
    one_off = frozenset(once)
    uncovered = tuple(a for a in keys if a not in kept and a not in one_off)
    if uncovered:
        reason = CARD_NOT_MEASURABLE if verdict == gd.NOT_MEASURABLE else CARD_SHARED
        return CardAction(False, reason, keys, waiting_for=uncovered)
    spent = tuple(a for a in keys if a not in kept)
    return CardAction(True, CARD_REMEMBERED, keys, used=keys, once=spent)


def app_label(key: str) -> str:
    """An app's words in a sentence: the table's label; ``unknown`` is "another app"."""
    if key == fa.UNKNOWN_KEY:
        return "another app"
    row = fa.BY_KEY.get(key)
    return row.label if row is not None else key


def _join(words: Sequence[str]) -> str:
    if len(words) <= 1:
        return "".join(words)
    return f"{', '.join(words[:-1])} and {words[-1]}"


def gb_text(mb: int | float) -> str:
    """MiB as the UI's GB, one decimal (§1.4.1: 10,035 MiB is "9.8")."""
    return f"{mb / 1024:.1f}"


def duration_text(seconds: float) -> str:
    """A lane message's duration: seconds under a minute and a half, else minutes."""
    if seconds < 10:
        return f"{seconds:.1f} s"
    if seconds < 90:
        return f"{seconds:.0f} s"
    return f"{seconds / 60:.1f} min"


def card_message(verdict: str | None, apps: Sequence[str], *, foreign_mb: int | None = None,
                 activity: bool | None = None, reason: str | None = None,
                 error: str | None = None) -> str:
    """The ``waiting_card`` lane's words (§10.8.6), e.g. "Waiting for the GPU: ChapterStream's
    Chatterbox has about 9.8 GB loaded". With several apps ``foreign_mb`` is their total; a
    ``not_measurable`` verdict gives its reason; a guard that failed to run says so."""
    if error is not None:
        return f"Waiting for the GPU: VoxPop couldn't run its GPU check ({error})"
    if verdict == gd.NOT_MEASURABLE and reason:
        return f"Waiting for the GPU: {reason}"
    keys = list(dict.fromkeys(apps)) or [fa.UNKNOWN_KEY]
    who = _join([app_label(k) for k in keys])
    one = len(keys) == 1
    if activity:
        return f"Waiting for the GPU: {who} {'is' if one else 'are'} computing on it"
    if foreign_mb is not None and foreign_mb > 0:
        return (f"Waiting for the GPU: {who} {'has' if one else 'have'} about "
                f"{gb_text(foreign_mb)} GB loaded")
    return f"Waiting for the GPU: {who} {'is' if one else 'are'} on the card"


def holder_label(holder: Mapping[str, Any] | None) -> str:
    """Who holds the lease, in words (§10.3.8's holder object)."""
    if not holder:
        return "another app"
    if holder.get("earlier_run"):
        return "a VoxPop host from an earlier run"
    app = holder.get("app")
    if app == ls.APP:
        return "VoxPop"
    if isinstance(app, str) and app in fa.BY_KEY and app != fa.UNKNOWN_KEY:
        return fa.BY_KEY[app].label
    if app == "other" and isinstance(holder.get("host"), str) and holder["host"]:
        return f"another app ({holder['host']})"
    if isinstance(app, str) and app and app not in ("unknown", "other"):
        return app
    return "another app"


def lease_message(holder: Mapping[str, Any] | None) -> str:
    """The ``waiting_lease`` lane's words (§10.5.6), e.g. "Waiting for the GPU: <app> is using
    it" (§18.8.3)."""
    return f"Waiting for the GPU: {holder_label(holder)} is using it"


def card_notice(action: CardAction, message: str, found: Sequence[gd.FoundApp] = (), *,
                req_id: str | None = None) -> dict[str, Any]:
    """The ``waiting_card`` episode's one notice (§10.8.6; kind ``card_shared``, §10.10.7): a
    button per app with its hint. A named app's button is "Proceed while <app> is loaded
    (unproven)" (remembered); ``unknown``'s is "Proceed once (unproven)", never remembered.
    While another app computes, nothing can be proceeded (``action`` null). ``req_id`` is the
    waiting request's, for the tray's ``card_shared:<req id>`` alert after 15 minutes."""
    hints = {a.app: a.hint for a in found}
    buttons = []
    for key in action.apps:
        row = fa.BY_KEY.get(key)
        hint = hints.get(key) or (row.hint if row is not None else None)
        if action.reason == CARD_ACTIVITY:
            button = None
        else:
            button = PROCEED_ONCE if key == fa.UNKNOWN_KEY else PROCEED_UNPROVEN
        buttons.append({"app": key, "label": row.label if row is not None else key,
                        "hint": hint, "action": button})
    if action.reason == CARD_ACTIVITY:
        tail = "Another app is computing on the GPU, so VoxPop waits until it stops."
    else:
        tail = ("Starting beside another app's model is unproven on this machine, so VoxPop "
                "waits. You can proceed anyway.")
    return {"level": "info", "code": NOTICE_CARD_SHARED, "message": f"{message}. {tail}",
            "req_id": req_id, "apps": buttons}


# ---------------------------------------------------------------------------
# Switch costs and announced waits (§10.5.5), as pure functions
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class CostPart:
    """One part of a switch's cost: the perf store's measured seconds (its window, §12.4.6) and
    the host's bound (§8.11.2), which stands in before there are measurements."""
    measured: tuple[float, ...] = ()
    bound_s: float | None = None


@dataclass(frozen=True)
class Span:
    """A range of seconds, from the medians (``min_s``) to the 90th percentiles (``max_s``).
    ``source``: ``measured``; ``bounds`` when a part had no measurements and its host bound
    stood in; ``none`` when a part had neither (then both ends are None)."""
    min_s: float | None
    max_s: float | None
    source: str

    def as_wait(self) -> dict[str, Any]:
        return {"min_s": self.min_s, "max_s": self.max_s, "source": self.source}


ZERO_SPAN: Final = Span(0.0, 0.0, SOURCE_MEASURED)


def span_of(part: CostPart | None) -> Span:
    """A part's range: median to nearest-rank 90th percentile of its measurements; else its bound
    at both ends; else unknown."""
    if part is not None and part.measured:
        values = [float(v) for v in part.measured]
        return Span(float(statistics.median(values)), float(gd.percentile(values, 90)),
                    SOURCE_MEASURED)
    if part is not None and part.bound_s is not None:
        return Span(float(part.bound_s), float(part.bound_s), SOURCE_BOUNDS)
    return Span(None, None, SOURCE_NONE)


def add_spans(spans: Iterable[Span]) -> Span:
    """The sum of ranges; unknown if any part is, ``bounds`` if any part used its bound."""
    items = list(spans)
    if any(s.source == SOURCE_NONE for s in items):
        return Span(None, None, SOURCE_NONE)
    source = SOURCE_BOUNDS if any(s.source == SOURCE_BOUNDS for s in items) else SOURCE_MEASURED
    return Span(sum(s.min_s or 0.0 for s in items), sum(s.max_s or 0.0 for s in items), source)


class CostBook(Protocol):
    """Where a switch's parts come from: the perf store's lifecycle measurements and the hosts'
    bounds. ``part(COST_COMPILE, ...)`` is None when no first-start compile is pending; any
    other part is None when nothing at all is known about it."""

    def part(self, name: str, host: str, model_key: str | None = None) -> CostPart | None:
        ...


class CostTable:
    """A ``CostBook`` over plain data. ``measured[(part, host, model_key)]`` holds seconds
    (``model_key`` None except for loads); ``limits[host]`` is the host's ``ready.limits``
    (``start_s``, ``load_s``, ``shutdown_s``, §8.11.2); ``compile_pending`` lists hosts whose
    next start compiles (with their bound, or None)."""

    _LIMIT_KEYS: Final = {COST_TEARDOWN: "shutdown_s", COST_SPAWN: "start_s", COST_LOAD: "load_s"}

    def __init__(self, measured: Mapping[tuple[str, str, str | None], Sequence[float]] | None
                 = None, limits: Mapping[str, Mapping[str, float]] | None = None, *,
                 settle_bound_s: float | None = SETTLE_DEADLINE_S,
                 compile_pending: Mapping[str, float | None] | None = None) -> None:
        self.measured = dict(measured or {})
        self.limits = dict(limits or {})
        self.settle_bound_s = settle_bound_s
        self.compile_pending = dict(compile_pending or {})

    def part(self, name: str, host: str, model_key: str | None = None) -> CostPart | None:
        if name == COST_COMPILE and host not in self.compile_pending:
            return None
        values = tuple(self.measured.get((name, host, model_key if name == COST_LOAD else None),
                                         ()))
        if name == COST_SETTLE:
            bound = self.settle_bound_s
        elif name == COST_COMPILE:
            bound = self.compile_pending.get(host)
        else:
            raw = self.limits.get(host, {}).get(self._LIMIT_KEYS.get(name, ""))
            bound = float(raw) if isinstance(raw, (int, float)) else None
        if not values and bound is None:
            return None
        return CostPart(values, bound)


def start_cost(book: CostBook, host: str, model_key: str | None, *, alive: bool) -> Span:
    """Making ``host`` ready with ``model_key`` loaded: its spawn to ``ready`` and any pending
    first-start compile when it isn't alive, then the model's load (none for no model)."""
    spans: list[Span] = []
    if not alive:
        spans.append(span_of(book.part(COST_SPAWN, host)))
        compiling = book.part(COST_COMPILE, host)
        if compiling is not None:
            spans.append(span_of(compiling))
    if model_key is not None:
        spans.append(span_of(book.part(COST_LOAD, host, model_key)))
    return add_spans(spans) if spans else ZERO_SPAN


def switch_cost(book: CostBook, *, from_host: str, to_host: str,
                model_key: str | None) -> Span:
    """``switch_s`` (§10.5.5): the current host's teardown + the settle + the new host's spawn to
    ``ready`` (+ a pending compile) + the model's load."""
    return add_spans([span_of(book.part(COST_TEARDOWN, from_host)),
                      span_of(book.part(COST_SETTLE, from_host)),
                      start_cost(book, to_host, model_key, alive=False)])


@dataclass(frozen=True)
class Announcement:
    """What a request would wait for, told before it is queued (§10.5.5, §6.12). ``kind`` is one
    of ``WAIT_KINDS``; ``cost`` the range of its switch, load or compile (None for ``none`` and
    ``queue``); ``pauses`` the queued work a switch would hold up; ``choices`` the owner's switch
    choices; ``eta_s`` the wait estimate, None while another app holds the lease or when a part
    is unknown, ``reason`` then saying why."""
    kind: str
    cost: Span | None = None
    pauses: tuple[Mapping[str, Any], ...] = ()
    choices: tuple[str, ...] = ()
    eta_s: float | None = None
    reason: str | None = None

    @property
    def announce(self) -> bool:
        """A switch, a reload (idle unload included) or a first-start compile is announced."""
        return self.kind in (WAIT_SWITCH, WAIT_LOAD, WAIT_COMPILE)

    def wait(self) -> dict[str, Any]:
        """§6.12's ``wait`` object, plus the estimate (``eta_s``, ``reason``)."""
        span = self.cost.as_wait() if self.cost is not None else Span(None, None,
                                                                      SOURCE_NONE).as_wait()
        return {"kind": self.kind, **span, "pauses": [dict(p) for p in self.pauses],
                "choices": list(self.choices), "eta_s": self.eta_s, "reason": self.reason}


# ---------------------------------------------------------------------------
# The arbiter
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class _End:
    """How a section ends its request (finished after the lease is released)."""
    outcome: Outcome
    cmd: str
    cancelled_at: str | None = None
    overrun_s: float | None = None
    oom_failed: bool = False


@dataclass(eq=False)
class _Entry:
    request: GpuRequest
    future: asyncio.Future[GpuResult]
    queued: bool = True                         # in the waiting set (keeps its place)
    cancelled: bool = False
    sent: tuple[HostClient, str] | None = None  # a command for it is in flight
    lease_wait_s: float = 0.0
    held_s: float = 0.0
    prepare_next: bool = False                  # voice_unknown: its voice.prepare goes first
    voice_retried: bool = False                 # §8.7.3: the generation is retried once
    retry_id: str | None = None                 # the retried generation's own req_id (§1.2.3)


@dataclass(eq=False)
class _CardEpisode:
    """A ``waiting_card`` episode (§10.8.6): from the first verdict that isn't clear and isn't
    covered until one is, or the queue empties. One notice per episode; ``once`` holds the
    owner's one-off proceeds, which end with the episode."""
    since: float                    # wall clock
    message: str
    retry_at: float | None          # wall clock
    action: CardAction
    once: set[str] = field(default_factory=set)
    checks: int = 1


class GpuArbiter:
    """Dispatches GPU requests one at a time, in §10.5.3's order, through lease -> guard ->
    admission -> send (§10.5.4). Runs on the engine's event loop: ``start()`` there, ``submit()``
    and ``cancel()`` from handlers on the same loop.

    Hooks (all optional, all called on the loop): ``on_lane(status)`` on each lane change,
    ``on_lease_event(event)`` with §8.10's lease events for the dispatched ``req_id``,
    ``on_section(record)`` once per lease section (for the lease log, §10.10.4),
    ``on_notice(notice)``, ``on_hung(in_flight)`` when a timeout expires (§10.4.2), and
    ``on_incident(in_flight, outcome)``, awaited with the lease still held after a fatal error or
    an exit (§10.9).

    The guard's verdicts (§10.8.6): ``decisions()`` gives the remembered choices (the
    ``gpu_guard_decisions`` setting); ``proceed_once(app)`` lets the current ``waiting_card``
    episode pass ``app`` once. ``covers(result)`` is an extra hook that may let a residency-only
    verdict proceed (it is never asked about activity). ``costs`` gives §10.5.5's switch costs.
    """

    def __init__(self, *, lease: ls.LeaseClient, hosts: HostPool, guard: GuardPort,
                 admit: Callable[[Step], adm.Decision | None], timers: Timers | None = None,
                 clock: Clock | None = None,
                 covers: Callable[[gd.GuardResult], bool] | None = None,
                 decisions: Callable[[], Mapping[str, Any]] | None = None,
                 costs: CostBook | None = None,
                 oom: adm.OomTracker | None = None,
                 on_lane: Callable[[dict[str, Any]], None] | None = None,
                 on_lease_event: Callable[[dict[str, Any]], None] | None = None,
                 on_section: Callable[[dict[str, Any]], None] | None = None,
                 on_notice: Callable[[dict[str, Any]], None] | None = None,
                 on_hung: Callable[[InFlight], None] | None = None,
                 on_incident: Callable[[InFlight, Outcome], Awaitable[None]] | None = None
                 ) -> None:
        self.timers = timers or Timers()
        self._clock: Clock = clock or SystemClock()
        self._lease = lease
        self._hosts = hosts
        self._guard = guard
        self._admit = admit
        self._covers = covers
        self._decisions = decisions
        self.costs: CostBook = costs if costs is not None else CostTable()
        self.oom = oom or adm.OomTracker()
        self.memory_wait = adm.MemoryWait(self._clock, recheck_s=self.timers.memory_recheck_s)
        self._on_lane, self._on_lease_event, self._on_section = on_lane, on_lease_event, on_section
        self._on_notice, self._on_hung, self._on_incident = on_notice, on_hung, on_incident

        self.lane = Lane(since=self._clock.time())
        self.in_flight: InFlight | None = None
        self.last_guard: gd.GuardResult | None = None
        self.sections = 0                       # lease sections taken (for tests and the log)
        self._entries: dict[str, _Entry] = {}   # every request not yet finished, by id
        self._ids: set[str] = set()             # ids are unique for the engine's life
        self._seq = itertools.count()
        self._lifecycle = itertools.count(1)
        self._wake: asyncio.Event | None = None
        self._task: asyncio.Task[None] | None = None
        self._active: _Entry | None = None
        self._wait_token: object | None = None
        self._paused: str | None = None
        self._closing = False
        self._retry_at: float | None = None     # monotonic: the next waiting_card/memory check
        self._recheck = False
        self._last_production: LastProduction | None = None
        self._guard_owed: str | None = None     # a verdict wasn't clear: guard again first
        self._foreign_pending = False           # foreign evidence from waits that didn't acquire
        self._foreign_app: str | None = None    # the last foreign holder seen (previous_holder)
        self._own_mtime: int | None = None      # lease dir mtime after VoxPop's own last write
        self._note_kept = False                 # a withdrawn wait kept the waiter note

        # The lane's conditions (§10.5.6), each with its reason; ``_conditions`` orders them.
        self._wedged: str | None = None         # the GPU needs a WSL restart (never cleared)
        self._hung: str | None = None           # a command past its timeout
        self._hosts_hung: dict[str, str] = {}   # host -> message: hung per the host pool
        self._incident_msg: str | None = None   # the incident hook is running
        self._recovery: str | None = None       # begin_recovery() .. end_recovery()
        self._canary_pending = False
        self._switching: str | None = None      # a Tier 1 switch until the new host has loaded
        self._card: _CardEpisode | None = None  # the waiting_card episode
        self._memory_retry_at: float | None = None  # wall clock: the next waiting_memory check
        self._lease_wait: str | None = None     # a lease wait that found the lease held
        self._holder: dict[str, Any] | None = None  # who holds it, as that wait last saw
        self._waiting: dict[str, Any] | None = None  # the lease status's `waiting` (§10.3.8)
        self._busy = False                      # sections follow each other (running, sticky)
        self._hold_msg: str | None = None       # every queued request is held (§10.5.3)
        self.proceeded_unproven: tuple[str, ...] = ()   # apps passed on a choice, until clear

    # -- lifecycle -------------------------------------------------------------------------

    def start(self) -> None:
        """Start the dispatch loop (task ``vp-arbiter``) on the running event loop."""
        if self._task is not None:
            raise RuntimeError("The GPU arbiter is already running.")
        self._wake = asyncio.Event()
        self._task = asyncio.get_running_loop().create_task(self._run(), name="vp-arbiter")

    async def close(self) -> None:
        """Stop: queued requests end ``cancelled``, a lease wait is cancelled, and a command in
        flight is waited for (nothing pre-empts; the host pool drains its hosts)."""
        self._closing = True
        for entry in list(self._entries.values()):
            if entry is not self._active and entry.sent is None:
                self._finish(entry, Outcome("cancelled", message="The engine is shutting down."),
                             cmd=entry.request.cmd, cancelled_at="queued")
        self._wake_up()
        if self._task is not None:
            await self._task
        for entry in list(self._entries.values()):
            self._finish(entry, Outcome("cancelled", message="The engine is shutting down."),
                         cmd=entry.request.cmd, cancelled_at="queued")
        self._drop_kept_note()

    # -- requests --------------------------------------------------------------------------

    def submit(self, request: GpuRequest) -> asyncio.Future[GpuResult]:
        """Queue ``request``; the future gives its ``GpuResult``. Raises ``GpuRefused``."""
        if self._closing:
            raise GpuRefused("shutting_down", "The engine is shutting down.")
        check_request(request, scale=self.timers.scale)
        if request.id in self._ids:
            raise GpuRefused("bad_request", f"GPU request id {request.id!r} was already used.")
        future: asyncio.Future[GpuResult] = asyncio.get_running_loop().create_future()
        enqueued = request.enqueued_at
        stamped = replace(request, seq=next(self._seq),
                          enqueued_at=self._clock.monotonic() if enqueued is None else enqueued)
        self._ids.add(request.id)
        self._entries[request.id] = _Entry(stamped, future)
        self._wake_up()
        return future

    async def run(self, request: GpuRequest) -> GpuResult:
        return await self.submit(request)

    def cancel(self, request_id: str) -> bool:
        """Cancel a request (§10.4.3): queued -> removed; waiting for the lease, the guard or
        admission -> the wait is withdrawn; in flight -> ``cancel`` is sent and the lease is
        released after the host's answer. False when it isn't live."""
        entry = self._entries.get(request_id)
        if entry is None:
            return False
        entry.cancelled = True
        if entry.sent is not None:
            client, req_id = entry.sent
            try:
                client.cancel(req_id)
            except Exception:
                log.exception("Could not send cancel for %s to the %s host.", req_id, client.host)
        elif entry is not self._active:
            self._finish(entry, Outcome("cancelled"), cmd=entry.request.cmd,
                         cancelled_at="queued")
        self._wake_up()
        return True

    def waiting(self) -> list[GpuRequest]:
        """The queued requests in §10.5.3's order (holds not applied)."""
        requests = [e.request for e in self._entries.values() if e.queued]
        return ordered(requests, self._snapshot(r.host for r in requests),
                       self._clock.monotonic(), self.timers)

    # -- lane control ----------------------------------------------------------------------

    def pause(self, reason: str = "owner") -> None:
        """Dispatch nothing new; a lease wait is cancelled (its request keeps its place) and a
        command in flight runs to its end."""
        if reason not in PAUSE_REASONS:
            raise ValueError(f"Unknown pause reason {reason!r}.")
        self._paused = reason
        self._refresh_lane()
        self._wake_up()

    def resume(self) -> None:
        """The owner resumes (or the lane resumes after sleep). A wedged lane stays wedged."""
        if self._paused is None:
            return
        self._paused = None
        self.oom.on_resume()
        self._refresh_lane()
        self._wake_up()

    @property
    def paused(self) -> str | None:
        return self._paused

    def wedge(self, message: str = WEDGED_MESSAGE) -> None:
        """The GPU needs a WSL restart (§10.9.5's ``settle_failed``, a host stuck in the driver):
        the lane shows ``wedged`` and dispatches nothing for the rest of this engine's life. A
        section in progress keeps the lease (§10.11.2 test 3); a lease wait is cancelled."""
        self._wedged = message or WEDGED_MESSAGE
        self._refresh_lane()
        self._wake_up()

    @property
    def wedged(self) -> bool:
        return self._wedged is not None

    def begin_recovery(self, message: str = "Recovering from a GPU error", *,
                       canary_pending: bool = True) -> None:
        """The incident procedure (§10.9.2) or a resume from sleep takes the lane: it shows
        ``recovering`` (back-off included) and only ``recovery`` requests, such as the canary,
        are dispatched until ``end_recovery()``."""
        self._recovery = message
        self._canary_pending = canary_pending
        self._refresh_lane()
        self._wake_up()

    def end_recovery(self) -> None:
        """The canary passed (or the procedure gave the lane up, e.g. to a breaker's pause)."""
        if self._recovery is None and not self._canary_pending:
            return
        self._recovery = None
        self._canary_pending = False
        self._refresh_lane()
        self._wake_up()

    @property
    def recovering(self) -> bool:
        return self._recovery is not None

    def recheck_now(self) -> None:
        """Cut a ``waiting_card`` or ``waiting_memory`` wait short (the owner chose to proceed,
        or memory was freed)."""
        self._recheck = True
        self._wake_up()

    def proceed_once(self, app: str = fa.UNKNOWN_KEY) -> bool:
        """"Proceed once (unproven)" (§10.8.6): the current ``waiting_card`` episode may pass
        ``app`` once, never remembered; the card is checked again at once. Activity still waits.
        False when no episode is waiting for ``app``."""
        card = self._card
        if card is None or app not in card.action.apps:
            return False
        card.once.add(app)
        self.recheck_now()
        return True

    def poke(self) -> None:
        """Look at the order again (the pool's hosts changed, e.g. an idle unload)."""
        self._wake_up()

    def request(self, request_id: str) -> GpuRequest | None:
        """The live request ``request_id`` (queued, dispatching or in flight), or None. The
        incident hook uses it to find the work item of the step that failed (§10.9.3)."""
        entry = self._entries.get(request_id)
        return None if entry is None else entry.request

    def own_lease_write(self) -> None:
        """VoxPop itself has just written the lease directory outside the arbiter's own
        sections (the host pool's teardown, the incident procedure's hold): §10.8.1's handover
        test must not take that write for another app's."""
        self._own_mtime = gd.lease_dir_mtime_ns(self._lease.directory)

    def set_host_hung(self, host: str, message: str | None) -> None:
        """A GPU host is hung as the host pool sees it (§10.4.2: a teardown, a start, or a command
        past its client's bound; the pool's ``on_hung``), or no longer is (``message`` None).
        While any is, the lane shows ``hung`` and nothing is dispatched to any host (step 1); a
        dispatch not yet sent keeps its place."""
        if message is None:
            if self._hosts_hung.pop(host, None) is None:
                return
        else:
            self._hosts_hung[host] = message
        self._refresh_lane()
        self._wake_up()

    @property
    def hosts_hung(self) -> tuple[str, ...]:
        return tuple(self._hosts_hung)

    def busy(self) -> bool:
        """A VoxPop command is in flight (the guard's ``busy``)."""
        return self.in_flight is not None

    def status(self) -> dict[str, Any]:
        return {"lane": self.lane.as_status(),
                "in_flight": None if self.in_flight is None else self.in_flight.as_status(),
                "queue": [{"id": r.id, "host": r.host, "command": r.cmd, "priority": r.priority}
                          for r in self.waiting()]}

    # -- the GPU status (§10.5.6) ----------------------------------------------------------

    def remembered(self) -> frozenset[str]:
        """The apps with a remembered "proceed while loaded" choice now (§10.8.6)."""
        if self._decisions is None:
            return frozenset()
        try:
            return remembered_apps(self._decisions())
        except Exception:
            log.exception("The GPU guard decisions could not be read; none applies.")
            return frozenset()

    def card_record(self) -> dict[str, Any]:
        """The incident note's ``card`` (§10.10.6): the last verdict, the choices in force and
        the apps a section is running beside on one (``used_unproven``)."""
        g = self.last_guard
        choices: dict[str, str | None] = {}
        if self._decisions is not None:
            try:
                choices = proceed_choices(self._decisions())
            except Exception:
                log.exception("The GPU guard decisions could not be read.")
        return {"verdict": g.verdict if g is not None else None,
                "apps": list(g.app_keys) if g is not None else [],
                "foreign_mb": g.foreign_mb if g is not None else None,
                "proceed_while_loaded": choices,
                "used_unproven": list(self.proceeded_unproven)}

    def lease_status(self, state: ls.LeaseState | None = None) -> dict[str, Any]:
        """The lease status object (§10.3.8). ``state`` is ``LeaseClient.read_state()`` (it
        reads ``/proc``; the caller runs it off the loop); without it, what the arbiter knows:
        its own section, or the holder its current wait saw. The arbiter adds ``waiting`` and
        the guard its lease-sharing field (``foreign_apps.SHARING_FIELD``, §10.8.7)."""
        if state is not None:
            out = state.as_status()
        else:
            section = self._lease.section
            if section is not None:
                holder: dict[str, Any] | None = {
                    "app": ls.APP, "pid": self._lease.pid, "host": section.host,
                    "purpose": section.purpose, "since": section.since, "source": "note",
                    "earlier_run": False}
            else:
                holder = dict(self._holder) if self._holder is not None else None
            out = {"held": holder is not None, "ours": section is not None, "holder": holder,
                   "other_waiters": []}
        out["waiting"] = dict(self._waiting) if self._waiting is not None else None
        sharing = getattr(self._guard, "lease_status_fields", None)
        fields = {fa.SHARING_FIELD: "not_measurable"}
        if callable(sharing):
            try:
                fields = dict(sharing())
            except Exception:
                log.exception("The lease-sharing state could not be read.")
        out.update(fields)
        return out

    def guard_status(self) -> dict[str, Any]:
        """The GPU status's ``guard`` object (§10.5.6); all null before the guard has run."""
        if self.last_guard is None:
            return {"verdict": None, "checked_at": None, "foreign_mb": None, "activity": None,
                    "baseline_at": None, "reason": None, "apps": []}
        return self.last_guard.as_status(
            remembered={app: PROCEED_UNPROVEN for app in self.remembered()})

    def gpu_status(self, *, lease_state: ls.LeaseState | None = None,
                   device: Mapping[str, Any] | None = None,
                   hosts: Iterable[Mapping[str, Any]] = (),
                   tier: Mapping[str, Any] | None = None,
                   incidents: Mapping[str, Any] | None = None) -> dict[str, Any]:
        """§10.5.6's GPU status. The arbiter fills ``lane``, ``lease``, ``guard`` and
        ``in_flight``; the caller passes what other parts own: ``device`` (the last reading),
        ``hosts`` (the pool's), ``tier`` and ``incidents``."""
        return {"lane": self.lane.as_status(),
                "lease": self.lease_status(lease_state),
                "guard": self.guard_status(),
                "device": dict(device) if device is not None else None,
                "hosts": [dict(h) for h in hosts],
                "in_flight": None if self.in_flight is None else self.in_flight.as_status(),
                "tier": dict(tier) if tier is not None else {"mode": "tier1", "pairs": []},
                "incidents": (dict(incidents) if incidents is not None
                              else {"open": [], "last_24h": 0, "quarantined_items": 0})}

    # -- announced waits (§10.5.5) ---------------------------------------------------------

    def _expected(self, r: GpuRequest) -> float:
        expected = r.expected_s if r.expected_s is not None else default_expected_s(
            r.command, scale=self.timers.scale)
        return expected if expected is not None else max_hold_s(r.cmd, scale=self.timers.scale)

    def announce(self, request: GpuRequest, *,
                 lease_state: ls.LeaseState | None = None) -> Announcement:
        """What ``request`` would wait for if it were queued now (§10.5.5): a switch, a load (an
        idle unload's reload included), a first-start compile, the queue, or nothing; the
        switch's cost and what it would pause; and the wait estimate: what remains of the
        command in flight + the expected time of the requests ahead of it + its own switch,
        load or compile. While another app holds the lease the estimate is None and the reason
        names the holder. Raises ``GpuRefused`` when ``check_request`` refuses the request."""
        check_request(request, scale=self.timers.scale)
        now = self._clock.monotonic()
        r = replace(request, seq=sys.maxsize,
                    enqueued_at=now if request.enqueued_at is None else request.enqueued_at)
        queued = [e.request for e in self._entries.values() if e.queued and e.request.id != r.id]
        snap = self._snapshot([r.host, *(q.host for q in queued)])
        model = r.model_key if r.cmd in MODEL_COMMANDS and r.cmd != "unload" else None
        pauses: tuple[dict[str, Any], ...] = ()
        choices: tuple[str, ...] = ()
        if snap.needs_switch(r):
            kind = WAIT_SWITCH
            assert snap.current is not None
            cost: Span | None = switch_cost(self.costs, from_host=snap.current, to_host=r.host,
                                            model_key=model)
            choices = SWITCH_CHOICES
            pauses = self._paused_by_switch(queued, snap.current)
        elif not snap.is_warm(r):
            alive = snap.alive(r.host)
            compiling = not alive and self.costs.part(COST_COMPILE, r.host) is not None
            kind = WAIT_COMPILE if compiling else WAIT_LOAD
            cost = start_cost(self.costs, r.host, model, alive=alive)
        else:
            cost = None
            kind = WAIT_NONE
        order = ordered([*queued, r], snap, now, self.timers)
        ahead = order[:next(i for i, q in enumerate(order) if q is r)]
        if kind == WAIT_NONE and (ahead or self.in_flight is not None
                                  or self._lease.section is not None):
            kind = WAIT_QUEUE
        holder: Mapping[str, Any] | None = None
        if lease_state is not None and lease_state.held and not lease_state.ours:
            holder = lease_state.holder or {}
        elif self._lease_wait is not None:
            holder = self._holder or {}
        if holder is not None:
            reason = f"{holder_label(holder)} holds the GPU lease"
            return Announcement(kind, cost, pauses, choices, None,
                                reason[:1].upper() + reason[1:])
        if cost is not None and cost.min_s is None:
            return Announcement(kind, cost, pauses, choices, None,
                                f"VoxPop has no figures yet for starting {r.host}")
        eta = 0.0
        if self.in_flight is not None:
            flight = self.in_flight
            expected = flight.expected_s if flight.expected_s is not None else flight.timeout_s
            eta += max(0.0, expected - (now - flight.started))
        eta += sum(self._expected(q) for q in ahead)
        if cost is not None and cost.min_s is not None:
            eta += cost.min_s
        return Announcement(kind, cost, pauses, choices, round(eta, 3), None)

    @staticmethod
    def _paused_by_switch(queued: Sequence[GpuRequest], current: str
                          ) -> tuple[dict[str, Any], ...]:
        """The current host's queued work a switch away would hold up: a production chapter is
        a ``render`` (PLAN §4.3's "pauses the book render"), in queue order."""
        groups: dict[tuple[str, str | None], int] = {}
        for q in sorted(queued, key=lambda q: (_enqueued(q), q.seq)):
            if q.host != current or q.priority not in (PRODUCTION, BACKGROUND):
                continue
            kind = "render" if q.priority == PRODUCTION else BACKGROUND
            key = (kind, q.chapter_id)
            groups[key] = groups.get(key, 0) + 1
        return tuple({"kind": kind, "host": current, "chapter_id": chapter, "requests": n}
                     for (kind, chapter), n in groups.items())

    # -- the loop (§10.5.4) ----------------------------------------------------------------

    def _wake_up(self) -> None:
        if self._wake is not None:
            self._wake.set()

    async def _sleep(self, timeout: float | None) -> None:
        assert self._wake is not None
        try:
            if timeout is None:
                await self._wake.wait()
            else:
                await asyncio.wait_for(self._wake.wait(), max(0.0, timeout))
        except asyncio.TimeoutError:
            pass

    async def _run(self) -> None:
        assert self._wake is not None
        while not self._closing:
            self._wake.clear()
            if self._paused is not None or self._wedged is not None or self._hosts_hung:
                self._drop_kept_note()
                self._busy = False
                self._refresh_lane()
                await self._sleep(None)
                continue
            if not any(e.queued for e in self._entries.values()):
                self._drop_kept_note()
                self._retry_at = None
                self._recheck = False
                self.memory_wait.end()
                self._memory_retry_at = None
                self._card = None               # the episode ends; an owed guard stays owed
                self._busy, self._hold_msg = False, None
                self._refresh_lane()
                await self._sleep(None)
                continue
            now = self._clock.monotonic()
            if self._retry_at is not None and now < self._retry_at and not self._recheck:
                self._drop_kept_note()
                self._busy = False
                self._refresh_lane()
                await self._sleep(self._retry_at - now)
                continue
            self._retry_at, self._recheck = None, False
            entry, snap, wake_at = self._pick_entry(now)
            if entry is None:
                self._drop_kept_note()
                self._busy, self._hold_msg = False, self._hold_message(now)
                self._refresh_lane()
                await self._sleep(None if wake_at is None else wake_at - now)
                continue
            self._hold_msg = None
            await self._dispatch(entry, snap)

    def _snapshot(self, hosts: Iterable[str]) -> HostSnapshot:
        current = self._hosts.current()
        names = set(hosts)
        if current is not None:
            names.add(current)
        models: dict[str, frozenset[str]] = {}
        loads: dict[str, float] = {}
        for host in names:
            loaded = self._hosts.models(host)
            if loaded is not None:
                models[host] = frozenset(loaded)
            at = self._hosts.last_load_at(host)
            if at is not None:
                loads[host] = at
        return HostSnapshot(current, models, loads)

    def _eligible(self) -> list[GpuRequest]:
        """The queued requests the loop may dispatch now: while recovering, only ``recovery``
        requests (the canary first, §10.9.2)."""
        return [e.request for e in self._entries.values()
                if e.queued and (self._recovery is None or e.request.priority == RECOVERY)]

    def _pick_entry(self, now: float) -> tuple[_Entry | None, HostSnapshot, float | None]:
        waiting = self._eligible()
        snap = self._snapshot(r.host for r in waiting)
        chosen = pick(waiting, snap, now, self.timers, self._last_production)
        if chosen is None:
            return None, snap, residency_ends(waiting, snap, self.timers)
        return self._entries[chosen.id], snap, None

    def _hold_message(self, now: float) -> str:
        """The idle lane's words when every queued request is held (§10.5.3)."""
        waiting = self._eligible()
        if not waiting:
            return "Queued GPU work waits for the GPU to recover"
        snap = self._snapshot(r.host for r in waiting)
        for r in ordered(waiting, snap, now, self.timers):
            reason = hold_reason(r, waiting, snap, now, self.timers, self._last_production)
            if reason == HOLD_RESIDENCY:
                return f"Work for {r.host} waits for {snap.current}'s minimum residency"
            if reason == HOLD_AFTER_CHAPTER:
                return f"Work for {r.host} waits for the current chapter to finish"
            if reason == HOLD_LONG_CALL:
                return "A long Lab call waits for interactive work"
        return "Queued GPU work is waiting"

    def _stop_reason(self, entry: _Entry, *, waiting: bool = False) -> str | None:
        """Why the dispatch of ``entry`` must stop before sending: ``cancelled``, ``closing``,
        ``wedged``, ``paused``, ``recovering`` (only the canary goes), or (while waiting for the
        lease) ``withdrawn`` for a lower-rank request."""
        if entry.cancelled:
            return "cancelled"
        if self._closing:
            return "closing"
        if self._wedged is not None:
            return "wedged"
        if self._paused is not None:
            return "paused"
        if self._hosts_hung:
            return "hung"
        if self._recovery is not None and entry.request.priority != RECOVERY:
            return "recovering"
        if waiting:
            best, _, _ = self._pick_entry(self._clock.monotonic())
            if best is not None and best is not entry and best.request.rank < entry.request.rank:
                return "withdrawn"
        return None

    def _stopped(self, entry: _Entry, reason: str, *, at: str) -> None:
        """A dispatch stopped before sending: a cancelled request ends; any other keeps its
        place and the loop decides again."""
        if reason == "cancelled":
            self._finish(entry, Outcome("cancelled"), cmd=entry.request.cmd, cancelled_at=at)

    async def _dispatch(self, entry: _Entry, snap: HostSnapshot) -> None:
        r = entry.request
        self._active = entry
        try:
            if snap.needs_switch(r):
                self._drop_kept_note()
                # Shown until this dispatch ends: teardown, settle, spawn and the model's load
                # (the cold request's lifecycle load is this dispatch's section).
                self._switching = f"Switching the GPU from {snap.current} to {r.host}"
                self._refresh_lane()
            elif not snap.alive(r.host):
                self._drop_kept_note()
            try:
                client = await self._hosts.ensure_ready(r.host)
            except Exception as exc:
                stop = self._stop_reason(entry)
                if stop is not None:
                    # The lane stopped meanwhile (wedged by a teardown that didn't settle, a hung
                    # host, a pause, shutdown): the request keeps its place, as a wait would.
                    log.warning("The %s host could not be made ready for %s (%s); it keeps its "
                                "place (%s).", r.host, r.id, exc, stop)
                    self._stopped(entry, stop, at="queued")
                    return
                log.exception("The %s host could not be made ready for %s.", r.host, r.id)
                self._finish(entry, Outcome("error", code="host_unavailable",
                                            message=f"The {r.host} host isn't available: {exc}"),
                             cmd=r.cmd)
                return
            stop = self._stop_reason(entry)
            if stop is not None:
                self._stopped(entry, stop, at="queued")
                return
            step = self._step_for(entry, client)
            acquired = await self._acquire(entry, step, client)
            if acquired is not None:
                await self._section(entry, step, client, *acquired)
        except ls.LeaseError as exc:
            log.error("GPU lease problem while dispatching %s: %s", r.id, exc)
            if self.in_flight is None and self._lease.section is not None:
                self._release(self._lease.section.fd, None)
            self.pause("lease_problem")
        except Exception:
            log.exception("The GPU dispatch of %s failed.", r.id)
            if self.in_flight is None and self._lease.section is not None:
                self._release(self._lease.section.fd, None)
            self._finish(entry, Outcome("error", code="internal",
                                        message="The GPU arbiter failed; see the engine log."),
                         cmd=r.cmd)
        finally:
            self._active = None
            if self._switching is not None:
                self._switching = None
                self._refresh_lane()

    def _step_for(self, entry: _Entry, client: HostClient) -> Step:
        """The request's own command, or first its model's ``load`` when the host doesn't have
        the model (the request is cold and keeps its place until it is warm), or its voice's
        ``voice.prepare`` after the host answered ``voice_unknown`` (§8.7.3)."""
        r = entry.request
        if r.cmd in MODEL_COMMANDS and r.cmd != "load":
            loaded = self._hosts.models(client.host) or frozenset()
            if r.model_key not in loaded:
                return Step(r, self._lifecycle_id("load"),
                            {"cmd": "load", "model_key": r.model_key}, lifecycle=True)
        if entry.prepare_next and r.prepare is not None:
            return Step(r, self._lifecycle_id("prepare"), dict(r.prepare), lifecycle=True)
        return Step(r, entry.retry_id or r.id, dict(r.command), r.expected_s)

    def _lifecycle_id(self, kind: str) -> str:
        return f"{LIFECYCLE_PREFIX}{kind}:{next(self._lifecycle)}"

    def _retry_id(self, request_id: str) -> str:
        """A fresh req_id for sending a request's own command again: a host process refuses one
        it has seen (§1.2.3). ``<id>.r<n>``, cut to fit; kept out of later requests' ids."""
        n = 2
        while True:
            suffix = f".r{n}"
            rid = request_id[:REQ_ID_MAX - len(suffix)] + suffix
            if rid not in self._ids:
                self._ids.add(rid)
                return rid
            n += 1

    # -- the lease (§10.3.4, §10.3.6, §10.8.1) -----------------------------------------------

    async def _acquire(self, entry: _Entry, step: Step, client: HostClient
                       ) -> tuple[ls.WaitResult, bool, str | None] | None:
        """Wait for the lease through ``client.fd``. Returns the wait's result, whether the
        previous holder was another app (§10.8.1) and that app if one was seen; or None when the
        wait was withdrawn or cancelled (a cancelled request ends; any other keeps its place)."""
        assert self._wake is not None
        loop = asyncio.get_running_loop()
        finished: asyncio.Future[None] = loop.create_future()
        token = object()

        def settle() -> None:
            if not finished.done():
                finished.set_result(None)

        def done(_: ls.LeaseWait) -> None:
            loop.call_soon_threadsafe(settle)

        def event(ev: dict[str, Any]) -> None:
            loop.call_soon_threadsafe(self._lease_event, token, step, ev)

        dir_mtime = gd.lease_dir_mtime_ns(self._lease.directory)
        self._wait_token = token
        # §10.9.7: the canary (the only `recovery` request) is its own `canary` section.
        purpose = (CANARY_PURPOSE if step.request.priority == RECOVERY and not step.lifecycle
                   else step.cmd)
        wait = self._lease.start_wait(client.fd, host=client.host, purpose=purpose,
                                      on_event=event, on_done=done)
        self._note_kept = False                 # a kept waiter note is this wait's now
        stop: str | None = None
        try:
            while not finished.done():
                waker = asyncio.ensure_future(self._wake.wait())
                try:
                    await asyncio.wait((finished, waker), return_when=asyncio.FIRST_COMPLETED)
                finally:
                    waker.cancel()
                if finished.done():
                    break
                self._wake.clear()
                stop = self._stop_reason(entry, waiting=True)
                if stop == "withdrawn":
                    wait.withdraw()
                elif stop is not None:
                    wait.cancel()
                if stop is not None:
                    await finished
        finally:
            if not wait.done:                   # the loop itself was cancelled
                wait.cancel()
            self._wait_token = None
            self._lease_wait = self._holder = self._waiting = None     # waiting_lease ends
        result = wait.result(0)
        entry.lease_wait_s += result.wait_s
        evidence = _foreign_evidence(result)
        if result.foreign_holders:
            self._foreign_app = str(result.foreign_holders[-1].get("app"))
        if result.acquired and stop is None:
            foreign = gd.handover_is_foreign(
                saw_foreign_holder=self._foreign_pending or evidence,
                own_write_mtime_ns=self._own_mtime, dir_mtime_ns=dir_mtime)
            previous = self._foreign_app if foreign else None
            self._foreign_pending, self._foreign_app = False, None
            self.sections += 1
            self._busy = True                   # VoxPop's section: the lane is running
            self._refresh_lane()
            self._emit_lease(step.req_id, "acquired", waited_s=result.wait_s,
                             max_hold_s=max_hold_s(step.cmd, scale=self.timers.scale))
            return result, foreign, previous
        self._foreign_pending = self._foreign_pending or evidence
        if result.acquired:                     # taken just as the wait was ended: give it back
            self.sections += 1                  # (unpublished: no `acquired` went out for it)
            self._release(client.fd, None)
        elif result.outcome == "withdrawn":
            self._note_kept = True              # for the wait that follows at once
        else:
            self._own_mtime = gd.lease_dir_mtime_ns(self._lease.directory)
        if stop is not None:
            self._stopped(entry, stop, at="lease_wait")
        return None

    def _lease_event(self, token: object, step: Step, ev: dict[str, Any]) -> None:
        if token is not self._wait_token:
            return                              # a late event of a wait that has ended
        state = ev.get("state")
        if state in ("waiting", "holder"):
            holder = ev.get("holder")
            seen = dict(holder) if isinstance(holder, Mapping) else None
            self._holder = seen
            self._lease_wait = lease_message(seen)
            if state == "waiting" or self._waiting is None:
                waited = ev.get("waited_s")
                waited_s = float(waited) if isinstance(waited, (int, float)) else 0.0
                self._waiting = {"since": ls.instant(self._clock.time() - waited_s),
                                 "host": step.host, "purpose": step.cmd,
                                 "work_item_id": step.request.work_item_id}
            self._refresh_lane()
            self._emit_lease(step.req_id, str(state), holder=holder,
                             waited_s=ev.get("waited_s"))

    def _emit_lease(self, req_id: str, state: str, **fields: Any) -> None:
        if self._on_lease_event is None:
            return
        try:
            self._on_lease_event(protocol.lease_event(req_id, state, **fields))
        except Exception:
            log.exception("A GPU lease event for %s could not be delivered.", req_id)

    def _release(self, fd: int, req_id: str | None) -> float:
        """Release the lease if ``fd`` holds it (§10.3.6), and note the lease directory's mtime
        after this write of VoxPop's own (§10.8.1's handover test). Returns ``held_s``."""
        section = self._lease.section
        if section is None or section.fd != fd:
            return 0.0
        held = self._lease.release(fd)
        self._own_mtime = gd.lease_dir_mtime_ns(self._lease.directory)
        if req_id is not None:
            self._emit_lease(req_id, "released", held_s=held)
        return held

    def _drop_kept_note(self) -> None:
        """A withdrawn wait kept the waiter note for a wait that follows at once; none does."""
        if self._note_kept:
            self._note_kept = False
            self._lease.end_wait()
            self._own_mtime = gd.lease_dir_mtime_ns(self._lease.directory)

    # -- one section: guard, admission, send ---------------------------------------------------

    async def _section(self, entry: _Entry, step: Step, client: HostClient,
                       waited: ls.WaitResult, foreign: bool, previous: str | None) -> None:
        """One lease section, held through ``client.fd``: the guard where it is needed,
        admission, then the send. It always ends released, except under a command still in
        flight (a hung host keeps the lease, §10.4.2). The request ends after the release."""
        r = entry.request
        record: dict[str, Any] = {
            "request_id": r.id, "req_id": step.req_id, "host": client.host, "cmd": step.cmd,
            "priority": r.priority, "work_item_id": r.work_item_id,
            "wait": {"outcome": waited.outcome, "wait_s": waited.wait_s,
                     "yield_s": waited.yield_s, "attempts": waited.attempts,
                     "foreign_holders": [dict(h) for h in waited.foreign_holders]},
            "handover": foreign, "previous_holder": previous, "guard": [],
            "guard_verdict": GUARD_SKIPPED, "proceeded_unproven": [], "admission": None,
            "outcome": None, "code": None, "held_s": 0.0, "overrun_s": None}
        end: _End | None = None
        try:
            end = await self._section_body(entry, step, client, foreign, previous, record)
        finally:
            # A hung host keeps the lease (§10.4.2), and so does a wedged GPU (§10.9.5).
            if self.in_flight is None and self._wedged is None:
                record["held_s"] = self._release(client.fd, step.req_id)
                entry.held_s += record["held_s"]
            self._refresh_lane()
            if self._on_section is not None:
                try:
                    self._on_section(record)
                except Exception:
                    log.exception("A GPU section record could not be delivered.")
        if end is not None:
            self._finish(entry, end.outcome, cmd=end.cmd, cancelled_at=end.cancelled_at,
                         overrun_s=end.overrun_s, oom_failed=end.oom_failed)

    async def _section_body(self, entry: _Entry, step: Step, client: HostClient, foreign: bool,
                            previous: str | None, record: dict[str, Any]) -> _End | None:
        """Returns how the request ends, or None when it keeps its place (or is retried)."""
        r = entry.request
        # The guard, where §10.8.1 requires it: context creation always runs it in full.
        if step.cmd == "load" and not self._hosts.has_context(client.host):
            trigger: str | None = gd.TRIGGER_CONTEXT
        elif self._guard_owed is not None:
            trigger = self._guard_owed
        elif foreign:
            trigger = gd.TRIGGER_HANDOVER
        else:
            trigger = None
        if trigger is not None and not await self._check_card(trigger, record, previous):
            record["outcome"] = WAITING_CARD
            return None
        stop = self._stop_reason(entry)
        if stop is not None:
            record["outcome"] = "stopped"
            return _End(Outcome("cancelled"), r.cmd, "lease_wait") if stop == "cancelled" else None

        # Admission (§10.7.3).
        decision = await asyncio.to_thread(self._admit, step)
        if decision is not None:
            record["admission"] = decision.lease_log()
            if not decision.admitted:
                record["outcome"] = WAITING_MEMORY
                await self._refused(entry, client, decision, record)
                return None
            if self.memory_wait.end():          # admission passed: waiting_memory ends
                self._memory_retry_at = None
                self._refresh_lane()
        stop = self._stop_reason(entry)
        if stop is not None:
            record["outcome"] = "stopped"
            return _End(Outcome("cancelled"), r.cmd, "lease_wait") if stop == "cancelled" else None

        # Send: its timeout starts now (§10.4.1).
        if not step.lifecycle:
            entry.queued = False
            if r.priority == PRODUCTION:
                self._last_production = LastProduction(r.host, r.chapter_id)
        outcome, overrun = await self._send(entry, step, client)
        record["outcome"], record["code"], record["overrun_s"] = outcome.kind, outcome.code, overrun

        if outcome.incident:
            await self._incident(step, client, outcome)
        elif (outcome.kind == "error" and outcome.code == "oom" and not step.lifecycle
              and r.work_item_id is not None):
            failed = await self._oom_step(entry, client, outcome, decision, record)
            if failed is None:
                return None                     # retried once, as a new section
            return _End(failed, step.cmd, overrun_s=overrun, oom_failed=True)
        elif (outcome.kind == "error" and outcome.code == "voice_unknown" and not step.lifecycle
              and r.prepare is not None):
            # §8.7.3: a restarted host's voice cache is empty. Its voice.prepare goes first (a
            # lifecycle step, its own section), then the generation is retried once; a second
            # voice_unknown for the same dispatch is `internal`.
            if entry.cancelled:
                return _End(Outcome("cancelled"), r.cmd, "queued")
            if not entry.voice_retried:
                log.info("The %s host doesn't hold voice %s for %s: preparing it, then retrying.",
                         client.host, r.command.get("voice_key"), r.id)
                entry.voice_retried = entry.prepare_next = True
                entry.retry_id = self._retry_id(r.id)
                entry.queued = True
                return None
            return _End(Outcome("error", code="internal", fatal=False,
                                message=f"The {client.host} host lost voice "
                                        f"{r.command.get('voice_key')} right after preparing it.",
                                event=outcome.event), step.cmd, overrun_s=overrun)
        if step.lifecycle and outcome.kind == "done":
            if step.cmd == "voice.prepare":
                entry.prepare_next = False
            if entry.cancelled:                 # cancelled while its model loaded
                return _End(Outcome("cancelled"), r.cmd, "queued")
            return None                         # its model is loaded: it keeps its place
        cancelled_at = None
        if outcome.kind == "cancelled":
            at = (outcome.event or {}).get("at")
            cancelled_at = at if isinstance(at, str) else "section"
        return _End(outcome, step.cmd, cancelled_at, overrun)

    async def _check_card(self, trigger: str, record: dict[str, Any],
                          previous_holder: str | None) -> bool:
        """Run the guard while holding the lease (§10.8.1) and act on its verdict (§10.8.6,
        ``card_action``). Proceeding ends any ``waiting_card`` episode. Waiting starts or goes
        on with one: lane ``waiting_card``, one notice per episode, and a re-check after
        ``card_recheck_s``; the section then ends released. A guard that fails to run counts as
        ``not_measurable`` with the app ``unknown`` (the safe side is to wait)."""
        result: gd.GuardResult | None = None
        error: str | None = None
        try:
            result = await asyncio.to_thread(self._guard.run, trigger,
                                             previous_holder=previous_holder,
                                             voxpop_mb=self._hosts.vram_mb())
        except Exception as exc:
            log.exception("The GPU guard failed (%s).", trigger)
            error = str(exc) or type(exc).__name__
        once = frozenset(self._card.once) if self._card is not None else frozenset()
        remembered = self.remembered()
        if result is not None:
            self.last_guard = result
            action = card_action(result.verdict, activity=result.activity,
                                 apps=result.app_keys, remembered=remembered, once=once)
            if (not action.proceed and action.reason != CARD_ACTIVITY
                    and self._covers is not None and self._covers(result)):
                action = replace(action, proceed=True, reason=CARD_COVERED, waiting_for=())
            entry = result.to_record()
            verdict = result.verdict
        else:
            action = card_action(gd.NOT_MEASURABLE, activity=None, apps=(),
                                 remembered=remembered, once=once)
            entry = {"verdict": gd.NOT_MEASURABLE, "trigger": trigger, "error": error}
            verdict = gd.NOT_MEASURABLE
        entry["action"] = action.as_record()
        record["guard"].append(entry)
        record["guard_verdict"] = GUARD_PROCEEDED_UNPROVEN if action.used else verdict
        if action.proceed:
            if action.used:
                record["proceeded_unproven"] = list(dict.fromkeys(
                    [*record["proceeded_unproven"], *action.used]))
                log.warning("Proceeding beside %s on the owner's choice (unproven).",
                            ", ".join(action.used))
            self.proceeded_unproven = action.used if action.reason != CARD_COVERED else ()
            self._guard_owed = None
            if self._card is not None:
                self._card = None               # the episode ends
                self._refresh_lane()
            return True
        self._guard_owed = trigger
        self._retry_at = self._clock.monotonic() + self.timers.card_recheck_s
        if result is not None:
            message = card_message(result.verdict, action.apps, foreign_mb=result.foreign_mb,
                                   activity=result.activity, reason=result.reason)
        else:
            message = card_message(gd.NOT_MEASURABLE, action.apps, error=error)
        retry_at = self._clock.time() + self.timers.card_recheck_s
        if self._card is None:
            self._card = _CardEpisode(self._clock.time(), message, retry_at, action)
            self._notice(card_notice(action, message, result.apps if result is not None else (),
                                     req_id=record.get("request_id")))
        else:
            card = self._card
            card.message, card.retry_at, card.action = message, retry_at, action
            card.checks += 1
        self._refresh_lane()
        return False

    async def _refused(self, entry: _Entry, client: HostClient, decision: adm.Decision,
                       record: dict[str, Any]) -> None:
        """Admission refused (§10.7.3): the guard if the shortfall isn't VoxPop's own, unload
        the idle models that cover it (inside this section), then ``waiting_memory``."""
        wait = self.memory_wait.refused(decision)
        if wait.notice is not None:
            self._notice(wait.notice)
        if wait.run_guard:
            await self._check_card(gd.TRIGGER_SHORTFALL, record, None)
        if wait.evict:
            await self._evict(entry, client, wait.evict)
        self._retry_at = wait.retry_at
        self._memory_retry_at = self._clock.time() + self.timers.memory_recheck_s
        self._refresh_lane()

    async def _evict(self, entry: _Entry, client: HostClient,
                     models: Sequence[adm.IdleModel]) -> None:
        """Unload ``models`` from ``client``'s host inside the section already held."""
        loaded = self._hosts.models(client.host) or frozenset()
        keys = [m.key for m in models if m.key in loaded]
        if len(keys) < len(models):
            log.info("Not unloading %s: not loaded on the %s host.",
                     [m.key for m in models if m.key not in loaded], client.host)
        if not keys:
            return
        self._lease.set_purpose("unload")
        step = Step(entry.request, self._lifecycle_id("unload"),
                    {"cmd": "unload", "model_keys": keys}, lifecycle=True)
        outcome, _ = await self._send(entry, step, client)
        if outcome.incident:
            await self._incident(step, client, outcome)
        elif outcome.kind != "done":
            log.warning("Unloading %s from the %s host ended %s (%s).", keys, client.host,
                        outcome.kind, outcome.code or outcome.message)

    async def _send(self, entry: _Entry, step: Step, client: HostClient
                    ) -> tuple[Outcome, float | None]:
        """Send one command and wait for its end. Its timeout starts now (§10.4.1); when it
        expires the lane is ``hung`` (§10.4.2): nothing else is dispatched and the lease stays
        held until the host answers by itself (``overrun_s``) or the owner stops it (``exit``)."""
        expected = step.expected_s
        if expected is None:
            expected = default_expected_s(step.command, scale=self.timers.scale)
        limit = timeout_s(step.cmd, expected, scale=self.timers.scale)
        started = self._clock.monotonic()
        flight = InFlight(host=client.host, cmd=step.cmd, req_id=step.req_id,
                          request_id=entry.request.id, since=self._clock.time(),
                          timeout_s=limit, started=started, expected_s=expected)
        self.in_flight = flight
        entry.sent = (client, step.req_id)
        self._busy = True
        self._refresh_lane()
        task = asyncio.ensure_future(self._call(client, step))
        overrun: float | None = None
        done, _ = await asyncio.wait((task,), timeout=limit)
        if not done:
            log.warning("The %s host hasn't answered %s (%s) within %.1f s: hung.", client.host,
                        step.cmd, step.req_id, limit)
            self._hung = f"The {client.host} host hasn't answered for {duration_text(limit)}"
            self._refresh_lane()
            if self._on_hung is not None:
                try:
                    self._on_hung(flight)
                except Exception:
                    log.exception("The hung-host hook failed.")
            await asyncio.wait((task,))
            overrun = max(0.0, self._clock.monotonic() - started - limit)
            log.warning("The %s host answered %s %.1f s after its timeout (recovered by "
                        "itself).", client.host, step.req_id, overrun)
        outcome = task.result()
        self.in_flight = None
        entry.sent = None
        if self._hung is not None:              # it answered: hung ends
            self._hung = None
            self._refresh_lane()
        return outcome, overrun

    async def _call(self, client: HostClient, step: Step) -> Outcome:
        try:
            outcome = await client.send(step.req_id, step.command)
        except Exception as exc:
            log.exception("Sending %s to the %s host failed.", step.req_id, client.host)
            return Outcome("exit", fatal=True,
                           message=f"The {client.host} host's connection failed: {exc}")
        if not isinstance(outcome, Outcome):
            log.error("The %s host's client returned %r for %s.", client.host, outcome,
                      step.req_id)
            return Outcome("error", code="internal", message="The host client misbehaved.")
        return outcome

    async def _incident(self, step: Step, client: HostClient, outcome: Outcome) -> None:
        """A fatal error or an exit (§10.9): the incident hook runs with the lease held."""
        what = outcome.message or outcome.code or outcome.kind
        self._incident_msg = f"The {client.host} host failed: {what}"
        self._refresh_lane()
        flight = InFlight(host=client.host, cmd=step.cmd, req_id=step.req_id,
                          request_id=step.request.id, since=self._clock.time(), timeout_s=0.0,
                          started=self._clock.monotonic())
        try:
            if self._on_incident is None:
                log.warning("No incident procedure is wired: releasing the GPU lease after %s "
                            "on the %s host.", what, client.host)
                return
            try:
                await self._on_incident(flight, outcome)
            except Exception:
                log.exception("The incident procedure failed for %s.", step.req_id)
        finally:
            # The hook's own part ends; the procedure keeps the lane with begin_recovery().
            self._incident_msg = None

    async def _oom_step(self, entry: _Entry, client: HostClient, outcome: Outcome,
                        decision: adm.Decision | None, record: dict[str, Any]
                        ) -> Outcome | None:
        """§10.7.5: a work item's first ``oom`` unloads idle models (inside this section) and
        puts the request back in its place, to be sent again as a new section (None). The second
        fails it (the returned outcome), runs the guard, and three in a row pause the lane."""
        r = entry.request
        assert r.work_item_id is not None
        need = decision.need_mb if decision is not None else None
        free = decision.free_mb if decision is not None else None
        oom = self.oom.on_oom(r.work_item_id, need_mb=need, free_mb=free)
        if oom.action == "retry":
            # The figures admission passed on were wrong (it ran out anyway), so every idle model
            # goes, least recently used first: the retry is the command's only one.
            idle = self._hosts.idle_models(client.host, exclude=[r.model_key or ""])
            evict = adm.oom_eviction(idle)
            if evict:
                await self._evict(entry, client, evict)
            entry.queued = True
            return None
        if oom.run_guard:
            await self._check_card(gd.TRIGGER_OOM, record, None)
        if oom.pause_lane:
            if oom.notice is not None:
                self._notice(oom.notice)
            self.pause(adm.OOM_PAUSE_REASON)
        return replace(outcome, message=oom.message or outcome.message)

    # -- bookkeeping -----------------------------------------------------------------------

    def _finish(self, entry: _Entry, outcome: Outcome, *, cmd: str,
                cancelled_at: str | None = None, overrun_s: float | None = None,
                oom_failed: bool = False) -> None:
        r = entry.request
        self._entries.pop(r.id, None)
        entry.queued = False
        if r.work_item_id is not None and not oom_failed:
            self.oom.on_outcome(r.work_item_id)
        if not entry.future.done():
            entry.future.set_result(GpuResult(r, outcome, cmd, cancelled_at=cancelled_at,
                                              lease_wait_s=entry.lease_wait_s,
                                              held_s=entry.held_s, overrun_s=overrun_s))
        self._wake_up()

    def _notice(self, notice: dict[str, Any]) -> None:
        if self._on_notice is None:
            return
        try:
            self._on_notice(notice)
        except Exception:
            log.exception("A GPU notice could not be delivered.")

    # -- the lane (§10.5.6) ---------------------------------------------------------------

    def _conditions(self) -> list[tuple[str, str | None, float | None]]:
        """Every lane state that applies now, with its reason and re-check time (wall clock).
        ``idle``, ``running`` and ``waiting_lease`` are the loop's own activity: ``running``
        from VoxPop's section until the loop has nothing left to send (sticky between
        sections, so consecutive lines don't flicker through ``idle``)."""
        out: list[tuple[str, str | None, float | None]] = []
        if self._wedged is not None:
            out.append((WEDGED, self._wedged, None))
        if self._hung is not None or self._hosts_hung:
            out.append((HUNG, self._hung if self._hung is not None
                        else next(iter(self._hosts_hung.values())), None))
        recovering = self._incident_msg or self._recovery
        if recovering is not None:
            out.append((RECOVERING, recovering, None))
        if self._paused is not None:
            out.append((PAUSED, PAUSE_MESSAGES.get(self._paused), None))
        if self._switching is not None:
            out.append((SWITCHING, self._switching, None))
        if self.memory_wait.active:
            out.append((WAITING_MEMORY, self.memory_wait.message, self._memory_retry_at))
        if self._card is not None:
            out.append((WAITING_CARD, self._card.message, self._card.retry_at))
        if self._lease_wait is not None:
            out.append((WAITING_LEASE, self._lease_wait, None))
        if self.in_flight is not None or self._busy:
            out.append((RUNNING, None, None))
        out.append((IDLE, self._hold_msg, None))
        return out

    def _refresh_lane(self) -> None:
        """Show the first state that applies (``shown_state``) with its own reason."""
        conditions = self._conditions()
        state = shown_state(c[0] for c in conditions)
        _, message, retry_at = next(c for c in conditions if c[0] == state)
        self._set_lane(state, message, pause_reason=self._paused, retry_at=retry_at)

    def _set_lane(self, state: str, message: str | None = None, *,
                  pause_reason: str | None = None, retry_at: float | None = None) -> None:
        lane = self.lane
        canary = self._canary_pending
        if (state, message, pause_reason, retry_at, canary) == (
                lane.state, lane.message, lane.pause_reason, lane.retry_at,
                lane.canary_pending):
            return
        since = lane.since if state == lane.state else self._clock.time()
        self.lane = Lane(state, message, pause_reason, since, retry_at, canary)
        if self._on_lane is not None:
            try:
                self._on_lane(self.lane.as_status())
            except Exception:
                log.exception("A GPU lane change could not be delivered.")
