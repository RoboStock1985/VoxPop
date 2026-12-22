"""The TTS host (SPEC §8.1-§8.3, §8.5, §8.7, §8.9, §9.2, §9.7.2).

    <env python> -m voxpop_engine.gpu_worker --host <key> --home <app home> [--fake]
                 [--lease-fd <n>] [--oom-score-adj <n>] [--selfcheck]

A worker-side module (§8.15): the standard library, numpy and soundfile at module level, plus the
other worker-side modules. :func:`main` runs §8.3's steps in order: :func:`protocol.start_host`
(steps 1-7: socket guard, stdout claimed, signals, PDEATHSIG with SIGTERM, parent check, the lease
fd, ``--oom-score-adj``), then the backend for ``--host`` (step 8), then ``ready`` (step 9, §8.5)
and the command loop (:func:`protocol.serve`). A fake process arms the real-lease guard (C10)
before anything else.

Step 8 picks the backend: ``--fake`` runs :class:`FakeAdapter` over ``fake_tts`` (§9.3), which never
imports torch or a model library; otherwise ``backends.load_adapter`` builds the real adapter for
``--host``, whose libraries load inside its first leased ``load`` (§8.3 step 8).

:class:`TtsHost` is the host's side of §8.7 for any adapter: several models at once; ``load`` with
``evict``; ``unload``; a per-model LRU voice cache of ``voice.cache_max`` entries; ``voice_unknown``
for a voice the cache doesn't hold (and the fake's ``voice_unknown`` fault, which forgets the voice
once, as a restart would); generation telemetry (§8.9.3); the WAV checked and written after the GPU
work (``.<8 hex>.part``, fsync, rename; §8.9.1); and a ``models`` event whenever the set of loaded
models changes (§8.8 rule 5). A command that does no GPU work (a model already loaded, a voice
cache hit, nothing to unload, a model or voice that isn't there) takes no lease section.

``--selfcheck`` (§9.7.2, T1) prints one report line and exits 0 or 5 instead of serving.
"""
from __future__ import annotations

import argparse
import ast
import collections
import dataclasses
import gc
import importlib
import importlib.util
import json
import os
import platform
import re
import select
import signal
import struct
import sys
import threading
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Final, NoReturn

import numpy as np

from . import backends, faults, lease, registry
from . import protocol as P
from .backends import Generated, GenerateJob, Loaded, TtsAdapter

TASKS: Final = ("tts",)
DEVICE: Final = "cuda"                      # every TTS host is a GPU process (§8.1)
ENV_STAMP: Final = "voxpop-env.json"        # §14: <env prefix>/voxpop-env.json
FAKE_ENV: Final = "control"                 # §8.5: fakes in T0 and e2e run control's Python
UNSTAMPED_ENV: Final = "unstamped"          # real mode with no stamp; the engine refuses it
VOICE_INPUTS: Final = ("ref_audio", "ref_text", "preset", "embedding")
# ModelInfo.progress names the model's calls; §8.8 rule 2 needs the commands they belong to.
PROGRESS_CALLS: Final[dict[str, str]] = {"synthesize": "tts.generate",
                                         "transcribe": "asr.transcribe"}
_HEX64: Final = re.compile(r"[0-9a-f]{64}")
# Top-level packages a worker-side module may import at module level besides the standard
# library (§8.15).
MODULE_LEVEL_ALLOWED: Final = frozenset({"numpy", "soundfile", "voxpop_engine", "__future__"})
SELFCHECK_TEXT: Final = "VoxPop self-check: one short line, spoken by the fake voice."
SELFCHECK_STEP_S: Final = 60.0
TEARDOWN_SECTION: Final = "teardown"        # the ledger's name for a shutdown or drain unload


def tts_hosts() -> list[str]:
    """The §1.1.4 host keys this module serves: the hosts whose models are all ``tts``."""
    return sorted(h for h, keys in registry.HOSTS.items()
                  if keys and all(registry.MODELS[k].task == "tts" for k in keys))


# ---------------------------------------------------------------------------
# The command line (§8.2)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Args:
    host: str
    home: str
    fake: bool = False
    lease_fd: str | None = None
    oom_score_adj: str | None = None
    selfcheck: bool = False


class _ArgParser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:      # never print usage and exit 2
        raise P.StartupError(f"bad arguments: {message}", reason="bad_arguments")


def parse_args(argv: Sequence[str]) -> Args:
    """§8.2's options; ``StartupError`` (``bad_arguments``) for anything else."""
    parser = _ArgParser(prog="python -m voxpop_engine.gpu_worker", add_help=False,
                        allow_abbrev=False)
    parser.add_argument("--host", required=True)
    parser.add_argument("--home", required=True)
    parser.add_argument("--fake", action="store_true")
    parser.add_argument("--lease-fd")
    parser.add_argument("--oom-score-adj")
    parser.add_argument("--selfcheck", action="store_true")
    ns = parser.parse_args(list(argv))
    args = Args(host=ns.host, home=ns.home, fake=ns.fake, lease_fd=ns.lease_fd,
                oom_score_adj=ns.oom_score_adj, selfcheck=ns.selfcheck)
    served = tts_hosts()
    if args.host not in served:
        raise P.StartupError(f"--host {args.host!r} is not a TTS host this module serves "
                             f"({', '.join(served)})", reason="bad_arguments")
    if not os.path.isabs(args.home) or not os.path.isdir(args.home):
        raise P.StartupError(f"--home must be an absolute path to an existing folder, "
                             f"not {args.home!r}", reason="bad_arguments")
    if args.selfcheck and (args.lease_fd is not None or args.oom_score_adj is not None):
        raise P.StartupError("--selfcheck takes no --lease-fd or --oom-score-adj: it runs with "
                             "no lease", reason="bad_arguments")
    return args


