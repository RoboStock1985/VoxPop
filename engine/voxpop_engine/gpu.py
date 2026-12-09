"""GPU readings behind injectable interfaces (SPEC §10.11.1), and the VRAM arithmetic.

Each outside reading goes through one interface. This module holds the real implementations; an
engine started with ``--fake`` wires the fake device's instead (SPEC §9.6), so fake mode never
runs ``nvidia-smi``, ``nvidia-smi.exe`` or PowerShell for GPU evidence.

``DeviceMemory``  the whole card's memory as WSL sees it, for admission and settle (§10.7.1), and
                  the WSL driver and CUDA versions (§10.10.5). Real: ``WslDeviceMemory``, the WSL
                  ``nvidia-smi``, which sees every app's use and needs no CUDA context (the engine
                  never imports torch).
``WindowsGpu``    the card from Windows, for the foreign-GPU guard and the rolling record
                  (§10.8.2, §10.10.2, §10.10.5): memory with utilisation, the compute apps, the
                  versions and the ``-lms`` stream. Real: ``InteropWindowsGpu``, ``nvidia-smi.exe``
                  through WSL interop. Utilisation comes only from here: inside WSL,
                  ``nvidia-smi`` can't report it.
``Clock``         monotonic time, wall time and waiting. Real: ``SystemClock``.

A reading that fails is ``Unreadable``: state ``not_measurable`` with the reason (§1.5.4,
§10.7.1), never a zero or a guess; readings never raise for a GPU condition. One-shot queries run
through ``helpers.run_helper`` (on a timeout SIGTERM, then abandoned, never killed: §3.3), one at a
time per tool, and while an abandoned call's process still runs, the next reading from that tool
is ``not_measurable``. Readings block (normally well under a second; at most the timeout plus the
grace period), so async callers run them in a thread (``asyncio.to_thread``).
"""
from __future__ import annotations

import logging
import os
import re
import subprocess
import threading
import time
from collections import deque
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Final, Literal, Protocol, TypedDict, TypeVar, runtime_checkable

from .config import NVIDIA_SMI
from .helpers import HelperError, HelperResult, SamplerGuard, run_helper

log = logging.getLogger(__name__)

_T = TypeVar("_T")

NOT_MEASURABLE: Final = "not_measurable"

# WSL nvidia-smi: the whole card's memory (§10.7.1).
QUERY_TIMEOUT_S: Final = 5.0
QUERY_ARGS: Final = ("--query-gpu=memory.total,memory.used,memory.free",
                     "--format=csv,noheader,nounits")

# Windows nvidia-smi.exe through interop (§10.8.2, §10.10.2, §10.10.5).
WINDOWS_NVIDIA_SMI: Final = "/mnt/c/Windows/System32/nvidia-smi.exe"
WINDOWS_QUERY_TIMEOUT_S: Final = 10.0   # a Windows process started through interop can be slow
WINDOWS_SAMPLE_ARGS: Final = ("--query-gpu=memory.used,memory.total,utilization.gpu",
                              "--format=csv,noheader,nounits")
COMPUTE_APPS_ARGS: Final = ("--query-compute-apps=pid,process_name,used_memory",
                            "--format=csv,noheader,nounits")
WINDOWS_VERSION_ARGS: Final = ("--query-gpu=name,driver_version,vbios_version",
                               "--format=csv,noheader")
EVENT_REASONS_FIELD: Final = "clocks_event_reasons.active"
THROTTLE_REASONS_FIELD: Final = "clocks_throttle_reasons.active"   # the older drivers' name
STREAM_INTERVAL_MS: Final = 3000
STREAM_BACKLOG: Final = 100   # samples kept for a slow reader; beyond that the oldest go

_STREAM_FIELDS: Final = 11
_WINDOWS_CWD: Final = "/mnt/c"   # Windows programs started from a Linux folder complain about UNC
_GUARD_RELEASE_S: Final = 0.2
_GUARD_POLL_S: Final = 0.01
_REAP_S: Final = 5.0


