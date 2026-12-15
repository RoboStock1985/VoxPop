"""T0 tests of the probe rules (SPEC §15.10, §16.7–§16.9, §17.7) and ``tools/nq_probe.py decide``.

Synthetic data only: no model, audio, GPU or lease (§0 rule 14). Every rule has a case for each
outcome, including R1–R6 and the disagreement step (§16.12). The tools are loaded by path
(M0-PLAN D9).
"""
from __future__ import annotations

import copy
import itertools
import json
import random
import subprocess
import sys
from fractions import Fraction
from pathlib import Path
from typing import Any

import pytest

from tests.helpers.tools import TOOLS_DIR, load_tool

pr = load_tool("probe_rules")
nqp = load_tool("nq_probe")

ENGINE_DIR = Path(__file__).resolve().parents[1]

P01 = ("The library at the end of Station Road had been closed for nearly a year when Eleanor "
       "finally found the courage to ask for the key. The council clerk, a tall man with ink on "
       "his cuffs, handed it over without a word, as though he had been expecting her. Inside, "
       "the air smelt of dust and old paper, and the afternoon light fell in long bars across the "
       "reading tables. Someone had left a cup on the counter, its tea long since dried to a "
       "brown ring. Eleanor walked slowly between the shelves, reading the familiar titles under "
       "her breath: atlases, cookery books, a row of faded detective stories that her father had "
       "borrowed every summer. She stopped at the local history section and pulled out a thin "
       "blue volume she had not seen since she was a girl. On the flyleaf, in pencil, was her own "
       "name, written in the careful, looping hand of a nine-year-old. Beneath it, in different "
       "ink, someone had added a single line: Come back when you are ready. Outside, a bus "
       "rumbled past, and the windows rattled in their frames. She sat down at the nearest table, "
       "opened the book, and began to read.")

VOCAB = ("apple river stone cloud green table window garden silver candle forest bridge market "
         "pocket letter basket button carpet copper dinner engine feather ginger hammer island "
         "jacket kitten ladder magnet napkin orange pepper quilt rabbit saddle tunnel velvet "
         "wagon yellow anchor").split()


def rows(words: list[str], *, start: float = 0.2, step: float = 0.4, gap_after: int | None = None,
         gap: float = 3.0, shift: float = 0.0) -> list[dict[str, Any]]:
    """§8 word rows: each word 0.3 s long, one every 0.4 s, leading spaces as Whisper gives them."""
    out, t = [], start + shift
    for i, w in enumerate(words):
        out.append({"word": " " + w, "start_s": round(t, 6), "end_s": round(t + 0.3, 6),
                    "probability": 0.9})
        t += step
        if gap_after is not None and i == gap_after:
            t += gap
    return out


def words_of(i: int, n: int) -> list[str]:
    return [VOCAB[(i * 7 + k) % len(VOCAB)] for k in range(n)]


def said(words: list[str], errors: int) -> list[str]:
    """The words with the first ``errors`` misheard: exactly that many substitutions."""
    return ["zebra"] * errors + words[errors:]


# =============================================================================================
# Shared helpers
# =============================================================================================

def test_percentile_is_linear_between_closest_ranks() -> None:
    xs = [i / 100 for i in range(30)]                       # 0.00 .. 0.29
    assert pr.percentile(xs, 90) == pytest.approx(0.261)    # 0.9 x 29 = 26.1
    assert pr.percentile([Fraction(1), Fraction(2)], 50) == Fraction(3, 2)
    assert pr.percentile([5], 97.5) == 5
    assert pr.percentile([3, 1, 2], 0) == 1 and pr.percentile([3, 1, 2], 100) == 3
    with pytest.raises(ValueError):
        pr.percentile([], 50)


def test_transcript_and_gaps_follow_gate_v0() -> None:
    w = rows(["the", "kettle", "boiled"], gap_after=0)
    w.insert(1, {"word": " ", "start_s": 0.5, "end_s": 0.5, "probability": 0.5})
    assert pr.transcript_of(w) == "the kettle boiled"
    assert pr.gaps(w) == [3.1, 0.1]
    assert pr.max_gap(w) == 3.1 and pr.long_gaps(w) == 1
    assert pr.max_gap(rows(["one"])) is None


# =============================================================================================
# §15.10 The golden set
# =============================================================================================

def golden_runs() -> tuple[dict, dict]:
    a, b = {}, {}
    cells = itertools.product([f"g{i:02d}" for i in range(1, 11)], (1, 2, 3))
    for idx, (item, seed) in enumerate(cells):
        key = pr.cell_key(item, seed)
        dur = 30.0 if idx % 2 else 5.0
        a[key] = {"duration_s": dur, "wer": 0.0, "cer": 0.01, "max_gap_s": 0.5,
                  "words_heard": 10, "hit_token_cap": False, "finite": True}
        b[key] = {**a[key], "duration_s": dur + idx * 0.01, "cer": 0.06}
    return a, b


def test_golden_cells_take_their_seeds_from_the_schedule() -> None:
    from voxpop_engine import seeds
    cells = pr.golden_cells(["g01", "g10"])
    assert [c["key"] for c in cells] == ["g01-s1", "g01-s2", "g01-s3", "g10-s1", "g10-s2",
                                         "g10-s3"]
    assert cells[4] == {"key": "g10-s2", "item": "g10", "attempt": 2,
                        "seed": seeds.schedule_seed(0, "golden/g10", 2, 0, 2 ** 32 - 1)}
    assert len({c["seed"] for c in cells}) == 6
    assert pr.smoke_seed() == seeds.schedule_seed(0, "smoke", 1)


def test_cell_metrics_from_word_rows() -> None:
    w = rows("the kettle had boiled twice before anyone noticed".split(), gap_after=3, gap=2.0)
    m = pr.cell_metrics("The kettle had boiled twice before anyone noticed.", w,
                        duration_s=8.0, speech_tokens=120)
    assert m["wer"] == 0.0 and m["cer"] == 0.0 and m["words_heard"] == 8
    assert m["max_gap_s"] == 2.1 and m["hit_token_cap"] is False and m["finite"] is True
    assert m["speech_tokens"] == 120 and m["duration_s"] == 8.0
    with pytest.raises(pr.ProbeError):
        pr.cell_metrics("x", [{"word": " x", "start_s": 2.0, "end_s": 1.0, "probability": 1}],
                        duration_s=3.0)


def test_tolerances_take_the_floor_or_three_times_the_p90_spread() -> None:
    a, b = golden_runs()
    tol = pr.golden_tolerances(a, b)
    assert tol["cells"] == 30 and tol["unpaired"] == []
    dur = tol["duration_s"]
    assert dur["p90_spread"] == pytest.approx(0.261)
    assert dur["spread_tolerance"] == pytest.approx(0.783)
    # the floor is per cell: 3% of a 30 s baseline (0.9 s) beats the spread; 5 s cells take it
    assert dur["per_cell"]["g01-s1"] == pytest.approx(0.783)
    assert dur["per_cell"]["g01-s2"] == pytest.approx(0.9)
    assert pr.duration_tolerance({"spread_tolerance": 0.0}, 2.0) == 0.10
    assert tol["wer"] == {"state": "measured", "pairs": 30, "p90_spread": 0.0,
                          "spread_tolerance": 0.0, "floor": 0.02, "tolerance": 0.02}
    assert tol["cer"]["tolerance"] == pytest.approx(0.15) and tol["cer"]["floor"] == 0.01
    assert tol["speaker_sim"]["state"] == "not_run"


