"""The fake TTS: speech-like audio, timing and its sidecar (SPEC §9.3.1-§9.3.4).

Worker-side (numpy + soundfile + the standard library; never torch). ``render`` is a pure function:
the same model, voice, seed, text, settings and faults give the same samples, on the 2**-12 grid.
``FakeTts`` is the backend a fake TTS host drives: ``load``, ``unload``, ``prepare`` and
``generate`` with 20 ms cancel steps, and ``write_sidecar`` records what was said (§9.3.4).
"""
from __future__ import annotations

import hashlib
import math
import os
import re
import struct
import time
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Final

import numpy as np
import soundfile as sf

from . import registry
from .fake_device import enter_section, exit_section, fake_dir, sec_per_sec, write_reservation
from .ids import canonical_json
from .protocol import HostError

GRID: Final = 4096                 # samples are multiples of 1 / GRID
PEAK: Final = 0.5
STEP_S: Final = 0.02               # cancel-check granularity (§9.3.3)
LOAD_S: Final = 0.5
PREPARE_S: Final = 0.2
BUILTIN_CPS: Final = 14.5
BUILTIN_F0: Final = 120.0
LEAD_S: Final = 0.15
TAIL_S: Final = 0.35
WORD_GAP_S: Final = 0.07
MIN_WORD_S: Final = 0.12
HARMONICS: Final = 8
RAMP_S: Final = 0.010
TRUNCATE_TAIL_S: Final = 0.03
PROB_DEFAULT: Final = 0.97
PROB_MISHEAR: Final = 0.30
INSERT_WORDS: Final = ("thank", "you", "for", "watching", "and", "please", "subscribe")
SIDECAR_DIR: Final = "sidecars"

WORD_RE: Final = re.compile(r"[^\W_]+(?:['’-][^\W_]+)*")
_PAUSES: Final = (("…", 0.55), (".", 0.55), ("!", 0.55), ("?", 0.55), ("—", 0.30),
                  ("–", 0.30), (";", 0.35), (":", 0.35), (",", 0.25))
_SENTENCE_END: Final = frozenset(".!?…")


# ---------------------------------------------------------------------------
# The voice band and the text
# ---------------------------------------------------------------------------

def voice_band(voice_key: str | None) -> tuple[float, float]:
    """``(cps, f0)`` of a voice: the built-in voice (``None``) is fixed, others come from a hash."""
    if voice_key is None:
        return BUILTIN_CPS, BUILTIN_F0
    digest = hashlib.sha256(("fake-voice/1\n" + (voice_key or "default")).encode("utf-8")).digest()
    u1 = int.from_bytes(digest[0:4], "big") / 2**32
    u2 = int.from_bytes(digest[4:8], "big") / 2**32
    return 12.5 + 4.0 * u1, 90.0 * (240.0 / 90.0) ** u2


@dataclass
class _Word:
    text: str
    letters: int
    punct: str            # what followed the word in the text
    pause: float          # the nominal pause after it, before the pace factor
    pos: float            # position in its sentence, 0 to 1
    jit: float = 0.0      # uniform in [-1, 1]
    u: float = 0.0        # uniform in [-1, 1]
    n_extra: int = 0


def _gap_pause(gap: str) -> float:
    pause = WORD_GAP_S
    for mark, secs in _PAUSES:
        if mark in gap:
            pause = max(pause, secs)
    if "\n" in gap:
        pause = max(pause, 0.80)
    return pause


def tokenise(text: str) -> list[_Word]:
    """The words of ``text`` with the punctuation after each and its sentence position."""
    matches = list(WORD_RE.finditer(text))
    words: list[_Word] = []
    sent_start = 0
    for i, m in enumerate(matches):
        end_gap = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        gap = text[m.end():end_gap]
        punct = "".join(c for c in gap if not c.isspace())
        letters = sum(1 for c in m.group(0) if c.isalnum())
        words.append(_Word(m.group(0), letters, punct, _gap_pause(gap) if i + 1 < len(matches)
                           else TAIL_S, 0.0))
        if any(c in _SENTENCE_END for c in gap) or i + 1 == len(matches):
            n = i + 1 - sent_start
            for j in range(sent_start, i + 1):
                words[j].pos = 0.0 if n == 1 else (j - sent_start) / (n - 1)
            sent_start = i + 1
    return words


