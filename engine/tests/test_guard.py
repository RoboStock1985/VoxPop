"""The foreign-GPU guard and the other-apps table (SPEC §10.8.1-§10.8.5, §10.8.7, §10.11.1).

Everything runs on fixtures: process tables (``fixtures/guard/tables.json``), scripted Windows
samples (``scenarios.json``), PowerShell output (``powershell.json``) and ``/proc/net/tcp`` text.
An autouse guard refuses any real ``nvidia-smi``/``nvidia-smi.exe`` or PowerShell start. The only
real ``/proc`` reads are of this test process itself.

The sister app is named only through ``foreign_apps``' constants and the fixtures (copy hygiene).
"""
from __future__ import annotations

import json
import os
from collections.abc import Callable, Iterator, Mapping, Sequence
from pathlib import Path
from typing import Any

import pytest

from voxpop_engine import fake_device, foreign_apps as fa, gpu, guard as g, interop
from voxpop_engine.foreign_apps import ProcInfo
from voxpop_engine.gpu import GpuReadings, Unreadable

FIX = Path(__file__).parent / "fixtures" / "guard"
IDENTITY = (2049, 424242)
TABLES: dict[str, Any] = json.loads((FIX / "tables.json").read_text(encoding="utf-8"))
SCEN: dict[str, Any] = json.loads((FIX / "scenarios.json").read_text(encoding="utf-8"))
PS: dict[str, Any] = json.loads((FIX / "powershell.json").read_text(encoding="utf-8"))["cases"]
BASELINE: dict[str, Any] = SCEN["baseline"]
DRIVER: str = SCEN["driver_version"]


def table(name: str) -> list[dict[str, Any]]:
    return [dict(r) for r in TABLES["base"] + TABLES["tables"][name]]


