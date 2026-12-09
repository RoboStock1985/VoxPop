"""The TTS host on the fake backend: host basics (SPEC §8.1-§8.3, §8.5, §8.7, §8.9, §9.2, §9.7.1, §9.7.2).

Real host processes (``python -m voxpop_engine.gpu_worker --host chatterbox --fake``) run on a
temporary lease directory. The test plays the engine: it takes the lease through the open file
description it shares with the host before every leased command and releases it after the
terminal event (§10.3.2). Checked here (the host-basics part of §9.7.1's inventory):

- every stdout line is JSON despite the fake's stray prints; ``ready``'s fields;
- ``load``, ``evict`` and ``unload`` with their ``models`` events, several models at once;
- the voice cache: hit, miss and LRU eviction; ``voice_invalid``;
- ``voice_unknown`` and the one prepare-and-retry, including the fault "as after a restart";
- generation telemetry (§8.9.3), the WAV (§8.9.1), the sidecar and the section ledger;
- ``ping`` answered within 1 s during a long generation; progress rules (§8.8 rule 2);
- §9.2: a fake host refuses the real lease file; bad command lines exit 1;
- ``--selfcheck`` (§9.7.2) passes in ``control`` and fails with exit 5;
- the backend chosen for ``--host``: real adapters come from ``backends/`` and nothing touches the
  device before the first ``load``.

The fault, cancel and drain cases of §9.7.1 row 2 are ``test_gpu_worker_faults.py`` (plan D9).
The real lease directory is guarded (C10); only processes these tests start are signalled.
"""
from __future__ import annotations

import fcntl
import json
import os
import platform
import select
import subprocess
import sys
import threading
import time
import types
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import numpy as np
import pytest
import soundfile as sf

from voxpop_engine import backends, fake_device, fake_tts, gpu_worker, lease, registry
from voxpop_engine import protocol as P
from voxpop_engine.config import VERSION
from voxpop_engine.lease import LeaseClient

ENGINE_DIR = Path(__file__).resolve().parents[1]
REAL_FLOCK = fcntl.flock
NB = fcntl.LOCK_EX | fcntl.LOCK_NB
HOST = "chatterbox"
EN, MTL = "chatterbox-en", "chatterbox-mtl-v2"
BUDGET = float(registry.MODELS[EN].vram_budget_mb)
TEXT = "It was a bright cold day in April, and the clocks were striking thirteen."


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


@pytest.fixture
def home(vp_root: Path) -> Path:
    path = vp_root / "home"
    (path / "tmp").mkdir(parents=True, exist_ok=True)
    return path


@pytest.fixture
def lease_dir(vp_root: Path) -> Path:
    return vp_root / "lease"


@pytest.fixture
def engine_fd(lease_dir: Path) -> Iterator[int]:
    """The engine's OFD for one host (§10.3.2), which the host shares."""
    client = LeaseClient(lease_dir, fake=True)
    client.run_checks()
    fd = client.open_ofd()
    yield fd
    try:
        os.close(fd)
    except OSError:
        pass


def host_env(home: Path, **extra: str) -> dict[str, str]:
    env = dict(os.environ)          # VOXPOP_NETGUARD=1 comes from the socket-guard fixture
    for name in ("CUDA_VISIBLE_DEVICES", "VOXPOP_FAKE_SEC_PER_SEC", "VOXPOP_FAKE_TIME_SCALE"):
        env.pop(name, None)
    env.update(VOXPOP_PARENT_PID=str(os.getpid()), TMPDIR=str(home / "tmp"),
               PYTHONUNBUFFERED="1")
    env.update(extra)
    return env