# ---------------------------------------------------------------------------
# Readings
# ---------------------------------------------------------------------------

class GpuMemory(TypedDict):
    """The whole card from WSL, in MiB. No utilisation: WSL can't report it (§10.8.2)."""
    total_mb: int
    used_mb: int
    free_mb: int


class WslVersions(TypedDict):
    smi_version: str      # the WSL nvidia-smi's own version
    driver_version: str   # the Windows driver, as WSL reports it
    cuda_version: str


class WindowsSample(TypedDict):
    """One sample of the card from Windows (§10.8.2)."""
    used_mb: int
    total_mb: int
    util_pct: int


class ComputeApp(TypedDict):
    pid: int              # a Windows pid; WSL processes don't appear one by one
    process_name: str     # as nvidia-smi.exe prints it, usually the full Windows path
    used_mb: int | None   # None when not reported ([N/A] on a WDDM card)


class WindowsVersions(TypedDict):
    name: str
    driver_version: str
    vbios_version: str


class WinRecord(TypedDict):
    """One line of the stream: the rolling record's ``win`` object (§10.10.2). The fields after
    the memory are None when the driver doesn't report them ([N/A], [Not Supported])."""
    used_mb: int
    total_mb: int
    util_pct: int | None
    mem_util_pct: int | None
    temp_c: int | None
    power_w: float | None
    sm_mhz: int | None
    mem_mhz: int | None
    event_reasons: str | None
    pstate: str | None


@dataclass(frozen=True)
class Unreadable:
    """A failed reading: state ``not_measurable`` (§1.5.4) and the reason, in words the GPU status
    and the lease log can show ("Can't read GPU memory: <reason>", §10.7.1). Never a pass, a zero
    or "clear"."""

    reason: str
    state: Literal["not_measurable"] = field(default="not_measurable", init=False)


# ---------------------------------------------------------------------------
# The interfaces (§10.11.1)
# ---------------------------------------------------------------------------

@runtime_checkable
class DeviceMemory(Protocol):
    """The whole card from WSL. Fake: the simulated 32,607 MiB card (§9.6.2)."""

    def read(self) -> GpuMemory | Unreadable:
        """Total, used and free MiB of the first GPU (§10.7.1)."""
        ...

    def versions(self) -> WslVersions | Unreadable:
        """The WSL tool's driver and CUDA versions, for the version record (§10.10.5)."""
        ...


@runtime_checkable
class GpuStream(Protocol):
    """A running stream of ``WinRecord`` samples (§10.10.2)."""

    event_field: str   # the clock-event reasons field the driver accepted (recorded, §10.10.2)

    @property
    def ended(self) -> bool:
        ...

    def get(self, timeout: float | None = None) -> WinRecord | Unreadable | None:
        """The next sample, oldest first. ``Unreadable`` for a line that doesn't parse and, once
        the stream has ended, for the end (every later call, at once); None when nothing arrived
        within ``timeout`` seconds."""
        ...

    def close(self) -> None:
        """End the stream by closing its pipe (§10.4.4); never a signal."""
        ...


@runtime_checkable
class WindowsGpu(Protocol):
    """The card from Windows. Fake: scripted samples (§9.6.1, §9.6.3)."""

    def sample(self) -> WindowsSample | Unreadable:
        """Memory used and total, and utilisation: one of the guard's samples (§10.8.2)."""
        ...

    def compute_apps(self) -> list[ComputeApp] | Unreadable:
        """The Windows processes with a compute context (§10.8.2)."""
        ...

    def versions(self) -> WindowsVersions | Unreadable:
        """The GPU name and the driver and VBIOS versions (§10.10.5)."""
        ...

    def open_stream(self, interval_ms: int = STREAM_INTERVAL_MS) -> GpuStream | Unreadable:
        """Start the rolling record's stream (§10.10.2)."""
        ...


