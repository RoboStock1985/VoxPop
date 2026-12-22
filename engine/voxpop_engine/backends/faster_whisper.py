"""The faster-whisper adapter: the NQ judge (SPEC §16.2, §16.3, §16.4, §14.9; §8.7.1, §8.7.5,
§8.9.2, §9.7.2).

A worker-side module (§8.15): the standard library, numpy and the other worker-side modules at
module level. faster-whisper and CTranslate2 are imported only inside
:meth:`FasterWhisperAdapter.load` (and by :func:`selfcheck`). Building the adapter and answering
``ready`` import neither, so the GPU placement holds no CUDA context before its leased ``load``,
and the CPU placement never maps ``libcuda.so``.

What the judge does (§16.2):

- **Construction**, per placement (:data:`PLACEMENTS`):
  - ``cpu_int8``: ``WhisperModel(<snapshot dir>, device="cpu", compute_type="int8",
    cpu_threads=8, num_workers=1, local_files_only=True)``;
  - ``gpu_fp16``: ``WhisperModel(<snapshot dir>, device="cuda", device_index=0,
    compute_type="float16", num_workers=1, local_files_only=True)``.

  The snapshot is the pinned one (§14.9). A missing folder or file fails the ``load`` before
  anything is imported, naming it and the command that fixes it.
- **Warm-up** (§8.7.1, the registry's ``warmup``): ``load`` ends with one transcription of 1 s of
  silence with the VAD off, so a device library that loads lazily (cuBLAS, cuDNN) fails in
  ``load`` rather than on the first take.
- **Every transcription**: ``ctranslate2.set_random_seed(0)``, then
  ``transcribe(<take file>, **transcribe_kwargs())`` with every argument explicit, then the whole
  segment generator consumed. Between segments it checks for a cancel and reports progress. The
  result is the raw word rows (the text as returned, leading space included), the segments'
  statistics, ``info.duration``, and ``info.duration_after_vad`` as ``vad.speech_s``.
- **No fallback** (PLAN §10 item 7): a failed load or transcription raises. The judge never
  tries another device, precision or model.

The judge (§16.3, :meth:`FasterWhisperAdapter.judge`) is reported at ``ready`` and in every
result. Library versions come from the installed distributions' metadata, without importing
them; ``load`` refuses a library whose version isn't the pin, or isn't what ``ready`` reported.
"""
from __future__ import annotations

import copy
import importlib
import importlib.metadata
import math
import os
import shutil
import subprocess
import sys
import time
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType
from typing import Any, Final

import numpy as np

from .. import gpu_worker, registry
from .. import protocol as P
from . import MODELS_ENV, AdapterMissing, Loaded, snapshot_dir

NQ_WORKER_MODULE: Final = f"{__name__.rsplit('.', 2)[0]}.nq_worker"


def _one_nq_worker_module() -> None:
    """``python -m voxpop_engine.nq_worker`` runs that file as ``__main__``. Importing it by name
    would load a second copy, and the running worker's ``isinstance(adapter, AsrAdapter)`` would
    then refuse this adapter. So the running module is registered under its own name first, once
    per process; elsewhere (tests, the engine) this does nothing. See the errata: this belongs in
    ``nq_worker`` itself."""
    main = sys.modules.get("__main__")
    if getattr(getattr(main, "__spec__", None), "name", None) == NQ_WORKER_MODULE:
        sys.modules.setdefault(NQ_WORKER_MODULE, main)       # type: ignore[arg-type]


_one_nq_worker_module()
from .. import nq_worker as NQ  # noqa: E402  (after the line above, by design)

HOST: Final = "nq"
ASR: Final = "faster-whisper"                   # §16.3 ``asr``
FASTER_WHISPER_VERSION: Final = "1.2.1"         # §16.2: exactly these two
CTRANSLATE2_VERSION: Final = "4.9.2"
RANDOM_SEED: Final = 0                          # set immediately before every transcribe
INPUT: Final = "take_file"                      # §16.1: the judge hears the stored take file
#: §14.9: the files each NQ model's snapshot must hold (only stat'ed here; the library reads them).
SNAPSHOT_FILES: Final = ("config.json", "preprocessor_config.json", "model.bin", "tokenizer.json",
                         "vocabulary.json")