def pace_factor(params: Mapping[str, Any]) -> float:
    return 1.15 - 0.30 * float(params.get("cfg_weight", 0.35))


def nominal_duration(text: str, voice_key: str | None = None,
                     params: Mapping[str, Any] | None = None) -> float:
    """The un-jittered length: lead-in, every word's nominal length, every pause, the tail."""
    cps, _ = voice_band(voice_key)
    words = tokenise(text)
    total = LEAD_S + sum(max(MIN_WORD_S, w.letters / cps) + w.pause for w in words)
    if not words:
        total += TAIL_S
    return total * pace_factor(params or {})


# ---------------------------------------------------------------------------
# Rendering
# ---------------------------------------------------------------------------

def _seed_bytes(model_key: str, voice_key: str | None, seed: int | None, text: str,
                params: Mapping[str, Any], faults: Sequence[Mapping[str, Any]]) -> bytes:
    names = {f["name"] for f in faults}
    material: dict[str, Any] = {"v": 1, "model_key": model_key, "voice_key": voice_key,
                                "seed": None if "unseeded" in names else seed,
                                "text": text, "params": dict(params), "fault": list(faults)}
    if "nondeterministic" in names:
        material["nonce"] = os.urandom(16).hex()
    return hashlib.sha256(canonical_json(material).encode("utf-8")).digest()


