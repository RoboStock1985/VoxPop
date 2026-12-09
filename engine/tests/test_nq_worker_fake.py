"""The NQ worker on the fake ASR (SPEC §8.1-§8.3, §8.5, §8.7.5, §8.9.2, §9.7.1, §9.7.2, §9.11 test 8,
§16.1, §16.4).

Real worker processes (``python -m voxpop_engine.nq_worker --device cpu|cuda --fake``) run with the
test as their engine, through ``Host`` from ``test_gpu_worker_fake.py``. The GPU placement shares a
temporary lease's open file description with the test, as a TTS host does; the CPU placement gets
no lease fd and ``CUDA_VISIBLE_DEVICES`` set and empty. §9.7.1's row for this file is "the same
for ``asr.transcribe``; the result document and word validation; the CPU placement refusals":

- ``ready`` in each placement, with the judges (§16.1); ``nice`` 10 on every thread of the CPU
  placement and none in the GPU one (§16.4); ``--oom-score-adj``;
- every stdout line is JSON despite the fake's stray prints;
- ``load``, ``evict`` and ``unload`` with their ``models`` events, in both placements (fake VRAM
  and lease sections only in the GPU one); a failed ``load``; ``oom``;
- ``asr.transcribe``: the result document (§8.9.2) written whole to ``out_json`` and summarised
  in ``done`` (§8.7.5); the sidecar's words; the ASR faults; the refusals; the GPU placement's
  sections and lease events (``waiting``, ``lease_wait_s``);
- word validation: trimming, dropping and every ``bad_output`` rule, also through the worker;
- progress rules; ``ping`` within 1 s during a long transcription; cancel when queued, at a step
  and after the call; stdin EOF and SIGTERM drains; a parent already gone;
- the CPU placement refusals (§8.2, §8.3 step 6, §9.11 test 8): ``CUDA_VISIBLE_DEVICES`` unset or
  ``0`` and a ``--lease-fd`` exit 1 naming the problem; a ``cuda`` fault at ``load`` is refused;
  no ``libcuda`` mapping and no GPU device file during a transcription;
- the GPU placement: ``cuda`` at ``load`` exits 2 holding the lease; the real lease file refused;
- bad command lines; ``--selfcheck`` in both placements, passing and failing; the real backend
  built from its module (stubbed) and its absence.

The real lease directory is guarded (C10); only processes these tests start are signalled.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import platform
import signal
import subprocess
import sys
import time
import types
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import numpy as np
import pytest
import soundfile as sf

from voxpop_engine import backends, fake_asr, fake_device, fake_tts, gpu_worker, lease, registry
from voxpop_engine import nq_worker as NQ
from voxpop_engine import protocol as P
from voxpop_engine.config import VERSION
from voxpop_engine.ids import canonical_json

from test_gpu_worker_fake import (  # noqa: F401  (fixtures are re-used by name)
    ENGINE_DIR, Host, _real_lease_guard, engine_fd, finish, home, host_env, hosts, lease_dir,
    lease_states, models_events)
from test_gpu_worker_faults import (  # noqa: F401  (fixtures are re-used by name)
    can_lock, exit_code, kinds, lock, other_fd, unlock, wait_event, wait_for)

V3, TURBO = "faster-whisper-large-v3", "faster-whisper-large-v3-turbo"
BUDGET = {m.model_key: float(m.vram_budget_mb) for m in registry.host_models(NQ.HOST)}
TEXT = "It was a bright cold day in April. The clocks were striking thirteen."
CPU_ENV = {"CUDA_VISIBLE_DEVICES": ""}
GPU_DEVICE_FILES = ("/dev/dxg", "/dev/nvidia")


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------

def nq_argv(home: Path, device: str, fd: int | None = None, *extra: str,
            head: Sequence[str] | None = None) -> list[str]:
    argv = [*(head or [sys.executable, "-m", "voxpop_engine.nq_worker"]), "--home", str(home),
            "--device", device, "--fake"]
    if fd is not None:
        argv += ["--lease-fd", str(fd)]
    return [*argv, *extra]


@pytest.fixture
def cpu(home: Path, hosts: list[Host]) -> Any:
    """``cpu(**env)``: a CPU-placement worker: no lease fd, ``CUDA_VISIBLE_DEVICES`` empty."""
    def make(*extra: str, head: Sequence[str] | None = None, **env: str) -> Host:
        h = Host(home, None, env={**CPU_ENV, **env}, argv=nq_argv(home, "cpu", None, *extra,
                                                                  head=head))
        hosts.append(h)
        return h
    return make


@pytest.fixture
def gpu(home: Path, engine_fd: int, hosts: list[Host]) -> Any:
    """``gpu(**env)``: a GPU-placement worker on the test lease, sharing the engine's OFD."""
    def make(**env: str) -> Host:
        h = Host(home, engine_fd, env=env, argv=nq_argv(home, "cuda", engine_fd))
        hosts.append(h)
        return h
    return make


@pytest.fixture
def take(home: Path) -> Any:
    """``take(name, text, faults)``: a fake take's 24-bit FLAC with its sidecar (§9.3.4), and the
    words the fake judge hears in it (§9.4)."""
    def make(name: str = "take", text: str = TEXT,
             faults: Sequence[dict[str, Any]] = ()) -> tuple[Path, list[str]]:
        path = home / "takes" / f"{name}.flac"
        path.parent.mkdir(exist_ok=True)
        key = NQ.make_fake_take(home, path, text, faults=faults)
        sidecar = fake_tts.read_sidecar(home, key)
        assert sidecar is not None
        words = [w for w in ((s["word"] + (s.get("punct") or "")).strip()
                             for s in sidecar["said"]) if w]
        return path, words
    return make


def fields(home: Path, audio: Path | str, name: str, *, model: str = V3,
           **extra: Any) -> dict[str, Any]:
    """An ``asr.transcribe`` command's fields (§8.7.5)."""
    return {"model_key": model, "audio": str(audio), "language": "en",
            "out_json": str(home / "tmp" / f"{name}.json"), **extra}


def tmp_files(home: Path) -> list[str]:
    return sorted(p.name for p in (home / "tmp").iterdir())


def result(done: dict[str, Any]) -> dict[str, Any]:
    return json.loads(Path(done["out_json"]).read_bytes())


def thread_nices(pid: int) -> list[int]:
    """The niceness of each of a process's threads (Linux keeps it per thread)."""
    return [os.getpriority(os.PRIO_PROCESS, int(t)) for t in os.listdir(f"/proc/{pid}/task")]


def reservation(home: Path, pid: int) -> int | None:
    path = fake_device.fake_dir(home) / fake_device.VRAM_DIR / f"{pid}.json"
    return json.loads(path.read_text())["reserved_mb"] if path.exists() else None


# ---------------------------------------------------------------------------
# ready, nice and stdout (§8.5, §16.1, §16.4)
# ---------------------------------------------------------------------------

