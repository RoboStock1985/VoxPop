"""The foreign-GPU guard (SPEC §10.8.1-§10.8.5, §10.8.7): is another app on the card?

VoxPop runs it while it holds the lease (purpose ``guard_check``), so the sister app can't start
work meanwhile and any activity measured comes from an app outside the lease (§10.8.1). It runs
before every CUDA context creation, after a handover from another app, after a second ``oom``,
when an admission shortfall or a settle can't be explained, and when a T2 test or a GPU window
asks for it (the arbiter decides when; see ``TRIGGERS``).

Everything it does only reads (§1.8.10):

- **The card, from Windows** (``WindowsGpu``, ``gpu.py``): five samples 1 s apart of memory used
  and utilisation, and one list of compute apps. Utilisation comes only from Windows.
- **Processes** (``ProcessScan``, here): WSL's ``/proc/*/cmdline``, Windows' processes and
  listeners in one PowerShell call, and WSL's listeners from ``/proc/net/tcp`` and ``tcp6``.
  Listeners only corroborate; VoxPop never connects to another app's port (§1.7.2).
- **The idle baseline**, the stored setting ``gpu.idle_baseline`` (§10.8.3).

The verdict (§10.8.4):

- ``foreign_mb`` = mean Windows ``memory.used`` - the baseline's ``used_mb`` - ``voxpop_mb``;
- ``activity`` = mean utilisation more than 10 points above the baseline's ``util_p95_pct``, over
  the samples taken while no VoxPop command ran;
- ``apps`` = the apps of ``foreign_apps.APPS`` found running, with their evidence;
- ``clear`` when ``foreign_mb <= 1536``, no activity and no app found whose residency signal is
  ``process``; ``shared`` otherwise (memory or activity no app explains adds ``unknown``);
  ``not_measurable`` when a Windows reading or a scan failed or there is no valid baseline. A
  ``not_measurable`` verdict lists ``unknown`` with the reason, as §10.8.6 shows it.

The guard also works out whether the sister app shares the lease (``SHARING_FIELD``, §10.8.7)
from its processes' fds on the lease file.

The real ``ProcessScan`` is ``ProcScan``; ``FakeProcessScan`` serves fixture process tables and the
fake device's ``foreign_procs`` (§9.6.3, §10.11.1), so fake mode never runs PowerShell.
``Guard.run`` blocks for about five seconds; async callers run it in a thread.
"""
from __future__ import annotations

import json
import logging
import math
import os
import statistics
import threading
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path, PurePosixPath
from typing import Any, Final, Literal, Protocol, Union, runtime_checkable

from . import foreign_apps as fa
from .foreign_apps import ProcInfo
from .gpu import ComputeApp, GpuReadings, Unreadable, WindowsSample
from .lease import LOCK_NAME, instant, parse_instant

log = logging.getLogger(__name__)

Verdict = Literal["clear", "shared", "not_measurable"]
CLEAR: Final = "clear"
SHARED: Final = "shared"
NOT_MEASURABLE: Final = "not_measurable"

SAMPLES: Final = 5                  # §10.8.2: five samples ...
SAMPLE_INTERVAL_S: Final = 1.0      # ... 1 s apart
FOREIGN_MB_LIMIT: Final = 1536      # §10.8.4: foreign memory at most this is clear
ACTIVITY_MARGIN_PCT: Final = 10.0   # §10.8.4: points above the baseline's p95 utilisation
RECHECK_S: Final = 30.0             # §10.8.6: the arbiter re-checks a shared verdict this often
REUSE_S: Final = 60.0               # §10.8.1: a clear verdict reused after a sharing handover
REUSE_WSL_MB: Final = 512           # ... while WSL device memory stays within this
BASELINE_SETTING: Final = "gpu.idle_baseline"
BASELINE_MIN_SAMPLES: Final = 60    # §10.8.3 (a GPU window takes 120 and uses them all)
LEASE_DIR_NAME: Final = "gpu-lease"

EVIDENCE: Final = ("process", "listener", "compute_app")

# Why the guard runs (§10.8.1). Only a handover from a lease-sharing app may reuse a verdict.
TRIGGER_CONTEXT: Final = "context"                  # before a host's first load
TRIGGER_HANDOVER: Final = "handover"                # lease acquired after another app held it
TRIGGER_OOM: Final = "second_oom"                   # §10.7.5
TRIGGER_SHORTFALL: Final = "admission_shortfall"    # §10.7.3, a shortfall that isn't VoxPop's
TRIGGER_SETTLE: Final = "settle_unaccounted"        # §10.9.5
TRIGGER_REQUESTED: Final = "requested"              # a T2 test or a GPU window (§9, §17)
TRIGGERS: Final = (TRIGGER_CONTEXT, TRIGGER_HANDOVER, TRIGGER_OOM, TRIGGER_SHORTFALL,
                   TRIGGER_SETTLE, TRIGGER_REQUESTED)

# The reasons a verdict is not_measurable, as the GPU status shows them (§10.8.6).
NO_BASELINE: Final = "The card's idle baseline isn't measured yet"
CANT_READ_WINDOWS: Final = "VoxPop can't read the card from Windows"
CANT_SCAN_WSL: Final = "VoxPop can't read WSL's process list"
CANT_SCAN_WINDOWS: Final = "VoxPop can't list Windows' processes"
BUSY_THROUGHOUT: Final = ("A VoxPop command ran during every sample, so another app's activity "
                          "can't be told apart")

