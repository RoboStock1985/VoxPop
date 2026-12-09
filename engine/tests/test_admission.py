"""VRAM and RAM budgets and admission (SPEC §10.7.1-§10.7.6). Fakes only: no GPU, no tools."""
from __future__ import annotations

import os
from pathlib import Path

import pytest

from voxpop_engine import admission as adm
from voxpop_engine import fake_device as fd
from voxpop_engine import gpu, guard
from voxpop_engine.admission import (Admission, Headroom, IdleModel, MemoryWait, OomTracker,
                                     SpillWatch, WindowsMemory)
from voxpop_engine.gpu import GpuMemory, Unreadable


class ManualClock:
    def __init__(self, now: float = 1000.0) -> None:
        self.now = now

    def monotonic(self) -> float:
        return self.now

    def time(self) -> float:
        return 1_765_000_000.0 + self.now

    def sleep(self, seconds: float) -> None:
        self.now += seconds


class Card:
    """A scripted ``DeviceMemory`` that counts its reads. ``free_mb=None`` fails the reading."""

    def __init__(self, free_mb: int | None, total_mb: int = 32607,
                 reason: str = "nvidia-smi timed out after 5 s") -> None:
        self.free_mb, self.total_mb, self.reason, self.reads = free_mb, total_mb, reason, 0

    def read(self) -> GpuMemory | Unreadable:
        self.reads += 1
        if self.free_mb is None:
            return Unreadable(self.reason)
        return GpuMemory(total_mb=self.total_mb, used_mb=self.total_mb - self.free_mb,
                         free_mb=self.free_mb)

    def versions(self) -> Unreadable:
        return Unreadable("not used here")


class Ram:
    """A scripted ``SystemMemory`` that counts its reads. ``available_mb=None`` fails it."""

    def __init__(self, available_mb: int | None,
                 reason: str = "/proc/meminfo: No such file or directory") -> None:
        self.available_mb, self.reason, self.reads = available_mb, reason, 0

    def mem_available_mb(self) -> int | Unreadable:
        self.reads += 1
        return Unreadable(self.reason) if self.available_mb is None else self.available_mb


def _windows(clock: ManualClock, available: int | str | None) -> WindowsMemory:
    """A launcher report: a number is fresh, None means no report, "stale" is 31 s old."""
    win = WindowsMemory(clock)
    if available == "stale":
        win.report(16000, 65000)
        clock.now += 31
    elif available is not None:
        win.report(int(available), 65000)
    return win


# Load: need 9,000 + 3,072 VRAM = 12,072; RAM peak 6,000 + 4,096 = 10,096; Windows 2,048.
NEED, PEAK = 9000, 6000
LOAD_CASES = [
    # id, free, evictable, MemAvailable, Windows, admitted, message, Windows check
    ("everything exactly at the line", 12072, 0, 10096, 2048, True, "", "ok"),
    ("VRAM 1 MiB short", 12071, 0, 10096, 2048, False,
     "Waiting for GPU memory · 0.1 GB short", "ok"),
    ("evictions cover VRAM", 10000, 2072, 10096, 2048, True, "", "ok"),
    ("evictions 1 MiB short", 10000, 2071, 10096, 2048, False,
     "Waiting for GPU memory · 0.1 GB short", "ok"),
    ("VRAM 2 GB short", 10024, 0, 10096, 2048, False,
     "Waiting for GPU memory · 2.0 GB short", "ok"),
    ("RAM 1 MiB short", 12072, 0, 10095, 2048, False, "Waiting for memory · 0.1 GB short", "ok"),
    ("Windows 1 MiB short", 12072, 0, 10096, 2047, False,
     "Waiting for memory · 0.1 GB short", "short"),
    ("no launcher report: not blocking", 12072, 0, 10096, None, True, "", "not_measurable"),
    ("stale launcher report: not blocking", 12072, 0, 10096, "stale", True, "",
     "not_measurable"),
    ("GPU memory unreadable", None, 0, 10096, 2048, False,
     "Can't read GPU memory: nvidia-smi timed out after 5 s", "ok"),
    ("WSL memory unreadable", 12072, 0, None, 2048, False,
     "Can't read WSL memory: /proc/meminfo: No such file or directory", "ok"),
    ("VRAM and RAM short: VRAM named first", 12000, 0, 9000, 2048, False,
     "Waiting for GPU memory · 0.1 GB short", "ok"),
]