@runtime_checkable
class Clock(Protocol):
    """Time for the GPU-safety timers. Fake: controllable (§9.6.5)."""

    def monotonic(self) -> float:
        """Seconds for elapsed time and timeouts."""
        ...

    def time(self) -> float:
        """Wall-clock seconds since the epoch, for timestamps."""
        ...

    def sleep(self, seconds: float) -> None:
        """Wait (a fake clock advances instead)."""
        ...


# ---------------------------------------------------------------------------
# Parsing nvidia-smi output
# ---------------------------------------------------------------------------

def _lines(text: str) -> list[str]:
    return [line.strip() for line in text.splitlines() if line.strip()]


def _first_gpu(text: str) -> str:
    """The first GPU's line: GPU 0, the device ``cuda`` lands on in this single-GPU setup."""
    lines = _lines(text)
    if not lines:
        raise ValueError("nvidia-smi printed no GPU")
    return lines[0]


def _fields(line: str, count: int) -> list[str]:
    fields = [value.strip() for value in line.split(",")]
    if len(fields) != count:
        raise ValueError(f"expected {count} values, got {line!r}")
    return fields


def _not_reported(value: str) -> bool:
    """nvidia-smi's markers for a value it can't give: [N/A], [Not Supported], [Unknown Error]..."""
    return value in ("", "N/A") or (value.startswith("[") and value.endswith("]"))


def _optional_int(value: str, line: str) -> int | None:
    if _not_reported(value):
        return None
    try:
        return int(value)
    except ValueError:
        raise ValueError(f"non-numeric value {value!r} in {line!r}") from None


def _optional_float(value: str, line: str) -> float | None:
    if _not_reported(value):
        return None
    try:
        return float(value)
    except ValueError:
        raise ValueError(f"non-numeric value {value!r} in {line!r}") from None


def parse_nvidia_smi(text: str) -> GpuMemory:
    """Parse WSL ``memory.total,memory.used,memory.free`` CSV (MiB, no header, no units).

    One line per GPU; the first is reported. Raises ``ValueError`` with the reason when the output
    is not three non-negative integers ("[N/A]" included).
    """
    line = _first_gpu(text)
    values = _fields(line, 3)
    try:
        total, used, free = (int(value) for value in values)
    except ValueError:
        raise ValueError(f"non-numeric memory values {line!r}") from None
    if total <= 0 or used < 0 or free < 0:
        raise ValueError(f"implausible memory values {line!r}")
    return GpuMemory(total_mb=total, used_mb=used, free_mb=free)


_SMI_HEADER: Final = re.compile(
    r"NVIDIA-SMI\s+(\S+)\s+Driver Version:\s*(\S+)\s+CUDA Version:\s*(\S+)")


def parse_wsl_versions(text: str) -> WslVersions:
    """The versions in the header of the ``nvidia-smi`` status table (§10.10.5)."""
    match = _SMI_HEADER.search(text)
    if match is None:
        raise ValueError("no 'NVIDIA-SMI ... Driver Version ... CUDA Version' header")
    smi, driver, cuda = match.groups()
    return WslVersions(smi_version=smi, driver_version=driver, cuda_version=cuda)


def parse_windows_sample(text: str) -> WindowsSample:
    """Parse ``memory.used,memory.total,utilization.gpu`` from ``nvidia-smi.exe`` (MiB, MiB, %).

    The first GPU is reported. Raises ``ValueError`` unless all three are integers ("[N/A]" is
    not) with ``total > 0``, ``0 <= used <= total`` and ``0 <= util <= 100``.
    """
    line = _first_gpu(text)
    values = _fields(line, 3)
    try:
        used, total, util = (int(value) for value in values)
    except ValueError:
        raise ValueError(f"non-numeric values {line!r}") from None
    if total <= 0 or not 0 <= used <= total or not 0 <= util <= 100:
        raise ValueError(f"implausible values {line!r}")
    return WindowsSample(used_mb=used, total_mb=total, util_pct=util)


