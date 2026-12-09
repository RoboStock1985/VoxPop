"""The fake device, the section ledger and fake time (SPEC §9.6.1-§9.6.5).

A worker-side module: fake GPU processes write their reservations and ledger lines through it, and
the engine started with ``--fake`` reads the scripted machine through it (``gpu.fake_readings``).
Nothing here runs ``nvidia-smi``, opens ``/dev/kmsg`` or touches the real lease directory.

``<app home>/fake/device.json``   the scripted machine, re-read on every query (§9.6.1)
``<app home>/fake/vram/<pid>.json``  each fake GPU process's reservation (§9.6.2)
``<app home>/fake/sections.log``   the section ledger (§9.6.4)
"""
from __future__ import annotations

import json
import logging
import os
import secrets
import threading
import time
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final

from .gpu import (STREAM_INTERVAL_MS, Clock, ComputeApp, GpuMemory, Unreadable,
                  WindowsSample, WindowsVersions, WinRecord, WslVersions)

log = logging.getLogger(__name__)

FAKE_DIR: Final = "fake"
CONTROL_FILE: Final = "device.json"
VRAM_DIR: Final = "vram"
LEDGER_FILE: Final = "sections.log"
SCHEMA: Final = 1
FAKE_VERSION: Final = "fake"
DEFAULT_SEC_PER_SEC: Final = 0.05
ENV_SEC_PER_SEC: Final = "VOXPOP_FAKE_SEC_PER_SEC"
ENV_TIME_SCALE: Final = "VOXPOP_FAKE_TIME_SCALE"

DEFAULTS: Final[dict[str, Any]] = {
    "schema": SCHEMA, "total_mb": 32607, "foreign_used_mb": 0, "windows_used_mb": None,
    "windows_util_pct": 0, "foreign_procs": [], "settle": True, "settle_s": 0.5,
    "smi_fail": False, "kernel_log_readable": True, "kmsg": [], "windows_events": [],
}


def fake_dir(app_home: str | Path) -> Path:
    return Path(app_home) / FAKE_DIR


def _write_atomic(directory: Path, name: str, data: bytes) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    part = directory / f"{name}.{secrets.token_hex(4)}.part"
    part.write_bytes(data)
    os.replace(part, directory / name)


# ---------------------------------------------------------------------------
# The control file (§9.6.1)
# ---------------------------------------------------------------------------

def write_device(app_home: str | Path, **fields: Any) -> None:
    """Script the fake machine (tests): the given fields, atomically (``.part`` and rename). An
    unknown field is a test bug."""
    unknown = set(fields) - set(DEFAULTS)
    if unknown:
        raise ValueError(f"Unknown device.json field(s): {sorted(unknown)}")
    _write_atomic(fake_dir(app_home), CONTROL_FILE,
                  json.dumps({"schema": SCHEMA, **fields}).encode())


def read_device(app_home: str | Path) -> dict[str, Any]:
    """The control file over the defaults. Missing, or unreadable as JSON, means every default
    (an unreadable one is logged); unknown fields are ignored; a field of the wrong type falls
    back to its default."""
    values = {k: (list(v) if isinstance(v, list) else v) for k, v in DEFAULTS.items()}
    try:
        raw = (fake_dir(app_home) / CONTROL_FILE).read_bytes()
    except OSError:
        return values
    try:
        obj = json.loads(raw)
    except ValueError:
        log.warning("fake/device.json is not valid JSON; using the defaults")
        return values
    if not isinstance(obj, dict):
        return values
    for key, default in DEFAULTS.items():
        if key not in obj:
            continue
        value = obj[key]
        if default is None:   # windows_used_mb: null or a number
            ok = value is None or _is_num(value)
        elif isinstance(default, bool):
            ok = isinstance(value, bool)
        elif isinstance(default, list):
            ok = isinstance(value, list)
        else:
            ok = _is_num(value)
        if ok:
            values[key] = value
    return values