# ---------------------------------------------------------------------------
# Commands: faults normalised, progress only where the model reports it
# ---------------------------------------------------------------------------

def progress_commands(model: registry.ModelInfo | None) -> frozenset[str]:
    """The commands ``model`` reports progress for (§8.6 ``progress``, §8.8 rule 2)."""
    if model is None:
        return frozenset()
    return frozenset(PROGRESS_CALLS.get(name, name) for name in model.progress)


class TtsCommandParser(P.CommandParser):
    """The protocol's parser, plus two host rules:

    - a fake host's ``fault`` list is checked against the §9.5.3 catalogue and gets its defaults
      (``faults.normalise_faults``); an unknown name or stage is ``bad_request``;
    - ``progress: true`` is honoured only for the commands the model's ``progress`` lists
      (§8.8 rule 2), so a Chatterbox ``load`` asking for progress gets none.
    """

    def parse(self, raw: bytes | bytearray | str | None) -> P.Command | None:
        command = super().parse(raw)
        if command is None:
            return None
        changed: dict[str, Any] = {}
        if command.fault is not None:          # only a fake parser lets one through
            try:
                changed["fault"] = faults.normalise_faults(command.fault)
            except faults.FaultError as exc:
                raise P.HostError("bad_request", str(exc), details={"field": "fault"},
                                  req_id=command.req_id, cmd=command.cmd) from None
        if command.progress and command.cmd not in progress_commands(command.model):
            changed["progress"] = False
        if changed:
            command = dataclasses.replace(command, args={**command.args, **changed})
        return command


# ---------------------------------------------------------------------------
# Memory readings (§8.7.1, §8.9.3)
# ---------------------------------------------------------------------------

def reset_peak_rss() -> None:
    """Reset ``VmHWM`` (``5`` to ``/proc/self/clear_refs``), so the next peak is this call's."""
    try:
        with open("/proc/self/clear_refs", "w", encoding="ascii") as f:
            f.write("5")
    except OSError:
        pass


def status_mb(name: str) -> float | None:
    """A ``/proc/self/status`` memory field (``VmRSS``, ``VmHWM``) in MiB."""
    key = name.encode() + b":"
    try:
        with open("/proc/self/status", "rb") as f:
            for line in f:
                if line.startswith(key):
                    return round(int(line.split()[1]) / 1024, 1)
    except (OSError, ValueError, IndexError):
        pass
    return None


def read_oom_score_adj() -> int:
    try:
        with open("/proc/self/oom_score_adj", encoding="ascii") as f:
            return int(f.read().strip())
    except (OSError, ValueError):
        return 0


# ---------------------------------------------------------------------------
# Audio out (§8.9.1)
# ---------------------------------------------------------------------------

def checked_audio(samples: Any, channels: int) -> np.ndarray:
    """The model's samples as ``(frames, channels)`` float32, or ``bad_output``: no frames, the
    wrong shape, or a NaN or infinite sample (§8.9.1)."""
    try:
        arr = np.asarray(samples)
    except Exception as exc:
        raise P.HostError("bad_output", f"the model's output is not audio: {exc}") from None
    if arr.ndim == 1:
        arr = arr.reshape(-1, 1)
    if arr.ndim != 2 or arr.shape[1] != channels or not np.issubdtype(arr.dtype, np.floating):
        raise P.HostError("bad_output", f"the model returned audio of shape {tuple(arr.shape)} "
                                        f"({arr.dtype}); expected floating-point samples of shape "
                                        f"(frames, {channels})")
    if arr.shape[0] == 0:
        raise P.HostError("bad_output", "the model returned no frames")
    if not np.all(np.isfinite(arr)):
        raise P.HostError("bad_output", "the model returned NaN or infinite samples")
    return arr.astype(np.float32, copy=False)


def float_wav_bytes(samples: np.ndarray, sample_rate: int) -> bytes:
    """A 32-bit float WAV of ``(frames, channels)`` samples, exactly as given.

    Written by hand, so the same samples always give the same bytes (libsndfile stamps the time
    into a float WAV's PEAK chunk); for mono it is byte-identical to ``fake_tts.wav_bytes``.
    """
    frames, channels = samples.shape
    data = np.ascontiguousarray(samples, dtype="<f4").tobytes()
    fmt = struct.pack("<HHIIHH", 3, channels, sample_rate, sample_rate * 4 * channels,
                      4 * channels, 32)
    fact = struct.pack("<I", frames)
    body = (b"WAVE" + b"fmt " + struct.pack("<I", len(fmt)) + fmt
            + b"fact" + struct.pack("<I", len(fact)) + fact
            + b"data" + struct.pack("<I", len(data)) + data)
    return b"RIFF" + struct.pack("<I", len(body)) + body