def test_tolerances_for_speaker_similarity_once_measured() -> None:
    a, b = golden_runs()
    for i, key in enumerate(sorted(a)):
        a[key]["speaker_sim"], b[key]["speaker_sim"] = 0.8, 0.8 + i * 0.001
    tol = pr.golden_tolerances(a, b)["speaker_sim"]
    assert tol["state"] == "measured" and tol["tolerance"] == pytest.approx(3 * 0.0261)
    a2, b2 = golden_runs()
    for key in a2:
        a2[key]["speaker_sim"] = b2[key]["speaker_sim"] = 0.8
    assert pr.golden_tolerances(a2, b2)["speaker_sim"]["tolerance"] == 0.02   # the floor


def regression(new_edit=None, *, speaker=False, verdicts=None):
    a, b = golden_runs()
    if speaker:
        for key in a:
            a[key]["speaker_sim"] = b[key]["speaker_sim"] = 0.8
    tol = pr.golden_tolerances(a, b)
    new = copy.deepcopy(a)
    if verdicts:
        for key in a:
            a[key]["verdict"] = new[key]["verdict"] = "pass"
    if new_edit:
        new_edit(a, new)
    res = pr.golden_regression(a, tol, new)
    return res, {c["n"]: c for c in res["conditions"]}


def test_regression_passes_on_the_same_metrics() -> None:
    res, cond = regression()
    assert res["state"] == "pass" and res["passed"] is True and res["cells"] == 30
    assert [cond[n]["state"] for n in (1, 2, 3, 4, 5)] == ["pass", "pass", "pass", "not_run",
                                                           "not_run"]
    assert cond[2]["within"] == 30 and cond[2]["needed"] == 27


@pytest.mark.parametrize("field,value,base_value,ok", [
    ("finite", False, None, False),
    ("duration_s", 0.0, None, False),
    ("words_heard", 0, None, False),
    ("max_gap_s", 2.0, 0.5, False),      # a new 2 s gap
    ("max_gap_s", 2.4, 2.0, True),       # the baseline's was 2.0 s or more
    ("max_gap_s", 1.99, 0.5, True),
    ("hit_token_cap", True, False, False),
    ("hit_token_cap", True, True, True),  # the baseline hit it too
])
def test_regression_condition_1(field: str, value: Any, base_value: Any, ok: bool) -> None:
    def edit(base, new):
        new["g03-s2"][field] = value
        if base_value is not None:
            base["g03-s2"][field] = base_value
    _, cond = regression(edit)
    assert cond[1]["state"] == ("pass" if ok else "fail")
    assert ("g03-s2" in cond[1]["cells"]) is (not ok)


def test_regression_condition_1_a_missing_cell() -> None:
    res, cond = regression(lambda base, new: new.pop("g10-s3"))
    assert cond[1]["cells"] == {"g10-s3": ["not rendered"]} and res["state"] == "fail"


@pytest.mark.parametrize("off,state", [(3, "pass"), (4, "fail")])
def test_regression_condition_2_needs_27_of_30(off: int, state: str) -> None:
    def edit(base, new):
        for key in sorted(new)[:off]:
            new[key]["wer"] = 0.03          # outside the 0.02 tolerance
    res, cond = regression(edit)
    assert cond[2]["state"] == state and cond[2]["within"] == 30 - off
    assert res["state"] == state


def test_regression_condition_2_counts_a_cell_out_on_any_metric() -> None:
    def edit(base, new):
        new["g01-s1"]["duration_s"] += 0.79        # tolerance 0.783 at 5 s
        new["g01-s2"]["duration_s"] += 0.89        # 0.9 at 30 s: within
        new["g02-s1"]["cer"] = 0.17                # tolerance 0.15
        new["g02-s2"]["wer"] = 0.02                # exactly the tolerance: within
    _, cond = regression(edit)
    assert cond[2]["outside"] == {"g01-s1": ["duration_s"], "g02-s1": ["cer"]}
    assert cond[2]["state"] == "pass"


@pytest.mark.parametrize("scale,state", [(1.05, "pass"), (1.06, "fail"), (0.95, "pass"),
                                         (0.94, "fail")])
def test_regression_condition_3_median_duration_ratio(scale: float, state: str) -> None:
    def edit(base, new):
        for key in new:
            new[key]["duration_s"] = base[key]["duration_s"] * scale
    _, cond = regression(edit)
    assert cond[3]["state"] == state and cond[3]["median_ratio"] == pytest.approx(scale)


@pytest.mark.parametrize("off,state", [(3, "pass"), (4, "fail")])
def test_regression_condition_4_speaker_similarity(off: int, state: str) -> None:
    def edit(base, new):
        for key in sorted(new)[:off]:
            new[key]["speaker_sim"] = 0.7
    res, cond = regression(edit, speaker=True)
    assert cond[4]["state"] == state and cond[4]["within"] == 30 - off
    assert res["state"] == state


@pytest.mark.parametrize("changes,new_verdict,state", [
    (3, "listen", "pass"), (4, "listen", "fail"), (1, "retry", "fail")])
def test_regression_condition_5_verdicts(changes: int, new_verdict: str, state: str) -> None:
    def edit(base, new):
        for key in sorted(new)[:changes]:
            new[key]["verdict"] = new_verdict
    res, cond = regression(edit, verdicts=True)
    assert cond[5]["state"] == state and len(cond[5]["changes"]) == changes
    assert cond[5]["changes"][0] == {"cell": "g01-s1", "baseline": "pass", "new": new_verdict}
    assert cond[5]["pass_to_retry"] == (["g01-s1"] if new_verdict == "retry" else [])
    assert res["state"] == state


def test_regression_without_tolerances_is_not_measurable() -> None:
    a, b = golden_runs()
    for key in b:
        b[key]["wer"] = None
    res = pr.golden_regression(a, pr.golden_tolerances(a, b), copy.deepcopy(a))
    assert res["state"] == "not_measurable" and res["passed"] is False


# =============================================================================================
# §17.7 Determinism
# =============================================================================================

def test_identical_is_every_sample_within_1e_4() -> None:
    import numpy as np
    a = [0.0, 0.25, -0.5]
    assert pr.samples_identical(a, [0.0, 0.25 + 2 ** -14, -0.5])         # 6.1e-5
    assert not pr.samples_identical(a, [0.0, 0.25 + 2 ** -13, -0.5])     # 1.2e-4
    assert not pr.samples_identical(a, a + [0.0])                        # a sample more
    assert not pr.samples_identical(a, [0.0, float("nan"), -0.5])
    assert pr.samples_identical(np.array(a, dtype=np.float32), np.array(a, dtype=np.float32))


def test_equivalent_is_same_transcript_and_close_duration() -> None:
    assert pr.durations_close(10.0, 10.29) and not pr.durations_close(10.0, 10.31)  # 3%
    assert pr.durations_close(2.0, 2.09) and not pr.durations_close(2.0, 2.11)      # 0.10 s
    assert pr.renders_equivalent("The kettle boiled.", 3.0, "the kettle boiled", 3.05)
    assert not pr.renders_equivalent("The kettle boiled.", 3.0, "the kettle spilled", 3.0)
    assert not pr.renders_equivalent("The kettle boiled.", 3.0, "the kettle boiled", 3.2)