# --- §10.7.3: the acceptance tables ------------------------------------------------------------

@pytest.mark.parametrize("free, evictable, available, windows, admitted, message, win_state",
                         [c[1:] for c in LOAD_CASES], ids=[c[0] for c in LOAD_CASES])
def test_load_rule(free: int | None, evictable: int, available: int | None,
                   windows: int | str | None, admitted: bool, message: str,
                   win_state: str) -> None:
    clock = ManualClock()
    a = Admission(Card(free), system=Ram(available), windows=_windows(clock, windows),
                  clock=clock)
    d = a.check_load(need_mb=NEED, ram_peak_mb=PEAK, evictable_mb=evictable, own_mb=50000)
    assert (d.rule, d.admitted, d.message, d.windows) == ("load", admitted, message, win_state)
    assert d.need_mb == NEED
    if admitted:
        assert d.shortfalls == () and d.unreadable == () and d.detail == ""
    else:
        assert d.detail


def test_load_reports_every_shortfall_with_figures() -> None:
    clock = ManualClock()
    a = Admission(Card(12000), system=Ram(9000), windows=_windows(clock, 1000), clock=clock)
    d = a.check_load(need_mb=NEED, ram_peak_mb=PEAK, own_mb=50000)
    assert [s.resource for s in d.shortfalls] == ["vram", "ram", "windows"]
    vram, ram, win = d.shortfalls
    assert (vram.need_mb, vram.headroom_mb, vram.available_mb, vram.short_mb) == (9000, 3072,
                                                                                12000, 72)
    assert (ram.need_mb, ram.headroom_mb, ram.available_mb, ram.short_mb) == (6000, 4096, 9000,
                                                                            1096)
    assert (win.need_mb, win.headroom_mb, win.available_mb, win.short_mb) == (2048, 0, 1000, 1048)
    assert d.shortfall("ram") is ram and d.free_mb == 12000 and d.mem_available_mb == 9000
    assert d.windows == "short"


GEN_CASES = [
    ("exactly at the line", 4096, True, ""),
    ("1 MiB short", 4095, False, "Waiting for GPU memory · 0.1 GB short"),
    ("GPU memory unreadable", None, False,
     "Can't read GPU memory: nvidia-smi timed out after 5 s"),
]


@pytest.mark.parametrize("free, admitted, message", [c[1:] for c in GEN_CASES],
                         ids=[c[0] for c in GEN_CASES])
def test_generate_rule_is_vram_only(free: int | None, admitted: bool, message: str) -> None:
    clock = ManualClock()
    ram = Ram(0)   # no RAM at all and Windows short: a generation doesn't look
    a = Admission(Card(free), system=ram, windows=_windows(clock, 0), clock=clock)
    d = a.check_generate(gen_increment_mb=1024, own_mb=50000)
    assert (d.rule, d.admitted, d.message, d.windows) == ("generate", admitted, message,
                                                          "skipped")
    assert ram.reads == 0 and d.need_mb == 1024


CPU_CASES = [
    ("exactly at the line", 6144, 2048, True, ""),
    ("RAM 1 MiB short", 6143, 2048, False, "Waiting for memory · 0.1 GB short"),
    ("Windows 1 MiB short", 6144, 2047, False, "Waiting for memory · 0.1 GB short"),
    ("no launcher report: not blocking", 6144, None, True, ""),
    ("WSL memory unreadable", None, 2048, False,
     "Can't read WSL memory: /proc/meminfo: No such file or directory"),
]


@pytest.mark.parametrize("available, windows, admitted, message", [c[1:] for c in CPU_CASES],
                         ids=[c[0] for c in CPU_CASES])
def test_cpu_load_rule_never_reads_the_card(available: int | None, windows: int | None,
                                            admitted: bool, message: str) -> None:
    clock = ManualClock()
    card = Card(None)   # unreadable, and never read: the nq worker has no lease and no VRAM
    a = Admission(card, system=Ram(available), windows=_windows(clock, windows), clock=clock)
    d = a.check_cpu_load(ram_peak_mb=2048)
    assert (d.rule, d.admitted, d.message) == ("cpu_load", admitted, message)
    assert card.reads == 0 and d.free_mb is None and d.need_mb is None


