"""The evidence trail (SPEC §10.10.1-§10.10.5) on fakes and stubs.

An autouse guard records, and refuses, any opening of ``/dev/kmsg`` or the boot id and any process
start (``nvidia-smi``, ``nvidia-smi.exe``, PowerShell); every test must leave it empty, so nothing
here reads a real source (§10.11.1).
"""
from __future__ import annotations

import builtins
import errno
import io
import json
import os
import socket
import subprocess
import threading
import time
from collections.abc import Callable, Iterator
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pytest

from voxpop_engine import evidence as ev
from voxpop_engine import fake_device as fd
from voxpop_engine import gpu, interop, lease
from voxpop_engine.gpu import Unreadable
from voxpop_engine.ids import check_instant

UTC = timezone.utc
T0 = datetime(2026, 12, 9, 10, 0, 0, tzinfo=UTC).timestamp()
SISTER = lease.SISTER_APP


class ManualClock:
    """Wall and monotonic time that move only when something sleeps."""

    def __init__(self, wall: float = T0, mono: float = 1000.0) -> None:
        self.wall, self.mono = wall, mono

    def monotonic(self) -> float:
        return self.mono

    def time(self) -> float:
        return self.wall

    def sleep(self, seconds: float) -> None:
        self.mono += max(0.0, seconds)
        self.wall += max(0.0, seconds)


@pytest.fixture(autouse=True)
def real_sources(monkeypatch: pytest.MonkeyPatch) -> Iterator[list[str]]:
    hits: list[str] = []
    guarded = {ev.KMSG_PATH, ev.BOOT_ID_PATH}
    real_os_open, real_open = os.open, builtins.open

    def refuse(what: str, path: object) -> None:
        hits.append(f"{what} {path}")
        raise PermissionError(errno.EACCES, "refused by the test guard", str(path))

    def os_open(path: Any, flags: int, *args: Any, **kwargs: Any) -> int:
        if str(path) in guarded:
            refuse("os.open", path)
        return real_os_open(path, flags, *args, **kwargs)

    def open_(file: Any, *args: Any, **kwargs: Any) -> Any:
        if isinstance(file, (str, Path)) and str(file) in guarded:
            refuse("open", file)
        return real_open(file, *args, **kwargs)

    class NoPopen:
        def __init__(self, args: Any, *a: Any, **k: Any) -> None:
            hits.append(f"Popen {args!r}")
            raise OSError("process starts are refused by the test guard")

    monkeypatch.setattr(os, "open", os_open)
    monkeypatch.setattr(builtins, "open", open_)
    monkeypatch.setattr(io, "open", open_)
    monkeypatch.setattr(subprocess, "Popen", NoPopen)
    yield hits
    assert not hits, f"a real evidence source was opened: {hits}"


@pytest.fixture
def home(tmp_path: Path) -> Path:
    return tmp_path / "home"


@pytest.fixture
def logs(home: Path) -> Path:
    return home / "logs"


@pytest.fixture
def meminfo(tmp_path: Path) -> Path:
    p = tmp_path / "meminfo"
    p.write_text("MemTotal:       32000000 kB\nMemAvailable:   18750000 kB\n"
                 "SwapTotal:       8388608 kB\nSwapFree:        8388608 kB\n")
    return p


def _day(ts: float) -> str:
    return datetime.fromtimestamp(ts, UTC).strftime("%Y%m%d")


def _until(predicate: Callable[[], bool], timeout: float = 10.0) -> None:
    deadline = time.monotonic() + timeout
    while not predicate():
        if time.monotonic() > deadline:
            raise AssertionError("timed out waiting")
        time.sleep(0.02)


def _messages(logs: Path) -> list[str]:
    return [line.split(" ", 4)[4] for line in ev.read_kernel_log(logs)]


def _sample(used: int) -> gpu.WinRecord:
    return gpu.WinRecord(used_mb=used, total_mb=32607, util_pct=87, mem_util_pct=41, temp_c=61,
                         power_w=312.5, sm_mhz=2602, mem_mhz=13801,
                         event_reasons="0x0000000000000000", pstate="P1")


class ScriptedStream:
    """A ``GpuStream`` on the manual clock: a sample every ``every`` s; after ``end_after``
    samples it ends as a stream whose process exited does."""

    def __init__(self, clock: ManualClock, *, every: float = 3.0, end_after: int | None = None,
                 event_field: str = gpu.EVENT_REASONS_FIELD) -> None:
        self.clock, self.every, self.end_after = clock, every, end_after
        self.event_field = event_field
        self.next_at = clock.monotonic()
        self.count = 0
        self.closed = False
        self._ended = False

    @property
    def ended(self) -> bool:
        return self._ended or self.closed

    def get(self, timeout: float | None = None) -> gpu.WinRecord | Unreadable | None:
        if self.ended:
            return Unreadable("the stream has ended")
        if self.end_after is not None and self.count >= self.end_after:
            self._ended = True
            return Unreadable("nvidia-smi.exe stream ended (exit code 1)")
        wait = self.next_at - self.clock.monotonic()
        if timeout is not None and wait > timeout:
            self.clock.sleep(timeout)
            return None
        self.clock.sleep(max(0.0, wait))
        self.next_at += self.every
        self.count += 1
        return _sample(1000 + self.count)

    def close(self) -> None:
        self.closed = True


