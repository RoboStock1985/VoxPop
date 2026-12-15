"""Device incidents (SPEC §10.9.1-§10.9.4, §10.9.7): the records, the ordered procedure, the work
items' infrastructure count and quarantine, the breakers and the canary.

A device incident (§10.9.1) is a fatal CUDA error, a host that dies after creating its CUDA
context (or inside a lease section, §8.12.2), a supervised server failing mid-request (M4+), or
the owner stopping a hung host. ``IncidentProcedure.handle`` walks §10.9.2's steps in order:

1. stop admitting GPU work: the lane shows ``recovering`` (``begin_recovery``) and the incident
   note is opened (§10.10.6);
2. keep the lease: the failing section holds it; when none ran (an idle host died) it is taken
   now, and a foreign holder delays the rest;
3. stop every VoxPop GPU host, one at a time: a live one is torn down, a dead one reaped;
4. settle (§10.9.5, a port ``incidents-settle`` fills); a failure wedges the GPU (§10.9.6): lane
   ``wedged``, the lease kept;
5. requeue or quarantine the work items in flight (§10.9.3): at an item's second incident it is
   quarantined;
6. the breakers (§10.9.4): B1, 3 device incidents within 10 minutes; B2, 2 within 60 minutes while
   unattended; B3, one within the first 5 GPU commands after a restart, the canary included
   (unless the incident quarantined its item, which explains it). A trip pauses the lane
   (``breaker``), releases the lease, notifies, and the procedure ends;
7. back off 30 s x 2^(k-1), at most 900 s (k: device incidents in the last 60 minutes, this one
   included), with the lease released;
8. canary pending: the next GPU request first runs the canary (§10.9.7) in a fresh host. A pass
   ends the recovery and the triggering request runs next; a failure records ``canary_failed``,
   pauses the lane (``canary_failed``) and notifies.

Steps 1-6 run inside the arbiter's incident hook, where the failing section still holds the
lease; the hook then returns and the arbiter releases the lease, which is step 7's release. Steps
7-8 run in a task of their own (``vp-incident``). The procedure reaches the rest of the engine
only through ports: the lane (``GpuArbiter``), the lease, the hosts, settle, the work items, the
canary and the incidents table. ``arbiter-hosts`` wires the real pool and arbiter; the tests
script them. Choices made where SPEC is silent or contradicts itself are in
``docs/build/spec-errata/incidents-procedure.md``.

Also here (``incidents-settle``; its choices are in ``docs/build/spec-errata/incidents-settle.md``):

- **Settle (§10.9.5):** ``VramSettle`` is the settle port. It reads device memory every 0.5 s
  after the reap. It is flat when the last 4 readings lie within 16 MiB, at least 2 s after the
  reap, and settled once flat with half the hosts' VRAM back (``before_mb`` from
  ``DeviceHistory``). Flat but not back runs the guard. Not settled by 120 s fails, and three
  failed readings in a row hold to the deadline as ``not_measurable``. Planned stops settle
  through the same port (``PlannedStop``).
- **The wedged GPU (§10.9.6):** a wedge writes the setting ``gpu.wedged_at`` (``WedgeMarker``),
  which a passing canary clears. ``IncidentProcedure.wedge`` wedges from outside an incident:
  a leftover in state ``D`` (§10.4.8), or a planned stop that doesn't settle.
- **Sleep and resume (§10.9.8):** ``SleepWatch``. A suspend pauses the lane (``suspend``). A
  resume comes from the launcher's event or the 5 s clock backstop. It waits for the command in
  flight, tears every host down under the lease (``IncidentProcedure.tear_down_hosts``), then
  unpauses with the canary first.
- **At engine start (§10.9.9):** ``start_check`` picks the lane's pause reason and whether the
  canary is owed. ``IncidentProcedure.at_start`` applies it, seeds the breakers from the last
  hour's rows, and adopts the incidents the last run left open.
"""
from __future__ import annotations

import asyncio
import io
import json
import logging
import math
import secrets
import threading
import unicodedata
from collections import deque
from collections.abc import Awaitable, Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Final, Protocol

import numpy as np
import soundfile as sf

from . import arbiter as arb
from . import evidence as ev
from . import guard as gd
from . import registry
from .gpu import Clock, GpuMemory, SystemClock, Unreadable
from .ids import new_id, parse_iso

log = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Records (§10.9.1)
# ---------------------------------------------------------------------------

CUDA_ERROR: Final = "cuda_error"
HOST_DIED: Final = "host_died"
SERVER_ERROR: Final = "server_error"
STOPPED_BY_OWNER: Final = "stopped_by_owner"
HUNG: Final = "hung"
STUCK_HOST: Final = "stuck_host"
SETTLE_FAILED: Final = "settle_failed"
CANARY_FAILED: Final = "canary_failed"
KINDS: Final = tuple(ev.INCIDENT_KINDS)
# The kinds that may be device incidents, and so run §10.9.2's procedure (host_died only when it
# is one; otherwise it is recorded and ends at once).
PROCEDURE_KINDS: Final = (CUDA_ERROR, HOST_DIED, SERVER_ERROR, STOPPED_BY_OWNER)

# The note's outcomes (§10.10.6).
OPEN: Final = "open"
RECOVERED: Final = "recovered"
RECOVERED_BY_ITSELF: Final = "recovered_by_itself"
PAUSED_BREAKER: Final = "paused_breaker"
PAUSED_CANARY: Final = "paused_canary"
WEDGED: Final = "wedged"
RELEASED_BY_OWNER: Final = "released_by_owner"

_SUMMARY: Final[Mapping[str, str]] = {
    CUDA_ERROR: "A CUDA error stopped {who}",
    HOST_DIED: "{Who} exited unexpectedly",
    SERVER_ERROR: "{Who} failed in the middle of a request",
    STOPPED_BY_OWNER: "{Who} was stopped while it was hung",
    HUNG: "{Who} stopped answering",
    STUCK_HOST: "{Who} could not be stopped",
    SETTLE_FAILED: "The GPU's memory did not settle after {who} stopped",
    CANARY_FAILED: "The test line after a GPU error failed",
}


def is_device_incident(kind: str, *, cuda_initialized: bool | None = None,
                       in_section: bool = False) -> bool:
    """§10.9.1's "Device incident?" column. ``host_died`` is one when the host had initialised
    CUDA, or when it died inside a lease section (§8.12.2: "Inside a section, §10 treats it as a
    device incident")."""
    if kind not in ev.INCIDENT_KINDS:
        raise ValueError(f"Unknown incident kind {kind!r}; expected one of {KINDS}.")
    fixed = ev.INCIDENT_KINDS[kind]
    if fixed is not None:
        return fixed
    return bool(cuda_initialized) or in_section


def classify(outcome: arb.Outcome, *, stopped_by_owner: bool = False) -> str:
    """The record kind for a command that ended in an incident (``outcome.incident``): the
    owner's Stop it -> ``stopped_by_owner``; a fatal ``cuda`` error -> ``cuda_error``; an exit or
    any other fatal error (the host exits after it, §8.12.1) -> ``host_died``."""
    if not outcome.incident:
        raise ValueError(f"A {outcome.kind} outcome is not an incident.")
    if stopped_by_owner:
        return STOPPED_BY_OWNER
    if outcome.kind == "error" and outcome.code == "cuda":
        return CUDA_ERROR
    return HOST_DIED


def summary(kind: str, host: str | None) -> str:
    """The incidents row's one-line ``summary``."""
    who = f"the {host} host" if host else "a GPU host"
    return _SUMMARY[kind].format(who=who, Who=who[0].upper() + who[1:])


@dataclass(frozen=True)
class Detected:
    """What the engine knows of a failure when it is detected: the input of
    ``IncidentProcedure.handle``. ``in_section``: VoxPop's lease section was running (the
    arbiter's incident hook); False when an idle host died. ``in_flight``: the work items whose own
    GPU command had been sent and had no terminal event (§10.9.3); ``detected_at`` is wall-clock
    seconds (None: now)."""
    kind: str
    host: str | None = None
    in_section: bool = True
    cuda_initialized: bool | None = None
    detected_at: float | None = None
    pid: int | None = None
    pid_start_ticks: int | None = None
    env_lock_sha256: str | None = None
    command: str | None = None
    req_id: str | None = None
    model_key: str | None = None
    voice_id: str | None = None
    engine_key: str | None = None
    error: Mapping[str, Any] | None = None
    in_flight: tuple[str, ...] = ()
    host_stderr: str | Sequence[str] | None = None
    stacks_dumped: bool | None = None

    def __post_init__(self) -> None:
        if self.kind not in ev.INCIDENT_KINDS:
            raise ValueError(f"Unknown incident kind {self.kind!r}; expected one of {KINDS}.")

    @property
    def device_incident(self) -> bool:
        return is_device_incident(self.kind, cuda_initialized=self.cuda_initialized,
                                  in_section=self.in_section)


def detected_from(flight: arb.InFlight, outcome: arb.Outcome, *,
                  request: arb.GpuRequest | None = None, stopped_by_owner: bool = False,
                  cuda_initialized: bool | None = None, pid: int | None = None,
                  pid_start_ticks: int | None = None, env_lock_sha256: str | None = None,
                  voice_id: str | None = None, engine_key: str | None = None,
                  host_stderr: str | Sequence[str] | None = None,
                  detected_at: float | None = None) -> Detected:
    """A ``Detected`` for the arbiter's incident hook (``on_incident(in_flight, outcome)``): the
    failing section holds the lease. ``request`` is the arbiter request the step served; its work
    item is in flight only when the step was its own command, not one of the arbiter's lifecycle
    steps for it (a model's load)."""
    own = not flight.req_id.startswith(arb.LIFECYCLE_PREFIX)
    work = request.work_item_id if request is not None else None
    code = outcome.code if outcome.code else ("exited" if outcome.kind == "exit" else None)
    return Detected(
        kind=classify(outcome, stopped_by_owner=stopped_by_owner), host=flight.host,
        in_section=True, cuda_initialized=cuda_initialized, detected_at=detected_at, pid=pid,
        pid_start_ticks=pid_start_ticks, env_lock_sha256=env_lock_sha256, command=flight.cmd,
        req_id=flight.req_id, model_key=request.model_key if request is not None else None,
        voice_id=voice_id, engine_key=engine_key,
        error={"code": code, "message": outcome.message},
        in_flight=(work,) if own and work is not None else (), host_stderr=host_stderr)


# ---------------------------------------------------------------------------
# Back-off (§10.9.2 step 7)
# ---------------------------------------------------------------------------

BACKOFF_BASE_S: Final = 30.0
BACKOFF_MAX_S: Final = 900.0
BACKOFF_WINDOW_S: Final = 3600.0     # k counts the device incidents of the last 60 minutes


def backoff_s(k: int, *, scale: float = 1.0) -> float:
    """30 s x 2^(k-1), at most 900 s; ``k`` >= 1 includes this incident. ``scale`` is the fake
    time scale (§9.6.5)."""
    if isinstance(k, bool) or not isinstance(k, int) or k < 1:
        raise ValueError(f"k counts this incident, so it is at least 1; got {k!r}.")
    return min(BACKOFF_BASE_S * 2.0 ** min(k - 1, 30), BACKOFF_MAX_S) * scale


# ---------------------------------------------------------------------------
# Infrastructure attempts and quarantine (§10.9.3)
# ---------------------------------------------------------------------------

REQUEUED: Final = "requeued"
QUARANTINED: Final = "quarantined"
QUARANTINE_AT: Final = 2                      # incidents, not retries (PLAN §6 Rule 5)
QUARANTINE_CODE: Final = "suspected_crash_trigger"   # the work item's error_code (§12.6.2)
TEXT_EXCERPT_MAX: Final = ev.TEXT_EXCERPT_MAX  # 80 characters
_COUNT_WORDS: Final = {2: "two", 3: "three", 4: "four", 5: "five"}


def in_flight_action(infra_incidents: int) -> str:
    """What happens to an item in flight once its count includes this incident: ``requeued`` at
    1 (same inputs, same attempt, so the same seed), ``quarantined`` from 2."""
    if infra_incidents < 1:
        raise ValueError(f"The count includes this incident, so it is at least 1; "
                         f"got {infra_incidents}.")
    return QUARANTINED if infra_incidents >= QUARANTINE_AT else REQUEUED


def text_excerpt(text: str | None) -> str | None:
    """The first 80 characters (code points after NFC, §1.4.1) of the spoken text, its runs of
    white space shown as one space."""
    if text is None:
        return None
    return " ".join(unicodedata.normalize("NFC", text).split())[:TEXT_EXCERPT_MAX]


@dataclass(frozen=True)
class Quarantine:
    """Why an item was quarantined: the incidents it was in flight at, its engine and the start
    of its text (§10.9.3). ``reason`` is SPEC's sentence; ``message`` adds the engine and the
    excerpt, for the item's ``error_message`` (§12.6.2)."""
    incident_ids: tuple[str, ...]
    engine_key: str | None = None
    text_excerpt: str | None = None
    code: str = QUARANTINE_CODE

    @property
    def reason(self) -> str:
        n = len(self.incident_ids)
        count = _COUNT_WORDS.get(n, str(n))
        return (f"Suspected crash trigger: in flight at {count} GPU incidents "
                f"({', '.join(self.incident_ids)})")

    @property
    def message(self) -> str:
        parts = [self.reason + "."]
        if self.engine_key:
            parts.append(f"Engine: {self.engine_key}.")
        if self.text_excerpt:
            parts.append(f"Text: “{self.text_excerpt}”")
        return " ".join(parts)

    def as_record(self) -> dict[str, Any]:
        return {"code": self.code, "reason": self.reason, "incident_ids": list(self.incident_ids),
                "engine_key": self.engine_key, "text_excerpt": self.text_excerpt}