WARMUP_SAMPLES: Final = 16000                   # 1 s of silence at Whisper's 16 kHz
SMI_TIMEOUT_S: Final = 10.0
WSL_NVIDIA_SMI: Final = "/usr/lib/wsl/lib/nvidia-smi"
GPU_DEVICE_FILES: Final = ("/dev/dxg", "/dev/nvidia")
#: CTranslate2's out-of-memory errors (§8.12.3). The text markers come before the CUDA markers
#: ("CUDA failed with error out of memory" is ``oom``, never the fatal ``cuda``); a CPU
#: allocation failure surfaces as ``MemoryError``.
OOM_MARKERS: Final[tuple[type[BaseException] | str, ...]] = (
    MemoryError, "out of memory", "CUBLAS_STATUS_ALLOC_FAILED", "CUDNN_STATUS_ALLOC_FAILED")
SETUP_HINT: Final = "In WSL run: setup/setup-engine.sh nq"


# ---------------------------------------------------------------------------
# The placements (§16.2, §16.4)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Placement:
    """One of §16.4's placements, as the judge runs it."""
    key: str                    # the ``nq_placement`` setting: cpu_int8 or gpu_fp16
    device: str                 # ``--device`` and the judge's ``device`` (§16.3): cpu or cuda
    telemetry_device: str       # §8.9.3 ``device``: cpu or cuda:0
    compute_type: str           # CTranslate2's name, as the judge records it
    precision: str              # §8.9.3's open enum
    cpu_threads: int | None     # the judge's ``cpu_threads``: null on CUDA
    vram_method: str            # §8.9.3
    construct: tuple[tuple[str, Any], ...]      # §16.2's WhisperModel keywords, exactly

    def construction_kwargs(self) -> dict[str, Any]:
        return dict(self.construct)


PLACEMENTS: Final[dict[str, Placement]] = {
    "cpu": Placement("cpu_int8", "cpu", "cpu", "int8", "int8", 8, "none",
                     (("device", "cpu"), ("compute_type", "int8"), ("cpu_threads", 8),
                      ("num_workers", 1), ("local_files_only", True))),
    "cuda": Placement("gpu_fp16", "cuda", "cuda:0", "float16", "fp16", None, "device_delta",
                      (("device", "cuda"), ("device_index", 0), ("compute_type", "float16"),
                       ("num_workers", 1), ("local_files_only", True))),
}


# ---------------------------------------------------------------------------
# The transcribe arguments (§16.2): every one explicit
# ---------------------------------------------------------------------------

#: faster-whisper 1.2.1's punctuation defaults, stored verbatim in the judge (§16.2).
PREPEND_PUNCTUATIONS: Final = "\"'\u201c\u00bf([{-"
APPEND_PUNCTUATIONS: Final = "\"'.\u3002,\uff0c!\uff01?\uff1f:\uff1a\u201d)]}\u3001"
#: VAD durations where JSON's null means "no limit" (the library's ``inf``; §1.4.2).
UNLIMITED_VAD: Final = ("max_speech_duration_s",)