def test_compare_renders() -> None:
    r = {"samples": [0.1, 0.2], "duration_s": 1.0, "transcript": "a cat"}
    assert pr.compare_renders(r, dict(r)) == {"identical": True, "equivalent": True}
    other = {**r, "samples": [0.1, 0.3]}
    assert pr.compare_renders(r, other) == {"identical": False, "equivalent": True}
    no_samples = {"duration_s": 1.0, "transcript": "a dog"}
    assert pr.compare_renders(no_samples, no_samples | {"transcript": "a cat"}) == {
        "identical": None, "equivalent": False}
    assert pr.compare_renders({"num_samples": 10}, {"num_samples": 11})["identical"] is False


def test_golden_pairs_from_the_runs() -> None:
    a = [pr.cell_key(i, s) for i in ("g05", "g08") for s in (1, 2, 3)]
    pairs = pr.golden_pairs(a, a, ["g05-s1", "g05-s2", "g05-s3", "g08-s1", "g08-s2", "g08-s3"])
    kinds = [p["kind"] for p in pairs]
    assert kinds.count("SS_in") == 6 and kinds.count("SS_x") == 6 and kinds.count("DS") == 6
    assert {"kind": "SS_in", "a": ["A", "g05-s1"], "b": ["A_repeat", "g05-s1"]} in pairs
    assert {"kind": "SS_x", "a": ["A", "g08-s3"], "b": ["B", "g08-s3"]} in pairs
    assert {"kind": "DS", "a": ["A", "g05-s1"], "b": ["A", "g05-s3"]} in pairs
    with pytest.raises(pr.ProbeError):
        pr.golden_pairs(["g05"], [], [])


IDENT = {"identical": True, "equivalent": True}
EQUIV = {"identical": False, "equivalent": True}
DIFF = {"identical": False, "equivalent": False}
UNKNOWN = {"identical": None, "equivalent": None}


def pairs_of(ss_in, ss_x, ds):
    return [{"kind": "SS_in", **ss_in}, {"kind": "SS_x", **ss_x}, {"kind": "DS", **ds},
            {"kind": "DS", **IDENT}]


@pytest.mark.parametrize("pairs,takes_seed,cls", [
    (pairs_of(IDENT, IDENT, IDENT), True, "deterministic"),
    (pairs_of(IDENT, EQUIV, DIFF), True, "seed_reproducible"),
    (pairs_of(IDENT, IDENT, EQUIV), True, "seed_reproducible"),
    (pairs_of(IDENT, DIFF, DIFF), True, "seeded_not_reproducible"),
    (pairs_of(DIFF, UNKNOWN, IDENT), True, "seeded_not_reproducible"),
    (pairs_of(IDENT, EQUIV, IDENT), False, "seed_ignored"),
    (pairs_of(IDENT, IDENT, IDENT), False, "deterministic"),
])
def test_determinism_classes(pairs, takes_seed: bool, cls: str) -> None:
    res = pr.determinism_class(pairs, takes_seed=takes_seed, judge_id="j_x")
    assert res["class"] == cls and res["state"] == "pass" and res["judge_id"] == "j_x"


def test_determinism_gap_case_is_deterministic_with_a_note() -> None:
    # SS only equivalent (cross-process), every DS identical: the seed does nothing.
    res = pr.determinism_class(pairs_of(IDENT, EQUIV, IDENT))
    assert res["class"] == "deterministic" and res["note"]
    assert res["pairs"]["SS_x"] == {"pairs": 1, "identical": 0, "equivalent": 1, "different": 0,
                                    "unknown": 0}


@pytest.mark.parametrize("pairs,takes_seed", [
    ([], True),
    ([{"kind": "SS_in", **IDENT}], True),                       # no DS pair
    (pairs_of(UNKNOWN, IDENT, IDENT), True),                    # an SS pair couldn't be compared
    (pairs_of(IDENT, IDENT, {"identical": None, "equivalent": True}), True),
    ([{"kind": "SS_in", **UNKNOWN}], False),
])
def test_determinism_not_measurable(pairs, takes_seed: bool) -> None:
    res = pr.determinism_class(pairs, takes_seed=takes_seed)
    assert res["state"] == "not_measurable" and res["class"] is None and res["reason"]


def test_determinism_refuses_unknown_pair_kinds() -> None:
    with pytest.raises(pr.ProbeError):
        pr.determinism_class([{"kind": "XX", **IDENT}])


# =============================================================================================
# §17.7 Safe length
# =============================================================================================

def test_sentences_split_only_at_sentence_ends() -> None:
    assert len(pr.sentences(P01)) == 10
    assert pr.sentences('He said "Stop!" Then: nothing. Done') == ['He said "Stop!"',
                                                                   "Then: nothing.", "Done"]


@pytest.mark.parametrize("start,nominal,n_sentences,chars", [
    (1, 200, 2, 252), (1, 350, 3, 366), (1, 500, 4, 447),
    (6, 200, 2, 215), (6, 350, 4, 378), (6, 500, 5, 449),
])
def test_cut_piece_takes_whole_sentences_closest_to_nominal(start, nominal, n_sentences,
                                                            chars) -> None:
    piece = pr.cut_piece(P01, nominal, start_sentence=start)
    assert (piece["sentences"], piece["chars"]) == (n_sentences, chars)
    sents = pr.sentences(P01)[start - 1:]
    assert piece["text"] == " ".join(sents[:n_sentences]) and len(piece["text"]) == chars
    lengths = [len(" ".join(sents[:k])) for k in range(1, len(sents) + 1)]
    assert abs(chars - nominal) == min(abs(n - nominal) for n in lengths)


def test_cut_piece_ties_take_the_shorter_and_refuse_bad_input() -> None:
    text = "Aaaa. Bbbb."                     # cuts of 5 and 11 characters
    assert pr.cut_piece(text, 8)["chars"] == 5
    with pytest.raises(ValueError):
        pr.cut_piece(text, 0)
    with pytest.raises(ValueError):
        pr.cut_piece(text, 10, start_sentence=3)


def renders_with(fails: dict[int, int], n: int = 6) -> list[dict[str, Any]]:
    return [{"nominal": nominal, "key": f"l{nominal}-{i}", "failed": i < k}
            for nominal, k in fails.items() for i in range(n)]


@pytest.mark.parametrize("fails,safe,tell", [
    ({200: 1, 350: 1, 500: 2}, 350, False),
    ({200: 0, 350: 0, 500: 0}, 500, False),
    ({200: 1, 350: 2, 500: 0}, 200, True),      # 350 fails more often: the scan stops there
    ({200: 2, 350: 0, 500: 1}, 500, False),
])
def test_safe_length_rule(fails, safe, tell) -> None:
    res = pr.safe_length(renders_with(fails), limit=350,
                         not_run={1000: "above the 1,000-token ceiling",
                                  2000: "above the 1,000-token ceiling"})
    assert res["state"] == "pass" and res["safe_length"] == safe and res["tell_owner"] is tell
    assert res["provisional"] is True and res["limit"] == 350
    assert [e["state"] for e in res["lengths"]] == ["measured"] * 3 + ["not_run"] * 2
    if tell:
        assert "limit stays 350" in res["message"]


def test_safe_length_stops_at_an_unmeasured_length() -> None:
    renders = renders_with({200: 1, 500: 0})
    renders += [{"nominal": 350, "key": f"l350-{i}", "expected": "a b c", "transcript": None}
                for i in range(6)]
    res = pr.safe_length(renders)
    assert res["safe_length"] == 200
    assert res["lengths"][1]["state"] == "not_measurable"


