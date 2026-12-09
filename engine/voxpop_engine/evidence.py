"""The evidence trail (SPEC §10.10.1-§10.10.5): the kernel log, the rolling record, Windows events,
the lease log and the version record.

Files, all under ``<app home>/logs/`` (UTF-8, instants as §1.3):

``kernel-<YYYYMMDD>.log``             the kernel log, one record a line (§10.10.1)
``kernel.state``                      the boot id and the last ``seq`` consumed, so a restarted
                                      engine doesn't write a record twice
``gpu-record-<YYYYMMDD>-<HH>.jsonl``  the rolling record, a line every 3 s; the newest 24 files
                                      are kept (§10.10.2)
``lease-<YYYYMMDD>.jsonl``            the lease log, a line per section (§10.10.4)

``incidents/<incident id>/``          one incident note with its evidence (§10.10.6):
                                      ``incident.json``, ``kernel.log``, ``gpu-record.jsonl``,
                                      ``lease.jsonl``, ``windows-events.json``,
                                      ``host-stderr.txt``, ``canary.flac``

``windows-events.json`` goes into an incident's folder when the incident is finalised (§10.10.3).
The daily files' retention is §13's. Everything in an incident note is redacted (§5.4.3).

Notices and alerts (§10.10.7, §7.7) go through a ``NoticeBoard``: a ``notice`` event per notice,
and the alerts (stable keys, once each, the newest 20 of the last 24 h) for the admin status.

Two outside sources sit behind this module's injection points (§10.11.1). ``KernelLog``: real
``DevKmsg`` (``/dev/kmsg``), fake ``ScriptedKernelLog`` (the fake device's ``kmsg`` lines).
``WindowsEvents``: real ``PowerShellWindowsEvents`` (``Get-WinEvent`` through interop), fake
``ScriptedWindowsEvents``. The rolling record reads the card through ``gpu.WindowsGpu`` and
``gpu.DeviceMemory``. ``evidence_for(..., fake=True)`` wires only fakes, so fake mode never opens
``/dev/kmsg`` and never runs ``nvidia-smi``, ``nvidia-smi.exe`` or PowerShell (PLAN §2 rule 12).
Building any part opens and runs nothing; ``start`` does.
"""
from __future__ import annotations

import copy
import errno
import json
import logging
import math
import os
import re
import secrets
import select
import shutil
import threading
import time
from collections import deque
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Final, Protocol, runtime_checkable

from . import fake_device, interop, redact
from .gpu import (STREAM_INTERVAL_MS, Clock, DeviceMemory, GpuReadings, GpuStream, SystemClock,
                  Unreadable, WindowsGpu, WinRecord, readings_for)
from .ids import check_id, day_name, iso_utc, moment_name, new_id, parse_iso
from .lease import APP, SISTER_APP

log = logging.getLogger(__name__)

LOG_DIR: Final = "logs"
SCHEMA: Final = 1

# The kernel log (§10.10.1).
KMSG_PATH: Final = "/dev/kmsg"
BOOT_ID_PATH: Final = "/proc/sys/kernel/random/boot_id"
KERNEL_STATE: Final = "kernel.state"
KERNEL_THREAD: Final = "vp-kmsg"
KERNEL_RATE_CAP: Final = 100   # lines in one second of kernel time (§10.12)
KERNEL_IDLE_S: Final = 1.0     # the reader's wait; a second with no record also ends a flood
KMSG_READ_MAX: Final = 1000    # records per read, so the state is saved while a backlog drains
FAKE_BOOT_ID: Final = "fake"
FAKE_KMSG_PRIORITY: Final = 6  # KERN_INFO, for a scripted line that is a bare message
_KMSG_BUF: Final = 16384       # one record per read(); a record is far smaller
_FAKE_POLL_S: Final = 0.05

# The rolling record (§10.10.2).
RECORD_THREAD: Final = "vp-record"
RECORD_INTERVAL_S: Final = 3.0
RECORD_KEEP_S: Final = 3600.0
RECORD_FILES: Final = 24
STREAM_RESTART_S: Final = 5.0
STREAM_RESTART_MAX_S: Final = 300.0
MEMINFO_PATH: Final = "/proc/meminfo"
_RECORD_FILE_RE: Final = re.compile(r"gpu-record-\d{8}-\d{2}\.jsonl")
_WAIT_SLICE_S: Final = 0.5     # waits are sliced so stop() is noticed
_JOIN_S: Final = 5.0

# Windows events (§10.10.3).
WINDOWS_EVENTS_FILE: Final = "windows-events.json"
WINDOWS_EVENT_LOGS: Final = ("System", "Application")
WINDOWS_EVENT_LEVELS: Final = (1, 2, 3)
WINDOWS_EVENT_PROVIDERS: Final = ("nvlddmkm|Display|DxgKrnl|dxgkrnl|WHEA|Kernel-Power|"
                                  "Windows Error Reporting|LiveKernelEvent|Hyper-V|Lxss|WSL")
WINDOWS_EVENTS_MAX: Final = 500
WINDOWS_EVENTS_BEFORE_S: Final = 600.0
WINDOWS_EVENTS_TIMEOUT_S: Final = 60.0   # a cold powershell.exe plus two logs' worth of filtering
WINDOWS_EVENT_MESSAGE_MAX: Final = 4000

# The lease log (§10.10.4).
LEASE_GUARDS: Final = ("skipped", "clear", "shared", "not_measurable", "proceeded_unproven")
LEASE_OUTCOMES: Final = ("released", "hung", "incident", "withdrawn", "cancelled")
INTERACTIVE_WAIT_NOTICE_S: Final = 60.0
PRODUCTION_WAIT_NOTICE_S: Final = 900.0

# The version record (§10.10.5).
VERSIONS_SETTING: Final = "gpu.versions"
VERSIONS_PAUSE_REASON: Final = "versions_changed"
VERSIONS_ADVICE: Final = "Re-run the smoke tests in a GPU window, or continue without re-testing."

# Incident notes (§10.10.6).
INCIDENTS_DIR: Final = "incidents"     # <app home>/logs/incidents/<incident id>/ (§1.8.2)
INCIDENT_FILE: Final = "incident.json"
NOTE_KERNEL_FILE: Final = "kernel.log"
NOTE_RECORD_FILE: Final = "gpu-record.jsonl"
NOTE_LEASE_FILE: Final = "lease.jsonl"
NOTE_STDERR_FILE: Final = "host-stderr.txt"
NOTE_CANARY_FILE: Final = "canary.flac"
NOTE_BEFORE_S: Final = 3600.0          # the evidence starts 60 minutes before detection
HOST_STDERR_LINES: Final = 500
HOST_STDERR_MAX_LINES: Final = 1000    # the last 500, reaching back to a faulthandler dump's start
TEXT_EXCERPT_MAX: Final = 80           # §10.9.3: the first 80 characters of the spoken text
KERNEL_KEYWORDS: Final = ("dxg", "dxgkrnl", "nvidia", "NVRM", "Xid", "oom-kill", "Out of memory",
                          "segfault", "hung_task")
_KERNEL_KEYWORD_RE: Final = re.compile("|".join(re.escape(k) for k in KERNEL_KEYWORDS), re.I)
_KERNEL_FILE_RE: Final = re.compile(r"kernel-(\d{8})\.log")
_STACK_DUMP_RE: Final = re.compile(r"Fatal Python error:|(?:Current thread|Thread) 0x[0-9a-fA-F]+ "
                                   r"\(most recent call first\)|Stack \(most recent call first\)")
INCIDENT_KINDS: Final[Mapping[str, bool | None]] = {   # §10.9.1: a device incident? None: depends
    "cuda_error": True, "host_died": None, "server_error": True, "stopped_by_owner": True,
    "hung": False, "stuck_host": False, "settle_failed": False, "canary_failed": False}
INCIDENT_OUTCOMES: Final = ("open", "recovered", "recovered_by_itself", "paused_breaker",
                            "paused_canary", "wedged", "released_by_owner")
INCIDENT_STEPS: Final = ("admission_stopped", "host_stop_sent", "host_reaped", "settle",
                         "requeued", "quarantined", "breaker", "backoff", "canary", "resumed",
                         "wedged", "owner_action")
IN_FLIGHT_ACTIONS: Final = ("requeued", "quarantined")
SETTLE_RESULTS: Final = ("settled", "vram_not_flat", "vram_not_returned", "not_measurable")
CANARY_RESULTS: Final = ("pass", "fail", "not_run")
BREAKERS: Final = ("b1", "b2", "b3")
WINDOWS_EVENTS_NOT_RUN: Final = "not_run"
INCIDENT_FIELDS: Final = (   # incident.json, in §10.10.6's order
    "schema", "id", "kind", "device_incident", "detected_at", "ended_at", "outcome", "host", "pid",
    "pid_start_ticks", "env_lock_sha256", "command", "req_id", "model_key", "voice_id", "error",
    "in_flight", "device", "lease", "card", "steps", "settle", "canary", "breaker",
    "stacks_dumped", "kernel_log", "windows_events", "versions")

# Notices and alerts (§10.10.7, §7.7).
NOTICE_LEVELS: Final = ("info", "warn", "error")
NOTICE_MESSAGE_MAX: Final = 1000
ALERTS_KEEP: Final = 20
ALERTS_KEEP_S: Final = 86400.0
ALERT_TITLE_MAX: Final = 63            # the tray's limits (NotifyIcon)
ALERT_TEXT_MAX: Final = 255
TRAY_AFTER_WAIT_S: Final = 900.0       # "after 15 minutes of waiting"
NOTICE_KINDS: Final[Mapping[str, tuple[str, bool | float]]] = {
    # §10.10.7: kind -> (level, tray and Chrome: always, never, or after that many seconds' wait)
    "incident": ("error", True), "gpu_paused": ("warn", True), "gpu_wedged": ("error", True),
    "host_hung": ("error", True), "card_shared": ("info", TRAY_AFTER_WAIT_S),
    "lease_wait_long": ("info", TRAY_AFTER_WAIT_S), "memory_short": ("info", False),
    "possible_vram_spill": ("info", False), "kernel_log_unavailable": ("info", False),
    f"{SISTER_APP}_not_sharing": ("warn", False)}
ALERT_KINDS: Final[Mapping[str, tuple[str, str]]] = {   # §7.7: kind -> (level, default title)
    "incident": ("error", "GPU error: VoxPop is recovering"),
    "gpu_paused": ("warn", "GPU work paused"),
    "gpu_wedged": ("error", "The GPU needs a WSL restart"),
    "host_hung": ("error", "A GPU host isn't responding"),
    "run_finished": ("info", "Chapter finished"),
    "overnight": ("info", "The overnight summary is ready"),
    "card_shared": ("info", "Waiting for the GPU"),
    "lease_wait_long": ("info", "Waiting for the GPU")}
ALWAYS_SHOWN: Final = frozenset({"gpu_wedged"})   # shown by the tray even while a window is open