@dataclass(frozen=True)
class ItemInfo:
    """A work item as the procedure needs it: its infrastructure count so far (``infra_attempts``
    in §12's table, §10.9.3's ``infra_incidents``), the incidents it was in flight at, its engine
    and its spoken text."""
    work_item_id: str
    infra_incidents: int = 0
    incident_ids: tuple[str, ...] = ()
    engine_key: str | None = None
    text: str | None = None


class WorkItems(Protocol):
    """The work items (the scheduler's, over §12's ``work_items``). ``requeue`` and
    ``quarantine`` each raise the item's count by one and add the incident, in one transaction:
    ``dispatched`` -> ``queued`` in its old place with the same inputs and attempt, or
    ``dispatched`` -> ``quarantined`` with ``error_code``/``error_message`` (§12.6.2)."""

    def item(self, work_item_id: str) -> ItemInfo | None: ...

    def requeue(self, work_item_id: str, incident_id: str) -> None: ...

    def quarantine(self, work_item_id: str, incident_id: str, why: Quarantine) -> None: ...


@dataclass
class MemoryItem:
    id: str
    text: str | None = None
    engine_key: str | None = None
    status: str = "dispatched"
    infra_incidents: int = 0
    incident_ids: list[str] = field(default_factory=list)
    error_code: str | None = None
    error_message: str | None = None
    parent_item_id: str | None = None


class MemoryWorkItems:
    """``WorkItems`` in memory: for tests and fake runs, and the model the scheduler's database
    version follows. ``retry`` is the owner's retry of a quarantined item: a new item (a final
    state is never left, §12.6.2) that carries the count, so one more incident quarantines it
    again at once (§10.9.3)."""

    def __init__(self, items: Iterable[MemoryItem] = ()) -> None:
        self.items: dict[str, MemoryItem] = {i.id: i for i in items}
        self.log: list[tuple[str, str, str]] = []    # (action, work item, incident)
        self._n = 0

    def add(self, work_item_id: str, *, text: str | None = None,
            engine_key: str | None = None) -> MemoryItem:
        item = MemoryItem(work_item_id, text=text, engine_key=engine_key)
        self.items[work_item_id] = item
        return item

    def item(self, work_item_id: str) -> ItemInfo | None:
        it = self.items.get(work_item_id)
        if it is None:
            return None
        return ItemInfo(it.id, it.infra_incidents, tuple(it.incident_ids), it.engine_key, it.text)

    def _bump(self, work_item_id: str, incident_id: str) -> MemoryItem:
        it = self.items[work_item_id]
        it.infra_incidents += 1
        it.incident_ids.append(incident_id)
        return it

    def requeue(self, work_item_id: str, incident_id: str) -> None:
        it = self._bump(work_item_id, incident_id)
        it.status = "queued"
        self.log.append((REQUEUED, work_item_id, incident_id))

    def quarantine(self, work_item_id: str, incident_id: str, why: Quarantine) -> None:
        it = self._bump(work_item_id, incident_id)
        it.status = "quarantined"
        it.error_code, it.error_message = why.code, why.message
        self.log.append((QUARANTINED, work_item_id, incident_id))

    def retry(self, work_item_id: str) -> MemoryItem:
        old = self.items[work_item_id]
        if old.status != "quarantined":
            raise ValueError(f"{work_item_id} is {old.status}, not quarantined.")
        self._n += 1
        new = MemoryItem(f"{work_item_id}.retry{self._n}", text=old.text,
                         engine_key=old.engine_key, status="queued",
                         infra_incidents=old.infra_incidents,
                         incident_ids=list(old.incident_ids), parent_item_id=old.id)
        self.items[new.id] = new
        return new


# ---------------------------------------------------------------------------
# Breakers (§10.9.4)
# ---------------------------------------------------------------------------

B1, B2, B3 = ev.BREAKERS
BREAKERS: Final = ev.BREAKERS
B1_INCIDENTS: Final = 3
B1_WINDOW_S: Final = 600.0
B2_INCIDENTS: Final = 2
B2_WINDOW_S: Final = 3600.0
UNATTENDED_S: Final = 900.0          # no state-changing UI request in the last 15 minutes
B3_COMMANDS: Final = 5               # the first 5 GPU commands after a restart, the canary first
BREAKER_WHY: Final[Mapping[str, str]] = {
    B1: "3 GPU errors within 10 minutes",
    B2: "2 GPU errors within an hour while nobody was using VoxPop",
    B3: "a GPU error within the first 5 GPU commands after a restart",
}


@dataclass(frozen=True)
class BreakerCheck:
    """Step 6's result: the breaker that tripped (the first of B1, B2, B3 that does), and the
    figures it was decided on. ``k`` (device incidents in the last 60 minutes, this one included)
    sets the back-off."""
    tripped: str | None
    k: int
    burst: int                        # device incidents in B1's window
    unattended: bool
    commands_since_restart: int | None   # None: no restart is being watched (B3)
    item_quarantined: bool = False    # this incident quarantined its item: B3 doesn't apply

    def as_record(self) -> dict[str, Any]:
        return {"tripped": self.tripped, "k": self.k, "burst": self.burst,
                "unattended": self.unattended,
                "commands_since_restart": self.commands_since_restart,
                "item_quarantined": self.item_quarantined}


class Breakers:
    """The breakers' state: the device incidents' ``detected_at`` (wall clock; the windows roll
    by it and a resume never resets them) and B3's count of GPU commands since the last restart
    (incident recovery, resume from sleep, or the owner resuming: each runs a canary first, which
    is command 1). ``scale`` is the fake time scale (§9.6.5)."""

    def __init__(self, history: Iterable[float] = (), *, scale: float = 1.0) -> None:
        self.scale = scale
        self._times: list[float] = sorted(float(t) for t in history)
        self._commands: int | None = None

    @property
    def times(self) -> tuple[float, ...]:
        return tuple(self._times)

    def add(self, detected_at: float) -> None:
        self._times.append(float(detected_at))
        self._times.sort()
        horizon = max(B2_WINDOW_S, BACKOFF_WINDOW_S, 86400.0) * self.scale
        newest = self._times[-1]
        self._times = [t for t in self._times if newest - t <= horizon]

    def within(self, now: float, window_s: float) -> int:
        """Device incidents detected in the ``window_s`` up to ``now``, both ends included."""
        span = window_s * self.scale
        return sum(1 for t in self._times if 0.0 <= now - t <= span)

    def restart(self) -> None:
        """A restart's canary is about to be sent: B3 watches the next 5 GPU commands."""
        self._commands = 0

    def command_done(self) -> None:
        """A GPU command ended (the canary included); after the 5th, B3 stops watching."""
        if self._commands is None:
            return
        self._commands += 1
        if self._commands >= B3_COMMANDS:
            self._commands = None

    @property
    def commands_since_restart(self) -> int | None:
        return self._commands

    def check(self, now: float, *, unattended: bool,
              item_quarantined: bool = False) -> BreakerCheck:
        """Step 6 for the device incident just added at ``now``. ``item_quarantined``: this
        incident quarantined the item in flight (its second failure on identical inputs), which
        explains it, so B3 doesn't trip and the queue carries on (§10.9.3); B1 and B2 still
        apply."""
        k = self.within(now, BACKOFF_WINDOW_S)
        burst = self.within(now, B1_WINDOW_S)
        tripped: str | None = None
        if burst >= B1_INCIDENTS:
            tripped = B1
        elif unattended and self.within(now, B2_WINDOW_S) >= B2_INCIDENTS:
            tripped = B2
        elif (self._commands is not None and self._commands < B3_COMMANDS
              and not item_quarantined):
            tripped = B3
        return BreakerCheck(tripped, max(k, 1), burst, unattended, self._commands,
                            item_quarantined)


def is_unattended(now: float, last_user_action_at: float | str | None, *,
                  scale: float = 1.0) -> bool:
    """No state-changing request from the UI in the last 15 minutes (§10.9.4; §6 records
    ``last_user_action_at``, an instant or epoch seconds). None (none since start) is
    unattended."""
    if last_user_action_at is None:
        return True
    if isinstance(last_user_action_at, str):
        last = parse_iso(last_user_action_at).timestamp()
    else:
        last = float(last_user_action_at)
    return now - last >= UNATTENDED_S * scale


# ---------------------------------------------------------------------------
# The canary (§10.9.7)
# ---------------------------------------------------------------------------

CANARY_TEXT: Final = "This is a short check that the voice engine is working."
CANARY_SEED: Final = 1
CANARY_MIN_S: Final = 0.5
CANARY_MIN_RMS_DBFS: Final = -50.0
CANARY_SECTION: Final = "canary"         # the canary's lease purpose (its own section)
CANARY_PASS, CANARY_FAIL, CANARY_NOT_RUN = ev.CANARY_RESULTS
CANARY_WAV: Final = "canary.wav"
CANARY_JSON: Final = "canary.json"
CANARY_PROBE: Final = "canary-probe.wav"     # the NQ canary's input when no take has passed NQ
TTS_TASK: Final = "tts"
ASR_TASK: Final = "asr"
_DB_FLOOR: Final = -120.0


@dataclass(frozen=True)
class CanaryCheck:
    """The note's ``canary`` object (§10.10.6): ``pass``, ``fail`` or ``not_run``."""
    result: str
    reason: str | None = None
    duration_s: float | None = None
    rms_dbfs: float | None = None

    def __post_init__(self) -> None:
        if self.result not in ev.CANARY_RESULTS:
            raise ValueError(f"A canary result is one of {ev.CANARY_RESULTS}, "
                             f"got {self.result!r}.")

    @property
    def passed(self) -> bool:
        return self.result == CANARY_PASS

    def as_record(self) -> dict[str, Any]:
        return {"result": self.result, "reason": self.reason, "duration_s": self.duration_s,
                "rms_dbfs": self.rms_dbfs}


def _rms_dbfs(frames: np.ndarray[Any, Any]) -> float:
    if frames.size == 0:
        return _DB_FLOOR
    power = float(np.mean(np.square(frames, dtype=np.float64)))
    if power <= 0.0:
        return _DB_FLOOR
    return max(_DB_FLOOR, 10.0 * math.log10(power))


def check_tts_canary(audio: str | Path | bytes) -> tuple[CanaryCheck, bytes | None]:
    """§10.9.7's TTS pass: the output decodes, lasts at least 0.5 s, has only finite samples, and
    its RMS level is at least -50 dBFS (§1.4.1: no sine correction). Returns the check and the
    audio as FLAC for the note's ``canary.flac`` (None when it doesn't decode or isn't finite)."""
    try:
        source: Any = io.BytesIO(audio) if isinstance(audio, bytes) else str(audio)
        frames, rate = sf.read(source, dtype="float64", always_2d=True)
    except Exception as exc:  # noqa: BLE001 - any failure to decode fails the canary
        return CanaryCheck(CANARY_FAIL, f"The test line's audio doesn't decode ({exc})"), None
    rate = int(rate)
    duration = frames.shape[0] / rate if rate > 0 else 0.0
    if not np.isfinite(frames).all():
        return CanaryCheck(CANARY_FAIL, "The test line's audio has samples that aren't finite",
                           round(duration, 3)), None
    rms = _rms_dbfs(frames)
    flac: bytes | None = None
    if frames.shape[0] > 0 and rate > 0:
        buf = io.BytesIO()
        sf.write(buf, np.clip(frames, -1.0, 1.0).astype(np.float32), rate, format="FLAC",
                 subtype="PCM_24")
        flac = buf.getvalue()
    figures = {"duration_s": round(duration, 3), "rms_dbfs": round(rms, 2)}
    if duration < CANARY_MIN_S:
        return CanaryCheck(CANARY_FAIL, f"The test line lasts {duration:.2f} s, under "
                           f"{CANARY_MIN_S} s", **figures), flac
    if rms < CANARY_MIN_RMS_DBFS:
        return CanaryCheck(CANARY_FAIL, f"The test line's RMS level is {rms:.1f} dBFS, under "
                           f"{CANARY_MIN_RMS_DBFS:.0f} dBFS", **figures), flac
    return CanaryCheck(CANARY_PASS, None, **figures), flac


def check_asr_canary(transcript: str | None, *, probe: bool = False) -> CanaryCheck:
    """§10.9.7's GPU ``nq`` pass: the transcript isn't empty. With ``probe`` (no take had passed
    NQ, so a generated signal was transcribed) the command completing is the pass."""
    if probe:
        return CanaryCheck(CANARY_PASS, "No take has passed NQ yet: checked that transcription "
                           "runs")
    if transcript is None or not transcript.strip():
        return CanaryCheck(CANARY_FAIL, "The test transcription came back empty")
    return CanaryCheck(CANARY_PASS)


