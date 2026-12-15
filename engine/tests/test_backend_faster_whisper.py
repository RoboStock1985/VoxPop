"""The faster-whisper adapter, the NQ judge (SPEC §16.2, §16.3, §16.4, §14.9; §8.7.1, §8.7.5,
§8.9.2, §8.12.3, §9.7.2), against stub ``faster_whisper`` and ``ctranslate2`` modules.

Nothing here loads a model, opens a GPU or runs ``nvidia-smi``. The stub modules are served by a
meta-path finder that records each import, and they record every call. The GPU's name and memory
come from a stub ``smi``; an autouse guard refuses the real one. The acceptance (§16.2):

- the module imports neither library at module level; building the adapter and answering
  ``ready`` import nothing; the imports happen inside the first ``load``;
- each placement's construction, the warm-up (§8.7.1), then each transcription:
  ``set_random_seed(0)``, then ``transcribe(<take>, <every argument explicit>)``, then the whole
  generator consumed. All exactly as listed and in that order;
- raw word rows, the segments, ``info.duration`` and ``info.duration_after_vad``; the host's
  result document and gate v0 accept them;
- the judge's 15 fields at ``ready``, in each placement (§16.3);
- §14.9's missing-file error, no fallback, cancels, the version pins and the self-check;
- a real-mode CPU worker (``nq_worker`` without ``--fake``), built from this module, judging a
  take through stub packages on its ``PYTHONPATH``: no model, no lease, no GPU.
"""
from __future__ import annotations

import copy
import dataclasses
import importlib.abc
import importlib.util
import json
import math
import os
import subprocess
import sys
import types
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pytest
import soundfile as sf

from voxpop_engine import backends, gpu_worker, nq, registry
from voxpop_engine import nq_worker as NQ
from voxpop_engine import protocol as P
from voxpop_engine.backends import faster_whisper as FW
from voxpop_engine.ids import canonical_json

from test_gpu_worker_fake import (  # noqa: F401  (fixtures are re-used by name)
    ENGINE_DIR, Host, _real_lease_guard, home, hosts)

V3, TURBO = "faster-whisper-large-v3", "faster-whisper-large-v3-turbo"
TEXT = "It was a bright cold day in April. The clocks were striking thirteen."
AUDIO = "/takes/t_3f9a0c2b7d14e865.flac"         # handed to the stub, never opened
STUB_NAMES = ("faster_whisper", "ctranslate2")
CPU_ENV = {"CUDA_VISIBLE_DEVICES": ""}
GPU_NAME = "NVIDIA GeForce RTX 5090"
VERSIONS = {"faster-whisper": "1.2.1", "ctranslate2": "4.9.2", "onnxruntime": "1.23.2",
            "av": "15.1.0", "nvidia-cublas-cu12": "12.8.4.1", "nvidia-cudnn-cu12": "9.10.2.21"}

# §16.2's construction table, row by row.
CPU_CONSTRUCT = {"device": "cpu", "compute_type": "int8", "cpu_threads": 8, "num_workers": 1,
                 "local_files_only": True}
GPU_CONSTRUCT = {"device": "cuda", "device_index": 0, "compute_type": "float16", "num_workers": 1,
                 "local_files_only": True}

#: faster-whisper 1.2.1's ``WhisperModel.transcribe`` defaults, every argument but ``audio``,
#: read from its source (``faster_whisper/transcribe.py``, version 1.2.1) on 2026-12-09.
FW121_DEFAULTS: dict[str, Any] = {
    "language": None, "task": "transcribe", "log_progress": False, "beam_size": 5, "best_of": 5,
    "patience": 1, "length_penalty": 1, "repetition_penalty": 1, "no_repeat_ngram_size": 0,
    "temperature": [0.0, 0.2, 0.4, 0.6, 0.8, 1.0], "compression_ratio_threshold": 2.4,
    "log_prob_threshold": -1.0, "no_speech_threshold": 0.6, "condition_on_previous_text": True,
    "prompt_reset_on_temperature": 0.5, "initial_prompt": None, "prefix": None,
    "suppress_blank": True, "suppress_tokens": [-1], "without_timestamps": False,
    "max_initial_timestamp": 1.0, "word_timestamps": False,
    "prepend_punctuations": "\"'\u201c\u00bf([{-",
    "append_punctuations": "\"'.\u3002,\uff0c!\uff01?\uff1f:\uff1a\u201d)]}\u3001",
    "multilingual": False, "vad_filter": False, "vad_parameters": None, "max_new_tokens": None,
    "chunk_length": None, "clip_timestamps": "0", "hallucination_silence_threshold": None,
    "hotwords": None, "language_detection_threshold": 0.5, "language_detection_segments": 1}
#: Its ``VadOptions`` defaults (``faster_whisper/vad.py``, 1.2.1).
FW121_VAD_DEFAULTS = {"threshold": 0.5, "neg_threshold": None, "min_speech_duration_ms": 0,
                      "max_speech_duration_s": math.inf, "min_silence_duration_ms": 2000,
                      "speech_pad_ms": 400}

# §16.2's transcribe table, row by row, as the call passes it (the VAD's null duration is inf).
SPEC_TRANSCRIBE: dict[str, Any] = {
    "language": "en", "task": "transcribe",
    "beam_size": 5, "best_of": 5, "patience": 1.0, "length_penalty": 1.0,
    "repetition_penalty": 1.0, "no_repeat_ngram_size": 0,
    "temperature": [0.0, 0.2, 0.4, 0.6, 0.8, 1.0],
    "compression_ratio_threshold": 2.4, "log_prob_threshold": -1.0, "no_speech_threshold": 0.6,
    "condition_on_previous_text": False,
    "prompt_reset_on_temperature": 0.5, "initial_prompt": None, "prefix": None,
    "suppress_blank": True, "suppress_tokens": [-1],
    "without_timestamps": False, "max_initial_timestamp": 1.0,
    "word_timestamps": True,
    "prepend_punctuations": FW121_DEFAULTS["prepend_punctuations"],
    "append_punctuations": FW121_DEFAULTS["append_punctuations"],
    "multilingual": False,
    "vad_filter": True,
    "vad_parameters": {"threshold": 0.5, "neg_threshold": None, "min_speech_duration_ms": 0,
                       "max_speech_duration_s": math.inf, "min_silence_duration_ms": 2000,
                       "speech_pad_ms": 400},
    "chunk_length": None, "clip_timestamps": "0", "hallucination_silence_threshold": None,
    "hotwords": None,
}
# The four 1.2.1 arguments §16.2's table omits, passed explicitly at their defaults (errata).
ERRATA_TRANSCRIBE = {"log_progress": False, "max_new_tokens": None,
                     "language_detection_threshold": 0.5, "language_detection_segments": 1}
CALL = {**SPEC_TRANSCRIBE, **ERRATA_TRANSCRIBE}
WARMUP = {**CALL, "vad_filter": False}
SETTINGS_JSON = copy.deepcopy(CALL)
SETTINGS_JSON["vad_parameters"]["max_speech_duration_s"] = None
SILENCE = ("silence", "float32", 16000, 0.0)