def publish_file(path: str | os.PathLike[str], data: bytes) -> None:
    """``<path>.<8 hex>.part`` in the same folder, flushed and fsynced, then renamed into place
    (§1.8.8). On any failure nothing is left behind."""
    target = os.fspath(path)
    part = f"{target}.{os.urandom(4).hex()}.part"
    fd = os.open(part, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_CLOEXEC, 0o644)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(part, target)
    except BaseException:
        try:
            os.unlink(part)
        except OSError:
            pass
        raise
    try:
        dir_fd = os.open(os.path.dirname(target) or ".", os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(dir_fd)
        finally:
            os.close(dir_fd)
    except OSError:
        pass


# ---------------------------------------------------------------------------
# The fake backend (§9.3)
# ---------------------------------------------------------------------------

class FakeAdapter(TtsAdapter):
    """``fake_tts.FakeTts`` behind the adapter contract: the real host's keys and ParamSpecs,
    ``device``, ``precision`` and ``vram_method`` ``fake``, 40-zero revisions, ledger sections
    and VRAM registration with the fake device (§9.3.1, §9.6.2, §9.6.4). Never imports torch."""

    device = "fake"
    vram_method = "fake"

    def __init__(self, app_home: str | Path, host: str,
                 environ: Mapping[str, str] | None = None) -> None:
        from . import fake_tts
        self._fake_tts = fake_tts
        env = os.environ if environ is None else environ
        # The fake's waits end once the engine is gone, so a ``hang`` can't outlive it
        # (worker-orphans errata; §4.6 step 3: a hung host drains once the engine has exited).
        def sleep(seconds: float) -> None:
            P.sleep_unless_orphaned(seconds, environ=env)

        self.tts = fake_tts.FakeTts(app_home=app_home, env=env, host=host, sleep=sleep)
        self._owners: dict[str, set[str]] = {}      # voice key -> the models caching it

    def ready_fields(self) -> dict[str, Any]:
        return {"torch": None, "cuda_available": None, "cuda_initialized": False}

    def installed(self, model: registry.ModelInfo) -> bool:
        return True

    def precision(self, model: registry.ModelInfo) -> str:
        return "fake"

    def model_rev(self, model: registry.ModelInfo) -> str:
        return registry.FAKE_MODEL_REV

    def load(self, model: registry.ModelInfo, ctx: P.CommandContext,
             faults: Sequence[Mapping[str, Any]]) -> Loaded:
        self.tts.load(model.model_key, faults, cancel=ctx.step, req_id=ctx.req_id)
        return Loaded(vram_model_mb=float(model.vram_budget_mb), warmup_s=0.0)

    def unload(self, keys: Sequence[str], req_id: str | None = None) -> None:
        with self.tts.section(req_id):          # the ledger records a leased unload (§9.6.4)
            self.tts.unload(list(keys))

    def prepare(self, model: registry.ModelInfo, voice_key: str, inputs: Mapping[str, Any],
                ctx: P.CommandContext, faults: Sequence[Mapping[str, Any]]) -> tuple[Any, float]:
        paths = list(inputs.get("ref_audio") or [])
        band = self.tts.prepare(voice_key, paths[0] if paths else None, faults,
                                cancel=ctx.step, req_id=ctx.req_id)
        try:
            for path in paths[1:]:                  # §9.3.3: each ref_audio must decode
                self._check_decodes(path)
        except P.HostError:
            if not self._owners.get(voice_key):
                self.tts.voices.pop(voice_key, None)
            raise
        self._owners.setdefault(voice_key, set()).add(model.model_key)
        return band, 0.0

    @staticmethod
    def _check_decodes(path: str) -> None:
        import soundfile as sf
        try:
            data, _ = sf.read(str(path), dtype="float32")
            if data.size == 0:
                raise ValueError("empty")
        except Exception as exc:
            raise P.HostError("voice_invalid",
                              f"reference audio does not decode: {exc}") from None

    def forget_voice(self, model_key: str, voice_key: str) -> None:
        owners = self._owners.get(voice_key)
        if owners is not None:
            owners.discard(model_key)
            if owners:
                return
            del self._owners[voice_key]
        self.tts.voices.pop(voice_key, None)

    def generate(self, model: registry.ModelInfo, job: GenerateJob, ctx: P.CommandContext,
                 faults: Sequence[Mapping[str, Any]]) -> Generated:
        # A fake ``hang`` sets SIGTERM to SIG_IGN for its wait (§9.5.3); afterwards the host
        # drains on SIGTERM again (§8.11.5), so PDEATHSIG still works (worker-orphans errata).
        main = threading.current_thread() is threading.main_thread()
        term = signal.getsignal(signal.SIGTERM) if main else None
        try:
            result = self.tts.generate(model.model_key, job.text, voice_key=job.voice_key,
                                       params=job.params, faults=faults, out_path=None,
                                       cancel=ctx.step, progress=ctx.progress,
                                       req_id=ctx.req_id)
        finally:
            if term is not None and signal.getsignal(signal.SIGTERM) != term:
                signal.signal(signal.SIGTERM, term)
        return Generated(samples=result.samples, sample_rate=result.sample_rate,
                         seed_used=result.seed_used, params_resolved=dict(result.params_resolved),
                         vram_peak_mb=float(result.vram_peak_mb))

    def reserved_mb(self) -> float | None:
        return float(self.tts.reserved_mb())


# ---------------------------------------------------------------------------
# The host (§8.7)
# ---------------------------------------------------------------------------

@dataclass
class _Voice:
    conditioning: Any
    size_mb: float


@dataclass
class _Model:
    info: registry.ModelInfo
    vram_mb: float | None
    voices: collections.OrderedDict[str, _Voice] = field(default_factory=collections.OrderedDict)

    @property
    def cache_max(self) -> int:
        return max(1, int((self.info.voice or {}).get("cache_max") or 1))

    @property
    def cache_mb(self) -> float:
        return round(sum(v.size_mb for v in self.voices.values()), 3)


class TtsHost(P.HostBackend):
    """§8.7's ``load``, ``unload``, ``voice.prepare`` and ``tts.generate`` over a
    :class:`TtsAdapter`. Main thread only; ``status`` is read at command boundaries."""

    def __init__(self, adapter: TtsAdapter, *, host: str, fake: bool,
                 log: Callable[[str], None] = P.log_line) -> None:
        self.adapter = adapter
        self.host = host
        self.fake = fake
        self.models: dict[str, _Model] = {}
        self.syncs = 0
        self._context = False                       # the device was touched (a load began)
        self._forgotten: set[tuple[str, str]] = set()   # where the voice_unknown fault fired
        self._log = log

    # -- the loop's hooks ------------------------------------------------------------------------

    def needs_lease(self, command: P.Command) -> bool:
        """A section only for GPU work (§8.7's table): not for a model already loaded with
        nothing to evict, ``unload`` with nothing loaded, a voice cache hit, or a model or voice
        that isn't there (answered at once)."""
        cmd = command.cmd
        if cmd == "load":
            return (command["model_key"] not in self.models
                    or any(k in self.models for k in command["evict"]))
        if cmd == "unload":
            keys = command["model_keys"]
            return bool(self.models) if keys is None else any(k in self.models for k in keys)
        model = self.models.get(command["model_key"]) if cmd in (
            "voice.prepare", "tts.generate") else None
        if cmd == "voice.prepare":
            return model is not None and command["voice_key"] not in model.voices
        if cmd == "tts.generate":
            if model is None:
                return False
            voice_key = command["voice_key"]
            return voice_key is None or (voice_key in model.voices
                                         and not self._voice_unknown_due(command))
        return super().needs_lease(command)

    def handle(self, ctx: P.CommandContext) -> Mapping[str, Any]:
        if ctx.cmd == "load":
            return self._load(ctx)
        if ctx.cmd == "unload":
            return self._unload(ctx)
        if ctx.cmd == "voice.prepare":
            return self._prepare(ctx)
        if ctx.cmd == "tts.generate":
            return self._generate(ctx)
        raise P.HostError("bad_request", f"the TTS host does not serve {ctx.cmd}")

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
            self._drop(keys, TEARDOWN_SECTION)
        return keys

    def discard(self, ctx: P.CommandContext, payload: Mapping[str, Any] | None) -> None:
        """A cancel came after the call (§8.11.1): undo what the command added."""
        if payload is None:
            return
        if ctx.cmd == "load" and not payload.get("already_loaded"):
            key = payload.get("model_key")
            if key in self.models:
                self._drop([key], ctx.req_id)
                self._announce(ctx, "unload")
        elif ctx.cmd == "voice.prepare" and not payload.get("cached"):
            model = self.models.get(payload.get("model_key"))
            voice_key = payload.get("voice_key")
            if model is not None and voice_key in model.voices:
                del model.voices[voice_key]
                self.adapter.forget_voice(model.info.model_key, voice_key)

    def classify(self, exc: BaseException, command: P.Command) -> P.HostError:
        return P.classify_exception(exc, default="load" if command.cmd == "load" else "internal",
                                    oom=self.adapter.oom_markers)

    def free_memory(self, error: P.HostError) -> None:
        gc.collect()
        self.adapter.free_memory()

    # -- state -----------------------------------------------------------------------------------

    def _reserved(self) -> float | None:
        """Nothing reads device memory before the first ``load`` (no CUDA before it, §8.3)."""
        if not self._context:
            return None
        value = self.adapter.reserved_mb()
        return None if value is None else round(float(value), 1)

    def _loaded_list(self) -> list[dict[str, Any]]:
        return [{"model_key": key, "vram_mb": m.vram_mb, "voices_cached": len(m.voices)}
                for key, m in sorted(self.models.items())]

    def _announce(self, ctx: P.CommandContext, reason: str) -> None:
        """§8.8 rule 5: the set of loaded models changed."""
        ctx.emit(P.models_event(ctx.req_id, reason, self._loaded_list(), self._reserved(),
                                P.rss_mb()))

    def _drop(self, keys: Sequence[str], req_id: str | None = None) -> None:
        """Unload ``keys`` with their voice caches, then free memory (§8.7.2)."""
        for key in keys:
            model = self.models.get(key)
            if model is not None:
                for voice_key in list(model.voices):
                    self.adapter.forget_voice(key, voice_key)
        self.adapter.unload(keys, req_id)
        for key in keys:
            self.models.pop(key, None)
        gc.collect()
        self.adapter.free_memory()

    def _voice_unknown_due(self, command: P.Command) -> bool:
        """The fake ``voice_unknown`` fault: once per model and voice, as after a restart."""
        voice_key = command["voice_key"]
        return (self.fake and voice_key is not None
                and any(f.get("name") == "voice_unknown" for f in command.fault or ())
                and (command["model_key"], voice_key) not in self._forgotten)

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
            self._context = True
            self._drop(evicted, ctx.req_id)
            self._announce(ctx, "evict")
        if key in self.models:
            return {"model_key": key, "already_loaded": True, "evicted": evicted,
                    "load_s": 0.0, "warmup_s": 0.0, "vram_model_mb": self.models[key].vram_mb,
                    "vram_reserved_mb": self._reserved(), "vram_method": self.adapter.vram_method,
                    "rss_mb": P.rss_mb(), "rss_peak_mb": None, **self._common(info)}
        self._context = True                        # the first touch of the device
        reset_peak_rss()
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
                "rss_peak_mb": status_mb("VmHWM"), **self._common(info)}

    # -- unload (§8.7.2) -------------------------------------------------------------------------

    def _unload(self, ctx: P.CommandContext) -> dict[str, Any]:
        keys = ctx.command["model_keys"]
        targets = sorted(self.models) if keys is None else [k for k in keys if k in self.models]
        if targets:
            self._drop(targets, ctx.req_id)
            self._announce(ctx, "unload")
        return {"unloaded": targets, "vram_reserved_mb": self._reserved(), "rss_mb": P.rss_mb()}

    # -- voice.prepare (§8.7.3) ------------------------------------------------------------------

    def _prepare(self, ctx: P.CommandContext) -> dict[str, Any]:
        command = ctx.command
        key, voice_key = command["model_key"], command["voice_key"]
        model = self.models.get(key)
        if model is None:
            raise P.HostError("not_loaded", f"{key} is not loaded; send load first")
        if voice_key in model.voices:               # a hit: no lease, answered at once
            model.voices.move_to_end(voice_key)
            return self._prepare_done(model, voice_key, cached=True, prepare_s=0.0, evicted=[])
        inputs = {name: command[name] for name in VOICE_INPUTS if command[name] is not None}
        started = time.monotonic()
        conditioning, size_mb = self.adapter.prepare(model.info, voice_key, inputs, ctx,
                                                     command.fault or ())
        prepare_s = round(time.monotonic() - started, 3)
        model.voices[voice_key] = _Voice(conditioning, float(size_mb or 0.0))
        evicted: list[str] = []
        while len(model.voices) > model.cache_max:  # least recently used first
            old, _ = model.voices.popitem(last=False)
            evicted.append(old)
            self.adapter.forget_voice(key, old)
        return self._prepare_done(model, voice_key, cached=False, prepare_s=prepare_s,
                                  evicted=evicted)

    @staticmethod
    def _prepare_done(model: _Model, voice_key: str, *, cached: bool, prepare_s: float,
                      evicted: list[str]) -> dict[str, Any]:
        return {"model_key": model.info.model_key, "voice_key": voice_key, "cached": cached,
                "prepare_s": prepare_s, "cache_mb": model.cache_mb, "evicted_voices": evicted,
                "voices_cached": len(model.voices)}

    # -- tts.generate (§8.7.4, §8.9) -------------------------------------------------------------

    def _generate(self, ctx: P.CommandContext) -> dict[str, Any]:
        command = ctx.command
        key, voice_key = command["model_key"], command["voice_key"]
        model = self.models.get(key)
        if model is None:
            raise P.HostError("not_loaded", f"{key} is not loaded; send load first")
        conditioning = None
        if voice_key is not None:
            if self._voice_unknown_due(command):    # the fault: forget it once, as a restart
                self._forgotten.add((key, voice_key))
                if model.voices.pop(voice_key, None) is not None:
                    self.adapter.forget_voice(key, voice_key)
            voice = model.voices.get(voice_key)
            if voice is None:
                raise P.HostError("voice_unknown", f"voice {voice_key} is not prepared for {key}",
                                  details={"voice_key": voice_key})
            model.voices.move_to_end(voice_key)
            conditioning = voice.conditioning
        params = dict(command.params_resolved or {})
        job = GenerateJob(text=command["text"], language=command["language"],
                          seed=command["seed"], params=params, voice_key=voice_key,
                          conditioning=conditioning)
        reset_peak_rss()
        started = time.monotonic()
        out = self.adapter.generate(model.info, job, ctx, command.fault or ())
        gen_s = round(time.monotonic() - started, 3)
        ctx.gpu_done()                               # synchronised; outputs follow (§8.10)
        audio = checked_audio(out.samples, model.info.channels)
        sample_rate = int(out.sample_rate)
        frames, channels = audio.shape
        path = ctx.output(command["out_wav"])
        publish_file(path, float_wav_bytes(audio, sample_rate))
        duration = round(frames / sample_rate, 6)
        return {"out_wav": path, "sample_rate": sample_rate, "channels": channels,
                "frames": frames, "duration": duration, "text_chars": len(command["text"]),
                "gen_s": gen_s, "rtf": round(gen_s / duration, 4),
                "vram_peak_mb": out.vram_peak_mb, "vram_reserved_mb": self._reserved(),
                "vram_method": self.adapter.vram_method, "rss_mb": P.rss_mb(),
                "rss_peak_mb": status_mb("VmHWM"), "seed_used": out.seed_used,
                "params_resolved": dict(out.params_resolved), "notes": list(out.notes),
                **self._common(model.info)}


