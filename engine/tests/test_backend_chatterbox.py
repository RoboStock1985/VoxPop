"""T0 for the Chatterbox parity adapter (SPEC §15.2-§15.6, §15.9, §15.12), against stub modules.

Stub ``torch``, ``perth`` and ``chatterbox`` modules stand in for the real ones in ``sys.modules``
for one test at a time (monkeypatch puts everything back), so nothing here loads a model, touches
CUDA or takes the lease. The stub classes copy chatterbox 0.1.7's signatures (``tts.py``,
``mtl_tts.py``, ``models/t3/t3.py``, ``models/t3/inference/t3_hf_backend.py``) and the parts of its
decode loop the patches touch. The stub ``torch.cuda`` fails any call that would create a CUDA
context before a model is built.

The unit's acceptance, item by item:
- ``manual_seed`` is the call immediately before ``generate``:
  ``test_manual_seed_is_the_call_immediately_before_generate`` and the host-loop test;
- the host refuses text over 1,000 characters: ``test_the_host_refuses_text_over_1000_*``;
- every §15.4 telemetry field is reported: ``test_every_engine_telemetry_field_is_reported``.
"""
from __future__ import annotations

import contextlib
import gc
import hashlib
import json
import os
import shutil
import subprocess
import sys
import threading
import types
import weakref
from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import numpy as np
import pytest
import soundfile as sf

from voxpop_engine import backends, gpu_worker, registry
from voxpop_engine import protocol as P
from voxpop_engine.backends import chatterbox as cb
from voxpop_engine.backends import chatterbox_patches as cp

EN = registry.MODELS["chatterbox-en"]
MTL = registry.MODELS["chatterbox-mtl-v2"]
START, STOP = 6561, 6562            # 0.1.7's start and stop speech tokens
SAMPLES_PER_TOKEN = 960             # 40 ms at 24 kHz
MIB = 1048576
ENGINE_DIR = Path(__file__).resolve().parents[1]
VOICE = "v_1:aa"
# The files 0.1.7's from_local reads (tts.py:129-165, mtl_tts.py:163-200), plus conds.pt.
EN_FILES = ("ve.safetensors", "t3_cfg.safetensors", "s3gen.safetensors", "tokenizer.json")
MTL_FILES = ("ve.pt", "t3_mtl23ls_v2.safetensors", "s3gen.pt",
             "grapheme_mtl_merged_expanded_v1.json")
VERSIONS = {"torch": "2.12.1+cu130", "torchaudio": "2.11.0+cu130", "chatterbox-tts": "0.1.7",
            "resemble-perth": "1.0.1", "transformers": "5.2.0", "diffusers": "0.29.0",
            "librosa": "0.11.0", "s3tokenizer": "0.3.0", "safetensors": "0.5.3",
            "numpy": "2.4.4", "soundfile": "0.14.0"}


# ---------------------------------------------------------------------------
# Stubs
# ---------------------------------------------------------------------------

class StubCuda:
    """``torch.cuda``. ``synchronize`` and ``reset_peak_memory_stats`` would create a context in
    torch, so they fail before one exists; the memory readers return 0 then, as torch's do."""

    def __init__(self, record: list[tuple[Any, ...]]) -> None:
        self.record = record
        self.initialized = False
        self.reserved = 0
        self.peak = 0
        self.arches = ["sm_80", "sm_90", "sm_100", "sm_120"]

    def _need_context(self, what: str) -> None:
        if not self.initialized:
            raise AssertionError(f"torch.cuda.{what}() would create a CUDA context")

    def is_available(self) -> bool:            # NVML-based: no context
        return True

    def is_initialized(self) -> bool:
        return self.initialized

    def get_arch_list(self) -> list[str]:
        return list(self.arches)

    def memory_reserved(self) -> int:
        return self.reserved if self.initialized else 0

    def max_memory_reserved(self) -> int:
        return self.peak if self.initialized else 0

    def reset_peak_memory_stats(self) -> None:
        self._need_context("reset_peak_memory_stats")
        self.peak = self.reserved
        self.record.append(("cuda.reset_peak_memory_stats",))

    def synchronize(self) -> None:
        self._need_context("synchronize")
        self.record.append(("cuda.synchronize",))

    def empty_cache(self) -> None:
        self.record.append(("cuda.empty_cache",))

    def hold(self, mib: int) -> None:
        """What a build or a call keeps on the device."""
        self.initialized = True
        self.reserved += mib * MIB
        self.peak = max(self.peak, self.reserved)


class StubTorch(types.ModuleType):
    def __init__(self, record: list[tuple[Any, ...]]) -> None:
        super().__init__("torch")
        self.record = record
        self.__version__ = "2.12.1+cu130"
        self.backends = SimpleNamespace(
            cuda=SimpleNamespace(matmul=SimpleNamespace(allow_tf32=False)),
            cudnn=SimpleNamespace(allow_tf32=False))
        self.cuda = StubCuda(record)
        self.seed: int | None = None
        self.OutOfMemoryError = type("OutOfMemoryError", (RuntimeError,), {})

    def manual_seed(self, seed: int) -> None:
        self.seed = seed
        self.record.append(("manual_seed", seed))

    @contextlib.contextmanager
    def no_grad(self) -> Any:
        self.record.append(("no_grad", "enter"))
        try:
            yield
        finally:
            self.record.append(("no_grad", "exit"))


class Shape:
    def __init__(self, *shape: int) -> None:
        self.shape = tuple(shape)


class Tensor:
    """Only what the conditionals' size needs."""

    def __init__(self, n: int, itemsize: int = 4) -> None:
        self.n, self.itemsize = n, itemsize

    def numel(self) -> int:
        return self.n

    def element_size(self) -> int:
        return self.itemsize


class Wav:
    """0.1.7's generate output: a CPU tensor of shape (1, frames)."""

    def __init__(self, data: np.ndarray) -> None:
        self.data = data

    def squeeze(self, dim: int) -> Wav:
        assert dim == 0 and self.data.shape[0] == 1
        return Wav(self.data[0])

    def cpu(self) -> Wav:
        return self

    def numpy(self) -> np.ndarray:
        return self.data