# ---------------------------------------------------------------------------
# Stub libraries
# ---------------------------------------------------------------------------

@dataclass
class Word:                     # faster_whisper.transcribe.Word (1.2.1)
    start: float
    end: float
    word: str
    probability: float


@dataclass
class Segment:                  # faster_whisper.transcribe.Segment (1.2.1)
    id: int
    seek: int
    start: float
    end: float
    text: str
    tokens: list[int]
    avg_logprob: float
    compression_ratio: float
    no_speech_prob: float
    words: list[Word] | None
    temperature: float | None


@dataclass
class Info:                     # faster_whisper.transcribe.TranscriptionInfo's fields used here
    language: str
    language_probability: float
    duration: float
    duration_after_vad: float


def take_segments(text: str = TEXT) -> list[Segment]:
    """faster-whisper's segments for ``text``: two sentences whose words keep their leading
    space (numpy probabilities, as the alignment gives them), a word that is only a space, and a
    last segment with no words."""
    words = text.split()
    rows = [Word(round(0.15 + 0.3 * i, 3), round(0.4 + 0.3 * i, 3), " " + w,
                 np.float64(0.9 + i / 200)) for i, w in enumerate(words)]
    first, second = rows[:8], rows[8:]
    second.insert(2, Word(3.0, 3.0, " ", 0.5))
    return [
        Segment(1, 0, 0.0, first[-1].end, " " + " ".join(words[:8]), [50364, 1], -0.21, 1.18,
                0.01, first, 0.0),
        Segment(2, 0, second[0].start, rows[-1].end, " " + " ".join(words[8:]), [50364, 2],
                -0.25, 1.1, 0.02, second, 0.0),
        Segment(3, 3000, 4.0, 4.4, "", [], -0.9, 0.0, 0.4, [], 0.2),
    ]


class StubLibs:
    """Stub ``faster_whisper`` 1.2.1 and ``ctranslate2`` 4.9.2. ``calls`` records each import
    (through :class:`StubFinder`), each construction, seed and ``transcribe`` call, each segment
    yielded, and whether each generator was exhausted or closed."""

    def __init__(self) -> None:
        self.calls: list[tuple[Any, ...]] = []
        self.segments = take_segments()
        self.duration, self.speech_s = 4.48, 3.9
        self.construct_error: BaseException | None = None
        self.warmup_error: BaseException | None = None       # raised while decoding, lazily
        self.transcribe_error: BaseException | None = None   # raised after the first segment
        self.cpu_types: Any = {"float32", "int8", "int8_float32"}
        self.broken: set[str] = set()                        # imports that fail
        self.modules = self._build()

    def _build(self) -> dict[str, types.ModuleType]:
        libs = self
        fw = types.ModuleType("faster_whisper")
        fw.__version__ = "1.2.1"            # type: ignore[attr-defined]
        ct2 = types.ModuleType("ctranslate2")
        ct2.__version__ = "4.9.2"           # type: ignore[attr-defined]

        class WhisperModel:
            def __init__(self, model_size_or_path: str, **kwargs: Any) -> None:
                libs.calls.append(("WhisperModel", (model_size_or_path,), dict(kwargs)))
                if libs.construct_error is not None:
                    raise libs.construct_error

            def transcribe(self, audio: Any, **kwargs: Any) -> tuple[Iterator[Segment], Info]:
                warm = isinstance(audio, np.ndarray)
                tag = (("silence", str(audio.dtype), int(audio.shape[0]),
                        float(np.abs(audio).max())) if warm else audio)
                libs.calls.append(("transcribe", tag, copy.deepcopy(kwargs)))
                if warm:
                    segments = [Segment(0, 0, 0.0, 1.0, "", [], -1.0, 0.0, 0.95, [], 0.0)]
                    return libs._generate(tag, segments, libs.warmup_error, 0), Info(
                        "en", 1.0, 1.0, 0.0)
                return (libs._generate(tag, list(libs.segments), libs.transcribe_error, 1),
                        Info("en", 1.0, libs.duration, libs.speech_s))

        def set_random_seed(seed: int) -> None:
            libs.calls.append(("set_random_seed", seed))

        def get_supported_compute_types(device: str) -> Any:
            libs.calls.append(("get_supported_compute_types", device))
            if isinstance(libs.cpu_types, BaseException):
                raise libs.cpu_types
            return set(libs.cpu_types)

        def get_cuda_device_count() -> int:
            libs.calls.append(("get_cuda_device_count",))
            return 1

        fw.WhisperModel = WhisperModel                          # type: ignore[attr-defined]
        ct2.set_random_seed = set_random_seed                   # type: ignore[attr-defined]
        ct2.get_supported_compute_types = get_supported_compute_types   # type: ignore[attr-defined]
        ct2.get_cuda_device_count = get_cuda_device_count       # type: ignore[attr-defined]
        return {"faster_whisper": fw, "ctranslate2": ct2}

    def _generate(self, tag: Any, segments: list[Segment], error: BaseException | None,
                  fail_after: int) -> Iterator[Segment]:
        try:
            for i, segment in enumerate(segments):
                if error is not None and i == fail_after:
                    raise error
                self.calls.append(("segment", tag, segment.id))
                yield segment
            if error is not None:
                raise error
        except GeneratorExit:
            self.calls.append(("closed", tag))
            raise
        self.calls.append(("exhausted", tag))


class StubFinder(importlib.abc.MetaPathFinder, importlib.abc.Loader):
    """Serves the stub modules on import, recording each import in the stubs' ``calls``."""

    def __init__(self, libs: StubLibs) -> None:
        self.libs = libs

    def find_spec(self, fullname: str, path: Any = None, target: Any = None) -> Any:
        if fullname in self.libs.broken:
            raise ModuleNotFoundError(f"No module named {fullname!r}", name=fullname)
        if fullname in self.libs.modules:
            return importlib.util.spec_from_loader(fullname, self)
        return None

    def create_module(self, spec: Any) -> types.ModuleType:
        self.libs.calls.append(("import", spec.name))
        return self.libs.modules[spec.name]

    def exec_module(self, module: types.ModuleType) -> None:
        pass


@pytest.fixture
def libs(monkeypatch: pytest.MonkeyPatch) -> Iterator[StubLibs]:
    stubs = StubLibs()
    for name in STUB_NAMES:
        monkeypatch.delitem(sys.modules, name, raising=False)
    monkeypatch.setattr(sys, "meta_path", [StubFinder(stubs), *sys.meta_path])
    try:
        yield stubs
    finally:
        for name in STUB_NAMES:
            if sys.modules.get(name) is stubs.modules[name]:
                del sys.modules[name]