# ---------------------------------------------------------------------------
# Step 8 and ready (§8.3, §8.5)
# ---------------------------------------------------------------------------

def env_stamp(prefix: str | os.PathLike[str] | None = None) -> dict[str, Any] | None:
    """The interpreter's environment stamp (§14), ``<sys.prefix>/voxpop-env.json``."""
    path = Path(sys.prefix if prefix is None else prefix) / ENV_STAMP
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def env_identity(*, fake: bool, prefix: str | os.PathLike[str] | None = None
                 ) -> tuple[str, str | None]:
    """``ready``'s ``env`` and ``env_lock_sha256`` from the stamp. With no stamp: ``control``
    and null in fake mode; ``unstamped`` and null in real mode, which the engine refuses."""
    stamp = env_stamp(prefix) or {}
    env = stamp.get("env")
    lock = stamp.get("env_lock_sha256")
    if not isinstance(env, str) or not env:
        env = FAKE_ENV if fake else UNSTAMPED_ENV
    if not (isinstance(lock, str) and _HEX64.fullmatch(lock)):
        lock = None
    return env, lock


def host_limits(fake: bool, environ: Mapping[str, str] | None = None) -> dict[str, float]:
    """``ready.limits`` (§8.11.2); fake values scaled by ``VOXPOP_FAKE_TIME_SCALE`` (§9.6.5)."""
    if not fake:
        return P.default_limits(False)
    from .fake_device import time_scale
    return P.default_limits(True, time_scale(environ))