def expected_ready(host: Host, *, device: str, lease_held: bool,
                   visible: str | None) -> dict[str, Any]:
    stamp_path = Path(sys.prefix) / gpu_worker.ENV_STAMP
    stamp = json.loads(stamp_path.read_text()) if stamp_path.exists() else {}
    with open(f"/proc/{host.proc.pid}/oom_score_adj", encoding="ascii") as f:
        oom = int(f.read())
    return {
        "ev": "ready", "protocol": 1, "host": "nq", "env": stamp.get("env", "control"),
        "pid": host.proc.pid, "fake": True, "app_version": VERSION,
        "code_sha256": P.code_sha256(),
        "registry_sha256": registry.registry_sha256("nq", fake=True),
        "env_lock_sha256": stamp.get("env_lock_sha256"), "python": platform.python_version(),
        "torch": None, "torch_imported": False, "cuda_available": None,
        "cuda_initialized": False, "device": device, "cuda_visible_devices": visible,
        "lease": lease_held, "oom_score_adj": oom, "tasks": ["asr"],
        "limits": gpu_worker.host_limits(True, {}),
        "models": registry.registry_entries("nq", fake=True),
        "judges": {V3: fake_asr.judge_dict(V3), TURBO: fake_asr.judge_dict(TURBO)},
    }


def test_ready_in_the_cpu_placement_and_nice_10(cpu: Any) -> None:
    host = cpu()
    ready = host.ready
    assert ready == expected_ready(host, device="cpu", lease_held=False, visible="")
    assert [m["model_key"] for m in ready["models"]] == [V3, TURBO]
    assert all(m["installed"] and m["model_rev"] == "0" * 40 for m in ready["models"])
    # §8.5 with §9.11 test 8's CPU fields: the engine accepts it as a CPU NQ worker.
    assert P.check_ready(ready, host="nq", fake=True, device="cpu", code_sha256=P.code_sha256(),
                         registry_sha256=registry.registry_sha256("nq", fake=True),
                         cpu_nq=True) is None
    assert NQ.check_ready(ready, NQ.Args(home=str(host.home), device="cpu", fake=True)) is None
    # §16.4: every thread runs at nice 10, so a TTS host feeding the GPU wins the CPU (never
    # lowered, should this test itself run nicer than that).
    nice = max(NQ.CPU_NICE, os.getpriority(os.PRIO_PROCESS, 0))
    nices = thread_nices(host.proc.pid)
    assert len(nices) >= 2 and set(nices) == {nice}                 # the main and stdin threads
    wait_for(lambda: f"cpu_int8, fake mode, env {ready['env']}, nice {nice}" in host.stderr, 10,
             "the ready log line")
    assert host.close() == P.EXIT_OK


def test_ready_in_the_gpu_placement_keeps_its_priority(gpu: Any) -> None:
    host = gpu()
    ready = host.ready
    assert ready == expected_ready(host, device="cuda", lease_held=True, visible=None)
    assert P.check_ready(ready, host="nq", fake=True, device="cuda", code_sha256=P.code_sha256(),
                         registry_sha256=registry.registry_sha256("nq", fake=True)) is None
    # The engine refuses a GPU-placement worker where it asked for the CPU one, and vice versa.
    assert NQ.check_ready(ready, NQ.Args(home=str(host.home), device="cpu", fake=True))[0] == (
        "wrong_mode")
    own = os.getpriority(os.PRIO_PROCESS, 0)
    assert set(thread_nices(host.proc.pid)) == {own}               # a GPU process isn't reniced
    assert host.close() == P.EXIT_OK


def test_the_cpu_worker_writes_its_oom_score_adj(cpu: Any) -> None:
    with open("/proc/self/oom_score_adj", encoding="ascii") as f:
        value = max(int(f.read()), 600)                             # raising needs no privilege
    host = cpu("--oom-score-adj", str(value))
    assert host.ready is not None and host.ready["oom_score_adj"] == value
    with open(f"/proc/{host.proc.pid}/oom_score_adj", encoding="ascii") as f:
        assert int(f.read()) == value
    assert host.close() == P.EXIT_OK


def test_every_stdout_line_is_json_despite_the_fakes_stray_prints(cpu: Any, take: Any,
                                                                  home: Path) -> None:
    host = cpu()
    host.done("load", model_key=V3)
    audio, _ = take()
    host.done("asr.transcribe", **fields(home, audio, "stray"))
    assert host.close() == P.EXIT_OK
    assert len(host.lines) >= 5
    for line in host.lines:
        assert P.event_problems(json.loads(line)) == [], line
    assert f"fake asr: loading {V3}" in host.stderr                       # print()
    assert f"fake asr: raw stdout while loading {V3}" in host.stderr      # os.write(1, ...)


# ---------------------------------------------------------------------------
# load, evict, unload (§8.7.1, §8.7.2) and models events (§8.8 rule 5)
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("placement", ["cpu", "gpu"])
def test_load_evict_and_unload_with_their_models_events(placement: str, home: Path,
                                                        request: pytest.FixtureRequest) -> None:
    host = request.getfixturevalue(placement)()
    on_gpu = placement == "gpu"
    pid = host.proc.pid
    events = host.run("load", model_key=V3, req_id="l:1")
    done = events[-1]
    assert done["ev"] == "done" and done["already_loaded"] is False and done["evicted"] == []
    assert P.event_problems(done) == []
    assert models_events(events) == [("load", [V3])]
    assert lease_states(events) == (["acquired"] if on_gpu else [])
    assert (done["vram_model_mb"], done["vram_reserved_mb"], done["vram_method"]) == (
        (BUDGET[V3], BUDGET[V3], "fake") if on_gpu else (None, None, "none"))
    assert (done["device"], done["precision"], done["model_rev"]) == ("fake", "fake", "0" * 40)
    assert done["load_s"] >= NQ.FAKE_LOAD_S * 0.9
    # Already loaded: no GPU work, so no lease section and no models event.
    events = host.run("load", model_key=V3, req_id="l:2")
    assert events[-1]["already_loaded"] is True and events[-1]["load_s"] == 0.0
    assert lease_states(events) == [] and models_events(events) == []
    # Evict: the turbo model in place of large-v3.
    events = host.run("load", model_key=TURBO, evict=[V3], req_id="l:3")
    assert events[-1]["evicted"] == [V3]
    assert models_events(events) == [("evict", []), ("load", [TURBO])]
    # Several models at once.
    host.done("load", model_key=V3, req_id="l:4")
    ping = host.done("ping")
    assert [m["model_key"] for m in ping["loaded"]] == [V3, TURBO]
    total = BUDGET[V3] + BUDGET[TURBO]
    assert ping["vram_reserved_mb"] == (total if on_gpu else None)
    assert reservation(home, pid) == (int(total) if on_gpu else None)   # fake VRAM: GPU only
    # Unload one, then everything, then nothing.
    events = host.run("unload", model_keys=[TURBO], req_id="u:1")
    assert events[-1]["unloaded"] == [TURBO] and models_events(events) == [("unload", [V3])]
    events = host.run("unload", req_id="u:2")
    assert events[-1]["unloaded"] == [V3] and models_events(events) == [("unload", [])]
    events = host.run("unload", req_id="u:3")
    assert events[-1]["unloaded"] == [] and models_events(events) == []
    assert lease_states(events) == []                                   # nothing to unload
    if on_gpu:
        assert reservation(home, pid) == 0
        assert kinds(home, "l:1") == ["enter", "exit"] and kinds(home, "l:2") == []
        assert kinds(home, "l:3") == ["enter", "exit", "enter", "exit"]  # the evict, the load
        assert kinds(home, "u:3") == []
        assert fake_device.replay_ledger(fake_device.ledger_path(home)) == []
    else:
        assert not fake_device.ledger_path(home).exists()               # never in a section
    assert host.close() == P.EXIT_OK