Notify = Callable[[str, str, str], None]
"""``(kind, level, message)``: raise a notice (§10.10.7). The engine wires §7's notices."""


def _log_notice(kind: str, level: str, message: str) -> None:
    log.info("notice %s (%s): %s", kind, level, message)


# ---------------------------------------------------------------------------
# Time and files
# ---------------------------------------------------------------------------

def instant(ts: float) -> str:
    """Epoch seconds as a §1.3 instant, ``2026-12-08T18:15:03.000Z``."""
    return iso_utc(datetime.fromtimestamp(ts, timezone.utc))


def _day(ts: float) -> str:
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%Y%m%d")


def _hour(ts: float) -> str:
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%Y%m%d-%H")


def _epoch(value: object) -> float | None:
    """An instant string as epoch seconds; None when it isn't one."""
    if not isinstance(value, str):
        return None
    try:
        return parse_iso(value).timestamp()
    except ValueError:
        return None


def _as_datetime(value: datetime | str | float) -> datetime:
    if isinstance(value, datetime):
        if value.tzinfo is None:
            raise ValueError("naive datetime: pass a timezone-aware datetime")
        return value.astimezone(timezone.utc)
    if isinstance(value, str):
        return parse_iso(value)
    return datetime.fromtimestamp(float(value), timezone.utc)


def _append(path: Path, text: str) -> None:
    """Append whole lines and fsync: the engine, or WSL itself, may be what crashes next."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        f.write(text)
        f.flush()
        os.fsync(f.fileno())


def _write_atomic(path: Path, text: str, *, sync: bool = True) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_name(f"{path.name}.{secrets.token_hex(4)}.part")
    with open(part, "w", encoding="utf-8") as f:
        f.write(text)
        if sync:
            f.flush()
            os.fsync(f.fileno())
    os.replace(part, path)


def _json_line(obj: Mapping[str, Any]) -> str:
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"), default=str) + "\n"


def _read_jsonl(paths: Iterable[Path]) -> list[dict[str, Any]]:
    """Every JSON object line of the files, in order; a line cut short by a crash is skipped."""
    out: list[dict[str, Any]] = []
    for path in paths:
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for line in text.splitlines():
            try:
                obj = json.loads(line)
            except ValueError:
                continue
            if isinstance(obj, dict):
                out.append(obj)
    return out


def _daily_window(log_dir: Path, prefix: str, suffix: str, since: float,
                  until: float) -> list[Path]:
    """The daily files ``<prefix><YYYYMMDD><suffix>`` from ``since``'s day to ``until``'s."""
    first, last = _day(since), _day(until)
    pattern = re.compile(re.escape(prefix) + r"(\d{8})" + re.escape(suffix))
    try:
        names = sorted(p.name for p in log_dir.iterdir())
    except OSError:
        return []
    return [log_dir / n for n in names
            if (m := pattern.fullmatch(n)) is not None and first <= m.group(1) <= last]


# ---------------------------------------------------------------------------
# The kernel log (§10.10.1)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class KmsgRecord:
    """One kernel log record: the syslog priority (facility × 8 + level; kernel lines have
    facility 0, so it is the level), the sequence number, the kernel timestamp in microseconds
    since boot, and the message (one line: the kernel escapes control characters)."""
    priority: int
    seq: int
    ts_us: int
    message: str


_KMSG_RE: Final = re.compile(r"(\d+),(\d+),(\d+),[^;]*;(.*)", re.S)


def parse_kmsg(raw: str) -> KmsgRecord:
    """Parse a ``/dev/kmsg`` record, ``<priority>,<seq>,<µs>,<flags>[,…];<message>``. The
    continuation lines after it (`` KEY=value`` device properties) are dropped. Raises
    ``ValueError`` for anything else."""
    head = raw.split("\n", 1)[0]
    m = _KMSG_RE.fullmatch(head)
    if m is None:
        raise ValueError(f"not a kmsg record: {raw[:80]!r}")
    return KmsgRecord(priority=int(m.group(1)), seq=int(m.group(2)), ts_us=int(m.group(3)),
                      message=m.group(4))


def format_kernel_line(at: str, rec: KmsgRecord) -> str:
    """``<instant read> <kernel seconds since boot> <seq> <priority> <message>`` and a newline."""
    message = rec.message.replace("\r", "\\x0d").replace("\n", "\\x0a")
    return (f"{at} {rec.ts_us // 1_000_000}.{rec.ts_us % 1_000_000:06d} {rec.seq} "
            f"{rec.priority} {message}\n")


def suppressed_line(at: str, count: int) -> str:
    """The line that ends a flooded second: VoxPop's own, so its other fields are ``-``."""
    return f"{at} - - - … {count} lines suppressed\n"


@runtime_checkable
class KernelLog(Protocol):
    """The kernel's log (§10.11.1). Real: ``DevKmsg``; fake: ``ScriptedKernelLog``."""

    def open(self) -> str | None:
        """Open the source: None when it opened, else the reason it can't be read."""
        ...

    def boot_id(self) -> str:
        """The boot the records belong to; '' when unknown."""
        ...

    def read(self) -> list[KmsgRecord]:
        """The records available now, oldest first, at most ``KMSG_READ_MAX``; [] when none."""
        ...

    def wait(self, timeout: float) -> bool:
        """Wait up to ``timeout`` seconds for records; False when none came."""
        ...

    def close(self) -> None:
        ...


class DevKmsg:
    """The real ``KernelLog``: ``/dev/kmsg``, read-only and non-blocking. Opening it puts the
    reader at the oldest record still in the ring buffer; each ``read()`` returns one record."""

    def __init__(self, path: str = KMSG_PATH, *, boot_id_path: str = BOOT_ID_PATH,
                 opener: Callable[[str, int], int] | None = None) -> None:
        self.path = path
        self.boot_id_path = boot_id_path
        self._opener = opener   # None: os.open, looked up when opening
        self._fd: int | None = None
        self.overwritten = 0   # times the ring buffer overwrote records before they were read

    def open(self) -> str | None:
        if self._fd is not None:
            return None
        opener = self._opener if self._opener is not None else os.open
        try:
            self._fd = opener(self.path, os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC)
        except OSError as exc:
            return f"cannot open {self.path}: {exc.strerror or exc}"
        return None

    def boot_id(self) -> str:
        try:
            with open(self.boot_id_path, encoding="ascii") as f:
                return f.read().strip()
        except (OSError, ValueError):
            return ""

    def read(self) -> list[KmsgRecord]:
        fd = self._fd
        if fd is None:
            return []
        out: list[KmsgRecord] = []
        while len(out) < KMSG_READ_MAX:
            try:
                raw = os.read(fd, _KMSG_BUF)
            except BlockingIOError:   # EAGAIN: nothing more for now
                break
            except OSError as exc:
                if exc.errno == errno.EPIPE:   # overwritten unread; reading goes on at the oldest
                    self.overwritten += 1
                    log.warning("The kernel ring buffer overwrote records before VoxPop read them")
                    continue
                raise
            if not raw:
                break
            try:
                out.append(parse_kmsg(raw.decode("utf-8", "replace")))
            except ValueError as exc:
                log.debug("Skipping a kernel record: %s", exc)
        return out

    def wait(self, timeout: float) -> bool:
        fd = self._fd
        if fd is None:
            time.sleep(max(0.0, timeout))
            return False
        try:
            ready, _, _ = select.select([fd], [], [], max(0.0, timeout))
        except (OSError, ValueError):
            return False
        return bool(ready)

    def close(self) -> None:
        fd, self._fd = self._fd, None
        if fd is not None:
            try:
                os.close(fd)
            except OSError:
                pass


class ScriptedKernelLog:
    """The fake ``KernelLog``: the fake device's ``kmsg`` lines (§9.6.1), re-read on every call so
    a test can add lines while the engine runs. A line in ``/dev/kmsg`` form keeps its fields; a
    bare message gets priority 6, its index as ``seq`` and the clock's monotonic time as its
    timestamp. ``kernel_log_readable`` false makes ``open`` fail. The boot id is ``fake``. Never
    touches ``/dev/kmsg`` or ``/proc``."""

    def __init__(self, app_home: str | Path, *, clock: Clock | None = None) -> None:
        self._host = fake_device.FakeHost(app_home)
        self.clock = clock or SystemClock()
        self._opened = False
        self._next = 0

    def open(self) -> str | None:
        if not self._host.kernel_log_readable():
            return "the fake kernel log is scripted unreadable (kernel_log_readable is false)"
        self._opened = True
        return None

    def boot_id(self) -> str:
        return FAKE_BOOT_ID

    def read(self) -> list[KmsgRecord]:
        if not self._opened:
            return []
        lines = self._host.kmsg()
        self._next = min(self._next, len(lines))   # rewritten shorter: nothing new
        new = lines[self._next:self._next + KMSG_READ_MAX]
        ts_us = int(self.clock.monotonic() * 1_000_000)
        out = []
        for index, line in enumerate(new, self._next):
            try:
                out.append(parse_kmsg(line))
            except ValueError:
                out.append(KmsgRecord(FAKE_KMSG_PRIORITY, index, ts_us, line))
        self._next += len(new)
        return out

    def wait(self, timeout: float) -> bool:
        self.clock.sleep(min(max(0.0, timeout), _FAKE_POLL_S))
        return True

    def close(self) -> None:
        self._opened = False