def test_admission_over_the_fake_device(tmp_path: Path) -> None:
    home = tmp_path / "home"
    readings = gpu.fake_readings(home, env={})
    a = Admission.from_readings(readings, system=Ram(10096))
    fd.write_device(home, total_mb=32607, foreign_used_mb=32607 - 12072)
    assert a.check_load(need_mb=NEED, ram_peak_mb=PEAK).admitted
    fd.write_device(home, total_mb=32607, foreign_used_mb=32607 - 12071)
    d = a.check_load(need_mb=NEED, ram_peak_mb=PEAK)
    assert (d.admitted, d.message, d.free_mb) == (False, "Waiting for GPU memory · 0.1 GB short",
                                                  12071)
    assert d.windows == "not_measurable"   # tests have no launcher
    fd.write_device(home, smi_fail=True)
    d = a.check_generate()
    assert (d.admitted, d.message) == (
        False, "Can't read GPU memory: the fake device is scripted to fail (smi_fail)")


def test_own_reservation_on_the_fake_device_explains_the_shortfall(tmp_path: Path) -> None:
    home = tmp_path / "home"
    fd.write_device(home, total_mb=32607, foreign_used_mb=32607 - 12072)
    fd.write_reservation(home, 4000, pid=os.getpid())   # a live "host": this test process
    a = Admission.from_readings(gpu.fake_readings(home, env={}), system=Ram(10096))
    d = a.check_load(need_mb=NEED, ram_peak_mb=PEAK, own_mb=4000)
    assert d.free_mb == 8072 and d.shortfall("vram").short_mb == 4000
    assert not d.run_guard   # VoxPop's own 4,000 MiB explain it
    d = a.check_load(need_mb=NEED, ram_peak_mb=PEAK, own_mb=3999)
    assert d.run_guard and d.guard_trigger == guard.TRIGGER_SHORTFALL


def test_headroom_can_be_raised_never_lowered(caplog: pytest.LogCaptureFixture) -> None:
    clock = ManualClock()
    raised = Admission(Card(12072), system=Ram(10096), windows=_windows(clock, 4000),
                       clock=clock, headroom=Headroom(vram_mb=4096, ram_mb=5120))
    d = raised.check_load(need_mb=NEED, ram_peak_mb=PEAK, own_mb=50000)
    assert [(s.resource, s.short_mb) for s in d.shortfalls] == [("vram", 1024), ("ram", 1024)]
    assert d.message == "Waiting for GPU memory · 1.0 GB short"
    low = Headroom(vram_mb=1000, ram_mb=100)
    assert (low.vram_mb, low.ram_mb) == (3072, 4096)
    assert "below the minimum" in caplog.text
    assert Headroom.from_settings({}) == Headroom()
    assert Headroom.from_settings({"vram_headroom_mb": 5120}) == Headroom(vram_mb=5120)
    with pytest.raises(ValueError):
        Headroom(vram_mb=-1)


def test_refusal_details_in_plain_words() -> None:
    clock = ManualClock()
    a = Admission(Card(8704), system=Ram(10096), windows=_windows(clock, 4000), clock=clock)
    d = a.check_load(need_mb=NEED, ram_peak_mb=PEAK, engine="Chatterbox", own_mb=50000)
    assert d.detail == "Starting Chatterbox needs 8.8 GB with 3.0 GB kept spare, and 8.5 GB is free."
    d = a.check_load(need_mb=NEED, ram_peak_mb=PEAK, evictable_mb=1024, engine="Chatterbox",
                     own_mb=50000)
    assert d.detail == ("Starting Chatterbox needs 8.8 GB with 3.0 GB kept spare, and 8.5 GB is "
                        "free, plus 1.0 GB from the idle models it unloads.")
    d = Admission(Card(3000), clock=clock).check_generate(engine="VoxCPM2", own_mb=50000)
    assert d.detail == ("Generating with VoxCPM2 needs about 1.0 GB more with 3.0 GB kept "
                        "spare, and 2.9 GB is free.")
    d = Admission(Card(20000), system=Ram(8192), windows=_windows(clock, 4000),
                  clock=clock).check_load(need_mb=NEED, ram_peak_mb=PEAK, engine="Qwen3-TTS")
    assert d.detail == ("Starting Qwen3-TTS needs 5.9 GB of WSL memory with 4.0 GB kept spare, "
                        "and 8.0 GB is available.")
    d = Admission(Card(20000), system=Ram(20000), windows=_windows(clock, 1536),
                  clock=clock).check_load(need_mb=NEED, ram_peak_mb=PEAK, engine="ZONOS3")
    assert d.detail == ("Starting ZONOS3 needs 2.0 GB of Windows memory available, and Windows "
                        "has 1.5 GB.")