def _is_num(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


# ---------------------------------------------------------------------------
# Fake VRAM (§9.6.2)
# ---------------------------------------------------------------------------

def _start_ticks(pid: int, proc_root: Path) -> int | None:
    from .lease import start_ticks
    return start_ticks(pid, proc_root)


def _alive(pid: int, ticks: int, proc_root: Path) -> bool:
    from .lease import process_matches
    return process_matches(pid, ticks, proc_root)


def write_reservation(app_home: str | Path, reserved_mb: int, pid: int | None = None,
                      proc_root: Path = Path("/proc")) -> None:
    """A fake GPU process records its reservation whenever it changes (call with 0 to release)."""
    pid = os.getpid() if pid is None else pid
    ticks = _start_ticks(pid, proc_root)
    _write_atomic(fake_dir(app_home) / VRAM_DIR, f"{pid}.json",
                  json.dumps({"schema": SCHEMA, "pid": pid, "start_ticks": ticks or 0,
                              "reserved_mb": int(reserved_mb)}).encode())


class FakeDeviceMemory:
    """``DeviceMemory`` for the fake card: used = ``foreign_used_mb`` + live reservations + those
    of exited processes not yet settled. A process counts as exited at the first query that finds
    its pid gone or reused; its memory is freed ``settle_s`` (scaled) later, or never when
    ``settle`` is false."""

    def __init__(self, app_home: str | Path, *, clock: Clock | None = None,
                 proc_root: Path = Path("/proc"), env: Mapping[str, str] | None = None) -> None:
        from .gpu import SystemClock
        self.app_home = Path(app_home)
        self.clock = clock or SystemClock()
        self.proc_root = proc_root
        self.env = env
        self._exited: dict[tuple[int, int], float] = {}   # (pid, ticks) -> monotonic of detection
        self._lock = threading.Lock()

    def _reservations(self) -> list[tuple[int, int, int, Path]]:
        out = []
        try:
            files = sorted((fake_dir(self.app_home) / VRAM_DIR).glob("*.json"))
        except OSError:
            return out
        for path in files:
            try:
                obj = json.loads(path.read_bytes())
                out.append((int(obj["pid"]), int(obj["start_ticks"]), int(obj["reserved_mb"]), path))
            except (OSError, ValueError, KeyError, TypeError):
                continue
        return out

    def used_mb(self) -> int:
        dev = read_device(self.app_home)
        now = self.clock.monotonic()
        settle_after = float(dev["settle_s"]) * time_scale(self.env)
        used = int(dev["foreign_used_mb"])
        with self._lock:
            for pid, ticks, mb, path in self._reservations():
                key = (pid, ticks)
                if key not in self._exited and _alive(pid, ticks, self.proc_root):
                    used += mb
                    continue
                since = self._exited.setdefault(key, now)
                if dev["settle"] and now - since >= settle_after:
                    del self._exited[key]
                    try:
                        path.unlink()
                    except OSError:
                        pass
                else:
                    used += mb
        return used

    def read(self) -> GpuMemory | Unreadable:
        dev = read_device(self.app_home)
        if dev["smi_fail"]:
            return Unreadable("the fake device is scripted to fail (smi_fail)")
        total = int(dev["total_mb"])
        used = min(self.used_mb(), total) if total >= 0 else 0
        return GpuMemory(total_mb=total, used_mb=used, free_mb=total - used)

    def versions(self) -> WslVersions | Unreadable:
        dev = read_device(self.app_home)
        if dev["smi_fail"]:
            return Unreadable("the fake device is scripted to fail (smi_fail)")
        return WslVersions(smi_version=FAKE_VERSION, driver_version=FAKE_VERSION,
                           cuda_version=FAKE_VERSION)


# ---------------------------------------------------------------------------
# The Windows side and the other seams (§9.6.3)
# ---------------------------------------------------------------------------

class FakeGpuStream:
    """A stream of scripted samples, one per ``interval_ms`` (scaled by fake time)."""

    event_field = "clocks_event_reasons.active"

    def __init__(self, windows: FakeWindowsGpu, interval_ms: int) -> None:
        self._windows = windows
        self._interval = interval_ms / 1000 * time_scale(windows.env)
        self._next = 0.0
        self._closed = False

    @property
    def ended(self) -> bool:
        return self._closed

    def get(self, timeout: float | None = None) -> WinRecord | Unreadable | None:
        if self._closed:
            return Unreadable("the fake stream was closed")
        wait = max(0.0, self._next - time.monotonic())
        if timeout is not None and wait > timeout:
            time.sleep(max(0.0, timeout))
            return None
        time.sleep(wait)
        self._next = time.monotonic() + self._interval
        s = self._windows.sample()
        if isinstance(s, Unreadable):
            return s
        return WinRecord(used_mb=s["used_mb"], total_mb=s["total_mb"], util_pct=s["util_pct"],
                         mem_util_pct=None, temp_c=None, power_w=None, sm_mhz=None, mem_mhz=None,
                         event_reasons=None, pstate=None)

    def close(self) -> None:
        self._closed = True


class FakeWindowsGpu:
    """``WindowsGpu`` from ``windows_used_mb`` (null: the WSL figure) and ``windows_util_pct``."""

    def __init__(self, app_home: str | Path, memory: FakeDeviceMemory,
                 env: Mapping[str, str] | None = None) -> None:
        self.app_home = Path(app_home)
        self.memory = memory
        self.env = env

    def sample(self) -> WindowsSample | Unreadable:
        dev = read_device(self.app_home)
        if dev["smi_fail"]:
            return Unreadable("the fake device is scripted to fail (smi_fail)")
        used = dev["windows_used_mb"]
        total = int(dev["total_mb"])
        if used is None:
            wsl = self.memory.read()
            if isinstance(wsl, Unreadable):
                return wsl
            used = wsl["used_mb"]
        return WindowsSample(used_mb=int(used), total_mb=total, util_pct=int(dev["windows_util_pct"]))

    def compute_apps(self) -> list[ComputeApp] | Unreadable:
        if read_device(self.app_home)["smi_fail"]:
            return Unreadable("the fake device is scripted to fail (smi_fail)")
        return []

    def versions(self) -> WindowsVersions | Unreadable:
        if read_device(self.app_home)["smi_fail"]:
            return Unreadable("the fake device is scripted to fail (smi_fail)")
        return WindowsVersions(name=FAKE_VERSION, driver_version=FAKE_VERSION,
                               vbios_version=FAKE_VERSION)

    def open_stream(self, interval_ms: int = STREAM_INTERVAL_MS) -> FakeGpuStream | Unreadable:
        if read_device(self.app_home)["smi_fail"]:
            return Unreadable("the fake device is scripted to fail (smi_fail)")
        return FakeGpuStream(self, interval_ms)


class FakeHost:
    """The process scans, kernel log and Windows event query, all from ``device.json``."""

    def __init__(self, app_home: str | Path) -> None:
        self.app_home = Path(app_home)

    def foreign_procs(self, side: str | None = None) -> list[dict[str, Any]]:
        """What the guard's scan finds: ``{"app", "pid", "cmdline", "side"}`` records, optionally
        only one side (``wsl`` or ``windows``)."""
        procs = [p for p in read_device(self.app_home)["foreign_procs"] if isinstance(p, dict)]
        return [p for p in procs if side is None or p.get("side") == side]

    def kernel_log_readable(self) -> bool:
        return bool(read_device(self.app_home)["kernel_log_readable"])

    def kmsg(self) -> list[str]:
        """The fake kernel log's lines; an unreadable log yields none (never opened)."""
        dev = read_device(self.app_home)
        return [str(x) for x in dev["kmsg"]] if dev["kernel_log_readable"] else []

    def windows_events(self) -> list[Any]:
        return list(read_device(self.app_home)["windows_events"])


# ---------------------------------------------------------------------------
# The section ledger (§9.6.4)
# ---------------------------------------------------------------------------

def ledger_path(app_home: str | Path) -> Path:
    return fake_dir(app_home) / LEDGER_FILE


def append_section(app_home: str | Path, kind: str, host: str, req_id: str,
                   pid: int | None = None) -> None:
    """Append ``<enter|exit> <monotonic ns> <pid> <host> <req_id>``: one ``write`` on an
    ``O_APPEND`` descriptor. Fields must not contain whitespace."""
    if kind not in ("enter", "exit"):
        raise ValueError(f"kind must be enter or exit, got {kind!r}")
    for value in (host, req_id):
        if not value or any(c.isspace() for c in value):
            raise ValueError(f"ledger fields must be non-empty without whitespace: {value!r}")
    path = ledger_path(app_home)
    path.parent.mkdir(parents=True, exist_ok=True)
    line = f"{kind} {time.monotonic_ns()} {os.getpid() if pid is None else pid} {host} {req_id}\n"
    fd = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT | os.O_CLOEXEC, 0o644)
    try:
        os.write(fd, line.encode())
    finally:
        os.close(fd)


