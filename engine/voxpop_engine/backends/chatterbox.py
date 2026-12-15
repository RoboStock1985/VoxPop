"""The Chatterbox parity adapter (SPEC §15.2-§15.6, §15.9, §15.12; §8.7; plan D4: ``backends/``).

The real backend of the ``chatterbox`` host. :func:`create_adapter` builds a
:class:`ChatterboxAdapter` at start-up step 8 (§8.3); :class:`gpu_worker.TtsHost` drives it. Every
parity change to chatterbox 0.1.7 comes from :mod:`.chatterbox_patches` (``PATCH_VERSION``
``chatterbox-parity-1``); this module only drives the library with them.

| Command | What the adapter does |
|---|---|
| ``load`` | the pinned snapshot checked; P1 and P3-P5 (idempotent), then ``from_local(<snapshot>, "cuda")`` and never ``from_pretrained``; P2, the built-in conditionals and the S3 warm-up. The voice-conversion model is never loaded (§15.2) |
| ``voice.prepare`` | one reference file, decoded, then P7: ``prepare_conditionals`` once per (model, the file's SHA-256) |
| ``tts.generate`` | :func:`chatterbox_patches.parity_generate`: the text (1 to 1,000 characters), seed and parameters checked, refused and never clamped; P7's ``model.conds``; P6 and S1; ``no_grad``, ``manual_seed`` and at once ``generate``. Then the GPU is synchronised and the samples come back as float32, unchanged, at ``model.sr`` (§15.4 step 5) |

§15.4's engine block (``chatterbox_patches.ENGINE_TELEMETRY_FIELDS`` plus ``patch_version``) is
returned as :attr:`ChatterboxGenerated.engine` and logged as one line per take; its notable facts
are the take's ``notes`` (§8.9.3).

T1 (§9.7.2, §15.12):

- :func:`selfcheck` is ``gpu_worker --selfcheck``'s real-mode backend check. It imports what
  ``load`` imports and reports the versions, checks the patch targets and the library calls
  against 0.1.7's signatures, ``sm_120`` among torch's architectures, and that torch has no CUDA
  context afterwards. It opens no weights, builds no model and takes no lease.
- ``python -m voxpop_engine.backends.chatterbox --selftest`` is §15.12's T1 self-test: the
  targets, then P1 and P3-P5 installed at class level (twice: the second install changes
  nothing), then no CUDA context. It prints one JSON line and exits 0 or 5. It needs only the
  standard library and the environment's own packages.

A worker-side module (§8.15): the standard library, numpy and soundfile at module level. torch,
perth and chatterbox are imported inside functions; nothing here creates a CUDA context before
the first ``load``.
"""
from __future__ import annotations

import gc
import importlib
import importlib.metadata
import inspect
import json
import os
import platform
import sys
import time
import traceback
from collections.abc import Callable, Mapping, MutableMapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Final

import numpy as np
import soundfile as sf

from .. import protocol as P
from .. import registry
from . import (MODELS_ENV, AdapterMissing, Generated, GenerateJob, Loaded, TtsAdapter,
               snapshot_dir)
from . import chatterbox_patches as cp

HOST: Final = "chatterbox"
ADAPTER_VERSION: Final = "1"             # §12.5.2 host_version: <VoxPop>+chatterbox.<this>
LIBRARY: Final = "chatterbox-tts"
LIBRARY_VERSION: Final = "0.1.7"         # frozen (§14.6, §15.3 "not copied": no fallback)
LOAD_DEVICE: Final = "cuda"              # from_local's device (§15.2)
DEVICE: Final = "cuda:0"                 # §8.9.3 ``device``
REQUIRED_ARCH: Final = "sm_120"          # the RTX 5090 (§9.7.2)
MIB: Final = 1048576
SETUP_HINT: Final = "In WSL run: setup/setup-engine.sh chatterbox"

# §15.2: the class each model loads with, and the snapshot files its from_local reads
# (conds.pt is the built-in voice, which the registry declares: default_voice is true).
MODEL_CLASSES: Final[dict[str, tuple[str, str]]] = {
    "chatterbox-en": ("chatterbox.tts", "ChatterboxTTS"),
    "chatterbox-mtl-v2": ("chatterbox.mtl_tts", "ChatterboxMultilingualTTS"),
}
SNAPSHOT_FILES: Final[dict[str, tuple[str, ...]]] = {
    "chatterbox-en": ("ve.safetensors", "t3_cfg.safetensors", "s3gen.safetensors",
                      "tokenizer.json", "conds.pt"),
    "chatterbox-mtl-v2": ("ve.pt", "t3_mtl23ls_v2.safetensors", "s3gen.pt",
                          "grapheme_mtl_merged_expanded_v1.json", "conds.pt"),
}

