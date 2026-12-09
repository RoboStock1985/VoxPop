"""T0 for the Chatterbox parity patches (SPEC §15.3; §15.12's T0 row), against stub modules.

Stub ``torch``, ``perth`` and ``chatterbox`` modules stand in for the real ones in ``sys.modules``
for one test at a time (monkeypatch puts everything back), so nothing here loads a model, touches
CUDA or takes the lease. The stub classes copy chatterbox 0.1.7's signatures and the parts of its
decode loop the patches touch: ``T3.inference`` (``models/t3/t3.py``), ``T3HuggingfaceBackend``
(``models/t3/inference/t3_hf_backend.py``) and ``generate`` (``tts.py``, ``mtl_tts.py``).

§15.12's T0 row, item by item:
- ``manual_seed`` is the call immediately before ``generate``: ``test_s2_*``;
- P4's formula, the floor of 200 and ``min`` with the request: ``test_p4_*``;
- P6 maps 0 to ``1e-4`` for English only: ``test_p6_*``;
- P7 keys on SHA-256: ``test_p7_*``;
- out-of-range values are refused, never clamped: ``test_out_of_range_*``, ``test_a_missing_*``;
- a text over 350 is refused by the engine: ``test_text_limits_*`` holds this layer's part (the
  host's 1,000 and the declared 350); the engine's own refusal belongs to its scheduler;
- ``TokenHook`` returns ``logits`` unchanged and raises on cancel: ``test_p5_*``;
- patches applied twice wrap once: ``test_patches_applied_twice_wrap_once``.
"""
from __future__ import annotations

import contextlib
import hashlib
import inspect
import json
import subprocess
import sys
import threading
import types
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from voxpop_engine import gpu_worker, protocol, registry
from voxpop_engine.backends import chatterbox_patches as cp

EN = registry.MODELS["chatterbox-en"]
MTL = registry.MODELS["chatterbox-mtl-v2"]
START, STOP = 6561, 6562            # 0.1.7's start and stop speech tokens
ENGINE_DIR = Path(__file__).resolve().parents[1]


# ---------------------------------------------------------------------------
# Stubs
# ---------------------------------------------------------------------------

class Shape:
    """A tensor stand-in with only ``shape``."""

    def __init__(self, *shape: int) -> None:
        self.shape = tuple(shape)


class Token:
    """A one-element tensor stand-in: ``item()``."""

    def __init__(self, value: int) -> None:
        self.value = value

    def item(self) -> int:
        return self.value


class StubTorch(types.ModuleType):
    """``torch`` with only what the patches use: the TF32 flags, ``manual_seed``, ``no_grad``."""

    def __init__(self, record: list[tuple[Any, ...]]) -> None:
        super().__init__("torch")
        self.record = record
        self.__version__ = "0.0+stub"
        self.backends = SimpleNamespace(
            cuda=SimpleNamespace(matmul=SimpleNamespace(allow_tf32=False)),
            cudnn=SimpleNamespace(allow_tf32=False))

    def manual_seed(self, seed: int) -> None:
        self.record.append(("manual_seed", seed))

    @contextlib.contextmanager
    def no_grad(self) -> Any:
        self.record.append(("no_grad", "enter"))
        try:
            yield
        finally:
            self.record.append(("no_grad", "exit"))


