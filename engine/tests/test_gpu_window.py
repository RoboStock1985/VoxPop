"""``tools/gpu_window.py`` on fakes (SPEC §17.1, §17.8, §9.7.3; M0-PLAN D10, D11).

``run`` refuses: without the go-ahead flag, with another day's flag or another window's id, with a
flag that isn't a date, in fake mode, with a test lease directory, with an engine running, with
the lease busy, and when the guard reports the card shared (or, before any idle baseline, when
D11's test fails). A fake plan on fake hosts writes the evidence tree; after an injected ``cuda``
fault every later step is ``not_run`` with its reason, and GPU steps then wait for the owner's
decision and a canary. Also: a wedge keeps the lease, a hung host is never killed, an unfinished
step's folder is moved aside on a re-run, CPU-only steps run on a later day under the window's
go-ahead (D10), continuation windows, ``last-w<n>`` and ``report``.

Everything runs on the test root: the fake device's readings and process table, the scripted
kernel log, a test lease directory and fake hosts. An autouse guard fails a test that touches the
real lease directory, and the real machine (``nvidia-smi.exe``, PowerShell, the real lease, the
keeper process) can't be built here. Only fake hosts this test file started are ever killed (the
hung one, in its test).
"""
from __future__ import annotations

import fcntl
import json
import os
import threading
import time
from collections.abc import Callable, Iterator
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pytest
import soundfile as sf

from tests.helpers import procs
from tests.helpers.tools import load_tool
from voxpop_engine import (evidence, fake_device, gpu, guard, interop, lease, lifecycle)
from voxpop_engine import worker_client as wc
from voxpop_engine.config import Paths

gw = load_tool("gpu_window")

NOW = datetime(2026, 12, 10, 12, 0, tzinfo=timezone.utc)
TODAY = "20261210"
YESTERDAY = "20261209"
WINDOW = f"{TODAY}-w1"
SCALE = "0.05"
EN = "chatterbox-en"
BASELINE = {"measured_at": "2026-12-10T00:00:00.000Z", "used_mb": 500, "util_p95_pct": 5.0,
            "driver_version": "fake"}
COMFYUI = {"app": "ComfyUI", "pid": 9200, "side": "windows",
           "cmdline": "python.exe -s ComfyUI\\main.py"}


# ---------------------------------------------------------------------------
# Guards and the lab
# ---------------------------------------------------------------------------

@pytest.fixture(autouse=True)
def _real_lease_guard() -> Iterator[None]:
    real = lease.forbid_real_lease_dir()
    lease.clear_guard_hits()
    try:
        yield
    finally:
        hits = lease.guard_hits()
        lease.allow_paths(real)
        lease.clear_guard_hits()
    assert not hits, f"the real lease directory was touched: {hits}"


