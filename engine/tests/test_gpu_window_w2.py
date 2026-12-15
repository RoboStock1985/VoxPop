"""Window 2's plan on fakes (SPEC §17.5, §17.6; M0-PLAN D14, D21).

``tools/gpu_window.py run --plan w2`` runs the preflight, the five spikes in §17.5's order, the
CPU judge and the wrap-up end to end, with fake spike scripts and fake model servers in place of
the engines. Every spike process starts through the real server shim (§8.14): it leads its own
process group, holds the step's lease OFD and carries the ownership marker. Each spike writes its
schema-1 record (``spikes/<record>.json``, ZONOS3's two paths apart, D21) with a verdict, which
``judge`` makes final from p01's WER by the M0 judge (a fake nq host).

The acceptance: a spike step writes a schema-1 record and verdict; a fake server is stopped by
SIGTERM to its process group and nothing else (its child, in the same group, gets it too, and
nothing is killed); a reached cap ends the step ``fail`` with reason ``timebox``. Also: an
override attempt after a failure (``works_with_overrides``), a spike that can't start (blocked
without GPU work, D14), an ``env`` override the lock doesn't name (its attempt fails before
anything starts), an unintelligible p01 (blocked by the judge), a fatal CUDA error and a server's
HTTP 5xx (device incidents that stop the window), a hung server (never killed: the window stops
with the lease held through the server's OFD), the ggml spike moved to M4 when time runs out, and
a cache leak recorded.

Everything runs on the test root: the fake device, the scripted kernel log, a test lease
directory, fake hosts and fake spike processes, a temporary home for the cache listings, ports
picked free on 127.0.0.1, and small caps. The real lease directory is guarded, and the real
machine can't be built here. The only processes a test kills are the fake servers it left hung
on purpose.
"""
from __future__ import annotations

import fcntl
import hashlib
import json
import os
import signal
import socket
import sys
import time
from collections.abc import Iterator
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pytest
import soundfile as sf

from tests.helpers import procs
from tests.helpers.tools import load_tool
from voxpop_engine import evidence, fake_device, fake_tts, gpu, guard, interop, lease, lifecycle
from voxpop_engine import worker_client as wc
from voxpop_engine.config import Paths

gw = load_tool("gpu_window")

NOW = datetime(2026, 12, 10, 12, 0, tzinfo=timezone.utc)
TODAY = "20261210"
WINDOW = f"{TODAY}-w2"
W1_WINDOW = "20261209-w1"
STEPS = ["preflight", "spike_chatterbox_v3", "spike_qwen3tts", "spike_voxcpm2",
         "spike_zonos3_cuda", "spike_zonos3_ggml", "judge", "wrap_up"]
SPIKE_STEPS = STEPS[1:6]
RECORDS = {"spike_chatterbox_v3": "chatterbox-v3", "spike_qwen3tts": "qwen3tts",
           "spike_voxcpm2": "voxcpm2", "spike_zonos3_cuda": "zonos3-cuda_server",
           "spike_zonos3_ggml": "zonos3-ggml_cuda"}
