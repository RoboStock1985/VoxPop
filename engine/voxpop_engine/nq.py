"""NQ gate v0, judge records and NQ check rows (SPEC §16.3, §16.5, §12.5.3, §12.7 item 4, §13.3.6).

Runs in ``control``: the standard library, :mod:`textnorm` (jiwer) and the database. The worker
only transcribes (§16.6); everything here judges what it returned.

* **Judges** (§16.3, §12.5.3). :func:`judge_record` checks the canonical record of the fields that
  can change the ASR output, and :func:`judge_id` derives ``j_<16 hex>`` from it. A fake worker's
  judge has ``"asr": "fake"`` (:func:`fake_judge`), so it never shares an id with a real one.
  :func:`judge_from_report` maps what a worker reported (§16.3's names, or the older names of
  §8.9.2 and §9.4 step 7 that the fake ASR reports) onto the record.
* **Gate v0** (§16.5). :func:`gate_v0` turns word rows into ``pass`` or ``listen`` with every
  reason that applies; :func:`not_run` and :func:`not_run_for_error` record why a check couldn't
  run. Gate v0 never gives ``retry``.
* **Check rows** (§12.7 item 4, §13.3.6, §13.4.4). :func:`check_take` judges one take from the
  worker's result (or the error that stopped it) and :func:`record_check` stores it: the word-rows
  file under an ``nq_words`` intent, then the ``nq_checks`` row and the take's verdict in one
  transaction (:func:`apply_check_cx`, which start-up recovery can replay from the intent).
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import secrets
import sqlite3
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Final

from . import textnorm
from .db import Database
from .ids import canonical_json, derived_id, new_id, now_iso, parse_iso
from .library import Library
from .records import ensure_judge
from .states import recompute_segment_state_cx

GATE: Final = "v0"
OUTCOMES: Final = ("pass", "listen", "not_run")      # gate v0 never gives "retry" (§16.5)
LISTEN_REASONS: Final = ("mismatch", "gap", "nothing_heard", "qc")   # in §16.5's order
NOT_RUN_REASONS: Final = ("worker_unavailable", "worker_crashed", "load_failed", "timeout",
                          "transcribe_failed", "bad_output", "unreadable")
GAP_S: Final = 2.0              # a gap between consecutive words this long or longer is "gap"
TIME_DECIMALS: Final = 6        # gaps are rounded to 1 µs before that comparison
WORD_SLACK_S: Final = 0.1       # a word may end this far past the audio (§8.9.2)
QC_CLIP_MAX_SAMPLES: Final = 10  # "clipping": more full-scale samples than this (= audio.CLIP_MAX_SAMPLES)
MESSAGE_MAX: Final = 2000       # a not_run message is cut to this many characters

#: §8.12's host and client error codes, as the not_run reason they give. Anything else
#: (``bad_request``, ``internal``, ``oom``, ``cuda``, ``lease_error``, ...) is ``transcribe_failed``.
ERROR_REASONS: Final[Mapping[str, str]] = {
    "exited": "worker_crashed",
    "hung": "timeout", "lease_timeout": "timeout",
    "start_timeout": "worker_unavailable", "protocol_mismatch": "worker_unavailable",
    "wrong_mode": "worker_unavailable", "code_mismatch": "worker_unavailable",
    "env_mismatch": "worker_unavailable", "cuda_at_start": "worker_unavailable",
    "not_installed": "worker_unavailable", "shutting_down": "worker_unavailable",
    "load": "load_failed", "not_loaded": "load_failed",
    "bad_output": "bad_output",
}

#: The figures every check records beside its outcome (§16.5); ``None`` when it didn't run.
FIGURES: Final = ("normaliser", "wer", "cer", "expected_words", "heard_words", "hits",
                  "substitutions", "deletions", "insertions", "expected_chars", "heard_chars",
                  "char_errors", "max_gap_s", "vad_speech_s", "qc_flags")

# -- judges (§16.3) --------------------------------------------------------------------------

JUDGE_FIELDS: Final = ("asr", "asr_version", "ctranslate2_version", "model_key", "model_rev",
                       "device", "compute_type", "cpu_threads", "gpu_name", "cublas_version",
                       "cudnn_version", "onnxruntime_version", "av_version", "settings", "input")
FAKE_ASR: Final = "fake"        # a fake worker's judge (§16.3, §9.4)
NO_ASR: Final = "none"          # a check that never reached a worker (see no_judge)
TAKE_FILE: Final = "take_file"  # the judge hears the stored take file (§16.1)
FAKE_MODEL_REV: Final = "0" * 40
JUDGE_DEVICES: Final = ("cpu", "cuda", "fake")
PLACEMENTS: Final[Mapping[str, tuple[str, str]]] = {"cpu_int8": ("cpu", "int8"),
                                                    "gpu_fp16": ("cuda", "float16")}
_VERSION_FIELDS: Final = ("asr_version", "ctranslate2_version", "gpu_name", "cublas_version",
                          "cudnn_version", "onnxruntime_version", "av_version")
_GPU_FIELDS: Final = ("gpu_name", "cublas_version", "cudnn_version")
#: The judge as §8.9.2 and §9.4 step 7 name it (what the fake ASR reports).
REPORT_FIELDS: Final = ("model_key", "model_rev", "runtime", "runtime_version", "ctranslate2",
                        "compute_type", "device", "cuda_build", "cudnn", "settings")


class JudgeError(ValueError):
    """A judge record or report that breaks §16.3's rules."""