def chatterbox_stubs(record: list[tuple[Any, ...]]) -> SimpleNamespace:
    """Fresh stub classes (so a patch never outlives its test), recording into ``record``."""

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
        """0.1.7 builds one for multilingual models only."""

        def __init__(self) -> None:
            self.steps = 0

        def step(self, logits: Any, next_token: Any = None) -> Any:
            self.steps += 1
            return logits

    class T3HuggingfaceBackend:
        def __init__(self, config: Any, llama: Any, *, speech_enc: Any, speech_head: Any,
                     latents_queue: Any = None, logits_queue: Any = None,
                     alignment_stream_analyzer: Any = None) -> None:
            self.config = config
            self.alignment_stream_analyzer = alignment_stream_analyzer

        def forward(self, inputs_embeds: Any, past_key_values: Any = None, use_cache: bool = True,
                    output_attentions: bool = False, output_hidden_states: bool = True,
                    return_dict: bool = True) -> Any:
            record.append(("forward", inputs_embeds, past_key_values, use_cache,
                           output_attentions, output_hidden_states, return_dict))
            return SimpleNamespace(logits=None, past_key_values=(past_key_values or 0) + 1)

        def __call__(self, *args: Any, **kwargs: Any) -> Any:   # nn.Module: forward via the class
            return self.forward(*args, **kwargs)

    class T3:
        """``script`` is what the stub samples, in order; its last token repeats for ever."""

        def __init__(self, script: Any = (STOP,), *, multilingual: bool = False) -> None:
            self.script = list(script)
            self.hp = SimpleNamespace(is_multilingual=multilingual,
                                      start_speech_token=START, stop_speech_token=STOP)
            self.patched_model: Any = None
            self.unchanged: list[bool] = []    # per step: the analyser handed back logits itself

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
            output = self.patched_model(inputs_embeds="cond+bos", past_key_values=None,
                                        use_cache=True, output_attentions=True,
                                        output_hidden_states=True, return_dict=True)
            past = output.past_key_values
            generated, predicted = [START], []
            for i in range(max_new_tokens or 0):
                logits = SimpleNamespace(step=i)
                if self.patched_model.alignment_stream_analyzer is not None:
                    out = self.patched_model.alignment_stream_analyzer.step(
                        logits, next_token=generated[-1])
                    self.unchanged.append(out is logits)
                    logits = out
                token = self.script[min(i, len(self.script) - 1)]
                predicted.append(token)
                generated.append(token)
                if token == STOP:
                    break
                output = self.patched_model(inputs_embeds=token, past_key_values=past,
                                            output_attentions=True, output_hidden_states=True,
                                            return_dict=True)
                past = output.past_key_values
            return predicted

    class Conditionals:
        def __init__(self, source: Any, exaggeration: float = 0.5) -> None:
            self.source, self.exaggeration = source, exaggeration

    class ChatterboxTTS:
        sr = 24000

        def __init__(self, t3: T3, conds: Any = ...) -> None:
            self.t3 = t3
            self.conds = Conditionals("conds.pt") if conds is ... else conds
            self.watermarker = PerthImplicitWatermarker()

        def prepare_conditionals(self, wav_fpath: str, exaggeration: float = 0.5) -> None:
            record.append(("prepare_conditionals", wav_fpath, exaggeration))
            with open(wav_fpath, "rb") as f:
                self.conds = Conditionals(f.read(), exaggeration)

        def generate(self, text: str, repetition_penalty: float = 1.2, min_p: float = 0.05,
                     top_p: float = 1.0, audio_prompt_path: Any = None,
                     exaggeration: float = 0.5, cfg_weight: float = 0.5,
                     temperature: float = 0.8) -> Any:
            record.append(("generate", (text,), {
                "exaggeration": exaggeration, "cfg_weight": cfg_weight,
                "temperature": temperature, "repetition_penalty": repetition_penalty,
                "min_p": min_p, "top_p": top_p}, self.conds))
            if audio_prompt_path:
                self.prepare_conditionals(audio_prompt_path, exaggeration=exaggeration)
            assert self.conds is not None, "Please `prepare_conditionals` first"
            batch = 2 if cfg_weight > 0.0 else 1      # tts.py copies the text for CFG only if > 0
            if batch != 2:
                raise RuntimeError("Sizes of tensors must match (0.1.7's CFG batch bug)")
            speech = self.t3.inference(
                t3_cond=self.conds, text_tokens=Shape(batch, len(text) + 2),  # + start, stop
                max_new_tokens=1000, temperature=temperature, cfg_weight=cfg_weight,
                repetition_penalty=repetition_penalty, min_p=min_p, top_p=top_p)
            return SimpleNamespace(speech_tokens=speech, text=text)

    class ChatterboxMultilingualTTS(ChatterboxTTS):
        def generate(self, text: str, language_id: str,  # type: ignore[override]
                     audio_prompt_path: Any = None, exaggeration: float = 0.5,
                     cfg_weight: float = 0.5, temperature: float = 0.8,
                     repetition_penalty: float = 2.0, min_p: float = 0.05,
                     top_p: float = 1.0) -> Any:
            record.append(("generate", (text, language_id), {
                "exaggeration": exaggeration, "cfg_weight": cfg_weight,
                "temperature": temperature, "repetition_penalty": repetition_penalty,
                "min_p": min_p, "top_p": top_p}, self.conds))
            speech = self.t3.inference(       # mtl_tts.py copies for CFG unconditionally
                t3_cond=self.conds, text_tokens=Shape(2, len(text) + 2), max_new_tokens=1000,
                temperature=temperature, cfg_weight=cfg_weight,
                repetition_penalty=repetition_penalty, min_p=min_p, top_p=top_p)
            return SimpleNamespace(speech_tokens=speech, text=text)

    return SimpleNamespace(
        PerthImplicitWatermarker=PerthImplicitWatermarker,
        AlignmentStreamAnalyzer=AlignmentStreamAnalyzer,
        T3HuggingfaceBackend=T3HuggingfaceBackend, T3=T3, Conditionals=Conditionals,
        ChatterboxTTS=ChatterboxTTS, ChatterboxMultilingualTTS=ChatterboxMultilingualTTS)


def _module(name: str, **attrs: Any) -> types.ModuleType:
    module = types.ModuleType(name)
    module.__dict__.update(attrs)
    return module


@pytest.fixture
def stub(monkeypatch: pytest.MonkeyPatch) -> SimpleNamespace:
    """Stub torch, perth and chatterbox in ``sys.modules`` for this test only."""
    record: list[tuple[Any, ...]] = []
    torch = StubTorch(record)
    cb = chatterbox_stubs(record)
    perth = _module("perth", PerthImplicitWatermarker=cb.PerthImplicitWatermarker)
    modules = {
        "torch": torch,
        "perth": perth,
        "chatterbox": _module("chatterbox"),
        "chatterbox.models": _module("chatterbox.models"),
        "chatterbox.models.t3": _module("chatterbox.models.t3"),
        cp.T3_MODULE: _module(cp.T3_MODULE, T3=cb.T3),
        "chatterbox.models.t3.inference": _module("chatterbox.models.t3.inference"),
        cp.BACKEND_MODULE: _module(cp.BACKEND_MODULE, T3HuggingfaceBackend=cb.T3HuggingfaceBackend),
        "chatterbox.tts": _module("chatterbox.tts", ChatterboxTTS=cb.ChatterboxTTS),
        "chatterbox.mtl_tts": _module("chatterbox.mtl_tts",
                                      ChatterboxMultilingualTTS=cb.ChatterboxMultilingualTTS),
    }
    for name, module in modules.items():
        monkeypatch.setitem(sys.modules, name, module)
    return SimpleNamespace(record=record, torch=torch, perth=perth, cb=cb)


def calls(record: list[tuple[Any, ...]], kind: str) -> list[tuple[Any, ...]]:
    return [r for r in record if r[0] == kind]


def english(stub: SimpleNamespace, script: Any = (11, 12, STOP)) -> Any:
    """A stub English model, with P1 and P3-P5 applied through ``sys.modules``."""
    cp.apply_process_patches()
    return stub.cb.ChatterboxTTS(stub.cb.T3(script))


def multilingual(stub: SimpleNamespace, script: Any = (11, 12, STOP)) -> Any:
    cp.apply_process_patches()
    return stub.cb.ChatterboxMultilingualTTS(stub.cb.T3(script, multilingual=True))