def _burst(f0: float, n: int, sr: int, rate_hz: float = 5.0) -> np.ndarray:
    t = np.arange(n, dtype=np.float64) / sr
    vib = 0.03 / (2 * math.pi * rate_hz)
    phase = 2 * math.pi * f0 * (t - vib * (np.cos(2 * math.pi * rate_hz * t) - 1.0))
    out = np.zeros(n)
    for h in range(1, HARMONICS + 1):
        if f0 * h * 1.03 < sr / 2:
            out += np.sin(h * phase) / h
    ramp = min(int(round(RAMP_S * sr)), n // 2)
    if ramp > 0:
        env = 0.5 * (1.0 - np.cos(math.pi * np.arange(ramp) / ramp))
        out[:ramp] *= env
        out[n - ramp:] *= env[::-1]
    return out


@dataclass
class Rendered:
    samples: np.ndarray                    # float64, mono, on the grid (NaN with the nan fault)
    sample_rate: int
    said: list[dict[str, Any]]
    speech: list[list[float]]
    asr: dict[str, Any]
    wall_factor: float = 1.0               # the ``slow`` factor

    @property
    def frames(self) -> int:
        return int(self.samples.shape[0])

    @property
    def duration(self) -> float:
        return self.frames / self.sample_rate


def _fault_map(faults: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    return {f["name"]: f.get("value") for f in faults}


def render(model_key: str, voice_key: str | None, seed: int | None, text: str,
           params: Mapping[str, Any], faults: Sequence[Mapping[str, Any]] = (),
           sample_rate: int = 24000) -> Rendered:
    """Speech-like audio for ``text`` (§9.3.2), deterministic in every argument."""
    fm = _fault_map(faults)
    rng = np.random.Generator(np.random.PCG64(
        int.from_bytes(_seed_bytes(model_key, voice_key, seed, text, params, faults)[:8], "big")))
    cps, f0 = voice_band(voice_key)
    exag = float(params.get("exaggeration", 0.5)) / 0.5
    jit_scale = 0.08 * float(params.get("temperature", 0.8)) / 0.8
    pace = pace_factor(params)

    words = tokenise(text)
    for w in words:
        w.jit = float(rng.uniform(-1, 1))
        w.u = float(rng.uniform(-1, 1))

    if "garble" in fm:
        eligible = [i for i, w in enumerate(words) if w.letters >= 3]
        n = min(int(fm["garble"]), len(eligible))
        for i in sorted(rng.choice(len(eligible), size=n, replace=False)) if n else []:
            words[eligible[int(i)]].text = words[eligible[int(i)]].text[::-1]
    if "repeat" in fm and words:
        i = int(rng.integers(len(words)))
        w = words[i]
        copies = [_Word(w.text, w.letters, "", WORD_GAP_S, w.pos, float(rng.uniform(-1, 1)),
                        float(rng.uniform(-1, 1))) for _ in range(int(fm["repeat"]))]
        copies[-1].punct, copies[-1].pause = w.punct, w.pause
        w.punct, w.pause = "", WORD_GAP_S
        words[i + 1:i + 1] = copies
    if "insert" in fm:
        at = int(rng.integers(len(words) + 1)) if words else 0
        ins = []
        for k in range(int(fm["insert"])):
            t = INSERT_WORDS[k % len(INSERT_WORDS)]
            ins.append(_Word(t, len(t), "", WORD_GAP_S, 0.0, float(rng.uniform(-1, 1)),
                             float(rng.uniform(-1, 1))))
        if words and at > 0 and at == len(words):
            ins[-1].pause = words[-1].pause
            words[-1].pause = WORD_GAP_S
        elif words:
            ins[-1].pause = WORD_GAP_S
        words[at:at] = ins
    if "gap" in fm and len(words) > 1:
        words[int(rng.integers(len(words) - 1))].pause += float(fm["gap"]) / pace
    if "truncate" in fm and words:
        words = words[:max(1, math.ceil(float(fm["truncate"]) * len(words)))]

    parts: list[np.ndarray] = []
    said: list[dict[str, Any]] = []
    speech: list[list[float]] = []
    cursor = int(round(LEAD_S * pace * sample_rate))
    parts.append(np.zeros(cursor))
    voiced_ranges: list[tuple[int, int]] = []
    for i, w in enumerate(words):
        dur = max(MIN_WORD_S, w.letters / cps) * (1 + jit_scale * w.jit) * pace
        n = max(2, int(round(dur * sample_rate)))
        hz = f0 * 2 ** ((w.u * 2.0 * exag - 1.5 * w.pos) / 12)
        parts.append(_burst(hz, n, sample_rate))
        voiced_ranges.append((cursor, cursor + n))
        said.append({"word": w.text, "start_s": round(cursor / sample_rate, 6),
                     "end_s": round((cursor + n) / sample_rate, 6), "f0_hz": round(hz, 2),
                     "punct": w.punct, "heard_as": None, "probability": PROB_DEFAULT})
        cursor += n
        last = i + 1 == len(words)
        if "truncate" in fm and last:
            gap_n = int(round(TRUNCATE_TAIL_S * sample_rate))
        else:
            gap_n = int(round(w.pause * pace * sample_rate))
        parts.append(np.zeros(gap_n))
        cursor += gap_n
    if not words:
        parts.append(np.zeros(int(round(TAIL_S * pace * sample_rate))))

    audio = np.concatenate(parts)
    voiced = np.zeros(audio.shape[0], dtype=bool)
    for a, b in voiced_ranges:
        voiced[a:b] = True
    peak = float(np.max(np.abs(audio))) if audio.size else 0.0
    if peak > 0:
        audio = audio * (PEAK / peak)
    if "clip" in fm and voiced.any():
        q = float(np.quantile(np.abs(audio[voiced]), 0.95))
        if q > 0:
            audio = np.clip(audio * (1.0 / q), -1.0, 1.0)
    elif "hot" in fm and peak > 0:
        audio = audio * (float(fm["hot"]) / PEAK)
    audio = np.round(audio * GRID) / GRID

    if "silent" in fm:
        audio = np.zeros_like(audio)
        said = []
        voiced_ranges = []
    for a, b in voiced_ranges:
        speech.append([round(a / sample_rate, 6), round(b / sample_rate, 6)])
    speech = _merge_speech(speech, 0.5)

    mishear: list[int] = []
    if "mishear" in fm and said:
        cand = [i for i, s in enumerate(said) if s["word"] != s["word"][::-1]] or list(range(len(said)))
        n = min(int(fm["mishear"]), len(cand))
        for k in sorted(rng.choice(len(cand), size=n, replace=False)):
            i = cand[int(k)]
            said[i]["heard_as"] = said[i]["word"][::-1]
            said[i]["probability"] = PROB_MISHEAR
            mishear.append(i)
    if "nan" in fm and audio.size:
        idx = rng.choice(audio.size, size=min(8, audio.size), replace=False)
        audio = audio.copy()
        audio[idx] = np.nan
    asr = {"deaf": "deaf" in fm, "fail": "asr_fail" in fm,
           "slow": float(fm["asr_slow"]) if "asr_slow" in fm else 1.0,
           "hang_s": float(fm["asr_hang"]) if fm.get("asr_hang") is not None else None,
           "mishear": mishear}
    return Rendered(audio, sample_rate, said, speech, asr,
                    float(fm["slow"]) if "slow" in fm else 1.0)


def _merge_speech(intervals: list[list[float]], max_gap: float) -> list[list[float]]:
    """The fake VAD's answer: voiced bursts closer than ``max_gap`` seconds join into one interval."""
    out: list[list[float]] = []
    for a, b in intervals:
        if out and a - out[-1][1] < max_gap:
            out[-1][1] = b
        else:
            out.append([a, b])
    return out


# ---------------------------------------------------------------------------
# audio_key, WAV, sidecar
# ---------------------------------------------------------------------------

def audio_key(samples: Any) -> str:
    """SHA-256 hex of the samples as float64 x 4096, rounded, little-endian int16, interleaved (§9.3.4)."""
    arr = np.asarray(samples, dtype=np.float64)
    if not np.all(np.isfinite(arr)):
        raise ValueError("audio_key needs finite samples")
    ints = np.clip(np.round(arr * GRID), -32768, 32767).astype("<i2")
    return hashlib.sha256(np.ascontiguousarray(ints).tobytes()).hexdigest()


def wav_bytes(samples: np.ndarray, sample_rate: int) -> bytes:
    """A mono 32-bit float WAV: exact for every sample on the 2**-12 grid, byte-stable.

    Written by hand: libsndfile puts a timestamp in a float WAV's PEAK chunk.
    """
    data = np.asarray(samples, dtype="<f4").tobytes()
    fmt = struct.pack("<HHIIHH", 3, 1, sample_rate, sample_rate * 4, 4, 32)
    fact = struct.pack("<I", len(data) // 4)
    body = (b"WAVE" + b"fmt " + struct.pack("<I", len(fmt)) + fmt
            + b"fact" + struct.pack("<I", len(fact)) + fact
            + b"data" + struct.pack("<I", len(data)) + data)
    return b"RIFF" + struct.pack("<I", len(body)) + body


def sidecar_dir(app_home: str | Path) -> Path:
    return fake_dir(app_home) / SIDECAR_DIR


def sidecar_path(app_home: str | Path, key: str) -> Path:
    return sidecar_dir(app_home) / f"{key}.json"


def sidecar_dict(*, key: str, model_key: str, voice_key: str | None, seed: int | None, text: str,
                 rendered: Rendered, faults: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    return {"schema": 1, "kind": "fake_tts_sidecar", "audio_key": key, "model_key": model_key,
            "voice_key": voice_key, "seed": seed, "text": text,
            "sample_rate": rendered.sample_rate, "frames": rendered.frames,
            "duration": round(rendered.duration, 6), "fault": [dict(f) for f in faults],
            "said": rendered.said, "speech": rendered.speech, "asr": rendered.asr}


def write_sidecar(app_home: str | Path, sidecar: Mapping[str, Any]) -> Path:
    """Write via ``.part`` and rename; an existing sidecar must be byte-identical (§9.1 rule 2)."""
    data = (canonical_json(sidecar) + "\n").encode("utf-8")
    dest = sidecar_path(app_home, sidecar["audio_key"])
    if dest.exists():
        if dest.read_bytes() != data:
            raise HostError("internal", "fake sidecar collision")
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + f".{os.getpid()}.part")
    part.write_bytes(data)
    os.replace(part, dest)
    return dest


def read_sidecar(app_home: str | Path, key: str) -> dict[str, Any] | None:
    import json
    p = sidecar_path(app_home, key)
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def model_entries(host: str = "chatterbox") -> list[dict[str, Any]]:
    """The ``ready.models`` entries a fake host serves (§9.3.1): the real keys, 40-zero revisions."""
    return registry.registry_entries(host, fake=True)


# ---------------------------------------------------------------------------
# The backend
# ---------------------------------------------------------------------------

@dataclass
class GenerateResult:
    samples: np.ndarray
    sample_rate: int
    frames: int
    duration: float
    audio_key: str
    sidecar: Path
    params_resolved: dict[str, Any]
    seed_used: int | None
    vram_peak_mb: int
    vram_reserved_mb: int
    wav_path: Path | None = None


@dataclass
class FakeTts:
    """A fake TTS backend: ``cancel`` is called every 20 ms step and raises to stop the call."""

    app_home: str | Path
    env: Mapping[str, str] | None = None
    sleep: Callable[[float], None] = time.sleep
    kill: Callable[[], None] | None = None
    fork: Callable[[float], None] | None = None
    host: str = "chatterbox"           # the host name in the section ledger (§9.6.4)
    loaded: dict[str, registry.ModelInfo] = field(default_factory=dict)
    voices: dict[str, tuple[float, float]] = field(default_factory=dict)

    # -- bookkeeping ---------------------------------------------------------
    def loaded_keys(self) -> list[str]:
        return sorted(self.loaded)

    def reserved_mb(self) -> int:
        return sum(m.vram_budget_mb for m in self.loaded.values())

    def _steps(self, wall_s: float, cancel: Callable[[], None] | None,
               progress: Callable[[float], None] | None = None,
               fail_at: float | None = None, fail: Callable[[], None] | None = None) -> None:
        """Spend ``wall_s`` in 20 ms steps, checking for a cancel at each."""
        n = max(1, math.ceil(wall_s / STEP_S - 1e-9)) if wall_s > 0 else 1
        for i in range(n):
            if fail_at is not None and fail is not None and i >= fail_at * n:
                fail()
            if cancel is not None:
                cancel()
            if wall_s > 0:
                self.sleep(min(STEP_S, wall_s - i * STEP_S))
            if progress is not None:
                progress((i + 1) / n)
        if fail_at is not None and fail is not None:
            fail()      # a fraction past the last step (or a zero-length wait): it still fires

    def _register_vram(self) -> None:
        """Record the reservation whenever it changes (§9.6.2)."""
        write_reservation(self.app_home, self.reserved_mb())

    @contextmanager
    def section(self, req_id: str | None) -> Iterator[None]:
        """A GPU section: an ``enter`` ledger line, then ``exit`` on leaving (§9.6.4).

        Nothing is written without a ``req_id``. A fatal ``cuda`` error or a SIGKILL leaves the
        section open: the process dies holding the lease and never writes an ``exit``.
        """
        if req_id is None:
            yield
            return
        enter_section(self.app_home, self.host, req_id)
        try:
            yield
        except HostError as exc:
            if exc.code != "cuda":
                exit_section(self.app_home, self.host, req_id)
            raise
        except BaseException:
            exit_section(self.app_home, self.host, req_id)
            raise
        exit_section(self.app_home, self.host, req_id)

    @staticmethod
    def _os_fork(seconds: float) -> None:
        """``os.fork()`` a child that sleeps ``seconds``, then exits 2 (§9.11 test 7)."""
        if os.fork() == 0:  # pragma: no cover - runs in the child
            try:
                time.sleep(seconds)
            finally:
                os._exit(2)

    def _hang(self, seconds: float | None) -> None:
        """Block, ignoring cancel, SIGTERM and stdin; SIGUSR1 still dumps the stacks (§9.5.3)."""
        import faulthandler
        import signal
        import threading
        if threading.current_thread() is threading.main_thread():
            signal.signal(signal.SIGTERM, signal.SIG_IGN)
            faulthandler.register(signal.SIGUSR1, all_threads=True)
        self.sleep(10**9 if seconds is None else seconds)

    @staticmethod
    def _fail(code: str, what: str) -> Callable[[], None]:
        def raise_it() -> None:
            raise HostError(code, f"{what} (fake)")
        return raise_it

    # -- load ----------------------------------------------------------------
    def load(self, model_key: str, faults: Sequence[Mapping[str, Any]] = (),
             cancel: Callable[[], None] | None = None, req_id: str | None = None) -> None:
        with self.section(req_id):
            self._load(model_key, faults, cancel)

    def _load(self, model_key: str, faults: Sequence[Mapping[str, Any]],
              cancel: Callable[[], None] | None) -> None:
        info = registry.get_model(model_key)
        fm = _fault_map(faults)
        print(f"fake backend: loading {model_key}", flush=True)
        os.write(1, f"fake backend: raw stdout while loading {model_key}\n".encode())
        if "oom" in fm and any(f.get("at") == "load" for f in faults):
            raise HostError("oom", f"out of memory loading {model_key} (fake)")
        self._steps(LOAD_S, cancel,
                    fail_at=fm.get("cuda") if any(f["name"] == "cuda" and f.get("at") == "load"
                                                  for f in faults) else None,
                    fail=self._fail("cuda", "CUDA error while loading"))
        if "load_fail" in fm:
            raise HostError("load", f"{model_key} failed to load (fake)")
        self.loaded[model_key] = info
        self._register_vram()

    def unload(self, keys: Sequence[str]) -> None:
        for k in keys:
            self.loaded.pop(k, None)
        self._register_vram()

    # -- voice.prepare -------------------------------------------------------
    def prepare(self, voice_key: str | None, ref_audio: str | Path | None = None,
                faults: Sequence[Mapping[str, Any]] = (),
                cancel: Callable[[], None] | None = None,
                req_id: str | None = None) -> dict[str, float]:
        with self.section(req_id):
            return self._prepare(voice_key, ref_audio, faults, cancel)

    def _prepare(self, voice_key: str | None, ref_audio: str | Path | None,
                 faults: Sequence[Mapping[str, Any]],
                 cancel: Callable[[], None] | None) -> dict[str, float]:
        fm = _fault_map(faults)
        self._steps(PREPARE_S, cancel,
                    fail_at=fm.get("cuda") if any(f["name"] == "cuda" and f.get("at") == "prepare"
                                                  for f in faults) else None,
                    fail=self._fail("cuda", "CUDA error while preparing a voice"))
        if "voice_invalid" in fm:
            raise HostError("voice_invalid", "the reference audio is not usable (fake)")
        if ref_audio is not None:
            try:
                data, _ = sf.read(str(ref_audio), dtype="float32")
                if data.size == 0:
                    raise ValueError("empty")
            except Exception as exc:
                raise HostError("voice_invalid", f"reference audio does not decode: {exc}") from None
        cps, f0 = voice_band(voice_key)
        if voice_key is not None:
            self.voices[voice_key] = (cps, f0)
        return {"cps": cps, "f0_hz": f0}

    # -- generate ------------------------------------------------------------
    def generate(self, model_key: str, text: str, *, voice_key: str | None = None,
                 params: Mapping[str, Any] | None = None, faults: Sequence[Mapping[str, Any]] = (),
                 out_path: str | Path | None = None,
                 cancel: Callable[[], None] | None = None,
                 progress: Callable[[float], None] | None = None,
                 wall_sec_per_sec: float | None = None,
                 req_id: str | None = None) -> GenerateResult:
        info = self.loaded.get(model_key)
        if info is None:
            raise HostError("not_loaded", f"{model_key} is not loaded")
        resolved = info.validate_params(dict(params or {}))
        seed = resolved.get("seed")
        fm = _fault_map(faults)
        if "voice_unknown" in fm and voice_key is not None and voice_key not in self.voices:
            raise HostError("voice_unknown", f"voice {voice_key} is not prepared (fake)")
        rate = self.sec_per_sec() if wall_sec_per_sec is None else wall_sec_per_sec
        rendered = render(model_key, voice_key, seed, text, resolved, faults, info.sample_rate)
        with self.section(req_id):
            return self._generate(info, model_key, text, voice_key, faults, fm, resolved, seed,
                                  rendered, rate, out_path, cancel, progress)

    def _generate(self, info: registry.ModelInfo, model_key: str, text: str,
                  voice_key: str | None, faults: Sequence[Mapping[str, Any]], fm: dict[str, Any],
                  resolved: dict[str, Any], seed: int | None, rendered: Rendered, rate: float,
                  out_path: str | Path | None, cancel: Callable[[], None] | None,
                  progress: Callable[[float], None] | None) -> GenerateResult:
        if any(f["name"] == "oom" and f.get("at", "generate") == "generate" for f in faults):
            raise HostError("oom", "out of GPU memory while generating (fake)")
        if "hang" in fm:
            self._hang(None if fm["hang"] is None else float(fm["hang"]))
        if "fork" in fm:
            (self.fork or self._os_fork)(float(fm["fork"]))
            raise HostError("cuda", "CUDA error after fork (fake)")
        crash = fm.get("crash")
        cuda = fm.get("cuda")

        def die() -> None:
            if self.kill is not None:
                self.kill()
            else:  # pragma: no cover - SIGKILL of the host itself
                import signal
                os.kill(os.getpid(), signal.SIGKILL)

        fail_at, fail = None, None
        if "crash" in fm:
            fail_at, fail = float(crash), die
        elif "cuda" in fm and next(f for f in faults if f["name"] == "cuda").get("at") == "generate":
            fail_at, fail = float(cuda), self._fail("cuda", "CUDA error while generating")
        self._steps(rendered.duration * rate * rendered.wall_factor, cancel, progress, fail_at, fail)
        if np.isnan(rendered.samples).any():
            raise HostError("bad_output", "the model produced NaN samples (fake)")
        key = audio_key(rendered.samples)
        used_seed = None if ("unseeded" in fm or seed is None) else seed
        side = write_sidecar(self.app_home, sidecar_dict(
            key=key, model_key=model_key, voice_key=voice_key, seed=used_seed, text=text,
            rendered=rendered, faults=faults))
        wav = None
        if out_path is not None:
            wav = Path(out_path)
            wav.parent.mkdir(parents=True, exist_ok=True)
            part = wav.with_name(wav.name + ".part")
            part.write_bytes(wav_bytes(rendered.samples, rendered.sample_rate))
            os.replace(part, wav)
        return GenerateResult(rendered.samples, rendered.sample_rate, rendered.frames,
                              rendered.duration, key, side, resolved, used_seed,
                              info.vram_budget_mb, self.reserved_mb(), wav)

    def sec_per_sec(self) -> float:
        return sec_per_sec(self.env)