def test_safe_length_needs_the_same_number_of_renders() -> None:
    res = pr.safe_length(renders_with({200: 1, 350: 0}) + renders_with({500: 0}, n=5))
    assert res["safe_length"] == 350 and res["lengths"][2]["state"] == "not_measurable"


def test_safe_length_without_its_base_is_not_measurable() -> None:
    res = pr.safe_length(renders_with({350: 0}))
    assert res["state"] == "not_measurable" and res["safe_length"] is None


def test_safe_length_counts_failures_from_the_alignment() -> None:
    words = words_of(3, 30)
    expected = " ".join(words)
    skipped = " ".join(words[:5] + words[15:])        # 10 consecutive deleted words: a skip
    renders = [{"nominal": 200, "key": "a", "expected": expected, "transcript": expected},
               {"nominal": 350, "key": "b", "expected": expected, "transcript": skipped}]
    res = pr.safe_length(renders, limit=350)
    assert pr.render_failures(expected, skipped)["classes"] == ["skip", "catastrophic"]
    assert res["lengths"][1]["failed"] == [{"key": "b", "classes": ["skip", "catastrophic"]}]
    assert res["safe_length"] == 200 and res["tell_owner"] is True


# =============================================================================================
# §17.7 Capability tests
# =============================================================================================

ITEMS = ("g03", "g05", "g07", "g09", "g10")


def cap_renders(**metrics) -> list[dict[str, Any]]:
    """Renders of 5 items x 2 seeds x 3 levels; each metric is f(item index, seed, level)."""
    return [{"item": item, "seed": seed, "level": level,
             "metrics": {m: f(i, seed, level) for m, f in metrics.items()}}
            for i, item in enumerate(ITEMS) for seed in (1, 2) for level in pr.LEVELS]


def pace(low=2.7, high=3.3, noise=0.02, flip=0):
    def f(i, seed, level):
        base = 3.0 + (noise if seed == 2 else 0.0)
        if level == "default":
            return base
        if level == "high":
            return (2.6 if 2 * i + seed - 1 < flip else high)
        return low
    return f


def flat(value=10.0):
    return lambda i, seed, level: value


def test_articulation_rate() -> None:
    w = rows("the kettle had boiled twice".split(), start=0.5, step=0.425)
    assert pr.articulation_rate("The kettle had boiled twice.", w) == pytest.approx(5 / 2.0)
    assert pr.articulation_rate("x", []) is None


def test_capability_pace_measurable_through_any_metric() -> None:
    res = pr.capability("cfg_weight", "pace",
                        cap_renders(articulation_rate=pace(), duration_s=flat()))
    assert res["state"] == "pass" and res["visible"] is True
    rate, dur = res["metrics"]
    assert rate["state"] == "pass" and rate["positive"] == 10 and rate["sign_ok"]
    assert rate["median_high_minus_low"] == pytest.approx(0.6)
    assert rate["noise"] == pytest.approx(0.02) and rate["min_effect"] == pytest.approx(0.1505)
    assert dur["state"] == "fail" and dur["positive"] == 0


@pytest.mark.parametrize("metric_fn,why", [
    (pace(flip=3), "the sign agrees in only 7 of 10 pairs"),
    (pace(low=3.0, high=3.1, noise=0.0), "below the 5% minimum effect"),
    (pace(noise=0.4), "below 2 x the noise"),
])
def test_capability_pace_not_measurable(metric_fn, why) -> None:
    res = pr.capability("cfg_weight", "pace",
                        cap_renders(articulation_rate=metric_fn, duration_s=flat()))
    assert res["state"] == "fail" and res["visible"] is False, why


def test_capability_sign_needs_8_of_10() -> None:
    res = pr.capability("cfg_weight", "pace",
                        cap_renders(articulation_rate=pace(flip=2), duration_s=flat()))
    rate = res["metrics"][0]
    assert (rate["positive"], rate["negative"], rate["sign_ok"]) == (8, 2, True)
    assert res["state"] == "pass"


@pytest.mark.parametrize("high,state", [(1.5, "pass"), (0.9, "fail")])
def test_capability_pitch_needs_one_semitone(high: float, state: str) -> None:
    def f0(i, seed, level):
        return {"low": 0.0, "default": 0.5, "high": high}[level]
    assert pr.capability("pitch", "pitch", cap_renders(f0_median_st=f0))["state"] == state


def style_renders():
    def spread(i, seed, level):
        return {"low": 1.5, "default": 2.0, "high": 2.6}[level]
    return cap_renders(f0_sd_st=spread, energy_range_db=flat(12.0))


@pytest.mark.parametrize("picks,state", [
    (None, "not_run"), ({"pairs": 10, "correct": 9}, "pass"), ({"pairs": 10, "correct": 8}, "fail"),
    ({"pairs": 9, "correct": 9}, "fail")])
def test_capability_style_needs_the_owners_blind_picks(picks, state: str) -> None:
    res = pr.capability("exaggeration", "style", style_renders(), owner_picks=picks)
    assert res["state"] == state and res["visible"] is (state == "pass")
    if picks is None:
        assert res["reason"] == "waiting for the owner's blind picks"


def test_capability_style_without_an_effect_fails_whatever_the_picks() -> None:
    res = pr.capability("exaggeration", "style",
                        cap_renders(f0_sd_st=flat(2.0), energy_range_db=flat(12.0)),
                        owner_picks={"pairs": 10, "correct": 10})
    assert res["state"] == "fail"


def test_capability_incomplete_renders_are_not_measurable() -> None:
    renders = cap_renders(articulation_rate=pace(), duration_s=flat())
    res = pr.capability("cfg_weight", "pace", renders[1:])
    assert res["state"] == "not_measurable" and "incomplete" in res["reason"]
    partial = cap_renders(articulation_rate=pace())       # duration_s missing everywhere
    res = pr.capability("cfg_weight", "pace", partial)
    assert res["state"] == "pass" and res["metrics"][1]["state"] == "not_measurable"
    with pytest.raises(pr.ProbeError):
        pr.capability("x", "loudness", renders)


# =============================================================================================
# §16.7–§16.9 NQ placement
# =============================================================================================

CPU, GPU, TCPU, TGPU = "j_large_cpu", "j_large_gpu", "j_turbo_cpu", "j_turbo_gpu"
ROLE = {CPU: (pr.LARGE, "cpu_int8"), GPU: (pr.LARGE, "gpu_fp16"),
        TCPU: (pr.TURBO, "cpu_int8"), TGPU: (pr.TURBO, "gpu_fp16")}
SAME = {TCPU: CPU, TGPU: GPU}            # a turbo judge hears what its large-v3 hears by default
TIMES = {CPU: 4.0, GPU: 1.0, TCPU: 2.0, TGPU: 0.5}
F_KEYS = ["g01-s1", "g02-s1", "g03-s1", "g04-s1"]
F_WORDS = 15
KINDS = list(pr.SIGNATURES)              # one K item per F render, in this order


def defect_rows(kind: str, words: list[str]) -> list[dict[str, Any]]:
    if kind == "truncate_tail":
        return rows(words[:10])                      # the last 5 words missing
    if kind == "insert_gap":
        return rows(words, gap_after=7)              # a 3 s gap
    if kind == "drop_span":
        return rows(words[:6] + words[8:])           # 2 deletions in the middle
    return rows(words[:7] + words[4:7] + words[7:])  # repeat_span: 3 insertions