def test_a_failed_load_reports_the_loaded_set_and_oom_is_not_fatal(cpu: Any) -> None:
    host = cpu()
    host.done("load", model_key=V3)
    events = host.run("load", model_key=TURBO, fault=[{"name": "load_fail", "at": "load"}])
    error = events[-1]
    assert (error["ev"], error["code"], error["fatal"]) == ("error", "load", False)
    assert models_events(events) == [("load_failed", [V3])]
    events = host.run("load", model_key=TURBO, fault=[{"name": "oom", "at": "load"}])
    assert (events[-1]["code"], events[-1]["fatal"]) == ("oom", False)
    assert models_events(events) == [("oom", [V3])]
    assert host.proc.poll() is None
    assert [m["model_key"] for m in host.done("ping")["loaded"]] == [V3]
    assert host.done("load", model_key=TURBO)["already_loaded"] is False     # and it recovers
    assert host.close() == P.EXIT_OK


# ---------------------------------------------------------------------------
# asr.transcribe (§8.7.5) and the result document (§8.9.2)
# ---------------------------------------------------------------------------

def test_a_transcription_writes_its_result_document_and_summarises_it(cpu: Any, take: Any,
                                                                      home: Path) -> None:
    host = cpu()
    host.done("load", model_key=V3)
    audio, words = take()
    events = host.run("asr.transcribe", req_id="nq:1", **fields(home, audio, "r1"))
    done = events[-1]
    assert [e["ev"] for e in events] == ["done"]          # the CPU placement: no lease events
    assert P.event_problems(done) == []
    assert set(P.DONE_FIELDS["asr.transcribe"]) <= set(done)
    # The file: canonical JSON and a newline, its SHA-256 in done, nothing else left behind.
    path = Path(done["out_json"])
    assert path == home / "tmp" / "r1.json"
    data = path.read_bytes()
    assert hashlib.sha256(data).hexdigest() == done["out_json_sha256"]
    doc = json.loads(data)
    assert data == (canonical_json(doc) + "\n").encode("utf-8")
    assert tmp_files(home) == ["r1.json"]                 # no .part
    # §8.9.2's document.
    info = sf.info(str(audio))
    assert set(doc) == {"schema", "kind", "req_id", "model_key", "judge", "language", "duration",
                        "text", "words", "segments", "vad"}
    assert (doc["schema"], doc["kind"], doc["req_id"], doc["model_key"], doc["language"]) == (
        1, "asr_result", "nq:1", V3, "en")
    assert doc["judge"] == fake_asr.judge_dict(V3) == done["judge"]
    assert doc["duration"] == round(info.frames / info.samplerate, 6) == done["duration"]
    assert [w["word"] for w in doc["words"]] == words and len(words) == 13
    assert doc["text"] == " ".join(words) == TEXT
    assert all(set(w) == {"word", "start_s", "end_s", "probability"} for w in doc["words"])
    assert NQ.check_words(doc["words"], doc["duration"]) == doc["words"]
    assert [s["text"] for s in doc["segments"]] == ["It was a bright cold day in April.",
                                                    "The clocks were striking thirteen."]
    assert doc["vad"]["intervals"] and 0 < doc["vad"]["speech_s"] < doc["duration"]
    # done's summary (§8.7.5, §8.9.3).
    assert done["word_count"] == 13
    assert done["rtf"] == round(done["transcribe_s"] / done["duration"], 4)
    assert (done["device"], done["precision"], done["vram_method"]) == ("fake", "fake", "none")
    assert done["vram_peak_mb"] is None and done["vram_reserved_mb"] is None
    assert done["rss_mb"] > 0 and done["rss_peak_mb"] > 0
    # The same take again: the same words, segments and VAD.
    again = host.done("asr.transcribe", req_id="nq:2", **fields(home, audio, "r2"))
    doc2 = result(again)
    assert doc2["req_id"] == "nq:2"
    assert {k: v for k, v in doc2.items() if k != "req_id"} == {
        k: v for k, v in doc.items() if k != "req_id"}
    assert host.close() == P.EXIT_OK


def test_a_transcription_in_the_gpu_placement_is_a_leased_section(gpu: Any, take: Any,
                                                                  home: Path) -> None:
    host = gpu()
    host.done("load", model_key=V3)
    audio, words = take()
    events = host.run("asr.transcribe", req_id="g:1", **fields(home, audio, "g1"))
    done = events[-1]
    assert [e["ev"] for e in events] == ["lease", "done"] and lease_states(events) == ["acquired"]
    assert events[0]["max_hold_s"] > 0
    assert done["word_count"] == len(words)
    assert (done["vram_peak_mb"], done["vram_reserved_mb"], done["vram_method"]) == (
        BUDGET[V3], BUDGET[V3], "fake")
    assert done["lease_wait_s"] is not None and done["lease_hold_s"] is not None
    assert kinds(home, "g:1") == ["enter", "exit"]
    # Refused at once, with no GPU work: no lease section.
    events = host.run("asr.transcribe", req_id="g:2", **fields(home, audio, "g2", model=TURBO))
    assert events[-1]["code"] == "not_loaded" and lease_states(events) == []
    events = host.run("asr.transcribe", req_id="g:3",
                      **fields(home, home / "takes" / "missing.flac", "g3"))
    assert events[-1]["code"] == "bad_request" and lease_states(events) == []
    assert kinds(home, "g:2") == [] and kinds(home, "g:3") == []
    assert fake_device.replay_ledger(fake_device.ledger_path(home)) == []
    assert tmp_files(home) == ["g1.json"]
    assert host.close() == P.EXIT_OK