def transcript_of(event: Mapping[str, Any] | None, out_json: str | Path | None) -> str | None:
    """An ``asr.transcribe`` result's text: ``out_json``'s ``text``, else its words joined."""
    path = (event or {}).get("out_json") or out_json
    if not path:
        return None
    try:
        data = json.loads(Path(str(path)).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(data, Mapping):
        return None
    text = data.get("text")
    if isinstance(text, str):
        return text
    words = data.get("words")
    if isinstance(words, list):
        return " ".join(str(w.get("word", "")) for w in words if isinstance(w, Mapping))
    return None


def canary_task(request: arb.GpuRequest) -> str:
    """Which canary a request gets: ``asr`` for the GPU ``nq`` host's work, else ``tts``."""
    if request.cmd == "asr.transcribe":
        return ASR_TASK
    if request.cmd in ("tts.generate", "voice.prepare"):
        return TTS_TASK
    key = request.model_key
    if key is not None:
        try:
            return ASR_TASK if registry.get_model(key).task == ASR_TASK else TTS_TASK
        except Exception:  # noqa: BLE001 - an unknown model: the TTS canary
            pass
    return TTS_TASK


def write_probe(path: str | Path, *, seconds: float = 1.0, rate: int = 16000) -> Path:
    """The NQ canary's input when no take has passed NQ: a quiet tone, so the host loads, reads
    and transcribes something."""
    t = np.arange(int(seconds * rate)) / rate
    tone = (0.05 * np.sin(2 * math.pi * 220.0 * t)).astype(np.float32)
    dest = Path(path)
    dest.parent.mkdir(parents=True, exist_ok=True)
    sf.write(str(dest), tone, rate, format="WAV", subtype="FLOAT")
    return dest


def canary_command(trigger: arb.GpuRequest, *, out_dir: str | Path,
                   audio: str | Path | None = None) -> dict[str, Any]:
    """The canary's §8 command for the request that triggered it (§10.9.7). TTS: ``tts.generate``
    of ``CANARY_TEXT`` with its model, voice and language, default settings and seed 1, written to
    ``<out_dir>/canary.wav``. ``nq``: ``asr.transcribe`` of ``audio`` with its model."""
    model = trigger.model_key
    if model is None:
        keys = trigger.command.get("model_keys")
        model = keys[0] if isinstance(keys, list) and keys and isinstance(keys[0], str) else None
    if model is None:
        raise ValueError(f"A {trigger.cmd} request names no model to run the canary with.")
    out = Path(out_dir)
    language = trigger.command.get("language")
    if canary_task(trigger) == ASR_TASK:
        if audio is None:
            raise ValueError("The nq canary needs audio to transcribe.")
        command: dict[str, Any] = {"cmd": "asr.transcribe", "model_key": model,
                                   "audio": str(audio), "out_json": str(out / CANARY_JSON)}
    else:
        command = {"cmd": "tts.generate", "model_key": model, "text": CANARY_TEXT,
                   "seed": CANARY_SEED, "params": {}, "out_wav": str(out / CANARY_WAV)}
        voice = trigger.command.get("voice_key")
        if isinstance(voice, str):
            command["voice_key"] = voice
    if isinstance(language, str):
        command["language"] = language
    return command


def canary_request(trigger: arb.GpuRequest, *, out_dir: str | Path,
                   audio: str | Path | None = None, req_id: str | None = None
                   ) -> arb.GpuRequest:
    """The canary as an arbiter request: class ``recovery`` (it goes first while the lane is
    recovering), on the triggering request's host. A TTS canary in the trigger's voice carries
    that voice's ``voice.prepare`` (the trigger's ``prepare``, or the trigger itself when it is
    one): the canary's host is fresh, so its voice cache is empty (§8.7.3)."""
    rid = req_id or f"canary.{secrets.token_hex(6)}"
    command = canary_command(trigger, out_dir=out_dir, audio=audio)
    return arb.GpuRequest(id=rid, host=trigger.host, command=command,
                          priority=arb.RECOVERY, chapter_id=None, work_item_id=None,
                          prepare=_canary_prepare(trigger, command))


def _canary_prepare(trigger: arb.GpuRequest, command: Mapping[str, Any]
                    ) -> dict[str, Any] | None:
    voice = command.get("voice_key")
    if command.get("cmd") != "tts.generate" or not isinstance(voice, str):
        return None
    source = (trigger.prepare if trigger.cmd == "tts.generate"
              else trigger.command if trigger.cmd == "voice.prepare" else None)
    if (not isinstance(source, Mapping) or source.get("cmd") != "voice.prepare"
            or source.get("voice_key") != voice
            or source.get("model_key") != command.get("model_key")):
        return None
    return {k: v for k, v in source.items() if k not in ("req_id", "fault")}


# ---------------------------------------------------------------------------
# Settle (§10.9.5)
# ---------------------------------------------------------------------------

SETTLED: Final = "settled"
VRAM_NOT_FLAT: Final = "vram_not_flat"
VRAM_NOT_RETURNED: Final = "vram_not_returned"
SETTLE_NOT_MEASURABLE: Final = "not_measurable"
SETTLE_INTERVAL_S: Final = 0.5       # a device reading every 0.5 s after the reap
SETTLE_FLAT_READINGS: Final = 4      # flat: the last 4 readings ...
SETTLE_FLAT_BAND_MB: Final = 16      # ... lie within 16 MiB of each other ...
SETTLE_MIN_S: Final = 2.0            # ... at least 2 s after the reap
SETTLE_RETURNED_SHARE: Final = 0.5   # settled: half the hosts' VRAM back ...
SETTLE_SMALL_HOST_MB: Final = 256    # ... or hosts smaller than this
SETTLE_DEADLINE_S: Final = 120.0     # not settled by then: settle_failed
SETTLE_FAILED_READINGS: Final = 3    # failed readings in a row: hold to the deadline
BEFORE_READINGS: Final = 3           # before_mb: the highest of the last 3 readings before


@dataclass(frozen=True)
class SettleResult:
    """The note's ``settle`` (§10.10.6). ``settled`` and ``not_measurable`` (§10.9.5 step 6) let
    the procedure go on; ``vram_not_flat`` and ``vram_not_returned`` are ``settle_failed``.
    ``vram_unexplained``: flat but not back, and the guard named another app (step 4); ``guard``
    is that guard's verdict when it ran."""
    result: str
    before_mb: int | None = None
    after_mb: int | None = None
    released_mb: int | None = None
    host_mb: int | None = None
    seconds: float | None = None
    vram_unexplained: bool = False
    guard: str | None = None

    def __post_init__(self) -> None:
        if self.result not in ev.SETTLE_RESULTS:
            raise ValueError(f"A settle result is one of {ev.SETTLE_RESULTS}, "
                             f"got {self.result!r}.")

    @property
    def ok(self) -> bool:
        return self.result in (SETTLED, SETTLE_NOT_MEASURABLE)

    def as_record(self) -> dict[str, Any]:
        """The note's ``settle`` and the lease log's (§10.9.5: ``before_mb``, ``after_mb``,
        ``released_mb`` and the duration)."""
        return {"result": self.result, "before_mb": self.before_mb, "after_mb": self.after_mb,
                "released_mb": self.released_mb, "host_mb": self.host_mb,
                "seconds": self.seconds}


def is_flat(used_mb: Sequence[int]) -> bool:
    """Step 2's band: the last 4 readings lie within 16 MiB of each other."""
    last = list(used_mb)[-SETTLE_FLAT_READINGS:]
    return len(last) == SETTLE_FLAT_READINGS and max(last) - min(last) <= SETTLE_FLAT_BAND_MB


def returned_enough(released_mb: int | None, host_mb: int | None) -> bool:
    """Step 3: half the hosts' VRAM came back, or the hosts had less than 256 MiB. When
    ``before_mb`` or ``host_mb`` is unknown the share can't be judged, and a flat card settles
    (errata: the canary and admission still check the card before work)."""
    if host_mb is not None and host_mb < SETTLE_SMALL_HOST_MB:
        return True
    if released_mb is None or host_mb is None:
        return True
    return released_mb >= SETTLE_RETURNED_SHARE * host_mb


def _used_mb(reading: Any) -> int | None:
    if isinstance(reading, Unreadable) or not isinstance(reading, Mapping):
        return None
    used = reading.get("used_mb")
    if isinstance(used, bool) or not isinstance(used, (int, float)) or not math.isfinite(used):
        return None
    return int(used)


class DeviceHistory:
    """The device readings (§10.7.1) the engine took, with their wall-clock times: settle's
    ``before_mb``. ``watch(device)`` wraps a ``DeviceMemory`` so each good reading is kept, and
    admission and the settle can share it; ``add`` keeps one read elsewhere."""

    def __init__(self, *, clock: Clock | None = None, keep: int = 64) -> None:
        self.clock: Clock = clock or SystemClock()
        self._readings: deque[tuple[float, int]] = deque(maxlen=keep)
        self._lock = threading.Lock()

    def add(self, used_mb: int, at: float | None = None) -> None:
        when = self.clock.time() if at is None else float(at)
        with self._lock:
            self._readings.append((when, int(used_mb)))

    def note(self, reading: GpuMemory | Unreadable) -> GpuMemory | Unreadable:
        """Keep a reading if it is one (an ``Unreadable`` isn't); returns it."""
        used = _used_mb(reading)
        if used is not None:
            self.add(used)
        return reading

    def before(self, at: float, *, count: int = BEFORE_READINGS) -> int | None:
        """The highest of the last ``count`` readings taken at or before ``at`` (wall clock);
        None when there is none."""
        with self._lock:
            earlier = sorted(r for r in self._readings if r[0] <= at)
        last = [mb for _, mb in earlier[-count:]]
        return max(last) if last else None

    def watch(self, device: Any) -> WatchedDevice:
        return WatchedDevice(device, self)


class WatchedDevice:
    """A ``DeviceMemory`` whose good readings go into a ``DeviceHistory``."""

    def __init__(self, device: Any, history: DeviceHistory) -> None:
        self.device = device
        self.history = history

    def read(self) -> GpuMemory | Unreadable:
        reading: GpuMemory | Unreadable = self.device.read()
        return self.history.note(reading)

    def versions(self) -> Any:
        return self.device.versions()


@dataclass(frozen=True)
class PlannedStop:
    """A planned teardown's settle (§10.9.5: "Planned stops settle too"), as the settle port takes
    it beside an ``Incident``: ``detected_at`` is when the stop was sent (wall clock),
    ``host_mb`` the VRAM of the hosts stopped."""
    id: str
    detected_at: float
    host_mb: int | None = None
    hosts: tuple[str, ...] = ()
    host: str | None = None


class VramSettle:
    """The settle port (§10.9.5), ``async (subject) -> SettleResult``, where ``subject`` is an
    ``Incident`` or a ``PlannedStop``.

    ``before_mb`` is the highest of the last three readings in ``history`` before the subject's
    ``detected_at``, and ``host_mb`` is the subject's. After the reap it reads ``device`` every
    0.5 s. Each reading goes into ``history``, and a reading that fails counts as failed.

    - Once flat (the last 4 within 16 MiB, at least 2 s after the reap), half the VRAM back, or
      hosts under 256 MiB, is ``settled``.
    - Flat but not back runs ``guard`` once (a ``GuardResult``, or its verdict): ``shared`` is
      ``settled`` with ``vram_unexplained``. Otherwise it keeps reading, so memory a slow
      driver gives back late still settles.
    - At 120 s, flat but not back is ``vram_not_returned``, and not flat is ``vram_not_flat``.
    - Three failed readings in a row hold the lease to the 120 s, then ``not_measurable``.

    ``scale`` is the fake time scale (§9.6.5). ``on_result(result)`` gets every settle, for the
    lease log. ``threaded`` runs the device read and the guard in a thread (each blocks: up to
    5 s for ``nvidia-smi``, about 5 s for the guard)."""

    def __init__(self, device: Any, *, history: DeviceHistory | None = None,
                 guard: Callable[[], Any] | None = None, clock: Clock | None = None,
                 sleep: Callable[[float], Awaitable[None]] | None = None, scale: float = 1.0,
                 on_result: Callable[[SettleResult], None] | None = None,
                 threaded: bool = True) -> None:
        if not scale > 0:
            raise ValueError(f"scale must be above 0, got {scale!r}.")
        self.device = device
        self.clock: Clock = clock or (history.clock if history is not None else SystemClock())
        self.history = history if history is not None else DeviceHistory(clock=self.clock)
        self.guard = guard
        self.scale = scale
        self.on_result = on_result
        self.threaded = threaded
        self._sleep = sleep or asyncio.sleep

    async def __call__(self, subject: Any) -> SettleResult:
        before = self.history.before(float(subject.detected_at))
        host_mb = getattr(subject, "host_mb", None)
        result = await self.run(before_mb=before, host_mb=host_mb)
        log.info("Settle for %s: %s.", getattr(subject, "id", "a stop"), result.as_record())
        return result

    async def run(self, *, before_mb: int | None, host_mb: int | None) -> SettleResult:
        """Settle from now (the hosts have been reaped)."""
        interval = SETTLE_INTERVAL_S * self.scale
        minimum = SETTLE_MIN_S * self.scale
        deadline = SETTLE_DEADLINE_S * self.scale
        start = self.clock.monotonic()
        window: list[int] = []
        failed = 0
        flat = False
        after: int | None = None
        verdict: str | None = None

        def done(result: str, *, unexplained: bool = False) -> SettleResult:
            released = None if before_mb is None or after is None else before_mb - after
            out = SettleResult(result, before_mb=before_mb, after_mb=after, released_mb=released,
                               host_mb=host_mb,
                               seconds=round(self.clock.monotonic() - start, 3),
                               vram_unexplained=unexplained, guard=verdict)
            if self.on_result is not None:
                try:
                    self.on_result(out)
                except Exception:  # noqa: BLE001 - the settle's result stands
                    log.exception("A settle's result couldn't be logged.")
            return out

        due = start
        while True:
            used = _used_mb(await self._read())
            elapsed = self.clock.monotonic() - start
            if used is None:
                failed += 1
                if failed >= SETTLE_FAILED_READINGS:
                    log.warning("GPU memory can't be read after the hosts stopped; the lease is "
                                "held for the settle's full %.0f s.", deadline)
                    rest = deadline - (self.clock.monotonic() - start)
                    if rest > 0:
                        await self._sleep(rest)
                    return done(SETTLE_NOT_MEASURABLE)
            else:
                failed = 0
                after = used
                window = [*window, used][-SETTLE_FLAT_READINGS:]
                flat = elapsed >= minimum and is_flat(window)
                if flat:
                    released = None if before_mb is None else before_mb - used
                    if returned_enough(released, host_mb):
                        return done(SETTLED)
                    if verdict is None:
                        verdict = await self._guard_verdict()
                        if verdict == gd.SHARED:
                            return done(SETTLED, unexplained=True)
            if self.clock.monotonic() - start >= deadline:
                return done(VRAM_NOT_RETURNED if flat else VRAM_NOT_FLAT)
            due = max(due + interval, self.clock.monotonic())   # a slow guard: no burst after
            await self._sleep(max(0.0, due - self.clock.monotonic()))

    async def _read(self) -> Any:
        try:
            if self.threaded:
                reading = await asyncio.to_thread(self.device.read)
            else:
                reading = self.device.read()
        except Exception as exc:  # noqa: BLE001 - a failed reading, as §10.7.1's
            log.warning("A settle reading failed: %s", exc)
            return Unreadable(str(exc))
        if not (isinstance(self.device, WatchedDevice) and self.device.history is self.history):
            self.history.note(reading)
        return reading

    async def _guard_verdict(self) -> str:
        if self.guard is None:
            return gd.NOT_MEASURABLE
        try:
            result = (await asyncio.to_thread(self.guard)) if self.threaded else self.guard()
        except Exception:  # noqa: BLE001 - no verdict: the memory isn't explained
            log.exception("The guard failed during a settle.")
            return gd.NOT_MEASURABLE
        verdict = result if isinstance(result, str) else getattr(result, "verdict", None)
        return verdict if isinstance(verdict, str) else gd.NOT_MEASURABLE


# ---------------------------------------------------------------------------
# Ports
# ---------------------------------------------------------------------------

class LanePort(Protocol):
    """The GPU lane: ``arbiter.GpuArbiter``."""

    def begin_recovery(self, message: str = ..., *, canary_pending: bool = True) -> None: ...

    def end_recovery(self) -> None: ...

    def pause(self, reason: str = ...) -> None: ...

    def resume(self) -> None: ...

    def wedge(self, message: str = ...) -> None: ...


class LeasePort(Protocol):
    """The GPU lease as the procedure needs it when no section holds it (an idle host died):
    ``held`` (VoxPop holds it now, through any OFD); ``take`` waits for it through one of the
    engine's OFDs (a foreign holder delays it); ``release`` gives back what ``take`` took."""

    def held(self) -> bool: ...

    async def take(self) -> None: ...

    def release(self) -> None: ...


@dataclass(frozen=True)
class HostReaped:
    """A host after ``HostsPort.reap``: gone, or ``stuck`` (still in the driver after its
    teardown timeout and ``SIGKILL``, §10.4.1)."""
    host: str
    stuck: bool = False
    detail: Mapping[str, Any] = field(default_factory=dict)


class HostsPort(Protocol):
    """VoxPop's GPU hosts (the host pool). ``gpu_hosts``: every one alive or not yet reaped;
    ``send_stop`` starts a live host's teardown (§10.3.5) and returns False when it is already
    dead; ``reap`` waits for its exit. Under the incident's hold neither takes the lease."""

    def gpu_hosts(self) -> Sequence[str]: ...

    async def send_stop(self, host: str) -> bool: ...

    async def reap(self, host: str) -> HostReaped: ...


class CanaryPort(Protocol):
    """How the canary runs: ``next_request`` waits for the next ordinary GPU request (the one
    that triggers the canary, §10.9.7); ``run`` sends a ``recovery`` request in a host started
    after ``fresh_since`` (wall clock), tearing an older one down first."""

    async def next_request(self) -> arb.GpuRequest: ...

    async def run(self, request: arb.GpuRequest, *, fresh_since: float) -> arb.GpuResult: ...


class IncidentRows(Protocol):
    """The ``incidents`` table (§12): one row per record, written at each change."""

    def save(self, row: Mapping[str, Any]) -> None: ...


class ArbiterCanary:
    """``CanaryPort`` over a ``GpuArbiter``: the trigger is the first ordinary request in
    §10.5.3's order that names a model (polled: the arbiter has no arrival hook); ``run`` is
    ``arbiter.run``. ``fresh(host, since)`` (the pool's) tears down a host started before
    ``since``; without it the host is taken as fresh (the procedure stopped every host)."""

    def __init__(self, arbiter: arb.GpuArbiter, *, poll_s: float = 0.25,
                 fresh: Callable[[str, float], Awaitable[None]] | None = None) -> None:
        self.arbiter = arbiter
        self.poll_s = poll_s
        self.fresh = fresh

    async def next_request(self) -> arb.GpuRequest:
        while True:
            for r in self.arbiter.waiting():
                if r.priority != arb.RECOVERY and (r.model_key is not None
                                                   or r.command.get("model_keys")):
                    return r
            await asyncio.sleep(self.poll_s)

    async def run(self, request: arb.GpuRequest, *, fresh_since: float) -> arb.GpuResult:
        if self.fresh is not None:
            await self.fresh(request.host, fresh_since)
        return await self.arbiter.run(request)


class EngineLease:
    """``LeasePort`` over the engine's ``LeaseClient`` (``arbiter-hosts``): what the procedure
    takes when no section holds the lease (an idle host died, §10.9.2 step 2; the sleep resume's
    teardown, §10.9.8). ``take`` waits through the engine's own OFD, opened on first use and never
    passed to a host, on a ``vp-lease`` thread (§10.3.4), purpose ``teardown``; a foreign holder
    delays it. ``release`` gives back only what that OFD holds. ``held`` is VoxPop holding the
    lease through any OFD (a failing section's). Hosts never lock on ``shutdown`` (§8.7.8), so a
    host stopped under this hold exits. ``host()`` names the host in the holder note;
    ``on_write()`` runs after each release (the arbiter's ``own_lease_write``)."""

    def __init__(self, client: Any, *, purpose: str = "teardown",
                 host: Callable[[], str | None] | None = None,
                 on_write: Callable[[], None] | None = None) -> None:
        self.client = client
        self.purpose = purpose
        self._host = host
        self.on_write = on_write
        self._fd: int | None = None
        self.takes = 0

    @property
    def fd(self) -> int:
        if self._fd is None:
            self._fd = self.client.open_ofd()
        return self._fd

    def held(self) -> bool:
        return self.client.section is not None

    def holds(self) -> bool:
        """This port's own OFD holds the lease."""
        section = self.client.section
        return section is not None and self._fd is not None and section.fd == self._fd

    async def take(self) -> None:
        if self.holds():
            return
        fd = self.fd
        host = None
        if self._host is not None:
            try:
                host = self._host()
            except Exception:  # noqa: BLE001 - the note's host is advisory
                log.exception("The host for the GPU lease's holder note couldn't be read.")
        loop = asyncio.get_running_loop()
        finished: asyncio.Future[None] = loop.create_future()

        def settle() -> None:
            if not finished.done():
                finished.set_result(None)

        wait = self.client.start_wait(fd, host=host or "engine", purpose=self.purpose,
                                      on_done=lambda _: loop.call_soon_threadsafe(settle))
        try:
            await asyncio.shield(finished)
        except asyncio.CancelledError:
            wait.cancel()
            await asyncio.shield(finished)
            if wait.result(0).acquired:
                self.release()
            raise
        result = wait.result(0)
        if not result.acquired:
            raise RuntimeError(f"The GPU lease wait ended {result.outcome}.")
        self.takes += 1

    def release(self) -> None:
        if not self.holds():
            return
        assert self._fd is not None
        self.client.release(self._fd)
        if self.on_write is not None:
            try:
                self.on_write()
            except Exception:  # noqa: BLE001
                log.exception("The lease write hook failed.")

    def close(self) -> None:
        """Close the engine's OFD (shutdown). Kept while it holds the lease: a wedged GPU keeps
        it held until the engine exits (§10.9.6)."""
        if self._fd is None or self.holds():
            return
        fd, self._fd = self._fd, None
        try:
            self.client.close_ofd(fd)
        except Exception:  # noqa: BLE001
            log.exception("The engine's lease fd couldn't be closed.")


# ---------------------------------------------------------------------------
# The incidents table (§12)
# ---------------------------------------------------------------------------

ROW_COLUMNS: Final = (
    "id", "kind", "state", "summary", "opened_at", "closed_at", "host_key", "engine_key",
    "model_key", "work_items_json", "quarantined_json", "lease_json", "memory_pressure",
    "vram_used_mb", "vram_total_mb", "proceed_unproven_json", "breaker", "canary_state",
    "kernel_log", "versions_json", "fake")


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), default=str)