# §8.12.3: torch's own out-of-memory error is matched by its class name; this is its text, for a
# library that re-raises it as a plain RuntimeError. ("CUDA error: out of memory" stays fatal.)
OOM_MARKERS: Final[tuple[type[BaseException] | str, ...]] = ("CUDA out of memory",)

# Set before torch is imported (§8.3 step 8, §8.7.1). The engine's host environment sets them too.
HOST_ENV: Final[Mapping[str, str]] = {
    "PYTORCH_NVML_BASED_CUDA_CHECK": "1", "HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1",
    "HF_HUB_DISABLE_TELEMETRY": "1"}

# What ``load`` imports, and the distributions the self-checks report.
LOAD_IMPORTS: Final = ("torch", "perth", "chatterbox.tts", "chatterbox.mtl_tts", cp.T3_MODULE,
                       cp.BACKEND_MODULE)
DISTRIBUTIONS: Final = ("torch", "torchaudio", LIBRARY, "resemble-perth", "transformers",
                        "diffusers", "librosa", "s3tokenizer", "safetensors", "numpy",
                        "soundfile")

# Every library call the adapter makes, as 0.1.7 declares it: (module, class, attribute, the
# leading positional parameters the adapter passes in order, the keywords it passes).
LIBRARY_CALLS: Final = (
    ("chatterbox.tts", "ChatterboxTTS", "from_local", ("ckpt_dir", "device"), ()),
    ("chatterbox.tts", "ChatterboxTTS", "prepare_conditionals", ("wav_fpath",),
     ("exaggeration",)),
    ("chatterbox.tts", "ChatterboxTTS", "generate", ("text",), cp.GENERATE_KWARGS),
    ("chatterbox.mtl_tts", "ChatterboxMultilingualTTS", "from_local", ("ckpt_dir", "device"), ()),
    ("chatterbox.mtl_tts", "ChatterboxMultilingualTTS", "prepare_conditionals", ("wav_fpath",),
     ("exaggeration",)),
    ("chatterbox.mtl_tts", "ChatterboxMultilingualTTS", "generate", ("text", "language_id"),
     cp.GENERATE_KWARGS),
)


# ---------------------------------------------------------------------------
# The snapshot (§8.7.1, §14.9)
# ---------------------------------------------------------------------------

def download_command(model: registry.ModelInfo) -> str:
    return f"setup/download-models.sh --only {model.weights}"


def snapshot_problem(model: registry.ModelInfo, models_root: str | Path | None
                     ) -> tuple[Path | None, str | None, dict[str, str]]:
    """(the snapshot folder, what is missing, details): files are only stat'ed."""
    if models_root is None:
        return None, f"{MODELS_ENV} is not set, so there is no model cache", {"missing": MODELS_ENV}
    folder = snapshot_dir(model, models_root)
    if folder is None:
        return None, (f"setup/models.lock.json has no entry {model.weights!r} with its "
                      "repository"), {"missing": "setup/models.lock.json"}
    if not folder.is_dir():
        return folder, f"{folder} is missing", {"missing": str(folder)}
    for name in SNAPSHOT_FILES.get(model.model_key, ()):
        if not (folder / name).is_file():
            return folder, f"{name} is missing from {folder}", {"missing": str(folder / name)}
    return folder, None, {}


def check_snapshot(model: registry.ModelInfo, models_root: str | Path | None) -> Path:
    """The pinned snapshot folder with every file ``from_local`` reads; otherwise §8.7.1's
    ``load`` error ("not installed") naming what is missing and the command that fixes it."""
    folder, missing, details = snapshot_problem(model, models_root)
    if missing is not None or folder is None:
        raise P.HostError("load", f"{model.model_key} is not installed: {missing}. "
                                  f"In WSL run: {download_command(model)}",
                          details={**details, "fix": download_command(model)})
    return folder


