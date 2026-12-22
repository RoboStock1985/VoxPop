"""The NQ worker (SPEC §8.1-§8.3, §8.5, §8.7.5, §8.9.2, §9.4, §9.7.2, §16.1, §16.4).

    <nq python> -m voxpop_engine.nq_worker --home <app home> --device cpu|cuda [--fake]
                [--lease-fd <n>] [--oom-score-adj <n>] [--selfcheck]

A worker-side module (§8.15): the standard library at module level, plus the other worker-side
modules. Host ``nq`` serves ``asr.transcribe`` (§8.7.5), with ``load`` and ``unload``, in one of
§16.4's two placements:

- ``--device cpu`` (``cpu_int8``) is not a GPU process. Start-up step 6 refuses a ``--lease-fd``
  and a ``CUDA_VISIBLE_DEVICES`` that isn't exactly the empty string (exit 1, naming the problem).
  It never takes a lease section or sees a CUDA device, and it runs at ``nice`` 10
  (:func:`run_at_cpu_nice`), so a TTS host feeding the GPU wins any contention for the CPU.
- ``--device cuda`` (``gpu_fp16``) is a GPU process like a TTS host: the lease fd, a section for
  each command that does GPU work, the drain under ``LOCK_EX``, and no CUDA before its first
  leased ``load``.

:func:`main` runs §8.3 in order: the real-lease guard (C10) first in fake mode, the command line,
:func:`protocol.start_host` (steps 1-7), the CPU placement's niceness, the backend (step 8: the fake
ASR with ``--fake``, else ``backends/faster_whisper.py``), ``ready`` (step 9, plus ``judges``) and
the command loop.

:class:`NqHost` is the host's side of §8.7 for any :class:`AsrAdapter`: several models at once,
``load`` with ``evict``, ``unload``, and ``asr.transcribe``. The adapter's word rows are trimmed,
emptied ones dropped and the rest validated (``bad_output``, §8.9.2); the result document is
written after the call (``.<8 hex>.part``, fsync, rename) and summarised in ``done`` with its
SHA-256. A command that does no GPU work (a model already loaded, nothing to unload, a model that
isn't loaded, audio that isn't there) takes no lease section.

``--selfcheck`` (§9.7.2, T1) prints one report line and exits 0 or 5 instead of serving.
"""
from __future__ import annotations

import argparse
import contextlib
import functools
import gc
import hashlib
import importlib
import importlib.util
import json
import math
import numbers
import os
import platform
import sys
import threading
import time
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from types import ModuleType
from typing import Any, Final, NoReturn

from . import backends, fake_device, gpu_worker, lease, registry
from . import protocol as P
from .backends import Loaded
from .ids import canonical_json

HOST: Final = "nq"                          # §8.1 item 4
TASKS: Final = ("asr",)
DEVICES: Final = ("cpu", "cuda")
PLACEMENTS: Final[dict[str, str]] = {"cpu": "cpu_int8", "cuda": "gpu_fp16"}   # §16.4
CPU_NICE: Final = 10                        # §16.4: the CPU placement yields the CPU
ADAPTER_MODULE: Final = "voxpop_engine.backends.faster_whisper"   # the real judge (§16.2)
WORD_SLACK_S: Final = 0.1                   # §8.9.2: end_s <= duration + 0.1
FAKE_LOAD_S: Final = 0.5                    # the fake judge's load, as the fake TTS's (§9.3.3)
FAKE_STEP_S: Final = 0.02                   # a cancel check every 20 ms (§9.3.3, §9.4)
FAKE_TAKE_MODEL: Final = "chatterbox-en"    # the fake voice that speaks the self-check's take
SELFCHECK_TEXT: Final = "VoxPop self-check. One short line, for the fake judge to hear."
SELFCHECK_STEP_S: Final = 60.0


# ---------------------------------------------------------------------------
# The command line (§8.2)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Args:
    home: str
    device: str
    fake: bool = False
    lease_fd: str | None = None
    oom_score_adj: str | None = None
    selfcheck: bool = False

    @property
    def gpu(self) -> bool:
        """GPU placement: a GPU process with the lease fd (§8.1 item 2)."""
        return self.device == "cuda"

    @property
    def placement(self) -> str:
        return PLACEMENTS[self.device]


class _ArgParser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:      # never print usage and exit 2
        raise P.StartupError(f"bad arguments: {message}", reason="bad_arguments")


def parse_args(argv: Sequence[str]) -> Args:
    """§8.2's options; ``StartupError`` (``bad_arguments``) for anything else. ``--device cpu``
    with a lease fd, or without ``CUDA_VISIBLE_DEVICES=""``, is refused at start-up step 6."""
    parser = _ArgParser(prog="python -m voxpop_engine.nq_worker", add_help=False,
                        allow_abbrev=False)
    parser.add_argument("--home", required=True)
    parser.add_argument("--device", required=True)
    parser.add_argument("--fake", action="store_true")
    parser.add_argument("--lease-fd")
    parser.add_argument("--oom-score-adj")
    parser.add_argument("--selfcheck", action="store_true")
    ns = parser.parse_args(list(argv))
    args = Args(home=ns.home, device=ns.device, fake=ns.fake, lease_fd=ns.lease_fd,
                oom_score_adj=ns.oom_score_adj, selfcheck=ns.selfcheck)
    if args.device not in DEVICES:
        raise P.StartupError(f"--device must be cpu or cuda, not {args.device!r}",
                             reason="bad_arguments")
    if not os.path.isabs(args.home) or not os.path.isdir(args.home):
        raise P.StartupError(f"--home must be an absolute path to an existing folder, "
                             f"not {args.home!r}", reason="bad_arguments")
    if args.selfcheck and (args.lease_fd is not None or args.oom_score_adj is not None):
        raise P.StartupError("--selfcheck takes no --lease-fd or --oom-score-adj: it runs with "
                             "no lease", reason="bad_arguments")
    if args.gpu and not args.selfcheck and args.lease_fd is None:
        raise P.StartupError("--device cuda needs --lease-fd: the GPU NQ worker is a GPU process",
                             reason="bad_arguments")
    return args