def _finite(x: Any) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def _text(rec: Mapping[str, Any], name: str, *, nullable: bool = False) -> None:
    value = rec[name]
    if value is None and nullable:
        return
    if not isinstance(value, str) or not value.strip():
        raise JudgeError(f"judge {name} must be a non-empty string{' or null' if nullable else ''},"
                         f" not {value!r}")


def judge_record(fields: Mapping[str, Any]) -> dict[str, Any]:
    """Check a §16.3 judge record and return it as a plain JSON-ready dict.

    Exactly :data:`JUDGE_FIELDS`. ``device`` is ``cpu``, ``cuda`` or ``fake``, and ``fake`` exactly
    when ``asr`` is ``fake``. A CPU judge has no GPU name or cuBLAS/cuDNN version (they can't change
    its output); a CUDA judge has no ``cpu_threads``. ``model_rev`` is null only for :data:`NO_ASR`.
    """
    if not isinstance(fields, Mapping):
        raise JudgeError("a judge record is a JSON object")
    missing = [f for f in JUDGE_FIELDS if f not in fields]
    unknown = sorted(str(k) for k in fields if k not in JUDGE_FIELDS)
    if missing or unknown:
        raise JudgeError(f"judge fields wrong: missing {missing}, unknown {unknown}")
    rec = {f: fields[f] for f in JUDGE_FIELDS}
    for name in ("asr", "model_key", "compute_type", "input"):
        _text(rec, name)
    _text(rec, "model_rev", nullable=rec["asr"] == NO_ASR)
    for name in _VERSION_FIELDS:
        _text(rec, name, nullable=True)
    device, threads = rec["device"], rec["cpu_threads"]
    if device not in JUDGE_DEVICES:
        raise JudgeError(f"judge device must be one of {JUDGE_DEVICES}, not {device!r}")
    if (device == "fake") != (rec["asr"] == FAKE_ASR):
        raise JudgeError("a judge's device is 'fake' exactly when its asr is 'fake'")
    if threads is not None and (isinstance(threads, bool) or not isinstance(threads, int) or threads < 1):
        raise JudgeError(f"judge cpu_threads must be a positive int or null, not {threads!r}")
    if device == "cuda" and threads is not None:
        raise JudgeError("a CUDA judge has cpu_threads null")
    if device == "cpu" and any(rec[f] is not None for f in _GPU_FIELDS):
        raise JudgeError(f"a CPU judge has {', '.join(_GPU_FIELDS)} null")
    if not isinstance(rec["settings"], Mapping):
        raise JudgeError("judge settings must be an object")
    try:
        return json.loads(canonical_json(rec))
    except (TypeError, ValueError) as exc:
        raise JudgeError(f"judge record is not plain JSON: {exc}") from exc