def model_class(model_key: str) -> type:
    """``ChatterboxTTS`` or ``ChatterboxMultilingualTTS`` (§15.2), imported now (inside
    ``load``)."""
    try:
        module_name, class_name = MODEL_CLASSES[model_key]
    except KeyError:
        raise P.HostError("load", f"the chatterbox host has no model {model_key!r}") from None
    try:
        return getattr(importlib.import_module(module_name), class_name)
    except (ImportError, AttributeError) as exc:
        raise P.HostError("load", f"chatterbox can't be imported ({type(exc).__name__}: {exc}). "
                                  f"{SETUP_HINT}") from None


# ---------------------------------------------------------------------------
# Conditionals and samples
# ---------------------------------------------------------------------------

def tensor_bytes(obj: Any, *, depth: int = 4, seen: set[int] | None = None) -> int:
    """The bytes of the tensors ``obj`` holds (a ``Conditionals``: ``T3Cond`` and the S3Gen
    dict), walked ``depth`` levels deep; 0 for anything it can't read."""
    seen = set() if seen is None else seen
    if obj is None or depth < 0 or id(obj) in seen or isinstance(obj, (str, bytes, int, float)):
        return 0
    seen.add(id(obj))
    numel, size = getattr(obj, "numel", None), getattr(obj, "element_size", None)
    if callable(numel) and callable(size):
        try:
            return int(numel()) * int(size())
        except Exception:          # noqa: BLE001 - a size is never worth a failed prepare
            return 0
    if isinstance(obj, np.ndarray):
        return int(obj.nbytes)
    if isinstance(obj, Mapping):
        items: Any = obj.values()
    elif isinstance(obj, (list, tuple, set, frozenset)):
        items = obj
    else:
        attrs = getattr(obj, "__dict__", None)
        items = attrs.values() if isinstance(attrs, dict) else ()
    return sum(tensor_bytes(v, depth=depth - 1, seen=seen) for v in items)


def conds_mb(prepared: cp.PreparedConds) -> float:
    return round(tensor_bytes(prepared.conds) / MIB, 3)


def wav_samples(wav: Any) -> np.ndarray:
    """§15.4 step 5: ``wav.squeeze(0).cpu().numpy().astype(numpy.float32)``, with no gain change.
    0.1.7's ``generate`` returns a CPU tensor of shape (1, frames)."""
    return np.asarray(wav.squeeze(0).cpu().numpy()).astype(np.float32)


# ---------------------------------------------------------------------------
# The adapter
# ---------------------------------------------------------------------------

@dataclass
class Resident:
    """A loaded model and what its load applied."""
    info: registry.ModelInfo
    model: Any
    builtin: cp.PreparedConds
    tf32: bool
    watermark_device: str
    warmup_s: float
    vram_mb: float | None


@dataclass
class ChatterboxGenerated(Generated):
    """:class:`Generated` plus §15.4's engine block: ``ENGINE_TELEMETRY_FIELDS`` and
    ``patch_version``."""
    engine: dict[str, Any] = field(default_factory=dict)