def test_the_asr_faults_reach_the_fake_judge(cpu: Any, take: Any, home: Path) -> None:
    host = cpu()
    host.done("load", model_key=V3)
    audio, words = take()
    # deaf: an empty transcript is a success with word_count 0 (§8.7.5).
    done = host.done("asr.transcribe", **fields(home, audio, "deaf", fault=[{"name": "deaf"}]))
    doc = result(done)
    assert done["word_count"] == 0 and doc["words"] == [] and doc["text"] == ""
    # mishear=2: two words misheard, each with the mishear probability.
    done = host.done("asr.transcribe", **fields(home, audio, "mis",
                                                fault=[{"name": "mishear", "value": 2}]))
    probs = [w["probability"] for w in result(done)["words"]]
    assert len(probs) == len(words) and probs.count(fake_tts.PROB_MISHEAR) == 2
    # asr_fail: a failure to transcribe is an error, never an empty result.
    events = host.run("asr.transcribe", **fields(home, audio, "fail",
                                                 fault=[{"name": "asr_fail"}]))
    assert (events[-1]["ev"], events[-1]["code"], events[-1]["fatal"]) == (
        "error", "internal", False)
    assert not (home / "tmp" / "fail.json").exists()
    # The sidecar's own record: a take whose text made the judge deaf.
    deaf_audio, _ = take("deaf-take", faults=[{"name": "deaf", "at": "asr"}])
    assert host.done("asr.transcribe", **fields(home, deaf_audio, "deaf2"))["word_count"] == 0
    # A fault for a stage the worker never runs is ignored.
    done = host.done("asr.transcribe", **fields(home, audio, "other",
                                                fault=[{"name": "cuda", "at": "generate"}]))
    assert done["word_count"] == len(words)
    assert host.proc.poll() is None
    assert sorted(tmp_files(home)) == ["deaf.json", "deaf2.json", "mis.json", "other.json"]
    assert host.close() == P.EXIT_OK


def test_transcribe_refusals(cpu: Any, take: Any, home: Path) -> None:
    host = cpu()
    audio, _ = take()
    events = host.run("asr.transcribe", **fields(home, audio, "nl"))
    assert (events[-1]["code"], events[-1]["fatal"]) == ("not_loaded", False)
    host.done("load", model_key=V3)
    noise = home / "takes" / "noise.flac"
    sf.write(noise, np.random.default_rng(3).uniform(-0.1, 0.1, 16000), 16000, subtype="PCM_24")
    base = fields(home, audio, "x")
    cases: dict[str, tuple[dict[str, Any], str | None]] = {
        "a missing file": (fields(home, home / "takes" / "missing.flac", "x"), "audio"),
        "a folder": (fields(home, home / "takes", "x"), "audio"),
        "a relative path": (fields(home, "takes/take.flac", "x"), "audio"),
        "audio the fake never made": (fields(home, noise, "x"), None),
        "an out_json outside tmp": ({**base, "out_json": str(home / "x.json")}, "out_json"),
        "an out_json that isn't .json": ({**base, "out_json": str(home / "tmp" / "x.txt")},
                                         "out_json"),
        "a region subtag": ({**base, "language": "en-GB"}, "language"),
        "automatic detection": ({**base, "language": "auto"}, "language"),
        "a language the judge lacks": ({**base, "language": "fr"}, "language"),
        "a TTS model": ({**base, "model_key": "chatterbox-en"}, "model_key"),
        "an unknown model": ({**base, "model_key": "whisper-tiny"}, "model_key"),
        "a decoding option": ({**base, "initial_prompt": "It was"}, "initial_prompt"),
        "expected text": ({**base, "text": TEXT}, "text"),
    }
    for name, (command, field) in cases.items():
        error = host.run("asr.transcribe", **command)[-1]
        assert (error["ev"], error["code"], error["fatal"]) == ("error", "bad_request", False), (
            name, error)
        if field is not None:
            assert error["details"]["field"] == field, (name, error)
    assert tmp_files(home) == []
    assert host.done("asr.transcribe", **base)["word_count"] > 0         # still serving
    assert host.close() == P.EXIT_OK


# ---------------------------------------------------------------------------
# Word validation (§8.9.2, PLAN §10 item 7)
# ---------------------------------------------------------------------------

def row(word: Any = "word", start: Any = 0.1, end: Any = 0.2, probability: Any = 0.9) -> Any:
    return {"word": word, "start_s": start, "end_s": end, "probability": probability}


def test_words_are_trimmed_punctuation_kept_and_empty_ones_dropped() -> None:
    rows = [row(" It", 0.0, 0.2), row("  ", 0.2, 0.3), row(" was,", 0.3, 0.5),
            row("", 0.5, 0.5), row("\tApril.\n", 0.5, 1.0, np.float64(0.5))]
    out = NQ.check_words(rows, 1.0)
    assert [w["word"] for w in out] == ["It", "was,", "April."]
    assert out[0] == {"word": "It", "start_s": 0.0, "end_s": 0.2, "probability": 0.9}
    assert type(out[2]["probability"]) is float                      # numpy scalars become floats
    # The bounds themselves are allowed: a zero-length word, equal starts, the 0.1 s slack,
    # probabilities 0 and 1.
    edge = [row("a", 0.0, 0.0, 0.0), row("b", 0.0, 1.1, 1.0)]
    assert len(NQ.check_words(edge, 1.0)) == 2


BAD_ROWS = {
    "a NaN start": [row(start=math.nan)],
    "an infinite end": [row(end=math.inf)],
    "a NaN probability": [row(probability=math.nan)],
    "a boolean time": [row(start=True)],
    "a string time": [row(end="0.2")],
    "a missing time": [{"word": "word", "end_s": 0.2, "probability": 0.9}],
    "a negative start": [row(start=-0.01)],
    "an end before its start": [row(start=0.5, end=0.4)],
    "an end past the audio and its slack": [row(start=0.5, end=1.11)],
    "a start before the word before it": [row(start=0.5, end=0.6), row(start=0.4, end=0.7)],
    "a probability above 1": [row(probability=1.01)],
    "a negative probability": [row(probability=-0.1)],
    "a word that isn't text": [row(word=None)],
    "a row that isn't an object": [["word", 0.1, 0.2, 0.9]],
}


@pytest.mark.parametrize("case", list(BAD_ROWS))
def test_a_bad_word_row_is_bad_output(case: str) -> None:
    with pytest.raises(P.HostError) as info:
        NQ.check_words(BAD_ROWS[case], 1.0)
    assert info.value.code == "bad_output"


def transcript(**changes: Any) -> NQ.Transcript:
    base: dict[str, Any] = {
        "words": [row(" Hello", 0.1, 0.4, 0.95), row(" world.", 0.5, 0.9, 0.9)],
        "duration": 1.0, "segments": [{"start_s": 0.0, "end_s": 1.0, "text": " Hello world."}],
        "vad": None, "judge": fake_asr.judge_dict(V3)}
    base.update(changes)
    return NQ.Transcript(**base)


def test_the_result_document_from_a_transcript() -> None:
    doc = NQ.result_document(req_id="w_1:1", model_key=V3, language="en", transcript=transcript())
    assert doc == {"schema": 1, "kind": "asr_result", "req_id": "w_1:1", "model_key": V3,
                   "judge": fake_asr.judge_dict(V3), "language": "en", "duration": 1.0,
                   "text": "Hello world.",
                   "words": [{"word": "Hello", "start_s": 0.1, "end_s": 0.4, "probability": 0.95},
                             {"word": "world.", "start_s": 0.5, "end_s": 0.9,
                              "probability": 0.9}],
                   "segments": [{"start_s": 0.0, "end_s": 1.0, "text": " Hello world."}],
                   "vad": None}                                    # M0 may leave vad null
    assert NQ.encode_result(doc).endswith(b"\n")