def parse_compute_apps(text: str) -> list[ComputeApp]:
    """Parse ``pid,process_name,used_memory`` lines from ``nvidia-smi.exe``; no output: none.

    The CSV isn't quoted and a Windows path may hold a comma, so the pid ends at the first comma
    and the memory starts after the last. Memory not reported ("[N/A]", a WDDM card) is None.
    """
    apps: list[ComputeApp] = []
    for line in _lines(text):
        if line.lower().startswith("no running processes found"):
            continue
        pid_text, first_comma, rest = line.partition(",")
        name, last_comma, memory = rest.rpartition(",")
        name = name.strip()
        if not first_comma or not last_comma or not name:
            raise ValueError(f"expected pid, process name and memory, got {line!r}")
        try:
            pid = int(pid_text.strip())
        except ValueError:
            raise ValueError(f"non-numeric pid {line!r}") from None
        used = _optional_int(memory.strip(), line)
        if pid <= 0 or (used is not None and used < 0):
            raise ValueError(f"implausible values {line!r}")
        apps.append(ComputeApp(pid=pid, process_name=name, used_mb=used))
    return apps


def parse_windows_versions(text: str) -> WindowsVersions:
    """Parse ``name,driver_version,vbios_version`` (only the name could hold a comma)."""
    line = _first_gpu(text)
    values = [value.strip() for value in line.rsplit(",", 2)]
    if len(values) != 3 or not all(values):
        raise ValueError(f"expected 3 values, got {line!r}")
    name, driver, vbios = values
    return WindowsVersions(name=name, driver_version=driver, vbios_version=vbios)


def stream_query(event_field: str = EVENT_REASONS_FIELD) -> str:
    """The stream's ``--query-gpu`` argument (§10.10.2) with the given clock-event reasons field."""
    return ("--query-gpu=timestamp,memory.used,memory.total,utilization.gpu,utilization.memory,"
            f"temperature.gpu,power.draw,clocks.sm,clocks.mem,{event_field},pstate")


def parse_stream_line(line: str) -> WinRecord:
    """Parse one line of the stream (§10.10.2) into the record's ``win`` object.

    nvidia-smi.exe's own timestamp (local time) must be there but isn't kept: the record's ``at``
    comes from the engine's clock. The memory must be readable; the other values are None when
    not reported. Raises ``ValueError`` with the reason otherwise.
    """
    line = line.strip()
    (stamp, used, total, util, mem_util, temp, power, sm_clock, mem_clock, reasons,
     pstate) = _fields(line, _STREAM_FIELDS)
    if _not_reported(stamp):
        raise ValueError(f"no timestamp in {line!r}")
    try:
        used_mb, total_mb = int(used), int(total)
    except ValueError:
        raise ValueError(f"non-numeric memory values {line!r}") from None
    if total_mb <= 0 or not 0 <= used_mb <= total_mb:
        raise ValueError(f"implausible memory values {line!r}")
    return WinRecord(
        used_mb=used_mb, total_mb=total_mb, util_pct=_optional_int(util, line),
        mem_util_pct=_optional_int(mem_util, line), temp_c=_optional_int(temp, line),
        power_w=_optional_float(power, line), sm_mhz=_optional_int(sm_clock, line),
        mem_mhz=_optional_int(mem_clock, line),
        event_reasons=None if _not_reported(reasons) else reasons,
        pstate=None if _not_reported(pstate) else pstate)


# ---------------------------------------------------------------------------
# Running the tools
# ---------------------------------------------------------------------------

Runner = Callable[[Sequence[str], float], HelperResult]
"""Runs one query to completion: ``(argv, timeout_s) -> HelperResult`` (any exit code); raises
``HelperError`` (``helpers.NotMeasurable`` included) when it can't. Tests inject a replay of
recorded output."""

