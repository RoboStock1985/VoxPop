"""Chatterbox parity patches P1-P7 and settings S1-S3 (SPEC §15.3; plan D4: ``backends/``).

ChapterStream's Chatterbox server (``tools/chatterbox_server/server.py``) changes chatterbox 0.1.7
at run time. VoxPop's parity host makes the same changes, all from this module, so the two produce
the same takes. ``PATCH_VERSION`` names the set; every take records it (§12), and any change to
P1-P7 or S1-S3 changes it and needs a golden regression run (§15.10).

| Id | What | Where VoxPop applies it |
|---|---|---|
| P1 | TF32 for matmul and cuDNN | :func:`enable_tf32`, in ``load`` before the first model is built |
| P2 | the Perth watermarker on CUDA | :func:`watermarker_to_device`, after each model loads |
| P3 | ``T3HuggingfaceBackend.forward`` never returns attention weights | class level, once |
| P4 | ``T3.inference``'s ``max_new_tokens`` capped by the text's length | class level, once |
| P5 | :class:`TokenHook` where 0.1.7 has no alignment analyser (English) | class level, once |
| P6 | English ``cfg_weight <= 0`` becomes ``1e-4`` (0.1.7's CFG batch bug) | :func:`cfg_weight_applied` |
| P7 | conditionals prepared once per (model key, reference SHA-256) | :class:`ConditionalsCache` |
| S1 | the sampler defaults (temperature 0.8, repetition 1.2, min_p 0.08, top_p 0.92) | :func:`generate_kwargs` |
| S2 | ``torch.manual_seed(seed)`` immediately before ``generate`` | :func:`seeded_generate` |
| S3 | a warm-up call after the load, with the built-in conditionals | :func:`warm_up` |

How the adapter (``backends/chatterbox.py``) uses it:

- ``load``: :func:`apply_process_patches` (P1, then P3-P5; idempotent) before the model is built,
  then :func:`apply_model_patches` (P2, the built-in conditionals, S3) once it is.
- ``voice.prepare``: :meth:`ConditionalsCache.prepare` (P7).
- ``tts.generate``: :func:`parity_generate`: the text and parameter checks (refused, never
  clamped), P7's ``model.conds``, P6, S1, then S2 under a :class:`CallWatch` that P4 and P5 report
  into; it returns §15.4's engine telemetry.

A worker-side module (§8.15): only the standard library and ``voxpop_engine`` at module level.
torch, chatterbox and perth are imported inside the functions that need them (or passed in, as the
T0 tests do with stubs), and nothing here creates a CUDA context.
"""
from __future__ import annotations

import contextlib
import contextvars
import functools
import hashlib
import importlib
import inspect
import os
import threading
import time
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import TYPE_CHECKING, Any, Final

from ..protocol import CommandCancelled, HostError, log_line
from ..registry import SEED_MAX, SEED_MIN, ParamError

if TYPE_CHECKING:          # typing only
    from ..registry import ModelInfo

PATCH_VERSION: Final = "chatterbox-parity-1"
PATCH_IDS: Final = ("P1", "P2", "P3", "P4", "P5", "P6", "P7", "S1", "S2", "S3")
CLASS_PATCHES: Final = ("P3", "P4", "P5")

# The classes P3-P5 patch, in chatterbox 0.1.7.
T3_MODULE: Final = "chatterbox.models.t3.t3"
BACKEND_MODULE: Final = "chatterbox.models.t3.inference.t3_hf_backend"

# P4 (ChapterStream server.py:138-201): never more than 8 speech tokens per text token, never
# fewer than 200, and never more than the caller asked for. 0.1.7's generate always asks 1,000
# (tts.py:249).
SPEECH_TOKENS_PER_TEXT_TOKEN: Final = 8
MIN_NEW_TOKENS: Final = 200
LIBRARY_MAX_NEW_TOKENS: Final = 1000

# P5 (server.py:203-274): a same-token run this long is logged (log only).
RUN_LOG_THRESHOLD: Final = 10

# P6 (server.py:413-426): the English model only.
ENGLISH_MODEL: Final = "chatterbox-en"
CFG_EPSILON: Final = 1e-4

# S1 (server.py:340-362; §15.7): the parity sampler defaults. The library's own min_p and top_p
# are 0.05 and 1.0 (tts.py:212-213), so every call passes all four explicitly.
SAMPLER_DEFAULTS: Final[Mapping[str, float]] = MappingProxyType(
    {"temperature": 0.8, "repetition_penalty": 1.2, "min_p": 0.08, "top_p": 0.92})
# generate()'s keyword arguments, in §15.4's order; each comes from the model's ParamSpecs.
GENERATE_KWARGS: Final = ("exaggeration", "cfg_weight", "temperature", "repetition_penalty",
                          "min_p", "top_p")

# S3 (server.py:284-295).
WARMUP_TEXT: Final = "Warming up."
WARMUP_KWARGS: Final[Mapping[str, float]] = MappingProxyType(
    {"exaggeration": 0.5, "cfg_weight": 0.5})