def build_host(args: Args, *, environ: Mapping[str, str] | None = None,
               log: Callable[[str], None] = P.log_line) -> TtsHost:
    """§8.3 step 8: the backend for ``--host``. ``StartupError`` when it can't be built."""
    env = os.environ if environ is None else environ
    if args.fake:
        from .fake_device import sec_per_sec, time_scale
        try:
            sec_per_sec(env)
            time_scale(env)
        except ValueError as exc:
            raise P.StartupError(str(exc), reason="bad_environment") from None
        adapter: TtsAdapter = FakeAdapter(args.home, args.host, env)
    else:
        try:
            adapter = backends.load_adapter(args.host, app_home=args.home,
                                            models_root=env.get(backends.MODELS_ENV) or None,
                                            log=log)
        except backends.AdapterMissing as exc:
            raise P.StartupError(str(exc), reason="backend_missing") from None
        except Exception as exc:
            raise P.StartupError(f"the {args.host} backend failed to start: "
                                 f"{type(exc).__name__}: {exc}", reason="backend") from None
    return TtsHost(adapter, host=args.host, fake=args.fake, log=log)


def build_ready(args: Args, host: TtsHost, *, lease_held: bool,
                environ: Mapping[str, str] | None = None) -> dict[str, Any]:
    """§8.5's ``ready`` for this process."""
    env = os.environ if environ is None else environ
    env_key, env_lock = env_identity(fake=args.fake)
    fields = host.adapter.ready_fields()
    models = [m.to_dict(installed=bool(host.adapter.installed(m)), fake=args.fake)
              for m in registry.host_models(args.host)]
    return P.ready_event(
        host=args.host, env=env_key, pid=os.getpid(), fake=args.fake,
        code_sha256=P.code_sha256(), registry_sha256=registry.registry_sha256(args.host,
                                                                             fake=args.fake),
        env_lock_sha256=env_lock, python=platform.python_version(),
        torch=fields.get("torch"), torch_imported="torch" in sys.modules,
        cuda_available=fields.get("cuda_available"),
        cuda_initialized=bool(fields.get("cuda_initialized")), device=DEVICE,
        cuda_visible_devices=env.get("CUDA_VISIBLE_DEVICES"), lease=lease_held,
        oom_score_adj=read_oom_score_adj(), tasks=list(TASKS),
        limits=host_limits(args.fake, env), models=models)