class StubWindows:
    """``WindowsGpu``: ``open_stream`` hands out the scripted streams (or failures) in turn."""

    def __init__(self, clock: ManualClock, items: list[Any]) -> None:
        self.clock, self.items = clock, list(items)
        self.opens: list[float] = []

    def open_stream(self, interval_ms: int = 3000) -> Any:
        self.opens.append(self.clock.monotonic())
        return self.items.pop(0) if self.items else Unreadable("nvidia-smi.exe is not available")

    def sample(self) -> Any:
        raise AssertionError("the record uses the stream")

    def compute_apps(self) -> Any:
        raise AssertionError("the record uses the stream")

    def versions(self) -> gpu.WindowsVersions:
        return gpu.WindowsVersions(name="NVIDIA GeForce RTX 5090", driver_version="610.62",
                                   vbios_version="98.02.2E.00.01")


class StubDevice:
    def __init__(self, used: int = 14540, fail: str | None = None) -> None:
        self.used, self.fail = used, fail

    def read(self) -> gpu.GpuMemory | Unreadable:
        if self.fail:
            return Unreadable(self.fail)
        return gpu.GpuMemory(total_mb=32607, used_mb=self.used, free_mb=32607 - self.used)

    def versions(self) -> gpu.WslVersions:
        return gpu.WslVersions(smi_version="610.62", driver_version="610.62", cuda_version="13.1")


class StubKernel:
    """A ``KernelLog`` handing out the given records once, under a chosen boot id."""

    def __init__(self, boot: str, records: list[ev.KmsgRecord]) -> None:
        self.boot, self.records = boot, list(records)

    def open(self) -> str | None:
        return None

    def boot_id(self) -> str:
        return self.boot

    def read(self) -> list[ev.KmsgRecord]:
        out, self.records = self.records, []
        return out

    def wait(self, timeout: float) -> bool:
        return False

    def close(self) -> None:
        pass


# --- the kernel log (§10.10.1) ------------------------------------------------------------------

def test_parse_kmsg_record() -> None:
    raw = ("4,1234,5678901234,-,caller=T42;NVRM: Xid (PCI:0000:01:00): 79; GPU has fallen off\n"
           " SUBSYSTEM=pci\n DEVICE=+pci:0000:01:00.0\n")
    assert ev.parse_kmsg(raw) == ev.KmsgRecord(
        4, 1234, 5678901234, "NVRM: Xid (PCI:0000:01:00): 79; GPU has fallen off")
    for bad in ("", "NVRM: Xid 79", "4,x,1,-;m", "4,1,2;m"):
        with pytest.raises(ValueError):
            ev.parse_kmsg(bad)


def test_kernel_lines_go_to_the_daily_file_with_the_state(home: Path, logs: Path) -> None:
    clock = ManualClock()
    fd.write_device(home, kmsg=["dxgkrnl: loaded", "6,7,2500000,-;NVRM: loading", "two\nlines"])
    kl = ev.KernelLogger(logs, ev.ScriptedKernelLog(home, clock=clock), clock=clock)
    assert kl.open() == "available"
    assert kl.pump() == 3
    at = ev.instant(T0)
    assert (logs / f"kernel-{_day(T0)}.log").read_text(encoding="utf-8").splitlines() == [
        f"{at} 1000.000000 0 6 dxgkrnl: loaded",
        f"{at} 2.500000 7 6 NVRM: loading",
        f"{at} 1000.000000 2 6 two\\x0alines"]
    assert json.loads((logs / ev.KERNEL_STATE).read_text()) == {
        "schema": 1, "boot_id": ev.FAKE_BOOT_ID, "seq": 2}


def test_kernel_log_follows_new_lines(home: Path, logs: Path) -> None:
    clock = ManualClock()
    fd.write_device(home, kmsg=["a"])
    kl = ev.KernelLogger(logs, ev.ScriptedKernelLog(home, clock=clock), clock=clock)
    kl.open()
    assert kl.pump() == 1 and kl.pump() == 0
    fd.write_device(home, kmsg=["a", "b", "c"])
    clock.sleep(2.0)
    assert kl.pump() == 2
    assert _messages(logs) == ["a", "b", "c"]


def test_kernel_rate_cap_writes_the_first_100_of_a_second_then_a_count(home: Path,
                                                                        logs: Path) -> None:
    clock = ManualClock()
    fd.write_device(home, kmsg=[f"flood {i}" for i in range(250)])
    kl = ev.KernelLogger(logs, ev.ScriptedKernelLog(home, clock=clock), clock=clock)
    kl.open()
    assert kl.pump() == 250
    assert _messages(logs) == [f"flood {i}" for i in range(100)]
    clock.sleep(0.5)
    assert kl.pump() == 0 and len(ev.read_kernel_log(logs)) == 100   # the second may go on
    clock.sleep(0.6)
    assert kl.pump() == 0   # a second without records: the flood is over
    assert ev.read_kernel_log(logs)[-1] == f"{ev.instant(clock.time())} - - - … 150 lines suppressed"
    assert (kl.lines_written, kl.lines_suppressed) == (100, 150)
    fd.write_device(home, kmsg=[f"flood {i}" for i in range(250)] + ["calm"])
    assert kl.pump() == 1 and _messages(logs)[-1] == "calm"