def judge_id(record: Mapping[str, Any]) -> str:
    """``j_`` + the first 16 hex digits of the SHA-256 of the record's canonical JSON (§1.2.1)."""
    return derived_id("j", judge_record(record))


def store_judge(db: Database, judge: Mapping[str, Any]) -> str:
    """Store the judge (a record, or a worker's report: :func:`judge_from_report`) once
    (§12.5.3; equal records share one row) and return its id."""
    return ensure_judge(db, judge_from_report(judge))


def fake_judge(model_key: str) -> dict[str, Any]:
    """The fake worker's judge (§9.4 step 7 in §16.3's names): never comparable with a real one."""
    return judge_record({
        "asr": FAKE_ASR, "asr_version": "1", "ctranslate2_version": None, "model_key": model_key,
        "model_rev": FAKE_MODEL_REV, "device": "fake", "compute_type": "fake", "cpu_threads": None,
        "gpu_name": None, "cublas_version": None, "cudnn_version": None,
        "onnxruntime_version": None, "av_version": None, "settings": {}, "input": TAKE_FILE})


def no_judge(model_key: str, placement: str) -> dict[str, Any]:
    """The judge of a check that never reached a worker that could report one (the worker was
    unavailable): ``"asr": "none"`` with what was asked for, so it never shares an id with a judge
    that ran. Such checks are ``not_run`` and are never compared or pooled."""
    if placement not in PLACEMENTS:
        raise JudgeError(f"placement must be one of {sorted(PLACEMENTS)}, not {placement!r}")
    device, compute_type = PLACEMENTS[placement]
    return judge_record({
        "asr": NO_ASR, "asr_version": None, "ctranslate2_version": None, "model_key": model_key,
        "model_rev": None, "device": device, "compute_type": compute_type, "cpu_threads": None,
        "gpu_name": None, "cublas_version": None, "cudnn_version": None,
        "onnxruntime_version": None, "av_version": None, "settings": {}, "input": TAKE_FILE})


def judge_from_report(report: Mapping[str, Any]) -> dict[str, Any]:
    """The judge record from what a worker reported (at ``ready`` or in its result's ``judge``).

    A report with ``asr`` is §16.3's record itself. Otherwise it must have exactly §8.9.2's names
    (:data:`REPORT_FIELDS`), which map as: ``runtime`` -> ``asr`` (``fake-asr`` -> ``fake``),
    ``runtime_version`` -> ``asr_version``, ``ctranslate2`` -> ``ctranslate2_version``, and on CUDA
    ``cuda_build`` -> ``cublas_version`` and ``cudnn`` -> ``cudnn_version``; §16.3's fields it
    lacks are null, and ``input`` is the take file.
    """
    if not isinstance(report, Mapping):
        raise JudgeError("a judge report is a JSON object")
    if "asr" in report:
        return judge_record(report)
    missing = [f for f in REPORT_FIELDS if f not in report]
    unknown = sorted(str(k) for k in report if k not in REPORT_FIELDS)
    if missing or unknown:
        raise JudgeError(f"judge report fields wrong: missing {missing}, unknown {unknown}")
    runtime, cuda = report["runtime"], report["device"] == "cuda"
    return judge_record({
        "asr": FAKE_ASR if runtime == "fake-asr" else runtime,
        "asr_version": report["runtime_version"], "ctranslate2_version": report["ctranslate2"],
        "model_key": report["model_key"], "model_rev": report["model_rev"],
        "device": report["device"], "compute_type": report["compute_type"], "cpu_threads": None,
        "gpu_name": None, "cublas_version": report["cuda_build"] if cuda else None,
        "cudnn_version": report["cudnn"] if cuda else None, "onnxruntime_version": None,
        "av_version": None, "settings": report["settings"], "input": TAKE_FILE})


# -- gate v0 (§16.5) -------------------------------------------------------------------------