# Every argument of faster-whisper 1.2.1's ``WhisperModel.transcribe`` but ``audio``, in JSON
# form. The four §16.2 sets in bold, and ``language``, differ from the library's defaults; the
# rest are those defaults. The last four rows are arguments §16.2's table omits (see the
# errata): ``log_progress``, ``max_new_tokens`` and the two language-detection ones.
_SETTINGS: Final[dict[str, Any]] = {
    "language": "en",
    "task": "transcribe",
    "beam_size": 5,
    "best_of": 5,
    "patience": 1.0,
    "length_penalty": 1.0,
    "repetition_penalty": 1.0,
    "no_repeat_ngram_size": 0,
    "temperature": [0.0, 0.2, 0.4, 0.6, 0.8, 1.0],
    "compression_ratio_threshold": 2.4,
    "log_prob_threshold": -1.0,
    "no_speech_threshold": 0.6,
    "condition_on_previous_text": False,
    "prompt_reset_on_temperature": 0.5,
    "initial_prompt": None,
    "prefix": None,
    "suppress_blank": True,
    "suppress_tokens": [-1],
    "without_timestamps": False,
    "max_initial_timestamp": 1.0,
    "word_timestamps": True,
    "prepend_punctuations": PREPEND_PUNCTUATIONS,
    "append_punctuations": APPEND_PUNCTUATIONS,
    "multilingual": False,
    "vad_filter": True,
    "vad_parameters": {"threshold": 0.5, "neg_threshold": None, "min_speech_duration_ms": 0,
                       "max_speech_duration_s": None, "min_silence_duration_ms": 2000,
                       "speech_pad_ms": 400},
    "chunk_length": None,
    "clip_timestamps": "0",
    "hallucination_silence_threshold": None,
    "hotwords": None,
    "log_progress": False,
    "max_new_tokens": None,
    "language_detection_threshold": 0.5,
    "language_detection_segments": 1,
}
LANGUAGE: Final = "en"


def judge_audio(path: Any, fw: ModuleType | None) -> Any:
    """The take file as faster-whisper hears it: 16 kHz mono float32, decoded with faster-whisper's
    own frame helpers and PyAV resampler, but without ``av.open(..., metadata_errors=...)``, which
    PyAV 19 (the ``nq`` lock's) rejects, so ``decode_audio`` fails on every file (w1-golden and
    w1-nq-probe errata 1; decided by Claude 2026-12-16, owner to review). A module without those
    helpers (the T0 stubs) gets the path unchanged."""
    fw_audio = getattr(fw, "audio", None)
    helpers = ("_ignore_invalid_frames", "_group_frames", "_resample_frames")
    if fw_audio is None or not all(hasattr(fw_audio, h) for h in helpers):
        return path
    import gc
    import io

    import av  # the nq env's; imported only when a real judge transcribes
    resampler = av.audio.resampler.AudioResampler(format="s16", layout="mono", rate=16000)
    raw, dtype = io.BytesIO(), None
    with av.open(str(path), mode="r") as container:
        frames = fw_audio._ignore_invalid_frames(container.decode(audio=0))
        frames = fw_audio._group_frames(frames, 500000)
        for frame in fw_audio._resample_frames(frames, resampler):
            array = frame.to_ndarray()
            dtype = array.dtype
            raw.write(array)
    del resampler
    gc.collect()
    if dtype is None:
        raise P.HostError("bad_request", f"no audio frames in {path}")
    return np.frombuffer(raw.getbuffer(), dtype=dtype).astype(np.float32) / 32768.0


def judge_settings() -> dict[str, Any]:
    """§16.3's ``settings``: every ``transcribe`` argument in JSON form (null for no limit),
    plus ``random_seed``."""
    return {**copy.deepcopy(_SETTINGS), "random_seed": RANDOM_SEED}


def transcribe_kwargs() -> dict[str, Any]:
    """The keywords of every judging ``transcribe`` call: :func:`judge_settings` without the
    seed, with fresh lists, and the VAD's null durations as the library's ``inf``."""
    kwargs = copy.deepcopy(_SETTINGS)
    vad = kwargs["vad_parameters"]
    for name in UNLIMITED_VAD:
        if vad[name] is None:
            vad[name] = math.inf
    return kwargs


def warmup_kwargs() -> dict[str, Any]:
    """The warm-up's keywords: the judge's own, with the VAD off. On silence the VAD would leave
    nothing to encode, and the encoder is the device work the warm-up exists to run."""
    return {**transcribe_kwargs(), "vad_filter": False}


# ---------------------------------------------------------------------------
# Distributions, the GPU's name and its memory (no import, no CUDA context)
# ---------------------------------------------------------------------------