class Host:
    """A real host process and the test as its engine."""

    def __init__(self, home: Path, fd: int | None, *, env: dict[str, str] | None = None,
                 argv: list[str] | None = None, wait_ready: bool = True) -> None:
        self.home = home
        self.fd = fd
        cmd = argv if argv is not None else [
            sys.executable, "-m", "voxpop_engine.gpu_worker", "--host", HOST,
            "--home", str(home), "--fake", "--lease-fd", str(fd)]
        self.proc = subprocess.Popen(cmd, cwd=ENGINE_DIR, stdin=subprocess.PIPE,
                                     stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                     pass_fds=() if fd is None else (fd,),
                                     env=host_env(home, **(env or {})), bufsize=0)
        self.lines: list[bytes] = []
        self.events: list[dict[str, Any]] = []
        self.arrived: list[float] = []
        self._buf = b""
        self._eof = False
        self._n = 0
        self._err: list[str] = []
        self._err_thread = threading.Thread(target=self._drain_stderr, daemon=True)
        self._err_thread.start()
        self.ready = self.next() if wait_ready else None

    # -- reading -------------------------------------------------------------------------------

    def _drain_stderr(self) -> None:
        assert self.proc.stderr is not None
        for line in iter(self.proc.stderr.readline, b""):
            self._err.append(line.decode("utf-8", "replace"))

    @property
    def stderr(self) -> str:
        return "".join(self._err)

    def _read(self, timeout: float) -> bool:
        assert self.proc.stdout is not None
        ready, _, _ = select.select([self.proc.stdout], [], [], timeout)
        if not ready:
            return False
        chunk = os.read(self.proc.stdout.fileno(), 65536)
        if not chunk:
            self._eof = True
            return False
        self._buf += chunk
        while b"\n" in self._buf:
            line, self._buf = self._buf.split(b"\n", 1)
            self.lines.append(line)
            self.events.append(P.decode_event(line))
            self.arrived.append(time.monotonic())
        return True

    def next(self, timeout: float = 30) -> dict[str, Any]:
        count = len(self.events)
        deadline = time.monotonic() + timeout
        while len(self.events) == count:
            left = deadline - time.monotonic()
            assert left > 0 and not self._eof, f"no event from the host:\n{self.stderr}"
            self._read(left)
        return self.events[count]

    def terminal(self, req_id: str, timeout: float = 30) -> dict[str, Any]:
        deadline = time.monotonic() + timeout
        while True:
            for event in self.events:
                if event.get("req_id") == req_id and event["ev"] in P.TERMINAL_EVENTS:
                    return event
            left = deadline - time.monotonic()
            assert left > 0 and not self._eof, f"{req_id} never ended:\n{self.stderr}"
            self._read(left)

    def events_for(self, req_id: str) -> list[dict[str, Any]]:
        return [e for e in self.events if e.get("req_id") == req_id]

    # -- writing -------------------------------------------------------------------------------

    def new_id(self, prefix: str = "c") -> str:
        self._n += 1
        return f"{prefix}:{self._n}"

    def send(self, command: dict[str, Any]) -> None:
        assert self.proc.stdin is not None
        self.proc.stdin.write(P.encode_line(command))
        self.proc.stdin.flush()

    def take_lease(self) -> None:
        if self.fd is not None:
            REAL_FLOCK(self.fd, NB)        # the engine's acquire, through the shared OFD

    def release_lease(self) -> None:
        if self.fd is not None:
            REAL_FLOCK(self.fd, fcntl.LOCK_UN)

    def run(self, cmd: str, timeout: float = 30, **fields: Any) -> list[dict[str, Any]]:
        """Send one command as the engine does (lease held for a leased command) and return
        every event carrying its req_id, the terminal one last."""
        req_id = fields.pop("req_id", None) or self.new_id(cmd.split(".")[-1][:4])
        leased = cmd in P.LEASED_COMMANDS
        if leased:
            self.take_lease()
        try:
            self.send({"cmd": cmd, "req_id": req_id, **fields})
            self.terminal(req_id, timeout)
        finally:
            if leased:
                self.release_lease()
        return self.events_for(req_id)

    def done(self, cmd: str, **fields: Any) -> dict[str, Any]:
        events = self.run(cmd, **fields)
        assert events[-1]["ev"] == "done", events[-1]
        return events[-1]

    def close(self, timeout: float = 30) -> int:
        if self.proc.poll() is None:
            try:
                self.take_lease()          # the engine holds the lease for shutdown (§8.7.8)
                req_id = self.new_id("s")
                self.send({"cmd": "shutdown", "req_id": req_id})
                self.terminal(req_id, timeout)
                assert self.proc.stdin is not None
                self.proc.stdin.close()
                self.proc.wait(timeout)
            finally:
                if self.proc.poll() is None:      # only a host this test started
                    self.proc.kill()
                    self.proc.wait(10)
                self.release_lease()
        while not self._eof and self._read(5):
            pass
        self._err_thread.join(5)
        return int(self.proc.returncode)


@pytest.fixture
def hosts() -> Iterator[list[Host]]:
    made: list[Host] = []
    try:
        yield made
    finally:
        for h in made:
            if h.proc.poll() is None:
                try:
                    h.close()
                except Exception:
                    if h.proc.poll() is None:
                        h.proc.kill()
                        h.proc.wait(10)


@pytest.fixture
def start(home: Path, engine_fd: int, hosts: list[Host]) -> Any:
    def make(**env: str) -> Host:
        h = Host(home, engine_fd, env=env)
        hosts.append(h)
        return h
    return make


def generate_fields(home: Path, name: str, *, model: str = EN, voice_key: str | None = None,
                    text: str = TEXT, seed: int | None = 1234567, **extra: Any) -> dict[str, Any]:
    return {"model_key": model, "voice_key": voice_key, "text": text, "language": "en-GB",
            "seed": seed, "params": extra.pop("params", {}),
            "out_wav": str(home / "tmp" / f"{name}.wav"), **extra}


def voice(n: int) -> str:
    return f"v_{n:016x}:9c1e44aa07b3d2f1"


@pytest.fixture
def ref_audio(home: Path) -> str:
    path = home / "ref.wav"
    rng = np.random.default_rng(7)
    sf.write(path, (rng.standard_normal(24000) * 0.1).astype("float32"), 24000)
    return str(path)


def models_events(events: list[dict[str, Any]]) -> list[tuple[str, list[str]]]:
    return [(e["reason"], [m["model_key"] for m in e["loaded"]])
            for e in events if e["ev"] == "models"]


def lease_states(events: list[dict[str, Any]]) -> list[str]:
    return [e["state"] for e in events if e["ev"] == "lease"]


# ---------------------------------------------------------------------------
# ready and stdout
# ---------------------------------------------------------------------------

def test_ready_fields(home: Path, engine_fd: int, hosts: list[Host]) -> None:
    host = Host(home, engine_fd, env={"VOXPOP_FAKE_TIME_SCALE": "0.5"})
    hosts.append(host)
    ready = host.ready
    assert ready is not None and host.events[0] is ready
    stamp_path = Path(sys.prefix) / gpu_worker.ENV_STAMP
    stamp = json.loads(stamp_path.read_text()) if stamp_path.exists() else {}
    with open(f"/proc/{host.proc.pid}/oom_score_adj", encoding="ascii") as f:
        oom = int(f.read())
    expected = {
        "ev": "ready", "protocol": 1, "host": HOST, "env": stamp.get("env", "control"),
        "pid": host.proc.pid, "fake": True, "app_version": VERSION,
        "code_sha256": P.code_sha256(),
        "registry_sha256": registry.registry_sha256(HOST, fake=True),
        "env_lock_sha256": stamp.get("env_lock_sha256"), "python": platform.python_version(),
        "torch": None, "torch_imported": False, "cuda_available": None,
        "cuda_initialized": False, "device": "cuda", "cuda_visible_devices": None,
        "lease": True, "oom_score_adj": oom, "tasks": ["tts"],
        "limits": P.default_limits(True, 0.5),
        "models": registry.registry_entries(HOST, fake=True),
    }
    assert ready == expected
    assert all(m["installed"] and m["model_rev"] == "0" * 40 for m in ready["models"])
    assert [m["model_key"] for m in ready["models"]] == [EN, MTL]
    assert registry.entries_sha256(ready["models"]) == ready["registry_sha256"]
    assert P.check_ready(ready, host=HOST, fake=True, device="cuda",
                         code_sha256=P.code_sha256(),
                         registry_sha256=registry.registry_sha256(HOST, fake=True)) is None
    assert host.close() == P.EXIT_OK