def test_kernel_rate_cap_counts_seconds_of_kernel_time(home: Path, logs: Path) -> None:
    clock = ManualClock()
    lines = [f"4,{i},{5_000_000 + i * 1000},-;burst {i}" for i in range(120)]
    lines += [f"4,{120 + i},{6_000_000 + i * 1000},-;next {i}" for i in range(30)]
    lines += [f"6,{150 + i},{(7 + i // 100) * 1_000_000 + i},-;backlog {i}" for i in range(300)]
    fd.write_device(home, kmsg=lines)
    kl = ev.KernelLogger(logs, ev.ScriptedKernelLog(home, clock=clock), clock=clock)
    kl.open()
    assert kl.pump() == 450
    out = _messages(logs)
    assert out[99] == "burst 99" and out[100] == "… 20 lines suppressed" and out[101] == "next 0"
    assert out[131:] == [f"backlog {i}" for i in range(300)]   # 100 a second is not over the cap
    assert (kl.lines_written, kl.lines_suppressed) == (430, 20)


def test_restarted_logger_skips_records_already_written(home: Path, logs: Path) -> None:
    clock = ManualClock()
    fd.write_device(home, kmsg=["a", "b"])
    first = ev.KernelLogger(logs, ev.ScriptedKernelLog(home, clock=clock), clock=clock)
    first.open()
    first.pump()
    first.stop()
    fd.write_device(home, kmsg=["a", "b", "c"])
    second = ev.KernelLogger(logs, ev.ScriptedKernelLog(home, clock=clock), clock=clock)
    second.open()
    assert second.pump() == 3
    assert _messages(logs) == ["a", "b", "c"]


def test_a_new_boot_is_written_from_its_oldest_record(logs: Path) -> None:
    clock = ManualClock()
    recs = [ev.KmsgRecord(6, s, 1_000_000 * s, f"m{s}") for s in range(3)]
    for boot, records in (("boot-a", recs), ("boot-a", recs + [ev.KmsgRecord(6, 3, 3_000_000, "m3")]),
                          ("boot-b", recs[:2]), ("", recs[:1]), ("", recs[:1])):
        kl = ev.KernelLogger(logs, StubKernel(boot, records), clock=clock)
        kl.open()
        kl.pump()
    # the same boot skips what was written; another boot, or an unknown one, skips nothing
    assert _messages(logs) == ["m0", "m1", "m2", "m3", "m0", "m1", "m0", "m0"]


def test_unreadable_kernel_log_is_unavailable_with_one_notice(home: Path, logs: Path) -> None:
    fd.write_device(home, kmsg=["x"], kernel_log_readable=False)
    notices: list[tuple[str, str, str]] = []
    kl = ev.KernelLogger(logs, ev.ScriptedKernelLog(home), notify=lambda *n: notices.append(n))
    status = kl.start()
    assert status.startswith("unavailable: ") and "kernel_log_readable" in status
    assert kl.pump() == 0
    kl.stop()
    assert kl.status == status
    assert [n[:2] for n in notices] == [("kernel_log_unavailable", "info")]
    assert not any(t.name == ev.KERNEL_THREAD for t in threading.enumerate())
    assert not logs.exists() or not list(logs.glob("kernel-*.log"))


def test_kernel_thread_follows_the_scripted_log(home: Path, logs: Path) -> None:
    fd.write_device(home, kmsg=["one"])
    kl = ev.KernelLogger(logs, ev.ScriptedKernelLog(home))
    assert kl.start() == "available"
    try:
        assert any(t.name == ev.KERNEL_THREAD for t in threading.enumerate())
        _until(lambda: _messages(logs) == ["one"])
        fd.write_device(home, kmsg=["one", "two"])
        _until(lambda: _messages(logs) == ["one", "two"])
    finally:
        kl.stop()
    assert not any(t.name == ev.KERNEL_THREAD and t.is_alive() for t in threading.enumerate())


def test_devkmsg_reads_one_record_per_read(tmp_path: Path) -> None:
    ours, theirs = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
    opened: list[tuple[str, int]] = []

    def opener(path: str, flags: int) -> int:
        opened.append((path, flags))
        fd_ = os.dup(theirs.fileno())
        os.set_blocking(fd_, False)
        return fd_

    boot = tmp_path / "boot_id"
    boot.write_text("1a2b-3c\n")
    src = ev.DevKmsg("/test/kmsg", boot_id_path=str(boot), opener=opener)
    try:
        assert src.open() is None
        assert opened == [("/test/kmsg", os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC)]
        assert src.boot_id() == "1a2b-3c"
        assert src.wait(0.01) is False and src.read() == []
        ours.send(b"6,1,100,-;first\n")
        ours.send(b"3,2,2000000,-;NVRM: Xid 79\n SUBSYSTEM=pci\n")
        ours.send(b"not a record")
        assert src.wait(2.0) is True
        assert src.read() == [ev.KmsgRecord(6, 1, 100, "first"),
                              ev.KmsgRecord(3, 2, 2_000_000, "NVRM: Xid 79")]
        assert src.read() == []
    finally:
        src.close()
        ours.close()
        theirs.close()


def test_devkmsg_open_failure_makes_the_log_unavailable(logs: Path) -> None:
    def opener(path: str, flags: int) -> int:
        raise PermissionError(errno.EACCES, "Permission denied", path)

    notices: list[tuple[str, str, str]] = []
    kl = ev.KernelLogger(logs, ev.DevKmsg(opener=opener), notify=lambda *n: notices.append(n))
    assert kl.start() == "unavailable: cannot open /dev/kmsg: Permission denied"
    kl.stop()
    assert len(notices) == 1 and "Permission denied" in notices[0][2]