@dataclass(frozen=True)
class Verdict:
    """One gate-v0 outcome: its state, every reason, the transcript and the figures it records.

    ``reasons`` are objects with a ``code``: ``mismatch`` (``diff``: the word diff), ``gap``
    (``max_gap_s`` and each ``gaps`` entry of 2.0 s or more), ``nothing_heard``, ``qc``
    (``flags``); or, for ``not_run``, one of :data:`NOT_RUN_REASONS` with ``message`` and the
    ``error`` code (§8.12) it came from. ``words`` are the rows judged, exactly as given.
    """

    state: str
    reasons: tuple[Mapping[str, Any], ...] = ()
    transcript: str | None = None
    figures: Mapping[str, Any] = field(default_factory=lambda: dict.fromkeys(FIGURES))
    words: tuple[Mapping[str, Any], ...] = ()
    gate: str = GATE

    @property
    def codes(self) -> list[str]:
        return [str(r["code"]) for r in self.reasons]


def word_rows_problem(words: Any, duration_s: Any = None) -> str | None:
    """Why ``words`` aren't usable word rows (§8.9.2), or None. Each row has a ``word`` string,
    finite ``0 <= start_s <= end_s`` within the audio (plus 0.1 s), a ``start_s`` no earlier than
    the row before's, and ``probability`` in [0, 1]. Other keys are allowed."""
    if isinstance(words, (str, bytes)) or not isinstance(words, Sequence):
        return "the word rows are not a list"
    if duration_s is not None and not (_finite(duration_s) and duration_s >= 0):
        return f"the audio duration {duration_s!r} is not a finite number"
    prev = 0.0
    for i, w in enumerate(words):
        if not isinstance(w, Mapping) or not isinstance(w.get("word"), str):
            return f"word {i} has no text"
        s, e, p = w.get("start_s"), w.get("end_s"), w.get("probability")
        if not (_finite(s) and _finite(e) and _finite(p)):
            return f"word {i} has a missing or non-finite time or probability"
        if not 0 <= s <= e:
            return f"word {i} interval {s}-{e} is not in order"
        if duration_s is not None and e > duration_s + WORD_SLACK_S:
            return f"word {i} ends at {e} s, past the audio's {duration_s} s"
        if s < prev:
            return f"word {i} starts before the word before it"
        if not 0 <= p <= 1:
            return f"word {i} probability {p} is outside [0, 1]"
        prev = s
    return None


def _flag_list(flags: Iterable[Any]) -> list[str]:
    if isinstance(flags, (str, bytes)):
        raise TypeError("QC flags are a list of names, not one string")
    out = set()
    for f in flags:
        if not isinstance(f, str) or not f:
            raise ValueError(f"a QC flag is a non-empty string, not {f!r}")
        out.add(f)
    return sorted(out)


def qc_flags(qc: Mapping[str, Any] | str | None) -> list[str]:
    """The engine's QC flags (§8.9.1, §13.4.5) in a take's ``qc_json``, sorted: its ``flags``
    list; ``encode_gain`` when the writer had to bring an overshoot down (``encode_gain_db`` or
    ``gain_db`` not 0, or an ``encode_gain`` pass); ``clipping`` when ``clipped_samples`` is above
    10. A fake take's injected ``fault`` and the measurements (DC offset, silence fraction) are
    not flags."""
    if qc is None:
        return []
    if isinstance(qc, str):
        qc = json.loads(qc)
    if not isinstance(qc, Mapping):
        raise ValueError("qc_json is a JSON object")
    flags = set(_flag_list(qc.get("flags") or ()))
    gain = qc.get("encode_gain_db", qc.get("gain_db"))
    if (_finite(gain) and gain != 0) or "encode_gain" in (qc.get("passes") or ()):
        flags.add("encode_gain")
    clipped = qc.get("clipped_samples")
    if _finite(clipped) and clipped > QC_CLIP_MAX_SAMPLES:
        flags.add("clipping")
    return sorted(flags)