class ChatterboxAdapter(TtsAdapter):
    """Chatterbox 0.1.7 behind the host, exactly as the parity patches run it (§15)."""

    device = DEVICE
    vram_method = "torch_reserved"
    oom_markers = OOM_MARKERS

    def __init__(self, *, app_home: str | Path | None = None,
                 models_root: str | Path | None = None,
                 log: Callable[[str], None] | None = None, torch: Any = None) -> None:
        self.app_home = None if app_home is None else Path(app_home)
        self.models_root = None if models_root is None else Path(models_root)
        self.log: Callable[[str], None] = log if log is not None else P.log_line
        self._torch = torch
        self.models: dict[str, Resident] = {}
        self.conds = cp.ConditionalsCache()          # P7
        self.process: cp.ProcessPatches | None = None

    # -- torch, without ever starting CUDA before a load -----------------------------------------

    def _torch_module(self) -> Any:
        return self._torch if self._torch is not None else sys.modules.get("torch")

    def _torch_lib(self) -> Any:
        if self._torch is None:
            self._torch = importlib.import_module("torch")
        return self._torch

    def _cuda(self) -> Any:
        """``torch.cuda`` once a context exists, else None: nothing here may create one."""
        torch = self._torch_module()
        if torch is None:
            return None
        try:
            return torch.cuda if torch.cuda.is_initialized() else None
        except Exception:          # noqa: BLE001 - a broken torch reads as no context
            return None

    def ready_fields(self) -> dict[str, Any]:
        """§8.5: the NVML-based ``is_available`` (no context), plus the patch set and adapter
        version a take records (§12.5.2)."""
        fields: dict[str, Any] = {"torch": None, "cuda_available": None,
                                  "cuda_initialized": False, "patch_set": cp.PATCH_VERSION,
                                  "adapter_version": ADAPTER_VERSION}
        torch = self._torch_module()
        if torch is None:
            return fields
        fields["torch"] = getattr(torch, "__version__", None)
        try:
            fields["cuda_available"] = bool(torch.cuda.is_available())
        except Exception:          # noqa: BLE001
            fields["cuda_available"] = None
        fields["cuda_initialized"] = self.has_cuda_context()
        return fields

    def has_cuda_context(self) -> bool:
        return self._cuda() is not None

    def reserved_mb(self) -> float | None:
        cuda = self._cuda()
        return None if cuda is None else round(cuda.memory_reserved() / MIB, 1)

    def _reserved_bytes(self) -> int:
        cuda = self._cuda()
        return 0 if cuda is None else int(cuda.memory_reserved())

    def synchronize(self) -> None:
        cuda = self._cuda()
        if cuda is not None:
            cuda.synchronize()

    def free_memory(self) -> None:
        cuda = self._cuda()
        if cuda is not None:
            cuda.empty_cache()

    def installed(self, model: registry.ModelInfo) -> bool:
        """The pinned snapshot holds every file ``from_local`` reads (stat only)."""
        return snapshot_problem(model, self.models_root)[1] is None

    def precision(self, model: registry.ModelInfo) -> str:
        return cp.PRECISION

    def _resident(self, model_key: str) -> Resident:
        resident = self.models.get(model_key)
        if resident is None:
            raise P.HostError("not_loaded", f"{model_key} is not loaded; send load first")
        return resident

    def _release_after_failure(self, exc: BaseException | None) -> None:
        """A failed ``load``: drop what the library's frames still hold, then free memory
        (§8.12.3). A CUDA error is fatal: the host exits holding everything, so nothing is
        touched."""
        if exc is not None:
            if P.classify_exception(exc, oom=self.oom_markers).code == "cuda":
                return
            traceback.clear_frames(exc.__traceback__)
        try:
            gc.collect()
            self.free_memory()
        except Exception as err:   # noqa: BLE001 - the load's own error is the one to report
            self.log(f"chatterbox: freeing memory after a failed load failed: "
                     f"{type(err).__name__}: {err}")

    # -- load and unload (§8.7.1, §8.7.2, §15.2, §15.3) ------------------------------------------

    def load(self, model: registry.ModelInfo, ctx: P.CommandContext,
             faults: Sequence[Mapping[str, Any]]) -> Loaded:
        """P1 and P3-P5 before the model is built, ``from_local`` on the pinned snapshot, then
        P2, the built-in conditionals and S3 (§15.3). ``PatchError`` is ``load``; any other
        failure goes to the host's classifier. A failed or cancelled load keeps nothing."""
        key = model.model_key
        if key in self.models:
            return Loaded(vram_model_mb=self.models[key].vram_mb, warmup_s=0.0)
        folder = check_snapshot(model, self.models_root)
        ctx.step()
        torch = self._torch_lib()
        cls = model_class(key)
        try:
            self.process = cp.apply_process_patches(torch=torch, log=self.log)
        except cp.PatchError as exc:
            raise P.HostError("load", f"{key}: {exc}") from None
        ctx.step()
        before = self._reserved_bytes()
        started = time.monotonic()
        built: Any = None
        try:
            built = cls.from_local(str(folder), LOAD_DEVICE)
            build_s = time.monotonic() - started
            rate = getattr(built, "sr", None)
            if rate != model.sample_rate:
                raise P.HostError("load", f"{key} renders at {rate} Hz, but the registry declares "
                                          f"{model.sample_rate} Hz")
            ctx.step()
            patches = cp.apply_model_patches(built, model, torch=torch, warmup=model.warmup,
                                             device=LOAD_DEVICE,
                                             should_stop=lambda: ctx.cancel_requested,
                                             log=self.log)
        except cp.PatchError as exc:
            built = None
            self._release_after_failure(exc)
            raise P.HostError("load", f"{key}: {exc}") from None
        except BaseException as exc:
            built = None                    # nothing half-loaded stays (§8.12.3)
            self._release_after_failure(exc)
            raise
        after = self._reserved_bytes()
        vram = round(max(0, after - before) / MIB, 1)
        tf32 = bool(self.process.tf32)
        self.models[key] = Resident(model, built, patches.builtin, tf32, patches.watermark_device,
                                    patches.warmup_s, vram)
        note = (f"{cp.PATCH_VERSION}: tf32 {tf32}, watermark on {patches.watermark_device}, "
                f"P3-P5 {self.process.classes}")
        self.log(f"chatterbox: {key} built in {build_s:.2f} s from {folder}; "
                 f"warm-up {patches.warmup_s:.2f} s; {vram} MiB; {note}")
        return Loaded(vram_model_mb=vram, warmup_s=patches.warmup_s, notes=[note])

    def unload(self, keys: Sequence[str], req_id: str | None = None) -> None:
        """Drop the models and their P7 conditionals; the host then runs ``gc.collect()`` and
        :meth:`free_memory`. The class patches stay: they are per process."""
        for key in keys:
            resident = self.models.pop(key, None)
            dropped = self.conds.drop_model(key)
            if resident is not None:
                self.log(f"chatterbox: unloaded {key} ({len(dropped)} prepared conditionals "
                         "dropped)")
        resident = None

    # -- voice.prepare (§8.7.3, §15.6, P7) -------------------------------------------------------

    @staticmethod
    def reference(inputs: Mapping[str, Any]) -> str:
        """The one reference file, unchanged (§15.6); ``voice_invalid`` when there isn't exactly
        one, or it doesn't decode to audio."""
        paths = list(inputs.get("ref_audio") or [])
        if len(paths) != 1:
            raise P.HostError("voice_invalid", f"Chatterbox takes exactly one reference file in "
                                               f"ref_audio, not {len(paths)}",
                              details={"field": "ref_audio", "count": len(paths)})
        path = os.fspath(paths[0])
        try:
            info = sf.info(path)
        except Exception as exc:   # noqa: BLE001 - any decoder failure is unusable input
            raise P.HostError("voice_invalid", f"the reference audio does not decode: {exc}",
                              details={"field": "ref_audio"}) from None
        if info.frames <= 0 or info.samplerate <= 0:
            raise P.HostError("voice_invalid", "the reference audio holds no samples",
                              details={"field": "ref_audio"})
        return path

    def prepare(self, model: registry.ModelInfo, voice_key: str, inputs: Mapping[str, Any],
                ctx: P.CommandContext, faults: Sequence[Mapping[str, Any]]
                ) -> tuple[cp.PreparedConds, float]:
        """P7: ``prepare_conditionals(<file>, exaggeration=0.5)`` once per (model, the file's
        SHA-256); ``voice_key`` owns the entry. Returns it and its size in MiB."""
        key = model.model_key
        resident = self._resident(key)
        path = self.reference(inputs)
        ctx.step()
        entry, cached = self.conds.prepare(resident.model, key, path,
                                           exaggeration=cp.DEFAULT_EXAGGERATION, owner=voice_key)
        size = conds_mb(entry)
        self.log(f"chatterbox: {key} voice {voice_key}: conditionals "
                 + (f"reused (reference {entry.ref_sha256})" if cached else
                    f"prepared in {entry.prepare_s:.2f} s (reference {entry.ref_sha256})")
                 + f", {size} MiB")
        return entry, size

    def forget_voice(self, model_key: str, voice_key: str) -> None:
        """The host let ``voice_key`` go on ``model_key``: that model's entries it alone held are
        dropped; another model's, or another voice's, stay."""
        for entry in self.conds.entries(model_key):
            if voice_key in entry.owners:
                entry.owners.discard(voice_key)
                if not entry.owners and entry.ref_sha256 is not None:
                    self.conds.forget(model_key, entry.ref_sha256)

    # -- tts.generate (§8.7.4, §15.4, §15.5, §15.9) ----------------------------------------------

    @staticmethod
    def _conditionals(resident: Resident, job: GenerateJob) -> cp.PreparedConds:
        if job.voice_key is None:
            return resident.builtin
        conds = job.conditioning
        if not isinstance(conds, cp.PreparedConds) or conds.model_key != resident.info.model_key:
            raise P.HostError("voice_unknown", f"voice {job.voice_key} is not prepared for "
                                               f"{resident.info.model_key}",
                              details={"voice_key": job.voice_key})
        return conds

    @staticmethod
    def _check_job(model: registry.ModelInfo, job: GenerateJob) -> dict[str, Any]:
        """The parameters as given, with two checks the patches can't make: a ``seed`` in them
        must be the call's seed, and a model with ``language_id`` must speak the command's
        language (V2, §15.9). Refused, never changed."""
        params = dict(job.params or {})
        if "seed" in params and params["seed"] != job.seed:
            raise P.HostError("bad_request", "params.seed differs from the command's seed",
                              details={"field": "params", "param": "seed"})
        spec = model.param("language_id")
        if spec is not None:
            chosen = params.get("language_id", spec.default)
            primary = str(job.language or "").split("-")[0].lower()
            if chosen != primary:
                raise P.HostError("bad_request", f"language_id {chosen!r} is not the command's "
                                                 f"language {job.language!r}",
                                  details={"field": "params", "param": "language_id"})
        return params

    def generate(self, model: registry.ModelInfo, job: GenerateJob, ctx: P.CommandContext,
                 faults: Sequence[Mapping[str, Any]]) -> ChatterboxGenerated:
        """§15.4: :func:`chatterbox_patches.parity_generate`, which checks the text (1 to 1,000
        characters), seed and parameters before anything runs and keeps ``manual_seed`` the call
        immediately before ``generate``. A cancel at a token step (P5) synchronises the GPU and
        is reported ``cancelled``. Then step 5: the GPU synchronised and the samples converted."""
        key = model.model_key
        resident = self._resident(key)
        conds = self._conditionals(resident, job)
        params = self._check_job(model, job)
        torch = self._torch_lib()
        cuda = self._cuda()
        if cuda is not None:
            cuda.reset_peak_memory_stats()

        def on_step(watch: cp.CallWatch) -> None:
            ctx.step()
            ctx.progress(watch.progress or 0.0)

        try:
            call = cp.parity_generate(resident.model, model, text=job.text, seed=job.seed,
                                      params=params, conds=conds, torch=torch,
                                      should_stop=lambda: ctx.cancel_requested, on_step=on_step,
                                      log=self.log, tf32=resident.tf32,
                                      watermark_device=resident.watermark_device)
        except cp.GenerationCancelled:
            self.synchronize()                       # §15.4: synchronised, then cancelled
            raise
        except cp.PatchError as exc:
            raise P.HostError("internal", f"{key}: {exc}") from None
        self.synchronize()                           # §15.4 step 5
        cuda = self._cuda()
        peak = None if cuda is None else round(cuda.max_memory_reserved() / MIB, 1)
        samples = wav_samples(call.wav)
        engine = dict(call.telemetry)
        self.log(f"chatterbox: {key} telemetry {json.dumps(engine, sort_keys=True)}")
        return ChatterboxGenerated(samples=samples, sample_rate=int(resident.model.sr),
                                   seed_used=call.seed, params_resolved=dict(call.params_resolved),
                                   vram_peak_mb=peak, notes=list(call.notes), engine=engine)