def chatterbox_stubs(record: list[tuple[Any, ...]], torch: StubTorch,
                     knobs: SimpleNamespace) -> SimpleNamespace:
    """Fresh stub classes (a class patch never outlives its test), recording into ``record``."""

    class Device:
        def __init__(self, kind: str) -> None:
            self.type = kind

    class PerthNet:
        def __init__(self, device: str = "cpu") -> None:
            self.device = Device(device)

        def to(self, device: str) -> PerthNet:
            record.append(("perth_to", device))
            return PerthNet(device.split(":")[0])

    class PerthImplicitWatermarker:
        def __init__(self) -> None:
            self.perth_net = PerthNet()

    class AlignmentStreamAnalyzer:
        def step(self, logits: Any, next_token: Any = None) -> Any:
            return logits

    class T3HuggingfaceBackend:
        def __init__(self, config: Any, llama: Any, *, speech_enc: Any, speech_head: Any,
                     latents_queue: Any = None, logits_queue: Any = None,
                     alignment_stream_analyzer: Any = None) -> None:
            self.alignment_stream_analyzer = alignment_stream_analyzer

        def forward(self, inputs_embeds: Any, past_key_values: Any = None, use_cache: bool = True,
                    output_attentions: bool = False, output_hidden_states: bool = True,
                    return_dict: bool = True) -> Any:
            assert output_attentions is False, "P3"
            return SimpleNamespace(logits=None, past_key_values=None)

        def __call__(self, *args: Any, **kwargs: Any) -> Any:
            return self.forward(*args, **kwargs)

    class T3:
        def __init__(self, *, multilingual: bool = False) -> None:
            self.hp = SimpleNamespace(is_multilingual=multilingual)
            self.patched_model: Any = None

        def inference(self, *, t3_cond: Any, text_tokens: Any, initial_speech_tokens: Any = None,
                      prepend_prompt_speech_tokens: Any = None, num_return_sequences: int = 1,
                      max_new_tokens: Any = None, stop_on_eos: bool = True,
                      do_sample: bool = True, temperature: float = 0.8, top_p: float = 0.95,
                      min_p: float = 0.05, length_penalty: float = 1.0,
                      repetition_penalty: float = 1.2, cfg_weight: float = 0.5) -> list[int]:
            record.append(("inference", max_new_tokens))
            analyser = AlignmentStreamAnalyzer() if self.hp.is_multilingual else None
            self.patched_model = T3HuggingfaceBackend(
                config=None, llama=None, speech_enc=None, speech_head=None,
                alignment_stream_analyzer=analyser)
            self.patched_model(inputs_embeds="cond+bos", output_attentions=True)
            script = list(knobs.script)
            generated, predicted = [START], []
            for i in range(max_new_tokens or 0):
                if knobs.on_token is not None:
                    knobs.on_token(i)
                logits = SimpleNamespace(step=i)
                if self.patched_model.alignment_stream_analyzer is not None:
                    logits = self.patched_model.alignment_stream_analyzer.step(
                        logits, next_token=generated[-1])
                token = script[min(i, len(script) - 1)]
                generated.append(token)
                if token == STOP:
                    break
                predicted.append(token)
                self.patched_model(inputs_embeds=token, output_attentions=True)
            return predicted

    class Conditionals:
        def __init__(self, source: str, exaggeration: float = 0.5) -> None:
            self.source = source
            self.t3 = SimpleNamespace(speaker_emb=Tensor(256), emotion_adv=Tensor(1),
                                      cond_prompt_speech_tokens=Tensor(150, 8))
            self.gen = {"prompt_token": Tensor(250, 8), "prompt_feat": Tensor(40000),
                        "embedding": Tensor(192)}

    class ChatterboxTTS:
        FILES = EN_FILES
        MULTILINGUAL = False

        def __init__(self, t3: Any, s3gen: Any, ve: Any, tokenizer: Any, device: str,
                     conds: Any = None) -> None:
            self.sr = 24000
            self.t3, self.device, self.conds = t3, device, conds
            self.watermarker = PerthImplicitWatermarker()
            knobs.alive.add(self)

        @classmethod
        def from_local(cls, ckpt_dir: Any, device: Any) -> Any:
            flags = torch.backends
            record.append(("from_local", cls.__name__, ckpt_dir, device,
                           flags.cuda.matmul.allow_tf32 and flags.cudnn.allow_tf32))
            for name in cls.FILES:
                assert (Path(ckpt_dir) / name).is_file(), name
            torch.cuda.hold(knobs.model_mib)
            model = cls(T3(multilingual=cls.MULTILINGUAL), None, None, None, device,
                        conds=Conditionals("conds.pt"))
            model.sr = knobs.sample_rate
            return model

        @classmethod
        def from_pretrained(cls, device: Any) -> Any:
            raise AssertionError("from_pretrained reaches the hub (§15.2)")

        def prepare_conditionals(self, wav_fpath: Any, exaggeration: float = 0.5) -> None:
            record.append(("prepare_conditionals", wav_fpath, exaggeration))
            with open(wav_fpath, "rb") as f:
                self.conds = Conditionals(hashlib.sha256(f.read()).hexdigest(), exaggeration)

        def generate(self, text: Any, repetition_penalty: float = 1.2, min_p: float = 0.05,
                     top_p: float = 1.0, audio_prompt_path: Any = None,
                     exaggeration: float = 0.5, cfg_weight: float = 0.5,
                     temperature: float = 0.8) -> Wav:
            return self._generate((text,), {
                "exaggeration": exaggeration, "cfg_weight": cfg_weight,
                "temperature": temperature, "repetition_penalty": repetition_penalty,
                "min_p": min_p, "top_p": top_p}, audio_prompt_path)

        def _generate(self, args: tuple[Any, ...], kwargs: dict[str, Any],
                      audio_prompt_path: Any) -> Wav:
            record.append(("generate", args, kwargs, getattr(self.conds, "source", None)))
            assert audio_prompt_path is None and self.conds is not None
            if knobs.generate_error is not None:
                error, knobs.generate_error = knobs.generate_error, None
                raise error
            batch = 2 if self.MULTILINGUAL or kwargs["cfg_weight"] > 0.0 else 1
            if batch != 2:
                raise RuntimeError("Sizes of tensors must match (0.1.7's CFG batch bug)")
            speech = self.t3.inference(
                t3_cond=self.conds, text_tokens=Shape(batch, len(args[0]) + 2),
                max_new_tokens=1000, temperature=kwargs["temperature"],
                cfg_weight=kwargs["cfg_weight"], repetition_penalty=kwargs["repetition_penalty"],
                min_p=kwargs["min_p"], top_p=kwargs["top_p"])
            torch.cuda.peak = max(torch.cuda.peak, torch.cuda.reserved + knobs.call_mib * MIB)
            seed = torch.seed or 0
            t = np.arange(SAMPLES_PER_TOKEN * max(1, len(speech)))
            knobs.last_wav = (0.25 * np.sin(t * (0.01 + (seed % 1000) * 1e-5)))[None, :]
            return Wav(knobs.last_wav)                  # float64, as perth may hand it back

    class ChatterboxMultilingualTTS(ChatterboxTTS):
        FILES = MTL_FILES
        MULTILINGUAL = True

        def generate(self, text: Any, language_id: Any,  # type: ignore[override]
                     audio_prompt_path: Any = None, exaggeration: float = 0.5,
                     cfg_weight: float = 0.5, temperature: float = 0.8,
                     repetition_penalty: float = 2.0, min_p: float = 0.05,
                     top_p: float = 1.0) -> Wav:
            return self._generate((text, language_id), {
                "exaggeration": exaggeration, "cfg_weight": cfg_weight,
                "temperature": temperature, "repetition_penalty": repetition_penalty,
                "min_p": min_p, "top_p": top_p}, audio_prompt_path)

    class ChatterboxVC:
        @classmethod
        def from_local(cls, ckpt_dir: Any, device: Any) -> Any:
            raise AssertionError("the voice-conversion model is never loaded (§15.2)")

        @classmethod
        def from_pretrained(cls, device: Any) -> Any:
            raise AssertionError("the voice-conversion model is never loaded (§15.2)")

    return SimpleNamespace(
        PerthImplicitWatermarker=PerthImplicitWatermarker, T3=T3,
        T3HuggingfaceBackend=T3HuggingfaceBackend, ChatterboxTTS=ChatterboxTTS,
        ChatterboxMultilingualTTS=ChatterboxMultilingualTTS, ChatterboxVC=ChatterboxVC)


def _module(name: str, **attrs: Any) -> types.ModuleType:
    module = types.ModuleType(name)
    module.__dict__.update(attrs)
    return module