def _int_or_none(value: Any) -> int | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return int(value)


class DbIncidentRows:
    """``IncidentRows`` over the engine's database: an upsert by id. The owner's ``notes`` column
    is left alone."""

    def __init__(self, db: Any) -> None:
        self.db = db

    def save(self, row: Mapping[str, Any]) -> None:
        cols = ROW_COLUMNS
        updates = ", ".join(f"{c} = excluded.{c}" for c in cols if c != "id")
        sql = (f"INSERT INTO incidents ({', '.join(cols)}) VALUES "
               f"({', '.join('?' for _ in cols)}) ON CONFLICT(id) DO UPDATE SET {updates}")
        with self.db.write() as cx:
            cx.execute(sql, [row[c] for c in cols])


class MemoryIncidentRows:
    """``IncidentRows`` in memory (tests, fakes)."""

    def __init__(self) -> None:
        self.rows: dict[str, dict[str, Any]] = {}

    def save(self, row: Mapping[str, Any]) -> None:
        self.rows[str(row["id"])] = dict(row)


def start_rows(db: Any, now: float, *, scale: float = 1.0) -> list[dict[str, Any]]:
    """The ``incidents`` rows §10.9.9 looks at when the engine starts: those the last run left
    ``open``, and those opened in the last hour (the breakers' and the back-off's window)."""
    since = ev.instant(now - BACKOFF_WINDOW_S * scale)
    rows = db.read("SELECT * FROM incidents WHERE state = ? OR opened_at >= ? "
                   "ORDER BY opened_at", (OPEN, since))
    return [dict(r) for r in rows]


# ---------------------------------------------------------------------------
# The wedged GPU's marker (§10.9.6: the setting gpu.wedged_at)
# ---------------------------------------------------------------------------

WEDGED_AT_SETTING: Final = "gpu.wedged_at"


class WedgeMarker(Protocol):
    """The setting ``gpu.wedged_at`` (§10.9.6, §12): the instant the GPU was wedged, or None.
    Set at the wedge; the next start reads it (``wedged_previous_run``); a passing canary clears
    it."""

    def get(self) -> str | None: ...

    def set(self, at: str) -> None: ...

    def clear(self) -> None: ...


class MemoryWedgeMarker:
    """``WedgeMarker`` in memory (tests, fakes)."""

    def __init__(self, value: str | None = None) -> None:
        self.value = value

    def get(self) -> str | None:
        return self.value

    def set(self, at: str) -> None:
        self.value = at

    def clear(self) -> None:
        self.value = None


class DbWedgeMarker:
    """``WedgeMarker`` as the row ``gpu.wedged_at`` of the ``settings`` table. It is the
    engine's, never in the owner's patch: ``settings.py``'s registry doesn't list it (errata)."""

    def __init__(self, db: Any) -> None:
        self.db = db

    def get(self) -> str | None:
        rows = self.db.read("SELECT value_json FROM settings WHERE key = ?",
                            (WEDGED_AT_SETTING,))
        if not rows:
            return None
        try:
            value = json.loads(rows[0]["value_json"])
        except ValueError:
            value = None
        if not isinstance(value, str):
            log.warning("The stored %s isn't an instant; read as wedged now.", WEDGED_AT_SETTING)
            return ev.instant(SystemClock().time())   # still a wedge: the safe side
        return value

    def set(self, at: str) -> None:
        with self.db.write() as cx:
            cx.execute("INSERT INTO settings (key, value_json, updated_at) VALUES (?, ?, ?) "
                       "ON CONFLICT(key) DO UPDATE SET value_json = excluded.value_json, "
                       "updated_at = excluded.updated_at",
                       (WEDGED_AT_SETTING, json.dumps(at), at))

    def clear(self) -> None:
        with self.db.write() as cx:
            cx.execute("DELETE FROM settings WHERE key = ?", (WEDGED_AT_SETTING,))


# ---------------------------------------------------------------------------
# One record
# ---------------------------------------------------------------------------

@dataclass(eq=False)
class Incident:
    """One record (§10.9.1) as the procedure keeps it: its note (§10.10.6; None when the note
    couldn't be written), the steps written so far, and what became of it."""
    id: str
    kind: str
    device_incident: bool
    detected_at: float                 # wall clock
    host: str | None = None
    model_key: str | None = None
    engine_key: str | None = None
    work_items: tuple[str, ...] = ()
    note: ev.IncidentNote | None = None
    outcome: str = OPEN
    ended_at: float | None = None
    steps: list[str] = field(default_factory=list)
    requeued: list[str] = field(default_factory=list)
    quarantined: list[str] = field(default_factory=list)
    settle: SettleResult | None = None
    breaker: BreakerCheck | None = None
    backoff_s: float | None = None
    canary: CanaryCheck | None = None
    host_mb: int | None = None         # the VRAM of the hosts step 3 stopped (§10.7.2), for settle
    stopped: list[str] = field(default_factory=list)   # the hosts step 3 reaped
    base_row: Mapping[str, Any] | None = None   # adopted at start without its note: its row

    @property
    def tripped(self) -> str | None:
        return self.breaker.tripped if self.breaker is not None else None