def enter_section(app_home: str | Path, host: str, req_id: str, pid: int | None = None) -> None:
    append_section(app_home, "enter", host, req_id, pid)


def exit_section(app_home: str | Path, host: str, req_id: str, pid: int | None = None) -> None:
    append_section(app_home, "exit", host, req_id, pid)


@dataclass(frozen=True)
class LedgerEntry:
    kind: str
    ns: int
    pid: int
    host: str
    req_id: str


def parse_ledger(text: str) -> list[LedgerEntry]:
    """Parse the log; a malformed line raises ``ValueError`` naming it."""
    out = []
    for n, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            continue
        parts = line.split()
        try:
            if len(parts) != 5 or parts[0] not in ("enter", "exit"):
                raise ValueError
            out.append(LedgerEntry(parts[0], int(parts[1]), int(parts[2]), parts[3], parts[4]))
        except ValueError:
            raise ValueError(f"sections.log line {n} is malformed: {line!r}") from None
    return out


def replay_ledger(entries: Iterable[LedgerEntry] | str | Path,
                  crashed: Mapping[int, int] | None = None) -> list[str]:
    """Replay the ledger: the violations found, empty when at no instant more than one process
    was inside a section. Checked: an enter while another process is inside; a second enter by a
    process already inside; an exit by a process not inside. At equal timestamps exits go first.
    ``crashed`` maps a killed process's pid to the monotonic ns it died, closing its open section
    then (a killed process never writes its exit)."""
    if isinstance(entries, (str, Path)):
        p = Path(entries)
        entries = parse_ledger(p.read_text() if p.exists() else "")
    events: list[tuple[int, int, LedgerEntry | None, int]] = []
    for e in entries:
        events.append((e.ns, 0 if e.kind == "exit" else 1, e, e.pid))
    for pid, ns in (crashed or {}).items():
        events.append((ns, 0, None, pid))
    events.sort(key=lambda t: (t[0], t[1]))
    inside: dict[int, LedgerEntry] = {}
    violations: list[str] = []
    for ns, _, e, pid in events:
        if e is None:
            inside.pop(pid, None)
        elif e.kind == "enter":
            for other in inside.values():
                violations.append(
                    f"overlap at {ns}: {e.host}/{e.req_id} (pid {e.pid}) entered while "
                    f"{other.host}/{other.req_id} (pid {other.pid}) was inside")
            if e.pid in inside:
                violations.append(f"pid {e.pid} entered at {ns} while already inside a section")
            inside[e.pid] = e
        else:
            if e.pid not in inside:
                violations.append(f"pid {e.pid} exited at {ns} without being inside a section")
            inside.pop(e.pid, None)
    return violations