def test_every_stdout_line_is_json_despite_the_fakes_stray_prints(start: Any) -> None:
    host = start()
    host.done("load", model_key=EN)
    host.done("tts.generate", **generate_fields(host.home, "stray"))
    assert host.close() == P.EXIT_OK
    assert len(host.lines) >= 5
    for line in host.lines:
        assert P.event_problems(json.loads(line)) == [], line
    log = host.stderr
    assert f"fake backend: loading {EN}" in log                       # print()
    assert f"fake backend: raw stdout while loading {EN}" in log      # os.write(1, ...)
    assert [e["ev"] for e in host.events][-1] == "done"


# ---------------------------------------------------------------------------
# load, evict, unload (§8.7.1, §8.7.2) and models events (§8.8 rule 5)
# ---------------------------------------------------------------------------

def test_load_evict_and_unload_with_their_models_events(start: Any) -> None:
    host = start()
    events = host.run("load", model_key=EN)
    assert [e["ev"] for e in events] == ["lease", "models", "done"]
    assert lease_states(events) == ["acquired"] and events[0]["waited_s"] == 0
    assert events[0]["max_hold_s"] == P.FAKE_LIMITS["load_s"]
    assert models_events(events) == [("load", [EN])]
    assert events[1]["loaded"] == [{"model_key": EN, "vram_mb": BUDGET, "voices_cached": 0}]
    assert events[1]["vram_reserved_mb"] == BUDGET
    done = events[-1]
    assert done["load_s"] >= 0.8 * fake_tts.LOAD_S and done["already_loaded"] is False
    assert {k: done[k] for k in ("model_key", "evicted", "warmup_s", "vram_model_mb",
                                 "vram_reserved_mb", "vram_method", "model_rev", "device",
                                 "precision")} == {
        "model_key": EN, "evicted": [], "warmup_s": 0.0, "vram_model_mb": BUDGET,
        "vram_reserved_mb": BUDGET, "vram_method": "fake", "model_rev": "0" * 40,
        "device": "fake", "precision": "fake"}
    assert done["rss_mb"] > 0 and done["rss_peak_mb"] > 0

    # Already loaded: no lease section, answered at once (§8.7.1).
    events = host.run("load", model_key=EN)
    assert [e["ev"] for e in events] == ["done"]
    assert events[0]["already_loaded"] is True and events[0]["load_s"] == 0.0

    # Several models at once (§8.1 rule 1).
    events = host.run("load", model_key=MTL)
    assert models_events(events) == [("load", [EN, MTL])]
    assert events[-1]["vram_reserved_mb"] == 2 * BUDGET

    # evict: unload, then load, in one section; then the already-loaded evict.
    host.done("unload", model_keys=[MTL])
    events = host.run("load", model_key=MTL, evict=[EN])
    assert [e["ev"] for e in events] == ["lease", "models", "models", "done"]
    assert models_events(events) == [("evict", []), ("load", [MTL])]
    assert events[-1]["evicted"] == [EN] and events[-1]["vram_reserved_mb"] == BUDGET
    host.done("load", model_key=EN)
    events = host.run("load", model_key=EN, evict=[MTL])
    assert [e["ev"] for e in events] == ["lease", "models", "done"]
    assert models_events(events) == [("evict", [EN])]
    assert events[-1]["already_loaded"] is True and events[-1]["evicted"] == [MTL]
    # An evict key that isn't loaded is ignored; one the host doesn't serve, or the loaded
    # model itself, is refused.
    events = host.run("load", model_key=EN, evict=[MTL])
    assert [e["ev"] for e in events] == ["done"] and events[0]["evicted"] == []
    for evict in ([EN], ["faster-whisper-large-v3"]):
        error = host.run("load", model_key=EN, evict=evict)[-1]
        assert (error["ev"], error["code"], error["details"]["field"]) == (
            "error", "bad_request", "evict")

    # unload: the named models; all of them; nothing loaded takes no section.
    host.done("load", model_key=MTL)
    events = host.run("unload", model_keys=[MTL, EN])
    assert lease_states(events) == ["acquired"]
    assert models_events(events) == [("unload", [])]
    assert events[-1]["unloaded"] == [MTL, EN] and events[-1]["vram_reserved_mb"] == 0.0
    events = host.run("unload")
    assert [e["ev"] for e in events] == ["done"] and events[0]["unloaded"] == []
    host.done("load", model_key=EN)
    host.done("load", model_key=MTL)
    events = host.run("unload")
    assert models_events(events) == [("unload", [])] and events[-1]["unloaded"] == [EN, MTL]

    # The fake device saw every reservation (§9.6.2), and every section was alone (§9.6.4).
    reservation = json.loads((fake_device.fake_dir(host.home) / "vram"
                              / f"{host.proc.pid}.json").read_text())
    assert reservation["reserved_mb"] == 0
    assert host.close() == P.EXIT_OK
    assert fake_device.replay_ledger(fake_device.ledger_path(host.home)) == []


def test_a_failed_load_reports_the_loaded_set(start: Any) -> None:
    host = start()
    host.done("load", model_key=EN)
    events = host.run("load", model_key=MTL, fault=[{"name": "load_fail"}])
    assert [e["ev"] for e in events] == ["lease", "models", "error"]
    assert models_events(events) == [("load_failed", [EN])]
    assert (events[-1]["code"], events[-1]["fatal"]) == ("load", False)
    events = host.run("load", model_key=MTL, fault=[{"name": "oom", "at": "load"}])
    assert models_events(events) == [("oom", [EN])] and events[-1]["code"] == "oom"
    error = host.run("load", model_key=MTL, fault=[{"name": "no_such_fault"}])[-1]
    assert (error["code"], error["details"]) == ("bad_request", {"field": "fault"})
    assert host.close() == P.EXIT_OK