def incident_row(incident: Incident, *, fake: bool = False) -> dict[str, Any]:
    """§12's ``incidents`` row for a record. §10.10.6's names map onto §12's columns:
    ``detected_at`` -> ``opened_at``, ``ended_at`` -> ``closed_at``, ``outcome`` -> ``state``,
    ``host`` -> ``host_key``; the note directory is found from the id (§12.4.6), and the kernel log
    is ``captured``, ``unavailable`` or (fake workers) ``fake``."""
    rec: Mapping[str, Any] = incident.note.record if incident.note is not None else {}
    device = rec.get("device") or {}
    card = rec.get("card") or {}
    kernel = rec.get("kernel_log") or "unavailable: no incident note"
    proceed = set(card.get("proceed_while_loaded") or {}) | set(card.get("used_unproven") or [])
    row = _row_from_note(incident, rec, device, kernel, proceed, fake=fake)
    if incident.note is None and incident.base_row is not None:
        # Adopted at start with its note gone: what only the note knew stays as the row had it.
        base = incident.base_row
        for col in _NOTE_COLUMNS:
            if col in base:
                row[col] = base[col]
    return row


# The row's columns that come from the note (kept from the stored row when the note is gone).
_NOTE_COLUMNS: Final = ("lease_json", "memory_pressure", "vram_used_mb", "vram_total_mb",
                        "proceed_unproven_json", "kernel_log", "versions_json")


def _row_from_note(incident: Incident, rec: Mapping[str, Any], device: Mapping[str, Any],
                   kernel: str, proceed: set[str], *, fake: bool) -> dict[str, Any]:
    return {
        "id": incident.id, "kind": incident.kind, "state": incident.outcome,
        "summary": summary(incident.kind, incident.host),
        "opened_at": ev.instant(incident.detected_at),
        "closed_at": None if incident.ended_at is None else ev.instant(incident.ended_at),
        "host_key": incident.host, "engine_key": incident.engine_key,
        "model_key": incident.model_key,
        "work_items_json": _json(list(incident.work_items)),
        "quarantined_json": _json(list(incident.quarantined)),
        "lease_json": None if rec.get("lease") is None else _json(rec["lease"]),
        "memory_pressure": int(bool(device.get("memory_pressure"))),
        "vram_used_mb": _int_or_none(device.get("used_mb")),
        "vram_total_mb": _int_or_none(device.get("total_mb")),
        "proceed_unproven_json": _json(sorted(proceed)),
        "breaker": incident.tripped,
        "canary_state": incident.canary.result if incident.canary is not None else CANARY_NOT_RUN,
        "kernel_log": "fake" if fake else ("captured" if kernel == "available" else "unavailable"),
        "versions_json": _json(rec.get("versions") or {}),
        "fake": int(bool(fake)),
    }


# ---------------------------------------------------------------------------
# The procedure (§10.9.2)
# ---------------------------------------------------------------------------

PHASE_IDLE: Final = "idle"                     # no recovery in progress
PHASE_STOPPING: Final = "stopping"             # steps 1-3
PHASE_SETTLING: Final = "settling"             # step 4
PHASE_REQUEUEING: Final = "requeueing"         # step 5
PHASE_BREAKERS: Final = "breakers"             # step 6
PHASE_BACKOFF: Final = "backoff"               # step 7
PHASE_CANARY_PENDING: Final = "canary_pending"  # step 8: waiting for the next GPU request
PHASE_CANARY: Final = "canary"                 # the canary is running
PHASE_PAUSED: Final = "paused"                 # a breaker or a failed canary: the owner resumes
PHASE_WEDGED: Final = "wedged"                 # §10.9.6: for the rest of this engine's life
PHASES: Final = (PHASE_IDLE, PHASE_STOPPING, PHASE_SETTLING, PHASE_REQUEUEING, PHASE_BREAKERS,
                 PHASE_BACKOFF, PHASE_CANARY_PENDING, PHASE_CANARY, PHASE_PAUSED, PHASE_WEDGED)

def _collect(future: asyncio.Future[Any]) -> None:
    if not future.cancelled() and future.exception() is not None:
        log.warning("A canary nobody waited for ended with %r.", future.exception())


RECOVERING_MESSAGE: Final = "Recovering from a GPU error"
CANARY_PENDING_MESSAGE: Final = "A test line runs before the next GPU work"
CANARY_RUNNING_MESSAGE: Final = "Running a test line after a GPU error"
SLEEP_CANARY_MESSAGE: Final = "Checking the GPU after sleep"
WSL_RESTART_STEPS: Final = ("When you're ready, run `wsl --shutdown` in PowerShell, then start "
                            "VoxPop again.")


def backoff_message(seconds: float) -> str:
    return f"Recovering from a GPU error: a test line runs in {arb.duration_text(seconds)}"


def breaker_text(tripped: str) -> str:
    return (f"GPU work is paused after repeated GPU errors ({tripped.upper()}: "
            f"{BREAKER_WHY[tripped]}). Resume it when you're ready; a test line runs first.")


def canary_failed_text(reason: str | None) -> str:
    why = f" ({reason})" if reason else ""
    return (f"GPU work is paused: the test line after a GPU error failed{why}. Resume it when "
            f"you're ready; the test line runs again first.")


def wedged_text(apps: Sequence[str] = ()) -> str:
    """§10.9.6's notice."""
    named = list(apps)
    if named:
        others = ", ".join(named) + " and every other WSL program"
    else:
        others = "every WSL program"
    return (f"The GPU needs a WSL restart. VoxPop has stopped GPU work. Restarting WSL also stops "
            f"{others}. {WSL_RESTART_STEPS}")


