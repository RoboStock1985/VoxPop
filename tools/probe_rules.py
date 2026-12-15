"""Probe rules for the GPU windows (SPEC §15.10, §16.7–§16.9, §17.7): pure functions, no I/O.

Every rule takes measurements as plain data (numbers, transcripts, §8 word rows, dicts) and
returns a JSON-ready result with an explicit state (§1.5.4). Nothing here loads a model, reads
audio or touches the GPU: the window steps measure, these functions decide. The thresholds are
module constants, fixed before any window ran (§16.8: they aren't changed after the data is seen).

* **The golden set** (§15.10): :func:`golden_cells` and :func:`smoke_seed` (seeds from §17.7's
  schedule), :func:`cell_metrics`, :func:`golden_tolerances` and :func:`golden_regression`
  (conditions 1–5).
* **Determinism** (§17.7): :func:`samples_identical`, :func:`renders_equivalent`,
  :func:`compare_renders`, :func:`golden_pairs` and :func:`determinism_class`.
* **Safe length** (§17.7): :func:`sentences`, :func:`cut_piece`, :func:`render_failures` and
  :func:`safe_length`.
* **Capability** (§17.7): :func:`articulation_rate` and :func:`capability`.
* **NQ placement** (§16.7–§16.9): :func:`paired_bootstrap`, the K signatures
  (:func:`signature`, :func:`detected`), :func:`agreement` and :func:`nq_decision`, which takes
  a window's probe data (the shape is documented on :func:`nq_decision`) through the H label
  check, the disagreement step, R1–R6 and the turbo rule. ``tools/nq_probe.py decide`` is its CLI.

Where the SPEC is silent or ambiguous, the choice made is in
``docs/build/spec-errata/window-rules.md``. This file is a script, not a package module: load it
by path (``tests/helpers/tools.py``); it puts ``engine/`` on ``sys.path`` when run from a shell.
"""
from __future__ import annotations

import difflib
import itertools
import math
import random
import re
import statistics
import sys
from collections.abc import Iterable, Mapping, Sequence
from fractions import Fraction
from pathlib import Path
from typing import Any, Final

try:
    from voxpop_engine import nq, seeds, textnorm
except ImportError:  # run as a script: tools/ is on sys.path, engine/ isn't
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engine"))
    from voxpop_engine import nq, seeds, textnorm

SCHEMA: Final = 1

# -- §15.10 the golden set ----------------------------------------------------------------------
SAMPLE_RATE: Final = 24_000             # duration_s = samples / 24,000 of the raw output
SPREAD_FACTOR: Final = 3                # tol_m = max(floor_m, 3 x the 90th percentile of s_c)
SPREAD_PERCENTILE: Final = 90
DURATION_FLOOR_S: Final = 0.10          # duration's floor: the larger of 0.10 s ...
DURATION_FLOOR_FRACTION: Final = 0.03   # ... and 3% of the baseline duration (per cell)
TOLERANCE_FLOORS: Final[Mapping[str, float]] = {"wer": 0.02, "cer": 0.01, "speaker_sim": 0.02}
GOLDEN_METRICS: Final = ("duration_s", "wer", "cer", "speaker_sim")
ALLOWED_OUTSIDE: Final = 3              # at least 27 of the 30 cells within tolerance
RATIO_BAND: Final = (0.95, 1.05)        # median of new / baseline duration_s
MAX_VERDICT_CHANGES: Final = 3          # condition 5 (gate v1, M1)
GAP_S: Final = nq.GAP_S                 # 2.0 s: a gap this long or longer counts

# -- §17.7 determinism, safe length, capability -------------------------------------------------
IDENTICAL_TOL: Final = 1e-4             # every sample within 1e-4
EQUIVALENT_FLOOR_S: Final = 0.10        # |delta duration| <= max(0.10 s, 3% of the duration)
EQUIVALENT_FRACTION: Final = 0.03
CLASSES: Final = ("deterministic", "seed_reproducible", "seeded_not_reproducible", "seed_ignored")
PAIR_KINDS: Final = ("SS_in", "SS_x", "DS")
SAFE_BASE: Final = 200                  # failures(l) <= failures(200) for every l <= L
LEVELS: Final = ("low", "default", "high")
CAPABILITY_PAIRS: Final = 10            # 5 items x 2 seeds
SIGN_MIN: Final = 8                     # the sign of high - low agrees in at least 8 of 10
NOISE_FACTOR: Final = 2                 # |median(high - low)| >= 2 x the noise
STYLE_PICKS_MIN: Final = 9              # the owner's blind picks: at least 9 of 10 right
#: metric -> (how the minimum effect is measured, its size), by kind of control.
CAPABILITY_METRICS: Final[Mapping[str, Mapping[str, tuple[str, float]]]] = {
    "pace": {"articulation_rate": ("relative", 0.05), "duration_s": ("relative", 0.05)},
    "pitch": {"f0_median_st": ("absolute", 1.0)},
    "style": {"f0_sd_st": ("relative", 0.10), "energy_range_db": ("absolute", 1.0)},
}

# -- §16.7–§16.9 NQ placement -------------------------------------------------------------------
PLACEMENTS: Final = ("cpu_int8", "gpu_fp16")
LARGE: Final = "faster-whisper-large-v3"
TURBO: Final = "faster-whisper-large-v3-turbo"
MODELS: Final = (LARGE, TURBO)
SETS: Final = ("H", "F", "K")
SIGNATURES: Final = ("truncate_tail", "insert_gap", "drop_span", "repeat_span")
MATERIAL_DWER: Final = Fraction("0.005")     # R2, R3: |delta WER| >= 0.005 ...
R5_WER_MARGIN: Final = Fraction("0.002")     # R5: WER_gpu <= WER_cpu + 0.002
DISAGREEMENT_A: Final = Fraction("0.02")     # the disagreement step: A > 0.02
TURBO_CI_UPPER: Final = Fraction("0.003")    # §16.9: the interval's upper bound <= 0.003
TURBO_F_WER: Final = Fraction("0.01")        # §16.9: inter-judge WER on F <= 0.01
BOOTSTRAP_RESAMPLES: Final = 10_000
BOOTSTRAP_SEED: Final = 0
CONFIDENCE: Final = 95
SLOWDOWN_NOTE: Final = 1.15                  # the note mentions a parity slowdown above 15%
JUDGE_OK_STATES: Final = ("pass", "measured")
STATES: Final = ("decided", "not_run", "waiting_for_owner")


class ProbeError(ValueError):
    """Probe data that doesn't have the documented shape (a bug in whoever wrote it)."""


# =============================================================================================
# Shared helpers
# =============================================================================================

def _num(x: Any) -> bool:
    return isinstance(x, (int, float, Fraction)) and not isinstance(x, bool) and math.isfinite(x)


def _le(a: float, b: float) -> bool:
    """a <= b, with float noise at the boundary forgiven (|0.07 - 0.05| is 0.020000000000000004)."""
    return a <= b or math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-12)


def _f(x: Any) -> Any:
    """JSON-ready: Fractions become floats; None stays None."""
    if isinstance(x, Fraction):
        return float(x)
    return x


def percentile(values: Iterable[Any], p: float) -> Any:
    """The p-th percentile with linear interpolation between closest ranks (numpy's default):
    position p/100 x (n - 1) in the sorted values. Exact on Fractions."""
    xs = sorted(values)
    if not xs:
        raise ValueError("percentile of no values")
    if not 0 <= p <= 100:
        raise ValueError(f"percentile {p} is outside [0, 100]")
    pos = Fraction(p) / 100 * (len(xs) - 1)
    lo = math.floor(pos)
    frac = pos - lo
    if frac == 0 or lo + 1 >= len(xs):
        return xs[lo]
    return xs[lo] + (xs[lo + 1] - xs[lo]) * frac


def transcript_of(words: Sequence[Mapping[str, Any]]) -> str:
    """The transcript of §8 word rows: the words, trimmed, joined by single spaces (as gate v0)."""
    return " ".join(w["word"].strip() for w in words if w["word"].strip())


def gaps(words: Sequence[Mapping[str, Any]]) -> list[float]:
    """Each gap between consecutive heard words, rounded to 1 µs (as gate v0 measures them)."""
    heard = [w for w in words if w["word"].strip()]
    return [max(0.0, round(b["start_s"] - a["end_s"], nq.TIME_DECIMALS))
            for a, b in zip(heard, heard[1:])]


def max_gap(words: Sequence[Mapping[str, Any]]) -> float | None:
    found = gaps(words)
    return max(found) if found else None


def _check_words(words: Any, what: str, duration_s: Any = None) -> None:
    problem = nq.word_rows_problem(words, duration_s)
    if problem is not None:
        raise ProbeError(f"{what}: {problem}")


# =============================================================================================
# §15.10 The golden set: cell metrics, tolerances and the regression rule
# =============================================================================================