def probe(*, h_err=None, h_words: int = 20, h_items: int = 10, kit: bool = True,
          label_checked: bool = True, f_err=None, detects=None, under_load_s: float | None = 6.0,
          rtf_a: float = 0.5, rtf_b: float | None = 0.55, states=None, drop=(), k: bool = True
          ) -> dict[str, Any]:
    """Synthetic probe data: 4 judges, H (labels of ``h_words`` words), F (4 renders of 15
    words, 20 s each) and K (one planted defect per F render). ``h_err``/``f_err`` give each
    judge's errors per item; ``detects`` the defect kinds each judge's output shows."""
    h_err, f_err, detects, states = h_err or {}, f_err or {}, detects or {}, states or {}
    present = [j for j in ROLE if j not in drop]

    def per(j, table, n):
        if j in table:
            return list(table[j])
        if j in SAME and SAME[j] in table:
            return list(table[SAME[j]])
        return [0] * n

    def det(j):
        if j in detects:
            return set(detects[j])
        if j in SAME and SAME[j] in detects:
            return set(detects[SAME[j]])
        return set(KINDS)

    items: list[dict[str, Any]] = []
    if kit:
        for i in range(h_items):
            label = words_of(i, h_words)
            items.append({"set": "H", "key": f"h{i:02d}", "label": " ".join(label),
                          "label_checked": label_checked,
                          "transcripts": {j: {"text": " ".join(said(label, per(j, h_err, h_items)[i])),
                                              "transcribe_s": 1.0} for j in present}})
    for i, key in enumerate(F_KEYS):
        fw = words_of(100 + i, F_WORDS)
        heard = {j: said(fw, per(j, f_err, len(F_KEYS))[i]) for j in present}
        items.append({"set": "F", "key": key, "expected_text": " ".join(fw), "duration_s": 20.0,
                      "transcripts": {j: {"words": rows(heard[j]), "transcribe_s": TIMES[j]}
                                      for j in present}})
        if k:
            kind = KINDS[i]
            items.append({"set": "K", "key": f"{key}.{kind}", "source": key, "duration_s": 20.0,
                          "planted": {"kind": kind, "at_s": 3.0, "len_s": 0.8},
                          "transcripts": {j: {"words": defect_rows(kind, heard[j])
                                              if kind in det(j) else rows(heard[j])}
                                          for j in present}})
    judges = []
    for j in present:
        model, placement = ROLE[j]
        entry: dict[str, Any] = {"id": j, "model_key": model, "placement": placement,
                                 "state": states.get(j, "pass"), "reason": None}
        rep = rows(words_of(100, F_WORDS))
        entry["repeats"] = [{"key": "g01-s1", "first": rep, "second": copy.deepcopy(rep)}]
        if placement == "cpu_int8":
            entry["no_cuda"] = {"libcuda_mapped": False, "dxg_opened": False}
        if j == CPU and under_load_s is not None:
            entry["under_load"] = {key: under_load_s for key in F_KEYS}
        judges.append(entry)
    tts = {"rtf_a": [rtf_a] * 3, "rtf_b": [rtf_b] * 3 if rtf_b is not None else []}
    return {"schema": 1, "window_id": "20261210-w1", "judges": judges, "items": items, "tts": tts}


def decide(data=None, labels=None, **kw) -> dict[str, Any]:
    res = pr.nq_decision(data if data is not None else probe(**kw), labels)
    json.dumps(res, allow_nan=False)        # nq-probe.json must be able to hold it
    return res


SLOW = 16.0   # CPU seconds per 20 s F render during golden_b: rtf 0.8 > rtf_tts 0.55


# -- the paired bootstrap and the measurements ---------------------------------------------------

def test_paired_bootstrap_defaults_and_degenerate_interval() -> None:
    res = pr.paired_bootstrap([1] * 10, [0] * 10, [20] * 10)
    assert (res["resamples"], res["seed"], res["confidence"]) == (10_000, 0, 95)
    assert res["delta"] == res["lo"] == res["hi"] == Fraction(1, 20)


def test_paired_bootstrap_matches_its_documented_draws() -> None:
    ea, eb, refs = [3, 0, 1], [0, 1, 1], [10, 20, 30]
    res = pr.paired_bootstrap(ea, eb, refs, resamples=7, seed=5)
    rng, deltas = random.Random(5), []
    for _ in range(7):
        idx = [int(rng.random() * 3) for _ in range(3)]
        deltas.append(Fraction(sum(ea[i] - eb[i] for i in idx), sum(refs[i] for i in idx)))
    deltas.sort()
    pos_lo, pos_hi = Fraction(5, 2) / 100 * 6, Fraction(195, 2) / 100 * 6
    lo = deltas[0] + (deltas[1] - deltas[0]) * (pos_lo - 0)
    hi = deltas[5] + (deltas[6] - deltas[5]) * (pos_hi - 5)
    assert (res["lo"], res["hi"], res["delta"]) == (lo, hi, Fraction(2, 60))
    assert pr.paired_bootstrap(ea, eb, refs, resamples=7, seed=5) == res     # reproducible
    with pytest.raises(pr.ProbeError):
        pr.paired_bootstrap([1], [1, 2], [3])
    with pytest.raises(pr.ProbeError):
        pr.paired_bootstrap([1], [1], [0])


@pytest.mark.parametrize("kind", pr.SIGNATURES)
def test_each_planted_signature_is_detected_beyond_the_clean_render(kind: str) -> None:
    words = words_of(100, F_WORDS)
    expected = " ".join(words)
    clean = {"words": rows(words)}
    hit = pr.detected(kind, expected, clean, {"words": defect_rows(kind, words)})
    assert hit["detected"] is True and hit["defect"] > hit["clean"]
    # the same signature already in the clean render is nothing new
    assert pr.detected(kind, expected, {"words": defect_rows(kind, words)},
                       {"words": defect_rows(kind, words)})["detected"] is False


def test_signature_counts() -> None:
    words = words_of(100, F_WORDS)
    expected = " ".join(words)
    sig = {kind: pr.signature(kind, expected, {"words": defect_rows(kind, words)})
           for kind in pr.SIGNATURES}
    assert sig == {"truncate_tail": 5, "insert_gap": 1, "drop_span": 2, "repeat_span": 3}
    assert pr.signature("insert_gap", expected, {"text": expected}) is None
    with pytest.raises(pr.ProbeError):
        pr.signature("hum", expected, {"text": expected})


def test_agreement_pools_inter_judge_wer_and_start_offsets() -> None:
    a = words_of(100, F_WORDS)
    pairs = [("f1", {"words": rows(a)}, {"words": rows(a, shift=0.05)}),
             ("f2", {"words": rows(a)}, {"words": rows(said(a, 1), shift=0.05)}),
             ("f3", {"words": rows(a)}, {"words": rows(a, shift=0.05)})]
    ag = pr.agreement(pairs)
    assert ag["a"] == Fraction(1, 45) and ag["items"] == 3 and ag["differing"] == ["f2"]
    assert ag["aligned_words"] == 44
    assert ag["delta_start_median_s"] == pytest.approx(0.05)
    assert ag["delta_start_p95_s"] == pytest.approx(0.05)


# -- R1 ------------------------------------------------------------------------------------------