class IncidentProcedure:
    """§10.9.2 as a state machine (``phase``), on the engine's event loop.

    Entry points: ``handle(detected)`` (a device incident: the arbiter's incident hook through
    ``detected_from``, or the host supervisor for an idle host); ``record(kind, ...)`` (a record
    of any kind for another procedure, such as ``hung``); ``on_section(record)`` (wire the
    arbiter's ``on_section``: B3 counts GPU commands); ``resume()`` (the owner resumes the lane:
    an owed canary runs first); ``require_canary(message)`` (a resume from sleep, §10.9.8);
    ``status()`` (§10.5.6's ``incidents``); ``close()``.

    Context providers (each optional, each read at detection): ``lease_status`` (§10.3.8),
    ``card`` (``arbiter.card_record``), ``device`` (``{used_mb, total_mb, memory_pressure}``),
    ``versions`` (the stored version record), ``last_user_action`` (§6), ``nq_audio`` (the most
    recent take with an NQ ``pass``), ``wsl_apps`` (labels for the wedged notice),
    ``quarantined_items`` (the database's count) and ``host_vram`` (a host's VRAM, §10.7.2,
    read before step 3 stops it, for settle's ``host_mb``).

    Also (§10.9.5-§10.9.9): ``wedge(kind, ...)`` (a wedge from outside an incident),
    ``tear_down_hosts(reason)`` (a planned teardown of every host: the sleep resume),
    ``owe_canary()``, and ``at_start(check, rows)``. ``wedged_at`` is the ``gpu.wedged_at``
    marker."""

    def __init__(self, *, lane: LanePort, lease: LeasePort, hosts: HostsPort,
                 settle: Callable[[Any], Awaitable[SettleResult]], items: WorkItems,
                 notes: ev.IncidentNotes, canary: CanaryPort | None = None,
                 rows: IncidentRows | None = None, notices: ev.NoticeBoard | None = None,
                 breakers: Breakers | None = None, clock: Clock | None = None,
                 sleep: Callable[[float], Awaitable[None]] | None = None,
                 last_user_action: Callable[[], float | str | None] | None = None,
                 lease_status: Callable[[], Mapping[str, Any] | None] | None = None,
                 card: Callable[[], Mapping[str, Any]] | None = None,
                 device: Callable[[], Mapping[str, Any]] | None = None,
                 versions: Callable[[], Mapping[str, Any]] | None = None,
                 nq_audio: Callable[[], str | Path | None] | None = None,
                 wsl_apps: Callable[[], Sequence[str]] | None = None,
                 quarantined_items: Callable[[], int] | None = None,
                 host_vram: Callable[[str], int | None] | None = None,
                 wedged_at: WedgeMarker | None = None,
                 canary_dir: str | Path | None = None, scale: float = 1.0,
                 fake: bool = False,
                 on_wedge: Callable[[str], None] | None = None) -> None:
        if not scale > 0:
            raise ValueError(f"scale must be above 0, got {scale!r}.")
        self.on_wedge = on_wedge                 # every wedge (the pool's ``set_wedged``)
        self.lane = lane
        self.lease = lease
        self.hosts = hosts
        self.settle = settle
        self.items = items
        self.notes = notes
        self.canary = canary
        self.rows = rows
        self.notices = notices if notices is not None else notes.notices
        self.clock: Clock = clock or SystemClock()
        self.breakers = breakers if breakers is not None else Breakers(scale=scale)
        self.scale = scale
        self.fake = fake
        self.canary_dir = Path(canary_dir) if canary_dir is not None else (
            notes.log_dir / "canary")
        self._sleep = sleep or asyncio.sleep
        self._last_user_action = last_user_action
        self._lease_status = lease_status
        self._card = card
        self._device = device
        self._versions = versions
        self._nq_audio = nq_audio
        self._wsl_apps = wsl_apps
        self._quarantined_items = quarantined_items
        self._host_vram = host_vram
        self.wedged_at = wedged_at

        self.phase = PHASE_IDLE
        self.canary_owed = False                 # the next GPU work runs the canary first
        self.records: list[Incident] = []        # this run's records, oldest first
        self.open: list[Incident] = []           # device incidents awaiting their end state
        self.paused: list[Incident] = []         # the ones that ended paused (owner resumes)
        self.quarantined: list[str] = []
        self.canary_req: str | None = None       # the canary request in flight
        self._fresh_since = 0.0                  # the canary's host must start after this
        self._lock = asyncio.Lock()
        self._task: asyncio.Task[None] | None = None
        self._gen = 0

    # -- entry points -------------------------------------------------------------------------

    async def handle(self, detected: Detected) -> Incident:
        """A failure that may be a device incident. A device incident walks §10.9.2's steps 1-6
        here (the caller holds the failing section's lease, or ``detected.in_section`` is False
        and the lease is taken now); steps 7-8 continue in a task. A ``host_died`` that isn't one
        (no CUDA context, outside a section) is recorded and ends ``recovered_by_itself``."""
        if detected.kind not in PROCEDURE_KINDS:
            raise ValueError(f"{detected.kind} is not handled here; use record().")
        if not detected.device_incident:
            inc = self._open_record(detected, device=False)
            self._finalise(inc, RECOVERED_BY_ITSELF)
            return inc
        async with self._lock:
            return await self._procedure(detected)

    def record(self, kind: str, *, host: str | None = None, detected_at: float | None = None,
               **fields: Any) -> Incident:
        """Open a record of any kind (§10.9.1): an id, its note and its row. Its own procedure
        (``hung``: §10.4.2) ends it with ``finish``. ``fields`` are ``Detected``'s."""
        d = Detected(kind=kind, host=host, detected_at=detected_at, in_section=False, **fields)
        return self._open_record(d, device=d.device_incident)

    def finish(self, incident: Incident, outcome: str, *,
               canary_audio: bytes | None = None,
               host_stderr: str | Sequence[str] | None = None) -> None:
        """End a record: its note is finalised (§10.10.6) and its row updated. ``host_stderr``
        replaces the note's ``host-stderr.txt`` (a hung host's stacks arrive after SIGUSR1)."""
        self._finalise(incident, outcome, canary_audio=canary_audio, host_stderr=host_stderr)

    def add_step(self, incident: Incident, step: str,
                 detail: str | Mapping[str, Any] | None = None) -> None:
        """Add a step to a record another procedure owns (``hung``: the owner's
        ``owner_action``); its note and row are updated."""
        self._step(incident, step, detail)

    def on_section(self, record: Mapping[str, Any]) -> None:
        """The arbiter's ``on_section``: a section that sent one of the requests' own commands
        (not a lifecycle step such as a model's load) counts toward B3's first 5 GPU commands."""
        if record.get("outcome") not in arb.OUTCOMES:
            return
        if str(record.get("req_id") or "").startswith(arb.LIFECYCLE_PREFIX):
            return
        self.breakers.command_done()

    def resume(self) -> bool:
        """The owner resumes the lane (§6's ``lane/resume``; the route refuses a wedged lane).
        When a canary is owed (a breaker, a failed canary, or the engine start's reasons,
        §10.9.9) it runs first, in a fresh host, and B3 counts from it. Returns True when a
        canary runs first."""
        if self.phase == PHASE_WEDGED:
            return False
        if (self.canary_owed and not self._recovering()
                and self.phase in (PHASE_PAUSED, PHASE_IDLE, PHASE_CANARY_PENDING)):
            now = self.clock.time()
            for inc in self.paused:
                self._step(inc, "owner_action", "The owner resumed GPU work; a test line runs "
                           "first")
            self.phase = PHASE_CANARY_PENDING
            self._fresh_since = max(self._fresh_since, now)
            self._lane("begin_recovery", CANARY_PENDING_MESSAGE)
            self._lane("resume")
            self._start(self._canary_flow)
            return True
        self._lane("resume")
        return False

    def require_canary(self, message: str = CANARY_PENDING_MESSAGE) -> None:
        """The next GPU work runs the canary first (a resume from sleep, §10.9.8): the lane
        shows ``recovering`` with ``canary_pending`` until it passes. While the lane is paused
        for a breaker or a failed canary, the canary is only owed: the owner's resume runs it."""
        if self.phase == PHASE_WEDGED:
            return
        self.owe_canary()
        if self._lock.locked() or self._recovering() or self.phase == PHASE_PAUSED:
            return          # an incident's procedure is running: its own canary comes first
        self.phase = PHASE_CANARY_PENDING
        self._lane("begin_recovery", message)
        self._start(self._canary_flow)

    def owe_canary(self) -> None:
        """The first GPU work after the owner resumes runs the canary, in a host started from
        now (§10.9.9's start reasons, a sleep while the lane was paused). Nothing runs now."""
        if self.phase == PHASE_WEDGED:
            return
        self.canary_owed = True
        self._fresh_since = max(self._fresh_since, self.clock.time())

    def wedge(self, kind: str, *, host: str | None = None, pid: int | None = None,
              detail: Mapping[str, Any] | None = None,
              settle: SettleResult | None = None) -> Incident | None:
        """§10.9.6 from outside an incident: a leftover from an earlier run still in state ``D``
        60 s after its ``SIGTERM`` (§10.4.8, ``stuck_host``), or a planned stop whose host won't
        die (``stuck_host``) or whose memory doesn't settle (``settle_failed``, with its
        result). The lane is wedged, nothing VoxPop holds is released, ``gpu.wedged_at`` is set
        and the notice raised. Returns the record; None when the GPU is already wedged."""
        if kind not in (STUCK_HOST, SETTLE_FAILED):
            raise ValueError(f"Only {STUCK_HOST} and {SETTLE_FAILED} wedge the GPU, not {kind!r}.")
        if self.phase == PHASE_WEDGED:
            log.warning("Another %s on a wedged GPU (host %s, pid %s).", kind, host, pid)
            return None
        self._stop_recovery()
        record = Detected(kind=kind, host=host, in_section=False, pid=pid,
                          error={"code": kind, "message": summary(kind, host)})
        return self._wedge_with(record, {"host": host, "pid": pid, **dict(detail or {})},
                                settle=settle)

    async def tear_down_hosts(self, reason: str = "sleep") -> bool:
        """A planned teardown of every VoxPop GPU host (§10.9.8's resume), under the lease:
        it is taken unless VoxPop holds it, each host is stopped and reaped one at a time, and
        the memory settles (§10.9.5: "Planned stops settle too"). A host that won't die or a
        settle that fails wedges the GPU (§10.9.6) with the lease kept; otherwise what was
        taken is released. Returns False when the GPU is wedged."""
        async with self._lock:
            if self.phase == PHASE_WEDGED:
                return False
            hosts = list(self.hosts.gpu_hosts())
            if not hosts:
                return True
            now = self.clock.time()
            took = False
            if not self._lease_held():
                try:
                    await self.lease.take()
                    took = True
                except Exception:  # noqa: BLE001 - stopping the hosts matters more
                    log.exception("The GPU lease couldn't be taken to stop the hosts (%s).",
                                  reason)
            host_mb = self._hosts_mb(hosts)
            try:
                for host in hosts:
                    reaped = await self._stop_host(host, None, reason)
                    if reaped.stuck:
                        self._stop_recovery()
                        self._wedge_with(
                            Detected(kind=STUCK_HOST, host=host, in_section=False,
                                     error={"code": STUCK_HOST,
                                            "message": summary(STUCK_HOST, host)}),
                            {"host": host, "reason": reason, **dict(reaped.detail)},
                            settle=None)
                        return False
                stop = PlannedStop(id=f"stop.{reason}", detected_at=now, host_mb=host_mb,
                                   hosts=tuple(hosts),
                                   host=hosts[0] if len(hosts) == 1 else None)
                try:
                    settled = await self.settle(stop)
                except Exception:  # noqa: BLE001 - unmeasured, as §10.9.5 step 6
                    log.exception("Settle failed to run after stopping the hosts (%s).", reason)
                    settled = SettleResult(SETTLE_NOT_MEASURABLE)
            except asyncio.CancelledError:
                # The engine is shutting down: what was taken is given back once every host is
                # gone; a host not yet reaped keeps it held (§10.9.6).
                if took and not self._unreaped():
                    self._release()
                raise
            if not settled.ok:
                self._stop_recovery()
                self._wedge_with(
                    Detected(kind=SETTLE_FAILED, host=stop.host, in_section=False,
                             error={"code": SETTLE_FAILED,
                                    "message": summary(SETTLE_FAILED, stop.host)}),
                    {"settle": settled.result, "reason": reason, "hosts": list(hosts)},
                    settle=settled)
                return False
            if took:
                self._release()
            return True

    def at_start(self, check: StartCheck, rows: Iterable[Mapping[str, Any]] = ()) -> None:
        """§10.9.9, once, before the arbiter dispatches anything. The breakers get the last
        hour's device incidents, and the incidents the last run left open are adopted (their
        rows and notes end with this run's canary). The lane is paused for
        ``check.pause_reason``. With the canary owed, the owner's resume runs it first, or,
        when nothing pauses the lane, the next GPU work does."""
        for t in check.breaker_history:
            self.breakers.add(t)
        wanted = set(check.open_incidents)
        for row in rows:
            if row.get("id") in wanted and all(r.id != row["id"] for r in self.records):
                self._adopt(row)
        if check.canary_owed:
            self.owe_canary()
        if check.pause_reason is not None:
            self._lane("pause", check.pause_reason)
        elif check.canary_owed:
            self.require_canary(CANARY_PENDING_MESSAGE)

    def status(self) -> dict[str, Any]:
        """§10.5.6's ``incidents``: the open records, the records of the last 24 h, and the
        quarantined items."""
        now = self.clock.time()
        quarantined = len(self.quarantined)
        if self._quarantined_items is not None:
            try:
                quarantined = int(self._quarantined_items())
            except Exception:  # noqa: BLE001 - the status still shows this run's count
                log.exception("The quarantined items could not be counted.")
        return {"open": [i.id for i in self.records if i.outcome == OPEN],
                "last_24h": sum(1 for i in self.records if 0.0 <= now - i.detected_at <= 86400.0),
                "quarantined_items": quarantined}

    async def close(self) -> None:
        """Stop the back-off or canary task (the engine is shutting down). Open notes stay
        open: the next start finds them (§10.9.9)."""
        task, self._task = self._task, None
        if task is not None and not task.done():
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass

    # -- steps 1-6 ----------------------------------------------------------------------------

    async def _procedure(self, d: Detected) -> Incident:
        now = d.detected_at if d.detected_at is not None else self.clock.time()
        canary_hit = self.phase == PHASE_CANARY      # the canary's own command failed
        self._stop_recovery()

        # 1. Stop admitting GPU work; the note is written now.
        self.phase = PHASE_STOPPING
        self._lane("begin_recovery", RECOVERING_MESSAGE)
        self.breakers.add(now)
        inc = self._open_record(d, device=True, detected_at=now)
        if canary_hit:
            failed = CanaryCheck(CANARY_FAIL, f"The test line hit a GPU error ({inc.id})")
            for earlier in self.open:
                self._canary_result(earlier, failed)
            for earlier in self.paused:          # an owner's resume: their evidence is kept
                self._step(earlier, "canary", failed.as_record())
        self.open.append(inc)
        self.canary_owed = True
        taking = not d.in_section and not self._lease_held()
        self._step(inc, "admission_stopped",
                   {"lease": "taking" if taking else "kept", "in_section": d.in_section})

        # 2. Keep the lease (an idle host died: take it now; a foreign holder delays the rest).
        took = False
        if taking:
            try:
                await self.lease.take()
                took = True
            except Exception:  # noqa: BLE001 - stopping the hosts matters more than the hold
                log.exception("The GPU lease couldn't be taken for incident %s; going on "
                              "without it.", inc.id)
            self._update(inc, lease=self._read(self._lease_status, None))

        # 3. Stop every VoxPop GPU host, one at a time (their VRAM read first, for settle).
        hosts = list(self.hosts.gpu_hosts())
        inc.host_mb = self._hosts_mb([*hosts, *([d.host] if d.host and d.host not in hosts
                                                else [])])
        for host in hosts:
            reaped = await self._stop_host(host, inc, f"incident {inc.id}")
            if reaped.stuck:
                await self._wedge(STUCK_HOST, d, {"host": host, **dict(reaped.detail)},
                                  host=host, settle=None)
                return inc
            inc.stopped.append(host)
            self._step(inc, "host_reaped", {"host": host, **dict(reaped.detail)})

        # 4. Settle (§10.9.5); a failure wedges the GPU (§10.9.6).
        self.phase = PHASE_SETTLING
        try:
            settled = await self.settle(inc)
        except Exception:  # noqa: BLE001 - unmeasured, as §10.9.5 step 6
            log.exception("Settle failed to run for incident %s.", inc.id)
            settled = SettleResult("not_measurable")
        inc.settle = settled
        self._update(inc, settle=settled.as_record())
        self._step(inc, "settle", {**settled.as_record(),
                                   "vram_unexplained": settled.vram_unexplained,
                                   "guard": settled.guard})
        if not settled.ok:
            await self._wedge(SETTLE_FAILED, d, {"settle": settled.result}, host=d.host,
                              settle=settled)
            return inc

        # 5. Requeue or quarantine the items in flight (§10.9.3).
        self.phase = PHASE_REQUEUEING
        for work_item_id in d.in_flight:
            self._in_flight(inc, work_item_id)

        # 6. Breakers (§10.9.4).
        self.phase = PHASE_BREAKERS
        check = self.breakers.check(now, unattended=self._unattended(now),
                                    item_quarantined=bool(inc.quarantined))
        inc.breaker = check
        self._step(inc, "breaker", check.as_record())
        if check.tripped is not None:
            self._update(inc, breaker={"tripped": check.tripped, "backoff_s": None})
            self._lane("end_recovery")
            self._lane("pause", "breaker")
            if took:
                self._release()
            self._notify("gpu_paused", "warn", breaker_text(check.tripped))
            self._end_open(PAUSED_BREAKER, paused=True)
            self.phase = PHASE_PAUSED
            return inc

        # 7. Back off, the lease released (the arbiter releases its section's when the hook
        #    returns); 8. then the canary, in the task.
        wait = backoff_s(check.k, scale=self.scale)
        inc.backoff_s = wait
        self._update(inc, breaker={"tripped": None, "backoff_s": wait})
        self._step(inc, "backoff", {"seconds": wait, "k": check.k})
        self.phase = PHASE_BACKOFF
        self._fresh_since = max(self._fresh_since, now)
        self._lane("begin_recovery", backoff_message(wait))
        if took:
            self._release()
        self._start(lambda: self._backoff_then_canary(wait))
        return inc

    def _in_flight(self, inc: Incident, work_item_id: str) -> None:
        try:
            info = self.items.item(work_item_id)
        except Exception:  # noqa: BLE001
            log.exception("Work item %s couldn't be read (incident %s).", work_item_id, inc.id)
            info = None
        if info is None:
            log.warning("Work item %s, in flight at incident %s, is unknown.", work_item_id,
                        inc.id)
            return
        count = info.infra_incidents + 1
        excerpt = text_excerpt(info.text)
        action = in_flight_action(count)
        try:
            if action == QUARANTINED:
                why = Quarantine((*info.incident_ids, inc.id), info.engine_key, excerpt)
                self.items.quarantine(work_item_id, inc.id, why)
                detail: dict[str, Any] = {"work_item_id": work_item_id,
                                          "infra_incidents": count, **why.as_record()}
            else:
                self.items.requeue(work_item_id, inc.id)
                detail = {"work_item_id": work_item_id, "infra_incidents": count}
        except Exception:  # noqa: BLE001 - the item stays as it was; the next start recovers it
            log.exception("Work item %s couldn't be %s (incident %s).", work_item_id, action,
                          inc.id)
            return
        (inc.quarantined if action == QUARANTINED else inc.requeued).append(work_item_id)
        if action == QUARANTINED:
            self.quarantined.append(work_item_id)
        if inc.note is not None:
            try:
                inc.note.add_in_flight(work_item_id, infra_incidents=count, action=action,
                                       text_excerpt=excerpt)
            except Exception:  # noqa: BLE001
                log.exception("The incident note %s couldn't record %s.", inc.id, work_item_id)
        self._step(inc, action, detail)

    async def _wedge(self, kind: str, d: Detected, detail: Mapping[str, Any], *,
                     host: str | None, settle: SettleResult | None) -> None:
        """§10.9.6: a ``settle_failed`` or ``stuck_host`` record (for ``host``); the lane
        ``wedged``; the lease stays held (the arbiter keeps a wedged section's, and a lease this
        procedure took is never released); one notice."""
        same = host == d.host
        self._wedge_with(
            Detected(kind=kind, host=host, in_section=d.in_section,
                     pid=d.pid if same else None,
                     pid_start_ticks=d.pid_start_ticks if same else None,
                     env_lock_sha256=d.env_lock_sha256 if same else None,
                     model_key=d.model_key, engine_key=d.engine_key,
                     error={"code": kind, "message": summary(kind, host)}),
            detail, settle=settle)

    def _wedge_with(self, record: Detected, detail: Mapping[str, Any], *,
                    settle: SettleResult | None) -> Incident:
        self.phase = PHASE_WEDGED
        rec = self._open_record(record, device=False)
        if settle is not None:
            rec.settle = settle
            self._update(rec, settle=settle.as_record())
        self._lane("wedge", arb.WEDGED_MESSAGE)
        if self.on_wedge is not None:            # no GPU host starts again (the pool)
            try:
                self.on_wedge(record.kind)
            except Exception:  # noqa: BLE001
                log.exception("The wedge hook failed (%s).", record.kind)
        for x in (*self.open, rec):
            self._step(x, "wedged", {**dict(detail), "record": rec.id})
        self._end_open(WEDGED)
        self._finalise(rec, WEDGED)
        self.canary_owed = True
        if self.wedged_at is not None:          # the next start comes back paused (§10.9.6)
            try:
                self.wedged_at.set(ev.instant(rec.detected_at))
            except Exception:  # noqa: BLE001 - the wedge stands; the next start may not know
                log.exception("%s couldn't be stored.", WEDGED_AT_SETTING)
        apps = self._read(self._wsl_apps, ())
        self._notify("gpu_wedged", "error", wedged_text(list(apps or ())))
        return rec

    # -- steps 7-8 ----------------------------------------------------------------------------

    async def _backoff_then_canary(self, wait: float) -> None:
        gen = self._gen
        await self._sleep(wait)
        if gen != self._gen:
            return
        self.phase = PHASE_CANARY_PENDING
        self._lane("begin_recovery", CANARY_PENDING_MESSAGE)
        await self._canary_flow()

    async def _canary_flow(self) -> None:
        gen = self._gen
        if self.canary is None:
            log.warning("No canary is wired: GPU work stays held until one passes.")
            return
        trigger = await self.canary.next_request()
        if gen != self._gen:
            return
        out = self.canary_dir
        audio: Path | None = None
        probe = False
        try:
            out.mkdir(parents=True, exist_ok=True)
            if canary_task(trigger) == ASR_TASK:
                found = self._read(self._nq_audio, None)
                if found is None:
                    probe = True
                    audio = write_probe(out / CANARY_PROBE)
                else:
                    audio = Path(found)
            for stale in (out / CANARY_WAV, out / CANARY_JSON):
                stale.unlink(missing_ok=True)
            request = canary_request(trigger, out_dir=out, audio=audio)
        except Exception as exc:  # noqa: BLE001 - a canary that can't be built fails
            log.exception("The canary couldn't be built from %s.", trigger.id)
            self._canary_done(None, CanaryCheck(CANARY_FAIL, f"The test line couldn't be built "
                                                f"({exc})"), None)
            return
        self.phase = PHASE_CANARY
        self.canary_req = request.id
        self.breakers.restart()                  # B3: the canary is command 1
        self._lane("begin_recovery", CANARY_RUNNING_MESSAGE)
        # Shielded: a new incident cancels this task, never the arbiter's request. A result
        # nobody waits for any more is still collected, so its error isn't reported unread.
        running = asyncio.ensure_future(self.canary.run(request, fresh_since=self._fresh_since))
        running.add_done_callback(_collect)
        result = await asyncio.shield(running)
        if gen != self._gen:
            return                               # a new incident took over (the canary's own)
        self.canary_req = None
        if result.outcome.kind == "cancelled":
            log.warning("The canary %s was cancelled; it runs before the next GPU work.",
                        request.id)
            self.phase = PHASE_CANARY_PENDING
            return
        check, flac = self._evaluate(request, result, probe=probe)
        self._canary_done(request, check, flac)

    def _evaluate(self, request: arb.GpuRequest, result: arb.GpuResult, *,
                  probe: bool) -> tuple[CanaryCheck, bytes | None]:
        outcome = result.outcome
        if outcome.kind != "done":
            what = outcome.message or outcome.code or outcome.kind
            return CanaryCheck(CANARY_FAIL, f"The test line ended {outcome.kind}: {what}"), None
        event = outcome.event or {}
        if request.cmd == "asr.transcribe":
            text = transcript_of(event, request.command.get("out_json"))
            return check_asr_canary(text, probe=probe), None
        path = event.get("out_wav") or request.command.get("out_wav")
        if not isinstance(path, str):
            return CanaryCheck(CANARY_FAIL, "The test line wrote no audio"), None
        check, flac = check_tts_canary(path)
        try:
            Path(path).unlink(missing_ok=True)   # kept as canary.flac, never as a take
        except OSError:
            log.warning("The canary's %s couldn't be removed.", path)
        return check, flac

    def _canary_done(self, request: arb.GpuRequest | None, check: CanaryCheck,
                     flac: bytes | None) -> None:
        if check.passed:
            for inc in self.open:
                self._canary_result(inc, check, flac)
                self._step(inc, "resumed", "GPU work continues")
            for inc in self.paused:
                self._step(inc, "canary", check.as_record())
                self._step(inc, "resumed", "GPU work continues")
            self._end_open(RECOVERED)
            self.paused = []
            self.canary_owed = False
            self.phase = PHASE_IDLE
            if self.wedged_at is not None:      # the GPU is proven again (§10.9.6)
                try:
                    self.wedged_at.clear()
                except Exception:  # noqa: BLE001
                    log.exception("%s couldn't be cleared.", WEDGED_AT_SETTING)
            self._lane("end_recovery")
            return
        rec = self._open_record(Detected(
            kind=CANARY_FAILED, host=request.host if request is not None else None,
            in_section=False, command=request.cmd if request is not None else None,
            req_id=request.id if request is not None else None,
            model_key=request.model_key if request is not None else None,
            error={"code": CANARY_FAILED, "message": check.reason}), device=False)
        self._canary_result(rec, check, flac)
        for inc in self.open:
            self._canary_result(inc, check, flac)
        for inc in self.paused:
            self._step(inc, "canary", {**check.as_record(), "record": rec.id})
        self._end_open(PAUSED_CANARY, paused=True)
        self._finalise(rec, PAUSED_CANARY)
        self.paused.append(rec)
        self.canary_owed = True
        self.phase = PHASE_PAUSED
        self._lane("end_recovery")
        self._lane("pause", "canary_failed")
        self._notify("gpu_paused", "warn", canary_failed_text(check.reason))

    def _canary_result(self, inc: Incident, check: CanaryCheck,
                       flac: bytes | None = None) -> None:
        inc.canary = check
        if inc.note is not None and flac is not None:
            try:
                inc.note.update(canary_audio=flac)
            except Exception:  # noqa: BLE001
                log.exception("The canary audio couldn't be kept for incident %s.", inc.id)
        self._update(inc, canary=check.as_record())
        self._step(inc, "canary", check.as_record())

    # -- helpers ------------------------------------------------------------------------------

    async def _stop_host(self, host: str, inc: Incident | None, what: str) -> HostReaped:
        """Stop one host and reap it (step 3, or a planned teardown); a reap that raises is
        treated as stuck, since the host isn't known to be gone."""
        try:
            sent = await self.hosts.send_stop(host)
        except Exception:  # noqa: BLE001 - reap it anyway
            log.exception("Stopping the %s host failed (%s).", host, what)
            sent = False
        if sent and inc is not None:
            self._step(inc, "host_stop_sent", {"host": host})
        try:
            return await self.hosts.reap(host)
        except Exception as exc:  # noqa: BLE001 - not known to be gone: treated as stuck
            log.exception("Reaping the %s host failed (%s).", host, what)
            return HostReaped(host, stuck=True, detail={"error": str(exc)})

    def _unreaped(self) -> bool:
        try:
            return bool(list(self.hosts.gpu_hosts()))
        except Exception:  # noqa: BLE001 - unknown: the safe side keeps the lease
            log.exception("The GPU hosts couldn't be listed.")
            return True

    def _hosts_mb(self, hosts: Iterable[str]) -> int | None:
        """The VRAM of ``hosts`` (§10.7.2) from ``host_vram``; None when none is known."""
        if self._host_vram is None:
            return None
        total: int | None = None
        for host in dict.fromkeys(hosts):
            try:
                mb = self._host_vram(host)
            except Exception:  # noqa: BLE001 - unknown, as the provider's None
                log.exception("The %s host's VRAM couldn't be read.", host)
                continue
            if isinstance(mb, (int, float)) and not isinstance(mb, bool) and mb >= 0:
                total = (total or 0) + int(mb)
        return total

    def _adopt(self, row: Mapping[str, Any]) -> Incident | None:
        """An incident the last run left open (§10.9.9), with its note when it still loads: it
        ends with this run's canary."""
        try:
            detected = parse_iso(str(row["opened_at"])).timestamp()
            kind = str(row["kind"])
            work = json.loads(row.get("work_items_json") or "[]")
            held = json.loads(row.get("quarantined_json") or "[]")
            if (kind not in ev.INCIDENT_KINDS or not isinstance(work, list)
                    or not isinstance(held, list)):
                raise ValueError(kind)
        except (KeyError, ValueError, TypeError):
            log.warning("The open incident %s can't be read; it is left as it is.",
                        row.get("id"))
            return None
        note = self._load_note(str(row["id"]))
        flag = note.record.get("device_incident") if note is not None else None
        device = flag if isinstance(flag, bool) else bool(ev.INCIDENT_KINDS.get(kind) is not False)
        inc = Incident(id=str(row["id"]), kind=kind, device_incident=device,
                       detected_at=detected, host=row.get("host_key"),
                       model_key=row.get("model_key"), engine_key=row.get("engine_key"),
                       work_items=tuple(str(w) for w in work if isinstance(w, str)), note=note,
                       base_row=dict(row) if note is None else None)
        inc.quarantined.extend(str(w) for w in held if isinstance(w, str))
        self.records.append(inc)
        self.open.append(inc)
        log.warning("Incident %s was left open by the last run; the canary ends it.", inc.id)
        return inc

    def _load_note(self, incident_id: str) -> ev.IncidentNote | None:
        path = self.notes.dir / incident_id
        try:
            record = json.loads((path / ev.INCIDENT_FILE).read_text(encoding="utf-8"))
            detected = parse_iso(str(record["detected_at"])).timestamp()
        except (OSError, ValueError, KeyError, TypeError):
            log.warning("The note of incident %s can't be read; its row still ends.",
                        incident_id)
            return None
        return ev.IncidentNote(self.notes, path, record, detected)

    def _recovering(self) -> bool:
        return self._task is not None and not self._task.done()

    def _start(self, factory: Callable[[], Awaitable[None]]) -> None:
        self._stop_recovery()

        async def body() -> None:
            try:
                await factory()
            except asyncio.CancelledError:
                raise
            except Exception:  # noqa: BLE001 - the lane stays recovering: nothing runs unsafely
                log.exception("The incident recovery failed; GPU work stays held.")

        self._task = asyncio.get_running_loop().create_task(body(), name="vp-incident")

    def _stop_recovery(self) -> None:
        """A newer event takes over: the back-off or canary task ends (a running canary's
        request is left to the arbiter)."""
        self._gen += 1
        task, self._task = self._task, None
        if task is not None and not task.done() and task is not asyncio.current_task():
            task.cancel()
        self.canary_req = None

    def _open_record(self, d: Detected, *, device: bool,
                     detected_at: float | None = None) -> Incident:
        now = detected_at if detected_at is not None else (
            d.detected_at if d.detected_at is not None else self.clock.time())
        note: ev.IncidentNote | None = None
        incident_id: str | None = None
        try:
            note = self.notes.open(
                d.kind, detected_at=now,
                device_incident=device if ev.INCIDENT_KINDS[d.kind] is None else None,
                host=d.host, pid=d.pid, pid_start_ticks=d.pid_start_ticks,
                env_lock_sha256=d.env_lock_sha256, command=d.command, req_id=d.req_id,
                model_key=d.model_key, voice_id=d.voice_id, error=d.error,
                device=self._read(self._device, None), lease=self._read(self._lease_status, None),
                card=self._read(self._card, None), versions=self._read(self._versions, None),
                host_stderr=d.host_stderr, stacks_dumped=d.stacks_dumped)
            incident_id = note.id
        except Exception:  # noqa: BLE001 - the procedure goes on without its note
            log.exception("The incident note for a %s couldn't be written.", d.kind)
        if incident_id is None:
            incident_id = new_id("i")
        inc = Incident(id=incident_id, kind=d.kind, device_incident=device, detected_at=now,
                       host=d.host, model_key=d.model_key, engine_key=d.engine_key,
                       work_items=tuple(d.in_flight), note=note)
        self.records.append(inc)
        horizon = now - 86400.0
        self.records = [r for r in self.records if r.outcome == OPEN or r.detected_at >= horizon]
        log.warning("Incident %s: %s.", inc.id, summary(d.kind, d.host))
        self._save_row(inc)
        return inc

    def _step(self, inc: Incident, step: str, detail: str | Mapping[str, Any] | None = None
              ) -> None:
        inc.steps.append(step)
        if inc.note is not None:
            try:
                inc.note.step(step, detail)
            except Exception:  # noqa: BLE001
                log.exception("The incident note %s couldn't record step %s.", inc.id, step)
        self._save_row(inc)

    def _update(self, inc: Incident, **fields: Any) -> None:
        if inc.note is not None:
            try:
                inc.note.update(**fields)
            except Exception:  # noqa: BLE001
                log.exception("The incident note %s couldn't be updated.", inc.id)
        self._save_row(inc)

    def _finalise(self, inc: Incident, outcome: str, *,
                  canary_audio: bytes | None = None,
                  host_stderr: str | Sequence[str] | None = None) -> None:
        inc.outcome = outcome
        inc.ended_at = self.clock.time()
        if inc.note is not None:
            try:
                inc.note.finalise(outcome, ended_at=inc.ended_at, canary_audio=canary_audio,
                                  host_stderr=host_stderr)
            except Exception:  # noqa: BLE001
                log.exception("The incident note %s couldn't be finalised.", inc.id)
        self._save_row(inc)

    def _end_open(self, outcome: str, *, paused: bool = False) -> None:
        ended, self.open = self.open, []
        for inc in ended:
            self._finalise(inc, outcome)
        self.paused = ended if paused else []

    def _save_row(self, inc: Incident) -> None:
        if self.rows is None:
            return
        try:
            self.rows.save(incident_row(inc, fake=self.fake))
        except Exception:  # noqa: BLE001 - the note still holds the record
            log.exception("The incidents row for %s couldn't be written.", inc.id)

    def _lane(self, action: str, *args: Any) -> None:
        try:
            getattr(self.lane, action)(*args)
        except Exception:  # noqa: BLE001
            log.exception("The GPU lane's %s failed.", action)

    def _lease_held(self) -> bool:
        try:
            return bool(self.lease.held())
        except Exception:  # noqa: BLE001
            log.exception("The GPU lease's state couldn't be read.")
            return False

    def _release(self) -> None:
        try:
            self.lease.release()
        except Exception:  # noqa: BLE001
            log.exception("The GPU lease couldn't be released.")

    def _unattended(self, now: float) -> bool:
        return is_unattended(now, self._read(self._last_user_action, None), scale=self.scale)

    def _notify(self, kind: str, level: str, text: str) -> None:
        try:
            self.notices.notify(kind, level, text)
        except Exception:  # noqa: BLE001
            log.exception("The %s notice couldn't be raised.", kind)

    @staticmethod
    def _read(source: Callable[[], Any] | None, default: Any) -> Any:
        if source is None:
            return default
        try:
            return source()
        except Exception:  # noqa: BLE001 - the record goes on without it
            log.exception("An incident's context couldn't be read.")
            return default