def test_a_reading_that_raises_still_refuses_with_a_reason() -> None:
    class Broken(Card):
        def read(self) -> GpuMemory | Unreadable:
            raise RuntimeError("boom")

    d = Admission(Broken(0), clock=ManualClock()).check_generate()
    assert (d.admitted, d.message) == (False, "Can't read GPU memory: RuntimeError: boom")


def test_lease_log_admission_object() -> None:
    clock = ManualClock()
    d = Admission(Card(18067), clock=clock).check_generate(gen_increment_mb=1024)
    assert d.lease_log() == {"free_mb": 18067, "need_mb": 1024}   # the §10.10.4 example
    d = Admission(Card(20000), system=Ram(20000), windows=WindowsMemory(clock),
                  clock=clock).check_load(need_mb=NEED, ram_peak_mb=PEAK)
    assert d.lease_log() == {"free_mb": 20000, "need_mb": NEED, "windows": "not_measurable",
                             "windows_reason": "no memory report from the launcher"}
    d = Admission(Card(4095), clock=clock).check_generate(own_mb=50000)
    assert d.lease_log() == {"free_mb": 4095, "need_mb": 1024,
                             "refused": "Waiting for GPU memory · 0.1 GB short"}


# --- refusals: unload idle models first, else the guard --------------------------------------

IDLE = [IdleModel("a", 2000, 5.0), IdleModel("b", 1500, 1.0), IdleModel("c", 4000, 3.0)]


def test_plan_eviction_takes_least_recently_used_until_covered() -> None:
    a, b, c = IDLE
    assert adm.plan_eviction(1500, IDLE) == (b,)
    assert adm.plan_eviction(3000, IDLE) == (b, c)
    assert adm.plan_eviction(7500, IDLE) == (b, c, a)
    assert adm.plan_eviction(7501, IDLE) == ()   # all of them wouldn't cover it: unload nothing
    assert adm.plan_eviction(0, IDLE) == ()


def test_refusal_carries_the_eviction_and_the_guard_flag() -> None:
    clock = ManualClock()
    a = Admission(Card(12072 - 3000), system=Ram(10096), windows=_windows(clock, 4000),
                  clock=clock)
    d = a.check_load(need_mb=NEED, ram_peak_mb=PEAK, idle=IDLE, own_mb=9500)
    assert [m.key for m in d.evict] == ["b", "c"] and not d.run_guard
    d = a.check_load(need_mb=NEED, ram_peak_mb=PEAK, own_mb=3000)
    assert d.evict == () and not d.run_guard   # VoxPop's busy 3,000 MiB explain it
    d = a.check_load(need_mb=NEED, ram_peak_mb=PEAK, own_mb=2999)
    assert d.run_guard and d.guard_trigger == guard.TRIGGER_SHORTFALL
    # Evictions already count as free, so they don't explain the rest.
    d = a.check_load(need_mb=NEED, ram_peak_mb=PEAK, evictable_mb=1000, own_mb=2999)
    assert d.shortfall("vram").short_mb == 2000 and d.run_guard
    d = a.check_load(need_mb=NEED, ram_peak_mb=PEAK, evictable_mb=1000, own_mb=3000)
    assert not d.run_guard
    # Only VRAM shortfalls unload models or run the guard.
    d = Admission(Card(20000), system=Ram(0), windows=_windows(clock, 4000),
                  clock=clock).check_load(need_mb=NEED, ram_peak_mb=PEAK, idle=IDLE)
    assert not d.admitted and d.evict == () and not d.run_guard and d.guard_trigger is None


# --- the waiting_memory episode ---------------------------------------------------------------

def _refusal(free: int = 4000, run_guard_own: int = 0) -> adm.Decision:
    return adm.admit_generate(GpuMemory(total_mb=32607, used_mb=32607 - free, free_mb=free),
                              own_mb=run_guard_own, engine="Chatterbox")