@pytest.mark.parametrize("changes", [
    {"duration": math.nan}, {"duration": -1.0}, {"duration": True}, {"duration": "1.0"},
    {"segments": {"start_s": 0.0}}, {"segments": ["text"]}, {"vad": [[0.1, 0.9]]},
    {"judge": None}, {"words": [row(end=5.0)]},
])
def test_a_malformed_transcript_is_bad_output(changes: dict[str, Any]) -> None:
    with pytest.raises(P.HostError) as info:
        NQ.result_document(req_id="w_1:1", model_key=V3, language="en",
                           transcript=transcript(**changes))
    assert info.value.code == "bad_output"


def test_a_result_json_cannot_carry_is_bad_output() -> None:
    doc = NQ.result_document(req_id="w_1:1", model_key=V3, language="en", transcript=transcript(
        segments=[{"start_s": 0.0, "end_s": 1.0, "avg_logprob": math.nan}]))
    with pytest.raises(P.HostError) as info:
        NQ.encode_result(doc)
    assert info.value.code == "bad_output"


BAD_ADAPTER = r'''
import sys
from voxpop_engine import nq_worker
real = nq_worker.FakeAsrAdapter.transcribe
def transcribe(self, model, job, ctx, faults):
    out = real(self, model, job, ctx, faults)
    words = [dict(w) for w in out.words]
    words[1]["start_s"] = words[0]["start_s"] - 0.05      # before the word before it
    out.words = words
    return out
nq_worker.FakeAsrAdapter.transcribe = transcribe
nq_worker.main(sys.argv[1:])
'''


def test_a_bad_word_row_from_the_adapter_is_bad_output_with_no_file(cpu: Any, take: Any,
                                                                    home: Path) -> None:
    host = cpu(head=[sys.executable, "-c", BAD_ADAPTER])
    host.done("load", model_key=V3)
    audio, _ = take()
    error = host.run("asr.transcribe", **fields(home, audio, "bad"))[-1]
    assert (error["ev"], error["code"], error["fatal"]) == ("error", "bad_output", False)
    assert "before the word before it" in error["message"]
    assert tmp_files(home) == []                                       # nothing written
    assert host.done("ping")["state"] == "idle"
    assert host.close() == P.EXIT_OK


# ---------------------------------------------------------------------------
# Progress, ping, cancel (§8.8, §8.11.1)
# ---------------------------------------------------------------------------

def test_progress_rules(cpu: Any, take: Any, home: Path) -> None:
    host = cpu(VOXPOP_FAKE_SEC_PER_SEC="0.5")             # about 1.5 s for the take
    # The judge reports progress only for transcription: a load asking for it gets none.
    events = host.run("load", model_key=V3, progress=True)
    assert not [e for e in events if e["ev"] == "progress"]
    audio, _ = take()
    events = host.run("asr.transcribe", **fields(home, audio, "p1"), progress=True)
    progress = [e for e in events if e["ev"] == "progress"]
    assert events[-1]["ev"] == "done"
    assert progress and all(e["phase"] == "transcribing" for e in progress)
    fracs = [e["frac"] for e in progress]
    assert fracs[0] == 0.0 and fracs[-1] == 1.0 and fracs == sorted(fracs)
    assert fracs.count(1.0) == 1 and len(fracs) >= 3
    assert len(progress) <= 2 + 10 * events[-1]["transcribe_s"] + 1      # at most 10 a second
    events = host.run("asr.transcribe", **fields(home, audio, "p2"))      # without asking, none
    assert not [e for e in events if e["ev"] == "progress"]
    assert host.close() == P.EXIT_OK


def test_ping_is_answered_within_1_s_during_a_long_transcription(cpu: Any, take: Any,
                                                                 home: Path) -> None:
    host = cpu(VOXPOP_FAKE_SEC_PER_SEC="1.0")             # about 3 s for the take
    host.done("load", model_key=V3)
    audio, _ = take()
    host.send({"cmd": "asr.transcribe", "req_id": "long:1", **fields(home, audio, "long"),
               "progress": True})
    wait_event(host, "long:1", "progress")
    answered = []
    for n in range(4):
        time.sleep(0.2)
        sent = time.monotonic()
        host.send({"cmd": "ping", "req_id": f"p:{n}"})
        pong = host.terminal(f"p:{n}", timeout=5)
        answered.append(time.monotonic() - sent)
        assert pong["ev"] == "done" and pong["state"] != "idle"
        assert pong["running"]["req_id"] == "long:1"
        assert pong["running"]["cmd"] == "asr.transcribe"
        assert pong["lease_held"] is False                     # the CPU placement has no lease
        assert pong["loaded"] == [{"model_key": V3, "vram_mb": None, "voices_cached": 0}]
    done = host.terminal("long:1", timeout=30)
    assert max(answered) < 1.0, answered
    assert done["ev"] == "done" and done["transcribe_s"] > 1.5
    assert host.done("ping")["state"] == "idle"
    assert host.close() == P.EXIT_OK


def test_cancel_when_queued_and_at_a_step_leaves_no_output(cpu: Any, take: Any,
                                                           home: Path) -> None:
    host = cpu(VOXPOP_FAKE_SEC_PER_SEC="1.0")
    host.done("load", model_key=V3)
    audio, _ = take()
    host.send({"cmd": "asr.transcribe", "req_id": "t:1", **fields(home, audio, "c1"),
               "progress": True})
    host.send({"cmd": "asr.transcribe", "req_id": "t:2", **fields(home, audio, "c2")})
    wait_event(host, "t:1", "progress")
    host.send({"cmd": "cancel", "req_id": "x:1", "target": "t:2"})
    assert host.terminal("x:1", 5)["found"] is True
    queued = host.terminal("t:2", 5)
    assert (queued["ev"], queued["cmd"], queued["at"]) == ("cancelled", "asr.transcribe", "queued")
    time.sleep(0.3)
    sent = time.monotonic()
    host.send({"cmd": "cancel", "req_id": "x:2", "target": "t:1"})
    stopped = host.terminal("t:1", 10)
    assert time.monotonic() - sent < 2.0                       # the next step, not the call's end
    assert (stopped["ev"], stopped["cmd"], stopped["at"]) == ("cancelled", "asr.transcribe",
                                                              "section")
    assert tmp_files(home) == []
    assert host.done("cancel", target="t:1")["found"] is False         # finished: nothing to do
    assert host.done("ping")["state"] == "idle"
    assert host.close() == P.EXIT_OK


