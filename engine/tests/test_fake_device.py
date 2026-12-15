"""The fake device, the section ledger and fake time (SPEC §9.6.1-§9.6.5). No GPU, no tools."""
from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

from voxpop_engine import fake_device as fd
from voxpop_engine import gpu
from voxpop_engine.gpu import Unreadable


class ManualClock:
    def __init__(self) -> None:
        self.now = 100.0

    def monotonic(self) -> float:
        return self.now

    def time(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.now += seconds


def _proc(root: Path, pid: int, ticks: int | None) -> None:
    d = root / str(pid)
    if ticks is None:
        if d.exists():
            (d / "stat").unlink()
            d.rmdir()
        return
    d.mkdir(parents=True, exist_ok=True)
    (d / "stat").write_text(f"{pid} (x) S " + " ".join(["0"] * 16) + f" {ticks} 0\n")


@pytest.fixture
def home(tmp_path: Path) -> Path:
    return tmp_path / "home"


@pytest.fixture
def proc(tmp_path: Path) -> Path:
    p = tmp_path / "proc"
    p.mkdir()
    return p


def _mem(home: Path, proc: Path, clock: ManualClock | None = None) -> fd.FakeDeviceMemory:
    return fd.FakeDeviceMemory(home, clock=clock or ManualClock(), proc_root=proc, env={})


# --- control file -----------------------------------------------------------------------------

def test_missing_file_means_every_default(home: Path, proc: Path) -> None:
    assert fd.read_device(home) == fd.DEFAULTS
    assert _mem(home, proc).read() == {"total_mb": 32607, "used_mb": 0, "free_mb": 32607}


def test_bad_json_and_bad_types_fall_back(home: Path) -> None:
    (home / "fake").mkdir(parents=True)
    (home / "fake" / "device.json").write_text("{nope")
    assert fd.read_device(home)["total_mb"] == 32607
    (home / "fake" / "device.json").write_text('{"total_mb": "x", "settle": 1, "smi_fail": true}')
    dev = fd.read_device(home)
    assert dev["total_mb"] == 32607 and dev["settle"] is True and dev["smi_fail"] is True


def test_write_device_is_atomic_and_rejects_unknown(home: Path) -> None:
    fd.write_device(home, foreign_used_mb=5)
    assert fd.read_device(home)["foreign_used_mb"] == 5
    assert not list((home / "fake").glob("*.part"))
    with pytest.raises(ValueError):
        fd.write_device(home, bogus=1)


def test_file_is_reread_on_every_query(home: Path, proc: Path) -> None:
    m = _mem(home, proc)
    fd.write_device(home, foreign_used_mb=100)
    assert m.read()["used_mb"] == 100  # type: ignore[index]
    fd.write_device(home, foreign_used_mb=250, total_mb=1000)
    assert m.read() == {"total_mb": 1000, "used_mb": 250, "free_mb": 750}


# --- fake VRAM --------------------------------------------------------------------------------

def test_live_reservations_count(home: Path, proc: Path) -> None:
    _proc(proc, 11, 5)
    _proc(proc, 12, 6)
    fd.write_device(home, foreign_used_mb=1000)
    fd.write_reservation(home, 4000, pid=11, proc_root=proc)
    fd.write_reservation(home, 2000, pid=12, proc_root=proc)
    assert _mem(home, proc).read()["used_mb"] == 7000  # type: ignore[index]
    fd.write_reservation(home, 500, pid=11, proc_root=proc)   # changes
    assert _mem(home, proc).read()["used_mb"] == 3500  # type: ignore[index]


def test_exited_process_settles_after_settle_s(home: Path, proc: Path) -> None:
    clock = ManualClock()
    m = _mem(home, proc, clock)
    _proc(proc, 11, 5)
    fd.write_device(home, settle_s=0.5)
    fd.write_reservation(home, 4000, pid=11, proc_root=proc)
    assert m.read()["used_mb"] == 4000  # type: ignore[index]
    _proc(proc, 11, None)                      # exits; first query that notices starts the clock
    assert m.read()["used_mb"] == 4000  # type: ignore[index]
    clock.now += 0.4
    assert m.read()["used_mb"] == 4000  # type: ignore[index]
    clock.now += 0.2
    assert m.read()["used_mb"] == 0  # type: ignore[index]
    assert not (home / "fake" / "vram" / "11.json").exists()


def test_pid_reuse_counts_as_exit(home: Path, proc: Path) -> None:
    clock = ManualClock()
    m = _mem(home, proc, clock)
    _proc(proc, 11, 5)
    fd.write_reservation(home, 3000, pid=11, proc_root=proc)
    assert m.read()["used_mb"] == 3000  # type: ignore[index]
    _proc(proc, 11, 99)                        # same pid, different start ticks
    assert m.read()["used_mb"] == 3000  # type: ignore[index]
    clock.now += 1
    assert m.read()["used_mb"] == 0  # type: ignore[index]


def test_never_settles(home: Path, proc: Path) -> None:
    clock = ManualClock()
    m = _mem(home, proc, clock)
    _proc(proc, 11, 5)
    fd.write_device(home, settle=False)
    fd.write_reservation(home, 4000, pid=11, proc_root=proc)
    m.read()
    _proc(proc, 11, None)
    for _ in range(3):
        clock.now += 1000
        assert m.read()["used_mb"] == 4000  # type: ignore[index]
    fd.write_device(home, settle=True, settle_s=0)   # flipping the switch lets it free
    assert m.read()["used_mb"] == 0  # type: ignore[index]


def test_settle_scaled_by_time_scale(home: Path, proc: Path) -> None:
    clock = ManualClock()
    m = fd.FakeDeviceMemory(home, clock=clock, proc_root=proc, env={"VOXPOP_FAKE_TIME_SCALE": "0.1"})
    _proc(proc, 11, 5)
    fd.write_device(home, settle_s=10)
    fd.write_reservation(home, 100, pid=11, proc_root=proc)
    m.read()
    _proc(proc, 11, None)
    m.read()
    clock.now += 0.9
    assert m.read()["used_mb"] == 100  # type: ignore[index]
    clock.now += 0.2
    assert m.read()["used_mb"] == 0  # type: ignore[index]


def test_real_process_liveness(home: Path) -> None:
    fd.write_reservation(home, 123)            # this very process, real /proc
    m = fd.FakeDeviceMemory(home, env={})
    assert m.read()["used_mb"] == 123  # type: ignore[index]


# --- other seams ------------------------------------------------------------------------------

def test_smi_fail_makes_every_query_unreadable(home: Path, proc: Path) -> None:
    fd.write_device(home, smi_fail=True)
    r = gpu.fake_readings(home, {})
    assert isinstance(r.device.read(), Unreadable) and isinstance(r.device.versions(), Unreadable)
    assert isinstance(r.windows.sample(), Unreadable)
    assert isinstance(r.windows.compute_apps(), Unreadable)
    assert isinstance(r.windows.versions(), Unreadable)
    assert isinstance(r.windows.open_stream(), Unreadable)
    assert r.device.read().state == "not_measurable"  # type: ignore[union-attr]


def test_windows_figures(home: Path) -> None:
    r = gpu.fake_readings(home, {})
    fd.write_device(home, foreign_used_mb=700, windows_util_pct=0)
    assert r.windows.sample() == {"used_mb": 700, "total_mb": 32607, "util_pct": 0}
    fd.write_device(home, foreign_used_mb=700, windows_used_mb=9000, windows_util_pct=88)
    assert r.windows.sample() == {"used_mb": 9000, "total_mb": 32607, "util_pct": 88}
    assert r.windows.compute_apps() == []
    assert r.device.versions() == {"smi_version": "fake", "driver_version": "fake",
                                   "cuda_version": "fake"}
    assert r.windows.versions()["driver_version"] == "fake"  # type: ignore[index]


def test_stream_yields_scripted_samples(home: Path) -> None:
    r = gpu.fake_readings(home, {"VOXPOP_FAKE_TIME_SCALE": "0.001"})
    fd.write_device(home, windows_used_mb=42, windows_util_pct=7)
    s = r.windows.open_stream(interval_ms=1000)
    assert not isinstance(s, Unreadable)
    rec = s.get(timeout=1)
    assert rec is not None and not isinstance(rec, Unreadable)
    assert (rec["used_mb"], rec["util_pct"]) == (42, 7)
    assert s.get(timeout=1) is not None
    s.close()
    assert s.ended and isinstance(s.get(), Unreadable)


def test_host_scans_and_logs(home: Path) -> None:
    h = fd.FakeHost(home)
    assert h.foreign_procs() == [] and h.kernel_log_readable() and h.kmsg() == []
    procs = [{"app": "ComfyUI", "pid": 5, "cmdline": "python main.py", "side": "windows"},
             {"app": "OtherTts", "pid": 6, "cmdline": "x", "side": "wsl"}]
    fd.write_device(home, foreign_procs=procs, kmsg=["NVRM: Xid 79"], windows_events=[{"id": 1}])
    assert h.foreign_procs() == procs
    assert [p["pid"] for p in h.foreign_procs("wsl")] == [6]
    assert h.kmsg() == ["NVRM: Xid 79"] and h.windows_events() == [{"id": 1}]
    fd.write_device(home, kmsg=["x"], kernel_log_readable=False)
    assert not h.kernel_log_readable() and h.kmsg() == []


def test_readings_for_picks_fake_or_real(home: Path) -> None:
    assert isinstance(gpu.readings_for(home, fake=True, env={}).device, fd.FakeDeviceMemory)
    assert isinstance(gpu.readings_for(home, fake=False, env={}).device, gpu.WslDeviceMemory)


# --- the ledger -------------------------------------------------------------------------------

def test_ledger_lines_and_clean_replay(home: Path) -> None:
    fd.enter_section(home, "kokoro", "r1")
    fd.exit_section(home, "kokoro", "r1")
    fd.enter_section(home, "orpheus", "r2", pid=777)
    fd.exit_section(home, "orpheus", "r2", pid=777)
    lines = (home / "fake" / "sections.log").read_text().splitlines()
    assert [l.split()[0] for l in lines] == ["enter", "exit", "enter", "exit"]
    assert lines[0].split()[2:] == [str(os.getpid()), "kokoro", "r1"]
    assert fd.replay_ledger(home / "fake" / "sections.log") == []


def test_replay_catches_two_overlapping_sections(home: Path) -> None:
    fd.enter_section(home, "kokoro", "r1", pid=1)
    fd.enter_section(home, "orpheus", "r2", pid=2)      # while pid 1 is still inside
    fd.exit_section(home, "kokoro", "r1", pid=1)
    fd.exit_section(home, "orpheus", "r2", pid=2)
    v = fd.replay_ledger(home / "fake" / "sections.log")
    assert len(v) == 1 and "overlap" in v[0]


def test_replay_ordering_and_edge_cases() -> None:
    E = fd.LedgerEntry
    # exit and enter at the same instant is not an overlap
    assert fd.replay_ledger([E("enter", 1, 1, "a", "r"), E("exit", 5, 1, "a", "r"),
                             E("enter", 5, 2, "b", "r")]) == []
    # out-of-order lines are sorted by time
    assert fd.replay_ledger([E("enter", 5, 2, "b", "r"), E("exit", 9, 2, "b", "r"),
                             E("enter", 1, 1, "a", "r"), E("exit", 4, 1, "a", "r")]) == []
    assert fd.replay_ledger([E("exit", 5, 1, "a", "r")])            # exit without enter
    assert fd.replay_ledger([E("enter", 1, 1, "a", "r"), E("enter", 2, 1, "a", "r")])
    # a killed process never exits: ok once its death is supplied, an overlap otherwise
    killed = [E("enter", 1, 1, "a", "r"), E("enter", 9, 2, "b", "r"), E("exit", 12, 2, "b", "r")]
    assert fd.replay_ledger(killed)
    assert fd.replay_ledger(killed, crashed={1: 5}) == []


def test_malformed_ledger_and_field_validation(home: Path) -> None:
    with pytest.raises(ValueError):
        fd.parse_ledger("enter notanumber 1 a r\n")
    with pytest.raises(ValueError):
        fd.append_section(home, "enter", "has space", "r")
    with pytest.raises(ValueError):
        fd.append_section(home, "stay", "a", "r")
    assert fd.replay_ledger(home / "nothing.log") == []


def test_concurrent_processes_append_whole_lines(home: Path) -> None:
    # Each child enters, then waits until all four have entered (a barrier of marker files), so
    # the sections overlap whatever the machine load; then it exits and writes 49 more pairs.
    code = ("import sys, time, pathlib; from voxpop_engine import fake_device as f\n"
            "home, me = sys.argv[1], sys.argv[2]\n"
            "f.enter_section(home, 'h', 'r0')\n"
            "d = pathlib.Path(home) / 'barrier'; d.mkdir(exist_ok=True); (d / me).write_text('x')\n"
            "end = time.monotonic() + 25\n"
            "while len(list(d.iterdir())) < 4 and time.monotonic() < end: time.sleep(0.01)\n"
            "f.exit_section(home, 'h', 'r0')\n"
            "for i in range(1, 50):\n"
            " f.enter_section(home, 'h', 'r%d' % i); f.exit_section(home, 'h', 'r%d' % i)\n")
    env = {**os.environ, "PYTHONPATH": str(Path(fd.__file__).parent.parent)}
    procs = [subprocess.Popen([sys.executable, "-c", code, str(home), str(n)], env=env) for n in range(4)]
    assert all(p.wait(60) == 0 for p in procs)
    entries = fd.parse_ledger((home / "fake" / "sections.log").read_text())
    assert len(entries) == 400                      # every line whole
    assert len({e.pid for e in entries}) == 4
    assert fd.replay_ledger(entries)                # uncoordinated processes do overlap


# --- fake time --------------------------------------------------------------------------------

def test_fake_time_defaults_and_scale() -> None:
    assert fd.sec_per_sec({}) == 0.05 and fd.time_scale({}) == 1.0
    env = {"VOXPOP_FAKE_SEC_PER_SEC": "0.2", "VOXPOP_FAKE_TIME_SCALE": "0.25"}
    assert fd.generate_wall_s(10, env) == pytest.approx(2.0)
    assert fd.transcribe_wall_s(10, env) == pytest.approx(1.0)
    assert fd.scaled(8, env) == pytest.approx(2.0)


@pytest.mark.parametrize("value", ["0", "-1", "1.5", "abc", "nan", "inf"])
def test_time_scale_rejects_out_of_range(value: str) -> None:
    with pytest.raises(ValueError):
        fd.time_scale({"VOXPOP_FAKE_TIME_SCALE": value})


def test_sec_per_sec_rejects_bad() -> None:
    with pytest.raises(ValueError):
        fd.sec_per_sec({"VOXPOP_FAKE_SEC_PER_SEC": "-1"})
    with pytest.raises(ValueError):
        fd.sec_per_sec({"VOXPOP_FAKE_SEC_PER_SEC": "x"})