def test_memory_wait_one_notice_per_episode_and_a_recheck_every_10_s() -> None:
    clock = ManualClock()
    wait = MemoryWait(clock)
    step = wait.refused(_refusal())
    assert step.notice == {"level": "info", "code": "memory_short",
                           "message": ("Generating with Chatterbox needs about 1.0 GB more with "
                                       "3.0 GB kept spare, and 3.9 GB is free.")}
    assert step.message == "Waiting for GPU memory · 0.1 GB short"
    assert step.retry_at == 1010.0 and step.run_guard
    assert wait.status() == {"state": "waiting_memory",
                             "message": "Waiting for GPU memory · 0.1 GB short",
                             "since": "2025-12-06T06:03:20.000Z",
                             "retry_at": "2025-12-06T06:03:30.000Z"}
    clock.now += 9.5
    assert not wait.due()
    clock.now += 0.5
    assert wait.due()
    step = wait.refused(_refusal(free=3000))
    assert step.notice is None and not step.run_guard   # the guard ran once this episode
    assert step.retry_at == 1020.0 and wait.refusals == 2
    assert wait.message == "Waiting for GPU memory · 1.1 GB short"
    assert wait.end() and not wait.active and wait.status() is None and not wait.due()
    assert not wait.end()
    assert wait.refused(_refusal()).notice is not None   # a new episode, a new notice


def test_memory_wait_unreadable_and_rules() -> None:
    clock = ManualClock()
    wait = MemoryWait(clock)
    d = adm.admit_generate(Unreadable("nvidia-smi exited 9"))
    step = wait.refused(d)
    assert step.message == "Can't read GPU memory: nvidia-smi exited 9"
    assert step.notice is not None and step.notice["message"] == step.message
    assert not step.run_guard and step.evict == ()
    with pytest.raises(ValueError):
        wait.refused(adm.admit_generate(GpuMemory(total_mb=32607, used_mb=0, free_mb=32607)))
    with pytest.raises(ValueError):
        MemoryWait(clock, recheck_s=0)
    scaled = MemoryWait(clock, recheck_s=fd.scaled(adm.RECHECK_S,
                                                   {fd.ENV_TIME_SCALE: "0.1"}))
    assert scaled.refused(d).retry_at == pytest.approx(clock.now + 1.0)


# --- §10.7.1 readings, §10.7.3 the launcher report ---------------------------------------------

def test_proc_meminfo(tmp_path: Path) -> None:
    (tmp_path / "meminfo").write_text("MemTotal:       32768000 kB\n"
                                      "MemFree:         1000000 kB\n"
                                      "MemAvailable:   18750000 kB\n"
                                      "HugePages_Total:       0\n")
    assert adm.ProcMemInfo(tmp_path).mem_available_mb() == 18310   # rounded down
    (tmp_path / "meminfo").write_text("MemTotal:       32768000 kB\n")
    r = adm.ProcMemInfo(tmp_path).mem_available_mb()
    assert isinstance(r, Unreadable) and r.reason.endswith("has no MemAvailable line")
    r = adm.ProcMemInfo(tmp_path / "missing").mem_available_mb()
    assert isinstance(r, Unreadable) and "No such file or directory" in r.reason
    assert isinstance(adm.ProcMemInfo(), adm.SystemMemory)


def test_real_proc_meminfo_is_read_only_and_readable() -> None:
    value = adm.ProcMemInfo().mem_available_mb()
    assert isinstance(value, int) and value > 0


def test_read_process_memory(tmp_path: Path) -> None:
    (tmp_path / "4321").mkdir()
    (tmp_path / "4321" / "status").write_text("Name:\tpython3\nPid:\t4321\n"
                                              "VmHWM:\t 8388609 kB\nVmRSS:\t 5242880 kB\n")
    assert adm.read_process_memory(4321, tmp_path) == adm.ProcessMemory(peak_mb=8193,
                                                                        rss_mb=5120)
    (tmp_path / "2").mkdir()
    (tmp_path / "2" / "status").write_text("Name:\tkthreadd\nPid:\t2\n")
    assert isinstance(adm.read_process_memory(2, tmp_path), Unreadable)
    assert isinstance(adm.read_process_memory(999999, tmp_path), Unreadable)


def test_windows_report_age() -> None:
    clock = ManualClock()
    win = WindowsMemory(clock)
    r = win.reading()
    assert (r.state, r.reason) == ("not_measurable", "no memory report from the launcher")
    win.report(5000, 65000)
    clock.now += 30
    r = win.reading()
    assert (r.state, r.available_mb, r.total_mb, r.age_s) == ("ok", 5000, 65000, 30.0)
    clock.now += 1
    r = win.reading()
    assert (r.state, r.available_mb, r.reason) == (
        "not_measurable", None, "the launcher's memory report is 31 s old")
    for bad in ((-1, 5), (1.5, 5), (5, None), (True, 5)):
        with pytest.raises(ValueError):
            win.report(*bad)   # type: ignore[arg-type]