# ---------------------------------------------------------------------------
# The voice cache (§8.7.3)
# ---------------------------------------------------------------------------

def test_voice_cache_hit_miss_and_lru_eviction(start: Any, ref_audio: str, home: Path) -> None:
    host = start()
    error = host.run("voice.prepare", model_key=EN, voice_key=voice(1), ref_audio=[ref_audio])[-1]
    assert (error["ev"], error["code"]) == ("error", "not_loaded")
    host.done("load", model_key=EN)
    cache_max = registry.MODELS[EN].voice["cache_max"]
    for n in range(1, cache_max + 1):                    # misses: a section each
        events = host.run("voice.prepare", model_key=EN, voice_key=voice(n), ref_audio=[ref_audio])
        assert lease_states(events) == ["acquired"]
        done = events[-1]
        assert done["cached"] is False and done["prepare_s"] >= 0.8 * fake_tts.PREPARE_S
        assert (done["voices_cached"], done["evicted_voices"]) == (n, [])
        assert set(done) >= set(P.DONE_FIELDS["voice.prepare"])
    # A hit takes no lease and refreshes the voice's place in the LRU order.
    events = host.run("voice.prepare", model_key=EN, voice_key=voice(1), ref_audio=[ref_audio])
    assert [e["ev"] for e in events] == ["done"]
    assert (events[0]["cached"], events[0]["prepare_s"], events[0]["evicted_voices"]) == (
        True, 0.0, [])
    # A fifth voice evicts the least recently used: voice 2, since voice 1 was just used.
    done = host.done("voice.prepare", model_key=EN, voice_key=voice(5), ref_audio=[ref_audio])
    assert (done["cached"], done["evicted_voices"], done["voices_cached"]) == (
        False, [voice(2)], cache_max)
    # Using a voice in a generation also counts as use: voice 3 survives the next eviction.
    host.done("tts.generate", **generate_fields(home, "lru", voice_key=voice(3)))
    done = host.done("voice.prepare", model_key=EN, voice_key=voice(6), ref_audio=[ref_audio])
    assert done["evicted_voices"] == [voice(4)]
    # The cache is per model and shows in the models list.
    host.done("load", model_key=MTL)
    done = host.done("voice.prepare", model_key=MTL, voice_key=voice(1), ref_audio=[ref_audio])
    assert (done["cached"], done["voices_cached"]) == (False, 1)
    ping = host.done("ping")
    assert {m["model_key"]: m["voices_cached"] for m in ping["loaded"]} == {EN: 4, MTL: 1}
    # Unusable input: voice_invalid, and nothing is cached.
    bad = home / "bad.wav"
    bad.write_bytes(b"not audio at all")
    error = host.run("voice.prepare", model_key=EN, voice_key=voice(9), ref_audio=[str(bad)])[-1]
    assert (error["ev"], error["code"]) == ("error", "voice_invalid")
    error = host.run("tts.generate", **generate_fields(home, "bad", voice_key=voice(9)))[-1]
    assert error["code"] == "voice_unknown"
    # Unloading a model drops its voices.
    host.done("unload", model_keys=[EN])
    host.done("load", model_key=EN)
    done = host.done("voice.prepare", model_key=EN, voice_key=voice(1), ref_audio=[ref_audio])
    assert (done["cached"], done["voices_cached"]) == (False, 1)
    assert host.close() == P.EXIT_OK


def test_voice_unknown_and_the_one_retry(start: Any, ref_audio: str, home: Path) -> None:
    host = start()
    host.done("load", model_key=EN)
    # A voice this host never prepared (a restarted host's cache is empty): no section.
    events = host.run("tts.generate", **generate_fields(home, "u1", voice_key=voice(1)))
    assert [e["ev"] for e in events] == ["error"]
    assert (events[0]["code"], events[0]["fatal"], events[0]["details"]) == (
        "voice_unknown", False, {"voice_key": voice(1)})
    assert not (home / "tmp" / "u1.wav").exists()
    # The dispatcher prepares and retries once; the retry succeeds.
    host.done("voice.prepare", model_key=EN, voice_key=voice(1), ref_audio=[ref_audio])
    done = host.done("tts.generate", **generate_fields(home, "u2", voice_key=voice(1)))
    assert Path(done["out_wav"]).exists()
    # The fault: the voice is forgotten once, as after a restart (§9.5.3).
    fault = [{"name": "voice_unknown"}]
    events = host.run("tts.generate", **generate_fields(home, "u3", voice_key=voice(1)),
                      fault=fault)
    assert [e["ev"] for e in events] == ["error"] and events[0]["code"] == "voice_unknown"
    prepared = host.done("voice.prepare", model_key=EN, voice_key=voice(1),
                         ref_audio=[ref_audio])
    assert prepared["cached"] is False                    # it really was forgotten
    retry = host.run("tts.generate", **generate_fields(home, "u4", voice_key=voice(1)),
                     fault=fault)
    assert lease_states(retry) == ["acquired"] and retry[-1]["ev"] == "done"
    assert host.close() == P.EXIT_OK


# ---------------------------------------------------------------------------
# Generation telemetry and the WAV (§8.7.4, §8.9)
# ---------------------------------------------------------------------------