ENGINE_DIR = Path(__file__).resolve().parents[1]
SERVER_VRAM_MB = 8000
SPIKE_VRAM_MB = 5000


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
    """The real card, PowerShell, the real shell, the environments, the keeper and the real
    spike tools are out of reach (§9.7.1)."""
    def refuse(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError("a T0 test reached the real machine")
    for name in ("real_machine", "spawn_keeper", "real_shell", "run_envcheck",
                 "real_spike_tools"):
        monkeypatch.setattr(gw, name, refuse)
    monkeypatch.setattr(gpu, "real_readings", refuse)
    monkeypatch.setattr(interop, "run_powershell", refuse)


@pytest.fixture(autouse=True)
def _fake_time(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("VOXPOP_FAKE_TIME_SCALE", "VOXPOP_FAKE_CRASH_AT", "CUDA_VISIBLE_DEVICES",
                 "VOXPOP_GPU_WINDOW", "VOXPOP_GPU_LEASE_DIR", "VOXPOP_HOME", "VOXPOP_MODELS"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("VOXPOP_FAKE_SEC_PER_SEC", "0.002")
    monkeypatch.setattr(wc, "_code_sha256", None)


@pytest.fixture
def signals(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, int, int]]:
    """Every ``os.kill`` and ``os.killpg`` this process sends (they still go out)."""
    sent: list[tuple[str, int, int]] = []
    real_kill, real_killpg = os.kill, os.killpg

    def kill(pid: int, sig: int) -> None:
        sent.append(("kill", pid, int(sig)))
        real_kill(pid, sig)

    def killpg(pgid: int, sig: int) -> None:
        sent.append(("killpg", pgid, int(sig)))
        real_killpg(pgid, sig)

    monkeypatch.setattr(os, "kill", kill)
    monkeypatch.setattr(os, "killpg", killpg)
    return sent


# ---------------------------------------------------------------------------
# The fake engines: a spike script (in process, a server's client, --server-argv) and a server
# ---------------------------------------------------------------------------

FAKE_SPIKE = r'''
import json, os, sys, time, urllib.error, urllib.request
sys.path.insert(0, ENGINE_DIR)
from voxpop_engine import fake_device, fake_tts

args = sys.argv[1:]
job = json.load(open(args[args.index("--job") + 1]))
home = os.environ["VOXPOP_OWNER_HOME"]
plan = json.load(open(BEHAVIOUR)).get(job["record"], {})
mode = plan.get(str(job["attempt"]), plan.get("*", "ok"))


def log(msg):
    print(f"fake spike {job['record']} attempt {job['attempt']}: {msg}", file=sys.stderr,
          flush=True)


if "--server-argv" in args:
    srv = job["server"]
    print(json.dumps([sys.executable, "-s", SERVER, "--port", str(srv["port"]), "--record",
                      job["record"], "--start", str(srv["start"]), "--home", home,
                      "--ratio", str(srv["memory_ratio"])]))
    sys.exit(0)

result_path = args[args.index("--result") + 1]


def write(doc):
    with open(result_path + ".part", "w") as f:
        json.dump({"schema": 1, **doc}, f)
    os.replace(result_path + ".part", result_path)


def render(line, rate, garble=0):
    faults = [{"name": "garble", "value": garble}] if garble else []
    started = time.monotonic()
    r = fake_tts.render(job["model_key"], "spike-clone", line["seed"], line["text"], {},
                        faults, rate)
    key = fake_tts.audio_key(r.samples)
    fake_tts.write_sidecar(home, fake_tts.sidecar_dict(
        key=key, model_key=job["model_key"], voice_key="spike-clone", seed=line["seed"],
        text=line["text"], rendered=r, faults=faults))
    with open(line["out_wav"], "wb") as f:
        f.write(fake_tts.wav_bytes(r.samples, rate))
    return {"gen_s": round(time.monotonic() - started + 0.01 * r.duration, 4),
            "audio_s": round(r.duration, 3)}


def status(name):
    with open("/proc/self/status") as f:
        for line in f:
            if line.startswith(name + ":"):
                return round(int(line.split()[1]) / 1024, 1)


if job["path"] == "in_process":
    log(f"mode {mode}, overrides {[o['name'] for o in job['overrides']]}")
    if mode == "cuda_fatal":
        write({"ok": False, "error": {"kind": "cuda_fatal",
                                      "message": "CUDA error: an illegal memory access"}})
        sys.exit(1)
    if mode == "fail":
        write({"ok": False, "error": {"kind": "load",
                                      "message": "fake: the model didn't load like this"}})
        sys.exit(1)
    fake_device.write_reservation(home, plan.get("vram_mb", 5000))
    if mode == "hang":
        log("hangs until SIGTERM")
        while True:
            time.sleep(0.05)
    if plan.get("leak_home"):
        leak = os.path.join(plan["leak_home"], ".cache", "fake-engine", "kernels.bin")
        os.makedirs(os.path.dirname(leak), exist_ok=True)
        with open(leak, "wb") as f:
            f.write(b"x" * 64)
    rate = plan.get("rate", 24000)
    lines = {}
    for line in job["lines"]:
        lines[line["key"]] = render(line, rate, plan.get("garble", 0)
                                    if line["role"] == "passage" else 0)
        if line.get("pieces"):
            lines[line["key"]]["pieces"] = len(line["pieces"])
    time.sleep(job["rest_s"])
    write({"ok": True, "error": None, "cuda": {"initialized": True, "params_on_cuda": True},
           "sample_rate": rate,
           "times": {"first_start_s": 0.4, "jit_s": None, "load_s": 0.3,
                     "warmup_s": lines["g01"]["gen_s"]},
           "lines": lines,
           "vram": {"max_memory_reserved_mb": 4600.0, "context_mb": 400.0,
                    "preallocated": False},
           "ram": {"load_peak_mb": status("VmHWM"), "steady_mb": status("VmRSS")},
           "source": {"repo": "https://example.invalid/fake-engine", "commit": "0" * 40},
           "notes": ["a fake spike"]})
    sys.exit(0)

srv = job["server"]
until = time.monotonic() + max(5.0, float(srv.get("ready_timeout_s") or 30.0))
while True:
    try:
        with urllib.request.urlopen(srv["url"] + "/health", timeout=2) as r:
            if json.load(r).get("ready"):
                break
    except OSError:
        pass
    if time.monotonic() > until:
        write({"ok": False, "error": {"kind": "other", "message": "the server never came up"}})
        sys.exit(1)
    time.sleep(0.05)
first_start = round(time.time() - srv["started_at"], 3)
lines = {}
done = {}
for line in job["lines"]:
    body = json.dumps({"text": line["text"], "seed": line["seed"], "out_wav": line["out_wav"],
                       "model_key": job["model_key"], "role": line["role"]}).encode()
    request = urllib.request.Request(srv["url"] + "/tts", data=body,
                                     headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=30) as r:
            done = json.load(r)
    except urllib.error.HTTPError as exc:
        write({"ok": False, "error": {"kind": "server_error" if exc.code >= 500 else "generate",
                                      "message": f"HTTP {exc.code} on {line['key']}"}})
        sys.exit(1)
    except OSError as exc:
        write({"ok": False, "error": {"kind": "server_error",
                                      "message": f"a dropped connection on {line['key']}: {exc}"}})
        sys.exit(1)
    lines[line["key"]] = {"gen_s": done["gen_s"], "audio_s": done["audio_s"]}
write({"ok": True, "error": None, "sample_rate": done["sample_rate"],
       "times": {"first_start_s": first_start, "jit_s": 0.0, "load_s": 0.2,
                 "warmup_s": lines["g01"]["gen_s"]},
       "lines": lines, "vram": {}, "notes": ["a fake client"]})
'''

FAKE_SERVER = r'''
import json, os, signal, subprocess, sys, time
from http.server import BaseHTTPRequestHandler, HTTPServer
sys.path.insert(0, ENGINE_DIR)
from voxpop_engine import fake_device, fake_tts

args = sys.argv[1:]


def opt(name):
    return args[args.index(name) + 1]


port, record, start, home = int(opt("--port")), opt("--record"), int(opt("--start")), opt("--home")
plan = json.load(open(BEHAVIOUR)).get(record, {})
mode = plan.get("server", "ok")


def note(what):
    with open(plan["signals_log"], "a") as f:
        f.write(what + "\n")


CHILD = """
import os, signal, sys, time
def term(signum, frame):
    with open(sys.argv[1], "a") as f:
        f.write(f"child {os.getpid()} pgid {os.getpgrp()} got {signum}\\n")
    os._exit(0)
signal.signal(signal.SIGTERM, term)
while True:
    time.sleep(0.05)
"""
child = subprocess.Popen([sys.executable, "-c", CHILD, plan["signals_log"]])


def on_term(signum, frame):
    note(f"server {os.getpid()} pgid {os.getpgrp()} got {signum}")
    if mode != "ignore_term":
        os._exit(0)


signal.signal(signal.SIGTERM, on_term)
fake_device.write_reservation(home, plan.get("vram_mb", 8000))
note(f"server {os.getpid()} pgid {os.getpgrp()} start {start} ratio {opt('--ratio')} "
     f"child {child.pid} FLA_TILELANG {os.environ.get('FLA_TILELANG')}")


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send(self, code, doc):
        data = json.dumps(doc).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        self.send(200, {"ready": True})

    def do_POST(self):
        req = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if mode == "error_500" and req["role"] == "passage":
            self.send(500, {"error": "fake"})
            return
        rate = plan.get("rate", 44100)
        started = time.monotonic()
        r = fake_tts.render(req["model_key"], "spike-clone", req["seed"], req["text"], {}, (),
                            rate)
        fake_tts.write_sidecar(home, fake_tts.sidecar_dict(
            key=fake_tts.audio_key(r.samples), model_key=req["model_key"],
            voice_key="spike-clone", seed=req["seed"], text=req["text"], rendered=r, faults=()))
        with open(req["out_wav"], "wb") as f:
            f.write(fake_tts.wav_bytes(r.samples, rate))
        self.send(200, {"gen_s": round(time.monotonic() - started + 0.005 * r.duration, 4),
                        "audio_s": round(r.duration, 3), "sample_rate": rate})


HTTPServer(("127.0.0.1", port), Handler).serve_forever()
'''


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


class FastClock:
    """Real time, with the guard's and D11's one-second waits cut a hundredfold."""

    def monotonic(self) -> float:
        return time.monotonic()

    def time(self) -> float:
        return time.time()

    def sleep(self, seconds: float) -> None:
        time.sleep(max(0.0, seconds) / 100)


class W2Lab:
    """The fake machine for ``gpu_window.main`` with the plans ``run`` uses: fake spike tools
    (scripts, locks, ports, caps, a home for the caches), window 1's ``r01-builtin`` and idle
    baseline, and the snapshots the spikes load from. ``behaviour`` scripts the fakes per
    record (attempt -> ``ok``, ``fail``, ``hang`` or ``cuda_fatal``; ``garble``; ``leak_home``;
    ``server``: ``ok``, ``error_500`` or ``ignore_term``)."""

    def __init__(self, paths: Paths, tmp: Path) -> None:
        self.paths = paths
        self.tmp = tmp
        self.lines: list[str] = []
        self.kept: list[tuple[int, str]] = []
        self.env_calls: list[tuple[str, str]] = []
        self.env_state = {env: "pass" for env in gw.W2_ENVS}
        self.user_home = tmp / "user-home"
        (self.user_home / ".cache" / "pip").mkdir(parents=True)
        (self.user_home / ".cache" / "pip" / "old.whl").write_bytes(b"old")
        (self.user_home / ".nv").mkdir()
        self.signals_log = tmp / "signals.log"
        self.behaviour: dict[str, dict[str, Any]] = {
            name: {"signals_log": str(self.signals_log)} for name in RECORDS.values()}
        self.behaviour_path = tmp / "behaviour.json"
        scripts = tmp / "spike"
        scripts.mkdir()
        self.server_script = scripts / "fake_server.py"
        self.spike_script = scripts / "fake_spike.py"
        head = f"ENGINE_DIR = {str(ENGINE_DIR)!r}\nBEHAVIOUR = {str(self.behaviour_path)!r}\n"
        self.server_script.write_text(head + FAKE_SERVER)
        self.spike_script.write_text(head + f"SERVER = {str(self.server_script)!r}\n"
                                     + FAKE_SPIKE)
        self.missing_scripts: set[str] = set()
        self.caps: dict[str, float] = {}
        self.now = NOW.timestamp()
        self.ports = {gw.CUDA_SERVER: free_port(), gw.GGML_CUDA: free_port()}
        binary = tmp / "zonos3-ggml-server"
        binary.write_bytes(b"\x7fELF a fake ggml-CUDA server")
        self.ggml: dict[str, Any] | None = {
            "schema": 1, "binary": str(binary),
            "sha256": hashlib.sha256(binary.read_bytes()).hexdigest(), "blocker": None}
        host_env = {"PYTORCH_CUDA_ALLOC_CONF": "expandable_segments:True"}
        self.locks = {env: (hashlib.sha256(env.encode()).hexdigest(), {
            "schema": 1, "env": env, "host_env": dict(host_env),
            "sources": [{"repo": f"https://example.invalid/{env}", "commit": "a" * 40}]})
            for env in ("chatterbox-v3", "qwen3tts", "voxcpm2")}
        self.locks["zonos3"] = (hashlib.sha256(b"zonos3").hexdigest(), {
            "schema": 1, "env": "zonos3",
            "host_env": {**host_env, "FLA_TILELANG": "0", "ZONOS3_USE_TRAINING_SONIC_EXPERTS": "0"},
            "source": {"repo": "https://example.invalid/ZONOS3-Mini", "commit": "b" * 40}})
        for spec in gw.SPIKES:
            snapshot = gw.snapshot_dir(paths, spec.weights)
            assert snapshot is not None
            (snapshot / "gguf").mkdir(parents=True, exist_ok=True)
        # An exited process's VRAM comes back promptly, as the driver frees it at exit (the
        # fake device's default 0.5 s would outlast the settle's scaled 0.1 s minimum).
        fake_device.write_device(paths.app_home, settle_s=0.02)
        self.make_window_1()

    def make_window_1(self) -> None:
        """Window 1's traces window 2 uses: ``r01-builtin`` (D13) and the idle baseline."""
        folder = gw.windows_dir(self.paths.library_root) / W1_WINDOW
        (folder / "parity_smoke").mkdir(parents=True)
        text = gw.text_map(gw.load_texts())["r01"]
        r01 = fake_tts.render("chatterbox-en", None, 7, text, {}, (), 24000)
        sf.write(str(folder / "parity_smoke" / "r01-builtin.flac"), r01.samples, 24000,
                 format="FLAC", subtype="PCM_24")
        versions = gpu.fake_readings(self.paths.app_home).windows.versions()
        baseline = guard.compute_baseline(
            [{"used_mb": 0, "total_mb": 32607, "util_pct": 0}] * guard.BASELINE_MIN_SAMPLES,
            driver_version=versions["driver_version"], measured_at=gw.instant())
        (folder / "window.json").write_text(json.dumps({
            "schema": 1, "window_id": W1_WINDOW, "plan": "w1", "steps": {},
            "idle_baseline": baseline,
            "decisions": {"reference": {"mode": "builtin", "key": "r01-builtin",
                                        "file": f"{W1_WINDOW}/parity_smoke/r01-builtin.flac",
                                        "seed": 7}}}))

    def env_check(self, env: str, mode: str) -> dict[str, Any]:
        self.env_calls.append((env, mode))
        state = self.env_state[env]
        return {"schema": 1, "env": env, "mode": mode, "state": state,
                "reason": None if state == "pass" else f"fake: {env} doesn't pass",
                "checks": [{"key": "weights", "state": state,
                            "message": f"fake {mode} check of {env}"}]}

    def keep(self, fd: int, purpose: str) -> dict[str, Any]:
        self.kept.append((fd, purpose))
        return {"kept_by": "test", "purpose": purpose}

    def tools(self) -> Any:
        missing = self.tmp / "no-such-script.py"
        return gw.SpikeTools(
            python=lambda env: sys.executable,
            script=lambda name: str(missing if name in self.missing_scripts
                                    else self.spike_script),
            env_lock=lambda env: self.locks.get(env, (None, {})),
            ggml_build=lambda: self.ggml, user_home=self.user_home, ports=dict(self.ports),
            cap_s=lambda spec: self.caps.get(spec.step, 120.0), exit_s=5.0,
            now=lambda: self.now, argv_timeout_s=60.0)

    def machine(self, home: Path, library: Path) -> Any:
        assert Path(home) == self.paths.app_home and Path(library) == self.paths.library_root
        self.behaviour_path.write_text(json.dumps(self.behaviour))
        fake = gpu.fake_readings(home)
        client = lease.LeaseClient(self.paths.lease_dir, fake=True)
        return gw.Machine(
            readings=gpu.GpuReadings(device=fake.device, windows=fake.windows, clock=FastClock()),
            scan=guard.FakeProcessScan.from_device(home),
            kernel=evidence.ScriptedKernelLog(home), lease=gw.WindowLease(client),
            engine=gw.EngineGate(lifecycle.EngineLock(lifecycle.lock_path(self.paths))),
            host_paths=self.paths, fake_hosts=True, time_scale=0.05, lease_wait_s=2.0,
            telemetry_interval_s=0.05, host_exit_s=10.0, baseline=lambda: None,
            keep_lease=self.keep, env_check=self.env_check, idle_interval_s=0.005, rest_s=0.2,
            spikes=self.tools())

    def run(self, *args: str) -> int:
        argv = ["run", "--window", WINDOW, *args, "--library", str(self.paths.library_root),
                "--home", str(self.paths.app_home)]
        return gw.main(argv, env={"VOXPOP_GPU_WINDOW": TODAY}, now=lambda: NOW,
                       machine_factory=self.machine, out=self.lines.append)

    def preflight(self) -> None:
        assert self.run("--plan", "w2", "--only", "preflight") == gw.EXIT_OK, self.lines

    @property
    def folder(self) -> Path:
        return gw.windows_dir(self.paths.library_root) / WINDOW

    def window(self) -> dict[str, Any]:
        return json.loads((self.folder / "window.json").read_text())

    def step(self, name: str) -> dict[str, Any]:
        return json.loads((self.folder / name / "step.json").read_text())

    def spike(self, step: str) -> dict[str, Any]:
        return json.loads((self.folder / "spikes" / f"{RECORDS[step]}.json").read_text())

    def states(self) -> dict[str, str]:
        return {k: v["state"] for k, v in self.window()["steps"].items()}

    def signal_lines(self) -> list[str]:
        return self.signals_log.read_text().splitlines() if self.signals_log.exists() else []

    def lock_free(self) -> bool:
        """A fresh OFD of the lease file tries the lock, as another app would, and lets go."""
        probe = os.open(self.paths.lease_dir / lease.LOCK_NAME, os.O_RDWR | os.O_CLOEXEC)
        try:
            fcntl.flock(probe, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return False
        finally:
            os.close(probe)     # closing the probe's OFD lets go of a lock it took
        return True

    def close(self) -> None:
        for fd, _ in self.kept:
            try:
                os.close(fd)
            except OSError:
                pass
        self.kept.clear()


@pytest.fixture
def lab(paths: Paths, tmp_path: Path) -> Iterator[W2Lab]:
    lab = W2Lab(paths, tmp_path)
    try:
        yield lab
    finally:
        lab.close()
        procs.assert_none_left(paths.app_home)


def library_path(lab: W2Lab, ref: str) -> Path:
    """A record's ``library:`` evidence as a path."""
    assert ref.startswith("library:"), ref
    return lab.paths.library_root / ref[len("library:"):]


# ---------------------------------------------------------------------------
# The plan
# ---------------------------------------------------------------------------

def test_the_run_plans_attach_every_w2_body_and_a_canary() -> None:
    plan = gw.RUN_PLANS["w2"]
    assert plan.names() == STEPS == gw.PLANS["w2"].names()
    assert all(s.body is not None for s in plan.steps)
    assert all(s.body is None for s in gw.PLANS["w2"].steps)     # the declared plan is unchanged
    assert [s.name for s in plan.steps if s.gpu] == SPIKE_STEPS
    assert plan.step("preflight").gate and plan.canary is not None and plan.canary.gpu
    assert [s.name for s in plan.steps if s.later_ok] == ["judge", "wrap_up"]
    # §17.5's table: the order, paths, caps and overrides; D21's two ZONOS3 records.
    specs = [gw.SPIKE_BY_STEP[s] for s in SPIKE_STEPS]
    assert [s.record for s in specs] == list(RECORDS.values())
    assert [s.path for s in specs] == ["in_process"] * 3 + ["cuda_server", "ggml_cuda"]
    assert [s.cap_min for s in specs] == [45, 45, 45, 120, 90]
    assert [[[o.name for o in a] for a in s.attempts] for s in specs] == [
        [[], ["tf32", "watermarker_device"]], [[]], [[], ["optimize"]],
        [["FLA_TILELANG", "ZONOS3_USE_TRAINING_SONIC_EXPERTS"],
         ["FLA_TILELANG", "ZONOS3_USE_TRAINING_SONIC_EXPERTS", "--attn"]], [[]]]
    assert gw.SPIKE_PORTS == {"cuda_server": 8686, "ggml_cuda": 8687}


def test_p01_is_split_at_sentence_ends_and_cache_changes_are_found(tmp_path: Path) -> None:
    text = gw.text_map(gw.load_texts())["p01"]
    pieces = gw.split_passage(text, 350)
    assert pieces is not None and all(len(p) <= 350 for p in pieces) and len(pieces) > 1
    assert " ".join(pieces) == " ".join(text.split())
    assert gw.split_passage(text, 0) == [text] and gw.split_passage(text, None) is None
    home = tmp_path / "home"
    (home / ".cache" / "a").mkdir(parents=True)
    (home / ".cache" / "a" / "kept").write_bytes(b"1")
    (home / ".cache" / "a" / "grows").write_bytes(b"1")
    before = gw.list_caches(home)
    assert before["roots"] == {".cache": True, ".nv": False, ".triton": False}
    (home / ".cache" / "a" / "grows").write_bytes(b"12")
    (home / ".triton" / "cache").mkdir(parents=True)
    (home / ".triton" / "cache" / "k.so").write_bytes(b"k")
    leaks = gw.cache_leaks(before, gw.list_caches(home))
    assert [(x["path"], x["change"]) for x in leaks] == [
        ("~/.cache/a/grows", "changed"), ("~/.triton", "new"), ("~/.triton/cache", "new"),
        ("~/.triton/cache/k.so", "new")]


# ---------------------------------------------------------------------------
# End to end, and the acceptance
# ---------------------------------------------------------------------------

def test_the_w2_plan_runs_end_to_end_on_fakes(lab: W2Lab,
                                             signals: list[tuple[str, int, int]]) -> None:
    lab.behaviour["chatterbox-v3"].update({"1": "fail", "2": "ok"})    # works with overrides
    lab.behaviour["qwen3tts"]["leak_home"] = str(lab.user_home)         # a cache leak
    lab.behaviour["voxcpm2"]["garble"] = 80                              # p01 not intelligible
    code = lab.run("--plan", "w2", "--reply", "Go ahead (a test's words).")
    assert code == gw.EXIT_OK, "\n".join(lab.lines)
    assert lab.states() == {s: "pass" for s in STEPS}
    win = lab.window()
    assert win["stopped"] is None and win["incidents"] == []

    # The preflight: every gate check, the environments' full checks, each spike ready.
    pre = lab.step("preflight")["measurements"]
    assert set(pre["checks"]) == {"confirmations", "no_voxpop_host", "lease_free", "kernel_log",
                                  "card_idle", "kit", "reference"}
    assert all(c["state"] == "pass" for c in pre["checks"].values()), pre["checks"]
    assert pre["checks"]["card_idle"]["fallback"] is False          # window 1's baseline
    assert pre["reference"] == "r01-builtin" and win["decisions"]["reference"]["mode"] == \
        "builtin"
    assert lab.env_calls == [(env, "full") for env in gw.W2_ENVS]
    assert all(s["ready"] for s in pre["spikes"].values()), pre["spikes"]

    for step in SPIKE_STEPS:
        doc, rec = lab.step(step), lab.spike(step)
        # step.json: the lease section, the guard before each context, the settle.
        assert doc["lease"]["purpose"] == gw.lease_purpose(WINDOW, step)
        assert doc["lease"]["hold_s"] > 0 and not doc["lease"]["kept"]
        assert doc["settle"]["result"] == "settled"
        assert doc["guard"] and all(g["ok"] and g["trigger"] == guard.TRIGGER_CONTEXT
                                    for g in doc["guard"])
        # §17.6's record: schema 1, its fields, and the spike step's copy (before the judge).
        copy = json.loads((lab.folder / step / "spike.json").read_text())
        assert copy["record"] == rec["record"] and copy["provisional"] is True
        assert copy["verdict"] == rec.get("judged", {}).get("verdict_before", rec["verdict"])
        assert rec["schema"] == 1 and rec["window_id"] == WINDOW and rec["step"] == step
        spec = gw.SPIKE_BY_STEP[step]
        assert (rec["engine"], rec["path"], rec["env"]) == (spec.engine, spec.path, spec.env)
        assert rec["env_lock_sha256"] == lab.locks[spec.env][0]
        assert rec["source"]["commit"] in ("a" * 40, "b" * 40)
        assert rec["model_key"] == spec.model_key and len(rec["model_rev"]) == 40
        assert rec["verdict"] in gw.VERDICTS and rec["provisional"] is False
        m = rec["measurements"]
        assert m["cuda_ok"] is True and m["sample_rate"] in (24000, 44100)
        assert m["load_s"] is not None and m["first_start_s"] is not None
        passage = m["passage"]
        assert passage["key"] == "p01" and passage["chars"] == 1086 and passage["words"] > 150
        assert passage["audio_s"] > 30 and 0 < passage["rtf"] < 1
        assert passage["wer"] is not None and passage["cer"] is not None
        assert m["vram_peak_mb"] >= 4000 and m["ram_load_peak_mb"] > 0
        assert m["vram_method"] == ("in_process" if spec.path == "in_process" else
                                    "device_delta")
        assert rec["timebox"]["window_cap_min"] == spec.cap_min
        assert rec["timebox"]["reached"] is False
        assert rec["evidence"] and all(library_path(lab, e).is_file() for e in rec["evidence"])
        assert any(e.endswith(".p01.flac") for e in rec["evidence"])
        assert (lab.folder / step / "caches.json").is_file()

    cbx = lab.spike("spike_chatterbox_v3")
    assert cbx["verdict"] == "works_with_overrides" and cbx["blocker"] is None
    assert [o["name"] for o in cbx["overrides"]] == ["tf32", "watermarker_device"]
    assert [a["state"] for a in cbx["attempts"]] == ["failed", "works"]
    assert "didn't load" in cbx["attempts"][0]["symptom"]
    assert cbx["settles"] and cbx["settles"][0]["result"] == "settled"   # between the attempts
    job = json.loads((lab.folder / "spike_chatterbox_v3" / "attempt-2" / "job.json").read_text())
    assert job["params"]["language_id"] == "en" and job["params"]["cfg_weight"] == 0.35
    assert job["reference"]["key"] == "r01-builtin" and len(job["reference"]["sentences"]) == 5
    assert all(len(p) <= 350 for p in job["lines"][1]["pieces"])
    assert job["snapshot"].endswith("/snapshots/5bb1f6ee58e50c3b8d408bc82a6d3740c2db6e18")
    assert cbx["measurements"]["vram_peak_mb"] == 5000.0                  # reserved + context
    assert cbx["measurements"]["ram_steady_mb"] > 0

    qwen = lab.spike("spike_qwen3tts")
    assert qwen["verdict"] == "works" and qwen["overrides"] == []
    assert qwen["cache_leak_count"] >= 1
    assert "~/.cache/fake-engine/kernels.bin" in {x["path"]
                                                    for x in qwen["measurements"]["cache_leaks"]}
    assert lab.spike("spike_chatterbox_v3")["cache_leak_count"] == 0

    vox = lab.spike("spike_voxcpm2")                    # works in the window; the judge blocks it
    assert vox["verdict"] == "blocked" and vox["judged"]["verdict_before"] == "works"
    assert vox["measurements"]["passage"]["wer"] > 0.15
    assert vox["blocker"]["symptom"].startswith("p01 isn't intelligible: WER")
    assert vox["intelligibility"]["state"] == "fail"

    cuda = lab.spike("spike_zonos3_cuda")
    assert cuda["verdict"] == "works_with_overrides"
    assert [o["name"] for o in cuda["overrides"]] == ["FLA_TILELANG",
                                                      "ZONOS3_USE_TRAINING_SONIC_EXPERTS"]
    m = cuda["measurements"]
    assert m["device_delta_mb"] >= gw.SERVER_CUDA_MIN_MB and m["vram_preallocated"] is True
    assert m["memory_ratio"] == 0.5 and m["ram_steady_mb"] > 0 and m["processes"] >= 2
    ratio = m["memory_ratio_check"]
    assert ratio["budget_mb"] == m["device_delta_mb"] and 0 < ratio["derived"] < 0.5
    assert ratio["second_start"]["state"] == "works"
    assert ratio["derived"] >= ratio["budget_mb"] / ratio["free_mb"]
    ggml = lab.spike("spike_zonos3_ggml")
    assert ggml["verdict"] == "works" and ggml["measurements"]["memory_ratio"] is None
    ggml_job = json.loads((lab.folder / "spike_zonos3_ggml" / "attempt-1" / "job.json")
                          .read_text())
    assert ggml_job["server"]["binary_sha256"] == lab.ggml["sha256"]     # type: ignore[index]
    assert ggml_job["server"]["gguf_dir"].endswith("/gguf")

    # The servers: through the shim, each in its own group with a child; stopped by SIGTERM to
    # the group, never killed (the acceptance, as the full plan runs it).
    starts = [*cuda["attempts"][0]["starts"], *ggml["attempts"][0]["starts"]]
    assert len(starts) == 3
    for start in starts:
        server = next(p for p in start["processes"] if p["role"] == "server")
        assert server["signals"] == [{"at": server["signals"][0]["at"], "signal": "SIGTERM",
                                      "to": "process_group", "pgid": server["pid"]}]
        assert server["hung"] is False and server["processes_seen"] >= 2
        client = next(p for p in start["processes"] if p["role"] == "client")
        assert client["returncode"] == 0 and client["signals"] == []
        sent = [s for s in signals if s[1] == server["pid"]]
        assert sent == [("killpg", server["pid"], int(signal.SIGTERM))]
        got = [ln for ln in lab.signal_lines() if f"pgid {server['pid']} got" in ln]
        assert sorted(ln.split()[0] for ln in got) == ["child", "server"]
        assert all(ln.endswith(f"got {int(signal.SIGTERM)}") for ln in got)
    assert not [s for s in signals if s[2] == int(signal.SIGKILL)]

    # judge: the M0 judge on each p01; wrap_up: the verdicts as the window's decisions.
    judge = lab.step("judge")["measurements"]
    assert judge["judge_state"] == "pass" and set(judge["spikes"]) == set(RECORDS.values())
    assert all(v["wer"] <= 0.15 for k, v in judge["spikes"].items() if k != "voxcpm2")
    wrap = lab.step("wrap_up")["measurements"]
    assert all(c["state"] == "pass" for c in wrap["checks"].values()), wrap["checks"]
    assert wrap["complete"] is True
    assert win["decisions"]["spikes"]["verdicts"]["voxcpm2"]["verdict"] == "blocked"
    assert lab.lock_free()
    note = (lab.folder / "note-draft.md").read_text()
    assert "- Spike `zonos3-cuda_server` (20261210-w2): verdict works_with_overrides" in note
    assert "blocker: p01 isn't intelligible" in note


def test_a_fake_server_is_stopped_by_its_process_group_with_sigterm_only(
        lab: W2Lab, signals: list[tuple[str, int, int]]) -> None:
    """The acceptance: the ggml server (with a child in its group) answers, then the step sends
    one SIGTERM to the server's process group; both exit; nothing is killed; the lease is free
    afterwards."""
    lab.preflight()
    assert lab.run("--only", "spike_zonos3_ggml") == gw.EXIT_OK, lab.lines
    rec = lab.spike("spike_zonos3_ggml")
    assert rec["schema"] == 1 and rec["verdict"] == "works" and rec["provisional"] is True
    [start] = rec["attempts"][0]["starts"]
    server = next(p for p in start["processes"] if p["role"] == "server")
    pid = server["pid"]
    assert server["stop_reason"] == "the requests are done" and server["exit_after_s"] < 5
    assert [s for s in signals if s[1] == pid] == [("killpg", pid, int(signal.SIGTERM))]
    assert not [s for s in signals if s[2] not in (0, int(signal.SIGTERM))]
    lines = lab.signal_lines()
    started = next(ln for ln in lines if ln.startswith(f"server {pid} pgid {pid} start 1"))
    child = int(started.split(" child ")[1].split()[0])
    assert f"server {pid} pgid {pid} got {int(signal.SIGTERM)}" in lines
    assert f"child {child} pgid {pid} got {int(signal.SIGTERM)}" in lines
    for gone in (pid, child):
        assert not Path(f"/proc/{gone}").exists() or \
            Path(f"/proc/{gone}/stat").read_text().split(") ")[1][0] in "ZX"
    assert lab.step("spike_zonos3_ggml")["settle"]["result"] == "settled"
    assert lab.lock_free()


def test_a_reached_cap_ends_the_step_with_timebox(lab: W2Lab,
                                                  signals: list[tuple[str, int, int]]) -> None:
    lab.behaviour["voxcpm2"]["1"] = "hang"
    lab.caps["spike_voxcpm2"] = 3.0
    lab.preflight()
    assert lab.run("--only", "spike_voxcpm2") == gw.EXIT_FAILED, lab.lines
    win = lab.window()
    assert win["steps"]["spike_voxcpm2"]["state"] == "fail"
    assert win["steps"]["spike_voxcpm2"]["reason"] == "timebox"
    assert win["stopped"] is None                         # a result, not a stop rule
    rec = lab.spike("spike_voxcpm2")
    assert rec["schema"] == 1 and rec["verdict"] == "blocked" and rec["provisional"] is False
    assert rec["timebox"]["reached"] is True and rec["timebox"]["window_cap_min"] == 45
    assert rec["blocker"]["symptom"] == "timebox reached during attempt 1 (stock settings)"
    assert "attempt 2 (optimize=off)" in rec["blocker"]["next"]
    [attempt] = rec["attempts"]
    assert attempt["state"] == "timebox"
    [spike] = attempt["processes"]
    assert spike["signals"][0]["signal"] == "SIGTERM" and spike["hung"] is False
    assert spike["returncode"] == -int(signal.SIGTERM)    # its default action: not a kill
    assert [s for s in signals if s[1] == spike["pid"]] == [
        ("killpg", spike["pid"], int(signal.SIGTERM))]
    assert lab.step("spike_voxcpm2")["settle"]["result"] == "settled"
    assert lab.lock_free()


def test_a_spike_that_cannot_start_is_blocked_without_gpu_work(lab: W2Lab) -> None:
    lab.missing_scripts.add("spike_qwen3tts.py")
    lab.ggml = {"schema": 1, "binary": None, "sha256": None,
                "blocker": {"symptom": "no CUDA 12.8 toolkit at /usr/local/cuda-12.8"}}
    lab.preflight()
    ready = lab.step("preflight")["measurements"]["spikes"]
    assert not ready["spike_qwen3tts"]["ready"] and not ready["spike_zonos3_ggml"]["ready"]
    assert ready["spike_voxcpm2"]["ready"]
    for step, words in (("spike_qwen3tts", "the spike script"),
                        ("spike_zonos3_ggml", "no CUDA 12.8 toolkit")):
        assert lab.run("--only", step) == gw.EXIT_FAILED, lab.lines
        rec = lab.spike(step)
        assert rec["verdict"] == "blocked" and rec["attempts"] == []
        assert rec["blocker"]["symptom"].startswith("the spike couldn't start")
        assert words in rec["blocker"]["symptom"]
        assert lab.step(step)["guard"] == []              # no CUDA context was ever on the way
        assert lab.window()["steps"][step]["reason"].startswith("blocked:")
    assert not list((lab.folder / "spike_qwen3tts").glob("attempt-*"))


def test_a_fatal_cuda_error_is_a_device_incident_that_stops_the_window(lab: W2Lab) -> None:
    lab.behaviour["qwen3tts"]["1"] = "cuda_fatal"
    lab.preflight()
    assert lab.run("--from", "spike_qwen3tts") == gw.EXIT_STOPPED, lab.lines
    win = lab.window()
    [incident] = win["incidents"]
    assert (incident["kind"], incident["step"]) == ("cuda_error", "spike_qwen3tts")
    assert win["stopped"]["kind"] == "device_incident"
    assert all(win["steps"][s]["state"] == "not_run" for s in STEPS[3:])
    rec = lab.spike("spike_qwen3tts")
    assert rec["verdict"] == "blocked"
    assert rec["blocker"]["symptom"].startswith("a device incident (cuda_error)")
    assert "canary" in rec["blocker"]["next"]


def test_a_hung_server_is_never_killed(lab: W2Lab, signals: list[tuple[str, int, int]]) -> None:
    lab.behaviour["zonos3-ggml_cuda"]["server"] = "ignore_term"
    lab.preflight()
    try:
        assert lab.run("--only", "spike_zonos3_ggml") == gw.EXIT_STOPPED, lab.lines
        win = lab.window()
        assert win["stopped"]["kind"] == "hung"
        assert win["steps"]["spike_zonos3_ggml"]["state"] == "fail"
        doc = lab.step("spike_zonos3_ggml")
        assert doc["lease"]["kept"] is True and doc["lease"]["released_at"] is None
        rec = lab.spike("spike_zonos3_ggml")
        assert rec["verdict"] == "blocked" and rec["blocker"]["symptom"].startswith("a hung")
        [start] = rec["attempts"][0]["starts"]
        server = next(p for p in start["processes"] if p["role"] == "server")
        pid = server["pid"]
        assert server["hung"] is True and pid in server["left_running"]
        assert [s for s in signals if s[1] == pid] == [("killpg", pid, int(signal.SIGTERM))]
        assert not [s for s in signals if s[2] == int(signal.SIGKILL)]
        assert Path(f"/proc/{pid}").exists()          # left running for the owner
        assert not lab.lock_free()                    # held through the server's own OFD
    finally:
        for found in procs.find(lab.paths.app_home):       # the test's own hung fake server
            os.kill(found.pid, signal.SIGKILL)
        deadline = time.monotonic() + 10
        while procs.find(lab.paths.app_home) and time.monotonic() < deadline:
            time.sleep(0.05)
    assert lab.lock_free()


def test_the_ggml_spike_moves_to_m4_when_time_runs_out(lab: W2Lab) -> None:
    lab.preflight()
    assert lab.run("--only", "spike_zonos3_cuda") == gw.EXIT_OK, lab.lines
    lab.caps["spike_zonos3_ggml"] = 90 * 60.0
    lab.now = datetime(2026, 12, 10, 23, 0, tzinfo=timezone.utc).timestamp()
    assert lab.run("--only", "spike_zonos3_ggml") == gw.EXIT_OK, lab.lines
    step = lab.window()["steps"]["spike_zonos3_ggml"]
    assert step["state"] == "not_run" and "moves to M4" in step["reason"]
    rec = lab.spike("spike_zonos3_ggml")
    assert rec["verdict"] is None and rec["not_run"]["moved_to"] == "M4"
    assert "60 min of the window's UTC day are left" in rec["not_run"]["reason"]
    assert not list((lab.folder / "spike_zonos3_ggml").glob("attempt-*"))


def test_a_server_failing_mid_request_is_a_device_incident(lab: W2Lab,
                                                         signals: list[tuple[str, int, int]]
                                                         ) -> None:
    lab.behaviour["zonos3-ggml_cuda"]["server"] = "error_500"      # an HTTP 5xx on p01
    lab.preflight()
    assert lab.run("--only", "spike_zonos3_ggml") == gw.EXIT_STOPPED, lab.lines
    win = lab.window()
    [incident] = win["incidents"]
    assert (incident["kind"], incident["step"]) == ("server_error", "spike_zonos3_ggml")
    assert win["stopped"]["kind"] == "device_incident"
    rec = lab.spike("spike_zonos3_ggml")
    assert rec["verdict"] == "blocked" and "HTTP 500 on p01" in rec["blocker"]["symptom"]
    [start] = rec["attempts"][0]["starts"]
    server = next(p for p in start["processes"] if p["role"] == "server")
    assert [s for s in signals if s[1] == server["pid"]] == [
        ("killpg", server["pid"], int(signal.SIGTERM))]      # still stopped, never killed
    assert lab.step("spike_zonos3_ggml")["settle"]["result"] == "settled"
    assert lab.lock_free()


class Ended:
    """What ``classify_end`` reads of a ``SpikeProc``."""

    def __init__(self, returncode: int | None, log: Path, *, signalled: bool = False) -> None:
        self.returncode = returncode
        self.log_path = log
        self.name = "fake spike"
        self.signals = [{"signal": "SIGTERM"}] if signalled else []


def test_how_a_spike_process_ended_is_classified(tmp_path: Path) -> None:
    log = tmp_path / "spike.log"
    log.write_text("loading\n")
    ok = {"schema": 1, "ok": True, "error": None}
    assert gw.classify_end(Ended(0, log), ok, gpu_process=True) == (None, None)
    kind, why = gw.classify_end(Ended(1, log), {"schema": 1, "ok": False, "error": {
        "kind": "cuda_fatal", "message": "CUDA error: unspecified launch failure"}},
        gpu_process=True)
    assert kind == "cuda_error" and "unspecified launch failure" in str(why)
    kind, why = gw.classify_end(Ended(-11, log), None, gpu_process=True)
    assert (kind, why) == ("host_died", "the fake spike died by SIGSEGV")
    assert gw.classify_end(Ended(-15, log, signalled=True), None, gpu_process=True)[0] is None
    kind, why = gw.classify_end(Ended(1, log), {"schema": 1, "ok": False, "error": {
        "kind": "server_error", "message": "HTTP 502"}}, gpu_process=False)
    assert kind == "server_error"
    assert gw.classify_end(Ended(1, log), {"schema": 1, "ok": False, "error": {
        "kind": "load", "message": "no such file"}}, gpu_process=True) == (None,
                                                                           "load: no such file")
    log.write_text("Traceback ...\ntorch.OutOfMemoryError: CUDA error: out of memory\n")
    kind, why = gw.classify_end(Ended(1, log), None, gpu_process=True)
    assert kind is None and "wrote no result (exit 1)" in str(why)   # out of memory isn't fatal
    log.write_text("Traceback ...\nRuntimeError: CUDA error: an illegal memory access\n")
    kind, why = gw.classify_end(Ended(1, log), None, gpu_process=True)
    assert kind == "cuda_error" and "illegal memory access" in str(why)
    assert gw.classify_end(Ended(1, log), None, gpu_process=False)[0] is None   # a CPU client


def test_an_env_override_the_lock_does_not_name_fails_before_anything_starts(
        lab: W2Lab) -> None:
    lab.locks["zonos3"][1]["host_env"].pop("ZONOS3_USE_TRAINING_SONIC_EXPERTS")
    tools = lab.tools()
    spec = gw.SPIKE_BY_STEP["spike_zonos3_cuda"]
    why = gw.override_problems(tools, spec, spec.attempts[0])
    assert why is not None and "ZONOS3_USE_TRAINING_SONIC_EXPERTS can't reach" in why
    assert gw.override_problems(tools, gw.SPIKE_BY_STEP["spike_chatterbox_v3"],
                                gw.SPIKE_BY_STEP["spike_chatterbox_v3"].attempts[1]) is None
    lab.preflight()
    assert lab.run("--only", "spike_zonos3_cuda") == gw.EXIT_FAILED, lab.lines
    rec = lab.spike("spike_zonos3_cuda")
    assert rec["verdict"] == "blocked"
    assert [a["state"] for a in rec["attempts"]] == ["failed", "failed"]
    assert all("can't reach the zonos3 process" in a["symptom"] for a in rec["attempts"])
    assert lab.step("spike_zonos3_cuda")["guard"] == []        # nothing started