SWALLOW = r'''
import sys
from voxpop_engine import nq_worker

class Swallow:
    """A library that swallows the stop: the call runs to its end."""
    def __init__(self, ctx):
        self._ctx = ctx
    def __getattr__(self, name):
        return getattr(self._ctx, name)
    def step(self):
        pass

real = nq_worker.FakeAsrAdapter.transcribe
nq_worker.FakeAsrAdapter.transcribe = lambda self, model, job, ctx, faults: real(
    self, model, job, Swallow(ctx), faults)
nq_worker.main(sys.argv[1:])
'''


def test_cancel_after_the_call_discards_the_result(cpu: Any, take: Any, home: Path) -> None:
    host = cpu(head=[sys.executable, "-c", SWALLOW], VOXPOP_FAKE_SEC_PER_SEC="0.5")
    host.done("load", model_key=V3)
    audio, _ = take()
    host.send({"cmd": "asr.transcribe", "req_id": "a:1", **fields(home, audio, "after"),
               "progress": True})
    wait_event(host, "a:1", "progress")
    host.send({"cmd": "cancel", "req_id": "x:1", "target": "a:1"})
    cancelled = host.terminal("a:1", 30)                       # the cancel wins after the call
    assert (cancelled["ev"], cancelled["at"]) == ("cancelled", "after_call")
    assert tmp_files(home) == []                               # no result document, no .part
    assert host.done("ping")["state"] == "idle"
    assert host.close() == P.EXIT_OK


# ---------------------------------------------------------------------------
# The GPU placement's lease (§8.10, §10): waits, lease_wait_s, cuda
# ---------------------------------------------------------------------------

def test_the_gpu_worker_waits_for_another_apps_section(gpu: Any, take: Any, home: Path,
                                                       engine_fd: int, other_fd: int) -> None:
    host = gpu()
    host.done("load", model_key=V3)
    audio, words = take()
    lock(other_fd)                                             # another app is in its section
    try:
        host.send({"cmd": "asr.transcribe", "req_id": "w:1", **fields(home, audio, "w1"),
                   "lease_wait_s": 0.6})
        error = host.terminal("w:1", 10)
        assert (error["ev"], error["code"], error["fatal"]) == ("error", "lease_timeout", False)
        assert lease_states(host.events_for("w:1")) == ["waiting"]
        host.send({"cmd": "asr.transcribe", "req_id": "w:2", **fields(home, audio, "w2")})
        waiting = wait_event(host, "w:2", "lease", state="waiting")
        assert waiting["holder"]["pid"] == os.getpid()
        assert kinds(home, "w:1") == [] and kinds(home, "w:2") == []
    finally:
        unlock(other_fd)
    acquired = wait_event(host, "w:2", "lease", state="acquired")
    done = host.terminal("w:2", 30)
    assert done["ev"] == "done" and done["word_count"] == len(words)
    assert done["lease_wait_s"] == acquired["waited_s"] > 0
    unlock(engine_fd)                                          # the engine's release
    assert kinds(home, "w:2") == ["enter", "exit"]
    assert tmp_files(home) == ["w2.json"]
    assert host.close() == P.EXIT_OK


def test_a_cuda_fault_at_load_ends_the_gpu_worker_with_exit_2_holding_the_lease(
        gpu: Any, home: Path, engine_fd: int, other_fd: int) -> None:
    host = gpu()
    host.take_lease()
    host.send({"cmd": "load", "req_id": "bad:1", "model_key": V3,
               "fault": [{"name": "cuda", "at": "load", "value": 0.5}]})
    error = host.terminal("bad:1", 30)
    assert (error["ev"], error["code"], error["fatal"]) == ("error", "cuda", True)
    assert exit_code(host) == P.EXIT_FATAL_CUDA                # at once, with no drain
    assert host.events[-1] is error
    assert kinds(home, "bad:1") == ["enter"]                   # the section is left open
    assert not can_lock(other_fd)                              # and the lease still held
    unlock(engine_fd)
    assert can_lock(other_fd)


# ---------------------------------------------------------------------------
# The CPU placement refusals (§8.2, §8.3 step 6, §9.11 test 8)
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("case", ["unset", "set to 0", "a lease fd"])
def test_the_cpu_worker_refuses_a_visible_device_or_a_lease_fd(case: str, home: Path,
                                                               engine_fd: int, other_fd: int,
                                                               hosts: list[Host]) -> None:
    env = {"unset": {}, "set to 0": {"CUDA_VISIBLE_DEVICES": "0"}, "a lease fd": CPU_ENV}[case]
    fd = engine_fd if case == "a lease fd" else None
    host = Host(home, fd, env=env, argv=nq_argv(home, "cpu", fd), wait_ready=False)
    hosts.append(host)
    assert finish(host) == P.EXIT_STARTUP_FAILED, host.stderr
    assert len(host.events) == 1                               # no ready
    event = host.events[0]
    assert (event["ev"], event["code"], event["fatal"]) == ("error", "internal", True)
    if case == "a lease fd":
        assert event["details"] == {"reason": "cpu_lease_fd"}
        assert "--lease-fd" in event["message"]
    else:
        assert event["details"] == {"reason": "cuda_visible"}
        assert "CUDA_VISIBLE_DEVICES" in event["message"]
    assert "cannot start" in host.stderr
    assert can_lock(other_fd)                                  # the lease was never touched


def test_the_cpu_worker_refuses_a_cuda_fault_at_load(cpu: Any) -> None:
    host = cpu()
    error = host.run("load", model_key=V3, fault=[{"name": "cuda", "at": "load"}])[-1]
    assert (error["ev"], error["code"], error["fatal"]) == ("error", "bad_request", False)
    assert error["details"]["field"] == "fault"
    assert host.proc.poll() is None
    assert host.done("ping")["loaded"] == []
    assert host.close() == P.EXIT_OK


def test_the_cpu_worker_maps_no_cuda_and_opens_no_gpu_device(cpu: Any, take: Any,
                                                             home: Path) -> None:
    host = cpu()
    host.done("load", model_key=V3)
    audio, _ = take()
    host.send({"cmd": "asr.transcribe", "req_id": "slow:1", "progress": True,
               **fields(home, audio, "slow", fault=[{"name": "asr_slow"}])})
    wait_event(host, "slow:1", "progress")                     # transcribing now
    pid = host.proc.pid
    maps = Path(f"/proc/{pid}/maps").read_text()
    assert "libcuda" not in maps and "libnvidia" not in maps
    targets = []
    for entry in Path(f"/proc/{pid}/fd").iterdir():
        try:
            targets.append(os.readlink(entry))
        except FileNotFoundError:                              # closed meanwhile
            pass
    assert targets and not [t for t in targets if t.startswith(GPU_DEVICE_FILES)], targets
    assert not [e for e in host.events_for("slow:1") if e["ev"] in P.TERMINAL_EVENTS]
    done = host.terminal("slow:1", 30)
    assert done["ev"] == "done" and done["transcribe_s"] > 1.0
    assert host.close() == P.EXIT_OK


# ---------------------------------------------------------------------------
# Drain and the parent (§8.3 steps 3-5, §8.11.4)
# ---------------------------------------------------------------------------