#: The judge's version fields and the distributions they name, read from installed metadata.
DISTRIBUTIONS: Final[dict[str, tuple[str, ...]]] = {
    "asr_version": ("faster-whisper",),
    "ctranslate2_version": ("ctranslate2",),
    "cublas_version": ("nvidia-cublas-cu12",),
    "cudnn_version": ("nvidia-cudnn-cu12",),
    "onnxruntime_version": ("onnxruntime", "onnxruntime-gpu"),
    "av_version": ("av",),
}
GPU_VERSION_FIELDS: Final = ("cublas_version", "cudnn_version")


def installed_version(distribution: str) -> str | None:
    """An installed distribution's version from its metadata (nothing imported), or None."""
    try:
        return importlib.metadata.version(distribution)
    except Exception:
        return None


def run_nvidia_smi(args: Sequence[str], *, timeout: float = SMI_TIMEOUT_S) -> str:
    """WSL's ``nvidia-smi``: NVML in a child process, so no CUDA context here (§14.7)."""
    exe = shutil.which("nvidia-smi") or WSL_NVIDIA_SMI
    proc = subprocess.run([exe, *args], capture_output=True, text=True, timeout=timeout,
                          check=False)
    if proc.returncode != 0:
        raise RuntimeError(f"nvidia-smi exited {proc.returncode}: "
                           f"{(proc.stderr or proc.stdout).strip()[:200]}")
    return proc.stdout


def gpu_device_files_open(fd_dir: str = "/proc/self/fd") -> list[str] | None:
    """The GPU device files this process has open (``/dev/dxg``, ``/dev/nvidia*``); None when
    ``fd_dir`` can't be read."""
    try:
        names = os.listdir(fd_dir)
    except OSError:
        return None
    found: set[str] = set()
    for name in names:
        try:
            target = os.readlink(os.path.join(fd_dir, name))
        except OSError:
            continue
        if target.startswith(GPU_DEVICE_FILES):
            found.add(target)
    return sorted(found)


# ---------------------------------------------------------------------------
# The snapshot (§14.9)
# ---------------------------------------------------------------------------

def download_command(model: registry.ModelInfo) -> str:
    return f"setup/download-models.sh --only {model.weights}"


def check_snapshot(model: registry.ModelInfo, models_root: str | Path | None) -> Path:
    """The pinned snapshot folder, holding every file §14.9 lists. Otherwise §8's ``load`` error
    names what is missing and the command that fixes it. Files are only stat'ed (symlinks
    followed); nothing is opened or downloaded."""
    key, hint = model.model_key, f"In WSL run: {download_command(model)}"
    if models_root is None:
        raise P.HostError("load", f"{key} is not installed: {MODELS_ENV} is not set, so there is "
                                  f"no model cache to load it from. {hint}",
                          details={"missing": MODELS_ENV, "fix": download_command(model)})
    folder = snapshot_dir(model, models_root)
    if folder is None:
        raise P.HostError("load", f"{key} is not installed: setup/models.lock.json has no entry "
                                  f"{model.weights!r} with its repository",
                          details={"missing": "setup/models.lock.json"})
    if not folder.is_dir():
        raise P.HostError("load", f"{key} is not installed: {folder} is missing. {hint}",
                          details={"missing": str(folder), "fix": download_command(model)})
    for name in SNAPSHOT_FILES:
        path = folder / name
        if not path.is_file():
            raise P.HostError("load", f"{key} is missing {name} ({path}). {hint}",
                              details={"missing": str(path), "fix": download_command(model)})
    return folder


# ---------------------------------------------------------------------------
# Rows (§8.9.2)
# ---------------------------------------------------------------------------

def _float(value: Any) -> float | None:
    return None if value is None else float(value)


def word_row(word: Any) -> dict[str, Any]:
    """A word exactly as the model returned it: text with its leading space, start, end and
    probability. The host trims, drops and validates (§8.9.2)."""
    return {"word": word.word, "start_s": word.start, "end_s": word.end,
            "probability": word.probability}


def segment_row(segment: Any) -> dict[str, Any]:
    """A segment's statistics as faster-whisper reports them (§8.9.2); its text trimmed."""
    return {"start_s": _float(segment.start), "end_s": _float(segment.end),
            "text": str(segment.text or "").strip(),
            "avg_logprob": _float(segment.avg_logprob),
            "no_speech_prob": _float(segment.no_speech_prob),
            "compression_ratio": _float(segment.compression_ratio),
            "temperature": _float(segment.temperature)}