@pytest.fixture(autouse=True)
def _no_real_machine(monkeypatch: pytest.MonkeyPatch) -> None:
    """The real card, PowerShell and the keeper process are out of reach (§9.7.1)."""
    def refuse(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError("a T0 test reached the real machine")
    monkeypatch.setattr(gw, "real_machine", refuse)
    monkeypatch.setattr(gw, "spawn_keeper", refuse)
    monkeypatch.setattr(gpu, "real_readings", refuse)
    monkeypatch.setattr(interop, "run_powershell", refuse)


@pytest.fixture(autouse=True)
def _fake_time(monkeypatch: pytest.MonkeyPatch) -> None:
    """Fake hosts keep their default pace and bounds (a scaled-down load bound is too tight on
    a busy machine); only the window's settle runs at a twentieth of real time
    (``Machine.time_scale``)."""
    for name in ("VOXPOP_FAKE_TIME_SCALE", "VOXPOP_FAKE_SEC_PER_SEC", "VOXPOP_FAKE_CRASH_AT",
                 "CUDA_VISIBLE_DEVICES", "VOXPOP_GPU_WINDOW", "VOXPOP_GPU_LEASE_DIR"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(wc, "_code_sha256", None)


class FastClock:
    """Real time, with the guard's and D11's one-second waits cut a hundredfold."""

    def monotonic(self) -> float:
        return time.monotonic()

    def time(self) -> float:
        return time.time()

    def sleep(self, seconds: float) -> None:
        time.sleep(max(0.0, seconds) / 100)


class Lab:
    """Builds the fake machine for ``gpu_window.main`` and reads the evidence tree."""

    def __init__(self, paths: Paths) -> None:
        self.paths = paths
        self.device: dict[str, Any] = {}
        self.kept: list[tuple[int, str]] = []
        self.built = 0
        self.baseline: dict[str, Any] | None = None
        self.lease_wait_s = 2.0
        self.lines: list[str] = []
        self.set_device()

    def set_device(self, **fields: Any) -> None:
        self.device.update(fields)
        fake_device.write_device(self.paths.app_home, **self.device)

    def keep(self, fd: int, purpose: str) -> dict[str, Any]:
        self.kept.append((fd, purpose))
        return {"kept_by": "test", "purpose": purpose}

    def machine(self, home: Path, library: Path) -> Any:
        assert Path(home) == self.paths.app_home and Path(library) == self.paths.library_root
        self.built += 1
        fake = gpu.fake_readings(home)
        client = lease.LeaseClient(self.paths.lease_dir, fake=True)
        return gw.Machine(
            readings=gpu.GpuReadings(device=fake.device, windows=fake.windows, clock=FastClock()),
            scan=guard.FakeProcessScan.from_device(home),
            kernel=evidence.ScriptedKernelLog(home), lease=gw.WindowLease(client),
            engine=gw.EngineGate(lifecycle.EngineLock(lifecycle.lock_path(self.paths))),
            host_paths=self.paths, fake_hosts=True, time_scale=float(SCALE),
            lease_wait_s=self.lease_wait_s, telemetry_interval_s=0.02, host_exit_s=10.0,
            baseline=lambda: self.baseline, keep_lease=self.keep)

    def main(self, *args: str, env: dict[str, str] | None = None, now: datetime = NOW,
             plans: dict[str, Any] | None = None) -> int:
        argv = [*args, "--library", str(self.paths.library_root),
                "--home", str(self.paths.app_home)]
        return gw.main(argv, env={"VOXPOP_GPU_WINDOW": TODAY} if env is None else env,
                       now=lambda: now, machine_factory=self.machine,
                       plans=plans if plans is not None else {"w1": fake_plan()},
                       out=self.lines.append)

    def run(self, *args: str, **kwargs: Any) -> int:
        return self.main("run", *args, **kwargs)

    @property
    def windows(self) -> Path:
        return self.paths.library_root / "Lab" / "gpu-windows"

    def folder(self, window_id: str = WINDOW) -> Path:
        return self.windows / window_id

    def window(self, window_id: str = WINDOW) -> dict[str, Any]:
        return json.loads((self.folder(window_id) / "window.json").read_text())

    def step(self, name: str, window_id: str = WINDOW) -> dict[str, Any]:
        return json.loads((self.folder(window_id) / name / "step.json").read_text())

    def states(self, window_id: str = WINDOW) -> dict[str, str]:
        return {k: v["state"] for k, v in self.window(window_id)["steps"].items()}

    def lease_free(self) -> bool:
        fd = os.open(self.paths.lease_dir / lease.LOCK_NAME, os.O_RDWR | os.O_CREAT, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return False
        finally:
            os.close(fd)                  # closing drops a lock this probe took
        return True

    def engine_lock_free(self) -> bool:
        lock = lifecycle.EngineLock(lifecycle.lock_path(self.paths))
        try:
            lock.acquire()
        except lifecycle.EngineLockHeld:
            return False
        lock.release()
        return True

    def close(self) -> None:
        for fd, _ in self.kept:
            try:
                os.close(fd)
            except OSError:
                pass
        self.kept.clear()


@pytest.fixture
def lab(paths: Paths) -> Iterator[Lab]:
    lab = Lab(paths)
    try:
        yield lab
    finally:
        lab.close()
        procs.assert_none_left(paths.app_home)


# ---------------------------------------------------------------------------
# A fake plan
# ---------------------------------------------------------------------------

def gen(ctx: Any, name: str, text: str = "It was a bright cold day in April.") -> dict[str, Any]:
    return {"model_key": EN, "voice_key": None, "text": text, "language": "en-GB",
            "seed": 1234567, "params": {}, "out_wav": str(ctx.scratch / f"{name}.wav")}


def add_kmsg(home: Path, line: str) -> None:
    dev = fake_device.read_device(home)
    dev["kmsg"] = [*dev["kmsg"], line]
    fake_device.write_device(home, **dev)


def step_preflight(ctx: Any) -> None:
    ctx.measure(confirmations="fake")


async def step_smoke(ctx: Any) -> None:
    host = ctx.host("chatterbox")
    await host.load(EN)
    note = lease.read_holder_note(ctx.machine.lease.directory)
    ctx.measure(holder_purpose=None if note is None else note.purpose)
    add_kmsg(ctx.machine.host_paths.app_home, "NVRM: a fake kernel line during smoke")
    done = await host.generate(gen(ctx, "g01"))
    ctx.measure(rtf=done.get("rtf"))
    ctx.save_output(ctx.scratch / "g01.wav", "g01")


async def step_boom(ctx: Any) -> None:
    host = ctx.host("chatterbox")
    await host.load(EN)
    await host.generate(gen(ctx, "g02"), fault=[{"name": "cuda", "value": 0.2}])
    raise AssertionError("a fatal CUDA error must end the step")


async def step_hang(ctx: Any) -> None:
    host = ctx.host("chatterbox")
    await host.load(EN)
    await host.generate(gen(ctx, "h01", text="Hi."), fault=[{"name": "hang"}], max_hold_s=1.0)
    raise AssertionError("a hung host must end the step")


async def step_line(ctx: Any) -> None:
    host = ctx.host("chatterbox")
    await host.load(EN)
    await host.generate(gen(ctx, "c01", text="A short check."))
    ctx.save_output(ctx.scratch / "c01.wav", "c01")


def step_quiet(ctx: Any) -> None:
    ctx.measure(quiet=True)


def never(ctx: Any) -> None:
    raise AssertionError(f"{ctx.step.name} must not run")


def fake_plan(*, after_gpu: Callable[..., Any] = never, after_cpu: Callable[..., Any] = never,
              boom: Callable[..., Any] = step_boom,
              canary: Callable[..., Any] | None = None) -> Any:
    S = gw.Step
    return gw.Plan("w1", "A fake window", (
        S("preflight", "fake confirmations", 1, gate=True, body=step_preflight),
        S("smoke", "one line on a fake host", 1, gpu=True, body=step_smoke),
        S("boom", "a line with a cuda fault", 1, gpu=True, body=boom),
        S("after_gpu", "a GPU step after the fault", 1, gpu=True, body=after_gpu),
        S("after_cpu", "a CPU step after the fault", 1, later_ok=True, body=after_cpu),
    ), canary=None if canary is None else S("canary", "the canary", 1, gpu=True, body=canary))


def cpu_plan(**bodies: Callable[..., Any]) -> Any:
    """Steps without hosts: quick."""
    S = gw.Step
    return gw.Plan("w1", "A quick window", (
        S("preflight", "fake confirmations", 1, gate=True, body=step_preflight),
        S("a", "a CPU step", 1, body=bodies.get("a", step_quiet)),
        S("k", "a later-ok CPU step", 1, later_ok=True, body=bodies.get("k", step_quiet)),
        S("g", "a GPU step with no host", 1, gpu=True, body=bodies.get("g", step_quiet)),
    ))


# ---------------------------------------------------------------------------
# Refusals (§17.1, §17.8, §9.7.3)
# ---------------------------------------------------------------------------

REFUSALS = [
    ("no_go_ahead", {}, WINDOW, []),
    ("stale_go_ahead", {"VOXPOP_GPU_WINDOW": YESTERDAY}, f"{YESTERDAY}-w1", []),
    ("bad_go_ahead", {"VOXPOP_GPU_WINDOW": WINDOW}, WINDOW, []),
    ("wrong_window", {"VOXPOP_GPU_WINDOW": TODAY}, f"{YESTERDAY}-w1", []),
    ("wrong_window", {"VOXPOP_GPU_WINDOW": TODAY}, "20261211-w1", []),
    ("fake_mode", {"VOXPOP_GPU_WINDOW": TODAY}, WINDOW, ["--fake"]),
    ("fake_mode", {"VOXPOP_GPU_WINDOW": TODAY, "VOXPOP_FAKE_TIME_SCALE": SCALE}, WINDOW, []),
    ("test_lease_dir", {"VOXPOP_GPU_WINDOW": TODAY, "VOXPOP_GPU_LEASE_DIR": "/tmp/vp-x"},
     WINDOW, []),
    ("plan_mismatch", {"VOXPOP_GPU_WINDOW": TODAY}, f"{TODAY}-w2", []),
    ("usage", {"VOXPOP_GPU_WINDOW": TODAY}, WINDOW, ["--reply", "yes", "--reply-at", "noon"]),
    ("usage", {"VOXPOP_GPU_WINDOW": TODAY}, WINDOW, ["--from", "smoke", "--only", "boom"]),
    ("usage", {"VOXPOP_GPU_WINDOW": TODAY}, WINDOW, ["--only", "no_such_step"]),
]


@pytest.mark.parametrize(("code", "env", "window", "extra"), REFUSALS,
                         ids=[f"{r[0]}-{i}" for i, r in enumerate(REFUSALS)])
def test_run_refuses_before_building_anything(lab: Lab, capsys: pytest.CaptureFixture[str],
                                              code: str, env: dict[str, str], window: str,
                                              extra: list[str]) -> None:
    assert lab.run("--window", window, "--plan", "w1", *extra, env=env) == gw.EXIT_REFUSED
    assert f"refused ({code})" in capsys.readouterr().err
    assert lab.built == 0                       # no lease, no guard, no host, no engine lock
    assert not lab.windows.exists()


def test_run_refuses_when_the_guard_reports_the_card_shared(
        lab: Lab, capsys: pytest.CaptureFixture[str]) -> None:
    lab.baseline = dict(BASELINE)
    lab.set_device(foreign_used_mb=6000, foreign_procs=[COMFYUI])
    assert lab.run("--window", WINDOW, "--plan", "w1") == gw.EXIT_REFUSED
    err = capsys.readouterr().err
    assert "refused (card_busy)" in err and "shared" in err and "ComfyUI" in err
    assert not lab.windows.exists()             # nothing is written for a refused new window
    assert lab.lease_free() and lab.engine_lock_free()


def test_run_refuses_with_an_engine_running(lab: Lab, capsys: pytest.CaptureFixture[str]) -> None:
    engine = lifecycle.EngineLock(lifecycle.lock_path(lab.paths))
    engine.acquire()
    try:
        assert lab.run("--window", WINDOW, "--plan", "w1") == gw.EXIT_REFUSED
    finally:
        engine.release()
    assert "refused (engine_running)" in capsys.readouterr().err
    assert not lab.windows.exists() and lab.lease_free()


def test_run_refuses_when_the_lease_stays_busy(lab: Lab,
                                              capsys: pytest.CaptureFixture[str]) -> None:
    lab.lease_wait_s = 0.3
    fd = os.open(lab.paths.lease_dir / lease.LOCK_NAME, os.O_RDWR | os.O_CREAT, 0o600)
    fcntl.flock(fd, fcntl.LOCK_EX)              # another app's section
    try:
        assert lab.run("--window", WINDOW, "--plan", "w1") == gw.EXIT_REFUSED
    finally:
        os.close(fd)
    assert "refused (lease_busy)" in capsys.readouterr().err
    assert not lab.windows.exists() and lab.engine_lock_free()


@pytest.mark.parametrize(("windows_used_mb", "apps", "ok"),
                         [(3000, [], True), (5000, [], False), (3000, [COMFYUI], False)])
def test_before_any_baseline_d11_decides(lab: Lab, capsys: pytest.CaptureFixture[str],
                                         windows_used_mb: int, apps: list[dict[str, Any]],
                                         ok: bool) -> None:
    lab.set_device(windows_used_mb=windows_used_mb, foreign_procs=apps)
    code = lab.run("--window", WINDOW, "--plan", "w1", plans={"w1": cpu_plan()})
    if not ok:
        assert code == gw.EXIT_REFUSED and "refused (card_busy)" in capsys.readouterr().err
        assert not lab.windows.exists()
        return
    assert code == gw.EXIT_OK
    guard_check = lab.window()["runs"][0]["start_checks"]["guard"]
    assert guard_check["ok"] and guard_check["fallback"]
    assert guard_check["windows_used_mb"] == [windows_used_mb] * guard.SAMPLES


@pytest.mark.parametrize(("baseline", "fallback"), [
    (BASELINE, False),                                          # the guard itself says clear
    ({**BASELINE, "driver_version": "an older driver"}, True),  # stale: D11's test instead
])
def test_with_a_baseline_the_guard_decides(lab: Lab, baseline: dict[str, Any],
                                           fallback: bool) -> None:
    lab.baseline = dict(baseline)
    lab.set_device(windows_used_mb=600)
    assert lab.run("--window", WINDOW, "--plan", "w1", plans={"w1": cpu_plan()}) == gw.EXIT_OK
    check = lab.window()["runs"][0]["start_checks"]["guard"]
    assert (check["ok"], check["verdict"], check["fallback"]) == (True, "clear", fallback)
    assert ("stale" in (check["record"]["reason"] or "")) == fallback


def test_the_plans_follow_spec_17_4_and_17_5(lab: Lab) -> None:
    w1, w2 = gw.PLANS["w1"], gw.PLANS["w2"]
    assert w1.names() == ["preflight", "idle_baseline", "parity_smoke", "golden_a", "golden_b",
                          "known_bad", "nq_gpu", "nq_cpu", "v2_smoke", "wrap_up"]
    assert w2.names() == ["preflight", "spike_chatterbox_v3", "spike_qwen3tts", "spike_voxcpm2",
                          "spike_zonos3_cuda", "spike_zonos3_ggml", "judge", "wrap_up"]
    assert [s.name for s in w1.steps if s.gpu] == ["parity_smoke", "golden_a", "golden_b",
                                                   "nq_gpu", "v2_smoke"]
    assert all(s.name.startswith("spike_") for s in w2.steps if s.gpu)
    for plan in (w1, w2):
        assert plan.steps[0].gate and plan.steps[0].name == "preflight"
        assert all(s.unit for s in plan.steps if s.body is None)
    # The skeleton runs on fakes: unbuilt steps end not_run and touch nothing (no lease taken).
    assert lab.run("--window", WINDOW, "--plan", "w1", plans=gw.PLANS) == gw.EXIT_STOPPED
    states = lab.states()
    assert set(states.values()) == {gw.NOT_RUN}
    assert "not built yet" in lab.window()["steps"]["preflight"]["reason"]
    assert "not reached" in lab.window()["steps"]["parity_smoke"]["reason"]
    assert "lease" not in lab.window()["runs"][0]["start_checks"]


def test_the_lease_purpose_names_the_window_and_step() -> None:
    assert gw.lease_purpose(WINDOW, "parity_smoke") == "gpu_window:20261210-w1:parity_smoke"
    long = gw.lease_purpose("20261210-w2b", "spike_chatterbox_v3")
    assert len(long) == lease.TEXT_MAX and long.startswith("gpu_window:20261210-w2b:spike_")


# ---------------------------------------------------------------------------
# The evidence tree and the stop rules (§17.1, §17.8)
# ---------------------------------------------------------------------------

def test_a_fake_plan_writes_the_evidence_tree_and_not_run_after_a_cuda_fault(lab: Lab) -> None:
    code = lab.run("--window", WINDOW, "--plan", "w1", "--reply", "Go ahead (a test's words).",
                   "--reply-at", "2026-12-10T11:59:00.000Z")
    assert code == gw.EXIT_STOPPED
    folder = lab.folder()
    win = lab.window()

    # window.json: the plan, the go-ahead, machine facts, step states, the incident, times.
    assert (win["schema"], win["window_id"], win["plan"]) == (1, WINDOW, "w1")
    assert [s["step"] for s in win["plan_steps"]] == fake_plan().names()
    assert win["go_ahead"]["value"] == TODAY
    assert win["go_ahead"]["reply"] == "Go ahead (a test's words)."
    assert win["go_ahead"]["reply_at"] == "2026-12-10T11:59:00.000Z"
    assert win["machine"]["fake_hosts"] is True and win["machine"]["windows"]["name"] == "fake"
    assert lab.states() == {"preflight": "pass", "smoke": "pass", "boom": "fail",
                            "after_gpu": "not_run", "after_cpu": "not_run"}
    [incident] = win["incidents"]
    assert (incident["kind"], incident["step"], incident["outcome"]) == ("cuda_error", "boom",
                                                                         "open")
    assert incident["settle"]["result"] == "settled"
    assert incident["id"] in win["steps"]["boom"]["reason"]
    assert win["steps"]["boom"]["incident"] == incident["id"]
    for name in ("after_gpu", "after_cpu"):
        reason = win["steps"][name]["reason"]
        assert reason.startswith("not reached: device incident " + incident["id"])
        assert "the owner decides whether to continue after a canary" in reason
        assert not (folder / name).exists()     # never started: no folder
    assert win["stopped"]["kind"] == "device_incident" and win["stopped"]["step"] == "boom"
    assert win["stopped"]["incident"] == incident["id"]
    [run] = win["runs"]
    assert run["exit"] == gw.EXIT_STOPPED and run["finished_at"]
    assert run["steps"] == ["preflight", "smoke", "boom", "after_gpu", "after_cpu"]
    assert run["start_checks"]["lease"]["purpose"] == "gpu_window:20261210-w1:start_check"
    assert run["start_checks"]["guard"]["ok"] and run["start_checks"]["guard"]["fallback"]

    # The smoke step: under the lease with its purpose, the guard before the context, the FLAC.
    purpose = "gpu_window:20261210-w1:smoke"
    smoke = lab.step("smoke")
    assert (smoke["schema"], smoke["state"], smoke["reason"]) == (1, "pass", None)
    assert smoke["started_at"] < smoke["finished_at"]
    assert smoke["lease"]["purpose"] == purpose and smoke["lease"]["outcome"] == "acquired"
    assert smoke["lease"]["wait_s"] >= 0 and smoke["lease"]["hold_s"] > 0
    assert smoke["lease"]["released_at"] and not smoke["lease"]["kept"]
    assert smoke["measurements"]["holder_purpose"] == purpose
    [check] = smoke["guard"]
    assert (check["trigger"], check["host"], check["ok"], check["fallback"]) == \
        ("context", "chatterbox", True, True)
    [output] = smoke["outputs"]
    assert output["file"] == "g01.flac" and output["clipped"] is False
    info = sf.info(str(folder / "smoke" / "g01.flac"))
    assert (info.format, info.subtype) == ("FLAC", "PCM_24")
    assert info.samplerate == output["sample_rate"] and info.frames == output["frames"]
    assert smoke["settle"]["result"] == "settled"
    assert [h["host"] for h in smoke["hosts"]] == ["chatterbox"]
    hosts_log = (folder / "smoke" / "logs" / "hosts.log").read_text()
    assert "chatterbox" in hosts_log
    assert "NVRM: a fake kernel line during smoke" in \
        (folder / "smoke" / "logs" / "kernel.log").read_text()

    # The boom step: failed by the device incident, hosts stopped, VRAM settled, lease released.
    boom = lab.step("boom")
    assert boom["state"] == "fail" and boom["incident"] == incident["id"]
    assert "cuda_error" in boom["reason"]
    assert [e["code"] for e in boom["errors"]] == ["cuda"]
    assert boom["settle"]["result"] == "settled" and boom["lease"]["hold_s"] > 0
    assert boom["hosts"][0]["returncode"] is not None

    # telemetry.jsonl: about one line a second (here faster), the card, WSL and the lease.
    lines = [json.loads(x) for x in (folder / "telemetry.jsonl").read_text().splitlines()]
    assert len(lines) >= 5
    assert {"at", "run", "step", "win", "win_error", "wsl", "wsl_error", "lease"} <= set(lines[0])
    assert any(x["step"] == "smoke" and (x["lease"]["holder"] or {}).get("purpose") == purpose
               for x in lines)
    assert any(x["wsl"] and x["wsl"]["used_mb"] > 0 for x in lines)   # a host's reservation
    assert (folder / "kernel").is_dir()

    # Nothing left behind: the lease and the engine lock are free, no host runs.
    assert lab.lease_free() and lab.engine_lock_free()
    assert lab.kept == []
    assert any(line.startswith("boom: fail") for line in lab.lines)


def test_a_stopped_window_waits_for_the_owner_and_a_canary(lab: Lab,
                                                           capsys: pytest.CaptureFixture[str]
                                                           ) -> None:
    assert lab.run("--window", WINDOW, "--plan", "w1") == gw.EXIT_STOPPED
    incident = lab.window()["incidents"][0]["id"]

    # GPU steps wait for the owner; without a canary they can't continue.
    assert lab.run("--window", WINDOW) == gw.EXIT_REFUSED
    assert "refused (window_stopped)" in capsys.readouterr().err
    assert lab.run("--window", WINDOW, "--continue-after-incident") == gw.EXIT_REFUSED
    assert "refused (no_canary)" in capsys.readouterr().err

    # A CPU-only step may still run (it doesn't touch the card).
    plan = fake_plan(after_cpu=step_quiet, after_gpu=step_quiet, canary=step_line)
    assert lab.run("--window", WINDOW, "--only", "after_cpu", plans={"w1": plan}) == gw.EXIT_OK
    assert lab.window()["stopped"]["kind"] == "device_incident"

    # A canary that fails keeps the window stopped.
    def failing_canary(ctx: Any) -> None:
        raise gw.StepFailed("the canary's line was silent")

    failing = fake_plan(after_cpu=step_quiet, after_gpu=never, canary=failing_canary)
    assert lab.run("--window", WINDOW, "--continue-after-incident",
                   plans={"w1": failing}) == gw.EXIT_STOPPED
    win = lab.window()
    assert win["incidents"][0]["outcome"] == "paused_canary"
    assert (win["stopped"]["kind"], win["stopped"]["incident"]) == ("device_incident", incident)
    assert "the canary didn't pass" in win["steps"]["after_gpu"]["reason"]

    # The owner continues: the canary runs first, then the steps not reached.
    assert lab.run("--window", WINDOW, "--continue-after-incident",
                   plans={"w1": plan}) == gw.EXIT_OK
    win = lab.window()
    assert win["stopped"] is None
    assert win["incidents"][0]["outcome"] == "recovered"
    assert win["incidents"][0]["canary"]["step"] == "canary"
    assert lab.step("canary")["state"] == "pass"
    assert lab.step("canary")["lease"]["purpose"] == "gpu_window:20261210-w1:canary"
    assert win["runs"][-1]["steps"] == ["canary", "after_gpu"]
    assert lab.states()["after_gpu"] == "pass" and lab.states()["boom"] == "fail"
    assert incident == win["incidents"][0]["id"]
    assert lab.lease_free()


def test_a_wedge_keeps_the_lease_for_the_owner(lab: Lab) -> None:
    async def boom_and_stuck(ctx: Any) -> None:
        lab.set_device(settle=False)            # this host's VRAM never comes back
        await step_boom(ctx)

    plan = fake_plan(boom=boom_and_stuck)
    assert lab.run("--window", WINDOW, "--plan", "w1", plans={"w1": plan}) == gw.EXIT_WEDGED
    win = lab.window()
    assert win["stopped"]["kind"] == "wedged" and "restart WSL" in win["stopped"]["reason"]
    assert win["stopped"]["keeper"] == {"kept_by": "test",
                                        "purpose": "gpu_window:20261210-w1:wedged"}
    assert win["incidents"][0]["outcome"] == "wedged"
    assert lab.step("boom")["settle"]["result"] == "vram_not_returned"
    assert lab.step("boom")["lease"]["kept"] is True
    assert lab.states()["after_gpu"] == "not_run"
    assert [p for _, p in lab.kept] == ["gpu_window:20261210-w1:wedged"]
    assert not lab.lease_free()                 # held through the kept OFD ...
    lab.close()
    assert lab.lease_free()                     # ... until it is closed


def test_a_host_error_that_is_no_stop_rule_fails_only_its_step(lab: Lab) -> None:
    async def oom(ctx: Any) -> None:
        host = ctx.host("chatterbox")
        await host.load(EN)
        await host.generate(gen(ctx, "o1"), fault=[{"name": "oom"}])   # not fatal

    S = gw.Step
    plan = gw.Plan("w1", "oom", (S("preflight", "ok", 1, gate=True, body=step_preflight),
                                 S("boom", "an oom", 1, gpu=True, body=oom),
                                 S("after_gpu", "runs", 1, gpu=True, body=step_quiet)))
    assert lab.run("--window", WINDOW, "--plan", "w1", plans={"w1": plan}) == gw.EXIT_FAILED
    win = lab.window()
    assert lab.states() == {"preflight": "pass", "boom": "fail", "after_gpu": "pass"}
    assert win["stopped"] is None and win["incidents"] == []
    assert win["steps"]["boom"]["reason"].startswith("oom: ")
    assert [e["code"] for e in lab.step("boom")["errors"]] == ["oom"]
    assert lab.lease_free()


def test_the_keeper_holds_the_kept_ofd_until_stopped(lab: Lab, tmp_path: Path) -> None:
    """The wedge keeper's work (``hold_lease``), in a thread on the test lease: it takes over
    the holder note on the same OFD, holds the lock, and releases it when stopped."""
    window = gw.WindowLease(lease.LeaseClient(lab.paths.lease_dir, fake=True))
    fd, wait = window.acquire(gw.lease_purpose(WINDOW, "boom"), 1.0)
    assert fd is not None and wait.acquired
    purpose = gw.lease_purpose(WINDOW, gw.WEDGED_PURPOSE)
    stop = threading.Event()
    result: list[int] = []
    keeper = threading.Thread(target=lambda: result.append(gw.hold_lease(
        lease.LeaseClient(lab.paths.lease_dir, fake=True), fd, purpose, stop)))
    keeper.start()
    try:
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            note = lease.read_holder_note(lab.paths.lease_dir)
            if note is not None and note.purpose == purpose:
                break
            time.sleep(0.02)
        assert note is not None and note.purpose == purpose
        assert not lab.lease_free()
    finally:
        stop.set()
        keeper.join(10)
    assert result == [0] and lab.lease_free()
    assert lease.read_holder_note(lab.paths.lease_dir) is None
    os.close(fd)
    other = tmp_path / "not-the-lease"
    other.write_text("")
    other_fd = os.open(other, os.O_RDWR)
    try:
        assert gw.hold_lease(lease.LeaseClient(lab.paths.lease_dir, fake=True), other_fd,
                             purpose, threading.Event()) == 1
    finally:
        os.close(other_fd)


def test_a_hung_host_is_never_killed(lab: Lab) -> None:
    plan = fake_plan(boom=step_hang)
    try:
        assert lab.run("--window", WINDOW, "--plan", "w1", plans={"w1": plan}) == \
            gw.EXIT_STOPPED
        win = lab.window()
        assert win["stopped"]["kind"] == "hung" and win["stopped"]["step"] == "boom"
        assert win["incidents"] == []           # hung isn't a device incident (§10.9.1)
        assert lab.states()["after_gpu"] == "not_run"
        assert "the owner decides whether to continue" in win["steps"]["after_gpu"]["reason"]
        assert lab.step("boom")["lease"]["kept"] is True
        left = procs.find(lab.paths.app_home)
        assert left and all(p.fake for p in left)   # the hung host still runs ...
        assert not lab.lease_free()                  # ... and holds the lease
    finally:
        procs.kill_fake(lab.paths.app_home)          # a host this test started
    deadline = time.monotonic() + 10
    while not lab.lease_free() and time.monotonic() < deadline:
        time.sleep(0.05)
    assert lab.lease_free()


def test_a_guard_that_finds_another_app_before_a_context_stops_the_window(lab: Lab) -> None:
    async def smoke_then_comfyui(ctx: Any) -> None:
        lab.set_device(foreign_procs=[COMFYUI])     # ComfyUI starts mid-window
        await step_smoke(ctx)

    plan = fake_plan(boom=never)
    plan = gw.Plan("w1", plan.title, (plan.steps[0], gw.Step(
        "smoke", "one line", 1, gpu=True, body=smoke_then_comfyui), *plan.steps[2:]))
    assert lab.run("--window", WINDOW, "--plan", "w1", plans={"w1": plan}) == gw.EXIT_STOPPED
    win = lab.window()
    assert win["stopped"]["kind"] == "guard"
    assert lab.states()["smoke"] == "not_run" and "ComfyUI" in win["steps"]["smoke"]["reason"]
    assert lab.states()["boom"] == "not_run"
    assert lab.step("smoke")["guard"][0]["ok"] is False
    assert lab.lease_free()


# ---------------------------------------------------------------------------
# Re-runs, later days and continuations (D10)
# ---------------------------------------------------------------------------

def test_a_rerun_moves_an_unfinished_step_aside(lab: Lab) -> None:
    plans = {"w1": cpu_plan()}
    assert lab.run("--window", WINDOW, "--plan", "w1", plans=plans) == gw.EXIT_OK
    assert set(lab.states().values()) == {"pass"}
    # A run cut off inside step a: window.json says running, its folder is half written.
    record = lab.window()
    record["steps"]["a"]["state"] = "running"
    (lab.folder() / "window.json").write_text(json.dumps(record))
    (lab.folder() / "a" / "half.txt").write_text("cut off")
    assert lab.run("--window", WINDOW, plans=plans) == gw.EXIT_OK      # resumes: a only
    win = lab.window()
    assert win["runs"][-1]["steps"] == ["a"]
    assert (lab.folder() / "a.aside-1" / "half.txt").read_text() == "cut off"
    assert [(x["dir"], x["state"]) for x in win["steps"]["a"]["aside"]] == [("a.aside-1",
                                                                             "running")]
    assert lab.step("a")["state"] == "pass" and not (lab.folder() / "a" / "half.txt").exists()
    # A finished step run again is moved aside too: nothing is deleted.
    assert lab.run("--window", WINDOW, "--only", "a", plans=plans) == gw.EXIT_OK
    assert (lab.folder() / "a.aside-2" / "step.json").exists()
    # Every step ended: nothing to run.
    assert lab.run("--window", WINDOW, plans=plans) == gw.EXIT_OK
    assert "nothing to run" in lab.lines[-1]


def test_gpu_steps_run_only_after_the_windows_gate_passed(
        lab: Lab, capsys: pytest.CaptureFixture[str]) -> None:
    def failing(ctx: Any) -> None:
        raise gw.StepFailed("the owner kit didn't pass")

    assert lab.run("--window", WINDOW, "--plan", "w1", "--only", "g",
                   plans={"w1": cpu_plan()}) == gw.EXIT_REFUSED
    assert "refused (gate_not_passed)" in capsys.readouterr().err
    assert lab.built == 0
    bad = gw.Plan("w1", "gate fails", (gw.Step("preflight", "fails", 1, gate=True, body=failing),
                                       *cpu_plan().steps[1:]))
    assert lab.run("--window", WINDOW, "--plan", "w1", "--only", "preflight",
                   plans={"w1": bad}) == gw.EXIT_STOPPED
    assert lab.window()["stopped"]["kind"] == "gate"
    assert lab.run("--window", WINDOW, "--only", "g", plans={"w1": bad}) == gw.EXIT_REFUSED
    assert "preflight step hasn't passed (fail)" in capsys.readouterr().err
    assert lab.run("--window", WINDOW, "--only", "preflight",
                   plans={"w1": cpu_plan()}) == gw.EXIT_OK
    assert lab.window()["stopped"] is None
    assert lab.run("--window", WINDOW, "--only", "g", plans={"w1": cpu_plan()}) == gw.EXIT_OK
    assert lab.step("g")["lease"]["purpose"] == "gpu_window:20261210-w1:g"


def test_cpu_only_steps_run_on_a_later_day_under_the_windows_go_ahead(
        lab: Lab, capsys: pytest.CaptureFixture[str]) -> None:
    plans = {"w1": cpu_plan()}
    yesterday = NOW - timedelta(days=1)
    assert lab.run("--window", f"{YESTERDAY}-w1", "--plan", "w1", plans=plans, now=yesterday,
                   env={"VOXPOP_GPU_WINDOW": YESTERDAY}) == gw.EXIT_OK
    # Today, under today's flag: the later-ok step runs in yesterday's window ...
    assert lab.run("--window", "last-w1", "--only", "k", plans=plans) == gw.EXIT_OK
    win = lab.window(f"{YESTERDAY}-w1")
    assert win["runs"][-1]["go_ahead"] == TODAY and win["go_ahead"]["value"] == YESTERDAY
    assert (lab.folder(f"{YESTERDAY}-w1") / "k.aside-1").is_dir()
    # ... but a GPU step, or any step not marked later_ok, doesn't.
    for args in (["--only", "g"], ["--only", "a"], ["--from", "k"]):
        assert lab.run("--window", "last-w1", *args, plans=plans) == gw.EXIT_REFUSED
        assert "refused (wrong_window)" in capsys.readouterr().err
    # A window without a recorded go-ahead can't run them on a later day either.
    folder = lab.windows / "20261208-w1"
    gw.WindowRecord.create(folder, "20261208-w1", cpu_plan(), continues=None)
    assert lab.run("--window", "20261208-w1", "--only", "k", plans=plans) == gw.EXIT_REFUSED
    assert "no recorded go-ahead" in capsys.readouterr().err


def test_a_continuation_window_runs_its_own_preflight_and_the_rest(lab: Lab) -> None:
    plans = {"w1": cpu_plan()}
    assert lab.run("--window", WINDOW, "--plan", "w1", "--only", "preflight",
                   plans=plans) == gw.EXIT_OK
    assert lab.run("--window", WINDOW, "--only", "a", plans=plans) == gw.EXIT_OK
    tomorrow = NOW + timedelta(days=1)
    flag = {"VOXPOP_GPU_WINDOW": "20261211"}
    assert lab.run("--window", "20261211-w1b", "--plan", "w1", plans=plans, now=tomorrow,
                   env=flag) == gw.EXIT_OK
    part = lab.window("20261211-w1b")
    assert part["continues"] == WINDOW
    assert part["runs"][0]["steps"] == ["preflight", "k", "g"]     # a ended in the first part
    assert gw.resolve_window(lab.paths.library_root, "last-w1", must_exist=True) == \
        "20261211-w1b"
    assert gw.chain(lab.paths.library_root, "20261211-w1b") == [WINDOW, "20261211-w1b"]


def test_window_ids_and_last_wn(lab: Lab) -> None:
    root = lab.paths.library_root
    for window_id in ("20261208-w1c", "20261209-w1", "20261210-w1", "20261210-w1b",
                      "20261210-w2"):
        (gw.windows_dir(root) / window_id).mkdir(parents=True)
    (gw.windows_dir(root) / "notes").mkdir()
    assert gw.existing_windows(root, 1) == ["20261208-w1c", "20261209-w1", "20261210-w1",
                                            "20261210-w1b"]
    assert gw.resolve_window(root, "last-w1", must_exist=False) == "20261210-w1b"
    assert gw.resolve_window(root, "last-w2", must_exist=False) == "20261210-w2"
    assert gw.previous_part(root, "20261211-w1b") == "20261210-w1b"
    assert gw.previous_part(root, "20261211-w1") is None
    for bad, code in (("last-w3", "no_window"), ("2026121-w1", "usage"),
                      ("20261310-w1", "usage"), ("20261210-w0", "usage"),
                      ("20261210-w1", "no_window")):
        with pytest.raises(gw.Refused) as info:
            gw.resolve_window(root, bad, must_exist=True)
        assert info.value.code == code


# ---------------------------------------------------------------------------
# report
# ---------------------------------------------------------------------------

def test_report_drafts_the_research_note(lab: Lab, tmp_path: Path) -> None:
    assert lab.run("--window", WINDOW, "--plan", "w1", "--reply", "Yes, go.") == \
        gw.EXIT_STOPPED
    incident = lab.window()["incidents"][0]["id"]
    note = tmp_path / "2026-12-10-gpu-window-1.md"
    assert lab.main("report", "--window", "last-w1", "--out", str(note)) == gw.EXIT_OK
    text = note.read_text()
    assert text.startswith("# GPU window 1: A fake window")
    for heading in ("## Summary", "## Steps", "## Measurements", "## Decisions", "## Incidents",
                    "## Owner time used", "## Evidence"):
        assert heading in text
    assert '"Yes, go."' in text
    assert f"| {WINDOW} | `boom` | fail |" in text
    assert f"| {WINDOW} | `after_gpu` | not_run |" in text
    assert f"`{incident}` | cuda_error | `boom`" in text
    assert "telemetry.jsonl" in text and "1 FLAC files, 0 with clipping" in text
    # An existing note is left alone; the fresh draft goes into the window's folder.
    note.write_text("edited by hand\n")
    assert lab.main("report", "--window", WINDOW, "--out", str(note)) == gw.EXIT_OK
    assert note.read_text() == "edited by hand\n"
    assert (lab.folder() / "note-draft.md").read_text().startswith("# GPU window 1")
    assert lab.main("report", "--window", WINDOW, "--out", str(note), "--force") == gw.EXIT_OK
    assert note.read_text().startswith("# GPU window 1")


def test_report_refuses_a_window_that_does_not_exist(lab: Lab,
                                                     capsys: pytest.CaptureFixture[str]) -> None:
    assert lab.main("report", "--window", "last-w1") == gw.EXIT_REFUSED
    assert "refused (no_window)" in capsys.readouterr().err