def cell_metrics(expected: str, words: Sequence[Mapping[str, Any]], *, duration_s: float,
                 finite: bool = True, hit_token_cap: bool = False,
                 speech_tokens: int | None = None) -> dict[str, Any]:
    """§15.10's per-cell metrics from the M0 judge's word rows: ``duration_s`` (samples ÷ 24,000,
    given), ``wer`` and ``cer`` (§16.6), ``max_gap_s``, ``words_heard`` (the normalised heard
    words), §15.4's ``hit_token_cap`` and ``speech_tokens``, and whether the audio was finite."""
    if not _num(duration_s) or duration_s < 0:
        raise ProbeError(f"duration_s must be a finite number >= 0, not {duration_s!r}")
    _check_words(words, "cell word rows", duration_s)
    al = textnorm.compare(expected, transcript_of(words))
    return {"duration_s": float(duration_s), "wer": al.wer, "cer": al.cer,
            "max_gap_s": max_gap(words), "words_heard": len(al.hyp_words),
            "hit_token_cap": bool(hit_token_cap), "speech_tokens": speech_tokens,
            "finite": bool(finite)}


def golden_tolerances(run_a: Mapping[str, Mapping[str, Any]],
                      run_b: Mapping[str, Mapping[str, Any]]) -> dict[str, Any]:
    """§15.10's tolerances from runs A and B: for each metric m, s_c = |m_A - m_B| per cell and
    tol_m = max(floor_m, 3 x the 90th percentile of s_c). ``duration_s``'s floor is per cell (the
    larger of 0.10 s and 3% of the baseline duration), so its entry holds the spread part and
    ``per_cell``; :func:`duration_tolerance` gives a cell's value. A metric with no pair of values
    is ``not_run`` (``speaker_sim`` until its scorer exists, M4–M5)."""
    cells = sorted(set(run_a) & set(run_b))
    out: dict[str, Any] = {"schema": SCHEMA, "cells": len(cells),
                           "unpaired": sorted(set(run_a) ^ set(run_b))}
    for metric in GOLDEN_METRICS:
        spreads = [abs(run_a[c][metric] - run_b[c][metric]) for c in cells
                   if _num(run_a[c].get(metric)) and _num(run_b[c].get(metric))]
        if not spreads:
            out[metric] = {"state": "not_run",
                           "reason": ("speaker similarity has no scorer yet (M4–M5)"
                                      if metric == "speaker_sim"
                                      else f"no cell has {metric} in both runs")}
            continue
        p90 = float(percentile(spreads, SPREAD_PERCENTILE))
        spread_tol = SPREAD_FACTOR * p90
        entry: dict[str, Any] = {"state": "measured", "pairs": len(spreads), "p90_spread": p90,
                                 "spread_tolerance": spread_tol}
        if metric == "duration_s":
            entry.update(floor_s=DURATION_FLOOR_S, floor_fraction=DURATION_FLOOR_FRACTION,
                         per_cell={c: duration_tolerance(entry, run_a[c]["duration_s"])
                                   for c in cells if _num(run_a[c].get("duration_s"))})
        else:
            entry.update(floor=TOLERANCE_FLOORS[metric],
                         tolerance=max(TOLERANCE_FLOORS[metric], spread_tol))
        out[metric] = entry
    return out


def duration_tolerance(entry: Mapping[str, Any], baseline_duration_s: float) -> float:
    """A cell's duration tolerance: max(0.10 s, 3% of its baseline duration, the spread part)."""
    return max(DURATION_FLOOR_S, DURATION_FLOOR_FRACTION * baseline_duration_s,
               entry["spread_tolerance"])


def _tolerance(tolerances: Mapping[str, Any], metric: str, base: Mapping[str, Any]) -> float | None:
    entry = tolerances.get(metric) or {}
    if entry.get("state") != "measured":
        return None
    if metric == "duration_s":
        return duration_tolerance(entry, base["duration_s"]) if _num(base.get("duration_s")) else None
    return entry["tolerance"]


def _within(base: Mapping[str, Any], new: Mapping[str, Any] | None, metric: str,
            tol: float | None) -> bool:
    if new is None or tol is None or not _num(base.get(metric)) or not _num(new.get(metric)):
        return False
    return _le(abs(new[metric] - base[metric]), tol)


def golden_regression(baseline: Mapping[str, Mapping[str, Any]], tolerances: Mapping[str, Any],
                      new: Mapping[str, Mapping[str, Any]]) -> dict[str, Any]:
    """§15.10's regression rule: a later run of every baseline cell (same reference, seeds and
    settings) against run A. Cells are dicts of :func:`cell_metrics`' fields, plus ``speaker_sim``
    and, from M1, gate v1's ``verdict`` when they exist. Passes when conditions 1–3 pass and 4–5
    pass or are ``not_run`` (no speaker scorer; no gate v1 yet)."""
    cells = sorted(baseline)
    n = len(cells)
    need = n - ALLOWED_OUTSIDE
    conditions: list[dict[str, Any]] = []

    # 1. every cell: finite, non-empty audio; a word heard; no new 2 s gap; no new token cap.
    problems: dict[str, list[str]] = {}
    for c in cells:
        b, x = baseline[c], new.get(c)
        found = []
        if x is None:
            found.append("not rendered")
        else:
            if not x.get("finite", False):
                found.append("audio not finite")
            if not (_num(x.get("duration_s")) and x["duration_s"] > 0):
                found.append("audio empty")
            if not (_num(x.get("words_heard")) and x["words_heard"] >= 1):
                found.append("no word heard")
            base_gap = b.get("max_gap_s") if _num(b.get("max_gap_s")) else 0.0
            new_gap = x.get("max_gap_s") if _num(x.get("max_gap_s")) else 0.0
            if new_gap >= GAP_S and base_gap < GAP_S:
                found.append(f"a gap of {new_gap} s")
            if x.get("hit_token_cap") and not b.get("hit_token_cap"):
                found.append("hit the token cap")
        if found:
            problems[c] = found
    conditions.append({"n": 1, "state": "fail" if problems else "pass", "cells": problems})

    # 2. at least n - 3 cells within tolerance on duration_s, wer and cer, each against its own.
    tol_missing = [m for m in ("duration_s", "wer", "cer")
                   if (tolerances.get(m) or {}).get("state") != "measured"]
    if tol_missing:
        conditions.append({"n": 2, "state": "not_measurable",
                           "reason": f"no tolerance for {', '.join(tol_missing)}"})
    else:
        outside = {}
        for c in cells:
            b, x = baseline[c], new.get(c)
            bad = [m for m in ("duration_s", "wer", "cer")
                   if not _within(b, x, m, _tolerance(tolerances, m, b))]
            if bad:
                outside[c] = bad
        within = n - len(outside)
        conditions.append({"n": 2, "state": "pass" if within >= need else "fail",
                           "within": within, "needed": need, "outside": outside})

    # 3. the median of new / baseline duration_s within 0.95–1.05.
    ratios = [new[c]["duration_s"] / baseline[c]["duration_s"] for c in cells
              if c in new and _num(new[c].get("duration_s"))
              and _num(baseline[c].get("duration_s")) and baseline[c]["duration_s"] > 0]
    if not ratios:
        conditions.append({"n": 3, "state": "not_measurable", "reason": "no duration pairs"})
    else:
        med = statistics.median(ratios)
        ok = _le(RATIO_BAND[0], med) and _le(med, RATIO_BAND[1])
        conditions.append({"n": 3, "state": "pass" if ok else "fail", "median_ratio": med,
                           "band": list(RATIO_BAND)})

    # 4. once speaker similarity exists, at least n - 3 cells within its tolerance.
    if (tolerances.get("speaker_sim") or {}).get("state") != "measured":
        conditions.append({"n": 4, "state": "not_run",
                           "reason": "speaker similarity isn't measured yet (M4–M5)"})
    else:
        tol = tolerances["speaker_sim"]["tolerance"]
        within = sum(1 for c in cells if _within(baseline[c], new.get(c), "speaker_sim", tol))
        conditions.append({"n": 4, "state": "pass" if within >= need else "fail",
                           "within": within, "needed": need})

    # 5. from M1 (gate v1): no baseline pass becomes retry; at most 3 verdicts change.
    if not all(baseline[c].get("verdict") and (new.get(c) or {}).get("verdict") for c in cells):
        conditions.append({"n": 5, "state": "not_run",
                           "reason": "gate v1 verdicts don't exist yet (M1)"})
    else:
        changes = [{"cell": c, "baseline": baseline[c]["verdict"], "new": new[c]["verdict"]}
                   for c in cells if baseline[c]["verdict"] != new[c]["verdict"]]
        pass_to_retry = [ch["cell"] for ch in changes
                         if ch["baseline"] == "pass" and ch["new"] == "retry"]
        ok = not pass_to_retry and len(changes) <= MAX_VERDICT_CHANGES
        conditions.append({"n": 5, "state": "pass" if ok else "fail", "changes": changes,
                           "pass_to_retry": pass_to_retry})

    states = {c["n"]: c["state"] for c in conditions}
    if any(s == "fail" for s in states.values()):
        state = "fail"
    elif any(states[k] != "pass" for k in (1, 2, 3)):
        state = "not_measurable"
    else:
        state = "pass"
    return {"state": state, "passed": state == "pass", "cells": n, "conditions": conditions}


# =============================================================================================
# §17.7 Determinism
# =============================================================================================