WARMUP_LANGUAGE: Final = "en"          # a multilingual model's generate() needs a language_id

# P7: prepare_conditionals' exaggeration when the caller gives none (0.1.7's default and the
# ParamSpec default). generate() re-applies each call's own exaggeration (tts.py), so it doesn't
# change the output.
DEFAULT_EXAGGERATION: Final = 0.5
BUILTIN_VOICE: Final = "builtin"       # P7's key for a model's own conditionals (conds.pt)

# §15.4 step 1 and §15.8: the host's hard limit; the engine holds texts to 350.
HOST_MAX_CHARS: Final = 1000
ENGINE_SAFE_CHARS: Final = 350

# §8.9.3 ``precision`` of a model run with P1's TF32.
PRECISION: Final = "fp32_tf32"

# §15.4 step 6: the engine block a tts.generate reports (engine_telemetry adds patch_version).
ENGINE_TELEMETRY_FIELDS: Final = (
    "max_new_tokens_requested", "max_new_tokens_applied", "speech_tokens", "hit_token_cap",
    "max_token_run", "cfg_weight_requested", "cfg_weight_applied", "conds_cache_hit", "tf32",
    "watermark_device")

_MARK: Final = "__voxpop_patch__"          # on a wrapper: "<PATCH_VERSION>/<patch id>"
_ORIGINAL: Final = "__voxpop_original__"   # on a wrapper: the method it wraps
_INSTALL_LOCK: Final = threading.Lock()

# (patch id, class, attribute, the keyword parameters the attribute must take)
_TARGETS: Final = (
    ("P3", "backend", "forward", ("output_attentions",)),
    ("P4", "t3", "inference", ("text_tokens", "max_new_tokens")),
    ("P5", "backend", "__init__", ("alignment_stream_analyzer",)),
)


class PatchError(RuntimeError):
    """A patch can't be applied: a target is missing or has changed, or Perth's implicit
    watermarker isn't there. A ``load`` that meets one fails; nothing is half-patched."""


class GenerationCancelled(CommandCancelled):
    """P5: :class:`TokenHook` stopped a generation at a token step, because the host's cancel flag
    was set (§8.11.1, ``at: "section"``). It is a ``CommandCancelled``, so the host loop
    synchronises the GPU and reports ``cancelled`` even if the adapter lets it through (§15.4)."""

    def __init__(self, steps: int = 0) -> None:
        super().__init__("section")
        self.steps = steps

    def __str__(self) -> str:
        return f"generation cancelled after {self.steps} speech tokens"


# ---------------------------------------------------------------------------
# The current call: what P4 and P5 report into (one generate at a time, main thread)
# ---------------------------------------------------------------------------

_WATCH: Final[contextvars.ContextVar[CallWatch | None]] = contextvars.ContextVar(
    "voxpop_chatterbox_watch", default=None)


def _emit(message: str, log: Callable[[str], None] | None = None) -> None:
    """One log line: to ``log``, else the current call's log, else stderr (§8.4). Logging never
    breaks a call."""
    if log is None:
        watch = _WATCH.get()
        log = watch.log if watch is not None and watch.log is not None else log_line
    try:
        log(message)
    except Exception:          # noqa: BLE001 - a log line is never worth a failed take
        pass


class CallWatch:
    """One ``generate`` as the patches see it.

    - ``should_stop()`` is the host's cancel flag (``lambda: ctx.cancel_requested``):
      :class:`TokenHook` checks it at every token and raises :class:`GenerationCancelled` at the
      first step after it is set.
    - ``on_step(watch)``, when given, runs after each counted token (progress). A
      ``CommandCancelled`` it raises, from ``ctx.step()`` say, becomes ``GenerationCancelled``.
    - P4 records ``max_new_tokens`` requested and applied; P5's hooks count tokens and runs.
    """

    def __init__(self, *, should_stop: Callable[[], bool] | None = None,
                 on_step: Callable[[CallWatch], Any] | None = None,
                 log: Callable[[str], None] | None = None) -> None:
        self.should_stop = should_stop
        self.on_step = on_step
        self.log = log
        self.hooks: list[TokenHook] = []
        self.text_tokens: int | None = None
        self.max_new_tokens_requested: int | None = None
        self.max_new_tokens_applied: int | None = None

    def stop_requested(self) -> bool:
        return self.should_stop is not None and bool(self.should_stop())

    def note_cap(self, text_tokens: int, requested: Any, applied: Any) -> None:
        """P4's inputs and output for this call."""
        self.text_tokens = text_tokens
        self.max_new_tokens_requested = requested
        self.max_new_tokens_applied = applied

    @property
    def speech_tokens(self) -> int | None:
        """The steps P5's hook counted; None when no hook was installed (an analyser model)."""
        return sum(h.steps for h in self.hooks) if self.hooks else None

    @property
    def max_token_run(self) -> int | None:
        return max(h.max_run for h in self.hooks) if self.hooks else None

    @property
    def hit_token_cap(self) -> bool | None:
        """The token count reached P4's applied cap: a likely runaway."""
        if not self.hooks or self.max_new_tokens_applied is None:
            return None
        return any(h.steps >= self.max_new_tokens_applied for h in self.hooks)

    @property
    def progress(self) -> float | None:
        steps, cap = self.speech_tokens, self.max_new_tokens_applied
        if steps is None or not cap:
            return None
        return min(1.0, steps / cap)

    def finish(self) -> None:
        for hook in self.hooks:
            hook.finish()