def command_parser(args: Args) -> TtsCommandParser:
    return TtsCommandParser.for_host(args.host, fake=args.fake,
                                     tmp_dir=os.path.join(args.home, "tmp"))


# ---------------------------------------------------------------------------
# The self-check (§9.7.2, T1)
# ---------------------------------------------------------------------------

def _is_type_checking(node: ast.If) -> bool:
    test = node.test
    return ((isinstance(test, ast.Name) and test.id == "TYPE_CHECKING")
            or (isinstance(test, ast.Attribute) and test.attr == "TYPE_CHECKING"))


def module_level_imports(source: str) -> set[str]:
    """The top-level packages a module imports when it is imported: module and class bodies,
    including ``if``/``try``/``with`` blocks, but not function bodies, ``if TYPE_CHECKING:``
    blocks or relative imports."""
    found: set[str] = set()

    def walk(body: list[ast.stmt]) -> None:
        for node in body:
            if isinstance(node, ast.Import):
                found.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                if node.level == 0 and node.module:
                    found.add(node.module.split(".")[0])
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            elif isinstance(node, ast.If):
                if not _is_type_checking(node):
                    walk(node.body)
                walk(node.orelse)
            elif isinstance(node, ast.Try) or type(node).__name__ == "TryStar":
                walk(node.body)                     # type: ignore[attr-defined]
                for handler in node.handlers:       # type: ignore[attr-defined]
                    walk(handler.body)
                walk(node.orelse)                   # type: ignore[attr-defined]
                walk(node.finalbody)                # type: ignore[attr-defined]
            elif isinstance(node, (ast.With, ast.AsyncWith, ast.For, ast.AsyncFor, ast.While)):
                walk(node.body)
                walk(getattr(node, "orelse", []))
            elif isinstance(node, ast.ClassDef):
                walk(node.body)
    walk(ast.parse(source).body)
    return found


def _module_name(rel: str) -> str:
    parts = rel[:-3].split("/")
    if parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join(["voxpop_engine", *parts])


def worker_module_problems() -> list[str]:
    """§8.15, checked by §9.7.2: every worker-side module imports on this interpreter, and
    imports only the standard library, numpy and soundfile at module level."""
    problems: list[str] = []
    stdlib = set(sys.stdlib_module_names)
    for rel, path in P.worker_module_files():
        try:
            names = module_level_imports(path.read_text(encoding="utf-8"))
        except (OSError, SyntaxError, ValueError) as exc:
            problems.append(f"{rel}: cannot be read or parsed ({type(exc).__name__}: {exc})")
            continue
        extra = sorted(n for n in names if n not in stdlib and n not in MODULE_LEVEL_ALLOWED)
        if extra:
            problems.append(f"{rel} imports {', '.join(extra)} at module level")
        try:
            importlib.import_module(_module_name(rel))
        except Exception as exc:
            problems.append(f"{rel} does not import: {type(exc).__name__}: {exc}")
    return problems


def libcuda_mapped() -> bool | None:
    try:
        with open("/proc/self/maps", encoding="utf-8", errors="replace") as f:
            return any("libcuda.so" in line for line in f)
    except OSError:
        return None