def test_devkmsg_skips_records_overwritten_before_they_were_read(
        monkeypatch: pytest.MonkeyPatch) -> None:
    script: list[Any] = [b"6,1,1,-;a\n", OSError(errno.EPIPE, "Broken pipe"), b"6,9,2,-;b\n",
                         BlockingIOError()]

    def read(fd_: int, n: int) -> bytes:
        item = script.pop(0)
        if isinstance(item, BaseException):
            raise item
        return item

    r, w = os.pipe()
    src = ev.DevKmsg(opener=lambda path, flags: r)
    try:
        assert src.open() is None
        with monkeypatch.context() as m:
            m.setattr(os, "read", read)
            got = src.read()
        assert [(x.seq, x.message) for x in got] == [(1, "a"), (9, "b")]
        assert src.overwritten == 1
    finally:
        src.close()
        os.close(w)


def test_the_guard_catches_a_real_kmsg_open(real_sources: list[str]) -> None:
    reason = ev.DevKmsg().open()
    assert reason is not None and reason.startswith("cannot open /dev/kmsg")
    assert real_sources == ["os.open /dev/kmsg"]
    real_sources.clear()


# --- the rolling record (§10.10.2) --------------------------------------------------------------

def test_read_meminfo(meminfo: Path, tmp_path: Path) -> None:
    assert ev.read_meminfo(meminfo) == {"mem_available_mb": 18310, "swap_total_mb": 8192,
                                        "swap_free_mb": 8192}
    assert ev.read_meminfo(tmp_path / "missing") == {
        "mem_available_mb": None, "swap_total_mb": None, "swap_free_mb": None}


def test_a_record_every_3_s_from_the_stream(logs: Path, meminfo: Path) -> None:
    assert (ev.RECORD_INTERVAL_S, ev.RECORD_KEEP_S, ev.RECORD_FILES) == (3.0, 3600.0, 24)
    clock = ManualClock()
    lease_state = {"held": True, "holder": {"app": "voxpop", "pid": 4242, "host": "chatterbox",
                                            "purpose": "tts.generate"}, "waiters": []}
    ours = {"section": {"host": "chatterbox", "command": "tts.generate",
                        "req_id": "w_3f9a0c2b7d14e865:1", "since": ev.instant(T0)},
            "hosts": [{"host": "chatterbox", "pid": 4321, "vram_mb": 4000, "rss_mb": 5200}]}
    windows = StubWindows(clock, [ScriptedStream(clock)])
    rec = ev.RollingRecord(logs, windows, StubDevice(), clock=clock, meminfo_path=meminfo,
                           lease_status=lambda: lease_state, voxpop_status=lambda: ours)
    out = [rec.step() for _ in range(4)]
    assert [r["at"] for r in out if r] == [ev.instant(T0 + 3 * k) for k in (1, 2, 3, 4)]
    assert [r["win"]["used_mb"] for r in out if r] == [1002, 1003, 1004, 1005]
    first = out[0]
    assert first == {"at": ev.instant(T0 + 3),
                     "win": {**_sample(1002), "event_field": "clocks_event_reasons.active"},
                     "wsl": {"mem_available_mb": 18310, "swap_total_mb": 8192,
                             "swap_free_mb": 8192},
                     "lease": lease_state, "voxpop": ours}
    hour = datetime.fromtimestamp(T0, UTC).strftime("%Y%m%d-%H")
    written = (logs / f"gpu-record-{hour}.jsonl").read_text(encoding="utf-8").splitlines()
    assert [json.loads(line) for line in written] == out
    assert rec.recent() == out and windows.opens == [1000.0]


def test_stream_restart_backs_off_from_5_s_doubling_to_5_minutes(logs: Path,
                                                                 meminfo: Path) -> None:
    clock = ManualClock()
    windows = StubWindows(clock, [])   # never starts
    rec = ev.RollingRecord(logs, windows, StubDevice(used=14540), clock=clock, interval_s=30,
                           meminfo_path=meminfo)
    while clock.monotonic() < 2300:
        rec.step()
    gaps = [b - a for a, b in zip(windows.opens, windows.opens[1:])]
    assert gaps == [5, 10, 20, 40, 80, 160, 300, 300, 300]
    last = rec.recent()[-1]
    assert last["win"] is None and last["win_error"] == "nvidia-smi.exe is not available"
    assert last["wsl"]["device_used_mb"] == 14540 and "device_error" not in last["wsl"]


def test_an_ended_stream_restarts_and_a_sample_resets_the_back_off(logs: Path,
                                                                   meminfo: Path) -> None:
    clock = ManualClock()
    windows = StubWindows(clock, [ScriptedStream(clock, end_after=2), Unreadable("busy"),
                                  ScriptedStream(clock, end_after=1,
                                                 event_field=gpu.THROTTLE_REASONS_FIELD)])
    rec = ev.RollingRecord(logs, windows, StubDevice(used=14540), clock=clock,
                           meminfo_path=meminfo)
    by_time: dict[float, dict[str, Any]] = {}
    while clock.monotonic() < 1030:
        r = rec.step()
        assert r is not None
        by_time[clock.monotonic()] = r
    # 1003: ended, back in 5 s; 1008: can't start, back in 10 s; 1018: a sample, then ended:
    # the sample reset the back-off, so back in 5 s
    assert windows.opens == [1000.0, 1008.0, 1018.0, 1023.0]
    assert (rec.stream_opens, rec.stream_starts) == (4, 2)
    assert by_time[1006.0]["win"]["used_mb"] == 1002   # still fresh (under two intervals old)
    stale = by_time[1012.0]
    assert stale["win"] is None and stale["win_error"] == "busy"
    assert stale["wsl"]["device_used_mb"] == 14540
    assert by_time[1021.0]["win"]["event_field"] == gpu.THROTTLE_REASONS_FIELD
    assert by_time[1027.0]["win"] is None