def generate(model: Any, info: registry.ModelInfo = EN, **over: Any) -> cp.ParityCall:
    args: dict[str, Any] = {"text": "Hello there.", "seed": 1234, "params": {},
                            "conds": cp.builtin_conds(model, info.model_key)}
    args.update(over)
    return cp.parity_generate(model, info, **args)


# ---------------------------------------------------------------------------
# The module
# ---------------------------------------------------------------------------

def test_the_patch_set_and_where_it_lives() -> None:
    assert cp.PATCH_VERSION == "chatterbox-parity-1"
    assert cp.PATCH_IDS == ("P1", "P2", "P3", "P4", "P5", "P6", "P7", "S1", "S2", "S3")
    path = Path(cp.__file__)
    assert (path.parent.name, path.name) == ("backends", "chatterbox_patches.py")   # D4, E2
    assert not (path.parents[1] / "hosts" / "chatterbox_patches.py").exists()
    assert "backends/chatterbox_patches.py" in [rel for rel, _ in protocol.worker_module_files()]
    imports = gpu_worker.module_level_imports(path.read_text(encoding="utf-8"))
    assert imports <= set(sys.stdlib_module_names) | gpu_worker.MODULE_LEVEL_ALLOWED


IMPORT_CHECK = r'''
import json, sys
import voxpop_engine.backends.chatterbox_patches
print(json.dumps(sorted(m for m in sys.modules
                        if m.split(".")[0] in ("torch", "chatterbox", "perth", "transformers"))))
'''