def vad_row(info: Any) -> dict[str, Any]:
    """``info.duration_after_vad`` as ``speech_s`` (§16.2). faster-whisper doesn't return the
    VAD's intervals, so ``intervals`` is null (§8.9.2: M0 may leave the VAD's detail out)."""
    return {"speech_s": round(float(info.duration_after_vad), 6), "intervals": None}


# ---------------------------------------------------------------------------
# The adapter
# ---------------------------------------------------------------------------

class FasterWhisperAdapter(NQ.AsrAdapter):
    """The NQ judge in one placement, behind ``nq_worker``'s adapter contract.

    ``versions(distribution)`` and ``smi(args)`` are injectable for tests. By default they are
    the installed metadata and WSL's ``nvidia-smi``, which the CPU placement never runs.
    """

    def __init__(self, *, device: str, app_home: str | Path | None = None,
                 models_root: str | Path | None = None,
                 log: Callable[[str], None] | None = None,
                 versions: Callable[[str], str | None] | None = None,
                 smi: Callable[[Sequence[str]], str] | None = None) -> None:
        if device not in PLACEMENTS:
            raise ValueError(f"device must be one of {sorted(PLACEMENTS)}, not {device!r}")
        self.placement = PLACEMENTS[device]
        self.gpu = self.placement.device == "cuda"
        self.device = self.placement.telemetry_device
        self.vram_method = self.placement.vram_method
        self.oom_markers = OOM_MARKERS
        self.app_home = None if app_home is None else Path(app_home)
        self.models_root = None if models_root is None else Path(models_root)
        self.log: Callable[[str], None] = log if log is not None else (lambda message: None)
        self._version_of = versions if versions is not None else installed_version
        self._smi = smi if smi is not None else run_nvidia_smi
        self.versions = self._read_versions()
        self.gpu_name = self._read_gpu_name() if self.gpu else None
        self.models: dict[str, Any] = {}             # model key -> WhisperModel
        self.vram: dict[str, float | None] = {}      # model key -> its device-wide delta (MiB)
        self._faster_whisper: ModuleType | None = None
        self._ctranslate2: ModuleType | None = None
        self._touched = False                        # GPU: a load reached the device

    # -- what ready reports (no import) ---------------------------------------------------------

    def _read_versions(self) -> dict[str, str | None]:
        found: dict[str, str | None] = {}
        for name, distributions in DISTRIBUTIONS.items():
            if name in GPU_VERSION_FIELDS and not self.gpu:
                found[name] = None              # §16.3: a CPU judge names no GPU library
                continue
            found[name] = next((v for v in map(self._version_of, distributions) if v), None)
        return found

    def _read_gpu_name(self) -> str:
        """§16.3: the GPU judge records the GPU's name as the driver reports it. It is read once,
        before ``ready``, so ``ready`` and every result report the same judge; without it the
        worker doesn't start (a judge that silently lacks it would be a different judge)."""
        try:
            out = self._smi(("--query-gpu=name", "--format=csv,noheader", "-i", "0"))
        except Exception as exc:
            raise RuntimeError(f"the GPU judge records the GPU's name (SPEC §16.3), and "
                               f"nvidia-smi could not report it: {type(exc).__name__}: {exc}"
                               ) from None
        name = next((line.strip() for line in str(out).splitlines() if line.strip()), "")
        if not name:
            raise RuntimeError("the GPU judge records the GPU's name (SPEC §16.3), and "
                               "nvidia-smi reported none")
        return name

    def precision(self, model: registry.ModelInfo) -> str:
        return self.placement.precision

    def judge(self, model: registry.ModelInfo) -> dict[str, Any]:
        """§16.3's 15 defining fields for ``model`` in this placement. The engine mints the id."""
        v = self.versions
        return {"asr": ASR, "asr_version": v["asr_version"],
                "ctranslate2_version": v["ctranslate2_version"],
                "model_key": model.model_key, "model_rev": self.model_rev(model),
                "device": self.placement.device, "compute_type": self.placement.compute_type,
                "cpu_threads": self.placement.cpu_threads, "gpu_name": self.gpu_name,
                "cublas_version": v["cublas_version"], "cudnn_version": v["cudnn_version"],
                "onnxruntime_version": v["onnxruntime_version"], "av_version": v["av_version"],
                "settings": judge_settings(), "input": INPUT}

    # -- the libraries (imported on the first load only) -----------------------------------------

    def _libraries(self) -> tuple[ModuleType, ModuleType]:
        """faster-whisper and CTranslate2, imported on the first ``load`` and never earlier.
        Each must be the pinned version that the judge reported at ``ready``."""
        if self._faster_whisper is None or self._ctranslate2 is None:
            try:
                fw = importlib.import_module("faster_whisper")
                ct2 = importlib.import_module("ctranslate2")
            except ImportError as exc:
                raise P.HostError("load", f"the judge's libraries can't be imported "
                                          f"({type(exc).__name__}: {exc}). {SETUP_HINT}") from None
            self._check_version("faster-whisper", fw, FASTER_WHISPER_VERSION,
                                self.versions["asr_version"])
            self._check_version("ctranslate2", ct2, CTRANSLATE2_VERSION,
                                self.versions["ctranslate2_version"])
            self._faster_whisper, self._ctranslate2 = fw, ct2
            self.log(f"faster-whisper {fw.__version__} and CTranslate2 {ct2.__version__} imported "
                     f"for {self.placement.key}")
        return self._faster_whisper, self._ctranslate2

    @staticmethod
    def _check_version(name: str, module: ModuleType, pin: str, reported: str | None) -> None:
        actual = getattr(module, "__version__", None)
        if actual != pin:
            raise P.HostError("load", f"{name} {actual} is installed; the judge runs exactly "
                                      f"{name} {pin} (SPEC §16.2). {SETUP_HINT}")
        if actual != reported:
            raise P.HostError("load", f"{name} {actual} was imported, but ready reported "
                                      f"{reported}: the judge would not be what ran. Restart the "
                                      f"NQ worker; if it persists, {SETUP_HINT}")

    def _device_used_mb(self) -> float | None:
        """GPU placement: the card's used memory (MiB) from ``nvidia-smi``; None on CPU, or when
        it can't be read (logged; a missing reading never fails a command)."""
        if not self.gpu:
            return None
        try:
            out = self._smi(("--query-gpu=memory.used", "--format=csv,noheader,nounits", "-i", "0"))
            value = float(str(out).strip().splitlines()[0])
        except Exception as exc:
            self.log(f"WARNING: nvidia-smi could not read the GPU's memory "
                     f"({type(exc).__name__}: {exc})")
            return None
        return value if math.isfinite(value) else None

    # -- load and unload (§8.7.1, §8.7.2) -------------------------------------------------------

    def load(self, model: registry.ModelInfo, ctx: P.CommandContext,
             faults: Sequence[Mapping[str, Any]]) -> Loaded:
        """§16.2's construction for this placement, then the warm-up when the model's
        ``warmup`` is true. A missing snapshot or file fails before any import; any other failure
        raises as it came, and the host classifies it (§8.12.3). Nothing is retried elsewhere."""
        key = model.model_key
        folder = check_snapshot(model, self.models_root)
        ctx.step()
        fw, ct2 = self._libraries()
        if self.gpu:
            self._touched = True
        before = self._device_used_mb()
        ctx.step()
        started = time.monotonic()
        whisper: Any = fw.WhisperModel(str(folder), **self.placement.construction_kwargs())
        built_s = time.monotonic() - started
        warmup_s = 0.0
        try:
            if model.warmup:
                ctx.step()
                started = time.monotonic()
                self._warm_up(whisper, ct2)
                warmup_s = time.monotonic() - started
        except BaseException:
            whisper = None              # drop the model before the error travels up (§8.12.3)
            raise
        after = self._device_used_mb()
        vram = None if before is None or after is None else round(max(0.0, after - before), 1)
        self.models[key] = whisper
        self.vram[key] = vram
        self.log(f"{key} ({self.placement.key}) built in {built_s:.2f} s from {folder}"
                 + (f"; warm-up {warmup_s:.2f} s" if model.warmup else ""))
        return Loaded(vram_model_mb=vram, warmup_s=warmup_s)

    def _warm_up(self, whisper: Any, ct2: ModuleType) -> None:
        """§8.7.1: one short call on the device, its output discarded. The seed is set first, as
        before every transcribe; the next real call sets it again, so seeded output can't move."""
        silence = np.zeros(WARMUP_SAMPLES, dtype=np.float32)
        ct2.set_random_seed(RANDOM_SEED)
        segments, _info = whisper.transcribe(silence, **warmup_kwargs())
        for _segment in segments:
            pass

    def unload(self, keys: Sequence[str], req_id: str | None = None) -> None:
        for key in keys:
            self.models.pop(key, None)
            self.vram.pop(key, None)

    def reserved_mb(self) -> float | None:
        """GPU: the loaded models' device-wide deltas from ``load`` (warm-up included); None on
        CPU, or when a delta couldn't be read."""
        if not self.gpu:
            return None
        values = list(self.vram.values())
        if any(v is None for v in values):
            return None
        return float(sum(v for v in values if v is not None))

    def has_cuda_context(self) -> bool:
        return self.gpu and self._touched

    # -- asr.transcribe (§8.7.5, §16.2) ---------------------------------------------------------

    def transcribe(self, model: registry.ModelInfo, job: NQ.TranscribeJob, ctx: P.CommandContext,
                   faults: Sequence[Mapping[str, Any]]) -> NQ.Transcript:
        """The judge's call on the stored take file: the seed, ``transcribe`` with every argument
        explicit, and the whole generator consumed. A cancel between segments stops it (the
        generator is closed); a failure raises and is never an empty transcript."""
        key = model.model_key
        whisper = self.models.get(key)
        ct2 = self._ctranslate2
        if whisper is None or ct2 is None:
            raise P.HostError("not_loaded", f"{key} is not loaded; send load first")
        if job.language != LANGUAGE:
            raise P.HostError("bad_request", f"the judge transcribes {LANGUAGE!r} only "
                                             f"(SPEC §16.2), not {job.language!r}",
                              details={"field": "language"})
        ctx.step()
        ct2.set_random_seed(RANDOM_SEED)
        segments, info = whisper.transcribe(judge_audio(job.audio, self._faster_whisper),
                                            **transcribe_kwargs())
        words: list[dict[str, Any]] = []
        stats: list[dict[str, Any]] = []
        try:
            duration = float(info.duration)
            for segment in segments:
                stats.append(segment_row(segment))
                words.extend(word_row(w) for w in _words(segment))
                ctx.step()
                if duration > 0:
                    ctx.progress(min(1.0, max(0.0, float(segment.end) / duration)))
        finally:
            close = getattr(segments, "close", None)
            if callable(close):
                close()                 # a no-op once consumed; stops a cancelled one
        ctx.progress(1.0)
        return NQ.Transcript(words=words, duration=info.duration, segments=stats,
                             vad=vad_row(info), judge=self.judge(model), vram_peak_mb=None)