def create_adapter(host: str, *, app_home: str | Path, models_root: str | Path | None,
                   log: Callable[[str], None] | None = None,
                   environ: MutableMapping[str, str] | None = None) -> ChatterboxAdapter:
    """§8.3 step 8 for host ``chatterbox`` in real mode. Imports torch (no CUDA call; §8.5's
    ``cuda_available`` is NVML-based); chatterbox itself is imported by the first ``load``."""
    if host != HOST:
        raise AdapterMissing(f"the Chatterbox adapter serves host {HOST!r}, not {host!r}")
    env = os.environ if environ is None else environ
    for name, value in HOST_ENV.items():
        env.setdefault(name, value)
    torch = importlib.import_module("torch")
    return ChatterboxAdapter(app_home=app_home, models_root=models_root, log=log, torch=torch)


# ---------------------------------------------------------------------------
# T1: the self-check and the self-test (§9.7.2, §15.12)
# ---------------------------------------------------------------------------

def installed_version(distribution: str) -> str | None:
    try:
        return importlib.metadata.version(distribution)
    except importlib.metadata.PackageNotFoundError:
        return None


def signature_problems(module_name: str, class_name: str, attr: str,
                       positional: Sequence[str], keywords: Sequence[str]) -> list[str]:
    """How ``<class>.<attr>`` differs from the call the adapter makes: its leading positional
    parameters in order, and each keyword taken by name (not only through ``**kwargs``)."""
    where = f"{class_name}.{attr}"
    try:
        cls = getattr(importlib.import_module(module_name), class_name)
    except (ImportError, AttributeError) as exc:
        return [f"{module_name}.{class_name} can't be imported ({type(exc).__name__}: {exc})"]
    func = getattr(cls, attr, None)
    if not callable(func):
        return [f"{where} is missing"]
    try:
        params = list(inspect.signature(func).parameters.values())
    except (TypeError, ValueError) as exc:
        return [f"{where} has no readable signature ({exc})"]
    if not isinstance(inspect.getattr_static(cls, attr, None), (classmethod, staticmethod)):
        params = params[1:]                         # self
    ordered = [p.name for p in params if p.kind in (inspect.Parameter.POSITIONAL_ONLY,
                                                    inspect.Parameter.POSITIONAL_OR_KEYWORD)]
    problems: list[str] = []
    if ordered[:len(positional)] != list(positional):
        problems.append(f"{where} takes {ordered[:len(positional)]} first, not {list(positional)}")
    named = {p.name: p.kind for p in params}
    for name in keywords:
        if named.get(name) not in (inspect.Parameter.POSITIONAL_OR_KEYWORD,
                                   inspect.Parameter.KEYWORD_ONLY):
            problems.append(f"{where} takes no {name!r} keyword")
    return problems