Spawner = Callable[[Sequence[str]], Any]
"""Starts the stream's process: ``argv ->`` a Popen-like object with ``stdout`` (text lines, stderr
merged in), ``pid`` and ``wait(timeout)``; raises ``OSError`` when it can't."""


class HelperRunner:
    """The real ``Runner``: ``helpers.run_helper`` with a ``SamplerGuard``, one call at a time.

    Calls are serialised, so two readers asking at once each get a fresh reading. The guard stays
    busy while an abandoned call's process still runs (§3.3); the next call then raises
    ``helpers.NotMeasurable`` at once, without starting another process.
    """

    def __init__(self, name: str, *, env: Mapping[str, str] | None = None,
                 cwd: str | None = None) -> None:
        self.name = name
        self.guard = SamplerGuard()
        self._env = env
        self._cwd = cwd
        self._lock = threading.Lock()

    def __call__(self, args: Sequence[str], timeout: float) -> HelperResult:
        with self._lock:
            # run_helper frees the guard from a thread just after the process ends; give that
            # thread a moment, so only a process that is really still running blocks this call.
            deadline = time.monotonic() + _GUARD_RELEASE_S
            while self.guard.busy and time.monotonic() < deadline:
                time.sleep(_GUARD_POLL_S)
            return run_helper(args, timeout=timeout, env=self._env, cwd=self._cwd,
                              guard=self.guard, name=self.name)


class _FailureLog:
    """Logs a reading's failure when it starts or changes and its recovery once, not on every
    poll: a lasting problem (no driver, WSL without GPU support) would otherwise fill the log."""

    def __init__(self, what: str) -> None:
        self._what = what
        self._lock = threading.Lock()
        self._last: str | None = None

    def failed(self, reason: str) -> Unreadable:
        with self._lock:
            previous, self._last = self._last, reason
        if reason != previous:
            log.warning("%s unavailable (not_measurable): %s", self._what, reason)
        return Unreadable(reason)

    def recovered(self) -> None:
        with self._lock:
            previous, self._last = self._last, None
        if previous is not None:
            log.info("%s works again (was: %s)", self._what, previous)


def _exit_reason(label: str, result: HelperResult) -> str:
    detail = (result.error_text.strip() or result.text.strip()).splitlines()
    return f"{label} exited with {result.returncode}" + (f": {detail[0].strip()}" if detail else "")


def _query(run: Runner, args: Sequence[str], timeout: float, parse: Callable[[str], _T],
           label: str, failures: _FailureLog) -> _T | Unreadable:
    """Run one query and parse its output; any failure is ``Unreadable`` with the reason."""
    try:
        result = run(args, timeout)
    except HelperError as exc:   # not started, timed out, abandoned, or the last call still runs
        return failures.failed(str(exc))
    if result.returncode != 0:
        return failures.failed(_exit_reason(label, result))
    try:
        value = parse(result.text)
    except ValueError as exc:
        return failures.failed(f"unexpected {label} output: {exc}")
    failures.recovered()
    return value


# ---------------------------------------------------------------------------
# The real implementations
# ---------------------------------------------------------------------------

class WslDeviceMemory:
    """The real ``DeviceMemory``: WSL ``nvidia-smi``, 5 s timeout, the first GPU (§10.7.1)."""

    def __init__(self, *, runner: Runner | None = None, exe: str = NVIDIA_SMI,
                 env: Mapping[str, str] | None = None) -> None:
        self.exe = exe
        self._run: Runner = runner if runner is not None else HelperRunner("nvidia-smi", env=env)
        self._memory = _FailureLog("GPU memory query")
        self._versions = _FailureLog("WSL nvidia-smi version query")

    def read(self) -> GpuMemory | Unreadable:
        return _query(self._run, [self.exe, *QUERY_ARGS], QUERY_TIMEOUT_S, parse_nvidia_smi,
                      "nvidia-smi", self._memory)

    def versions(self) -> WslVersions | Unreadable:
        return _query(self._run, [self.exe], QUERY_TIMEOUT_S, parse_wsl_versions, "nvidia-smi",
                      self._versions)