class _EventReader:
    """Reads event lines from a pipe with a timeout (the self-check's engine side)."""

    def __init__(self, fd: int) -> None:
        self.fd = fd
        self._buf = b""
        self.events: list[dict[str, Any]] = []

    def next(self, timeout: float) -> dict[str, Any]:
        deadline = time.monotonic() + timeout
        while b"\n" not in self._buf:
            left = deadline - time.monotonic()
            if left <= 0:
                raise TimeoutError(f"no event within {timeout:.0f} s")
            ready, _, _ = select.select([self.fd], [], [], left)
            if ready:
                chunk = os.read(self.fd, 65536)
                if not chunk:
                    raise EOFError("the event pipe closed")
                self._buf += chunk
        line, self._buf = self._buf.split(b"\n", 1)
        event = P.decode_event(line)
        self.events.append(event)
        return event

    def until(self, req_id: str, timeout: float) -> dict[str, Any]:
        while True:
            event = self.next(timeout)
            if event.get("req_id") == req_id and event.get("ev") in P.TERMINAL_EVENTS:
                return event


def _round_trip(args: Args, log: Callable[[str], None]) -> tuple[str, str]:
    """``ready`` → ``load`` → ``tts.generate`` → ``shutdown`` in process with the fake backend,
    through the real parser, loop and writer (no lease). Returns (state, detail)."""
    tmp = Path(args.home) / "tmp"
    tmp.mkdir(parents=True, exist_ok=True)
    host = build_host(args, log=log)
    model = registry.host_models(args.host)[0]
    out_wav = tmp / f"selfcheck-{os.getpid()}-{os.urandom(4).hex()}.wav"
    r_cmd, w_cmd = os.pipe()
    r_ev, w_ev = os.pipe()
    writer = P.ProtocolWriter(w_ev, log=log)
    ready = build_ready(args, host, lease_held=False)
    loop = P.HostLoop(host, writer, command_parser(args), host=args.host, lease=None,
                      limits=ready["limits"], log=log)
    script = [
        {"cmd": "load", "req_id": "selfcheck:1", "model_key": model.model_key},
        {"cmd": "tts.generate", "req_id": "selfcheck:2", "model_key": model.model_key,
         "voice_key": None, "text": SELFCHECK_TEXT, "language": model.languages[0], "seed": 1,
         "params": {}, "out_wav": str(out_wav)},
        {"cmd": "shutdown", "req_id": "selfcheck:3"},
    ]
    reader = _EventReader(r_ev)
    answers: dict[str, dict[str, Any]] = {}
    problems: list[str] = []

    def drive() -> None:
        try:
            first = reader.next(SELFCHECK_STEP_S)
            answers["ready"] = first
            for command in script:
                os.write(w_cmd, P.encode_line(command))
                answers[command["cmd"]] = reader.until(command["req_id"], SELFCHECK_STEP_S)
                if answers[command["cmd"]]["ev"] != "done":
                    break
        except Exception as exc:
            problems.append(f"{type(exc).__name__}: {exc}")
        finally:
            os.close(w_cmd)         # stdin EOF: a loop that is still serving drains

    driver = threading.Thread(target=drive, name="vp-selfcheck", daemon=True)
    driver.start()
    try:
        code = loop.run(r_cmd, ready=ready)
    finally:
        driver.join(SELFCHECK_STEP_S)
    wav = None
    try:
        if not problems:
            wav = _check_round_trip(args, model, answers, code, out_wav)
    except (_CheckFailed, OSError, RuntimeError) as exc:
        problems.append(str(exc))
    finally:
        try:
            os.unlink(out_wav)
        except OSError:
            pass
    if problems:
        return "fail", "; ".join(problems)[:1000]
    return "pass", (f"ready, load, tts.generate ({wav} s of audio) and shutdown on the fake "
                    f"{model.model_key}")


class _CheckFailed(Exception):
    """A self-check step found something wrong (its message is the check's detail)."""


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise _CheckFailed(message)


def _check_round_trip(args: Args, model: registry.ModelInfo,
                      answers: Mapping[str, dict[str, Any]], code: int, out_wav: Path) -> float:
    ready = answers.get("ready")
    _require(ready is not None, "no ready")
    assert ready is not None
    problem = P.check_ready(ready, host=args.host, fake=True, device=DEVICE,
                            code_sha256=P.code_sha256(),
                            registry_sha256=registry.registry_sha256(args.host, fake=True))
    _require(problem is None, f"ready refused: {problem}")
    for cmd in ("load", "tts.generate", "shutdown"):
        event = answers.get(cmd)
        _require(event is not None, f"no answer to {cmd}")
        assert event is not None
        _require(event["ev"] == "done", f"{cmd} ended {event['ev']}: "
                                        f"{event.get('code', '')} {event.get('message', '')}")
    generated = answers["tts.generate"]
    import soundfile as sf
    info = sf.info(str(out_wav))
    _require((info.frames, info.samplerate, info.channels)
             == (generated["frames"], model.sample_rate, model.channels),
             "the WAV doesn't match its done event")
    _require(answers["shutdown"]["unloaded"] == [model.model_key], "shutdown didn't unload")
    _require(code == P.EXIT_OK, f"the loop ended with {P.describe_exit(code)}")
    return float(generated["duration"])


def _env_lock_check(env: str) -> tuple[str, str]:
    """§14's check that this environment matches its lock (real mode)."""
    prefix = Path(sys.prefix)
    if env == UNSTAMPED_ENV or prefix.parent.name != "envs":
        return "fail", f"{sys.prefix} is not a VoxPop environment with a stamp"
    try:
        from . import envcheck
        doc, _, _ = envcheck.run(env, "standard", str(prefix.parent.parent))
    except Exception as exc:
        return "fail", f"the environment check could not run: {type(exc).__name__}: {exc}"
    failed = [c.get("key") for c in doc.get("checks", []) if c.get("state") not in ("pass",)]
    if doc.get("state") == "pass" and not failed:
        return "pass", f"{env} matches its lock"
    return "fail", f"{env}: failing checks {failed}"