def samples_identical(a: Sequence[float], b: Sequence[float], tol: float = IDENTICAL_TOL) -> bool:
    """*Identical*: the same number of samples, and every sample within 1e-4."""
    if len(a) != len(b):
        return False
    try:
        import numpy as np
    except ImportError:  # pragma: no cover - numpy is in control's lock
        return all(abs(float(x) - float(y)) <= tol for x, y in zip(a, b))
    da = np.asarray(a, dtype=np.float64)
    db = np.asarray(b, dtype=np.float64)
    return bool(np.all(np.abs(da - db) <= tol))


def durations_close(first_s: float, second_s: float) -> bool:
    """|delta duration| <= max(0.10 s, 3% of the duration); the duration is the pair's first."""
    return _le(abs(second_s - first_s), max(EQUIVALENT_FLOOR_S, EQUIVALENT_FRACTION * first_s))


def renders_equivalent(transcript_a: str, duration_a: float,
                       transcript_b: str, duration_b: float) -> bool:
    """*Equivalent*: the same normalised transcript from the M0 judge, and close durations."""
    return (textnorm.compare_transcripts(transcript_a, transcript_b).exact
            and durations_close(duration_a, duration_b))


def compare_renders(a: Mapping[str, Any], b: Mapping[str, Any]) -> dict[str, Any]:
    """Compare two renders: each ``{"samples"?, "duration_s", "transcript"?}``. ``identical`` and
    ``equivalent`` are True, False or None (couldn't be told: samples or transcript missing).
    Renders whose sample counts differ are never identical, samples or not."""
    identical: bool | None = None
    if a.get("samples") is not None and b.get("samples") is not None:
        identical = samples_identical(a["samples"], b["samples"])
    elif _num(a.get("num_samples")) and _num(b.get("num_samples")) \
            and a["num_samples"] != b["num_samples"]:
        identical = False
    equivalent: bool | None = None
    if isinstance(a.get("transcript"), str) and isinstance(b.get("transcript"), str) \
            and _num(a.get("duration_s")) and _num(b.get("duration_s")):
        equivalent = renders_equivalent(a["transcript"], a["duration_s"],
                                        b["transcript"], b["duration_s"])
    return {"identical": identical, "equivalent": equivalent}


_CELL_RE: Final = re.compile(r"^(?P<item>.+)-s(?P<seed>\d+)$")


def cell_key(item: str, attempt: int) -> str:
    """A golden cell's key, ``<item>-s<attempt>`` (``g05-s2``, as §16.10's fixtures name them)."""
    return f"{item}-s{attempt}"


def golden_cells(items: Iterable[str], attempts: Iterable[int] = (1, 2, 3)) -> list[dict[str, Any]]:
    """The golden set's cells (§15.10): each item x attempts 1–3, with the seed §17.7's schedule
    gives it (base seed 0, key ``golden/<item>``), the integer the manifest stores."""
    return [{"key": cell_key(item, a), "item": item, "attempt": a,
             "seed": seeds.probe_seed(f"golden/{item}", a)}
            for item in items for a in tuple(attempts)]


def smoke_seed() -> int:
    """The parity smoke test's seed (§17.4): key ``smoke``, attempt 1, base seed 0 (§17.7)."""
    return seeds.probe_seed(seeds.SMOKE_KEY, 1)


def golden_pairs(run_a: Iterable[str], run_b: Iterable[str],
                 repeats: Iterable[str]) -> list[dict[str, Any]]:
    """The determinism probe's pairs from the golden runs (§15.10, §17.7): ``SS_in`` = each
    repeated cell against its run A render (same process); ``SS_x`` = each cell, A against B
    (two fresh processes); ``DS`` = within A, each two seeds of the same item. Renders are named
    ``[run, cell]`` with runs ``A``, ``A_repeat`` and ``B``."""
    a, b = set(run_a), set(run_b)
    pairs: list[dict[str, Any]] = [{"kind": "SS_in", "a": ["A", c], "b": ["A_repeat", c]}
                                   for c in sorted(set(repeats)) if c in a]
    pairs += [{"kind": "SS_x", "a": ["A", c], "b": ["B", c]} for c in sorted(a & b)]
    by_item: dict[str, list[tuple[int, str]]] = {}
    for c in a:
        m = _CELL_RE.match(c)
        if not m:
            raise ProbeError(f"golden cell key {c!r} isn't <item>-s<n>")
        by_item.setdefault(m["item"], []).append((int(m["seed"]), c))
    for item in sorted(by_item):
        for (_, x), (_, y) in itertools.combinations(sorted(by_item[item]), 2):
            pairs.append({"kind": "DS", "a": ["A", x], "b": ["A", y]})
    return pairs


def determinism_class(pairs: Sequence[Mapping[str, Any]], *, takes_seed: bool = True,
                      judge_id: str | None = None) -> dict[str, Any]:
    """§17.7's class from compared pairs (``{"kind", "identical", "equivalent"}``, as
    :func:`compare_renders` gives them; identical counts as equivalent).

    * ``deterministic``: every SS and DS pair is identical (the seed does nothing). Also when
      every DS pair is identical and every SS pair at least equivalent (see the errata file).
    * ``seed_reproducible``: every SS pair is equivalent or identical, some DS pair isn't identical.
    * ``seeded_not_reproducible``: the engine takes a seed, and some SS pair isn't equivalent.
    * ``seed_ignored``: the engine takes no seed, and its outputs aren't all identical.

    ``not_measurable`` when the pairs can't settle it (none of a needed kind, or a needed pair
    couldn't be compared)."""
    for p in pairs:
        if p.get("kind") not in PAIR_KINDS:
            raise ProbeError(f"pair kind must be one of {PAIR_KINDS}, not {p.get('kind')!r}")
    ss = [p for p in pairs if p["kind"] in ("SS_in", "SS_x")]
    ds = [p for p in pairs if p["kind"] == "DS"]

    def ident(p: Mapping[str, Any]) -> bool | None:
        return p.get("identical")

    def same(p: Mapping[str, Any]) -> bool | None:   # equivalent or identical
        return True if p.get("identical") is True else p.get("equivalent")

    counts = {}
    for kind in PAIR_KINDS:
        group = [p for p in pairs if p["kind"] == kind]
        counts[kind] = {"pairs": len(group),
                        "identical": sum(1 for p in group if ident(p) is True),
                        "equivalent": sum(1 for p in group if ident(p) is not True
                                          and p.get("equivalent") is True),
                        "different": sum(1 for p in group if ident(p) is not True
                                         and p.get("equivalent") is False),
                        "unknown": sum(1 for p in group if ident(p) is not True
                                       and p.get("equivalent") is None)}
    out: dict[str, Any] = {"takes_seed": bool(takes_seed), "judge_id": judge_id, "pairs": counts,
                           "class": None, "state": "not_measurable", "reason": None, "note": None}

    def result(cls: str, reason: str, note: str | None = None) -> dict[str, Any]:
        out.update({"class": cls, "state": "pass", "reason": reason, "note": note})
        return out

    def unknown(reason: str) -> dict[str, Any]:
        out["reason"] = reason
        return out

    everything = ss + ds
    if not everything:
        return unknown("no pairs were compared")
    if not takes_seed:
        if any(ident(p) is False for p in everything):
            return result("seed_ignored", "the engine takes no seed, and its outputs differ")
        if all(ident(p) is True for p in everything):
            return result("deterministic", "every pair is identical")
        return unknown("some pairs couldn't be compared sample by sample")
    if not ss or not ds:
        return unknown("needs both same-seed (SS) and different-seed (DS) pairs")
    if any(same(p) is False for p in ss):
        return result("seeded_not_reproducible", "a same-seed pair isn't equivalent")
    if any(same(p) is None for p in ss):
        return unknown("a same-seed pair couldn't be compared")
    if any(ident(p) is False for p in ds):
        return result("seed_reproducible",
                      "every same-seed pair is equivalent or identical, and seeds change the output")
    if any(ident(p) is None for p in ds):
        return unknown("a different-seed pair couldn't be compared sample by sample")
    if all(ident(p) is True for p in ss):
        return result("deterministic", "every pair is identical: the seed does nothing")
    return result("deterministic", "every different-seed pair is identical: the seed does nothing",
                  note="some same-seed pairs are equivalent but not identical (not bit-exact "
                       "across processes); classed deterministic because seeds change nothing")


# =============================================================================================
# §17.7 Safe length
# =============================================================================================

_SENTENCE_END: Final = re.compile(r"(?<=[.!?])[\"'”’)\]]*\s+")


def sentences(text: str) -> list[str]:
    """Whole sentences: split after ``.``, ``!`` or ``?`` (and any closing quote or bracket)
    followed by white space. A colon or semicolon never ends a sentence."""
    if not isinstance(text, str):
        raise TypeError("text must be a str")
    out, start = [], 0
    for m in _SENTENCE_END.finditer(text):
        out.append(text[start:m.start() + len(m.group(0).rstrip())].strip())
        start = m.end()
    tail = text[start:].strip()
    if tail:
        out.append(tail)
    return [s for s in out if s]


