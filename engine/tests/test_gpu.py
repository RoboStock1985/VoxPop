"""gpu.py: GPU readings behind injectable interfaces (SPEC §10.11.1, §10.7.1, §10.8.2, §10.10.2)
and the VRAM check.

Every real reading replays the nvidia-smi transcripts in ``tests/fixtures/gpu/`` through its
injected runner (or spawner, for the stream): each interface parses them, and each failing query
is ``not_measurable`` with its reason. T0 (§9.7): no test here runs ``nvidia-smi`` or
``nvidia-smi.exe``; an autouse guard refuses it.
"""
from __future__ import annotations

import io
import json
import logging
import queue
import re
import subprocess
import time
from collections.abc import Callable, Iterator, Sequence
from pathlib import Path
from typing import Any

import pytest

from voxpop_engine import gpu, helpers
from voxpop_engine.config import NVIDIA_SMI

FIXTURES = Path(__file__).parent / "fixtures" / "gpu"


def load(name: str) -> dict[str, Any]:
    data: dict[str, Any] = json.loads((FIXTURES / name).read_text(encoding="utf-8"))
    return data


class _NoNvidiaSmiPopen(subprocess.Popen):  # type: ignore[type-arg]
    def __init__(self, args: Any, *rest: Any, **kwargs: Any) -> None:
        argv0 = str(args[0] if isinstance(args, (list, tuple)) else args)
        if "nvidia-smi" in argv0:
            raise AssertionError(f"a T0 test tried to run {argv0} (SPEC §9.7)")
        super().__init__(args, *rest, **kwargs)


@pytest.fixture(autouse=True)
def _no_real_nvidia_smi(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(subprocess, "Popen", _NoNvidiaSmiPopen)


_RAISES: dict[str, type[helpers.HelperError]] = {
    "HelperError": helpers.HelperError, "HelperTimeout": helpers.HelperTimeout,
    "HelperCancelled": helpers.HelperCancelled, "NotMeasurable": helpers.NotMeasurable}


class Replay:
    """An injected runner: replays transcripts in order (the last one repeats); records calls."""

    def __init__(self, *transcripts: dict[str, Any]) -> None:
        self._transcripts = list(transcripts)
        self.calls: list[tuple[list[str], float]] = []

    def __call__(self, args: Sequence[str], timeout: float) -> helpers.HelperResult:
        self.calls.append((list(args), timeout))
        t = self._transcripts.pop(0) if len(self._transcripts) > 1 else self._transcripts[0]
        raises = t.get("raises")
        if raises is not None:
            if raises["type"] == "HelperAbandoned":
                raise helpers.HelperAbandoned(raises["message"], raises["pid"], list(args))
            raise _RAISES[raises["type"]](raises["message"])
        return helpers.HelperResult(tuple(args), t["returncode"], t["stdout"].encode(),
                                    t["stderr"].encode())


def _no_spawn(args: Sequence[str]) -> Any:
    raise AssertionError(f"unexpected stream start: {list(args)}")


# ---------------------------------------------------------------------------
# Recorded output, replayed through each one-shot reading
# ---------------------------------------------------------------------------

READINGS: dict[str, Callable[[Replay], Callable[[], Any]]] = {
    "wsl_memory.json": lambda run: gpu.WslDeviceMemory(runner=run).read,
    "wsl_versions.json": lambda run: gpu.WslDeviceMemory(runner=run).versions,
    "windows_sample.json": lambda run: gpu.InteropWindowsGpu(runner=run, spawn=_no_spawn).sample,
    "windows_compute_apps.json":
        lambda run: gpu.InteropWindowsGpu(runner=run, spawn=_no_spawn).compute_apps,
    "windows_versions.json":
        lambda run: gpu.InteropWindowsGpu(runner=run, spawn=_no_spawn).versions,
}

RECORDED = [pytest.param(name, case, id=f"{name[:-5]}-{case['name']}")
            for name in READINGS for case in load(name)["cases"]]


@pytest.mark.parametrize(("fixture", "case"), RECORDED)
def test_each_reading_parses_its_recorded_output(fixture: str, case: dict[str, Any]) -> None:
    data = load(fixture)
    run = Replay(case)
    result = READINGS[fixture](run)()                     # never raises
    assert run.calls == [(data["command"], data["timeout_s"])]
    if "expect" in case:
        assert result == case["expect"]
    else:
        assert isinstance(result, gpu.Unreadable), result
        assert result.state == "not_measurable"
        assert case["not_measurable"] in result.reason


@pytest.mark.parametrize("fixture", sorted(READINGS))
def test_every_fixture_has_readings_and_failures(fixture: str) -> None:
    data = load(fixture)
    assert data["schema"] == 1 and data["source"]
    assert {"expect" if "expect" in c else "not_measurable" for c in data["cases"]} == {
        "expect", "not_measurable"}
    assert data["command"][0] == (gpu.WINDOWS_NVIDIA_SMI if fixture.startswith("windows_")
                                  else NVIDIA_SMI)


def test_every_fixture_file_is_replayed() -> None:
    assert {p.name for p in FIXTURES.glob("*.json")} == {*READINGS, "windows_stream.json"}


def test_utilisation_comes_only_from_windows() -> None:
    """§10.8.2: inside WSL, nvidia-smi can't report utilisation, so the WSL reading has none."""
    assert not any("utilization" in arg for arg in gpu.QUERY_ARGS)
    assert set(gpu.GpuMemory.__annotations__) == {"total_mb", "used_mb", "free_mb"}
    assert gpu.WINDOWS_NVIDIA_SMI == "/mnt/c/Windows/System32/nvidia-smi.exe"
    assert gpu.WINDOWS_SAMPLE_ARGS[0] == "--query-gpu=memory.used,memory.total,utilization.gpu"
    assert "utilization.gpu" in gpu.stream_query()


def test_failures_are_logged_once_and_recovery_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.INFO, logger=gpu.__name__)
    cases = {c["name"]: c for c in load("wsl_memory.json")["cases"]}
    missing, hangs, idle = cases["binary_missing"], cases["hangs"], cases["idle"]
    device = gpu.WslDeviceMemory(runner=Replay(missing, missing, missing, hangs, idle, idle))
    for _ in range(3):                                    # a 3 s status poll must not spam the log
        assert isinstance(device.read(), gpu.Unreadable)
    assert isinstance(device.read(), gpu.Unreadable)      # a different reason is news
    assert device.read() == device.read() == idle["expect"]
    messages = [(r.levelno, r.getMessage()) for r in caplog.records if r.name == gpu.__name__]
    assert [level for level, _ in messages] == [logging.WARNING, logging.WARNING, logging.INFO]
    assert "No such file" in messages[0][1] and "did not finish" in messages[1][1]
    assert "works again" in messages[2][1]