@contextlib.contextmanager
def watching(watch: CallWatch) -> Iterator[CallWatch]:
    """Make ``watch`` the current call for P4 and P5 while the block runs."""
    token = _WATCH.set(watch)
    try:
        yield watch
    finally:
        try:
            watch.finish()
        finally:
            _WATCH.reset(token)


def current_watch() -> CallWatch | None:
    return _WATCH.get()


# ---------------------------------------------------------------------------
# P5: TokenHook
# ---------------------------------------------------------------------------

def _token_id(token: Any) -> Any:
    """0.1.7 passes the last sampled token as an int; a tensor is read with ``item()``."""
    item = getattr(token, "item", None)
    return item() if callable(item) else token


class TokenHook:
    """P5: stands in for the alignment analyser 0.1.7 builds only for multilingual models.

    ``T3.inference`` calls ``step(logits, next_token=<the last token sampled>)`` once per token
    whenever ``patched_model.alignment_stream_analyzer`` is set. The hook counts the steps, follows
    same-token runs (a run of ``RUN_LOG_THRESHOLD`` or more is logged: log only), and raises
    :class:`GenerationCancelled` at the first step after the host's cancel flag is set. It returns
    ``logits`` itself, unchanged, every time.
    """

    def __init__(self, watch: CallWatch | None = None, *,
                 threshold: int = RUN_LOG_THRESHOLD) -> None:
        self.watch = watch
        self.threshold = threshold
        self.steps = 0
        self.run = 0
        self.run_token: Any = None
        self.max_run = 0
        self.long_runs = 0
        self.cancelled = False
        self._in_long_run = False
        if watch is not None:
            watch.hooks.append(self)

    def step(self, logits: Any, next_token: Any = None) -> Any:
        watch = self.watch
        if watch is not None and watch.stop_requested():
            self.cancelled = True
            raise GenerationCancelled(self.steps)
        self.steps += 1
        if next_token is not None:
            self._see(_token_id(next_token))
        if watch is not None and watch.on_step is not None:
            try:
                watch.on_step(watch)
            except GenerationCancelled:
                self.cancelled = True
                raise
            except CommandCancelled as exc:
                self.cancelled = True
                raise GenerationCancelled(self.steps) from exc
        return logits

    def _see(self, token: Any) -> None:
        if self.run and token == self.run_token:
            self.run += 1
        else:
            self._run_ended()
            self.run_token, self.run = token, 1
        if self.run > self.max_run:
            self.max_run = self.run
        if self.run >= self.threshold and not self._in_long_run:
            self._in_long_run = True
            self.long_runs += 1
            self._log(f"chatterbox: token {token} repeated {self.run} times in a row "
                      "(log only; nothing changed)")

    def _run_ended(self) -> None:
        if self._in_long_run:
            self._log(f"chatterbox: the run of token {self.run_token} ended at {self.run}")
            self._in_long_run = False

    def finish(self) -> None:
        """The call is over: report a long run that was still going."""
        if self._in_long_run:
            self._log(f"chatterbox: the run of token {self.run_token} was still going at "
                      f"{self.run} when the call ended")
            self._in_long_run = False

    def _log(self, message: str) -> None:
        _emit(message, self.watch.log if self.watch is not None else None)


# ---------------------------------------------------------------------------
# P3-P5: class-level patches, once per process
# ---------------------------------------------------------------------------

def _mark(pid: str) -> str:
    return f"{PATCH_VERSION}/{pid}"


def target_classes(t3_cls: type | None = None,
                   backend_cls: type | None = None) -> tuple[type, type]:
    """``T3`` and ``T3HuggingfaceBackend``: the ones given, else imported from chatterbox."""
    try:
        if t3_cls is None:
            t3_cls = importlib.import_module(T3_MODULE).T3
        if backend_cls is None:
            backend_cls = importlib.import_module(BACKEND_MODULE).T3HuggingfaceBackend
    except (ImportError, AttributeError) as exc:
        raise PatchError(f"the patch targets can't be imported: {type(exc).__name__}: {exc}"
                         ) from None
    return t3_cls, backend_cls