@pytest.fixture
def stub(monkeypatch: pytest.MonkeyPatch) -> SimpleNamespace:
    """Stub torch, perth and chatterbox in ``sys.modules`` for this test only."""
    record: list[tuple[Any, ...]] = []
    torch = StubTorch(record)
    knobs = SimpleNamespace(script=(11, 12, 13, STOP), on_token=None, generate_error=None,
                            model_mib=3000, call_mib=500, sample_rate=24000, last_wav=None,
                            alive=weakref.WeakSet())
    c = chatterbox_stubs(record, torch, knobs)
    perth = _module("perth", PerthImplicitWatermarker=c.PerthImplicitWatermarker)
    modules = {
        "torch": torch,
        "perth": perth,
        "chatterbox": _module("chatterbox", __path__=[], ChatterboxTTS=c.ChatterboxTTS,
                              ChatterboxVC=c.ChatterboxVC,
                              ChatterboxMultilingualTTS=c.ChatterboxMultilingualTTS),
        "chatterbox.tts": _module("chatterbox.tts", ChatterboxTTS=c.ChatterboxTTS),
        "chatterbox.mtl_tts": _module("chatterbox.mtl_tts",
                                      ChatterboxMultilingualTTS=c.ChatterboxMultilingualTTS),
        "chatterbox.vc": _module("chatterbox.vc", ChatterboxVC=c.ChatterboxVC),
        "chatterbox.models": _module("chatterbox.models", __path__=[]),
        "chatterbox.models.t3": _module("chatterbox.models.t3", __path__=[], T3=c.T3),
        cp.T3_MODULE: _module(cp.T3_MODULE, T3=c.T3),
        "chatterbox.models.t3.inference": _module("chatterbox.models.t3.inference", __path__=[]),
        cp.BACKEND_MODULE: _module(cp.BACKEND_MODULE, T3HuggingfaceBackend=c.T3HuggingfaceBackend),
    }
    for name, module in modules.items():
        monkeypatch.setitem(sys.modules, name, module)
    return SimpleNamespace(record=record, torch=torch, knobs=knobs, cb=c, perth=perth)


@pytest.fixture
def models_root(tmp_path: Path) -> Path:
    """A model cache with the pinned Chatterbox snapshot (both models share it)."""
    root = tmp_path / "models"
    folder = backends.snapshot_dir(EN, root)
    assert folder is not None and folder == backends.snapshot_dir(MTL, root)
    folder.mkdir(parents=True)
    for name in {*EN_FILES, *MTL_FILES, "conds.pt"}:
        (folder / name).write_bytes(b"stub weights")
    return root


@pytest.fixture
def adapter(stub: SimpleNamespace, models_root: Path, tmp_path: Path) -> cb.ChatterboxAdapter:
    logs: list[str] = []
    made = cb.create_adapter("chatterbox", app_home=tmp_path, models_root=models_root,
                             log=logs.append, environ={})
    made.logs = logs            # type: ignore[attr-defined]
    return made


class Ctx:
    """The parts of ``protocol.CommandContext`` an adapter uses."""

    def __init__(self) -> None:
        self.cancel = False
        self.steps = 0
        self.progress_seen: list[float] = []

    @property
    def cancel_requested(self) -> bool:
        return self.cancel

    def step(self) -> None:
        self.steps += 1
        if self.cancel:
            raise P.CommandCancelled("section")

    def progress(self, frac: float, phase: str | None = None) -> None:
        self.progress_seen.append(frac)


def calls(record: list[tuple[Any, ...]], kind: str) -> list[tuple[Any, ...]]:
    return [r for r in record if r[0] == kind]


def ref_wav(path: Path, *, freq: float = 220.0, seconds: float = 1.0) -> Path:
    t = np.arange(int(24000 * seconds)) / 24000
    sf.write(str(path), (0.1 * np.sin(2 * np.pi * freq * t)).astype(np.float32), 24000,
             subtype="FLOAT")
    return path


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(adapter: cb.ChatterboxAdapter, info: registry.ModelInfo = EN,
         ctx: Ctx | None = None) -> backends.Loaded:
    return adapter.load(info, ctx or Ctx(), ())


def job(text: str = "Hello there.", seed: Any = 1234, params: dict[str, Any] | None = None,
        voice_key: str | None = None, conditioning: Any = None, language: str = "en",
        info: registry.ModelInfo = EN) -> backends.GenerateJob:
    """A tts.generate as the host hands it over: params resolved, the seed among them."""
    resolved = info.validate_params(dict(params or {}))
    resolved["seed"] = seed
    return backends.GenerateJob(text=text, language=language, seed=seed, params=resolved,
                                voice_key=voice_key, conditioning=conditioning)


def prepare(adapter: cb.ChatterboxAdapter, ref: Path, voice_key: str = VOICE,
            info: registry.ModelInfo = EN) -> cp.PreparedConds:
    conds, _ = adapter.prepare(info, voice_key, {"ref_audio": [str(ref)]}, Ctx(), ())
    return conds


# ---------------------------------------------------------------------------
# The module and step 8
# ---------------------------------------------------------------------------

IMPORT_CHECK = r'''
import json, sys
import voxpop_engine.backends.chatterbox
print(json.dumps(sorted(m for m in sys.modules if m.split(".")[0] in
                        ("torch", "chatterbox", "perth", "transformers", "librosa"))))
'''