def test_memory_keeps_60_minutes_and_disk_the_newest_24_hourly_files(logs: Path,
                                                                     meminfo: Path) -> None:
    clock = ManualClock()
    rec = ev.RollingRecord(logs, StubWindows(clock, []), StubDevice(), clock=clock,
                           interval_s=600, meminfo_path=meminfo)
    for _ in range(26 * 6):   # 26 hours, a record every 10 minutes
        rec.step()
    names = [p.name for p in rec.record_files()]
    expected = [f"gpu-record-{datetime.fromtimestamp(T0 + 3600 * h, UTC):%Y%m%d-%H}.jsonl"
                for h in range(3, 27)]
    assert names == expected
    recent = rec.recent()
    assert len(recent) == 7   # ages 0 to 60 minutes
    assert recent[0]["at"] == ev.instant(T0 + 26 * 3600 - 3600)
    assert len(rec.recent(1800)) == 4


def test_a_restarted_record_reloads_the_last_hour_from_disk(logs: Path, meminfo: Path) -> None:
    clock = ManualClock()
    first = ev.RollingRecord(logs, StubWindows(clock, []), StubDevice(), clock=clock,
                             interval_s=600, meminfo_path=meminfo)
    for _ in range(12):
        first.step()
    second = ev.RollingRecord(logs, StubWindows(clock, []), StubDevice(), clock=clock,
                              interval_s=600, meminfo_path=meminfo)
    assert second.load_recent() == 7
    assert second.recent() == first.recent()


def test_a_failing_fake_device_gives_null_win_and_the_device_error(home: Path, logs: Path,
                                                                   meminfo: Path) -> None:
    fd.write_device(home, smi_fail=True)
    readings = gpu.fake_readings(home, env={})
    rec = ev.RollingRecord(logs, readings.windows, readings.device, clock=ManualClock(),
                           meminfo_path=meminfo)
    r = rec.step()
    assert r is not None and r["win"] is None and "smi_fail" in r["win_error"]
    assert r["wsl"]["device_used_mb"] is None and "smi_fail" in r["wsl"]["device_error"]


def test_a_broken_status_provider_is_recorded_not_fatal(logs: Path, meminfo: Path) -> None:
    clock = ManualClock()

    def broken() -> Any:
        raise RuntimeError("no lease directory")

    rec = ev.RollingRecord(logs, StubWindows(clock, []), StubDevice(), clock=clock,
                           meminfo_path=meminfo, lease_status=broken)
    r = rec.step()
    assert r is not None and r["lease"] is None
    assert r["lease_error"] == "RuntimeError: no lease directory"


def test_record_ticks_log_foreign_sections(logs: Path, meminfo: Path) -> None:
    clock = ManualClock()
    lease_log = ev.LeaseLog(logs, clock=clock)
    state: dict[str, Any] = {"holder": None}
    rec = ev.RollingRecord(logs, StubWindows(clock, []), StubDevice(), clock=clock,
                           meminfo_path=meminfo, lease_log=lease_log,
                           lease_status=lambda: {"held": state["holder"] is not None,
                                                 "holder": state["holder"], "waiters": []})
    rec.step()
    state["holder"] = {"app": SISTER, "pid": 5123, "host": "worker", "purpose": "generate",
                       "since": ev.instant(clock.time() + 1)}
    rec.step()
    rec.step()
    state["holder"] = None
    rec.step()
    (line,) = lease_log.recent()
    assert line == {"at": ev.instant(T0 + 12), "app": SISTER, "pid": 5123, "host": "worker",
                    "purpose": "generate", "held_s": 5.0}


# --- the lease log (§10.10.4) -------------------------------------------------------------------

def test_lease_section_line_has_the_spec_fields(logs: Path) -> None:
    clock = ManualClock()
    ll = ev.LeaseLog(logs, clock=clock)
    common: dict[str, Any] = dict(host="chatterbox", purpose="tts.generate",
                                  req_id="w_3f9a0c2b7d14e865:1", wait_s=12.4004, hold_s=4.2104)
    line = ll.section(**common, work_item_id="w_3f9a0c2b7d14e865", yield_s=0.0,
                      foreign_holders=[{"app": SISTER, "pid": 5123, "purpose": "generate",
                                        "seen_s": 12.40001}],
                      guard="clear", admission={"free_mb": 18067, "need_mb": 1024},
                      outcome="released")
    assert list(line) == ["at", "app", "host", "purpose", "req_id", "work_item_id", "wait_s",
                          "hold_s", "yield_s", "foreign_holders", "guard", "proceeded_unproven",
                          "admission", "settle", "outcome"]
    assert line["at"] == ev.instant(T0) and line["app"] == "voxpop"
    assert (line["wait_s"], line["hold_s"], line["yield_s"]) == (12.4, 4.21, 0.0)
    assert line["foreign_holders"] == [{"app": SISTER, "pid": 5123, "purpose": "generate",
                                        "seen_s": 12.4}]
    assert line["proceeded_unproven"] == [] and line["settle"] is None
    written = (logs / f"lease-{_day(T0)}.jsonl").read_text(encoding="utf-8").splitlines()
    assert [json.loads(x) for x in written] == [line]
    teardown = ll.section(**common, guard="skipped", outcome="released",
                          settle={"result": "settled", "released_mb": 3900})
    assert teardown["settle"] == {"result": "settled", "released_mb": 3900}
    for guard in ev.LEASE_GUARDS:
        ll.section(**common, guard=guard, outcome="released")
    for outcome in ev.LEASE_OUTCOMES:
        ll.section(**common, guard="clear", outcome=outcome)
    with pytest.raises(ValueError):
        ll.section(**common, guard="maybe", outcome="released")
    with pytest.raises(ValueError):
        ll.section(**common, guard="clear", outcome="done")
    assert len(ll.recent()) == 2 + len(ev.LEASE_GUARDS) + len(ev.LEASE_OUTCOMES)