@pytest.mark.parametrize("kw,needle", [
    ({"states": {GPU: "not_run"}}, "gpu_fp16: large-v3 gpu_fp16 is not_run"),
    ({"drop": (GPU,)}, "large-v3 gpu_fp16 wasn't run"),
    ({"states": {CPU: "not_measurable"}}, "cpu_int8: large-v3 cpu_int8 is not_measurable"),
    ({"kit": False}, "the human-read set (H) wasn't recorded"),          # D13: no owner kit
    ({"k": False}, "the known-bad set (K) wasn't made"),
    ({"under_load_s": None}, "rtf_cpu during generation (golden_b) wasn't measured"),
    ({"rtf_b": None}, "rtf_tts"),
])
def test_r1_when_a_placement_couldnt_be_measured(kw, needle) -> None:
    res = decide(**kw)
    assert (res["state"], res["rule"], res["placement"], res["provisional"]) == (
        "not_run", "R1", "cpu_int8", True)
    assert needle in res["reason"] and "M1c re-decides" in res["reason"]
    assert res["turbo"]["state"] == "not_run" and res["turbo"]["adopted"] is False
    assert res["judge"]["model_key"] == pr.LARGE and res["judge"]["placement"] == "cpu_int8"


def test_r1_when_no_h_item_is_shared() -> None:
    data = probe()
    for item in data["items"]:
        if item["set"] == "H":
            item["transcripts"].pop(GPU if int(item["key"][1:]) < 5 else CPU)
    res = decide(data)
    assert res["rule"] == "R1" and res["unmeasured"]["joint"] == [
        "no human-read (H) item was transcribed by both judges"]


def test_r1_comes_before_the_disagreement_step() -> None:
    res = decide(kit=False, f_err={GPU: [2, 2, 0, 0]})
    assert res["rule"] == "R1" and res["disagreement"]["triggered"] is True
    assert res["disagreement"]["state"] == "not_applied"


# -- R2 and R3 -----------------------------------------------------------------------------------

def test_r2_gpu_materially_more_accurate_on_wer() -> None:
    res = decide(h_err={CPU: [1] * 10, GPU: [0] * 10})
    assert (res["state"], res["rule"], res["placement"], res["provisional"]) == (
        "decided", "R2", "gpu_fp16", False)
    c = res["conditions"]
    assert c["gpu_better_wer"] and c["delta_wer"] == pytest.approx(0.05)
    assert c["ci95"] == [pytest.approx(0.05), pytest.approx(0.05)]
    assert res["measurements"]["paired"]["wer_cpu"] == pytest.approx(0.05)


def test_r2_at_exactly_delta_0_005() -> None:
    res = decide(h_err={CPU: [1] * 4, GPU: [0] * 4}, h_items=4, h_words=200)
    assert res["conditions"]["delta_wer"] == 0.005 and res["rule"] == "R2"


def test_no_r2_when_the_interval_reaches_zero() -> None:
    res = decide(h_err={CPU: [3] + [0] * 9, GPU: [0] * 10})
    c = res["conditions"]
    assert c["delta_wer"] == pytest.approx(0.015) and c["ci95"][0] == 0.0
    assert not c["gpu_better_wer"] and res["rule"] == "R4"


def test_r2_gpu_detects_more_defects() -> None:
    res = decide(detects={CPU: KINDS[:3], GPU: KINDS})
    c = res["conditions"]
    assert (c["det_cpu"], c["det_gpu"], c["cpu_only"]) == (3, 4, [])
    assert c["gpu_better_det"] and res["rule"] == "R2"


def test_no_r2_when_the_cpu_detects_a_defect_the_gpu_misses() -> None:
    res = decide(detects={CPU: ["truncate_tail", "insert_gap"],
                          GPU: ["insert_gap", "drop_span", "repeat_span"]})
    c = res["conditions"]
    assert (c["det_cpu"], c["det_gpu"]) == (2, 3) and c["cpu_only"] == ["g01-s1.truncate_tail"]
    assert not c["gpu_better_det"] and not c["cpu_better_det"] and res["rule"] == "R4"


def test_r3_cpu_materially_more_accurate_on_wer() -> None:
    res = decide(h_err={CPU: [0] * 10, GPU: [1] * 10})
    assert (res["rule"], res["placement"]) == ("R3", "cpu_int8")
    assert res["conditions"]["cpu_better_wer"] and res["conditions"]["ci95"][1] < 0


def test_r3_at_exactly_delta_minus_0_005() -> None:
    res = decide(h_err={CPU: [0] * 4, GPU: [1] * 4}, h_items=4, h_words=200)
    assert res["conditions"]["delta_wer"] == -0.005 and res["rule"] == "R3"


def test_r3_cpu_detects_more_defects() -> None:
    res = decide(detects={CPU: KINDS, GPU: KINDS[1:]})
    assert res["conditions"]["cpu_better_det"] and res["rule"] == "R3"


# -- R4, R5, R6 ----------------------------------------------------------------------------------

def test_r4_neither_better_and_the_cpu_keeps_up() -> None:
    res = decide()
    assert (res["state"], res["rule"], res["placement"]) == ("decided", "R4", "cpu_int8")
    c = res["conditions"]
    assert c["rtf_cpu_under_load"] == pytest.approx(0.3) and c["rtf_tts"] == pytest.approx(0.55)
    assert decide(under_load_s=11.0)["rule"] == "R4"            # rtf 0.55: exactly keeps up


def test_r5_cpu_cant_keep_up_and_the_gpu_costs_no_accuracy() -> None:
    res = decide(under_load_s=SLOW)
    assert (res["rule"], res["placement"], res["later_pass"]) == ("R5", "gpu_fp16", False)
    assert res["conditions"]["gpu_costs_no_accuracy"] and not res["conditions"]["cpu_keeps_up"]


def test_r5_at_exactly_wer_gpu_plus_0_002() -> None:
    res = decide(h_err={CPU: [0] * 5, GPU: [1, 1, 0, 0, 0]}, h_items=5, h_words=200,
                 under_load_s=SLOW)
    assert res["conditions"]["wer_gpu"] == 0.002 and res["rule"] == "R5"


def test_r6_when_the_gpu_would_cost_accuracy() -> None:
    res = decide(h_err={CPU: [0] * 5, GPU: [1, 1, 1, 1, 0]}, h_items=5, h_words=200,
                 under_load_s=SLOW)
    c = res["conditions"]
    assert c["delta_wer"] == -0.004 and not c["cpu_better_wer"]
    assert (res["rule"], res["placement"], res["later_pass"]) == ("R6", "cpu_int8", True)
    assert "later pass" in res["reason"]


def test_r6_when_the_gpu_detects_fewer_defects() -> None:
    res = decide(detects={CPU: ["truncate_tail", "insert_gap"], GPU: ["drop_span"]},
                 under_load_s=SLOW)
    c = res["conditions"]
    assert not c["cpu_better_det"] and not c["gpu_costs_no_accuracy"] and res["rule"] == "R6"


# -- the owner's steps: the H label check and the disagreement step ------------------------------

def test_h_label_check_waits_for_the_owner() -> None:
    both_wrong = {CPU: [1] + [0] * 9, GPU: [1] + [0] * 9}
    res = decide(h_err=both_wrong, label_checked=False)
    assert (res["state"], res["rule"], res["placement"]) == ("waiting_for_owner", None, None)
    assert res["label_check"]["pending"] == ["h00"] and "label check" in res["reason"]
    assert decide(h_err=both_wrong, label_checked=True)["rule"] == "R4"