# ---------------------------------------------------------------------------
# The real runner: helpers.run_helper, never killed, not_measurable while a call still runs
# ---------------------------------------------------------------------------

def test_the_real_runner_goes_through_run_helper(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[dict[str, Any]] = []

    def fake_run_helper(args: Sequence[str], **kwargs: Any) -> helpers.HelperResult:
        seen.append({"args": list(args), **kwargs})
        return helpers.HelperResult(tuple(args), 0, b"32607, 1532, 30578\n", b"")

    monkeypatch.setattr(gpu, "run_helper", fake_run_helper)
    runner = gpu.HelperRunner("nvidia-smi", env={"VOXPOP_PARENT_PID": "4242"}, cwd="/mnt/c")
    assert gpu.WslDeviceMemory(runner=runner).read() == {
        "total_mb": 32607, "used_mb": 1532, "free_mb": 30578}
    (call,) = seen
    assert call["args"] == [NVIDIA_SMI, *gpu.QUERY_ARGS]
    assert call["timeout"] == 5.0 and call["name"] == "nvidia-smi"
    assert call["env"] == {"VOXPOP_PARENT_PID": "4242"} and call["cwd"] == "/mnt/c"
    assert call["guard"] is runner.guard


def test_a_reading_is_not_measurable_while_an_abandoned_call_still_runs() -> None:
    runner = gpu.HelperRunner("nvidia-smi")
    assert runner.guard.try_acquire()          # stands for an abandoned nvidia-smi still running
    try:
        reading = gpu.WslDeviceMemory(runner=runner).read()    # starts no process
    finally:
        runner.guard.release()
    assert isinstance(reading, gpu.Unreadable) and reading.state == "not_measurable"
    assert "the previous call is still running" in reading.reason


def test_no_forced_kill_in_the_source() -> None:
    src = Path(gpu.__file__).read_text(encoding="utf-8")
    assert not re.search(r"SIGKILL|\.kill\(|\.terminate\(|send_signal|subprocess\.run\(", src)


# ---------------------------------------------------------------------------
# The stream (§10.10.2)
# ---------------------------------------------------------------------------

STREAM = load("windows_stream.json")


@pytest.mark.parametrize("case", STREAM["lines"], ids=lambda c: c["name"])
def test_stream_lines(case: dict[str, Any]) -> None:
    if "expect" in case:
        assert gpu.parse_stream_line(case["line"]) == case["expect"]
    else:
        with pytest.raises(ValueError, match=re.escape(case["not_measurable"])):
            gpu.parse_stream_line(case["line"])


class FakeStdout:
    """The stream's stdout: yields recorded output, or lines as the test feeds them."""

    def __init__(self) -> None:
        self.closed = False
        self._lines: queue.Queue[str | None] = queue.Queue()

    def feed(self, line: str | None) -> None:   # None: end of output
        self._lines.put(line)

    def __iter__(self) -> Iterator[str]:
        while (line := self._lines.get()) is not None:
            yield line

    def close(self) -> None:
        self.closed = True


class FakeStreamProc:
    """A stand-in for the stream's process; it records any attempt to signal it."""

    def __init__(self, output: str | None = None, returncode: int = 0) -> None:
        self.pid = 4343
        self.returncode = returncode
        self.signals: list[str] = []
        self.stdout = FakeStdout()
        if output is not None:
            for line in io.StringIO(output):
                self.stdout.feed(line)
            self.stdout.feed(None)

    def wait(self, timeout: float | None = None) -> int:
        return self.returncode

    def terminate(self) -> None:
        self.signals.append("SIGTERM")

    def kill(self) -> None:
        self.signals.append("SIGKILL")

    def send_signal(self, sig: int) -> None:
        self.signals.append(str(sig))


def _windows(run: Replay, proc: FakeStreamProc, started: list[list[str]]) -> gpu.InteropWindowsGpu:
    def spawn(args: Sequence[str]) -> FakeStreamProc:
        started.append(list(args))
        return proc
    return gpu.InteropWindowsGpu(runner=run, spawn=spawn)


@pytest.mark.parametrize("case", STREAM["streams"], ids=lambda c: c["name"])
def test_the_stream_replays_a_recorded_run(case: dict[str, Any]) -> None:
    run, started = Replay(STREAM["probes"]["accepted"]), []
    proc = FakeStreamProc(case["output"], case["returncode"])
    stream = _windows(run, proc, started).open_stream()
    assert isinstance(stream, gpu.InteropGpuStream) and isinstance(stream, gpu.GpuStream)
    assert stream.event_field == "clocks_event_reasons.active"
    # the probe is the same query without -lms; then the stream itself
    assert run.calls == [(STREAM["command"][:-2], STREAM["probe_timeout_s"])]
    assert started == [STREAM["command"]]
    for want in case["expect"]:
        got = stream.get(timeout=5)
        if "not_measurable" in want:
            assert isinstance(got, gpu.Unreadable) and want["not_measurable"] in got.reason
        else:
            assert got == want
    end = stream.get(timeout=5)
    assert isinstance(end, gpu.Unreadable) and end.state == "not_measurable"
    assert case["ended"] in end.reason
    assert stream.ended and stream.get(timeout=0) == end    # the end repeats, at once
    assert proc.stdout.closed and proc.signals == []


def test_the_stream_falls_back_to_the_older_reasons_field() -> None:
    run = Replay(STREAM["probes"]["event_field_rejected"], STREAM["probes"]["accepted"])
    started: list[list[str]] = []
    stream = _windows(run, FakeStreamProc("", 0), started).open_stream()
    assert isinstance(stream, gpu.InteropGpuStream)
    assert stream.event_field == "clocks_throttle_reasons.active"      # recorded (§10.10.2)
    assert [args for args, _ in run.calls] == [STREAM["command"][:-2],
                                               STREAM["fallback_command"][:-2]]
    assert started == [STREAM["fallback_command"]]


def test_a_driver_that_rejects_both_reasons_fields_is_not_measurable() -> None:
    rejected = STREAM["probes"]["event_field_rejected"]
    older = {**rejected, "stdout": rejected["stdout"].replace("clocks_event_reasons",
                                                              "clocks_throttle_reasons")}
    stream = _windows(Replay(rejected, older), FakeStreamProc(), []).open_stream()
    assert isinstance(stream, gpu.Unreadable)
    assert 'exited with 2: Field "clocks_throttle_reasons.active" is not a valid field' in (
        stream.reason)


@pytest.mark.parametrize(("probe", "fragment"), [
    (STREAM["probes"]["driver_unreachable"], "nvidia-smi.exe exited with 9: NVIDIA-SMI has failed"),
    ({"raises": {"type": "HelperTimeout", "message": "nvidia-smi.exe did not finish within 10 s"}},
     "did not finish within 10 s"),
    ({"returncode": 0, "stdout": "garbage\r\n", "stderr": ""},
     "unexpected nvidia-smi.exe output: expected 11 values"),
], ids=["driver_unreachable", "hangs", "garbage"])
def test_a_stream_that_cannot_start_is_not_measurable(probe: dict[str, Any], fragment: str) -> None:
    started: list[list[str]] = []
    stream = _windows(Replay(probe), FakeStreamProc(), started).open_stream()
    assert isinstance(stream, gpu.Unreadable) and stream.state == "not_measurable"
    assert fragment in stream.reason and started == []


def test_a_stream_whose_process_cannot_start_is_not_measurable() -> None:
    def spawn(args: Sequence[str]) -> Any:
        raise OSError(8, "Exec format error")

    windows = gpu.InteropWindowsGpu(runner=Replay(STREAM["probes"]["accepted"]), spawn=spawn)
    stream = windows.open_stream()
    assert isinstance(stream, gpu.Unreadable) and "Exec format error" in stream.reason


def test_closing_the_stream_closes_its_pipe_and_never_signals() -> None:
    proc = FakeStreamProc()                                   # live: lines come as fed
    stream = _windows(Replay(STREAM["probes"]["accepted"]), proc, []).open_stream()
    assert isinstance(stream, gpu.InteropGpuStream)
    assert stream.get(timeout=0.05) is None                   # nothing yet
    rendering = STREAM["lines"][1]
    proc.stdout.feed(rendering["line"] + "\r\n")
    assert stream.get(timeout=5) == rendering["expect"]
    stream.close()
    end = stream.get(timeout=0)
    assert isinstance(end, gpu.Unreadable) and "closed by VoxPop" in end.reason and stream.ended
    proc.stdout.feed(rendering["line"] + "\r\n")              # the next sample: the reader closes
    deadline = time.monotonic() + 5
    while not proc.stdout.closed and time.monotonic() < deadline:
        time.sleep(0.01)
    assert proc.stdout.closed and proc.signals == []
    assert stream.get(timeout=0) == end                       # nothing delivered after the close


def test_stream_interval_must_be_positive() -> None:
    windows = gpu.InteropWindowsGpu(runner=Replay(STREAM["probes"]["accepted"]), spawn=_no_spawn)
    for bad in (0, -3000, 2.5, True):
        with pytest.raises(ValueError, match="positive integer"):
            windows.open_stream(bad)  # type: ignore[arg-type]


# ---------------------------------------------------------------------------
# The interfaces, the clock and the wiring
# ---------------------------------------------------------------------------

class ManualClock:
    """A controllable clock, as the fake device provides one (§9.6.5)."""

    def __init__(self) -> None:
        self.now = 100.0

    def monotonic(self) -> float:
        return self.now

    def time(self) -> float:
        return 1_765_000_000.0 + self.now

    def sleep(self, seconds: float) -> None:
        self.now += seconds


def test_the_clock_is_an_injection_point() -> None:
    clock = ManualClock()
    assert isinstance(clock, gpu.Clock) and not isinstance(object(), gpu.Clock)
    clock.sleep(1.0)
    assert clock.monotonic() == 101.0


def test_the_system_clock() -> None:
    clock = gpu.SystemClock()
    assert isinstance(clock, gpu.Clock)
    before = clock.monotonic()
    clock.sleep(0.01)
    assert clock.monotonic() > before
    assert abs(clock.time() - time.time()) < 5


def test_real_readings_wire_the_real_sources_without_running_anything() -> None:
    readings = gpu.real_readings(env={"VOXPOP_PARENT_PID": "4242"})
    assert isinstance(readings.device, gpu.WslDeviceMemory)
    assert isinstance(readings.device, gpu.DeviceMemory)
    assert isinstance(readings.windows, gpu.InteropWindowsGpu)
    assert isinstance(readings.windows, gpu.WindowsGpu)
    assert isinstance(readings.clock, gpu.SystemClock)
    assert readings.device.exe == NVIDIA_SMI == "/usr/lib/wsl/lib/nvidia-smi"
    assert readings.windows.exe == gpu.WINDOWS_NVIDIA_SMI


def test_unreadable_is_not_measurable() -> None:
    reading = gpu.Unreadable("nvidia-smi did not finish within 5 s")
    assert reading.state == gpu.NOT_MEASURABLE == "not_measurable"
    with pytest.raises(AttributeError):
        reading.reason = "changed"  # type: ignore[misc]


# ---------------------------------------------------------------------------
# parse_nvidia_smi (the WSL memory query)
# ---------------------------------------------------------------------------

def test_parse_single_gpu() -> None:
    assert gpu.parse_nvidia_smi("32607, 3727, 28461\n") == {
        "total_mb": 32607, "used_mb": 3727, "free_mb": 28461}


def test_parse_reports_the_first_gpu_and_tolerates_whitespace() -> None:
    text = "\n  24564 ,  100,24000  \n 8192, 0, 8192\n"
    assert gpu.parse_nvidia_smi(text) == {"total_mb": 24564, "used_mb": 100, "free_mb": 24000}


@pytest.mark.parametrize(("text", "fragment"), [
    ("", "no GPU"),
    ("\n\n", "no GPU"),
    ("32607, 3727\n", "expected 3 values"),
    ("32607, 3727, 28461, 9\n", "expected 3 values"),
    ("[N/A], [N/A], [N/A]\n", "non-numeric"),
    ("32607 MiB, 3727 MiB, 28461 MiB\n", "non-numeric"),   # units: the nounits flag was ignored
    ("0, 0, 0\n", "implausible"),
    ("32607, -1, 28461\n", "implausible"),
])
def test_parse_rejects_unexpected_output(text: str, fragment: str) -> None:
    with pytest.raises(ValueError, match=fragment):
        gpu.parse_nvidia_smi(text)


# ---------------------------------------------------------------------------
# vram_check
# ---------------------------------------------------------------------------

def test_vram_check_fits() -> None:
    result = gpu.vram_check(9000, 28000, 0, True, 2048)
    assert result == {"ok": True, "need_mb": 9000, "effective_free_mb": 28000, "required_mb": 11048,
                      "message": "VRAM OK: need 10.8 GB (8.8 GB model + 2.0 GB headroom), 27.3 GB free"}


def test_vram_check_short_explains_the_wait() -> None:
    result = gpu.vram_check(9000, 10000, 0, True, 2048)
    assert result["ok"] is False and result["effective_free_mb"] == 10000
    assert result["message"] == ("Waiting for VRAM: need 10.8 GB (8.8 GB model + 2.0 GB headroom), "
                                 "9.8 GB free")


def test_vram_check_counts_the_workers_reservation_only_when_exclusive() -> None:
    # A 7000 MB model resident, 5000 MB free on the card, a 9000 MB model wanted.
    exclusive = gpu.vram_check(9000, 5000, 7000, True, 2048)
    assert exclusive["ok"] is True and exclusive["effective_free_mb"] == 12000
    shared = gpu.vram_check(9000, 5000, 7000, False, 2048)
    assert shared["ok"] is False and shared["effective_free_mb"] == 5000


@pytest.mark.parametrize(("need", "free", "reserved", "exclusive", "headroom", "ok"), [
    (9000, 11048, 0, True, 2048, True),       # exactly enough
    (9000, 11047, 0, True, 2048, False),      # one MB short
    (0, 0, 0, False, 0, True),                # nothing needed
    (7000, 0, 9048, True, 2048, True),        # all of it comes from the swap-out
    (7000, 0, 9048, False, 2048, False),
])
def test_vram_check_boundaries(need: int, free: int, reserved: int, exclusive: bool, headroom: int,
                               ok: bool) -> None:
    result = gpu.vram_check(need, free, reserved, exclusive, headroom)
    assert result["ok"] is ok
    assert result["required_mb"] == need + headroom
    assert result["message"].startswith("VRAM OK" if ok else "Waiting for VRAM")


@pytest.mark.parametrize("args", [
    (-1, 1000, 0, True, 0),
    (1000, -5, 0, True, 0),
    (1000, 1000, -1, True, 0),
    (1000, 1000, 0, True, -2048),
    (9000.5, 1000, 0, True, 0),
    (True, 1000, 0, True, 0),
])
def test_vram_check_rejects_invalid_inputs(args: tuple[Any, ...]) -> None:
    with pytest.raises(ValueError, match="non-negative integer"):
        gpu.vram_check(*args)