def test_foreign_sections_are_logged_when_they_end(logs: Path) -> None:
    clock = ManualClock()
    ll = ev.LeaseLog(logs, clock=clock)
    noted = {"app": SISTER, "pid": 5123, "host": "worker", "purpose": "generate",
             "since": ev.instant(T0 + 1)}
    assert ll.observe_holder(None) is None
    clock.sleep(3)
    assert ll.observe_holder(noted) is None
    clock.sleep(3)
    assert ll.observe_holder(dict(noted)) is None
    clock.sleep(3)
    ours = {"app": "voxpop", "pid": 1, "host": "chatterbox", "purpose": "tts.generate",
            "since": ev.instant(clock.time())}
    assert ll.observe_holder(ours) == {"at": ev.instant(T0 + 9), "app": SISTER, "pid": 5123,
                                       "host": "worker", "purpose": "generate", "held_s": 5.0}
    # a holder known only from /proc (no note): first seen to last seen
    unknown = {"app": "unknown", "pid": 777, "host": None, "purpose": None, "since": None}
    clock.sleep(3)
    assert ll.observe_holder(unknown) is None
    clock.sleep(3)
    assert ll.observe_holder(unknown) is None
    clock.sleep(3)
    line = ll.observe_holder({**noted, "pid": 5124, "since": ev.instant(clock.time())})
    assert line is not None and (line["app"], line["pid"], line["held_s"]) == ("unknown", 777, 3.0)
    assert ll.observe_holder(None) is not None   # the next foreign section ended too
    assert len(ll.recent()) == 3


def test_long_wait_notices(logs: Path) -> None:
    notices: list[tuple[str, str, str]] = []
    ll = ev.LeaseLog(logs, clock=ManualClock(), notify=lambda *n: notices.append(n))
    holder = {"app": SISTER, "purpose": "generate"}
    assert not ll.check_wait("r1", interactive=True, waited_s=60.0)
    assert ll.check_wait("r1", interactive=True, waited_s=61.0, holder=holder)
    assert not ll.check_wait("r1", interactive=True, waited_s=600.0)
    p = "w_0123456789abcdef:1"
    assert not ll.check_wait(p, interactive=False, waited_s=900.0)
    assert ll.check_wait(p, interactive=False, waited_s=900.5)
    assert not ll.check_wait(p, interactive=False, waited_s=1800.0)
    assert ll.check_wait(p, interactive=False, waited_s=1800.5)
    assert ll.check_wait(p, interactive=False, waited_s=4000.0)   # past 45 min: one, not two
    assert not ll.check_wait(p, interactive=False, waited_s=4400.0)
    ll.end_wait(p)
    assert ll.check_wait(p, interactive=False, waited_s=901.0)   # a new wait starts over
    assert [n[:2] for n in notices] == [("lease_wait_long", "info")] * 5
    assert notices[0][2] == (f"An interactive request has waited 61 seconds for the GPU. "
                             f"{SISTER} holds it (generate).")
    assert notices[1][2] == "A production request has waited 15 minutes for the GPU."


def test_lease_log_recent_reads_across_midnight(logs: Path) -> None:
    clock = ManualClock(wall=datetime(2026, 12, 9, 23, 30, tzinfo=UTC).timestamp())
    ll = ev.LeaseLog(logs, clock=clock)
    for app in ("a", "b", "c"):
        ll.foreign_section(app=app, pid=1, host=None, purpose=None, held_s=1.0)
        clock.sleep(1200)
    assert sorted(p.name for p in logs.iterdir()) == ["lease-20261209.jsonl",
                                                      "lease-20261210.jsonl"]
    # now 00:30: the last hour starts at 23:30 and spans both days' files
    assert [x["app"] for x in ll.recent()] == ["a", "b", "c"]
    assert [x["app"] for x in ll.recent(1800)] == ["c"]


# --- Windows events (§10.10.3) ------------------------------------------------------------------

def test_windows_events_script_has_the_spec_query() -> None:
    start = datetime(2026, 12, 8, 18, 5, tzinfo=UTC)
    script = ev.windows_events_script(start, start + timedelta(minutes=15))
    assert "Get-WinEvent -FilterHashtable $filter -ErrorAction Stop" in script
    assert ("@{LogName='System','Application'; StartTime=$start; EndTime=$end; Level=1,2,3}"
            in script)
    assert "Parse('2026-12-08T18:05:00.000Z', $inv)" in script
    assert "Parse('2026-12-08T18:20:00.000Z', $inv)" in script
    assert ("-match 'nvlddmkm|Display|DxgKrnl|dxgkrnl|WHEA|Kernel-Power|Windows Error Reporting|"
            "LiveKernelEvent|Hyper-V|Lxss|WSL'") in script
    assert "Select-Object -First 501" in script and "NoMatchingEventsFound" in script
    assert script.endswith("ConvertTo-Json -InputObject $keep -Depth 3 -Compress")