@pytest.fixture(autouse=True)
def _no_nvidia_smi(monkeypatch: pytest.MonkeyPatch) -> None:
    """These tests never run the real ``nvidia-smi``."""
    def refuse(args: Sequence[str], **kwargs: Any) -> str:
        raise AssertionError(f"a test ran nvidia-smi {list(args)}")
    monkeypatch.setattr(FW, "run_nvidia_smi", refuse)


class Smi:
    """A stub ``nvidia-smi``: the GPU's name, and each memory reading in turn (MiB)."""
    NAME = ("--query-gpu=name", "--format=csv,noheader", "-i", "0")
    USED = ("--query-gpu=memory.used", "--format=csv,noheader,nounits", "-i", "0")

    def __init__(self, *used: float | BaseException,
                 name: str | BaseException = GPU_NAME + "\n") -> None:
        self.used = list(used)
        self.name = name
        self.calls: list[tuple[str, ...]] = []

    def __call__(self, args: Sequence[str]) -> str:
        args = tuple(args)
        self.calls.append(args)
        if args == self.NAME:
            value: Any = self.name
        elif args == self.USED:
            value = self.used.pop(0)
        else:
            raise AssertionError(f"unexpected nvidia-smi {args}")
        if isinstance(value, BaseException):
            raise value
        return value if isinstance(value, str) else f"{value}\n"


class Ctx:
    """The adapter's view of a command: ``req_id``, ``step`` (``cancel_at``: the step number
    that raises ``CommandCancelled``) and ``progress``."""

    def __init__(self, req_id: str = "w_7a2e91c04b6d3f58:1", cancel_at: int | None = None) -> None:
        self.req_id = req_id
        self.cancel_at = cancel_at
        self.steps = 0
        self.fracs: list[float] = []

    def step(self) -> None:
        self.steps += 1
        if self.cancel_at is not None and self.steps >= self.cancel_at:
            raise P.CommandCancelled("section")

    def progress(self, frac: float, phase: str | None = None) -> None:
        self.fracs.append(frac)


@pytest.fixture
def models(vp_root: Path) -> Path:
    return vp_root / "models"


def snapshot(models: Path, key: str = V3, *, skip: Sequence[str] = ()) -> Path:
    """The pinned snapshot folder of ``key`` (§14.9) with stand-in files."""
    folder = backends.snapshot_dir(registry.get_model(key), models)
    assert folder is not None
    folder.mkdir(parents=True, exist_ok=True)
    for name in FW.SNAPSHOT_FILES:
        if name not in skip:
            (folder / name).write_bytes(b"{}" if name.endswith(".json") else b"\0" * 16)
    return folder


def cpu_adapter(models: Path | None, **kwargs: Any) -> FW.FasterWhisperAdapter:
    kwargs.setdefault("versions", VERSIONS.get)
    return FW.create_adapter("nq", app_home="/nonexistent-home", models_root=models,
                             device="cpu", **kwargs)


def gpu_adapter(models: Path | None, smi: Smi, **kwargs: Any) -> FW.FasterWhisperAdapter:
    kwargs.setdefault("versions", VERSIONS.get)
    return FW.create_adapter("nq", app_home="/nonexistent-home", models_root=models,
                             device="cuda", smi=smi, **kwargs)


def job(audio: str = AUDIO, language: str = "en") -> NQ.TranscribeJob:
    return NQ.TranscribeJob(audio=audio, language=language)


def judging(audio: str, ids: Sequence[int] = (1, 2, 3)) -> list[tuple[Any, ...]]:
    """One judging call, exactly: the seed, transcribe with every argument, the whole generator."""
    return [("set_random_seed", 0), ("transcribe", audio, CALL),
            *[("segment", audio, i) for i in ids], ("exhausted", audio)]


def loading(folder: Path, construct: dict[str, Any]) -> list[tuple[Any, ...]]:
    """One construction, then the warm-up: the seed, 1 s of silence, VAD off, consumed."""
    return [("WhisperModel", (str(folder),), construct),
            ("set_random_seed", 0), ("transcribe", SILENCE, WARMUP), ("segment", SILENCE, 0),
            ("exhausted", SILENCE)]


IMPORTS = [("import", "faster_whisper"), ("import", "ctranslate2")]


# ---------------------------------------------------------------------------
# Imports (§8.15, §16.3: imports only inside load)
# ---------------------------------------------------------------------------

IMPORT_CHECK = r'''
import json, sys
from voxpop_engine import registry
from voxpop_engine.backends import faster_whisper as FW
adapter = FW.create_adapter("nq", app_home="/nonexistent", models_root=None, device="cpu")
for model in registry.host_models("nq"):
    adapter.judge(model)
    adapter.installed(model)
    adapter.precision(model)
adapter.ready_fields()
heavy = ("faster_whisper", "ctranslate2", "av", "onnxruntime", "tokenizers", "huggingface_hub",
         "torch")
print(json.dumps(sorted(m for m in sys.modules if m.split(".")[0] in heavy)))
'''


def test_the_module_imports_neither_library_at_module_level() -> None:
    names = gpu_worker.module_level_imports(Path(FW.__file__).read_text(encoding="utf-8"))
    assert not names & {"faster_whisper", "ctranslate2", "av", "onnxruntime", "torch"}
    assert names <= set(sys.stdlib_module_names) | gpu_worker.MODULE_LEVEL_ALLOWED
    assert not [p for p in gpu_worker.worker_module_problems() if "faster_whisper" in p]
    assert "backends/faster_whisper.py" in [rel for rel, _ in P.worker_module_files()]
    proc = subprocess.run([sys.executable, "-c", IMPORT_CHECK], cwd=ENGINE_DIR,
                          capture_output=True, text=True, timeout=60)
    assert proc.returncode == 0, proc.stderr
    assert json.loads(proc.stdout) == []


def test_building_the_adapter_and_answering_ready_import_nothing(libs: StubLibs,
                                                                 models: Path) -> None:
    snapshot(models)
    cpu = cpu_adapter(models)
    gpu = gpu_adapter(models, Smi())
    for adapter in (cpu, gpu):
        for model in registry.host_models("nq"):
            adapter.judge(model)
            adapter.precision(model)
        assert adapter.ready_fields() == {"torch": None, "cuda_available": None,
                                          "cuda_initialized": False}
    assert [cpu.installed(m) for m in registry.host_models("nq")] == [True, False]
    assert libs.calls == []
    assert not set(STUB_NAMES) & set(sys.modules)
    cpu.load(registry.get_model(V3), Ctx(), ())
    assert libs.calls[:2] == IMPORTS


