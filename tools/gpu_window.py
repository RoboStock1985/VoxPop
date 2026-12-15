"""GPU windows (SPEC §17): ``run`` with its refusals, the stop rules and the evidence tree, and
``report``. Run in ``control``, from ``engine/``::

    engine/py.sh ../tools/gpu_window.py run --window <window id>|last-w<n> [--plan w1|w2]
        [--from <step> | --only <step>] [--continue-after-incident]
        [--reply TEXT [--reply-at INSTANT]] [--library DIR] [--home DIR]
    engine/py.sh ../tools/gpu_window.py report --window <window id>|last-w<n>
        [--library DIR] [--out FILE] [--force]
    engine/py.sh ../tools/gpu_window.py kit-check [--verbatim all|<keys>] [--label KEY=TEXT]...
        [--library DIR]
    engine/py.sh ../tools/gpu_window.py machine-baseline [--sysmem-fallback TEXT] [--out FILE]
        [--force] [--json FILE] [--models DIR] [--home DIR]

``kit-check`` (§17.3) measures the owner kit in ``<library>/Lab/m0-owner-kit/`` and writes its
``kit.json``; ``machine-baseline`` (§17.2) runs the read-only machine checks and writes the dated
research note. Neither needs a window, the go-ahead or the lease, and neither creates a CUDA
context: they are described at their own sections below.

**Window ids** (M0-PLAN D10): ``<YYYYMMDD>-w<n>`` in UTC, ``n`` the plan's number; a window that
can't finish within its UTC day goes on as ``<date>-w<n>b`` (then ``c``...), with its own
preflight. ``last-w<n>`` names the newest window of plan ``w<n>`` (the latest date, then the
latest letter).

**Refusals** (§17.1, §9.7.3, §17.8). ``run`` refuses, writing nothing and touching nothing:
in fake mode (``--fake`` or any ``VOXPOP_FAKE_*`` variable); with a test lease directory
(``VOXPOP_GPU_LEASE_DIR`` set at all); without the go-ahead flag ``VOXPOP_GPU_WINDOW``, which holds
today's UTC date (E11: a date can't carry an old go-ahead into another day); and when the flag
doesn't name this window, that is when the window's date isn't the flag's. The one exception
(D10): a CPU-only step marked ``later_ok`` (``known_bad``, ``nq_cpu``, ``judge``, ``wrap_up``) may
run on a later day under the go-ahead the window recorded, with the flag set to that later day.
Then the start checks, §9.7.3 items 2-4, hold the app home's engine lock for the whole run (no
engine runs meanwhile), and, when a GPU step is to run, acquire the real lease within 60 s with
purpose ``gpu_window:<id>:start_check`` and run the foreign-GPU guard while holding it. A guard
verdict other than ``clear`` refuses, except before any idle baseline exists, when D11's test
applies: Windows ``memory.used`` at most 4,096 MiB and no foreign app.

**Running.** Steps run strictly one at a time, in plan order. A GPU-heavy step runs under the real
lease v1, one section for the whole step with holder purpose ``gpu_window:<window id>:<step>``
(cut to the note's 40 characters), through one open file description that every host of the step
shares, so a host's own ``LOCK_EX`` is a no-op. The guard runs before every CUDA context creation:
before the first GPU command of every host process. When the step's work ends, its hosts are
stopped gracefully (never killed) and VRAM settles (§10.9.5) before the lease is released.

**Stop rules** (§17.1). A fatal CUDA error, or a host dying after its context existed, is a device
incident (§10.9): the step fails, its hosts stop, VRAM settles, and every later step is ``not_run``
with the reason; the window stays stopped until the owner decides (``--continue-after-incident``
runs the plan's canary first). A hung host is never killed: the window stops and the owner
chooses. VRAM that doesn't settle is a wedged GPU: the lease is kept, by a small keeper process
that holds the step's open file description, until the owner restarts WSL. A guard that reports
the card not idle before a context, a lease that stays busy, and a gate step (the preflight) that
doesn't pass also stop the window. Every step ends ``pass``, ``fail``, ``not_run`` or
``not_measurable`` (§1.5.4); window.json also shows ``pending`` (not reached yet) and ``running``
(a run was cut off: re-running the step moves its folder aside to ``<step>.aside-<k>``).

**Evidence** (§17.1), in ``<library>/Lab/gpu-windows/<window id>/``: ``window.json`` (schema 1:
the plan, the go-ahead, machine facts, the idle baseline, step states, incidents, runs and times),
``telemetry.jsonl`` (about one line a second while a GPU step may run: Windows ``nvidia-smi.exe``
and WSL memory, the lease holder and waiters), ``kernel/`` (the kernel log, read for the whole
run), and per step ``<step>/step.json`` (schema 1: state, reason, start and finish, lease wait and
hold, guard checks, measurements, outputs, errors, incident and settle), ``<step>/*.flac`` (each
rendered output as 24-bit FLAC at the native rate, with any clipping recorded) and
``<step>/logs/`` (``hosts.log``, the host stderr; ``kernel.log``, the kernel lines of the step's
period).

``PLANS`` declares the plans (§17.4, §17.5: names, order, flags, estimates); ``RUN_PLANS``, which
``run`` uses, attaches the step bodies built so far: window 1's are in "Window 1's steps" below
(unit ``window1-steps``: every step of §17.4 and the canary, with D12's and D13's rules), window 2's
in "Window 2's steps" (unit ``window2-steps``: §17.5's preflight, the five spikes through the
server shim under their caps, ``judge`` and ``wrap_up``, with §17.6's records; the canary is window
1's). A step whose body isn't built ends ``not_run`` and touches nothing.

Exit codes for ``run``: 0 every step run ended ``pass``, ``not_measurable`` or ``not_run``; 1 a
step failed; 2 refused or bad usage (nothing ran); 3 the window stopped (device incident, hung
host, busy card or lease, failed gate); 4 the GPU is wedged (the lease is kept); 130 interrupted.
``report`` exits 0, or 2 when the window can't be read.
"""
from __future__ import annotations

import argparse
import asyncio
import dataclasses
import errno
import hashlib
import importlib.util
import inspect
import json
import math
import os
import re
import secrets
import shutil
import signal
import sqlite3
import stat as statmod
import statistics
import subprocess
import sys
import threading
import time
import traceback
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Final

_TOOLS: Final = Path(__file__).resolve().parent
try:
    import voxpop_engine  # noqa: F401
except ImportError:  # run as a script: tools/ is on sys.path, engine/ isn't
    sys.path.insert(0, str(_TOOLS.parent / "engine"))

import numpy as np  # noqa: E402
import soundfile as sf  # noqa: E402

from voxpop_engine import audio, config, credentials, evidence, gpu, guard, helpers  # noqa: E402
from voxpop_engine import hostenv, lease, lifecycle, nq, redact, registry, seeds  # noqa: E402
from voxpop_engine import protocol as P  # noqa: E402
from voxpop_engine import server_shim  # noqa: E402
from voxpop_engine import foreign_apps as fa  # noqa: E402
from voxpop_engine import incidents as inc  # noqa: E402
from voxpop_engine import worker_client as wc  # noqa: E402
from voxpop_engine.ids import new_id  # noqa: E402

SCHEMA: Final = 1
WINDOWS_REL: Final = ("Lab", "gpu-windows")
WINDOW_FILE: Final = "window.json"
STEP_FILE: Final = "step.json"
TELEMETRY_FILE: Final = "telemetry.jsonl"
KERNEL_DIR: Final = "kernel"
LOGS_DIR: Final = "logs"
HOSTS_LOG: Final = "hosts.log"
KERNEL_LOG: Final = "kernel.log"
NOTE_DRAFT: Final = "note-draft.md"
RESEARCH_DIR: Final = config.REPO_DIR / "docs" / "research"

WINDOW_ID_RE: Final = re.compile(r"^(?P<date>\d{8})-w(?P<n>[1-9]\d*)(?P<part>[a-z]?)$")
LAST_RE: Final = re.compile(r"^last-w(?P<n>[1-9]\d*)$")
DATE_RE: Final = re.compile(r"^\d{8}$")
PLAN_RE: Final = re.compile(r"^w(?P<n>[1-9]\d*)$")

GO_AHEAD_ENV: Final = "VOXPOP_GPU_WINDOW"          # §9.7.3: the owner's go-ahead, today's UTC date
LEASE_DIR_ENV: Final = lease.LEASE_DIR_ENV           # set at all: a test lease directory
FAKE_ENV_PREFIX: Final = "VOXPOP_FAKE_"
PURPOSE_PREFIX: Final = "gpu_window"
LEASE_HOST: Final = "gpu_window"                     # the holder note's ``host``
START_CHECK: Final = "start_check"                   # the start checks' purpose suffix
WEDGED_PURPOSE: Final = "wedged"
LEASE_WAIT_S: Final = 60.0                           # §9.7.3: acquired within 60 s
NO_BASELINE_MAX_USED_MB: Final = 4096                # §17.4, D11: idle enough with no baseline yet
TELEMETRY_INTERVAL_S: Final = 1.0                    # §17.1: one line a second
HOST_EXIT_S: Final = 30.0                            # a fatal host's own exit, before it is hung

PASS: Final = "pass"
FAIL: Final = "fail"
NOT_RUN: Final = "not_run"
NOT_MEASURABLE: Final = "not_measurable"
STATES: Final = (PASS, FAIL, NOT_RUN, NOT_MEASURABLE)        # §1.5.4
PENDING: Final = "pending"                                    # window.json only: not reached yet
RUNNING: Final = "running"                                    # window.json only: running, or cut off
DONE_STATES: Final = (PASS, FAIL, NOT_MEASURABLE)             # a step that ran to an end

# Why a window stopped (window.json ``stopped.kind``).
STOP_INCIDENT: Final = "device_incident"
STOP_HUNG: Final = "hung"
STOP_WEDGED: Final = "wedged"
STOP_GUARD: Final = "guard"
STOP_LEASE: Final = "lease_busy"
STOP_GATE: Final = "gate"
STOP_INTERRUPTED: Final = "interrupted"
OWNER_STOPS: Final = (STOP_INCIDENT, STOP_HUNG, STOP_WEDGED)  # GPU steps wait for the owner

EXIT_OK: Final = 0
EXIT_FAILED: Final = 1
EXIT_REFUSED: Final = 2
EXIT_STOPPED: Final = 3
EXIT_WEDGED: Final = 4
EXIT_INTERRUPTED: Final = 130


# ---------------------------------------------------------------------------
# Outcomes
# ---------------------------------------------------------------------------

class Refused(Exception):
    """``run`` won't start (exit 2): ``code`` names the rule, the message says what to do."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


class StepEnd(Exception):
    """A step body ends early with ``state`` and the reason."""
    state = FAIL

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


class StepFailed(StepEnd):
    state = FAIL


class StepNotMeasurable(StepEnd):
    state = NOT_MEASURABLE


class StepNotRun(StepEnd):
    state = NOT_RUN


class WindowStop(Exception):
    """A stop rule fired in a step: the step ends with ``state`` and every later step of the run
    is ``not_run`` with the reason."""

    def __init__(self, kind: str, reason: str, *, state: str = FAIL) -> None:
        super().__init__(reason)
        self.kind = kind
        self.reason = reason
        self.state = state


class DeviceIncident(WindowStop):
    """§10.9.1: a fatal CUDA error (``cuda_error``), a host that died after creating its context
    (``host_died``), a server failing mid-request (``server_error``)."""

    def __init__(self, incident_kind: str, reason: str) -> None:
        if incident_kind not in inc.PROCEDURE_KINDS:
            raise ValueError(f"a device incident is one of {inc.PROCEDURE_KINDS}, "
                             f"not {incident_kind!r}")
        super().__init__(STOP_INCIDENT, reason)
        self.incident_kind = incident_kind


class HostHung(WindowStop):
    """A host overran its bound. It is never killed (§10.4); the owner chooses."""

    def __init__(self, reason: str) -> None:
        super().__init__(STOP_HUNG, reason)


# ---------------------------------------------------------------------------
# Plans
# ---------------------------------------------------------------------------

StepBody = Callable[["StepContext"], Any]   # a function, or a coroutine function


@dataclass(frozen=True)
class Step:
    """One step of a plan. ``gpu``: GPU-heavy, so it runs under the real lease with the guard
    before every context. ``later_ok``: CPU-only, may run on a later day under the window's
    go-ahead (D10). ``gate``: the window stops unless it passes (the preflight). ``body`` None:
    not built yet, by unit ``unit``."""

    name: str
    what: str
    estimate_min: float
    gpu: bool = False
    later_ok: bool = False
    gate: bool = False
    body: StepBody | None = None
    unit: str = ""

    def __post_init__(self) -> None:
        if not re.match(r"^[a-z][a-z0-9_]*$", self.name):
            raise ValueError(f"bad step name {self.name!r}")
        if self.later_ok and self.gpu:
            raise ValueError(f"step {self.name}: a GPU step can't run on a later day")


@dataclass(frozen=True)
class Plan:
    name: str
    title: str
    steps: tuple[Step, ...]
    canary: Step | None = None

    def __post_init__(self) -> None:
        if not PLAN_RE.match(self.name):
            raise ValueError(f"bad plan name {self.name!r}")
        names = [s.name for s in self.steps]
        if len(set(names)) != len(names):
            raise ValueError(f"plan {self.name}: step names repeat")
        if self.canary is not None and (not self.canary.gpu or self.canary.name in names):
            raise ValueError(f"plan {self.name}: the canary is a GPU step of its own")

    @property
    def number(self) -> int:
        return int(self.name[1:])

    def names(self) -> list[str]:
        return [s.name for s in self.steps]

    def step(self, name: str) -> Step:
        for s in self.steps:
            if s.name == name:
                return s
        if self.canary is not None and self.canary.name == name:
            return self.canary
        raise KeyError(name)

    def index(self, name: str) -> int:
        return self.names().index(name)


_W1 = "window1-steps"
_W2 = "window2-steps"

PLANS: dict[str, Plan] = {
    "w1": Plan("w1", "Window 1: parity and NQ (§17.4)", (
        Step("preflight", "confirmations, §17.2 re-run, no host, lease free, kernel log, "
             "standard checks, weights, kit-check", 15, gate=True, unit=_W1),
        Step("idle_baseline", "120 one-second idle samples for the guard (§10.8.3)", 3, unit=_W1),
        Step("parity_smoke", "the smoke test in a fresh chatterbox host", 10, gpu=True, unit=_W1),
        Step("golden_a", "host process 1: golden run A, repeats, capability and safe_length",
             20, gpu=True, unit=_W1),
        Step("golden_b", "host process 2: golden run B beside the CPU judge", 10, gpu=True,
             unit=_W1),
        Step("known_bad", "the planted defects (K), no GPU", 2, later_ok=True, unit=_W1),
        Step("nq_gpu", "the nq host in gpu_fp16 on H, F and K", 15, gpu=True, unit=_W1),
        Step("nq_cpu", "cpu_int8 on H, F and K, nothing else running", 25, later_ok=True,
             unit=_W1),
        Step("v2_smoke", "optional: chatterbox-mtl-v2 in a fresh host, one line", 5, gpu=True,
             unit=_W1),
        Step("wrap_up", "nothing left, lease free, memory back, window closed", 10,
             later_ok=True, unit=_W1),
    )),
    "w2": Plan("w2", "Window 2: engine spikes (§17.5)", (
        Step("preflight", "confirmations, environments, lease free, the guard", 15, gate=True,
             unit=_W2),
        Step("spike_chatterbox_v3", "Chatterbox Multilingual V3, in process", 45, gpu=True,
             unit=_W2),
        Step("spike_qwen3tts", "Qwen3-TTS 1.7B Base, in process", 45, gpu=True, unit=_W2),
        Step("spike_voxcpm2", "VoxCPM2, in process", 45, gpu=True, unit=_W2),
        Step("spike_zonos3_cuda", "ZONOS3's CUDA server", 120, gpu=True, unit=_W2),
        Step("spike_zonos3_ggml", "ZONOS3's ggml-CUDA server", 90, gpu=True, unit=_W2),
        Step("judge", "the CPU judge on the spikes' outputs", 15, later_ok=True, unit=_W2),
        Step("wrap_up", "nothing left, lease free, memory back, window closed", 10,
             later_ok=True, unit=_W2),
    )),
}


# ---------------------------------------------------------------------------
# Windows: ids and folders
# ---------------------------------------------------------------------------

def windows_dir(library_root: Path) -> Path:
    return Path(library_root).joinpath(*WINDOWS_REL)


def window_key(window_id: str) -> tuple[str, str]:
    m = WINDOW_ID_RE.match(window_id)
    if not m:
        raise ValueError(f"not a window id: {window_id!r}")
    return m["date"], m["part"]


def existing_windows(library_root: Path, n: int | None = None) -> list[str]:
    """The window ids with a folder, oldest first (date, then letter); only plan ``w<n>``'s
    when ``n`` is given."""
    base = windows_dir(library_root)
    found = []
    if base.is_dir():
        for d in base.iterdir():
            m = WINDOW_ID_RE.match(d.name)
            if d.is_dir() and m and (n is None or int(m["n"]) == n):
                found.append(d.name)
    return sorted(found, key=window_key)


def resolve_window(library_root: Path, name: str, *, must_exist: bool) -> str:
    """A window id from ``<YYYYMMDD>-w<n>[b..]`` or ``last-w<n>`` (the newest of that plan)."""
    last = LAST_RE.match(name)
    if last:
        found = existing_windows(library_root, int(last["n"]))
        if not found:
            raise Refused("no_window", f"no window of plan w{last['n']} under "
                                       f"{windows_dir(library_root)}")
        return found[-1]
    m = WINDOW_ID_RE.match(name)
    if not m:
        raise Refused("usage", f"--window must be <YYYYMMDD>-w<n>[b..] or last-w<n>, not {name!r}")
    try:
        datetime.strptime(m["date"], "%Y%m%d")
    except ValueError:
        raise Refused("usage", f"{name!r} doesn't start with a real date") from None
    if must_exist and not (windows_dir(library_root) / name / WINDOW_FILE).is_file():
        raise Refused("no_window", f"no window {name} (no {WINDOW_FILE} under "
                                   f"{windows_dir(library_root) / name})")
    return name


def lease_purpose(window_id: str, step: str) -> str:
    """``gpu_window:<window id>:<step>``, cut to the holder note's 40 characters."""
    return f"{PURPOSE_PREFIX}:{window_id}:{step}"[:lease.TEXT_MAX]


def utc_date(now: datetime) -> str:
    return now.astimezone(timezone.utc).strftime("%Y%m%d")


def instant(ts: float | None = None) -> str:
    return lease.instant(ts)


# ---------------------------------------------------------------------------
# Records
# ---------------------------------------------------------------------------

def _json_text(doc: Any) -> str:
    return json.dumps(doc, indent=2, ensure_ascii=False, allow_nan=False, default=str) + "\n"