def test_rule_for_commands() -> None:
    assert adm.rule_for("load") == "load"
    assert adm.rule_for("load", gpu=False) == "cpu_load"
    for cmd in ("voice.prepare", "tts.generate", "asr.transcribe"):
        assert adm.rule_for(cmd) == "generate"
    assert adm.rule_for("asr.transcribe", gpu=False) is None
    for cmd in ("unload", "cancel", "ping", "shutdown"):
        assert adm.rule_for(cmd) is None


# --- §10.7.2 and §10.7.4 budgets --------------------------------------------------------------

def test_vram_budgets() -> None:
    assert adm.host_vram_mb(5000) == 5600            # 600 until the context is measured
    assert adm.host_vram_mb(5000, 450) == 5450
    assert adm.need_mb(4000) == 4000                 # the registry guess alone
    assert adm.need_mb(4000, 3000) == 4000           # the guess is larger
    assert adm.need_mb(4000, 4000) == 4400           # 1.10 × the measured peak
    assert adm.need_mb(0, 1000) == 1100              # exactly, not 1,101
    assert adm.need_mb(0, 1001) == 1102              # 1,101.1 rounded up
    assert adm.gen_increment_mb() == 1024
    assert adm.gen_increment_mb(800) == 800
    assert adm.generation_rise_mb(5000, 6200) == 1200
    assert adm.generation_rise_mb(6200, 5000) == 0
    for bad in (-1, 1.5, True, "1", None):
        with pytest.raises(ValueError):
            adm.need_mb(bad)   # type: ignore[arg-type]
    with pytest.raises(ValueError):
        adm.host_vram_mb(100, -1)


def test_ram_budgets() -> None:
    gib = 1024 ** 3
    assert adm.default_ram_peak_mb(3 * gib) == 2 * 3072 + 2048
    assert adm.default_ram_peak_mb(0) == 2048
    assert adm.default_ram_peak_mb(1) == 2049        # rounded up to whole MiB
    assert adm.ram_peak_mb(None, 3 * gib) == 8192
    assert adm.ram_peak_mb(7000, 3 * gib) == 7000    # measured wins
    with pytest.raises(ValueError):
        adm.default_ram_peak_mb(-1)


def test_format_gb() -> None:
    assert adm.format_gb(14541) == "14.2 GB"
    assert adm.format_gb(32607) == "31.8 GB"
    assert adm.format_gb(51) == "0.0 GB" and adm.format_gb(52) == "0.1 GB"   # half up
    assert adm.format_gb(1024 * 1500) == "1,500.0 GB"
    assert adm.format_gb_short(1) == "0.1 GB" and adm.format_gb_short(2048) == "2.0 GB"


# --- §10.7.5 out of GPU memory ----------------------------------------------------------------

def test_oom_retries_once_then_fails_the_item() -> None:
    oom = OomTracker()
    step = oom.on_oom("w_1")
    assert (step.action, step.message, step.run_guard, step.pause_lane) == ("retry", None, False,
                                                                            False)
    step = oom.on_oom("w_1", need_mb=2048, free_mb=1126)
    assert step.action == "fail" and step.message == ("Out of GPU memory: needs about 2.0 GB, "
                                                      "1.1 GB free")
    assert step.run_guard and step.guard_trigger == guard.TRIGGER_OOM
    assert not step.pause_lane and step.notice is None and oom.streak == 1


def test_three_items_in_a_row_pause_the_lane() -> None:
    oom = OomTracker()
    for n, item in enumerate(("w_1", "w_2", "w_3"), 1):
        assert oom.on_oom(item).action == "retry"
        step = oom.on_oom(item)
        assert step.action == "fail" and oom.streak == n
    assert step.pause_lane and adm.OOM_PAUSE_REASON == "oom"
    assert step.notice is not None
    assert (step.notice["level"], step.notice["code"]) == ("warn", "gpu_paused")
    oom.on_resume()
    assert oom.streak == 0


def test_any_other_outcome_breaks_the_run() -> None:
    oom = OomTracker()
    for item in ("w_1", "w_2"):
        oom.on_oom(item)
        oom.on_oom(item)
    oom.on_outcome("w_3")   # done, or failed for another reason
    assert oom.streak == 0
    oom.on_oom("w_4")
    assert not oom.on_oom("w_4").pause_lane and oom.streak == 1
    # A retry that succeeds ends that item's retry.
    assert oom.on_oom("w_5").action == "retry"
    oom.on_outcome("w_5")
    assert oom.on_oom("w_5").action == "retry"
    with pytest.raises(ValueError):
        OomTracker(limit=0)