def _spawn_stream(args: Sequence[str], *, env: Mapping[str, str] | None,
                  cwd: str | None) -> subprocess.Popen[str]:
    """Start the stream: stderr merged into stdout (a driver message reads as an unreadable
    line), text lines, no stdin."""
    return subprocess.Popen(list(args), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                            errors="replace", cwd=cwd, env=None if env is None else dict(env))


class InteropWindowsGpu:
    """The real ``WindowsGpu``: ``nvidia-smi.exe`` through WSL interop."""

    def __init__(self, *, runner: Runner | None = None, spawn: Spawner | None = None,
                 exe: str = WINDOWS_NVIDIA_SMI, env: Mapping[str, str] | None = None) -> None:
        self.exe = exe
        cwd = _WINDOWS_CWD if os.path.isdir(_WINDOWS_CWD) else None
        self._run: Runner = (runner if runner is not None
                             else HelperRunner("nvidia-smi.exe", env=env, cwd=cwd))
        self._spawn: Spawner = (spawn if spawn is not None
                                else lambda args: _spawn_stream(args, env=env, cwd=cwd))
        self._sample = _FailureLog("Windows GPU sample")
        self._apps = _FailureLog("Windows GPU compute-apps query")
        self._versions = _FailureLog("Windows GPU version query")
        self._stream = _FailureLog("Windows GPU stream")

    def sample(self) -> WindowsSample | Unreadable:
        return _query(self._run, [self.exe, *WINDOWS_SAMPLE_ARGS], WINDOWS_QUERY_TIMEOUT_S,
                      parse_windows_sample, "nvidia-smi.exe", self._sample)

    def compute_apps(self) -> list[ComputeApp] | Unreadable:
        return _query(self._run, [self.exe, *COMPUTE_APPS_ARGS], WINDOWS_QUERY_TIMEOUT_S,
                      parse_compute_apps, "nvidia-smi.exe", self._apps)

    def versions(self) -> WindowsVersions | Unreadable:
        return _query(self._run, [self.exe, *WINDOWS_VERSION_ARGS], WINDOWS_QUERY_TIMEOUT_S,
                      parse_windows_versions, "nvidia-smi.exe", self._versions)

    def open_stream(self, interval_ms: int = STREAM_INTERVAL_MS) -> GpuStream | Unreadable:
        """Start the rolling record's stream (§10.10.2), VoxPop's own long-running interop process.

        A one-shot query with the same fields runs first. If the driver rejects
        ``clocks_event_reasons.active``, the older ``clocks_throttle_reasons.active`` is used, and
        the stream's ``event_field`` records which. Restarting after an exit (5 s, doubling to
        5 minutes) is the caller's.
        """
        if isinstance(interval_ms, bool) or not isinstance(interval_ms, int) or interval_ms <= 0:
            raise ValueError(f"interval_ms must be a positive integer, got {interval_ms!r}")
        event_field = EVENT_REASONS_FIELD
        probe = self._probe(event_field)
        if probe == "rejected":
            log.info("nvidia-smi.exe rejects %s; the stream uses %s", EVENT_REASONS_FIELD,
                     THROTTLE_REASONS_FIELD)
            event_field = THROTTLE_REASONS_FIELD
            probe = self._probe(event_field)
        if isinstance(probe, Unreadable):
            return probe
        args = [self.exe, stream_query(event_field), "--format=csv,noheader,nounits",
                "-lms", str(interval_ms)]
        try:
            proc = self._spawn(args)
        except (OSError, subprocess.SubprocessError) as exc:
            return self._stream.failed(f"Cannot start the nvidia-smi.exe stream: {exc}")
        self._stream.recovered()
        log.info("nvidia-smi.exe stream started (pid %s, %s, every %d ms)",
                 getattr(proc, "pid", "?"), event_field, interval_ms)
        return InteropGpuStream(proc, event_field)

    def _probe(self, event_field: str) -> Unreadable | Literal["ok", "rejected"]:
        args = [self.exe, stream_query(event_field), "--format=csv,noheader,nounits"]
        try:
            result = self._run(args, WINDOWS_QUERY_TIMEOUT_S)
        except HelperError as exc:
            return self._stream.failed(str(exc))
        if result.returncode != 0:
            said = f"{result.text}\n{result.error_text}"
            if (event_field == EVENT_REASONS_FIELD and event_field in said
                    and "not a valid field" in said.lower()):
                return "rejected"
            return self._stream.failed(_exit_reason("nvidia-smi.exe", result))
        try:
            parse_stream_line(_first_gpu(result.text))
        except ValueError as exc:
            return self._stream.failed(f"unexpected nvidia-smi.exe output: {exc}")
        return "ok"