def test_the_adapter_is_a_worker_side_module_that_imports_no_model_library() -> None:
    path = Path(cb.__file__)
    assert (path.parent.name, path.name) == ("backends", "chatterbox.py")      # D4
    assert backends.ADAPTERS["chatterbox"] == "chatterbox"
    assert backends.adapter_available("chatterbox")
    assert "backends/chatterbox.py" in [rel for rel, _ in P.worker_module_files()]
    source = path.read_text(encoding="utf-8")
    assert gpu_worker.module_level_imports(source) <= (set(sys.stdlib_module_names)
                                                        | gpu_worker.MODULE_LEVEL_ALLOWED)
    assert not [p for p in gpu_worker.worker_module_problems() if "chatterbox" in p]
    assert "from_pretrained(" not in source and "ChatterboxVC" not in source      # §15.2
    out = subprocess.run([sys.executable, "-c", IMPORT_CHECK], cwd=ENGINE_DIR,
                         capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stderr
    assert json.loads(out.stdout) == []


def test_step_8_builds_it_with_torch_imported_and_no_cuda(stub: SimpleNamespace, tmp_path: Path,
                                                         models_root: Path,
                                                         monkeypatch: pytest.MonkeyPatch) -> None:
    env = {"HF_HUB_OFFLINE": "already set"}
    made = cb.create_adapter("chatterbox", app_home=tmp_path, models_root=models_root, environ=env)
    assert isinstance(made, backends.TtsAdapter) and made.models_root == models_root
    assert env == {"HF_HUB_OFFLINE": "already set", "PYTORCH_NVML_BASED_CUDA_CHECK": "1",
                   "TRANSFORMERS_OFFLINE": "1", "HF_HUB_DISABLE_TELEMETRY": "1"}
    assert made.ready_fields() == {"torch": "2.12.1+cu130", "cuda_available": True,
                                   "cuda_initialized": False, "patch_set": cp.PATCH_VERSION,
                                   "adapter_version": cb.ADAPTER_VERSION}
    assert made.reserved_mb() is None and not made.has_cuda_context()
    assert (made.device, made.vram_method, made.precision(EN)) == (
        "cuda:0", "torch_reserved", "fp32_tf32")
    assert made.installed(EN) and made.installed(MTL)
    assert stub.record == [] and not stub.torch.cuda.initialized
    with pytest.raises(backends.AdapterMissing):
        cb.create_adapter("nq", app_home=tmp_path, models_root=models_root, environ={})
    # The host's own step 8 finds it through backends/.
    for name in cb.HOST_ENV:
        monkeypatch.setenv(name, "1")
    host = gpu_worker.build_host(gpu_worker.Args(host="chatterbox", home=str(tmp_path)),
                                 environ={"VOXPOP_MODELS": str(models_root)})
    assert isinstance(host.adapter, cb.ChatterboxAdapter) and not host.fake
    assert host.adapter.models_root == models_root


def test_installed_needs_every_file_from_local_reads(stub: SimpleNamespace, tmp_path: Path,
                                                     models_root: Path) -> None:
    folder = backends.snapshot_dir(EN, models_root)
    assert folder is not None
    (folder / "t3_cfg.safetensors").unlink()
    made = cb.create_adapter("chatterbox", app_home=tmp_path, models_root=models_root, environ={})
    assert not made.installed(EN) and made.installed(MTL)
    with pytest.raises(P.HostError) as missing:
        made.load(EN, Ctx(), ())
    assert missing.value.code == "load" and "not installed" in missing.value.message
    assert "t3_cfg.safetensors" in missing.value.message
    assert missing.value.details == {"missing": str(folder / "t3_cfg.safetensors"),
                                     "fix": "setup/download-models.sh --only chatterbox"}
    nowhere = cb.create_adapter("chatterbox", app_home=tmp_path, models_root=None, environ={})
    assert not nowhere.installed(EN)
    with pytest.raises(P.HostError) as unset:
        nowhere.load(EN, Ctx(), ())
    assert unset.value.code == "load" and "VOXPOP_MODELS" in unset.value.message
    assert stub.record == [] and not stub.torch.cuda.initialized     # nothing built or imported


# ---------------------------------------------------------------------------
# load and unload (§15.2, §15.3)
# ---------------------------------------------------------------------------

def test_load_builds_from_local_on_the_pinned_snapshot_with_the_patches_in_order(
        stub: SimpleNamespace, adapter: cb.ChatterboxAdapter, models_root: Path) -> None:
    loaded = load(adapter)
    folder = backends.snapshot_dir(EN, models_root)
    builds = calls(stub.record, "from_local")
    # §15.2: from_local on the pinned snapshot, "cuda", with P1's TF32 already on.
    assert builds == [("from_local", "ChatterboxTTS", str(folder), "cuda", True)]
    after = stub.record[stub.record.index(builds[0]) + 1:]
    assert after[0] == ("perth_to", "cuda")                           # P2, after the build
    # S3: one unseeded warm-up with the built-in conditionals, under no_grad.
    assert calls(after, "generate") == [("generate", ("Warming up.",), {
        "exaggeration": 0.5, "cfg_weight": 0.5, "temperature": 0.8, "repetition_penalty": 1.2,
        "min_p": 0.05, "top_p": 1.0}, "conds.pt")]
    assert ("no_grad", "enter") in after and not calls(stub.record, "manual_seed")
    assert cp.installed_patches() == {"P3": True, "P4": True, "P5": True}
    assert (loaded.vram_model_mb, loaded.warmup_s >= 0.0) == (3000.0, True)
    assert loaded.notes and cp.PATCH_VERSION in loaded.notes[0]
    resident = adapter.models["chatterbox-en"]
    assert (resident.tf32, resident.watermark_device, resident.builtin.conds.source) == (
        True, "cuda", "conds.pt")
    assert adapter.has_cuda_context() and adapter.reserved_mb() == 3000.0
    assert adapter.ready_fields()["cuda_initialized"] is True
    # A second load of a resident model builds nothing.
    assert load(adapter).vram_model_mb == 3000.0 and len(calls(stub.record, "from_local")) == 1
    # The multilingual model loads beside it; the class patches are not applied twice.
    second = load(adapter, MTL)
    assert calls(stub.record, "from_local")[-1][:2] == ("from_local", "ChatterboxMultilingualTTS")
    assert second.vram_model_mb == 3000.0 and set(adapter.models) == {
        "chatterbox-en", "chatterbox-mtl-v2"}
    assert calls(stub.record, "generate")[-1][1] == ("Warming up.", "en")
    assert adapter.process is not None and set(adapter.process.classes.values()) == {"already"}


def test_a_load_without_perths_watermarker_fails_and_keeps_nothing(
        stub: SimpleNamespace, adapter: cb.ChatterboxAdapter,
        monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(stub.perth, "PerthImplicitWatermarker", None)
    with pytest.raises(P.HostError) as refused:
        load(adapter)
    assert refused.value.code == "load" and "Perth" in refused.value.message
    assert adapter.models == {} and stub.record[-1] == ("cuda.empty_cache",)
    gc.collect()
    assert len(stub.knobs.alive) == 0


def test_a_load_rendering_at_another_rate_fails(stub: SimpleNamespace,
                                                adapter: cb.ChatterboxAdapter) -> None:
    stub.knobs.sample_rate = 22050
    with pytest.raises(P.HostError) as refused:
        load(adapter)
    assert refused.value.code == "load" and "22050" in refused.value.message
    assert adapter.models == {}


def test_a_failed_or_cancelled_load_drops_the_model(stub: SimpleNamespace,
                                                    adapter: cb.ChatterboxAdapter) -> None:
    # Out of memory in the warm-up: the host classifies it; nothing of the model stays.
    stub.knobs.generate_error = stub.torch.OutOfMemoryError("CUDA out of memory. Tried to "
                                                            "allocate 2.00 GiB")
    with pytest.raises(RuntimeError) as oom:
        load(adapter)
    assert P.classify_exception(oom.value, oom=adapter.oom_markers).code == "oom"
    assert adapter.models == {} and stub.record[-1] == ("cuda.empty_cache",)
    gc.collect()
    assert len(stub.knobs.alive) == 0          # the traceback's frames hold no model (§8.12.3)
    # A cancel during the warm-up stops it at the next token.
    ctx = Ctx()
    stub.knobs.on_token = lambda i: setattr(ctx, "cancel", i >= 2)
    with pytest.raises(P.CommandCancelled) as stop:
        adapter.load(EN, ctx, ())
    assert stop.value.at == "section" and adapter.models == {}
    # A CUDA error is fatal: the host exits holding everything, so nothing is freed.
    stub.knobs.on_token = None
    stub.record.clear()
    stub.knobs.generate_error = RuntimeError("CUDA error: an illegal memory access was "
                                             "encountered")
    with pytest.raises(RuntimeError):
        load(adapter)
    assert ("cuda.empty_cache",) not in stub.record and adapter.models == {}
    # And the adapter still loads afterwards.
    assert load(adapter).warmup_s >= 0.0 and "chatterbox-en" in adapter.models


def test_unload_drops_the_model_and_its_conditionals(stub: SimpleNamespace,
                                                     adapter: cb.ChatterboxAdapter,
                                                     tmp_path: Path) -> None:
    load(adapter)
    load(adapter, MTL)
    ref = ref_wav(tmp_path / "r01.wav")
    prepare(adapter, ref)
    prepare(adapter, ref, info=MTL)
    adapter.unload(["chatterbox-mtl-v2"], "c:9")
    assert set(adapter.models) == {"chatterbox-en"}
    assert [e.model_key for e in adapter.conds.entries()] == ["chatterbox-en"]
    adapter.unload(["chatterbox-en", "chatterbox-mtl-v2"])
    assert adapter.models == {} and len(adapter.conds) == 0
    adapter.free_memory()
    adapter.synchronize()
    assert stub.record[-2:] == [("cuda.empty_cache",), ("cuda.synchronize",)]
    gc.collect()
    assert len(stub.knobs.alive) == 0
    assert all(cp.installed_patches().values())                   # per process: they stay


# ---------------------------------------------------------------------------
# voice.prepare (§15.6, P7)
# ---------------------------------------------------------------------------

def test_p7_prepares_once_per_reference_sha256_and_keeps_the_file_unchanged(
        stub: SimpleNamespace, adapter: cb.ChatterboxAdapter, tmp_path: Path) -> None:
    load(adapter)
    ref = ref_wav(tmp_path / "r01.wav")
    digest = sha256(ref)
    first, size = adapter.prepare(EN, "v_a:1", {"ref_audio": [str(ref)]}, Ctx(), ())
    assert isinstance(first, cp.PreparedConds) and first.ref_sha256 == digest
    assert size == round((256 * 4 + 4 + 150 * 8 + 250 * 8 + 40000 * 4 + 192 * 4) / MIB, 3)
    # §15.6: the reference file goes to prepare_conditionals unchanged, exaggeration 0.5.
    assert calls(stub.record, "prepare_conditionals") == [
        ("prepare_conditionals", str(ref), 0.5)]
    copy = tmp_path / "copy.wav"
    shutil.copyfile(ref, copy)
    again, _ = adapter.prepare(EN, "v_b:1", {"ref_audio": [str(copy)]}, Ctx(), ())
    assert again is first and first.owners == {"v_a:1", "v_b:1"}
    assert len(calls(stub.record, "prepare_conditionals")) == 1
    ref_wav(ref, freq=330.0)                       # edited in place: a new conditioning
    edited, _ = adapter.prepare(EN, "v_c:1", {"ref_audio": [str(ref)]}, Ctx(), ())
    assert edited is not first and len(calls(stub.record, "prepare_conditionals")) == 2
    assert sha256(copy) == digest
    assert any("prepared in" in line for line in adapter.logs)          # type: ignore[attr-defined]


@pytest.mark.parametrize("case", ["missing", "not_audio", "empty", "two_files"])
def test_unusable_references_are_voice_invalid(stub: SimpleNamespace,
                                               adapter: cb.ChatterboxAdapter, tmp_path: Path,
                                               case: str) -> None:
    load(adapter)
    good = ref_wav(tmp_path / "good.wav")
    bad = tmp_path / "bad.wav"
    if case == "not_audio":
        bad.write_text("not audio", encoding="utf-8")
    elif case == "empty":
        sf.write(str(bad), np.zeros(0, dtype=np.float32), 24000)
    refs = [str(good), str(good)] if case == "two_files" else [str(bad)]
    with pytest.raises(P.HostError) as refused:
        adapter.prepare(EN, VOICE, {"ref_audio": refs}, Ctx(), ())
    assert refused.value.code == "voice_invalid"
    assert not calls(stub.record, "prepare_conditionals") and len(adapter.conds) == 0


def test_forget_voice_drops_only_that_models_entries_nobody_else_holds(
        stub: SimpleNamespace, adapter: cb.ChatterboxAdapter, tmp_path: Path) -> None:
    load(adapter)
    load(adapter, MTL)
    ref = ref_wav(tmp_path / "r01.wav")
    shared = prepare(adapter, ref, "v_a:1")
    assert prepare(adapter, ref, "v_b:1") is shared
    other = prepare(adapter, ref, "v_a:1", info=MTL)
    adapter.forget_voice("chatterbox-en", "v_a:1")
    assert adapter.conds.get("chatterbox-en", shared.ref_sha256) is shared      # v_b holds it
    adapter.forget_voice("chatterbox-en", "v_b:1")
    assert adapter.conds.get("chatterbox-en", shared.ref_sha256) is None
    assert adapter.conds.get("chatterbox-mtl-v2", other.ref_sha256) is other    # another model
    adapter.forget_voice("chatterbox-en", "v_unknown:1")                          # no-op


# ---------------------------------------------------------------------------
# tts.generate (§15.4, §15.5): the acceptance
# ---------------------------------------------------------------------------

def test_manual_seed_is_the_call_immediately_before_generate(stub: SimpleNamespace,
                                                             adapter: cb.ChatterboxAdapter,
                                                             tmp_path: Path) -> None:
    load(adapter)
    ref = ref_wav(tmp_path / "r01.wav")
    conds = prepare(adapter, ref)
    stub.record.clear()
    out = adapter.generate(EN, job(seed=4242, voice_key=VOICE, conditioning=conds), Ctx(), ())
    builtin = adapter.generate(EN, job(seed=7), Ctx(), ())
    generates = [i for i, r in enumerate(stub.record) if r[0] == "generate"]
    assert len(generates) == 2
    for i, seed, source in zip(generates, (4242, 7), (sha256(ref), "conds.pt")):
        assert stub.record[i - 1] == ("manual_seed", seed)       # nothing in between
        assert stub.record[i - 2] == ("no_grad", "enter")
        assert stub.record[i][3] == source                        # P7: that voice's conditionals
    assert calls(stub.record, "manual_seed") == [("manual_seed", 4242), ("manual_seed", 7)]
    # §15.4 step 5: the GPU is synchronised once the call has returned.
    first_exit = stub.record.index(("no_grad", "exit"))
    assert first_exit > generates[0] and stub.record[first_exit + 1] == ("cuda.synchronize",)
    assert stub.record[0] == ("cuda.reset_peak_memory_stats",)
    assert (out.seed_used, builtin.seed_used) == (4242, 7)


@pytest.mark.parametrize("text", ["x" * 1001, "y" * 5000, "", "   \n "])
def test_the_host_refuses_text_over_1000_characters(stub: SimpleNamespace,
                                                    adapter: cb.ChatterboxAdapter,
                                                    text: str) -> None:
    load(adapter)
    stub.record.clear()
    with pytest.raises(P.HostError) as refused:
        adapter.generate(EN, job(text=text), Ctx(), ())
    assert refused.value.code == "bad_request" and refused.value.details["field"] == "text"
    if len(text) > 1000:
        assert refused.value.details["limit_chars"] == 1000
        assert f"{len(text)} characters" in refused.value.message
    assert not [r for r in stub.record if r[0] in ("manual_seed", "generate", "inference")]


def test_the_host_takes_exactly_1000_characters(stub: SimpleNamespace,
                                                adapter: cb.ChatterboxAdapter,
                                                tmp_path: Path) -> None:
    load(adapter)
    out = adapter.generate(EN, job(text="x" * 1000), Ctx(), ())
    assert calls(stub.record, "generate")[-1][1] == ("x" * 1000,)
    assert (out.engine["max_new_tokens_requested"], out.engine["max_new_tokens_applied"]) == (
        1000, 1000)                                  # 1,002 text tokens: P4 doesn't reduce
    # The real host parser holds the same limit before the adapter is reached.
    (tmp_path / "tmp").mkdir()
    parser = gpu_worker.command_parser(gpu_worker.Args(host="chatterbox", home=str(tmp_path)))

    def line(n: int) -> str:
        return json.dumps({"cmd": "tts.generate", "req_id": f"c:{n}", "model_key": EN.model_key,
                           "voice_key": None, "text": "x" * n, "language": "en", "seed": 1,
                           "params": {}, "out_wav": str(tmp_path / "tmp" / f"{n}.wav")})

    assert parser.parse(line(1000)) is not None
    with pytest.raises(P.HostError) as refused:
        parser.parse(line(1001))
    assert refused.value.code == "bad_request"


def test_every_engine_telemetry_field_is_reported(stub: SimpleNamespace,
                                                  adapter: cb.ChatterboxAdapter,
                                                  tmp_path: Path) -> None:
    load(adapter)
    conds = prepare(adapter, ref_wav(tmp_path / "r01.wav"))
    stub.knobs.script = [7] * 5 + [9] * 12 + [STOP]
    first = adapter.generate(EN, job(params={"cfg_weight": 0.0}, voice_key=VOICE,
                                     conditioning=conds), Ctx(), ())
    assert isinstance(first, cb.ChatterboxGenerated)
    assert set(first.engine) == {*cp.ENGINE_TELEMETRY_FIELDS, "patch_version"}
    # "Hello there." is 12 characters: 14 text tokens with start and stop, so P4 caps 1000 at
    # 200. The hook counts 18 steps (the last samples the stop token) and sees 9 twelve times.
    assert first.engine == {
        "max_new_tokens_requested": 1000, "max_new_tokens_applied": 200, "speech_tokens": 18,
        "hit_token_cap": False, "max_token_run": 12, "cfg_weight_requested": 0.0,
        "cfg_weight_applied": 1e-4, "conds_cache_hit": False, "tf32": True,
        "watermark_device": "cuda", "patch_version": "chatterbox-parity-1"}
    assert calls(stub.record, "generate")[-1][2]["cfg_weight"] == 1e-4               # P6
    assert first.params_resolved["cfg_weight"] == 0.0           # the take keeps the request
    assert first.notes == ["max_new_tokens capped 1000 → 200",
                           "cfg_weight 0.0 applied as 0.0001 (0.1.7's CFG batch bug)",
                           "longest same-token run 12"]
    logged = [line for line in adapter.logs if " telemetry " in line]   # type: ignore[attr-defined]
    assert json.loads(logged[-1].split(" telemetry ", 1)[1]) == first.engine
    # The same voice again reuses its conditionals; the built-in voice always does.
    again = adapter.generate(EN, job(voice_key=VOICE, conditioning=conds), Ctx(), ())
    assert (again.engine["conds_cache_hit"], again.engine["cfg_weight_applied"]) == (True, 0.35)
    assert adapter.generate(EN, job(), Ctx(), ()).engine["conds_cache_hit"] is True
    # A runaway reaches P4's cap.
    stub.knobs.script = [5]
    runaway = adapter.generate(EN, job(), Ctx(), ())
    assert (runaway.engine["speech_tokens"], runaway.engine["hit_token_cap"]) == (200, True)
    assert "hit the token cap at 200 speech tokens: a likely runaway" in runaway.notes


def test_samples_come_back_float32_unchanged_at_model_sr(stub: SimpleNamespace,
                                                         adapter: cb.ChatterboxAdapter) -> None:
    load(adapter)
    a = adapter.generate(EN, job(seed=11), Ctx(), ())
    assert a.samples.dtype == np.float32 and a.samples.shape == (3 * SAMPLES_PER_TOKEN,)
    assert np.array_equal(a.samples, stub.knobs.last_wav[0].astype(np.float32))   # no gain change
    assert a.sample_rate == 24000 and a.seed_used == 11
    assert a.params_resolved == {**EN.validate_params({}), "seed": 11}
    assert a.vram_peak_mb == 3500.0                # max_memory_reserved since the call began
    assert gpu_worker.checked_audio(a.samples, 1).shape == (3 * SAMPLES_PER_TOKEN, 1)
    # §15.5: the same seed reproduces the same output; another seed doesn't.
    b = adapter.generate(EN, job(seed=11), Ctx(), ())
    c = adapter.generate(EN, job(seed=12), Ctx(), ())
    assert np.array_equal(a.samples, b.samples) and not np.array_equal(a.samples, c.samples)


@pytest.mark.parametrize(("params", "seed"), [
    ({"temperature": 2.5}, 1), ({"top_p": 0.05}, 1), ({"cfg_weight": -0.1}, 1),
    ({"exaggeration": 1.01}, 1), ({"bogus": 1}, 1), ({}, None), ({}, -1), ({}, 2**32),
    ({"seed": 2}, 1),
])
def test_bad_parameters_and_seeds_are_refused_never_clamped(stub: SimpleNamespace,
                                                            adapter: cb.ChatterboxAdapter,
                                                            params: dict[str, Any],
                                                            seed: Any) -> None:
    load(adapter)
    stub.record.clear()
    bad = backends.GenerateJob(text="Hello.", language="en", seed=seed, params=dict(params),
                               voice_key=None, conditioning=None)
    with pytest.raises(P.HostError) as refused:
        adapter.generate(EN, bad, Ctx(), ())
    assert refused.value.code == "bad_request"
    assert not [r for r in stub.record if r[0] in ("manual_seed", "generate")]


def test_generate_needs_the_model_loaded_and_its_voice_prepared(
        stub: SimpleNamespace, adapter: cb.ChatterboxAdapter, tmp_path: Path) -> None:
    with pytest.raises(P.HostError) as missing:
        adapter.generate(EN, job(), Ctx(), ())
    assert missing.value.code == "not_loaded"
    load(adapter)
    load(adapter, MTL)
    other = prepare(adapter, ref_wav(tmp_path / "r01.wav"), info=MTL)
    for conditioning in (None, "not conditionals", other):
        with pytest.raises(P.HostError) as unknown:
            adapter.generate(EN, job(voice_key=VOICE, conditioning=conditioning), Ctx(), ())
        assert unknown.value.code == "voice_unknown"
        assert unknown.value.details == {"voice_key": VOICE}
    assert not calls(stub.record, "manual_seed")


def test_a_cancel_stops_the_generation_at_the_next_token_and_synchronises(
        stub: SimpleNamespace, adapter: cb.ChatterboxAdapter) -> None:
    load(adapter)
    stub.knobs.script = [5]                       # would run to the cap
    ctx = Ctx()
    stub.knobs.on_token = lambda i: setattr(ctx, "cancel", i >= 5)
    stub.record.clear()
    with pytest.raises(cp.GenerationCancelled) as stop:
        adapter.generate(EN, job(), ctx, ())
    assert isinstance(stop.value, P.CommandCancelled) and stop.value.at == "section"
    assert stop.value.steps == 5
    assert stub.record[-2:] == [("no_grad", "exit"), ("cuda.synchronize",)]
    assert ctx.progress_seen == [n / 200 for n in range(1, 6)] and ctx.steps == 5
    # The model is still usable.
    stub.knobs.on_token, stub.knobs.script = None, (11, STOP)
    assert adapter.generate(EN, job(), Ctx(), ()).engine["speech_tokens"] == 2


def test_multilingual_v2_speaks_the_commands_language_without_p6(
        stub: SimpleNamespace, adapter: cb.ChatterboxAdapter) -> None:
    load(adapter, MTL)
    out = adapter.generate(MTL, job(text="Guten Tag.", language="de-DE", info=MTL,
                                    params={"language_id": "de", "cfg_weight": 0.0}), Ctx(), ())
    assert calls(stub.record, "generate")[-1][1:3] == (("Guten Tag.", "de"), {
        "exaggeration": 0.5, "cfg_weight": 0.0, "temperature": 0.8, "repetition_penalty": 1.2,
        "min_p": 0.08, "top_p": 0.92})
    # §15.9: no P6; the analyser is kept, so P5's hook counts nothing; P4 still applies.
    assert {k: out.engine[k] for k in ("cfg_weight_applied", "speech_tokens", "hit_token_cap",
                                       "max_token_run", "max_new_tokens_applied")} == {
        "cfg_weight_applied": 0.0, "speech_tokens": None, "hit_token_cap": None,
        "max_token_run": None, "max_new_tokens_applied": 200}
    # language_id must be the command's language: refused, never changed.
    stub.record.clear()
    with pytest.raises(P.HostError) as refused:
        adapter.generate(MTL, job(language="de", info=MTL), Ctx(), ())
    assert refused.value.code == "bad_request" and refused.value.details["param"] == "language_id"
    assert not calls(stub.record, "generate")


# ---------------------------------------------------------------------------
# Through the real host, parser and loop
# ---------------------------------------------------------------------------

def serve(adapter: cb.ChatterboxAdapter, home: Path,
          engine: Callable[[Callable[[dict[str, Any]], None], Any], None]
          ) -> tuple[int, list[dict[str, Any]]]:
    """Run ``engine(send, reader)`` against a real-mode host in this process, with no lease."""
    (home / "tmp").mkdir(exist_ok=True)
    args = gpu_worker.Args(host="chatterbox", home=str(home))
    host = gpu_worker.TtsHost(adapter, host="chatterbox", fake=False, log=lambda m: None)
    r_cmd, w_cmd = os.pipe()
    r_ev, w_ev = os.pipe()
    loop = P.HostLoop(host, P.ProtocolWriter(w_ev), gpu_worker.command_parser(args),
                      host="chatterbox", log=lambda m: None)
    reader = gpu_worker._EventReader(r_ev)
    failures: list[BaseException] = []

    def run() -> None:
        try:
            engine(lambda command: os.write(w_cmd, P.encode_line(command)) and None, reader)
        except BaseException as exc:            # noqa: BLE001 - reported below
            failures.append(exc)
        finally:
            os.close(w_cmd)

    driver = threading.Thread(target=run, daemon=True)
    driver.start()
    ready = gpu_worker.build_ready(args, host, lease_held=False, environ={})
    code = loop.run(r_cmd, ready=ready)
    driver.join(30)
    if loop.reader is not None:
        loop.reader.join(5)
    for fd in (w_ev, r_ev, r_cmd):
        os.close(fd)
    assert not failures, failures
    return code, reader.events


def test_the_host_loop_drives_the_adapter_end_to_end(stub: SimpleNamespace,
                                                     adapter: cb.ChatterboxAdapter,
                                                     tmp_path: Path) -> None:
    home = tmp_path / "home"
    home.mkdir()
    ref = ref_wav(tmp_path / "r01.wav")
    out_a, out_b = home / "tmp" / "a.wav", home / "tmp" / "b.wav"
    script = [
        {"cmd": "load", "req_id": "c:1", "model_key": EN.model_key},
        {"cmd": "voice.prepare", "req_id": "c:2", "model_key": EN.model_key, "voice_key": VOICE,
         "ref_audio": [str(ref)]},
        {"cmd": "tts.generate", "req_id": "c:3", "model_key": EN.model_key, "voice_key": VOICE,
         "text": "It was a bright cold day in April.", "language": "en-GB", "seed": 1234567,
         "params": {"cfg_weight": 0.0}, "out_wav": str(out_a), "progress": True},
        {"cmd": "tts.generate", "req_id": "c:4", "model_key": EN.model_key, "voice_key": None,
         "text": "Hello there.", "language": "en", "seed": 7, "params": {},
         "out_wav": str(out_b)},
        {"cmd": "shutdown", "req_id": "c:5"},
    ]
    answers: dict[str, dict[str, Any]] = {}

    def engine(send: Callable[[dict[str, Any]], None], reader: Any) -> None:
        answers["ready"] = reader.next(30)
        for command in script:
            send(command)
            answers[command["req_id"]] = reader.until(command["req_id"], 30)

    code, events = serve(adapter, home, engine)
    assert code == P.EXIT_OK
    ready = answers["ready"]
    assert (ready["torch"], ready["torch_imported"], ready["cuda_initialized"],
            ready["cuda_available"]) == ("2.12.1+cu130", True, False, True)
    assert all(answers[c["req_id"]]["ev"] == "done" for c in script), answers
    loaded = answers["c:1"]
    assert (loaded["precision"], loaded["device"], loaded["vram_method"], loaded["vram_model_mb"],
            loaded["model_rev"]) == ("fp32_tf32", "cuda:0", "torch_reserved", 3000.0,
                                     EN.model_rev)
    assert answers["c:2"]["cached"] is False and answers["c:2"]["cache_mb"] > 0
    take = answers["c:3"]
    data, rate = sf.read(str(out_a), dtype="float32")
    assert sf.info(str(out_a)).subtype == "FLOAT" and rate == take["sample_rate"] == 24000
    assert take["frames"] == len(data) and take["channels"] == 1
    assert (take["seed_used"], take["params_resolved"]["cfg_weight"]) == (1234567, 0.0)
    assert take["notes"][:2] == ["max_new_tokens capped 1000 → 288",
                                 "cfg_weight 0.0 applied as 0.0001 (0.1.7's CFG batch bug)"]
    assert (take["precision"], take["device"]) == ("fp32_tf32", "cuda:0")
    assert any(e["ev"] == "progress" and e["req_id"] == "c:3" for e in events)
    assert answers["c:4"]["seed_used"] == 7 and out_b.is_file()
    assert answers["c:5"]["unloaded"] == [EN.model_key]
    # manual_seed is the call immediately before every seeded generate.
    generates = [i for i, r in enumerate(stub.record) if r[0] == "generate"]
    seeded = [stub.record[i - 1] for i in generates if stub.record[i][1] != ("Warming up.",)]
    assert seeded == [("manual_seed", 1234567), ("manual_seed", 7)]
    assert adapter.models == {} and len(adapter.conds) == 0


def test_a_cancel_through_the_loop_ends_the_generation_cancelled_at_section(
        stub: SimpleNamespace, adapter: cb.ChatterboxAdapter, tmp_path: Path) -> None:
    home = tmp_path / "home"
    home.mkdir()
    out = home / "tmp" / "a.wav"
    reached, release = threading.Event(), threading.Event()

    def gate(i: int) -> None:
        if i == 3:
            reached.set()
            assert release.wait(10)

    answers: dict[str, dict[str, Any]] = {}

    def engine(send: Callable[[dict[str, Any]], None], reader: Any) -> None:
        reader.next(30)
        send({"cmd": "load", "req_id": "c:1", "model_key": EN.model_key})
        answers["c:1"] = reader.until("c:1", 30)
        stub.knobs.script, stub.knobs.on_token = [5], gate
        send({"cmd": "tts.generate", "req_id": "c:2", "model_key": EN.model_key,
              "voice_key": None, "text": "Hello there.", "language": "en", "seed": 3,
              "params": {}, "out_wav": str(out)})
        assert reached.wait(10)
        send({"cmd": "cancel", "req_id": "c:3", "target": "c:2"})
        answers["c:3"] = reader.until("c:3", 30)
        release.set()
        answers["c:2"] = reader.until("c:2", 30)
        send({"cmd": "shutdown", "req_id": "c:4"})
        answers["c:4"] = reader.until("c:4", 30)

    code, _ = serve(adapter, home, engine)
    assert code == P.EXIT_OK
    assert answers["c:3"]["ev"] == "done" and answers["c:3"]["found"] is True
    assert (answers["c:2"]["ev"], answers["c:2"]["at"]) == ("cancelled", "section")
    assert not out.exists() and not list((home / "tmp").glob("*.part"))
    last_exit = max(i for i, r in enumerate(stub.record) if r == ("no_grad", "exit"))
    assert stub.record[last_exit + 1] == ("cuda.synchronize",)     # §15.4: synchronised first
    assert calls(stub.record, "manual_seed") == [("manual_seed", 3)]
    assert answers["c:4"]["ev"] == "done"


# ---------------------------------------------------------------------------
# T1: the self-check and the self-test (§9.7.2, §15.12)
# ---------------------------------------------------------------------------

def states(checks: list[dict[str, str]]) -> list[tuple[str, str]]:
    return [(c["name"], c["state"]) for c in checks]


def test_the_selfcheck_passes_on_0_1_7_without_cuda_and_changes_nothing(
        stub: SimpleNamespace) -> None:
    checks = cb.selfcheck("chatterbox", versions=VERSIONS.get, environ={})
    assert states(checks) == [("imports", "pass"), ("chatterbox_version", "pass"),
                              ("perth_watermarker", "pass"), ("patch_targets", "pass"),
                              ("sm_120", "pass"), ("cuda_not_initialized", "pass")]
    assert "chatterbox-tts 0.1.7" in checks[0]["detail"] and "torch 2.12.1+cu130" in checks[0][
        "detail"]
    assert not any(cp.installed_patches().values())         # observes only
    assert stub.record == [] and not stub.torch.cuda.initialized
    assert all(set(c) == {"name", "state", "detail"} and all(isinstance(v, str) for v in c.values())
               for c in checks)


def _changed_generate(self: Any, text: Any, repetition_penalty: float = 1.2, top_p: float = 1.0,
                      exaggeration: float = 0.5, cfg_weight: float = 0.5,
                      temperature: float = 0.8, **kwargs: Any) -> Any:
    """generate() without its own min_p: it would vanish into **kwargs."""


def _changed_inference(self: Any, *, t3_cond: Any, text_tokens: Any, **kwargs: Any) -> Any:
    """T3.inference without max_new_tokens."""


@pytest.mark.parametrize(("change", "failing"), [
    ("version", "chatterbox_version"), ("perth", "perth_watermarker"),
    ("generate", "patch_targets"), ("inference", "patch_targets"),
    ("from_local", "patch_targets"), ("arch", "sm_120"), ("cuda", "cuda_not_initialized"),
])
def test_the_selfcheck_fails_on_what_the_adapter_relies_on(
        stub: SimpleNamespace, monkeypatch: pytest.MonkeyPatch, change: str,
        failing: str) -> None:
    versions = dict(VERSIONS)
    if change == "version":
        versions["chatterbox-tts"] = "0.1.6"
    elif change == "perth":
        monkeypatch.setattr(stub.perth, "PerthImplicitWatermarker", None)
    elif change == "generate":
        monkeypatch.setattr(stub.cb.ChatterboxTTS, "generate", _changed_generate)
    elif change == "inference":
        monkeypatch.setattr(stub.cb.T3, "inference", _changed_inference)
    elif change == "from_local":
        monkeypatch.setattr(stub.cb.ChatterboxMultilingualTTS, "from_local",
                            classmethod(lambda cls, device, ckpt_dir: None))
    elif change == "arch":
        stub.torch.cuda.arches = ["sm_80", "sm_90"]
    else:
        stub.torch.cuda.initialized = True
    checks = cb.selfcheck("chatterbox", versions=versions.get, environ={})
    assert [name for name, state in states(checks) if state != "pass"] == [failing]


def test_the_selfcheck_stops_when_an_import_fails(stub: SimpleNamespace,
                                                  monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(sys.modules, "chatterbox.mtl_tts", None)
    checks = cb.selfcheck("chatterbox", versions=VERSIONS.get, environ={})
    assert states(checks) == [("imports", "fail")] and "setup-engine.sh" in checks[0]["detail"]
    assert states(cb.selfcheck("nq", environ={})) == [("backend", "fail")]


def test_the_t1_selftest_installs_p3_to_p5_at_class_level_without_cuda(
        stub: SimpleNamespace) -> None:
    instance = stub.cb.T3HuggingfaceBackend(None, None, speech_enc=None, speech_head=None)
    report = cb.run_selftest(versions=VERSIONS.get, environ={})
    assert (report["schema"], report["kind"], report["host"], report["patch_version"],
            report["result"]) == (1, "selftest", "chatterbox", "chatterbox-parity-1", "pass")
    assert states(report["checks"]) == [("imports", "pass"), ("chatterbox_version", "pass"),
                                        ("patch_targets", "pass"), ("class_patches", "pass"),
                                        ("cuda_not_initialized", "pass")]
    assert cp.installed_patches() == {"P3": True, "P4": True, "P5": True}
    # Class level: an instance made before the install gets the patched method.
    assert instance.forward.__func__ is stub.cb.T3HuggingfaceBackend.forward
    assert getattr(instance.forward, "__voxpop_patch__") == f"{cp.PATCH_VERSION}/P3"
    assert stub.torch.backends.cuda.matmul.allow_tf32 is True                  # P1
    assert not stub.torch.cuda.initialized and stub.record == []
    # Run again: everything is already installed, and wrapped once.
    forward = stub.cb.T3HuggingfaceBackend.forward
    assert cb.run_selftest(versions=VERSIONS.get, environ={})["result"] == "pass"
    assert stub.cb.T3HuggingfaceBackend.forward is forward
    assert getattr(forward, "__wrapped__") is cp.original_method(stub.cb.T3HuggingfaceBackend,
                                                                 "forward")


def test_the_selftest_command_prints_one_line_and_exits_5_where_torch_is_missing() -> None:
    out = subprocess.run([sys.executable, "-m", "voxpop_engine.backends.chatterbox",
                          "--selftest"], cwd=ENGINE_DIR, capture_output=True, text=True,
                         timeout=120)
    assert out.returncode == P.EXIT_SELFCHECK_FAILED, out.stderr
    lines = out.stdout.splitlines()
    assert len(lines) == 1
    report = json.loads(lines[0])
    assert (report["kind"], report["result"]) == ("selftest", "fail")
    assert states(report["checks"]) == [("imports", "fail")]
    usage = subprocess.run([sys.executable, "-m", "voxpop_engine.backends.chatterbox"],
                           cwd=ENGINE_DIR, capture_output=True, text=True, timeout=60)
    assert usage.returncode == 2 and usage.stdout == "" and "--selftest" in usage.stderr