def test_the_worker_builds_this_adapter_at_step_8_and_ready_reports_its_judges(
        libs: StubLibs, home: Path, models: Path) -> None:
    snapshot(models)
    args = NQ.Args(home=str(home), device="cpu")
    host = NQ.build_host(args, environ={backends.MODELS_ENV: str(models)}, log=lambda m: None)
    assert isinstance(host.adapter, FW.FasterWhisperAdapter)
    assert host.adapter.models_root == models and host.adapter.placement.key == "cpu_int8"
    ready = NQ.build_ready(args, host, lease_held=False, environ=CPU_ENV)
    assert ready["fake"] is False and ready["cuda_initialized"] is False
    assert {m["model_key"]: m["installed"] for m in ready["models"]} == {V3: True, TURBO: False}
    for key in (V3, TURBO):
        assert ready["judges"][key] == host.adapter.judge(registry.get_model(key))
        nq.judge_from_report(ready["judges"][key])          # the engine can mint its id
    assert libs.calls == []


# ---------------------------------------------------------------------------
# §16.2's calls, exactly and in order
# ---------------------------------------------------------------------------

def test_the_cpu_judge_makes_exactly_16_2s_calls_in_order(libs: StubLibs, models: Path) -> None:
    folder = snapshot(models)
    adapter = cpu_adapter(models)
    model = registry.get_model(V3)
    loaded = adapter.load(model, Ctx(), ())
    adapter.transcribe(model, job(), Ctx(), ())
    assert libs.calls == [*IMPORTS, *loading(folder, CPU_CONSTRUCT), *judging(AUDIO)]
    assert loaded.vram_model_mb is None and loaded.warmup_s >= 0
    # The next take: the seed again, immediately before transcribe; nothing rebuilt or imported.
    libs.calls.clear()
    adapter.transcribe(model, job("/takes/t_2.flac"), Ctx(), ())
    assert libs.calls == judging("/takes/t_2.flac")


def test_the_gpu_judge_makes_exactly_16_2s_calls_in_order(libs: StubLibs, models: Path) -> None:
    folder = snapshot(models)
    smi = Smi(1000.0, 4200.0)
    adapter = gpu_adapter(models, smi)
    model = registry.get_model(V3)
    assert not adapter.has_cuda_context()
    loaded = adapter.load(model, Ctx(), ())
    adapter.transcribe(model, job(), Ctx(), ())
    assert libs.calls == [*IMPORTS, *loading(folder, GPU_CONSTRUCT), *judging(AUDIO)]
    assert "cpu_threads" not in libs.calls[2][2]
    # The name once at start (for ready's judge), memory around the load; none per take, so a
    # take's transcribe_s is the judge's own time.
    assert smi.calls == [Smi.NAME, Smi.USED, Smi.USED]
    assert loaded.vram_model_mb == 3200.0 and adapter.reserved_mb() == 3200.0
    assert adapter.has_cuda_context()


def test_every_transcribe_argument_is_explicit_and_the_rest_are_the_librarys_defaults() -> None:
    kwargs = FW.transcribe_kwargs()
    assert kwargs == CALL
    assert set(kwargs) == set(FW121_DEFAULTS)           # every argument of 1.2.1 but audio
    changed = sorted(k for k in kwargs if kwargs[k] != FW121_DEFAULTS[k])
    assert changed == ["condition_on_previous_text", "language", "vad_filter", "vad_parameters",
                       "word_timestamps"]               # the four in bold, and language
    assert kwargs["vad_parameters"] == FW121_VAD_DEFAULTS
    assert FW.warmup_kwargs() == WARMUP
    kwargs["temperature"].append(9.9)                    # each call gets fresh lists
    kwargs["vad_parameters"]["threshold"] = 0.1
    assert FW.transcribe_kwargs() == CALL
    assert FW.judge_settings() == {**SETTINGS_JSON, "random_seed": 0}
    canonical_json(FW.judge_settings())                  # plain JSON: null, never inf


# ---------------------------------------------------------------------------
# What a transcription returns (§16.2, §8.9.2)
# ---------------------------------------------------------------------------

def test_the_result_is_the_raw_word_rows_the_segments_the_duration_and_the_vad(
        libs: StubLibs, models: Path) -> None:
    snapshot(models)
    adapter = cpu_adapter(models)
    model = registry.get_model(V3)
    adapter.load(model, Ctx(), ())
    ctx = Ctx()
    out = adapter.transcribe(model, job(), ctx, ())
    raw = [w for s in libs.segments for w in s.words or ()]
    assert out.words == [{"word": w.word, "start_s": w.start, "end_s": w.end,
                          "probability": w.probability} for w in raw]
    assert out.words[0]["word"] == " It" and type(out.words[0]["probability"]) is np.float64
    assert {"word": " ", "start_s": 3.0, "end_s": 3.0, "probability": 0.5} in out.words
    assert out.segments == [
        {"start_s": s.start, "end_s": s.end, "text": s.text.strip(), "avg_logprob": s.avg_logprob,
         "no_speech_prob": s.no_speech_prob, "compression_ratio": s.compression_ratio,
         "temperature": s.temperature} for s in libs.segments]
    assert out.segments[0]["text"] == "It was a bright cold day in April."
    assert out.duration == 4.48 and out.vad == {"speech_s": 3.9, "intervals": None}
    assert out.judge == adapter.judge(model) and out.vram_peak_mb is None and out.notes == []
    # A cancel check before the call and after each segment; progress after each, then 1.0.
    assert ctx.steps == 1 + len(libs.segments)
    assert ctx.fracs == sorted(ctx.fracs) and len(ctx.fracs) == 4 and ctx.fracs[-1] == 1.0
    assert ctx.fracs[0] == pytest.approx(2.5 / 4.48)


def test_the_host_writes_the_result_and_gate_v0_passes_it(libs: StubLibs, models: Path) -> None:
    snapshot(models)
    adapter = cpu_adapter(models)
    model = registry.get_model(V3)
    adapter.load(model, Ctx(), ())
    out = adapter.transcribe(model, job(), Ctx(), ())
    doc = NQ.result_document(req_id="w_7a2e91c04b6d3f58:1", model_key=V3, language="en",
                             transcript=out)
    data = NQ.encode_result(doc)
    written = json.loads(data)
    assert written == doc and written["text"] == TEXT
    assert [w["word"] for w in written["words"]] == TEXT.split()   # trimmed; the space dropped
    assert written["words"][0] == {"word": "It", "start_s": 0.15, "end_s": 0.4, "probability": 0.9}
    verdict = nq.gate_v0_result(TEXT, written)
    assert verdict.state == "pass", verdict.reasons
    assert verdict.figures["vad_speech_s"] == 3.9
    assert nq.judge_from_report(written["judge"]) == nq.judge_record(adapter.judge(model))


def test_a_take_with_nothing_heard_is_a_success_with_no_words(libs: StubLibs,
                                                              models: Path) -> None:
    snapshot(models)
    adapter = cpu_adapter(models)
    model = registry.get_model(V3)
    adapter.load(model, Ctx(), ())
    libs.segments, libs.speech_s = [], 0.0
    out = adapter.transcribe(model, job(), Ctx(), ())
    assert (out.words, out.segments, out.vad["speech_s"]) == ([], [], 0.0)
    doc = NQ.result_document(req_id="w_1:1", model_key=V3, language="en", transcript=out)
    assert doc["text"] == "" and "nothing_heard" in nq.gate_v0_result(TEXT, doc).codes