def test_oom_message_and_eviction() -> None:
    assert adm.oom_message() == "Out of GPU memory"
    assert adm.oom_message(need_mb=3072) == "Out of GPU memory: needs about 3.0 GB"
    assert adm.oom_message(free_mb=512) == "Out of GPU memory: 0.5 GB free"
    a, b, c = IDLE
    assert adm.oom_eviction(IDLE) == (b, c, a)                                # unknown: all
    assert adm.oom_eviction(IDLE, need_mb=2048, free_mb=3620) == (b,)         # short 1,500
    assert adm.oom_eviction(IDLE, need_mb=9000, free_mb=0) == (b, c, a)       # none covers it
    assert adm.oom_eviction(IDLE, need_mb=1024, free_mb=4096) == ()           # nothing short


# --- §10.7.6 possible spill and memory pressure ------------------------------------------------

def test_possible_spill_rule() -> None:
    assert adm.possible_spill(2.01, 1.0, 20)
    assert not adm.possible_spill(2.0, 1.0, 20)    # more than 2.0 ×
    assert not adm.possible_spill(5.0, 1.0, 19)    # not before 20 generations
    assert not adm.possible_spill(5.0, None, 40)
    assert not adm.possible_spill(5.0, 0.0, 40)


def test_spill_notices_one_per_model_per_hour() -> None:
    clock = ManualClock()
    watch = SpillWatch(clock)
    assert watch.check("vox/a", 0.3, 0.2, 40) == adm.SpillCheck(False, None)
    first = watch.check("vox/a", 0.5, 0.2, 40, label="VoxCPM2")
    assert first.flagged and first.notice is not None
    assert first.notice["code"] == "possible_vram_spill" and first.notice["level"] == "info"
    assert first.notice["message"].startswith("VoxCPM2 generated 2.5× slower than usual.")
    clock.now += 3599
    assert watch.check("vox/a", 0.5, 0.2, 40) == adm.SpillCheck(True, None)
    assert watch.check("qwen/b", 0.9, 0.3, 25).notice is not None   # another model
    clock.now += 1
    assert watch.check("vox/a", 0.5, 0.2, 40).notice is not None


def test_memory_pressure() -> None:
    def reading(used: int, total: int = 32607) -> GpuMemory:
        return GpuMemory(total_mb=total, used_mb=used, free_mb=total - used)

    assert adm.memory_pressure(reading(29347))       # 90.0003%
    assert not adm.memory_pressure(reading(29346))
    assert not adm.memory_pressure(reading(900, 1000))   # above 90%, not at it
    assert adm.memory_pressure(reading(901, 1000))
    assert not adm.memory_pressure(Unreadable("x")) and not adm.memory_pressure(None)


# --- §10.7.4 the OOM killer's order -----------------------------------------------------------

def test_oom_score_order_and_choom() -> None:
    order = adm.OOM_SCORE_ADJ
    assert order["engine"] == order["gpu_host"] == 0
    assert order["nq_cpu"] < order["lab_scorer"] < order["ffmpeg"] < order["compile"]
    assert adm.choom_argv(["ffmpeg", "-i", "in.wav"], order["ffmpeg"]) == [
        "/usr/bin/choom", "-n", "700", "--", "ffmpeg", "-i", "in.wav"]
    for bad in (-1, 1001, True, 1.5):
        with pytest.raises(ValueError):
            adm.choom_argv(["x"], bad)   # type: ignore[arg-type]


def test_raise_oom_score_adj_only_raises(tmp_path: Path) -> None:
    (tmp_path / "self").mkdir()
    f = tmp_path / "self" / "oom_score_adj"
    f.write_text("0\n")
    assert adm.raise_oom_score_adj(500, proc_root=tmp_path)
    assert f.read_text() == "500\n"
    assert not adm.raise_oom_score_adj(500, proc_root=tmp_path)    # already there
    f.write_text("600\n")
    assert not adm.raise_oom_score_adj(500, proc_root=tmp_path)    # never lowers
    assert f.read_text() == "600\n"
    assert not adm.raise_oom_score_adj(500, proc_root=tmp_path / "missing")
