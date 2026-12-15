"""Window 1's plan on fakes (SPEC §17.4, §15.10, §16.7, §17.7; M0-PLAN D12, D13).

``tools/gpu_window.py run --plan w1`` runs every step of §17.4 end to end on fake hosts and writes
each step's record: the preflight's checks (a gate), the idle baseline into window.json and the
app home's database (D12), the parity smoke test, golden runs A and B with the capability and
safe-length renders, the planted defects (K), the NQ probe at both placements with the M0
judge's transcripts, the optional V2 smoke test and the wrap-up. Without the owner kit the
built-in conditionals are used (D13); with one, r01 is prepared and H is transcribed. The
planted-defect generator gives the same bytes for the same input.

Everything runs on the test root: the fake device, the scripted kernel log, a test lease
directory, fake hosts, a fixture shell for §17.2 and fake environment checks. The fake ASR knows
audio by its key, so the test's machine gives each K file the sidecar of its source with the edit
applied (``derive_sidecar``); the real machine has no such hook. An autouse guard fails a test
that touches the real lease directory, and the real machine can't be built here.
"""
from __future__ import annotations

import json
import math
import os
import time
from collections.abc import Iterator
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pytest
import soundfile as sf

from tests.helpers import procs
from tests.helpers.tools import load_tool
from voxpop_engine import evidence, fake_device, fake_tts, gpu, guard, interop, lease, lifecycle
from voxpop_engine import worker_client as wc
from voxpop_engine.config import Paths
from voxpop_engine.db import Database

gw = load_tool("gpu_window")
rules = load_tool("probe_rules")

NOW = datetime(2026, 12, 10, 12, 0, tzinfo=timezone.utc)
TODAY = "20261210"
WINDOW = f"{TODAY}-w1"
STEPS = ["preflight", "idle_baseline", "parity_smoke", "golden_a", "golden_b", "known_bad",
         "nq_gpu", "nq_cpu", "v2_smoke", "wrap_up"]
GPU_STEPS = ["parity_smoke", "golden_a", "golden_b", "nq_gpu", "v2_smoke"]
KIT_KEYS = ["r01", *(f"g{i:02d}" for i in range(1, 11)), "p01"]