class InteropGpuStream:
    """The running ``nvidia-smi.exe -lms`` stream (§10.10.2), a ``GpuStream``.

    A daemon thread reads its lines and ``get`` hands them out, oldest first. ``close`` ends it the
    way §10.4.4 says, by closing the pipe: the reader closes it when the next line arrives (a
    close from another thread would wait on the reader's lock), the tool's next write fails and it
    ends by itself. Nothing here signals it.
    """

    def __init__(self, proc: Any, event_field: str) -> None:
        self.event_field = event_field
        self.pid: int | None = getattr(proc, "pid", None)
        self._proc = proc
        self._cond = threading.Condition()
        self._items: deque[WinRecord | Unreadable] = deque(maxlen=STREAM_BACKLOG)
        self._end: str | None = None
        self._closed = False
        threading.Thread(target=self._pump, daemon=True, name=f"gpu-stream-{self.pid}").start()

    @property
    def ended(self) -> bool:
        with self._cond:
            return self._end is not None

    def get(self, timeout: float | None = None) -> WinRecord | Unreadable | None:
        with self._cond:
            self._cond.wait_for(lambda: bool(self._items) or self._end is not None, timeout)
            if self._items:
                return self._items.popleft()
            if self._end is not None:
                return Unreadable(self._end)
            return None

    def close(self) -> None:
        with self._cond:
            if self._closed:
                return
            self._closed = True
            self._items.clear()
            if self._end is None:
                self._end = "the nvidia-smi.exe stream was closed by VoxPop"
            self._cond.notify_all()

    def _pump(self) -> None:
        stdout = self._proc.stdout
        last_bad: str | None = None   # the last line, when it didn't parse: the end's likely cause
        try:
            for raw in stdout:
                if self._closed:
                    break
                line = raw.strip()
                if not line:
                    continue
                item: WinRecord | Unreadable
                try:
                    item = parse_stream_line(line)
                    last_bad = None
                except ValueError as exc:
                    item = Unreadable(f"unexpected nvidia-smi.exe output: {exc}")
                    last_bad = line
                with self._cond:
                    if self._closed:
                        break
                    self._items.append(item)
                    self._cond.notify_all()
        except (OSError, ValueError) as exc:   # the pipe broke
            last_bad = f"reading its output failed: {exc}"
        finally:
            try:
                stdout.close()
            except OSError:
                pass
        try:
            code: int | None = self._proc.wait(timeout=_REAP_S)
        except subprocess.TimeoutExpired:
            code = None   # left to end by itself; never killed
        if code is None:
            reason = "the nvidia-smi.exe stream's output ended, but it is still running"
        else:
            reason = f"nvidia-smi.exe stream ended (exit code {code})"
        if last_bad:
            reason += f": {last_bad}"
        with self._cond:
            closed = self._closed
            if self._end is None:
                self._end = reason
            self._cond.notify_all()
        if closed:
            log.info("nvidia-smi.exe stream (pid %s) closed", self.pid)
        else:
            log.warning("%s", reason)


