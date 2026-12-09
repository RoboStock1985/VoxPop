"""Real model adapters (SPEC §8.15, §8.3 step 8; plan D4): ``voxpop_engine/backends/<engine>.py``.

A worker-side package. This module and every adapter import only the standard library, numpy and
soundfile at module level (§8.15), so ``import voxpop_engine.backends.<engine>`` works in every
environment, ``control`` included, and the T1 self-check (§9.7.2) can import it anywhere. An
adapter may import torch when the host builds it (§8.3 step 8, with
``PYTORCH_NVML_BASED_CUDA_CHECK=1`` already set); a library that starts CUDA on import is imported
only inside the adapter's first leased ``load``. Nothing an adapter does before that ``load`` may
create a CUDA context (``ready.cuda_initialized`` must be false).

How the TTS host (``gpu_worker``) uses this package:

- ``--fake`` hosts never import an adapter: they run the fake backend (§9.3) in ``control``.
- A real host calls :func:`load_adapter` at start-up step 8. It imports
  ``backends/<ADAPTERS[host]>.py`` and calls that module's
  ``create_adapter(host, *, app_home, models_root, log) -> TtsAdapter``.
- ``--selfcheck`` in real mode (§9.7.2 item 2) calls the module's ``selfcheck(host)``, which returns
  §1.5.4 checks (``{"name", "state", "detail"}``): the start-up and ``load`` imports with their
  versions, ``sm_120`` among torch's architectures, and no CUDA context afterwards. It opens no
  weights, builds no model and takes no lease.

:class:`TtsAdapter` is the contract between the host and one model library. The host owns
everything that is the same for every engine (the loaded set, ``evict``, the per-model voice cache,
``voice_unknown``, telemetry, the WAV); the adapter only drives its library.
"""
from __future__ import annotations

import importlib
import importlib.util
import json
import sys
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from types import ModuleType
from typing import TYPE_CHECKING, Any, Final

if TYPE_CHECKING:          # typing only: never imported at run time from here
    from ..protocol import CommandContext
    from ..registry import ModelInfo

# Host key -> the adapter module in this package (D4: ``backends/``, not ``hosts/``).
ADAPTERS: Final[dict[str, str]] = {"chatterbox": "chatterbox"}

REPO_DIR: Final = Path(__file__).resolve().parents[3]
MODELS_LOCK: Final = REPO_DIR / "setup" / "models.lock.json"
MODELS_ENV: Final = "VOXPOP_MODELS"            # §8.2: the model cache (§1.8.5)


class AdapterMissing(Exception):
    """No real adapter serves this host, or its module isn't there yet (a start-up failure)."""


def adapter_module_name(host: str) -> str:
    """The full module name of ``host``'s adapter; ``AdapterMissing`` when none is mapped."""
    try:
        return f"{__name__}.{ADAPTERS[host]}"
    except KeyError:
        raise AdapterMissing(f"no real backend serves host {host!r} "
                             f"(adapters exist for {sorted(ADAPTERS)})") from None


def adapter_available(host: str) -> bool:
    """Whether ``host``'s adapter module exists, found without importing it."""
    try:
        return importlib.util.find_spec(adapter_module_name(host)) is not None
    except (AdapterMissing, ImportError, ValueError):
        return False


def import_adapter(host: str) -> ModuleType:
    """Import ``host``'s adapter module. Its module level imports nothing heavy (§8.15)."""
    name = adapter_module_name(host)
    try:
        return importlib.import_module(name)
    except ModuleNotFoundError as exc:
        if exc.name == name:
            raise AdapterMissing(f"the real backend for {host} isn't built yet "
                                 f"(no module {name})") from None
        raise


def load_adapter(host: str, *, app_home: str | Path, models_root: str | Path | None = None,
                 log: Callable[[str], None] | None = None) -> TtsAdapter:
    """§8.3 step 8 for a real host: import the adapter and build it. May import torch; must not
    create a CUDA context."""
    module = import_adapter(host)
    create = getattr(module, "create_adapter", None)
    if not callable(create):
        raise AdapterMissing(f"{module.__name__} has no create_adapter()")
    adapter = create(host, app_home=Path(app_home),
                     models_root=None if models_root is None else Path(models_root), log=log)
    if not isinstance(adapter, TtsAdapter):
        raise AdapterMissing(f"{module.__name__}.create_adapter() did not return a TtsAdapter")
    return adapter


# ---------------------------------------------------------------------------
# Weights on disk (§1.8.5, §8.7.1)
# ---------------------------------------------------------------------------