def test_generation_telemetry_the_wav_and_its_sidecar(start: Any, home: Path) -> None:
    host = start()
    host.done("load", model_key=EN)
    fields = generate_fields(home, "g1", seed=7, params={"exaggeration": 0.7})
    events = host.run("tts.generate", **fields)
    assert [e["ev"] for e in events] == ["lease", "done"]
    acquired, done = events
    assert (acquired["state"], acquired["waited_s"]) == ("acquired", 0)
    assert acquired["max_hold_s"] == round(
        P.FAKE_LIMITS["generate_base_s"] + P.FAKE_LIMITS["generate_s_per_char"] * len(TEXT), 3)
    assert set(done) >= set(P.DONE_FIELDS["tts.generate"])
    assert P.event_problems(done) == []
    wav = Path(done["out_wav"])
    assert wav == Path(fields["out_wav"]) and wav.exists()
    samples, rate = sf.read(wav, dtype="float64", always_2d=True)
    assert sf.info(wav).subtype == "FLOAT"
    assert (done["sample_rate"], done["channels"], done["frames"]) == (24000, 1, len(samples))
    assert rate == 24000
    assert done["duration"] == round(len(samples) / 24000, 6)
    assert done["text_chars"] == len(TEXT)
    assert done["gen_s"] > 0 and done["rtf"] == round(done["gen_s"] / done["duration"], 4)
    assert (done["vram_peak_mb"], done["vram_reserved_mb"], done["vram_method"]) == (
        BUDGET, BUDGET, "fake")
    assert done["rss_mb"] > 0 and done["rss_peak_mb"] >= done["rss_mb"] * 0.5
    assert (done["seed_used"], done["model_rev"], done["device"], done["precision"]) == (
        7, "0" * 40, "fake", "fake")
    expected_params = registry.MODELS[EN].validate_params({"exaggeration": 0.7})
    expected_params["seed"] = 7
    assert done["params_resolved"] == expected_params
    assert done["lease_wait_s"] == 0 and done["lease_hold_s"] >= done["gen_s"]
    assert done["notes"] == []
    # The audio: exactly the fake's, on the 2**-12 grid, with its sidecar (§9.3.2, §9.3.4).
    assert np.all(samples * fake_tts.GRID == np.round(samples * fake_tts.GRID))
    sidecar = fake_tts.read_sidecar(home, fake_tts.audio_key(samples))
    assert sidecar is not None
    assert (sidecar["text"], sidecar["seed"], sidecar["frames"]) == (TEXT, 7, len(samples))
    assert wav.read_bytes() == fake_tts.wav_bytes(samples[:, 0], 24000)
    # Identical inputs give a byte-identical WAV; another seed gives other audio.
    again = host.done("tts.generate", **{**fields, "out_wav": str(home / "tmp" / "g2.wav")})
    assert Path(again["out_wav"]).read_bytes() == wav.read_bytes()
    other = host.done("tts.generate", **{**fields, "seed": 8,
                                         "out_wav": str(home / "tmp" / "g3.wav")})
    assert Path(other["out_wav"]).read_bytes() != wav.read_bytes()
    # The built-in voice needs no voice key; a model that isn't loaded is refused at once.
    error = host.run("tts.generate", **generate_fields(home, "g4", model=MTL))[-1]
    assert [e["ev"] for e in host.events_for(error["req_id"])] == ["error"]
    assert error["code"] == "not_loaded"
    # No .part file is ever left behind, and the output path must be new and inside tmp/.
    assert not [p for p in (home / "tmp").iterdir() if p.name.endswith(".part")]
    error = host.run("tts.generate", **{**fields, "req_id": "dup:1"})[-1]
    assert (error["code"], error["details"]["field"]) == ("bad_request", "out_wav")
    assert host.close() == P.EXIT_OK
    ledger = fake_device.parse_ledger(fake_device.ledger_path(home).read_text())
    assert {e.req_id for e in ledger} >= {done["req_id"], again["req_id"], other["req_id"],
                                          gpu_worker.TEARDOWN_SECTION}    # shutdown's unload
    assert all(e.host == HOST and e.pid == host.proc.pid for e in ledger)
    assert fake_device.replay_ledger(ledger) == []


# ---------------------------------------------------------------------------
# ping (§8.7.7) and progress (§8.8 rule 2)
# ---------------------------------------------------------------------------

def test_ping_is_answered_within_1_s_during_a_long_generation(start: Any, home: Path) -> None:
    host = start(VOXPOP_FAKE_SEC_PER_SEC="1.0")      # wall time = audio time (~4.5 s)
    host.done("load", model_key=EN)
    gen = "gen:long"
    host.take_lease()
    try:
        host.send({"cmd": "tts.generate", "req_id": gen, **generate_fields(home, "long")})
        deadline = time.monotonic() + 30
        while not lease_states(host.events_for(gen)):
            assert time.monotonic() < deadline
            host.next()
        answered = []
        for n in range(5):
            time.sleep(0.2)
            sent = time.monotonic()
            host.send({"cmd": "ping", "req_id": f"p:{n}"})
            pong = host.terminal(f"p:{n}", timeout=5)
            answered.append(time.monotonic() - sent)
            assert pong["ev"] == "done" and pong["state"] == "in_section"
            assert pong["running"]["req_id"] == gen and pong["running"]["cmd"] == "tts.generate"
            assert pong["running"]["last_progress_s"] is not None
            assert pong["running"]["last_progress_s"] < 1.0
            assert pong["lease_held"] is True
            assert pong["loaded"] == [{"model_key": EN, "vram_mb": BUDGET, "voices_cached": 0}]
        done = host.terminal(gen, timeout=30)
    finally:
        host.release_lease()
    assert max(answered) < 1.0, answered
    assert done["ev"] == "done" and done["gen_s"] > 1.5
    assert host.done("ping")["state"] == "idle"
    assert host.close() == P.EXIT_OK