# ---------------------------------------------------------------------------
# The judge (§16.3)
# ---------------------------------------------------------------------------

def judge_of(model: str, *, device: str, compute: str, threads: int | None, gpu: str | None,
             cublas: str | None, cudnn: str | None) -> dict[str, Any]:
    return {"asr": "faster-whisper", "asr_version": "1.2.1", "ctranslate2_version": "4.9.2",
            "model_key": model, "model_rev": registry.get_model(model).model_rev,
            "device": device, "compute_type": compute, "cpu_threads": threads, "gpu_name": gpu,
            "cublas_version": cublas, "cudnn_version": cudnn, "onnxruntime_version": "1.23.2",
            "av_version": "15.1.0", "settings": {**SETTINGS_JSON, "random_seed": 0},
            "input": "take_file"}


def test_the_judge_reports_16_3s_fields_in_each_placement(models: Path) -> None:
    cpu, gpu = cpu_adapter(models), gpu_adapter(models, Smi())
    v3, turbo = registry.get_model(V3), registry.get_model(TURBO)
    assert cpu.judge(v3) == judge_of(V3, device="cpu", compute="int8", threads=8, gpu=None,
                                     cublas=None, cudnn=None)
    assert gpu.judge(v3) == judge_of(V3, device="cuda", compute="float16", threads=None,
                                     gpu=GPU_NAME, cublas="12.8.4.1", cudnn="9.10.2.21")
    assert cpu.judge(turbo)["model_rev"] == "0a363e9161cbc7ed1431c9597a8ceaf0c4f78fcf"
    assert set(cpu.judge(v3)) == set(nq.JUDGE_FIELDS)
    for adapter in (cpu, gpu):
        assert nq.judge_record(adapter.judge(v3)) == json.loads(canonical_json(adapter.judge(v3)))
    ids = {nq.judge_id(a.judge(m)) for a in (cpu, gpu) for m in (v3, turbo)}
    assert len(ids) == 4 and nq.judge_id(nq.fake_judge(V3)) not in ids
    judge = cpu.judge(v3)
    judge["settings"]["temperature"].append(9.9)        # a fresh copy each time
    assert cpu.judge(v3) == judge_of(V3, device="cpu", compute="int8", threads=8, gpu=None,
                                     cublas=None, cudnn=None)
    # Telemetry names (§8.9.3) beside the judge's.
    assert (cpu.device, cpu.precision(v3), cpu.vram_method) == ("cpu", "int8", "none")
    assert (gpu.device, gpu.precision(v3), gpu.vram_method) == ("cuda:0", "fp16", "device_delta")


def test_the_judges_versions_come_from_installed_metadata(models: Path) -> None:
    seen: list[str] = []

    def versions(name: str) -> str | None:
        seen.append(name)
        return {"onnxruntime-gpu": "1.22.0", "nvidia-cublas-cu12": "12.8.4.1"}.get(name)

    cpu = cpu_adapter(models, versions=versions)
    judge = cpu.judge(registry.get_model(V3))
    assert (judge["asr_version"], judge["ctranslate2_version"], judge["av_version"]) == (None,) * 3
    assert judge["onnxruntime_version"] == "1.22.0"      # the GPU build of onnxruntime counts
    assert judge["cublas_version"] is None               # a CPU judge names no GPU library
    assert "nvidia-cublas-cu12" not in seen
    assert FW.installed_version("no-such-distribution-voxpop") is None
    assert FW.installed_version("numpy") == np.__version__


def test_the_gpu_judge_needs_the_gpus_name(home: Path, models: Path) -> None:
    with pytest.raises(RuntimeError, match="GPU's name.*nvidia-smi exited 9"):
        gpu_adapter(models, Smi(name=RuntimeError("nvidia-smi exited 9")))
    with pytest.raises(RuntimeError, match="reported none"):
        gpu_adapter(models, Smi(name="\n"))
    # Through the worker's step 8 (the guard refuses the real nvidia-smi): start-up fails.
    with pytest.raises(P.StartupError) as info:
        NQ.build_host(NQ.Args(home=str(home), device="cuda"),
                      environ={backends.MODELS_ENV: str(models)}, log=lambda m: None)
    assert info.value.reason == "backend" and "GPU's name" in str(info.value)


# ---------------------------------------------------------------------------
# §14.9: the snapshot, offline
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("missing", ["models_root", "folder", *FW.SNAPSHOT_FILES])
def test_a_missing_snapshot_or_file_fails_the_load_naming_it_and_the_fix(
        libs: StubLibs, models: Path, missing: str) -> None:
    root: Path | None = None if missing == "models_root" else models
    if missing in FW.SNAPSHOT_FILES:
        snapshot(models, skip=[missing])
    adapter = cpu_adapter(root)
    with pytest.raises(P.HostError) as info:
        adapter.load(registry.get_model(V3), Ctx(), ())
    err = info.value
    assert err.code == "load" and not err.fatal
    assert err.message.endswith("In WSL run: setup/download-models.sh --only "
                                "faster-whisper-large-v3")
    assert err.details is not None
    if missing in FW.SNAPSHOT_FILES:
        assert f"is missing {missing} (" in err.message
        assert err.details["missing"].endswith(f"/snapshots/{registry.get_model(V3).model_rev}/"
                                               f"{missing}")
    elif missing == "folder":
        assert "is not installed" in err.message and "models--Systran--faster-whisper-large-v3" \
            in err.details["missing"]
    else:
        assert "VOXPOP_MODELS is not set" in err.message
    assert libs.calls == [] and adapter.models == {}    # nothing imported, nothing built


def test_the_turbo_models_error_names_its_own_download(libs: StubLibs, models: Path) -> None:
    with pytest.raises(P.HostError) as info:
        cpu_adapter(models).load(registry.get_model(TURBO), Ctx(), ())
    assert info.value.message.endswith("--only faster-whisper-large-v3-turbo")
    assert "models--mobiuslabsgmbh--faster-whisper-large-v3-turbo" in info.value.message


def test_snapshot_files_may_be_symlinks_into_the_shared_store(libs: StubLibs,
                                                              models: Path) -> None:
    folder = backends.snapshot_dir(registry.get_model(V3), models)
    assert folder is not None
    folder.mkdir(parents=True)
    blobs = models / "hf" / "hub" / "blobs"
    blobs.mkdir(parents=True)
    for i, name in enumerate(FW.SNAPSHOT_FILES):
        (blobs / f"{i:02x}").write_bytes(b"x")
        os.symlink(blobs / f"{i:02x}", folder / name)
    adapter = cpu_adapter(models)
    adapter.load(registry.get_model(V3), Ctx(), ())
    assert V3 in adapter.models
    os.unlink(blobs / "02")                              # model.bin's blob gone: a dangling link
    adapter.unload([V3])
    with pytest.raises(P.HostError, match="is missing model.bin"):
        adapter.load(registry.get_model(V3), Ctx(), ())