def weights_repo(weights: str, lock_path: str | Path = MODELS_LOCK) -> str | None:
    """The Hugging Face repo of a ``setup/models.lock.json`` entry; None when it isn't there."""
    try:
        data = json.loads(Path(lock_path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    for entry in data.get("models", []) if isinstance(data, dict) else []:
        if isinstance(entry, dict) and entry.get("name") == weights:
            repo = entry.get("repo")
            return repo if isinstance(repo, str) and "/" in repo else None
    return None


def snapshot_dir(model: ModelInfo, models_root: str | Path | None,
                 lock_path: str | Path = MODELS_LOCK) -> Path | None:
    """``<VOXPOP_MODELS>/hf/hub/models--<org>--<repo>/snapshots/<model_rev>/`` (§8.7.1), the only
    place a real adapter loads weights from (offline); None when it can't be named."""
    if models_root is None:
        return None
    repo = weights_repo(model.weights, lock_path)
    if repo is None:
        return None
    return (Path(models_root) / "hf" / "hub" / f"models--{repo.replace('/', '--')}"
            / "snapshots" / model.model_rev)


# ---------------------------------------------------------------------------
# The adapter contract
# ---------------------------------------------------------------------------

@dataclass
class Loaded:
    """What an adapter's ``load`` reports (§8.7.1)."""
    vram_model_mb: float | None        # reserved after the load minus before (torch), or the delta
    warmup_s: float = 0.0              # the warm-up call inside the section, when ``warmup``
    notes: list[str] = field(default_factory=list)


@dataclass
class GenerateJob:
    """One ``tts.generate``, as the host hands it to the adapter (§8.7.4)."""
    text: str                          # exactly what the model is asked to say
    language: str                      # BCP 47
    seed: int | None
    params: dict[str, Any]             # params_resolved: every param, defaults applied
    voice_key: str | None              # None: the model's built-in voice
    conditioning: Any                  # what ``prepare`` returned for that voice; None if built-in


@dataclass
class Generated:
    """An adapter's generation result. ``samples`` are host memory (numpy), shape ``(frames,)``
    or ``(frames, channels)``, at ``sample_rate``, exactly as the model returned them."""
    samples: Any
    sample_rate: int
    seed_used: int | None
    params_resolved: dict[str, Any]
    vram_peak_mb: float | None = None
    notes: list[str] = field(default_factory=list)


class TtsAdapter:
    """One model library behind a TTS host. Every method runs on the host's main thread; the
    ones given ``ctx`` run inside a leased section and call ``ctx.step()`` at each model step
    (``cancel: "step"``) and ``ctx.progress(frac)`` when they can.

    Rules every adapter keeps:
    - nothing before the first ``load`` creates a CUDA context, ``reserved_mb`` included;
    - ``load`` reads weights offline from :func:`snapshot_dir` only, and ends with the warm-up
      call when the model's ``warmup`` is true;
    - ``generate`` returns numpy samples; the host checks and writes them after the GPU work;
    - an exception the adapter can't name is classified by the host (§8.12.3), with
      ``oom_markers`` as the library's documented out-of-memory equivalents.
    """

    device: str = "cuda:0"             # §8.9.3 ``device``
    vram_method: str = "torch_reserved"
    oom_markers: tuple[type[BaseException] | str, ...] = ()
    models_root: Path | None = None    # ``VOXPOP_MODELS``, set by ``create_adapter``

    def ready_fields(self) -> dict[str, Any]:
        """``ready``'s ``torch``, ``cuda_available`` and ``cuda_initialized`` (§8.5)."""
        torch = sys.modules.get("torch")
        return {"torch": getattr(torch, "__version__", None) if torch else None,
                "cuda_available": None, "cuda_initialized": False}

    def installed(self, model: ModelInfo) -> bool:
        """``ModelInfo.installed``: the pinned snapshot folder exists (§8.6)."""
        folder = snapshot_dir(model, self.models_root)
        return folder is not None and folder.is_dir()

    def precision(self, model: ModelInfo) -> str:
        raise NotImplementedError

    def model_rev(self, model: ModelInfo) -> str:
        return model.model_rev

    def load(self, model: ModelInfo, ctx: CommandContext,
             faults: Sequence[Mapping[str, Any]]) -> Loaded:
        raise NotImplementedError

    def unload(self, keys: Sequence[str], req_id: str | None = None) -> None:
        """Drop ``keys``. ``req_id`` names the leased command doing it (None: shutdown or a
        drain); the host then runs ``gc.collect()`` and :meth:`free_memory`."""
        raise NotImplementedError

    def prepare(self, model: ModelInfo, voice_key: str, inputs: Mapping[str, Any],
                ctx: CommandContext, faults: Sequence[Mapping[str, Any]]) -> tuple[Any, float]:
        """A voice's conditioning and its size in MiB; ``voice_invalid`` for unusable input."""
        raise NotImplementedError

    def forget_voice(self, model_key: str, voice_key: str) -> None:
        """The host dropped a voice from its cache (LRU, unload, a cancelled prepare)."""

    def generate(self, model: ModelInfo, job: GenerateJob, ctx: CommandContext,
                 faults: Sequence[Mapping[str, Any]]) -> Generated:
        raise NotImplementedError

    def reserved_mb(self) -> float | None:
        """The process's reserved device memory; never called before the first ``load``."""
        return None

    def synchronize(self) -> None:
        """Return once the device has finished (§10.3.5)."""

    def has_cuda_context(self) -> bool:
        return False

    def free_memory(self) -> None:
        """``torch.cuda.empty_cache()`` or its equivalent; the host has run ``gc.collect()``."""