# ---------------------------------------------------------------------------
# At engine start (§10.9.9)
# ---------------------------------------------------------------------------

# The lane's pause reasons at start, in the order the one shown is chosen (errata).
WEDGED_PREVIOUS_RUN: Final = "wedged_previous_run"
START_PAUSE_REASONS: Final = (WEDGED_PREVIOUS_RUN, "lease_problem", "versions_changed",
                              "restart")
# Why the first GPU work after resuming runs the canary.
CANARY_WHY: Final = ("open_incident", "wedged", "versions_changed")


@dataclass(frozen=True)
class StartCheck:
    """§10.9.9's decision. ``reasons``: every pause reason that applies, in
    ``START_PAUSE_REASONS`` order; ``pause_reason``: the first, the one the lane shows (None:
    the lane isn't paused). ``canary_why``: the reasons the canary is owed. ``open_incidents``:
    the ids the last run left open. ``breaker_history``: the last hour's device incidents'
    ``detected_at``, for the breakers and the back-off."""
    pause_reason: str | None
    reasons: tuple[str, ...]
    canary_why: tuple[str, ...]
    open_incidents: tuple[str, ...]
    breaker_history: tuple[float, ...]
    wedged_at: str | None = None

    @property
    def canary_owed(self) -> bool:
        return bool(self.canary_why)