Identity = tuple[int, int]   # the lease file's (st_dev, st_ino)
IdentitySource = Union[Identity, Callable[[], Union[Identity, None]], None]
Records = Union[Iterable[Mapping[str, Any]], Callable[[], Iterable[Mapping[str, Any]]]]

_OTHER_IDENTITY: Final = (-1, -1)     # the fake scan's "a lease fd with another identity"
_UNKNOWN_IDENTITY: Final = (-2, -2)   # the fake scan's lease fd when no identity was given


# ---------------------------------------------------------------------------
# The idle baseline (§10.8.3)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Baseline:
    """The stored idle baseline: median ``memory.used`` and the 95th percentile of utilisation of
    the card with nothing running, and the driver it was measured on."""

    measured_at: str
    used_mb: int
    util_p95_pct: float
    driver_version: str


def _is_num(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def parse_baseline(value: object, *, driver_version: str | None = None
                   ) -> tuple[Baseline | None, str | None]:
    """The stored ``gpu.idle_baseline`` as a ``Baseline``, or None with the reason it can't be used:
    missing, malformed, marked stale (``"stale": true``, §10.10.5), or measured on another driver
    than ``driver_version`` (when given)."""
    if value is None:
        return None, NO_BASELINE
    if not isinstance(value, Mapping):
        return None, "The card's idle baseline isn't valid: not an object"
    measured_at = parse_instant(value.get("measured_at"))
    used = value.get("used_mb")
    util = value.get("util_p95_pct")
    driver = value.get("driver_version")
    if measured_at is None:
        return None, "The card's idle baseline isn't valid: measured_at"
    if not (_is_num(used) and float(used).is_integer() and used >= 0):
        return None, "The card's idle baseline isn't valid: used_mb"
    if not (_is_num(util) and 0 <= util <= 100):
        return None, "The card's idle baseline isn't valid: util_p95_pct"
    if not (isinstance(driver, str) and driver):
        return None, "The card's idle baseline isn't valid: driver_version"
    if value.get("stale") is True:
        return None, ("The card's idle baseline is stale (the NVIDIA driver changed); "
                      "measure it again in a GPU window")
    if driver_version is not None and driver != driver_version:
        return None, (f"The card's idle baseline is stale: it was measured on driver {driver}, "
                      f"and the driver is now {driver_version}")
    return Baseline(measured_at=measured_at, used_mb=int(used), util_p95_pct=float(util),
                    driver_version=driver), None


def percentile(values: Sequence[float], pct: float) -> float:
    """The nearest-rank percentile: the smallest value with at least ``pct`` % at or below it."""
    if not values:
        raise ValueError("percentile of no values")
    ordered = sorted(values)
    rank = max(1, math.ceil(pct / 100 * len(ordered)))
    return ordered[rank - 1]


def compute_baseline(samples: Sequence[WindowsSample], *, driver_version: str,
                     measured_at: str) -> dict[str, Any]:
    """The value to store as ``gpu.idle_baseline`` from a GPU window's idle samples (at least
    ``BASELINE_MIN_SAMPLES``): median memory used (rounded to a MiB, halves up) and the 95th
    percentile of utilisation."""
    if len(samples) < BASELINE_MIN_SAMPLES:
        raise ValueError(f"the idle baseline needs at least {BASELINE_MIN_SAMPLES} samples, "
                         f"got {len(samples)}")
    if not driver_version:
        raise ValueError("the idle baseline needs the driver version")
    if parse_instant(measured_at) is None:
        raise ValueError(f"measured_at is not an instant: {measured_at!r}")
    used = statistics.median(s["used_mb"] for s in samples)
    return {"measured_at": parse_instant(measured_at), "used_mb": math.floor(used + 0.5),
            "util_p95_pct": float(percentile([s["util_pct"] for s in samples], 95)),
            "driver_version": driver_version}


# ---------------------------------------------------------------------------
# The process scan (§10.8.2, §10.11.1)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Listener:
    """A listening TCP port; ``pid`` is the Windows ``OwningProcess`` (None from WSL)."""

    port: int
    side: fa.Side
    pid: int | None = None


@dataclass(frozen=True)
class WindowsScan:
    """What the one PowerShell call returns. ``listeners_error`` is set when only the listener
    query failed: listeners only corroborate, so the processes still count."""

    processes: tuple[ProcInfo, ...]
    listeners: tuple[Listener, ...] = ()
    listeners_error: str | None = None


@runtime_checkable
class ProcessScan(Protocol):
    """The guard's process readings. Every method only reads, and returns ``Unreadable`` instead
    of raising when its source can't be read."""

    def wsl_processes(self) -> list[ProcInfo] | Unreadable:
        """Every readable WSL process with a command line (kernel threads have none)."""
        ...

    def wsl_listeners(self) -> list[Listener] | Unreadable:
        """WSL's listening TCP ports."""
        ...

    def windows(self) -> WindowsScan | Unreadable:
        """Windows' processes and listening ports, from one PowerShell call."""
        ...

    def lease_fds(self, pid: int) -> list[tuple[int, int]] | Unreadable:
        """``(st_dev, st_ino)`` of each fd of WSL process ``pid`` on a file named
        ``nvidia0.lock`` in a directory named ``gpu-lease``; [] when it has none or is gone."""
        ...


#: The PowerShell query (§10.8.2), run through ``interop.run_powershell``. ``ParentProcessId`` and
#: ``ExecutablePath`` are added to the SPEC's columns to recognise a venv's launcher and its
#: interpreter child (``foreign_apps.match_windows``). The listener query has its own ``try`` so a
#: failure there loses only the corroboration.
WINDOWS_SCAN_SCRIPT: Final = (
    "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8; "
    "$procs = @(Get-CimInstance Win32_Process | "
    "Select-Object ProcessId,ParentProcessId,Name,ExecutablePath,CommandLine); "
    "$listenError = $null; "
    "try { $listen = @(Get-NetTCPConnection -State Listen -ErrorAction Stop | "
    "Select-Object LocalPort,OwningProcess) } "
    "catch { $listen = @(); $listenError = $_.Exception.Message }; "
    "ConvertTo-Json -Compress -Depth 4 -InputObject ([pscustomobject]@{"
    "processes = $procs; listeners = $listen; listeners_error = $listenError})"
)


def _as_list(value: Any) -> list[Any]:
    if value is None:
        return []
    return list(value) if isinstance(value, list) else [value]


def _opt_int(value: Any) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def _opt_str(value: Any) -> str | None:
    return value if isinstance(value, str) else None


def parse_windows_scan(text: str) -> WindowsScan:
    """The PowerShell scan's JSON; raises ``ValueError`` when it isn't the expected shape.
    PowerShell 5.1 writes a one-element array as a bare object and an empty one as null; both are
    accepted. A process without a readable command line (another user's) keeps an empty one."""
    try:
        data = json.loads(text.strip().lstrip("﻿").strip())
    except ValueError as exc:
        raise ValueError(f"not JSON ({exc})") from None
    if not isinstance(data, dict) or "processes" not in data:
        raise ValueError("no processes in the output")
    procs = []
    for row in _as_list(data.get("processes")):
        if not isinstance(row, dict) or _opt_int(row.get("ProcessId")) is None:
            raise ValueError(f"unexpected process record: {str(row)[:80]}")
        procs.append(ProcInfo(pid=row["ProcessId"], side="windows",
                              cmdline=_opt_str(row.get("CommandLine")) or "",
                              name=_opt_str(row.get("Name")) or "",
                              exe=_opt_str(row.get("ExecutablePath")),
                              parent=_opt_int(row.get("ParentProcessId"))))
    if not procs:
        raise ValueError("no processes listed")
    listeners = []
    for row in _as_list(data.get("listeners")):
        port = _opt_int(row.get("LocalPort")) if isinstance(row, dict) else None
        if port is None:
            raise ValueError(f"unexpected listener record: {str(row)[:80]}")
        listeners.append(Listener(port=port, side="windows",
                                  pid=_opt_int(row.get("OwningProcess"))))
    return WindowsScan(processes=tuple(procs), listeners=tuple(listeners),
                       listeners_error=_opt_str(data.get("listeners_error")))


def parse_proc_net_tcp(text: str) -> list[int]:
    """The listening ports (state ``0A``) in ``/proc/net/tcp`` or ``tcp6``, in order, once each."""
    ports: list[int] = []
    for line in text.splitlines()[1:]:
        fields = line.split()
        if len(fields) < 4 or fields[3] != "0A" or ":" not in fields[1]:
            continue
        try:
            port = int(fields[1].rsplit(":", 1)[1], 16)
        except ValueError:
            continue
        if port not in ports:
            ports.append(port)
    return ports


def is_lease_lock_target(target: str) -> bool:
    """Does an fd's link target name ``.../gpu-lease/nvidia0.lock`` (deleted or not)?"""
    if target.endswith(" (deleted)"):
        target = target[: -len(" (deleted)")]
    path = PurePosixPath(target)
    return path.name == LOCK_NAME and path.parent.name == LEASE_DIR_NAME


class ProcScan:
    """The real ``ProcessScan``: ``/proc`` and one PowerShell call (``interop.run_powershell``).

    ``proc_root`` and ``powershell`` are injectable so tests read a fixture tree and fixture output.
    Nothing here signals a process or opens anything for writing.
    """

    def __init__(self, proc_root: str | Path = "/proc", *,
                 powershell: Callable[[str], str] | None = None) -> None:
        self.proc_root = Path(proc_root)
        self._powershell = powershell

    def wsl_processes(self) -> list[ProcInfo] | Unreadable:
        try:
            names = os.listdir(self.proc_root)
        except OSError as exc:
            return Unreadable(f"can't list {self.proc_root}: {exc.strerror or exc}")
        procs = []
        for name in sorted((n for n in names if n.isdigit()), key=int):
            try:
                raw = (self.proc_root / name / "cmdline").read_bytes()
            except OSError:   # gone, or not ours to read
                continue
            argv = tuple(a.decode("utf-8", "replace") for a in raw.split(b"\0") if a)
            if argv:
                procs.append(ProcInfo(pid=int(name), side="wsl", cmdline=" ".join(argv), argv=argv,
                                      name=argv[0].rsplit("/", 1)[-1]))
        return procs

    def wsl_listeners(self) -> list[Listener] | Unreadable:
        ports: list[int] = []
        errors = []
        for table in ("tcp", "tcp6"):
            try:
                text = (self.proc_root / "net" / table).read_text(encoding="ascii",
                                                                  errors="replace")
            except OSError as exc:
                errors.append(f"{table}: {exc.strerror or exc}")
                continue
            ports += [p for p in parse_proc_net_tcp(text) if p not in ports]
        if len(errors) == 2:
            return Unreadable("can't read /proc/net/tcp or tcp6: " + "; ".join(errors))
        return [Listener(port=p, side="wsl") for p in ports]

    def windows(self) -> WindowsScan | Unreadable:
        from .interop import InteropError, run_powershell

        run = self._powershell or run_powershell
        try:
            text = run(WINDOWS_SCAN_SCRIPT)
        except InteropError as exc:
            return Unreadable(str(exc))
        try:
            return parse_windows_scan(text)
        except ValueError as exc:
            return Unreadable(f"unexpected PowerShell output: {exc}")

    def lease_fds(self, pid: int) -> list[tuple[int, int]] | Unreadable:
        fd_dir = self.proc_root / str(pid) / "fd"
        try:
            names = os.listdir(fd_dir)
        except FileNotFoundError:
            return []
        except OSError as exc:
            return Unreadable(f"can't read {fd_dir}: {exc.strerror or exc}")
        found = []
        for name in names:
            link = fd_dir / name
            try:
                if not is_lease_lock_target(os.readlink(link)):
                    continue
                st = os.stat(link)   # follows the fd to the open file, even a deleted one
            except OSError:
                continue
            found.append((st.st_dev, st.st_ino))
        return found


def _record_to_proc(record: Mapping[str, Any]) -> ProcInfo | None:
    pid, side = record.get("pid"), record.get("side")
    if _opt_int(pid) is None or side not in ("wsl", "windows"):
        return None
    argv = record.get("argv")
    argv_t = tuple(str(a) for a in argv) if isinstance(argv, list) and side == "wsl" else ()
    cmdline = _opt_str(record.get("cmdline")) or " ".join(argv_t)
    return ProcInfo(pid=pid, side=side, cmdline=cmdline, argv=argv_t,
                    name=_opt_str(record.get("name")) or "", exe=_opt_str(record.get("exe")),
                    parent=_opt_int(record.get("parent")))


class FakeProcessScan:
    """``ProcessScan`` from process records (fixture tables, or the fake device's
    ``foreign_procs``, §9.6.1). A record is ``{"pid", "side", "cmdline"}`` or, for WSL, ``"argv"``,
    with optional ``"name"``, ``"exe"``, ``"parent"``, ``"ports"`` (its listeners) and
    ``"lease_fd"``: ``"same"`` (an fd on the lease file with ``lease_identity``) or ``"other"``
    (an fd on a lease file with another identity). The ``"app"`` label of ``foreign_procs`` is
    for the test's reader only: apps are recognised from the command line, as in real mode.
    ``fail`` maps ``wsl``, ``listeners``, ``windows`` or ``fds`` to a failure reason."""

    def __init__(self, records: Records = (), *, lease_identity: IdentitySource = None,
                 fail: Mapping[str, str] | None = None, listeners_error: str | None = None) -> None:
        self._records = records if callable(records) else list(records)
        self._identity = lease_identity
        self.fail = dict(fail or {})
        self.listeners_error = listeners_error

    @classmethod
    def from_device(cls, app_home: str | Path, *,
                    lease_identity: IdentitySource = None) -> FakeProcessScan:
        """Reads ``<app home>/fake/device.json``'s ``foreign_procs`` on every scan."""
        from .fake_device import FakeHost

        return cls(FakeHost(app_home).foreign_procs, lease_identity=lease_identity)

    def _rows(self) -> list[Mapping[str, Any]]:
        rows = self._records() if callable(self._records) else self._records
        return [r for r in rows if isinstance(r, Mapping)]

    def _side(self, side: str) -> list[tuple[ProcInfo, Mapping[str, Any]]]:
        out = []
        for row in self._rows():
            proc = _record_to_proc(row)
            if proc is not None and proc.side == side:
                out.append((proc, row))
        return out

    @staticmethod
    def _ports(row: Mapping[str, Any]) -> list[int]:
        ports = row.get("ports")
        return [p for p in ports if _opt_int(p) is not None] if isinstance(ports, list) else []

    def wsl_processes(self) -> list[ProcInfo] | Unreadable:
        if "wsl" in self.fail:
            return Unreadable(self.fail["wsl"])
        return [proc for proc, _ in self._side("wsl")]

    def wsl_listeners(self) -> list[Listener] | Unreadable:
        if "listeners" in self.fail:
            return Unreadable(self.fail["listeners"])
        return [Listener(port=p, side="wsl")
                for _, row in self._side("wsl") for p in self._ports(row)]

    def windows(self) -> WindowsScan | Unreadable:
        if "windows" in self.fail:
            return Unreadable(self.fail["windows"])
        rows = self._side("windows")
        listeners = tuple(Listener(port=p, side="windows", pid=proc.pid)
                          for proc, row in rows for p in self._ports(row))
        return WindowsScan(processes=tuple(proc for proc, _ in rows), listeners=listeners,
                           listeners_error=self.listeners_error)

    def lease_fds(self, pid: int) -> list[tuple[int, int]] | Unreadable:
        if "fds" in self.fail:
            return Unreadable(self.fail["fds"])
        identity = self._identity() if callable(self._identity) else self._identity
        for proc, row in self._side("wsl"):
            if proc.pid == pid:
                kind = row.get("lease_fd")
                if kind == "same":
                    return [tuple(identity) if identity is not None else _UNKNOWN_IDENTITY]
                if kind == "other":
                    return [_OTHER_IDENTITY]
                return []
        return []


def scan_for(app_home: str | Path, *, fake: bool,
             lease_identity: IdentitySource = None) -> ProcessScan:
    """The scan for the run: the fake device's ``foreign_procs`` under ``--fake`` (never
    PowerShell), else ``ProcScan``."""
    if fake:
        return FakeProcessScan.from_device(app_home, lease_identity=lease_identity)
    return ProcScan()


# ---------------------------------------------------------------------------
# Is the sister app sharing the lease? (§10.8.7)
# ---------------------------------------------------------------------------

def sister_sharing(wsl_procs: Sequence[ProcInfo] | Unreadable, scan: ProcessScan,
                   identity: tuple[int, int] | None) -> str:
    """``yes``, ``no_patch``, ``mismatch``, ``not_running`` or ``not_measurable`` (§10.8.7).

    ``mismatch`` wins over everything (any sister process with a lease fd of another identity);
    then an unreadable fd list (or no identity to compare with) is ``not_measurable``; then any
    lease fd with the identity is ``yes``; a GPU worker without one is ``no_patch``. A sister
    engine with neither a worker nor a lease fd holds no GPU memory and can't be judged yet, so it
    counts as ``not_running``."""
    if isinstance(wsl_procs, Unreadable):
        return "not_measurable"
    sister = [p for p in wsl_procs if fa.is_sister_process(p)]
    if not sister:
        return "not_running"
    unreadable = same = other = False
    for proc in sister:
        fds = scan.lease_fds(proc.pid)
        if isinstance(fds, Unreadable):
            unreadable = True
            continue
        for fd_identity in fds:
            if identity is not None and tuple(fd_identity) == tuple(identity):
                same = True
            else:
                other = True
    if other and identity is not None:
        return "mismatch"
    if unreadable or other:
        return "not_measurable"
    if same:
        return "yes"
    if any(fa.is_sister_worker(p) for p in sister):
        return "no_patch"
    return "not_running"


# ---------------------------------------------------------------------------
# Finding the apps and the verdict (§10.8.4)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class FoundApp:
    """An app of the table found running, with its evidence in ``EVIDENCE`` order."""

    app: str
    label: str
    hint: str
    residency: fa.Residency
    evidence: tuple[str, ...]
    pids: tuple[int, ...] = ()
    compute_mb: int | None = None   # memory its compute apps report, when nvidia-smi.exe gives it

    @classmethod
    def unknown(cls) -> FoundApp:
        return cls(app=fa.UNKNOWN.key, label=fa.UNKNOWN.label, hint=fa.UNKNOWN.hint,
                   residency=fa.UNKNOWN.residency, evidence=())


@dataclass(frozen=True)
class Found:
    apps: tuple[FoundApp, ...]
    wsl_matches: frozenset[tuple[str, int]]
    unmatched_compute: tuple[ComputeApp, ...]


def wsl_matches_of(procs: Iterable[ProcInfo]) -> frozenset[tuple[str, int]]:
    """``(app key, pid)`` for each WSL process a row matches: the cheap check of §10.8.1."""
    out = set()
    for proc in procs:
        app = fa.match_process(proc) if proc.side == "wsl" else None
        if app is not None:
            out.add((app.key, proc.pid))
    return frozenset(out)


def find_apps(wsl_procs: Sequence[ProcInfo], windows_procs: Sequence[ProcInfo],
              listeners: Sequence[Listener], compute_apps: Sequence[ComputeApp]) -> Found:
    """Match processes against the table (first row wins), attach compute apps by Windows pid and
    corroborate with listeners. Apps come back in table order."""
    evidence: dict[str, set[str]] = {}
    pids: dict[str, list[int]] = {}
    compute_mb: dict[str, int] = {}

    def add(key: str, kind: str, pid: int | None = None) -> None:
        evidence.setdefault(key, set()).add(kind)
        if pid is not None and pid not in pids.setdefault(key, []):
            pids[key].append(pid)

    wsl = wsl_matches_of(wsl_procs)
    for key, pid in sorted(wsl, key=lambda m: m[1]):
        add(key, "process", pid)
    windows = fa.match_windows(windows_procs)
    for pid, app in sorted(windows.items()):
        add(app.key, "process", pid)
    unmatched = []
    for capp in compute_apps:
        app = windows.get(capp["pid"])
        if app is None:
            unmatched.append(capp)
            continue
        add(app.key, "compute_app")
        if capp["used_mb"] is not None:
            compute_mb[app.key] = compute_mb.get(app.key, 0) + capp["used_mb"]
    for listener in listeners:
        for key in list(evidence):
            if fa.BY_KEY[key].corroborated_by(listener.port):
                add(key, "listener")
    apps = tuple(
        FoundApp(app=row.key, label=row.label, hint=row.hint, residency=row.residency,
                 evidence=tuple(e for e in EVIDENCE if e in evidence[row.key]),
                 pids=tuple(pids.get(row.key, ())), compute_mb=compute_mb.get(row.key))
        for row in fa.APPS if row.key in evidence)
    return Found(apps=apps, wsl_matches=wsl, unmatched_compute=tuple(unmatched))


@dataclass(frozen=True)
class Judgement:
    verdict: Verdict
    foreign_mb: int | None
    activity: bool | None
    apps: tuple[FoundApp, ...]
    reason: str | None
    reasons: tuple[str, ...]
    mean_used_mb: float | None
    mean_util_pct: float | None


def judge(samples: Sequence[WindowsSample], baseline: Baseline | None,
          apps: Sequence[FoundApp], *, voxpop_mb: int = 0, busy: Sequence[bool] | None = None,
          failures: Sequence[str] = ()) -> Judgement:
    """§10.8.4's verdict from the samples, the baseline and the apps found.

    ``busy[i]`` is True when a VoxPop command ran during sample ``i``: such samples count for
    memory, not for activity. ``failures`` are the reasons a reading or scan failed; any failure,
    or no baseline, makes the verdict ``not_measurable`` (never ``clear``), listing ``unknown``.
    ``foreign_mb`` is rounded to the MiB (halves up) and floored at 0 before it is compared.
    """
    reasons = list(failures)
    flags = list(busy) if busy is not None else [False] * len(samples)
    if len(flags) != len(samples):
        raise ValueError("busy must have one flag per sample")
    foreign = activity = None
    mean_used = mean_util = None
    if baseline is None:
        if not reasons:   # the caller's failures explain a missing baseline when there are any
            reasons.append(NO_BASELINE)
    elif samples:
        mean_used = statistics.fmean(s["used_mb"] for s in samples)
        foreign = max(0, math.floor(mean_used - baseline.used_mb - voxpop_mb + 0.5))
        quiet = [s["util_pct"] for s, b in zip(samples, flags) if not b]
        if quiet:
            mean_util = statistics.fmean(quiet)
            activity = mean_util > baseline.util_p95_pct + ACTIVITY_MARGIN_PCT
        else:
            reasons.append(BUSY_THROUGHOUT)
    elif not reasons:
        reasons.append(f"{CANT_READ_WINDOWS}: no samples were taken")
    listed = tuple(apps)
    if reasons:
        return Judgement(NOT_MEASURABLE, foreign, activity, listed + (FoundApp.unknown(),),
                         reasons[0], tuple(reasons), mean_used, mean_util)
    assert foreign is not None and activity is not None
    resident = any(a.residency == "process" for a in listed)
    if foreign <= FOREIGN_MB_LIMIT and not activity and not resident:
        return Judgement(CLEAR, foreign, activity, listed, None, (), mean_used, mean_util)
    if not listed:
        listed = (FoundApp.unknown(),)
    return Judgement(SHARED, foreign, activity, listed, None, (), mean_used, mean_util)


# ---------------------------------------------------------------------------
# The result and the guard
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class GuardResult:
    """One guard run: the verdict and everything it was judged from (for the GPU status, the
    lease log and incident notes)."""

    verdict: Verdict
    checked_at: str
    trigger: str
    foreign_mb: int | None
    activity: bool | None
    baseline_at: str | None
    apps: tuple[FoundApp, ...]
    reason: str | None
    reasons: tuple[str, ...]
    sharing: str
    voxpop_mb: int
    mean_used_mb: float | None
    mean_util_pct: float | None
    samples: tuple[WindowsSample, ...]
    compute_apps: tuple[ComputeApp, ...]
    unmatched_compute: tuple[ComputeApp, ...]
    wsl_used_mb: int | None                     # WSL device memory at the check (for reuse)
    wsl_matches: frozenset[tuple[str, int]]     # WSL processes the table matched (for reuse)
    notices: tuple[str, ...] = ()
    reused: bool = False
    reused_at: str | None = None
    monotonic: float = 0.0                      # when the full check ended (clock.monotonic)

    @property
    def app_keys(self) -> tuple[str, ...]:
        return tuple(a.app for a in self.apps)

    def as_status(self, remembered: Mapping[str, str] | None = None) -> dict[str, Any]:
        """The GPU status's ``guard`` object (§10.5.6). ``remembered`` is the
        ``gpu_guard_decisions`` setting: an app is ``remembered`` when it holds
        ``proceed_unproven``; ``unknown`` never is (§10.8.6)."""
        remembered = remembered or {}
        return {"verdict": self.verdict, "checked_at": self.checked_at,
                "foreign_mb": self.foreign_mb, "activity": self.activity,
                "baseline_at": self.baseline_at, "reason": self.reason,
                "apps": [{"app": a.app, "label": a.label, "evidence": list(a.evidence),
                          "remembered": (a.app != fa.UNKNOWN_KEY
                                         and remembered.get(a.app) == "proceed_unproven"),
                          "hint": a.hint} for a in self.apps]}

    def to_record(self) -> dict[str, Any]:
        """Everything, JSON-ready, for the lease log and incident notes."""
        return {"verdict": self.verdict, "checked_at": self.checked_at, "trigger": self.trigger,
                "reused": self.reused, "reused_at": self.reused_at,
                "foreign_mb": self.foreign_mb, "activity": self.activity,
                "baseline_at": self.baseline_at, "reason": self.reason,
                "reasons": list(self.reasons), fa.SHARING_FIELD: self.sharing,
                "voxpop_mb": self.voxpop_mb, "mean_used_mb": self.mean_used_mb,
                "mean_util_pct": self.mean_util_pct,
                "samples": [dict(s) for s in self.samples],
                "apps": [{"app": a.app, "evidence": list(a.evidence), "pids": list(a.pids),
                          "compute_mb": a.compute_mb} for a in self.apps],
                "compute_apps": [dict(c) for c in self.compute_apps],
                "unmatched_compute_apps": [dict(c) for c in self.unmatched_compute],
                "wsl_used_mb": self.wsl_used_mb,
                "wsl_matches": sorted([k, p] for k, p in self.wsl_matches)}


def handover_is_foreign(*, saw_foreign_holder: bool, own_write_mtime_ns: int | None,
                        dir_mtime_ns: int | None) -> bool:
    """§10.8.1: after acquiring the lease, was the previous holder another app? Yes when a foreign
    holder was seen during the wait, or the lease directory's ``st_mtime_ns`` differs from the
    one after VoxPop's own last write there (any other app's note write or delete changes it).
    Unknown times count as foreign: the guard then runs, which is the safe side."""
    return (saw_foreign_holder or own_write_mtime_ns is None or dir_mtime_ns is None
            or dir_mtime_ns != own_write_mtime_ns)


def lease_dir_mtime_ns(directory: str | Path) -> int | None:
    """The lease directory's ``st_mtime_ns`` (a stat only), or None when it can't be read."""
    try:
        return os.stat(directory).st_mtime_ns
    except OSError:
        return None


class Guard:
    """Runs the guard on the injected readings and scan, and keeps the last result and the sister
    app's sharing state for the GPU and lease status.

    ``baseline`` returns the stored ``gpu.idle_baseline`` value (None when there is none); it is
    read on every run, so a baseline measured in a GPU window counts at once. ``lease_identity`` is
    the lease file's ``(st_dev, st_ino)`` (or a callable giving it). ``busy`` says whether a VoxPop
    command is running. ``on_notice(key, text)`` receives the notices of §10.8.7: ``no_patch`` once
    per guard (one guard per engine start) and ``mismatch`` on each change into it.
    """

    def __init__(self, readings: GpuReadings, scan: ProcessScan, *,
                 baseline: Callable[[], object] | None = None,
                 lease_identity: IdentitySource = None,
                 busy: Callable[[], bool] | None = None,
                 on_notice: Callable[[str, str], None] | None = None,
                 samples: int = SAMPLES, interval_s: float = SAMPLE_INTERVAL_S) -> None:
        if samples < 1:
            raise ValueError("the guard needs at least one sample")
        self.readings = readings
        self.scan = scan
        self._baseline = baseline
        self._identity = lease_identity
        self._busy = busy
        self._on_notice = on_notice
        self._samples = samples
        self._interval = interval_s
        self._lock = threading.RLock()
        self._last: GuardResult | None = None
        self._sharing = "not_running"
        self._sharing_checked = False
        self._no_patch_noticed = False

    # -- state ---------------------------------------------------------------

    @property
    def last(self) -> GuardResult | None:
        with self._lock:
            return self._last

    @property
    def sharing(self) -> str:
        with self._lock:
            return self._sharing

    def lease_status_fields(self) -> dict[str, str]:
        """The guard's part of the lease status object (§10.3.8)."""
        return {fa.SHARING_FIELD: self.sharing}

    def _identity_now(self) -> Identity | None:
        ident = self._identity() if callable(self._identity) else self._identity
        return tuple(ident) if ident is not None else None  # type: ignore[return-value]

    def _set_sharing(self, sharing: str) -> tuple[str, ...]:
        notices = []
        previous = self._sharing if self._sharing_checked else None
        self._sharing, self._sharing_checked = sharing, True
        if sharing == "no_patch" and not self._no_patch_noticed:
            self._no_patch_noticed = True
            notices.append(("lease_no_patch", fa.NO_PATCH_NOTICE))
        if sharing == "mismatch" and previous != "mismatch":
            notices.append(("lease_mismatch", fa.MISMATCH_NOTICE))
        if sharing != previous:
            log.info("%s: %s", fa.SHARING_FIELD, sharing)
        for key, text in notices:
            if self._on_notice is not None:
                try:
                    self._on_notice(key, text)
                except Exception:   # a notice sink must never break the guard
                    log.exception("guard notice %s could not be delivered", key)
        return tuple(text for _, text in notices)

    def check_sharing(self) -> str:
        """At engine start: is the sister app sharing the lease? (§10.8.7)"""
        with self._lock:
            sharing = sister_sharing(self.scan.wsl_processes(), self.scan, self._identity_now())
            self._set_sharing(sharing)
            return sharing

    # -- running -------------------------------------------------------------

    def run(self, trigger: str = TRIGGER_CONTEXT, *, previous_holder: str | None = None,
            voxpop_mb: int = 0) -> GuardResult:
        """Run the guard. ``previous_holder`` is the app that held the lease before VoxPop took it
        (for ``handover``); ``voxpop_mb`` is the VRAM of VoxPop's live hosts with a context."""
        if trigger not in TRIGGERS:
            raise ValueError(f"unknown guard trigger {trigger!r}")
        if isinstance(voxpop_mb, bool) or not isinstance(voxpop_mb, int) or voxpop_mb < 0:
            raise ValueError(f"voxpop_mb must be a non-negative integer, got {voxpop_mb!r}")
        with self._lock:
            reused = self._try_reuse(trigger, previous_holder)
            if reused is not None:
                return reused
            result = self._full(trigger, voxpop_mb)
            self._log(result)
            self._last = result
            return result

    @staticmethod
    def reusable(result: GuardResult) -> bool:
        """Can a handover from the lease-sharing sister app reuse this verdict (§10.8.1)? A
        ``clear`` one can; so can a ``shared`` one without activity whose only app is the sister
        app itself (errata: its GPU worker exists whenever it holds a lease fd, so a ``clear``
        verdict after its turn is impossible while it has a model loaded, and the arbiter's
        remembered choice decides the same way on unchanged readings)."""
        if result.sharing != "yes" or result.wsl_used_mb is None:
            return False
        if result.verdict == CLEAR:
            return True
        return (result.verdict == SHARED and result.activity is False and bool(result.apps)
                and all(a.app == fa.SISTER_KEY for a in result.apps))

    def _try_reuse(self, trigger: str, previous_holder: str | None) -> GuardResult | None:
        """§10.8.1: after a handover from the lease-sharing sister app, reuse the last verdict
        (see ``reusable``) for 60 s while WSL device memory stays within 512 MiB of the guarded
        reading and the same WSL processes match. Context creation always runs the full guard."""
        last = self._last
        if (trigger != TRIGGER_HANDOVER or previous_holder != fa.SISTER_KEY or last is None
                or not self.reusable(last)):
            return None
        assert last.wsl_used_mb is not None
        clock = self.readings.clock
        if clock.monotonic() - last.monotonic > REUSE_S:
            return None
        memory = self.readings.device.read()
        if (isinstance(memory, Unreadable)
                or abs(memory["used_mb"] - last.wsl_used_mb) > REUSE_WSL_MB):
            return None
        procs = self.scan.wsl_processes()
        if isinstance(procs, Unreadable) or wsl_matches_of(procs) != last.wsl_matches:
            return None
        notices = self._set_sharing(sister_sharing(procs, self.scan, self._identity_now()))
        if self._sharing != "yes":
            return None
        result = replace(last, trigger=trigger, reused=True, reused_at=instant(clock.time()),
                         notices=notices)
        self._last = result
        log.info("GPU guard: %s reused after a handover (checked at %s)", last.verdict,
                 last.checked_at)
        return result

    def _full(self, trigger: str, voxpop_mb: int) -> GuardResult:
        windows = self.readings.windows
        clock = self.readings.clock
        failures: list[str] = []

        # The baseline, checked against the driver it was measured on (§10.8.3, §10.10.5).
        baseline: Baseline | None = None
        stored = self._baseline() if self._baseline is not None else None
        if stored is None:
            failures.append(NO_BASELINE)
        else:
            versions = windows.versions()
            if isinstance(versions, Unreadable):
                failures.append(f"{CANT_READ_WINDOWS}: {versions.reason}")
            else:
                baseline, why = parse_baseline(stored, driver_version=versions["driver_version"])
                if why is not None:
                    failures.append(why)

        # Five samples 1 s apart; without a baseline they can't be judged, so none are taken.
        samples: list[WindowsSample] = []
        busy: list[bool] = []
        if baseline is not None:
            for index in range(self._samples):
                if index:
                    clock.sleep(self._interval)
                was_busy = self._is_busy()
                sample = windows.sample()
                if isinstance(sample, Unreadable):
                    failures.append(f"{CANT_READ_WINDOWS}: {sample.reason}")
                    samples, busy = [], []
                    break
                samples.append(sample)
                busy.append(was_busy or self._is_busy())

        compute = windows.compute_apps()
        if isinstance(compute, Unreadable):
            failures.append(f"{CANT_READ_WINDOWS}: {compute.reason}")
            compute = []

        wsl = self.scan.wsl_processes()
        if isinstance(wsl, Unreadable):
            failures.append(f"{CANT_SCAN_WSL}: {wsl.reason}")
        win = self.scan.windows()
        if isinstance(win, Unreadable):
            failures.append(f"{CANT_SCAN_WINDOWS}: {win.reason}")
            win = WindowsScan(processes=())
        elif win.listeners_error:
            log.info("GPU guard: Windows listeners unavailable (%s)", win.listeners_error)
        wsl_listeners = self.scan.wsl_listeners()
        if isinstance(wsl_listeners, Unreadable):
            log.info("GPU guard: WSL listeners unavailable (%s)", wsl_listeners.reason)
            wsl_listeners = []

        memory = self.readings.device.read()
        notices = self._set_sharing(sister_sharing(wsl, self.scan, self._identity_now()))

        wsl_procs = [] if isinstance(wsl, Unreadable) else wsl
        found = find_apps(wsl_procs, win.processes, [*wsl_listeners, *win.listeners], compute)
        verdict = judge(samples if baseline is not None else [], baseline, found.apps,
                        voxpop_mb=voxpop_mb, busy=busy if baseline is not None else [],
                        failures=failures)
        return GuardResult(
            verdict=verdict.verdict, checked_at=instant(clock.time()), trigger=trigger,
            foreign_mb=verdict.foreign_mb, activity=verdict.activity,
            baseline_at=baseline.measured_at if baseline is not None else None,
            apps=verdict.apps, reason=verdict.reason, reasons=verdict.reasons,
            sharing=self._sharing, voxpop_mb=voxpop_mb, mean_used_mb=verdict.mean_used_mb,
            mean_util_pct=verdict.mean_util_pct, samples=tuple(samples),
            compute_apps=tuple(compute), unmatched_compute=found.unmatched_compute,
            wsl_used_mb=None if isinstance(memory, Unreadable) else memory["used_mb"],
            wsl_matches=found.wsl_matches, notices=notices, monotonic=clock.monotonic())

    def _is_busy(self) -> bool:
        if self._busy is None:
            return False
        try:
            return bool(self._busy())
        except Exception:   # can't tell: count the sample as VoxPop's, never as idle
            log.exception("GPU guard: the busy check failed")
            return True

    def _log(self, result: GuardResult) -> None:
        previous = self._last.verdict if self._last is not None else None
        apps = ", ".join(result.app_keys) or "none"
        if result.verdict == NOT_MEASURABLE:
            log.warning("GPU guard (%s): not_measurable: %s", result.trigger, result.reason)
        elif result.verdict != previous:
            log.info("GPU guard (%s): %s, foreign %s MiB, activity %s, apps %s", result.trigger,
                     result.verdict, result.foreign_mb, result.activity, apps)