def test_collect_windows_events_filters_caps_and_writes(tmp_path: Path) -> None:
    providers = ["nvlddmkm", "Microsoft-Windows-Kernel-Power", "Service Control Manager",
                 "Microsoft-Windows-WHEA-Logger", "Application Error", "Windows Error Reporting"]
    seen: list[tuple[datetime, datetime]] = []

    class Source:
        def query(self, start: datetime, end: datetime) -> list[dict[str, Any]]:
            seen.append((start, end))
            events: list[dict[str, Any]] = [
                {"at": "2026-12-08T18:10:00.000Z", "log": "System", "provider": providers[i % 6],
                 "id": i, "level": 2, "message": "m" * 5000, "extra": True} for i in range(900)]
            return events + [{"id": -1}]

    detected = datetime(2026, 12, 8, 18, 15, tzinfo=UTC)
    status = ev.collect_windows_events(Source(), tmp_path, detected_at=ev.instant(
        detected.timestamp()), now=detected + timedelta(minutes=5))
    assert status == "collected"
    assert seen == [(detected - timedelta(minutes=10), detected + timedelta(minutes=5))]
    doc = json.loads((tmp_path / ev.WINDOWS_EVENTS_FILE).read_text(encoding="utf-8"))
    assert doc["result"] == "collected" and doc["truncated"] is True
    assert (doc["start"], doc["end"]) == ("2026-12-08T18:05:00.000Z", "2026-12-08T18:20:00.000Z")
    assert len(doc["events"]) == 500
    assert {e["provider"] for e in doc["events"]} == {
        "nvlddmkm", "Microsoft-Windows-Kernel-Power", "Microsoft-Windows-WHEA-Logger",
        "Windows Error Reporting"}
    first = doc["events"][0]
    assert set(first) == {"at", "log", "provider", "id", "level", "message"}
    assert len(first["message"]) == ev.WINDOWS_EVENT_MESSAGE_MAX + 1


def test_a_windows_events_failure_is_recorded(tmp_path: Path) -> None:
    class Failing:
        def query(self, start: datetime, end: datetime) -> Unreadable:
            return Unreadable("Get-WinEvent failed: powershell.exe timed out")

    class Raising:
        def query(self, start: datetime, end: datetime) -> Any:
            raise RuntimeError("boom")

    assert (ev.collect_windows_events(Failing(), tmp_path, detected_at=T0)
            == "failed: Get-WinEvent failed: powershell.exe timed out")
    doc = json.loads((tmp_path / ev.WINDOWS_EVENTS_FILE).read_text(encoding="utf-8"))
    assert doc["result"].startswith("failed: ") and doc["events"] == []
    assert ev.collect_windows_events(Raising(), tmp_path, detected_at=T0) == \
        "failed: RuntimeError: boom"


def test_powershell_events_parse_output_and_failures() -> None:
    outputs = ['[{"at":"2026-12-08T18:10:00.000Z","log":"System","provider":"nvlddmkm",'
               '"id":153,"level":2,"message":"x"}]', '{"provider":"WHEA-Logger","id":1}', "",
               "[]", "not json", "42"]
    calls: list[tuple[str, float]] = []

    def run(script: str, timeout: float) -> str:
        calls.append((script, timeout))
        return outputs.pop(0)

    src = ev.PowerShellWindowsEvents(run=run)
    start = datetime(2026, 12, 8, 18, 5, tzinfo=UTC)
    end = start + timedelta(minutes=15)
    assert src.query(start, end) == [{"at": "2026-12-08T18:10:00.000Z", "log": "System",
                                      "provider": "nvlddmkm", "id": 153, "level": 2,
                                      "message": "x"}]
    assert src.query(start, end) == [{"provider": "WHEA-Logger", "id": 1}]
    assert src.query(start, end) == [] and src.query(start, end) == []
    assert isinstance(src.query(start, end), Unreadable)
    assert isinstance(src.query(start, end), Unreadable)
    assert calls[0] == (ev.windows_events_script(start, end), ev.WINDOWS_EVENTS_TIMEOUT_S)

    def failing(script: str, timeout: float) -> str:
        raise interop.InteropError("powershell.exe failed (exit code 1): Access is denied")

    result = ev.PowerShellWindowsEvents(run=failing).query(start, end)
    assert isinstance(result, Unreadable) and "Access is denied" in result.reason


def test_scripted_windows_events(home: Path, tmp_path: Path) -> None:
    fd.write_device(home, windows_events=[
        {"provider": "nvlddmkm", "id": 153, "level": 2, "message": "Display driver stopped"},
        {"provider": "Application Error", "id": 1000, "level": 2}])
    status = ev.collect_windows_events(ev.ScriptedWindowsEvents(home), tmp_path, detected_at=T0,
                                       now=T0 + 60)
    doc = json.loads((tmp_path / ev.WINDOWS_EVENTS_FILE).read_text(encoding="utf-8"))
    assert status == "collected" and [e["id"] for e in doc["events"]] == [153]


# --- the version record (§10.10.5) --------------------------------------------------------------

def test_version_record_in_fake_mode_is_all_fake(home: Path) -> None:
    rec = ev.version_record(gpu.fake_readings(home, env={}), fake=True,
                            envs={"chatterbox": {}, "nq": {"torch": "2.9.1"}})
    check_instant(rec["recorded_at"])
    assert rec["windows"] == {"gpu_name": "fake", "driver_version": "fake",
                              "vbios_version": "fake"}
    assert rec["wsl"] == {"driver_version": "fake", "cuda_version": "fake", "kernel": "fake"}
    fake_env = {"torch": "fake", "torch_cuda": "fake", "cudnn": "fake"}
    assert rec["envs"] == {"chatterbox": fake_env, "nq": fake_env}
    assert ev.version_changes(rec, rec) == []