# ---------------------------------------------------------------------------
# No fallback (§16.2, PLAN §10 item 7) and §8.12.3's classes
# ---------------------------------------------------------------------------

def test_a_failed_load_raises_once_and_keeps_nothing(libs: StubLibs, models: Path) -> None:
    folder = snapshot(models)
    model = registry.get_model(V3)
    adapter = gpu_adapter(models, Smi(1000.0, 1000.0))
    # cuBLAS loads lazily: construction succeeds and the warm-up fails (the reason it exists).
    libs.warmup_error = RuntimeError("Library libcublas.so.12 is not found or cannot be loaded")
    with pytest.raises(RuntimeError, match="libcublas"):
        adapter.load(model, Ctx(), ())
    assert libs.calls == [*IMPORTS, ("WhisperModel", (str(folder),), GPU_CONSTRUCT),
                          ("set_random_seed", 0), ("transcribe", SILENCE, WARMUP)]
    assert adapter.models == {} and adapter.vram == {}
    # A failed construction: no second try on another device, precision or model.
    libs.calls.clear()
    libs.warmup_error = None
    libs.construct_error = RuntimeError("CUDA failed with error out of memory")
    with pytest.raises(RuntimeError, match="out of memory"):
        adapter.load(model, Ctx(), ())
    assert libs.calls == [("WhisperModel", (str(folder),), GPU_CONSTRUCT)]
    assert adapter.models == {}


def test_a_failed_transcription_raises_and_is_never_retried(libs: StubLibs,
                                                            models: Path) -> None:
    snapshot(models)
    adapter = cpu_adapter(models)
    model = registry.get_model(V3)
    adapter.load(model, Ctx(), ())
    libs.calls.clear()
    libs.transcribe_error = RuntimeError("decoding failed half way")
    with pytest.raises(RuntimeError, match="half way"):
        adapter.transcribe(model, job(), Ctx(), ())
    assert libs.calls == [("set_random_seed", 0), ("transcribe", AUDIO, CALL),
                          ("segment", AUDIO, 1)]        # no partial result, no second call
    assert V3 in adapter.models                          # the model stays loaded


@pytest.mark.parametrize("exc, code", [
    (RuntimeError("CUDA failed with error out of memory"), "oom"),
    (RuntimeError("cuBLAS failed with status CUBLAS_STATUS_ALLOC_FAILED"), "oom"),
    (MemoryError("std::bad_alloc"), "oom"),
    (RuntimeError("CUDA failed with error an illegal memory access was encountered"), "cuda"),
    (RuntimeError("cuDNN failed with status CUDNN_STATUS_EXECUTION_FAILED"), "cuda"),
    (RuntimeError("Library libcublas.so.12 is not found or cannot be loaded"), "load"),
])
def test_ctranslate2_failures_get_their_812_codes(exc: BaseException, code: str) -> None:
    adapter = FW.FasterWhisperAdapter(device="cpu", versions=VERSIONS.get)
    error = P.classify_exception(exc, default="load", oom=adapter.oom_markers)
    assert error.code == code and error.fatal is (code == "cuda")


# ---------------------------------------------------------------------------
# Cancels, the language, the warm-up flag, versions and memory
# ---------------------------------------------------------------------------

def test_a_cancel_between_segments_stops_the_call_and_closes_the_generator(
        libs: StubLibs, models: Path) -> None:
    snapshot(models)
    adapter = cpu_adapter(models)
    model = registry.get_model(V3)
    adapter.load(model, Ctx(), ())
    libs.calls.clear()
    with pytest.raises(P.CommandCancelled):
        adapter.transcribe(model, job(), Ctx(cancel_at=3), ())    # after the second segment
    assert libs.calls == [("set_random_seed", 0), ("transcribe", AUDIO, CALL),
                          ("segment", AUDIO, 1), ("segment", AUDIO, 2), ("closed", AUDIO)]
    libs.calls.clear()
    with pytest.raises(P.CommandCancelled):
        adapter.transcribe(model, job(), Ctx(cancel_at=1), ())    # before the call
    assert libs.calls == []


def test_a_cancelled_load_keeps_no_model(libs: StubLibs, models: Path) -> None:
    folder = snapshot(models)
    adapter = cpu_adapter(models)
    model = registry.get_model(V3)
    with pytest.raises(P.CommandCancelled):
        adapter.load(model, Ctx(cancel_at=1), ())        # before the imports
    assert libs.calls == []
    with pytest.raises(P.CommandCancelled):
        adapter.load(model, Ctx(cancel_at=2), ())        # imported, nothing built
    assert libs.calls == IMPORTS
    libs.calls.clear()
    with pytest.raises(P.CommandCancelled):
        adapter.load(model, Ctx(cancel_at=3), ())        # built, then cancelled: dropped
    assert libs.calls == [("WhisperModel", (str(folder),), CPU_CONSTRUCT)]
    assert adapter.models == {}
    libs.calls.clear()
    adapter.load(model, Ctx(), ())
    assert libs.calls == loading(folder, CPU_CONSTRUCT) and V3 in adapter.models


def test_only_english_is_judged_and_only_a_loaded_model(libs: StubLibs, models: Path) -> None:
    snapshot(models)
    adapter = cpu_adapter(models)
    model = registry.get_model(V3)
    with pytest.raises(P.HostError) as info:
        adapter.transcribe(model, job(), Ctx(), ())
    assert info.value.code == "not_loaded"
    adapter.load(model, Ctx(), ())
    libs.calls.clear()
    with pytest.raises(P.HostError) as info:
        adapter.transcribe(model, job(language="fr"), Ctx(), ())
    assert info.value.code == "bad_request" and info.value.details == {"field": "language"}
    assert libs.calls == []


def test_no_warm_up_when_the_registry_says_none(libs: StubLibs, models: Path) -> None:
    folder = snapshot(models)
    adapter = cpu_adapter(models)
    model = dataclasses.replace(registry.get_model(V3), warmup=False)
    assert adapter.load(model, Ctx(), ()).warmup_s == 0.0
    assert libs.calls == [*IMPORTS, ("WhisperModel", (str(folder),), CPU_CONSTRUCT)]


@pytest.mark.parametrize("module, version", [("faster_whisper", "1.2.0"),
                                             ("ctranslate2", "4.9.1")])
def test_a_library_that_isnt_the_pin_refuses_the_load(libs: StubLibs, models: Path,
                                                      module: str, version: str) -> None:
    snapshot(models)
    libs.modules[module].__version__ = version           # type: ignore[attr-defined]
    adapter = cpu_adapter(models)
    with pytest.raises(P.HostError) as info:
        adapter.load(registry.get_model(V3), Ctx(), ())
    assert info.value.code == "load" and f"{version} is installed" in info.value.message
    assert "exactly" in info.value.message and "setup/setup-engine.sh nq" in info.value.message
    assert libs.calls == IMPORTS                         # nothing built