def test_progress_rules(start: Any, home: Path) -> None:
    host = start(VOXPOP_FAKE_SEC_PER_SEC="0.4")
    # Chatterbox reports progress only for synthesis: a load asking for it gets none.
    events = host.run("load", model_key=EN, progress=True)
    assert not [e for e in events if e["ev"] == "progress"]
    events = host.run("tts.generate", **generate_fields(home, "p1"), progress=True)
    progress = [e for e in events if e["ev"] == "progress"]
    assert events[-1]["ev"] == "done"
    assert progress and all(e["phase"] == "generating" for e in progress)
    fracs = [e["frac"] for e in progress]
    assert fracs[0] == 0.0 and fracs[-1] == 1.0 and fracs == sorted(fracs)
    assert fracs.count(1.0) == 1 and len(fracs) >= 3
    assert len(progress) <= 2 + 10 * events[-1]["gen_s"] + 1      # at most 10 a second
    order = [e["ev"] for e in events]
    assert order.index("lease") < order.index("progress")
    assert len(order) - 1 - order[::-1].index("progress") == len(order) - 2   # 1, then done
    # Without asking, none.
    events = host.run("tts.generate", **generate_fields(home, "p2"))
    assert not [e for e in events if e["ev"] == "progress"]
    assert host.close() == P.EXIT_OK


# ---------------------------------------------------------------------------
# Start-up: the real lease refused (§9.2), bad command lines (§8.2)
# ---------------------------------------------------------------------------

WRAP = r'''
import sys
from pathlib import Path
from voxpop_engine import lease
stand_in = Path(sys.argv[1])
lease.real_lease_dir = lambda: stand_in     # this process's "real" lease directory
from voxpop_engine import gpu_worker
gpu_worker.main(sys.argv[2:])
'''


def finish(host: Host, timeout: float = 30) -> int:
    assert host.proc.stdin is not None
    host.proc.stdin.close()
    code = host.proc.wait(timeout)
    while not host._eof and host._read(5):
        pass
    host._err_thread.join(5)
    return code


def test_a_fake_host_refuses_the_real_lease_file(home: Path, vp_root: Path,
                                                 engine_fd: int, hosts: list[Host]) -> None:
    stand_in = vp_root / "stand-in" / "gpu-lease"
    stand_in.mkdir(parents=True)
    (stand_in / lease.LOCK_NAME).write_bytes(b"")
    fd = os.open(stand_in / lease.LOCK_NAME, os.O_RDWR | os.O_CLOEXEC)
    try:
        argv = [sys.executable, "-c", WRAP, str(stand_in), "--host", HOST, "--home", str(home),
                "--fake", "--lease-fd", str(fd)]
        host = Host(home, fd, argv=argv, wait_ready=False)
        hosts.append(host)
        code = finish(host)
        assert code == P.EXIT_STARTUP_FAILED, host.stderr
        assert len(host.events) == 1                       # no ready
        event = host.events[0]
        assert (event["ev"], event["code"], event["fatal"], event["details"]) == (
            "error", "internal", True, {"reason": P.LEASE_FD_INVALID})
        assert "real lease file" in event["message"]
    finally:
        os.close(fd)
    # The same process on the test lease starts.
    argv[-1] = str(engine_fd)
    host = Host(home, engine_fd, argv=argv)
    hosts.append(host)
    assert host.ready is not None and host.ready["ev"] == "ready"
    assert host.close() == P.EXIT_OK


def bad_lines(home: str, fd: str) -> dict[str, list[str]]:
    ok = ["--home", home, "--fake", "--lease-fd", fd]
    return {
        "a host this module doesn't serve": ["--host", "nq", *ok],
        "an unknown host": ["--host", "nope", *ok],
        "a relative home": ["--host", HOST, "--home", "relative/home", "--fake",
                            "--lease-fd", fd],
        "a home that doesn't exist": ["--host", HOST, "--home", f"{home}/missing", "--fake",
                                      "--lease-fd", fd],
        "an unknown option": ["--host", HOST, *ok, "--bogus"],
        "a self-check with a lease fd": ["--host", HOST, *ok, "--selfcheck"],
        "no host": ok,
    }


@pytest.mark.parametrize("case", list(bad_lines("/h", "3")))
def test_a_bad_command_line_exits_1_with_one_fatal_error(case: str, home: Path, engine_fd: int,
                                                         hosts: list[Host]) -> None:
    argv = [sys.executable, "-m", "voxpop_engine.gpu_worker",
            *bad_lines(str(home), str(engine_fd))[case]]
    host = Host(home, engine_fd, argv=argv, wait_ready=False)
    hosts.append(host)
    code = finish(host)
    assert code == P.EXIT_STARTUP_FAILED, host.stderr
    assert len(host.events) == 1, host.events
    event = host.events[0]
    assert (event["ev"], event["code"], event["fatal"], event["details"]) == (
        "error", "internal", True, {"reason": "bad_arguments"})


# ---------------------------------------------------------------------------
# --selfcheck (§9.7.2)
# ---------------------------------------------------------------------------

def selfcheck_process(home: Path, *extra: str, script: str | None = None
                  ) -> tuple[int, list[str], str]:
    head = [sys.executable, "-c", script] if script else [sys.executable, "-m",
                                                          "voxpop_engine.gpu_worker"]
    proc = subprocess.run([*head, "--host", HOST, "--home", str(home), *extra], cwd=ENGINE_DIR,
                          env=host_env(home), capture_output=True, timeout=120)
    return proc.returncode, proc.stdout.decode().splitlines(), proc.stderr.decode()


def test_selfcheck_passes_in_control(home: Path) -> None:
    code, lines, err = selfcheck_process(home, "--fake", "--selfcheck")
    assert code == 0, err
    assert len(lines) == 1                       # one report line; the stray prints went to stderr
    report = json.loads(lines[0])
    env, _ = gpu_worker.env_identity(fake=True)
    assert {k: report[k] for k in ("schema", "kind", "host", "env", "mode", "result")} == {
        "schema": 1, "kind": "selfcheck", "host": HOST, "env": env, "mode": "fake",
        "result": "pass"}
    names = [c["name"] for c in report["checks"]]
    assert names[:5] == ["python", "worker_modules", "round_trip", "torch_not_imported",
                         "no_cuda_context"]
    assert ("no_torch" in names) == (env == "control")
    assert all(c["state"] == "pass" and c["detail"] for c in report["checks"]), report
    assert "fake backend: loading" in err
    assert not list((home / "tmp").glob("selfcheck-*"))     # its WAV is removed