def target_problems(t3_cls: type | None = None, backend_cls: type | None = None) -> list[str]:
    """What stops P3-P5 from installing: a target that's missing, has lost a parameter, or
    carries another patch. Empty when all three can install (the T1 self-test reports this)."""
    classes = dict(zip(("t3", "backend"), target_classes(t3_cls, backend_cls)))
    problems: list[str] = []
    for pid, role, attr, needed in _TARGETS:
        cls = classes[role]
        where = f"{cls.__name__}.{attr}"
        func = getattr(cls, attr, None)
        if not callable(func):
            problems.append(f"{pid}: {where} is missing")
            continue
        mark = getattr(func, _MARK, None)
        if mark is not None and mark != _mark(pid):
            problems.append(f"{pid}: {where} already carries the patch {mark}")
            continue
        try:
            params = inspect.signature(func).parameters
        except (TypeError, ValueError) as exc:
            problems.append(f"{pid}: {where} has no readable signature ({exc})")
            continue
        for name in needed:
            param = params.get(name)
            if param is None or param.kind in (inspect.Parameter.POSITIONAL_ONLY,
                                               inspect.Parameter.VAR_POSITIONAL,
                                               inspect.Parameter.VAR_KEYWORD):
                problems.append(f"{pid}: {where} takes no {name!r} keyword")
    return problems


def _wrap(pid: str, original: Callable[..., Any], wrapper: Callable[..., Any]) -> Callable[..., Any]:
    functools.update_wrapper(wrapper, original)       # __wrapped__ = original, the signature
    setattr(wrapper, _MARK, _mark(pid))
    setattr(wrapper, _ORIGINAL, original)             # as ChapterStream's do, keep the original
    return wrapper


def _positional_index(func: Callable[..., Any], name: str) -> int | None:
    """Where ``name`` sits among ``func``'s positional parameters, ``self`` excluded."""
    try:
        params = list(inspect.signature(func).parameters.values())
    except (TypeError, ValueError):
        return None
    names = [p.name for p in params
             if p.kind in (inspect.Parameter.POSITIONAL_ONLY,
                           inspect.Parameter.POSITIONAL_OR_KEYWORD)][1:]
    return names.index(name) if name in names else None


def _forward_without_attentions(original: Callable[..., Any]) -> Callable[..., Any]:
    """P3 (server.py:114-136): 0.1.7's decode loop asks for attention weights at every token and
    never reads them; asking for none is faster and changes no logit."""
    index = _positional_index(original, "output_attentions")

    def forward(self: Any, *args: Any, **kwargs: Any) -> Any:
        if index is not None and len(args) > index:
            args = (*args[:index], False, *args[index + 1:])
        else:
            kwargs["output_attentions"] = False
        return original(self, *args, **kwargs)

    return _wrap("P3", original, forward)


def capped_max_new_tokens(text_tokens: int, requested: int) -> int:
    """P4's formula: ``min(requested, max(200, round(text_tokens * 8)))``. ``text_tokens`` is
    ``text_tokens.shape[-1]`` as passed: the start and stop tokens included (the CFG copy is on
    the batch axis)."""
    return min(requested, max(MIN_NEW_TOKENS, round(text_tokens * SPEECH_TOKENS_PER_TEXT_TOKEN)))


def _inference_capped(original: Callable[..., Any]) -> Callable[..., Any]:
    """P4 (server.py:138-201): only tightens ``max_new_tokens``, and only when ``text_tokens`` and
    a non-zero ``max_new_tokens`` are passed by keyword, as 0.1.7's generate does."""

    def inference(self: Any, *args: Any, **kwargs: Any) -> Any:
        text_tokens = kwargs.get("text_tokens")
        requested = kwargs.get("max_new_tokens")
        if text_tokens is not None and requested:
            n = int(text_tokens.shape[-1])
            applied = capped_max_new_tokens(n, requested)
            kwargs["max_new_tokens"] = applied
            watch = _WATCH.get()
            if watch is not None:
                watch.note_cap(n, requested, applied)
            _emit(f"chatterbox: T3.inference: text_tokens={n} -> max_new_tokens {requested} -> "
                  f"{applied}" + (" (capped)" if applied < requested else " (no reduction)"))
        return original(self, *args, **kwargs)

    return _wrap("P4", original, inference)


def _init_with_token_hook(original: Callable[..., Any]) -> Callable[..., Any]:
    """P5 (server.py:203-274): where 0.1.7 builds no alignment analyser (the English model), put
    a :class:`TokenHook` in its place, bound to the current call. 0.1.7 builds a new backend for
    every ``T3.inference``, so every call gets a fresh hook."""

    def __init__(self: Any, *args: Any, **kwargs: Any) -> None:
        original(self, *args, **kwargs)
        if getattr(self, "alignment_stream_analyzer", None) is None:
            self.alignment_stream_analyzer = TokenHook(_WATCH.get())

    return _wrap("P5", original, __init__)


_WRAPPERS: Final[dict[str, Callable[[Callable[..., Any]], Callable[..., Any]]]] = {
    "P3": _forward_without_attentions, "P4": _inference_capped, "P5": _init_with_token_hook}


