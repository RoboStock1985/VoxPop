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
"""
from __future__ import annotations

import asyncio
import io
import json
import logging
import math
import secrets
import unicodedata
from collections.abc import Awaitable, Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Final, Protocol

import numpy as np
import soundfile as sf

from . import arbiter as arb
from . import evidence as ev
from . import registry
from .gpu import Clock, SystemClock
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
    recovering), on the triggering request's host."""
    rid = req_id or f"canary.{secrets.token_hex(6)}"
    return arb.GpuRequest(id=rid, host=trigger.host,
                          command=canary_command(trigger, out_dir=out_dir, audio=audio),
                          priority=arb.RECOVERY, chapter_id=None, work_item_id=None)


# ---------------------------------------------------------------------------
# Settle's result (§10.9.5; the settle itself is incidents-settle's)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class SettleResult:
    """The note's ``settle`` (§10.10.6). ``settled`` and ``not_measurable`` (§10.9.5 step 6) let
    the procedure go on; ``vram_not_flat`` and ``vram_not_returned`` are ``settle_failed``."""
    result: str
    before_mb: int | None = None
    after_mb: int | None = None
    released_mb: int | None = None
    host_mb: int | None = None
    seconds: float | None = None
    vram_unexplained: bool = False

    def __post_init__(self) -> None:
        if self.result not in ev.SETTLE_RESULTS:
            raise ValueError(f"A settle result is one of {ev.SETTLE_RESULTS}, "
                             f"got {self.result!r}.")

    @property
    def ok(self) -> bool:
        return self.result in ("settled", "not_measurable")

    def as_record(self) -> dict[str, Any]:
        return {"result": self.result, "before_mb": self.before_mb, "after_mb": self.after_mb,
                "released_mb": self.released_mb, "host_mb": self.host_mb,
                "seconds": self.seconds}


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
    recent take with an NQ ``pass``), ``wsl_apps`` (labels for the wedged notice) and
    ``quarantined_items`` (the database's count)."""

    def __init__(self, *, lane: LanePort, lease: LeasePort, hosts: HostsPort,
                 settle: Callable[[Incident], Awaitable[SettleResult]], items: WorkItems,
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
                 canary_dir: str | Path | None = None, scale: float = 1.0,
                 fake: bool = False) -> None:
        if not scale > 0:
            raise ValueError(f"scale must be above 0, got {scale!r}.")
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
               canary_audio: bytes | None = None) -> None:
        """End a record: its note is finalised (§10.10.6) and its row updated."""
        self._finalise(incident, outcome, canary_audio=canary_audio)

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
        shows ``recovering`` with ``canary_pending`` until it passes."""
        if self.phase == PHASE_WEDGED:
            return
        self.canary_owed = True
        self._fresh_since = max(self._fresh_since, self.clock.time())
        if self._lock.locked() or self._recovering():
            return          # an incident's procedure is running: its own canary comes first
        self.phase = PHASE_CANARY_PENDING
        self._lane("begin_recovery", message)
        self._start(self._canary_flow)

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

        # 3. Stop every VoxPop GPU host, one at a time.
        for host in list(self.hosts.gpu_hosts()):
            try:
                sent = await self.hosts.send_stop(host)
            except Exception:  # noqa: BLE001 - reap it anyway
                log.exception("Stopping the %s host failed (incident %s).", host, inc.id)
                sent = False
            if sent:
                self._step(inc, "host_stop_sent", {"host": host})
            try:
                reaped = await self.hosts.reap(host)
            except Exception as exc:  # noqa: BLE001 - not known to be gone: treated as stuck
                log.exception("Reaping the %s host failed (incident %s).", host, inc.id)
                reaped = HostReaped(host, stuck=True, detail={"error": str(exc)})
            if reaped.stuck:
                await self._wedge(STUCK_HOST, d, {"host": host, **dict(reaped.detail)},
                                  host=host, settle=None)
                return inc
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
                                   "vram_unexplained": settled.vram_unexplained})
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
        self.phase = PHASE_WEDGED
        same = host == d.host
        rec = self._open_record(
            Detected(kind=kind, host=host, in_section=d.in_section,
                     pid=d.pid if same else None,
                     pid_start_ticks=d.pid_start_ticks if same else None,
                     env_lock_sha256=d.env_lock_sha256 if same else None,
                     model_key=d.model_key, engine_key=d.engine_key,
                     error={"code": kind, "message": summary(kind, host)}),
            device=False)
        if settle is not None:
            rec.settle = settle
            self._update(rec, settle=settle.as_record())
        self._lane("wedge", arb.WEDGED_MESSAGE)
        for x in (*self.open, rec):
            self._step(x, "wedged", {**dict(detail), "record": rec.id})
        self._end_open(WEDGED)
        self._finalise(rec, WEDGED)
        self.canary_owed = True
        apps = self._read(self._wsl_apps, ())
        self._notify("gpu_wedged", "error", wedged_text(list(apps or ())))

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
                  canary_audio: bytes | None = None) -> None:
        inc.outcome = outcome
        inc.ended_at = self.clock.time()
        if inc.note is not None:
            try:
                inc.note.finalise(outcome, ended_at=inc.ended_at, canary_audio=canary_audio)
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