def test_stdin_eof_drains_the_cpu_worker_at_once_with_no_lease(cpu: Any, home: Path) -> None:
    host = cpu()
    host.done("load", model_key=V3)
    assert host.proc.stdin is not None
    host.proc.stdin.close()                                    # the engine died without a shutdown
    assert exit_code(host, 10) == P.EXIT_DRAINED
    # §8.11.4: a process that never created a CUDA context skips the teardown and exits 4 at
    # once; the CPU placement never creates one, so its model goes with the process.
    assert "drain: no CUDA context; exiting" in host.stderr
    assert [e["reason"] for e in host.events if e["ev"] == "models"] == ["load"]
    assert "waiting for the GPU lease" not in host.stderr
    assert not fake_device.ledger_path(home).exists()


def test_stdin_eof_drains_the_gpu_worker_under_the_lease_and_never_unlocks(
        gpu: Any, home: Path, engine_fd: int, other_fd: int) -> None:
    host = gpu()
    host.done("load", model_key=V3)
    assert host.proc.stdin is not None
    host.proc.stdin.close()
    assert exit_code(host) == P.EXIT_DRAINED
    assert [e for e in host.events if e["ev"] == "models"][-1]["loaded"] == []
    assert not can_lock(other_fd)          # it took the lease for the teardown, never unlocked
    unlock(engine_fd)
    assert can_lock(other_fd)
    assert kinds(home, gpu_worker.TEARDOWN_SECTION) == ["enter", "exit"]
    assert reservation(home, host.proc.pid) == 0


def test_sigterm_mid_transcription_cancels_it_then_drains(cpu: Any, take: Any,
                                                          home: Path) -> None:
    host = cpu(VOXPOP_FAKE_SEC_PER_SEC="1.0")
    host.done("load", model_key=V3)
    audio, _ = take()
    host.send({"cmd": "asr.transcribe", "req_id": "m:1", **fields(home, audio, "m"),
               "progress": True})
    wait_event(host, "m:1", "progress")
    os.kill(host.proc.pid, signal.SIGTERM)                     # our own worker (PDEATHSIG's signal)
    assert exit_code(host) == P.EXIT_DRAINED
    cancelled = host.terminal("m:1", 1)
    assert (cancelled["ev"], cancelled["at"]) == ("cancelled", "section")
    assert "received SIGTERM; draining" in host.stderr
    assert tmp_files(home) == []


def test_a_worker_whose_parent_is_already_gone_exits_3(home: Path, hosts: list[Host]) -> None:
    other_pid = str(os.getpid() + 1)                           # not the worker's real parent
    host = Host(home, None, env={**CPU_ENV, "VOXPOP_PARENT_PID": other_pid},
                argv=nq_argv(home, "cpu"), wait_ready=False)
    hosts.append(host)
    assert exit_code(host, 20) == P.EXIT_ORPHANED
    assert not [e for e in host.events if e["ev"] == "ready"]


# ---------------------------------------------------------------------------
# Start-up: bad command lines (§8.2), the real lease refused (§9.2)
# ---------------------------------------------------------------------------

def bad_lines(home: str, fd: str) -> dict[str, list[str]]:
    return {
        "no device": ["--home", home, "--fake"],
        "an unknown device": ["--home", home, "--device", "gpu", "--fake"],
        "cuda with no lease fd": ["--home", home, "--device", "cuda", "--fake"],
        "a host option": ["--host", "nq", "--home", home, "--device", "cpu", "--fake"],
        "no home": ["--device", "cpu", "--fake"],
        "a relative home": ["--home", "relative/home", "--device", "cpu", "--fake"],
        "a home that doesn't exist": ["--home", f"{home}/missing", "--device", "cpu", "--fake"],
        "an unknown option": ["--home", home, "--device", "cpu", "--fake", "--bogus"],
        "a self-check with a lease fd": ["--home", home, "--device", "cuda", "--fake",
                                         "--lease-fd", fd, "--selfcheck"],
    }


@pytest.mark.parametrize("case", list(bad_lines("/h", "3")))
def test_a_bad_command_line_exits_1_with_one_fatal_error(case: str, home: Path, engine_fd: int,
                                                         hosts: list[Host]) -> None:
    argv = [sys.executable, "-m", "voxpop_engine.nq_worker",
            *bad_lines(str(home), str(engine_fd))[case]]
    host = Host(home, engine_fd, env=CPU_ENV, argv=argv, wait_ready=False)
    hosts.append(host)
    assert finish(host) == P.EXIT_STARTUP_FAILED, host.stderr
    assert len(host.events) == 1, host.events
    event = host.events[0]
    assert (event["ev"], event["code"], event["fatal"], event["details"]) == (
        "error", "internal", True, {"reason": "bad_arguments"})


WRAP = r'''
import sys
from pathlib import Path
from voxpop_engine import lease
stand_in = Path(sys.argv[1])
lease.real_lease_dir = lambda: stand_in     # this process's "real" lease directory
from voxpop_engine import nq_worker
nq_worker.main(sys.argv[2:])
'''


def test_a_fake_gpu_worker_refuses_the_real_lease_file(home: Path, vp_root: Path,
                                                       engine_fd: int, hosts: list[Host]) -> None:
    stand_in = vp_root / "stand-in" / "gpu-lease"
    stand_in.mkdir(parents=True)
    (stand_in / lease.LOCK_NAME).write_bytes(b"")
    fd = os.open(stand_in / lease.LOCK_NAME, os.O_RDWR | os.O_CLOEXEC)
    try:
        argv = nq_argv(home, "cuda", fd, head=[sys.executable, "-c", WRAP, str(stand_in)])
        host = Host(home, fd, argv=argv, wait_ready=False)
        hosts.append(host)
        assert finish(host) == P.EXIT_STARTUP_FAILED, host.stderr
        assert len(host.events) == 1                           # no ready
        event = host.events[0]
        assert (event["ev"], event["code"], event["fatal"], event["details"]) == (
            "error", "internal", True, {"reason": P.LEASE_FD_INVALID})
        assert "real lease file" in event["message"]
    finally:
        os.close(fd)
    # The same process on the test lease starts.
    argv = nq_argv(home, "cuda", engine_fd, head=[sys.executable, "-c", WRAP, str(stand_in)])
    host = Host(home, engine_fd, argv=argv)
    hosts.append(host)
    assert host.ready is not None and host.ready["ev"] == "ready"
    assert host.close() == P.EXIT_OK


# ---------------------------------------------------------------------------
# --selfcheck (§9.7.2)
# ---------------------------------------------------------------------------

def selfcheck_process(home: Path, *extra: str, env: dict[str, str] | None = None
                      ) -> tuple[int, list[str], str]:
    proc = subprocess.run([sys.executable, "-m", "voxpop_engine.nq_worker", "--home", str(home),
                           *extra], cwd=ENGINE_DIR, env=host_env(home, **(env or {})),
                          capture_output=True, timeout=120)
    return proc.returncode, proc.stdout.decode().splitlines(), proc.stderr.decode()