def run_selfcheck(args: Args, *, log: Callable[[str], None] = P.log_line) -> dict[str, Any]:
    """§9.7.2's report: ``{"schema": 1, "kind": "selfcheck", "host", "env", "mode",
    "checks": [{"name", "state", "detail"}], "result"}``. Only ``pass`` counts as passed."""
    env, _ = env_identity(fake=args.fake)
    checks: list[dict[str, str]] = []

    def add(name: str, state: str, detail: str) -> None:
        checks.append({"name": name, "state": state, "detail": detail})

    version = platform.python_version()
    add("python", "pass" if sys.version_info[:2] >= (3, 12) else "fail",
        f"Python {version} (worker-side modules need 3.12 or later)")
    problems = worker_module_problems()
    add("worker_modules", "fail" if problems else "pass",
        "; ".join(problems) if problems else
        f"{len(P.worker_module_files())} worker-side modules import, with only the standard "
        "library, numpy and soundfile at module level")
    if args.fake:
        try:
            add("round_trip", *_round_trip(args, log))
        except Exception as exc:
            add("round_trip", "fail", f"{type(exc).__name__}: {exc}")
        imported = "torch" in sys.modules
        add("torch_not_imported", "fail" if imported else "pass",
            "torch was imported" if imported else "torch was never imported")
    else:
        os.environ.setdefault("PYTORCH_NVML_BASED_CUDA_CHECK", "1")
        try:
            module = backends.import_adapter(args.host)
            check = getattr(module, "selfcheck", None)
            if not callable(check):
                add("backend", "fail", f"{module.__name__} has no selfcheck()")
            else:
                for item in check(args.host):
                    add(str(item.get("name")), str(item.get("state")), str(item.get("detail", "")))
        except Exception as exc:
            add("backend", "fail", f"{type(exc).__name__}: {exc}")
        add("env_lock", *_env_lock_check(env))
    mapped = libcuda_mapped()
    torch_mod = sys.modules.get("torch")
    if mapped and torch_mod is not None and not torch_mod.cuda.is_initialized():
        # Decided in env-parity: `import torch` (cu13) maps libcuda.so, and transformers' flash-attention
        # probe opens /dev/dxg, but torch.cuda.is_initialized() stays false and no VRAM is taken.
        add("no_cuda_context", "pass", "libcuda.so is mapped by the torch import, but torch.cuda.is_initialized() is false")
    else:
        add("no_cuda_context", "not_measurable" if mapped is None else ("fail" if mapped else "pass"),
            "cannot read /proc/self/maps" if mapped is None else
            ("libcuda.so is mapped" if mapped else "libcuda.so is not mapped"))
    if env == FAKE_ENV:
        found = importlib.util.find_spec("torch") is not None
        add("no_torch", "fail" if found else "pass",
            "torch is importable in control" if found else "import torch fails in control")
    result = "pass" if all(c["state"] == "pass" for c in checks) else "fail"
    return {"schema": 1, "kind": "selfcheck", "host": args.host, "env": env,
            "mode": "fake" if args.fake else "real", "checks": checks, "result": result}


def selfcheck_main(args: Args) -> NoReturn:
    """Print the report as one line on the claimed stdout, then exit 0 or 5."""
    from . import netguard
    netguard.install_from_env(dict(os.environ))
    out = P.claim_stdout()          # the fake's stray prints go to stderr, not the report
    try:
        report = run_selfcheck(args)
    except Exception as exc:
        report = {"schema": 1, "kind": "selfcheck", "host": args.host,
                  "env": env_identity(fake=args.fake)[0],
                  "mode": "fake" if args.fake else "real",
                  "checks": [{"name": "selfcheck", "state": "fail",
                              "detail": f"{type(exc).__name__}: {exc}"}], "result": "fail"}
    os.write(out, (json.dumps(report, separators=(",", ":")) + "\n").encode("utf-8"))
    P.exit_now(P.EXIT_OK if report["result"] == "pass" else P.EXIT_SELFCHECK_FAILED)


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------

def _fail_early(exc: P.StartupError) -> NoReturn:
    """A bad command line, before ``start_host``: one fatal error on stdout, exit 1."""
    P.fail_startup(P.ProtocolWriter(P.claim_stdout()), exc)


def main(argv: Sequence[str] | None = None) -> NoReturn:
    args_list = list(sys.argv[1:] if argv is None else argv)
    if "--fake" in args_list:
        lease.forbid_real_lease_dir()       # C10: first, in every fake-mode process
    try:
        args = parse_args(args_list)
    except P.StartupError as exc:
        _fail_early(exc)
    if args.selfcheck:
        selfcheck_main(args)
    start = P.start_host(fake=args.fake, lease_fd=args.lease_fd,               # steps 1-7
                         oom_score_adj=args.oom_score_adj)
    try:
        host = build_host(args)                                                 # step 8
        ready = build_ready(args, host, lease_held=start.lease_fd is not None)  # step 9
    except P.StartupError as exc:
        P.fail_startup(start.writer, exc)
    except Exception as exc:
        P.fail_startup(start.writer, P.StartupError(f"{type(exc).__name__}: {exc}",
                                                    reason="backend"))
    P.log_line(f"TTS host {os.getpid()} ready: {args.host}, "
               f"{'fake' if args.fake else 'real'} mode, env {ready['env']}")
    P.serve(start, host, command_parser(args), host=args.host, ready=ready,
            limits=ready["limits"])


if __name__ == "__main__":
    main()