def write_text_atomic(path: Path, text: str) -> None:
    """``.part``, fsync, rename: a reader never sees half a file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_name(f"{path.name}.{secrets.token_hex(4)}.part")
    try:
        with open(part, "w", encoding="utf-8") as fh:
            fh.write(text)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(part, path)
    finally:
        if part.exists():
            part.unlink()


def write_json(path: Path, doc: Any) -> None:
    write_text_atomic(path, _json_text(doc))


def read_json(path: Path) -> dict[str, Any] | None:
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return doc if isinstance(doc, dict) else None


def append_line(path: Path, text: str) -> None:
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(text if text.endswith("\n") else text + "\n")


class WindowRecord:
    """``window.json`` (schema 1), saved atomically after every change."""

    def __init__(self, folder: Path, data: dict[str, Any]) -> None:
        self.folder = folder
        self.data = data
        self._lock = threading.Lock()

    @property
    def path(self) -> Path:
        return self.folder / WINDOW_FILE

    @property
    def window_id(self) -> str:
        return str(self.data["window_id"])

    @classmethod
    def load(cls, folder: Path) -> WindowRecord | None:
        data = read_json(folder / WINDOW_FILE)
        if data is None:
            return None
        if data.get("schema") != SCHEMA or not WINDOW_ID_RE.match(str(data.get("window_id"))):
            raise Refused("bad_record", f"{folder / WINDOW_FILE} isn't a schema {SCHEMA} window")
        return cls(folder, data)

    @classmethod
    def create(cls, folder: Path, window_id: str, plan: Plan, *,
               continues: str | None) -> WindowRecord:
        now = instant()
        data: dict[str, Any] = {
            "schema": SCHEMA, "window_id": window_id, "plan": plan.name, "title": plan.title,
            "plan_steps": [{"step": s.name, "what": s.what, "gpu": s.gpu,
                            "estimate_min": s.estimate_min} for s in plan.steps],
            "estimate_min": sum(s.estimate_min for s in plan.steps),
            "continues": continues, "created_at": now, "updated_at": now,
            "go_ahead": None, "machine": None, "idle_baseline": None,
            "steps": {s.name: {"state": PENDING} for s in plan.steps},
            "incidents": [], "stopped": None, "runs": [], "owner_time": [], "decisions": {},
        }
        folder.mkdir(parents=True, exist_ok=True)
        record = cls(folder, data)
        record.save()
        return record

    def save(self) -> None:
        with self._lock:
            self.data["updated_at"] = instant()
            write_json(self.path, self.data)

    def step(self, name: str) -> dict[str, Any]:
        return self.data.setdefault("steps", {}).setdefault(name, {"state": PENDING})

    def state(self, name: str) -> str:
        return str(self.data.get("steps", {}).get(name, {}).get("state", PENDING))

    def set_step(self, name: str, **fields: Any) -> None:
        self.step(name).update(fields)
        self.save()

    def incident(self, incident_id: str) -> dict[str, Any] | None:
        for item in self.data.get("incidents", []):
            if item.get("id") == incident_id:
                return item
        return None


def move_aside(folder: Path, step: str) -> str | None:
    """Rename ``<step>/`` to ``<step>.aside-<k>/`` (the first free k); nothing is deleted."""
    src = folder / step
    if not src.exists():
        return None
    k = 1
    while (folder / f"{step}.aside-{k}").exists():
        k += 1
    dst = folder / f"{step}.aside-{k}"
    os.rename(src, dst)
    return dst.name


def find_baseline(library_root: Path, record: WindowRecord | None) -> Any:
    """The idle baseline the guard uses: this window's, else the newest earlier window's that
    has one (window 1's ``idle_baseline`` step writes it, D12), else None."""
    if record is not None and record.data.get("idle_baseline"):
        return record.data["idle_baseline"]
    current = record.window_id if record is not None else None
    for window_id in reversed(existing_windows(library_root)):
        if current is not None and window_key(window_id) >= window_key(current):
            continue
        data = read_json(windows_dir(library_root) / window_id / WINDOW_FILE)
        if data and data.get("idle_baseline"):
            return data["idle_baseline"]
    return None


# ---------------------------------------------------------------------------
# The machine: the outside world, injected (§10.11.1)
# ---------------------------------------------------------------------------

class WindowLease:
    """The window's side of lease v1 (§10.2-§10.3): app ``voxpop``, one open file description
    (OFD) per GPU step, held for the whole step and passed to each host of the step."""

    def __init__(self, client: lease.LeaseClient) -> None:
        self.client = client
        self._started = False

    @property
    def directory(self) -> Path:
        return self.client.directory

    @property
    def identity(self) -> tuple[int, int] | None:
        try:
            return self.client.identity
        except lease.LeaseError:
            return None

    def start(self) -> None:
        """Start-up checks 1-3 (§10.2.2); raises ``LeaseError``."""
        if not self._started:
            self.client.run_checks()
            self._started = True

    def acquire(self, purpose: str, timeout_s: float) -> tuple[int | None, lease.WaitResult]:
        """A new OFD and a wait of at most ``timeout_s`` (on this thread). Returns the fd holding
        the lease, or None (the OFD closed) with the wait's result."""
        self.start()
        fd = self.client.open_ofd()
        try:
            result = self.client.acquire(fd, host=LEASE_HOST, purpose=purpose,
                                         timeout_s=timeout_s)
        except BaseException:
            os.close(fd)
            raise
        if not result.acquired:
            self.client.close_ofd(fd)
            return None, result
        return fd, result

    def release(self, fd: int) -> float:
        """Release (holder note deleted, then ``LOCK_UN``) and close the OFD; ``held_s``."""
        held = self.client.release(fd)
        self.client.close_ofd(fd)
        return held

    def status(self) -> dict[str, Any]:
        """The holder and waiters, from the notes and ``/proc/locks``; reads only."""
        out: dict[str, Any] = {"held": None, "holder": None, "waiters": []}
        try:
            identity = self.identity
            if identity is not None:
                out["held"] = lease.find_lease_lock(identity, self.client.proc_root) is not None
            holder = lease.read_holder_note(self.directory)
            out["holder"] = None if holder is None else holder.fields()
            out["waiters"] = [n.fields() for n in lease.read_waiter_notes(self.directory)]
        except (OSError, lease.LeaseError) as exc:
            out["error"] = str(exc)
        return out


class EngineGate:
    """§9.7.3 item 4: no other VoxPop engine of this app home. The window holds the app home's
    engine lock for its whole run, so none can start meanwhile (and D12's database writes are
    safe)."""

    def __init__(self, lock: lifecycle.EngineLock) -> None:
        self.lock = lock

    def acquire(self) -> str | None:
        """None when held now, else why not."""
        try:
            self.lock.acquire()
        except lifecycle.EngineLockHeld:
            return (f"a VoxPop engine, or another gpu_window run, holds {self.lock.path}; quit "
                    "it before the window")
        except OSError as exc:
            return f"can't take the engine lock {self.lock.path}: {exc}"
        return None

    def release(self) -> None:
        self.lock.release()


KeepLease = Callable[[int, str], dict[str, Any]]


@dataclass
class Machine:
    """Everything the runner reaches outside itself. ``real_machine`` wires the real card, the
    real lease and real hosts; T0 tests wire the fake device, a test lease and fake hosts."""

    readings: gpu.GpuReadings
    scan: Any                       # guard.ProcessScan
    kernel: Any                     # evidence.KernelLog
    lease: WindowLease
    engine: EngineGate
    host_paths: config.Paths
    fake_hosts: bool = False
    time_scale: float = 1.0         # fake time (§9.6.5) for the settle; 1.0 for the real card
    lease_wait_s: float = LEASE_WAIT_S
    telemetry_interval_s: float = TELEMETRY_INTERVAL_S
    host_exit_s: float = HOST_EXIT_S
    baseline: Callable[[], Any] | None = None    # a further baseline source after the windows'
    keep_lease: KeepLease | None = None          # a wedge: keep the lease held past this process
    # Window 1's steps (§17.4): the §17.2 re-run's shell, the environments' checks
    # (``env_check(env, mode)`` returns envcheck's document), the idle baseline's sample interval,
    # the wait before a host's RAM at rest is read, and a hook told of every audio file a step
    # derives from a host's output (the K set): fake machines record a sidecar there so the fake
    # ASR can hear the edit; the real machine has none.
    shell: Any = None
    env_check: Callable[[str, str], dict[str, Any]] | None = None
    idle_interval_s: float = 1.0
    rest_s: float = 60.0
    derived_audio: Callable[[Path, Path, Mapping[str, Any]], None] | None = None
    # Window 2's spikes (§17.5): the interpreters, spike scripts, locks, ports, caps and the home
    # whose caches are listed (``SpikeTools``, in "Window 2's steps"); None: no spikes here.
    spikes: SpikeTools | None = None


def keeper_argv(fd: int, purpose: str) -> list[str]:
    return [sys.executable, "-s", str(Path(__file__).resolve()), "_keep-lease",
            "--fd", str(fd), "--purpose", purpose]


def spawn_keeper(fd: int, purpose: str) -> dict[str, Any]:
    """A wedge (§10.9.6): hand the step's OFD to a small detached process that keeps the lease
    held, its holder note naming it, until WSL restarts (or SIGTERM, which releases it)."""
    proc = subprocess.Popen(keeper_argv(fd, purpose), pass_fds=(fd,), start_new_session=True,
                            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL, close_fds=True)
    os.close(fd)   # the keeper's copy references the same OFD, so the lock stays held
    return {"kept_by": "keeper", "pid": proc.pid, "purpose": purpose}


def hold_lease(client: lease.LeaseClient, fd: int, purpose: str, stop: threading.Event) -> int:
    """The keeper's work: re-take the lease on the inherited OFD (a no-op for the lock, which
    that OFD already holds), so the holder note names this process, then hold it until ``stop``
    is set, and release. 1 when ``fd`` isn't the lease file or doesn't hold the lock."""
    client.run_checks()
    st = os.fstat(fd)
    if (st.st_dev, st.st_ino) != client.identity:
        return 1
    if not client.try_acquire(fd, host=LEASE_HOST, purpose=purpose):
        return 1
    while not stop.wait(3600):
        pass
    client.release(fd)
    return 0


def keep_lease_main(fd: int, purpose: str) -> int:
    """``_keep-lease``: hold the real lease on the inherited OFD until SIGTERM."""
    stop = threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    signal.signal(signal.SIGINT, signal.SIG_IGN)
    return hold_lease(lease.LeaseClient(lease.real_lease_dir(), fake=False), fd, purpose, stop)


def real_machine(home: Path, library: Path) -> Machine:
    """The real card (``nvidia-smi.exe`` and WSL ``nvidia-smi``), the real lease, ``/dev/kmsg``,
    the real process scans and real hosts. Building it runs nothing."""
    from voxpop_engine import credentials, hostenv, interop

    paths = config.Paths(app_home=home, library_root=library, lease_dir=lease.real_lease_dir())
    base_env = {k: v for k, v in os.environ.items() if not credentials.is_credential_name(k)}
    tool_env = hostenv.tool_env(paths, engine_environ=base_env)
    interop.set_tool_env(tool_env)
    client = lease.LeaseClient(lease.real_lease_dir(), fake=False)
    return Machine(readings=gpu.real_readings(tool_env), scan=guard.ProcScan(),
                   kernel=evidence.DevKmsg(), lease=WindowLease(client),
                   engine=EngineGate(lifecycle.EngineLock(lifecycle.lock_path(paths))),
                   host_paths=paths, fake_hosts=False, keep_lease=spawn_keeper,
                   shell=real_shell(os.environ, paths),
                   env_check=lambda env, mode: run_envcheck(paths, env, mode, environ=base_env),
                   spikes=real_spike_tools(paths))


MachineFactory = Callable[[Path, Path], Machine]


# ---------------------------------------------------------------------------
# The guard (§10.8) and D11's test before any baseline
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class CardCheck:
    ok: bool
    verdict: str
    reason: str | None
    fallback: bool              # D11: judged without an idle baseline
    record: dict[str, Any]

    def summary(self) -> dict[str, Any]:
        return {"ok": self.ok, "verdict": self.verdict, "reason": self.reason,
                "fallback": self.fallback, "checked_at": self.record.get("checked_at"),
                "trigger": self.record.get("trigger"), "apps": self.record.get("apps", []),
                "foreign_mb": self.record.get("foreign_mb"),
                "windows_used_mb": self.record.get("windows_used_mb")}


def _app_labels(apps: Sequence[guard.FoundApp]) -> str:
    return ", ".join(f"{a.label} ({'/'.join(a.evidence) or 'memory or activity'})"
                     for a in apps) or "an unknown app"


_BASELINE_REASON: Final = "The card's idle baseline"   # guard.py's reasons about the baseline


def check_card(card_guard: guard.Guard, readings: gpu.GpuReadings, trigger: str) -> CardCheck:
    """Run the guard. ``clear`` is idle. With no usable idle baseline (not measured yet, stale
    or malformed: the only reasons it can't judge), D11's test: no foreign app found and
    Windows ``memory.used`` at most 4,096 MiB in each of 5 samples 1 s apart. Anything else
    isn't idle."""
    result = card_guard.run(trigger)
    record = result.to_record()
    if result.verdict == guard.CLEAR:
        return CardCheck(True, result.verdict, None, False, record)
    if result.verdict == guard.SHARED:
        return CardCheck(False, result.verdict, "the guard reports the card shared: "
                         + _app_labels(result.apps), False, record)
    if not result.reasons or not all(r.startswith(_BASELINE_REASON) for r in result.reasons):
        return CardCheck(False, result.verdict, f"the guard can't judge the card: "
                         f"{result.reason}", False, record)
    apps = [a for a in result.apps if a.app != fa.UNKNOWN_KEY]
    if apps:
        return CardCheck(False, "shared", "another app is on the card: " + _app_labels(apps),
                         True, record)
    used: list[int] = []
    for index in range(guard.SAMPLES):
        if index:
            readings.clock.sleep(guard.SAMPLE_INTERVAL_S)
        sample = readings.windows.sample()
        if isinstance(sample, gpu.Unreadable):
            return CardCheck(False, guard.NOT_MEASURABLE, f"{guard.CANT_READ_WINDOWS}: "
                             f"{sample.reason}", True, record)
        used.append(int(sample["used_mb"]))
    record["windows_used_mb"] = used
    if max(used) > NO_BASELINE_MAX_USED_MB:
        return CardCheck(False, "shared", f"Windows reports {max(used):,} MiB of GPU memory used, "
                         f"above {NO_BASELINE_MAX_USED_MB:,} MiB, and there is no idle baseline "
                         "yet (D11): something else is on the card", True, record)
    return CardCheck(True, guard.CLEAR, None, True, record)


# ---------------------------------------------------------------------------
# Telemetry (§17.1): about one line a second
# ---------------------------------------------------------------------------

class Telemetry:
    """Appends to ``telemetry.jsonl`` from its own thread: the newest Windows sample (the
    ``nvidia-smi.exe`` stream, else one query), WSL's device memory (also kept for the settle's
    ``before_mb``), and the lease holder and waiters."""

    def __init__(self, path: Path, machine: Machine, history: inc.DeviceHistory,
                 step: Callable[[], str | None], run: int) -> None:
        self.path = path
        self.machine = machine
        self.history = history
        self._step = step
        self._run_index = run
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._stream: Any = None
        self._last_win: tuple[dict[str, Any], float] | None = None
        self.lines = 0

    def start(self) -> None:
        stream = self.machine.readings.windows.open_stream(
            max(100, int(self.machine.telemetry_interval_s * 1000)))
        self._stream = None if isinstance(stream, gpu.Unreadable) else stream
        self._thread = threading.Thread(target=self._loop, name="vp-window-telemetry",
                                        daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(30)
        if self._stream is not None:
            self._stream.close()
            self._stream = None

    def _loop(self) -> None:
        interval = self.machine.telemetry_interval_s
        due = time.monotonic()
        while not self._stop.is_set():
            try:
                append_line(self.path, json.dumps(self.sample(), default=str))
                self.lines += 1
            except Exception as exc:  # noqa: BLE001 - telemetry never stops a window
                print(f"telemetry: {exc}", file=sys.stderr)
            due = max(due + interval, time.monotonic())
            self._stop.wait(max(0.0, due - time.monotonic()))

    def _windows(self) -> tuple[dict[str, Any] | None, str | None]:
        """The newest Windows sample, with its age: drained from the stream, or one query once
        the stream has ended (or never started). None when there is none, or it is stale."""
        stream = self._stream
        error: str | None = None
        if stream is not None:
            while True:
                item = stream.get(timeout=0)
                if item is None:
                    break
                if isinstance(item, gpu.Unreadable):
                    error = item.reason
                    if stream.ended:
                        self._stream = None
                        break
                    continue
                self._last_win = (dict(item), time.monotonic())
        if self._stream is None:
            sample = self.machine.readings.windows.sample()
            if isinstance(sample, gpu.Unreadable):
                error = sample.reason
            else:
                self._last_win = (dict(sample), time.monotonic())
        if self._last_win is None:
            return None, error or "no sample yet"
        record, at = self._last_win
        age = time.monotonic() - at
        if age > max(5.0, 5 * self.machine.telemetry_interval_s):
            return None, error or f"no sample for {age:.0f} s"
        return {**record, "age_s": round(age, 3)}, error

    def sample(self) -> dict[str, Any]:
        win, win_error = self._windows()
        wsl = self.history.note(self.machine.readings.device.read())
        return {"at": instant(), "run": self._run_index, "step": self._step(),
                "win": win, "win_error": win_error,
                "wsl": None if isinstance(wsl, gpu.Unreadable) else dict(wsl),
                "wsl_error": wsl.reason if isinstance(wsl, gpu.Unreadable) else None,
                "lease": self.machine.lease.status()}


# ---------------------------------------------------------------------------
# A step's context: what a step body gets
# ---------------------------------------------------------------------------

class GuardedHost:
    """A ``WorkerClient`` whose first GPU command in each process runs the guard first, since
    that command (the first ``load``) creates the CUDA context. Host errors that are stop rules
    become ``DeviceIncident`` or ``HostHung``; others pass through as ``WorkerError``."""

    GPU_COMMANDS: Final = ("load", "unload", "prepare_voice", "generate", "transcribe",
                           "request")

    def __init__(self, ctx: StepContext, client: wc.WorkerClient) -> None:
        self.ctx = ctx
        self.client = client
        self.host = client.host
        self.cuda = client.device == "cuda"
        self._guarded: set[int] = set()     # processes the guard ran for (their context exists)
        # The settle's host_mb (§10.9.5): the reservation the host last reported, so a step that
        # unloads its models itself isn't expected to give back what the unload already did;
        # ``vram_peak_mb`` keeps the largest, for the record.
        self.vram_mb: float | None = None
        self.vram_peak_mb: float | None = None

    @property
    def pid(self) -> int | None:
        return self.client.pid

    async def start(self) -> dict[str, Any]:
        """Spawn → ``ready`` creates no CUDA context (§0 rule 10), so no guard yet."""
        try:
            return await self.client.start()
        except wc.WorkerError as exc:
            self._raise(exc, had_context=False)
            raise

    def __getattr__(self, name: str) -> Any:
        if name in self.GPU_COMMANDS:
            async def call(*args: Any, **kwargs: Any) -> Any:
                return await self._gpu(name, *args, **kwargs)
            return call
        return getattr(self.client, name)

    async def _gpu(self, name: str, *args: Any, **kwargs: Any) -> Any:
        fresh = (self.client.state == "stopped" or self.client.pid is None
                 or self.client.pid not in self._guarded)
        if fresh:
            await self.start()                     # spawn → ready, then the guard (§10.3.5)
            if self.cuda:
                await asyncio.to_thread(self.ctx.guard_before_context, self.host)
        try:
            result = await getattr(self.client, name)(*args, **kwargs)
        except wc.WorkerError as exc:
            self._raise(exc, had_context=self.cuda)
            raise
        if self.client.pid is not None:
            self._guarded.add(self.client.pid)
        if isinstance(result, Mapping):
            mb = result.get("vram_reserved_mb")
            if isinstance(mb, (int, float)) and not isinstance(mb, bool):
                self.vram_mb = float(mb)
                self.vram_peak_mb = max(self.vram_peak_mb or 0.0, float(mb))
        if self.cuda and name == "load":           # a reading with the weights in, for settle
            await asyncio.to_thread(self.ctx.note_device)
        return result

    def _raise(self, exc: wc.WorkerError, *, had_context: bool) -> None:
        """Record the host's error; raise the stop rule it is, if any (else the caller re-raises
        it). ``had_context``: the command ran in the step's lease section after ``ready`` on a
        GPU host, so a death there is a device incident (§10.9.1); a start-up failure isn't."""
        self.ctx.error(exc.code, str(exc), host=self.host, fatal=exc.fatal)
        if exc.code == "cuda":
            raise DeviceIncident(inc.CUDA_ERROR, f"a fatal CUDA error in the {self.host} host: "
                                                 f"{exc.message}") from exc
        if exc.code == "hung":
            raise HostHung(f"the {self.host} host is hung: {exc.message}") from exc
        if exc.code == "exited" and self.cuda and had_context:
            raise DeviceIncident(inc.HOST_DIED, f"the {self.host} host died in its lease "
                                                f"section: {exc.message}") from exc


class StepContext:
    """What a step body works with. GPU steps hold the lease for their whole run (``lease_fd``);
    ``host()`` gives hosts that share that OFD, with the guard before each context."""

    def __init__(self, runner: WindowRunner, step: Step, folder: Path,
                 lease_fd: int | None) -> None:
        self.runner = runner
        self.step = step
        self.dir = folder
        self.logs_dir = folder / LOGS_DIR
        self.lease_fd = lease_fd
        self.window = runner.record
        self.window_id = runner.record.window_id
        self.machine = runner.machine
        self.plan = runner.plan
        self.measurements: dict[str, Any] = {}
        self.outputs: list[dict[str, Any]] = []
        self.errors: list[dict[str, Any]] = []
        self.guards: list[dict[str, Any]] = []
        self.hosts: list[GuardedHost] = []
        self.scratch = self.machine.host_paths.tmp_dir / "gpu-window" / self.window_id / step.name
        # Processes a step starts itself, not through ``host()`` (window 2's spike scripts and
        # servers, ``SpikeProc``): ``stop_hosts`` stops them too, and reports the hung ones.
        self.procs: list[Any] = []
        # The settle after the step (§10.9.5) when its last GPU process was such a process:
        # the device reading just before it stopped and what it held (its device-wide delta).
        # A settle a step ran itself that failed is kept for the runner: the GPU is wedged.
        self.settle_before_mb: int | None = None
        self.settle_host_mb: float | None = None
        self.failed_settle: inc.SettleResult | None = None

    # -- records ----------------------------------------------------------------------------

    def measure(self, **values: Any) -> None:
        self.measurements.update(values)

    def error(self, code: str, message: str, **extra: Any) -> None:
        self.errors.append({"at": instant(), "code": code, "message": message, **extra})

    def log_host(self, line: str) -> None:
        self.logs_dir.mkdir(parents=True, exist_ok=True)
        append_line(self.logs_dir / HOSTS_LOG, f"{instant()} {line.rstrip()}")

    def save_output(self, wav: str | Path, name: str | None = None, *,
                    keep_source: bool = False) -> dict[str, Any]:
        """A host's WAV as ``<step>/<name>.flac``: 24-bit at its native rate. Samples at or past
        full scale are counted (the clipping) and written at full scale; nothing is rescaled."""
        src = Path(wav)
        data, rate = sf.read(str(src), dtype="float32", always_2d=True)
        if data.shape[0] == 0 or not np.isfinite(data).all():
            raise StepFailed(f"{src.name}: empty audio or non-finite samples")
        peak = float(np.max(np.abs(data)))
        clipped = int(np.count_nonzero(np.abs(data) >= 1.0))
        dest = self.dir / f"{name or src.stem}.flac"
        sf.write(str(dest), np.clip(data, -1.0, 1.0), rate, format="FLAC", subtype="PCM_24")
        record = {"file": dest.name, "sample_rate": int(rate), "channels": int(data.shape[1]),
                  "frames": int(data.shape[0]), "duration_s": round(data.shape[0] / rate, 3),
                  "peak_dbfs": round(20 * math.log10(peak), 2) if peak > 0 else None,
                  "clipped_samples": clipped, "clipped": clipped > 0, "subtype": "PCM_24"}
        self.outputs.append(record)
        if not keep_source and src.resolve() != dest.resolve():
            src.unlink(missing_ok=True)
        return record

    # -- hosts and the guard -------------------------------------------------------------------

    def host(self, host: str, *, device: str = "cuda") -> GuardedHost:
        """A host for this step: a ``cuda`` one gets the step's lease OFD (GPU steps only)."""
        if device == "cuda" and self.lease_fd is None:
            raise StepFailed(f"step {self.step.name} isn't a GPU step: it can't start a "
                             f"{host} host on the GPU")
        self.scratch.mkdir(parents=True, exist_ok=True)
        client = wc.WorkerClient(self.machine.host_paths, host=host,
                                 fake=self.machine.fake_hosts, device=device,  # type: ignore[arg-type]
                                 log=self.log_host,
                                 lease=wc.LeaseFd(self.lease_fd) if device == "cuda" else None)
        guarded = GuardedHost(self, client)
        self.hosts.append(guarded)
        return guarded

    def note_device(self) -> None:
        """One WSL device reading into the settle's history (§10.9.5's ``before_mb``)."""
        self.runner.history.note(self.machine.readings.device.read())

    def guard_before_context(self, host: str) -> CardCheck:
        """§17.1: the foreign-GPU guard before a CUDA context; not idle stops the window."""
        check = self.runner.check_card(guard.TRIGGER_CONTEXT)
        self.guards.append({"host": host, **check.summary(), "record": check.record})
        if not check.ok:
            raise WindowStop(STOP_GUARD, f"before the {host} host's CUDA context: {check.reason}",
                             state=NOT_RUN)
        return check

    async def stop_hosts(self) -> list[str]:
        """Stop every host of the step gracefully (``shutdown``, or a fatal one's own exit);
        returns the hosts that are hung, which are left running."""
        hung: list[str] = []
        for host in self.hosts:
            client = host.client
            try:
                await asyncio.wait_for(client.stop(), self.machine.host_exit_s + 60)
            except wc.WorkerError as exc:
                if exc.code == "hung":
                    hung.append(f"{host.host} (pid {client.pid})")
                    continue
                self.error(exc.code, f"stopping the {host.host} host: {exc}", host=host.host)
            except TimeoutError:
                hung.append(f"{host.host} (pid {client.pid})")
        for proc in self.procs:          # SIGTERM to each one's process group, never a kill
            if not await proc.stop("the step ended"):
                hung.append(f"{proc.name} (pid {proc.pid})")
        return hung

    def host_vram_mb(self) -> int | None:
        sizes = [h.vram_mb for h in self.hosts if h.cuda and h.vram_mb is not None]
        if self.settle_host_mb is not None:
            sizes.append(self.settle_host_mb)
        return int(sum(sizes)) if sizes else None

    async def settle_now(self, *, before_mb: int | None, host_mb: float | None
                         ) -> inc.SettleResult:
        """§10.9.5 inside a step, after one of its GPU processes exited and before the next
        starts. A settle that fails is kept for the runner, which then treats the step as
        wedged (the lease is kept)."""
        result = await self.runner.settle(before_mb=before_mb,
                                          host_mb=None if host_mb is None else int(host_mb))
        if not result.ok:
            self.failed_settle = result
        return result


# ---------------------------------------------------------------------------
# The runner
# ---------------------------------------------------------------------------

@dataclass
class Outcome:
    state: str = PASS
    reason: str | None = None
    stop: WindowStop | None = None
    detected_at: float | None = None
    settle: inc.SettleResult | None = None
    hung: list[str] = field(default_factory=list)


class WindowRunner:
    """Runs a list of steps of one window, in order, and writes the evidence tree."""

    def __init__(self, machine: Machine, plan: Plan, record: WindowRecord, *,
                 library_root: Path, out: Callable[[str], None] = print) -> None:
        self.machine = machine
        self.plan = plan
        self.record = record
        self.library_root = library_root
        self.out = out
        self.history = inc.DeviceHistory(clock=machine.readings.clock)
        self.current: str | None = None
        self.stopped: dict[str, Any] | None = None
        self.exit_code = EXIT_OK
        self._guard: guard.Guard | None = None
        self._kernel: evidence.KernelLogger | None = None
        self._telemetry: Telemetry | None = None
        self._run_index = len(record.data.get("runs", []))
        self.options: dict[str, Any] = {}      # ``run``'s options for the steps (sysmem_fallback)

    def kernel_status(self) -> str | None:
        """The run's kernel logger's status (``available``, ``unavailable: <why>``), or None
        when this run reads no kernel log (no GPU step in it)."""
        if self._kernel is None or self._kernel.status == "not_started":
            return None
        return str(self._kernel.status)

    # -- the guard -------------------------------------------------------------------------

    @property
    def card_guard(self) -> guard.Guard:
        if self._guard is None:
            self._guard = guard.Guard(self.machine.readings, self.machine.scan,
                                      baseline=self._baseline,
                                      lease_identity=lambda: self.machine.lease.identity)
        return self._guard

    def _baseline(self) -> Any:
        found = find_baseline(self.library_root, self.record)
        if found is None and self.machine.baseline is not None:
            found = self.machine.baseline()
        return found

    def check_card(self, trigger: str) -> CardCheck:
        return check_card(self.card_guard, self.machine.readings, trigger)

    # -- the run ---------------------------------------------------------------------------

    def begin(self, argv: Sequence[str], *, go_ahead: str, gpu: bool) -> dict[str, Any]:
        entry = {"run": self._run_index, "started_at": instant(), "finished_at": None,
                 "argv": list(argv), "go_ahead": go_ahead, "steps": [], "exit": None,
                 "start_checks": None}
        self.record.data.setdefault("runs", []).append(entry)
        if self.record.data.get("stopped", None) and \
                self.record.data["stopped"].get("kind") not in OWNER_STOPS:
            self.record.data["stopped"] = None     # a guard, lease, gate or interrupt stop ends here
        self.record.save()
        if gpu:
            self.record.data["machine"] = self.machine_facts()
            self.record.save()
            self._kernel = evidence.KernelLogger(self.record.folder / KERNEL_DIR,
                                                 self.machine.kernel)
            (self.record.folder / KERNEL_DIR).mkdir(parents=True, exist_ok=True)
            self._kernel.start()
            self._telemetry = Telemetry(self.record.folder / TELEMETRY_FILE, self.machine,
                                        self.history, lambda: self.current, self._run_index)
            self._telemetry.start()
        return entry

    def finish(self) -> None:
        if self._telemetry is not None:
            self._telemetry.stop()
        if self._kernel is not None:
            self._kernel.stop()
        entry = self.record.data["runs"][-1]
        entry["finished_at"] = instant()
        entry["exit"] = self.exit_code
        entry["telemetry_lines"] = self._telemetry.lines if self._telemetry is not None else 0
        self.record.save()

    def machine_facts(self) -> dict[str, Any]:
        win = self.machine.readings.windows.versions()
        wsl = self.machine.readings.device.versions()
        return {"at": instant(), "fake_hosts": self.machine.fake_hosts,
                "windows": {"error": win.reason} if isinstance(win, gpu.Unreadable) else dict(win),
                "wsl": {"error": wsl.reason} if isinstance(wsl, gpu.Unreadable) else dict(wsl),
                "kernel": os.uname().release, "python": sys.version.split()[0]}

    def run(self, steps: Sequence[Step], *, canary: Step | None = None) -> int:
        """Run ``steps`` (after ``canary``, when the owner continues after an incident); returns
        the exit code."""
        entry = self.record.data["runs"][-1]
        try:
            if canary is not None:
                entry["steps"].append(canary.name)
                outcome = self.run_step(canary)
                if outcome.state == PASS and self.stopped is None:
                    stopped = self.record.data.get("stopped") or {}
                    item = self.record.incident(str(stopped.get("incident")))
                    if item is not None:
                        item["outcome"] = inc.RECOVERED
                        item["canary"] = {"step": canary.name, "passed_at": instant()}
                    self.record.data["stopped"] = None
                    self.record.save()
                elif self.stopped is None:
                    stopped = self.record.data.get("stopped") or {}
                    item = self.record.incident(str(stopped.get("incident")))
                    if item is not None:
                        item["outcome"] = inc.PAUSED_CANARY
                    self._stop(STOP_INCIDENT, canary.name, f"the canary didn't pass "
                               f"({outcome.state}: {outcome.reason})",
                               incident=stopped.get("incident"))
            for step in steps:
                entry["steps"].append(step.name)
                if self.stopped is not None:
                    self.not_reached(step)
                    continue
                outcome = self.run_step(step)
                if step.gate and outcome.state != PASS and self.stopped is None:
                    self._stop(STOP_GATE, step.name, f"the {step.name} step didn't pass "
                               f"({outcome.state}: {outcome.reason})")
        except KeyboardInterrupt:
            self.exit_code = EXIT_INTERRUPTED
            if self.stopped is None:
                self._stop(STOP_INTERRUPTED, self.current or "", "the run was interrupted")
            for step in steps:
                if step.name not in entry["steps"]:
                    entry["steps"].append(step.name)
                    self.not_reached(step)
        finally:
            self.current = None
        if self.exit_code == EXIT_OK:
            if self.stopped is not None:
                self.exit_code = EXIT_WEDGED if self.stopped["kind"] == STOP_WEDGED \
                    else EXIT_STOPPED
            elif any(self.record.state(s) == FAIL for s in entry["steps"]):
                self.exit_code = EXIT_FAILED
        return self.exit_code

    def _stop(self, kind: str, step: str, reason: str, **extra: Any) -> None:
        self.stopped = {"kind": kind, "step": step, "reason": reason, "at": instant(), **extra}
        self.record.data["stopped"] = self.stopped
        self.record.save()

    def not_reached(self, step: Step) -> None:
        """A step the run didn't reach after a stop: ``not_run``, with why."""
        stopped = self.stopped or {}
        reason = f"not reached: {stopped.get('reason', 'the window stopped')}"
        if stopped.get("kind") in OWNER_STOPS:
            reason += "; the owner decides whether to continue"
            if stopped.get("kind") != STOP_HUNG:
                reason += " after a canary"
        self.record.set_step(step.name, state=NOT_RUN, reason=reason, started_at=None,
                             finished_at=instant())
        self.out(f"{step.name}: {NOT_RUN} ({reason})")

    # -- one step ------------------------------------------------------------------------------

    def run_step(self, step: Step) -> Outcome:
        if step.body is None:
            reason = f"not built yet: unit {step.unit or 'unknown'} adds this step's body"
            self.record.set_step(step.name, state=NOT_RUN, reason=reason, started_at=None,
                                 finished_at=instant())
            self.out(f"{step.name}: {NOT_RUN} ({reason})")
            return Outcome(NOT_RUN, reason)
        folder = self.record.folder / step.name
        entry = self.record.step(step.name)
        aside = move_aside(self.record.folder, step.name)
        if aside is not None:
            entry.setdefault("aside", []).append({"dir": aside, "state": entry.get("state"),
                                                  "moved_at": instant()})
        (folder / LOGS_DIR).mkdir(parents=True, exist_ok=True)
        started = time.time()
        self.current = step.name
        doc: dict[str, Any] = {
            "schema": SCHEMA, "window_id": self.record.window_id, "plan": self.plan.name,
            "step": step.name, "what": step.what, "gpu": step.gpu, "state": RUNNING,
            "reason": None, "started_at": instant(started), "finished_at": None, "lease": None,
            "guard": [], "measurements": {}, "outputs": [], "errors": [], "incident": None,
            "settle": None, "hosts": []}
        write_json(folder / STEP_FILE, doc)
        self.record.set_step(step.name, state=RUNNING, reason=None, started_at=doc["started_at"],
                             finished_at=None, incident=None)
        self.out(f"{step.name}: running")

        fd: int | None = None
        outcome = Outcome()
        ctx: StepContext | None = None
        try:
            if step.gpu:
                fd, wait = self.machine.lease.acquire(lease_purpose(self.record.window_id,
                                                                    step.name),
                                                      self.machine.lease_wait_s)
                doc["lease"] = self._lease_doc(step, wait)
                if fd is None:
                    holders = ", ".join(f"{h.get('app')} pid {h.get('pid')} "
                                        f"({h.get('purpose')})" for h in wait.foreign_holders)
                    raise WindowStop(STOP_LEASE, f"the GPU lease stayed busy for "
                                     f"{self.machine.lease_wait_s:g} s"
                                     + (f" (held by {holders})" if holders else ""),
                                     state=NOT_RUN)
            ctx = StepContext(self, step, folder, fd)
            outcome = asyncio.run(self._execute(step, ctx))
        except WindowStop as exc:
            outcome = Outcome(exc.state, exc.reason, stop=exc)
        except KeyboardInterrupt:
            outcome = Outcome(FAIL, "interrupted")
            self._finish_step(step, folder, doc, ctx, outcome, started, fd, kept=False)
            raise
        kept = False
        if fd is not None:
            if outcome.hung:
                # Never LOCK_UN under a hung host: its own reference to this OFD keeps the lease
                # held until it exits (§10.3.2), and the owner chooses (§10.4.2).
                os.close(fd)
                kept = True
            elif outcome.settle is not None and not outcome.settle.ok:
                kept = True       # a wedge: _finish_step hands the OFD to the keeper
            else:
                doc["lease"]["hold_s"] = round(self.machine.lease.release(fd), 3)
                doc["lease"]["released_at"] = instant()
        self._finish_step(step, folder, doc, ctx, outcome, started, fd, kept=kept)
        return outcome

    def _lease_doc(self, step: Step, wait: lease.WaitResult) -> dict[str, Any]:
        return {"purpose": lease_purpose(self.record.window_id, step.name), "host": LEASE_HOST,
                "outcome": wait.outcome, "wait_s": round(wait.wait_s, 3),
                "yield_s": round(wait.yield_s, 3), "attempts": wait.attempts,
                "acquired_at": wait.section.since if wait.section is not None else None,
                "foreign_holders": list(wait.foreign_holders), "hold_s": None,
                "released_at": None, "kept": None}

    async def _execute(self, step: Step, ctx: StepContext) -> Outcome:
        """The body, then its hosts stopped and, for a GPU step, VRAM settled (§10.9.5)."""
        outcome = Outcome()
        assert step.body is not None
        try:
            result = step.body(ctx)
            if inspect.isawaitable(result):
                await result
        except StepEnd as exc:
            outcome = Outcome(exc.state, exc.reason)
        except WindowStop as exc:
            outcome = Outcome(exc.state, exc.reason, stop=exc, detected_at=time.time())
        except wc.WorkerError as exc:
            outcome = Outcome(FAIL, f"{exc.code}: {exc.message}")
        except Exception as exc:  # noqa: BLE001 - a step's own failure is its record
            ctx.error("exception", f"{type(exc).__name__}: {exc}")
            ctx.log_host(f"[gpu_window] {step.name} raised:\n{traceback.format_exc()}")
            outcome = Outcome(FAIL, f"{type(exc).__name__}: {exc}")
        if outcome.detected_at is None:
            outcome.detected_at = time.time()
        outcome.hung = await ctx.stop_hosts()
        if outcome.hung and not isinstance(outcome.stop, HostHung):
            reason = (f"hung host(s) left running for the owner: {', '.join(outcome.hung)}; a "
                      "hung host is never killed (§10.4)")
            if outcome.stop is None:
                outcome.state, outcome.reason = FAIL, reason
            outcome.stop = HostHung(reason)
        if step.gpu and not outcome.hung:
            if ctx.failed_settle is not None:          # the step's own settle found a wedge
                outcome.settle = ctx.failed_settle
            else:
                before = (ctx.settle_before_mb if ctx.settle_before_mb is not None
                          else self.history.before(outcome.detected_at))
                outcome.settle = await self.settle(before_mb=before, host_mb=ctx.host_vram_mb())
        return outcome

    async def settle(self, *, before_mb: int | None, host_mb: int | None) -> inc.SettleResult:
        """§10.9.5's settle on this machine's device, its guard and its time scale."""
        settle = inc.VramSettle(self.machine.readings.device, history=self.history,
                                guard=lambda: self.card_guard.run(guard.TRIGGER_SETTLE),
                                clock=self.machine.readings.clock,
                                scale=self.machine.time_scale)
        return await settle.run(before_mb=before_mb, host_mb=host_mb)

    def _finish_step(self, step: Step, folder: Path, doc: dict[str, Any],
                     ctx: StepContext | None, outcome: Outcome, started: float,
                     fd: int | None, *, kept: bool) -> None:
        finished = time.time()
        stop = outcome.stop
        incident_id = None
        if isinstance(stop, DeviceIncident):
            incident_id = new_id("i")
            self.record.data.setdefault("incidents", []).append({
                "id": incident_id, "kind": stop.incident_kind, "step": step.name,
                "detected_at": instant(outcome.detected_at), "detail": stop.reason,
                "settle": outcome.settle.as_record() if outcome.settle is not None else None,
                "outcome": inc.OPEN})
            outcome.reason = f"device incident {incident_id} ({stop.incident_kind}): {stop.reason}"
        if outcome.settle is not None and not outcome.settle.ok:
            wedge = (f"the GPU is wedged: VRAM didn't settle after the {step.name} step "
                     f"({outcome.settle.result}); the owner must restart WSL, and the lease is "
                     "kept until then")
            if outcome.state == PASS:
                outcome.state = FAIL
            outcome.reason = f"{outcome.reason}; {wedge}" if outcome.reason else wedge
            keeper: dict[str, Any] = {"kept_by": None}
            if fd is not None:
                keeper = self._keep(fd, step)
                kept = True
            if incident_id is not None:
                self.record.incident(incident_id)["outcome"] = inc.WEDGED  # type: ignore[index]
            outcome.stop = WindowStop(STOP_WEDGED, wedge)
            self._stop(STOP_WEDGED, step.name, wedge, incident=incident_id, keeper=keeper)
        elif stop is not None and self.stopped is None:
            kind = stop.kind
            extra: dict[str, Any] = {"incident": incident_id} if incident_id else {}
            if kind == STOP_HUNG:
                extra["hosts"] = outcome.hung
            self._stop(kind, step.name, outcome.reason or stop.reason, **extra)
        if doc.get("lease") is not None and kept:
            doc["lease"]["kept"] = True
        doc.update({
            "state": outcome.state, "reason": outcome.reason, "finished_at": instant(finished),
            "duration_s": round(finished - started, 3), "incident": incident_id,
            "settle": outcome.settle.as_record() if outcome.settle is not None else None})
        if ctx is not None:
            doc.update({"guard": ctx.guards, "measurements": ctx.measurements,
                        "outputs": ctx.outputs, "errors": ctx.errors,
                        "hosts": [{"host": h.host, "device": h.client.device,
                                   "returncode": h.client.returncode, "vram_mb": h.vram_mb,
                                   "vram_peak_mb": h.vram_peak_mb}
                                  for h in ctx.hosts]})
        self._write_kernel_lines(folder, started, finished)
        write_json(folder / STEP_FILE, doc)
        self.record.set_step(step.name, state=outcome.state, reason=outcome.reason,
                             finished_at=doc["finished_at"], incident=incident_id)
        self.current = None
        self.out(f"{step.name}: {outcome.state}" + (f" ({outcome.reason})" if outcome.reason
                                                     else ""))

    def _keep(self, fd: int, step: Step) -> dict[str, Any]:
        purpose = lease_purpose(self.record.window_id, WEDGED_PURPOSE)
        if self.machine.keep_lease is None:
            return {"kept_by": "this process", "note": "no keeper: the lease ends when it exits"}
        try:
            return self.machine.keep_lease(fd, purpose)
        except Exception as exc:  # noqa: BLE001 - say so; the owner restarts WSL anyway
            return {"kept_by": None, "error": f"the keeper didn't start: {exc}"}

    def _write_kernel_lines(self, folder: Path, started: float, finished: float) -> None:
        if self._kernel is None:
            return
        try:
            if self._kernel.status == "available":
                self._kernel.pump()
            lines = evidence.read_kernel_log(self.record.folder / KERNEL_DIR, started - 1.0,
                                             finished + 1.0)
            text = "".join(f"{line}\n" for line in lines)
            if self._kernel.status != "available":
                text = f"# kernel log {self._kernel.status}\n" + text
            write_text_atomic(folder / LOGS_DIR / KERNEL_LOG, text)
        except Exception as exc:  # noqa: BLE001 - the evidence says why it is missing
            write_text_atomic(folder / LOGS_DIR / KERNEL_LOG, f"# kernel log unreadable: {exc}\n")


# ---------------------------------------------------------------------------
# run: the refusals and the start checks
# ---------------------------------------------------------------------------

def check_environment(env: Mapping[str, str], *, fake_flag: bool, today: str) -> str:
    """The refusals that need nothing but the environment (§17.1, §9.7.3); the flag's value."""
    fake_vars = sorted(k for k in env if k.startswith(FAKE_ENV_PREFIX))
    if fake_flag or fake_vars:
        why = "--fake was given" if fake_flag else f"{', '.join(fake_vars)} is set"
        raise Refused("fake_mode", f"a GPU window never runs in fake mode ({why}): it runs real "
                                   "hosts on the real card under the real lease")
    if LEASE_DIR_ENV in env:
        raise Refused("test_lease_dir", f"{LEASE_DIR_ENV} is set ({env[LEASE_DIR_ENV]!r}): a "
                                        "window runs only under the real lease; unset it")
    flag = env.get(GO_AHEAD_ENV, "")
    if not flag:
        raise Refused("no_go_ahead", f"no go-ahead: set {GO_AHEAD_ENV} to today's UTC date "
                                     f"({today}) for the owner's window")
    if not DATE_RE.match(flag):
        raise Refused("bad_go_ahead", f"{GO_AHEAD_ENV}={flag!r} isn't a UTC date (YYYYMMDD): the "
                                      "flag holds the date of the owner's go-ahead (E11)")
    if flag != today:
        raise Refused("stale_go_ahead", f"{GO_AHEAD_ENV}={flag} isn't today's UTC date "
                                        f"({today}): a go-ahead is for its own day only")
    return flag


def check_steps_day(window_id: str, flag: str, steps: Sequence[Step],
                    record: WindowRecord | None) -> None:
    """The flag must name this window (its date), except for CPU-only ``later_ok`` steps of a
    window whose go-ahead is recorded (D10)."""
    date, _ = window_key(window_id)
    if date == flag:
        return
    same_day = [s.name for s in steps if not s.later_ok]
    if same_day:
        raise Refused("wrong_window", f"the go-ahead {GO_AHEAD_ENV}={flag} doesn't name window "
                                      f"{window_id} (dated {date}); "
                                      f"{', '.join(same_day)} run only on the window's own day")
    if record is None or not record.data.get("go_ahead"):
        raise Refused("wrong_window", f"window {window_id} has no recorded go-ahead, so its "
                                      "CPU-only steps can't run on a later day")
    if window_key(window_id)[0] > flag:
        raise Refused("wrong_window", f"window {window_id} is dated after the go-ahead "
                                      f"{GO_AHEAD_ENV}={flag}")


def select_steps(plan: Plan, record: WindowRecord | None, library_root: Path, window_id: str,
                 *, from_step: str | None, only: str | None) -> list[Step]:
    """``--only``: that step; ``--from``: it and every later step; neither: every step that
    hasn't ended in this window or (except gates, which each part runs again) in the earlier
    parts it continues."""
    for name in (from_step, only):
        if name is not None and name not in plan.names():
            raise Refused("usage", f"plan {plan.name} has no step {name!r}; its steps: "
                                   f"{', '.join(plan.names())}")
    if only is not None:
        return [plan.step(only)]
    if from_step is not None:
        return list(plan.steps[plan.index(from_step):])
    done: set[str] = set()
    if record is not None:
        done = {n for n, e in record.data.get("steps", {}).items()
                if e.get("state") in DONE_STATES}
        earlier_parts = chain(library_root, record.window_id)[:-1]
    else:
        previous = previous_part(library_root, window_id)
        earlier_parts = chain(library_root, previous) if previous is not None else []
    for earlier in earlier_parts:
        data = read_json(windows_dir(library_root) / earlier / WINDOW_FILE) or {}
        done |= {n for n, e in data.get("steps", {}).items()
                 if e.get("state") in DONE_STATES and n in plan.names()
                 and not plan.step(n).gate}
    return [s for s in plan.steps if s.name not in done]


def chain(library_root: Path, window_id: str) -> list[str]:
    """The window and the parts it continues, first part first."""
    out = [window_id]
    seen = {window_id}
    while True:
        data = read_json(windows_dir(library_root) / out[0] / WINDOW_FILE) or {}
        earlier = data.get("continues")
        if not isinstance(earlier, str) or earlier in seen or not WINDOW_ID_RE.match(earlier):
            return out
        seen.add(earlier)
        out.insert(0, earlier)


def previous_part(library_root: Path, window_id: str) -> str | None:
    """For ``<date>-w<n><letter>``: the newest earlier window of plan ``w<n>``."""
    m = WINDOW_ID_RE.match(window_id)
    if not m or not m["part"]:
        return None
    earlier = [w for w in existing_windows(library_root, int(m["n"]))
               if window_key(w) < window_key(window_id)]
    return earlier[-1] if earlier else None


def start_checks(machine: Machine, window_id: str, *, gpu_steps: bool,
                 baseline: Callable[[], Any]) -> dict[str, Any]:
    """§9.7.3 items 2-4 before anything runs: the engine lock (kept for the run) and, for GPU
    steps, the real lease acquired within 60 s with the guard run while holding it. Raises
    ``Refused`` with the lock released."""
    why = machine.engine.acquire()
    if why is not None:
        raise Refused("engine_running", why)
    record: dict[str, Any] = {"engine": "no engine (the engine lock is held for the run)"}
    if not gpu_steps:
        return record
    try:
        try:
            machine.lease.start()
        except lease.LeaseError as exc:
            raise Refused("lease_problem", f"the GPU lease can't be used: {exc}") from None
        purpose = lease_purpose(window_id, START_CHECK)
        fd, wait = machine.lease.acquire(purpose, machine.lease_wait_s)
        record["lease"] = {"purpose": purpose, "outcome": wait.outcome,
                           "wait_s": round(wait.wait_s, 3),
                           "foreign_holders": list(wait.foreign_holders)}
        if fd is None:
            holders = ", ".join(f"{h.get('app')} pid {h.get('pid')} ({h.get('purpose')})"
                                for h in wait.foreign_holders) or "another holder"
            raise Refused("lease_busy", f"the GPU lease wasn't free within "
                                        f"{machine.lease_wait_s:g} s: {holders}")
        try:
            checker = guard.Guard(machine.readings, machine.scan, baseline=baseline,
                                  lease_identity=lambda: machine.lease.identity)
            check = check_card(checker, machine.readings, guard.TRIGGER_REQUESTED)
        finally:
            record["lease"]["hold_s"] = round(machine.lease.release(fd), 3)
        record["guard"] = {**check.summary(), "record": check.record}
        if not check.ok:
            raise Refused("card_busy", f"the card isn't idle: {check.reason}")
    except BaseException:
        machine.engine.release()
        raise
    return record


# ---------------------------------------------------------------------------
# report: the research note's draft
# ---------------------------------------------------------------------------

def _fmt(value: Any) -> str:
    if value is None:
        return "—"
    if isinstance(value, float):
        return f"{value:g}"
    if isinstance(value, (dict, list)):
        return "`" + json.dumps(value, ensure_ascii=False, default=str) + "`"
    return str(value).replace("|", "\\|").replace("\n", " ")


def _win_path(path: Path) -> str:
    return config.wsl_to_win(path) or str(path)


def _spike_line(window_id: str, name: str, spike: Mapping[str, Any]) -> str:
    """One spike in the note (§17.6): its verdict, its numbers and, for a blocker, the
    record's text."""
    m = spike.get("measurements") or {}
    passage = m.get("passage") or {}
    bits = [f"verdict {spike.get('verdict') or '—'}"
            + (" (provisional: p01 not judged yet)" if spike.get("provisional") else "")]
    if spike.get("not_run"):
        bits.append(f"not_run: {(spike['not_run'] or {}).get('reason')}")
    for label, value in (("CUDA", m.get("cuda_ok")), ("load s", m.get("load_s")),
                         ("first start s", m.get("first_start_s")), ("RTF", passage.get("rtf")),
                         ("WER", passage.get("wer")), ("CER", passage.get("cer")),
                         ("VRAM peak MiB", m.get("vram_peak_mb")),
                         ("RAM peak MiB", m.get("ram_load_peak_mb")),
                         ("RAM at rest MiB", m.get("ram_steady_mb"))):
        if value is not None:
            bits.append(f"{label} {_fmt(value)}")
    overrides = ", ".join(f"{o.get('name')}={o.get('value')}" for o in spike.get("overrides") or []
                          if isinstance(o, Mapping))
    if overrides:
        bits.append(f"overrides {overrides}")
    if spike.get("cache_leak_count"):
        bits.append(f"{spike['cache_leak_count']} cache leak(s)")
    blocker = spike.get("blocker") or {}
    if blocker:
        bits.append(f"blocker: {blocker.get('symptom')} (tried: "
                    f"{'; '.join(blocker.get('tried') or []) or 'nothing'}; next: "
                    f"{blocker.get('next')})")
    return f"- Spike `{name}` ({window_id}): " + "; ".join(str(b) for b in bits)


def draft_note(library_root: Path, window_ids: Sequence[str]) -> tuple[str, str]:
    """The note's Markdown and its file name, from the records of a window and its parts."""
    windows = []
    for window_id in window_ids:
        folder = windows_dir(library_root) / window_id
        data = read_json(folder / WINDOW_FILE)
        if data is None:
            raise Refused("no_window", f"no {WINDOW_FILE} in {folder}")
        windows.append((window_id, folder, data))
    first_id, _, first = windows[0]
    date, _ = window_key(first_id)
    n = int(WINDOW_ID_RE.match(first_id)["n"])  # type: ignore[index]
    iso = f"{date[:4]}-{date[4:6]}-{date[6:]}"
    name = f"{iso}-gpu-window-{n}.md"
    lines = [f"# GPU window {n}: {first.get('title') or first.get('plan')}", "",
             f"*Drafted by `tools/gpu_window.py report` at {instant()} from the window's records "
             "(SPEC §17.1). Edit it: the decisions and the owner's notes go in by hand.*", ""]

    # Summary
    counts: dict[str, int] = {}
    last_states: dict[str, str] = {}
    for _, _, data in windows:
        for step, entry in data.get("steps", {}).items():
            state = entry.get("state", PENDING)
            if state != PENDING or step not in last_states:
                last_states[step] = state
    for state in last_states.values():
        counts[state] = counts.get(state, 0) + 1
    lines += ["## Summary", ""]
    for window_id, folder, data in windows:
        ga = data.get("go_ahead") or {}
        if ga.get("reply"):
            when = ga.get("reply_at") or "time not recorded"
            reply = f"; the owner's reply, verbatim: \"{ga['reply']}\" ({when})"
        else:
            reply = "; no reply recorded"
        lines.append(f"- **{window_id}** (plan {data.get('plan')}, created "
                     f"{data.get('created_at')}): go-ahead {ga.get('env', GO_AHEAD_ENV)}="
                     f"{ga.get('value', '—')} at {ga.get('at', '—')}{reply}.")
        stopped = data.get("stopped")
        if stopped:
            lines.append(f"  - Stopped at `{stopped.get('step')}` ({stopped.get('kind')}): "
                         f"{stopped.get('reason')}")
    lines.append("- Steps: " + (", ".join(f"{counts.get(s, 0)} {s}"
                                          for s in (*STATES, RUNNING, PENDING)
                                          if counts.get(s)) or "none") + ".")
    incidents = [i for _, _, d in windows for i in d.get("incidents", [])]
    lines.append(f"- Incidents: {len(incidents)}.")
    decisions = {k: v for _, _, d in windows for k, v in (d.get("decisions") or {}).items()}
    lines += ["- Verdicts and decisions: " + ("see below." if decisions else
                                               "none recorded yet."), ""]

    # Steps
    lines += ["## Steps", "", "| Window | Step | State | Reason | Started | Finished | "
              "Lease wait (s) | Lease hold (s) |", "|---|---|---|---|---|---|---|---|"]
    for window_id, folder, data in windows:
        for step, entry in data.get("steps", {}).items():
            doc = read_json(folder / step / STEP_FILE) or {}
            held = doc.get("lease") or {}
            lines.append(f"| {window_id} | `{step}` | {entry.get('state')} | "
                         f"{_fmt(entry.get('reason'))} | {_fmt(entry.get('started_at'))} | "
                         f"{_fmt(entry.get('finished_at'))} | {_fmt(held.get('wait_s'))} | "
                         f"{_fmt(held.get('hold_s'))} |")
    lines.append("")

    # Measurements
    lines += ["## Measurements", ""]
    any_measured = False
    for window_id, folder, data in windows:
        for step in data.get("steps", {}):
            doc = read_json(folder / step / STEP_FILE) or {}
            measured = doc.get("measurements") or {}
            outputs = doc.get("outputs") or []
            if not measured and not outputs:
                continue
            any_measured = True
            lines.append(f"### {window_id} `{step}`")
            lines.append("")
            for key, value in measured.items():
                lines.append(f"- {key}: {_fmt(value)}")
            if outputs:
                clipped = sum(1 for o in outputs if o.get("clipped"))
                lines.append(f"- outputs: {len(outputs)} FLAC files, {clipped} with clipping")
            lines.append("")
    if not any_measured:
        lines += ["None recorded.", ""]

    # Decisions
    lines += ["## Decisions", ""]
    for key, value in decisions.items():
        lines.append(f"- {key}: {_fmt(value)}")
    for window_id, folder, _ in windows:
        nq = read_json(folder / "nq-probe.json")
        if nq:
            lines.append(f"- NQ placement ({window_id}, `nq-probe.json`): {nq.get('state')}, "
                         f"rule {nq.get('rule')}, placement {nq.get('placement')}"
                         + (" (provisional)" if nq.get("provisional") else ""))
        spikes = folder / "spikes"
        if spikes.is_dir():
            for path in sorted(spikes.glob("*.json")):
                lines.append(_spike_line(window_id, path.stem, read_json(path) or {}))
    if lines[-1] == "":
        lines.append("None recorded yet: NQ placement, golden tolerances, the determinism class, "
                     "capability results and spike verdicts go here.")
    lines.append("")

    # Incidents
    lines += ["## Incidents", ""]
    if incidents:
        lines += ["| Id | Kind | Step | Detected | Outcome | Settle | Detail |",
                  "|---|---|---|---|---|---|---|"]
        for item in incidents:
            settle = (item.get("settle") or {}).get("result")
            lines.append(f"| `{item.get('id')}` | {item.get('kind')} | `{item.get('step')}` | "
                         f"{item.get('detected_at')} | {item.get('outcome')} | {_fmt(settle)} | "
                         f"{_fmt(item.get('detail'))} |")
    else:
        lines.append("None.")
    lines.append("")

    # Owner time
    lines += ["## Owner time used", ""]
    owner = [t for _, _, d in windows for t in d.get("owner_time", [])]
    lines += [f"- {_fmt(t)}" for t in owner] or ["None recorded."]
    lines.append("")

    # Evidence
    lines += ["## Evidence", ""]
    for window_id, folder, data in windows:
        telemetry = folder / TELEMETRY_FILE
        count = sum(1 for _ in telemetry.open(encoding="utf-8")) if telemetry.exists() else 0
        lines.append(f"- `{_win_path(folder)}`: `{WINDOW_FILE}`, `{TELEMETRY_FILE}` ({count} "
                     f"lines), `{KERNEL_DIR}/`, and per step `<step>\\{STEP_FILE}`, its FLAC "
                     f"outputs and `<step>\\{LOGS_DIR}\\`.")
        for fixtures in (config.ENGINE_DIR / "tests" / "fixtures" / "nq" / window_id,):
            if fixtures.exists():
                lines.append(f"- NQ fixtures: `engine/tests/fixtures/nq/{window_id}/`")
    golden = config.ENGINE_DIR / "tests" / "fixtures" / "golden"
    for path in sorted(golden.glob("parity-v1*.json")) if golden.is_dir() else []:
        lines.append(f"- Golden set: `engine/tests/fixtures/golden/{path.name}`")
    lines.append("")
    return "\n".join(lines), name


def cmd_report(args: argparse.Namespace, *, library: Path,
               out: Callable[[str], None]) -> int:
    window_id = resolve_window(library, args.window, must_exist=True)
    ids = chain(library, window_id)
    text, name = draft_note(library, ids)
    target = Path(args.out) if args.out else RESEARCH_DIR / name
    if target.exists() and not args.force and target.read_text(encoding="utf-8") != text:
        draft = windows_dir(library) / window_id / NOTE_DRAFT
        write_text_atomic(draft, text)
        out(f"{target} exists and was left as it is; the fresh draft is {draft} "
            "(--force overwrites the note)")
        return EXIT_OK
    write_text_atomic(target, text)
    out(f"drafted {target} from {', '.join(ids)}")
    return EXIT_OK


# ---------------------------------------------------------------------------
# run
# ---------------------------------------------------------------------------

def cmd_run(args: argparse.Namespace, argv: Sequence[str], *, env: Mapping[str, str],
            now: datetime, library: Path, home: Path, machine_factory: MachineFactory,
            plans: Mapping[str, Plan], out: Callable[[str], None]) -> int:
    today = utc_date(now)
    flag = check_environment(env, fake_flag=args.fake, today=today)
    window_id = resolve_window(library, args.window, must_exist=LAST_RE.match(args.window)
                               is not None)
    folder = windows_dir(library) / window_id
    record = WindowRecord.load(folder) if (folder / WINDOW_FILE).is_file() else None
    plan_name = args.plan or (record.data.get("plan") if record is not None else None)
    if plan_name is None:
        raise Refused("usage", f"window {window_id} is new: give --plan "
                               f"({'|'.join(sorted(plans))})")
    if plan_name not in plans:
        raise Refused("usage", f"no plan {plan_name!r}; plans: {', '.join(sorted(plans))}")
    plan = plans[plan_name]
    if record is not None and record.data.get("plan") != plan.name:
        raise Refused("plan_mismatch", f"window {window_id} runs plan {record.data.get('plan')}, "
                                       f"not {plan.name}")
    if int(WINDOW_ID_RE.match(window_id)["n"]) != plan.number:  # type: ignore[index]
        raise Refused("plan_mismatch", f"window {window_id} is a w"
                                       f"{WINDOW_ID_RE.match(window_id)['n']} window, "  # type: ignore[index]
                                       f"not plan {plan.name}'s")
    if args.from_step and args.only:
        raise Refused("usage", "give --from or --only, not both")
    if args.reply_at is not None and (not args.reply or lease.parse_instant(args.reply_at)
                                      is None):
        raise Refused("usage", "--reply-at needs --reply and a UTC instant "
                               "(YYYY-MM-DDTHH:MM:SS.mmmZ)")
    steps = select_steps(plan, record, library, window_id, from_step=args.from_step,
                         only=args.only)
    if not steps:
        out(f"window {window_id}: every step has ended; nothing to run (use --from or --only to "
            "run a step again)")
        return EXIT_OK
    check_steps_day(window_id, flag, steps, record)

    canary: Step | None = None
    stopped = (record.data.get("stopped") if record is not None else None) or {}
    gpu_steps = any(s.gpu and s.body is not None for s in steps)   # something will use the card
    if gpu_steps:
        selected = {s.name for s in steps}
        for gate in (s for s in plan.steps if s.gate and s.name not in selected):
            state = record.state(gate.name) if record is not None else PENDING
            if state != PASS:
                raise Refused("gate_not_passed", f"window {window_id}'s {gate.name} step "
                                                 f"hasn't passed ({state}): GPU steps run only "
                                                 "after it, in this window")
    if stopped.get("kind") in OWNER_STOPS and gpu_steps:
        if not args.continue_after_incident:
            raise Refused("window_stopped", f"window {window_id} stopped at "
                                            f"{stopped.get('step')} ({stopped.get('kind')}): "
                                            f"{stopped.get('reason')}. GPU steps wait for the "
                                            "owner: --continue-after-incident runs the canary "
                                            "first")
        if plan.canary is None or plan.canary.body is None:
            raise Refused("no_canary", f"plan {plan.name} has no canary yet, so GPU steps can't "
                                       "continue after an incident")
        canary = plan.canary
        gpu_steps = True

    machine = machine_factory(home, library)

    def baseline() -> Any:
        found = find_baseline(library, record)
        return found if found is not None or machine.baseline is None else machine.baseline()

    checks = start_checks(machine, window_id, gpu_steps=gpu_steps, baseline=baseline)
    try:
        if record is None:
            record = WindowRecord.create(folder, window_id, plan,
                                         continues=previous_part(library, window_id))
        if not record.data.get("go_ahead"):
            record.data["go_ahead"] = {"env": GO_AHEAD_ENV, "value": flag, "at": instant(),
                                       "reply": None, "reply_at": None}
        if args.reply:
            record.data["go_ahead"].update({
                "reply": args.reply,
                "reply_at": lease.parse_instant(args.reply_at) if args.reply_at else instant()})
        runner = WindowRunner(machine, plan, record, library_root=library, out=out)
        runner.options["sysmem_fallback"] = getattr(args, "sysmem_fallback", None)
        entry = runner.begin(argv, go_ahead=flag, gpu=gpu_steps)
        entry["start_checks"] = checks
        record.save()
        try:
            code = runner.run(steps, canary=canary)
        finally:
            runner.finish()
    finally:
        machine.engine.release()
    summary = ", ".join(f"{s.name} {record.state(s.name)}" for s in steps)
    out(f"window {window_id}: {summary}; records in {folder}")
    return code


# ---------------------------------------------------------------------------
# machine-baseline (§17.2): read-only, redacted, no CUDA
# ---------------------------------------------------------------------------
#
# Each check is a ``Probe``: one read-only command with the title the note shows, run by a shell.
# ``RealShell`` runs PowerShell and Windows programs through WSL interop, and Linux programs and
# files in WSL, each with a timeout (SIGTERM, then abandoned, never killed: §3.3); T0 tests give a
# shell that answers from fixtures. No probe writes, downloads, takes the GPU lease or creates a
# CUDA context: ``nvidia-smi`` reads the driver through NVML and ``nvcc --version`` only prints.
# Every command, output and reason goes through §5.4.4's redaction filter before it is kept. A
# probe that can't run, or exits non-zero, is ``not_measurable`` with the reason (PLAN §6 Rule 3),
# and the baseline goes on.

BASELINE_SCHEMA: Final = 1
BASELINE_KIND: Final = "machine-baseline"
MEASURED: Final = "measured"
PS_TIMEOUT_S: Final = 60.0
EVENTS_TIMEOUT_S: Final = 180.0        # 180 days of two event logs can take a while to read
EXEC_TIMEOUT_S: Final = 30.0
EVENT_DAYS: Final = 180
EVENTS_LISTED: Final = 200             # the newest display-driver events, one line each
WSL_SMI: Final = "/usr/lib/wsl/lib/nvidia-smi"
CUDA_PINNED: Final = "cuda-12.8"       # M0-PLAN (unit machine-baseline): record whether it exists
GPU_QUERY_FIELDS: Final = ("name,driver_version,memory.total,memory.used,utilization.gpu,"
                           "temperature.gpu,power.draw,clocks.sm,clocks.mem")
MEMINFO_KEYS: Final = ("MemTotal", "MemAvailable", "SwapTotal")
_PROGRAM_FALLBACKS: Final = {   # the Windows PATH may not be appended to WSL's; uv may not be on it
    "wsl.exe": "/mnt/c/Windows/System32/wsl.exe",
    "nvidia-smi.exe": gpu.WINDOWS_NVIDIA_SMI,
    "uv": "~/.local/bin/uv",
}
_WINDOWS_CWD: Final = "/mnt/c"   # Windows programs started from a Linux folder complain about UNC
# First in every PowerShell probe: UTF-8 output, since event messages may hold any character.
_PS_PRELUDE: Final = "try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8 } catch { }\n"
SYSMEM_COMMAND: Final = ("(no command reads it) The owner reads NVIDIA Control Panel, Manage 3D "
                         "settings, \"CUDA - Sysmem Fallback Policy\", globally and for any "
                         "program entry. It is never provoked.")
SYSMEM_UNREPORTED: Final = ("no command reads it, and the owner's reading wasn't given "
                            "(machine-baseline --sysmem-fallback TEXT)")
SYSMEM_VALUES: Final = ("prefer_no_fallback", "prefer_fallback", "driver_default")

PS_OS: Final = r"""$o = Get-CimInstance Win32_OperatingSystem
$cv = Get-ItemProperty -LiteralPath 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion'
'Caption                : ' + $o.Caption
'Version                : ' + $o.Version
'BuildNumber            : ' + $o.BuildNumber + '.' + $cv.UBR
'DisplayVersion         : ' + $cv.DisplayVersion
'OSArchitecture         : ' + $o.OSArchitecture
'LastBootUpTime (UTC)   : ' + $o.LastBootUpTime.ToUniversalTime().ToString('s')
'TotalVisibleMemorySize : ' + $o.TotalVisibleMemorySize + ' KiB'
'FreePhysicalMemory     : ' + $o.FreePhysicalMemory + ' KiB'"""

PS_WSLCONFIG: Final = r"""$p = Join-Path $env:USERPROFILE '.wslconfig'
if (Test-Path -LiteralPath $p) {
    '# ' + $p
    Get-Content -LiteralPath $p -Raw
} else {
    '(no file at ' + $p + ': WSL''s defaults apply)'
}"""

PS_DISPLAY_EVENTS: Final = r"""$since = (Get-Date).AddDays(-__DAYS__)
$all = @()
foreach ($p in @('nvlddmkm', 'Display')) {
    try {
        $all += @(Get-WinEvent -FilterHashtable @{ LogName = 'System'; ProviderName = $p; StartTime = $since } -ErrorAction Stop)
    } catch {
        if ($_.FullyQualifiedErrorId -notlike 'NoMatchingEventsFound*') { 'provider ' + $p + ': ' + $_.Exception.Message }
    }
}
$all = @($all | Sort-Object TimeCreated -Descending)
'{0} events from providers nvlddmkm and Display in the System log since {1}' -f $all.Count, $since.ToUniversalTime().ToString('yyyy-MM-dd')
$all | Group-Object ProviderName, Id | Sort-Object Count -Descending | ForEach-Object { '  {0,6} x {1}' -f $_.Count, $_.Name }
$all | Select-Object -First __LISTED__ | ForEach-Object {
    $e = $_
    $m = ''
    if ($e.Message) { $m = ($e.Message -split '\r?\n')[0] }
    elseif ($e.Properties) { $m = (@($e.Properties | ForEach-Object { [string]$_.Value }) -join ' / ') -replace '\s+', ' ' }
    if (-not $m) { $m = '(no message text)' }
    if ($m.Length -gt 200) { $m = $m.Substring(0, 200) + '...' }
    '{0}Z  {1,-9} {2,5}  {3,-11} {4}' -f $e.TimeCreated.ToUniversalTime().ToString('s'), $e.ProviderName, $e.Id, $e.LevelDisplayName, $m
}
if ($all.Count -gt __LISTED__) { '(+{0} older events not listed)' -f ($all.Count - __LISTED__) }"""

PS_LIVE_KERNEL_EVENTS: Final = r"""$since = (Get-Date).AddDays(-__DAYS__)
$ev = @()
try {
    $ev = @(Get-WinEvent -FilterHashtable @{ LogName = 'Application'; ProviderName = 'Windows Error Reporting'; StartTime = $since } -ErrorAction Stop | Where-Object { $_.Message -match 'LiveKernelEvent' })
} catch {
    if ($_.FullyQualifiedErrorId -notlike 'NoMatchingEventsFound*') { throw }
}
$rows = @(foreach ($e in $ev) {
    $code = '?'
    if ($e.Message -match 'P1:\s*(\S+)') { $code = $Matches[1] }
    [pscustomobject]@{ Time = $e.TimeCreated.ToUniversalTime(); Code = $code; Id = $e.Id }
})
'{0} LiveKernelEvent entries from Windows Error Reporting in the Application log since {1}' -f $rows.Count, $since.ToUniversalTime().ToString('yyyy-MM-dd')
$rows | Group-Object Code | Sort-Object Count -Descending | ForEach-Object {
    $times = @($_.Group | ForEach-Object { $_.Time } | Sort-Object)
    '  P1 {0,-8} {1,6} x  first {2}Z  last {3}Z' -f $_.Name, $_.Count, $times[0].ToString('s'), $times[-1].ToString('s')
}
$rows | Sort-Object Time -Descending | Select-Object -First __LISTED__ | ForEach-Object {
    '{0}Z  event {1}  P1 {2}' -f $_.Time.ToString('s'), $_.Id, $_.Code
}
if ($rows.Count -gt __LISTED__) { '(+{0} older entries not listed)' -f ($rows.Count - __LISTED__) }"""

PS_LIVE_KERNEL_REPORTS: Final = r"""$d = 'C:\Windows\LiveKernelReports'
if (-not (Test-Path -LiteralPath $d)) {
    'no folder ' + $d
} else {
    $errs = @()
    $files = @(Get-ChildItem -LiteralPath $d -Recurse -File -Force -ErrorAction SilentlyContinue -ErrorVariable errs)
    '{0} files under {1}' -f $files.Count, $d
    $files | Sort-Object LastWriteTime -Descending | ForEach-Object {
        '{0}Z  {1,15} bytes  {2}' -f $_.LastWriteTime.ToUniversalTime().ToString('s'), $_.Length, $_.FullName.Substring($d.Length + 1)
    }
    foreach ($e in $errs) { 'unreadable: ' + $e.TargetObject + ' (' + $e.Exception.Message + ')' }
}"""

PS_DISK_C: Final = r"""$c = Get-CimInstance Win32_LogicalDisk -Filter "DeviceID='C:'"
'C: free {0:N1} GiB of {1:N1} GiB ({2} of {3} bytes)' -f ($c.FreeSpace / 1GB), ($c.Size / 1GB), $c.FreeSpace, $c.Size"""

PS_WSL_DISK: Final = r"""$k = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Lxss'
$default = (Get-ItemProperty -LiteralPath $k).DefaultDistribution
foreach ($s in @(Get-ChildItem -LiteralPath $k)) {
    $p = Get-ItemProperty -LiteralPath $s.PSPath
    if (-not $p.DistributionName) { continue }
    $mark = ''
    if ($s.PSChildName -eq $default) { $mark += ' (default)' }
    if ($p.DistributionName -eq '__DISTRO__') { $mark += ' (this distro)' }
    'DistributionName: ' + $p.DistributionName + $mark
    '  BasePath: ' + $p.BasePath
    '  Version:  ' + $p.Version
    $base = ([string]$p.BasePath) -replace '^\\\\\?\\', ''
    $disks = @()
    if ($base) { $disks = @(Get-ChildItem -LiteralPath $base -Filter '*.vhdx' -File -ErrorAction SilentlyContinue) }
    if ($disks.Count -eq 0) { '  no .vhdx file in BasePath' }
    foreach ($v in $disks) { '  {0}: {1} bytes ({2:N1} GiB)' -f $v.Name, $v.Length, ($v.Length / 1GB) }
}"""

PS_PORTS: Final = r"""$names = @{}
foreach ($p in Get-Process) { $names[[int]$p.Id] = $p.ProcessName }
'{0,-40} {1,6} {2,8}  {3}' -f 'LocalAddress', 'Port', 'PID', 'Process'
Get-NetTCPConnection -State Listen | Sort-Object LocalPort, LocalAddress | ForEach-Object {
    '{0,-40} {1,6} {2,8}  {3}' -f $_.LocalAddress, $_.LocalPort, $_.OwningProcess, $names[[int]$_.OwningProcess]
}"""


class ProbeError(Exception):
    """A check that couldn't be measured: its entry is ``not_measurable`` with this reason."""


@dataclass(frozen=True)
class ProbeOutput:
    text: str
    exit_code: int | None = None   # None: not a program (a file, a listing, a PowerShell script)


@dataclass(frozen=True)
class Probe:
    """One read-only check. ``id`` keys the fixtures; ``kind`` says how ``arg`` runs:
    ``powershell`` (a script), ``exec`` (an argv), ``read`` (a file), ``list`` (a folder) or
    ``kmsg`` (open ``/dev/kmsg`` and read one record). ``digest`` turns the raw output into what
    the command the note shows (``show``) prints. ``absent``: for an ``exec`` probe whose program
    not being there is itself the answer, the output to keep then."""

    id: str
    title: str
    kind: str
    arg: Any
    show: str | None = None
    timeout_s: float = EXEC_TIMEOUT_S
    digest: Callable[[ProbeOutput], ProbeOutput] | None = None
    absent: str | None = None

    @property
    def command(self) -> str:
        if self.show is not None:
            return self.show
        if self.kind == "exec":
            return " ".join(self.arg)
        if self.kind == "read":
            return f"cat {self.arg}"
        if self.kind == "list":
            return f"ls {self.arg}"
        return str(self.arg)

    @property
    def lang(self) -> str:
        return "powershell" if self.kind == "powershell" else "sh"


@dataclass(frozen=True)
class BaselineSection:
    key: str
    title: str
    spec: str                      # what §17.2's table asks for
    probes: tuple[Probe, ...]


def _ps_probe(probe_id: str, title: str, script: str, timeout_s: float = PS_TIMEOUT_S) -> Probe:
    return Probe(probe_id, title, "powershell", script, timeout_s=timeout_s)


def _meminfo_digest(out: ProbeOutput) -> ProbeOutput:
    keep = [ln for ln in out.text.splitlines() if ln.split(":", 1)[0].strip() in MEMINFO_KEYS]
    if not keep:
        raise ProbeError("/proc/meminfo has none of " + ", ".join(MEMINFO_KEYS))
    return ProbeOutput("\n".join(keep), out.exit_code)


def _cpu_digest(out: ProbeOutput) -> ProbeOutput:
    for ln in out.text.splitlines():
        if ln.startswith("model name"):
            return ProbeOutput(ln, out.exit_code)
    raise ProbeError("/proc/cpuinfo has no 'model name' line")


def _dmesg_digest(out: ProbeOutput) -> ProbeOutput:
    """Whether ``dmesg`` is readable is the measurement, so a failure is an answer too."""
    if out.exit_code == 0:
        n = sum(1 for ln in out.text.splitlines() if ln.strip())
        return ProbeOutput(f"readable: exit code 0, {n} lines (the log itself isn't kept here)")
    first = next((ln.strip() for ln in out.text.splitlines() if ln.strip()), "no message")
    return ProbeOutput(f"not readable: exit code {out.exit_code}: {first}")


def _gb(n: Any) -> str:
    try:
        return f"{int(n) / 1e9:.2f} GB"
    except (TypeError, ValueError):
        return "? GB"


def manifest_summary(text: str) -> str:
    """The summary of the model cache's ``MANIFEST.json`` (as ``setup/download_models.py``
    writes it): when it was updated, and each model's status, pinned revision, files and size."""
    try:
        doc = json.loads(text)
    except ValueError as exc:
        raise ProbeError(f"MANIFEST.json isn't valid JSON: {exc}") from None
    models = doc.get("models") if isinstance(doc, dict) else None
    if not isinstance(models, dict):
        raise ProbeError("MANIFEST.json has no models table")
    recs = {name: (m if isinstance(m, dict) else {}) for name, m in models.items()}
    total = sum(int(m["bytes"]) for m in recs.values() if str(m.get("bytes", "")).isdigit())
    verified = sum(1 for m in recs.values() if m.get("status") == "verified")
    files = doc.get("files")
    lines = [f"updated {doc.get('updated', '?')}: {len(recs)} models, {verified} verified, "
             f"{total / 1e9:.1f} GB in all; "
             f"{len(files) if isinstance(files, dict) else 0} file records"]
    for name in sorted(recs):
        m = recs[name]
        line = (f"  {name:<28} {str(m.get('status', '?')):<9} {m.get('repo', '?')}@"
                f"{str(m.get('revision', ''))[:8]}  {m.get('files', '?')} files  "
                f"{_gb(m.get('bytes'))}  verified {m.get('verified', '-')}")
        if m.get("error"):
            line += f"  error: {m['error']}"
        lines.append(line)
    return "\n".join(lines)


def _manifest_digest(out: ProbeOutput) -> ProbeOutput:
    return ProbeOutput(manifest_summary(out.text), out.exit_code)


def nvcc_probe(toolkit: str) -> Probe:
    nvcc = f"/usr/local/{toolkit}/bin/nvcc"
    return Probe(f"toolkits.nvcc.{toolkit}", f"{toolkit}: nvcc --version", "exec",
                 (nvcc, "--version"),
                 absent=f"no compiler: {nvcc} doesn't exist (this toolkit has no nvcc)")


def baseline_sections(models_dir: Path, *, distro: str = "") -> tuple[BaselineSection, ...]:
    """§17.2's table, row by row and in its order: each row's read-only probes."""
    distro = distro if re.fullmatch(r"[A-Za-z0-9._-]+", distro or "") else ""
    days, listed = str(EVENT_DAYS), str(EVENTS_LISTED)
    smi = "nvidia-smi.exe"
    manifest = models_dir / "MANIFEST.json"
    return (
        BaselineSection(
            "windows", "Windows build, WSL version, `.wslconfig`",
            "`Get-CimInstance Win32_OperatingSystem`; `wsl.exe --version`; read "
            "`%USERPROFILE%\\.wslconfig`",
            (_ps_probe("windows.os", "Get-CimInstance Win32_OperatingSystem", PS_OS),
             Probe("windows.wsl_version", "wsl.exe --version", "exec", ("wsl.exe", "--version")),
             _ps_probe("windows.wslconfig", "%USERPROFILE%\\.wslconfig", PS_WSLCONFIG))),
        BaselineSection(
            "gpu", "GPU and driver",
            f"`nvidia-smi.exe -q`; `nvidia-smi.exe --query-gpu={GPU_QUERY_FIELDS} --format=csv`",
            (Probe("gpu.smi_q", "nvidia-smi.exe -q", "exec", (smi, "-q")),
             Probe("gpu.smi_query", "nvidia-smi.exe --query-gpu", "exec",
                   (smi, f"--query-gpu={GPU_QUERY_FIELDS}", "--format=csv")))),
        BaselineSection(
            "display_events", "Display-driver events",
            "`Get-WinEvent` on the System log for providers `nvlddmkm` and `Display` (TDR 4101 "
            f"and others), and Application `LiveKernelEvent` entries, for {days} days",
            (_ps_probe("events.display", "Get-WinEvent: System log, nvlddmkm and Display",
                       PS_DISPLAY_EVENTS.replace("__DAYS__", days).replace("__LISTED__", listed),
                       EVENTS_TIMEOUT_S),
             _ps_probe("events.live_kernel", "Get-WinEvent: Application log, LiveKernelEvent",
                       PS_LIVE_KERNEL_EVENTS.replace("__DAYS__", days).replace("__LISTED__",
                                                                               listed),
                       EVENTS_TIMEOUT_S))),
        BaselineSection(
            "live_kernel_reports", "Live kernel reports",
            "the names, dates and sizes in `C:\\Windows\\LiveKernelReports`",
            (_ps_probe("lkr.list", "C:\\Windows\\LiveKernelReports", PS_LIVE_KERNEL_REPORTS),)),
        BaselineSection(
            "disk", "Disk",
            "C:'s free space; the WSL disk's path (the distro's `BasePath` under "
            "`HKCU:\\Software\\Microsoft\\Windows\\CurrentVersion\\Lxss`) and the size of its "
            "`ext4.vhdx`",
            (_ps_probe("disk.c", "C: free space", PS_DISK_C),
             _ps_probe("disk.wsl", "The WSL disks: BasePath and .vhdx size",
                       PS_WSL_DISK.replace("__DISTRO__", distro)))),
        BaselineSection(
            "ports", "Ports",
            "`Get-NetTCPConnection -State Listen`; `ss -ltn` in WSL (listing only, §1.7.2)",
            (_ps_probe("ports.windows", "Get-NetTCPConnection -State Listen", PS_PORTS),
             Probe("ports.wsl", "ss -ltn", "exec", ("ss", "-ltn")))),
        BaselineSection(
            "sysmem_fallback", "CUDA sysmem fallback policy",
            "no command reads it: the owner reads NVIDIA Control Panel, Manage 3D settings, "
            "\"CUDA - Sysmem Fallback Policy\", globally and for any program entry. Recorded as "
            "reported, or `not_measurable` (PLAN §6 Rule 3). Never provoked",
            ()),
        BaselineSection(
            "wsl", "WSL",
            "`uname -a`; `/etc/os-release`; `nproc`; `/proc/meminfo` (MemTotal, MemAvailable, "
            "SwapTotal); CPU model",
            (Probe("wsl.uname", "uname -a", "exec", ("uname", "-a")),
             Probe("wsl.os_release", "/etc/os-release", "read", "/etc/os-release"),
             Probe("wsl.nproc", "nproc", "exec", ("nproc",)),
             Probe("wsl.meminfo", "/proc/meminfo", "read", "/proc/meminfo",
                   show="grep -E '^(MemTotal|MemAvailable|SwapTotal):' /proc/meminfo",
                   digest=_meminfo_digest),
             Probe("wsl.cpu", "CPU model", "read", "/proc/cpuinfo",
                   show="grep -m1 '^model name' /proc/cpuinfo", digest=_cpu_digest))),
        BaselineSection(
            "gpu_wsl", "GPU from WSL",
            f"`{WSL_SMI} --query-gpu=memory.total,memory.used --format=csv`",
            (Probe("gpu_wsl.smi", "WSL nvidia-smi --query-gpu", "exec",
                   (WSL_SMI, "--query-gpu=memory.total,memory.used", "--format=csv")),)),
        BaselineSection(
            "toolkits", "Toolkits", "`ls /usr/local` for `cuda-*`; `nvcc --version` of each",
            (Probe("toolkits.ls", "ls /usr/local", "list", "/usr/local"),)),
        BaselineSection(
            "tools", "Tools", "`ffmpeg -version`; `uv --version`",
            (Probe("tools.ffmpeg", "ffmpeg -version", "exec", ("ffmpeg", "-version")),
             Probe("tools.uv", "uv --version", "exec", ("uv", "--version")))),
        BaselineSection(
            "kernel_log", "Kernel log",
            "whether `dmesg` and `/dev/kmsg` are readable, and `/proc/sys/kernel/dmesg_restrict`",
            (Probe("kernel.dmesg", "dmesg: readable?", "exec", ("dmesg",),
                   show="dmesg   # kept: the exit code and the line count, not the log",
                   digest=_dmesg_digest),
             Probe("kernel.kmsg", "/dev/kmsg: readable?", "kmsg", "/dev/kmsg",
                   show="open /dev/kmsg read-only and non-blocking; read one record"),
             Probe("kernel.dmesg_restrict", "/proc/sys/kernel/dmesg_restrict", "read",
                   "/proc/sys/kernel/dmesg_restrict"))),
        BaselineSection(
            "model_cache", "Model cache",
            "the summary of `<models>/MANIFEST.json`, read; nothing is downloaded",
            (Probe("models.manifest", "MANIFEST.json", "read", str(manifest),
                   show=f"read {manifest} (summary)", digest=_manifest_digest),)),
    )


def sysmem_value(reported: str | None) -> str | None:
    """The global setting as the version record's token (§10.10.5), from the owner's words: the
    first clause names it ("Prefer No Sysmem Fallback; python.exe: Driver Default")."""
    if not reported or not reported.strip():
        return None
    if reported.strip() in SYSMEM_VALUES:
        return reported.strip()
    first = re.split(r"[;,\n]", reported.strip(), maxsplit=1)[0].lower()
    if re.search(r"prefer\s+no", first):
        return "prefer_no_fallback"
    if re.search(r"prefer\s+(sysmem|fallback)", first):
        return "prefer_fallback"
    if "default" in first:
        return "driver_default"
    return None


def _sysmem_entry(reported: str | None) -> dict[str, Any]:
    entry: dict[str, Any] = {
        "id": "sysmem_fallback", "title": "NVIDIA Control Panel: CUDA - Sysmem Fallback Policy",
        "command": SYSMEM_COMMAND, "lang": "text", "state": NOT_MEASURABLE, "output": None,
        "exit_code": None, "reason": SYSMEM_UNREPORTED}
    if reported and reported.strip():
        value = sysmem_value(reported)
        entry.update(state=MEASURED, reason=None, output=(
            f"as reported by the owner: {redact.redact_text(reported.strip())}\n"
            f"global setting: {value or 'not recognised (kept as reported)'}"))
    return entry


def run_probe(shell: Any, probe: Probe) -> dict[str, Any]:
    """Run one probe and keep its redacted command and output, or why it's ``not_measurable``."""
    entry: dict[str, Any] = {"id": probe.id, "title": redact.redact_text(probe.title),
                             "command": redact.redact_text(probe.command), "lang": probe.lang,
                             "state": MEASURED, "output": None, "exit_code": None,
                             "reason": None}
    try:
        out = shell.run(probe)
        if probe.digest is not None:
            out = probe.digest(out)
    except ProbeError as exc:
        entry.update(state=NOT_MEASURABLE, reason=redact.redact_text(str(exc)))
        return entry
    except Exception as exc:  # noqa: BLE001 - one probe never stops the baseline
        entry.update(state=NOT_MEASURABLE,
                     reason=redact.redact_text(f"{type(exc).__name__}: {exc}"))
        return entry
    entry["output"] = redact.redact_text(out.text)
    entry["exit_code"] = out.exit_code
    if out.exit_code not in (None, 0):
        first = next((ln.strip() for ln in out.text.splitlines() if ln.strip()), "no output")
        entry.update(state=NOT_MEASURABLE,
                     reason=redact.redact_text(f"exit code {out.exit_code}: {first}"))
    return entry


def _toolkits(shell: Any, entries: list[dict[str, Any]]) -> list[str]:
    """``nvcc --version`` of each ``cuda-*`` toolkit the listing found (appended to ``entries``),
    and the section's facts, including whether the pinned toolkit is there."""
    listing = entries[0]
    if listing["state"] != MEASURED:
        return [f"`/usr/local/{CUDA_PINNED}`: not_measurable (the listing failed)"]
    names = [n.strip() for n in (listing["output"] or "").splitlines()
             if n.strip().startswith("cuda-")]
    for name in names:
        entries.append(run_probe(shell, nvcc_probe(name)))
    return [f"`cuda-*` toolkits in /usr/local: {', '.join(names) if names else 'none'}",
            f"`/usr/local/{CUDA_PINNED}`: {'present' if CUDA_PINNED in names else 'absent'}"]


def collect_baseline(shell: Any, *, models_dir: Path, sysmem_fallback: str | None = None,
                     now: datetime | None = None, distro: str | None = None) -> dict[str, Any]:
    """Every §17.2 check, in the table's order, as a JSON-able record (schema 1). Window 1's
    preflight calls this again for same-day facts; ``render_baseline`` makes the note."""
    when = now or datetime.now(timezone.utc)
    distro = os.environ.get("WSL_DISTRO_NAME", "") if distro is None else distro
    sections = []
    for sec in baseline_sections(models_dir, distro=distro):
        facts: list[str] = []
        if sec.key == "sysmem_fallback":
            entries = [_sysmem_entry(sysmem_fallback)]
        else:
            entries = [run_probe(shell, p) for p in sec.probes]
        if sec.key == "toolkits":
            facts = _toolkits(shell, entries)
        sections.append({"key": sec.key, "title": sec.title, "spec": sec.spec, "facts": facts,
                         "entries": entries})
    every = [e for s in sections for e in s["entries"]]
    reported = sysmem_fallback.strip() if sysmem_fallback and sysmem_fallback.strip() else None
    return {
        "schema": BASELINE_SCHEMA, "kind": BASELINE_KIND,
        "measured_at": instant(when.timestamp()),
        "date": when.astimezone(timezone.utc).strftime("%Y-%m-%d"),
        "models_dir": str(models_dir),
        "sysmem_fallback": {
            "reported": redact.redact_text(reported) if reported else None,
            "value": (sysmem_value(reported) if reported else NOT_MEASURABLE)},
        "counts": {"checks": len(every),
                   "measured": sum(1 for e in every if e["state"] == MEASURED),
                   "not_measurable": sum(1 for e in every if e["state"] == NOT_MEASURABLE)},
        "sections": sections,
    }


def _fenced(text: str, lang: str) -> list[str]:
    """A fenced block longer than any backtick run inside it, so no output can break out."""
    body = text.rstrip("\n") if text.strip() else "(no output)"
    fence = "`" * max(3, max((len(m) for m in re.findall(r"`+", body)), default=0) + 1)
    return [fence + lang, body, fence]


def _section_result(sec: Mapping[str, Any]) -> str:
    entries = sec["entries"]
    bad = [e for e in entries if e["state"] != MEASURED]
    if sec["key"] == "sysmem_fallback":
        return _fmt("as reported by the owner" if not bad
                    else f"`not_measurable`: {entries[0]['reason']}")
    if not bad:
        text = f"measured ({len(entries)} of {len(entries)})"
    else:
        text = (f"{len(entries) - len(bad)} of {len(entries)} measured; `not_measurable`: "
                + ", ".join(e["title"] for e in bad))
    if sec["facts"]:
        text += "; " + "; ".join(sec["facts"])
    return _fmt(text)


def render_baseline(doc: Mapping[str, Any]) -> str:
    """The research note ``docs/research/<YYYY-MM-DD>-machine-baseline.md`` (§17.2, PLAN §5.4):
    a summary table, then every section with each command and its redacted raw output."""
    c = doc["counts"]
    lines = [f"# Machine baseline, {doc['date']}", "",
             "Read-only checks of this machine (SPEC §17.2, PLAN §5.4), made by "
             "`tools/gpu_window.py machine-baseline`: no CUDA context, no GPU lease, and nothing "
             "downloaded, installed or changed. Each check keeps its command and its raw output, "
             "through the redaction filter (SPEC §5.4.4). A check that couldn't run is "
             "`not_measurable`, with the reason (PLAN §6 Rule 3).", "",
             f"- Measured at {doc['measured_at']} (UTC).",
             f"- {c['checks']} checks: {c['measured']} measured, {c['not_measurable']} "
             "`not_measurable`.",
             f"- Model cache: `{doc['models_dir']}`.", "",
             "## Summary", "", "| # | Check | Result |", "|---|---|---|"]
    for i, sec in enumerate(doc["sections"], 1):
        lines.append(f"| {i} | {sec['title']} | {_section_result(sec)} |")
    for i, sec in enumerate(doc["sections"], 1):
        lines += ["", f"## {i}. {sec['title']}", "", f"§17.2 asks for: {sec['spec']}.", ""]
        if sec["facts"]:
            lines += [f"- {fact}" for fact in sec["facts"]] + [""]
        for e in sec["entries"]:
            lines += [f"### {e['title']}", ""] + _fenced(e["command"], e["lang"]) + [""]
            if e["state"] == NOT_MEASURABLE:
                lines += [f"**not_measurable**: {e['reason']}", ""]
            if e["output"] is not None:
                lines += ["Output:" if e["state"] == MEASURED else "Output, as it was:", ""]
                lines += _fenced(e["output"], "text") + [""]
    return "\n".join(lines).rstrip("\n") + "\n"


def baseline_note_name(date: str) -> str:
    return f"{date}-machine-baseline.md"


def decode_output(data: bytes) -> str:
    """A program's output as text: UTF-16LE when it looks like it (``wsl.exe`` writes UTF-16LE to
    a pipe), else UTF-8; Windows line ends become ``\\n``."""
    if data.startswith(b"\xff\xfe"):
        text = data[2:].decode("utf-16-le", "replace")
    elif len(data) >= 2 and data.count(b"\x00") * 3 >= len(data):
        text = data.decode("utf-16-le", "replace")
    else:
        text = data.decode("utf-8", "replace")
    return text.replace("\x00", "").replace("\r\n", "\n").replace("\r", "\n")


def resolve_program(name: str) -> str | None:
    """A program's path: as given when it has a ``/``, else on ``PATH``, else a known place."""
    if "/" in name:
        path = Path(os.path.expanduser(name))
        return str(path) if path.is_file() else None
    found = shutil.which(name)
    if found:
        return found
    fallback = _PROGRAM_FALLBACKS.get(name)
    if fallback and Path(os.path.expanduser(fallback)).is_file():
        return str(Path(os.path.expanduser(fallback)))
    return None


def kmsg_readable(path: str = evidence.KMSG_PATH) -> str:
    """Whether ``/dev/kmsg`` can be read: open it read-only and non-blocking, read one record."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC)
    except OSError as exc:
        return f"not readable: cannot open {path}: {exc.strerror or exc}"
    try:
        try:
            data = os.read(fd, 8192)
        except BlockingIOError:
            return f"readable: {path} opened read-only; no record was waiting"
        except OSError as exc:
            if exc.errno == errno.EPIPE:   # the oldest record was overwritten: still readable
                return f"readable: {path} opened read-only (the ring buffer had wrapped)"
            return f"not readable: reading {path}: {exc.strerror or exc}"
        return f"readable: {path} opened read-only; one record read ({len(data)} bytes, not kept)"
    finally:
        os.close(fd)


class RealShell:
    """Runs a probe on this machine. ``run`` and ``powershell`` stand in for
    ``helpers.run_helper`` and ``interop.run_powershell`` (looked up at call time)."""

    def __init__(self, env: Mapping[str, str] | None = None, *,
                 run: Callable[..., helpers.HelperResult] | None = None,
                 powershell: Callable[[str, float], str] | None = None) -> None:
        self.env = dict(env) if env is not None else None
        self._run = run
        self._powershell = powershell

    def run(self, probe: Probe) -> ProbeOutput:
        if probe.kind == "powershell":
            return self._ps(probe)
        if probe.kind == "exec":
            return self._exec(probe)
        if probe.kind == "read":
            try:
                return ProbeOutput(Path(probe.arg).read_text(encoding="utf-8", errors="replace"))
            except FileNotFoundError:
                raise ProbeError(f"{probe.arg} doesn't exist") from None
            except OSError as exc:
                raise ProbeError(f"cannot read {probe.arg}: {exc.strerror or exc}") from None
        if probe.kind == "list":
            try:
                return ProbeOutput("\n".join(sorted(os.listdir(probe.arg))))
            except OSError as exc:
                raise ProbeError(f"cannot list {probe.arg}: {exc.strerror or exc}") from None
        if probe.kind == "kmsg":
            return ProbeOutput(kmsg_readable(probe.arg))
        raise ProbeError(f"unknown probe kind {probe.kind!r}")

    def _ps(self, probe: Probe) -> ProbeOutput:
        from voxpop_engine import interop

        run = self._powershell or interop.run_powershell
        try:
            text = run(_PS_PRELUDE + probe.arg, probe.timeout_s)
        except interop.InteropError as exc:
            raise ProbeError(str(exc)) from exc
        return ProbeOutput(text.replace("\r\n", "\n"))

    def _exec(self, probe: Probe) -> ProbeOutput:
        argv = list(probe.arg)
        exe = resolve_program(argv[0])
        if exe is None and probe.absent is not None:
            return ProbeOutput(probe.absent)
        if exe is None:
            raise ProbeError(f"{argv[0]} doesn't exist" if "/" in argv[0]
                             else f"{argv[0]} isn't installed here (not on PATH)")
        cwd = (_WINDOWS_CWD if exe.lower().endswith(".exe") and Path(_WINDOWS_CWD).is_dir()
               else None)
        run = self._run or helpers.run_helper
        try:
            res = run([exe, *argv[1:]], timeout=probe.timeout_s, env=self.env, cwd=cwd,
                      name=Path(exe).name)
        except helpers.HelperError as exc:
            raise ProbeError(str(exc)) from exc
        text = decode_output(res.stdout)
        if res.returncode != 0:
            err = decode_output(res.stderr).strip()
            if err:
                text = f"{text.rstrip()}\n{err}" if text.strip() else err
        return ProbeOutput(text, res.returncode)


def real_shell(env: Mapping[str, str], paths: config.Paths) -> RealShell:
    """The real machine's shell. Its programs get the tool environment (§3.4: the cache variables
    and the identity marks). Credential variables (§5.4.5) are registered with the redaction
    filter and kept out of it. Building it runs nothing."""
    from voxpop_engine import credentials, hostenv, interop

    clean: dict[str, str] = {}
    for name, value in env.items():
        if credentials.is_credential_name(name):
            redact.register_secret(value)
        else:
            clean[name] = value
    tool_env = hostenv.tool_env(paths, engine_environ=clean)
    interop.set_tool_env(tool_env)
    return RealShell(tool_env)


BaselineShellFactory = Callable[[Mapping[str, str], config.Paths], Any]


def cmd_machine_baseline(args: argparse.Namespace, *, env: Mapping[str, str], now: datetime,
                         home: Path, library: Path, shell_factory: BaselineShellFactory,
                         out: Callable[[str], None]) -> int:
    models = Path(os.path.expanduser(args.models or env.get("VOXPOP_MODELS")
                                     or str(home / "models")))
    date = now.astimezone(timezone.utc).strftime("%Y-%m-%d")
    target = Path(args.out) if args.out else RESEARCH_DIR / baseline_note_name(date)
    if target.exists() and not args.force:
        raise Refused("note_exists", f"{target} exists and was left as it is (--force "
                                     "overwrites it; --out writes elsewhere)")
    paths = config.Paths(app_home=home, library_root=library, models_root=models)
    doc = collect_baseline(shell_factory(env, paths), models_dir=models,
                           sysmem_fallback=args.sysmem_fallback, now=now)
    write_text_atomic(target, render_baseline(doc))
    if args.json:
        write_json(Path(args.json), doc)
    c = doc["counts"]
    out(f"wrote {target}: {len(doc['sections'])} sections, {c['checks']} checks, "
        f"{c['measured']} measured, {c['not_measurable']} not_measurable")
    return EXIT_OK


# ---------------------------------------------------------------------------
# kit-check (§17.3): the owner kit and its kit.json
# ---------------------------------------------------------------------------
#
# The owner records ``r01`` (the reference) and the human-read set ``g01``-``g10`` and ``p01``
# from the fixed texts, as ``<library>/Lab/m0-owner-kit/<key>.wav`` or ``.flac``. ``kit-check``
# measures each file (container, sample format, rate, channels, duration, peak, the silence at
# each end) and writes ``kit.json`` (schema 1) with each file's SHA-256, its script text and the
# owner's confirmation: read verbatim (``--verbatim``), or the corrected label (``--label``). A
# confirmation is kept while the file's SHA-256 and script stay the same, so re-running needs no
# flags; a re-recorded file must be confirmed again. The kit is accepted when no file has a
# defect. ``r01`` is used as recorded with its silence trimmed to at most 0.3 s at each end: its
# record carries that span (``trim``). Exit codes: 0 accepted, 1 defects, 2 refused or bad usage.

KIT_REL: Final = ("Lab", "m0-owner-kit")
KIT_FILE: Final = "kit.json"
KIT_SCHEMA: Final = 1
KIT_KIND: Final = "m0-owner-kit"
TEXTS_FILE: Final = config.REPO_DIR / "engine" / "tests" / "fixtures" / "golden" / "texts-v1.json"
KIT_EXTENSIONS: Final = (".wav", ".flac")
KIT_CONTAINERS: Final = ("WAV", "WAVEX", "FLAC")
KIT_SUBTYPES: Final = {"PCM_16": 16, "PCM_24": 24}
OTHER_BIT_DEPTHS: Final = {"PCM_S8": 8, "PCM_U8": 8, "PCM_32": 32, "FLOAT": 32, "DOUBLE": 64}
KIT_MIN_RATE_HZ: Final = 44100
KIT_MAX_PEAK_DBFS: Final = -1.0        # peaks must be below this
KIT_TRIM_KEEP_S: Final = 0.3           # r01: at most this much silence kept at each end
KIT_PACE_WPS: Final = (1.2, 4.5)       # a plausible reading pace (words a second of sound)
REFERENCE_KEY: Final = "r01"
_WORD_RE: Final = re.compile(r"[^\W\d_]+(?:['\u2019-][^\W\d_]+)*")

# Defects: each stops the kit being accepted.
KD_MISSING: Final = "missing"
KD_AMBIGUOUS: Final = "ambiguous"
KD_FORMAT: Final = "format"
KD_UNREADABLE: Final = "unreadable"
KD_BIT_DEPTH: Final = "bit_depth"
KD_RATE: Final = "sample_rate"
KD_CHANNELS: Final = "channels"
KD_PEAK: Final = "peak"
KD_SILENT: Final = "silent"
KD_UNCONFIRMED: Final = "unconfirmed"
# Warnings: reported, never blocking.
KW_STEREO: Final = "stereo"
KW_IGNORED: Final = "ignored_file"
KW_PACE: Final = "pace"


def kit_dir(library_root: Path) -> Path:
    return library_root.joinpath(*KIT_REL)


def load_texts(path: Path = TEXTS_FILE) -> dict[str, Any]:
    """The fixed texts (§17.3): ``{"schema": 1, "version", "texts": [{"key", "text", ...}]}``."""
    doc = json.loads(Path(path).read_text(encoding="utf-8"))
    if (not isinstance(doc, dict) or doc.get("schema") != 1
            or not isinstance(doc.get("texts"), list)):
        raise ValueError(f"{path}: not a schema-1 texts file")
    return doc


def text_map(doc: Mapping[str, Any]) -> dict[str, str]:
    """``key -> text``, in the file's order."""
    return {t["key"]: t["text"] for t in doc["texts"]}


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def count_words(text: str) -> int:
    return len(_WORD_RE.findall(text))


def _kit_candidates(folder: Path, keys: Sequence[str]) -> tuple[dict[str, list[Path]], list[Path]]:
    """The folder's files by key (names compare case-insensitively), and every other file."""
    by_key: dict[str, list[Path]] = {}
    others: list[Path] = []
    for path in sorted(folder.iterdir()):
        if not path.is_file() or path.name.startswith(".") or path.name.startswith(KIT_FILE):
            continue
        stem = path.name.rsplit(".", 1)[0].lower() if "." in path.name else path.name.lower()
        (by_key.setdefault(stem, []) if stem in keys else others).append(path)
    return by_key, others


def check_kit(folder: Path, texts: Mapping[str, str], *, verbatim: Sequence[str] = (),
              labels: Mapping[str, str] | None = None,
              previous: Mapping[str, Any] | None = None,
              texts_info: Mapping[str, Any] | None = None,
              now: datetime | None = None) -> dict[str, Any]:
    """Measure the kit in ``folder`` against ``texts`` (``key -> script``) and return
    ``kit.json``'s record. ``verbatim`` and ``labels`` are the owner's confirmations given now;
    ``previous`` is the last ``kit.json``, whose confirmations carry over for unchanged files."""
    labels = dict(labels or {})
    at = instant((now or datetime.now(timezone.utc)).timestamp())
    prev_files: Mapping[str, Any] = {}
    if (previous and previous.get("schema") == KIT_SCHEMA
            and isinstance(previous.get("files"), dict)):
        prev_files = previous["files"]
    by_key, others = _kit_candidates(folder, list(texts))
    defects: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    files: dict[str, dict[str, Any]] = {}

    for key, script in texts.items():
        rec: dict[str, Any] = {"key": key, "file": None, "script": script, "defects": []}
        files[key] = rec

        def defect(code: str, message: str, rec: dict[str, Any] = rec, key: str = key) -> None:
            rec["defects"].append(code)
            defects.append({"key": key, "code": code, "message": message})

        def warn(code: str, message: str, key: str = key) -> None:
            warnings.append({"key": key, "code": code, "message": message})

        found = by_key.get(key, [])
        lossless = [p for p in found if p.suffix.lower() in KIT_EXTENSIONS]
        lossy = [p for p in found if p.suffix.lower() not in KIT_EXTENSIONS]
        if not lossless:
            if lossy:
                defect(KD_FORMAT, f"{lossy[0].name} isn't WAV or FLAC: export the take as "
                                  f"lossless {key}.wav or {key}.flac")
            else:
                defect(KD_MISSING, f"no {key}.wav or {key}.flac in the kit folder")
            continue
        for path in lossy:
            warn(KW_IGNORED, f"{path.name} is ignored: {lossless[0].name} is the kit's file")
        if len(lossless) > 1:
            defect(KD_AMBIGUOUS, f"{' and '.join(p.name for p in lossless)} are both there: "
                                 "keep one")
            continue
        path = lossless[0]
        rec["file"] = path.name
        try:
            info = sf.info(str(path))
        except Exception as exc:  # noqa: BLE001 - soundfile's errors for anything it can't parse
            defect(KD_UNREADABLE, f"{path.name} can't be read as audio: {exc}")
            continue
        rec.update(sha256=file_sha256(path), bytes=path.stat().st_size, container=info.format,
                   subtype=info.subtype,
                   bit_depth=KIT_SUBTYPES.get(info.subtype, OTHER_BIT_DEPTHS.get(info.subtype)),
                   rate_hz=int(info.samplerate), channels=int(info.channels),
                   mixed_down=int(info.channels) == 2, frames=int(info.frames))
        if info.format not in KIT_CONTAINERS:
            defect(KD_FORMAT, f"{path.name} holds {info.format} audio, not WAV or FLAC")
        if info.subtype not in KIT_SUBTYPES:
            if info.subtype in OTHER_BIT_DEPTHS:
                defect(KD_BIT_DEPTH, f"{path.name} is {info.subtype_info or info.subtype}: the "
                                     "kit needs 16- or 24-bit PCM")
            else:
                defect(KD_FORMAT, f"{path.name} is {info.subtype_info or info.subtype}, not "
                                  "lossless 16- or 24-bit PCM")
        if info.samplerate < KIT_MIN_RATE_HZ:
            defect(KD_RATE, f"{path.name} is {info.samplerate} Hz: the kit needs 44.1 kHz or more")
        if info.channels > 2:
            defect(KD_CHANNELS, f"{path.name} has {info.channels} channels: record mono (stereo "
                                "is mixed down)")
        elif info.channels == 2:
            warn(KW_STEREO, f"{path.name} is stereo: it is mixed down to mono")

        try:
            data, rate = audio.read_audio(path)
        except (ValueError, OSError, RuntimeError) as exc:
            defect(KD_UNREADABLE, f"{path.name} can't be decoded: {exc}")
            continue
        if not np.isfinite(data).all():
            defect(KD_UNREADABLE, f"{path.name} holds non-finite samples")
            continue
        qc = audio.analyze(data, rate)
        peak = audio.peak_dbfs(data)
        duration = data.shape[0] / rate
        rec.update(duration_s=round(duration, 3), peak_dbfs=round(peak, 2),
                   rms_dbfs=qc["rms_dbfs"], lead_silence_s=qc["lead_silence_s"],
                   tail_silence_s=qc["tail_silence_s"])
        silent = data.shape[0] == 0 or peak < audio.SILENT_PEAK_DBFS
        if silent:
            defect(KD_SILENT, f"{path.name} has no sound (peak {peak:.1f} dBFS)")
        elif peak >= KIT_MAX_PEAK_DBFS:
            defect(KD_PEAK, f"{path.name} peaks at {peak:.2f} dBFS: the kit needs peaks below "
                            "-1 dBFS (record a little quieter, with no limiter or other "
                            "processing)")
        if key == REFERENCE_KEY and not silent:
            start = max(0.0, qc["lead_silence_s"] - KIT_TRIM_KEEP_S)
            end = duration - max(0.0, qc["tail_silence_s"] - KIT_TRIM_KEEP_S)
            rec["trim"] = {"start_s": round(start, 3), "end_s": round(end, 3),
                           "keep_silence_s": KIT_TRIM_KEEP_S}

        prev = prev_files.get(key)
        conf: dict[str, Any] | None = None
        if key in labels:
            conf = {"verbatim": False, "label": labels[key], "confirmed_at": at}
        elif key in verbatim:
            conf = {"verbatim": True, "label": None, "confirmed_at": at}
        elif (isinstance(prev, dict) and prev.get("sha256") == rec["sha256"]
              and prev.get("script") == script
              and (prev.get("verbatim") is True or prev.get("label"))):
            conf = {"verbatim": prev.get("verbatim") is True, "label": prev.get("label") or None,
                    "confirmed_at": prev.get("confirmed_at")}
        if conf is None:
            rec.update(verbatim=None, label=None, transcript=None, confirmed_at=None)
            defect(KD_UNCONFIRMED, f"{path.name} isn't confirmed: give --verbatim {key} if it "
                                   f"was read as written, or --label '{key}=<what was read>'")
        else:
            rec.update(conf, transcript=conf["label"] or script)

        voiced = duration - qc["lead_silence_s"] - qc["tail_silence_s"]
        words = count_words(rec.get("transcript") or script)
        if not silent and voiced > 0 and words:
            pace = words / voiced
            rec["words_per_s"] = round(pace, 2)
            if not KIT_PACE_WPS[0] <= pace <= KIT_PACE_WPS[1]:
                warn(KW_PACE, f"{path.name}: {words} words in {voiced:.1f} s of sound "
                              f"({pace:.1f} words/s): is it the right text?")

    for path in others:
        warnings.append({"key": None, "code": KW_IGNORED,
                         "message": f"{path.name} isn't one of the kit's files and is ignored"})
    return {
        "schema": KIT_SCHEMA, "kind": KIT_KIND, "checked_at": at,
        "folder": str(folder), "folder_windows": config.wsl_to_win(folder),
        "texts": dict(texts_info or {}),
        "requirements": {"containers": ["WAV", "FLAC"], "bit_depths": [16, 24],
                         "min_rate_hz": KIT_MIN_RATE_HZ, "channels": "mono (stereo is mixed down)",
                         "peak_below_dbfs": KIT_MAX_PEAK_DBFS,
                         "reference_trim_keep_s": KIT_TRIM_KEEP_S},
        "accepted": not defects,
        "defects": defects,
        "warnings": warnings,
        "files": files,
    }


def kit_lines(doc: Mapping[str, Any]) -> list[str]:
    """``kit-check``'s report: a line per file, then each defect and warning, then the verdict."""
    lines = [f"owner kit: {doc.get('folder_windows') or doc['folder']}"]
    for key, rec in doc["files"].items():
        if "duration_s" not in rec:
            lines.append(f"  {key}  {rec.get('file') or '-':<10} "
                         f"{', '.join(rec['defects']) or 'ok'}")
            continue
        conf = ("verbatim" if rec.get("verbatim") else "label" if rec.get("label")
                else "unconfirmed")
        layout = {1: "mono", 2: "stereo"}.get(rec["channels"], f"{rec['channels']}ch")
        lines.append(
            f"  {key}  {rec['file']:<10} {rec['duration_s']:7.1f} s  {rec['rate_hz']:>6} Hz  "
            f"{rec.get('bit_depth') or '?':>2}-bit {rec['subtype']:<7} {layout:<6}  peak "
            f"{rec['peak_dbfs']:6.1f} dBFS  {conf:<11}  {', '.join(rec['defects']) or 'ok'}")
    lines += [f"  defect {d['key']} {d['code']}: {d['message']}" for d in doc["defects"]]
    lines += [f"  warning {w['key'] or '-'} {w['code']}: {w['message']}" for w in doc["warnings"]]
    if doc["accepted"]:
        lines.append(f"kit accepted: {len(doc['files'])} files")
    else:
        keys = {d["key"] for d in doc["defects"]}
        lines.append(f"kit not accepted: {len(doc['defects'])} defects in {len(keys)} of "
                     f"{len(doc['files'])} files")
    return lines


def _verbatim_keys(value: str | None, keys: Sequence[str],
                   labelled: Mapping[str, str]) -> list[str]:
    if not value or not value.strip():
        return []
    if value.strip().lower() == "all":
        return [k for k in keys if k not in labelled]
    chosen = [k.strip().lower() for k in value.split(",") if k.strip()]
    unknown = [k for k in chosen if k not in keys]
    if unknown:
        raise Refused("usage", f"--verbatim: no kit file {', '.join(unknown)} (the keys: "
                               f"{', '.join(keys)}, or all)")
    both = [k for k in chosen if k in labelled]
    if both:
        raise Refused("usage", f"{', '.join(both)}: give --verbatim or --label, not both")
    return chosen


def _labels(values: Sequence[str], keys: Sequence[str]) -> dict[str, str]:
    labels: dict[str, str] = {}
    for item in values:
        key, sep, text = item.partition("=")
        key = key.strip().lower()
        if not sep or not text.strip():
            raise Refused("usage", f"--label {item!r}: give KEY=TEXT, the words actually read")
        if key not in keys:
            raise Refused("usage", f"--label: no kit file {key} (the keys: {', '.join(keys)})")
        labels[key] = text.strip()
    return labels


def cmd_kit_check(args: argparse.Namespace, *, library: Path, now: datetime,
                  out: Callable[[str], None]) -> int:
    folder = kit_dir(library)
    texts_doc = load_texts(TEXTS_FILE)
    texts = text_map(texts_doc)
    keys = list(texts)
    labels = _labels(args.label or [], keys)
    verbatim = _verbatim_keys(args.verbatim, keys, labels)
    if not folder.is_dir():
        raise Refused("no_kit", f"there's no owner kit at {_win_path(folder)}: record "
                                f"{', '.join(keys)} there first (SPEC §17.3)")
    try:
        texts_rel = TEXTS_FILE.relative_to(config.REPO_DIR).as_posix()
    except ValueError:
        texts_rel = str(TEXTS_FILE)
    texts_info = {"file": texts_rel, "version": texts_doc.get("version"),
                  "sha256": file_sha256(TEXTS_FILE)}
    doc = check_kit(folder, texts, verbatim=verbatim, labels=labels,
                    previous=read_json(folder / KIT_FILE), texts_info=texts_info, now=now)
    write_json(folder / KIT_FILE, doc)
    for line in kit_lines(doc):
        out(line)
    out(f"wrote {_win_path(folder / KIT_FILE)}")
    return EXIT_OK if doc["accepted"] else EXIT_FAILED


# ---------------------------------------------------------------------------
# Window 1's steps (§17.4; M0-PLAN D12, D13)
# ---------------------------------------------------------------------------
#
# The bodies of plan w1, attached in ``RUN_PLANS`` (``PLANS`` keeps the declared plans). Each
# step keeps its detailed records as JSON files in its own folder (``renders.json``,
# ``judges.json``, ``planted.json``...) and only short figures in ``measurements``, which the
# report prints. A step reads what earlier steps wrote, in this window or the parts it continues
# (``step_folder``), so ``--only`` and continuation windows work. Window-level results:
# ``window.json`` (``kit``, ``idle_baseline``, ``decisions``, ``owner_time``, ``closed``),
# ``nq-probe-data.json`` (``probe_rules.nq_decision``'s documented shape, rewritten after
# ``golden_b``, ``known_bad``, ``nq_gpu`` and ``nq_cpu``) and ``judge-m0.json`` (the M0 judge's
# transcripts of every golden render, for the metrics computed after the window).
#
# D13: without an accepted owner kit the parity steps use the model's built-in conditionals (no
# ``voice.prepare``); the golden set is ``parity-v1-builtin``; H isn't run; ``parity_smoke`` also
# renders ``r01-builtin`` (r01's text on the built-in voice) for window 2. D12: the idle baseline
# goes to window.json and, through the engine's own database code while ``run`` holds the engine
# lock, to the setting ``gpu.idle_baseline``; ``wrap_up`` copies ``nq-probe.json``'s placement
# into window.json once ``tools/nq_probe.py decide`` has written it.

W1_EN: Final = "chatterbox-en"
W1_V2: Final = "chatterbox-mtl-v2"
W1_V2_PARAMS: Final = {"language_id": "en"}
NQ_LARGE: Final = "faster-whisper-large-v3"
NQ_TURBO: Final = "faster-whisper-large-v3-turbo"
GPU_FP16: Final = "gpu_fp16"
CPU_INT8: Final = "cpu_int8"
TTS_LANGUAGE: Final = "en-GB"                   # texts-v1's language (chatterbox-en speaks en)
ASR_LANGUAGE: Final = "en"
GOLDEN_ITEMS: Final = tuple(f"g{i:02d}" for i in range(1, 11))
GOLDEN_ATTEMPTS: Final = (1, 2, 3)
GOLDEN_REPEATS: Final = ("g05", "g08")          # §15.10: rendered again in process 1, all seeds
CAPABILITY_ITEMS: Final = ("g03", "g05", "g07", "g09", "g10")
CAPABILITY_CONTROLS: Final = {"exaggeration": (0.25, 0.5, 0.9), "cfg_weight": (0.2, 0.35, 0.6)}
CAPABILITY_LEVELS: Final = ("low", "default", "high")
CAPABILITY_ATTEMPTS: Final = (1, 2)
SAFE_TEXT: Final = "p01"
SAFE_STARTS: Final = (1, 6)                     # p01 from its start, and from its sixth sentence
SAFE_NOMINALS: Final = (200, 350, 500)
SAFE_ATTEMPTS: Final = (1, 2, 3)
SAFE_LIMIT: Final = 350                         # §17.7: parity's limit stays 350
SAFE_NOT_RUN: Final = {1000: "above the 1,000-token ceiling of about 40 s (§17.7)",
                       2000: "above the 1,000-token ceiling of about 40 s (§17.7)"}
STABILITY_ITEMS: Final = ("g01", "g03", "g05", "g07", "g09")   # "5 files twice": first seeds
STABILITY_FILES: Final = 5
IDLE_SAMPLES: Final = 120
IDLE_FIELDS: Final = ("used_mb", "util_pct", "mem_util_pct", "temp_c", "power_w", "sm_mhz",
                      "mem_mhz", "wsl_used_mb")
MEMORY_BACK_MB: Final = 256                     # wrap_up: Windows memory within this of idle
REFERENCE_KEY_SEED: Final = "reference/r01"     # r01-builtin's seed key (D13)
KIT_MODE: Final = "kit"
BUILTIN_MODE: Final = "builtin"
GOLDEN_SET: Final = {KIT_MODE: "parity-v1", BUILTIN_MODE: "parity-v1-builtin"}
PREFLIGHT_ENVS: Final = ("chatterbox", "nq")
ENVCHECK_TIMEOUT_S: Final = 1800.0              # a full check re-hashes the env's weights
VOXPOP_MODULES: Final = ("voxpop_engine", "voxpop_engine.gpu_worker", "voxpop_engine.nq_worker",
                         "voxpop_engine.server_shim")
RENDERS_FILE: Final = "renders.json"
JUDGES_FILE: Final = "judges.json"
PLANTED_FILE: Final = "planted.json"
UNDER_LOAD_FILE: Final = "under-load.json"
SAMPLES_FILE: Final = "samples.jsonl"
PROBE_DATA_FILE: Final = "nq-probe-data.json"
PROBE_FILE: Final = "nq-probe.json"
M0_JUDGE_FILE: Final = "judge-m0.json"

# §17.4's planted defects (K). "Snapped": moved to the centre of the quietest 20 ms frame within
# ±150 ms. Fades and crossfades are linear.
K_KINDS: Final = ("truncate_tail", "insert_gap", "drop_span", "repeat_span")
K_SPAN_KINDS: Final = ("drop_span", "repeat_span")
K_SPAN_MIN_S: Final = 3.0                       # drop_span and repeat_span: renders of 3 s or more
K_FRAME_S: Final = 0.020
K_SNAP_S: Final = 0.150
K_TRUNCATE_AT: Final = 0.70
K_FADE_S: Final = 0.050
K_GAP_AT: Final = 0.5
K_GAP_S: Final = 3.00
K_DROP_AT: Final = 0.4
K_DROP_S: Final = 0.8
K_REPEAT_AT: Final = 0.3
K_REPEAT_S: Final = 1.2
K_XFADE_S: Final = 0.010


# -- the planted defects ------------------------------------------------------------------------

class PlantError(ValueError):
    """A defect can't be planted in this audio (empty, not finite, or too short for the edit)."""


def _energy(x: np.ndarray) -> np.ndarray:
    return np.sum(np.square(x), axis=1) if x.ndim == 2 else np.square(x)


def snap_point(samples: Any, rate: int, at_s: float) -> int:
    """§17.4's snap: the sample at the centre of the quietest 20 ms frame lying within ±150 ms of
    ``at_s``. Frames slide one sample at a time and stay inside the audio; a tie goes to the frame
    nearest ``at_s``, then the earlier one. Pure: the same input gives the same point."""
    x = np.asarray(samples, dtype=np.float64)
    n = int(x.shape[0])
    frame = max(1, int(round(K_FRAME_S * rate)))
    reach = int(round(K_SNAP_S * rate))
    target = min(max(int(round(at_s * rate)), 0), n)
    lo, hi = max(0, target - reach), min(n, target + reach)
    if hi - lo < frame:
        return target
    csum = np.concatenate(([0.0], np.cumsum(_energy(x[lo:hi]))))
    starts = np.arange(0, hi - lo - frame + 1)
    energies = csum[starts + frame] - csum[starts]
    centres = lo + starts + frame // 2
    best = np.lexsort((centres, np.abs(centres - target), energies))[0]
    return int(centres[best])


def _ramp_down(n: int, ndim: int) -> np.ndarray:
    ramp = np.linspace(1.0, 0.0, n)
    return ramp[:, None] if ndim == 2 else ramp


def _join(x: np.ndarray, left_end: int, right_start: int, xfade: int) -> np.ndarray:
    """``x[:left_end]`` then ``x[right_start:]``, with a linear crossfade of ``xfade`` samples
    centred on the join, so the result is exactly ``left_end - right_start`` samples longer."""
    n = int(x.shape[0])
    if xfade <= 0:
        return np.concatenate((x[:left_end], x[right_start:]))
    half = xfade // 2
    a0, b0 = left_end - half, right_start - half
    if min(a0, b0) < 0 or max(a0, b0) + xfade > n:
        raise PlantError("the join is too near an end of the audio for its crossfade")
    down = _ramp_down(xfade, x.ndim)
    mixed = x[a0:a0 + xfade] * down + x[b0:b0 + xfade] * (1.0 - down)
    return np.concatenate((x[:a0], mixed, x[b0 + xfade:]))


def plant_defect(samples: Any, rate: int, kind: str) -> tuple[np.ndarray, dict[str, Any]]:
    """One of §17.4's planted defects, made deterministically from a render of duration d:

    - ``truncate_tail``: keep [0, 0.70·d], snapped, with a 50 ms linear fade-out;
    - ``insert_gap``: 3.00 s of digital silence inserted at 0.5·d, snapped;
    - ``drop_span``: [0.4·d, 0.4·d + 0.8 s] removed, both ends snapped, 10 ms crossfade;
    - ``repeat_span``: [0.3·d, 0.3·d + 1.2 s], snapped, repeated straight after itself, with a
      10 ms crossfade at the join.

    Returns the defective audio (float64, the source's channels) and where the defect is: sample
    indices of the source (``at``, ``end``), ``length`` (samples removed, inserted or repeated)
    and the same in seconds."""
    x = np.asarray(samples, dtype=np.float64)
    if x.ndim not in (1, 2) or x.shape[0] == 0 or not np.isfinite(x).all():
        raise PlantError("the source audio is empty or has samples that aren't finite")
    if kind not in K_KINDS:
        raise PlantError(f"unknown defect {kind!r}; the kinds are {', '.join(K_KINDS)}")
    rate = int(rate)
    n = int(x.shape[0])
    d = n / rate
    if kind in K_SPAN_KINDS and d < K_SPAN_MIN_S:
        raise PlantError(f"{kind} is made only for renders of {K_SPAN_MIN_S:g} s or more, not "
                         f"{d:.2f} s (§17.4)")
    xfade = int(round(K_XFADE_S * rate))
    info: dict[str, Any] = {"kind": kind, "rate": rate, "source_frames": n}
    if kind == "truncate_tail":
        target = K_TRUNCATE_AT * d
        cut = snap_point(x, rate, target)
        fade = min(cut, int(round(K_FADE_S * rate)))
        out = x[:cut].copy()
        if fade:
            out[cut - fade:] *= _ramp_down(fade, x.ndim)
        info.update(target_s=target, at=cut, length=n - cut, fade=fade)
    elif kind == "insert_gap":
        target = K_GAP_AT * d
        at = snap_point(x, rate, target)
        gap = int(round(K_GAP_S * rate))
        out = np.concatenate((x[:at], np.zeros((gap, *x.shape[1:])), x[at:]))
        info.update(target_s=target, at=at, length=gap)
    else:
        start_at, span = (K_DROP_AT, K_DROP_S) if kind == "drop_span" else (K_REPEAT_AT, K_REPEAT_S)
        target = start_at * d
        a = snap_point(x, rate, target)
        b = snap_point(x, rate, target + span)
        if b - a <= xfade:
            raise PlantError(f"the {kind} span is too short in a {d:.2f} s render")
        out = _join(x, a, b, xfade) if kind == "drop_span" else _join(x, b, a, xfade)
        info.update(target_s=target, at=a, end=b, length=b - a, crossfade=xfade)
    if out.shape[0] == 0:
        raise PlantError(f"{kind} leaves no audio in a {d:.2f} s render")
    info.update(target_s=round(float(info["target_s"]), 6), at_s=round(info["at"] / rate, 6),
                len_s=round(info["length"] / rate, 6), frames=int(out.shape[0]),
                duration_s=round(out.shape[0] / rate, 6))
    if "end" in info:
        info["end_s"] = round(info["end"] / rate, 6)
    for name in ("fade", "crossfade"):
        if name in info:
            info[f"{name}_s"] = round(info[name] / rate, 6)
    return out, info


def write_audio(path: Path, samples: np.ndarray, rate: int) -> None:
    """A derived file (the K set) as 24-bit FLAC at the source's rate, written whole then renamed.
    libsndfile's FLAC encoder adds no time stamp, so the same samples give the same bytes."""
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_name(f"{path.name}.{secrets.token_hex(4)}.part")
    try:
        sf.write(str(part), np.clip(samples, -1.0, 1.0), int(rate), format="FLAC",
                 subtype="PCM_24")
        os.replace(part, path)
    finally:
        if part.exists():
            part.unlink()


def plant_file(source: Path, dest: Path, kind: str) -> dict[str, Any]:
    """Plant ``kind`` in the audio file ``source`` and write ``dest``; returns ``planted``."""
    data, rate = sf.read(str(source), dtype="float64", always_2d=True)
    out, info = plant_defect(data if data.shape[1] > 1 else data[:, 0], int(rate), kind)
    write_audio(dest, out, int(rate))
    return info


# -- shared helpers -------------------------------------------------------------------------------

def _rules() -> Any:
    """``tools/probe_rules.py``, by path, under the name the other tools and tests use."""
    name = "vp_tool_probe_rules"
    module = sys.modules.get(name)
    if module is None:
        spec = importlib.util.spec_from_file_location(name, _TOOLS / "probe_rules.py")
        assert spec and spec.loader
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
    return module


def _texts() -> dict[str, str]:
    return text_map(load_texts())


def _parts(ctx: StepContext) -> list[str]:
    """This window and the parts it continues, newest first."""
    return list(reversed(chain(ctx.runner.library_root, ctx.window_id)))


def step_folder(ctx: StepContext, step: str) -> Path | None:
    """The newest folder of ``step`` that ran to an end (pass, fail or not_measurable), in this
    window or the parts it continues; the running step's own folder for itself."""
    if step == ctx.step.name:
        return ctx.dir
    base = windows_dir(ctx.runner.library_root)
    for window_id in _parts(ctx):
        folder = base / window_id / step
        doc = read_json(folder / STEP_FILE)
        if doc is not None and doc.get("state") in DONE_STATES:
            return folder
    return None


def step_record(ctx: StepContext, step: str, name: str) -> tuple[Path | None, dict[str, Any]]:
    folder = step_folder(ctx, step)
    return folder, ((read_json(folder / name) or {}) if folder is not None else {})


def _rel(ctx: StepContext, path: Path) -> str:
    """A path inside the windows folder as ``<window id>/<step>/<file>``."""
    try:
        return path.relative_to(windows_dir(ctx.runner.library_root)).as_posix()
    except ValueError:
        return str(path)


def _decide(ctx: StepContext, key: str, value: Any) -> None:
    ctx.window.data.setdefault("decisions", {})[key] = value
    ctx.window.save()


def kit_info(ctx: StepContext) -> dict[str, Any]:
    """The kit as this window's preflight (or an earlier part's) recorded it; D13's built-in
    conditionals when none did."""
    base = windows_dir(ctx.runner.library_root)
    for window_id in _parts(ctx):
        data = (ctx.window.data if window_id == ctx.window_id
                else read_json(base / window_id / WINDOW_FILE) or {})
        kit = data.get("kit")
        if isinstance(kit, dict) and kit.get("mode") in (KIT_MODE, BUILTIN_MODE):
            return kit
    return {"mode": BUILTIN_MODE, "reason": "no preflight recorded the kit (D13)", "files": {}}


def device_used(ctx: StepContext) -> float | None:
    """WSL's device-wide memory used (MiB), also noted for the settle's history; None when it
    can't be read."""
    reading = ctx.runner.history.note(ctx.machine.readings.device.read())
    return None if isinstance(reading, gpu.Unreadable) else float(reading["used_mb"])


def proc_status_mb(pid: int | None, name: str) -> float | None:
    """``VmRSS`` or ``VmHWM`` of process ``pid`` from ``/proc/<pid>/status``, in MiB."""
    if pid is None:
        return None
    try:
        for line in Path(f"/proc/{pid}/status").read_text(encoding="utf-8").splitlines():
            if line.startswith(f"{name}:"):
                return round(int(line.split()[1]) / 1024, 1)
    except (OSError, ValueError, IndexError):
        return None
    return None


def cuda_touch(pid: int | None) -> dict[str, bool] | None:
    """Whether process ``pid`` has ``libcuda.so`` mapped, or ``/dev/dxg`` open or mapped, from its
    ``/proc`` entries (§16.7's no-CUDA confirmation); None when they can't be read."""
    if pid is None:
        return None
    try:
        maps = Path(f"/proc/{pid}/maps").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    dxg = "/dev/dxg" in maps
    try:
        for fd in os.listdir(f"/proc/{pid}/fd"):
            try:
                if os.readlink(f"/proc/{pid}/fd/{fd}") == "/dev/dxg":
                    dxg = True
            except OSError:
                continue
    except OSError:
        pass
    return {"libcuda_mapped": "libcuda.so" in maps, "dxg_opened": dxg}


def voxpop_processes(scan: Any) -> list[dict[str, Any]] | str:
    """VoxPop's own processes in WSL other than this one (the engine, its hosts and servers, a
    lease keeper), from the guard's process scan; a string says why the scan can't be read."""
    procs = scan.wsl_processes()
    if isinstance(procs, gpu.Unreadable):
        return procs.reason
    found = []
    for p in procs:
        if p.pid == os.getpid():
            continue
        argv = list(getattr(p, "argv", ()) or str(p.cmdline).split())
        modules = [argv[i + 1] for i, a in enumerate(argv[:-1]) if a == "-m"]
        keeper = "_keep-lease" in argv and any(a.endswith("gpu_window.py") for a in argv)
        if keeper or any(m in VOXPOP_MODULES for m in modules):
            found.append({"pid": p.pid, "cmdline": str(p.cmdline)[:200]})
    return found


def _stats(values: Sequence[Any]) -> dict[str, Any]:
    nums = [float(v) for v in values if isinstance(v, (int, float)) and not isinstance(v, bool)
            and math.isfinite(v)]
    if not nums:
        return {"n": 0, "median": None, "p95": None, "max": None}
    return {"n": len(nums), "median": statistics.median(nums),
            "p95": float(guard.percentile(nums, 95)), "max": max(nums)}


def store_db_setting(paths: config.Paths, key: str, value: Any) -> dict[str, Any]:
    """M0-PLAN D12: one setting row written to the app home's database through the engine's own
    database code. ``run`` holds the app home's engine lock for its whole run, so no engine runs
    meanwhile. ``gpu.idle_baseline`` isn't in ``settings.py``'s registry yet, so the row is
    written here rather than through ``update_settings``. Never raises: the result says."""
    from voxpop_engine.db import Database, DatabaseError
    from voxpop_engine.ids import now_iso

    out: dict[str, Any] = {"setting": key, "db": str(paths.db_path), "written": False,
                           "previous": None, "reason": None}
    if str(paths.app_home).startswith("/mnt/"):
        out["reason"] = "the app home lies under /mnt/ (SQLite WAL needs ext4)"
        return out
    try:
        db = Database(paths.db_path)
        try:
            rows = db.read("SELECT value_json FROM settings WHERE key = ?", (key,))
            out["previous"] = json.loads(rows[0]["value_json"]) if rows else None
            with db.write() as cx:
                cx.execute(
                    "INSERT INTO settings (key, value_json, updated_at) VALUES (?, ?, ?) "
                    "ON CONFLICT(key) DO UPDATE SET value_json = excluded.value_json, "
                    "updated_at = excluded.updated_at",
                    (key, json.dumps(value, sort_keys=True, separators=(",", ":")), now_iso()))
        finally:
            db.close()
    except (DatabaseError, sqlite3.Error, OSError, ValueError) as exc:
        out["reason"] = f"{type(exc).__name__}: {exc}"
        return out
    out["written"] = True
    return out


def run_envcheck(paths: config.Paths, env_name: str, mode: str, *,
                 environ: Mapping[str, str] | None = None) -> dict[str, Any]:
    """§14.7's check of environment ``env_name`` in its own interpreter (``standard`` or
    ``full``, which also re-hashes the env's weights); envcheck's document, or one with state
    ``fail`` and the reason when it can't run. It never initialises CUDA."""
    python = paths.installs / "envs" / env_name / "bin" / "python"
    failed = {"schema": 1, "env": env_name, "mode": mode, "state": FAIL, "checks": []}
    if not python.exists():
        return {**failed, "reason": f"the {env_name} environment isn't installed "
                                    f"({python.parent.parent})"}
    env = dict(os.environ if environ is None else environ)
    env.update(PYTHONPATH=str(config.ENGINE_DIR), VOXPOP_HOME=str(paths.installs),
               VOXPOP_MODELS=str(paths.models_dir), PYTHONDONTWRITEBYTECODE="1")
    try:
        res = helpers.run_helper([str(python), "-s", "-m", "voxpop_engine.envcheck", "--env",
                                  env_name, "--mode", mode], timeout=ENVCHECK_TIMEOUT_S,
                                 env=env, cwd=config.ENGINE_DIR, name=f"envcheck {env_name}")
    except helpers.HelperError as exc:
        return {**failed, "reason": str(exc)}
    try:
        doc = json.loads(decode_output(res.stdout))
    except ValueError:
        tail = decode_output(res.stderr).strip()[-500:]
        return {**failed, "reason": f"no JSON from envcheck (exit {res.returncode}): {tail}"}
    return doc if isinstance(doc, dict) else {**failed, "reason": "envcheck's output isn't an "
                                                                  "object"}


# -- renders ---------------------------------------------------------------------------------------

async def render(ctx: StepContext, host: GuardedHost, *, run: str, key: str, text: str,
                 seed: int, name: str, model: str = W1_EN, voice_key: str | None = None,
                 params: Mapping[str, Any] | None = None,
                 extra: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """One line on ``host``, stored as ``<step>/<name>.flac``; its record."""
    done = await host.generate({"model_key": model, "voice_key": voice_key, "text": text,
                                "language": TTS_LANGUAGE, "seed": seed,
                                "params": dict(params or {}),
                                "out_wav": str(ctx.scratch / f"{name}.wav")})
    saved = ctx.save_output(done["out_wav"], name)
    engine = done.get("engine") if isinstance(done.get("engine"), Mapping) else None
    frames, rate = int(done["frames"]), int(done["sample_rate"])
    return {"run": run, "key": key, "name": name, "file": saved["file"], "model_key": model,
            "model_rev": done.get("model_rev"), "voice_key": voice_key, "text": text,
            "seed": seed, "seed_used": done.get("seed_used"), "params": dict(params or {}),
            "params_resolved": done.get("params_resolved"),
            "duration_s": round(frames / rate, 6), "frames": frames, "sample_rate": rate,
            "gen_s": done.get("gen_s"), "rtf": done.get("rtf"),
            "vram_peak_mb": done.get("vram_peak_mb"),
            "vram_reserved_mb": done.get("vram_reserved_mb"), "rss_mb": done.get("rss_mb"),
            "rss_peak_mb": done.get("rss_peak_mb"),
            "hit_token_cap": (engine or {}).get("hit_token_cap"),
            "speech_tokens": (engine or {}).get("speech_tokens"), "engine": engine,
            "notes": list(done.get("notes") or []), "peak_dbfs": saved["peak_dbfs"],
            "clipped": saved["clipped"], "finite": True,
            "audio_sha256": file_sha256(ctx.dir / saved["file"]), **dict(extra or {})}


class Renders:
    """A step's renders, and those missing with the reason, kept in ``renders.json``."""

    def __init__(self, ctx: StepContext) -> None:
        self.ctx = ctx
        self.items: list[dict[str, Any]] = []
        self.missing: list[dict[str, Any]] = []
        self.device_peak_mb: float | None = None

    def _note_device(self) -> None:
        used = device_used(self.ctx)
        if used is not None:
            self.device_peak_mb = max(self.device_peak_mb or 0.0, used)

    async def add(self, host: GuardedHost, **job: Any) -> dict[str, Any] | None:
        """Render one job; a failure that isn't a stop rule is recorded as missing. A host that
        ended can't go on: ``StepFailed``."""
        try:
            rec = await render(self.ctx, host, **job)
        except StepFailed as exc:              # save_output: empty, or samples not finite
            self.missing.append({"run": job["run"], "key": job["key"], "reason": exc.reason})
            return None
        except wc.WorkerError as exc:           # GuardedHost raised the stop rules already
            self.missing.append({"run": job["run"], "key": job["key"],
                                 "reason": f"{exc.code}: {exc.message}"})
            if exc.fatal or host.client.state == "stopped":
                raise StepFailed(f"the {host.host} host ended at {job['run']} {job['key']} "
                                 f"({exc.code}: {exc.message})") from exc
            return None
        self.items.append(rec)
        self._note_device()
        return rec

    async def add_all(self, host: GuardedHost, jobs: Sequence[Mapping[str, Any]]) -> None:
        """Render ``jobs`` in order; when the run stops, the jobs not reached are recorded as
        missing with the reason."""
        for index, job in enumerate(jobs):
            try:
                await self.add(host, **job)
            except (StepEnd, WindowStop) as exc:
                if not any(m["run"] == job["run"] and m["key"] == job["key"]
                           for m in self.missing):
                    self.missing.append({"run": job["run"], "key": job["key"],
                                         "reason": exc.reason})
                for left in jobs[index + 1:]:
                    self.missing.append({"run": left["run"], "key": left["key"],
                                         "reason": f"not reached: {exc.reason}"})
                raise

    def by_run(self, run: str) -> list[dict[str, Any]]:
        return [r for r in self.items if r["run"] == run]

    def write(self, **extra: Any) -> None:
        write_json(self.ctx.dir / RENDERS_FILE, {
            "schema": SCHEMA, "window_id": self.ctx.window_id, "step": self.ctx.step.name,
            "written_at": instant(), "renders": self.items, "missing": self.missing, **extra})


def _median(values: Sequence[Any]) -> float | None:
    nums = [float(v) for v in values if isinstance(v, (int, float)) and not isinstance(v, bool)]
    return statistics.median(nums) if nums else None


async def prepare_reference(ctx: StepContext, host: GuardedHost, model: str,
                            kit: Mapping[str, Any], record: dict[str, Any]) -> str:
    """``voice.prepare`` with the kit's r01, trimmed to kit-check's span (the file itself is never
    changed); returns the voice key."""
    rec = kit["files"][REFERENCE_KEY]
    source = Path(kit["folder"]) / rec["file"]
    data, rate = sf.read(str(source), dtype="float64", always_2d=True)
    trim = rec.get("trim") or {}
    a = int(round(float(trim.get("start_s", 0.0)) * rate))
    b = int(round(float(trim.get("end_s", data.shape[0] / rate)) * rate))
    ref = ctx.scratch / f"{REFERENCE_KEY}.wav"
    ctx.scratch.mkdir(parents=True, exist_ok=True)
    sf.write(str(ref), data[a:b].mean(axis=1), int(rate), format="WAV", subtype="PCM_24")
    done = await host.prepare_voice({"model_key": model, "voice_key": REFERENCE_KEY,
                                     "ref_audio": [str(ref)]})
    record["prepare"] = {"voice_key": REFERENCE_KEY, "file": rec["file"],
                         "sha256": rec.get("sha256"), "trim": trim,
                         "prepare_s": done.get("prepare_s"), "cached": done.get("cached")}
    return REFERENCE_KEY


async def tts_host(ctx: StepContext, model: str, kit: Mapping[str, Any],
                   record: dict[str, Any]) -> tuple[GuardedHost, str | None]:
    """A fresh ``chatterbox`` host with ``model`` loaded, and the kit's r01 prepared when there is
    a kit (None: the built-in conditionals, D13). ``record`` gets the start, the ready facts, the
    load and the device memory before CUDA and after the weights."""
    host = ctx.host("chatterbox")
    started = time.monotonic()
    ready = await host.start()                  # no CUDA context yet (§0 rule 10)
    record["start_s"] = round(time.monotonic() - started, 3)
    record["ready"] = {k: ready.get(k) for k in ("pid", "env", "fake", "torch", "cuda_available",
                                                 "cuda_initialized", "device", "python")}
    record["device_before_cuda_mb"] = device_used(ctx)
    load = await host.load(model)               # the guard runs first: the context comes now
    record["load"] = {k: load.get(k) for k in ("load_s", "warmup_s", "vram_model_mb",
                                               "vram_reserved_mb", "vram_method", "rss_mb",
                                               "rss_peak_mb", "model_rev", "precision", "device")}
    record["device_after_weights_mb"] = device_used(ctx)
    voice = None
    if kit.get("mode") == KIT_MODE:
        voice = await prepare_reference(ctx, host, model, kit, record)
    return host, voice


# -- transcription -------------------------------------------------------------------------------

@dataclass
class JudgeRun:
    """One judge (a Whisper model at a placement) in one step: its id (§16.1, from the report
    its results carry), state, load figures, transcripts by item key, the stability repeats, the
    no-CUDA confirmation (CPU) and memory."""

    model_key: str
    placement: str
    id: str | None = None
    report: dict[str, Any] | None = None
    state: str = NOT_RUN
    reason: str | None = None
    load: dict[str, Any] = field(default_factory=dict)
    transcripts: dict[str, dict[str, Any]] = field(default_factory=dict)
    repeats: list[dict[str, Any]] = field(default_factory=list)
    errors: list[dict[str, Any]] = field(default_factory=list)
    no_cuda: dict[str, Any] | None = None
    memory: dict[str, Any] = field(default_factory=dict)

    def note_touch(self, pid: int | None) -> None:
        touch = cuda_touch(pid)
        if touch is None:
            return
        old = self.no_cuda or {"libcuda_mapped": False, "dxg_opened": False, "samples": 0}
        self.no_cuda = {"libcuda_mapped": old["libcuda_mapped"] or touch["libcuda_mapped"],
                        "dxg_opened": old["dxg_opened"] or touch["dxg_opened"],
                        "samples": int(old.get("samples", 0)) + 1}

    def as_record(self) -> dict[str, Any]:
        return dataclasses.asdict(self)


def _judge_id(report: Any, model_key: str, placement: str) -> str:
    try:
        return nq.judge_id(nq.judge_from_report(report))
    except Exception:  # noqa: BLE001 - a report that can't be read still names its judge here
        return f"j_unreported_{model_key}_{placement}"


async def transcribe(ctx: StepContext, host: GuardedHost, model: str, audio_path: Path
                     ) -> dict[str, Any]:
    """One ``asr.transcribe``: the word rows (the result document, checked by its SHA-256 and
    then deleted) with the timing."""
    ctx.scratch.mkdir(parents=True, exist_ok=True)
    out = ctx.scratch / f"asr-{secrets.token_hex(6)}.json"
    done = await host.transcribe({"model_key": model, "audio": str(audio_path),
                                  "language": ASR_LANGUAGE, "out_json": str(out)})
    path = Path(done["out_json"])
    data = path.read_bytes()
    path.unlink(missing_ok=True)
    if hashlib.sha256(data).hexdigest() != done.get("out_json_sha256"):
        raise wc.WorkerError("bad_output", f"the transcript of {audio_path.name} doesn't match "
                                           "its SHA-256")
    doc = json.loads(data)
    return {"words": doc.get("words") or [], "transcribe_s": done.get("transcribe_s"),
            "duration_s": done.get("duration"), "rtf": done.get("rtf"),
            "judge": done.get("judge"), "vram_peak_mb": done.get("vram_peak_mb"),
            "rss_peak_mb": done.get("rss_peak_mb")}


async def load_judge(ctx: StepContext, host: GuardedHost, judge: JudgeRun) -> bool:
    """Load the judge's model; its state is ``fail`` when it can't be loaded."""
    gpu_side = judge.placement == GPU_FP16
    before = device_used(ctx) if gpu_side else None
    try:
        done = await host.load(judge.model_key)
    except wc.WorkerError as exc:
        judge.state, judge.reason = FAIL, f"load: {exc.code}: {exc.message}"
        return False
    judge.state = PASS
    judge.load = {k: done.get(k) for k in ("load_s", "warmup_s", "vram_model_mb",
                                           "vram_reserved_mb", "vram_method", "rss_mb",
                                           "rss_peak_mb", "model_rev", "precision", "device")}
    judge.memory["hwm_after_load_mb"] = done.get("rss_peak_mb")
    judge.memory["rss_after_load_mb"] = proc_status_mb(host.pid, "VmRSS")
    if gpu_side:
        after = device_used(ctx)
        judge.memory.update(device_before_mb=before, device_after_load_mb=after,
                            device_delta_mb=(None if before is None or after is None
                                             else round(after - before, 1)),
                            device_peak_mb=after)
    else:
        judge.note_touch(host.pid)
    return True


async def judge_one(ctx: StepContext, host: GuardedHost, judge: JudgeRun, key: str,
                    audio_path: Path) -> dict[str, Any] | None:
    """Transcribe one file with ``judge``; an error that isn't a stop rule is recorded on the
    judge (a host that ended fails the judge)."""
    try:
        res = await transcribe(ctx, host, judge.model_key, audio_path)
    except wc.WorkerError as exc:
        judge.errors.append({"key": key, "code": exc.code, "message": exc.message})
        if exc.fatal or host.client.state == "stopped":
            judge.state, judge.reason = FAIL, f"the host ended at {key}: {exc.code}"
        return None
    if judge.id is None and res.get("judge") is not None:
        judge.report = dict(res["judge"])
        judge.id = _judge_id(res["judge"], judge.model_key, judge.placement)
    if judge.placement == CPU_INT8:
        judge.note_touch(host.pid)
    else:
        used = device_used(ctx)
        if used is not None:
            judge.memory["device_peak_mb"] = max(judge.memory.get("device_peak_mb") or 0.0, used)
    return res


async def judge_items(ctx: StepContext, host: GuardedHost, judge: JudgeRun,
                      items: Sequence[Mapping[str, Any]], repeat_keys: Sequence[str]) -> None:
    """Every item once, then ``repeat_keys`` a second time (stability: "5 files twice")."""
    paths = {it["key"]: Path(it["path"]) for it in items}
    for it in items:
        if judge.state == FAIL:
            return
        res = await judge_one(ctx, host, judge, it["key"], paths[it["key"]])
        if res is not None:
            judge.transcripts[it["key"]] = {k: res[k] for k in ("words", "transcribe_s",
                                                                "duration_s", "rtf")}
    for key in repeat_keys:
        first = judge.transcripts.get(key)
        if judge.state == FAIL or first is None:
            continue
        res = await judge_one(ctx, host, judge, key, paths[key])
        if res is not None:
            judge.repeats.append({"key": key, "first": first["words"], "second": res["words"],
                                  "transcribe_s": [first["transcribe_s"], res["transcribe_s"]]})


async def unload_judge(ctx: StepContext, host: GuardedHost, judge: JudgeRun) -> None:
    judge.memory["hwm_end_mb"] = proc_status_mb(host.pid, "VmHWM")
    judge.memory["rss_end_mb"] = proc_status_mb(host.pid, "VmRSS")
    try:
        await host.unload([judge.model_key])
    except wc.WorkerError as exc:
        judge.errors.append({"key": None, "code": exc.code, "message": f"unload: {exc.message}"})
        return
    if judge.placement == GPU_FP16:
        judge.memory["device_after_unload_mb"] = device_used(ctx)


def probe_items(ctx: StepContext) -> list[dict[str, Any]]:
    """§16.7's sets: H (the kit's recordings, none without a kit: D13), F (run A's 30 renders)
    and K (the planted defects), with each file's path."""
    items: list[dict[str, Any]] = []
    kit = kit_info(ctx)
    if kit.get("mode") == KIT_MODE:
        folder = Path(kit["folder"])
        for key, rec in sorted(kit.get("files", {}).items()):
            items.append({"set": "H", "key": key, "path": folder / rec["file"],
                          "label": rec.get("transcript"),
                          "label_checked": rec.get("label_checked") is True,
                          "duration_s": rec.get("duration_s"), "file": f"kit:{rec['file']}"})
    fa, doc = step_record(ctx, "golden_a", RENDERS_FILE)
    for r in sorted(doc.get("renders", []), key=lambda r: str(r["key"])):
        if r.get("run") == "A" and fa is not None:
            items.append({"set": "F", "key": r["key"], "path": fa / r["file"],
                          "expected_text": r["text"], "duration_s": r["duration_s"],
                          "file": _rel(ctx, fa / r["file"])})
    fk, kdoc = step_record(ctx, "known_bad", PLANTED_FILE)
    for k in kdoc.get("items", []):
        if fk is not None:
            items.append({"set": "K", "key": k["key"], "path": fk / k["file"],
                          "source": k["source"], "planted": k["planted"],
                          "expected_text": k.get("expected_text"),
                          "duration_s": k["duration_s"], "file": _rel(ctx, fk / k["file"])})
    return items


def repeat_keys(items: Sequence[Mapping[str, Any]]) -> list[str]:
    """The five files transcribed twice: the first-seed renders of g01, g03, g05, g07 and g09,
    then other F renders if any of those is missing."""
    f_keys = [it["key"] for it in items if it["set"] == "F"]
    keys = [k for k in (f"{g}-s1" for g in STABILITY_ITEMS) if k in f_keys]
    keys += [k for k in f_keys if k not in keys]
    return keys[:STABILITY_FILES]


def _set_counts(items: Sequence[Mapping[str, Any]]) -> dict[str, int]:
    return {s: sum(1 for it in items if it["set"] == s) for s in ("H", "F", "K")}


def _judge_summary(judge: JudgeRun, items: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    by_set = {it["key"]: it["set"] for it in items}
    done = {s: sum(1 for k in judge.transcripts if by_set.get(k) == s) for s in ("H", "F", "K")}
    f_rtf = [t["transcribe_s"] / t["duration_s"] for k, t in judge.transcripts.items()
             if by_set.get(k) == "F" and t.get("duration_s") and t.get("transcribe_s") is not None]
    same = sum(1 for r in judge.repeats
               if [(w["word"], w["start_s"], w["end_s"]) for w in r["first"]]
               == [(w["word"], w["start_s"], w["end_s"]) for w in r["second"]])
    return {"state": judge.state, "reason": judge.reason, "id": judge.id,
            "transcribed": done, "errors": len(judge.errors),
            "rtf_median": _median(f_rtf), "load_s": judge.load.get("load_s"),
            "repeats": len(judge.repeats), "repeats_identical": same,
            "no_cuda": judge.no_cuda, **{k: v for k, v in judge.memory.items()}}


def write_judges(ctx: StepContext, judges: Sequence[JudgeRun],
                 items: Sequence[Mapping[str, Any]], **extra: Any) -> None:
    write_json(ctx.dir / JUDGES_FILE, {
        "schema": SCHEMA, "window_id": ctx.window_id, "step": ctx.step.name,
        "written_at": instant(), "sets": _set_counts(items),
        "items": [{k: (str(v) if isinstance(v, Path) else v) for k, v in it.items()}
                  for it in items],
        "judges": [j.as_record() for j in judges], **extra})


# -- nq-probe-data.json (probe_rules.nq_decision's shape) ---------------------------------------

def build_probe_data(ctx: StepContext) -> dict[str, Any]:
    """The window's probe data from the steps' records: the judges of ``nq_gpu`` and ``nq_cpu``
    (ids unique: only the fake ASR reports the same judge at both placements, so the placement
    is added then), the H, F and K items with each judge's word rows, the CPU large-v3 judge's
    times under load from ``golden_b``, and the parity engine's RTFs in runs A and B."""
    items: dict[str, dict[str, Any]] = {}
    for it in probe_items(ctx):
        entry = {k: v for k, v in it.items() if k != "path"}
        entry["transcripts"] = {}
        items[it["key"]] = entry
    _, under = step_record(ctx, "golden_b", UNDER_LOAD_FILE)
    under_load = {k: v["transcribe_s"] for k, v in (under.get("items") or {}).items()
                  if v.get("under_load") and isinstance(v.get("transcribe_s"), (int, float))}
    judges: list[dict[str, Any]] = []
    used: set[str] = set()
    sources: dict[str, str | None] = {}
    for step in ("nq_gpu", "nq_cpu"):
        folder, doc = step_record(ctx, step, JUDGES_FILE)
        sources[step] = _rel(ctx, folder / JUDGES_FILE) if folder is not None else None
        for j in doc.get("judges", []):
            jid = j.get("id") or f"j_unreported_{j['model_key']}_{j['placement']}"
            if jid in used:
                jid = f"{jid}-{j['placement']}"
            used.add(jid)
            entry: dict[str, Any] = {
                "id": jid, "model_key": j["model_key"], "placement": j["placement"],
                "state": j.get("state") or NOT_RUN, "reason": j.get("reason"),
                "repeats": [{"key": r["key"], "first": r["first"], "second": r["second"]}
                            for r in j.get("repeats") or []]}
            if j["placement"] == CPU_INT8:
                nc = j.get("no_cuda") or {}
                entry["no_cuda"] = ({"libcuda_mapped": nc["libcuda_mapped"],
                                     "dxg_opened": nc["dxg_opened"]}
                                    if isinstance(nc.get("libcuda_mapped"), bool) else None)
                if j["model_key"] == NQ_LARGE:
                    entry["under_load"] = dict(under_load)
            for key, t in (j.get("transcripts") or {}).items():
                if key in items:
                    items[key]["transcripts"][jid] = {"words": t["words"],
                                                      "transcribe_s": t.get("transcribe_s")}
            judges.append(entry)
    _, a = step_record(ctx, "golden_a", RENDERS_FILE)
    _, b = step_record(ctx, "golden_b", RENDERS_FILE)
    rtf = {run: [r["rtf"] for r in doc.get("renders", []) if r.get("run") == run
                 and isinstance(r.get("rtf"), (int, float))] for run, doc in (("A", a), ("B", b))}
    return {"schema": SCHEMA, "window_id": ctx.window_id, "built_at": instant(),
            "built_by": f"tools/gpu_window.py ({ctx.step.name})", "judges": judges,
            "items": list(items.values()), "tts": {"rtf_a": rtf["A"], "rtf_b": rtf["B"]},
            "sources": sources, "kit": kit_info(ctx).get("mode")}


def write_probe_data(ctx: StepContext) -> None:
    write_json(ctx.window.folder / PROBE_DATA_FILE, build_probe_data(ctx))


# -- the steps -------------------------------------------------------------------------------------

def _check(state: str, detail: str, **extra: Any) -> dict[str, Any]:
    return {"state": state, "detail": detail, **extra}


def kernel_check(ctx: StepContext) -> dict[str, Any]:
    """Whether the kernel log can be read: the run's kernel logger says, or the source opens."""
    status = ctx.runner.kernel_status()
    if status is not None:
        return _check(PASS if status == "available" else FAIL, f"the run's kernel log: {status}")
    why = ctx.machine.kernel.open()
    if why is None:
        ctx.machine.kernel.close()
        return _check(PASS, "the kernel log opened read-only")
    return _check(FAIL, f"the kernel log can't be read: {why}")


def _kit_decisions(ctx: StepContext, kit: dict[str, Any]) -> None:
    ctx.window.data["kit"] = kit
    _decide(ctx, "kit", {k: kit.get(k) for k in ("mode", "accepted", "defects", "reason")})
    _decide(ctx, "golden_set", {"key": GOLDEN_SET[kit["mode"]],
                                "provisional": kit["mode"] == BUILTIN_MODE})


def preflight_kit(ctx: StepContext) -> dict[str, Any]:
    """kit-check on the owner kit, the owner's earlier confirmations carried over. An accepted
    kit is used; otherwise D13: the built-in conditionals, and the defects are recorded."""
    folder = kit_dir(ctx.runner.library_root)
    if not folder.is_dir():
        reason = (f"D13: there is no owner kit at {_win_path(folder)}, so the model's built-in "
                  "conditionals are used and H isn't run")
        _kit_decisions(ctx, {"mode": BUILTIN_MODE, "folder": str(folder), "accepted": False,
                             "defects": None, "reason": reason, "files": {}})
        return _check(PASS, reason, mode=BUILTIN_MODE)
    texts_doc = load_texts()
    doc = check_kit(folder, text_map(texts_doc), previous=read_json(folder / KIT_FILE),
                    texts_info={"version": texts_doc.get("version"),
                                "sha256": file_sha256(TEXTS_FILE)})
    write_json(ctx.dir / "kit-check.json", doc)
    mode = KIT_MODE if doc["accepted"] else BUILTIN_MODE
    keep = ("file", "sha256", "transcript", "label", "verbatim", "duration_s", "rate_hz", "trim",
            "label_checked")
    kit = {"mode": mode, "folder": str(folder), "accepted": doc["accepted"],
           "defects": len(doc["defects"]), "checked_at": doc["checked_at"],
           "files": ({k: {f: v.get(f) for f in keep if f in v} for k, v in doc["files"].items()}
                     if doc["accepted"] else {})}
    if mode == BUILTIN_MODE:
        missing = sum(1 for d in doc["defects"] if d["code"] == KD_MISSING)
        kit["reason"] = (f"D13: the owner kit isn't accepted ({len(doc['defects'])} defects, "
                         f"{missing} files missing), so the model's built-in conditionals are "
                         "used and H isn't run")
    _kit_decisions(ctx, kit)
    return _check(PASS, "the owner kit passes kit-check" if doc["accepted"] else kit["reason"],
                  mode=mode)


def check_confirmations(ctx: StepContext) -> dict[str, Any]:
    """The owner's go-ahead (and reply, quoted verbatim when there is one)."""
    go = ctx.window.data.get("go_ahead") or {}
    return _check(
        PASS if go.get("value") else FAIL,
        (f"go-ahead {go.get('env')}={go.get('value')}; " + (
            f"the owner's reply: \"{go['reply']}\"" if go.get("reply") else
            "no reply recorded: the standing permission applies (D10)")),
        go_ahead=go.get("value"), reply=go.get("reply"), reply_at=go.get("reply_at"))


def check_no_voxpop(ctx: StepContext) -> dict[str, Any]:
    """No VoxPop process (engine, host, server, keeper) runs besides this one."""
    found = voxpop_processes(ctx.machine.scan)
    if isinstance(found, str):
        return _check(FAIL, f"the process scan can't be read: {found}")
    return _check(FAIL if found else PASS,
                  "no VoxPop process runs" if not found else
                  "VoxPop processes run: " + ", ".join(f"pid {p['pid']} ({p['cmdline']})"
                                                       for p in found), processes=found)


def check_lease_free(ctx: StepContext) -> dict[str, Any]:
    """The lease has no holder and no lock (a waiter is only counted)."""
    try:
        ctx.machine.lease.start()
        status = ctx.machine.lease.status()
    except lease.LeaseError as exc:
        return _check(FAIL, f"the lease can't be used: {exc}")
    busy = bool(status.get("held")) or status.get("holder") is not None
    return _check(FAIL if busy or status.get("error") else PASS,
                  status.get("error") or ("the lease is held: " + json.dumps(status.get("holder"))
                                          if busy else "the lease is free (no holder, no lock)"),
                  waiters=len(status.get("waiters") or []))


def check_card_idle(ctx: StepContext) -> dict[str, Any]:
    """The guard (or D11 before any baseline), recorded with the step's guard checks."""
    card = ctx.runner.check_card(guard.TRIGGER_REQUESTED)
    ctx.guards.append({"host": None, **card.summary(), "record": card.record})
    return _check(PASS if card.ok else FAIL,
                  "the card is idle" + (" (D11: no baseline yet)" if card.fallback
                                        else "") if card.ok else str(card.reason),
                  verdict=card.verdict, fallback=card.fallback)


def check_env(ctx: StepContext, env_name: str, mode: str = "full") -> dict[str, Any]:
    """§14.7's check of one environment (``full``: the standard checks and its weights), its
    document kept as ``<step>/envcheck-<env>.json``."""
    if ctx.machine.env_check is None:
        return _check(FAIL, "this machine can't run the environment checks")
    try:
        doc = ctx.machine.env_check(env_name, mode)
    except Exception as exc:  # noqa: BLE001 - recorded as the check's failure
        doc = {"env": env_name, "mode": mode, "state": FAIL, "checks": [],
               "reason": f"envcheck couldn't run: {type(exc).__name__}: {exc}"}
    write_json(ctx.dir / f"envcheck-{env_name}.json", doc)
    bad = [f"{c.get('key')}: {c.get('message')}" for c in doc.get("checks") or []
           if c.get("state") not in (PASS, NOT_MEASURABLE)]
    return _check(
        PASS if doc.get("state") == PASS else FAIL,
        (f"standard checks and the full weight check pass ({len(doc.get('checks') or [])} "
         "checks)") if doc.get("state") == PASS else
        (doc.get("reason") or "; ".join(bad) or "envcheck failed"), mode=doc.get("mode"))


def check_owner_kit(ctx: StepContext) -> dict[str, Any]:
    """``preflight_kit``; a kit-check that can't run means the built-in conditionals (D13)."""
    try:
        return preflight_kit(ctx)
    except Exception as exc:  # noqa: BLE001 - the kit can't stop the preflight (D13)
        reason = (f"D13: kit-check couldn't run ({type(exc).__name__}: {exc}); the built-in "
                  "conditionals are used")
        _kit_decisions(ctx, {"mode": BUILTIN_MODE, "accepted": False, "defects": None,
                             "reason": reason, "files": {}})
        return _check(PASS, reason, mode=BUILTIN_MODE)


def w1_preflight(ctx: StepContext) -> None:
    """§17.4 preflight: the owner's confirmations, no VoxPop host, the lease free, the kernel log
    readable, the card idle (D11 before any baseline), the standard checks and the full weight
    checks for ``chatterbox`` and ``nq``, the owner kit (D13), and §17.2 again. Every check is
    run and recorded; the gate fails when any fails."""
    checks: dict[str, dict[str, Any]] = {}
    checks["confirmations"] = check_confirmations(ctx)
    checks["no_voxpop_host"] = check_no_voxpop(ctx)
    checks["lease_free"] = check_lease_free(ctx)
    checks["kernel_log"] = kernel_check(ctx)
    checks["card_idle"] = check_card_idle(ctx)
    for env_name in PREFLIGHT_ENVS:
        checks[f"env_{env_name}"] = check_env(ctx, env_name)
    checks["kit"] = check_owner_kit(ctx)

    if ctx.machine.shell is None:
        checks["machine_baseline"] = _check(NOT_RUN, "this machine has no shell for §17.2")
    else:
        try:
            doc = collect_baseline(ctx.machine.shell,
                                   models_dir=ctx.machine.host_paths.models_dir,
                                   sysmem_fallback=ctx.runner.options.get("sysmem_fallback"))
        except Exception as exc:  # noqa: BLE001 - §17.2's facts don't gate the window
            checks["machine_baseline"] = _check(NOT_RUN, f"§17.2 re-run failed: "
                                                         f"{type(exc).__name__}: {exc}")
        else:
            write_json(ctx.dir / "machine-baseline.json", doc)
            c = doc["counts"]
            checks["machine_baseline"] = _check(
                PASS, f"§17.2 re-run: {c['checks']} checks, {c['measured']} measured, "
                      f"{c['not_measurable']} not_measurable (preflight/machine-baseline.json)",
                sysmem_fallback=doc["sysmem_fallback"]["value"])

    ctx.measure(checks=checks, kit=checks["kit"].get("mode"))
    failed = [name for name, c in checks.items() if c["state"] == FAIL]
    if failed:
        raise StepFailed("; ".join(f"{name}: {checks[name]['detail']}" for name in failed))


def idle_samples(machine: Machine, count: int, interval_s: float
                 ) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """``count`` samples ``interval_s`` apart: Windows ``nvidia-smi.exe`` from its ``-lms``
    stream (memory, utilisation, power, temperature, clocks), or one query each (memory and
    utilisation only) once the stream stalls or ends; each with WSL's device memory."""
    stream: Any = machine.readings.windows.open_stream(max(1, int(round(interval_s * 1000))))
    info: dict[str, Any] = {"stream": 0, "query": 0, "unreadable": 0, "errors": []}
    if isinstance(stream, gpu.Unreadable):
        info["errors"].append(f"stream: {stream.reason}")
        stream = None
    samples: list[dict[str, Any]] = []
    try:
        for index in range(count):
            rec: dict[str, Any] | None = None
            if stream is not None:     # the first line may take a while: nvidia-smi.exe starts
                item = stream.get(timeout=max(15.0 if index == 0 else 5.0, 5 * interval_s))
                if item is None or isinstance(item, gpu.Unreadable):
                    info["errors"].append("stream: " + ("no line in time" if item is None
                                                        else item.reason))
                    stream.close()
                    stream = None
                else:
                    rec = dict(item)
                    info["stream"] += 1
            if rec is None:
                if index:
                    machine.readings.clock.sleep(interval_s)
                sample = machine.readings.windows.sample()
                if isinstance(sample, gpu.Unreadable):
                    info["unreadable"] += 1
                    info["errors"].append(f"query: {sample.reason}")
                    continue
                rec = {**dict(sample), "mem_util_pct": None, "temp_c": None, "power_w": None,
                       "sm_mhz": None, "mem_mhz": None}
                info["query"] += 1
            wsl = machine.readings.device.read()
            rec["wsl_used_mb"] = None if isinstance(wsl, gpu.Unreadable) else wsl["used_mb"]
            rec["at"] = instant()
            samples.append(rec)
    finally:
        if stream is not None:
            stream.close()
    info["errors"] = info["errors"][:20]
    return samples, info


async def w1_idle_baseline(ctx: StepContext) -> None:
    """§17.4 idle_baseline: with nothing running (the lease held so nothing starts, the card idle
    by the guard or D11, no VoxPop process), 120 one-second samples; median, p95 and maximum of
    each figure; the guard's baseline (§10.8.3) into window.json and, D12, the database. The
    lease wait and the samples run off the event loop (lease waits never block it)."""
    machine = ctx.machine

    def measure() -> tuple[list[dict[str, Any]], dict[str, Any], str, str]:
        purpose = lease_purpose(ctx.window_id, ctx.step.name)
        fd, wait = machine.lease.acquire(purpose, machine.lease_wait_s)
        ctx.measure(lease={"purpose": purpose, "outcome": wait.outcome,
                           "wait_s": round(wait.wait_s, 3)})
        if fd is None:
            raise StepFailed(f"the GPU lease stayed busy for {machine.lease_wait_s:g} s: "
                             "something else may be using the card")
        try:
            check = ctx.runner.check_card(guard.TRIGGER_REQUESTED)
            ctx.guards.append({"host": None, **check.summary(), "record": check.record})
            if not check.ok:
                raise StepFailed(f"the card isn't idle: {check.reason}")
            found = voxpop_processes(machine.scan)
            if found:
                raise StepFailed(f"VoxPop processes run: {found}" if not isinstance(found, str)
                                 else f"the process scan can't be read: {found}")
            started = instant()
            samples, info = idle_samples(machine, IDLE_SAMPLES, machine.idle_interval_s)
            return samples, info, started, instant()
        finally:
            machine.lease.release(fd)

    samples, info, started, finished = await asyncio.to_thread(measure)
    (ctx.dir / SAMPLES_FILE).write_text("".join(json.dumps(s, default=str) + "\n"
                                                for s in samples), encoding="utf-8")
    stats = {name: _stats([s.get(name) for s in samples]) for name in IDLE_FIELDS}
    ctx.measure(samples=len(samples), wanted=IDLE_SAMPLES, interval_s=machine.idle_interval_s,
                sources=info, stats=stats, started_at=started, finished_at=finished)
    usable = [s for s in samples if isinstance(s.get("used_mb"), (int, float))
              and isinstance(s.get("util_pct"), (int, float))]
    if len(usable) < guard.BASELINE_MIN_SAMPLES:
        raise StepNotMeasurable(f"only {len(usable)} of {IDLE_SAMPLES} samples have memory and "
                                f"utilisation (the guard needs {guard.BASELINE_MIN_SAMPLES})")
    versions = machine.readings.windows.versions()
    if isinstance(versions, gpu.Unreadable):
        raise StepNotMeasurable(f"the driver version can't be read: {versions.reason}")
    median_used = stats["used_mb"]["median"]
    if median_used is not None and median_used > NO_BASELINE_MAX_USED_MB:
        raise StepFailed(f"Windows reports a median of {median_used:,.0f} MiB used, above "
                         f"{NO_BASELINE_MAX_USED_MB:,} MiB: the card isn't idle (D11)")
    value = guard.compute_baseline(usable, driver_version=versions["driver_version"],
                                   measured_at=finished)
    ctx.window.data["idle_baseline"] = value
    ctx.window.save()
    setting = store_db_setting(machine.host_paths, guard.BASELINE_SETTING, value)
    ctx.measure(idle_baseline=value, setting=setting)
    if not setting["written"]:
        raise StepFailed(f"the idle baseline is in window.json, but {guard.BASELINE_SETTING} "
                         f"wasn't stored: {setting['reason']}")


async def smoke(ctx: StepContext, model: str, *, params: Mapping[str, Any],
                reference: bool) -> None:
    """A fresh host: ``ready`` with no CUDA, ``model`` loaded (r01 prepared with a kit), ``g01``
    with the smoke seed, (``r01-builtin`` without a kit, when ``reference``), RAM at rest after
    ``rest_s`` loaded and idle, unload; the runner then stops the host and settles VRAM."""
    kit = kit_info(ctx)
    texts = _texts()
    rec: dict[str, Any] = {"model_key": model, "kit": kit.get("mode")}
    renders = Renders(ctx)
    try:
        host, voice = await tts_host(ctx, model, kit, rec)
        rec["voice"] = voice or "the built-in conditionals (D13)"
        line = await renders.add(host, run="smoke", key="g01", text=texts["g01"],
                                 seed=_rules().smoke_seed(), name="g01", model=model,
                                 voice_key=voice, params=params)
        if line is None:
            raise StepFailed(f"the smoke line didn't render: {renders.missing[-1]['reason']}")
        if reference and kit.get("mode") != KIT_MODE:
            ref = await renders.add(host, run="reference", key="r01-builtin",
                                    text=texts[REFERENCE_KEY],
                                    seed=seeds.probe_seed(REFERENCE_KEY_SEED, 1),
                                    name="r01-builtin", model=model, params=params)
            if ref is not None:
                _decide(ctx, "reference", {"mode": BUILTIN_MODE, "key": "r01-builtin",
                                           "file": _rel(ctx, ctx.dir / ref["file"]),
                                           "seed": ref["seed"],
                                           "why": "D13: r01's text on the built-in voice, for "
                                                  "window 2's clones"})
        elif reference:
            _decide(ctx, "reference", {"mode": KIT_MODE, "key": REFERENCE_KEY,
                                       "file": f"kit:{kit['files'][REFERENCE_KEY]['file']}"})
        rec["device_after_generate_mb"] = device_used(ctx)
        await asyncio.sleep(ctx.machine.rest_s)
        rec["rest_s"] = ctx.machine.rest_s
        rec["rss_at_rest_mb"] = proc_status_mb(host.pid, "VmRSS")
        rec["hwm_at_rest_mb"] = proc_status_mb(host.pid, "VmHWM")
        done = await host.unload([model])
        rec["unload"] = {"unloaded": done.get("unloaded"),
                         "vram_reserved_mb": done.get("vram_reserved_mb")}
        rec["device_after_unload_mb"] = device_used(ctx)
    finally:
        renders.write(smoke=rec)
        line_rec = renders.by_run("smoke")[0] if renders.by_run("smoke") else {}
        load = rec.get("load") or {}
        ctx.measure(
            model_key=model, voice=rec.get("voice"),
            cuda_initialized_at_ready=(rec.get("ready") or {}).get("cuda_initialized"),
            start_s=rec.get("start_s"), load_s=load.get("load_s"),
            warmup_s=load.get("warmup_s"), gen_s=line_rec.get("gen_s"), rtf=line_rec.get("rtf"),
            device_before_cuda_mb=rec.get("device_before_cuda_mb"),
            device_after_context_mb=None,
            device_after_weights_mb=rec.get("device_after_weights_mb"),
            device_peak_mb=renders.device_peak_mb,
            max_memory_reserved_mb=line_rec.get("vram_peak_mb"),
            rss_hwm_after_load_mb=load.get("rss_peak_mb"),
            rss_at_rest_mb=rec.get("rss_at_rest_mb"), rest_s=rec.get("rest_s"),
            patch_telemetry=line_rec.get("engine"), renders=len(renders.items))


async def w1_parity_smoke(ctx: StepContext) -> None:
    """§17.4 parity_smoke on ``chatterbox-en`` (P1-P7, S3), with r01 or, D13, the built-in
    conditionals and ``r01-builtin``."""
    await smoke(ctx, W1_EN, params={}, reference=True)


def golden_jobs(run: str, prefix: str, voice: str | None,
                items: Sequence[str] = GOLDEN_ITEMS) -> list[dict[str, Any]]:
    texts = _texts()
    return [{"run": run, "key": c["key"], "text": texts[c["item"]], "seed": c["seed"],
             "name": f"{prefix}.{c['key']}", "voice_key": voice,
             "extra": {"item": c["item"], "attempt": c["attempt"]}}
            for c in _rules().golden_cells(items, GOLDEN_ATTEMPTS)]


def capability_jobs(voice: str | None) -> list[dict[str, Any]]:
    """§17.7's capability renders: each control at its three levels on g03, g05, g07, g09 and
    g10 x 2 seeds (key ``capability/<item>``, attempts 1-2: the same seeds at every level)."""
    texts = _texts()
    jobs = []
    for control, values in CAPABILITY_CONTROLS.items():
        for level, value in zip(CAPABILITY_LEVELS, values):
            for item in CAPABILITY_ITEMS:
                for attempt in CAPABILITY_ATTEMPTS:
                    key = f"{control}.{level}.{item}-s{attempt}"
                    jobs.append({"run": "capability", "key": key, "text": texts[item],
                                 "seed": seeds.probe_seed(f"capability/{item}", attempt),
                                 "name": f"cap.{key}", "voice_key": voice,
                                 "params": {control: value},
                                 "extra": {"control": control, "level": level, "value": value,
                                           "item": item, "attempt": attempt}})
    return jobs


def safe_length_jobs(voice: str | None) -> list[dict[str, Any]]:
    """§17.7's safe-length renders: p01 from its first and sixth sentences, cut at whole
    sentences nearest 200, 350 and 500 characters, x 3 seeds (key ``safe_length/<item>``)."""
    rules = _rules()
    text = _texts()[SAFE_TEXT]
    jobs = []
    for start in SAFE_STARTS:
        for nominal in SAFE_NOMINALS:
            piece = rules.cut_piece(text, nominal, start_sentence=start)
            item = f"{SAFE_TEXT}.s{start}.{nominal}"
            for attempt in SAFE_ATTEMPTS:
                key = f"{item}-s{attempt}"
                jobs.append({"run": "safe_length", "key": key, "text": piece["text"],
                             "seed": seeds.probe_seed(f"safe_length/{item}", attempt),
                             "name": f"safe.{key}", "voice_key": voice,
                             "extra": {"item": item, "attempt": attempt, "nominal": nominal,
                                       "start_sentence": start, "chars": piece["chars"],
                                       "sentences": piece["sentences"]}})
    return jobs


async def w1_golden_a(ctx: StepContext) -> None:
    """§17.4 golden_a, host process 1: run A (30 cells), its 6 in-process repeats (g05, g08),
    then §17.7's capability (60) and safe-length (18) renders; metrics come after the window."""
    kit = kit_info(ctx)
    rec: dict[str, Any] = {"kit": kit.get("mode"), "golden_set": GOLDEN_SET[kit["mode"]]}
    renders = Renders(ctx)
    jobs: list[dict[str, Any]] = []
    try:
        host, voice = await tts_host(ctx, W1_EN, kit, rec)
        run_a = golden_jobs("A", "A", voice)
        repeats = [{**j, "run": "A_repeat", "name": f"A_repeat.{j['key']}"} for j in run_a
                   if j["extra"]["item"] in GOLDEN_REPEATS]
        jobs = run_a + repeats + capability_jobs(voice) + safe_length_jobs(voice)
        await renders.add_all(host, jobs)
        rec["hwm_end_mb"] = proc_status_mb(host.pid, "VmHWM")
    finally:
        renders.write(golden_a=rec, capability={"controls": CAPABILITY_CONTROLS,
                                                "levels": CAPABILITY_LEVELS,
                                                "items": CAPABILITY_ITEMS},
                      safe_length={"limit": SAFE_LIMIT, "not_run": SAFE_NOT_RUN})
        counts = {run: len(renders.by_run(run))
                  for run in ("A", "A_repeat", "capability", "safe_length")}
        ctx.measure(golden_set=rec["golden_set"], voice=rec.get("voice") or (
            REFERENCE_KEY if kit.get("mode") == KIT_MODE else "built-in (D13)"),
            renders=counts, missing=len(renders.missing),
            rtf_a_median=_median([r["rtf"] for r in renders.by_run("A")]),
            gen_s_total=round(sum(r["gen_s"] or 0 for r in renders.items), 3),
            load_s=(rec.get("load") or {}).get("load_s"),
            rss_hwm_mb=rec.get("hwm_end_mb"), device_peak_mb=renders.device_peak_mb,
            capability={"renders": counts["capability"], "metrics": "after the window"},
            safe_length={"renders": counts["safe_length"], "limit": SAFE_LIMIT,
                         "not_run": sorted(SAFE_NOT_RUN)})
    if renders.missing:
        raise StepFailed(f"{len(renders.missing)} of {len(jobs)} renders are missing; each is in "
                         f"renders.json with its reason")


async def w1_golden_b(ctx: StepContext) -> None:
    """§17.4 golden_b, host process 2: run B, while the CPU judge (large-v3, cpu_int8) transcribes
    run A's files beside it (rtf_cpu under load); transcriptions that end after run B has
    finished aren't counted as under load, and once it has finished the judge stops."""
    folder_a, doc_a = step_record(ctx, "golden_a", RENDERS_FILE)
    run_a = sorted((r for r in doc_a.get("renders", []) if r.get("run") == "A"),
                   key=lambda r: str(r["key"]))
    kit = kit_info(ctx)
    rec: dict[str, Any] = {"kit": kit.get("mode")}
    renders = Renders(ctx)
    judge = JudgeRun(NQ_LARGE, CPU_INT8)
    under: dict[str, Any] = {"items": {}, "skipped": []}
    jobs: list[dict[str, Any]] = []
    try:
        tts, voice = await tts_host(ctx, W1_EN, kit, rec)
        jobs = golden_jobs("B", "B", voice)
        judge_host = None
        if run_a and folder_a is not None:
            judge_host = ctx.host("nq", device="cpu")
            await load_judge(ctx, judge_host, judge)
        else:
            judge.reason = "golden_a has no run A render to transcribe"
        finished = asyncio.Event()

        async def run_b() -> None:
            try:
                await renders.add_all(tts, jobs)
            finally:
                finished.set()

        async def judge_a() -> None:
            if judge_host is None or judge.state != PASS:
                return
            for r in run_a:
                if finished.is_set() or judge.state == FAIL:
                    under["skipped"].append({"key": r["key"], "reason": (
                        "run B had finished" if judge.state != FAIL else
                        f"the CPU judge failed: {judge.reason}")})
                    continue
                res = await judge_one(ctx, judge_host, judge, r["key"], folder_a / r["file"])
                if res is not None:
                    under["items"][r["key"]] = {"transcribe_s": res["transcribe_s"],
                                                "duration_s": res["duration_s"],
                                                "under_load": not finished.is_set(),
                                                "words": res["words"]}

        results = await asyncio.gather(run_b(), judge_a(), return_exceptions=True)
        for res in results:
            if isinstance(res, BaseException):
                raise res
    finally:
        renders.write(golden_b=rec)
        write_json(ctx.dir / UNDER_LOAD_FILE, {
            "schema": SCHEMA, "window_id": ctx.window_id, "written_at": instant(),
            "judge": judge.as_record() | {"transcripts": {}}, **under})
        loaded = {k: v["transcribe_s"] / v["duration_s"] for k, v in under["items"].items()
                  if v["under_load"] and v.get("duration_s")}
        ctx.measure(renders=len(renders.by_run("B")), missing=len(renders.missing),
                    rtf_b_median=_median([r["rtf"] for r in renders.by_run("B")]),
                    load_s=(rec.get("load") or {}).get("load_s"),
                    cpu_judge={"state": judge.state, "reason": judge.reason, "id": judge.id,
                               "transcribed": len(under["items"]),
                               "under_load": len(loaded), "skipped": len(under["skipped"]),
                               "rtf_cpu_under_load_median": _median(list(loaded.values()))})
        write_probe_data(ctx)
    if renders.missing:
        raise StepFailed(f"{len(renders.missing)} of {len(jobs)} run B renders are missing; "
                         "each is in renders.json with its reason")


def w1_known_bad(ctx: StepContext) -> None:
    """§17.4 known_bad, no GPU: the planted defects from run A's first-seed renders (drop_span and
    repeat_span only for renders of 3 s or more), as 24-bit FLAC, with each defect's position."""
    folder_a, doc_a = step_record(ctx, "golden_a", RENDERS_FILE)
    sources = sorted((r for r in doc_a.get("renders", [])
                      if r.get("run") == "A" and (r.get("attempt") == 1
                                                  or str(r["key"]).endswith("-s1"))),
                     key=lambda r: str(r["key"]))
    if folder_a is None or not sources:
        raise StepNotRun("golden_a has no first-seed run A render to plant defects in")
    planted: list[dict[str, Any]] = []
    skipped: list[dict[str, Any]] = []
    try:
        for src in sources:
            path = folder_a / src["file"]
            for kind in K_KINDS:
                key = f"{src['key']}.{kind}"
                if kind in K_SPAN_KINDS and src["duration_s"] < K_SPAN_MIN_S:
                    skipped.append({"key": key, "reason": f"the render lasts "
                                                          f"{src['duration_s']:.2f} s, under "
                                                          f"{K_SPAN_MIN_S:g} s"})
                    continue
                dest = ctx.dir / f"{key}.flac"
                try:
                    info = plant_file(path, dest, kind)
                except (PlantError, OSError, RuntimeError) as exc:
                    skipped.append({"key": key, "reason": f"{type(exc).__name__}: {exc}"})
                    continue
                item = {"key": key, "source": src["key"], "source_file": _rel(ctx, path),
                        "source_sha256": file_sha256(path), "file": dest.name,
                        "sha256": file_sha256(dest), "planted": info,
                        "duration_s": info["duration_s"], "expected_text": src.get("text")}
                planted.append(item)
                ctx.outputs.append({"file": dest.name, "sample_rate": info["rate"],
                                    "frames": info["frames"], "duration_s": info["duration_s"],
                                    "subtype": "PCM_24", "clipped": False, "derived": True})
                if ctx.machine.derived_audio is not None:
                    ctx.machine.derived_audio(path, dest, item)
    finally:
        write_json(ctx.dir / PLANTED_FILE, {"schema": SCHEMA, "window_id": ctx.window_id,
                                            "written_at": instant(), "items": planted,
                                            "skipped": skipped})
        ctx.measure(k_items=len(planted), skipped=len(skipped),
                    by_kind={k: sum(1 for p in planted if p["planted"]["kind"] == k)
                             for k in K_KINDS}, sources=len(sources))
        write_probe_data(ctx)


async def nq_probe_step(ctx: StepContext, placement: str) -> None:
    """``nq_gpu`` and ``nq_cpu``: large-v3, then turbo, on H, F and K with 5 files twice; for
    the CPU placement also the no-CUDA confirmation and, after large-v3's probe items, the M0
    judge's pass over every other golden render (``judge-m0.json``)."""
    items = probe_items(ctx)
    judges: list[JudgeRun] = []
    extra: dict[str, Any] = {}
    cpu = placement == CPU_INT8
    m0: dict[str, Any] = {}
    try:
        if not items:
            raise StepNotRun("nothing to transcribe: golden_a and known_bad haven't run, and "
                             "there is no kit (D13)")
        if cpu:
            extra["loadavg_start"] = _loadavg()
        host = ctx.host("nq", device="cpu" if cpu else "cuda")
        await host.start()
        keys = repeat_keys(items)
        for model in (NQ_LARGE, NQ_TURBO):
            judge = JudgeRun(model, placement)
            judges.append(judge)
            if cpu:
                judge.note_touch(host.pid)
            if not await load_judge(ctx, host, judge):
                continue
            await judge_items(ctx, host, judge, items, keys)
            if cpu and model == NQ_LARGE and judge.state == PASS:
                m0 = await m0_judge(ctx, host, judge, items)
            if judge.state == PASS:            # a host that ended has nothing left to unload
                await unload_judge(ctx, host, judge)
        if cpu:
            extra["loadavg_end"] = _loadavg()
            extra["threads_16"] = {"state": NOT_RUN, "reason": (
                "the nq worker's cpu_threads is fixed at 8 (§16.4)" +
                ("" if any(it["set"] == "H" for it in items) else
                 ", and H isn't recorded without the kit (D13)"))}
    finally:
        write_judges(ctx, judges, items, **extra)
        ctx.measure(placement=placement, sets=_set_counts(items),
                    judges={f"{j.model_key} {j.placement}": _judge_summary(j, items)
                            for j in judges}, **extra)
        if m0:
            write_json(ctx.window.folder / M0_JUDGE_FILE, m0)
            ctx.measure(m0_judge={"renders": len(m0["renders"]), "missing": len(m0["missing"]),
                                  "file": M0_JUDGE_FILE})
        write_probe_data(ctx)
    failed = [j for j in judges if j.state == FAIL]
    if failed:
        raise StepFailed("; ".join(f"{j.model_key} {j.placement}: {j.reason}" for j in failed))


def _loadavg() -> str | None:
    try:
        return Path("/proc/loadavg").read_text(encoding="utf-8").strip()
    except OSError:
        return None


async def m0_judge(ctx: StepContext, host: GuardedHost, judge: JudgeRun,
                   items: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """The M0 judge (large-v3, cpu_int8, §16.2) on every golden render: run A's from the probe
    pass, then the in-process repeats, the capability and safe-length renders and run B, so the
    golden metrics, determinism pairs, capability and safe length can be computed after the
    window (§15.10, §17.7)."""
    renders: dict[str, Any] = {}
    missing: list[dict[str, Any]] = []
    by_key = {it["key"]: it for it in items if it["set"] == "F"}
    for step in ("golden_a", "golden_b"):
        folder, doc = step_record(ctx, step, RENDERS_FILE)
        if folder is None:
            continue
        for r in doc.get("renders", []):
            name = _rel(ctx, folder / r["file"])
            entry = {"step": step, "run": r["run"], "key": r["key"], "file": name,
                     "expected_text": r["text"], "duration_s": r["duration_s"],
                     **{k: r.get(k) for k in ("item", "attempt", "seed", "control", "level",
                                              "value", "nominal", "start_sentence", "chars")
                        if k in r}}
            first = judge.transcripts.get(r["key"]) if r["run"] == "A" else None
            if first is not None and r["key"] in by_key:
                renders[name] = {**entry, "words": first["words"],
                                 "transcribe_s": first["transcribe_s"]}
                continue
            if judge.state == FAIL:
                missing.append({"file": name, "reason": judge.reason})
                continue
            res = await judge_one(ctx, host, judge, name, folder / r["file"])
            if res is None:
                missing.append({"file": name, "reason": (judge.errors[-1]["message"]
                                                         if judge.errors else "no transcript")})
                continue
            renders[name] = {**entry, "words": res["words"],
                             "transcribe_s": res["transcribe_s"]}
    return {"schema": SCHEMA, "kind": "m0_judge", "window_id": ctx.window_id,
            "written_at": instant(),
            "judge": {"id": judge.id, "model_key": judge.model_key, "placement": judge.placement,
                      "report": judge.report},
            "renders": renders, "missing": missing}


async def w1_nq_gpu(ctx: StepContext) -> None:
    """§17.4 nq_gpu: an ``nq`` host in gpu_fp16 under the lease, after the TTS hosts have exited
    and VRAM has settled; VRAM measured alone (device-wide delta), VmHWM and VmRSS."""
    await nq_probe_step(ctx, GPU_FP16)


async def w1_nq_cpu(ctx: StepContext) -> None:
    """§17.4 nq_cpu: cpu_int8 with nothing else running, the no-CUDA confirmation (§16.7), and
    the M0 judge's transcripts of every golden render."""
    await nq_probe_step(ctx, CPU_INT8)


async def w1_v2_smoke(ctx: StepContext) -> None:
    """§17.4 v2_smoke (optional, last): ``chatterbox-mtl-v2`` in a fresh host, g01 with
    ``language_id`` en, unload."""
    await smoke(ctx, W1_V2, params=W1_V2_PARAMS, reference=False)


def record_nq_placement(ctx: StepContext) -> dict[str, Any]:
    """D12: ``nq-probe.json``'s placement copied into window.json once ``tools/nq_probe.py
    decide`` has written it (in this window or a part it continues); pending until then."""
    base = windows_dir(ctx.runner.library_root)
    decision: dict[str, Any] = {
        "state": "pending", "reason": "run tools/nq_probe.py decide --window last-w1 once the "
                                      "CPU transcriptions are in (D12)"}
    for window_id in _parts(ctx):
        doc = read_json(base / window_id / PROBE_FILE)
        if doc is not None:
            setting = doc.get("setting") or {}
            decision = {"state": doc.get("state"), "rule": doc.get("rule"),
                        "placement": doc.get("placement"),
                        "provisional": doc.get("provisional"),
                        "decided_at": doc.get("decided_at"),
                        "setting": {k: setting.get(k) for k in ("written", "value", "reason")},
                        "source": f"{window_id}/{PROBE_FILE}"}
            break
    _decide(ctx, "nq_placement", decision)
    return decision


OWNER_TASKS: Final = (
    ("golden_verdicts", "the golden verdicts: pass or flag, with defect types, for each of run A's "
                        "30 renders (§15.10)", 15),
    ("capability_ab", "the capability A/B: the more expressive of each of the 10 exaggeration "
                      "low/high pairs, blind and in random order (§17.7)", 10),
    ("label_check", "the H label check: items both judges hear alike but not as the script "
                    "(§16.7)", 5),
)


def wrap_up_checks(ctx: StepContext) -> dict[str, dict[str, Any]]:
    """A wrap-up's checks: no VoxPop process left, the lease free, and Windows memory back
    within 256 MiB of the idle baseline."""
    checks: dict[str, dict[str, Any]] = {}
    found = voxpop_processes(ctx.machine.scan)
    if isinstance(found, str):
        checks["no_voxpop_process"] = _check(NOT_MEASURABLE, f"the process scan can't be read: "
                                                             f"{found}")
    else:
        checks["no_voxpop_process"] = _check(FAIL if found else PASS,
                                             "VoxPop processes are left: " + json.dumps(found)
                                             if found else "no VoxPop process is left")
    status = ctx.machine.lease.status()
    busy = bool(status.get("held")) or status.get("holder") is not None
    checks["lease_free"] = _check(NOT_MEASURABLE if status.get("error") else
                                  (FAIL if busy else PASS),
                                  status.get("error") or ("the lease is held: "
                                                          + json.dumps(status.get("holder"))
                                                          if busy else "the lease is free"))
    baseline, why = guard.parse_baseline(find_baseline(ctx.runner.library_root, ctx.window))
    sample = ctx.machine.readings.windows.sample()
    if baseline is None:
        checks["memory_back"] = _check(NOT_MEASURABLE, f"no idle baseline to compare with: {why}")
    elif isinstance(sample, gpu.Unreadable):
        checks["memory_back"] = _check(NOT_MEASURABLE, f"Windows memory can't be read: "
                                                       f"{sample.reason}")
    else:
        over = int(sample["used_mb"]) - baseline.used_mb
        checks["memory_back"] = _check(
            PASS if over <= MEMORY_BACK_MB else FAIL,
            f"Windows reports {sample['used_mb']:,} MiB used, {over:+,} MiB from the idle "
            f"baseline's {baseline.used_mb:,} (at most {MEMORY_BACK_MB} above)",
            used_mb=int(sample["used_mb"]), baseline_mb=baseline.used_mb)
    return checks


def set_owner_tasks(ctx: StepContext, tasks: Sequence[dict[str, Any]]) -> None:
    """The wrap-up's owner tasks replace the ones an earlier wrap-up recorded."""
    ctx.window.data["owner_time"] = [t for t in ctx.window.data.get("owner_time", [])
                                     if not (isinstance(t, dict)
                                             and t.get("source") == "wrap_up")] + list(tasks)


def close_window(ctx: StepContext) -> None:
    """``window.json`` closed with every other step's state, and the note drafted
    (``note-draft.md`` in the window's folder; ``report`` writes the research note)."""
    states = {name: ctx.window.state(name) for name in ctx.plan.names()
              if name != ctx.step.name}
    ctx.window.data["closed"] = {"at": instant(), "by": ctx.step.name, "states": states}
    ctx.window.save()
    text, _ = draft_note(ctx.runner.library_root, chain(ctx.runner.library_root, ctx.window_id))
    write_text_atomic(ctx.window.folder / NOTE_DRAFT, text)


def end_with_checks(checks: Mapping[str, Mapping[str, Any]]) -> None:
    """``fail`` when a check failed, else ``not_measurable`` when one couldn't be measured."""
    failed = [name for name, c in checks.items() if c["state"] == FAIL]
    if failed:
        raise StepFailed("; ".join(f"{name}: {checks[name]['detail']}" for name in failed))
    unmeasured = [name for name, c in checks.items() if c["state"] == NOT_MEASURABLE]
    if unmeasured:
        raise StepNotMeasurable("; ".join(f"{name}: {checks[name]['detail']}"
                                          for name in unmeasured))


def w1_wrap_up(ctx: StepContext) -> None:
    """§17.4 wrap_up: no VoxPop process left, the lease free, Windows memory back within 256 MiB
    of the idle baseline, the decisions and the owner's after-window tasks recorded,
    ``window.json`` closed and the note drafted (``note-draft.md`` in the window's folder;
    ``report`` writes the research note)."""
    checks = wrap_up_checks(ctx)
    kit = kit_info(ctx)
    placement = record_nq_placement(ctx)
    tasks = []
    for task, what, minutes in OWNER_TASKS:
        state = "waiting"
        if task == "label_check" and kit.get("mode") != KIT_MODE:
            state = "not_run (no kit: H isn't recorded, D13)"
        tasks.append({"task": task, "what": what, "estimate_min": minutes, "state": state,
                      "source": "wrap_up"})
    set_owner_tasks(ctx, tasks)
    close_window(ctx)
    ctx.measure(checks=checks, nq_placement=placement.get("placement") or placement["state"],
                owner_tasks=len(tasks), note=NOTE_DRAFT)
    end_with_checks(checks)


async def w1_canary(ctx: StepContext) -> None:
    """The plan's canary, before GPU steps continue after a device incident: a fresh
    ``chatterbox`` host, one short line, §10.9.7's TTS check."""
    host = ctx.host("chatterbox")
    await host.load(W1_EN)
    done = await host.generate({"model_key": W1_EN, "voice_key": None, "text": inc.CANARY_TEXT,
                                "language": TTS_LANGUAGE, "seed": inc.CANARY_SEED, "params": {},
                                "out_wav": str(ctx.scratch / inc.CANARY_WAV)})
    check, _ = inc.check_tts_canary(done["out_wav"])
    ctx.measure(canary=check.as_record(), gen_s=done.get("gen_s"), rtf=done.get("rtf"))
    ctx.save_output(done["out_wav"], "canary")
    if not check.passed:
        raise StepFailed(f"the canary failed: {check.reason}")


def build_plan(plan: Plan, bodies: Mapping[str, StepBody], *,
               canary: Step | None = None) -> Plan:
    """``plan`` with ``bodies`` attached to its steps (and its canary)."""
    unknown = sorted(set(bodies) - set(plan.names()))
    if unknown:
        raise ValueError(f"plan {plan.name} has no step {', '.join(unknown)}")
    steps = tuple(dataclasses.replace(s, body=bodies[s.name]) if s.name in bodies else s
                  for s in plan.steps)
    return dataclasses.replace(plan, steps=steps,
                               canary=canary if canary is not None else plan.canary)


W1_BODIES: Final[dict[str, StepBody]] = {
    "preflight": w1_preflight, "idle_baseline": w1_idle_baseline,
    "parity_smoke": w1_parity_smoke, "golden_a": w1_golden_a, "golden_b": w1_golden_b,
    "known_bad": w1_known_bad, "nq_gpu": w1_nq_gpu, "nq_cpu": w1_nq_cpu,
    "v2_smoke": w1_v2_smoke, "wrap_up": w1_wrap_up,
}
W1_CANARY: Final = Step("canary", "a fresh chatterbox host and one short line (§10.9.7)", 3,
                        gpu=True, body=w1_canary, unit=_W1)

# ---------------------------------------------------------------------------
# Window 2's steps (§17.5, §17.6; M0-PLAN D14, D21, D22)
# ---------------------------------------------------------------------------
#
# The bodies of plan w2, attached in ``RUN_PLANS``. A spike runs its engine in processes this
# tool starts itself, never through ``ctx.host()``: the engine's spike script (an in-process
# engine), or a model server with the spike script as its client (ZONOS3's two paths). Each such
# process starts through the server shim (§8.14), from the run's main thread: it leads its own
# process group and session, has PDEATHSIG SIGTERM and the ownership marker, holds the step's
# lease OFD (``--lease-fd``, ``VOXPOP_LEASE_FD``) and runs in an environment built from nothing
# for its engine (§14.8's host settings, plus the per-environment settings its lock names in
# ``host_env``). The guard runs before every process that creates a CUDA context (a spike script
# or a server; a client doesn't). A process is stopped by SIGTERM to its process group, then a
# wait until every process of the group and every descendant seen has exited: never a kill. One
# that doesn't exit is hung (§10.4): the window stops and the lease stays held through its OFD.
# Between two GPU processes of a step VRAM settles (§10.9.5); after the last one the runner
# settles from the reading taken just before it stopped.
#
# The spike script contract. The w2-env units write ``tools/spike/spike_<engine>.py`` from the
# pinned package's own documentation (§17.5 prep 4); this tool runs, in the engine's environment:
#
#     <env python> -s spike_<engine>.py --job <job.json> --result <result.json>
#     <env python> -s spike_zonos3.py --server-argv --job <job.json>
#
# The first renders the job's lines, in process or as the server's client, and writes the result
# (also after a failure, when it can); the second prints the server's command line as a JSON
# array on stdout and touches no GPU. ``spike_job`` documents the job and ``read_result`` the
# result. Each attempt keeps its job, result and process logs in ``<step>/attempt-<k>/``, and its
# outputs as ``<step>/a<k>.<line>.flac``. The record is ``spikes/<record>.json`` (§17.6, schema
# 1; ZONOS3's two paths have one each, D21), copied to ``<step>/spike.json``. A verdict stays
# provisional until ``judge`` has heard p01: works needs WER 0.15 or lower by the M0 judge.

SPIKES_DIR: Final = "spikes"
SPIKE_SCRIPTS_DIR: Final = config.REPO_DIR / "tools" / "spike"
MODELS_LOCK_FILE: Final = config.REPO_DIR / "setup" / "models.lock.json"
GGML_BUILD_FILE: Final = config.REPO_DIR / "setup" / "envs" / "zonos3" / "ggml-build.json"
SPIKE_COPY_FILE: Final = "spike.json"            # the step folder's copy of its record
JOB_FILE: Final = "job.json"
RESULT_FILE: Final = "result.json"
CACHES_FILE: Final = "caches.json"
JUDGE_FILE: Final = "judge.json"
IN_PROCESS: Final = "in_process"
CUDA_SERVER: Final = "cuda_server"
GGML_CUDA: Final = "ggml_cuda"
WORKS: Final = "works"
WORKS_WITH_OVERRIDES: Final = "works_with_overrides"
BLOCKED: Final = "blocked"
VERDICTS: Final = (WORKS, WORKS_WITH_OVERRIDES, BLOCKED)
TIMEBOX: Final = "timebox"                       # §17.6: the reason of a step whose cap was reached
ATTEMPT_WORKS: Final = "works"
ATTEMPT_FAILED: Final = "failed"
ATTEMPT_INCIDENT: Final = "incident"
ATTEMPT_HUNG: Final = "hung"
WER_BAR: Final = 0.15                            # §17.6: intelligible at WER 0.15 or lower
SERVER_CUDA_MIN_MB: Final = 500                  # §17.6: a server's device-wide delta while it runs
LINE_MIN_S: Final = 1.0                          # §17.6: g01 at least 1 s long
MEMORY_RATIO_FIRST: Final = 0.5                  # §17.5: upstream's, on the otherwise idle card
COMPILE_JOBS: Final = 4                          # §17.5: JIT compiles at most 4 jobs
CUDA_ARCH: Final = "120"
SPIKE_PORTS: Final = {CUDA_SERVER: 8686, GGML_CUDA: 8687}
SPIKE_EXIT_S: Final = 120.0                      # a stopped spike process's bound; then it is hung
SERVER_ARGV_TIMEOUT_S: Final = 120.0
SPIKE_LINES: Final = ("g01", "p01")              # §17.5: one warm-up render of g01, then p01
SPIKE_LANGUAGE: Final = "en"
W2_ENVS: Final = ("chatterbox-v3", "qwen3tts", "voxcpm2", "zonos3", "nq")
CACHE_ROOTS: Final = (".cache", ".nv", ".triton")
CACHE_LIST_MAX: Final = 200_000
CACHE_LEAKS_KEPT: Final = 50                     # the record keeps this many; caches.json has all
LOG_TAIL_BYTES: Final = 65536


@dataclass(frozen=True)
class Override:
    """One documented override (§17.6). ``kind``: ``env`` goes into the process's environment
    (its environment's lock must name it in ``host_env``, or the shim drops it); ``flag`` onto
    the server's command line (the spike script builds it); ``setting`` is applied by the spike
    script."""

    name: str
    value: str
    why: str
    kind: str = "setting"

    def record(self) -> dict[str, str]:
        return {"name": self.name, "value": self.value, "why": self.why, "kind": self.kind}


@dataclass(frozen=True)
class SpikeSpec:
    """One row of §17.5's table. ``attempts``: the override sets tried in order (an empty set is
    the stock settings). ``piece_chars``: p01 split at sentence ends into pieces of at most this
    (``0``: one call; ``None``: the script splits, as its documentation advises). ``budget_h``:
    §17.6's preparation timebox. ``record``: ``spikes/<record>.json`` (D21)."""

    step: str
    engine: str
    env: str
    path: str
    record: str
    script: str
    model_key: str
    weights: str
    cap_min: float
    budget_h: float
    attempts: tuple[tuple[Override, ...], ...]
    piece_chars: int | None = None
    parity_params: bool = False
    prep_unit: str = ""
    next_steps: str = "M4: another torch or attention backend, or a patch to the pinned package"


_TF32: Final = Override("tf32", "on", "parity's setting: TF32 matmuls on CUDA (§17.5)")
_WATERMARK: Final = Override("watermarker_device", "cuda",
                             "the watermarker on CUDA, as parity has it (§17.5)")
_OPTIMIZE_OFF: Final = Override("optimize", "off",
                                "its optimize step off, after the stock settings failed (§17.5)")
_FLA: Final = Override("FLA_TILELANG", "0",
                       "the TileLang kernels are Hopper-only; off on sm_120 (PLAN §7)", "env")
_SONIC: Final = Override("ZONOS3_USE_TRAINING_SONIC_EXPERTS", "0",
                         "the training sonic-experts kernels off on sm_120 (PLAN §7)", "env")
_ATTN_FI: Final = Override("--attn", "fi",
                           "FlashInfer attention after the default failed; LACI needs fa (§17.5)",
                           "flag")

#: §17.5's spikes, in the window's order.
SPIKES: Final[tuple[SpikeSpec, ...]] = (
    SpikeSpec("spike_chatterbox_v3", "chatterbox-v3", "chatterbox-v3", IN_PROCESS,
              "chatterbox-v3", "spike_chatterbox_v3.py", "chatterbox-mtl-v3", "chatterbox", 45, 4,
              ((), (_TF32, _WATERMARK)), piece_chars=350, parity_params=True,
              prep_unit="w2-env-chatterbox-v3"),
    SpikeSpec("spike_qwen3tts", "qwen3tts", "qwen3tts", IN_PROCESS, "qwen3tts",
              "spike_qwen3tts.py", "qwen3-tts-base", "qwen3-tts-base", 45, 4, ((),),
              piece_chars=0, prep_unit="w2-env-qwen3tts"),
    SpikeSpec("spike_voxcpm2", "voxcpm2", "voxcpm2", IN_PROCESS, "voxcpm2", "spike_voxcpm2.py",
              "voxcpm2", "voxcpm2", 45, 4, ((), (_OPTIMIZE_OFF,)), prep_unit="w2-env-voxcpm2"),
    SpikeSpec("spike_zonos3_cuda", "zonos3", "zonos3", CUDA_SERVER, "zonos3-cuda_server",
              "spike_zonos3.py", "zonos3-mini", "zonos3-mini", 120, 8,
              ((_FLA, _SONIC), (_FLA, _SONIC, _ATTN_FI)), prep_unit="w2-env-zonos3",
              next_steps="the ggml-CUDA path, then M4 (PLAN §15)"),
    SpikeSpec("spike_zonos3_ggml", "zonos3", "zonos3", GGML_CUDA, "zonos3-ggml_cuda",
              "spike_zonos3.py", "zonos3-mini", "zonos3-mini", 90, 8, ((),),
              prep_unit="w2-build-zonos3-ggml", next_steps="M4, or a third window (PLAN §15)"),
)
SPIKE_BY_STEP: Final = {s.step: s for s in SPIKES}


def env_lock_doc(env: str) -> tuple[str | None, dict[str, Any]]:
    """``setup/envs/<env>/env.lock.json``: its SHA-256 and document; ``(None, {})`` when the
    file is missing."""
    try:
        data = (config.REPO_DIR / "setup" / "envs" / env / "env.lock.json").read_bytes()
    except OSError:
        return None, {}
    try:
        doc = json.loads(data)
    except ValueError:
        doc = None
    return hashlib.sha256(data).hexdigest(), doc if isinstance(doc, dict) else {}


def _cap_seconds(spec: SpikeSpec) -> float:
    return spec.cap_min * 60.0


@dataclass
class SpikeTools:
    """Window 2's outside world (§17.5): each environment's interpreter, the spike scripts, the
    environments' locks, ZONOS3's ggml build record, the home whose caches are listed, the
    servers' ports, each step's cap, the bound on a stopped process and the wall clock.
    ``real_spike_tools`` gives the real ones; T0 tests give fakes."""

    python: Callable[[str], str]
    script: Callable[[str], str]
    env_lock: Callable[[str], tuple[str | None, dict[str, Any]]]
    ggml_build: Callable[[], dict[str, Any] | None]
    user_home: Path
    ports: Mapping[str, int] = field(default_factory=lambda: dict(SPIKE_PORTS))
    cap_s: Callable[[SpikeSpec], float] = _cap_seconds
    exit_s: float = SPIKE_EXIT_S
    now: Callable[[], float] = time.time
    argv_timeout_s: float = SERVER_ARGV_TIMEOUT_S


def real_spike_tools(paths: config.Paths) -> SpikeTools:
    """``<install home>/envs/<env>/bin/python``, ``tools/spike/``, the repository's locks, the
    real home's caches, ports 8686 and 8687, and §17.5's caps. Building it runs nothing."""
    return SpikeTools(python=lambda env: str(paths.installs / "envs" / env / "bin" / "python"),
                      script=lambda name: str(SPIKE_SCRIPTS_DIR / name), env_lock=env_lock_doc,
                      ggml_build=lambda: read_json(GGML_BUILD_FILE), user_home=Path.home())


# -- inputs: the weights, the reference, the job ------------------------------------------------

def models_lock_entry(name: str) -> dict[str, Any] | None:
    """``setup/models.lock.json``'s entry ``name`` (its repo and revision), or None."""
    for entry in (read_json(MODELS_LOCK_FILE) or {}).get("models", []):
        if isinstance(entry, dict) and entry.get("name") == name:
            return entry
    return None


def snapshot_dir(paths: config.Paths, weights: str) -> Path | None:
    """``<models>/hf/hub/models--<org>--<repo>/snapshots/<revision>/`` of a locked entry: the
    only place a spike loads weights from (offline)."""
    entry = models_lock_entry(weights) or {}
    repo, rev = str(entry.get("repo") or ""), str(entry.get("revision") or "")
    if "/" not in repo or not rev:
        return None
    return (paths.models_dir / "hf" / "hub" / f"models--{repo.replace('/', '--')}"
            / "snapshots" / rev)


def lock_source(doc: Mapping[str, Any]) -> dict[str, Any] | None:
    """The pinned upstream source an environment's lock records (``source``, or the first of
    ``sources``) as §17.6's ``{"repo", "commit"}``."""
    items: list[Any] = [doc.get("source")]
    if isinstance(doc.get("sources"), list):
        items += doc["sources"]
    for item in items:
        if isinstance(item, Mapping):
            repo = item.get("repo") or item.get("url")
            commit = item.get("commit") or item.get("rev") or item.get("revision")
            if repo or commit:
                return {"repo": repo, "commit": commit}
    return None


def split_passage(text: str, max_chars: int | None) -> list[str] | None:
    """p01's pieces: whole sentences packed in order into pieces of at most ``max_chars`` (a
    longer sentence is a piece of its own); ``0``: one piece; ``None``: the script splits."""
    if max_chars is None:
        return None
    if max_chars == 0:
        return [text]
    pieces: list[str] = []
    current = ""
    for sentence in _rules().sentences(text):
        joined = f"{current} {sentence}" if current else sentence
        if current and len(joined) > max_chars:
            pieces.append(current)
            current = sentence
        else:
            current = joined
    if current:
        pieces.append(current)
    return pieces


def spike_params(spec: SpikeSpec) -> dict[str, Any]:
    """Parity's settings for Chatterbox V3: the registry's defaults for the multilingual model,
    ``language_id`` en (§17.5). The other engines get none: each script's stock settings."""
    if not spec.parity_params:
        return {}
    return {p.key: p.default for p in registry.get_model(W1_V2).params
            if p.key != "seed" and p.default is not None}


def find_reference(ctx: StepContext) -> dict[str, Any] | None:
    """r01 for the clones (§17.5): the owner kit's when this window's preflight accepted it,
    else the newest window 1's ``r01-builtin`` (D13: r01's text on the built-in voice)."""
    kit = kit_info(ctx)
    files = kit.get("files") or {}
    if kit.get("mode") == KIT_MODE and REFERENCE_KEY in files:
        rec = files[REFERENCE_KEY]
        return {"key": REFERENCE_KEY, "mode": KIT_MODE,
                "file": str(Path(kit["folder"]) / rec["file"]), "trim": rec.get("trim"),
                "source": f"kit:{rec['file']}"}
    base = windows_dir(ctx.runner.library_root)
    for window_id in reversed(existing_windows(ctx.runner.library_root, 1)):
        data = read_json(base / window_id / WINDOW_FILE) or {}
        ref = (data.get("decisions") or {}).get("reference") or {}
        if (isinstance(ref, dict) and ref.get("mode") == BUILTIN_MODE and ref.get("file")
                and (base / str(ref["file"])).is_file()):
            return {"key": str(ref.get("key") or "r01-builtin"), "mode": BUILTIN_MODE,
                    "file": str(base / str(ref["file"])), "trim": None,
                    "source": str(ref["file"])}
    return None


def reference_job(ctx: StepContext, ref: Mapping[str, Any]) -> dict[str, Any]:
    """The job's ``reference``: the audio as a 24-bit mono WAV at its own rate in the step's
    scratch (the kit's r01 trimmed to kit-check's span; the file itself is never changed), with
    r01's text and its sentences."""
    data, rate = sf.read(str(ref["file"]), dtype="float64", always_2d=True)
    trim = ref.get("trim") or {}
    a = int(round(float(trim.get("start_s", 0.0)) * rate))
    b = int(round(float(trim.get("end_s", data.shape[0] / rate)) * rate))
    ctx.scratch.mkdir(parents=True, exist_ok=True)
    wav = ctx.scratch / f"{ref['key']}.wav"
    sf.write(str(wav), data[a:b].mean(axis=1), int(rate), format="WAV", subtype="PCM_24")
    text = _texts()[REFERENCE_KEY]
    return {"key": ref["key"], "mode": ref["mode"], "source": ref["source"], "audio": str(wav),
            "sample_rate": int(rate), "duration_s": round((b - a) / rate, 3), "text": text,
            "sentences": _rules().sentences(text)}


def spike_job(ctx: StepContext, spec: SpikeSpec, *, attempt: int, overrides: Sequence[Override],
              reference: Mapping[str, Any], out_dir: Path, lines: Sequence[str],
              server: Mapping[str, Any] | None = None, rest_s: float | None = None
              ) -> dict[str, Any]:
    """The job a spike script gets (schema 1):

    - ``engine``, ``path`` (``in_process``, ``cuda_server``, ``ggml_cuda``), ``env``,
      ``record``, ``step``, ``attempt``;
    - ``model_key``, ``weights``, ``model_rev``, ``repo`` and ``snapshot`` (load offline from
      it, never from the network);
    - ``overrides`` (``{name, value, why, kind}``, applied as their kind says), ``params``
      (parity's settings for Chatterbox V3, else none) and ``language``;
    - ``reference``: r01's audio as a WAV, its ``key`` (``r01``, or ``r01-builtin`` without the
      kit, D13), ``text`` and ``sentences`` (Qwen3-TTS clones from the first two, with their
      exact text);
    - ``lines``: g01 (``role`` warmup), then p01 (``role`` passage, with ``pieces`` when §17.5
      splits it, else null: one call, or as the engine's documentation advises), each with its
      ``seed`` and the ``out_wav`` to write (p01's pieces joined in order);
    - ``rest_s``: seconds loaded and idle after the lines before ``ram.steady_mb`` is read (a
      server is rested by this tool, so a client gets 0);
    - ``cache_dir`` (every compile cache under ``<app home>/cache/<env>/``), ``compile_jobs``
      and ``cuda_arch``;
    - ``server`` (null in process): ``url``, ``host``, ``port``, ``start``, ``memory_ratio``,
      ``started_at`` (the server's start, wall clock, for ``first_start_s``),
      ``ready_timeout_s``, and for ggml ``binary``, ``binary_sha256`` and ``gguf_dir`` (the
      highest-precision GGUF there is the script's choice)."""
    texts = _texts()
    entry = models_lock_entry(spec.weights) or {}
    snapshot = snapshot_dir(ctx.machine.host_paths, spec.weights)
    job_lines = []
    for key in lines:
        role = "warmup" if key == "g01" else "passage"
        job_lines.append({"key": key, "role": role, "text": texts[key],
                          "seed": seeds.probe_seed(f"spike/{spec.record}/{key}", 1),
                          "pieces": split_passage(texts[key], spec.piece_chars)
                          if role == "passage" else None,
                          "out_wav": str(out_dir / f"{key}.wav")})
    return {"schema": SCHEMA, "kind": "spike_job", "window_id": ctx.window_id,
            "step": spec.step, "record": spec.record, "engine": spec.engine, "path": spec.path,
            "env": spec.env, "attempt": attempt, "model_key": spec.model_key,
            "weights": spec.weights, "model_rev": entry.get("revision"), "repo": entry.get("repo"),
            "snapshot": None if snapshot is None else str(snapshot),
            "overrides": [o.record() for o in overrides], "params": spike_params(spec),
            "language": SPIKE_LANGUAGE, "reference": dict(reference), "lines": job_lines,
            "out_dir": str(out_dir),
            "rest_s": ctx.machine.rest_s if rest_s is None else rest_s,
            "cache_dir": str(ctx.machine.host_paths.app_home / "cache" / spec.env),
            "compile_jobs": COMPILE_JOBS, "cuda_arch": CUDA_ARCH,
            "server": None if server is None else dict(server), "written_at": instant()}


def read_result(path: Path) -> dict[str, Any] | None:
    """The spike script's result (schema 1), or None when there is none or it isn't one:

    - ``ok`` (true when every line rendered) and ``error`` (null, or ``{kind, message}``; kind
      ``cuda_fatal`` is a fatal CUDA error, ``server_error`` a server failing mid-request (an
      HTTP 5xx or a dropped connection), else ``load``, ``generate`` or ``other``);
    - ``cuda`` (in process): ``initialized`` (``torch.cuda.is_initialized()`` after load) and
      ``params_on_cuda``;
    - ``sample_rate``: the engine's declared native rate;
    - ``times``: ``first_start_s`` (with any JIT compile), ``jit_s``, ``load_s``, ``warmup_s``;
    - ``lines``: per key ``gen_s`` and ``audio_s``, and p01's ``pieces``;
    - ``vram`` (in process): ``max_memory_reserved_mb``, ``context_mb`` (the device-wide delta
      across the context minus what torch reserved), ``peak_mb``, ``preallocated``;
    - ``ram``: ``load_peak_mb`` (``VmHWM`` after load) and ``steady_mb`` (``VmRSS`` after
      ``rest_s`` loaded and idle);
    - optional ``source`` (``{repo, commit}``), ``model_rev`` and ``notes``."""
    doc = read_json(path)
    return doc if doc is not None and doc.get("schema") == SCHEMA else None


def env_overrides(overrides: Sequence[Override]) -> dict[str, str]:
    return {o.name: o.value for o in overrides if o.kind == "env"}


def override_problems(tools: SpikeTools, spec: SpikeSpec,
                      overrides: Sequence[Override]) -> str | None:
    """An ``env`` override reaches its process only when the environment's lock names it in
    ``host_env``: the shim builds the environment from nothing (§8.14)."""
    names = [o.name for o in overrides if o.kind == "env"]
    if not names:
        return None
    _, lock = tools.env_lock(spec.env)
    host_env = lock.get("host_env") if isinstance(lock.get("host_env"), Mapping) else {}
    missing = [n for n in names if n not in host_env]
    if not missing:
        return None
    return (f"the override {', '.join(missing)} can't reach the {spec.engine} process: "
            f"setup/envs/{spec.env}/env.lock.json's host_env doesn't name it")


def library_ref(ctx: StepContext, path: Path) -> str:
    """§17.6's evidence form: ``library:Lab/gpu-windows/<window>/<step>/<file>``."""
    return "library:" + "/".join((*WINDOWS_REL, _rel(ctx, path)))


# -- the cache listings (§17.5, §0 rule 2) --------------------------------------------------------

def list_caches(home: Path) -> dict[str, Any]:
    """``~/.cache``, ``~/.nv`` and ``~/.triton``: each entry's kind (``d``, ``f``, ``l``), size
    and modification time, from ``lstat`` (links aren't followed); at most ``CACHE_LIST_MAX``
    entries."""
    entries: dict[str, list[Any]] = {}
    roots: dict[str, bool] = {}
    truncated = False
    for root in CACHE_ROOTS:
        base = Path(home) / root
        roots[root] = base.exists()
        if not roots[root] or truncated:
            continue
        try:
            st = base.lstat()
            entries[root] = ["l" if statmod.S_ISLNK(st.st_mode) else "d", st.st_size,
                             st.st_mtime_ns]
        except OSError:
            continue
        for dirpath, dirnames, filenames in os.walk(base, followlinks=False):
            for name in (*dirnames, *filenames):
                if len(entries) >= CACHE_LIST_MAX:
                    truncated = True
                    break
                path = Path(dirpath) / name
                try:
                    st = path.lstat()
                except OSError:
                    continue
                kind = ("d" if statmod.S_ISDIR(st.st_mode) else
                        "l" if statmod.S_ISLNK(st.st_mode) else "f")
                entries[path.relative_to(home).as_posix()] = [kind, st.st_size, st.st_mtime_ns]
            if truncated:
                break
    return {"home": str(home), "at": instant(), "roots": roots, "count": len(entries),
            "truncated": truncated, "entries": entries}


def cache_leaks(before: Mapping[str, Any], after: Mapping[str, Any]) -> list[dict[str, Any]]:
    """What a spike left in the caches: every entry that is new, and every file or link whose
    size or modification time changed (a directory's own time changes with its files)."""
    old = before.get("entries") or {}
    out = []
    for rel, (kind, size, mtime) in sorted((after.get("entries") or {}).items()):
        prev = old.get(rel)
        if prev is None:
            out.append({"path": f"~/{rel}", "change": "new", "kind": kind, "size": size})
        elif kind != "d" and list(prev) != [kind, size, mtime]:
            out.append({"path": f"~/{rel}", "change": "changed", "kind": kind, "size": size})
    return out


# -- the processes ---------------------------------------------------------------------------------

def proc_table(proc_root: Path = Path("/proc")) -> dict[int, tuple[int, int, str, int]]:
    """Every process: ``pid -> (ppid, pgid, state, start ticks)`` from ``/proc/<pid>/stat``."""
    out: dict[int, tuple[int, int, str, int]] = {}
    try:
        names = os.listdir(proc_root)
    except OSError:
        return out
    for name in names:
        if not name.isdigit():
            continue
        try:
            text = (proc_root / name / "stat").read_text(encoding="utf-8", errors="replace")
            fields = text[text.rfind(")") + 2:].split()
            out[int(name)] = (int(fields[1]), int(fields[2]), fields[0], int(fields[19]))
        except (OSError, ValueError, IndexError):
            continue
    return out


def _alive(state: str) -> bool:
    return state not in ("Z", "X")


def _signame(number: int) -> str:
    try:
        return signal.Signals(number).name
    except ValueError:
        return f"signal {number}"


def _tail_text(path: Path) -> str:
    try:
        with open(path, "rb") as fh:
            fh.seek(0, os.SEEK_END)
            fh.seek(max(0, fh.tell() - LOG_TAIL_BYTES))
            return fh.read().decode("utf-8", "replace")
    except OSError:
        return ""


def log_tail(path: Path, limit: int = 600) -> str:
    """The last lines of a process log, redacted, on one line."""
    lines = [line.strip() for line in _tail_text(path).splitlines() if line.strip()]
    text = " | ".join(lines[-6:])
    return redact.redact_text(text[-limit:]) if text else "(the log is empty)"


def cuda_marker(path: Path) -> str | None:
    """The last line of a process log that shows a fatal CUDA error (§8.12.3's markers; an
    out-of-memory error isn't fatal), or None."""
    for line in reversed(_tail_text(path).splitlines()):
        if "out of memory" in line.lower():
            continue
        if any(marker in line for marker in P.CUDA_ERROR_MARKERS):
            return redact.redact_text(line.strip()[:300])
    return None


class SpikeProc:
    """One process of a spike (a spike script, a server or a client), started through the
    server shim (§8.14). ``stop`` sends SIGTERM to its process group once and waits until every
    process of the group, and every descendant seen, has exited; it never kills. One still
    running after ``SpikeTools.exit_s`` is hung, and is left running for the owner."""

    def __init__(self, ctx: StepContext, *, name: str, role: str, env: str, argv: Sequence[str],
                 log_path: Path, extra_env: Mapping[str, str] | None = None) -> None:
        self.ctx = ctx
        self.name = name
        self.role = role                       # spike, server or client
        self.env = env
        self.argv = [str(a) for a in argv]
        self.log_path = log_path
        self.extra_env = dict(extra_env or {})
        self.proc: subprocess.Popen[bytes] | None = None
        self.started_at: float | None = None   # wall clock
        self.seen: dict[int, int] = {}         # pid -> start ticks: the group and descendants
        self.hwm_mb: dict[int, float] = {}     # VmHWM per process, the largest read
        self.rss_mb: dict[int, float] = {}     # VmRSS per running process, the latest
        self.signals: list[dict[str, Any]] = []
        self.stop_reason: str | None = None
        self.exit_after_s: float | None = None
        self.hung = False
        self.left_running: list[int] = []

    @property
    def pid(self) -> int | None:
        return None if self.proc is None else self.proc.pid

    @property
    def returncode(self) -> int | None:
        return None if self.proc is None else self.proc.poll()

    def command(self) -> list[str]:
        tools = self.ctx.machine.spikes
        assert tools is not None and self.ctx.lease_fd is not None
        return [tools.python(self.env), "-s", "-m", server_shim.MODULE,
                "--home", str(self.ctx.machine.host_paths.app_home), "--host", self.env,
                "--lease-fd", str(self.ctx.lease_fd), "--", *self.argv]

    def environment(self) -> dict[str, str]:
        """What the shim inherits: this process's environment without credentials (the shim
        keeps only ``USER``, ``LOGNAME``, ``VOXPOP_*`` and the lock's ``host_env`` names), the
        lock's ``host_env`` values as the engine gives them to hosts, the attempt's ``env``
        overrides, the install home and the model cache."""
        tools = self.ctx.machine.spikes
        assert tools is not None
        paths = self.ctx.machine.host_paths
        env = {k: v for k, v in os.environ.items() if not credentials.is_credential_name(k)}
        _, lock = tools.env_lock(self.env)
        host_env = lock.get("host_env") if isinstance(lock.get("host_env"), Mapping) else {}
        env.update({str(k): str(v) for k, v in host_env.items()})
        env.update(self.extra_env)
        env.update({"VOXPOP_HOME": str(paths.installs), "VOXPOP_MODELS": str(paths.models_dir),
                    P.PARENT_PID_ENV: str(os.getpid())})
        return env

    def start(self) -> None:
        """Start the shim from the run's main thread (the step's event loop): PDEATHSIG follows
        the thread that forked, which must outlive the process (lesson P3). The process shares
        the step's lease OFD; it never takes the lock itself."""
        if self.ctx.lease_fd is None:
            raise StepFailed(f"step {self.ctx.step.name} holds no lease: it can't start the "
                             f"{self.name}")
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.log_path, "ab") as log:
            self.proc = subprocess.Popen(self.command(), cwd=config.ENGINE_DIR,
                                         env=self.environment(), stdin=subprocess.DEVNULL,
                                         stdout=log, stderr=log,
                                         pass_fds=(self.ctx.lease_fd,), close_fds=True)
        self.started_at = time.time()
        ticks = lease.start_ticks(self.proc.pid)
        if ticks is not None:
            self.seen[self.proc.pid] = ticks
        self.ctx.procs.append(self)
        self.ctx.log_host(f"[gpu_window] started the {self.name}, pid {self.proc.pid}, through "
                          f"the shim: {shlex_join(self.argv)}")

    def _members(self, table: Mapping[int, tuple[int, int, str, int]]) -> set[int]:
        """Running processes of the group (pgid = the shim's pid, after its setsid) and the
        process's descendants."""
        if self.proc is None:
            return set()
        root = self.proc.pid
        members = {pid for pid, (_, pgid, state, _) in table.items()
                   if pgid == root and _alive(state)}
        if root in table and _alive(table[root][2]):
            members.add(root)
        children: dict[int, list[int]] = {}
        for pid, (ppid, _, _, _) in table.items():
            children.setdefault(ppid, []).append(pid)
        stack = [root, *members]
        while stack:
            for child in children.get(stack.pop(), ()):
                if child not in members and _alive(table[child][2]):
                    members.add(child)
                    stack.append(child)
        return members

    def sample(self, table: Mapping[int, tuple[int, int, str, int]] | None = None) -> None:
        """Note the group's processes and descendants, and their ``VmHWM`` and ``VmRSS``."""
        if self.proc is None:
            return
        table = proc_table() if table is None else table
        members = self._members(table)
        for pid in members:
            self.seen[pid] = table[pid][3]
            hwm, rss = proc_status_mb(pid, "VmHWM"), proc_status_mb(pid, "VmRSS")
            if hwm is not None:
                self.hwm_mb[pid] = max(self.hwm_mb.get(pid, 0.0), hwm)
            if rss is not None:
                self.rss_mb[pid] = rss
        for pid in [p for p in self.rss_mb if p not in members]:
            del self.rss_mb[pid]

    def running(self) -> list[int]:
        """The group's processes and the descendants seen that still run (zombies don't). The
        process itself runs until ``waitpid`` has reaped it: one still exiting may already be
        missing from ``/proc``."""
        if self.proc is None:
            return []
        reaped = self.proc.poll() is not None
        table = proc_table()
        self.sample(table)
        alive = {pid for pid, ticks in self.seen.items()
                 if pid in table and table[pid][3] == ticks and _alive(table[pid][2])}
        alive |= {pid for pid, (_, pgid, state, _) in table.items()
                  if pgid == self.proc.pid and _alive(state)}
        if not reaped:
            alive.add(self.proc.pid)
        return sorted(alive)

    def signal_term(self) -> None:
        """SIGTERM to the process group (§17.5), once; never a kill. A shim that hasn't called
        ``setsid()`` yet gets it alone; this tool's own group is never signalled."""
        assert self.proc is not None
        pid = self.proc.pid
        try:
            pgid: int | None = os.getpgid(pid)
        except ProcessLookupError:
            pgid = None                          # the leader is gone; its group may live on
        target = "process_group"
        try:
            if pgid is None or (pgid == pid and pgid != os.getpgrp()):
                os.killpg(pid, signal.SIGTERM)
            else:
                os.kill(pid, signal.SIGTERM)
                target = "process"
        except ProcessLookupError:
            target = "nothing left"
        self.signals.append({"at": instant(), "signal": "SIGTERM", "to": target, "pgid": pid})

    async def stop(self, reason: str) -> bool:
        """SIGTERM to the group (if anything of it runs) and the wait; True when nothing runs.
        Called again (the runner stops every process at the step's end), it sends nothing new."""
        if self.proc is None:
            return True
        start = time.monotonic()
        if not self.running():
            return True
        if not self.signals:
            self.stop_reason = reason
            self.signal_term()
        tools = self.ctx.machine.spikes
        bound = 1.0 if self.hung or tools is None else tools.exit_s
        while True:
            alive = self.running()
            if not alive:
                if self.exit_after_s is None:
                    self.exit_after_s = round(time.monotonic() - start, 3)
                self.hung = False
                self.left_running = []
                return True
            if time.monotonic() - start >= bound:
                self.hung = True
                self.left_running = alive
                return False
            await asyncio.sleep(0.05)

    def as_record(self) -> dict[str, Any]:
        return {"name": self.name, "role": self.role, "pid": self.pid,
                "returncode": self.returncode, "signals": list(self.signals),
                "stop_reason": self.stop_reason, "exit_after_s": self.exit_after_s,
                "hung": self.hung, "left_running": list(self.left_running),
                "processes_seen": len(self.seen),
                "ram_hwm_mb": round(sum(self.hwm_mb.values()), 1) if self.hwm_mb else None,
                "log": self.log_path.name}


def shlex_join(argv: Sequence[str]) -> str:
    import shlex
    return shlex.join([str(a) for a in argv]).replace("\n", "\\n")


class DeviceWatch:
    """WSL's device memory around a spike's GPU process (§17.5's device-wide delta): the
    reading before it starts, the peak, the last reading while it ran and the first after it
    ended. Every reading also goes into the runner's history."""

    def __init__(self, ctx: StepContext) -> None:
        self.ctx = ctx
        self.before_mb: int | None = None
        self.peak_mb: int | None = None
        self.alive_mb: int | None = None
        self.after_mb: int | None = None

    async def read(self) -> dict[str, Any] | None:
        reading = await asyncio.to_thread(self.ctx.machine.readings.device.read)
        self.ctx.runner.history.note(reading)
        return None if isinstance(reading, gpu.Unreadable) else dict(reading)

    def _peak(self, used: int) -> None:
        self.peak_mb = used if self.peak_mb is None else max(self.peak_mb, used)

    async def start(self) -> None:
        reading = await self.read()
        if reading is not None:
            self.before_mb = int(reading["used_mb"])

    async def tick(self) -> None:
        reading = await self.read()
        if reading is not None:
            self.alive_mb = int(reading["used_mb"])
            self._peak(self.alive_mb)

    async def ended(self) -> None:
        reading = await self.read()
        if reading is not None:
            self.after_mb = int(reading["used_mb"])
            self._peak(self.after_mb)

    @property
    def delta_mb(self) -> int | None:
        if self.peak_mb is None or self.before_mb is None:
            return None
        return max(0, self.peak_mb - self.before_mb)

    def settle_inputs(self) -> tuple[int | None, int | None]:
        """The settle's ``before_mb`` (the device while the process held its memory) and
        ``host_mb`` (what it held then, over the reading before it started)."""
        held = [v for v in (self.alive_mb, self.after_mb) if v is not None]
        if not held:
            return None, None
        top = max(held)
        return top, None if self.before_mb is None else max(0, top - self.before_mb)


async def wait_procs(ctx: StepContext, watch: DeviceWatch, main: SpikeProc, *,
                     others: Sequence[SpikeProc] = (), deadline: float) -> str:
    """Watch until ``main`` exits (``exited``), one of ``others`` exits first (``died``) or
    the cap is reached (``timebox``), sampling the device and the processes' memory."""
    interval = max(0.02, ctx.machine.telemetry_interval_s)
    while True:
        await watch.tick()
        table = await asyncio.to_thread(proc_table)
        for proc in (main, *others):
            proc.sample(table)
        if main.returncode is not None:
            return "exited"
        if any(p.returncode is not None for p in others):
            return "died"
        if time.monotonic() >= deadline:
            return TIMEBOX
        await asyncio.sleep(interval)


def classify_end(proc: SpikeProc, result: Mapping[str, Any] | None, *,
                 gpu_process: bool) -> tuple[str | None, str | None]:
    """How a spike process ended: ``(incident kind, why)`` for a fatal CUDA error (its result
    says so, or the log of a GPU process that failed shows one), a server failing mid-request
    (the client's result says so: §17.5's HTTP 5xx or dropped connection), or a GPU process that
    died by a signal VoxPop didn't send (§10.9.1); ``(None, why)`` for an ordinary failure;
    ``(None, None)`` when it ended well."""
    error = (result or {}).get("error")
    kind = error.get("kind") if isinstance(error, Mapping) else None
    message = str(error.get("message") or "") if isinstance(error, Mapping) else ""
    rc = proc.returncode
    if kind == "cuda_fatal":
        return inc.CUDA_ERROR, f"a fatal CUDA error in the {proc.name}: {message}"
    if kind == "server_error":
        return inc.SERVER_ERROR, f"the server failed mid-request: {message}"
    if gpu_process and rc is not None and rc < 0 and not proc.signals:
        return inc.HOST_DIED, f"the {proc.name} died by {_signame(-rc)}"
    if gpu_process and (rc != 0 or result is None or result.get("ok") is not True):
        marker = cuda_marker(proc.log_path)
        if marker is not None:
            return inc.CUDA_ERROR, f"a fatal CUDA error in the {proc.name}'s log: {marker}"
    if result is None:
        return None, f"the {proc.name} wrote no result (exit {rc}): {log_tail(proc.log_path)}"
    if result.get("ok") is not True:
        return None, (f"{kind or 'error'}: {message}" if message else
                      f"the {proc.name} reported a failure (exit {rc})")
    if rc != 0:
        return None, f"the {proc.name} exited {rc} after reporting success"
    return None, None


def cuda_confirmed(spec: SpikeSpec, result: Mapping[str, Any] | None,
                   watch: DeviceWatch) -> str | None:
    """§17.6's CUDA check, or why it fails: in process, the model's parameters on CUDA and
    ``torch.cuda.is_initialized()`` after load; for a server, a device-wide delta of 500 MiB or
    more while it ran."""
    if spec.path == IN_PROCESS:
        cuda = (result or {}).get("cuda") or {}
        if cuda.get("initialized") is True and cuda.get("params_on_cuda") is True:
            return None
        return (f"CUDA not confirmed: torch.cuda.is_initialized() {cuda.get('initialized')}, "
                f"parameters on CUDA {cuda.get('params_on_cuda')}")
    delta = watch.delta_mb
    if delta is not None and delta >= SERVER_CUDA_MIN_MB:
        return None
    return (f"CUDA not confirmed: the device-wide delta while the server ran was {delta} MiB "
            f"(at least {SERVER_CUDA_MIN_MB} MiB)")


def save_lines(ctx: StepContext, job: Mapping[str, Any], result: Mapping[str, Any] | None, *,
               prefix: str, strict: bool) -> tuple[list[str], dict[str, dict[str, Any]]]:
    """Each line's WAV as ``<step>/<prefix>.<key>.flac`` (24-bit at its native rate), and
    §17.6's checks on them: finite, non-empty, at the declared native rate, g01 at least 1 s.
    ``strict`` False (the process already failed): keep what exists, report nothing more."""
    failures: list[str] = []
    saved: dict[str, dict[str, Any]] = {}
    declared = (result or {}).get("sample_rate")
    rate_ok = isinstance(declared, int) and not isinstance(declared, bool) and declared > 0
    if strict and not rate_ok:
        failures.append(f"the result declares no native sample rate ({declared!r})")
    for line in job["lines"]:
        key = line["key"]
        wav = Path(line["out_wav"])
        if not wav.is_file():
            if strict:
                failures.append(f"{key}: no output")
            continue
        try:
            rec = ctx.save_output(wav, f"{prefix}.{key}")
        except StepFailed as exc:
            failures.append(f"{key}: {exc.reason}")
            continue
        except (OSError, RuntimeError, ValueError) as exc:
            failures.append(f"{key}: unreadable audio ({type(exc).__name__}: {exc})")
            continue
        saved[key] = {**rec, "key": key, "path": _rel(ctx, ctx.dir / rec["file"])}
        if rate_ok and rec["sample_rate"] != declared:
            failures.append(f"{key}: {rec['sample_rate']} Hz, not the declared {declared} Hz")
        if line["role"] == "warmup" and rec["duration_s"] < LINE_MIN_S:
            failures.append(f"{key} lasts {rec['duration_s']:.2f} s, under {LINE_MIN_S:g} s")
    return failures, saved


def _number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        return None
    return value


def passage_measurements(job: Mapping[str, Any], saved: Mapping[str, Mapping[str, Any]],
                         result: Mapping[str, Any] | None) -> dict[str, Any] | None:
    """§17.6's ``passage``: p01's size, pieces, audio and generation time, and the RTF
    (generation time ÷ audio duration, summed over pieces); WER and CER come from ``judge``."""
    line = next((ln for ln in job["lines"] if ln["role"] == "passage"), None)
    if line is None or line["key"] not in saved:
        return None
    rec = saved[line["key"]]
    res = ((result or {}).get("lines") or {}).get(line["key"]) or {}
    gen_s = _number(res.get("gen_s"))
    audio_s = float(rec["duration_s"])
    pieces = res.get("pieces")
    if not (isinstance(pieces, int) and not isinstance(pieces, bool)):
        pieces = len(line["pieces"]) if line.get("pieces") else None
    return {"key": line["key"], "chars": len(line["text"]), "words": count_words(line["text"]),
            "pieces": pieces, "audio_s": round(audio_s, 3), "gen_s": gen_s,
            "rtf": round(gen_s / audio_s, 4) if gen_s is not None and audio_s > 0 else None,
            "wer": None, "cer": None, "file": rec["path"]}


def spike_measurements(spec: SpikeSpec, job: Mapping[str, Any],
                       saved: Mapping[str, Mapping[str, Any]], result: Mapping[str, Any] | None,
                       watch: DeviceWatch, proc: SpikeProc, *,
                       steady_mb: float | None = None, ratio: float | None = None
                       ) -> dict[str, Any]:
    """§17.6's ``measurements`` of one start: CUDA, the times, the native rate, p01, peak VRAM
    (in process: ``max_memory_reserved`` plus the context; a server: the device-wide delta,
    pre-allocation flagged) and RAM at the loading peak (``VmHWM``, summed over a server's
    process group) and at rest."""
    result = result or {}
    times = result.get("times") or {}
    vram = result.get("vram") or {}
    ram = result.get("ram") or {}
    cuda = result.get("cuda") or {}
    warm = ((result.get("lines") or {}).get("g01") or {}).get("gen_s")
    out: dict[str, Any] = {
        "cuda_ok": cuda_confirmed(spec, result, watch) is None,
        "first_start_s": times.get("first_start_s"), "jit_s": times.get("jit_s"),
        "load_s": times.get("load_s"),
        "warmup_s": times.get("warmup_s") if times.get("warmup_s") is not None else warm,
        "sample_rate": result.get("sample_rate"),
        "passage": passage_measurements(job, saved, result),
        "device_before_mb": watch.before_mb, "device_peak_mb": watch.peak_mb,
        "device_delta_mb": watch.delta_mb}
    hwm = round(sum(proc.hwm_mb.values()), 1) if proc.hwm_mb else None
    if spec.path == IN_PROCESS:
        peak = _number(vram.get("peak_mb"))
        reserved, context = (_number(vram.get("max_memory_reserved_mb")),
                             _number(vram.get("context_mb")))
        if peak is None and reserved is not None and context is not None:
            peak = round(reserved + context, 1)
        out.update(cuda={"initialized": cuda.get("initialized"),
                         "params_on_cuda": cuda.get("params_on_cuda")},
                   vram_peak_mb=peak, vram_method="in_process",
                   vram_preallocated=vram.get("preallocated"),
                   max_memory_reserved_mb=reserved, context_mb=context,
                   ram_load_peak_mb=_number(ram.get("load_peak_mb")) or hwm,
                   ram_steady_mb=_number(ram.get("steady_mb")), rest_s=job.get("rest_s"))
    else:
        pre = vram.get("preallocated")
        out.update(vram_peak_mb=watch.delta_mb, vram_method="device_delta",
                   vram_preallocated=pre if isinstance(pre, bool) else
                   (True if ratio is not None else None),
                   memory_ratio=ratio, ram_load_peak_mb=hwm, ram_steady_mb=steady_mb,
                   processes=len(proc.seen))
    return out


async def server_argv(ctx: StepContext, spec: SpikeSpec, job_path: Path,
                      log_path: Path) -> tuple[list[str] | None, str | None]:
    """The server's command line from ``spike_zonos3.py --server-argv`` (a JSON array of strings
    on stdout; no GPU), run in the engine's environment; ``(None, why)`` when it can't be had."""
    tools = ctx.machine.spikes
    assert tools is not None
    paths = ctx.machine.host_paths
    base = {k: v for k, v in os.environ.items() if not credentials.is_credential_name(k)}
    try:
        env = hostenv.build(paths, spec.env, spec.env, engine_environ=base,
                            extra={"VOXPOP_MODELS": str(paths.models_dir)})
    except hostenv.EnvNotAllowed as exc:
        return None, f"the {spec.env} environment can't be built: {exc}"
    args = [tools.python(spec.env), "-s", tools.script(spec.script), "--server-argv", "--job",
            str(job_path)]
    try:
        res = await asyncio.to_thread(helpers.run_helper, args, timeout=tools.argv_timeout_s,
                                      env=env, cwd=env["HOME"],
                                      name=f"{spec.script} --server-argv")
    except helpers.HelperError as exc:
        return None, f"--server-argv failed: {exc}"
    write_text_atomic(log_path, decode_output(res.stderr))
    if res.returncode != 0:
        return None, f"--server-argv exited {res.returncode}: {log_tail(log_path)}"
    try:
        argv = json.loads(decode_output(res.stdout))
    except ValueError:
        argv = None
    if not isinstance(argv, list) or not argv or not all(isinstance(a, str) and a for a in argv):
        return None, "--server-argv didn't print a JSON array of strings"
    return argv, None


# -- the attempts ----------------------------------------------------------------------------------

@dataclass
class Attempt:
    """One override set tried (§17.5), with how it ended: ``works``, ``failed``, ``timebox``,
    ``incident`` or ``hung``."""

    number: int
    overrides: tuple[Override, ...]
    state: str = RUNNING
    symptom: str | None = None
    result: dict[str, Any] | None = None
    measurements: dict[str, Any] = field(default_factory=dict)
    outputs: dict[str, dict[str, Any]] = field(default_factory=dict)
    processes: list[dict[str, Any]] = field(default_factory=list)
    starts: list[dict[str, Any]] = field(default_factory=list)
    memory_ratio: dict[str, Any] | None = None
    notes: list[str] = field(default_factory=list)
    gpu_used: bool = False
    folder: str | None = None
    started_at: str = field(default_factory=instant)
    finished_at: str | None = None

    def label(self) -> str:
        names = ", ".join(f"{o.name}={o.value}" for o in self.overrides)
        return f"attempt {self.number} ({names or 'stock settings'})"

    def describe(self) -> str:
        return f"{self.label()}: {self.state}" + (f": {self.symptom}" if self.symptom else "")

    def summary(self) -> dict[str, Any]:
        return {"attempt": self.number, "overrides": [o.record() for o in self.overrides],
                "state": self.state, "symptom": self.symptom, "started_at": self.started_at,
                "finished_at": self.finished_at, "folder": self.folder,
                "outputs": {k: v["path"] for k, v in self.outputs.items()},
                "error": (self.result or {}).get("error"), "processes": self.processes,
                "starts": self.starts, "memory_ratio": self.memory_ratio, "notes": self.notes}


def attempt_dir(ctx: StepContext, number: int, start: int = 1) -> tuple[Path, Path]:
    """``<step>/attempt-<k>[/start-<n>]/`` (job, result, logs) and its scratch (the WAVs)."""
    name = f"attempt-{number}" + (f"/start-{start}" if start > 1 else "")
    folder, out = ctx.dir / name, ctx.scratch / name
    folder.mkdir(parents=True, exist_ok=True)
    out.mkdir(parents=True, exist_ok=True)
    return folder, out


async def in_process_attempt(ctx: StepContext, spec: SpikeSpec, att: Attempt, *,
                             reference: Mapping[str, Any], deadline: float) -> None:
    """One attempt of an in-process engine: the guard, then the spike script through the shim,
    watched until it exits or the cap is reached (then SIGTERM to its process group)."""
    tools = ctx.machine.spikes
    assert tools is not None
    folder, out = attempt_dir(ctx, att.number)
    att.folder = _rel(ctx, folder)
    job = spike_job(ctx, spec, attempt=att.number, overrides=att.overrides, reference=reference,
                    out_dir=out, lines=SPIKE_LINES)
    job_path, result_path = folder / JOB_FILE, folder / RESULT_FILE
    write_json(job_path, job)
    await asyncio.to_thread(ctx.guard_before_context, f"{spec.engine} spike")
    watch = DeviceWatch(ctx)
    await watch.start()
    proc = SpikeProc(ctx, name=f"{spec.engine} spike", role="spike", env=spec.env,
                     argv=[tools.python(spec.env), "-s", tools.script(spec.script),
                           "--job", str(job_path), "--result", str(result_path)],
                     log_path=folder / "spike.log", extra_env=env_overrides(att.overrides))
    att.gpu_used = True
    proc.start()
    try:
        end = await wait_procs(ctx, watch, proc, deadline=deadline)
        if end == TIMEBOX:
            att.state = TIMEBOX
            att.symptom = (f"the {spec.cap_min:g} min cap was reached while attempt "
                           f"{att.number} ran")
            if not await proc.stop("the cap was reached (§17.6)"):
                att.state = ATTEMPT_HUNG
                raise HostHung(f"the {proc.name} (pid {proc.pid}) didn't exit after SIGTERM to "
                               "its process group; it is left running for the owner (§10.4)")
            return
        await watch.ended()
        att.result = read_result(result_path)
        incident, why = classify_end(proc, att.result, gpu_process=True)
        if incident is not None:
            att.state, att.symptom = ATTEMPT_INCIDENT, why
            raise DeviceIncident(incident, str(why))
        failures = [why] if why else []
        if not failures:
            cuda_why = cuda_confirmed(spec, att.result, watch)
            if cuda_why:
                failures.append(cuda_why)
        more, att.outputs = save_lines(ctx, job, att.result, prefix=f"a{att.number}",
                                       strict=not failures)
        failures += more
        att.measurements = spike_measurements(spec, job, att.outputs, att.result, watch, proc)
        att.state = ATTEMPT_FAILED if failures else ATTEMPT_WORKS
        att.symptom = "; ".join(failures) or None
    finally:
        ctx.settle_before_mb, ctx.settle_host_mb = watch.settle_inputs()
        att.processes.append(proc.as_record())


async def server_start(ctx: StepContext, spec: SpikeSpec, att: Attempt, *, start: int,
                       reference: Mapping[str, Any], deadline: float, ratio: float | None,
                       lines: Sequence[str], rest: bool) -> dict[str, Any]:
    """One start of a model server through the shim, with the spike script as its client: the
    server's command line, the guard, the server, the client's requests, the server rested
    (``rest``), then SIGTERM to the server's process group (§17.5). Returns the start's record
    (also kept in ``att.starts``); its outputs are ``rec["saved"]``."""
    tools = ctx.machine.spikes
    assert tools is not None
    folder, out = attempt_dir(ctx, att.number, start)
    port = int(tools.ports[spec.path])
    info: dict[str, Any] = {"url": f"http://127.0.0.1:{port}", "host": "127.0.0.1", "port": port,
                            "start": start, "memory_ratio": ratio, "started_at": None,
                            "ready_timeout_s": None}
    if spec.path == GGML_CUDA:
        build = tools.ggml_build() or {}
        snapshot = snapshot_dir(ctx.machine.host_paths, spec.weights)
        info.update(binary=build.get("binary"), binary_sha256=build.get("sha256"),
                    gguf_dir=None if snapshot is None else str(snapshot / "gguf"))
    job = spike_job(ctx, spec, attempt=att.number, overrides=att.overrides, reference=reference,
                    out_dir=out, lines=lines, server=info, rest_s=0.0)
    job_path, result_path = folder / JOB_FILE, folder / RESULT_FILE
    write_json(job_path, job)
    rec: dict[str, Any] = {"start": start, "memory_ratio": ratio, "state": RUNNING,
                           "symptom": None, "folder": _rel(ctx, folder), "saved": {}}
    att.starts.append(rec)
    argv, why = await server_argv(ctx, spec, job_path, folder / "server-argv.log")
    if argv is None:
        rec.update(state=ATTEMPT_FAILED, symptom=why)
        return rec
    rec["argv"] = argv
    await asyncio.to_thread(ctx.guard_before_context, f"{spec.engine} {spec.path} server")
    watch = DeviceWatch(ctx)
    await watch.start()
    server = SpikeProc(ctx, name=f"{spec.engine} {spec.path} server", role="server",
                       env=spec.env, argv=argv, log_path=folder / "server.log",
                       extra_env=env_overrides(att.overrides))
    att.gpu_used = True
    server.start()
    job["server"].update(started_at=server.started_at,
                         ready_timeout_s=round(max(0.0, deadline - time.monotonic()), 3))
    write_json(job_path, job)
    client = SpikeProc(ctx, name=f"{spec.engine} client", role="client", env=spec.env,
                       argv=[tools.python(spec.env), "-s", tools.script(spec.script),
                             "--job", str(job_path), "--result", str(result_path)],
                       log_path=folder / "client.log")
    client.start()
    pending: BaseException | None = None
    reason = "the requests are done"
    try:
        end = await wait_procs(ctx, watch, client, others=(server,), deadline=deadline)
        if end == TIMEBOX:
            reason = "the cap was reached (§17.6)"
            rec.update(state=TIMEBOX, symptom=f"the {spec.cap_min:g} min cap was reached during "
                                              f"start {start} of attempt {att.number}")
            return rec
        if end == "died":                   # the server ended while its client was at work
            await client.stop("the server ended")
            rc = server.returncode
            if rc is not None and rc < 0:
                why = f"the {server.name} died by {_signame(-rc)} during the requests"
                rec.update(state=ATTEMPT_INCIDENT, symptom=why)
                raise DeviceIncident(inc.SERVER_ERROR, why)
            rec.update(state=ATTEMPT_FAILED, symptom=f"the {server.name} exited (code {rc}) "
                                                     f"during the requests: "
                                                     f"{log_tail(server.log_path)}")
            return rec
        result = read_result(result_path)
        rec["result"] = result
        incident, why = classify_end(client, result, gpu_process=False)
        if incident is not None:
            rec.update(state=ATTEMPT_INCIDENT, symptom=why)
            raise DeviceIncident(incident, str(why))
        failures = [why] if why else []
        if not failures:
            cuda_why = cuda_confirmed(spec, result, watch)
            if cuda_why:
                failures.append(cuda_why)
        prefix = f"a{att.number}" + (f".start{start}" if start > 1 else "")
        more, rec["saved"] = save_lines(ctx, job, result, prefix=prefix, strict=not failures)
        failures += more
        steady = None
        if rest and not failures:
            rec["rest"] = await rest_server(ctx, watch, server, deadline)
            steady = rec["rest"]["steady_mb"]
            rc = server.returncode
            if rc is not None:                 # it ended while loaded and idle
                why = (f"the {server.name} ended while loaded and idle "
                       f"({_signame(-rc) if rc < 0 else f'code {rc}'})")
                if rc < 0:
                    rec.update(state=ATTEMPT_INCIDENT, symptom=why)
                    raise DeviceIncident(inc.SERVER_ERROR, why)
                failures.append(why)
        rec["measurements"] = spike_measurements(spec, job, rec["saved"], result, watch, server,
                                                 steady_mb=steady, ratio=ratio)
        rec.update(state=ATTEMPT_FAILED if failures else ATTEMPT_WORKS,
                   symptom="; ".join(failures) or None)
        return rec
    except BaseException as exc:
        pending = exc
        raise
    finally:
        hung = [p for p in (client, server) if not await p.stop(reason)]
        await watch.ended()
        ctx.settle_before_mb, ctx.settle_host_mb = watch.settle_inputs()
        rec["processes"] = [client.as_record(), server.as_record()]
        rec["outputs"] = {k: v["path"] for k, v in rec["saved"].items()}
        if hung:
            names = ", ".join(f"the {p.name} (pid {p.pid})" for p in hung)
            rec.update(state=ATTEMPT_HUNG, symptom=f"{names} didn't exit after SIGTERM to "
                                                   "its process group")
            if pending is None:
                raise HostHung(f"{names} didn't exit after SIGTERM to its process group; left "
                               "running for the owner (§10.4)")


async def rest_server(ctx: StepContext, watch: DeviceWatch, server: SpikeProc,
                      deadline: float) -> dict[str, Any]:
    """§17.5's RAM at rest: ``VmRSS`` summed over the server's process group after ``rest_s``
    loaded and idle. A cap reached meanwhile cuts the rest short (nothing is measured)."""
    rest_s = ctx.machine.rest_s
    until = time.monotonic() + rest_s
    interval = max(0.02, ctx.machine.telemetry_interval_s)
    cut = False
    while time.monotonic() < until and server.returncode is None:
        if time.monotonic() >= deadline:
            cut = True
            break
        await watch.tick()
        server.sample(await asyncio.to_thread(proc_table))
        await asyncio.sleep(min(interval, max(0.0, until - time.monotonic())))
    server.sample(await asyncio.to_thread(proc_table))
    ok = server.returncode is None and not cut and bool(server.rss_mb)
    return {"rest_s": rest_s, "cut_by_cap": cut,
            "steady_mb": round(sum(server.rss_mb.values()), 1) if ok else None}


async def server_attempt(ctx: StepContext, spec: SpikeSpec, att: Attempt, *,
                         reference: Mapping[str, Any], deadline: float) -> None:
    """One attempt of a served engine: start 1 (the CUDA server at ``--memory-ratio`` 0.5) with
    g01 and p01; then, for the CUDA server, once more at the ratio the measured budget gives
    (PLAN §6 Rule 7)."""
    first = await server_start(ctx, spec, att, start=1, reference=reference, deadline=deadline,
                               ratio=MEMORY_RATIO_FIRST if spec.path == CUDA_SERVER else None,
                               lines=SPIKE_LINES, rest=True)
    att.folder = first["folder"]
    att.result = first.get("result")
    att.outputs = dict(first.get("saved") or {})
    att.measurements = dict(first.get("measurements") or {})
    att.state, att.symptom = first["state"], first.get("symptom")
    if att.state == ATTEMPT_WORKS and spec.path == CUDA_SERVER:
        att.memory_ratio = await second_start(ctx, spec, att, reference=reference,
                                              deadline=deadline)
        att.measurements["memory_ratio_check"] = att.memory_ratio


async def second_start(ctx: StepContext, spec: SpikeSpec, att: Attempt, *,
                       reference: Mapping[str, Any], deadline: float) -> dict[str, Any]:
    """PLAN §6 Rule 7: the budget is the first start's device-wide delta; once VRAM has settled,
    ``--memory-ratio`` is the budget ÷ the free memory read just before the launch (rounded up
    to a thousandth). A budget that doesn't fit means no start, saying why. A second start that
    fails is a note: the verdict comes from the first."""
    budget = att.measurements.get("device_delta_mb")
    out: dict[str, Any] = {"first": MEMORY_RATIO_FIRST, "budget_mb": budget, "free_mb": None,
                           "derived": None, "second_start": None}
    settle = await ctx.settle_now(before_mb=ctx.settle_before_mb, host_mb=ctx.settle_host_mb)
    out["settle"] = settle.as_record()
    if not settle.ok:
        att.state = ATTEMPT_FAILED
        att.symptom = (f"VRAM didn't settle after the server's first start stopped "
                       f"({settle.result}): the GPU may be wedged")
        return out
    reading = await DeviceWatch(ctx).read()
    free = None if reading is None else int(reading["free_mb"])
    out["free_mb"] = free
    if time.monotonic() >= deadline:
        out["second_start"] = {"state": TIMEBOX, "reason": "the cap was reached before it"}
        return out
    if not budget or not free:
        out["second_start"] = {"state": NOT_MEASURABLE,
                               "reason": "the budget or the free memory couldn't be measured"}
        return out
    ratio = math.ceil(budget / free * 1000) / 1000
    out["derived"] = ratio
    if ratio > 1:
        out["second_start"] = {"state": NOT_RUN, "reason": (
            f"the budget ({budget:,} MiB) doesn't fit in the {free:,} MiB free: the server "
            "doesn't start (PLAN §6 Rule 7)")}
        return out
    rec = await server_start(ctx, spec, att, start=2, reference=reference, deadline=deadline,
                             ratio=ratio, lines=("g01",), rest=False)
    out["second_start"] = {"state": rec["state"], "symptom": rec.get("symptom"),
                           "outputs": rec.get("outputs"),
                           "device_delta_mb": (rec.get("measurements") or {}).get(
                               "device_delta_mb")}
    if rec["state"] != ATTEMPT_WORKS:
        att.notes.append(f"the second start, at --memory-ratio {ratio}, ended {rec['state']}: "
                         f"{rec.get('symptom')}")
    return out


# -- a spike step ----------------------------------------------------------------------------------

def spike_problems(ctx: StepContext, spec: SpikeSpec) -> list[str]:
    """Why a spike can't start, found without touching the GPU: the environment, its lock and
    the preflight's check of it, the script, the weights, the reference and, for ggml, the built
    server and its recorded SHA-256 (D14: a spike that can't start is a documented blocker)."""
    tools = ctx.machine.spikes
    if tools is None:
        return ["this machine has no spike tools"]
    problems: list[str] = []
    python = Path(tools.python(spec.env))
    if not python.exists():
        problems.append(f"the {spec.env} environment isn't installed ({python})")
    script = Path(tools.script(spec.script))
    if not script.is_file():
        problems.append(f"the spike script {script.name} isn't written yet ({script})")
    sha, _ = tools.env_lock(spec.env)
    if sha is None:
        problems.append(f"setup/envs/{spec.env}/env.lock.json is missing")
    _, check = step_record(ctx, "preflight", f"envcheck-{spec.env}.json")
    if check and check.get("state") != PASS:
        problems.append(f"the preflight's check of {spec.env} failed: "
                        f"{check.get('reason') or 'see envcheck-' + spec.env + '.json'}")
    snapshot = snapshot_dir(ctx.machine.host_paths, spec.weights)
    if snapshot is None or not snapshot.is_dir():
        problems.append(f"the {spec.weights} weights aren't on disk "
                        f"({snapshot or 'no entry in setup/models.lock.json'})")
    if find_reference(ctx) is None:
        problems.append("no reference: neither an accepted owner kit's r01 nor window 1's "
                        "r01-builtin (D13)")
    if spec.path == GGML_CUDA:
        problems += ggml_problems(tools)
    return problems


def ggml_problems(tools: SpikeTools) -> list[str]:
    """ZONOS3's ggml-CUDA server as ``setup/envs/zonos3/ggml-build.json`` records it: built, not
    blocked (no CUDA 12.8 toolkit is a blocker, never a system install: D14), the binary there
    with its recorded SHA-256."""
    build = tools.ggml_build()
    if build is None:
        return ["ZONOS3's ggml-CUDA server isn't built: setup/envs/zonos3/ggml-build.json is "
                "missing (unit w2-build-zonos3-ggml)"]
    blocker = build.get("blocker")
    if blocker:
        what = blocker.get("symptom") if isinstance(blocker, Mapping) else blocker
        return [f"ZONOS3's ggml-CUDA build is blocked: {what} (D14)"]
    binary = Path(str(build.get("binary") or ""))
    if not build.get("binary") or not binary.is_file():
        return [f"the ggml-CUDA server binary isn't there ({build.get('binary')})"]
    if build.get("sha256") and file_sha256(binary) != build["sha256"]:
        return [f"the ggml-CUDA server binary {binary} doesn't match its recorded SHA-256"]
    return []


def newest_spike_record(ctx: StepContext, name: str) -> tuple[Path | None, dict[str, Any] | None]:
    """``spikes/<name>.json`` of this window or, failing that, of the parts it continues."""
    base = windows_dir(ctx.runner.library_root)
    for window_id in _parts(ctx):
        path = base / window_id / SPIKES_DIR / f"{name}.json"
        doc = read_json(path)
        if doc is not None:
            return path, doc
    return None, None


def ggml_time_out(ctx: StepContext, spec: SpikeSpec) -> str | None:
    """§17.5: if time runs out and the CUDA server works, the ggml spike is ``not_run`` and
    moves to M4. Time runs out when the window's UTC day (D10) has less left than the cap."""
    tools = ctx.machine.spikes
    assert tools is not None
    _, cuda = newest_spike_record(ctx, "zonos3-cuda_server")
    if not cuda or cuda.get("verdict") not in (WORKS, WORKS_WITH_OVERRIDES):
        return None
    date, _ = window_key(ctx.window_id)
    day_end = datetime.strptime(date, "%Y%m%d").replace(tzinfo=timezone.utc).timestamp() + 86400
    left = day_end - tools.now()
    if left >= tools.cap_s(spec):
        return None
    return (f"time ran out: {max(0.0, left) / 60:.0f} min of the window's UTC day are left, "
            f"under the {spec.cap_min:g} min cap, and the CUDA server works "
            f"({cuda.get('verdict')}): the ggml spike moves to M4 (§17.5)")


class SpikeRun:
    """One spike step (§17.5): the spike's readiness, the attempts in order under the cap, the
    cache listings, and the record with its verdict (§17.6)."""

    def __init__(self, ctx: StepContext, spec: SpikeSpec) -> None:
        self.ctx = ctx
        self.spec = spec
        self.tools = ctx.machine.spikes
        self.started = time.monotonic()
        self.deadline: float | None = None
        self.attempts: list[Attempt] = []
        self.deciding: Attempt | None = None
        self.verdict: str | None = None
        self.blocker: dict[str, Any] | None = None
        self.timeboxed = False
        self.not_run: str | None = None
        self.problems: list[str] = []
        self.caches_before: dict[str, Any] | None = None
        self.leaks: list[dict[str, Any]] | None = None
        self.settles: list[dict[str, Any]] = []

    async def run(self) -> None:
        try:
            await self.go()
        except WindowStop as exc:
            self.stopped(exc)
            raise
        finally:
            await self.finish()
        self.end()

    async def go(self) -> None:
        ctx, spec = self.ctx, self.spec
        self.problems = spike_problems(ctx, spec)
        if self.problems:
            unit = spec.prep_unit or "its preparation"
            self.block("the spike couldn't start: " + "; ".join(self.problems),
                       next_steps=f"build or fix what is missing ({unit}), then run --only "
                                  f"{spec.step} again")
            return
        tools = self.tools
        assert tools is not None
        if spec.path == GGML_CUDA:
            self.not_run = ggml_time_out(ctx, spec)
            if self.not_run:
                return
        self.deadline = self.started + tools.cap_s(spec)
        ref = find_reference(ctx)
        assert ref is not None
        reference = await asyncio.to_thread(reference_job, ctx, ref)
        self.caches_before = await asyncio.to_thread(list_caches, tools.user_home)
        for number, overrides in enumerate(spec.attempts, start=1):
            if time.monotonic() >= self.deadline:
                self.timebox()
                return
            if self.attempts and self.attempts[-1].gpu_used and not await self.settle_between():
                return
            att = Attempt(number, overrides)
            self.attempts.append(att)
            try:
                missing = override_problems(tools, spec, overrides)
                if missing:
                    att.state, att.symptom = ATTEMPT_FAILED, missing
                elif spec.path == IN_PROCESS:
                    await in_process_attempt(ctx, spec, att, reference=reference,
                                             deadline=self.deadline)
                else:
                    await server_attempt(ctx, spec, att, reference=reference,
                                         deadline=self.deadline)
            finally:
                att.finished_at = instant()
            if ctx.failed_settle is not None:
                self.deciding = att
                self.block(f"VRAM didn't settle after {att.label()} "
                           f"({ctx.failed_settle.result}): the GPU may be wedged",
                           next_steps="the owner restarts WSL (§10.9.6); then "
                                      + self.left_to_try())
                return
            if att.state == ATTEMPT_WORKS:
                self.deciding = att
                self.verdict = WORKS_WITH_OVERRIDES if att.overrides else WORKS
                return
            if att.state == TIMEBOX:
                self.timebox()
                return
        self.block(f"no path met the bar: {self.attempts[-1].symptom}" if self.attempts else
                   "no attempt is listed", next_steps=spec.next_steps)

    async def settle_between(self) -> bool:
        """The last attempt's GPU memory back before the next starts (§10.9.5)."""
        result = await self.ctx.settle_now(before_mb=self.ctx.settle_before_mb,
                                           host_mb=self.ctx.settle_host_mb)
        self.settles.append({"after_attempt": self.attempts[-1].number, **result.as_record()})
        if result.ok:
            return True
        self.deciding = self.attempts[-1]
        self.block(f"VRAM didn't settle after {self.attempts[-1].label()} ({result.result}): "
                   "the GPU may be wedged",
                   next_steps="the owner restarts WSL (§10.9.6); then " + self.left_to_try())
        return False

    def left_to_try(self) -> str:
        """The attempts not reached, by their overrides; §17.5 lists nothing more otherwise."""
        left = [Attempt(n, o).label() for n, o in enumerate(self.spec.attempts, start=1)
                if n > len(self.attempts)]
        return ("not yet tried: " + "; ".join(left)) if left else self.spec.next_steps

    def evidence(self) -> list[str]:
        att = self.deciding or (self.attempts[-1] if self.attempts else None)
        if att is None:
            return []
        refs = [library_ref(self.ctx, self.ctx.dir / Path(rec["path"]).name)
                for rec in att.outputs.values()]
        if att.folder:
            folder = windows_dir(self.ctx.runner.library_root) / att.folder
            refs += [library_ref(self.ctx, p) for p in sorted(folder.glob("*"))
                     if p.is_file() and p.suffix in (".json", ".log")]
        return refs

    def block(self, symptom: str, *, next_steps: str) -> None:
        self.verdict = BLOCKED
        if self.deciding is None and self.attempts:
            self.deciding = self.attempts[-1]
        self.blocker = {"symptom": symptom, "evidence": self.evidence(),
                        "tried": [a.describe() for a in self.attempts], "next": next_steps,
                        "upstream": None}

    def timebox(self) -> None:
        """§17.6: a reached cap: the step fails with reason ``timebox`` and the verdict is
        blocked, saying what is left to try."""
        self.timeboxed = True
        cut = self.attempts[-1] if self.attempts and self.attempts[-1].state == TIMEBOX else None
        left = self.left_to_try()
        self.block("timebox reached" + (f" during {cut.label()}" if cut else ""),
                   next_steps=(f"the rest of {cut.label()}; " if cut else "") + left)

    def stopped(self, exc: WindowStop) -> None:
        """A stop rule fired: a device incident or a hung process is the spike's result
        (blocked); a guard, lease or wedge stop isn't about the engine, so there is no verdict."""
        if isinstance(exc, DeviceIncident):
            self.block(f"a device incident ({exc.incident_kind}): {exc.reason}",
                       next_steps="the owner decides whether to continue after a canary "
                                  "(§10.9.7); then " + self.left_to_try())
        elif isinstance(exc, HostHung):
            self.block(f"a hung process: {exc.reason}",
                       next_steps="the owner chooses what to do with the hung process "
                                  "(§10.4); then " + self.left_to_try())

    async def finish(self) -> None:
        ctx, tools = self.ctx, self.tools
        if self.caches_before is not None and tools is not None:
            after = await asyncio.to_thread(list_caches, tools.user_home)
            self.leaks = cache_leaks(self.caches_before, after)
            write_json(ctx.dir / CACHES_FILE, {
                "schema": SCHEMA, "home": str(tools.user_home), "roots": list(CACHE_ROOTS),
                "before": {k: v for k, v in self.caches_before.items() if k != "entries"},
                "after": {k: v for k, v in after.items() if k != "entries"},
                "leaks": self.leaks})
            write_json(ctx.dir / "caches-before.json", self.caches_before)
            write_json(ctx.dir / "caches-after.json", after)
            if self.blocker is not None:
                self.blocker["evidence"] = self.evidence()
        if self.verdict is not None or self.not_run is not None:
            record = self.record()
            write_json(ctx.window.folder / SPIKES_DIR / f"{self.spec.record}.json", record)
            write_json(ctx.dir / SPIKE_COPY_FILE, record)
        m = (self.deciding.measurements if self.deciding else {}) or {}
        ctx.measure(record=f"{SPIKES_DIR}/{self.spec.record}.json", verdict=self.verdict,
                    provisional=self.verdict in (WORKS, WORKS_WITH_OVERRIDES),
                    attempts=[a.describe() for a in self.attempts], timebox=self.timeboxed,
                    not_run=self.not_run, problems=self.problems,
                    cache_leaks=None if self.leaks is None else len(self.leaks),
                    cuda_ok=m.get("cuda_ok"), rtf=(m.get("passage") or {}).get("rtf"),
                    vram_peak_mb=m.get("vram_peak_mb"),
                    ram_load_peak_mb=m.get("ram_load_peak_mb"))

    def record(self) -> dict[str, Any]:
        """``spikes/<record>.json`` (§17.6, schema 1)."""
        ctx, spec, tools = self.ctx, self.spec, self.tools
        sha, lock = tools.env_lock(spec.env) if tools is not None else (None, {})
        att = self.deciding
        result = (att.result if att is not None else None) or {}
        entry = models_lock_entry(spec.weights) or {}
        measurements = dict(att.measurements) if att is not None else {}
        measurements["cache_leaks"] = (None if self.leaks is None
                                       else self.leaks[:CACHE_LEAKS_KEPT])
        provisional = self.verdict in (WORKS, WORKS_WITH_OVERRIDES)
        source = lock_source(lock)
        if source is None and isinstance(result.get("source"), Mapping):
            source = {"repo": result["source"].get("repo"),
                      "commit": result["source"].get("commit")}
        return {
            "schema": SCHEMA, "window_id": ctx.window_id, "engine": spec.engine,
            "path": spec.path, "env": spec.env, "env_lock_sha256": sha, "source": source,
            "model_key": spec.model_key,
            "model_rev": result.get("model_rev") or entry.get("revision"),
            "overrides": [o.record() for o in att.overrides] if att is not None else [],
            "measurements": measurements, "verdict": self.verdict, "blocker": self.blocker,
            "provisional": provisional,
            "intelligibility": {"state": "pending" if provisional else NOT_RUN,
                                "bar_wer": WER_BAR, "wer": None, "cer": None, "judge": None},
            "timebox": {"budget_h": spec.budget_h, "used_h": None,
                        "window_cap_min": spec.cap_min,
                        "window_used_min": round((time.monotonic() - self.started) / 60, 2),
                        "reached": self.timeboxed},
            "evidence": self.evidence(), "step": spec.step, "record": spec.record,
            "attempts": [a.summary() for a in self.attempts],
            "cache_leak_count": None if self.leaks is None else len(self.leaks),
            "settles": self.settles,
            "not_run": None if self.not_run is None else {"reason": self.not_run,
                                                          "moved_to": "M4"},
            "notes": list(att.notes) if att is not None else [], "written_at": instant()}

    def end(self) -> None:
        """The step's state: pass for a (provisional) works; ``not_run`` when time ran out for
        ggml; else fail, with reason ``timebox`` when the cap was reached (§17.6)."""
        if self.not_run is not None:
            raise StepNotRun(self.not_run)
        if self.verdict in (WORKS, WORKS_WITH_OVERRIDES):
            return
        if self.timeboxed:
            raise StepFailed(TIMEBOX)
        if self.verdict == BLOCKED and self.blocker is not None:
            raise StepFailed(f"blocked: {self.blocker['symptom']}")
        raise StepFailed("the spike ended without a verdict")


async def run_spike(ctx: StepContext, step: str) -> None:
    await SpikeRun(ctx, SPIKE_BY_STEP[step]).run()


async def w2_spike_chatterbox_v3(ctx: StepContext) -> None:
    """§17.5 spike_chatterbox_v3: ``chatterbox-v3`` in process, cap 45 min."""
    await run_spike(ctx, "spike_chatterbox_v3")


async def w2_spike_qwen3tts(ctx: StepContext) -> None:
    """§17.5 spike_qwen3tts: ``qwen3tts`` Base in process, cap 45 min."""
    await run_spike(ctx, "spike_qwen3tts")


async def w2_spike_voxcpm2(ctx: StepContext) -> None:
    """§17.5 spike_voxcpm2: ``voxcpm2`` in process, cap 45 min."""
    await run_spike(ctx, "spike_voxcpm2")


async def w2_spike_zonos3_cuda(ctx: StepContext) -> None:
    """§17.5 spike_zonos3_cuda: Zyphra's CUDA server on 127.0.0.1:8686, cap 2 h."""
    await run_spike(ctx, "spike_zonos3_cuda")


async def w2_spike_zonos3_ggml(ctx: StepContext) -> None:
    """§17.5 spike_zonos3_ggml: the ggml-CUDA server on 127.0.0.1:8687, cap 90 min."""
    await run_spike(ctx, "spike_zonos3_ggml")


# -- preflight, judge and wrap_up --------------------------------------------------------------------

def w2_preflight(ctx: StepContext) -> None:
    """§17.5's preflight: the owner's confirmations, no VoxPop process, the lease free, the
    kernel log readable, the card idle by the guard (window 1's baseline, or D11), the owner kit
    (D13) and the reference for the clones. Each spike's readiness and its environment's full
    check are recorded but don't gate the window: a spike that can't start is blocked on its
    own (D14), and the judge's ``nq`` is checked for the ``judge`` step."""
    checks: dict[str, dict[str, Any]] = {
        "confirmations": check_confirmations(ctx), "no_voxpop_host": check_no_voxpop(ctx),
        "lease_free": check_lease_free(ctx), "kernel_log": kernel_check(ctx),
        "card_idle": check_card_idle(ctx), "kit": check_owner_kit(ctx)}
    ref = find_reference(ctx)
    if ref is None:
        checks["reference"] = _check(FAIL, "no reference for the clones: neither an accepted "
                                           "owner kit's r01 nor window 1's r01-builtin (D13)")
    else:
        checks["reference"] = _check(PASS, f"the clones use {ref['key']} ({ref['source']})",
                                     key=ref["key"], mode=ref["mode"])
        _decide(ctx, "reference", {"key": ref["key"], "mode": ref["mode"],
                                   "source": ref["source"]})
    environments = {env: check_env(ctx, env) for env in W2_ENVS}
    spikes = {spec.step: {"ready": not problems, "problems": problems}
              for spec in SPIKES for problems in (spike_problems(ctx, spec),)}
    ctx.measure(checks=checks, environments=environments, spikes=spikes,
                kit=checks["kit"].get("mode"), reference=None if ref is None else ref["key"])
    failed = [name for name, c in checks.items() if c["state"] == FAIL]
    if failed:
        raise StepFailed("; ".join(f"{name}: {checks[name]['detail']}" for name in failed))


def spike_judge_items(ctx: StepContext) -> list[dict[str, Any]]:
    """Each spike's newest record (this window, else the parts it continues) with a p01."""
    out = []
    base = windows_dir(ctx.runner.library_root)
    for spec in SPIKES:
        path, doc = newest_spike_record(ctx, spec.record)
        passage = ((doc or {}).get("measurements") or {}).get("passage") or {}
        audio = base / str(passage.get("file")) if passage.get("file") else None
        if path is not None and doc is not None and audio is not None and audio.is_file():
            out.append({"record": spec.record, "path": path, "doc": doc, "audio": audio})
    return out


async def judge_spike(ctx: StepContext, host: GuardedHost, judge: JudgeRun,
                      item: Mapping[str, Any], expected: str) -> dict[str, Any]:
    """One spike's p01 heard by the M0 judge: WER and CER into its record, and the verdict made
    final (§17.6: works needs WER 0.15 or lower)."""
    audio: Path = item["audio"]
    duration = float(sf.info(str(audio)).duration)
    out: dict[str, Any] = {"file": _rel(ctx, audio), "duration_s": round(duration, 3)}
    rec = dict(item["doc"])
    res = await judge_one(ctx, host, judge, item["record"], audio)
    metrics = None
    if res is not None:
        try:
            metrics = _rules().cell_metrics(expected, res["words"], duration_s=duration)
        except Exception as exc:  # noqa: BLE001 - recorded as not measurable
            out["reason"] = f"{type(exc).__name__}: {exc}"
    if metrics is None:
        out.update(state=NOT_MEASURABLE, reason=out.get("reason") or (
            judge.errors[-1]["message"] if judge.errors else "no transcript"))
        rec["intelligibility"] = {**(rec.get("intelligibility") or {}), "state": NOT_MEASURABLE,
                                  "reason": out["reason"], "judge": judge.id}
        write_json(item["path"], rec)
        return out
    wer, cer = metrics["wer"], metrics["cer"]
    heard = _rules().transcript_of(res["words"]) if res is not None else ""
    ok = wer <= WER_BAR + 1e-9
    m = dict(rec.get("measurements") or {})
    m["passage"] = {**(m.get("passage") or {}), "wer": wer, "cer": cer}
    rec["measurements"] = m
    rec["intelligibility"] = {"state": PASS if ok else FAIL, "bar_wer": WER_BAR, "wer": wer,
                              "cer": cer, "judge": judge.id, "judged_at": instant(),
                              "words_heard": metrics["words_heard"],
                              "max_gap_s": metrics["max_gap_s"], "transcript": heard,
                              "evidence": library_ref(ctx, ctx.dir / JUDGE_FILE)}
    before = rec.get("verdict")
    if before in (WORKS, WORKS_WITH_OVERRIDES) and not ok:
        rec["verdict"] = BLOCKED
        rec["blocker"] = {
            "symptom": f"p01 isn't intelligible: WER {wer:.3f} by the M0 judge, above "
                       f"{WER_BAR:g} (§17.6)",
            "evidence": ["library:" + "/".join((*WINDOWS_REL, str(out["file"]))),
                         library_ref(ctx, ctx.dir / JUDGE_FILE)],
            "tried": [f"attempt {a.get('attempt')}: {a.get('state')}"
                      for a in rec.get("attempts") or []],
            "next": "listen to p01; then M4: other settings, or a patch (§17.6)",
            "upstream": None}
    rec["provisional"] = False
    rec["judged"] = {"at": instant(), "step": ctx.step.name, "verdict_before": before}
    write_json(item["path"], rec)
    out.update(state=PASS, wer=wer, cer=cer, verdict=rec["verdict"], verdict_before=before,
               transcript=heard, words=res["words"] if res is not None else [],
               transcribe_s=(res or {}).get("transcribe_s"))
    return out


async def w2_judge(ctx: StepContext) -> None:
    """§17.5 judge (no GPU; may run on a later day, D10): the M0 judge (large-v3, cpu_int8,
    §16.2) on each spike's p01; WER and CER against p01's text go into the records, and each
    verdict becomes final (§17.6)."""
    items = spike_judge_items(ctx)
    if not items:
        raise StepNotRun("no spike record has a p01 to judge")
    expected = _texts()["p01"]
    judge = JudgeRun(NQ_LARGE, CPU_INT8)
    judged: dict[str, dict[str, Any]] = {}
    try:
        host = ctx.host("nq", device="cpu")
        await host.start()
        judge.note_touch(host.pid)
        if await load_judge(ctx, host, judge):
            for item in items:
                judged[item["record"]] = await judge_spike(ctx, host, judge, item, expected)
            if judge.state == PASS:
                await unload_judge(ctx, host, judge)
    finally:
        write_json(ctx.dir / JUDGE_FILE, {
            "schema": SCHEMA, "kind": "spike_judge", "window_id": ctx.window_id,
            "written_at": instant(), "bar_wer": WER_BAR, "expected": expected,
            "judge": {"id": judge.id, "model_key": judge.model_key,
                      "placement": judge.placement, "state": judge.state,
                      "reason": judge.reason, "report": judge.report, "no_cuda": judge.no_cuda,
                      "load": judge.load, "errors": judge.errors},
            "spikes": judged})
        ctx.measure(judge=judge.id, judge_state=judge.state, bar_wer=WER_BAR,
                    spikes={k: {f: v.get(f) for f in ("state", "wer", "cer", "verdict",
                                                       "verdict_before")}
                            for k, v in judged.items()})
    if judge.state == FAIL:
        raise StepFailed(f"the M0 judge failed: {judge.reason}")
    unheard = [k for k, v in judged.items() if v.get("state") != PASS]
    if unheard:
        raise StepNotMeasurable(f"p01 couldn't be judged for {', '.join(unheard)}")


def spike_verdicts(ctx: StepContext) -> dict[str, dict[str, Any]]:
    """Each spike's newest verdict, or its step's state when it has none (§17.6: window 2 is
    done when every target engine has a verdict with its evidence)."""
    out = {}
    for spec in SPIKES:
        _, doc = newest_spike_record(ctx, spec.record)
        doc = doc or {}
        out[spec.record] = {"step": spec.step, "state": ctx.window.state(spec.step),
                            "verdict": doc.get("verdict"), "provisional": doc.get("provisional"),
                            "blocker": (doc.get("blocker") or {}).get("symptom"),
                            "not_run": (doc.get("not_run") or {}).get("reason")}
    return out


def w2_wrap_up(ctx: StepContext) -> None:
    """§17.5 wrap_up: no VoxPop process left, the lease free, Windows memory back within 256
    MiB of the idle baseline, the spikes' verdicts recorded as the window's decisions,
    ``window.json`` closed and the note drafted."""
    checks = wrap_up_checks(ctx)
    verdicts = spike_verdicts(ctx)
    complete = all((v["verdict"] in VERDICTS and v["provisional"] is False)
                   or bool(v["not_run"]) for v in verdicts.values())
    _decide(ctx, "spikes", {"verdicts": verdicts, "complete": complete})
    set_owner_tasks(ctx, [])
    close_window(ctx)
    ctx.measure(checks=checks, verdicts={k: v["verdict"] for k, v in verdicts.items()},
                complete=complete, note=NOTE_DRAFT)
    end_with_checks(checks)


W2_BODIES: Final[dict[str, StepBody]] = {
    "preflight": w2_preflight, "spike_chatterbox_v3": w2_spike_chatterbox_v3,
    "spike_qwen3tts": w2_spike_qwen3tts, "spike_voxcpm2": w2_spike_voxcpm2,
    "spike_zonos3_cuda": w2_spike_zonos3_cuda, "spike_zonos3_ggml": w2_spike_zonos3_ggml,
    "judge": w2_judge, "wrap_up": w2_wrap_up,
}
W2_CANARY: Final = Step("canary", "a fresh chatterbox host and one short line (§10.9.7)", 3,
                        gpu=True, body=w1_canary, unit=_W2)

#: The plans ``run`` uses: ``PLANS`` with each built step's body and the plan's canary.
RUN_PLANS: dict[str, Plan] = {**PLANS,
                              "w1": build_plan(PLANS["w1"], W1_BODIES, canary=W1_CANARY),
                              "w2": build_plan(PLANS["w2"], W2_BODIES, canary=W2_CANARY)}


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def _parser(plans: Mapping[str, Plan]) -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="gpu_window.py", description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="command", required=True)

    def roots(p: argparse.ArgumentParser) -> None:
        p.add_argument("--library", help="the library root (default: $VOXPOP_LIBRARY, then the "
                                         "real library)")
        p.add_argument("--home", help="the app home (default: $VOXPOP_HOME, then "
                                      f"{config.DEFAULT_APP_HOME})")

    r = sub.add_parser("run", help="run a window's plan, or some of its steps")
    r.add_argument("--window", required=True, help="<YYYYMMDD>-w<n>[b..] or last-w<n>")
    r.add_argument("--plan", help=f"the plan ({'|'.join(sorted(plans))}); a known window "
                                  "keeps its own")
    r.add_argument("--from", dest="from_step", help="run this step and every later one")
    r.add_argument("--only", help="run just this step")
    r.add_argument("--continue-after-incident", action="store_true",
                   help="the owner's decision to go on after a device incident: the canary runs "
                        "first")
    r.add_argument("--reply", help="the owner's go-ahead reply, recorded verbatim")
    r.add_argument("--reply-at", help="when the owner replied (an instant; default now)")
    r.add_argument("--sysmem-fallback", metavar="TEXT",
                   help="the owner's reading of the \"CUDA - Sysmem Fallback Policy\", kept with "
                        "window 1's re-run of §17.2 (as machine-baseline's option)")
    r.add_argument("--fake", action="store_true", help=argparse.SUPPRESS)  # refused (§17.1)
    roots(r)

    rep = sub.add_parser("report", help="draft the window's research note")
    rep.add_argument("--window", required=True, help="<YYYYMMDD>-w<n>[b..] or last-w<n>")
    rep.add_argument("--out", help="the note's path (default: docs/research/<YYYY-MM-DD>-gpu-"
                                   "window-<n>.md)")
    rep.add_argument("--force", action="store_true", help="overwrite an existing note")
    roots(rep)

    kit = sub.add_parser("kit-check", help="check the owner kit (§17.3) and write its kit.json; "
                                           "no GPU")
    kit.add_argument("--verbatim", metavar="KEYS",
                     help="the owner's confirmation that these files were read as written: "
                          "'all', or keys such as r01,g03")
    kit.add_argument("--label", action="append", default=[], metavar="KEY=TEXT",
                     help="the corrected label: the words the owner actually read for KEY "
                          "(repeatable)")
    roots(kit)

    base = sub.add_parser("machine-baseline", help="§17.2's read-only checks and the research "
                                                   "note; no CUDA")
    base.add_argument("--sysmem-fallback", metavar="TEXT",
                      help="the owner's reading of NVIDIA Control Panel's \"CUDA - Sysmem "
                           "Fallback Policy\", globally and for any program entry, kept as given "
                           "(e.g. 'Prefer No Sysmem Fallback; no program entries')")
    base.add_argument("--out", help="the note (default: docs/research/<YYYY-MM-DD>-machine-"
                                    "baseline.md, the UTC date)")
    base.add_argument("--force", action="store_true", help="overwrite an existing note")
    base.add_argument("--json", help="also write the checks as JSON (schema 1) to this file")
    base.add_argument("--models", help="the model cache (default: $VOXPOP_MODELS, then "
                                       "<home>/models)")
    roots(base)

    keep = sub.add_parser("_keep-lease", help=argparse.SUPPRESS)
    keep.add_argument("--fd", type=int, required=True)
    keep.add_argument("--purpose", required=True)
    return ap


def main(argv: Sequence[str] | None = None, *, env: Mapping[str, str] | None = None,
         now: Callable[[], datetime] | None = None,
         machine_factory: MachineFactory | None = None,
         plans: Mapping[str, Plan] | None = None,
         out: Callable[[str], None] | None = None,
         baseline_shell: BaselineShellFactory | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    env = os.environ if env is None else env
    plans = RUN_PLANS if plans is None else plans
    say = out or print
    args = _parser(plans).parse_args(argv)
    if args.command == "_keep-lease":
        return keep_lease_main(args.fd, args.purpose)
    library = config.win_to_wsl(args.library or env.get("VOXPOP_LIBRARY")
                                or config.REAL_LIBRARY_WSL)
    home = Path(os.path.expanduser(args.home or env.get("VOXPOP_HOME")
                                   or config.DEFAULT_APP_HOME))
    try:
        if args.command == "kit-check":
            return cmd_kit_check(args, library=library,
                                 now=(now or (lambda: datetime.now(timezone.utc)))(), out=say)
        if args.command == "machine-baseline":
            return cmd_machine_baseline(args, env=env,
                                        now=(now or (lambda: datetime.now(timezone.utc)))(),
                                        home=home, library=library,
                                        shell_factory=baseline_shell or real_shell, out=say)
        if args.command == "report":
            return cmd_report(args, library=library, out=say)
        return cmd_run(args, argv, env=env, now=(now or (lambda: datetime.now(timezone.utc)))(),
                       library=library, home=home,
                       machine_factory=machine_factory or real_machine, plans=plans, out=say)
    except Refused as exc:
        print(f"gpu_window {args.command}: refused ({exc.code}): {exc.message}", file=sys.stderr)
        return EXIT_REFUSED


if __name__ == "__main__":
    sys.exit(main())