@pytest.mark.parametrize("device", ["cpu", "cuda"])
def test_selfcheck_passes_in_control(device: str, home: Path) -> None:
    code, lines, err = selfcheck_process(home, "--device", device, "--fake", "--selfcheck",
                                         env=CPU_ENV if device == "cpu" else None)
    assert code == 0, err
    assert len(lines) == 1                     # one report line; the stray prints went to stderr
    report = json.loads(lines[0])
    env, _ = gpu_worker.env_identity(fake=True)
    assert {k: report[k] for k in ("schema", "kind", "host", "env", "mode", "result")} == {
        "schema": 1, "kind": "selfcheck", "host": "nq", "env": env, "mode": "fake",
        "result": "pass"}
    names = [c["name"] for c in report["checks"]]
    expected = ["python", "worker_modules", *(["cpu_placement"] if device == "cpu" else []),
                "round_trip", "torch_not_imported", "no_cuda_context"]
    assert names[:len(expected)] == expected
    assert ("no_torch" in names) == (env == "control")
    assert all(c["state"] == "pass" and c["detail"] for c in report["checks"]), report
    trip = next(c["detail"] for c in report["checks"] if c["name"] == "round_trip")
    assert "asr.transcribe" in trip and NQ.PLACEMENTS[device] in trip
    assert "fake asr: loading" in err
    assert not list((home / "tmp").glob("selfcheck-*"))        # its take and result are removed
    assert not list(home.rglob("*.part"))


def test_a_cpu_selfcheck_with_a_visible_device_fails_with_exit_5(home: Path) -> None:
    code, lines, err = selfcheck_process(home, "--device", "cpu", "--fake", "--selfcheck",
                                         env={"CUDA_VISIBLE_DEVICES": "0"})
    assert code == P.EXIT_SELFCHECK_FAILED, err
    report = json.loads(lines[-1])
    checks = {c["name"]: c for c in report["checks"]}
    assert report["result"] == "fail"
    assert checks["cpu_placement"]["state"] == "fail" and "'0'" in checks["cpu_placement"]["detail"]
    # The round trip checks ready as the engine does, so it fails for the same reason.
    assert checks["round_trip"]["state"] == "fail"
    assert "wrong_mode" in checks["round_trip"]["detail"]
    assert checks["worker_modules"]["state"] == "pass"


def test_a_real_selfcheck_runs_the_backends_checks(home: Path,
                                                   monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(gpu_worker, "_env_lock_check", lambda env: ("pass", "stubbed"))
    args = NQ.Args(home=str(home), device="cpu")

    def missing() -> Any:
        raise backends.AdapterMissing("the real NQ backend isn't built yet")

    monkeypatch.setattr(NQ, "import_adapter", missing)
    report = NQ.run_selfcheck(args, log=lambda m: None, environ=CPU_ENV)
    states = {c["name"]: c["state"] for c in report["checks"]}
    assert (report["mode"], report["result"]) == ("real", "fail")
    assert states["backend"] == "fail" and states["env_lock"] == "pass"
    assert states["cpu_placement"] == "pass" and "round_trip" not in states
    stub = types.ModuleType("stub_nq_backend")
    seen: list[tuple[str, str]] = []

    def selfcheck(host: str, *, device: str) -> list[dict[str, str]]:
        seen.append((host, device))
        return [{"name": "ctranslate2", "state": "pass", "detail": "4.9.2 (stub)"}]

    stub.selfcheck = selfcheck                                  # type: ignore[attr-defined]
    monkeypatch.setattr(NQ, "import_adapter", lambda: stub)
    report = NQ.run_selfcheck(args, log=lambda m: None, environ=CPU_ENV)
    assert report["result"] == "pass", report
    assert seen == [("nq", "cpu")]
    assert [c["name"] for c in report["checks"]][:5] == [
        "python", "worker_modules", "cpu_placement", "ctranslate2", "env_lock"]


# ---------------------------------------------------------------------------
# The real backend (§8.3 step 8), built from a stub module
# ---------------------------------------------------------------------------

class StubAsr(NQ.AsrAdapter):
    def precision(self, model: Any) -> str:
        return "int8"

    def judge(self, model: Any) -> dict[str, Any]:
        return {**fake_asr.judge_dict(model.model_key), "runtime": "stub"}


def test_the_real_backend_is_built_from_its_module(home: Path,
                                                   monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[dict[str, Any]] = []
    stub = types.ModuleType("stub_nq_backend")

    def create_adapter(host: str, **kwargs: Any) -> Any:
        calls.append({"host": host, **kwargs})
        adapter = StubAsr()
        adapter.models_root = kwargs["models_root"]
        return adapter

    stub.create_adapter = create_adapter                        # type: ignore[attr-defined]
    monkeypatch.setattr(NQ, "import_adapter", lambda: stub)
    args = NQ.Args(home=str(home), device="cpu")
    host = NQ.build_host(args, environ={backends.MODELS_ENV: str(home / "models")},
                         log=lambda m: None)
    assert isinstance(host.adapter, StubAsr) and host.fake is False and host.gpu is False
    assert calls[0]["host"] == "nq" and calls[0]["device"] == "cpu"
    assert calls[0]["app_home"] == home and calls[0]["models_root"] == home / "models"
    ready = NQ.build_ready(args, host, lease_held=False, environ=CPU_ENV)
    assert ready["fake"] is False and ready["device"] == "cpu" and ready["cuda_initialized"] is False
    assert [m["installed"] for m in ready["models"]] == [False, False]   # no snapshot on disk
    assert ready["judges"][V3]["runtime"] == "stub"
    # A module that returns something else, and no module at all.
    stub.create_adapter = lambda host, **kwargs: object()      # type: ignore[attr-defined]
    with pytest.raises(P.StartupError) as info:
        NQ.build_host(args, environ={}, log=lambda m: None)
    assert info.value.reason == "backend_missing"

    def missing() -> Any:
        raise backends.AdapterMissing("no module voxpop_engine.backends.faster_whisper")

    monkeypatch.setattr(NQ, "import_adapter", missing)
    with pytest.raises(P.StartupError) as info:
        NQ.build_host(args, environ={}, log=lambda m: None)
    assert info.value.reason == "backend_missing"


IMPORT_CHECK = r'''
import json, sys
import voxpop_engine.nq_worker
print(json.dumps(sorted(m for m in sys.modules
                        if m.split(".")[0] in ("torch", "faster_whisper", "ctranslate2", "av")
                        or m in ("voxpop_engine.fake_asr", "voxpop_engine.backends.faster_whisper"))))
'''


def test_importing_the_worker_imports_no_model_library_and_not_the_fake_judge() -> None:
    proc = subprocess.run([sys.executable, "-c", IMPORT_CHECK], cwd=ENGINE_DIR,
                          capture_output=True, text=True, timeout=60)
    assert proc.returncode == 0, proc.stderr
    assert json.loads(proc.stdout) == []
    assert "nq_worker.py" in P.WORKER_MODULES                  # §8.15: in code_sha256