def cut_piece(text: str, nominal: int, *, start_sentence: int = 1) -> dict[str, Any]:
    """The safe-length probe's item: whole sentences from ``start_sentence`` (1-based), cut at the
    sentence boundary whose length (characters, single spaces) is closest to ``nominal``; a tie
    takes the shorter piece. The actual length is recorded."""
    if not isinstance(nominal, int) or isinstance(nominal, bool) or nominal < 1:
        raise ValueError(f"nominal must be a positive int, not {nominal!r}")
    all_s = sentences(text)
    if not 1 <= start_sentence <= len(all_s):
        raise ValueError(f"start_sentence {start_sentence} is outside 1..{len(all_s)}")
    chosen = all_s[start_sentence - 1:]
    best: tuple[int, int, str] | None = None
    for k in range(1, len(chosen) + 1):
        piece = " ".join(chosen[:k])
        dist = abs(len(piece) - nominal)
        if best is None or dist < best[0]:
            best = (dist, k, piece)
    assert best is not None
    return {"nominal": nominal, "start_sentence": start_sentence, "sentences": best[1],
            "chars": len(best[2]), "text": best[2]}


def render_failures(expected: str, transcript: str) -> dict[str, Any]:
    """§17.7's failure classes for one render, from the M0 judge's alignment: skip (10+
    consecutive deleted words), hallucination (20+ substituted or inserted), catastrophic
    (WER above 0.30)."""
    return textnorm.failures(textnorm.compare(expected, transcript)).to_dict()


def safe_length(renders: Sequence[Mapping[str, Any]], *, limit: int | None = None,
                not_run: Mapping[int, str] | None = None, base: int = SAFE_BASE) -> dict[str, Any]:
    """§17.7's safe length: the longest nominal length L with failures(l) <= failures(base) for
    every measured l <= L. failures(l) counts the renders at nominal l with any failure class.

    Each render is ``{"nominal", "key", "expected", "transcript"}`` (``transcript`` None: it wasn't
    transcribed) or ``{"nominal", "key", "failed": bool}``. ``not_run`` maps lengths that weren't
    rendered to their reason (parity's 1,000 and 2,000). A length with an untranscribed render, or
    a different number of renders from ``base``, is ``not_measurable`` and ends the scan. With
    ``limit`` (parity: 350, kept from the long-form limit), ``tell_owner`` is set when that length
    fails more often than ``base``; the probe never changes the limit itself. Provisional until
    the long-form pilot confirms it."""
    by_len: dict[int, list[Mapping[str, Any]]] = {}
    for r in renders:
        nominal = r.get("nominal")
        if not isinstance(nominal, int) or isinstance(nominal, bool) or nominal < 1:
            raise ProbeError(f"render nominal length must be a positive int, not {nominal!r}")
        by_len.setdefault(nominal, []).append(r)
    skipped = dict(not_run or {})
    lengths: list[dict[str, Any]] = []
    for nominal in sorted(set(by_len) | set(skipped)):
        group = by_len.get(nominal, [])
        if nominal in skipped and not group:
            lengths.append({"nominal": nominal, "state": "not_run", "reason": skipped[nominal],
                            "renders": 0, "failures": None, "failed": []})
            continue
        failed, unmeasured = [], []
        for r in group:
            if "failed" in r:
                if r["failed"]:
                    failed.append({"key": r.get("key"), "classes": r.get("classes", [])})
                continue
            if not isinstance(r.get("transcript"), str):
                unmeasured.append(r.get("key"))
                continue
            f = render_failures(r["expected"], r["transcript"])
            if f["classes"]:
                failed.append({"key": r.get("key"), "classes": f["classes"]})
        entry = {"nominal": nominal, "renders": len(group), "failures": len(failed),
                 "failed": failed, "state": "measured", "reason": None}
        if unmeasured:
            entry.update(state="not_measurable", failures=None,
                         reason=f"not transcribed: {', '.join(map(str, unmeasured))}")
        lengths.append(entry)
    by_nominal = {e["nominal"]: e for e in lengths}
    base_entry = by_nominal.get(base)
    out: dict[str, Any] = {"base": base, "limit": limit, "lengths": lengths, "safe_length": None,
                           "provisional": True, "tell_owner": False, "message": None}
    if base_entry is None or base_entry["state"] != "measured":
        out.update(state="not_measurable", reason=f"nominal {base} wasn't measured")
        return out
    for e in lengths:   # failure counts compare only over the same number of renders
        if e["state"] == "measured" and e["renders"] != base_entry["renders"]:
            e.update(state="not_measurable", failures=None,
                     reason=f"{e['renders']} renders, but {base_entry['renders']} at {base}")
    for e in lengths:
        if e["nominal"] < base:
            continue
        if e["state"] != "measured" or e["failures"] > base_entry["failures"]:
            break
        out["safe_length"] = e["nominal"]
    lim = by_nominal.get(limit) if limit is not None else None
    if lim is not None and lim["state"] == "measured" and lim["failures"] > base_entry["failures"]:
        out["tell_owner"] = True
        out["message"] = (f"{limit} characters failed {lim['failures']} times against "
                          f"{base_entry['failures']} at {base}; the limit stays {limit} until the "
                          f"owner decides")
    out.update(state="pass", reason=None)
    return out


# =============================================================================================
# §17.7 Capability tests
# =============================================================================================

def articulation_rate(expected: str, words: Sequence[Mapping[str, Any]]) -> float | None:
    """The expected words ÷ the time from the first heard word's start to the last one's end.
    Words are the normalised expected text's (§16.6). None when nothing (or no span) was heard."""
    _check_words(words, "articulation word rows")
    heard = [w for w in words if w["word"].strip()]
    if not heard:
        return None
    span = heard[-1]["end_s"] - heard[0]["start_s"]
    if span <= 0:
        return None
    return len(textnorm.words(textnorm.normalise_expected(expected))) / span