def install_class_patches(t3_cls: type | None = None, backend_cls: type | None = None, *,
                          log: Callable[[str], None] | None = None) -> dict[str, str]:
    """P3, P4 and P5, at class level. Idempotent: a target that already carries its patch is
    left alone, so applying the set twice wraps once. All three targets are checked before any
    is changed. Returns ``{patch id: "installed" | "already"}``."""
    t3_cls, backend_cls = target_classes(t3_cls, backend_cls)
    classes = {"t3": t3_cls, "backend": backend_cls}
    with _INSTALL_LOCK:
        problems = target_problems(t3_cls, backend_cls)
        if problems:
            raise PatchError("the parity patches can't be installed: " + "; ".join(problems))
        result: dict[str, str] = {}
        for pid, role, attr, _ in _TARGETS:
            cls = classes[role]
            current = getattr(cls, attr)
            if getattr(current, _MARK, None) == _mark(pid):
                result[pid] = "already"
                continue
            setattr(cls, attr, _WRAPPERS[pid](current))
            result[pid] = "installed"
            _emit(f"chatterbox: {pid} installed on {cls.__name__}.{attr} ({PATCH_VERSION})", log)
        return result


def installed_patches(t3_cls: type | None = None,
                      backend_cls: type | None = None) -> dict[str, bool]:
    """Which of P3-P5 the classes carry."""
    classes = dict(zip(("t3", "backend"), target_classes(t3_cls, backend_cls)))
    return {pid: getattr(getattr(classes[role], attr, None), _MARK, None) == _mark(pid)
            for pid, role, attr, _ in _TARGETS}


def original_method(cls: type, attr: str) -> Callable[..., Any]:
    """The method a P3-P5 wrapper holds, or the attribute itself when it isn't patched."""
    func = getattr(cls, attr)
    return getattr(func, _ORIGINAL, func)


# ---------------------------------------------------------------------------
# P1 and P2
# ---------------------------------------------------------------------------

def _torch(torch: Any) -> Any:
    if torch is None:
        import torch               # inside the function only (§8.15)
    return torch


def enable_tf32(torch: Any = None) -> bool:
    """P1 (server.py:56-63): TF32 for matmul and cuDNN. Global flags: no CUDA context. Returns
    the flags as read back (§15.4's ``tf32``)."""
    torch = _torch(torch)
    torch.backends.cuda.matmul.allow_tf32 = True
    torch.backends.cudnn.allow_tf32 = True
    return bool(torch.backends.cuda.matmul.allow_tf32) and bool(torch.backends.cudnn.allow_tf32)


def require_perth(perth: Any = None) -> Any:
    """P2's precondition: ``perth.PerthImplicitWatermarker`` exists. Without it the output would
    not carry the Perth watermark (§15.8), so the load fails."""
    if perth is None:
        try:
            import perth           # inside the function only (§8.15)
        except ImportError as exc:
            raise PatchError(f"perth can't be imported ({exc}); the output must carry the Perth "
                             "watermark") from None
    marker_cls = getattr(perth, "PerthImplicitWatermarker", None)
    if marker_cls is None:
        raise PatchError("perth.PerthImplicitWatermarker is None, so the output would carry no "
                         "Perth watermark; the model is not loaded (P2)")
    return marker_cls


def _device_type(value: Any) -> str | None:
    if value is None:
        return None
    kind = getattr(value, "type", None)
    if isinstance(kind, str):
        return kind
    return str(value).split(":")[0]


def watermarker_to_device(model: Any, *, device: str = "cuda", perth: Any = None) -> str:
    """P2 (server.py:100-112, :331-332): move the Perth network to ``device`` after the model
    loads; chatterbox builds it on the CPU. Returns the device type it is on (§15.4's
    ``watermark_device``)."""
    require_perth(perth)
    marker = getattr(model, "watermarker", None)
    net = getattr(marker, "perth_net", None)
    if net is None:
        raise PatchError("the model's watermarker has no perth_net to move (P2)")
    marker.perth_net = net.to(device)
    return _device_type(getattr(marker.perth_net, "device", None)) or device.split(":")[0]


# ---------------------------------------------------------------------------
# P6, S1 and the checks: refused, never clamped (§0 rule 3)
# ---------------------------------------------------------------------------

def cfg_weight_applied(model_key: str, requested: float) -> float:
    """P6 (server.py:413-426): on the English model a ``cfg_weight`` of 0 or less crashes
    0.1.7 (its generate skips the CFG copy that T3.inference always expects), so it becomes
    ``1e-4``. Every other value, and every other model, is passed as requested."""
    if model_key == ENGLISH_MODEL and requested <= 0.0:
        return CFG_EPSILON
    return requested


def check_text(text: Any, limit: int = HOST_MAX_CHARS) -> str:
    """§15.4 step 1: 1 to ``limit`` characters, else ``bad_request``. The engine holds texts to
    ``ENGINE_SAFE_CHARS`` (§15.8); this is the host's own backstop."""
    if not isinstance(text, str) or not text.strip():
        raise HostError("bad_request", f"text must be 1 to {limit} characters",
                        details={"field": "text"})
    if len(text) > limit:
        raise HostError("bad_request",
                        f"text is {len(text)} characters; the host takes at most {limit}",
                        details={"field": "text", "limit_chars": limit})
    return text