# ---------------------------------------------------------------------------
# Fake time (§9.6.5)
# ---------------------------------------------------------------------------

def _env_float(env: Mapping[str, str] | None, name: str, default: float) -> float:
    raw = (os.environ if env is None else env).get(name)
    if raw is None or raw == "":
        return default
    try:
        value = float(raw)
    except ValueError:
        raise ValueError(f"{name} must be a number, got {raw!r}") from None
    if value != value or value in (float("inf"), float("-inf")):
        raise ValueError(f"{name} must be finite, got {raw!r}")
    return value


def sec_per_sec(env: Mapping[str, str] | None = None) -> float:
    """Wall seconds per second of fake audio generated (``VOXPOP_FAKE_SEC_PER_SEC``)."""
    value = _env_float(env, ENV_SEC_PER_SEC, DEFAULT_SEC_PER_SEC)
    if value < 0:
        raise ValueError(f"{ENV_SEC_PER_SEC} must not be negative, got {value}")
    return value


def time_scale(env: Mapping[str, str] | None = None) -> float:
    """The multiplier for every GPU-safety timer (``VOXPOP_FAKE_TIME_SCALE``), 0 < value <= 1."""
    value = _env_float(env, ENV_TIME_SCALE, 1.0)
    if not 0 < value <= 1:
        raise ValueError(f"{ENV_TIME_SCALE} must satisfy 0 < value <= 1, got {value}")
    return value


def scaled(seconds: float, env: Mapping[str, str] | None = None) -> float:
    """A GPU-safety timer under the fake time scale."""
    return seconds * time_scale(env)


def generate_wall_s(audio_s: float, env: Mapping[str, str] | None = None) -> float:
    """Wall seconds fake generation of ``audio_s`` seconds of audio takes."""
    return audio_s * sec_per_sec(env)


def transcribe_wall_s(audio_s: float, env: Mapping[str, str] | None = None) -> float:
    """Transcription takes half the generation time."""
    return generate_wall_s(audio_s, env) / 2