FAILING = r'''
import sys
from voxpop_engine import backends, gpu_worker
def missing(host):
    raise backends.AdapterMissing("the real backend for " + host + " isn't built yet")
backends.import_adapter = missing
gpu_worker._env_lock_check = lambda env: ("pass", "stubbed")
gpu_worker.main(sys.argv[1:])
'''


def test_a_failing_selfcheck_prints_its_report_and_exits_5(home: Path) -> None:
    code, lines, err = selfcheck_process(home, "--selfcheck", script=FAILING)
    assert code == P.EXIT_SELFCHECK_FAILED, err
    report = json.loads(lines[-1])
    assert (report["mode"], report["result"]) == ("real", "fail")
    states = {c["name"]: c["state"] for c in report["checks"]}
    assert states["backend"] == "fail" and states["env_lock"] == "pass"
    assert "isn't built yet" in next(c["detail"] for c in report["checks"]
                                     if c["name"] == "backend")


def test_selfcheck_in_process_with_a_stub_adapter(home: Path,
                                                  monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PYTORCH_NVML_BASED_CUDA_CHECK", "1")
    stub = types.ModuleType("stub_adapter")
    stub.selfcheck = lambda host: [{"name": "imports", "state": "pass", "detail": "stub 1.0"}]
    monkeypatch.setattr(backends, "import_adapter", lambda host: stub)
    monkeypatch.setattr(gpu_worker, "_env_lock_check", lambda env: ("pass", "stubbed"))
    args = gpu_worker.Args(host=HOST, home=str(home))
    report = gpu_worker.run_selfcheck(args, log=lambda m: None)
    assert report["mode"] == "real" and report["result"] == "pass", report
    assert [c["name"] for c in report["checks"]][:3] == ["python", "worker_modules", "imports"]
    stub.selfcheck = lambda host: [{"name": "sm_120", "state": "not_run", "detail": "no torch"}]
    assert gpu_worker.run_selfcheck(args, log=lambda m: None)["result"] == "fail"


# ---------------------------------------------------------------------------
# The backend chosen for --host (§8.3 step 8, §8.15)
# ---------------------------------------------------------------------------

class StubAdapter(backends.TtsAdapter):
    """Records every call: nothing may touch the device before the first ``load``."""
    vram_method = "torch_reserved"

    def __init__(self) -> None:
        self.calls: list[str] = []

    def ready_fields(self) -> dict[str, Any]:
        self.calls.append("ready_fields")
        return {"torch": "2.12.1+cu130", "cuda_available": True, "cuda_initialized": False}

    def installed(self, model: Any) -> bool:
        self.calls.append("installed")
        return model.model_key == EN

    def precision(self, model: Any) -> str:
        return "fp32"

    def load(self, model: Any, ctx: Any, faults: Any) -> backends.Loaded:
        self.calls.append("load")
        return backends.Loaded(vram_model_mb=3071.5, warmup_s=0.25)

    def unload(self, keys: Any, req_id: Any = None) -> None:
        self.calls.append("unload")

    def reserved_mb(self) -> float | None:
        self.calls.append("reserved_mb")
        return 3500.0

    def has_cuda_context(self) -> bool:
        return "load" in self.calls


def test_a_real_host_builds_its_adapter_from_backends(home: Path,
                                                      monkeypatch: pytest.MonkeyPatch) -> None:
    adapter = StubAdapter()
    module = types.ModuleType("voxpop_engine.backends.chatterbox")
    seen: dict[str, Any] = {}

    def create_adapter(host: str, *, app_home: Path, models_root: Path | None, log: Any) -> Any:
        seen.update(host=host, app_home=app_home, models_root=models_root)
        return adapter

    module.create_adapter = create_adapter
    monkeypatch.setitem(sys.modules, "voxpop_engine.backends.chatterbox", module)
    args = gpu_worker.Args(host=HOST, home=str(home))
    host = gpu_worker.build_host(args, environ={"VOXPOP_MODELS": "/models"})
    assert host.adapter is adapter and not host.fake
    assert seen == {"host": HOST, "app_home": home, "models_root": Path("/models")}
    ready = gpu_worker.build_ready(args, host, lease_held=True, environ={})
    assert (ready["fake"], ready["torch"], ready["cuda_available"], ready["limits"]) == (
        False, "2.12.1+cu130", True, P.default_limits(False))
    assert {m["model_key"]: (m["installed"], m["model_rev"]) for m in ready["models"]} == {
        EN: (True, registry.MODELS[EN].model_rev), MTL: (False, registry.MODELS[MTL].model_rev)}
    assert host.status() == {"loaded": [], "vram_reserved_mb": None}
    assert "reserved_mb" not in adapter.calls and not host.has_cuda_context()
    # A real parser refuses faults.
    parser = gpu_worker.command_parser(args)
    with pytest.raises(P.HostError) as refused:
        parser.parse(json.dumps({"cmd": "load", "req_id": "c:1", "model_key": EN,
                                 "fault": [{"name": "oom"}]}))
    assert refused.value.code == "bad_request"
    # Missing adapters fail start-up with backend_missing.
    monkeypatch.setitem(backends.ADAPTERS, HOST, "no_such_adapter_module")
    with pytest.raises(P.StartupError) as missing:
        gpu_worker.build_host(args)
    assert missing.value.reason == "backend_missing"
    assert not backends.adapter_available(HOST)


def test_the_host_drives_a_real_adapter_through_load(home: Path) -> None:
    adapter = StubAdapter()
    host = gpu_worker.TtsHost(adapter, host=HOST, fake=False, log=lambda m: None)
    r_cmd, w_cmd = os.pipe()
    r_ev, w_ev = os.pipe()
    loop = P.HostLoop(host, P.ProtocolWriter(w_ev), gpu_worker.command_parser(
        gpu_worker.Args(host=HOST, home=str(home))), host=HOST, log=lambda m: None)
    reader = gpu_worker._EventReader(r_ev)
    failures: list[BaseException] = []

    def engine() -> None:                 # one command at a time, as the engine sends them
        try:
            for line in ({"cmd": "load", "req_id": "c:1", "model_key": EN},
                         {"cmd": "shutdown", "req_id": "c:2"}):
                os.write(w_cmd, P.encode_line(line))
                reader.until(line["req_id"], 30)
        except BaseException as exc:
            failures.append(exc)
        finally:
            os.close(w_cmd)               # stdin EOF after shutdown changes nothing

    driver = threading.Thread(target=engine, daemon=True)
    driver.start()
    assert loop.run(r_cmd) == P.EXIT_OK
    driver.join(30)
    assert loop.reader is not None
    loop.reader.join(5)
    for fd in (w_ev, r_ev, r_cmd):
        os.close(fd)
    assert not failures, failures
    events = reader.events
    done = next(e for e in events if e.get("req_id") == "c:1" and e["ev"] == "done")
    assert (done["vram_model_mb"], done["warmup_s"], done["vram_reserved_mb"]) == (
        3071.5, 0.25, 3500.0)
    assert (done["device"], done["precision"], done["model_rev"], done["vram_method"]) == (
        "cuda:0", "fp32", registry.MODELS[EN].model_rev, "torch_reserved")
    assert models_events(events) == [("load", [EN]), ("shutdown", [])]
    assert adapter.calls.index("load") < adapter.calls.index("reserved_mb")
    assert "unload" in adapter.calls
    assert host.syncs >= 1 and host.has_cuda_context()


IMPORT_CHECK = r'''
import json, sys
import voxpop_engine.gpu_worker
print(json.dumps(sorted(m for m in sys.modules
                        if m == "torch" or m.startswith(("torch.", "voxpop_engine.backends.")))))
'''


def test_importing_the_host_imports_no_adapter_and_no_torch() -> None:
    out = subprocess.run([sys.executable, "-c", IMPORT_CHECK], cwd=ENGINE_DIR,
                         capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stderr
    assert json.loads(out.stdout) == []


def test_module_level_imports_and_the_worker_modules() -> None:
    source = (
        "import os, numpy as np\n"
        "from pathlib import Path\n"
        "from . import protocol\n"
        "from typing import TYPE_CHECKING\n"
        "if TYPE_CHECKING:\n    import torch\n"
        "try:\n    import soundfile\nexcept ImportError:\n    import wave\n"
        "def later():\n    import chatterbox\n"
        "class A:\n    import json\n")
    assert gpu_worker.module_level_imports(source) == {
        "os", "numpy", "pathlib", "typing", "soundfile", "wave", "json"}
    assert gpu_worker.worker_module_problems() == []
    names = [rel for rel, _ in P.worker_module_files()]
    assert "gpu_worker.py" in names and "backends/__init__.py" in names


# ---------------------------------------------------------------------------
# Pieces
# ---------------------------------------------------------------------------

def test_checked_audio_refuses_bad_output() -> None:
    good = gpu_worker.checked_audio(np.zeros(10), 1)
    assert good.shape == (10, 1) and good.dtype == np.float32
    for samples, channels in ((np.zeros(0), 1), (np.array([0.0, np.nan]), 1),
                              (np.array([np.inf]), 1), (np.zeros((4, 2)), 1),
                              (np.zeros((2, 2, 2)), 1), (["a", "b"], 1),
                              (np.zeros(8, dtype=np.int16), 1)):
        with pytest.raises(P.HostError) as bad:
            gpu_worker.checked_audio(samples, channels)
        assert bad.value.code == "bad_output"


def test_the_wav_is_float32_byte_stable_and_published_whole(tmp_path: Path) -> None:
    mono = np.round(np.sin(np.arange(480) / 7) * 2048) / 4096
    data = gpu_worker.float_wav_bytes(mono.reshape(-1, 1).astype(np.float32), 24000)
    assert data == fake_tts.wav_bytes(mono, 24000)
    stereo = np.stack([mono, -mono], axis=1).astype(np.float32)
    path = tmp_path / "out.wav"
    gpu_worker.publish_file(path, gpu_worker.float_wav_bytes(stereo, 48000))
    read, rate = sf.read(path, dtype="float32", always_2d=True)
    assert rate == 48000 and np.array_equal(read, stereo)
    assert [p.name for p in tmp_path.iterdir()] == ["out.wav"]
    with pytest.raises(OSError):
        gpu_worker.publish_file(tmp_path / "no" / "such.wav", data)
    assert [p.name for p in tmp_path.iterdir()] == ["out.wav"]


def test_a_real_adapter_is_installed_when_its_pinned_snapshot_exists(tmp_path: Path) -> None:
    model = registry.MODELS[EN]
    assert backends.weights_repo(model.weights) == "ResembleAI/chatterbox"
    folder = backends.snapshot_dir(model, tmp_path)
    assert folder == (tmp_path / "hf" / "hub" / "models--ResembleAI--chatterbox" / "snapshots"
                      / model.model_rev)
    adapter = backends.TtsAdapter()
    assert not adapter.installed(model)               # no models root
    adapter.models_root = tmp_path
    assert not adapter.installed(model)
    folder.mkdir(parents=True)
    assert adapter.installed(model)
    assert backends.snapshot_dir(model, None) is None
    assert backends.weights_repo("no-such-weights") is None


def test_tts_hosts_and_progress_commands() -> None:
    assert gpu_worker.tts_hosts() == [HOST]
    assert gpu_worker.progress_commands(registry.MODELS[EN]) == {"tts.generate"}
    assert gpu_worker.progress_commands(None) == frozenset()