def test_the_load_refuses_a_library_ready_didnt_report(libs: StubLibs, models: Path) -> None:
    snapshot(models)
    adapter = cpu_adapter(models, versions={"ctranslate2": "4.9.2"}.get)
    assert adapter.judge(registry.get_model(V3))["asr_version"] is None
    with pytest.raises(P.HostError) as info:
        adapter.load(registry.get_model(V3), Ctx(), ())
    assert info.value.code == "load" and "ready reported None" in info.value.message
    for name in STUB_NAMES:                              # imported above: forget them
        sys.modules.pop(name, None)
    libs.broken.add("ctranslate2")
    with pytest.raises(P.HostError) as info:
        cpu_adapter(models).load(registry.get_model(V3), Ctx(), ())
    assert info.value.code == "load" and "can't be imported" in info.value.message


def test_gpu_memory_is_each_loads_device_wide_delta(libs: StubLibs, models: Path) -> None:
    snapshot(models)
    snapshot(models, TURBO)
    v3, turbo = registry.get_model(V3), registry.get_model(TURBO)
    smi = Smi(1000.0, 4200.0, 4200.0, 6000.0)
    gpu = gpu_adapter(models, smi)
    assert gpu.load(v3, Ctx(), ()).vram_model_mb == 3200.0
    assert gpu.load(turbo, Ctx(), ()).vram_model_mb == 1800.0
    assert gpu.reserved_mb() == 5000.0
    gpu.unload([V3])
    assert gpu.reserved_mb() == 1800.0 and list(gpu.models) == [TURBO]
    before = len(smi.calls)
    out = gpu.transcribe(turbo, job(), Ctx(), ())
    assert len(smi.calls) == before and out.vram_peak_mb is None
    # A reading that fails: the load still succeeds, with no figure, and says why.
    logs: list[str] = []
    gpu.log = logs.append
    smi.used = [RuntimeError("nvidia-smi timed out"), 4100.0]
    assert gpu.load(v3, Ctx(), ()).vram_model_mb is None and gpu.reserved_mb() is None
    assert any("could not read the GPU's memory" in m for m in logs)


def test_the_cpu_placement_never_runs_nvidia_smi_and_holds_no_device(libs: StubLibs,
                                                                     models: Path) -> None:
    snapshot(models)
    smi = Smi()
    cpu = cpu_adapter(models, smi=smi)
    model = registry.get_model(V3)
    assert cpu.load(model, Ctx(), ()).vram_model_mb is None
    cpu.transcribe(model, job(), Ctx(), ())
    assert smi.calls == [] and cpu.reserved_mb() is None and not cpu.has_cuda_context()
    cpu.unload([V3, TURBO])
    assert cpu.models == {}


# ---------------------------------------------------------------------------
# The self-check (§9.7.2 item 2, §14.7's ctranslate2 row, §16.12's T1)
# ---------------------------------------------------------------------------

def states(checks: list[dict[str, str]]) -> dict[str, str]:
    return {c["name"]: c["state"] for c in checks}


def test_the_selfcheck_passes_on_the_pinned_libraries(libs: StubLibs) -> None:
    checks = FW.selfcheck("nq", device="cpu", versions=VERSIONS.get)
    assert states(checks) == {"imports": "pass", "faster_whisper": "pass", "ctranslate2": "pass",
                              "imports_no_cuda": "pass"}
    assert "onnxruntime 1.23.2, av 15.1.0" in checks[0]["detail"]
    # It imports what load imports, reads the CPU's compute types, and nothing else.
    assert libs.calls == [*IMPORTS, ("get_supported_compute_types", "cpu")]
    gpu = FW.selfcheck("nq", device="cuda", versions=VERSIONS.get)
    assert states(gpu)["gpu_libraries"] == "pass" and all(c["state"] == "pass" for c in gpu)
    assert ("get_cuda_device_count",) not in libs.calls
    missing = FW.selfcheck("nq", device="cuda", versions={"nvidia-cublas-cu12": "12.8"}.get)
    assert states(missing)["gpu_libraries"] == "fail"


@pytest.mark.parametrize("break_it, failing", [
    (lambda libs, mp: setattr(libs.modules["ctranslate2"], "__version__", "4.9.1"),
     "ctranslate2"),
    (lambda libs, mp: setattr(libs.modules["faster_whisper"], "__version__", "1.2.0"),
     "faster_whisper"),
    (lambda libs, mp: setattr(libs, "cpu_types", {"float32"}), "ctranslate2"),
    (lambda libs, mp: setattr(libs, "cpu_types", RuntimeError("no CPU backend")), "ctranslate2"),
    (lambda libs, mp: mp.setattr(gpu_worker, "libcuda_mapped", lambda: True), "imports_no_cuda"),
    (lambda libs, mp: mp.setattr(FW, "gpu_device_files_open", lambda: ["/dev/dxg"]),
     "imports_no_cuda"),
])
def test_the_selfcheck_fails_on_what_it_checks(libs: StubLibs, monkeypatch: pytest.MonkeyPatch,
                                               break_it: Any, failing: str) -> None:
    break_it(libs, monkeypatch)
    found = states(FW.selfcheck("nq", device="cpu", versions=VERSIONS.get))
    assert found[failing] == "fail"
    assert all(state == "pass" for name, state in found.items() if name != failing)


def test_the_selfcheck_when_nothing_imports_or_nothing_is_measurable(
        libs: StubLibs, monkeypatch: pytest.MonkeyPatch) -> None:
    libs.broken.add("faster_whisper")
    checks = FW.selfcheck("nq", device="cpu")
    assert states(checks) == {"imports": "fail"} and "setup/setup-engine.sh nq" in checks[0]["detail"]
    libs.broken.clear()
    monkeypatch.setattr(FW, "gpu_device_files_open", lambda: None)
    assert states(FW.selfcheck("nq", device="cpu"))["imports_no_cuda"] == "not_measurable"
    assert states(FW.selfcheck("chatterbox", device="cpu")) == {"backend": "fail"}


def test_gpu_device_files_are_read_from_the_fd_table(tmp_path: Path) -> None:
    for fd, target in (("3", "/dev/dxg"), ("4", "/dev/null"), ("5", "/dev/nvidia0"),
                       ("6", "/dev/nvidia0")):
        os.symlink(target, tmp_path / fd)
    assert FW.gpu_device_files_open(str(tmp_path)) == ["/dev/dxg", "/dev/nvidia0"]
    assert FW.gpu_device_files_open(str(tmp_path / "gone")) is None
    assert FW.gpu_device_files_open() == []             # this test process holds no GPU