def device_incident_of(row: Mapping[str, Any], notes_dir: str | Path | None = None) -> bool:
    """Was an ``incidents`` row a device incident? The kind says so, except for ``host_died``,
    whose note (``incident.json``'s ``device_incident``) says. An unreadable note counts as one,
    the breakers' safe side."""
    kind = row.get("kind")
    if kind not in ev.INCIDENT_KINDS:
        return False
    fixed = ev.INCIDENT_KINDS[str(kind)]
    if fixed is not None:
        return fixed
    if notes_dir is not None:
        try:
            note = json.loads((Path(notes_dir) / str(row.get("id")) / ev.INCIDENT_FILE)
                              .read_text(encoding="utf-8"))
            flag = note.get("device_incident")
            if isinstance(flag, bool):
                return flag
        except (OSError, ValueError, AttributeError):
            pass
    return True


def start_check(*, now: float, queued_work: bool = False, wedged_at: str | None = None,
                versions_changed: bool = False, lease_problem: bool = False,
                rows: Iterable[Mapping[str, Any]] = (), notes_dir: str | Path | None = None,
                scale: float = 1.0) -> StartCheck:
    """§10.9.9. The lane starts paused when work was queued (``restart``), the last run ended
    wedged (``gpu.wedged_at``, ``wedged_previous_run``), the version record changed
    (``versions_changed``) or the lease checks failed (``lease_problem``). The canary is owed
    when the last run left an incident open, ended wedged, or the versions changed. ``rows``
    are ``start_rows``'s."""
    applies = {WEDGED_PREVIOUS_RUN: wedged_at is not None, "lease_problem": lease_problem,
               "versions_changed": versions_changed, "restart": queued_work}
    reasons = tuple(r for r in START_PAUSE_REASONS if applies[r])
    open_ids: list[str] = []
    history: list[float] = []
    window = BACKOFF_WINDOW_S * scale
    for row in rows:
        if row.get("state") == OPEN and isinstance(row.get("id"), str):
            open_ids.append(str(row["id"]))
        if not device_incident_of(row, notes_dir):
            continue
        try:
            t = parse_iso(str(row.get("opened_at"))).timestamp()
        except ValueError:
            continue
        if 0.0 <= now - t <= window:
            history.append(t)
    why = tuple(w for w, applies_ in zip(CANARY_WHY, (bool(open_ids), wedged_at is not None,
                                                      versions_changed)) if applies_)
    return StartCheck(pause_reason=reasons[0] if reasons else None, reasons=reasons,
                      canary_why=why, open_incidents=tuple(open_ids),
                      breaker_history=tuple(sorted(history)), wedged_at=wedged_at)


# ---------------------------------------------------------------------------
# Sleep and resume (§10.9.8)
# ---------------------------------------------------------------------------

SLEEP_CHECK_S: Final = 5.0          # the backstop compares the clocks this often ...
SLEEP_JUMP_S: Final = 30.0          # ... and a jump beyond this means the VM was suspended
SLEEP_DUPLICATE_S: Final = 60.0     # a second resume this soon after one, while awake, is the same
AWAKE: Final = "awake"
SUSPENDED: Final = "suspended"
RESUMING: Final = "resuming"
SUSPEND_REASON: Final = "suspend"


class SleepWatch:
    """§10.9.8: Windows sleep and resume.

    - ``suspend()``: the launcher's event (§6's ``admin/power``). The lane is paused
      (``suspend``): nothing new is dispatched, and the command in flight runs on until Windows
      freezes the VM.
    - ``resume(source)``: the launcher's event, or the backstop (``check``, every 5 s, which
      finds wall-clock time jumping more than 30 s past monotonic time). It starts the resume in
      a task (``vp-sleep-resume``) and returns at once. The resume waits for the command in
      flight, bounded by its timeout, then tears every GPU host down under the lease and settles
      (``IncidentProcedure.tear_down_hosts``). Then the lane unpauses with the canary first
      (``require_canary("Checking the GPU after sleep")``), in a host started after the resume.
      An error from the command in flight goes to the incident procedure as usual: the arbiter's
      hook.

    A lane that was paused for another reason before the sleep stays paused for it, with the
    canary owed for the owner's resume. A command still running at its timeout (hung, §10.4.2)
    is left to the hang procedure, and the lane stays paused (``suspend``) with the canary owed.
    ``in_flight`` returns the arbiter's ``InFlight`` (``timeout_s``, ``started`` monotonic), or
    None."""

    def __init__(self, *, lane: LanePort, procedure: IncidentProcedure,
                 in_flight: Callable[[], Any] | None = None, clock: Clock | None = None,
                 sleep: Callable[[float], Awaitable[None]] | None = None, scale: float = 1.0,
                 poll_s: float = 0.1, check_s: float = SLEEP_CHECK_S,
                 jump_s: float = SLEEP_JUMP_S) -> None:
        if not scale > 0:
            raise ValueError(f"scale must be above 0, got {scale!r}.")
        self.lane = lane
        self.proc = procedure
        self.clock: Clock = clock or procedure.clock
        self.scale = scale
        self.poll_s = poll_s
        self.check_s = check_s
        self.jump_s = jump_s
        self._in_flight = in_flight
        self._sleep = sleep or asyncio.sleep
        self.state = AWAKE
        self.resumes: list[dict[str, Any]] = []      # each resume: source, at, outcome
        self._offset = self._clock_offset()
        self._paused_before: str | None = None       # the lane's pause reason before the sleep
        self._resumed_at: float | None = None        # monotonic: the last resume started
        self._task: asyncio.Task[None] | None = None
        self._backstop: asyncio.Task[None] | None = None

    # -- events ---------------------------------------------------------------------------------

    def suspend(self) -> None:
        """Pause the lane for the sleep. A resume still running (asleep again before it ended)
        finishes its teardown and leaves the lane paused; the next resume checks again."""
        if self.state == SUSPENDED:
            return
        if self.state == AWAKE:
            prior = getattr(self.lane, "paused", None)
            self._paused_before = prior if prior != SUSPEND_REASON else None
        self.state = SUSPENDED
        log.info("Windows is suspending: GPU work is paused.")
        if self.proc.phase != PHASE_WEDGED:
            self._lane("pause", SUSPEND_REASON)

    def resume(self, source: str = "launcher") -> bool:
        """Start the resume; False when one is running or one just ran (a duplicate)."""
        if self.state == RESUMING:
            return False
        if self._task is not None and not self._task.done():
            self.state = RESUMING                    # the running resume carries on for this one
            self._offset = self._clock_offset()
            return True
        now = self.clock.monotonic()
        if (self.state == AWAKE and self._resumed_at is not None
                and now - self._resumed_at < SLEEP_DUPLICATE_S * self.scale):
            log.info("A second resume (%s) right after one is ignored.", source)
            self._offset = self._clock_offset()
            return False
        if self.state == AWAKE:                      # the suspend event was lost
            prior = getattr(self.lane, "paused", None)
            self._paused_before = prior if prior != SUSPEND_REASON else None
        self.state = RESUMING
        self._resumed_at = now
        self._offset = self._clock_offset()          # the backstop doesn't see this jump again
        self.resumes.append({"source": source, "at": self.clock.time(), "outcome": None})
        log.warning("Resumed from sleep (%s): the GPU is checked before work continues.", source)
        self._task = asyncio.get_running_loop().create_task(self._resume_flow(),
                                                            name="vp-sleep-resume")
        return True

    def check(self) -> bool:
        """The backstop (§10.9.8): True when wall-clock time jumped more than 30 s past
        monotonic time since the last check, and a resume started."""
        offset = self._clock_offset()
        jump, self._offset = offset - self._offset, offset
        if jump <= self.jump_s:
            return False
        log.warning("The wall clock jumped %.0f s past the monotonic clock: the VM was "
                    "suspended.", jump)
        return self.resume("backstop")

    # -- the backstop task ----------------------------------------------------------------------

    def start(self) -> None:
        """Start the backstop (task ``vp-sleep-watch``) on the running event loop."""
        if self._backstop is not None and not self._backstop.done():
            return
        self._offset = self._clock_offset()
        self._backstop = asyncio.get_running_loop().create_task(self._watch(),
                                                                name="vp-sleep-watch")

    async def close(self) -> None:
        for task in (self._backstop, self._task):
            if task is not None and not task.done():
                task.cancel()
                try:
                    await task
                except asyncio.CancelledError:
                    pass
        self._backstop = self._task = None

    async def wait(self) -> None:
        """Wait for the resume in progress, if any (tests)."""
        task = self._task
        if task is not None:
            await asyncio.shield(task)

    async def _watch(self) -> None:
        while True:
            await self._sleep(self.check_s * self.scale)
            try:
                self.check()
            except Exception:  # noqa: BLE001 - the backstop keeps watching
                log.exception("The sleep backstop's check failed.")

    # -- the resume -----------------------------------------------------------------------------

    async def _resume_flow(self) -> None:
        outcome = "failed"
        try:
            if self.proc.phase == PHASE_WEDGED:
                outcome = "wedged"
                return
            self._keep_other_pause()                 # e.g. a breaker tripped during the sleep
            self._lane("pause", SUSPEND_REASON)      # also when the suspend event was lost
            if not await self._wait_in_flight():
                self.proc.owe_canary()
                self._keep_other_pause()
                if self._paused_before is not None:   # its own reason, not the sleep's
                    self._lane("pause", self._paused_before)
                outcome = "hung"
                log.warning("A GPU command was still running at its timeout after the resume; "
                            "GPU work stays paused until the owner resumes it.")
                return
            if not await self.proc.tear_down_hosts("sleep"):
                outcome = "wedged"
                return
            if self.state != RESUMING:               # asleep again: the next resume goes on
                self.proc.owe_canary()
                outcome = "suspended"
                return
            self._keep_other_pause()                 # paused meanwhile (an incident's breaker)
            prior, self._paused_before = self._paused_before, None
            if prior is not None or self.proc.phase == PHASE_PAUSED:
                self.proc.owe_canary()               # the owner's resume runs it first
                if prior is not None:
                    self._lane("pause", prior)
                outcome = "paused"
            else:
                self.proc.require_canary(SLEEP_CANARY_MESSAGE)
                self._lane("resume")
                outcome = "canary_pending"
        except asyncio.CancelledError:
            outcome = "cancelled"
            raise
        except Exception:  # noqa: BLE001 - the lane stays paused: nothing runs unchecked
            log.exception("The resume from sleep failed; GPU work stays paused.")
            self.proc.owe_canary()
        finally:
            if self.resumes:
                self.resumes[-1]["outcome"] = outcome
            if self.state == RESUMING:
                self.state = AWAKE

    async def _wait_in_flight(self) -> bool:
        """Wait for the command in flight, bounded by its timeout (from its start, monotonic):
        True once none is in flight."""
        flight = self._flight()
        if flight is None:
            return True
        timeout = getattr(flight, "timeout_s", None)
        started = getattr(flight, "started", None)
        now = self.clock.monotonic()
        if not isinstance(timeout, (int, float)) or timeout <= 0:
            bound = None
        elif isinstance(started, (int, float)):
            bound = started + timeout
        else:
            bound = now + timeout
        while self._flight() is not None:
            if bound is not None and self.clock.monotonic() >= bound:
                return False
            await asyncio.sleep(self.poll_s)
        return True

    def _keep_other_pause(self) -> None:
        """A pause reason other than the sleep's (set before it, or meanwhile) outlasts it."""
        current = getattr(self.lane, "paused", None)
        if self._paused_before is None and current not in (None, SUSPEND_REASON):
            self._paused_before = current

    def _flight(self) -> Any:
        if self._in_flight is None:
            return None
        try:
            return self._in_flight()
        except Exception:  # noqa: BLE001 - unknown: treated as none in flight
            log.exception("The command in flight couldn't be read.")
            return None

    def _clock_offset(self) -> float:
        return self.clock.time() - self.clock.monotonic()

    def _lane(self, action: str, *args: Any) -> None:
        try:
            getattr(self.lane, action)(*args)
        except Exception:  # noqa: BLE001
            log.exception("The GPU lane's %s failed.", action)