@pytest.fixture(autouse=True)
def _no_real_tools(monkeypatch: pytest.MonkeyPatch) -> None:
    """The guard's tests never start nvidia-smi, nvidia-smi.exe or PowerShell."""
    def refuse(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError(f"a real tool was started: {args!r}")
    monkeypatch.setattr(interop, "run_powershell", refuse)
    monkeypatch.setattr(gpu, "run_helper", refuse)


# ---------------------------------------------------------------------------
# Scripted readings
# ---------------------------------------------------------------------------

class FakeClock:
    def __init__(self) -> None:
        self.now = 1000.0
        self.sleeps: list[float] = []

    def monotonic(self) -> float:
        return self.now

    def time(self) -> float:
        return 1_765_188_000.0 + self.now

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds


class ScriptedWindows:
    """``WindowsGpu`` with scripted samples ([used, util] or "fail"), compute apps and driver."""

    def __init__(self, samples: Sequence[Any] = (), compute: Any = (), driver: str = DRIVER) -> None:
        self.samples = list(samples)
        self.compute = compute
        self.driver = driver
        self.sampled = 0
        self.version_calls = 0

    def sample(self) -> Any:
        item = self.samples[self.sampled % len(self.samples)] if self.samples else "fail"
        self.sampled += 1
        if item == "fail":
            return Unreadable("nvidia-smi.exe exited with 9: scripted failure")
        return gpu.WindowsSample(used_mb=item[0], total_mb=32607, util_pct=item[1])

    def compute_apps(self) -> Any:
        if self.compute == "fail":
            return Unreadable("nvidia-smi.exe timed out")
        return [gpu.ComputeApp(pid=c["pid"], process_name=c["process_name"], used_mb=c["used_mb"])
                for c in self.compute]

    def versions(self) -> Any:
        self.version_calls += 1
        if self.driver == "fail":
            return Unreadable("nvidia-smi.exe is not available")
        return gpu.WindowsVersions(name="NVIDIA GeForce RTX 5090", driver_version=self.driver,
                                   vbios_version="98.02.2E.00.01")

    def open_stream(self, interval_ms: int = 3000) -> Any:
        raise AssertionError("the guard never opens the stream")


class ScriptedDevice:
    def __init__(self, used: int | None = 4000) -> None:
        self.used = used
        self.reads = 0

    def read(self) -> Any:
        self.reads += 1
        if self.used is None:
            return Unreadable("nvidia-smi exited with 9")
        return gpu.GpuMemory(total_mb=32607, used_mb=self.used, free_mb=32607 - self.used)

    def versions(self) -> Any:
        return gpu.WslVersions(smi_version="fake", driver_version=DRIVER, cuda_version="13.0")


def make_guard(records: Any, *, samples: Sequence[Any] = ((1900, 3),), compute: Any = (),
               driver: str = DRIVER, baseline: Any = BASELINE, fail: Mapping[str, str] | None = None,
               busy: Callable[[], bool] | None = None, identity: Any = IDENTITY,
               on_notice: Callable[[str, str], None] | None = None, device_used: int | None = 4000,
               ) -> tuple[g.Guard, FakeClock, ScriptedWindows, ScriptedDevice, g.FakeProcessScan]:
    clock = FakeClock()
    windows = ScriptedWindows(samples, compute, driver)
    device = ScriptedDevice(device_used)
    scan = g.FakeProcessScan(records, lease_identity=identity, fail=fail)
    guard = g.Guard(GpuReadings(device=device, windows=windows, clock=clock), scan,
                    baseline=lambda: baseline, lease_identity=identity, busy=busy,
                    on_notice=on_notice)
    return guard, clock, windows, device, scan


# ---------------------------------------------------------------------------
# The acceptance: scripted runs give the verdicts of §10.8.4
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("scn", SCEN["scenarios"], ids=[s["name"] for s in SCEN["scenarios"]])
def test_scenario_verdicts(scn: dict[str, Any]) -> None:
    flags = scn.get("busy")
    holder: dict[str, FakeClock] = {}
    busy = (lambda: flags[min(len(holder["clock"].sleeps), len(flags) - 1)]) if flags else None
    guard, clock, windows, device, _ = make_guard(
        table(scn["table"]), samples=scn["samples"], compute=scn.get("compute_apps", []),
        driver=scn.get("versions", DRIVER), baseline=scn.get("baseline", BASELINE),
        fail=scn.get("scan_fail"), busy=busy)
    holder["clock"] = clock
    res = guard.run(voxpop_mb=scn.get("voxpop_mb", 0))
    exp = scn["expect"]

    assert res.verdict == exp["verdict"], res.reasons
    assert list(res.app_keys) == exp["apps"]
    for key in ("foreign_mb", "activity"):
        if key in exp:
            assert getattr(res, key) == exp[key], key
    if "sharing" in exp:
        assert res.sharing == exp["sharing"] == guard.sharing
    found = {a.app: a for a in res.apps}
    for app, evidence in exp.get("evidence", {}).items():
        assert found[app].evidence == tuple(evidence), app
    for app, mb in exp.get("compute_mb", {}).items():
        assert found[app].compute_mb == mb
    if "reason" in exp:
        assert res.reason is not None and res.reason.startswith(exp["reason"]), res.reason
    if "unmatched" in exp:
        assert len(res.unmatched_compute) == exp["unmatched"]
    if "sleeps" in exp:
        assert clock.sleeps == [g.SAMPLE_INTERVAL_S] * exp["sleeps"]
    assert len(res.notices) == exp.get("notices", 0)

    # The invariants of §10.8.4 and §10.8.6, whatever the scenario.
    if res.verdict == g.CLEAR:
        assert res.foreign_mb is not None and res.foreign_mb <= g.FOREIGN_MB_LIMIT
        assert res.activity is False and res.reason is None
        assert all(a.residency != "process" for a in res.apps)
        assert fa.UNKNOWN_KEY not in res.app_keys
    elif res.verdict == g.SHARED:
        assert res.apps and res.reason is None
    else:
        assert res.app_keys[-1] == fa.UNKNOWN_KEY and res.reason
    assert windows.sampled <= g.SAMPLES
    json.dumps(res.to_record())


def test_scenarios_cover_every_verdict_and_app() -> None:
    verdicts = {s["expect"]["verdict"] for s in SCEN["scenarios"]}
    assert verdicts == {"clear", "shared", "not_measurable"}
    named = {a for s in SCEN["scenarios"] for a in s["expect"]["apps"]}
    assert named >= {a.key for a in fa.APPS} | {fa.UNKNOWN_KEY}
    sharing = {s["expect"].get("sharing") for s in SCEN["scenarios"]} - {None}
    assert sharing == set(fa.SHARING_STATES)


def test_full_run_samples_five_times_one_second_apart() -> None:
    guard, clock, windows, device, _ = make_guard(table("idle"), samples=[(1900, 3)])
    res = guard.run()
    assert windows.sampled == 5 and len(res.samples) == 5
    assert clock.sleeps == [1.0, 1.0, 1.0, 1.0]
    assert windows.version_calls == 1 and device.reads == 1
    assert res.wsl_used_mb == 4000 and res.trigger == g.TRIGGER_CONTEXT
    assert res.checked_at.endswith("Z") and res.baseline_at == BASELINE["measured_at"]
    assert res.mean_used_mb == 1900 and res.mean_util_pct == 3


# ---------------------------------------------------------------------------
# The verdict as a pure function
# ---------------------------------------------------------------------------

BASE = g.Baseline(measured_at="2026-12-08T10:02:11.000Z", used_mb=1800, util_p95_pct=4.0,
                  driver_version=DRIVER)


def _samples(*pairs: tuple[int, int]) -> list[gpu.WindowsSample]:
    return [gpu.WindowsSample(used_mb=u, total_mb=32607, util_pct=p) for u, p in pairs]


def _found(key: str) -> g.FoundApp:
    row = fa.BY_KEY[key]
    return g.FoundApp(app=row.key, label=row.label, hint=row.hint, residency=row.residency,
                      evidence=("process",))


def test_judge_rounds_foreign_memory_half_up_before_comparing() -> None:
    j = g.judge(_samples((3336, 4), (3337, 4)), BASE, [])   # mean 3336.5 -> 1536.5 -> 1537
    assert (j.verdict, j.foreign_mb) == ("shared", 1537)
    assert [a.app for a in j.apps] == [fa.UNKNOWN_KEY]
    j = g.judge(_samples((3336, 4), (3336, 4), (3337, 4)), BASE, [])   # 1536.33 -> 1536
    assert (j.verdict, j.foreign_mb) == ("clear", 1536)


def test_judge_floors_foreign_memory_at_zero_and_subtracts_voxpop() -> None:
    assert g.judge(_samples((1000, 0)), BASE, []).foreign_mb == 0
    j = g.judge(_samples((10000, 2)), BASE, [], voxpop_mb=8200)
    assert (j.verdict, j.foreign_mb) == ("clear", 0)


def test_judge_process_residency_blocks_clear_memory_residency_does_not() -> None:
    quiet = _samples((1900, 2))
    assert g.judge(quiet, BASE, [_found("chapterstream-chatterbox")]).verdict == "shared"
    assert g.judge(quiet, BASE, [_found("comfyui")]).verdict == "clear"
    loaded = g.judge(_samples((9000, 2)), BASE, [_found("comfyui")])
    assert loaded.verdict == "shared" and [a.app for a in loaded.apps] == ["comfyui"]


def test_judge_activity_is_strictly_more_than_ten_points() -> None:
    assert g.judge(_samples((1900, 14)), BASE, []).activity is False
    j = g.judge(_samples((1900, 15)), BASE, [])
    assert j.activity is True and j.verdict == "shared"


def test_judge_failures_and_missing_baseline_are_never_clear() -> None:
    j = g.judge(_samples((1900, 2)), None, [])
    assert (j.verdict, j.reason, j.foreign_mb) == ("not_measurable", g.NO_BASELINE, None)
    j = g.judge(_samples((1900, 2)), BASE, [_found("comfyui")], failures=["x", "y"])
    assert j.verdict == "not_measurable" and j.reasons == ("x", "y")
    assert [a.app for a in j.apps] == ["comfyui", fa.UNKNOWN_KEY]
    j = g.judge([], BASE, [])
    assert j.verdict == "not_measurable" and j.reason.startswith(g.CANT_READ_WINDOWS)
    with pytest.raises(ValueError):
        g.judge(_samples((1900, 2)), BASE, [], busy=[True, False])


# ---------------------------------------------------------------------------
# The idle baseline
# ---------------------------------------------------------------------------

def test_parse_baseline_valid_and_stale() -> None:
    base, why = g.parse_baseline(BASELINE, driver_version=DRIVER)
    assert why is None and base == g.Baseline(BASELINE["measured_at"], 1800, 4.0, DRIVER)
    assert g.parse_baseline(BASELINE)[0] is not None   # no current driver to compare with
    assert g.parse_baseline(None) == (None, g.NO_BASELINE)
    base, why = g.parse_baseline(BASELINE, driver_version="611.20")
    assert base is None and "610.62" in why and "611.20" in why
    assert g.parse_baseline({**BASELINE, "stale": True})[1].startswith(
        "The card's idle baseline is stale")


@pytest.mark.parametrize("bad", [
    [], "x", {**BASELINE, "measured_at": "yesterday"}, {**BASELINE, "used_mb": True},
    {**BASELINE, "used_mb": -1}, {**BASELINE, "used_mb": 10.5}, {**BASELINE, "util_p95_pct": 101},
    {**BASELINE, "util_p95_pct": float("nan")}, {**BASELINE, "driver_version": ""},
    {k: v for k, v in BASELINE.items() if k != "used_mb"}])
def test_parse_baseline_refuses_malformed(bad: Any) -> None:
    base, why = g.parse_baseline(bad, driver_version=DRIVER)
    assert base is None and why.startswith("The card's idle baseline isn't valid")


def test_compute_baseline_median_and_p95() -> None:
    samples = _samples(*[(1800 + (i % 7), i % 20) for i in range(120)])
    value = g.compute_baseline(samples, driver_version=DRIVER, measured_at="2026-12-10T09:00:00.000Z")
    assert value == {"measured_at": "2026-12-10T09:00:00.000Z", "used_mb": 1803,
                     "util_p95_pct": 18.0, "driver_version": DRIVER}
    assert g.parse_baseline(value, driver_version=DRIVER)[0] is not None
    assert g.percentile([5, 1, 3, 2, 4], 95) == 5 and g.percentile([7], 95) == 7
    with pytest.raises(ValueError):
        g.compute_baseline(samples[:59], driver_version=DRIVER, measured_at="2026-12-10T09:00:00.000Z")
    with pytest.raises(ValueError):
        g.compute_baseline(samples, driver_version="", measured_at="2026-12-10T09:00:00.000Z")


def test_baseline_is_read_on_every_run() -> None:
    stored: dict[str, Any] = {"value": None}
    guard, *_ = make_guard(table("idle"), samples=[(1900, 3)])
    guard._baseline = lambda: stored["value"]
    assert guard.run().verdict == "not_measurable"
    stored["value"] = BASELINE
    assert guard.run().verdict == "clear"


# ---------------------------------------------------------------------------
# The apps table (§10.8.5)
# ---------------------------------------------------------------------------

def test_table_rows_in_spec_order() -> None:
    assert [a.key for a in fa.APPS] == [
        fa.SISTER_KEY, "chapterstream-chatterbox", "chapterstream-musicgen",
        "chapterstream-audiogen", "chapterstream-whisper", "qwen-llm", "comfyui",
        "chapterstream-other"]
    sides = {a.key: (a.side, a.residency) for a in fa.APPS}
    assert sides["chapterstream-whisper"] == ("windows", "memory")
    assert sides["comfyui"] == ("windows", "memory")
    assert all(r == "process" for s, r in (sides[k] for k in sides)
               if s == "wsl")
    assert all(a.label and a.hint and a.matched_by for a in (*fa.APPS, fa.UNKNOWN))
    assert fa.BY_KEY["comfyui"].corroborated_by(8188)
    assert fa.BY_KEY["chapterstream-other"].corroborated_by(8799)
    assert not fa.BY_KEY["chapterstream-other"].corroborated_by(8800)
    assert fa.BY_KEY["qwen-llm"].corroborated_by(8011) and fa.BY_KEY[fa.SISTER_KEY].corroborated_by(8649)


def _wsl(*argv: str) -> ProcInfo:
    return ProcInfo(pid=1, side="wsl", cmdline=" ".join(argv), argv=tuple(argv))


def _win(cmdline: str, name: str = "python.exe", exe: str | None = None) -> ProcInfo:
    return ProcInfo(pid=1, side="windows", cmdline=cmdline, name=name, exe=exe)


@pytest.mark.parametrize("proc, key", [
    (_wsl("python", "tools/chatterbox_server/server.py", "--port", "8765"), "chapterstream-chatterbox"),
    (_wsl("python", "x/musicgen_server/server.py", "--port", "8770"), "chapterstream-musicgen"),
    (_wsl("python", "x/audiogen_server/server.py"), "chapterstream-audiogen"),
    (_wsl("python", "server.py", "--port", "8790"), "chapterstream-other"),
    (_wsl("python", "-m", "vllm.entrypoints.openai.api_server"), "qwen-llm"),
    (_wsl("python3", "-m", "sglang.launch_server", "--port", "8011"), "qwen-llm"),
    (_win("python.exe backend\\main.py"), "chapterstream-whisper"),
    (_win("python.exe D:/cs/backend/main.py"), "chapterstream-whisper"),
    (_win("PYTHON.EXE C:\\X\\COMFYUI\\MAIN.PY", name="PYTHON.EXE"), "comfyui"),
    (_win("python.exe ComfyUI/main.py", name="python3.11.exe"), "comfyui"),
    (_win("venv\\Scripts\\python.exe main.py --port 8188", exe="C:\\repos\\ComfyUI\\venv\\Scripts\\python.exe"),
     "comfyui"),
    (_win("pythonw.exe main.py", name="", exe="D:\\ai\\comfyui\\pythonw.exe"), "comfyui"),
])
def test_rows_match(proc: ProcInfo, key: str) -> None:
    app = fa.match_process(proc)
    assert app is not None and app.key == key


@pytest.mark.parametrize("proc", [
    _wsl("python", "-m", "voxpop_engine.host", "--host", "chatterbox"),
    _wsl("python", "server.py", "--port", "8000"),
    _wsl("python", "backend/main.py"),   # a Windows row is never tried on WSL
    _win("python.exe server.py --port 8790"),   # nor a WSL row on Windows
    _win("Code.exe C:\\repos\\ComfyUI\\main.py", name="Code.exe"),
    _win("python.exe main.py", exe="C:\\tools\\notes\\python.exe"),
    _win("python.exe C:\\ComfyUI-tools\\main.py"),
    _win("", name="System"),
])
def test_rows_do_not_match(proc: ProcInfo) -> None:
    assert fa.match_process(proc) is None


def test_first_row_wins() -> None:
    proc = _wsl("python", "tools/chatterbox_server/server.py", "--port", "8765")
    assert fa.BY_KEY["chapterstream-other"].matches(proc)   # it would match the last row too
    assert fa.match_process(proc).key == "chapterstream-chatterbox"


def test_sister_rows_need_the_module() -> None:
    worker = [r for r in TABLES["tables"]["sister_worker_unpatched"] if r["pid"] == 201][0]
    engine = TABLES["tables"]["sister_engine_only"][0]
    w = ProcInfo(pid=201, side="wsl", cmdline=" ".join(worker["argv"]), argv=tuple(worker["argv"]))
    e = ProcInfo(pid=200, side="wsl", cmdline=" ".join(engine["argv"]), argv=tuple(engine["argv"]))
    assert fa.is_sister_worker(w) and fa.is_sister_process(w)
    assert fa.is_sister_process(e) and not fa.is_sister_worker(e)
    assert fa.match_process(w).key == fa.SISTER_KEY and fa.match_process(e) is None
    script = ProcInfo(pid=3, side="wsl", cmdline="python -c " + fa.SISTER_WORKER_MODULE,
                      argv=("python", "-c", fa.SISTER_WORKER_MODULE))
    assert not fa.is_sister_process(script)


def test_venv_child_inherits_its_launchers_app() -> None:
    procs = [g._record_to_proc(r) for r in table("comfyui_owner")]
    found = fa.match_windows([p for p in procs if p is not None])
    assert {pid: app.key for pid, app in found.items()} == {9100: "comfyui", 9101: "comfyui"}


def test_listener_alone_names_no_app() -> None:
    listeners = [g.Listener(port=p, side="windows") for p in (8188, 8642, 8765, 8010)]
    assert g.find_apps([], [], listeners, []).apps == ()


def test_found_apps_come_in_table_order_with_pids() -> None:
    recs = table("chatterbox_and_comfyui") + table("cs_chatterbox_pool")
    scan = g.FakeProcessScan(recs)
    win = scan.windows()
    found = g.find_apps(scan.wsl_processes(), win.processes, [*scan.wsl_listeners(), *win.listeners], [])
    assert [a.app for a in found.apps] == ["chapterstream-chatterbox", "comfyui"]
    assert found.apps[0].pids == (3101, 3102)
    assert found.wsl_matches == {("chapterstream-chatterbox", 3101),
                                 ("chapterstream-chatterbox", 3102)}


# ---------------------------------------------------------------------------
# Is the sister app sharing the lease? (§10.8.7)
# ---------------------------------------------------------------------------

def _sharing(name: str, **kw: Any) -> str:
    scan = g.FakeProcessScan(table(name), lease_identity=kw.get("identity", IDENTITY),
                             fail=kw.get("fail"))
    return g.sister_sharing(scan.wsl_processes(), scan, kw.get("identity", IDENTITY))


def test_sharing_states() -> None:
    assert _sharing("sister_worker_patched") == "yes"
    assert _sharing("sister_worker_unpatched") == "no_patch"
    assert _sharing("sister_mismatch") == "mismatch"
    assert _sharing("idle") == "not_running"
    assert _sharing("sister_engine_only") == "not_running"
    assert _sharing("sister_worker_patched", fail={"fds": "denied"}) == "not_measurable"
    assert _sharing("sister_worker_patched", identity=None) == "not_measurable"
    assert g.sister_sharing(Unreadable("no /proc"), g.FakeProcessScan(), IDENTITY) == "not_measurable"


def test_mismatch_wins_over_a_matching_fd() -> None:
    recs = table("sister_worker_patched")
    recs[-1] = {**recs[-1], "lease_fd": "other"}
    scan = g.FakeProcessScan(recs, lease_identity=IDENTITY)
    assert g.sister_sharing(scan.wsl_processes(), scan, IDENTITY) == "mismatch"


def test_sharing_at_start_and_notices_once() -> None:
    notices: list[tuple[str, str]] = []
    guard, *_ = make_guard(table("sister_worker_unpatched"), on_notice=lambda k, t: notices.append((k, t)))
    assert guard.lease_status_fields() == {fa.SHARING_FIELD: "not_running"}
    assert guard.check_sharing() == "no_patch"
    assert guard.lease_status_fields() == {fa.SHARING_FIELD: "no_patch"}
    first = guard.run()
    second = guard.run()
    assert notices == [("lease_no_patch", fa.NO_PATCH_NOTICE)]
    assert first.notices == () and second.notices == ()
    assert first.sharing == "no_patch"


def test_mismatch_notice_on_each_change_into_it() -> None:
    records: list[dict[str, Any]] = table("sister_mismatch")
    notices: list[str] = []
    guard, *_ = make_guard(lambda: records, on_notice=lambda k, t: notices.append(k))
    guard.run()
    guard.run()
    records[:] = table("idle")
    assert guard.run().sharing == "not_running"
    records[:] = table("sister_mismatch")
    res = guard.run()
    assert notices == ["lease_mismatch", "lease_mismatch"] and res.notices == (fa.MISMATCH_NOTICE,)


def test_a_failing_notice_sink_does_not_break_the_guard() -> None:
    def broken(key: str, text: str) -> None:
        raise RuntimeError("sink down")
    guard, *_ = make_guard(table("sister_worker_unpatched"), on_notice=broken)
    assert guard.run().verdict == "shared"


# ---------------------------------------------------------------------------
# Reuse after a handover from the lease-sharing sister app (§10.8.1)
# ---------------------------------------------------------------------------

def _sharing_engine_only() -> list[dict[str, Any]]:
    recs = table("sister_engine_only")
    recs[-1] = {**recs[-1], "lease_fd": "same"}
    return recs


def test_clear_reused_after_a_sharing_handover() -> None:
    guard, clock, windows, device, _ = make_guard(_sharing_engine_only(), samples=[(1900, 3)])
    first = guard.run()
    assert first.verdict == "clear" and first.sharing == "yes"
    clock.now += 30
    device.used += 400
    again = guard.run(g.TRIGGER_HANDOVER, previous_holder=fa.SISTER_KEY)
    assert again.reused and again.verdict == "clear" and again.checked_at == first.checked_at
    assert again.reused_at is not None and windows.sampled == 5   # no new samples
    clock.now += 31   # 61 s after the full check: a full run again
    assert not guard.run(g.TRIGGER_HANDOVER, previous_holder=fa.SISTER_KEY).reused
    assert windows.sampled == 10


@pytest.mark.parametrize("change", ["memory", "new_wsl_match", "context", "other_holder",
                                    "device_unreadable", "not_sharing"])
def test_reuse_refused_when_anything_changed(change: str) -> None:
    records = _sharing_engine_only()
    guard, clock, windows, device, _ = make_guard(lambda: records, samples=[(1900, 3)])
    assert guard.run().verdict == "clear"
    trigger, holder = g.TRIGGER_HANDOVER, fa.SISTER_KEY
    if change == "memory":
        device.used += g.REUSE_WSL_MB + 1
    elif change == "new_wsl_match":
        records.extend(TABLES["tables"]["cs_other_orpheus"])
    elif change == "context":
        trigger = g.TRIGGER_CONTEXT
    elif change == "other_holder":
        holder = "chapterstream"
    elif change == "device_unreadable":
        device.used = None
    else:
        records[-1] = {k: v for k, v in records[-1].items() if k != "lease_fd"}
    res = guard.run(trigger, previous_holder=holder)
    assert not res.reused and windows.sampled == 10


def test_shared_verdict_naming_only_the_sharing_sister_is_reused() -> None:
    guard, clock, windows, *_ = make_guard(table("sister_worker_patched"), samples=[(6800, 2)])
    first = guard.run()
    assert first.verdict == "shared" and first.app_keys == (fa.SISTER_KEY,)
    assert g.Guard.reusable(first)
    assert guard.run(g.TRIGGER_HANDOVER, previous_holder=fa.SISTER_KEY).reused
    busy, *_ = make_guard(table("sister_worker_patched"), samples=[(6800, 60)])
    assert not g.Guard.reusable(busy.run())   # activity is never reused
    other, *_ = make_guard(table("sister_worker_unpatched"), samples=[(1900, 2)])
    assert not g.Guard.reusable(other.run())  # not sharing the lease


def test_previous_holder_foreign() -> None:
    assert g.handover_is_foreign(saw_foreign_holder=True, own_write_mtime_ns=5, dir_mtime_ns=5)
    assert not g.handover_is_foreign(saw_foreign_holder=False, own_write_mtime_ns=5, dir_mtime_ns=5)
    assert g.handover_is_foreign(saw_foreign_holder=False, own_write_mtime_ns=5, dir_mtime_ns=6)
    assert g.handover_is_foreign(saw_foreign_holder=False, own_write_mtime_ns=None, dir_mtime_ns=6)
    assert g.handover_is_foreign(saw_foreign_holder=False, own_write_mtime_ns=5, dir_mtime_ns=None)


def test_lease_dir_mtime_changes_with_another_apps_note(tmp_path: Path) -> None:
    lease_dir = tmp_path / "gpu-lease"
    lease_dir.mkdir()
    own = g.lease_dir_mtime_ns(lease_dir)
    os.utime(lease_dir, ns=(own, own))
    (lease_dir / "nvidia0.wait.other.json").write_text("{}")
    os.utime(lease_dir, ns=(own + 1_000_000, own + 1_000_000))
    now = g.lease_dir_mtime_ns(lease_dir)
    assert now != own and g.handover_is_foreign(saw_foreign_holder=False, own_write_mtime_ns=own,
                                                dir_mtime_ns=now)
    assert g.lease_dir_mtime_ns(tmp_path / "missing") is None


# ---------------------------------------------------------------------------
# The result as the GPU status shows it
# ---------------------------------------------------------------------------

def test_status_shape_and_remembered_choices() -> None:
    guard, *_ = make_guard(table("chatterbox_and_comfyui"), samples=[(20000, 3)])
    res = guard.run()
    status = res.as_status({"comfyui": "proceed_unproven", "chapterstream-chatterbox": "wait"})
    assert set(status) == {"verdict", "checked_at", "foreign_mb", "activity", "baseline_at",
                           "reason", "apps"}
    assert status["apps"][0] == {"app": "chapterstream-chatterbox", "label": "ChapterStream's Chatterbox",
                                 "evidence": ["process", "listener"], "remembered": False,
                                 "hint": "Stop ChapterStream's GPU services"}
    assert status["apps"][1]["remembered"] is True
    unknown = make_guard(table("idle"), samples=[(9000, 2)])[0].run()
    assert unknown.as_status({fa.UNKNOWN_KEY: "proceed_unproven"})["apps"][0]["remembered"] is False
    record = res.to_record()
    assert record[fa.SHARING_FIELD] == "not_running" and record["apps"][0]["pids"] == [3101]
    json.dumps(record)


def test_run_validates_its_arguments() -> None:
    guard, *_ = make_guard(table("idle"))
    with pytest.raises(ValueError):
        guard.run("whenever")
    with pytest.raises(ValueError):
        guard.run(voxpop_mb=-1)
    with pytest.raises(ValueError):
        g.Guard(guard.readings, guard.scan, samples=0)


def test_busy_check_failure_counts_as_busy() -> None:
    def broken() -> bool:
        raise RuntimeError("no arbiter")
    guard, *_ = make_guard(table("idle"), samples=[(1900, 3)], busy=broken)
    res = guard.run()
    assert res.verdict == "not_measurable" and res.reason == g.BUSY_THROUGHOUT


# ---------------------------------------------------------------------------
# The real scan, on a fixture /proc tree and fixture PowerShell output
# ---------------------------------------------------------------------------

def _proc_tree(root: Path, records: Sequence[Mapping[str, Any]]) -> Path:
    proc = root / "proc"
    (proc / "net").mkdir(parents=True)
    (proc / "self").mkdir()
    (proc / "2").mkdir()
    (proc / "2" / "cmdline").write_bytes(b"")   # a kernel thread
    for rec in records:
        if rec["side"] != "wsl":
            continue
        d = proc / str(rec["pid"])
        (d / "fd").mkdir(parents=True)
        (d / "cmdline").write_bytes(b"\0".join(a.encode() for a in rec["argv"]) + b"\0")
    (proc / "net" / "tcp").write_text((FIX / "proc_net_tcp.txt").read_text())
    (proc / "net" / "tcp6").write_text((FIX / "proc_net_tcp6.txt").read_text())
    return proc


def _lock_file(root: Path, where: str) -> tuple[Path, tuple[int, int]]:
    path = root / where / "gpu-lease" / "nvidia0.lock"
    path.parent.mkdir(parents=True)
    path.write_bytes(b"")
    st = os.stat(path)
    return path, (st.st_dev, st.st_ino)


def test_proc_scan_reads_processes_and_listeners(tmp_path: Path) -> None:
    proc = _proc_tree(tmp_path, table("cs_chatterbox_pool"))
    scan = g.ProcScan(proc)
    procs = scan.wsl_processes()
    assert [p.pid for p in procs] == [1, 312, 500, 520, 3100, 3101, 3102]
    chatter = procs[5]
    assert chatter.argv[1] == "tools/chatterbox_server/server.py"
    assert chatter.cmdline.endswith("server.py --port 8765") and chatter.name == "python"
    assert [lst.port for lst in scan.wsl_listeners()] == [8680, 8765, 22, 8010]
    assert g.wsl_matches_of(procs) == {("chapterstream-chatterbox", 3101),
                                       ("chapterstream-chatterbox", 3102)}


def test_proc_scan_failures(tmp_path: Path) -> None:
    assert isinstance(g.ProcScan(tmp_path / "nope").wsl_processes(), Unreadable)
    proc = _proc_tree(tmp_path, [])
    (proc / "net" / "tcp6").unlink()
    assert [lst.port for lst in g.ProcScan(proc).wsl_listeners()] == [8680, 8765, 22]
    (proc / "net" / "tcp").unlink()
    assert isinstance(g.ProcScan(proc).wsl_listeners(), Unreadable)


def test_proc_scan_lease_fds(tmp_path: Path) -> None:
    proc = _proc_tree(tmp_path, table("sister_worker_unpatched"))
    lock, identity = _lock_file(tmp_path, "state")
    other, other_identity = _lock_file(tmp_path, "elsewhere")
    os.symlink(lock, proc / "201" / "fd" / "3")
    os.symlink("/dev/null", proc / "201" / "fd" / "0")
    os.symlink(other, proc / "200" / "fd" / "7")
    os.symlink(str(tmp_path / "gone" / "gpu-lease" / "nvidia0.lock") + " (deleted)",
               proc / "200" / "fd" / "8")   # dangling here: skipped
    plain = tmp_path / "state" / "nvidia0.lock"
    plain.write_bytes(b"")
    os.symlink(plain, proc / "200" / "fd" / "9")   # right name, wrong directory
    scan = g.ProcScan(proc)
    assert scan.lease_fds(201) == [identity]
    assert scan.lease_fds(200) == [other_identity]
    assert scan.lease_fds(99999) == []
    assert g.sister_sharing(scan.wsl_processes(), scan, identity) == "mismatch"
    os.unlink(proc / "200" / "fd" / "7")
    assert g.sister_sharing(scan.wsl_processes(), scan, identity) == "yes"
    fd_dir = proc / "201" / "fd"
    os.chmod(fd_dir, 0)
    try:
        if os.access(fd_dir, os.R_OK):
            pytest.skip("running with privileges that ignore directory permissions")
        assert isinstance(scan.lease_fds(201), Unreadable)
        assert g.sister_sharing(scan.wsl_processes(), scan, identity) == "not_measurable"
    finally:
        os.chmod(fd_dir, 0o700)


def test_lease_lock_target_names() -> None:
    assert g.is_lease_lock_target("/home/u/.local/state/gpu-lease/nvidia0.lock")
    assert g.is_lease_lock_target("/home/u/.local/state/gpu-lease/nvidia0.lock (deleted)")
    assert not g.is_lease_lock_target("/tmp/x/fake-gpu-lease/nvidia0.lock")
    assert not g.is_lease_lock_target("/home/u/.local/state/gpu-lease/nvidia0.holder.json")
    assert not g.is_lease_lock_target("socket:[12345]")


def test_real_proc_scan_sees_this_process_only_reading(tmp_path: Path) -> None:
    """Read-only, on this test process itself: what the engine's scan does at run time."""
    procs = g.ProcScan().wsl_processes()
    assert not isinstance(procs, Unreadable)
    assert os.getpid() in {p.pid for p in procs}
    lock, identity = _lock_file(tmp_path, "state")
    fd = os.open(lock, os.O_RDONLY | os.O_CLOEXEC)
    try:
        assert identity in g.ProcScan().lease_fds(os.getpid())
    finally:
        os.close(fd)
    assert identity not in g.ProcScan().lease_fds(os.getpid())


@pytest.mark.parametrize("name", sorted(PS))
def test_parse_windows_scan(name: str) -> None:
    case = PS[name]
    text = case["raw"] if "raw" in case else json.dumps(case["json"], separators=(",", ":"))
    exp = case["expect"]
    if "error" in exp:
        with pytest.raises(ValueError, match=exp["error"]):
            g.parse_windows_scan(text)
        assert isinstance(g.ProcScan(powershell=lambda script: text).windows(), Unreadable)
        return
    scan = g.parse_windows_scan(text)
    assert [p.pid for p in scan.processes] == exp["pids"]
    assert [lst.port for lst in scan.listeners] == exp["ports"]
    assert scan.listeners_error == exp["listeners_error"]
    assert all(p.side == "windows" for p in scan.processes)
    if "process" in exp:
        want = exp["process"]
        got = next(p for p in scan.processes if p.pid == want["pid"])
        assert (got.name, got.exe, got.parent, got.cmdline) == \
            (want["name"], want["exe"], want["parent"], want["cmdline"])
    if "apps" in exp:
        found = fa.match_windows(scan.processes)
        assert {str(pid): app.key for pid, app in found.items()} == exp["apps"]


def test_windows_scan_runs_one_powershell_call() -> None:
    calls: list[str] = []
    text = json.dumps(PS["normal"]["json"])

    def fake_powershell(script: str) -> str:
        calls.append(script)
        return text
    result = g.ProcScan(powershell=fake_powershell).windows()
    assert isinstance(result, g.WindowsScan) and len(calls) == 1
    script = calls[0]
    for part in ("Get-CimInstance Win32_Process", "ProcessId", "Name", "CommandLine",
                 "Get-NetTCPConnection -State Listen", "LocalPort", "OwningProcess",
                 "ConvertTo-Json -Compress"):
        assert part in script
    for verb in ("Stop-Process", "Set-", "Remove-", "Invoke-WebRequest", "taskkill"):
        assert verb not in script


def test_windows_scan_interop_failure_is_unreadable(monkeypatch: pytest.MonkeyPatch) -> None:
    def failing(script: str, timeout: float = 30.0) -> str:
        raise interop.InteropError("powershell.exe is not available")
    monkeypatch.setattr(interop, "run_powershell", failing)
    result = g.ProcScan().windows()   # the default goes through interop.run_powershell
    assert isinstance(result, Unreadable) and "powershell.exe" in result.reason


# ---------------------------------------------------------------------------
# Fake mode (§9.6, §10.11.1): the fake device's foreign_procs and readings
# ---------------------------------------------------------------------------

@pytest.fixture
def fake_home(tmp_path: Path) -> Iterator[Path]:
    home = tmp_path / "home"
    home.mkdir()
    yield home


def _fake_guard(home: Path) -> g.Guard:
    readings = gpu.fake_readings(home)
    scan = g.scan_for(home, fake=True, lease_identity=lambda: IDENTITY)
    assert isinstance(scan, g.FakeProcessScan) and isinstance(scan, g.ProcessScan)
    return g.Guard(readings, scan, baseline=lambda: {**BASELINE, "driver_version": fake_device.FAKE_VERSION},
                   lease_identity=IDENTITY, interval_s=0.0)


def test_fake_mode_clear_and_shared(fake_home: Path) -> None:
    fake_device.write_device(fake_home, windows_used_mb=1900, windows_util_pct=3)
    guard = _fake_guard(fake_home)
    assert guard.run().verdict == "clear"
    fake_device.write_device(
        fake_home, windows_used_mb=11800, windows_util_pct=3,
        foreign_procs=[{"app": "ChapterStream Chatterbox", "pid": 3101, "side": "wsl",
                        "cmdline": "python tools/chatterbox_server/server.py --port 8765"},
                       {"app": "ComfyUI", "pid": 9200, "side": "windows",
                        "cmdline": "python.exe -s ComfyUI\\main.py"}])
    res = guard.run()
    assert res.verdict == "shared" and res.app_keys == ("chapterstream-chatterbox", "comfyui")
    assert res.foreign_mb == 10000


def test_fake_mode_smi_fail_is_not_measurable(fake_home: Path) -> None:
    fake_device.write_device(fake_home, windows_used_mb=1900, smi_fail=True)
    res = _fake_guard(fake_home).run()
    assert res.verdict == "not_measurable" and res.reason.startswith(g.CANT_READ_WINDOWS)


def test_fake_scan_records_and_failures() -> None:
    scan = g.FakeProcessScan([{"pid": 5, "side": "wsl", "cmdline": "python server.py --port 8790",
                               "ports": [8790, "x"]},
                              {"pid": "bad", "side": "wsl"}, {"pid": 6, "side": "mars"}, "junk"],
                             fail={"windows": "scripted"})
    procs = scan.wsl_processes()
    assert [(p.pid, p.words) for p in procs] == [(5, ("python", "server.py", "--port", "8790"))]
    assert [lst.port for lst in scan.wsl_listeners()] == [8790]
    assert isinstance(scan.windows(), Unreadable)
    assert scan.lease_fds(5) == [] and scan.lease_fds(404) == []
    no_identity = g.FakeProcessScan([{"pid": 7, "side": "wsl", "argv": ["python"], "lease_fd": "same"}])
    assert no_identity.lease_fds(7) != [IDENTITY]