def check_seed(seed: Any) -> int:
    """§15.5: every call is seeded, 0 to 2**32 - 1. A missing or bad seed is ``bad_request``."""
    if seed is None:
        raise HostError("bad_request", "seed is required: every Chatterbox call is seeded",
                        details={"field": "seed"})
    if isinstance(seed, bool) or not isinstance(seed, int):
        raise HostError("bad_request", "seed must be an integer", details={"field": "seed"})
    if not SEED_MIN <= seed <= SEED_MAX:
        raise HostError("bad_request", f"seed must be between {SEED_MIN} and {SEED_MAX}",
                        details={"field": "seed", "min": SEED_MIN, "max": SEED_MAX})
    return seed


def generate_kwargs(model: ModelInfo, params: Mapping[str, Any] | None
                    ) -> tuple[dict[str, Any], dict[str, Any]]:
    """S1 and P6: ``generate()``'s keyword arguments and the resolved parameters.

    ``params`` are checked against the model's ParamSpecs (§8.6): an unknown key, a wrong type or
    a value out of range is ``bad_request``, never clamped. Absent values take the §15.7 defaults
    (S1), and all six are always passed, so the library's own defaults never apply. P6 is the
    one documented change; the resolved parameters keep the requested value.
    """
    raw: Any = {} if params is None else params
    if isinstance(raw, Mapping):
        raw = dict(raw)
    try:
        resolved = model.validate_params(raw)
    except ParamError as exc:
        extra = {k: v for k, v in exc.details.items() if k != "field"}
        raise HostError("bad_request", str(exc),
                        details={"field": "params", "param": exc.key, **extra}) from None
    missing = [k for k in GENERATE_KWARGS if k not in resolved]
    if missing:
        raise PatchError(f"{model.model_key} has no ParamSpec for {missing}")
    kwargs = {k: resolved[k] for k in GENERATE_KWARGS}
    kwargs["cfg_weight"] = cfg_weight_applied(model.model_key, resolved["cfg_weight"])
    return kwargs, resolved


def generate_args(model: ModelInfo, text: str, resolved: Mapping[str, Any]) -> tuple[Any, ...]:
    """``generate()``'s positional arguments: ``(text,)``, or ``(text, language_id)`` for a model
    with a ``language_id`` parameter (``chatterbox-mtl-v2``, §15.4 step 4)."""
    if model.param("language_id") is not None:
        return (text, resolved["language_id"])
    return (text,)


# ---------------------------------------------------------------------------
# P7: conditionals keyed by (model key, the reference file's SHA-256)
# ---------------------------------------------------------------------------

def reference_sha256(path: str | os.PathLike[str]) -> str:
    """The SHA-256 of the reference file's bytes: an edited reference is a new conditioning."""
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


@dataclass(eq=False)
class PreparedConds:
    """One voice's conditionals for one model (P7). ``ref_sha256`` is None for the model's own
    built-in conditionals. ``fresh`` is true from a prepare that computed them until the first
    generate uses them; ``owners`` are the voice keys holding the entry."""
    model_key: str
    ref_sha256: str | None
    exaggeration: float | None
    conds: Any
    prepare_s: float = 0.0
    fresh: bool = False
    owners: set[str] = field(default_factory=set)

    @property
    def key(self) -> tuple[str, str]:
        return (self.model_key, self.ref_sha256 or BUILTIN_VOICE)


def builtin_conds(model: Any, model_key: str) -> PreparedConds:
    """The conditionals the model loaded with (``conds.pt``): the built-in voice, which S3's
    warm-up and every call without a voice use."""
    conds = getattr(model, "conds", None)
    if conds is None:
        raise PatchError(f"{model_key} loaded without built-in conditionals")
    return PreparedConds(model_key, None, None, conds)


def activate_conds(model: Any, model_key: str, prepared: PreparedConds) -> bool:
    """P7 before ``generate``: ``model.conds = <the cached object>``. Returns ``conds_cache_hit``:
    true unless these conditionals were computed for this call's voice and not used before."""
    if not isinstance(prepared, PreparedConds):
        raise PatchError("a generate needs P7's prepared conditionals")
    if prepared.model_key != model_key:
        raise PatchError(f"conditionals prepared for {prepared.model_key} can't be used by "
                         f"{model_key}")
    hit = not prepared.fresh
    prepared.fresh = False
    model.conds = prepared.conds
    return hit