def capability(control: str, kind: str, renders: Sequence[Mapping[str, Any]], *,
               owner_picks: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """§17.7's capability rule for one control: ``renders`` are ``{"item", "seed", "level",
    "metrics": {name: value}}`` for 5 items x 2 seeds at ``low``, ``default`` and ``high``.

    A metric shows a measurable effect when (1) the sign of high - low agrees in at least 8 of the
    10 item-and-seed pairs and (2) |median(high - low)| >= 2 x the noise (the median over items
    of |seed 1 - seed 2| at the default level) and >= the minimum effect (relative ones are
    fractions of the median at the default level). The control is ``pass`` (it may appear) when
    any of its kind's metrics does and, for a ``style`` control, (3) the owner's blind picks were
    right in at least 9 of 10 pairs (``owner_picks``: ``{"pairs": 10, "correct": n}``; missing:
    ``not_run``, waiting for the owner). ``fail``: the control stays hidden and the API refuses it.
    """
    if kind not in CAPABILITY_METRICS:
        raise ProbeError(f"control kind must be one of {sorted(CAPABILITY_METRICS)}, not {kind!r}")
    table: dict[tuple[str, Any], dict[str, Mapping[str, Any]]] = {}
    for r in renders:
        if r.get("level") not in LEVELS:
            raise ProbeError(f"render level must be one of {LEVELS}, not {r.get('level')!r}")
        slot = table.setdefault((str(r.get("item")), r.get("seed")), {})
        if r["level"] in slot:
            raise ProbeError(f"two {r['level']} renders of {r.get('item')} seed {r.get('seed')}")
        slot[r["level"]] = r.get("metrics") or {}
    out: dict[str, Any] = {"control": control, "kind": kind, "state": "not_measurable",
                           "visible": False, "reason": None, "metrics": [], "owner_picks": None}
    pairs = sorted(table)
    incomplete = [f"{i} seed {s}" for i, s in pairs if set(table[(i, s)]) != set(LEVELS)]
    items: dict[str, list[Any]] = {}
    for i, s in pairs:
        items.setdefault(i, []).append(s)
    if incomplete or len(pairs) != CAPABILITY_PAIRS or any(len(v) != 2 for v in items.values()):
        out["reason"] = (f"needs {CAPABILITY_PAIRS} item-and-seed pairs (2 seeds an item) at "
                         f"every level; got {len(pairs)}"
                         + (f", incomplete: {', '.join(incomplete)}" if incomplete else ""))
        return out
    for metric, (how, size) in CAPABILITY_METRICS[kind].items():
        vals = {p: {lv: table[p][lv].get(metric) for lv in LEVELS} for p in pairs}
        if not all(_num(v) for p in pairs for v in vals[p].values()):
            out["metrics"].append({"metric": metric, "state": "not_measurable",
                                   "reason": f"{metric} is missing from some renders"})
            continue
        diffs = [vals[p]["high"] - vals[p]["low"] for p in pairs]
        positive = sum(1 for d in diffs if d > 0)
        negative = sum(1 for d in diffs if d < 0)
        sign_ok = max(positive, negative) >= SIGN_MIN
        noise = statistics.median(abs(vals[(i, ss[0])]["default"] - vals[(i, ss[1])]["default"])
                                  for i, ss in ((i, sorted(v)) for i, v in sorted(items.items())))
        effect = statistics.median(diffs)
        default_median = statistics.median(vals[p]["default"] for p in pairs)
        min_effect = size * abs(default_median) if how == "relative" else size
        effect_ok = (_le(NOISE_FACTOR * noise, abs(effect)) and _le(min_effect, abs(effect)))
        out["metrics"].append({
            "metric": metric, "state": "pass" if sign_ok and effect_ok else "fail",
            "pairs": len(pairs), "positive": positive, "negative": negative, "sign_ok": sign_ok,
            "median_high_minus_low": effect, "noise": noise, "noise_factor": NOISE_FACTOR,
            "min_effect": min_effect, "min_effect_rule": [how, size],
            "default_median": default_median, "effect_ok": effect_ok})
    measured = [m for m in out["metrics"] if m["state"] != "not_measurable"]
    if not measured:
        out["reason"] = "no metric could be computed"
        return out
    any_effect = any(m["state"] == "pass" for m in measured)
    if not any_effect:
        out.update(state="fail", reason="no metric shows a measurable effect")
    elif kind == "style":
        if owner_picks is None:
            out.update(state="not_run", reason="waiting for the owner's blind picks")
        else:
            n_pairs, correct = owner_picks.get("pairs"), owner_picks.get("correct")
            if not (isinstance(n_pairs, int) and isinstance(correct, int)
                    and 0 <= correct <= n_pairs):
                raise ProbeError(f"owner_picks must be {{'pairs', 'correct'}} ints, not {owner_picks!r}")
            ok = n_pairs == CAPABILITY_PAIRS and correct >= STYLE_PICKS_MIN
            out["owner_picks"] = {"pairs": n_pairs, "correct": correct, "needed": STYLE_PICKS_MIN,
                                  "state": "pass" if ok else "fail"}
            out.update(state="pass" if ok else "fail",
                       reason=None if ok else "the owner's blind picks didn't confirm it")
    else:
        out.update(state="pass", reason=None)
    out["visible"] = out["state"] == "pass"
    return out


# =============================================================================================
# §16.7–§16.9 NQ placement: measurements, the paired bootstrap, the disagreement step, R1–R6
# =============================================================================================

def paired_bootstrap(errors_a: Sequence[int], errors_b: Sequence[int], ref_words: Sequence[int], *,
                     resamples: int = BOOTSTRAP_RESAMPLES, seed: int = BOOTSTRAP_SEED,
                     confidence: float = CONFIDENCE) -> dict[str, Any]:
    """The paired bootstrap of delta = pooled WER_a - pooled WER_b over items (§16.8): each
    resample draws the n items with replacement (index ``int(random() * n)`` from
    ``random.Random(seed)``) and pools both judges' errors over the same items. The interval is
    the 2.5th and 97.5th percentiles of the resampled deltas (linear interpolation), exact."""
    n = len(ref_words)
    if n == 0 or len(errors_a) != n or len(errors_b) != n:
        raise ProbeError("the paired bootstrap needs the same, non-empty items for both judges")
    if any(w <= 0 for w in ref_words):
        raise ProbeError("every bootstrap item needs reference words")
    rng = random.Random(seed)
    diff = [ea - eb for ea, eb in zip(errors_a, errors_b)]
    deltas = []
    for _ in range(resamples):
        d = w = 0
        for _ in range(n):
            i = int(rng.random() * n)
            d += diff[i]
            w += ref_words[i]
        deltas.append(Fraction(d, w))
    tail = Fraction(100 - Fraction(confidence)) / 2
    return {"delta": Fraction(sum(diff), sum(ref_words)),
            "lo": percentile(deltas, tail), "hi": percentile(deltas, 100 - tail),
            "resamples": resamples, "seed": seed, "confidence": confidence, "items": n}


def tail_missing(al: textnorm.Alignment) -> int:
    """Expected words after the last correctly heard one (all of them when none was heard)."""
    last = 0
    for c in al.chunks:
        if c.op == "equal":
            last = c.ref_end
    return len(al.ref_words) - last


def middle_deletions(al: textnorm.Alignment) -> int:
    """Deleted expected words strictly between the first and last correctly heard runs."""
    eq = [i for i, c in enumerate(al.chunks) if c.op == "equal"]
    if len(eq) < 2:
        return 0
    return sum(c.ref_end - c.ref_start for c in al.chunks[eq[0] + 1:eq[-1]] if c.op == "delete")


def long_gaps(words: Sequence[Mapping[str, Any]]) -> int:
    """Gaps between consecutive words of 2.0 s or more."""
    return sum(1 for g in gaps(words) if g >= GAP_S)


def signature(kind: str, expected: str, entry: Mapping[str, Any]) -> int | None:
    """A planted defect's signature (§17.4) in one judge's output, as a count: ``truncate_tail``
    expected words missing at the end; ``insert_gap`` gaps of 2.0 s or more; ``drop_span``
    deletions in the middle; ``repeat_span`` insertions. None when it can't be read (no word rows
    for a gap)."""
    if kind not in SIGNATURES:
        raise ProbeError(f"planted kind must be one of {SIGNATURES}, not {kind!r}")
    if kind == "insert_gap":
        words = entry.get("words")
        return long_gaps(words) if words is not None else None
    al = textnorm.compare(expected, _text(entry))
    if kind == "truncate_tail":
        return tail_missing(al)
    if kind == "drop_span":
        return middle_deletions(al)
    return al.insertions


def detected(kind: str, expected: str, clean: Mapping[str, Any],
             defect: Mapping[str, Any]) -> dict[str, Any]:
    """Whether a judge detects a planted defect: its output of the defective render shows the
    signature beyond what it shows on the clean render (§16.7)."""
    c, d = signature(kind, expected, clean), signature(kind, expected, defect)
    return {"clean": c, "defect": d, "detected": None if c is None or d is None else d > c}


def _word_keys(words: Sequence[Mapping[str, Any]]) -> list[tuple[str, float]]:
    out = []
    for w in words:
        try:
            k = textnorm.normalise(w["word"])
        except textnorm.TextNormError:
            k = w["word"].strip().lower()
        if k:
            out.append((k, float(w["start_s"])))
    return out


def start_deltas(words_a: Sequence[Mapping[str, Any]],
                 words_b: Sequence[Mapping[str, Any]]) -> list[float]:
    """|delta start| of each aligned word: the two judges' word rows, each word normalised, matched
    in order (difflib's matching blocks)."""
    ka, kb = _word_keys(words_a), _word_keys(words_b)
    sm = difflib.SequenceMatcher(a=[k for k, _ in ka], b=[k for k, _ in kb], autojunk=False)
    return [abs(ka[blk.a + i][1] - kb[blk.b + i][1])
            for blk in sm.get_matching_blocks() for i in range(blk.size)]


def _text(entry: Mapping[str, Any]) -> str:
    words = entry.get("words")
    return transcript_of(words) if words is not None else entry["text"]


def agreement(pairs: Sequence[tuple[str, Mapping[str, Any], Mapping[str, Any]]]) -> dict[str, Any]:
    """Agreement on F between two judges (§16.7): ``pairs`` are ``(key, reference judge's entry,
    other judge's entry)``. ``a`` is the pooled inter-judge WER with the first judge's transcript
    as the reference; ``differing`` lists the renders whose normalised transcripts differ; the
    median and 95th percentile of |delta start| are over the aligned words."""
    als = {key: textnorm.compare_transcripts(_text(r), _text(o)) for key, r, o in pairs}
    pooled = textnorm.pooled(als.values())
    deltas = [d for key, r, o in pairs if r.get("words") is not None and o.get("words") is not None
              for d in start_deltas(r["words"], o["words"])]
    exact = (Fraction(pooled["word_errors"], pooled["ref_words"]) if pooled["ref_words"]
             else (Fraction(0) if pooled["word_errors"] == 0 else None))
    return {"items": len(als), "a": exact, "word_errors": pooled["word_errors"],
            "ref_words": pooled["ref_words"],
            "differing": sorted(k for k, al in als.items() if not al.exact),
            "aligned_words": len(deltas),
            "delta_start_median_s": statistics.median(deltas) if deltas else None,
            "delta_start_p95_s": float(percentile(deltas, 95)) if deltas else None}


# -- the probe data ----------------------------------------------------------------------------

class _Judge:
    def __init__(self, raw: Mapping[str, Any]) -> None:
        for name in ("id", "model_key", "placement"):
            if not isinstance(raw.get(name), str) or not raw[name]:
                raise ProbeError(f"a judge needs a non-empty {name}")
        if raw["model_key"] not in MODELS:
            raise ProbeError(f"judge model_key must be one of {MODELS}, not {raw['model_key']!r}")
        if raw["placement"] not in PLACEMENTS:
            raise ProbeError(f"judge placement must be one of {PLACEMENTS}, not {raw['placement']!r}")
        self.id: str = raw["id"]
        self.model_key: str = raw["model_key"]
        self.placement: str = raw["placement"]
        self.state: str = raw.get("state") or "pass"
        self.reason: str | None = raw.get("reason")
        self.no_cuda: Mapping[str, Any] | None = raw.get("no_cuda")
        self.repeats: Sequence[Mapping[str, Any]] = raw.get("repeats") or []
        self.under_load: Mapping[str, Any] = raw.get("under_load") or {}
        self.ok = self.state in JUDGE_OK_STATES

    @property
    def name(self) -> str:
        return f"{'large-v3' if self.model_key == LARGE else 'large-v3-turbo'} {self.placement}"


class _Item:
    def __init__(self, raw: Mapping[str, Any]) -> None:
        if raw.get("set") not in SETS:
            raise ProbeError(f"item set must be one of {SETS}, not {raw.get('set')!r}")
        if not isinstance(raw.get("key"), str) or not raw["key"]:
            raise ProbeError("an item needs a non-empty key")
        self.set: str = raw["set"]
        self.key: str = raw["key"]
        self.label: str | None = raw.get("label")
        self.expected: str | None = raw.get("expected_text", raw.get("label"))
        self.label_checked: bool = raw.get("label_checked") is True
        self.duration_s: float | None = raw.get("duration_s") if _num(raw.get("duration_s")) else None
        self.source: str | None = raw.get("source")
        self.planted: Mapping[str, Any] | None = raw.get("planted")
        self.from_set: str = raw.get("from", self.set)
        trans = raw.get("transcripts") or {}
        if not isinstance(trans, Mapping):
            raise ProbeError(f"{self.key}: transcripts must map judge ids to entries")
        for jid, entry in trans.items():
            if not isinstance(entry, Mapping):
                raise ProbeError(f"{self.key}/{jid}: a transcript entry is an object")
            if entry.get("words") is not None:
                _check_words(entry["words"], f"{self.key}/{jid} word rows", self.duration_s)
            elif not isinstance(entry.get("text"), str):
                raise ProbeError(f"{self.key}/{jid}: a transcript entry needs words or text")
        self.transcripts: Mapping[str, Mapping[str, Any]] = trans
        if self.set == "H" and not isinstance(self.label, str):
            raise ProbeError(f"H item {self.key} needs its label")
        if self.set == "K":
            kind = (self.planted or {}).get("kind")
            if kind not in SIGNATURES or not isinstance(self.source, str):
                raise ProbeError(f"K item {self.key} needs planted.kind in {SIGNATURES} and a source")

    def entry(self, judge: _Judge | None) -> Mapping[str, Any] | None:
        return None if judge is None else self.transcripts.get(judge.id)


class _Probe:
    def __init__(self, data: Mapping[str, Any]) -> None:
        if not isinstance(data, Mapping):
            raise ProbeError("probe data is a JSON object")
        if data.get("schema", SCHEMA) != SCHEMA:
            raise ProbeError(f"probe data schema must be {SCHEMA}, not {data.get('schema')!r}")
        self.judges: dict[tuple[str, str], _Judge] = {}
        ids = set()
        for raw in data.get("judges") or []:
            j = _Judge(raw)
            if (j.model_key, j.placement) in self.judges or j.id in ids:
                raise ProbeError(f"two judges for {j.name} (or a repeated id {j.id})")
            self.judges[(j.model_key, j.placement)] = j
            ids.add(j.id)
        self.items: dict[str, _Item] = {}
        for raw in data.get("items") or []:
            it = _Item(raw)
            if it.key in self.items:
                raise ProbeError(f"item key {it.key!r} appears twice")
            self.items[it.key] = it
        for it in self.by_set("K"):
            src = self.items.get(it.source or "")
            if src is None or src.set != "F":
                raise ProbeError(f"K item {it.key}'s source {it.source!r} isn't an F item")
            if it.expected is None:
                it.expected = src.expected
        for it in self.by_set("F"):
            if not isinstance(it.expected, str):
                raise ProbeError(f"F item {it.key} needs its expected_text")
        tts = data.get("tts") or {}
        self.rtf_a = [x for x in tts.get("rtf_a") or [] if _num(x)]
        self.rtf_b = [x for x in tts.get("rtf_b") or [] if _num(x)]
        self.window_id = data.get("window_id")

    def judge(self, model: str, placement: str) -> _Judge | None:
        return self.judges.get((model, placement))

    def by_set(self, name: str) -> list[_Item]:
        return [it for it in self.items.values() if it.set == name]


def _h_alignments(h_items: Sequence[_Item], judge: _Judge | None) -> dict[str, textnorm.Alignment]:
    out = {}
    for it in h_items:
        entry = it.entry(judge) if judge is not None and judge.ok else None
        if entry is not None:
            out[it.key] = textnorm.compare(it.label, _text(entry))
    return out


def _h_figures(h_items: Sequence[_Item], judge: _Judge | None) -> dict[str, Any]:
    als = _h_alignments(h_items, judge)
    if not als:
        return {"state": "not_run", "items": 0, "wer": None, "cer": None}
    p = textnorm.pooled(als.values())
    return {"state": "measured", "items": p["items"], "wer": p["wer"], "cer": p["cer"],
            "word_errors": p["word_errors"], "ref_words": p["ref_words"],
            "char_errors": p["char_errors"], "ref_chars": p["ref_chars"],
            "per_item": {k: {"wer": a.wer, "cer": a.cer} for k, a in sorted(als.items())}}


def _k_results(probe: _Probe, judge: _Judge | None) -> dict[str, dict[str, Any]]:
    out = {}
    if judge is None or not judge.ok:
        return out
    for it in probe.by_set("K"):
        defect, clean = it.entry(judge), probe.items[it.source].entry(judge)
        if defect is None or clean is None:
            continue
        res = detected(it.planted["kind"], it.expected, clean, defect)
        if res["detected"] is not None:
            out[it.key] = {"kind": it.planted["kind"], **res}
    return out


def _rtf(times: Mapping[str, Any], probe: _Probe) -> dict[str, Any]:
    vals = []
    for key, secs in sorted(times.items()):
        it = probe.items.get(key)
        if it is not None and it.set == "F" and _num(secs) and it.duration_s:
            vals.append(secs / it.duration_s)
    if not vals:
        return {"state": "not_run", "median": None, "items": 0}
    return {"state": "measured", "median": statistics.median(vals), "items": len(vals)}


def _judge_rtf(probe: _Probe, judge: _Judge | None) -> dict[str, Any]:
    if judge is None or not judge.ok:
        return {"state": "not_run", "median": None, "items": 0}
    times = {it.key: it.transcripts[judge.id].get("transcribe_s") for it in probe.by_set("F")
             if judge.id in it.transcripts}
    return _rtf(times, probe)


def _stability(judge: _Judge) -> dict[str, Any]:
    if not judge.repeats:
        return {"state": "not_run", "files": 0, "identical": 0, "differing": []}
    differing = []
    for r in judge.repeats:
        first, second = r.get("first"), r.get("second")
        _check_words(first, f"{judge.name} repeat {r.get('key')}")
        _check_words(second, f"{judge.name} repeat {r.get('key')}")
        rows = [[(w["word"], w["start_s"], w["end_s"]) for w in ws] for ws in (first, second)]
        if rows[0] != rows[1]:
            differing.append(r.get("key"))
    n = len(judge.repeats)
    return {"state": "pass" if not differing else "fail", "files": n,
            "identical": n - len(differing), "differing": differing}


def _no_cuda(judge: _Judge) -> dict[str, Any]:
    if judge.placement != "cpu_int8":
        return {"state": "not_run", "reason": "only the CPU judge is checked"}
    nc = judge.no_cuda
    if not isinstance(nc, Mapping) or not all(isinstance(nc.get(k), bool)
                                              for k in ("libcuda_mapped", "dxg_opened")):
        return {"state": "not_run", "reason": "not recorded"}
    ok = not nc["libcuda_mapped"] and not nc["dxg_opened"]
    return {"state": "pass" if ok else "fail", "libcuda_mapped": nc["libcuda_mapped"],
            "dxg_opened": nc["dxg_opened"]}


def _shared_h(h_items: Sequence[_Item], a: _Judge | None,
              b: _Judge | None) -> tuple[list[str], dict, dict]:
    als_a, als_b = _h_alignments(h_items, a), _h_alignments(h_items, b)
    keys = sorted(k for k in set(als_a) & set(als_b) if als_a[k].ref_words)
    return keys, als_a, als_b


def _paired(h_items: Sequence[_Item], a: _Judge, b: _Judge) -> dict[str, Any] | None:
    """Pooled WERs of judges a and b over the H items both transcribed, with the paired bootstrap
    of WER_a - WER_b. None when no item is shared."""
    keys, als_a, als_b = _shared_h(h_items, a, b)
    if not keys:
        return None
    ea = [als_a[k].word_errors for k in keys]
    eb = [als_b[k].word_errors for k in keys]
    refs = [len(als_a[k].ref_words) for k in keys]
    boot = paired_bootstrap(ea, eb, refs)
    n = sum(refs)
    return {"items": keys, "ref_words": n, "wer_a": Fraction(sum(ea), n),
            "wer_b": Fraction(sum(eb), n), "delta": boot["delta"], "lo": boot["lo"],
            "hi": boot["hi"], "resamples": boot["resamples"], "seed": boot["seed"]}


def _k_common(ka: Mapping[str, Any], kb: Mapping[str, Any]) -> dict[str, Any]:
    keys = sorted(set(ka) & set(kb))
    da = {k for k in keys if ka[k]["detected"]}
    db = {k for k in keys if kb[k]["detected"]}
    return {"items": len(keys), "det_a": len(da), "det_b": len(db),
            "only_a": sorted(da - db), "only_b": sorted(db - da)}


def _f_pairs(probe: _Probe, a: _Judge | None, b: _Judge | None) -> list[tuple[str, Any, Any]]:
    if a is None or b is None or not a.ok or not b.ok:
        return []
    return [(it.key, it.transcripts[a.id], it.transcripts[b.id]) for it in probe.by_set("F")
            if a.id in it.transcripts and b.id in it.transcripts]


def _agreement_json(ag: Mapping[str, Any]) -> dict[str, Any]:
    return {**ag, "a": _f(ag["a"])}


def _unmeasured(probe: _Probe, judge: _Judge | None, placement: str, h_kit: Sequence[_Item],
                k_res: Mapping[str, Any]) -> list[str]:
    """Why a placement (large-v3 there) couldn't be measured, for R1; empty when it could."""
    what = f"large-v3 {placement}"
    if judge is None:
        return [f"{what} wasn't run"]
    if not judge.ok:
        return [f"{what} is {judge.state}" + (f": {judge.reason}" if judge.reason else "")]
    out = []
    if not h_kit:
        out.append("the human-read set (H) wasn't recorded")
    elif not _h_alignments(h_kit, judge):
        out.append(f"{what} transcribed no human-read (H) item")
    if not probe.by_set("K"):
        out.append("the known-bad set (K) wasn't made")
    elif not k_res:
        out.append(f"{what} has no known-bad (K) item to compare with its clean render")
    if placement == "cpu_int8":
        if _rtf(judge.under_load, probe)["state"] != "measured":
            out.append("rtf_cpu during generation (golden_b) wasn't measured")
        if not probe.rtf_b:
            out.append("the parity engine's RTF in run B (rtf_tts) wasn't measured")
    return out


def _labels(owner_labels: Mapping[str, Any] | None) -> dict[str, str]:
    out = {}
    for key, value in (owner_labels or {}).items():
        text = value.get("text") if isinstance(value, Mapping) else value
        if not isinstance(text, str):
            raise ProbeError(f"owner label for {key!r} must be a string or {{'text': ...}}")
        out[str(key)] = text
    return out


def _turbo(probe: _Probe, placement: str, h_items: Sequence[_Item]) -> dict[str, Any]:
    """§16.9 at the decided placement: turbo becomes the judge only if, against large-v3 there,
    WER_turbo <= WER_large on H with the 95% interval's upper bound for WER_turbo - WER_large at
    most 0.003; it detects every defect large-v3 detects on K; and their inter-judge WER on F
    (large-v3 as the reference) is at most 0.01."""
    large, turbo = probe.judge(LARGE, placement), probe.judge(TURBO, placement)
    out: dict[str, Any] = {"placement": placement, "adopted": False, "checks": {}}
    if turbo is None or not turbo.ok:
        why = "wasn't run" if turbo is None else f"is {turbo.state}"
        out.update(state="not_run", reason=f"large-v3-turbo {placement} {why}; large-v3 stays")
        return out
    paired = _paired(h_items, turbo, large)
    kl, kt = _k_results(probe, large), _k_results(probe, turbo)
    k = _k_common(kt, kl)
    f_pairs = _f_pairs(probe, large, turbo)
    missing = [name for name, ok in (("H", paired), ("K", k["items"]), ("F", f_pairs)) if not ok]
    if missing:
        out.update(state="not_measurable",
                   reason=f"no shared {'/'.join(missing)} items with large-v3; large-v3 stays")
        return out
    ag = agreement(f_pairs)
    checks = {
        "h_wer": {"ok": paired["wer_a"] <= paired["wer_b"], "wer_turbo": _f(paired["wer_a"]),
                  "wer_large": _f(paired["wer_b"]), "items": len(paired["items"])},
        "h_interval": {"ok": paired["hi"] <= TURBO_CI_UPPER, "delta": _f(paired["delta"]),
                       "ci95": [_f(paired["lo"]), _f(paired["hi"])],
                       "max_upper": _f(TURBO_CI_UPPER)},
        "k_detects_all": {"ok": not k["only_b"], "missed": k["only_b"], "items": k["items"]},
        "f_agreement": {"ok": ag["a"] is not None and ag["a"] <= TURBO_F_WER, "wer": _f(ag["a"]),
                        "max": _f(TURBO_F_WER), "items": ag["items"]},
    }
    adopted = all(c["ok"] for c in checks.values())
    out.update(checks=checks, adopted=adopted, state="pass" if adopted else "fail",
               reason=("large-v3-turbo is as accurate as large-v3 and becomes the judge" if adopted
                       else "large-v3-turbo didn't prove as accurate; large-v3 stays, and M1c "
                            "measures turbo again"),
               judge_id=turbo.id)
    return out


def nq_decision(data: Mapping[str, Any], owner_labels: Mapping[str, Any] | None = None
                ) -> dict[str, Any]:
    """The NQ placement decision (§16.7–§16.9) from a window's probe data.

    ``data`` (schema 1)::

        {"schema": 1, "window_id": "20261210-w1",
         "judges": [{"id": "j_…", "model_key": "faster-whisper-large-v3" | "…-turbo",
                     "placement": "cpu_int8" | "gpu_fp16",
                     "state": "pass" | "not_run" | "not_measurable" | "fail", "reason": …,
                     "no_cuda": {"libcuda_mapped": false, "dxg_opened": false},   # CPU judges
                     "repeats": [{"key", "first": [word rows], "second": [word rows]}],
                     "under_load": {"<F key>": seconds}}],   # large-v3 cpu_int8 during golden_b
         "items": [{"set": "H", "key": "g05", "label": "…", "label_checked": true,
                    "duration_s": …, "transcripts": {"<judge id>": {"words": [...] | "text": "…",
                                                                    "transcribe_s": …}}},
                   {"set": "F", "key": "g05-s1", "expected_text": "…", "duration_s": …, …},
                   {"set": "K", "key": "g05-s1.truncate_tail", "source": "g05-s1",
                    "planted": {"kind": "truncate_tail", "at_s": …, "len_s": …}, …}],
         "tts": {"rtf_a": [per-render RTF, run A], "rtf_b": [the same, run B]}}

    ``owner_labels`` maps F keys to what the owner heard (the disagreement step).

    Order: R1 first (either placement couldn't be measured: the judge didn't run, or H, K, or
    for the CPU the RTF during generation and rtf_tts, are missing; the shared H, K and F items
    too). Then the owner's steps: H items where both large-v3 judges agree with each other but not
    with the label need ``label_checked``; if A (the pooled inter-judge WER on F, the CPU judge as
    the reference) is above 0.02, every F render the judges hear differently needs the owner's
    label. Anything missing gives ``waiting_for_owner`` and no placement. Then the labelled renders
    join H, R2–R6 are applied once, and §16.9's turbo rule runs at the decided placement.
    """
    probe = _Probe(data)
    labels = _labels(owner_labels)
    cpu, gpu = probe.judge(LARGE, "cpu_int8"), probe.judge(LARGE, "gpu_fp16")
    h_kit = probe.by_set("H")
    k_cpu, k_gpu = _k_results(probe, cpu), _k_results(probe, gpu)
    f_pairs = _f_pairs(probe, cpu, gpu)
    ag = agreement(f_pairs) if f_pairs else None

    unmeasured = {"cpu_int8": _unmeasured(probe, cpu, "cpu_int8", h_kit, k_cpu),
                  "gpu_fp16": _unmeasured(probe, gpu, "gpu_fp16", h_kit, k_gpu)}
    joint = []
    if not any(unmeasured.values()):
        if not _shared_h(h_kit, cpu, gpu)[0]:
            joint.append("no human-read (H) item was transcribed by both judges")
        if not _k_common(k_cpu, k_gpu)["items"]:
            joint.append("no known-bad (K) item was compared by both judges")
        if ag is None:
            joint.append("no fixed render (F) was transcribed by both judges")
        elif ag["a"] is None:
            joint.append("the agreement on F couldn't be computed")

    throughput = {"rtf_cpu": _judge_rtf(probe, cpu), "rtf_gpu": _judge_rtf(probe, gpu),
                  "rtf_cpu_under_load": (_rtf(cpu.under_load, probe) if cpu is not None and cpu.ok
                                         else {"state": "not_run", "median": None, "items": 0}),
                  "rtf_tts_a": statistics.median(probe.rtf_a) if probe.rtf_a else None,
                  "rtf_tts_b": statistics.median(probe.rtf_b) if probe.rtf_b else None}
    slowdown = (throughput["rtf_tts_b"] / throughput["rtf_tts_a"]
                if throughput["rtf_tts_a"] and throughput["rtf_tts_b"] is not None else None)
    throughput["slowdown"] = slowdown
    notes = []
    if slowdown is not None and slowdown > SLOWDOWN_NOTE:
        notes.append(f"parity generation slowed by {100 * (slowdown - 1):.0f}% while CPU NQ ran "
                     f"(above 15%): M1's scheduler should take it into account")
    if cpu is not None and _no_cuda(cpu)["state"] == "fail":
        notes.append("the CPU judge mapped libcuda.so or opened /dev/dxg: the CPU placement "
                     "isn't GPU-free (fault test 8's real-world counterpart)")

    thresholds = {"material_delta_wer": _f(MATERIAL_DWER), "r5_wer_margin": _f(R5_WER_MARGIN),
                  "disagreement_a": _f(DISAGREEMENT_A), "turbo_ci_upper": _f(TURBO_CI_UPPER),
                  "turbo_f_wer": _f(TURBO_F_WER), "bootstrap_resamples": BOOTSTRAP_RESAMPLES,
                  "bootstrap_seed": BOOTSTRAP_SEED, "confidence": CONFIDENCE,
                  "slowdown_note": SLOWDOWN_NOTE}
    out: dict[str, Any] = {"schema": SCHEMA, "kind": "nq_probe", "window_id": probe.window_id,
                           "state": None, "rule": None, "placement": None, "provisional": False,
                           "later_pass": False, "judge": None, "reason": None,
                           "thresholds": thresholds, "unmeasured": {**unmeasured, "joint": joint},
                           "label_check": None, "disagreement": None, "conditions": None,
                           "turbo": None, "notes": notes}

    def measurements(h_items: Sequence[_Item], paired: Mapping[str, Any] | None) -> dict[str, Any]:
        judges = {}
        for j in probe.judges.values():
            judges[j.id] = {"model_key": j.model_key, "placement": j.placement,
                            "state": j.state, "reason": j.reason, "h": _h_figures(h_items, j),
                            "k": _k_json(_k_results(probe, j)), "rtf": _judge_rtf(probe, j),
                            "stability": _stability(j), "no_cuda": _no_cuda(j)}
        return {"judges": judges, "throughput": throughput,
                "agreement": _agreement_json(ag) if ag else None,
                "paired": None if paired is None else {
                    "items": paired["items"], "ref_words": paired["ref_words"],
                    "wer_cpu": _f(paired["wer_a"]), "wer_gpu": _f(paired["wer_b"]),
                    "delta_wer": _f(paired["delta"]),
                    "ci95": [_f(paired["lo"]), _f(paired["hi"])],
                    "resamples": paired["resamples"], "seed": paired["seed"]}}

    disagreement: dict[str, Any] = {"threshold": _f(DISAGREEMENT_A),
                                    "a": _f(ag["a"]) if ag else None,
                                    "triggered": bool(ag and ag["a"] is not None
                                                      and ag["a"] > DISAGREEMENT_A),
                                    "renders": ag["differing"] if ag else [],
                                    "labelled": [], "missing": []}
    if disagreement["triggered"]:
        disagreement["labelled"] = [k for k in ag["differing"] if k in labels]
        disagreement["missing"] = [k for k in ag["differing"] if k not in labels]
    out["disagreement"] = disagreement

    # -- R1 ---------------------------------------------------------------------------------
    r1 = [f"{p}: {r}" for p, rs in unmeasured.items() for r in rs] + joint
    if r1:
        disagreement["state"] = "not_applied"   # R1 comes first: A and the renders are for information
        out.update(state="not_run", rule="R1", placement="cpu_int8", provisional=True,
                   reason="a placement couldn't be measured (" + "; ".join(r1) + "): NQ stays "
                          "cpu_int8 provisionally, the probe is recorded as not run, and M1c "
                          "re-decides",
                   judge=_judge_ref(cpu, "cpu_int8"),
                   measurements=measurements(h_kit, None),
                   turbo={"state": "not_run", "adopted": False,
                          "reason": "the probe wasn't run (R1); large-v3 stays"})
        return out

    # -- the owner's steps: the H label check and the disagreement step ------------------------
    checks = []
    for it in h_kit:
        ec, eg = it.entry(cpu), it.entry(gpu)
        if ec is None or eg is None:
            continue
        judges_agree = textnorm.compare_transcripts(_text(ec), _text(eg)).exact
        if judges_agree and not textnorm.compare(it.label, _text(ec)).exact:
            checks.append({"key": it.key, "heard": _text(ec), "label": it.label,
                           "checked": it.label_checked})
    out["label_check"] = {"items": checks,
                          "pending": [c["key"] for c in checks if not c["checked"]]}
    pending_labels = out["label_check"]["pending"]
    if pending_labels or disagreement["missing"]:
        disagreement["state"] = ("waiting_for_owner" if disagreement["missing"] else
                                 "labelled" if disagreement["triggered"] else "not_triggered")
        waits = []
        if pending_labels:
            waits.append(f"the owner's label check of {len(pending_labels)} H item(s)")
        if disagreement["missing"]:
            waits.append(f"the owner's labels for {len(disagreement['missing'])} F render(s) "
                         f"the judges hear differently (A = {float(ag['a']):.4f} > 0.02)")
        out.update(state="waiting_for_owner", rule=None, placement=None,
                   reason="waiting for " + " and ".join(waits) + "; the rule is applied once, "
                          "when they're in",
                   measurements=measurements(h_kit, None),
                   turbo={"state": "not_run", "adopted": False,
                          "reason": "waiting for the owner"})
        return out

    h_items = list(h_kit)
    if disagreement["triggered"]:
        for key in disagreement["labelled"]:
            f_item = probe.items[key]
            h_items.append(_Item({"set": "H", "key": key, "label": labels[key], "from": "F",
                                  "duration_s": f_item.duration_s,
                                  "transcripts": f_item.transcripts}))
        disagreement["state"] = "applied"
    else:
        disagreement["state"] = "not_triggered"
    disagreement["h_items"] = len(h_items)

    # -- R2–R6, once -----------------------------------------------------------------------
    paired = _paired(h_items, cpu, gpu)
    assert paired is not None   # the kit's shared items are still there
    k = _k_common(k_cpu, k_gpu)
    wer_cpu, wer_gpu, delta = paired["wer_a"], paired["wer_b"], paired["delta"]
    det_cpu, det_gpu = k["det_a"], k["det_b"]
    rtf_load = throughput["rtf_cpu_under_load"]["median"]
    rtf_tts = throughput["rtf_tts_b"]
    cond = {
        "gpu_better_wer": delta >= MATERIAL_DWER and paired["lo"] > 0,
        "gpu_better_det": det_gpu >= det_cpu + 1 and not k["only_a"],
        "cpu_better_wer": delta <= -MATERIAL_DWER and paired["hi"] < 0,
        "cpu_better_det": det_cpu >= det_gpu + 1 and not k["only_b"],
        "cpu_keeps_up": rtf_load <= rtf_tts,
        "gpu_costs_no_accuracy": wer_gpu <= wer_cpu + R5_WER_MARGIN and det_gpu >= det_cpu,
    }
    out["conditions"] = {**cond, "wer_cpu": _f(wer_cpu), "wer_gpu": _f(wer_gpu),
                         "delta_wer": _f(delta), "ci95": [_f(paired["lo"]), _f(paired["hi"])],
                         "det_cpu": det_cpu, "det_gpu": det_gpu, "k_items": k["items"],
                         "cpu_only": k["only_a"], "gpu_only": k["only_b"],
                         "rtf_cpu_under_load": rtf_load, "rtf_tts": rtf_tts}
    if cond["gpu_better_wer"] or cond["gpu_better_det"]:
        rule, placement = "R2", "gpu_fp16"
        reason = "the GPU judge is materially more accurate"
    elif cond["cpu_better_wer"] or cond["cpu_better_det"]:
        rule, placement = "R3", "cpu_int8"
        reason = "the CPU judge is materially more accurate"
    elif cond["cpu_keeps_up"]:
        rule, placement = "R4", "cpu_int8"
        reason = "neither judge is materially more accurate, and the CPU keeps up during generation"
    elif cond["gpu_costs_no_accuracy"]:
        rule, placement = "R5", "gpu_fp16"
        reason = ("neither judge is materially more accurate, the CPU can't keep up, and the GPU "
                  "costs no accuracy")
    else:
        rule, placement = "R6", "cpu_int8"
        reason = ("neither judge is materially more accurate, the CPU can't keep up, and the GPU "
                  "would cost accuracy: NQ runs on the CPU as a later pass")
    out.update(state="decided", rule=rule, placement=placement, later_pass=rule == "R6",
               reason=reason, measurements=measurements(h_items, paired))
    turbo = _turbo(probe, placement, h_items)
    out["turbo"] = turbo
    chosen = probe.judge(TURBO if turbo["adopted"] else LARGE, placement)
    out["judge"] = _judge_ref(chosen, placement)
    return out


def _judge_ref(judge: _Judge | None, placement: str) -> dict[str, Any]:
    return {"model_key": judge.model_key if judge else LARGE, "placement": placement,
            "judge_id": judge.id if judge else None}


def _k_json(res: Mapping[str, Mapping[str, Any]]) -> dict[str, Any]:
    if not res:
        return {"state": "not_run", "items": 0, "det": None, "detected": []}
    found = sorted(k for k, r in res.items() if r["detected"])
    return {"state": "measured", "items": len(res), "det": len(found), "detected": found,
            "per_item": {k: dict(v) for k, v in sorted(res.items())}}