class NqCommandParser(gpu_worker.TtsCommandParser):
    """The TTS host's rules for the NQ worker's models (a fake's ``fault`` list checked against
    the §9.5.3 catalogue; progress only for ``asr.transcribe``, the command the models report it
    for), plus one: the CPU placement refuses a ``cuda`` fault at ``load``, the one stage where
    the fake judge acts on it, since that process has no CUDA device to fail. Faults for stages
    the worker never runs (``generate``, ``prepare``) are ignored in both placements, as the fake
    ASR ignores the fake TTS's faults."""

    def __init__(self, *, gpu: bool, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self.gpu = gpu

    def parse(self, raw: bytes | bytearray | str | None) -> P.Command | None:
        command = super().parse(raw)
        if (command is not None and not self.gpu
                and any(f.get("name") == "cuda" and f.get("at") == "load"
                        for f in command.fault or ())):
            raise P.HostError("bad_request", "the CPU NQ worker has no CUDA device, so a cuda "
                              "fault at load can't happen there", details={"field": "fault"},
                              req_id=command.req_id, cmd=command.cmd)
        return command


def command_parser(args: Args) -> NqCommandParser:
    return NqCommandParser(gpu=args.gpu, fake=args.fake, models=registry.host_models(HOST),
                           tmp_dir=os.path.join(args.home, "tmp"))


# ---------------------------------------------------------------------------
# The CPU placement's priority (§16.4)
# ---------------------------------------------------------------------------

def thread_nice(tid: int = 0) -> int:
    """A thread's niceness (Linux keeps it per thread; 0 is the calling thread)."""
    return os.getpriority(os.PRIO_PROCESS, tid)


def run_at_cpu_nice(nice: int = CPU_NICE, *,
                    log: Callable[[str], None] = P.log_line) -> int:
    """§16.4: raise every thread of this process to ``nice`` (never lower it). Threads started
    later inherit it from the thread that starts them: the reader thread, the decoder's and
    CTranslate2's. A failure is logged; the worker still serves. Returns the niceness now."""
    try:
        tids = sorted(int(t) for t in os.listdir("/proc/self/task"))
    except (OSError, ValueError):
        tids = [0]
    for tid in tids:
        try:
            if thread_nice(tid) < nice:
                os.setpriority(os.PRIO_PROCESS, tid, nice)
        except OSError as exc:
            log(f"WARNING: could not run thread {tid} at nice {nice} ({exc})")
    return thread_nice()


# ---------------------------------------------------------------------------
# The adapter contract (the real judge is backends/faster_whisper.py, §16.2)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class TranscribeJob:
    """One ``asr.transcribe`` as the host hands it to the adapter (§8.7.5): no decoding options,
    no prompt and no expected text, so nothing a caller sends can bias the judge."""
    audio: str                          # an absolute path to a readable audio file
    language: str                       # ISO 639-1; never automatic detection


@dataclass
class Transcript:
    """An adapter's result. ``words`` are the model's rows exactly as it returned them
    (``word`` with its leading space, ``start_s``, ``end_s``, ``probability``); the host trims,
    drops and validates them (§8.9.2). ``segments`` are the segment statistics as the library
    reports them; ``vad`` is ``{"speech_s", "intervals"}`` or None; ``judge`` is exactly what
    ran (§8.9.2, §16.3)."""
    words: Sequence[Mapping[str, Any]]
    duration: float
    segments: Sequence[Mapping[str, Any]]
    vad: Mapping[str, Any] | None
    judge: Mapping[str, Any]
    vram_peak_mb: float | None = None
    notes: list[str] = field(default_factory=list)


class AsrAdapter:
    """One ASR library behind the NQ worker, in one placement. Every method runs on the main
    thread; ``load`` and ``transcribe`` get ``ctx`` and call ``ctx.step()`` at each step
    (``cancel: "step"``) and ``ctx.progress(frac)`` when they can.

    Rules every adapter keeps:
    - nothing before the first ``load`` maps ``libcuda.so``; the CPU placement never does;
    - ``load`` reads weights offline from :func:`backends.snapshot_dir` only;
    - ``transcribe`` decodes the audio itself and never falls back to another device, precision
      or model (§8.7.5, §16.2); a failure is an exception, never an empty transcript;
    - ``judge(model)`` is what ``ready.judges`` and every result report for that model;
    - an exception the adapter can't name is classified by the host (§8.12.3), with
      ``oom_markers`` as the library's documented out-of-memory equivalents.
    """

    device: str = "cpu"                 # §8.9.3 ``device``: ``cpu`` or ``cuda:0``
    vram_method: str = "none"           # the CPU placement has no device memory
    oom_markers: tuple[type[BaseException] | str, ...] = ()
    models_root: Path | None = None     # ``VOXPOP_MODELS``, set by ``create_adapter``

    def ready_fields(self) -> dict[str, Any]:
        """``ready``'s ``torch``, ``cuda_available`` and ``cuda_initialized`` (§8.5): no torch;
        ``cuda_initialized`` is whether ``libcuda.so`` is mapped."""
        return {"torch": None, "cuda_available": None,
                "cuda_initialized": bool(gpu_worker.libcuda_mapped())}

    def installed(self, model: registry.ModelInfo) -> bool:
        folder = backends.snapshot_dir(model, self.models_root)
        return folder is not None and folder.is_dir()

    def precision(self, model: registry.ModelInfo) -> str:
        raise NotImplementedError

    def model_rev(self, model: registry.ModelInfo) -> str:
        return model.model_rev

    def judge(self, model: registry.ModelInfo) -> dict[str, Any]:
        raise NotImplementedError

    def load(self, model: registry.ModelInfo, ctx: P.CommandContext,
             faults: Sequence[Mapping[str, Any]]) -> Loaded:
        raise NotImplementedError

    def unload(self, keys: Sequence[str], req_id: str | None = None) -> None:
        """Drop ``keys``; the host then runs ``gc.collect()`` and :meth:`free_memory`."""
        raise NotImplementedError

    def transcribe(self, model: registry.ModelInfo, job: TranscribeJob, ctx: P.CommandContext,
                   faults: Sequence[Mapping[str, Any]]) -> Transcript:
        raise NotImplementedError

    def reserved_mb(self) -> float | None:
        """Device memory this process holds; never called before the first ``load``."""
        return None

    def synchronize(self) -> None:
        """CTranslate2's results are already in host memory: nothing to wait for."""

    def has_cuda_context(self) -> bool:
        return False

    def free_memory(self) -> None:
        """After an ``oom`` or an unload; the host has run ``gc.collect()``."""


def import_adapter() -> ModuleType:
    """Import the real judge's adapter module. Its module level imports nothing heavy (§8.15)."""
    try:
        return importlib.import_module(ADAPTER_MODULE)
    except ModuleNotFoundError as exc:
        if exc.name == ADAPTER_MODULE:
            raise backends.AdapterMissing(f"the real NQ backend isn't built yet "
                                          f"(no module {ADAPTER_MODULE})") from None
        raise


def load_adapter(args: Args, *, environ: Mapping[str, str],
                 log: Callable[[str], None]) -> AsrAdapter:
    """§8.3 step 8 in real mode: ``create_adapter(host, *, app_home, models_root, device, log)``
    of :data:`ADAPTER_MODULE`. It must not map ``libcuda.so``."""
    module = import_adapter()
    create = getattr(module, "create_adapter", None)
    if not callable(create):
        raise backends.AdapterMissing(f"{module.__name__} has no create_adapter()")
    root = environ.get(backends.MODELS_ENV) or None
    adapter = create(HOST, app_home=Path(args.home), models_root=None if root is None else Path(root),
                     device=args.device, log=log)
    if not isinstance(adapter, AsrAdapter):
        raise backends.AdapterMissing(f"{module.__name__}.create_adapter() did not return an "
                                      "AsrAdapter")
    return adapter


# ---------------------------------------------------------------------------
# The fake judge (§9.4): fake_asr behind the adapter contract
# ---------------------------------------------------------------------------

@functools.cache
def _fake_asr_class() -> type:
    """``fake_asr.FakeAsr`` reporting each 20 ms step of its timed wait as progress; built on
    first use, so a real worker never imports the fakes."""
    from . import fake_asr

    class ProgressFakeAsr(fake_asr.FakeAsr):
        on_progress: Callable[[float], None] | None = None

        def _spend(self, wall_s: float, cancel: Callable[[], None] | None) -> None:
            n = max(1, math.ceil(wall_s / fake_asr.STEP_S - 1e-9)) if wall_s > 0 else 1
            for i in range(n):          # one step each: the same cancel checks and total wait
                super()._spend(wall_s / n if wall_s > 0 else 0.0, cancel)
                if self.on_progress is not None:
                    self.on_progress((i + 1) / n)

    return ProgressFakeAsr


class FakeAsrAdapter(AsrAdapter):
    """``fake_asr.FakeAsr`` (§9.4) behind the adapter contract: the real models' keys, ``device``
    and ``precision`` ``fake``, 40-zero revisions, the fake judge. Never opens a GPU device,
    whatever the placement; in GPU placement it is a fake GPU process, so it registers its
    models' budgets as fake VRAM (§9.6.2) and writes section-ledger lines (§9.6.4).

    ``load`` honours the ``at: load`` faults ``load_fail``, ``oom`` and ``cuda`` (the fake TTS's
    meaning); ``transcribe`` honours the ASR faults through ``fake_asr``."""

    device = "fake"

    def __init__(self, app_home: str | Path, *, gpu: bool,
                 environ: Mapping[str, str] | None = None,
                 sleep: Callable[[float], None] = time.sleep) -> None:
        from . import fake_asr
        self._judge = fake_asr.judge_dict
        self.app_home = Path(app_home)
        self.gpu = gpu
        self.vram_method = "fake" if gpu else "none"
        self.sleep = sleep
        self.asr = _fake_asr_class()(app_home=app_home,
                                     env=os.environ if environ is None else environ, sleep=sleep)
        self.loaded: dict[str, registry.ModelInfo] = {}

    def ready_fields(self) -> dict[str, Any]:
        return {"torch": None, "cuda_available": None, "cuda_initialized": False}

    def installed(self, model: registry.ModelInfo) -> bool:
        return True

    def precision(self, model: registry.ModelInfo) -> str:
        return "fake"

    def model_rev(self, model: registry.ModelInfo) -> str:
        return registry.FAKE_MODEL_REV

    def judge(self, model: registry.ModelInfo) -> dict[str, Any]:
        return self._judge(model.model_key)

    @contextlib.contextmanager
    def section(self, req_id: str | None) -> Iterator[None]:
        """GPU placement: ``enter``, then ``exit`` on leaving (§9.6.4). A fatal ``cuda`` error
        leaves it open, as a dying host leaves its section. Nothing without a ``req_id``."""
        if not self.gpu or req_id is None:
            yield
            return
        fake_device.enter_section(self.app_home, HOST, req_id)
        try:
            yield
        except P.HostError as exc:
            if exc.code != "cuda":
                fake_device.exit_section(self.app_home, HOST, req_id)
            raise
        except BaseException:
            fake_device.exit_section(self.app_home, HOST, req_id)
            raise
        fake_device.exit_section(self.app_home, HOST, req_id)

    def _register_vram(self) -> None:
        if self.gpu:
            fake_device.write_reservation(self.app_home, int(self.reserved_mb() or 0))

    def load(self, model: registry.ModelInfo, ctx: P.CommandContext,
             faults: Sequence[Mapping[str, Any]]) -> Loaded:
        with self.section(ctx.req_id):
            self._load(model, ctx, faults)
        return Loaded(vram_model_mb=float(model.vram_budget_mb) if self.gpu else None)

    def _load(self, model: registry.ModelInfo, ctx: P.CommandContext,
              faults: Sequence[Mapping[str, Any]]) -> None:
        key = model.model_key
        at_load = {f["name"]: f for f in faults if f.get("at") == "load"}
        print(f"fake asr: loading {key}", flush=True)       # stray output, as libraries do
        os.write(1, f"fake asr: raw stdout while loading {key}\n".encode())
        if "oom" in at_load:
            raise P.HostError("oom", f"out of memory loading {key} (fake)")
        cuda = at_load.get("cuda")
        steps = max(1, round(FAKE_LOAD_S / FAKE_STEP_S))
        for i in range(steps):
            if cuda is not None and i >= float(cuda.get("value") or 0) * steps:
                raise P.HostError("cuda", f"CUDA error while loading {key} (fake)")
            ctx.step()
            self.sleep(FAKE_STEP_S)
        if "load_fail" in at_load:
            raise P.HostError("load", f"{key} failed to load (fake)")
        self.loaded[key] = model
        self._register_vram()

    def unload(self, keys: Sequence[str], req_id: str | None = None) -> None:
        with self.section(req_id):
            for key in keys:
                self.loaded.pop(key, None)
            self._register_vram()

    def transcribe(self, model: registry.ModelInfo, job: TranscribeJob, ctx: P.CommandContext,
                   faults: Sequence[Mapping[str, Any]]) -> Transcript:
        self.asr.on_progress = ctx.progress
        try:
            with self.section(ctx.req_id):
                doc = self.asr.transcribe(job.audio, model_key=model.model_key, req_id=ctx.req_id,
                                          faults=faults, cancel=ctx.step, out_json=None,
                                          language=job.language)
        finally:
            self.asr.on_progress = None
        return Transcript(words=doc["words"], duration=doc["duration"], segments=doc["segments"],
                          vad=doc["vad"], judge=doc["judge"],
                          vram_peak_mb=float(model.vram_budget_mb) if self.gpu else None)

    def reserved_mb(self) -> float | None:
        if not self.gpu:
            return None
        return float(sum(m.vram_budget_mb for m in self.loaded.values()))

    def has_cuda_context(self) -> bool:
        return False


def make_fake_take(app_home: str | Path, path: str | Path, text: str, *,
                   model_key: str = FAKE_TAKE_MODEL, seed: int = 1,
                   faults: Sequence[Mapping[str, Any]] = ()) -> str:
    """A fake take as the slice keeps one: the fake TTS's audio for ``text`` with its sidecar
    (§9.3.2, §9.3.4), stored as a 24-bit FLAC at ``path``. Returns the audio key."""
    import soundfile as sf

    from . import fake_tts
    from . import faults as faults_mod
    info = registry.get_model(model_key)
    placed = faults_mod.normalise_faults([dict(f) for f in faults])
    params = info.validate_params({"seed": seed})
    rendered = fake_tts.render(model_key, None, seed, text, params, placed, info.sample_rate)
    key = fake_tts.audio_key(rendered.samples)
    fake_tts.write_sidecar(app_home, fake_tts.sidecar_dict(
        key=key, model_key=model_key, voice_key=None, seed=seed, text=text, rendered=rendered,
        faults=placed))
    sf.write(os.fspath(path), rendered.samples, rendered.sample_rate, format="FLAC",
             subtype="PCM_24")
    return key


# ---------------------------------------------------------------------------
# The result document (§8.9.2)
# ---------------------------------------------------------------------------

def _bad_output(message: str) -> P.HostError:
    return P.HostError("bad_output", message)


def _number(row: Mapping[str, Any], name: str, index: int) -> float | int:
    value = row.get(name)
    if (isinstance(value, bool) or not isinstance(value, numbers.Real)
            or not math.isfinite(float(value))):
        raise _bad_output(f"word {index} has no finite {name}: {value!r}")
    return value if type(value) in (int, float) else float(value)


def check_words(rows: Sequence[Mapping[str, Any]], duration: float) -> list[dict[str, Any]]:
    """§8.9.2, PLAN §10 item 7: each ``word`` trimmed of whitespace (punctuation kept) and
    dropped if empty; finite times with ``0 <= start_s <= end_s <= duration + 0.1``,
    non-decreasing ``start_s`` and ``probability`` in [0, 1]. A violation is ``bad_output``."""
    out: list[dict[str, Any]] = []
    previous = 0.0
    for i, row in enumerate(rows):
        if not isinstance(row, Mapping):
            raise _bad_output(f"word {i} is not an object")
        word = row.get("word")
        if not isinstance(word, str):
            raise _bad_output(f"word {i} has no text: {word!r}")
        text = word.strip()
        if not text:
            continue
        start, end = _number(row, "start_s", i), _number(row, "end_s", i)
        probability = _number(row, "probability", i)
        if not 0 <= start <= end <= duration + WORD_SLACK_S:
            raise _bad_output(f"word {i} ({text!r}) spans {start}-{end} s, outside the "
                              f"{duration} s of audio")
        if start < previous:
            raise _bad_output(f"word {i} ({text!r}) starts at {start} s, before the word before it")
        if not 0 <= probability <= 1:
            raise _bad_output(f"word {i} ({text!r}) has probability {probability}, outside [0, 1]")
        previous = start
        out.append({"word": text, "start_s": start, "end_s": end, "probability": probability})
    return out


def result_document(*, req_id: str, model_key: str, language: str,
                    transcript: Transcript) -> dict[str, Any]:
    """§8.9.2's ``asr_result`` from an adapter's :class:`Transcript`; ``bad_output`` when its
    duration, words, segments or VAD are malformed."""
    duration = transcript.duration
    if (isinstance(duration, bool) or not isinstance(duration, numbers.Real)
            or not math.isfinite(float(duration)) or duration < 0):
        raise _bad_output(f"the audio's duration is not a finite number of seconds: {duration!r}")
    duration = round(float(duration), 6)
    words = check_words(transcript.words, duration)
    segments = transcript.segments
    if not isinstance(segments, Sequence) or not all(isinstance(s, Mapping) for s in segments):
        raise _bad_output("the segments are not a list of objects")
    vad = transcript.vad
    if vad is not None and not isinstance(vad, Mapping):
        raise _bad_output("vad is neither an object nor null")
    if not isinstance(transcript.judge, Mapping):
        raise _bad_output("the judge is not an object")
    return {"schema": 1, "kind": "asr_result", "req_id": req_id, "model_key": model_key,
            "judge": dict(transcript.judge), "language": language, "duration": duration,
            "text": " ".join(w["word"] for w in words), "words": words,
            "segments": [dict(s) for s in segments], "vad": None if vad is None else dict(vad)}


def encode_result(doc: Mapping[str, Any]) -> bytes:
    """The document as written: canonical JSON (§1.4.3) and a newline; ``bad_output`` when it
    holds a non-finite number or a value JSON can't carry."""
    try:
        return (canonical_json(doc) + "\n").encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise _bad_output(f"the result can't be written as JSON: {exc}") from None


# ---------------------------------------------------------------------------
# The host (§8.7)
# ---------------------------------------------------------------------------

@dataclass
class _Model:
    info: registry.ModelInfo
    vram_mb: float | None


class NqHost(P.HostBackend):
    """§8.7's ``load``, ``unload`` and ``asr.transcribe`` over an :class:`AsrAdapter`. Main
    thread only; ``status`` is read at command boundaries."""

    def __init__(self, adapter: AsrAdapter, *, fake: bool, gpu: bool,
                 log: Callable[[str], None] = P.log_line) -> None:
        self.adapter = adapter
        self.fake = fake
        self.gpu = gpu
        self.models: dict[str, _Model] = {}
        self.syncs = 0
        self._context = False       # GPU placement: the device was touched (a load began)
        self._log = log

    # -- the loop's hooks ------------------------------------------------------------------------

    def needs_lease(self, command: P.Command) -> bool:
        """A section only for GPU work: not for a model already loaded with nothing to evict,
        ``unload`` with nothing loaded, or a transcription refused at once (a model that isn't
        loaded, audio that isn't a file). The CPU placement has no lease at all."""
        cmd = command.cmd
        if cmd == "load":
            return (command["model_key"] not in self.models
                    or any(k in self.models for k in command["evict"]))
        if cmd == "unload":
            keys = command["model_keys"]
            return bool(self.models) if keys is None else any(k in self.models for k in keys)
        if cmd == "asr.transcribe":
            return command["model_key"] in self.models and os.path.isfile(command["audio"])
        return super().needs_lease(command)

    def handle(self, ctx: P.CommandContext) -> Mapping[str, Any]:
        if ctx.cmd == "load":
            return self._load(ctx)
        if ctx.cmd == "unload":
            return self._unload(ctx)
        if ctx.cmd == "asr.transcribe":
            return self._transcribe(ctx)
        raise P.HostError("bad_request", f"the NQ worker does not serve {ctx.cmd}")

    def audio_duration_s(self, command: P.Command) -> float | None:
        """The input's duration for the section's bound (§8.11.2), from the file's header."""
        try:
            import soundfile as sf
            return float(sf.info(command["audio"]).duration)
        except Exception:
            return None

    def synchronize(self) -> None:
        self.syncs += 1
        self.adapter.synchronize()

    def has_cuda_context(self) -> bool:
        return self._context or bool(self.adapter.has_cuda_context())

    def status(self) -> Mapping[str, Any]:
        return {"loaded": self._loaded_list(), "vram_reserved_mb": self._reserved()}

    def unload_all(self) -> list[str]:
        """``shutdown`` and the drain, under the engine's lease or the drain's ``LOCK_EX``."""
        keys = sorted(self.models)
        if keys:
            self._drop(keys, gpu_worker.TEARDOWN_SECTION)
        return keys

    def discard(self, ctx: P.CommandContext, payload: Mapping[str, Any] | None) -> None:
        """A cancel came after the call (§8.11.1): a fresh ``load`` is undone; the loop deletes
        a transcription's ``out_json`` itself."""
        if payload is None or ctx.cmd != "load" or payload.get("already_loaded"):
            return
        key = payload.get("model_key")
        if key in self.models:
            self._drop([key], ctx.req_id)
            self._announce(ctx, "unload")

    def classify(self, exc: BaseException, command: P.Command) -> P.HostError:
        return P.classify_exception(exc, default="load" if command.cmd == "load" else "internal",
                                    oom=self.adapter.oom_markers)

    def free_memory(self, error: P.HostError) -> None:
        gc.collect()
        self.adapter.free_memory()

    # -- state -----------------------------------------------------------------------------------

    def _reserved(self) -> float | None:
        """Nothing reads device memory before the first ``load``; the CPU placement never."""
        if not self._context:
            return None
        value = self.adapter.reserved_mb()
        return None if value is None else round(float(value), 1)

    def _loaded_list(self) -> list[dict[str, Any]]:
        return [{"model_key": key, "vram_mb": m.vram_mb, "voices_cached": 0}
                for key, m in sorted(self.models.items())]

    def _announce(self, ctx: P.CommandContext, reason: str) -> None:
        """§8.8 rule 5: the set of loaded models changed."""
        ctx.emit(P.models_event(ctx.req_id, reason, self._loaded_list(), self._reserved(),
                                P.rss_mb()))

    def _drop(self, keys: Sequence[str], req_id: str | None = None) -> None:
        self.adapter.unload(keys, req_id)
        for key in keys:
            self.models.pop(key, None)
        gc.collect()
        self.adapter.free_memory()

    def _common(self, model: registry.ModelInfo) -> dict[str, Any]:
        return {"model_rev": self.adapter.model_rev(model), "device": self.adapter.device,
                "precision": self.adapter.precision(model)}

    # -- load (§8.7.1) ---------------------------------------------------------------------------

    def _load(self, ctx: P.CommandContext) -> dict[str, Any]:
        command = ctx.command
        info = command.model
        assert info is not None
        key = info.model_key
        evicted = [k for k in command["evict"] if k in self.models]
        if evicted:
            self._drop(evicted, ctx.req_id)
            self._announce(ctx, "evict")
        if key in self.models:
            return {"model_key": key, "already_loaded": True, "evicted": evicted,
                    "load_s": 0.0, "warmup_s": 0.0, "vram_model_mb": self.models[key].vram_mb,
                    "vram_reserved_mb": self._reserved(), "vram_method": self.adapter.vram_method,
                    "rss_mb": P.rss_mb(), "rss_peak_mb": None, **self._common(info)}
        if self.gpu:
            self._context = True                    # the first touch of the device
        gpu_worker.reset_peak_rss()
        started = time.monotonic()
        try:
            loaded = self.adapter.load(info, ctx, command.fault or ())
        except P.CommandCancelled:
            raise
        except Exception as exc:
            failure = exc if isinstance(exc, P.HostError) else self.classify(exc, command)
            if not failure.fatal:                   # a fatal one exits 2 at once: no more events
                self._announce(ctx, "oom" if failure.code == "oom" else "load_failed")
            if failure is exc:
                raise
            raise failure from None
        load_s = round(time.monotonic() - started, 3)
        self.models[key] = _Model(info, None if loaded.vram_model_mb is None
                                  else round(float(loaded.vram_model_mb), 1))
        self._announce(ctx, "load")
        self._log(f"loaded {key} in {load_s:.2f} s")
        return {"model_key": key, "already_loaded": False, "evicted": evicted, "load_s": load_s,
                "warmup_s": round(float(loaded.warmup_s), 3),
                "vram_model_mb": self.models[key].vram_mb, "vram_reserved_mb": self._reserved(),
                "vram_method": self.adapter.vram_method, "rss_mb": P.rss_mb(),
                "rss_peak_mb": gpu_worker.status_mb("VmHWM"), **self._common(info)}

    # -- unload (§8.7.2) -------------------------------------------------------------------------

    def _unload(self, ctx: P.CommandContext) -> dict[str, Any]:
        keys = ctx.command["model_keys"]
        targets = sorted(self.models) if keys is None else [k for k in keys if k in self.models]
        if targets:
            self._drop(targets, ctx.req_id)
            self._announce(ctx, "unload")
        return {"unloaded": targets, "vram_reserved_mb": self._reserved(), "rss_mb": P.rss_mb()}

    # -- asr.transcribe (§8.7.5, §8.9.2) ---------------------------------------------------------

    def _transcribe(self, ctx: P.CommandContext) -> dict[str, Any]:
        command = ctx.command
        key, audio = command["model_key"], command["audio"]
        model = self.models.get(key)
        if model is None:
            raise P.HostError("not_loaded", f"{key} is not loaded; send load first")
        if not os.path.isfile(audio) or not os.access(audio, os.R_OK):
            raise P.HostError("bad_request", f"audio {audio} is not a readable file",
                              details={"field": "audio"})
        job = TranscribeJob(audio=audio, language=command["language"])
        gpu_worker.reset_peak_rss()
        started = time.monotonic()
        out = self.adapter.transcribe(model.info, job, ctx, command.fault or ())
        transcribe_s = round(time.monotonic() - started, 3)
        ctx.gpu_done()                               # synchronised; outputs follow (§8.10)
        doc = result_document(req_id=ctx.req_id, model_key=key, language=job.language,
                              transcript=out)
        data = encode_result(doc)
        path = ctx.output(command["out_json"])
        gpu_worker.publish_file(path, data)
        duration = doc["duration"]
        peak = out.vram_peak_mb
        return {"out_json": path, "out_json_sha256": hashlib.sha256(data).hexdigest(),
                "word_count": len(doc["words"]), "duration": duration,
                "transcribe_s": transcribe_s,
                "rtf": round(transcribe_s / duration, 4) if duration > 0 else None,
                "vram_peak_mb": None if peak is None else round(float(peak), 1),
                "vram_reserved_mb": self._reserved(), "vram_method": self.adapter.vram_method,
                "rss_mb": P.rss_mb(), "rss_peak_mb": gpu_worker.status_mb("VmHWM"),
                "device": self.adapter.device, "precision": self.adapter.precision(model.info),
                "judge": doc["judge"], "notes": list(out.notes),
                "model_key": key, "model_rev": self.adapter.model_rev(model.info)}


# ---------------------------------------------------------------------------
# Step 8 and ready (§8.3, §8.5, §16.1)
# ---------------------------------------------------------------------------

def build_host(args: Args, *, environ: Mapping[str, str] | None = None,
               log: Callable[[str], None] = P.log_line) -> NqHost:
    """§8.3 step 8: the fake judge with ``--fake``, else the real adapter. ``StartupError`` when
    it can't be built."""
    env = os.environ if environ is None else environ
    if args.fake:
        try:
            fake_device.sec_per_sec(env)
            fake_device.time_scale(env)
        except ValueError as exc:
            raise P.StartupError(str(exc), reason="bad_environment") from None
        def sleep(seconds: float) -> None:      # an ``asr_hang`` can't outlive the engine
            P.sleep_unless_orphaned(seconds, environ=env)       # (worker-orphans errata)

        adapter: AsrAdapter = FakeAsrAdapter(args.home, gpu=args.gpu, environ=env, sleep=sleep)
    else:
        try:
            adapter = load_adapter(args, environ=env, log=log)
        except backends.AdapterMissing as exc:
            raise P.StartupError(str(exc), reason="backend_missing") from None
        except Exception as exc:
            raise P.StartupError(f"the NQ backend failed to start: {type(exc).__name__}: {exc}",
                                 reason="backend") from None
    return NqHost(adapter, fake=args.fake, gpu=args.gpu, log=log)


def build_ready(args: Args, host: NqHost, *, lease_held: bool,
                environ: Mapping[str, str] | None = None) -> dict[str, Any]:
    """§8.5's ``ready`` for this process, plus ``judges``: each model's judge as its results will
    report it (§16.1: the engine mints the judge's id from it; workers mint no ids)."""
    env = os.environ if environ is None else environ
    env_key, env_lock = gpu_worker.env_identity(fake=args.fake)
    fields = host.adapter.ready_fields()
    infos = registry.host_models(HOST)
    ready = P.ready_event(
        host=HOST, env=env_key, pid=os.getpid(), fake=args.fake,
        code_sha256=P.code_sha256(), registry_sha256=registry.registry_sha256(HOST, fake=args.fake),
        env_lock_sha256=env_lock, python=platform.python_version(),
        torch=fields.get("torch"), torch_imported="torch" in sys.modules,
        cuda_available=fields.get("cuda_available"),
        cuda_initialized=bool(fields.get("cuda_initialized")), device=args.device,
        cuda_visible_devices=env.get("CUDA_VISIBLE_DEVICES"), lease=lease_held,
        oom_score_adj=gpu_worker.read_oom_score_adj(), tasks=list(TASKS),
        limits=gpu_worker.host_limits(args.fake, env),
        models=[m.to_dict(installed=bool(host.adapter.installed(m)), fake=args.fake)
                for m in infos])
    ready["judges"] = {m.model_key: dict(host.adapter.judge(m)) for m in infos}
    return ready


def check_ready(ready: Any, args: Args) -> tuple[str, str] | None:
    """The client's ``ready`` checks (§8.5) for this placement: the CPU worker's included."""
    return P.check_ready(ready, host=HOST, fake=args.fake, device=args.device,
                         code_sha256=P.code_sha256(),
                         registry_sha256=registry.registry_sha256(HOST, fake=args.fake),
                         cpu_nq=not args.gpu)


# ---------------------------------------------------------------------------
# The self-check (§9.7.2, T1)
# ---------------------------------------------------------------------------

class _CheckFailed(Exception):
    """A self-check step found something wrong (its message is the check's detail)."""


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise _CheckFailed(message)


def _round_trip(args: Args, log: Callable[[str], None]) -> tuple[str, str]:
    """``ready`` → ``load`` → ``asr.transcribe`` of a fake take → ``shutdown``, in process with
    the fake judge, through the real parser, loop and writer (no lease). (state, detail)."""
    home = Path(args.home)
    tmp = home / "tmp"
    tmp.mkdir(parents=True, exist_ok=True)
    tag = f"selfcheck-{os.getpid()}-{os.urandom(4).hex()}"
    audio, out_json = tmp / f"{tag}.flac", tmp / f"{tag}.json"
    key = make_fake_take(home, audio, SELFCHECK_TEXT)
    from . import fake_tts
    sidecar = fake_tts.sidecar_path(home, key)
    host = build_host(args, log=log)
    model = registry.host_models(HOST)[0]
    r_cmd, w_cmd = os.pipe()
    r_ev, w_ev = os.pipe()
    writer = P.ProtocolWriter(w_ev, log=log)
    ready = build_ready(args, host, lease_held=False)
    loop = P.HostLoop(host, writer, command_parser(args), host=HOST, lease=None,
                      limits=ready["limits"], log=log)
    script = [
        {"cmd": "load", "req_id": "selfcheck:1", "model_key": model.model_key},
        {"cmd": "asr.transcribe", "req_id": "selfcheck:2", "model_key": model.model_key,
         "audio": str(audio), "language": "en", "out_json": str(out_json)},
        {"cmd": "shutdown", "req_id": "selfcheck:3"},
    ]
    reader = gpu_worker._EventReader(r_ev)      # the TTS self-check's engine side
    answers: dict[str, dict[str, Any]] = {}
    problems: list[str] = []
    closed: list[int] = []

    def drive() -> None:
        try:
            answers["ready"] = reader.next(SELFCHECK_STEP_S)
            for command in script:
                os.write(w_cmd, P.encode_line(command))
                answers[command["cmd"]] = reader.until(command["req_id"], SELFCHECK_STEP_S)
                if answers[command["cmd"]]["ev"] != "done":
                    break
        except Exception as exc:
            problems.append(f"{type(exc).__name__}: {exc}")
        finally:
            os.close(w_cmd)         # stdin EOF: a loop that is still serving drains
            closed.append(w_cmd)

    driver = threading.Thread(target=drive, name="vp-selfcheck", daemon=True)
    driver.start()
    detail = ""
    try:
        code = loop.run(r_cmd, ready=ready)
        driver.join(SELFCHECK_STEP_S)
        if not problems:
            detail = _check_round_trip(args, model, answers, code, out_json, key)
    except (_CheckFailed, OSError, RuntimeError, ValueError) as exc:
        problems.append(str(exc))
    finally:
        for fd in (r_cmd, r_ev, w_ev, w_cmd):
            if fd not in closed:
                with contextlib.suppress(OSError):
                    os.close(fd)
        for path in (audio, out_json, sidecar):
            with contextlib.suppress(OSError):
                os.unlink(path)
    if problems:
        return "fail", "; ".join(problems)[:1000]
    return "pass", detail


def _check_round_trip(args: Args, model: registry.ModelInfo,
                      answers: Mapping[str, dict[str, Any]], code: int, out_json: Path,
                      key: str) -> str:
    ready = answers.get("ready")
    _require(ready is not None, "no ready")
    problem = check_ready(ready, args)
    _require(problem is None, f"ready refused: {problem}")
    for cmd in ("load", "asr.transcribe", "shutdown"):
        event = answers.get(cmd)
        _require(event is not None, f"no answer to {cmd}")
        assert event is not None
        _require(event["ev"] == "done", f"{cmd} ended {event['ev']}: "
                                        f"{event.get('code', '')} {event.get('message', '')}")
    done = answers["asr.transcribe"]
    data = out_json.read_bytes()
    _require(hashlib.sha256(data).hexdigest() == done["out_json_sha256"],
             "the result document doesn't match its done event")
    doc = json.loads(data)
    from . import fake_tts
    sidecar = fake_tts.read_sidecar(args.home, key) or {}
    said = [w for w in sidecar.get("said") or [] if (w.get("word") or "").strip()]
    _require(doc.get("kind") == "asr_result" and len(doc.get("words") or []) == len(said) > 0
             and done["word_count"] == len(said), "the judge didn't hear the take's words")
    _require(answers["shutdown"]["unloaded"] == [model.model_key], "shutdown didn't unload")
    _require(code == P.EXIT_OK, f"the loop ended with {P.describe_exit(code)}")
    return (f"ready, load, asr.transcribe ({len(said)} words in {doc['duration']} s of a fake "
            f"take) and shutdown on the fake {model.model_key}, {args.placement}")


def run_selfcheck(args: Args, *, log: Callable[[str], None] = P.log_line,
                  environ: Mapping[str, str] | None = None) -> dict[str, Any]:
    """§9.7.2's report: ``{"schema": 1, "kind": "selfcheck", "host", "env", "mode",
    "checks": [{"name", "state", "detail"}], "result"}``. Only ``pass`` counts as passed."""
    env_map = os.environ if environ is None else environ
    env, _ = gpu_worker.env_identity(fake=args.fake)
    checks: list[dict[str, str]] = []

    def add(name: str, state: str, detail: str) -> None:
        checks.append({"name": name, "state": state, "detail": detail})

    version = platform.python_version()
    add("python", "pass" if sys.version_info[:2] >= (3, 12) else "fail",
        f"Python {version} (worker-side modules need 3.12 or later)")
    problems = gpu_worker.worker_module_problems()
    add("worker_modules", "fail" if problems else "pass",
        "; ".join(problems) if problems else
        f"{len(P.worker_module_files())} worker-side modules import, with only the standard "
        "library, numpy and soundfile at module level")
    if not args.gpu:
        visible = env_map.get("CUDA_VISIBLE_DEVICES")
        add("cpu_placement", "pass" if visible == "" else "fail",
            "CUDA_VISIBLE_DEVICES is set and empty: no CUDA device is visible" if visible == ""
            else "--device cpu needs CUDA_VISIBLE_DEVICES set to the empty string; it is "
                 + ("unset" if visible is None else repr(visible)))
    if args.fake:
        try:
            add("round_trip", *_round_trip(args, log))
        except Exception as exc:
            add("round_trip", "fail", f"{type(exc).__name__}: {exc}")
        imported = "torch" in sys.modules
        add("torch_not_imported", "fail" if imported else "pass",
            "torch was imported" if imported else "torch was never imported")
    else:
        try:
            module = import_adapter()
            check = getattr(module, "selfcheck", None)
            if not callable(check):
                add("backend", "fail", f"{module.__name__} has no selfcheck()")
            else:
                for item in check(HOST, device=args.device):
                    add(str(item.get("name")), str(item.get("state")), str(item.get("detail", "")))
        except Exception as exc:
            add("backend", "fail", f"{type(exc).__name__}: {exc}")
        add("env_lock", *gpu_worker._env_lock_check(env))
    mapped = gpu_worker.libcuda_mapped()
    add("no_cuda_context", "not_measurable" if mapped is None else ("fail" if mapped else "pass"),
        "cannot read /proc/self/maps" if mapped is None else
        ("libcuda.so is mapped" if mapped else "libcuda.so is not mapped"))
    if env == gpu_worker.FAKE_ENV:
        found = importlib.util.find_spec("torch") is not None
        add("no_torch", "fail" if found else "pass",
            "torch is importable in control" if found else "import torch fails in control")
    result = "pass" if all(c["state"] == "pass" for c in checks) else "fail"
    return {"schema": 1, "kind": "selfcheck", "host": HOST, "env": env,
            "mode": "fake" if args.fake else "real", "checks": checks, "result": result}


def selfcheck_main(args: Args) -> NoReturn:
    """Print the report as one line on the claimed stdout, then exit 0 or 5."""
    from . import netguard
    netguard.install_from_env(dict(os.environ))
    out = P.claim_stdout()          # the fake's stray prints go to stderr, not the report
    try:
        report = run_selfcheck(args)
    except Exception as exc:
        report = {"schema": 1, "kind": "selfcheck", "host": HOST,
                  "env": gpu_worker.env_identity(fake=args.fake)[0],
                  "mode": "fake" if args.fake else "real",
                  "checks": [{"name": "selfcheck", "state": "fail",
                              "detail": f"{type(exc).__name__}: {exc}"}], "result": "fail"}
    os.write(out, (json.dumps(report, separators=(",", ":")) + "\n").encode("utf-8"))
    P.exit_now(P.EXIT_OK if report["result"] == "pass" else P.EXIT_SELFCHECK_FAILED)


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------

def main(argv: Sequence[str] | None = None) -> NoReturn:
    args_list = list(sys.argv[1:] if argv is None else argv)
    if "--fake" in args_list:
        lease.forbid_real_lease_dir()       # C10: first, in every fake-mode process
    try:
        args = parse_args(args_list)
    except P.StartupError as exc:           # one fatal error on stdout, exit 1
        P.fail_startup(P.ProtocolWriter(P.claim_stdout()), exc)
    if args.selfcheck:
        selfcheck_main(args)
    start = P.start_host(fake=args.fake, gpu=args.gpu, lease_fd=args.lease_fd,   # steps 1-7
                         oom_score_adj=args.oom_score_adj)
    nice = thread_nice() if args.gpu else run_at_cpu_nice()                     # §16.4
    try:
        host = build_host(args)                                                 # step 8
        ready = build_ready(args, host, lease_held=start.lease_fd is not None)  # step 9
    except P.StartupError as exc:
        P.fail_startup(start.writer, exc)
    except Exception as exc:
        P.fail_startup(start.writer, P.StartupError(f"{type(exc).__name__}: {exc}",
                                                    reason="backend"))
    P.log_line(f"NQ worker {os.getpid()} ready: {args.placement}, "
               f"{'fake' if args.fake else 'real'} mode, env {ready['env']}, nice {nice}")
    P.serve(start, host, command_parser(args), host=HOST, ready=ready, limits=ready["limits"])


if __name__ == "__main__":
    main()