def test_disagreement_not_triggered_at_or_below_0_02() -> None:
    res = decide(f_err={GPU: [1, 0, 0, 0]})                  # A = 1/60
    d = res["disagreement"]
    assert d["a"] == pytest.approx(1 / 60) and d["triggered"] is False
    assert d["state"] == "not_triggered" and res["rule"] == "R4"


def test_disagreement_waits_for_the_owners_labels() -> None:
    res = decide(f_err={CPU: [2, 2, 2, 2]})                  # A = 8/60 > 0.02
    d = res["disagreement"]
    assert d["triggered"] is True and d["renders"] == F_KEYS and d["missing"] == F_KEYS
    assert (res["state"], res["placement"], d["state"]) == (
        "waiting_for_owner", None, "waiting_for_owner")
    partial = decide(f_err={CPU: [2, 2, 2, 2]}, labels={"g01-s1": "what was said"})
    assert partial["disagreement"]["missing"] == F_KEYS[1:]
    assert partial["state"] == "waiting_for_owner"


def test_disagreement_labels_join_h_and_the_rule_is_applied_once() -> None:
    data = probe(f_err={CPU: [2, 2, 2, 2]})
    labels = {it["key"]: {"text": it["expected_text"], "at": "2026-12-11T09:30:00.000Z"}
              for it in data["items"] if it["set"] == "F"}
    res = decide(data, labels)
    d = res["disagreement"]
    assert d["state"] == "applied" and d["labelled"] == F_KEYS and d["h_items"] == 14
    paired = res["measurements"]["paired"]
    assert set(F_KEYS) <= set(paired["items"]) and paired["ref_words"] == 260
    # the owner heard the script: the CPU's mishearings now count against it, and the GPU wins
    assert res["conditions"]["delta_wer"] == pytest.approx(8 / 260)
    assert res["conditions"]["ci95"][0] > 0 and res["rule"] == "R2"
    # without the labelled renders the same data is an R4
    data_no_f = copy.deepcopy(data)
    for it in data_no_f["items"]:
        if it["set"] == "F":
            it["transcripts"][CPU] = copy.deepcopy(it["transcripts"][GPU])
    assert decide(data_no_f)["rule"] == "R4"


# -- §16.9 turbo ---------------------------------------------------------------------------------

def test_turbo_adopted_when_as_accurate() -> None:
    res = decide()
    t = res["turbo"]
    assert (t["state"], t["adopted"], t["placement"]) == ("pass", True, "cpu_int8")
    assert all(c["ok"] for c in t["checks"].values())
    assert res["judge"] == {"model_key": pr.TURBO, "placement": "cpu_int8", "judge_id": TCPU}


def test_turbo_at_the_gpu_placement() -> None:
    res = decide(h_err={CPU: [1] * 10, GPU: [0] * 10})
    assert res["turbo"]["placement"] == "gpu_fp16"
    assert res["judge"] == {"model_key": pr.TURBO, "placement": "gpu_fp16", "judge_id": TGPU}


@pytest.mark.parametrize("kw,failed", [
    # one more error in 2,000 words: worse, but the interval stays under 0.003
    ({"h_err": {TCPU: [1] + [0] * 9}, "h_words": 200}, "h_wer"),
    ({"h_err": {CPU: [0, 2] + [0] * 8, GPU: [0, 2] + [0] * 8, TCPU: [2, 0] + [0] * 8}},
     "h_interval"),
    ({"detects": {TCPU: KINDS[:3]}}, "k_detects_all"),
    ({"f_err": {TCPU: [1, 0, 0, 0]}}, "f_agreement"),
])
def test_turbo_rejected(kw, failed: str) -> None:
    res = decide(**kw)
    t = res["turbo"]
    assert res["rule"] == "R4" and t["state"] == "fail" and t["adopted"] is False
    assert [name for name, c in t["checks"].items() if not c["ok"]] == [failed]
    assert res["judge"] == {"model_key": pr.LARGE, "placement": "cpu_int8", "judge_id": CPU}


def test_turbo_interval_upper_bound_case() -> None:
    res = decide(h_err={CPU: [0, 2] + [0] * 8, GPU: [0, 2] + [0] * 8, TCPU: [2, 0] + [0] * 8})
    h = res["turbo"]["checks"]["h_interval"]
    assert h["delta"] == 0.0 and h["ci95"][1] > 0.003


def test_turbo_not_run_without_its_judge() -> None:
    res = decide(drop=(TCPU,))
    assert res["turbo"]["state"] == "not_run" and "large-v3 stays" in res["turbo"]["reason"]
    assert res["judge"]["judge_id"] == CPU


# -- what else the probe records -----------------------------------------------------------------

def test_measurements_recorded_for_every_judge() -> None:
    res = decide(h_err={CPU: [1] * 10})
    m = res["measurements"]
    cpu = m["judges"][CPU]
    assert cpu["h"]["wer"] == pytest.approx(0.05) and cpu["h"]["items"] == 10
    assert cpu["k"]["det"] == 4 and cpu["k"]["items"] == 4
    assert cpu["rtf"]["median"] == pytest.approx(0.2) and m["judges"][GPU]["rtf"]["median"] == 0.05
    assert cpu["stability"] == {"state": "pass", "files": 1, "identical": 1, "differing": []}
    assert cpu["no_cuda"]["state"] == "pass" and m["judges"][GPU]["no_cuda"]["state"] == "not_run"
    assert m["throughput"]["slowdown"] == pytest.approx(1.1) and res["notes"] == []
    assert m["agreement"]["a"] == 0.0 and m["agreement"]["delta_start_median_s"] == 0.0
    assert set(m["judges"]) == {CPU, GPU, TCPU, TGPU}


def test_notes_for_a_slowdown_above_15_percent_and_a_cuda_touching_cpu_judge() -> None:
    data = probe(rtf_b=0.6)
    cpu = next(j for j in data["judges"] if j["id"] == CPU)
    cpu["no_cuda"] = {"libcuda_mapped": True, "dxg_opened": False}
    cpu["repeats"][0]["second"][0]["start_s"] += 0.01
    res = decide(data)
    assert any("slowed by 20%" in n for n in res["notes"])
    assert any("libcuda" in n for n in res["notes"])
    assert res["measurements"]["judges"][CPU]["stability"]["state"] == "fail"


@pytest.mark.parametrize("edit,message", [
    (lambda d: d["judges"].append(dict(d["judges"][0], id="j_other")), "two judges"),
    (lambda d: d["judges"][0].update(model_key="whisper-tiny"), "model_key"),
    (lambda d: d["items"][0].pop("label"), "needs its label"),
    (lambda d: next(i for i in d["items"] if i["set"] == "K").pop("source"), "source"),
    (lambda d: d["items"].append(copy.deepcopy(d["items"][0])), "appears twice"),
    (lambda d: next(i for i in d["items"] if i["set"] == "F")["transcripts"][CPU]["words"]
     [3].update(start_s=-1.0), "word rows"),
])
def test_bad_probe_data_is_refused(edit, message: str) -> None:
    data = probe()
    edit(data)
    with pytest.raises(pr.ProbeError, match=message):
        pr.nq_decision(data)


# =============================================================================================
# tools/nq_probe.py decide
# =============================================================================================