def library_problems() -> list[str]:
    """Every library call :data:`LIBRARY_CALLS` lists, against the installed chatterbox."""
    return [p for call in LIBRARY_CALLS for p in signature_problems(*call)]


def compiled_arches(torch: Any) -> list[str]:
    """torch's compiled CUDA architectures, read without creating a context."""
    try:
        arches = [str(a) for a in torch.cuda.get_arch_list()]
    except Exception:              # noqa: BLE001
        arches = []
    if not arches:
        flags = getattr(getattr(torch, "_C", None), "_cuda_getArchFlags", None)
        if callable(flags):
            try:
                arches = str(flags() or "").split()
            except Exception:      # noqa: BLE001
                arches = []
    return arches


def _libcuda_mapped() -> bool | None:
    try:
        with open("/proc/self/maps", encoding="utf-8", errors="replace") as f:
            return any("libcuda.so" in line for line in f)
    except OSError:
        return None


def run_checks(host: str, *, install: bool, versions: Callable[[str], str | None] | None = None,
               environ: MutableMapping[str, str] | None = None) -> list[dict[str, str]]:
    """The T1 checks as §1.5.4 rows. ``install=False`` is :func:`selfcheck`; ``install=True``
    adds §15.12's class-level install (the ``--selftest``). Nothing opens weights, builds a
    model, takes the lease or calls a CUDA API."""
    version_of = versions if versions is not None else installed_version
    checks: list[dict[str, str]] = []

    def add(name: str, state: str, detail: str) -> None:
        checks.append({"name": name, "state": state, "detail": detail})

    if host != HOST:
        add("backend", "fail", f"the Chatterbox adapter serves host {HOST!r}, not {host!r}")
        return checks
    env = os.environ if environ is None else environ
    for name, value in HOST_ENV.items():
        env.setdefault(name, value)
    try:
        for name in LOAD_IMPORTS:
            importlib.import_module(name)
        torch = importlib.import_module("torch")
    except Exception as exc:       # noqa: BLE001 - any import failure fails the check
        add("imports", "fail", f"what load imports doesn't import ({type(exc).__name__}: {exc}). "
                               f"{SETUP_HINT}")
        return checks
    found = ", ".join(f"{d} {version_of(d) or 'missing'}" for d in DISTRIBUTIONS)
    add("imports", "pass", f"{', '.join(LOAD_IMPORTS)} import; {found}")
    library = version_of(LIBRARY)
    add("chatterbox_version", "pass" if library == LIBRARY_VERSION else "fail",
        f"{LIBRARY} {library or 'missing'}; the parity host runs exactly {LIBRARY_VERSION}")
    if not install:
        try:
            cp.require_perth()
        except cp.PatchError as exc:
            add("perth_watermarker", "fail", str(exc))
        else:
            add("perth_watermarker", "pass", "perth.PerthImplicitWatermarker is there (P2)")
    try:
        problems = library_problems() + cp.target_problems()
    except cp.PatchError as exc:
        problems = [str(exc)]
    add("patch_targets", "fail" if problems else "pass", "; ".join(problems) or
        "P3-P5's targets and every chatterbox call the adapter makes have 0.1.7's signatures")
    if install:
        try:
            first = cp.apply_process_patches(torch=torch)
            second = cp.install_class_patches()
            installed = cp.installed_patches()
        except Exception as exc:   # noqa: BLE001
            add("class_patches", "fail", f"{type(exc).__name__}: {exc}")
        else:
            ok = first.tf32 and all(installed.values()) and set(second.values()) == {"already"}
            add("class_patches", "pass" if ok else "fail",
                f"P1 tf32 {first.tf32}; P3-P5 {first.classes} at class level; a second install "
                f"{second}; installed {installed}")
    else:
        arches = compiled_arches(torch)
        add("sm_120", "pass" if REQUIRED_ARCH in arches else "fail",
            f"torch {getattr(torch, '__version__', None)} is compiled for "
            f"{', '.join(arches) or 'no CUDA architecture'} ({REQUIRED_ARCH} needed)")
    try:
        initialised = bool(torch.cuda.is_initialized())
    except Exception as exc:       # noqa: BLE001
        add("cuda_not_initialized", "not_measurable",
            f"torch.cuda.is_initialized() failed: {type(exc).__name__}: {exc}")
    else:
        mapped = _libcuda_mapped()
        add("cuda_not_initialized", "fail" if initialised else "pass",
            ("torch has a CUDA context" if initialised else "torch has no CUDA context")
            + ("" if mapped is None else
               f"; libcuda.so is {'mapped' if mapped else 'not mapped'}"))
    return checks