def test_version_changes_and_the_notice() -> None:
    clock = ManualClock()
    readings = gpu.GpuReadings(device=StubDevice(), windows=StubWindows(clock, []), clock=clock)
    envs = {"chatterbox": {"torch": "2.9.1+cu128", "torch_cuda": "12.8", "cudnn": "91002"}}
    old = ev.version_record(readings, fake=False, envs=envs, sysmem_fallback="prefer_no_fallback")
    assert old == {"recorded_at": ev.instant(T0),
                   "windows": {"gpu_name": "NVIDIA GeForce RTX 5090", "driver_version": "610.62",
                               "vbios_version": "98.02.2E.00.01"},
                   "wsl": {"driver_version": "610.62", "cuda_version": "13.1",
                           "kernel": os.uname().release},
                   "envs": envs, "sysmem_fallback": "prefer_no_fallback"}
    assert ev.version_changes(None, old) == [] and ev.version_changes(old, old) == []
    new = json.loads(json.dumps(old))
    new["windows"]["driver_version"] = new["wsl"]["driver_version"] = "615.10"
    new["envs"]["chatterbox"]["torch_cuda"] = "13.0"
    new["envs"]["chatterbox"]["cudnn"] = "91100"   # cuDNN alone doesn't pause
    changes = ev.version_changes(old, new)
    assert changes == [{"what": "driver", "from": "610.62", "to": "615.10"},
                       {"what": "chatterbox.torch_cuda", "from": "12.8", "to": "13.0"}]
    assert ev.versions_notice(changes) == (
        "The NVIDIA driver changed from 610.62 to 615.10. The chatterbox environment's torch "
        "CUDA version changed from 12.8 to 13.0. Re-run the smoke tests in a GPU window, or "
        "continue without re-testing.")
    unreadable = json.loads(json.dumps(new))
    unreadable["windows"] = {"error": "nvidia-smi.exe timed out"}
    unreadable["wsl"] = {"error": "nvidia-smi failed", "kernel": "6.6.99-microsoft-standard-WSL2"}
    assert [c["what"] for c in ev.version_changes(old, unreadable)] == [
        "wsl_kernel", "chatterbox.torch_cuda"]   # an unreadable driver is not a change
    assert "The WSL kernel changed from" in ev.versions_notice(ev.version_changes(old, unreadable))


# --- wiring: fake mode opens nothing real (§10.11.1) ---------------------------------------------

def test_the_fake_trail_runs_on_scripted_sources_only(home: Path, tmp_path: Path,
                                                      real_sources: list[str]) -> None:
    fd.write_device(home, windows_used_mb=12000, windows_util_pct=55, kmsg=["dxgkrnl: hello"],
                    windows_events=[{"provider": "nvlddmkm", "id": 153, "level": 2}])
    trail = ev.evidence_for(home, fake=True, env={fd.ENV_TIME_SCALE: "0.01"},
                            lease_status=lambda: {"held": False, "holder": None, "waiters": []})
    assert isinstance(trail.kernel.source, ev.ScriptedKernelLog)
    assert isinstance(trail.windows_events, ev.ScriptedWindowsEvents)
    assert trail.record.lease_log is trail.lease_log
    assert trail.record.interval_s == pytest.approx(0.03)
    assert trail.record.keep_s == pytest.approx(36.0)
    assert trail.lease_log.production_wait_s == pytest.approx(9.0)
    assert trail.start() == "available"
    try:
        _until(lambda: len(trail.record.recent()) >= 3)
        _until(lambda: _messages(home / "logs") == ["dxgkrnl: hello"])
    finally:
        trail.stop()
    assert not any(t.name in (ev.KERNEL_THREAD, ev.RECORD_THREAD) and t.is_alive()
                   for t in threading.enumerate())
    wins = [r["win"] for r in trail.record.recent() if r["win"] is not None]
    assert wins and all((w["used_mb"], w["util_pct"], w["total_mb"]) == (12000, 55, 32607)
                        for w in wins)
    assert all(r["lease"] == {"held": False, "holder": None, "waiters": []}
               for r in trail.record.recent())
    assert list((home / "logs").glob("gpu-record-*.jsonl"))
    assert json.loads((home / "logs" / ev.KERNEL_STATE).read_text())["boot_id"] == "fake"
    trail.lease_log.section(host="chatterbox", purpose="tts.generate", req_id="w_1:1",
                            wait_s=0.1, hold_s=0.2, guard="clear", outcome="released")
    assert len(trail.lease_log.recent()) == 1
    assert trail.collect_windows_events(tmp_path, detected_at=time.time()) == "collected"
    assert trail.versions()["wsl"]["kernel"] == "fake"
    assert real_sources == []


def test_the_real_trail_builds_without_opening_anything(home: Path) -> None:
    trail = ev.evidence_for(home, fake=False)
    assert isinstance(trail.kernel.source, ev.DevKmsg)
    assert isinstance(trail.windows_events, ev.PowerShellWindowsEvents)
    assert isinstance(trail.readings.windows, gpu.InteropWindowsGpu)
    assert isinstance(trail.readings.device, gpu.WslDeviceMemory)
    assert trail.kernel.status == "not_started"
    assert trail.record.interval_s == 3.0 and trail.lease_log.interactive_wait_s == 60.0
    assert not (home / "logs").exists()
