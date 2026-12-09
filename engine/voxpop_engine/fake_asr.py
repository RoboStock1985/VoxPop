"""The fake ASR: answers ``asr.transcribe`` from a fake take's sidecar (SPEC §9.4, §8.9.2).

Worker-side (numpy + soundfile + the standard library; never torch, never a GPU, never Silero).
The audio is keyed (§9.3.4), its sidecar is loaded, and the words, segments, VAD and judge are
reported from it, with the ASR faults (§9.5.3) applied: ``deaf``, ``asr_fail``, ``asr_slow``,
``asr_hang`` and ``mishear``.
"""
from __future__ import annotations

import hashlib
import math
import os
import time
import zlib
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final

import numpy as np
import soundfile as sf

from . import faults as faults_mod
from .fake_device import sec_per_sec
from .fake_tts import PROB_MISHEAR, audio_key, read_sidecar
from .ids import canonical_json
from .protocol import HostError

ASR_COST: Final = 0.5               # wall seconds per second of audio, relative to the TTS rate
STEP_S: Final = 0.02
NO_SPEECH_PROB: Final = 0.01
NO_SPEECH_PROB_EMPTY: Final = 0.95
EMPTY_AVG_LOGPROB: Final = -1.0
SENTENCE_END: Final = ".!?…"
SLACK_S: Final = 0.1
ZEROS40: Final = "0" * 40


def judge_dict(model_key: str) -> dict[str, Any]:
    """The fake judge (§9.4 step 7): its own judge id, never comparable with a real judge's."""
    return {"model_key": model_key, "model_rev": ZEROS40, "runtime": "fake-asr",
            "runtime_version": "1", "ctranslate2": None, "compute_type": "fake", "device": "fake",
            "cuda_build": None, "cudnn": None, "settings": {}}


def _hash_int(key: str, label: str) -> int:
    return int.from_bytes(hashlib.sha256(f"{key}:{label}".encode()).digest()[:8], "big")


def word_probability(key: str, index: int) -> float:
    """0.90-0.99, fixed per word by a hash of the audio key and the word's index (§9.4 step 2)."""
    return 0.90 + _hash_int(key, str(index)) % 10 / 100


def compression_ratio(text: str) -> float:
    """Text length over zlib-compressed length, as Whisper computes it; 0.0 for no text."""
    raw = text.encode("utf-8")
    return round(len(raw) / len(zlib.compress(raw)), 4) if raw else 0.0