def selfcheck(host: str, *, versions: Callable[[str], str | None] | None = None,
              environ: MutableMapping[str, str] | None = None) -> list[dict[str, str]]:
    """§9.7.2 item 2 for host ``chatterbox``: the imports and versions, chatterbox 0.1.7, the
    Perth watermarker, the signatures, ``sm_120``, and no CUDA context. ``gpu_worker`` adds
    ``env_lock`` and ``no_cuda_context``."""
    return run_checks(host, install=False, versions=versions, environ=environ)


def run_selftest(*, versions: Callable[[str], str | None] | None = None,
                 environ: MutableMapping[str, str] | None = None) -> dict[str, Any]:
    """§15.12's T1 self-test report: ``{"schema": 1, "kind": "selftest", "host", "python",
    "patch_version", "checks", "result"}``; only ``pass`` counts as passed."""
    checks = run_checks(HOST, install=True, versions=versions, environ=environ)
    result = "pass" if checks and all(c["state"] == "pass" for c in checks) else "fail"
    return {"schema": 1, "kind": "selftest", "host": HOST, "python": platform.python_version(),
            "patch_version": cp.PATCH_VERSION, "checks": checks, "result": result}


USAGE: Final = "usage: python -m voxpop_engine.backends.chatterbox --selftest\n"


def main(argv: Sequence[str] | None = None) -> int:
    """``--selftest``: one JSON report line on the claimed stdout; 0 on pass, 5 on fail, 2 for
    a bad command line."""
    args = list(sys.argv[1:] if argv is None else argv)
    if args != ["--selftest"]:
        sys.stderr.write(USAGE)
        return 2
    out = P.claim_stdout()          # library prints go to stderr, not the report
    try:
        report = run_selftest()
    except Exception as exc:       # noqa: BLE001
        report = {"schema": 1, "kind": "selftest", "host": HOST,
                  "python": platform.python_version(), "patch_version": cp.PATCH_VERSION,
                  "checks": [{"name": "selftest", "state": "fail",
                              "detail": f"{type(exc).__name__}: {exc}"}], "result": "fail"}
    os.write(out, (json.dumps(report, separators=(",", ":")) + "\n").encode("utf-8"))
    return P.EXIT_OK if report["result"] == "pass" else P.EXIT_SELFCHECK_FAILED


if __name__ == "__main__":
    P.exit_now(main())