class KernelLogger:
    """The kernel log (§10.10.1). The ``vp-kmsg`` thread copies every record, from the oldest
    still in the ring buffer and then each new one, into ``kernel-<YYYYMMDD>.log`` (the UTC day it
    was read) with ``format_kernel_line``.

    ``kernel.state`` keeps the boot id and the last ``seq`` consumed: a restarted engine skips
    records already written (the same boot and a ``seq`` no later). Above ``cap`` records in one
    second of kernel time, the first ``cap`` are written, then one ``suppressed_line`` once the
    second is over: when a record of a later second arrives, after ``idle_s`` with none, or at
    ``stop``. ``status`` is ``available``, ``unavailable: <reason>`` (one info notice says so) or
    ``not_started``; incident notes quote it (§10.10.6).
    """

    def __init__(self, log_dir: str | Path, source: KernelLog, *, clock: Clock | None = None,
                 notify: Notify | None = None, cap: int = KERNEL_RATE_CAP,
                 idle_s: float = KERNEL_IDLE_S) -> None:
        self.log_dir = Path(log_dir)
        self.source = source
        self.clock = clock or SystemClock()
        self.notify = notify or _log_notice
        self.cap = cap
        self.idle_s = idle_s
        self.status = "not_started"
        self.lines_written = 0
        self.lines_suppressed = 0
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._boot_id = ""
        self._skip_through = -1    # records with a seq up to this were written by an earlier run
        self._last_seq: int | None = None
        self._bucket: int | None = None   # the kernel second being counted
        self._in_bucket = 0
        self._pending = 0                 # records suppressed in it, not yet reported
        self._last_read = 0.0

    @property
    def state_path(self) -> Path:
        return self.log_dir / KERNEL_STATE

    def open(self) -> str:
        """Open the source and load ``kernel.state``; returns the status."""
        reason = self.source.open()
        if reason is not None:
            self._unavailable(reason)
            return self.status
        self._boot_id = self.source.boot_id()
        state = self._read_state()
        seq = state.get("seq")
        if (self._boot_id and state.get("boot_id") == self._boot_id
                and isinstance(seq, int) and not isinstance(seq, bool)):
            self._skip_through = seq
        self._last_read = self.clock.monotonic()
        self.status = "available"
        return self.status

    def start(self) -> str:
        """``open`` and, when the log is available, start the ``vp-kmsg`` thread."""
        if self._thread is not None:
            return self.status
        if self.open() == "available":
            self._thread = threading.Thread(target=self._run, name=KERNEL_THREAD, daemon=True)
            self._thread.start()
        return self.status

    def pump(self) -> int:
        """Copy the records available now; returns how many were read."""
        with self._lock:
            records = self.source.read()
            now = self.clock.monotonic()
            if not records:
                if self._pending and now - self._last_read >= self.idle_s:
                    self._flush_locked()
                return 0
            self._last_read = now
            ts = self.clock.time()
            at = instant(ts)
            lines: list[str] = []
            for rec in records:
                if rec.seq <= self._skip_through:
                    continue
                second = rec.ts_us // 1_000_000
                if second != self._bucket:
                    lines.extend(self._report_pending(at))
                    self._bucket, self._in_bucket = second, 0
                if self._in_bucket < self.cap:
                    lines.append(format_kernel_line(at, rec))
                    self._in_bucket += 1
                    self.lines_written += 1
                else:
                    self._pending += 1
                    self.lines_suppressed += 1
                self._last_seq = rec.seq
            if lines:
                _append(self.log_dir / f"kernel-{_day(ts)}.log", "".join(lines))
            if self._last_seq is not None:
                self._write_state()
            return len(records)

    def flush(self) -> None:
        """Write the pending ``… lines suppressed`` line, if any."""
        with self._lock:
            self._flush_locked()

    def stop(self, timeout: float = _JOIN_S) -> None:
        self._stop.set()
        thread = self._thread
        if thread is not None:
            thread.join(timeout)
        self.flush()
        self.source.close()

    def _run(self) -> None:
        try:
            while not self._stop.is_set():
                if self.pump() == 0:
                    self.source.wait(self.idle_s)
        except Exception as exc:   # noqa: BLE001 - the reader must say why it stopped
            if self._stop.is_set():
                return
            log.exception("The kernel log reader stopped")
            self._unavailable(f"reading it failed: {exc}")

    def _unavailable(self, reason: str) -> None:
        self.status = f"unavailable: {reason}"
        log.info("Kernel log %s", self.status)
        self.notify("kernel_log_unavailable", "info",
                    f"The kernel log is unavailable: {reason}. Incident notes will say so.")

    def _report_pending(self, at: str) -> list[str]:
        if not self._pending:
            return []
        count, self._pending = self._pending, 0
        return [suppressed_line(at, count)]

    def _flush_locked(self) -> None:
        ts = self.clock.time()
        lines = self._report_pending(instant(ts))
        if lines:
            _append(self.log_dir / f"kernel-{_day(ts)}.log", "".join(lines))

    def _read_state(self) -> dict[str, Any]:
        try:
            obj = json.loads(self.state_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return obj if isinstance(obj, dict) else {}

    def _write_state(self) -> None:
        # No fsync: after a crash of WSL itself the boot id changes and the state no longer applies.
        _write_atomic(self.state_path, json.dumps(
            {"schema": SCHEMA, "boot_id": self._boot_id, "seq": self._last_seq}) + "\n", sync=False)


def read_kernel_log(log_dir: str | Path, since: float | None = None,
                    until: float | None = None) -> list[str]:
    """The kernel log's lines (without newlines) read from ``since`` to ``until`` (epoch seconds;
    None: no bound), oldest first: for incident notes (§10.10.6) and checks."""
    log_dir = Path(log_dir)
    lo = since if since is not None else 0.0
    hi = until if until is not None else time.time() + 86400 * 366
    out: list[str] = []
    for path in _daily_window(log_dir, "kernel-", ".log", lo, hi):
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for line in text.splitlines():
            t = _epoch(line[:24])
            if t is not None and lo <= t <= hi:
                out.append(line)
    return out


# ---------------------------------------------------------------------------
# The rolling record (§10.10.2)
# ---------------------------------------------------------------------------

def read_meminfo(path: str | Path = MEMINFO_PATH) -> dict[str, int | None]:
    """WSL's memory from ``/proc/meminfo``, in MiB; a field it lacks is None."""
    fields = {"MemAvailable": "mem_available_mb", "SwapTotal": "swap_total_mb",
              "SwapFree": "swap_free_mb"}
    out: dict[str, int | None] = {name: None for name in fields.values()}
    try:
        text = Path(path).read_text(encoding="ascii", errors="replace")
    except OSError:
        return out
    for line in text.splitlines():
        key, _, rest = line.partition(":")
        if key in fields:
            try:
                out[fields[key]] = int(rest.split()[0]) // 1024
            except (IndexError, ValueError):
                continue
    return out


StatusProvider = Callable[[], Any]
"""Returns the record's ``lease`` object (``{"held", "holder", "waiters"}``) or its ``voxpop``
object (``{"section", "hosts"}``); the engine wires them."""


class RollingRecord:
    """The rolling record (§10.10.2): every ``interval_s`` one JSON line with the card as Windows
    sees it (``win``), WSL's memory (``wsl``), the lease and VoxPop's own section and hosts.

    ``win`` comes from one long-running stream, VoxPop's own ``nvidia-smi.exe -lms 3000``
    (``WindowsGpu.open_stream``), with the reasons field it uses as ``event_field``. When the
    stream ends or can't start it is restarted after ``restart_s``, doubling to at most
    ``restart_max_s``; the back-off resets once a sample arrives. While there is no sample from the
    last two intervals, ``win`` is null with ``win_error`` and ``wsl.device_used_mb`` comes from
    ``DeviceMemory.read()``. ``stop`` closes the stream's pipe.

    The last ``keep_s`` seconds stay in memory (``recent``); every line is also appended to the
    hourly file ``gpu-record-<YYYYMMDD>-<HH>.jsonl``, of which the newest ``keep_files`` are kept.
    Each record's lease holder goes to ``lease_log.observe_holder``, which logs foreign sections.
    """

    def __init__(self, log_dir: str | Path, windows: WindowsGpu, device: DeviceMemory, *,
                 clock: Clock | None = None, interval_s: float = RECORD_INTERVAL_S,
                 keep_s: float = RECORD_KEEP_S, keep_files: int = RECORD_FILES,
                 restart_s: float = STREAM_RESTART_S,
                 restart_max_s: float = STREAM_RESTART_MAX_S,
                 stream_interval_ms: int = STREAM_INTERVAL_MS,
                 lease_status: StatusProvider | None = None,
                 voxpop_status: StatusProvider | None = None,
                 lease_log: LeaseLog | None = None,
                 meminfo_path: str | Path = MEMINFO_PATH) -> None:
        if interval_s <= 0 or keep_s <= 0 or keep_files < 1 or restart_s <= 0:
            raise ValueError("the record's intervals and counts must be positive")
        self.log_dir = Path(log_dir)
        self.windows = windows
        self.device = device
        self.clock = clock or SystemClock()
        self.interval_s = interval_s
        self.keep_s = keep_s
        self.keep_files = keep_files
        self.restart_s = restart_s
        self.restart_max_s = max(restart_max_s, restart_s)
        self.stream_interval_ms = stream_interval_ms
        self.lease_status = lease_status
        self.voxpop_status = voxpop_status
        self.lease_log = lease_log
        self.meminfo_path = meminfo_path
        self.event_field: str | None = None
        self.stream_opens = 0    # attempts to start the stream
        self.stream_starts = 0   # of which started
        self._stream: GpuStream | None = None
        self._retry_at = -math.inf
        self._delay = restart_s
        self._latest: tuple[float, WinRecord] | None = None
        self._win_error: str | None = None
        self._next_tick: float | None = None
        self._memory: deque[tuple[float, dict[str, Any]]] = deque()
        self._lock = threading.Lock()
        self._stopping = threading.Event()
        self._thread: threading.Thread | None = None
        self._failures: dict[str, str] = {}

    # -- running ---------------------------------------------------------------------------------

    def start(self) -> None:
        """Reload the last ``keep_s`` from disk and start the ``vp-record`` thread."""
        if self._thread is not None:
            return
        self.load_recent()
        self._thread = threading.Thread(target=self._run, name=RECORD_THREAD, daemon=True)
        self._thread.start()

    def stop(self, timeout: float = _JOIN_S) -> None:
        """End the thread, and the stream by closing its pipe (§10.4.4)."""
        self._stopping.set()
        stream = self._stream
        if stream is not None:
            stream.close()   # also wakes a get() that is waiting
        thread = self._thread
        if thread is not None:
            thread.join(timeout)
        self._close_stream()

    def _run(self) -> None:
        while not self._stopping.is_set():
            try:
                self.step()
            except Exception:   # noqa: BLE001 - the record must outlive one bad step
                log.exception("A rolling-record step failed; carrying on")
                self._stopping.wait(1.0)
        self._close_stream()

    def step(self) -> dict[str, Any] | None:
        """One cycle: keep the stream running and take its samples until the next tick, then
        write the record. None when stopped first."""
        clock = self.clock
        if self._next_tick is None:
            self._next_tick = clock.monotonic() + self.interval_s
        while True:
            if self._stopping.is_set():
                return None
            now = clock.monotonic()
            if self._stream is None and now >= self._retry_at:
                self._open_stream()
                continue
            remaining = self._next_tick - now
            if remaining <= 0:
                break
            stream = self._stream
            if stream is not None:
                self._take(stream.get(timeout=remaining))
            else:
                clock.sleep(min(remaining, max(0.0, self._retry_at - now), _WAIT_SLICE_S))
        record = self.record_now()
        now = clock.monotonic()
        self._next_tick += self.interval_s
        if self._next_tick <= now:   # fell behind (a slow start or a stall): no burst to catch up
            self._next_tick = now + self.interval_s
        return record

    def _open_stream(self) -> None:
        self.stream_opens += 1
        try:
            result = self.windows.open_stream(self.stream_interval_ms)
        except Exception as exc:   # noqa: BLE001 - treated as a stream that can't start
            result = Unreadable(f"{type(exc).__name__}: {exc}")
        if isinstance(result, Unreadable):
            self._win_error = result.reason
            self._schedule_restart(f"the nvidia-smi.exe stream can't start: {result.reason}")
            return
        if self._stopping.is_set():
            result.close()
            return
        self._stream = result
        self.stream_starts += 1
        self.event_field = result.event_field

    def _take(self, item: WinRecord | Unreadable | None) -> None:
        if item is None:
            return
        if isinstance(item, Unreadable):
            self._win_error = item.reason
            stream = self._stream
            if stream is not None and stream.ended:
                self._stream = None
                stream.close()
                if not self._stopping.is_set():
                    self._schedule_restart(item.reason)
            return
        self._latest = (self.clock.monotonic(), item)
        self._win_error = None
        self._delay = self.restart_s

    def _schedule_restart(self, reason: str) -> None:
        self._retry_at = self.clock.monotonic() + self._delay
        log.warning("GPU rolling record: %s; trying again in %.0f s", reason, self._delay)
        self._delay = min(self._delay * 2, self.restart_max_s)

    def _close_stream(self) -> None:
        stream, self._stream = self._stream, None
        if stream is not None:
            stream.close()

    # -- one record -----------------------------------------------------------------------------

    def record_now(self) -> dict[str, Any]:
        """Build, keep and write one record from what is known now."""
        now = self.clock.monotonic()
        ts = self.clock.time()
        rec: dict[str, Any] = {"at": instant(ts)}
        latest = self._latest
        if latest is not None and now - latest[0] <= 2 * self.interval_s:
            rec["win"] = {**latest[1], "event_field": self.event_field}
        else:
            rec["win"] = None
            rec["win_error"] = self._win_error or (
                "no sample from the nvidia-smi.exe stream yet" if latest is None else
                f"no sample from the nvidia-smi.exe stream for {now - latest[0]:.0f} s")
        wsl: dict[str, Any] = dict(read_meminfo(self.meminfo_path))
        if rec["win"] is None:
            device = self.device.read()
            if isinstance(device, Unreadable):
                wsl["device_used_mb"] = None
                wsl["device_error"] = device.reason
            else:
                wsl["device_used_mb"] = device["used_mb"]
        rec["wsl"] = wsl
        rec["lease"] = self._provided("lease", self.lease_status, rec)
        rec["voxpop"] = self._provided("voxpop", self.voxpop_status, rec)
        with self._lock:
            self._memory.append((now, rec))
            while self._memory and now - self._memory[0][0] > self.keep_s:
                self._memory.popleft()
        self._write(ts, rec)
        if self.lease_log is not None and isinstance(rec["lease"], Mapping):
            self.lease_log.observe_holder(rec["lease"].get("holder"))
        return rec

    def _provided(self, name: str, provider: StatusProvider | None,
                  rec: dict[str, Any]) -> Any:
        if provider is None:
            return None
        try:
            value = provider()
        except Exception as exc:   # noqa: BLE001 - a broken provider mustn't stop the record
            reason = f"{type(exc).__name__}: {exc}"
            if self._failures.get(name) != reason:
                log.warning("GPU rolling record: the %s status failed: %s", name, reason)
            self._failures[name] = reason
            rec[f"{name}_error"] = reason
            return None
        self._failures.pop(name, None)
        return value

    def _write(self, ts: float, rec: Mapping[str, Any]) -> None:
        path = self.log_dir / f"gpu-record-{_hour(ts)}.jsonl"
        new = not path.exists()
        try:
            _append(path, _json_line(rec))
        except OSError as exc:
            if self._failures.get("disk") != str(exc):
                log.warning("GPU rolling record: can't write %s: %s", path.name, exc)
            self._failures["disk"] = str(exc)
            return
        self._failures.pop("disk", None)
        if new:
            self._prune_files()

    def record_files(self) -> list[Path]:
        """The hourly files, oldest first."""
        try:
            names = sorted(p.name for p in self.log_dir.iterdir()
                           if _RECORD_FILE_RE.fullmatch(p.name))
        except OSError:
            return []
        return [self.log_dir / n for n in names]

    def _prune_files(self) -> None:
        files = self.record_files()
        for path in files[:max(0, len(files) - self.keep_files)]:
            try:
                path.unlink()
            except OSError as exc:
                log.warning("GPU rolling record: can't delete %s: %s", path.name, exc)

    # -- reading --------------------------------------------------------------------------------

    def recent(self, seconds: float | None = None) -> list[dict[str, Any]]:
        """The records of the last ``seconds`` (default ``keep_s``) kept in memory, oldest first."""
        limit = self.keep_s if seconds is None else seconds
        now = self.clock.monotonic()
        with self._lock:
            return [rec for at, rec in self._memory if now - at <= limit]

    def load_recent(self) -> int:
        """Reload the records of the last ``keep_s`` from the hourly files (after a restart, so
        an engine crash doesn't lose them). Returns how many."""
        now_wall, now = self.clock.time(), self.clock.monotonic()
        files = self.record_files()[-(int(self.keep_s // 3600) + 2):]
        loaded = []
        for rec in _read_jsonl(files):
            t = _epoch(rec.get("at"))
            if t is not None and 0 <= now_wall - t <= self.keep_s:
                loaded.append((now - (now_wall - t), rec))
        with self._lock:
            self._memory.extendleft(reversed(loaded))
        return len(loaded)


# ---------------------------------------------------------------------------
# Windows events (§10.10.3)
# ---------------------------------------------------------------------------

@runtime_checkable
class WindowsEvents(Protocol):
    """Windows' System and Application logs (§10.11.1). Real: ``PowerShellWindowsEvents``;
    fake: ``ScriptedWindowsEvents``."""

    def query(self, start: datetime, end: datetime) -> list[dict[str, Any]] | Unreadable:
        """The events from ``start`` to ``end`` at levels 1-3, newest first."""
        ...


def windows_events_script(start: datetime, end: datetime) -> str:
    """The PowerShell for one query: §10.10.3's filter, the provider match, at most 501 events
    (one over the limit shows truncation), as a JSON array with UTC instants."""
    logs = ",".join(f"'{name}'" for name in WINDOWS_EVENT_LOGS)
    levels = ",".join(str(level) for level in WINDOWS_EVENT_LEVELS)
    return "; ".join([
        "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8",
        "$inv = [System.Globalization.CultureInfo]::InvariantCulture",
        f"$start = [System.DateTimeOffset]::Parse('{iso_utc(start)}', $inv).LocalDateTime",
        f"$end = [System.DateTimeOffset]::Parse('{iso_utc(end)}', $inv).LocalDateTime",
        "$filter = @{LogName=" + logs + "; StartTime=$start; EndTime=$end; Level=" + levels + "}",
        "try { $found = @(Get-WinEvent -FilterHashtable $filter -ErrorAction Stop) } "
        "catch { if ($_.FullyQualifiedErrorId -like 'NoMatchingEventsFound*') { $found = @() } "
        "else { throw } }",
        "$keep = @($found | Where-Object { $_.ProviderName -match '" + WINDOWS_EVENT_PROVIDERS
        + "' } | Select-Object -First " + str(WINDOWS_EVENTS_MAX + 1)
        + " | ForEach-Object { [pscustomobject]@{ at = $(if ($_.TimeCreated) { "
        "$_.TimeCreated.ToUniversalTime().ToString(\"yyyy-MM-dd'T'HH:mm:ss.fff'Z'\", $inv) } "
        "else { $null }); log = $_.LogName; provider = $_.ProviderName; id = $_.Id; "
        "level = [int]$_.Level; message = $_.Message } })",
        "ConvertTo-Json -InputObject $keep -Depth 3 -Compress",
    ])


def _events_from_json(text: str) -> list[dict[str, Any]]:
    data = json.loads(text) if text.strip() else []
    if isinstance(data, dict):   # one event, if PowerShell unwrapped the array
        data = [data]
    if not isinstance(data, list):
        raise ValueError(f"expected a JSON array, got {type(data).__name__}")
    return [e for e in data if isinstance(e, dict)]


class PowerShellWindowsEvents:
    """The real ``WindowsEvents``: one ``Get-WinEvent`` call through interop. ``run`` is
    ``interop.run_powershell(script, timeout)``, injectable for tests."""

    def __init__(self, *, run: Callable[[str, float], str] | None = None,
                 timeout: float = WINDOWS_EVENTS_TIMEOUT_S) -> None:
        self._run = run
        self.timeout = timeout

    def query(self, start: datetime, end: datetime) -> list[dict[str, Any]] | Unreadable:
        run = self._run if self._run is not None else interop.run_powershell
        try:
            out = run(windows_events_script(start, end), self.timeout)
        except (interop.InteropError, OSError) as exc:
            return Unreadable(f"Get-WinEvent failed: {exc}")
        try:
            return _events_from_json(out)
        except ValueError as exc:
            return Unreadable(f"unexpected Get-WinEvent output: {exc}")


class ScriptedWindowsEvents:
    """The fake ``WindowsEvents``: the fake device's ``windows_events`` (§9.6.1) are the query's
    result. Never runs PowerShell."""

    def __init__(self, app_home: str | Path) -> None:
        self._host = fake_device.FakeHost(app_home)

    def query(self, start: datetime, end: datetime) -> list[dict[str, Any]] | Unreadable:
        return [e for e in self._host.windows_events() if isinstance(e, dict)]


def _event(obj: Mapping[str, Any]) -> dict[str, Any] | None:
    provider = obj.get("provider")
    if not isinstance(provider, str):
        return None
    message = obj.get("message")
    if isinstance(message, str):   # redacted first: the file goes into an incident note (§5.4.3)
        message = redact.redact_text(message)
        if len(message) > WINDOWS_EVENT_MESSAGE_MAX:
            message = message[:WINDOWS_EVENT_MESSAGE_MAX] + "…"
    return {"at": obj.get("at"), "log": obj.get("log"), "provider": provider,
            "id": obj.get("id"), "level": obj.get("level"), "message": message}


def collect_windows_events(source: WindowsEvents, dest_dir: str | Path, *,
                           detected_at: datetime | str | float,
                           now: datetime | str | float | None = None) -> str:
    """§10.10.3, when an incident is finalised: the events from ``detected_at`` − 10 min to
    ``now`` whose provider matches, at most 500 (newest first), written to
    ``<dest_dir>/windows-events.json``. Returns the incident record's ``windows_events``:
    ``collected`` or ``failed: <reason>``; a failure is written to the file too. Messages and the
    reason are redacted (§5.4.3: the file is part of an incident note)."""
    detected = _as_datetime(detected_at)
    end = _as_datetime(now) if now is not None else datetime.now(timezone.utc)
    start = detected - timedelta(seconds=WINDOWS_EVENTS_BEFORE_S)
    try:
        result = source.query(start, end)
    except Exception as exc:   # noqa: BLE001 - a failure is recorded with its reason
        result = Unreadable(f"{type(exc).__name__}: {exc}")
    events: list[dict[str, Any]] = []
    if isinstance(result, Unreadable):
        status = f"failed: {redact.redact_text(result.reason)}"
    else:
        match = re.compile(WINDOWS_EVENT_PROVIDERS, re.I)
        events = [e for e in (_event(x) for x in result)
                  if e is not None and match.search(e["provider"])]
        status = "collected"
    doc = {"schema": SCHEMA, "result": status, "detected_at": iso_utc(detected),
           "start": iso_utc(start), "end": iso_utc(end), "logs": list(WINDOWS_EVENT_LOGS),
           "levels": list(WINDOWS_EVENT_LEVELS), "providers": WINDOWS_EVENT_PROVIDERS,
           "truncated": len(events) > WINDOWS_EVENTS_MAX, "events": events[:WINDOWS_EVENTS_MAX]}
    try:
        _write_atomic(Path(dest_dir) / WINDOWS_EVENTS_FILE,
                      json.dumps(doc, ensure_ascii=False, indent=1) + "\n")
    except OSError as exc:
        return f"failed: can't write {WINDOWS_EVENTS_FILE}: {exc}"
    return status


# ---------------------------------------------------------------------------
# The lease log (§10.10.4)
# ---------------------------------------------------------------------------

def _seconds(value: float | None) -> float | None:
    return None if value is None else round(float(value), 3)


class LeaseLog:
    """The lease log (§10.10.4), ``lease-<YYYYMMDD>.jsonl``: a line per VoxPop section
    (``section``) and per foreign section VoxPop observed (``observe_holder``), and the long-wait
    notices (``check_wait``). With ``alerts``, a wait that reaches ``tray_after_s`` (15 minutes)
    also raises its one alert, ``lease_wait_long:<req id>`` (§10.10.7)."""

    def __init__(self, log_dir: str | Path, *, clock: Clock | None = None,
                 notify: Notify | None = None,
                 interactive_wait_s: float = INTERACTIVE_WAIT_NOTICE_S,
                 production_wait_s: float = PRODUCTION_WAIT_NOTICE_S,
                 alerts: NoticeBoard | None = None,
                 tray_after_s: float = TRAY_AFTER_WAIT_S) -> None:
        self.log_dir = Path(log_dir)
        self.clock = clock or SystemClock()
        self.notify = notify or _log_notice
        self.interactive_wait_s = interactive_wait_s
        self.production_wait_s = production_wait_s
        self.alerts = alerts
        self.tray_after_s = tray_after_s
        self._lock = threading.Lock()
        self._foreign: dict[str, Any] | None = None
        self._waits: dict[str, int] = {}

    def section(self, *, host: str, purpose: str, req_id: str | None, wait_s: float,
                hold_s: float | None, guard: str, outcome: str,
                work_item_id: str | None = None, yield_s: float = 0.0,
                foreign_holders: Iterable[Mapping[str, Any]] = (),
                proceeded_unproven: Iterable[str] = (),
                admission: Mapping[str, Any] | None = None,
                settle: Mapping[str, Any] | None = None) -> dict[str, Any]:
        """Log one VoxPop section, from the lease wait's ``WaitResult``, ``release``'s
        ``held_s``, the guard's verdict and admission; ``settle`` carries §10.9.5's figures for
        a teardown section."""
        if guard not in LEASE_GUARDS:
            raise ValueError(f"guard must be one of {LEASE_GUARDS}, got {guard!r}")
        if outcome not in LEASE_OUTCOMES:
            raise ValueError(f"outcome must be one of {LEASE_OUTCOMES}, got {outcome!r}")
        holders = []
        for f in foreign_holders:
            h = dict(f)
            if "seen_s" in h:
                h["seen_s"] = _seconds(h["seen_s"])
            holders.append(h)
        line = {"at": instant(self.clock.time()), "app": APP, "host": host, "purpose": purpose,
                "req_id": req_id, "work_item_id": work_item_id, "wait_s": _seconds(wait_s),
                "hold_s": _seconds(hold_s), "yield_s": _seconds(yield_s),
                "foreign_holders": holders, "guard": guard,
                "proceeded_unproven": list(proceeded_unproven),
                "admission": dict(admission) if admission is not None else None,
                "settle": dict(settle) if settle is not None else None, "outcome": outcome}
        self._write(line)
        return line

    def foreign_section(self, *, app: str, pid: int | None, host: str | None,
                        purpose: str | None, held_s: float) -> dict[str, Any]:
        """Log another app's section: ``app``, ``pid``, ``host`` and ``purpose`` from its note."""
        line = {"at": instant(self.clock.time()), "app": app, "pid": pid, "host": host,
                "purpose": purpose, "held_s": _seconds(held_s)}
        self._write(line)
        return line

    def observe_holder(self, holder: Mapping[str, Any] | None) -> dict[str, Any] | None:
        """Watch the lease's holder (every rolling-record tick; the arbiter may call it too).
        When a foreign holder's section ends (the lease is free, VoxPop's, or held by another
        process), log it. ``held_s`` runs from its note's ``since`` (else from when it was first
        seen) to when it was last seen holding, so it is a lower bound. Returns the line."""
        mono, wall = self.clock.monotonic(), self.clock.time()
        key = None
        if isinstance(holder, Mapping) and holder.get("app") not in (None, APP):
            key = (holder.get("app"), holder.get("pid"), holder.get("since"))
        with self._lock:
            watched = self._foreign
            if watched is not None and watched["key"] == key:
                watched["last_mono"], watched["last_wall"] = mono, wall
                return None
            self._foreign = None if key is None or holder is None else {
                "key": key, "holder": dict(holder), "first_mono": mono, "last_mono": mono,
                "last_wall": wall}
        if watched is None:
            return None
        h = watched["holder"]
        since = _epoch(h.get("since"))
        held = (watched["last_wall"] - since if since is not None
                else watched["last_mono"] - watched["first_mono"])
        return self.foreign_section(app=str(h.get("app")), pid=h.get("pid"), host=h.get("host"),
                                    purpose=h.get("purpose"), held_s=max(0.0, held))

    def check_wait(self, req_id: str, *, interactive: bool, waited_s: float,
                   holder: Mapping[str, Any] | None = None) -> bool:
        """Call while a request waits for the lease. An interactive request waiting over 60 s
        raises one ``lease_wait_long`` notice; a production one over 15 minutes raises one, then
        one each further 15 minutes (PLAN §6 Rule 6). True when a notice went out."""
        with self._lock:
            sent = self._waits.get(req_id, 0)
            if interactive:
                due = 1 if waited_s > self.interactive_wait_s else 0
            else:
                due = max(0, math.ceil(waited_s / self.production_wait_s) - 1)
            if due <= sent:
                return False
            self._waits[req_id] = due
        minutes = waited_s / 60
        waited = f"{minutes:.0f} minutes" if minutes >= 2 else f"{waited_s:.0f} seconds"
        who = ""
        if isinstance(holder, Mapping) and holder.get("app"):
            who = f" {holder['app']} holds it" + (
                f" ({holder['purpose']})" if holder.get("purpose") else "") + "."
        kind = "An interactive" if interactive else "A production"
        message = f"{kind} request has waited {waited} for the GPU.{who}"
        if (self.alerts is not None and waited_s >= self.tray_after_s
                and self.alerts.alert(alert_key("lease_wait_long", subject=req_id),
                                      message) is not None):
            return True   # the alert published the notice, with its alert_key
        self.notify("lease_wait_long", "info", message)
        return True

    def end_wait(self, req_id: str) -> None:
        """The request stopped waiting: forget its notices."""
        with self._lock:
            self._waits.pop(req_id, None)

    def recent(self, seconds: float = RECORD_KEEP_S) -> list[dict[str, Any]]:
        """The lines of the last ``seconds``, oldest first: for incident notes (§10.10.6)."""
        now = self.clock.time()
        since = now - seconds
        files = _daily_window(self.log_dir, "lease-", ".jsonl", since, now)
        return [line for line in _read_jsonl(files)
                if (t := _epoch(line.get("at"))) is not None and since <= t <= now]

    def _write(self, line: Mapping[str, Any]) -> None:
        with self._lock:
            _append(self.log_dir / f"lease-{_day(self.clock.time())}.jsonl", _json_line(line))


# ---------------------------------------------------------------------------
# The version record (§10.10.5)
# ---------------------------------------------------------------------------

ENV_VERSION_FIELDS: Final = ("torch", "torch_cuda", "cudnn")


def version_record(readings: GpuReadings, *, fake: bool,
                   envs: Mapping[str, Mapping[str, Any]] | None = None,
                   sysmem_fallback: str | None = None) -> dict[str, Any]:
    """The version record (§10.10.5), stored as the setting ``gpu.versions``.

    ``windows``: the GPU name and the driver and VBIOS versions from ``nvidia-smi.exe``. ``wsl``:
    the WSL ``nvidia-smi``'s driver and CUDA versions and the kernel (``uname -r``). ``envs``:
    each environment's torch, torch CUDA and cuDNN versions from its last self-check record
    (§14), as passed in. ``sysmem_fallback``: the machine baseline's reading (§17). A query that
    fails leaves ``{"error": reason}``. Fake mode: the fakes' versions and the kernel and
    environments are ``fake`` (§9.6.3); nothing is run."""
    win = readings.windows.versions()
    smi = readings.device.versions()
    fake_value = fake_device.FAKE_VERSION
    windows: dict[str, Any] = ({"error": win.reason} if isinstance(win, Unreadable) else
                               {"gpu_name": win["name"], "driver_version": win["driver_version"],
                                "vbios_version": win["vbios_version"]})
    wsl: dict[str, Any] = ({"error": smi.reason} if isinstance(smi, Unreadable) else
                           {"driver_version": smi["driver_version"],
                            "cuda_version": smi["cuda_version"]})
    wsl["kernel"] = fake_value if fake else os.uname().release
    env_versions = {name: {f: (fake_value if fake else (values or {}).get(f))
                           for f in ENV_VERSION_FIELDS}
                    for name, values in sorted((envs or {}).items())}
    return {"recorded_at": instant(readings.clock.time()), "windows": windows, "wsl": wsl,
            "envs": env_versions, "sysmem_fallback": sysmem_fallback}


def _known(value: object) -> bool:
    return isinstance(value, str) and value not in ("", fake_device.FAKE_VERSION)


def version_changes(previous: Mapping[str, Any] | None,
                    current: Mapping[str, Any]) -> list[dict[str, str]]:
    """What changed that pauses the lane (``versions_changed``): the driver, the WSL kernel, or an
    environment's torch or CUDA version. Each change is ``{"what", "from", "to"}``. A value
    unknown on either side (a failed query, ``fake``) is not a change."""
    if not previous:
        return []
    changes: list[dict[str, str]] = []

    def compare(what: str, old: object, new: object) -> None:
        if _known(old) and _known(new) and old != new:
            changes.append({"what": what, "from": str(old), "to": str(new)})

    def driver(rec: Mapping[str, Any]) -> object:
        for side in ("windows", "wsl"):
            part = rec.get(side)
            if isinstance(part, Mapping) and _known(part.get("driver_version")):
                return part["driver_version"]
        return None

    def part(rec: Mapping[str, Any], name: str) -> Mapping[str, Any]:
        value = rec.get(name)
        return value if isinstance(value, Mapping) else {}

    compare("driver", driver(previous), driver(current))
    compare("wsl_kernel", part(previous, "wsl").get("kernel"), part(current, "wsl").get("kernel"))
    old_envs, new_envs = part(previous, "envs"), part(current, "envs")
    for env in sorted(set(old_envs) & set(new_envs)):
        old, new = old_envs[env], new_envs[env]
        if isinstance(old, Mapping) and isinstance(new, Mapping):
            compare(f"{env}.torch", old.get("torch"), new.get("torch"))
            compare(f"{env}.torch_cuda", old.get("torch_cuda"), new.get("torch_cuda"))
    return changes


def versions_notice(changes: Sequence[Mapping[str, str]]) -> str:
    """The ``gpu_paused`` notice for ``versions_changed`` (§10.10.5)."""
    parts = []
    for c in changes:
        what = c["what"]
        if what == "driver":
            parts.append(f"The NVIDIA driver changed from {c['from']} to {c['to']}.")
        elif what == "wsl_kernel":
            parts.append(f"The WSL kernel changed from {c['from']} to {c['to']}.")
        else:
            env, _, field = what.partition(".")
            label = "torch" if field == "torch" else "torch CUDA version"
            parts.append(f"The {env} environment's {label} changed from {c['from']} to {c['to']}.")
    parts.append(VERSIONS_ADVICE)
    return " ".join(parts)


# ---------------------------------------------------------------------------
# Notices and alerts (§10.10.7, §7.7)
# ---------------------------------------------------------------------------

Publish = Callable[[str, dict[str, Any]], None]
"""``(event, data)``: the event bus's ``publish`` (§7); a notice goes out as a ``notice`` event."""


def _check_level(level: str) -> str:
    if level not in NOTICE_LEVELS:
        raise ValueError(f"level must be one of {NOTICE_LEVELS}, got {level!r}")
    return level


def _cut(text: str, limit: int) -> str:
    """At most ``limit`` characters; an ellipsis marks a cut."""
    return text if len(text) <= limit else text[:limit - 1] + "…"


def _plain(text: object, limit: int, *, one_line: bool = False) -> str:
    """Redacted (§5.4.4), then cut: cutting first could leave part of a key the patterns no
    longer recognise."""
    out = redact.redact_text(str(text)).strip()
    if one_line:
        out = " ".join(out.split())
    return _cut(out, limit)


def _redact_obj(obj: Any) -> Any:
    """A JSON-ready copy with every string value redacted (§5.4.4); keys are field names."""
    if isinstance(obj, str):
        return redact.redact_text(obj)
    if isinstance(obj, Mapping):
        return {k: _redact_obj(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_redact_obj(v) for v in obj]
    return obj


def alert_key(kind: str, *, at: datetime | str | float | None = None,
              subject: str | None = None) -> str:
    """An alert's stable key (§7.7): ``incident:<incident id>``, ``gpu_paused:<moment>``,
    ``gpu_wedged:<moment>``, ``host_hung:<host key>:<moment>``,
    ``run_finished:<chapter id>:<moment>`` and ``overnight:<YYYYMMDD>``, where a moment is
    ``YYYYMMDD-HHMMSSZ`` (UTC); and for the waits §10.10.7 sends to the tray after 15 minutes,
    ``card_shared:<req id>`` and ``lease_wait_long:<req id>``. ``subject`` is the id or key."""
    def named() -> str:
        if not subject or not isinstance(subject, str):
            raise ValueError(f"a {kind} alert key needs its subject")
        return subject

    if kind == "incident":
        return f"incident:{check_id(subject, 'i')}"
    if kind in ("card_shared", "lease_wait_long"):
        return f"{kind}:{named()}"
    if kind not in ("gpu_paused", "gpu_wedged", "host_hung", "run_finished", "overnight"):
        raise ValueError(f"no alert key for {kind!r}")
    if at is None:
        raise ValueError(f"a {kind} alert key needs its moment")
    when = _as_datetime(at)
    if kind == "overnight":
        return f"overnight:{day_name(when)}"
    if kind in ("gpu_paused", "gpu_wedged"):
        return f"{kind}:{moment_name(when)}"
    return f"{kind}:{named()}:{moment_name(when)}"


class NoticeBoard:
    """§7's notices from §10 and the evidence trail, and §7.7's alerts.

    ``notify(kind, level, message)`` is a ``Notify``: one ``notice`` event (§7.3), plain English,
    redacted, at most 1,000 characters. ``gpu_paused`` and ``gpu_wedged``, which §10.10.7 sends to
    the tray and Chrome, become alerts keyed by the moment (``<kind>:<YYYYMMDD-HHMMSSZ>``); the
    raisers that know more use ``alert`` (``incident:<id>`` from the incident notes,
    ``host_hung:<host key>:<moment>``, ``lease_wait_long:<req id>`` from the lease log).

    ``alert`` raises an alert once per key: a key raised in the last 24 h is ignored (None). An
    alert is kept with the newest ``keep`` (20) of the last ``keep_s`` (24 h) for the admin status
    (``alerts``, newest first), and published as a notice carrying its ``alert_key``. Its title is
    at most 63 characters and its text at most 255, redacted first.

    One surface each (§7.7, §4): ``tray`` is decided once, when the alert is raised. While an app
    window is open (``ui_clients()`` above 0) the UI shows it and ``tray`` is false; while none is,
    the launcher does and ``tray`` is true. ``gpu_wedged`` always shows: its ``tray`` is always
    true.
    """

    def __init__(self, *, publish: Publish | None = None,
                 ui_clients: Callable[[], int] | None = None, clock: Clock | None = None,
                 keep: int = ALERTS_KEEP, keep_s: float = ALERTS_KEEP_S) -> None:
        if keep < 1 or keep_s <= 0:
            raise ValueError("the alerts' count and age must be positive")
        self.publish = publish
        self.ui_clients = ui_clients
        self.clock = clock or SystemClock()
        self.keep = keep
        self.keep_s = keep_s
        self._lock = threading.Lock()
        self._alerts: list[tuple[float, dict[str, Any]]] = []   # (raised, AlertView), oldest first
        self._raised: dict[str, float] = {}                     # key -> when it was raised

    def notify(self, kind: str, level: str, message: str) -> dict[str, Any]:
        """A ``Notify``: publish one notice, at §10.10.7's level when it lists the kind;
        ``gpu_paused`` and ``gpu_wedged`` become alerts. Returns the notice."""
        level = NOTICE_KINDS.get(kind, (level, False))[0]
        if kind in ("gpu_paused", "gpu_wedged"):
            view = self.alert(alert_key(kind, at=self.clock.time()), message, level=level)
            if view is not None:
                return view["notice"]
        return self.notice(kind, level, message)

    def notice(self, code: str, level: str, message: str, *,
               ref: Mapping[str, Any] | None = None,
               alert_key: str | None = None) -> dict[str, Any]:
        """Publish one ``notice`` event: ``{"level", "code", "message", "ref", "alert_key",
        "count", "at"}`` (§7.3). Coalescing identical notices is the event stream's (§7.4)."""
        payload = {"level": _check_level(level), "code": code,
                   "message": _plain(message, NOTICE_MESSAGE_MAX),
                   "ref": dict(ref) if ref is not None else None, "alert_key": alert_key,
                   "count": 1, "at": instant(self.clock.time())}
        log.info("notice %s (%s)%s: %s", code, level,
                 f" alert {alert_key}" if alert_key else "", payload["message"])
        if self.publish is not None:
            try:
                self.publish("notice", payload)
            except Exception:   # noqa: BLE001 - a notice must never break what raised it
                log.exception("Publishing the %s notice failed", code)
        return payload

    def alert(self, key: str, text: str, *, title: str | None = None, level: str | None = None,
              message: str | None = None,
              ref: Mapping[str, Any] | None = None) -> dict[str, Any] | None:
        """Raise the alert ``key`` once: keep it and publish its notice (``message``, default
        ``text``). Returns its view with the ``notice`` published, or None when ``key`` was
        already raised in the last ``keep_s``."""
        kind, sep, rest = key.partition(":")
        if kind not in ALERT_KINDS or not sep or not rest:
            raise ValueError(f"not an alert key: {key!r}")
        level = _check_level(level or ALERT_KINDS[kind][0])
        tray = kind in ALWAYS_SHOWN or self._windows_open() == 0
        now = self.clock.time()
        with self._lock:
            self._prune(now)
            if key in self._raised:
                return None
            self._raised[key] = now
            view = {"key": key, "level": level,
                    "title": _plain(title or ALERT_KINDS[kind][1], ALERT_TITLE_MAX, one_line=True),
                    "text": _plain(text, ALERT_TEXT_MAX), "at": instant(now),
                    "ref": dict(ref) if ref is not None else None, "kind": kind, "tray": tray}
            self._alerts.append((now, view))
            del self._alerts[:max(0, len(self._alerts) - self.keep)]
        notice = self.notice(kind, level, text if message is None else message, ref=ref,
                             alert_key=key)
        return {**view, "notice": notice}

    def alerts(self) -> list[dict[str, Any]]:
        """The AlertView list for ``GET /api/v1/admin/status`` (§6.6): newest first, at most
        ``keep``, none older than ``keep_s``. Besides §6.16's fields, ``kind`` and ``tray``."""
        with self._lock:
            self._prune(self.clock.time())
            return [dict(view) for _, view in reversed(self._alerts)]

    def _windows_open(self) -> int:
        if self.ui_clients is None:
            return 0
        try:
            return int(self.ui_clients())
        except Exception:   # noqa: BLE001 - unknown: the tray shows it rather than nobody
            log.exception("Counting the app windows failed")
            return 0

    def _prune(self, now: float) -> None:
        self._alerts = [(t, v) for t, v in self._alerts if now - t <= self.keep_s]
        self._raised = {k: t for k, t in self._raised.items() if now - t <= self.keep_s}


# ---------------------------------------------------------------------------
# Incident notes (§10.10.6)
# ---------------------------------------------------------------------------

def _kernel_fields(line: str) -> list[str]:
    return line.split(" ", 4)


def kernel_keyword_line(line: str) -> bool:
    """Does a kernel log line's message contain one of §10.10.6's keywords (any case)?"""
    fields = _kernel_fields(line)
    return _KERNEL_KEYWORD_RE.search(fields[4] if len(fields) == 5 else line) is not None


def _current_boot_lines(log_dir: Path, until: float) -> list[str]:
    """The kernel log's lines of the current boot read by ``until``, oldest first. One boot's
    records have rising ``seq``s, so walking back from the newest line the boot began after the
    first ``seq`` that doesn't fall."""
    try:
        names = sorted((p.name for p in log_dir.iterdir() if _KERNEL_FILE_RE.fullmatch(p.name)),
                       reverse=True)
    except OSError:
        return []
    last_day = _day(until)
    out: list[str] = []
    after: int | None = None
    for name in names:
        if name[len("kernel-"):len("kernel-") + 8] > last_day:
            continue
        try:
            text = (log_dir / name).read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for line in reversed(text.splitlines()):
            t = _epoch(line[:24])
            if t is None or t > until:
                continue
            fields = _kernel_fields(line)
            seq = int(fields[2]) if len(fields) == 5 and fields[2].isdigit() else None
            if seq is not None:
                if after is not None and seq >= after:
                    out.reverse()
                    return out
                after = seq
            out.append(line)
    out.reverse()
    return out


def note_kernel_lines(log_dir: str | Path, since: float, until: float) -> list[str]:
    """§10.10.6's ``kernel.log``: every kernel line read from ``since`` to ``until``, after the
    current boot's earlier lines that contain one of ``KERNEL_KEYWORDS`` ("since start-up")."""
    log_dir = Path(log_dir)
    early = [line for line in _current_boot_lines(log_dir, until)
             if (t := _epoch(line[:24])) is not None and t < since and kernel_keyword_line(line)]
    return early + read_kernel_log(log_dir, since, until)


def _in_dump(line: str) -> bool:
    """A line a ``faulthandler`` dump is made of: a header, a frame or a blank."""
    return (not line.strip() or line.startswith("  File ")
            or _STACK_DUMP_RE.search(line) is not None)


def _stderr_tail(stderr: str | Iterable[str]) -> tuple[list[str], bool]:
    """The last 500 lines, reaching back to the start of the last ``faulthandler`` dump (at most
    1,000 lines in all), and whether there was a dump."""
    lines: list[str] = []
    for chunk in ([stderr] if isinstance(stderr, str) else stderr):
        lines.extend(str(chunk).splitlines() or [""])
    headers = [i for i, line in enumerate(lines) if _STACK_DUMP_RE.search(line)]
    start = max(0, len(lines) - HOST_STDERR_LINES)
    if headers:
        first = headers[-1]
        while first > 0 and _in_dump(lines[first - 1]):
            first -= 1
        if first < start:
            start = max(first, len(lines) - HOST_STDERR_MAX_LINES)
    return lines[start:], bool(headers)


def _shape(value: Mapping[str, Any], fields: Sequence[str],
           defaults: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """An object with exactly §10.10.6's sub-fields; a missing one takes its default (null)."""
    if not isinstance(value, Mapping):
        raise TypeError(f"expected an object with {list(fields)}, got {type(value).__name__}")
    base = defaults or {}
    return {f: value[f] if f in value else copy.deepcopy(base.get(f)) for f in fields}


def _one_of(name: str, value: object, allowed: Sequence[object]) -> None:
    if value not in allowed:
        raise ValueError(f"{name} must be one of {tuple(allowed)}, got {value!r}")


_DEVICE_DEFAULT: Final = {"used_mb": None, "total_mb": None, "memory_pressure": False}
_CARD_DEFAULT: Final = {"verdict": None, "apps": [], "foreign_mb": None,
                        "proceed_while_loaded": {}, "used_unproven": []}
_CANARY_DEFAULT: Final = {"result": "not_run", "reason": None, "duration_s": None,
                          "rms_dbfs": None}
_BREAKER_DEFAULT: Final = {"tripped": None, "backoff_s": None}


def _in_flight(value: Mapping[str, Any]) -> dict[str, Any]:
    item = _shape(value, ("work_item_id", "infra_incidents", "action", "text_excerpt"))
    _one_of("in_flight action", item["action"], IN_FLIGHT_ACTIONS)
    if isinstance(item["text_excerpt"], str):
        item["text_excerpt"] = item["text_excerpt"][:TEXT_EXCERPT_MAX]
    return item


def _settle(value: Mapping[str, Any] | None) -> dict[str, Any] | None:
    if value is None:
        return None
    out = _shape(value, ("result", "before_mb", "after_mb", "released_mb", "host_mb", "seconds"))
    _one_of("settle result", out["result"], SETTLE_RESULTS)
    return out


def _canary(value: Mapping[str, Any] | None) -> dict[str, Any]:
    out = _shape(value or {}, ("result", "reason", "duration_s", "rms_dbfs"), _CANARY_DEFAULT)
    _one_of("canary result", out["result"], CANARY_RESULTS)
    return out


def _breaker(value: Mapping[str, Any] | None) -> dict[str, Any]:
    out = _shape(value or {}, ("tripped", "backoff_s"), _BREAKER_DEFAULT)
    _one_of("breaker tripped", out["tripped"], (*BREAKERS, None))
    return out


_FIELD_SHAPES: Final[Mapping[str, Callable[[Any], Any]]] = {
    "error": lambda v: None if v is None else _shape(v, ("code", "message")),
    "in_flight": lambda v: [_in_flight(i) for i in (v or ())],
    "device": lambda v: _shape(v or {}, ("used_mb", "total_mb", "memory_pressure"),
                               _DEVICE_DEFAULT),
    "lease": lambda v: None if v is None else dict(v),
    "card": lambda v: _shape(v or {}, tuple(_CARD_DEFAULT), _CARD_DEFAULT),
    "settle": _settle,
    "canary": _canary,
    "breaker": _breaker,
    "stacks_dumped": bool,
    "versions": lambda v: dict(v or {}),
}
_UPDATABLE: Final = ("host", "pid", "pid_start_ticks", "env_lock_sha256", "command", "req_id",
                     "model_key", "voice_id", "error", "in_flight", "device", "lease", "card",
                     "settle", "canary", "breaker", "stacks_dumped", "versions")

_INCIDENT_WHAT: Final = {
    "cuda_error": "A CUDA error stopped {who}.",
    "host_died": "{Who} exited unexpectedly.",
    "server_error": "{Who} failed in the middle of a request.",
    "stopped_by_owner": "{Who} was stopped while it was hung.",
}


class IncidentNote:
    """One incident's note, from ``IncidentNotes.open``: written at detection (§10.9.2 step 1),
    updated at each step (``step``, ``update``) and finalised after the canary or at the end state
    (``finalise``). ``incident.json`` is rewritten whole, redacted and fsynced, at every change."""

    def __init__(self, notes: IncidentNotes, path: Path, record: dict[str, Any],
                 detected: float) -> None:
        self.notes = notes
        self.path = path
        self.detected = detected
        self._record = record
        self._stacks_given = False
        self._lock = threading.RLock()

    @property
    def id(self) -> str:
        return str(self._record["id"])

    @property
    def record(self) -> dict[str, Any]:
        """A copy of ``incident.json``'s record as last written."""
        with self._lock:
            return json.loads(json.dumps(self._record, default=str))

    @property
    def alert_key(self) -> str:
        return alert_key("incident", subject=self.id)

    def step(self, step: str, detail: str | Mapping[str, Any] | None = None, *,
             at: datetime | str | float | None = None) -> dict[str, Any]:
        """Append one of §10.10.6's ``steps``, ``{at, step, detail}``. Returns it."""
        _one_of("step", step, INCIDENT_STEPS)
        entry = {"at": instant(self.notes.clock.time() if at is None
                               else _as_datetime(at).timestamp()),
                 "step": step, "detail": detail if detail is None or isinstance(detail, str)
                 else dict(detail)}
        with self._lock:
            self._record["steps"].append(entry)
            self._save()
            return dict(self._record["steps"][-1])

    def update(self, *, host_stderr: str | Iterable[str] | None = None,
               canary_audio: str | Path | bytes | None = None, **fields: Any) -> dict[str, Any]:
        """Set fields of the record (any of ``host``, ``pid``, ``pid_start_ticks``,
        ``env_lock_sha256``, ``command``, ``req_id``, ``model_key``, ``voice_id``, ``error``,
        ``in_flight``, ``device``, ``lease``, ``card``, ``settle``, ``canary``, ``breaker``,
        ``stacks_dumped``, ``versions``) and write ``host-stderr.txt`` or ``canary.flac``."""
        unknown = sorted(set(fields) - set(_UPDATABLE))
        if unknown:
            raise ValueError(f"not fields update may set: {unknown}")
        shaped = {name: _FIELD_SHAPES.get(name, lambda v: v)(value)
                  for name, value in fields.items()}
        with self._lock:
            self._record.update(shaped)
            if "stacks_dumped" in fields:
                self._stacks_given = True
            if host_stderr is not None:
                self._write_stderr(host_stderr)
            if canary_audio is not None:
                self._write_canary(canary_audio)
            self._save()
            return self.record

    def add_in_flight(self, work_item_id: str, *, infra_incidents: int, action: str,
                      text_excerpt: str | None) -> dict[str, Any]:
        """Record one item that was in flight: ``requeued`` or ``quarantined`` (§10.9.3)."""
        item = _in_flight({"work_item_id": work_item_id, "infra_incidents": infra_incidents,
                           "action": action, "text_excerpt": text_excerpt})
        with self._lock:
            self._record["in_flight"].append(item)
            self._save()
            return dict(item)

    def finalise(self, outcome: str, *, ended_at: datetime | str | float | None = None,
                 host_stderr: str | Iterable[str] | None = None,
                 canary_audio: str | Path | bytes | None = None,
                 collect_events: bool = True) -> dict[str, Any]:
        """End the note: ``outcome`` and ``ended_at``, the evidence from 60 minutes before
        detection to now, and the Windows events (§10.10.3; ``collect_events`` false leaves
        ``not_run``). A later owner action may finalise it again. Returns the record."""
        _one_of("outcome", outcome, INCIDENT_OUTCOMES[1:])
        until = self.notes.clock.time()
        ended = until if ended_at is None else _as_datetime(ended_at).timestamp()
        with self._lock:
            self._record["outcome"] = outcome
            self._record["ended_at"] = instant(ended)
            if host_stderr is not None:
                self._write_stderr(host_stderr)
            if canary_audio is not None:
                self._write_canary(canary_audio)
            self._capture(until)
            source = self.notes.windows_events
            if collect_events and source is not None:
                self._record["windows_events"] = collect_windows_events(
                    source, self.path, detected_at=self.detected, now=until)
            self._save()
            return self.record

    # -- writing --------------------------------------------------------------------------------

    def _save(self) -> None:
        self._record = _redact_obj(self._record)
        # fsynced: a device incident may be followed by WSL itself going down
        _write_atomic(self.path / INCIDENT_FILE,
                      json.dumps(self._record, ensure_ascii=False, indent=1, default=str) + "\n")

    def _capture(self, until: float) -> None:
        """Write ``kernel.log``, ``gpu-record.jsonl`` and ``lease.jsonl`` for the window from
        60 minutes before detection to ``until``."""
        notes = self.notes
        since = self.detected - notes.before_s
        kernel = notes.kernel
        if kernel is not None and kernel.status == "available":
            try:
                kernel.pump()   # the newest records, so the incident's own lines are in
            except Exception:   # noqa: BLE001 - the note goes on with what is on disk
                log.exception("Reading the kernel log for an incident note failed")
        status = notes.kernel_status()
        lines = [redact.redact_text(line) for line in note_kernel_lines(notes.log_dir, since,
                                                                         until)]
        head = [] if status == "available" else [status]
        _write_atomic(self.path / NOTE_KERNEL_FILE, "".join(f"{x}\n" for x in head + lines))
        self._record["kernel_log"] = status

        kept: dict[str, float] = {}
        fresh = notes.record.recent() if notes.record is not None else []
        for rec in _read_jsonl([self.path / NOTE_RECORD_FILE]) + [_redact_obj(r) for r in fresh]:
            t = _epoch(rec.get("at"))
            if t is not None and since <= t <= until:
                kept.setdefault(_json_line(rec), t)   # the note keeps what memory has dropped
        _write_atomic(self.path / NOTE_RECORD_FILE,
                      "".join(sorted(kept, key=lambda line: kept[line])))

        lease_lines: list[dict[str, Any]] = []
        if notes.lease_log is not None:
            lease_lines = [line for line in notes.lease_log.recent(
                max(0.0, notes.lease_log.clock.time() - since))
                if (t := _epoch(line.get("at"))) is not None and since <= t <= until]
        _write_atomic(self.path / NOTE_LEASE_FILE,
                      "".join(_json_line(_redact_obj(line)) for line in lease_lines))

    def _write_stderr(self, stderr: str | Iterable[str]) -> None:
        lines, dumped = _stderr_tail(stderr)
        _write_atomic(self.path / NOTE_STDERR_FILE,
                      "".join(f"{redact.redact_text(line)}\n" for line in lines))
        if not self._stacks_given:
            self._record["stacks_dumped"] = dumped

    def _write_canary(self, audio: str | Path | bytes) -> None:
        dest = self.path / NOTE_CANARY_FILE
        if isinstance(audio, bytes):
            part = dest.with_name(f"{dest.name}.{secrets.token_hex(4)}.part")
            part.write_bytes(audio)
            os.replace(part, dest)
        else:
            shutil.copyfile(audio, dest)


class IncidentNotes:
    """§10.10.6: one note directory per incident record, ``<app home>/logs/incidents/<id>/``,
    with the evidence trail's parts as its sources. A device incident's alert
    (``incident:<id>``, §7.7) is raised once, when its note opens; the other kinds' alerts are
    their procedures' (``host_hung``, ``gpu_wedged``, ``gpu_paused``). Building it creates
    nothing."""

    def __init__(self, log_dir: str | Path, *, kernel: KernelLogger | None = None,
                 record: RollingRecord | None = None, lease_log: LeaseLog | None = None,
                 windows_events: WindowsEvents | None = None,
                 notices: NoticeBoard | None = None, clock: Clock | None = None,
                 before_s: float = NOTE_BEFORE_S) -> None:
        self.log_dir = Path(log_dir)
        self.dir = self.log_dir / INCIDENTS_DIR
        self.kernel = kernel
        self.record = record
        self.lease_log = lease_log
        self.windows_events = windows_events
        self.clock = clock or SystemClock()
        self.notices = notices or NoticeBoard(clock=self.clock)
        self.before_s = before_s

    def kernel_status(self) -> str:
        """The record's ``kernel_log``: ``available`` or ``unavailable: <reason>``."""
        if self.kernel is None:
            return "unavailable: VoxPop's kernel log reader isn't running"
        status = self.kernel.status
        if status == "available" or status.startswith("unavailable: "):
            return status
        return "unavailable: the kernel log reader hasn't started"

    def open(self, kind: str, *, incident_id: str | None = None,
             detected_at: datetime | str | float | None = None,
             device_incident: bool | None = None, host: str | None = None,
             pid: int | None = None, pid_start_ticks: int | None = None,
             env_lock_sha256: str | None = None, command: str | None = None,
             req_id: str | None = None, model_key: str | None = None,
             voice_id: str | None = None, error: Mapping[str, Any] | None = None,
             in_flight: Iterable[Mapping[str, Any]] = (),
             device: Mapping[str, Any] | None = None, lease: Mapping[str, Any] | None = None,
             card: Mapping[str, Any] | None = None, versions: Mapping[str, Any] | None = None,
             host_stderr: str | Iterable[str] | None = None,
             stacks_dumped: bool | None = None) -> IncidentNote:
        """Step 1 of §10.9.2: create the note, ``outcome`` ``open``, with the evidence of the
        60 minutes before detection written at once (WSL may go down next). A device incident's
        alert is raised here, once. ``device_incident`` follows §10.9.1's kind; ``host_died``
        needs it (true when the host had initialised CUDA)."""
        if kind not in INCIDENT_KINDS:
            raise ValueError(f"kind must be one of {tuple(INCIDENT_KINDS)}, got {kind!r}")
        expected = INCIDENT_KINDS[kind]
        if expected is None and device_incident is None:
            raise ValueError(f"a {kind} incident needs device_incident (did CUDA initialise?)")
        if expected is not None and device_incident not in (None, expected):
            raise ValueError(f"a {kind} incident has device_incident {expected}")
        device_flag = bool(expected if expected is not None else device_incident)
        incident_id = new_id("i") if incident_id is None else check_id(incident_id, "i")
        detected = self.clock.time() if detected_at is None else _as_datetime(
            detected_at).timestamp()
        path = self.dir / incident_id
        path.mkdir(parents=True, exist_ok=False)
        record: dict[str, Any] = {
            "schema": SCHEMA, "id": incident_id, "kind": kind, "device_incident": device_flag,
            "detected_at": instant(detected), "ended_at": None, "outcome": "open",
            "host": host, "pid": pid, "pid_start_ticks": pid_start_ticks,
            "env_lock_sha256": env_lock_sha256, "command": command, "req_id": req_id,
            "model_key": model_key, "voice_id": voice_id,
            "error": _FIELD_SHAPES["error"](error),
            "in_flight": _FIELD_SHAPES["in_flight"](in_flight),
            "device": _FIELD_SHAPES["device"](device), "lease": _FIELD_SHAPES["lease"](lease),
            "card": _FIELD_SHAPES["card"](card), "steps": [], "settle": None,
            "canary": _canary(None), "breaker": _breaker(None),
            "stacks_dumped": bool(stacks_dumped), "kernel_log": self.kernel_status(),
            "windows_events": WINDOWS_EVENTS_NOT_RUN,
            "versions": _FIELD_SHAPES["versions"](versions)}
        note = IncidentNote(self, path, record, detected)
        with note._lock:
            note._stacks_given = stacks_dumped is not None
            if host_stderr is not None:
                note._write_stderr(host_stderr)
            note._capture(self.clock.time())
            note._save()
        if device_flag:
            self._alert(note)
        return note

    def _alert(self, note: IncidentNote) -> dict[str, Any] | None:
        rec = note.record
        who = f"the {rec['host']} host" if rec["host"] else "a GPU host"
        what = _INCIDENT_WHAT[rec["kind"]].format(who=who, Who=who[0].upper() + who[1:])
        text = f"{what} VoxPop has stopped GPU work and is recovering."
        error = rec["error"] or {}
        message = text + (f" The error: {error['message']}" if error.get("message") else "")
        return self.notices.alert(note.alert_key, text, message=message,
                                  ref={"type": "incident", "id": note.id})


# ---------------------------------------------------------------------------
# Wiring
# ---------------------------------------------------------------------------

@dataclass
class EvidenceTrail:
    """The trail's parts for one engine run, from ``evidence_for``. ``notes`` writes incident
    notes from them (§10.10.6); ``notices`` carries the notices and alerts (§10.10.7, §7.7)."""
    kernel: KernelLogger
    record: RollingRecord
    lease_log: LeaseLog
    windows_events: WindowsEvents
    readings: GpuReadings
    fake: bool
    notices: NoticeBoard | None = None
    notes: IncidentNotes | None = None

    def start(self) -> str:
        """Start the kernel log and the rolling record; returns the kernel log's status."""
        status = self.kernel.start()
        self.record.start()
        return status

    def stop(self) -> None:
        self.record.stop()
        self.kernel.stop()

    def collect_windows_events(self, dest_dir: str | Path, *, detected_at: datetime | str | float,
                               now: datetime | str | float | None = None) -> str:
        return collect_windows_events(self.windows_events, dest_dir, detected_at=detected_at,
                                      now=now)

    def versions(self, *, envs: Mapping[str, Mapping[str, Any]] | None = None,
                 sysmem_fallback: str | None = None) -> dict[str, Any]:
        return version_record(self.readings, fake=self.fake, envs=envs,
                              sysmem_fallback=sysmem_fallback)


def evidence_for(app_home: str | Path, *, fake: bool, readings: GpuReadings | None = None,
                 env: Mapping[str, str] | None = None, notify: Notify | None = None,
                 lease_status: StatusProvider | None = None,
                 voxpop_status: StatusProvider | None = None,
                 notices: NoticeBoard | None = None) -> EvidenceTrail:
    """Wire the trail. Under ``--fake``: the scripted kernel log and Windows events and the fake
    device's readings, with the record's interval, memory window and restart back-off, the
    long-wait thresholds and the incident notes' 60-minute window scaled by
    ``VOXPOP_FAKE_TIME_SCALE`` (§9.6.5). Otherwise ``/dev/kmsg``, ``Get-WinEvent`` and the real
    readings. ``notices`` (the engine's, wired to the event bus) carries the notices when
    ``notify`` isn't given, and the alerts. Building it opens and runs nothing."""
    if readings is None:
        readings = readings_for(app_home, fake=fake, env=env)
    clock = readings.clock
    log_dir = Path(app_home) / LOG_DIR
    scale = fake_device.time_scale(env) if fake else 1.0
    if notify is None and notices is not None:
        notify = notices.notify
    kernel_source: KernelLog = (ScriptedKernelLog(app_home, clock=clock) if fake
                                else DevKmsg())
    events: WindowsEvents = (ScriptedWindowsEvents(app_home) if fake
                             else PowerShellWindowsEvents())
    lease_log = LeaseLog(log_dir, clock=clock, notify=notify,
                         interactive_wait_s=INTERACTIVE_WAIT_NOTICE_S * scale,
                         production_wait_s=PRODUCTION_WAIT_NOTICE_S * scale,
                         alerts=notices, tray_after_s=TRAY_AFTER_WAIT_S * scale)
    record = RollingRecord(log_dir, readings.windows, readings.device, clock=clock,
                           interval_s=RECORD_INTERVAL_S * scale, keep_s=RECORD_KEEP_S * scale,
                           restart_s=STREAM_RESTART_S * scale,
                           restart_max_s=STREAM_RESTART_MAX_S * scale,
                           lease_status=lease_status, voxpop_status=voxpop_status,
                           lease_log=lease_log)
    kernel = KernelLogger(log_dir, kernel_source, clock=clock, notify=notify)
    notes = IncidentNotes(log_dir, kernel=kernel, record=record, lease_log=lease_log,
                          windows_events=events, notices=notices, clock=clock,
                          before_s=NOTE_BEFORE_S * scale)
    return EvidenceTrail(kernel=kernel, record=record, lease_log=lease_log,
                         windows_events=events, readings=readings, fake=fake,
                         notices=notes.notices, notes=notes)