def test_importing_it_imports_no_model_library() -> None:
    out = subprocess.run([sys.executable, "-c", IMPORT_CHECK], cwd=ENGINE_DIR,
                         capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stderr
    assert json.loads(out.stdout) == []


# ---------------------------------------------------------------------------
# P1, P2
# ---------------------------------------------------------------------------

def test_p1_turns_tf32_on(stub: SimpleNamespace) -> None:
    flags = stub.torch.backends
    assert not flags.cuda.matmul.allow_tf32 and not flags.cudnn.allow_tf32
    applied = cp.apply_process_patches()
    assert applied.tf32 is True and applied.patch_version == cp.PATCH_VERSION
    assert flags.cuda.matmul.allow_tf32 is True and flags.cudnn.allow_tf32 is True
    assert cp.enable_tf32() is True and cp.enable_tf32(stub.torch) is True
    assert stub.record == []            # flags only: no model, no call


def test_p2_moves_the_watermarker_to_cuda_after_each_load(stub: SimpleNamespace) -> None:
    for model in (english(stub), multilingual(stub)):
        assert model.watermarker.perth_net.device.type == "cpu"
        assert cp.watermarker_to_device(model) == "cuda"
        assert model.watermarker.perth_net.device.type == "cuda"
    assert calls(stub.record, "perth_to") == [("perth_to", "cuda")] * 2
    model = english(stub)
    model.watermarker.perth_net = SimpleNamespace(to=lambda device: SimpleNamespace(device="cuda:0"))
    assert cp.watermarker_to_device(model) == "cuda"


def test_p2_the_load_fails_without_perths_implicit_watermarker(
        stub: SimpleNamespace, monkeypatch: pytest.MonkeyPatch) -> None:
    model = english(stub)
    monkeypatch.setattr(stub.perth, "PerthImplicitWatermarker", None)
    with pytest.raises(cp.PatchError, match="PerthImplicitWatermarker is None"):
        cp.watermarker_to_device(model)
    with pytest.raises(cp.PatchError, match="PerthImplicitWatermarker is None"):
        cp.apply_model_patches(model, EN)
    assert model.watermarker.perth_net.device.type == "cpu"
    assert stub.record == []            # not moved, and no warm-up
    with pytest.raises(cp.PatchError, match="PerthImplicitWatermarker is None"):
        cp.require_perth(SimpleNamespace(PerthImplicitWatermarker=None))
    monkeypatch.setitem(sys.modules, "perth", None)
    with pytest.raises(cp.PatchError, match="perth can't be imported"):
        cp.require_perth()
    model.watermarker = SimpleNamespace()               # not Perth's watermarker
    with pytest.raises(cp.PatchError, match="no perth_net"):
        cp.watermarker_to_device(model, perth=SimpleNamespace(PerthImplicitWatermarker=object))


# ---------------------------------------------------------------------------
# P3, P4
# ---------------------------------------------------------------------------

def test_p3_forward_never_asks_for_attention_weights(stub: SimpleNamespace) -> None:
    backend_cls = stub.cb.T3HuggingfaceBackend
    original = backend_cls.forward
    cp.apply_process_patches()
    assert backend_cls.forward is not original
    assert cp.original_method(backend_cls, "forward") is original
    backend = backend_cls(None, None, speech_enc=None, speech_head=None)
    backend(inputs_embeds="x", past_key_values=None, use_cache=True, output_attentions=True,
            output_hidden_states=True, return_dict=True)
    backend.forward("y", 3, False, True)                 # positionally
    backend.forward("z")                                  # not passed
    assert calls(stub.record, "forward") == [("forward", "x", None, True, False, True, True),
                                             ("forward", "y", 3, False, False, True, True),
                                             ("forward", "z", None, True, False, True, True)]


@pytest.mark.parametrize(("text_tokens", "requested", "applied"), [
    (1, 1000, 200),          # the floor
    (24, 1000, 200),         # 192: the floor
    (25, 1000, 200),
    (26, 1000, 208),         # 26 x 8
    (100, 1000, 800),
    (125, 1000, 1000),
    (126, 1000, 1000),       # 1,008: min with the request
    (400, 1000, 1000),
    (100, 500, 500),         # never more than asked
    (10, 150, 150),          # even below the floor
])
def test_p4_formula(text_tokens: int, requested: int, applied: int) -> None:
    assert cp.capped_max_new_tokens(text_tokens, requested) == applied


def test_p4_caps_t3_inference_by_the_text_tokens_as_passed(stub: SimpleNamespace) -> None:
    cp.apply_process_patches()
    t3 = stub.cb.T3((STOP,))
    lines: list[str] = []
    with cp.watching(cp.CallWatch(log=lines.append)) as watch:
        t3.inference(t3_cond=None, text_tokens=Shape(2, 26), max_new_tokens=1000)
    assert (watch.text_tokens, watch.max_new_tokens_requested,
            watch.max_new_tokens_applied) == (26, 1000, 208)
    assert lines == ["chatterbox: T3.inference: text_tokens=26 -> max_new_tokens 1000 -> 208 "
                     "(capped)"]
    t3.inference(t3_cond=None, text_tokens=Shape(1, 26), max_new_tokens=1000)  # batch axis
    t3.inference(t3_cond=None, text_tokens=Shape(2, 200), max_new_tokens=1000)
    t3.inference(t3_cond=None, text_tokens=None, max_new_tokens=1000)      # passed through
    t3.inference(t3_cond=None, text_tokens=Shape(2, 26), max_new_tokens=0)
    t3.inference(t3_cond=None, text_tokens=Shape(2, 26))
    assert [c[1] for c in calls(stub.record, "inference")] == [208, 208, 1000, 1000, 0, None]


# ---------------------------------------------------------------------------
# P5: TokenHook
# ---------------------------------------------------------------------------

def test_p5_token_hook_returns_logits_unchanged_and_follows_runs() -> None:
    lines: list[str] = []
    watch = cp.CallWatch(log=lines.append)
    hook = cp.TokenHook(watch)
    assert watch.hooks == [hook] and watch.speech_tokens == 0
    stream = [START] + [5] * 12 + [7, Token(7), 8, None]
    for token in stream:
        logits = object()
        assert hook.step(logits, next_token=token) is logits
    assert hook.step("logits") == "logits"
    assert hook.steps == len(stream) + 1 == 18
    assert (hook.max_run, hook.long_runs, hook.cancelled) == (12, 1, False)
    assert (watch.speech_tokens, watch.max_token_run, watch.hit_token_cap) == (18, 12, None)
    assert lines == ["chatterbox: token 5 repeated 10 times in a row (log only; nothing changed)",
                     "chatterbox: the run of token 5 ended at 12"]
    watch.note_cap(14, 1000, 72)
    assert watch.progress == 0.25 and watch.hit_token_cap is False
    for _ in range(60):
        hook.step(None)
    assert watch.progress == 1.0 and watch.hit_token_cap is True


def test_p5_token_hook_raises_at_the_step_after_the_cancel_flag() -> None:
    flag = threading.Event()
    hook = cp.TokenHook(cp.CallWatch(should_stop=flag.is_set))
    for token in (START, 1, 2):
        hook.step("logits", next_token=token)
    flag.set()
    with pytest.raises(cp.GenerationCancelled) as info:
        hook.step("logits", next_token=3)
    exc = info.value
    assert isinstance(exc, protocol.CommandCancelled) and exc.at == "section"
    assert exc.steps == hook.steps == 3 and hook.cancelled
    assert str(exc) == "generation cancelled after 3 speech tokens"

    def ctx_step(watch: cp.CallWatch) -> None:          # as ctx.step() does once cancelled
        if watch.speech_tokens == 2:
            raise protocol.CommandCancelled("section")

    hook = cp.TokenHook(cp.CallWatch(on_step=ctx_step))
    hook.step("logits", next_token=START)
    with pytest.raises(cp.GenerationCancelled) as info:
        hook.step("logits", next_token=1)
    assert info.value.steps == 2 and isinstance(info.value.__cause__, protocol.CommandCancelled)
    lone = cp.TokenHook()                                 # no call: counts, never cancels
    for _ in range(3):
        lone.step("logits", next_token=1)
    assert (lone.steps, lone.max_run) == (3, 3)


def test_p5_installs_a_hook_only_where_0_1_7_has_no_analyser(stub: SimpleNamespace) -> None:
    cp.apply_process_patches()
    backend_cls = stub.cb.T3HuggingfaceBackend
    plain = backend_cls(None, None, speech_enc=None, speech_head=None)
    assert isinstance(plain.alignment_stream_analyzer, cp.TokenHook)
    assert plain.alignment_stream_analyzer.watch is None
    analyser = stub.cb.AlignmentStreamAnalyzer()
    kept = backend_cls(None, None, speech_enc=None, speech_head=None,
                       alignment_stream_analyzer=analyser)
    assert kept.alignment_stream_analyzer is analyser
    assert cp.current_watch() is None
    with cp.watching(cp.CallWatch()) as watch:
        assert cp.current_watch() is watch
        bound = backend_cls(None, None, speech_enc=None, speech_head=None)
    assert cp.current_watch() is None
    assert bound.alignment_stream_analyzer.watch is watch
    assert watch.hooks == [bound.alignment_stream_analyzer]


# ---------------------------------------------------------------------------
# P6
# ---------------------------------------------------------------------------

def test_p6_maps_cfg_weight_0_to_1e_4_for_english_only() -> None:
    assert cp.cfg_weight_applied("chatterbox-en", 0.0) == 1e-4
    assert cp.cfg_weight_applied("chatterbox-en", -0.0) == 1e-4
    for value in (1e-5, 0.05, 0.35, 1.0):
        assert cp.cfg_weight_applied("chatterbox-en", value) == value
    for value in (0.0, 0.35):
        assert cp.cfg_weight_applied("chatterbox-mtl-v2", value) == value
    kwargs, resolved = cp.generate_kwargs(EN, {"cfg_weight": 0})
    assert kwargs["cfg_weight"] == 1e-4 and resolved["cfg_weight"] == 0.0
    kwargs, resolved = cp.generate_kwargs(MTL, {"cfg_weight": 0.0})
    assert kwargs["cfg_weight"] == 0.0 == resolved["cfg_weight"]


def test_p6_lets_cfg_weight_0_run_on_the_english_model(stub: SimpleNamespace) -> None:
    model = english(stub)
    with pytest.raises(RuntimeError, match="CFG batch bug"):      # what P6 works around
        model.generate("Hello.", cfg_weight=0.0)
    call = generate(model, text="Hello.", params={"cfg_weight": 0.0})
    assert call.kwargs["cfg_weight"] == 1e-4 and call.params_resolved["cfg_weight"] == 0.0
    assert (call.telemetry["cfg_weight_requested"],
            call.telemetry["cfg_weight_applied"]) == (0.0, 1e-4)
    assert "cfg_weight 0.0 applied as 0.0001 (0.1.7's CFG batch bug)" in call.notes


# ---------------------------------------------------------------------------
# P7
# ---------------------------------------------------------------------------

def test_p7_keys_on_the_reference_files_sha256(stub: SimpleNamespace, tmp_path: Path) -> None:
    model = english(stub)
    builtin = cp.builtin_conds(model, EN.model_key)
    assert (builtin.ref_sha256, builtin.key, builtin.fresh) == (None, (EN.model_key, "builtin"),
                                                                False)
    first, copy, other = tmp_path / "r01.wav", tmp_path / "copy.wav", tmp_path / "r02.wav"
    first.write_bytes(b"RIFF one")
    copy.write_bytes(b"RIFF one")
    other.write_bytes(b"RIFF two")
    cache = cp.ConditionalsCache()

    entry, hit = cache.prepare(model, EN.model_key, first, exaggeration=0.5, owner="v_1:aa")
    assert not hit and entry.fresh and entry.conds.source == b"RIFF one"
    assert entry.ref_sha256 == cp.reference_sha256(first) == hashlib.sha256(b"RIFF one").hexdigest()
    assert entry.key == (EN.model_key, entry.ref_sha256) and entry.prepare_s >= 0.0
    assert calls(stub.record, "prepare_conditionals") == [("prepare_conditionals", str(first), 0.5)]

    same, hit = cache.prepare(model, EN.model_key, copy, owner="v_2:bb")   # same bytes
    assert hit and same is entry and not entry.fresh and entry.owners == {"v_1:aa", "v_2:bb"}
    two, hit = cache.prepare(model, EN.model_key, other)
    assert not hit and two is not entry
    other_model, hit = cache.prepare(model, MTL.model_key, first)            # another model
    assert not hit and other_model is not entry
    first.write_bytes(b"RIFF one, edited")                                    # same path
    edited, hit = cache.prepare(model, EN.model_key, first)
    assert not hit and edited is not entry and edited.ref_sha256 != entry.ref_sha256
    assert len(calls(stub.record, "prepare_conditionals")) == 4
    assert cache.get(EN.model_key, entry.ref_sha256) is entry and len(cache) == 4
    assert (EN.model_key, edited.ref_sha256) in cache

    assert cp.activate_conds(model, EN.model_key, edited) is False    # computed for this voice
    assert model.conds is edited.conds
    assert cp.activate_conds(model, EN.model_key, edited) is True
    assert cp.activate_conds(model, EN.model_key, builtin) is True and model.conds is builtin.conds
    with pytest.raises(cp.PatchError, match="prepared for chatterbox-mtl-v2"):
        cp.activate_conds(model, EN.model_key, other_model)
    with pytest.raises(cp.PatchError):
        cp.activate_conds(model, EN.model_key, "conds")              # type: ignore[arg-type]

    assert cache.release("v_1:aa") == [] and entry.owners == {"v_2:bb"}
    assert cache.release("v_2:bb") == [entry]
    assert cache.get(EN.model_key, entry.ref_sha256) is None
    assert cache.forget(EN.model_key, two.ref_sha256) is two
    assert cache.drop_model(MTL.model_key) == [other_model]
    assert cache.entries() == [edited] and cache.entries(MTL.model_key) == []
    cache.clear()
    assert len(cache) == 0
    model.conds = None
    with pytest.raises(cp.PatchError, match="without built-in conditionals"):
        cp.builtin_conds(model, EN.model_key)


# ---------------------------------------------------------------------------
# S1 and the refusals
# ---------------------------------------------------------------------------

def test_s1_the_parity_sampler_defaults() -> None:
    assert dict(cp.SAMPLER_DEFAULTS) == {"temperature": 0.8, "repetition_penalty": 1.2,
                                         "min_p": 0.08, "top_p": 0.92}
    for model in (EN, MTL):
        assert {k: model.param(k).default for k in cp.SAMPLER_DEFAULTS} == dict(cp.SAMPLER_DEFAULTS)
        kwargs, resolved = cp.generate_kwargs(model, None)
        assert kwargs == {"exaggeration": 0.5, "cfg_weight": 0.35, **cp.SAMPLER_DEFAULTS}
        assert list(kwargs) == list(cp.GENERATE_KWARGS) and resolved["seed"] is None
    assert cp.generate_args(EN, "Hi.", {}) == ("Hi.",)
    _, resolved = cp.generate_kwargs(MTL, {"language_id": "fr"})
    assert cp.generate_args(MTL, "Salut.", resolved) == ("Salut.", "fr")


def test_s1_every_sampler_value_is_passed_so_no_library_default_applies(
        stub: SimpleNamespace) -> None:
    model = english(stub)
    generate(model, params={"temperature": 1.1})
    sent = calls(stub.record, "generate")[0][2]
    assert sent == {"exaggeration": 0.5, "cfg_weight": 0.35, "temperature": 1.1,
                    "repetition_penalty": 1.2, "min_p": 0.08, "top_p": 0.92}
    library = inspect.signature(stub.cb.ChatterboxTTS.generate).parameters
    assert (library["min_p"].default, library["top_p"].default) == (0.05, 1.0)


@pytest.mark.parametrize(("key", "value"), [
    ("exaggeration", -0.01), ("exaggeration", 1.01), ("cfg_weight", -0.05), ("cfg_weight", 1.5),
    ("temperature", 0.0), ("temperature", 2.01), ("repetition_penalty", 0.99),
    ("repetition_penalty", 2.5), ("min_p", -0.1), ("min_p", 1.1), ("top_p", 0.05),
    ("top_p", 1.01), ("temperature", float("nan")), ("top_p", float("inf")), ("min_p", True),
    ("exaggeration", "0.5"), ("top_k", 50),
])
def test_out_of_range_values_are_refused_never_clamped(stub: SimpleNamespace, key: str,
                                                       value: Any) -> None:
    model = english(stub)
    before = model.conds
    with pytest.raises(protocol.HostError) as info:
        generate(model, params={key: value})
    err = info.value
    assert err.code == "bad_request"
    assert (err.details["field"], err.details["param"]) == ("params", key)
    assert stub.record == [] and model.conds is before        # nothing reached torch or the model


def test_range_ends_pass_through_exactly() -> None:
    for model in (EN, MTL):
        for spec in model.params:
            if spec.type != "float":
                continue
            for value in (spec.min, spec.max):
                kwargs, resolved = cp.generate_kwargs(model, {spec.key: value})
                assert resolved[spec.key] == value
                p6 = model is EN and spec.key == "cfg_weight" and value == 0.0
                assert kwargs[spec.key] == (cp.CFG_EPSILON if p6 else value)
    with pytest.raises(protocol.HostError) as info:
        cp.generate_kwargs(EN, {"temperature": 2.5})
    assert info.value.details == {"field": "params", "param": "temperature", "min": 0.05,
                                  "max": 2.0}
    with pytest.raises(protocol.HostError) as info:
        cp.generate_kwargs(EN, ["not", "an", "object"])          # type: ignore[arg-type]
    assert info.value.code == "bad_request"


@pytest.mark.parametrize("seed", [None, -1, 2**32, True, 1.5, "7"])
def test_a_missing_or_bad_seed_is_refused(stub: SimpleNamespace, seed: Any) -> None:
    model = english(stub)
    with pytest.raises(protocol.HostError) as info:
        generate(model, seed=seed)
    assert info.value.code == "bad_request" and info.value.details["field"] == "seed"
    with pytest.raises(protocol.HostError):
        cp.seeded_generate(model, ("Hello.",), {}, seed=seed, torch=stub.torch)
    assert stub.record == []


def test_text_limits_the_host_holds_1000_and_the_engine_350(stub: SimpleNamespace,
                                                            tmp_path: Path) -> None:
    model = english(stub)
    for text, details in (("x" * 1001, {"field": "text", "limit_chars": 1000}),
                          ("", {"field": "text"}), ("  \n", {"field": "text"}),
                          (None, {"field": "text"})):
        with pytest.raises(protocol.HostError) as info:
            generate(model, text=text)
        assert info.value.code == "bad_request" and info.value.details == details
    assert stub.record == []
    for n in (351, 1000):           # past the engine's 350: only the engine refuses those
        assert generate(model, text="y" * n).args == ("y" * n,)
    assert cp.HOST_MAX_CHARS == EN.max_chars == MTL.max_chars == 1000
    for key in ("chatterbox-en", "chatterbox-mtl-v2"):
        assert registry.capability_facts(key)["safe_chars"] == cp.ENGINE_SAFE_CHARS == 350
    parser = protocol.CommandParser.for_host("chatterbox", fake=False, tmp_dir=tmp_path)

    def line(n: int, text: str) -> bytes:
        return json.dumps({"cmd": "tts.generate", "req_id": f"c:{n}", "model_key": EN.model_key,
                           "voice_key": None, "text": text, "language": "en", "seed": 1,
                           "params": {}, "out_wav": str(tmp_path / f"t{n}.wav")}).encode() + b"\n"

    assert parser.parse(line(1, "z" * 351))["text"] == "z" * 351
    with pytest.raises(protocol.HostError) as info:
        parser.parse(line(2, "z" * 1001))
    assert info.value.details == {"field": "text", "limit_chars": 1000}


# ---------------------------------------------------------------------------
# S2, S3
# ---------------------------------------------------------------------------

def test_s2_manual_seed_is_the_call_immediately_before_generate(stub: SimpleNamespace,
                                                                tmp_path: Path) -> None:
    model = english(stub)
    ref = tmp_path / "r01.wav"
    ref.write_bytes(b"RIFF r01")
    voice, _ = cp.ConditionalsCache().prepare(model, EN.model_key, ref)
    model.conds = "another voice"
    text = "It was a bright cold day in April."
    call = generate(model, text=text, seed=1234567, params={"exaggeration": 0.7}, conds=voice)
    record = stub.record
    kinds = [r[0] for r in record]
    at = kinds.index("generate")
    assert record[at - 1] == ("manual_seed", 1234567)
    assert record[at - 2] == ("no_grad", "enter") and record[-1] == ("no_grad", "exit")
    assert kinds.count("manual_seed") == 1 and kinds.count("generate") == 1
    assert kinds.index("prepare_conditionals") < at - 2
    assert record[at][1] == (text,) and record[at][3] is voice.conds     # P7 before the seed
    assert record[at][2]["exaggeration"] == 0.7
    assert call.seed == 1234567 and call.wav.text == text and call.args == (text,)
    assert call.telemetry["conds_cache_hit"] is False       # computed for this voice
    assert generate(model, conds=voice).telemetry["conds_cache_hit"] is True

    record.clear()
    cp.seeded_generate(model, ("Hi.",), {"cfg_weight": 0.5}, seed=2**32 - 1, torch=stub.torch)
    at = [r[0] for r in record].index("generate")
    assert record[at - 2:at] == [("no_grad", "enter"), ("manual_seed", 2**32 - 1)]
    record.clear()
    cp.seeded_generate(model, ("Hi.",), {"cfg_weight": 0.5}, seed=0)    # torch from sys.modules
    assert ("manual_seed", 0) in record


def test_s3_warms_up_once_loaded_with_the_builtin_conditionals(stub: SimpleNamespace) -> None:
    model = english(stub)
    done = cp.apply_model_patches(model, EN)
    assert (done.model_key, done.watermark_device) == (EN.model_key, "cuda")
    assert done.builtin.conds.source == "conds.pt" and done.builtin.ref_sha256 is None
    assert done.warmup_s >= 0.0
    kinds = [r[0] for r in stub.record]
    assert kinds.index("perth_to") < kinds.index("no_grad") < kinds.index("generate")
    assert "manual_seed" not in kinds and stub.record[-1] == ("no_grad", "exit")
    warm = calls(stub.record, "generate")[0]
    assert warm[1] == ("Warming up.",) and warm[3] is done.builtin.conds
    assert (warm[2]["exaggeration"], warm[2]["cfg_weight"]) == (0.5, 0.5)

    model.conds = "a voice"
    cp.warm_up(model, EN, conds=done.builtin)
    assert model.conds is done.builtin.conds
    mtl = multilingual(stub)
    cp.apply_model_patches(mtl, MTL)
    assert calls(stub.record, "generate")[-1][1] == ("Warming up.", "en")
    count = len(calls(stub.record, "generate"))
    assert cp.apply_model_patches(english(stub), EN, warmup=False).warmup_s == 0.0
    assert len(calls(stub.record, "generate")) == count


def test_s3_a_failed_warm_up_fails_the_load_and_a_cancel_stops_it(
        stub: SimpleNamespace, monkeypatch: pytest.MonkeyPatch) -> None:
    model = english(stub)

    def out_of_memory(*args: Any, **kwargs: Any) -> None:
        raise RuntimeError("CUDA out of memory")

    monkeypatch.setattr(model, "generate", out_of_memory)
    with pytest.raises(RuntimeError, match="out of memory"):
        cp.apply_model_patches(model, EN)
    assert stub.record[-1] == ("no_grad", "exit")
    with pytest.raises(cp.GenerationCancelled):            # a cancelled load
        cp.apply_model_patches(english(stub, script=[42]), EN, should_stop=lambda: True)


# ---------------------------------------------------------------------------
# Applied twice, class level, refused targets
# ---------------------------------------------------------------------------

def test_patches_applied_twice_wrap_once(stub: SimpleNamespace) -> None:
    t3_cls, backend_cls = stub.cb.T3, stub.cb.T3HuggingfaceBackend

    def targets() -> dict[str, Any]:
        return {"P3": backend_cls.forward, "P4": t3_cls.inference, "P5": backend_cls.__init__}

    originals = targets()
    assert cp.installed_patches() == {"P3": False, "P4": False, "P5": False}
    lines: list[str] = []
    first = cp.apply_process_patches(log=lines.append)
    assert first.classes == {"P3": "installed", "P4": "installed", "P5": "installed"}
    assert len(lines) == 3
    wrapped = targets()
    second = cp.apply_process_patches(log=lines.append)
    assert second.classes == {"P3": "already", "P4": "already", "P5": "already"}
    assert cp.install_class_patches(log=lines.append) == second.classes
    assert len(lines) == 3 and targets() == wrapped
    for pid, wrapper in targets().items():
        assert wrapper is wrapped[pid] and wrapper is not originals[pid]
        assert wrapper.__wrapped__ is originals[pid]             # one layer, the original under it
        assert getattr(wrapper, "__voxpop_original__") is originals[pid]
        assert getattr(wrapper, "__voxpop_patch__") == f"chatterbox-parity-1/{pid}"
        assert not hasattr(originals[pid], "__voxpop_patch__")
        assert inspect.signature(wrapper) == inspect.signature(originals[pid])
    assert cp.original_method(t3_cls, "inference") is originals["P4"]
    assert cp.installed_patches() == {"P3": True, "P4": True, "P5": True}
    assert cp.target_problems() == []

    model = stub.cb.ChatterboxTTS(t3_cls((1, 1, STOP)))
    log: list[str] = []
    call = generate(model, text="Hi.", seed=3, log=log.append)
    assert sum("T3.inference" in line for line in log) == 1       # P4 ran once
    assert call.telemetry["speech_tokens"] == 3                    # one hook
    assert sum(r[4] is True for r in calls(stub.record, "forward")) == 0


def test_patches_are_class_level(stub: SimpleNamespace) -> None:
    t3 = stub.cb.T3((STOP,))
    backend = stub.cb.T3HuggingfaceBackend(None, None, speech_enc=None, speech_head=None)
    cp.apply_process_patches()                          # after the instances exist
    assert "inference" not in vars(t3) and "forward" not in vars(backend)
    t3.inference(t3_cond=None, text_tokens=Shape(2, 26), max_new_tokens=1000)
    backend(inputs_embeds="x", output_attentions=True)
    assert calls(stub.record, "inference")[-1] == ("inference", 208)
    assert calls(stub.record, "forward")[-1][4] is False


def test_install_refuses_targets_that_changed_and_patches_nothing(
        stub: SimpleNamespace, monkeypatch: pytest.MonkeyPatch) -> None:
    t3_cls, backend_cls = stub.cb.T3, stub.cb.T3HuggingfaceBackend

    class NewBackend:
        def __init__(self, config: Any, llama: Any, *, speech_enc: Any, speech_head: Any,
                     alignment_stream_analyzer: Any = None) -> None:
            self.alignment_stream_analyzer = alignment_stream_analyzer

        def forward(self, inputs_embeds: Any, past_key_values: Any = None) -> None:
            return None

    before = t3_cls.inference
    with pytest.raises(cp.PatchError,
                       match="P3: NewBackend.forward takes no 'output_attentions' keyword"):
        cp.install_class_patches(t3_cls, NewBackend)
    assert t3_cls.inference is before
    assert cp.installed_patches(t3_cls, NewBackend) == {"P3": False, "P4": False, "P5": False}

    class NoInference:
        pass

    assert cp.target_problems(NoInference, backend_cls) == ["P4: NoInference.inference is missing"]

    class OldInit:
        forward = backend_cls.forward

        def __init__(self, config: Any, llama: Any) -> None:
            pass

    assert cp.target_problems(t3_cls, OldInit) == [
        "P5: OldInit.__init__ takes no 'alignment_stream_analyzer' keyword"]

    def foreign(self: Any, *args: Any, **kwargs: Any) -> None:
        pass

    foreign.__voxpop_patch__ = "chatterbox-parity-0/P4"      # type: ignore[attr-defined]
    monkeypatch.setattr(t3_cls, "inference", foreign)
    with pytest.raises(cp.PatchError, match="already carries the patch chatterbox-parity-0/P4"):
        cp.install_class_patches()
    assert cp.installed_patches()["P3"] is False
    monkeypatch.setitem(sys.modules, cp.T3_MODULE, None)
    with pytest.raises(cp.PatchError, match="can't be imported"):
        cp.apply_process_patches()


# ---------------------------------------------------------------------------
# A whole generation against the stubs
# ---------------------------------------------------------------------------

def test_a_generation_reports_the_engine_block(stub: SimpleNamespace) -> None:
    model = english(stub, script=[42] * 15 + [STOP])
    log: list[str] = []
    call = generate(model, seed=99, log=log.append, tf32=True, watermark_device="cuda")
    t = call.telemetry
    assert set(cp.ENGINE_TELEMETRY_FIELDS) <= set(t)
    assert t == {"max_new_tokens_requested": 1000, "max_new_tokens_applied": 200,  # 14 x 8 = 112
                 "speech_tokens": 16, "hit_token_cap": False, "max_token_run": 15,
                 "cfg_weight_requested": 0.35, "cfg_weight_applied": 0.35,
                 "conds_cache_hit": True, "tf32": True, "watermark_device": "cuda",
                 "patch_version": "chatterbox-parity-1"}
    assert call.notes == ["max_new_tokens capped 1000 → 200", "longest same-token run 15"]
    assert call.wav.speech_tokens == [42] * 15 + [STOP]
    assert model.t3.unchanged == [True] * 16                       # the hook kept every logits
    forwards = calls(stub.record, "forward")
    assert len(forwards) == 16 and all(r[4] is False for r in forwards)       # P3 every time
    assert log == [
        "chatterbox: T3.inference: text_tokens=14 -> max_new_tokens 1000 -> 200 (capped)",
        "chatterbox: token 42 repeated 10 times in a row (log only; nothing changed)",
        "chatterbox: the run of token 42 was still going at 15 when the call ended"]
    assert cp.current_watch() is None


def test_a_runaway_hits_the_token_cap(stub: SimpleNamespace) -> None:
    model = english(stub, script=[42])                  # never stops
    call = generate(model, seed=5)
    t = call.telemetry
    assert (t["max_new_tokens_applied"], t["speech_tokens"], t["hit_token_cap"],
            t["max_token_run"]) == (200, 200, True, 199)
    assert "hit the token cap at 200 speech tokens: a likely runaway" in call.notes
    assert len(call.wav.speech_tokens) == 200


def test_a_cancel_stops_the_generation_at_the_next_token(stub: SimpleNamespace) -> None:
    model = english(stub, script=[42])
    cancel = threading.Event()

    def progress(watch: cp.CallWatch) -> None:
        if watch.speech_tokens == 5:
            cancel.set()                                 # the host's cancel arrives at token 5

    log: list[str] = []
    with pytest.raises(cp.GenerationCancelled) as info:
        generate(model, should_stop=cancel.is_set, on_step=progress, log=log.append)
    exc = info.value
    assert isinstance(exc, protocol.CommandCancelled) and exc.at == "section" and exc.steps == 5
    assert len(calls(stub.record, "forward")) == 1 + 5    # stopped before sampling a sixth
    assert log[-1] == "chatterbox: generation cancelled after 5 speech tokens"
    assert stub.record[-1] == ("no_grad", "exit") and cp.current_watch() is None

    def ctx_step(watch: cp.CallWatch) -> None:
        if (watch.speech_tokens or 0) >= 3:
            raise protocol.CommandCancelled("section")

    with pytest.raises(cp.GenerationCancelled) as info:
        generate(model, on_step=ctx_step)
    assert info.value.steps == 3


def test_the_multilingual_model_keeps_its_analyser_and_skips_p6(stub: SimpleNamespace) -> None:
    model = multilingual(stub, script=[42] * 3 + [STOP])
    call = generate(model, MTL, text="Bonjour.", seed=11,
                    params={"language_id": "fr", "cfg_weight": 0.0})
    assert call.args == ("Bonjour.", "fr")
    assert calls(stub.record, "generate")[-1][1] == ("Bonjour.", "fr")
    t = call.telemetry
    assert (t["cfg_weight_requested"], t["cfg_weight_applied"]) == (0.0, 0.0)
    assert (t["speech_tokens"], t["hit_token_cap"], t["max_token_run"]) == (None, None, None)
    assert (t["max_new_tokens_requested"], t["max_new_tokens_applied"]) == (1000, 200)
    assert isinstance(model.t3.patched_model.alignment_stream_analyzer,
                      stub.cb.AlignmentStreamAnalyzer)