def window(vp_root: Path, window_id: str = "20261210-w1", data: Any = None) -> tuple[Path, Path]:
    lib = vp_root / "library"
    folder = lib / "Lab" / "gpu-windows" / window_id
    folder.mkdir(parents=True)
    if data is not None:
        (folder / nqp.DATA_FILE).write_text(json.dumps(data), encoding="utf-8")
    return lib, folder


def run(lib: Path, home: Path, *extra: str, window_id: str = "20261210-w1") -> int:
    return nqp.main(["decide", "--window", window_id, "--library", str(lib),
                     "--home", str(home), *extra])


def stored_setting(home: Path) -> str:
    from voxpop_engine import settings
    from voxpop_engine.db import Database
    db = Database(home / "db" / "voxpop.db")
    try:
        return settings.get_settings(db)["nq_placement"]
    finally:
        db.close()


def test_decide_writes_the_probe_and_sets_the_placement(vp_root: Path, capsys) -> None:
    lib, folder = window(vp_root, data=probe(h_err={CPU: [1] * 10, GPU: [0] * 10}))
    home = vp_root / "home"
    assert run(lib, home) == nqp.EXIT_OK
    doc = json.loads((folder / nqp.OUTPUT_FILE).read_text(encoding="utf-8"))
    assert (doc["schema"], doc["window_id"], doc["rule"], doc["placement"]) == (
        1, "20261210-w1", "R2", "gpu_fp16")
    assert doc["inputs"]["data"]["path"] == "library:Lab/gpu-windows/20261210-w1/nq-probe-data.json"
    assert len(doc["inputs"]["data"]["sha256"]) == 64 and doc["inputs"]["labels"] is None
    assert doc["setting"]["written"] is True and doc["setting"]["value"] == "gpu"
    assert doc["setting"]["previous"] == "cpu" and doc["decided_at"].endswith("Z")
    assert stored_setting(home) == "gpu"
    assert "R2: gpu_fp16" in capsys.readouterr().out
    assert not list(folder.glob("*.part"))


def test_decide_r1_stores_cpu(vp_root: Path) -> None:
    lib, folder = window(vp_root, data=probe(kit=False))
    assert run(lib, vp_root / "home") == nqp.EXIT_OK
    doc = json.loads((folder / nqp.OUTPUT_FILE).read_text(encoding="utf-8"))
    assert (doc["state"], doc["rule"], doc["provisional"]) == ("not_run", "R1", True)
    assert stored_setting(vp_root / "home") == "cpu"


def test_decide_reads_the_owners_labels(vp_root: Path) -> None:
    data = probe(f_err={CPU: [2, 2, 2, 2]})
    lib, folder = window(vp_root, data=data)
    home = vp_root / "home"
    assert run(lib, home) == nqp.EXIT_WAITING
    doc = json.loads((folder / nqp.OUTPUT_FILE).read_text(encoding="utf-8"))
    assert doc["state"] == "waiting_for_owner" and doc["setting"]["written"] is False
    assert not (home / "db" / "voxpop.db").exists()
    labels = {"schema": 1, "labels": {it["key"]: {"text": it["expected_text"]}
                                      for it in data["items"] if it["set"] == "F"}}
    (folder / nqp.LABELS_FILE).write_text(json.dumps(labels), encoding="utf-8")
    assert run(lib, home) == nqp.EXIT_OK
    doc = json.loads((folder / nqp.OUTPUT_FILE).read_text(encoding="utf-8"))
    assert doc["rule"] == "R2" and doc["inputs"]["labels"]["path"].endswith(nqp.LABELS_FILE)
    assert stored_setting(home) == "gpu"


def test_decide_never_writes_the_setting_while_an_engine_runs(vp_root: Path) -> None:
    from voxpop_engine import config, lifecycle
    lib, folder = window(vp_root, data=probe(h_err={CPU: [1] * 10, GPU: [0] * 10}))
    home = vp_root / "home"
    lock = lifecycle.acquire_engine_lock(config.Paths(app_home=home, library_root=lib))
    try:
        assert run(lib, home) == nqp.EXIT_SETTING
    finally:
        lock.release()
    doc = json.loads((folder / nqp.OUTPUT_FILE).read_text(encoding="utf-8"))
    assert doc["rule"] == "R2" and doc["setting"]["written"] is False
    assert "engine is running" in doc["setting"]["reason"]
    assert not (home / "db" / "voxpop.db").exists()


def test_decide_no_setting(vp_root: Path) -> None:
    lib, folder = window(vp_root, data=probe())
    assert run(lib, vp_root / "home", "--no-setting") == nqp.EXIT_OK
    doc = json.loads((folder / nqp.OUTPUT_FILE).read_text(encoding="utf-8"))
    assert doc["setting"] == {"written": False, "setting": "nq_placement", "value": "cpu",
                              "reason": "--no-setting"}
    assert not (vp_root / "home" / "db").exists()


@pytest.mark.parametrize("problem", ["no data", "bad json", "wrong window", "bad data",
                                     "home under mnt", "bad window"])
def test_decide_refusals_write_nothing(vp_root: Path, problem: str, capsys) -> None:
    lib, folder = window(vp_root)
    home, window_id = vp_root / "home", "20261210-w1"
    if problem == "bad json":
        (folder / nqp.DATA_FILE).write_text("{", encoding="utf-8")
    elif problem == "wrong window":
        (folder / nqp.DATA_FILE).write_text(json.dumps({**probe(), "window_id": "20261209-w1"}),
                                            encoding="utf-8")
    elif problem == "bad data":
        data = probe()
        data["judges"][0]["placement"] = "tpu"
        (folder / nqp.DATA_FILE).write_text(json.dumps(data), encoding="utf-8")
    elif problem == "home under mnt":
        (folder / nqp.DATA_FILE).write_text(json.dumps(probe()), encoding="utf-8")
        home = Path("/mnt/c/vp-test-nowhere")
    elif problem == "bad window":
        window_id = "w1-20261210"
    assert run(lib, home, window_id=window_id) == nqp.EXIT_USAGE
    assert "nq_probe decide:" in capsys.readouterr().err
    assert not (folder / nqp.OUTPUT_FILE).exists()


def test_resolve_window_by_id_and_last(vp_root: Path) -> None:
    lib = vp_root / "library"
    for wid in ("20261209-w1", "20261210-w1", "20261210-w1b", "20261211-w2", "notes"):
        (nqp.windows_dir(lib) / wid).mkdir(parents=True)
    assert nqp.resolve_window(lib, "last-w1").name == "20261210-w1b"
    assert nqp.resolve_window(lib, "last-w2").name == "20261211-w2"
    assert nqp.resolve_window(lib, "20261209-w1").name == "20261209-w1"
    for bad in ("last-w3", "20261212-w1", "last-w0", "../x"):
        with pytest.raises(nqp.DecideError):
            nqp.resolve_window(lib, bad)


def test_decide_runs_as_a_script(vp_root: Path) -> None:
    lib, folder = window(vp_root, window_id="20261210-w1b",
                         data={**probe(), "window_id": "20261210-w1b"})
    proc = subprocess.run(
        [sys.executable, str(TOOLS_DIR / "nq_probe.py"), "decide", "--window", "last-w1",
         "--library", str(lib), "--home", str(vp_root / "home"), "--no-setting"],
        cwd=ENGINE_DIR, capture_output=True, text=True, timeout=120)
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.startswith("R4: cpu_int8")
    assert json.loads((folder / nqp.OUTPUT_FILE).read_text(encoding="utf-8"))["rule"] == "R4"