# ---------------------------------------------------------------------------
# Guards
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
    """The real card, PowerShell, the real shell, the environments and the keeper are out of
    reach (§9.7.1)."""
    def refuse(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError("a T0 test reached the real machine")
    for name in ("real_machine", "spawn_keeper", "real_shell", "run_envcheck"):
        monkeypatch.setattr(gw, name, refuse)
    monkeypatch.setattr(gpu, "real_readings", refuse)
    monkeypatch.setattr(interop, "run_powershell", refuse)


@pytest.fixture(autouse=True)
def _fake_time(monkeypatch: pytest.MonkeyPatch) -> None:
    """Fake hosts generate and transcribe at 2 ms a second of audio, so the whole plan's ~150
    renders and ~400 transcriptions take seconds; their bounds stay at the defaults."""
    for name in ("VOXPOP_FAKE_TIME_SCALE", "VOXPOP_FAKE_CRASH_AT", "CUDA_VISIBLE_DEVICES",
                 "VOXPOP_GPU_WINDOW", "VOXPOP_GPU_LEASE_DIR"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("VOXPOP_FAKE_SEC_PER_SEC", "0.002")
    monkeypatch.setattr(wc, "_code_sha256", None)


# ---------------------------------------------------------------------------
# The fake machine
# ---------------------------------------------------------------------------

class FastClock:
    """Real time, with the guard's and D11's one-second waits cut a hundredfold."""

    def monotonic(self) -> float:
        return time.monotonic()

    def time(self) -> float:
        return time.time()

    def sleep(self, seconds: float) -> None:
        time.sleep(max(0.0, seconds) / 100)


class FixtureShell:
    """§17.2's probes, answered with a line each (the baseline-kit tests cover the content)."""

    def __init__(self) -> None:
        self.ran: list[str] = []

    def run(self, probe: Any) -> Any:
        self.ran.append(probe.id)
        return gw.ProbeOutput(f"fake output of {probe.id}\n",
                              0 if probe.kind == "exec" else None)


def derive_sidecar(home: Path, source: Path, dest: Path, planted: dict[str, Any]) -> None:
    """The fake ASR hears audio only through its sidecar (§9.3.4): a K file gets its source's,
    with the planted edit applied to the words said and their times."""
    src, _ = sf.read(str(source), dtype="float64", always_2d=True)
    side = fake_tts.read_sidecar(home, fake_tts.audio_key(src))
    assert side is not None, f"no fake sidecar for {source.name}"
    out, rate = sf.read(str(dest), dtype="float64", always_2d=True)
    duration = out.shape[0] / rate
    kind = planted["kind"]
    at, length = planted["at"] / rate, planted["length"] / rate
    end = planted.get("end", planted["at"]) / rate

    def moved(w: dict[str, Any], dt: float) -> dict[str, Any]:
        return {**w, "start_s": w["start_s"] + dt, "end_s": w["end_s"] + dt}

    words = side["said"]
    mid = [(w["start_s"] + w["end_s"]) / 2 for w in words]
    if kind == "truncate_tail":
        said = [w for w in words if w["end_s"] <= at]
    elif kind == "insert_gap":
        said = [w if m < at else moved(w, length) for w, m in zip(words, mid)]
    elif kind == "drop_span":
        said = ([w for w, m in zip(words, mid) if m < at]
                + [moved(w, -length) for w, m in zip(words, mid) if m >= end])
    else:   # repeat_span: [0, end) then [at, ...) again, shifted by the span
        said = ([w for w, m in zip(words, mid) if m < end]
                + [moved(w, length) for w, m in zip(words, mid) if m >= at])
    rows, prev = [], 0.0
    for w in said:
        start = max(prev, min(duration, w["start_s"]))
        rows.append({**w, "start_s": round(start, 6),
                     "end_s": round(max(start, min(duration, w["end_s"])), 6)})
        prev = start
    key = fake_tts.audio_key(out)
    fake_tts.write_sidecar(home, {
        **side, "audio_key": key, "frames": int(out.shape[0]), "duration": round(duration, 6),
        "said": rows, "speech": [[w["start_s"], w["end_s"]] for w in rows]})


class W1Lab:
    """Builds the fake machine for ``gpu_window.main`` with the plans ``run`` uses, and reads
    the evidence tree."""

    def __init__(self, paths: Paths) -> None:
        self.paths = paths
        self.lines: list[str] = []
        self.kept: list[tuple[int, str]] = []
        self.env_calls: list[tuple[str, str]] = []
        self.env_state = {"chatterbox": "pass", "nq": "pass"}
        self.derived: list[str] = []
        self.shell = FixtureShell()
        self.device: dict[str, Any] = {}
        self.set_device()

    def set_device(self, **fields: Any) -> None:
        self.device.update(fields)
        fake_device.write_device(self.paths.app_home, **self.device)

    def env_check(self, env: str, mode: str) -> dict[str, Any]:
        self.env_calls.append((env, mode))
        state = self.env_state[env]
        return {"schema": 1, "env": env, "mode": mode, "state": state,
                "checks": [{"key": "weights", "state": state,
                            "message": f"fake {mode} check of {env}"}]}

    def keep(self, fd: int, purpose: str) -> dict[str, Any]:
        self.kept.append((fd, purpose))
        return {"kept_by": "test", "purpose": purpose}

    def derive(self, source: Path, dest: Path, item: Any) -> None:
        self.derived.append(dest.name)
        derive_sidecar(self.paths.app_home, source, dest, item["planted"])

    def machine(self, home: Path, library: Path) -> Any:
        assert Path(home) == self.paths.app_home and Path(library) == self.paths.library_root
        fake = gpu.fake_readings(home)
        client = lease.LeaseClient(self.paths.lease_dir, fake=True)
        return gw.Machine(
            readings=gpu.GpuReadings(device=fake.device, windows=fake.windows, clock=FastClock()),
            scan=guard.FakeProcessScan.from_device(home),
            kernel=evidence.ScriptedKernelLog(home), lease=gw.WindowLease(client),
            engine=gw.EngineGate(lifecycle.EngineLock(lifecycle.lock_path(self.paths))),
            host_paths=self.paths, fake_hosts=True, time_scale=0.05, lease_wait_s=2.0,
            telemetry_interval_s=0.05, host_exit_s=10.0, baseline=lambda: None,
            keep_lease=self.keep, shell=self.shell, env_check=self.env_check,
            idle_interval_s=0.005, rest_s=0.05, derived_audio=self.derive)

    def main(self, *args: str) -> int:
        argv = [*args, "--library", str(self.paths.library_root),
                "--home", str(self.paths.app_home)]
        return gw.main(argv, env={"VOXPOP_GPU_WINDOW": TODAY}, now=lambda: NOW,
                       machine_factory=self.machine, out=self.lines.append)

    def run(self, *args: str) -> int:
        return self.main("run", "--window", WINDOW, *args)

    @property
    def folder(self) -> Path:
        return self.paths.library_root / "Lab" / "gpu-windows" / WINDOW

    def window(self) -> dict[str, Any]:
        return json.loads((self.folder / "window.json").read_text())

    def step(self, name: str) -> dict[str, Any]:
        return json.loads((self.folder / name / "step.json").read_text())

    def record(self, step: str, name: str) -> dict[str, Any]:
        return json.loads((self.folder / step / name).read_text())

    def states(self) -> dict[str, str]:
        return {k: v["state"] for k, v in self.window()["steps"].items()}

    def lease_free(self) -> bool:
        return lease.read_holder_note(self.paths.lease_dir) is None

    def close(self) -> None:
        for fd, _ in self.kept:
            try:
                os.close(fd)
            except OSError:
                pass
        self.kept.clear()


@pytest.fixture
def lab(paths: Paths) -> Iterator[W1Lab]:
    lab = W1Lab(paths)
    try:
        yield lab
    finally:
        lab.close()
        procs.assert_none_left(paths.app_home)


def make_kit(lab: W1Lab) -> Path:
    """The owner kit as fake recordings: each text read by the fake voice at 48 kHz, 24-bit FLAC,
    with its sidecar so the fake ASR can hear it; then kit-check --verbatim all."""
    folder = gw.kit_dir(lab.paths.library_root)
    folder.mkdir(parents=True, exist_ok=True)
    texts = gw.text_map(gw.load_texts())
    for seed, key in enumerate(KIT_KEYS, start=1):
        rendered = fake_tts.render("chatterbox-en", "owner", seed, texts[key], {}, (), 48000)
        akey = fake_tts.audio_key(rendered.samples)
        fake_tts.write_sidecar(lab.paths.app_home, fake_tts.sidecar_dict(
            key=akey, model_key="chatterbox-en", voice_key="owner", seed=seed, text=texts[key],
            rendered=rendered, faults=()))
        sf.write(str(folder / f"{key}.flac"), rendered.samples, 48000, format="FLAC",
                 subtype="PCM_24")
    assert lab.main("kit-check", "--verbatim", "all") == gw.EXIT_OK, lab.lines
    return folder


# ---------------------------------------------------------------------------
# The plan, end to end (D13: no owner kit)
# ---------------------------------------------------------------------------

def test_the_run_plans_attach_every_w1_body_and_a_canary() -> None:
    plan = gw.RUN_PLANS["w1"]
    assert plan.names() == STEPS == gw.PLANS["w1"].names()
    assert all(s.body is not None for s in plan.steps)
    assert [s.name for s in plan.steps if s.gpu] == GPU_STEPS
    assert plan.step("preflight").gate and plan.canary is not None and plan.canary.gpu
    assert all(s.body is None for s in gw.PLANS["w1"].steps)     # the declared plan is unchanged
    assert gw.RUN_PLANS["w2"].names() == gw.PLANS["w2"].names()


def test_the_w1_plan_runs_end_to_end_on_fake_hosts(lab: W1Lab, tmp_path: Path) -> None:
    code = lab.run("--plan", "w1", "--reply", "Go ahead (a test's words).",
                   "--sysmem-fallback", "Prefer No Sysmem Fallback")
    assert code == gw.EXIT_OK, "\n".join(lab.lines)
    assert lab.states() == {s: "pass" for s in STEPS}
    win = lab.window()
    texts = gw.text_map(gw.load_texts())

    # Every step's record: step.json (schema 1), its measurements, logs and the kernel lines.
    for name in STEPS:
        doc = lab.step(name)
        assert (doc["schema"], doc["step"], doc["state"], doc["reason"]) == (1, name, "pass",
                                                                             None)
        assert doc["started_at"] < doc["finished_at"] and doc["measurements"], name
        assert (lab.folder / name / "logs" / "kernel.log").exists()
        if name in GPU_STEPS:
            assert doc["lease"]["purpose"] == gw.lease_purpose(WINDOW, name)
            assert doc["lease"]["hold_s"] > 0 and not doc["lease"]["kept"]
            assert doc["settle"]["result"] == "settled"
            assert [g["trigger"] for g in doc["guard"]] and all(g["ok"] for g in doc["guard"])
        else:
            assert doc["lease"] is None and doc["settle"] is None

    # preflight: every check recorded and passed; the environments' full checks; D13.
    pre = lab.step("preflight")["measurements"]
    assert set(pre["checks"]) == {"confirmations", "no_voxpop_host", "lease_free", "kernel_log",
                                  "card_idle", "env_chatterbox", "env_nq", "kit",
                                  "machine_baseline"}
    assert all(c["state"] == "pass" for c in pre["checks"].values()), pre["checks"]
    assert "Go ahead (a test's words)." in pre["checks"]["confirmations"]["detail"]
    assert pre["checks"]["card_idle"]["fallback"] is True            # D11: no baseline yet
    assert lab.env_calls == [("chatterbox", "full"), ("nq", "full")]
    baseline_doc = lab.record("preflight", "machine-baseline.json")
    assert baseline_doc["kind"] == "machine-baseline" and baseline_doc["counts"]["checks"] > 20
    assert baseline_doc["sysmem_fallback"]["value"] == "prefer_no_fallback"
    assert pre["kit"] == "builtin" and win["kit"]["mode"] == "builtin"
    assert win["decisions"]["kit"]["mode"] == "builtin" and "D13" in win["decisions"]["kit"][
        "reason"]
    assert win["decisions"]["golden_set"] == {"key": "parity-v1-builtin", "provisional": True}

    # idle_baseline: 120 samples, the statistics, window.json and the database (D12).
    idle = lab.step("idle_baseline")["measurements"]
    assert idle["samples"] == 120 and idle["sources"]["stream"] == 120
    assert {"median", "p95", "max", "n"} <= set(idle["stats"]["used_mb"])
    assert idle["stats"]["wsl_used_mb"]["n"] == 120
    assert len((lab.folder / "idle_baseline" / "samples.jsonl").read_text().splitlines()) == 120
    value = win["idle_baseline"]
    assert set(value) == {"measured_at", "used_mb", "util_p95_pct", "driver_version"}
    assert idle["setting"]["written"] is True and idle["lease"]["outcome"] == "acquired"
    db = Database(lab.paths.db_path)
    try:
        [row] = db.read("SELECT value_json FROM settings WHERE key = ?", ("gpu.idle_baseline",))
    finally:
        db.close()
    assert json.loads(row["value_json"]) == value
    # Every later GPU step's guard used the baseline (no D11 fallback).
    assert not any(g["fallback"] for s in GPU_STEPS for g in lab.step(s)["guard"])

    # parity_smoke: ready without CUDA, the timings, memory and RAM; r01-builtin (D13).
    smoke = lab.step("parity_smoke")["measurements"]
    assert smoke["cuda_initialized_at_ready"] is False and smoke["voice"].startswith("the built")
    for key in ("start_s", "load_s", "gen_s", "rtf", "device_before_cuda_mb",
                "device_after_weights_mb", "device_peak_mb", "rss_hwm_after_load_mb",
                "rss_at_rest_mb"):
        assert isinstance(smoke[key], (int, float)), key
    assert smoke["device_after_weights_mb"] > smoke["device_before_cuda_mb"]
    smoke_renders = lab.record("parity_smoke", "renders.json")
    assert [r["key"] for r in smoke_renders["renders"]] == ["g01", "r01-builtin"]
    assert smoke_renders["renders"][0]["seed"] == rules.smoke_seed()
    assert smoke_renders["renders"][1]["text"] == texts["r01"]
    assert win["decisions"]["reference"]["file"] == f"{WINDOW}/parity_smoke/r01-builtin.flac"
    assert sf.info(str(lab.folder / "parity_smoke" / "r01-builtin.flac")).subtype == "PCM_24"

    # golden_a: run A, its repeats, the capability and safe-length renders, in one process.
    a_doc = lab.record("golden_a", "renders.json")
    runs: dict[str, list[dict[str, Any]]] = {}
    for r in a_doc["renders"]:
        runs.setdefault(r["run"], []).append(r)
    assert {k: len(v) for k, v in runs.items()} == {"A": 30, "A_repeat": 6, "capability": 60,
                                                    "safe_length": 18}
    assert a_doc["missing"] == []
    cells = {c["key"]: c for c in rules.golden_cells([f"g{i:02d}" for i in range(1, 11)])}
    assert {r["key"]: r["seed"] for r in runs["A"]} == {k: c["seed"] for k, c in cells.items()}
    assert sorted(r["key"] for r in runs["A_repeat"]) == sorted(
        k for k in cells if k[:3] in ("g05", "g08"))
    assert all(r["text"] == texts[r["item"]] and r["voice_key"] is None for r in runs["A"])
    cap = runs["capability"]
    assert {(r["control"], r["level"], r["value"]) for r in cap} == {
        ("exaggeration", "low", 0.25), ("exaggeration", "default", 0.5),
        ("exaggeration", "high", 0.9), ("cfg_weight", "low", 0.2),
        ("cfg_weight", "default", 0.35), ("cfg_weight", "high", 0.6)}
    assert all(r["params"] == {r["control"]: r["value"]} for r in cap)
    assert len({r["seed"] for r in cap}) == 10        # 5 items x 2 seeds, the same at each level
    safe = runs["safe_length"]
    assert {(r["start_sentence"], r["nominal"]) for r in safe} == {
        (s, n) for s in (1, 6) for n in (200, 350, 500)}
    for r in safe:
        piece = rules.cut_piece(texts["p01"], r["nominal"], start_sentence=r["start_sentence"])
        assert r["text"] == piece["text"] and r["chars"] == piece["chars"]
    for r in a_doc["renders"]:
        path = lab.folder / "golden_a" / r["file"]
        assert path.exists() and gw.file_sha256(path) == r["audio_sha256"]
        assert r["duration_s"] == pytest.approx(r["frames"] / 24000) and r["sample_rate"] == 24000
    a_meas = lab.step("golden_a")["measurements"]
    assert a_meas["golden_set"] == "parity-v1-builtin" and a_meas["missing"] == 0
    assert a_meas["capability"]["renders"] == 60 and a_meas["safe_length"]["renders"] == 18

    # golden_b: run B, and the CPU judge beside it on run A's files.
    b_doc = lab.record("golden_b", "renders.json")
    assert sorted(r["key"] for r in b_doc["renders"]) == sorted(cells)
    assert all(r["run"] == "B" for r in b_doc["renders"])
    under = lab.record("golden_b", "under-load.json")
    assert under["judge"]["model_key"] == gw.NQ_LARGE and under["judge"]["placement"] == "cpu_int8"
    assert under["items"] and set(under["items"]) <= set(cells)
    assert set(under["items"]) | {s["key"] for s in under["skipped"]} == set(cells)
    b_meas = lab.step("golden_b")["measurements"]
    assert b_meas["cpu_judge"]["state"] == "pass" and b_meas["renders"] == 30
    assert [h["device"] for h in lab.step("golden_b")["hosts"]] == ["cuda", "cpu"]

    # known_bad: each first-seed render's defects, with positions; the same bytes again below.
    planted = lab.record("known_bad", "planted.json")
    first = {r["key"]: r for r in runs["A"] if r["attempt"] == 1}
    long_ = [k for k, r in first.items() if r["duration_s"] >= 3.0]
    assert len(planted["items"]) == 2 * len(first) + 2 * len(long_)
    assert {p["source"] for p in planted["items"]} == set(first)
    for item in planted["items"]:
        path = lab.folder / "known_bad" / item["file"]
        assert gw.file_sha256(path) == item["sha256"]
        info = sf.info(str(path))
        assert (info.format, info.subtype, info.samplerate) == ("FLAC", "PCM_24", 24000)
        p = item["planted"]
        assert p["kind"] in gw.K_KINDS and abs(p["at_s"] - p["target_s"]) <= 0.151
        src = lab.folder / "golden_a" / first[item["source"]]["file"]
        again, again_info = gw.plant_defect(sf.read(str(src), dtype="float64")[0], 24000,
                                            p["kind"])
        assert again_info == p and again.shape[0] == info.frames
    assert sorted(lab.derived) == sorted(p["file"] for p in planted["items"])

    # nq_gpu and nq_cpu: large-v3 and turbo on F and K (no H without the kit), 5 files twice.
    f_keys, k_keys = set(cells), {p["key"] for p in planted["items"]}
    for step, placement in (("nq_gpu", "gpu_fp16"), ("nq_cpu", "cpu_int8")):
        doc = lab.record(step, "judges.json")
        assert doc["sets"] == {"H": 0, "F": 30, "K": len(k_keys)}
        assert [(j["model_key"], j["placement"]) for j in doc["judges"]] == [
            (gw.NQ_LARGE, placement), (gw.NQ_TURBO, placement)]
        for j in doc["judges"]:
            assert j["state"] == "pass" and j["errors"] == [] and j["id"].startswith("j_")
            assert set(j["transcripts"]) == f_keys | k_keys
            assert [r["key"] for r in j["repeats"]] == [f"{g}-s1" for g in gw.STABILITY_ITEMS]
            assert j["load"]["load_s"] is not None
            if placement == "cpu_int8":
                assert j["no_cuda"]["libcuda_mapped"] is False
                assert j["no_cuda"]["dxg_opened"] is False and j["no_cuda"]["samples"] > 30
            else:
                assert j["memory"]["device_delta_mb"] > 0 and j["no_cuda"] is None
    cpu_doc = lab.record("nq_cpu", "judges.json")
    assert cpu_doc["threads_16"]["state"] == "not_run" and cpu_doc["loadavg_start"]
    # The step unloaded its models itself: the settle expects back only what the host still
    # held (its last reservation, 0), not its peak, so the release isn't mistaken for a wedge.
    gpu_nq = lab.step("nq_gpu")
    assert gpu_nq["settle"]["host_mb"] == 0 and gpu_nq["hosts"][0]["vram_peak_mb"] >= 4500

    # The M0 judge's transcripts of every golden render.
    m0 = json.loads((lab.folder / "judge-m0.json").read_text())
    assert m0["missing"] == [] and len(m0["renders"]) == 30 + 6 + 60 + 18 + 30
    assert m0["judge"]["model_key"] == gw.NQ_LARGE and m0["judge"]["placement"] == "cpu_int8"
    assert {e["run"] for e in m0["renders"].values()} == {"A", "A_repeat", "capability",
                                                          "safe_length", "B"}

    # nq-probe-data.json in probe_rules.nq_decision's shape: R1 keeps cpu_int8 without H (D13).
    data = json.loads((lab.folder / "nq-probe-data.json").read_text())
    assert len(data["judges"]) == 4 and len({j["id"] for j in data["judges"]}) == 4
    assert {it["set"] for it in data["items"]} == {"F", "K"}
    assert len(data["tts"]["rtf_a"]) == 30 and len(data["tts"]["rtf_b"]) == 30
    [cpu_large] = [j for j in data["judges"]
                   if (j["model_key"], j["placement"]) == (gw.NQ_LARGE, "cpu_int8")]
    assert cpu_large["under_load"] and cpu_large["no_cuda"] == {"libcuda_mapped": False,
                                                                "dxg_opened": False}
    decision = rules.nq_decision(data)
    assert (decision["state"], decision["rule"], decision["placement"],
            decision["provisional"]) == ("not_run", "R1", "cpu_int8", True)
    assert "human-read set (H) wasn't recorded" in decision["reason"]
    for jid, figures in decision["measurements"]["judges"].items():
        k = figures["k"]
        assert k["state"] == "measured" and k["items"] == len(k_keys), jid
        found = {kind: sum(1 for key in k["detected"] if key.endswith(kind))
                 for kind in gw.K_KINDS}
        assert all(found.values()), (jid, found)       # the fake ASR hears every kind of defect
        assert figures["stability"]["state"] == "pass"

    # v2_smoke: the multilingual V2 model, one line.
    v2 = lab.record("v2_smoke", "renders.json")
    assert [(r["key"], r["model_key"], r["params"]) for r in v2["renders"]] == [
        ("g01", "chatterbox-mtl-v2", {"language_id": "en"})]

    # wrap_up: nothing left, the lease free, memory back; decisions, owner time, closed, note.
    wrap = lab.step("wrap_up")["measurements"]
    assert all(c["state"] == "pass" for c in wrap["checks"].values()), wrap["checks"]
    assert win["decisions"]["nq_placement"]["state"] == "pending"
    assert [t["task"] for t in win["owner_time"]] == ["golden_verdicts", "capability_ab",
                                                      "label_check"]
    assert win["owner_time"][2]["state"].startswith("not_run")
    assert win["closed"]["by"] == "wrap_up"
    assert all(win["closed"]["states"][s] == "pass" for s in STEPS[:-1])
    note = (lab.folder / "note-draft.md").read_text()
    assert "# GPU window 1" in note and "`golden_a`" in note

    # The window's evidence and nothing left behind.
    [run] = win["runs"]
    assert run["exit"] == gw.EXIT_OK and run["steps"] == STEPS
    assert run["start_checks"]["lease"]["purpose"] == gw.lease_purpose(WINDOW, "start_check")
    telemetry = (lab.folder / "telemetry.jsonl").read_text().splitlines()
    assert len(telemetry) > 10 and win["stopped"] is None and win["incidents"] == []
    assert lab.lease_free() and lab.kept == []
    out = tmp_path / "note.md"
    assert lab.main("report", "--window", WINDOW, "--out", str(out)) == gw.EXIT_OK
    assert "parity-v1-builtin" in out.read_text()


# ---------------------------------------------------------------------------
# The planted defects (K): deterministic, where §17.4 puts them
# ---------------------------------------------------------------------------

RATE = 24000


def speechlike(seconds: float = 6.0, *, seed: int = 7) -> np.ndarray:
    """Bursts of tone ('words') 0.18-0.24 s long with 0.15-0.25 s of digital silence between, so
    every ±150 ms window holds a silent 20 ms frame."""
    rng = np.random.Generator(np.random.PCG64(seed))
    out: list[np.ndarray] = [np.zeros(int(0.15 * RATE))]
    total = out[0].shape[0]
    while total < seconds * RATE:
        n = int(rng.uniform(0.18, 0.24) * RATE)
        t = np.arange(n) / RATE
        burst = 0.4 * np.sin(2 * math.pi * rng.uniform(110, 220) * t) * np.hanning(n)
        gap = np.zeros(int(rng.uniform(0.15, 0.25) * RATE))
        out += [burst, gap]
        total += n + gap.shape[0]
    return np.concatenate(out)[:int(seconds * RATE)]


@pytest.mark.parametrize("kind", ["truncate_tail", "insert_gap", "drop_span", "repeat_span"])
def test_the_planted_defects_are_deterministic_and_placed_as_spec_17_4_says(
        kind: str, tmp_path: Path) -> None:
    x = speechlike()
    n, d = x.shape[0], x.shape[0] / RATE
    out, info = gw.plant_defect(x, RATE, kind)
    again, info2 = gw.plant_defect(x.copy(), RATE, kind)
    assert info == info2 and out.dtype == np.float64
    assert out.tobytes() == again.tobytes()                # the same samples, bit for bit

    # The same bytes on disk, from an array and from a file, in two places.
    gw.write_audio(tmp_path / "a" / "k.flac", out, RATE)
    gw.write_audio(tmp_path / "b" / "k.flac", again, RATE)
    assert (tmp_path / "a" / "k.flac").read_bytes() == (tmp_path / "b" / "k.flac").read_bytes()
    src = tmp_path / "src.flac"
    sf.write(str(src), x, RATE, format="FLAC", subtype="PCM_24")
    first = gw.plant_file(src, tmp_path / "c.flac", kind)
    second = gw.plant_file(src, tmp_path / "d.flac", kind)
    assert first == second
    assert (tmp_path / "c.flac").read_bytes() == (tmp_path / "d.flac").read_bytes()
    other = gw.plant_file(src, tmp_path / "e.flac", "insert_gap" if kind != "insert_gap"
                          else "truncate_tail")
    assert other != first

    # Snapped: the centre of the quietest 20 ms frame within ±150 ms (here, digital silence).
    frame = int(0.020 * RATE)

    def quiet_at(point: int) -> bool:
        lo = point - frame // 2
        return 0 <= lo and float(np.sum(np.square(x[lo:lo + frame]))) == 0.0

    at, length = info["at"], info["length"]
    assert abs(at - round(info["target_s"] * RATE)) <= int(0.150 * RATE) and quiet_at(at)
    assert info["at_s"] == round(at / RATE, 6) and info["len_s"] == round(length / RATE, 6)
    if kind == "truncate_tail":
        assert info["target_s"] == pytest.approx(0.70 * d) and length == n - at
        assert out.shape[0] == at and out[-1] == 0.0                   # faded out to zero
        fade = int(0.050 * RATE)
        assert np.array_equal(out[:at - fade], x[:at - fade])
        assert np.allclose(out[at - fade:], x[at - fade:at] * np.linspace(1, 0, fade))
    elif kind == "insert_gap":
        assert info["target_s"] == pytest.approx(0.5 * d) and length == 3 * RATE
        assert out.shape[0] == n + length and not np.any(out[at:at + length])
        assert np.array_equal(out[:at], x[:at]) and np.array_equal(out[at + length:], x[at:])
    else:
        end = info["end"]
        span = 0.8 if kind == "drop_span" else 1.2
        assert info["target_s"] == pytest.approx((0.4 if kind == "drop_span" else 0.3) * d)
        assert abs(end - round((info["target_s"] + span) * RATE)) <= int(0.150 * RATE)
        assert quiet_at(end) and length == end - at and info["crossfade"] == int(0.010 * RATE)
        half = info["crossfade"] // 2
        if kind == "drop_span":
            assert out.shape[0] == n - length
            assert np.array_equal(out[:at - half], x[:at - half])
            assert np.array_equal(out[at - half + info["crossfade"]:],
                                  x[end - half + info["crossfade"]:])
        else:
            assert out.shape[0] == n + length
            assert np.array_equal(out[:end - half], x[:end - half])
            assert np.array_equal(out[end + length - half + info["crossfade"]:],
                                  x[end - half + info["crossfade"]:])     # the rest, after it


def test_a_defect_that_does_not_fit_is_refused() -> None:
    with pytest.raises(gw.PlantError, match="3 s or more"):
        gw.plant_defect(speechlike(2.9), RATE, "drop_span")
    with pytest.raises(gw.PlantError, match="3 s or more"):
        gw.plant_defect(speechlike(2.9), RATE, "repeat_span")
    gw.plant_defect(speechlike(2.9), RATE, "truncate_tail")      # the other two still apply
    with pytest.raises(gw.PlantError):
        gw.plant_defect(np.zeros(0), RATE, "insert_gap")
    with pytest.raises(gw.PlantError):
        gw.plant_defect(np.array([0.0, np.nan]), RATE, "truncate_tail")
    with pytest.raises(gw.PlantError):
        gw.plant_defect(speechlike(), RATE, "reverse")
    # Stereo is planted the same way, frame by frame.
    x = speechlike()
    stereo = np.stack([x, 0.5 * x], axis=1)
    out, info = gw.plant_defect(stereo, RATE, "repeat_span")
    mono, mono_info = gw.plant_defect(x, RATE, "repeat_span")
    assert out.shape == (mono.shape[0], 2) and info["at"] == mono_info["at"]
    assert np.allclose(out[:, 0], mono)


# ---------------------------------------------------------------------------
# The preflight is a gate; the kit (D13's other branch)
# ---------------------------------------------------------------------------

def test_the_preflight_records_every_check_and_stops_the_window_when_one_fails(
        lab: W1Lab) -> None:
    lab.env_state["nq"] = "fail"
    lab.set_device(foreign_procs=[{"pid": 4242, "side": "wsl", "app": "VoxPop host",
                                   "argv": ["/usr/bin/python3", "-m", "voxpop_engine.gpu_worker",
                                            "--host", "chatterbox", "--fake"],
                                   "cmdline": "python3 -m voxpop_engine.gpu_worker --host "
                                              "chatterbox --fake"}])
    assert lab.run("--plan", "w1") == gw.EXIT_STOPPED
    states = lab.states()
    assert states["preflight"] == "fail"
    assert all(states[s] == "not_run" for s in STEPS[1:])
    reason = lab.window()["steps"]["preflight"]["reason"]
    assert "env_nq: weights: fake full check of nq" in reason
    assert "no_voxpop_host: VoxPop processes run: pid 4242" in reason
    checks = lab.step("preflight")["measurements"]["checks"]
    assert checks["env_chatterbox"]["state"] == "pass" and checks["kit"]["state"] == "pass"
    assert checks["lease_free"]["state"] == "pass" and checks["kernel_log"]["state"] == "pass"
    stopped = lab.window()["stopped"]
    assert stopped["kind"] == "gate" and stopped["step"] == "preflight"
    assert "not reached" in lab.window()["steps"]["parity_smoke"]["reason"]
    assert not (lab.folder / "parity_smoke").exists()
    assert lab.lease_free()


def test_a_device_incident_in_golden_a_records_every_missing_render(
        lab: W1Lab, monkeypatch: pytest.MonkeyPatch) -> None:
    real_render = gw.render

    async def render(ctx: Any, host: Any, **job: Any) -> Any:
        if (job["run"], job["key"]) == ("A", "g02-s1"):        # the 4th render: a fatal CUDA error
            await host.generate({"model_key": gw.W1_EN, "voice_key": None, "text": "Hi there.",
                                 "language": "en-GB", "seed": 1, "params": {},
                                 "out_wav": str(ctx.scratch / "boom.wav")},
                                fault=[{"name": "cuda", "value": 0.2}])
        return await real_render(ctx, host, **job)

    monkeypatch.setattr(gw, "render", render)
    assert lab.run("--plan", "w1", "--only", "preflight") == gw.EXIT_OK, lab.lines
    assert lab.run("--only", "golden_a") == gw.EXIT_STOPPED
    step = lab.step("golden_a")
    assert step["state"] == "fail" and "device incident" in step["reason"]
    assert step["incident"] and step["settle"]["result"] == "settled"
    doc = lab.record("golden_a", "renders.json")
    assert [r["key"] for r in doc["renders"]] == ["g01-s1", "g01-s2", "g01-s3"]
    first, *rest = doc["missing"]
    assert (first["run"], first["key"]) == ("A", "g02-s1") and "CUDA" in first["reason"]
    assert len(rest) == 114 - 4 and all(m["reason"].startswith("not reached:") for m in rest)
    assert step["measurements"]["missing"] == 111
    win = lab.window()
    assert win["stopped"]["kind"] == "device_incident" and win["incidents"][0]["kind"] == \
        "cuda_error"
    assert lab.lease_free()


def test_wrap_up_copies_the_decided_placement_into_window_json(lab: W1Lab) -> None:
    assert lab.run("--plan", "w1", "--only", "preflight") == gw.EXIT_OK, lab.lines
    (lab.folder / "nq-probe.json").write_text(json.dumps({
        "schema": 1, "kind": "nq_probe", "state": "not_run", "rule": "R1",
        "placement": "cpu_int8", "provisional": True, "decided_at": "2026-12-10T13:00:00.000Z",
        "setting": {"written": True, "setting": "nq_placement", "value": "cpu"}}))
    # No idle baseline was measured, so "memory back" can't be judged: not_measurable.
    assert lab.run("--only", "wrap_up") == gw.EXIT_OK, lab.lines
    assert lab.states()["wrap_up"] == "not_measurable"
    win = lab.window()
    assert win["decisions"]["nq_placement"] == {
        "state": "not_run", "rule": "R1", "placement": "cpu_int8", "provisional": True,
        "decided_at": "2026-12-10T13:00:00.000Z",
        "setting": {"written": True, "value": "cpu", "reason": None},
        "source": f"{WINDOW}/nq-probe.json"}
    checks = lab.step("wrap_up")["measurements"]["checks"]
    assert checks["memory_back"]["state"] == "not_measurable"
    assert checks["no_voxpop_process"]["state"] == checks["lease_free"]["state"] == "pass"
    assert win["closed"]["by"] == "wrap_up" and (lab.folder / "note-draft.md").exists()


def test_after_a_device_incident_the_w1_canary_runs_first(lab: W1Lab) -> None:
    assert lab.run("--plan", "w1", "--only", "preflight") == gw.EXIT_OK, lab.lines
    path = lab.folder / "window.json"
    win = json.loads(path.read_text())
    incident = "i_0123456789abcdef"
    win["incidents"] = [{"id": incident, "kind": "cuda_error", "step": "parity_smoke",
                         "detected_at": "2026-12-10T11:00:00.000Z", "detail": "a test's incident",
                         "settle": None, "outcome": "open"}]
    win["stopped"] = {"kind": "device_incident", "step": "parity_smoke",
                      "reason": "a test's incident", "at": "2026-12-10T11:00:01.000Z",
                      "incident": incident}
    path.write_text(json.dumps(win))
    assert lab.run("--only", "parity_smoke") == gw.EXIT_REFUSED        # waits for the owner
    assert lab.run("--only", "parity_smoke", "--continue-after-incident") == gw.EXIT_OK, \
        lab.lines
    canary = lab.step("canary")
    assert canary["state"] == "pass" and canary["lease"]["purpose"].endswith(":canary")
    assert canary["measurements"]["canary"]["result"] == "pass"
    assert [o["file"] for o in canary["outputs"]] == ["canary.flac"]
    win = lab.window()
    assert win["incidents"][0]["outcome"] == "recovered" and win["stopped"] is None
    assert win["steps"]["parity_smoke"]["state"] == "pass"


def test_with_the_owner_kit_r01_is_prepared_and_h_is_transcribed(lab: W1Lab) -> None:
    folder = make_kit(lab)
    assert lab.run("--plan", "w1", "--only", "preflight") == gw.EXIT_OK, lab.lines
    win = lab.window()
    assert win["kit"]["mode"] == "kit" and set(win["kit"]["files"]) == set(KIT_KEYS)
    assert win["decisions"]["golden_set"] == {"key": "parity-v1", "provisional": False}

    assert lab.run("--only", "parity_smoke") == gw.EXIT_OK, lab.lines
    smoke = lab.record("parity_smoke", "renders.json")
    assert [r["key"] for r in smoke["renders"]] == ["g01"]          # no r01-builtin with a kit
    assert smoke["renders"][0]["voice_key"] == "r01"
    prepare = smoke["smoke"]["prepare"]
    assert prepare["voice_key"] == "r01" and prepare["file"] == "r01.flac"
    assert prepare["trim"]["end_s"] > prepare["trim"]["start_s"]
    assert lab.window()["decisions"]["reference"] == {"mode": "kit", "key": "r01",
                                                      "file": "kit:r01.flac"}
    assert gw.file_sha256(folder / "r01.flac") == lab.window()["kit"]["files"]["r01"]["sha256"]

    assert lab.run("--only", "nq_gpu") == gw.EXIT_OK, lab.lines
    doc = lab.record("nq_gpu", "judges.json")
    assert doc["sets"] == {"H": 12, "F": 0, "K": 0}
    for j in doc["judges"]:
        assert j["state"] == "pass" and set(j["transcripts"]) == set(KIT_KEYS)
        assert j["repeats"] == []                                    # no F render to repeat
    data = json.loads((lab.folder / "nq-probe-data.json").read_text())
    h = [it for it in data["items"] if it["set"] == "H"]
    texts = gw.text_map(gw.load_texts())
    assert {it["key"]: it["label"] for it in h} == {k: texts[k] for k in KIT_KEYS}
    assert all(it["label_checked"] is False and len(it["transcripts"]) == 2 for it in h)
    # The fake owner's reading is heard as written: WER 0 on H for both GPU judges.
    figures = rules.nq_decision(data)["measurements"]["judges"]
    assert all(f["h"]["state"] == "measured" and f["h"]["wer"] == 0 for f in figures.values()
               if f["placement"] == "gpu_fp16")