class ConditionalsCache:
    """P7: ``prepare_conditionals`` runs once per (model key, reference SHA-256).

    ChapterStream re-prepared whenever the voice changed; VoxPop's ``voice.prepare`` prepares
    once and keeps the result. Keying on the file's bytes, not its path, means a copy of the same
    reference reuses the conditionals and an edited one never does. Voice keys own entries, so
    the host's LRU eviction (``forget_voice``) can :meth:`release` them.
    """

    def __init__(self, *, clock: Callable[[], float] = time.monotonic) -> None:
        self._entries: dict[tuple[str, str], PreparedConds] = {}
        self._clock = clock

    def __len__(self) -> int:
        return len(self._entries)

    def __contains__(self, key: object) -> bool:
        return key in self._entries

    def get(self, model_key: str, ref_sha256: str) -> PreparedConds | None:
        return self._entries.get((model_key, ref_sha256))

    def entries(self, model_key: str | None = None) -> list[PreparedConds]:
        return [e for e in self._entries.values() if model_key in (None, e.model_key)]

    def prepare(self, model: Any, model_key: str, ref_path: str | os.PathLike[str], *,
                exaggeration: float = DEFAULT_EXAGGERATION,
                owner: str | None = None) -> tuple[PreparedConds, bool]:
        """The conditionals for ``ref_path`` on this model, and whether they were cached. A miss
        runs ``model.prepare_conditionals(<file>, exaggeration=...)`` and keeps ``model.conds``."""
        digest = reference_sha256(ref_path)
        entry = self._entries.get((model_key, digest))
        if entry is not None:
            entry.fresh = False
            if owner is not None:
                entry.owners.add(owner)
            return entry, True
        start = self._clock()
        model.prepare_conditionals(os.fspath(ref_path), exaggeration=exaggeration)
        conds = getattr(model, "conds", None)
        if conds is None:
            raise PatchError("prepare_conditionals left model.conds unset")
        entry = PreparedConds(model_key, digest, exaggeration, conds,
                              prepare_s=round(max(0.0, self._clock() - start), 3), fresh=True,
                              owners=set() if owner is None else {owner})
        self._entries[entry.key] = entry
        return entry, False

    def release(self, owner: str) -> list[PreparedConds]:
        """A voice key let go (the host evicted or forgot it): drop the entries nobody holds."""
        dropped: list[PreparedConds] = []
        for key, entry in list(self._entries.items()):
            if owner in entry.owners:
                entry.owners.discard(owner)
                if not entry.owners:
                    dropped.append(self._entries.pop(key))
        return dropped

    def forget(self, model_key: str, ref_sha256: str) -> PreparedConds | None:
        return self._entries.pop((model_key, ref_sha256), None)

    def drop_model(self, model_key: str) -> list[PreparedConds]:
        """The model was unloaded: its conditionals go with it."""
        keys = [k for k in self._entries if k[0] == model_key]
        return [self._entries.pop(k) for k in keys]

    def clear(self) -> None:
        self._entries.clear()


# ---------------------------------------------------------------------------
# S2 and S3
# ---------------------------------------------------------------------------

def seeded_generate(model: Any, args: tuple[Any, ...], kwargs: Mapping[str, Any], *, seed: Any,
                    torch: Any = None) -> Any:
    """S2 (server.py:436-441): under ``torch.no_grad()``, ``torch.manual_seed(seed)`` and then,
    with nothing in between, ``model.generate(*args, **kwargs)``."""
    seed = check_seed(seed)
    torch = _torch(torch)
    with torch.no_grad():
        torch.manual_seed(seed)
        return model.generate(*args, **kwargs)


def warm_up(model: Any, model_info: ModelInfo, *, torch: Any = None,
            conds: PreparedConds | None = None, should_stop: Callable[[], bool] | None = None,
            log: Callable[[str], None] | None = None,
            clock: Callable[[], float] = time.monotonic) -> float:
    """S3 (server.py:284-295): ``generate("Warming up.", exaggeration=0.5, cfg_weight=0.5)``
    with the built-in conditionals, under ``torch.no_grad()``, inside ``load`` and its lease.
    Unseeded, as in ChapterStream: every real call is seeded, so it can't change a take. A
    failure is the load's failure. Returns the seconds it took."""
    if conds is not None:
        activate_conds(model, model_info.model_key, conds)
    args: tuple[Any, ...] = ((WARMUP_TEXT, WARMUP_LANGUAGE)
                             if model_info.param("language_id") is not None else (WARMUP_TEXT,))
    torch = _torch(torch)
    start = clock()
    with watching(CallWatch(should_stop=should_stop, log=log)), torch.no_grad():
        model.generate(*args, **WARMUP_KWARGS)
    return round(max(0.0, clock() - start), 3)


# ---------------------------------------------------------------------------
# The whole set: load and generate
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ProcessPatches:
    """What :func:`apply_process_patches` applied."""
    tf32: bool
    classes: dict[str, str]
    patch_version: str = PATCH_VERSION


def apply_process_patches(*, torch: Any = None, t3_cls: type | None = None,
                          backend_cls: type | None = None,
                          log: Callable[[str], None] | None = None) -> ProcessPatches:
    """``load``, before the first model is built: P1, then P3-P5 at class level. Idempotent."""
    tf32 = enable_tf32(torch)
    classes = install_class_patches(t3_cls, backend_cls, log=log)
    return ProcessPatches(tf32=tf32, classes=classes)


@dataclass
class ModelPatches:
    """What :func:`apply_model_patches` did to one loaded model."""
    model_key: str
    watermark_device: str
    builtin: PreparedConds
    warmup_s: float