def test_the_workers_real_selfcheck_runs_this_modules_checks(
        libs: StubLibs, home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(gpu_worker, "_env_lock_check", lambda env: ("pass", "stubbed"))
    report = NQ.run_selfcheck(NQ.Args(home=str(home), device="cpu"), log=lambda m: None,
                              environ=CPU_ENV)
    assert report["mode"] == "real" and report["result"] == "pass", report
    names = [c["name"] for c in report["checks"]]
    assert names[:8] == ["python", "worker_modules", "cpu_placement", "imports", "faster_whisper",
                         "ctranslate2", "imports_no_cuda", "env_lock"]
    assert not any(c[0] == "WhisperModel" for c in libs.calls)    # no model is built


# ---------------------------------------------------------------------------
# A real-mode CPU worker built from this module, judging a take through stub packages
# ---------------------------------------------------------------------------

STUB_FASTER_WHISPER = r'''
"""A stub faster-whisper 1.2.1 for VoxPop's worker test: it records calls and loads nothing."""
import json
import os

import numpy as np

__version__ = "1.2.1"


def _log(*event):
    with open(os.environ["VOXPOP_TEST_STUB_LOG"], "a", encoding="utf-8") as f:
        f.write(json.dumps(event) + "\n")


_log("import", "faster_whisper")


class _Row:
    def __init__(self, **fields):
        self.__dict__.update(fields)


class WhisperModel:
    def __init__(self, model_size_or_path, **kwargs):
        _log("WhisperModel", model_size_or_path, kwargs)

    def transcribe(self, audio, **kwargs):
        warm = isinstance(audio, np.ndarray)
        tag = ["silence", str(audio.dtype), int(audio.shape[0])] if warm else audio
        _log("transcribe", tag, kwargs)
        if warm:
            script = {"duration": audio.shape[0] / 16000, "speech_s": 0.0, "segments": []}
        else:
            with open(audio + ".stub.json", encoding="utf-8") as f:
                script = json.load(f)
        segments = [_Row(**{**s, "words": [_Row(**w) for w in s["words"] or []]})
                    for s in script["segments"]]

        def generate():
            for segment in segments:
                _log("segment", tag, segment.id)
                yield segment
            _log("exhausted", tag)

        info = _Row(language="en", language_probability=1.0, duration=script["duration"],
                    duration_after_vad=script["speech_s"])
        return generate(), info
'''

STUB_CTRANSLATE2 = r'''
"""A stub CTranslate2 4.9.2 for VoxPop's worker test."""
import json
import os

__version__ = "4.9.2"


def _log(*event):
    with open(os.environ["VOXPOP_TEST_STUB_LOG"], "a", encoding="utf-8") as f:
        f.write(json.dumps(event) + "\n")


_log("import", "ctranslate2")


def set_random_seed(seed):
    _log("set_random_seed", seed)


def get_supported_compute_types(device):
    return {"int8", "int8_float32", "float32"}
'''


def write_stub_packages(root: Path) -> Path:
    """The two stub packages, with dist-info for them and the judge's other distributions."""
    for name, source in (("faster_whisper", STUB_FASTER_WHISPER),
                         ("ctranslate2", STUB_CTRANSLATE2)):
        (root / name).mkdir(parents=True)
        (root / name / "__init__.py").write_text(source, encoding="utf-8")
    for dist, version in (("faster_whisper", "1.2.1"), ("ctranslate2", "4.9.2"),
                          ("onnxruntime", "1.23.2"), ("av", "15.1.0")):
        info = root / f"{dist}-{version}.dist-info"
        info.mkdir()
        (info / "METADATA").write_text(f"Metadata-Version: 2.1\nName: {dist.replace('_', '-')}\n"
                                       f"Version: {version}\n", encoding="utf-8")
    return root


def test_a_real_cpu_worker_judges_a_take_through_this_adapter(
        home: Path, models: Path, vp_root: Path, hosts: list[Host]) -> None:
    folder = snapshot(models)
    stubs = write_stub_packages(vp_root / "stubs")
    log_path = vp_root / "stub-calls.jsonl"
    audio = home / "takes" / "t_3f9a0c2b7d14e865.flac"
    audio.parent.mkdir()
    sf.write(audio, np.zeros(int(16000 * 4.48), dtype=np.float32), 16000, format="FLAC",
             subtype="PCM_24")
    script = {"duration": 4.48, "speech_s": 3.9,
              "segments": [dataclasses.asdict(s) for s in take_segments()]}
    Path(f"{audio}.stub.json").write_text(json.dumps(script), encoding="utf-8")
    h = Host(home, None, argv=[sys.executable, "-m", "voxpop_engine.nq_worker", "--home",
                               str(home), "--device", "cpu"],
             env={**CPU_ENV, backends.MODELS_ENV: str(models), "PYTHONPATH": str(stubs),
                  "VOXPOP_TEST_STUB_LOG": str(log_path)})
    hosts.append(h)
    ready = h.ready
    assert ready is not None and ready["ev"] == "ready", ready
    assert (ready["fake"], ready["device"], ready["lease"], ready["cuda_initialized"]) == (
        False, "cpu", False, False)
    judge = judge_of(V3, device="cpu", compute="int8", threads=8, gpu=None, cublas=None,
                     cudnn=None)
    assert ready["judges"][V3] == judge                  # from the stubs' metadata, no import
    nq.judge_from_report(ready["judges"][V3])
    assert {m["model_key"]: m["installed"] for m in ready["models"]} == {V3: True, TURBO: False}
    assert not log_path.exists()                         # ready imported neither library
    load = h.done("load", model_key=V3)
    assert (load["device"], load["precision"], load["vram_method"], load["vram_model_mb"]) == (
        "cpu", "int8", "none", None)
    done = h.done("asr.transcribe", model_key=V3, audio=str(audio), language="en",
                  out_json=str(home / "tmp" / "r.json"))
    doc = json.loads(Path(done["out_json"]).read_bytes())
    assert doc["text"] == TEXT and done["word_count"] == 13
    assert doc["words"][0] == {"word": "It", "start_s": 0.15, "end_s": 0.4, "probability": 0.9}
    assert doc["duration"] == 4.48 and doc["vad"] == {"speech_s": 3.9, "intervals": None}
    assert [s["text"] for s in doc["segments"]] == [
        "It was a bright cold day in April.", "The clocks were striking thirteen.", ""]
    assert doc["judge"] == judge and done["judge"] == judge
    assert (done["device"], done["precision"], done["vram_peak_mb"]) == ("cpu", "int8", None)
    assert nq.gate_v0_result(TEXT, doc).state == "pass"
    assert "libcuda" not in Path(f"/proc/{h.proc.pid}/maps").read_text()
    assert h.close() == 0
    calls = [json.loads(line) for line in log_path.read_text(encoding="utf-8").splitlines()]
    silence, take = ["silence", "float32", 16000], str(audio)
    assert calls == [
        ["import", "faster_whisper"], ["import", "ctranslate2"],
        ["WhisperModel", str(folder), CPU_CONSTRUCT],
        ["set_random_seed", 0], ["transcribe", silence, WARMUP], ["exhausted", silence],
        ["set_random_seed", 0], ["transcribe", take, CALL],
        ["segment", take, 1], ["segment", take, 2], ["segment", take, 3], ["exhausted", take]]