def _gaps(words: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Each gap between consecutive heard words: ``after_word`` is the index of the row before."""
    heard = [(i, w) for i, w in enumerate(words) if w["word"].strip()]
    out = []
    for (i, a), (_, b) in zip(heard, heard[1:]):
        gap = max(0.0, round(b["start_s"] - a["end_s"], TIME_DECIMALS))
        out.append({"after_word": i, "start_s": a["end_s"], "end_s": b["start_s"], "gap_s": gap})
    return out


def gate_v0(expected: str, words: Sequence[Mapping[str, Any]], *, qc_flags: Iterable[str] = (),
            vad_speech_s: float | None = None, duration_s: float | None = None) -> Verdict:
    """Gate v0 on one take's word rows (§16.5).

    ``pass``: the normalised transcript equals the normalised expected text word for word
    (``wer`` = 0), no gap between consecutive words is 2.0 s or longer, and the engine's QC
    raised nothing. Otherwise ``listen`` with every reason that applies, in this order:
    ``mismatch``, ``gap``, ``nothing_heard``, ``qc``. Rows that break §8.9.2's rules make the
    check ``not_run`` (``bad_output``). The transcript is the words, trimmed, joined by single
    spaces (no leading-space joins, PLAN §10 item 7).
    """
    if not isinstance(expected, str):
        raise TypeError("the expected text must be a str")
    flags = _flag_list(qc_flags)
    problem = word_rows_problem(words, duration_s)
    if problem is None and vad_speech_s is not None and not (_finite(vad_speech_s) and vad_speech_s >= 0):
        problem = f"vad speech_s {vad_speech_s!r} is not a finite number"
    if problem is not None:
        return not_run("bad_output", problem)
    rows = tuple(words)
    kept = [w["word"].strip() for w in rows if w["word"].strip()]
    transcript = " ".join(kept)
    reasons: list[dict[str, Any]] = []
    figures: dict[str, Any] = dict.fromkeys(FIGURES)
    figures["normaliser"] = textnorm.NORMALISER_VERSION
    try:
        alignment: textnorm.Alignment | None = textnorm.compare(expected, transcript)
    except textnorm.TextNormError as exc:   # a pathological number: nobody can say it matches
        alignment = None
        reasons.append({"code": "mismatch", "diff": None, "error": str(exc)})
    else:
        figures.update(alignment.summary())
        if not alignment.exact:
            reasons.append({"code": "mismatch", "diff": alignment.diff()})
    gaps = _gaps(rows)
    max_gap = max((g["gap_s"] for g in gaps), default=None)
    long_gaps = [g for g in gaps if g["gap_s"] >= GAP_S]
    if long_gaps:
        reasons.append({"code": "gap", "max_gap_s": max_gap, "gaps": long_gaps})
    heard_words = len(alignment.hyp_words) if alignment is not None else len(kept)
    if heard_words == 0:
        reasons.append({"code": "nothing_heard"})
    if flags:
        reasons.append({"code": "qc", "flags": flags})
    figures.update(heard_words=heard_words, max_gap_s=max_gap,
                   vad_speech_s=None if vad_speech_s is None else float(vad_speech_s),
                   qc_flags=flags)
    return Verdict("listen" if reasons else "pass", tuple(reasons), transcript, figures, rows)


def gate_v0_result(expected: str, result: Mapping[str, Any], *,
                   qc_flags: Iterable[str] = ()) -> Verdict:
    """Gate v0 on an ``asr.transcribe`` result document (§8.9.2): its ``words``, ``duration`` and
    ``vad.speech_s`` (or a flat ``vad_speech_s``)."""
    if not isinstance(result, Mapping) or result.get("kind") != "asr_result":
        return not_run("bad_output", "the worker's result is not an asr_result document")
    vad = result.get("vad")
    speech = vad.get("speech_s") if isinstance(vad, Mapping) else result.get("vad_speech_s")
    return gate_v0(expected, result.get("words"), qc_flags=qc_flags, vad_speech_s=speech,
                   duration_s=result.get("duration"))


def not_run(code: str, message: str = "", *, error: str | None = None) -> Verdict:
    """A check that couldn't run (§16.5): its one reason is recorded, and it's never a pass."""
    if code not in NOT_RUN_REASONS:
        raise ValueError(f"unknown not_run reason {code!r}; one of {NOT_RUN_REASONS}")
    return Verdict("not_run", ({"code": code, "message": str(message)[:MESSAGE_MAX],
                                "error": error},))


def not_run_for_error(error: str, message: str = "") -> Verdict:
    """A check stopped by an error code: §8.12's through :data:`ERROR_REASONS` (``exited``, a
    worker crash, is ``worker_crashed``; ``hung`` is ``timeout``), one of
    :data:`NOT_RUN_REASONS` as itself, anything else ``transcribe_failed``."""
    if not isinstance(error, str) or not error:
        raise ValueError("an error code is a non-empty string")
    code = error if error in NOT_RUN_REASONS else ERROR_REASONS.get(error, "transcribe_failed")
    return not_run(code, message, error=error)


# -- check rows (§12.4.5, §12.7 item 4, §13.3.6) ----------------------------------------------

CHECK_COLUMNS: Final = ("id", "kind", "take_id", "render_id", "judge_id", "role", "profile",
                        "thresholds_version", "state", "score", "reasons_json", "components_json",
                        "expected_sha256", "heard_text", "words_path", "work_item_id",
                        "started_at", "finished_at")


@dataclass(frozen=True)
class CheckResult:
    """``outcome`` is ``stored``, or ``late`` / ``duplicate`` when the check item's dispatch no
    longer matches: then nothing was written (§12.7's compare-and-set)."""

    outcome: str
    check_id: str
    judge_id: str
    verdict: Verdict
    words_path: str | None = None

    @property
    def stored(self) -> bool:
        return self.outcome == "stored"


def text_sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def components(verdict: Verdict, *, env_lock_sha256: str | None = None,
               rtf: float | None = None) -> dict[str, Any]:
    """``components_json``: the gate beside its figures, the ``nq`` lock hash and the ASR's RTF."""
    return {"gate": verdict.gate, **{k: verdict.figures.get(k) for k in FIGURES},
            "env_lock_sha256": env_lock_sha256, "rtf": rtf}


def check_row(*, check_id: str, take_id: str, judge_id: str, verdict: Verdict, expected: str,
              finished_at: str, started_at: str | None = None, env_lock_sha256: str | None = None,
              rtf: float | None = None, work_item_id: str | None = None,
              words_path: str | None = None) -> dict[str, Any]:
    """The ``nq_checks`` row of one gate-v0 check of a take (§16.5's fields, §12.4.5's table):
    the primary judge, profile ``tts``, no thresholds and no score (v0 has neither)."""
    if verdict.state not in OUTCOMES:
        raise ValueError(f"gate {GATE} gives {OUTCOMES}, not {verdict.state!r}")
    if verdict.state == "not_run" and words_path is not None:
        raise ValueError("a check that didn't run has no word rows")
    return {"id": check_id, "kind": "take", "take_id": take_id, "render_id": None,
            "judge_id": judge_id, "role": "primary", "profile": "tts", "thresholds_version": None,
            "state": verdict.state, "score": None,
            "reasons_json": canonical_json([dict(r) for r in verdict.reasons]),
            "components_json": canonical_json(components(verdict, env_lock_sha256=env_lock_sha256,
                                                          rtf=rtf)),
            "expected_sha256": text_sha256(expected), "heard_text": verdict.transcript,
            "words_path": words_path, "work_item_id": work_item_id, "started_at": started_at,
            "finished_at": finished_at}


def apply_check_cx(cx: sqlite3.Connection, row: Mapping[str, Any], *,
                   dispatch_n: int | None = None, now: str | None = None) -> str:
    """Apply one check inside the caller's transaction (§12.7 item 4, M0's part): with
    ``dispatch_n``, compare-and-set its check item to ``done``; insert the ``nq_checks`` row; copy
    its verdict to the take (``nq_state``, ``nq_score``, ``nq_check_id``) unless it's ``not_run``
    and the take already has a verdict that ran; recompute the segment's state; delete the
    word-rows intent. Returns ``stored``, or ``late`` / ``duplicate`` (nothing written but the
    intent's removal) when the item's dispatch no longer matches."""
    cid, item = row["id"], row.get("work_item_id")
    when = now or now_iso()
    if dispatch_n is not None:
        if item is None:
            raise ValueError("a dispatch needs the check's work item")
        cur = cx.execute(
            "UPDATE work_items SET status = 'done', finished_at = ?, updated_at = ?, result_json = ?"
            " WHERE id = ? AND kind = 'check' AND status = 'dispatched' AND dispatch_n = ?",
            (when, when, canonical_json({"check_id": cid, "state": row["state"]}), item, dispatch_n))
        if cur.rowcount != 1:
            st = cx.execute("SELECT status, dispatch_n FROM work_items WHERE id = ?", (item,)).fetchone()
            if st is None:
                raise KeyError(f"no work item {item}")
            cx.execute("DELETE FROM file_intents WHERE kind = 'nq_words' AND record_id = ?", (cid,))
            return "duplicate" if st["status"] == "done" and st["dispatch_n"] == dispatch_n else "late"
    cx.execute(f"INSERT INTO nq_checks ({','.join(CHECK_COLUMNS)})"
               f" VALUES ({','.join('?' * len(CHECK_COLUMNS))})", [row[c] for c in CHECK_COLUMNS])
    take = cx.execute("SELECT segment_id, nq_state FROM takes WHERE id = ?",
                      (row["take_id"],)).fetchone()
    if take is None:
        raise KeyError(f"no take {row['take_id']}")
    if row["state"] != "not_run" or take["nq_state"] == "not_run":
        cx.execute("UPDATE takes SET nq_state = ?, nq_score = ?, nq_check_id = ? WHERE id = ?",
                   (row["state"], row["score"], cid, row["take_id"]))
    recompute_segment_state_cx(cx, take["segment_id"])
    cx.execute("DELETE FROM file_intents WHERE kind = 'nq_words' AND record_id = ?", (cid,))
    return "stored"


_TAKE_SQL: Final = (
    "SELECT t.id, t.segment_id, t.spoken_text, t.audio_sha256, t.qc_json, t.duration_s,"
    "       s.chapter_id, c.project_id"
    "  FROM takes t JOIN segments s ON s.id = t.segment_id JOIN chapters c ON c.id = s.chapter_id"
    " WHERE t.id = ?")


def _take(db: Database, take_id: str) -> sqlite3.Row:
    rows = db.read(_TAKE_SQL, (take_id,))
    if not rows:
        raise KeyError(f"no take {take_id}")
    return rows[0]


def _write_synced(path: Path, data: bytes) -> None:
    with open(path, "xb") as fh:
        fh.write(data)
        fh.flush()
        os.fsync(fh.fileno())


def _place_no_clobber(part: Path, final: Path) -> None:
    """Give ``part`` the name ``final``, never over an existing file (§13.4.1)."""
    try:
        os.link(part, final)
    except FileExistsError:
        raise
    except OSError:                       # no hard links here: check, then rename
        if final.exists():
            raise FileExistsError(f"{final} already exists") from None
        os.replace(part, final)


def _fsync_dir(directory: Path) -> None:
    try:
        fd = os.open(directory, os.O_RDONLY)
    except OSError:
        return
    try:
        os.fsync(fd)
    except OSError:
        pass
    finally:
        os.close(fd)


def record_check(db: Database, library: Library, take_id: str, verdict: Verdict,
                 judge: Mapping[str, Any], *, segments: Sequence[Mapping[str, Any]] = (),
                 language: str = "en", started_at: str | None = None,
                 finished_at: str | None = None, env_lock_sha256: str | None = None,
                 rtf: float | None = None, work_item_id: str | None = None,
                 dispatch_n: int | None = None) -> CheckResult:
    """Store one gate-v0 check of a take.

    The judge is stored (once). A check that ran writes its word rows (§13.3.6) to
    ``work:nq/<project>/<chapter>/<check id>.json`` under an ``nq_words`` intent (§13.4.4: ``.part``
    and fsync, the intent committed, renamed into place), then :func:`apply_check_cx` applies the
    row in one transaction. A ``not_run`` check has no file. The expected text is the take's
    spoken text (M0: the line as given, §16.5). A late result's file is deleted again.
    """
    take = _take(db, take_id)
    jid = store_judge(db, judge)
    cid = new_id("n")
    finished = finished_at or now_iso()
    words_path = None if verdict.state == "not_run" else \
        library.work_nq(take["project_id"], take["chapter_id"], cid)
    row = check_row(check_id=cid, take_id=take_id, judge_id=jid, verdict=verdict,
                    expected=take["spoken_text"], finished_at=finished, started_at=started_at,
                    env_lock_sha256=env_lock_sha256, rtf=rtf, work_item_id=work_item_id,
                    words_path=words_path)
    if words_path is None:
        with db.write() as cx:
            outcome = apply_check_cx(cx, row, dispatch_n=dispatch_n, now=finished)
        return CheckResult(outcome, cid, jid, verdict)

    doc = {"schema": 1, "kind": "nq_words", "check_id": cid, "judge_id": jid, "take_id": take_id,
           "render_id": None, "audio_sha256": take["audio_sha256"], "language": language,
           "transcript": verdict.transcript, "words": [dict(w) for w in verdict.words],
           "segments": [dict(s) for s in segments]}
    data = (canonical_json(doc) + "\n").encode("utf-8")
    final = library.resolve(words_path)
    final.parent.mkdir(parents=True, exist_ok=True)
    part = final.with_name(f"{final.name}.{secrets.token_hex(4)}.part")
    try:
        _write_synced(part, data)
        files = [{"path": words_path, "part": library.to_stored(part),
                  "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}]
        with db.write() as cx:
            cx.execute("INSERT INTO file_intents (kind, record_id, work_item_id, dispatch_n,"
                       " files_json, apply_json, created_at) VALUES ('nq_words', ?, ?, ?, ?, ?, ?)",
                       (cid, work_item_id, dispatch_n, canonical_json(files),
                        canonical_json({"nq_check": row}), now_iso()))
        try:
            _place_no_clobber(part, final)
        except BaseException:
            with db.write() as cx:
                cx.execute("DELETE FROM file_intents WHERE kind = 'nq_words' AND record_id = ?",
                           (cid,))
            raise
    finally:
        part.unlink(missing_ok=True)
    _fsync_dir(final.parent)
    with db.write() as cx:
        outcome = apply_check_cx(cx, row, dispatch_n=dispatch_n, now=finished)
    if outcome != "stored":
        final.unlink(missing_ok=True)
        return CheckResult(outcome, cid, jid, verdict)
    return CheckResult(outcome, cid, jid, verdict, words_path)


def check_take(db: Database, library: Library, take_id: str, *,
               result: Mapping[str, Any] | None = None, error: tuple[str, str] | None = None,
               judge: Mapping[str, Any] | None = None, started_at: str | None = None,
               finished_at: str | None = None, env_lock_sha256: str | None = None,
               rtf: float | None = None, work_item_id: str | None = None,
               dispatch_n: int | None = None) -> CheckResult:
    """Judge one take with gate v0 and store the check (:func:`record_check`).

    Give the worker's ``asr.transcribe`` result, or the ``(code, message)`` of the error that
    stopped the check (§8.12; see :func:`not_run_for_error`). The QC flags come from the take's
    ``qc_json``. ``judge`` defaults to the result's own ``judge`` report; a check stopped before a
    worker reported one needs it given (:func:`fake_judge` or :func:`no_judge`). Without ``rtf``,
    it is the check's wall time over the take's duration when both instants are given.
    """
    if (result is None) == (error is None):
        raise ValueError("give the worker's result or its error, not both or neither")
    take = _take(db, take_id)
    segments: list[Mapping[str, Any]] = []
    language = "en"
    if result is not None:
        verdict = gate_v0_result(take["spoken_text"], result, qc_flags=qc_flags(take["qc_json"]))
        if isinstance(result, Mapping):
            judge = judge if judge is not None else result.get("judge")
            if verdict.state != "not_run":
                raw = result.get("segments")
                segments = [s for s in raw if isinstance(s, Mapping)] if isinstance(raw, list) else []
                language = str(result.get("language") or "en")
    else:
        verdict = not_run_for_error(*error)  # type: ignore[misc]
    if judge is None:
        raise JudgeError("a check needs its judge: the worker's report, fake_judge() or no_judge()")
    if rtf is None and started_at and finished_at and take["duration_s"]:
        wall = (parse_iso(finished_at) - parse_iso(started_at)).total_seconds()
        rtf = round(wall / take["duration_s"], 4)
    return record_check(db, library, take_id, verdict, judge, segments=segments,
                        language=language, started_at=started_at, finished_at=finished_at,
                        env_lock_sha256=env_lock_sha256, rtf=rtf, work_item_id=work_item_id,
                        dispatch_n=dispatch_n)