def _asr_state(sidecar: Mapping[str, Any], faults: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """The sidecar's recorded ASR faults merged with the command's own ``fault`` list."""
    rec = sidecar.get("asr") or {}
    st: dict[str, Any] = {"deaf": bool(rec.get("deaf")), "fail": bool(rec.get("fail")),
                          "slow": float(rec.get("slow") or 1.0), "hang_s": rec.get("hang_s"),
                          "hang": rec.get("hang_s") is not None,
                          "mishear": list(rec.get("mishear") or []), "extra_mishear": 0}
    for f in faults_mod.normalise_faults([dict(f) for f in faults]):
        name, value = f["name"], f.get("value")
        if name not in faults_mod.ASR_FAULTS:
            continue                    # the fake TTS's faults are not ours
        if name == "deaf":
            st["deaf"] = True
        elif name == "asr_fail":
            st["fail"] = True
        elif name == "asr_slow":
            st["slow"] *= float(value)
        elif name == "asr_hang":
            st["hang"], st["hang_s"] = True, value
        elif name == "mishear":
            st["extra_mishear"] += int(value)
    return st


def _segments(words: list[dict[str, Any]], duration: float, speech_said: bool) -> list[dict[str, Any]]:
    groups: list[list[dict[str, Any]]] = []
    cur: list[dict[str, Any]] = []
    for w in words:
        cur.append(w)
        if w["word"][-1] in SENTENCE_END:
            groups.append(cur)
            cur = []
    if cur:
        groups.append(cur)
    if not groups:
        return [{"start_s": 0.0, "end_s": round(duration, 6), "text": "",
                 "avg_logprob": EMPTY_AVG_LOGPROB, "no_speech_prob": NO_SPEECH_PROB_EMPTY,
                 "compression_ratio": 0.0, "temperature": 0.0}]
    out = []
    for g in groups:
        text = " ".join(w["word"] for w in g)
        out.append({"start_s": g[0]["start_s"], "end_s": g[-1]["end_s"], "text": text,
                    "avg_logprob": round(sum(math.log(w["probability"]) for w in g) / len(g), 4),
                    "no_speech_prob": NO_SPEECH_PROB, "compression_ratio": compression_ratio(text),
                    "temperature": 0.0})
    return out


def validate_words(words: Sequence[Mapping[str, Any]], duration: float) -> None:
    """PLAN §10 item 7 / SPEC §8.9.2: a violation is ``bad_output``."""
    prev = 0.0
    for i, w in enumerate(words):
        s, e, p = w["start_s"], w["end_s"], w["probability"]
        if not all(isinstance(x, (int, float)) and math.isfinite(x) for x in (s, e, p)):
            raise HostError("bad_output", f"word {i} has a non-finite number")
        if not (0 <= s <= e <= duration + SLACK_S):
            raise HostError("bad_output", f"word {i} interval {s}-{e} is outside the audio")
        if s < prev:
            raise HostError("bad_output", f"word {i} starts before the word before it")
        if not 0 <= p <= 1:
            raise HostError("bad_output", f"word {i} probability {p} is outside [0, 1]")
        prev = s


def write_result(path: str | os.PathLike[str], doc: Mapping[str, Any]) -> Path:
    """Write the result document as audio is written: ``.part``, fsync, rename (§8.9.2)."""
    dest = Path(path)
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    with open(part, "wb") as fh:
        fh.write((canonical_json(doc) + "\n").encode("utf-8"))
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(part, dest)
    return dest


@dataclass
class FakeAsr:
    """A fake ASR backend. ``cancel`` is called at every 20 ms step and raises to stop the call."""

    app_home: str | Path
    env: Mapping[str, str] | None = None
    sleep: Callable[[float], None] = time.sleep

    def sec_per_sec(self) -> float:
        return sec_per_sec(self.env)

    def transcribe(self, audio: str | os.PathLike[str], *, model_key: str,
                   req_id: str | None = None, faults: Sequence[Mapping[str, Any]] = (),
                   cancel: Callable[[], None] | None = None,
                   out_json: str | os.PathLike[str] | None = None,
                   language: str = "en") -> dict[str, Any]:
        """Return the §8.9.2 result document (also written to ``out_json`` when given)."""
        try:
            data, sr = sf.read(os.fspath(audio), dtype="float64", always_2d=True)
        except (sf.SoundFileError, RuntimeError) as exc:
            raise HostError("bad_request", f"Cannot read audio: {exc}") from exc
        key = audio_key(data) if np.all(np.isfinite(data)) else None
        sidecar = read_sidecar(self.app_home, key) if key else None
        if sidecar is None:
            raise HostError("bad_request", "The fake ASR has no record of this audio.")
        key = str(key)
        duration = data.shape[0] / sr
        st = _asr_state(sidecar, faults)

        if st["fail"]:
            raise HostError("internal", "asr_fail (fake)")
        if st["hang"]:
            self.sleep(10**9 if st["hang_s"] is None else float(st["hang_s"]))
        self._spend(ASR_COST * self.sec_per_sec() * duration * st["slow"], cancel)

        said = sidecar.get("said") or []
        mishear = set(st["mishear"])
        if st["extra_mishear"]:
            order = sorted((i for i in range(len(said)) if i not in mishear),
                           key=lambda i: _hash_int(key, f"mishear{i}"))
            mishear.update(order[:st["extra_mishear"]])
        words: list[dict[str, Any]] = []
        if not st["deaf"]:
            for i, w in enumerate(said):
                heard = w.get("heard_as")
                if heard is None and i in mishear:
                    heard = w["word"][::-1]
                text = ((heard if heard is not None else w["word"]) + (w.get("punct") or "")).strip()
                if not text:
                    continue
                words.append({"word": text, "start_s": w["start_s"], "end_s": w["end_s"],
                              "probability": PROB_MISHEAR if heard is not None
                              else word_probability(key, i)})
        validate_words(words, duration)
        speech = [[float(a), float(b)] for a, b in sidecar.get("speech") or []]
        doc = {"schema": 1, "kind": "asr_result", "req_id": req_id, "model_key": model_key,
               "judge": judge_dict(model_key), "language": language,
               "duration": round(duration, 6), "text": " ".join(w["word"] for w in words),
               "words": words, "segments": _segments(words, duration, bool(said)),
               "vad": {"speech_s": round(sum(b - a for a, b in speech), 6), "intervals": speech}}
        if out_json is not None:
            write_result(out_json, doc)
        return doc

    def _spend(self, wall_s: float, cancel: Callable[[], None] | None) -> None:
        n = max(1, math.ceil(wall_s / STEP_S - 1e-9)) if wall_s > 0 else 1
        for i in range(n):
            if cancel is not None:
                cancel()
            if wall_s > 0:
                self.sleep(min(STEP_S, wall_s - i * STEP_S))