def apply_model_patches(model: Any, model_info: ModelInfo, *, torch: Any = None,
                        perth: Any = None, warmup: bool = True, device: str = "cuda",
                        should_stop: Callable[[], bool] | None = None,
                        log: Callable[[str], None] | None = None) -> ModelPatches:
    """``load``, once the model is built: P2, the built-in conditionals for P7, then S3."""
    watermark_device = watermarker_to_device(model, device=device, perth=perth)
    builtin = builtin_conds(model, model_info.model_key)
    warmup_s = (warm_up(model, model_info, torch=torch, conds=builtin, should_stop=should_stop,
                        log=log) if warmup else 0.0)
    return ModelPatches(model_info.model_key, watermark_device, builtin, warmup_s)


def engine_telemetry(watch: CallWatch, *, cfg_requested: float, cfg_applied: float,
                     conds_cache_hit: bool | None, tf32: bool | None = None,
                     watermark_device: str | None = None) -> dict[str, Any]:
    """§15.4 step 6's engine block (``ENGINE_TELEMETRY_FIELDS``), plus ``patch_version``."""
    return {
        "max_new_tokens_requested": watch.max_new_tokens_requested,
        "max_new_tokens_applied": watch.max_new_tokens_applied,
        "speech_tokens": watch.speech_tokens,
        "hit_token_cap": watch.hit_token_cap,
        "max_token_run": watch.max_token_run,
        "cfg_weight_requested": cfg_requested,
        "cfg_weight_applied": cfg_applied,
        "conds_cache_hit": conds_cache_hit,
        "tf32": tf32,
        "watermark_device": watermark_device,
        "patch_version": PATCH_VERSION,
    }


def call_notes(telemetry: Mapping[str, Any]) -> list[str]:
    """§8.9.3 ``notes``: the patch facts a take must record."""
    notes: list[str] = []
    requested = telemetry.get("max_new_tokens_requested")
    applied = telemetry.get("max_new_tokens_applied")
    if requested is not None and applied is not None and applied < requested:
        notes.append(f"max_new_tokens capped {requested} → {applied}")
    if telemetry.get("cfg_weight_requested") != telemetry.get("cfg_weight_applied"):
        notes.append(f"cfg_weight {telemetry.get('cfg_weight_requested')} applied as "
                     f"{telemetry.get('cfg_weight_applied')} (0.1.7's CFG batch bug)")
    if telemetry.get("hit_token_cap"):
        notes.append(f"hit the token cap at {telemetry.get('speech_tokens')} speech tokens: "
                     "a likely runaway")
    run = telemetry.get("max_token_run")
    if run is not None and run >= RUN_LOG_THRESHOLD:
        notes.append(f"longest same-token run {run}")
    return notes


@dataclass
class ParityCall:
    """One :func:`parity_generate`: the library's output (on the device, untouched) and what was
    applied."""
    wav: Any
    seed: int
    args: tuple[Any, ...]
    kwargs: dict[str, Any]
    params_resolved: dict[str, Any]
    telemetry: dict[str, Any]
    notes: list[str]


def parity_generate(model: Any, model_info: ModelInfo, *, text: Any, seed: Any,
                    params: Mapping[str, Any] | None, conds: PreparedConds, torch: Any = None,
                    should_stop: Callable[[], bool] | None = None,
                    on_step: Callable[[CallWatch], Any] | None = None,
                    log: Callable[[str], None] | None = None, tf32: bool | None = None,
                    watermark_device: str | None = None) -> ParityCall:
    """§15.4 steps 1, 3 and 4, with every patch: the text (1 to 1,000 characters), the seed and
    the parameters are checked first (refused, never clamped); then P7 sets ``model.conds``,
    P6 and S1 build the arguments, and S2 seeds and calls ``generate`` while P4 and P5 report
    into a :class:`CallWatch`. A cancel raises :class:`GenerationCancelled`. The caller
    synchronises, converts and writes the audio (steps 5 and 6)."""
    text = check_text(text, model_info.max_chars)
    seed = check_seed(seed)
    kwargs, resolved = generate_kwargs(model_info, params)
    args = generate_args(model_info, text, resolved)
    conds_cache_hit = activate_conds(model, model_info.model_key, conds)
    watch = CallWatch(should_stop=should_stop, on_step=on_step, log=log)
    with watching(watch):
        try:
            wav = seeded_generate(model, args, kwargs, seed=seed, torch=torch)
        except GenerationCancelled as exc:
            _emit(f"chatterbox: {exc}", log)
            raise
    telemetry = engine_telemetry(watch, cfg_requested=resolved["cfg_weight"],
                                 cfg_applied=kwargs["cfg_weight"],
                                 conds_cache_hit=conds_cache_hit, tf32=tf32,
                                 watermark_device=watermark_device)
    return ParityCall(wav=wav, seed=seed, args=args, kwargs=kwargs, params_resolved=resolved,
                      telemetry=telemetry, notes=call_notes(telemetry))