class SystemClock:
    """The real ``Clock``: ``time.monotonic``, ``time.time`` and ``time.sleep``."""

    def monotonic(self) -> float:
        return time.monotonic()

    def time(self) -> float:
        return time.time()

    def sleep(self, seconds: float) -> None:
        time.sleep(seconds)


@dataclass(frozen=True)
class GpuReadings:
    """The GPU injection points of §10.11.1 that live here, as the engine hands them to admission,
    settle, the guard and the rolling record."""

    device: DeviceMemory
    windows: WindowsGpu
    clock: Clock


def real_readings(env: Mapping[str, str] | None = None) -> GpuReadings:
    """The real sources. ``env`` is the tools' environment (§3.4: ``helpers.tool_environment``);
    None inherits the engine's. Building them runs nothing. Fake mode wires the fake device's
    seams instead (§9.6)."""
    return GpuReadings(device=WslDeviceMemory(env=env), windows=InteropWindowsGpu(env=env),
                       clock=SystemClock())


# ---------------------------------------------------------------------------
# The VRAM check
# ---------------------------------------------------------------------------

class VramCheck(TypedDict):
    ok: bool
    need_mb: int             # what the model needs (its budget), as passed in
    effective_free_mb: int   # free + (worker_reserved if exclusive else 0)
    required_mb: int         # need + headroom: what effective_free must cover
    message: str


def _gb(mb: int) -> str:
    return f"{mb / 1024:.1f} GB"


def vram_check(need_mb: int, free_mb: int, worker_reserved_mb: int, exclusive: bool,
               headroom_mb: int) -> VramCheck:
    """Can a model needing ``need_mb`` load now while leaving ``headroom_mb`` spare?

    An exclusive load first unloads whatever the worker holds, so the worker's own
    reservation counts as free; a non-exclusive load keeps it resident. Raises
    ``ValueError`` for negative inputs (a caller bug, not a GPU condition).
    """
    for name, value in (("need_mb", need_mb), ("free_mb", free_mb),
                        ("worker_reserved_mb", worker_reserved_mb), ("headroom_mb", headroom_mb)):
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise ValueError(f"{name} must be a non-negative integer, got {value!r}")
    effective_free = free_mb + (worker_reserved_mb if exclusive else 0)
    required = need_mb + headroom_mb
    ok = effective_free >= required
    breakdown = f"{_gb(need_mb)} model + {_gb(headroom_mb)} headroom"
    if ok:
        message = f"VRAM OK: need {_gb(required)} ({breakdown}), {_gb(effective_free)} free"
    else:
        message = f"Waiting for VRAM: need {_gb(required)} ({breakdown}), {_gb(effective_free)} free"
    return VramCheck(ok=ok, need_mb=need_mb, effective_free_mb=effective_free,
                     required_mb=required, message=message)


def fake_readings(app_home: str | Path, env: Mapping[str, str] | None = None) -> GpuReadings:
    """The fake device's seams (SPEC §9.6): an engine started with ``--fake`` uses these and never
    runs ``nvidia-smi`` or ``nvidia-smi.exe``. Imported late: ``fake_device`` imports this module."""
    from .fake_device import FakeDeviceMemory, FakeWindowsGpu
    clock = SystemClock()
    device = FakeDeviceMemory(app_home, clock=clock, env=env)
    return GpuReadings(device=device, windows=FakeWindowsGpu(app_home, device, env), clock=clock)


def readings_for(app_home: str | Path, *, fake: bool,
                 env: Mapping[str, str] | None = None) -> GpuReadings:
    """The readings for the run: fake under ``--fake``, else the real sources."""
    return fake_readings(app_home, env) if fake else real_readings(env)