def _words(segment: Any) -> Iterable[Any]:
    return segment.words or ()


# ---------------------------------------------------------------------------
# Step 8 and the self-check (nq_worker.load_adapter, nq_worker.run_selfcheck)
# ---------------------------------------------------------------------------

def create_adapter(host: str, *, app_home: str | Path, models_root: str | Path | None,
                   device: str, log: Callable[[str], None] | None = None,
                   versions: Callable[[str], str | None] | None = None,
                   smi: Callable[[Sequence[str]], str] | None = None) -> FasterWhisperAdapter:
    """§8.3 step 8 for host ``nq`` in real mode: the judge for ``--device`` (``cpu`` is
    ``cpu_int8``, ``cuda`` is ``gpu_fp16``). Imports neither library."""
    if host != HOST:
        raise AdapterMissing(f"the faster-whisper judge serves host {HOST!r}, not {host!r}")
    return FasterWhisperAdapter(device=device, app_home=app_home, models_root=models_root,
                                log=log, versions=versions, smi=smi)


def selfcheck(host: str, *, device: str,
              versions: Callable[[str], str | None] | None = None) -> list[dict[str, str]]:
    """§9.7.2 item 2 for host ``nq`` (§14.7's ``ctranslate2`` row, §16.12's T1). It imports
    faster-whisper and CTranslate2, what ``load`` imports, and reports their versions. It
    requires exactly the pins and int8 on the CPU, and no ``libcuda.so`` and no GPU device file
    after the imports.

    It opens no weights, builds no model and takes no lease. It never calls
    ``ctranslate2.get_cuda_device_count()``. ``nq_worker`` adds ``env_lock`` and
    ``no_cuda_context``."""
    version_of = versions if versions is not None else installed_version
    checks: list[dict[str, str]] = []

    def add(name: str, state: str, detail: str) -> None:
        checks.append({"name": name, "state": state, "detail": detail})

    if host != HOST or device not in PLACEMENTS:
        add("backend", "fail", f"the faster-whisper judge serves host {HOST!r} with --device "
                               f"cpu or cuda, not {host!r} with {device!r}")
        return checks
    try:
        fw = importlib.import_module("faster_whisper")
        ct2 = importlib.import_module("ctranslate2")
    except Exception as exc:
        add("imports", "fail", f"faster_whisper and ctranslate2 don't import "
                               f"({type(exc).__name__}: {exc}). {SETUP_HINT}")
        return checks
    fw_v, ct2_v = getattr(fw, "__version__", None), getattr(ct2, "__version__", None)
    onnx = next((v for v in map(version_of, DISTRIBUTIONS["onnxruntime_version"]) if v), None)
    av = version_of("av")
    add("imports", "pass", f"faster_whisper {fw_v} and ctranslate2 {ct2_v} import "
                           f"(onnxruntime {onnx}, av {av} installed)")
    add("faster_whisper", "pass" if fw_v == FASTER_WHISPER_VERSION else "fail",
        f"faster-whisper {fw_v}; the judge runs exactly {FASTER_WHISPER_VERSION}")
    try:
        cpu_types = sorted(str(t) for t in ct2.get_supported_compute_types("cpu"))
    except Exception as exc:
        cpu_types = []
        add("ctranslate2", "fail", f"ctranslate2 {ct2_v}: the CPU compute types can't be read "
                                   f"({type(exc).__name__}: {exc})")
    else:
        ok = ct2_v == CTRANSLATE2_VERSION and "int8" in cpu_types
        add("ctranslate2", "pass" if ok else "fail",
            f"ctranslate2 {ct2_v} (exactly {CTRANSLATE2_VERSION} needed); CPU compute types "
            f"{', '.join(cpu_types) or 'none'} (int8 needed)")
    if device == "cuda":
        cublas, cudnn = version_of("nvidia-cublas-cu12"), version_of("nvidia-cudnn-cu12")
        add("gpu_libraries", "pass" if cublas and cudnn else "fail",
            f"nvidia-cublas-cu12 {cublas}, nvidia-cudnn-cu12 {cudnn} (both needed by gpu_fp16)")
    mapped, opened = gpu_worker.libcuda_mapped(), gpu_device_files_open()
    if mapped is None or opened is None:
        add("imports_no_cuda", "not_measurable", "cannot read /proc/self/maps or /proc/self/fd")
    elif mapped or opened:
        add("imports_no_cuda", "fail",
            "after importing faster_whisper and ctranslate2: "
            + "; ".join(([] if not mapped else ["libcuda.so is mapped"])
                        + ([] if not opened else [f"{', '.join(opened)} open"])))
    else:
        add("imports_no_cuda", "pass", "after importing faster_whisper and ctranslate2, "
                                       "libcuda.so is not mapped and no GPU device file is open")
    return checks
