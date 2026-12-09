"""textnorm.py: the vendored Whisper normaliser, WER and CER, and §17.7's failure classes
(SPEC §16.6, §17.7).

WER and CER cases are worked by hand below each case: the normalised words or characters, the
edit operations, and the ratio errors / reference units.
"""
from __future__ import annotations

import hashlib
import json
import random
import re

import jiwer
import pytest

from voxpop_engine import textnorm as tn


# --- provenance -------------------------------------------------------------------------------

def test_version_and_pin():
    assert tn.NORMALISER_VERSION == "whisper-en-1"
    assert re.fullmatch(r"[0-9a-f]{40}", tn.WHISPER_COMMIT)
    assert tn.WHISPER_TAG == "v20250625"
    assert all(re.fullmatch(r"[0-9a-f]{64}", h) for h in tn.UPSTREAM_SHA256.values())
    assert "Copyright (c) 2022 OpenAI" in tn.__doc__ and "MIT License" in tn.__doc__


def test_embedded_spelling_map_is_upstreams_english_json():
    # upstream's english.json is exactly json.dumps(map, indent=4), with no final newline
    blob = json.dumps(tn._ENGLISH_SPELLING, indent=4).encode()
    upstream = tn.UPSTREAM_SHA256["whisper/normalizers/english.json"]
    assert hashlib.sha256(blob).hexdigest() == upstream
    assert len(tn._ENGLISH_SPELLING) == 1739


_BANNER = "# " + "=" * 93 + "\n"
_BASIC_HEAD = "import re\nimport unicodedata\n\nimport regex\n\n"
_ENGLISH_HEAD = ("import json\nimport os\nimport re\nfrom fractions import Fraction\n"
                 "from typing import Iterator, List, Match, Optional, Union\n\n"
                 "from more_itertools import windowed\n\n"
                 "from .basic import remove_symbols_and_diacritics\n\n\n")
_UPSTREAM_INIT = (
    "    def __init__(self):\n"
    "        mapping_path = os.path.join(os.path.dirname(__file__), \"english.json\")\n"
    "        self.mapping = json.load(open(mapping_path))\n")
_VOXPOP_INIT = (
    "    def __init__(self):\n"
    "        # VoxPop: the map is embedded in this module, with one correction (see the top).\n"
    "        self.mapping = {**_ENGLISH_SPELLING, **_SPELLING_CORRECTIONS}\n")


def _vendored(source: str, name: str) -> str:
    start = source.index(f"{_BANNER}# Vendored: whisper/normalizers/{name} (after its imports)\n")
    body = source[start:].split(_BANNER, 3)[2]  # [before, title line, body, rest]
    return body.strip("\n") + "\n"


def test_vendored_code_is_upstream_byte_for_byte_but_the_documented_change():
    source = open(tn.__file__, encoding="utf-8").read()
    basic = _BASIC_HEAD + _vendored(source, "basic.py")
    english = _vendored(source, "english.py")
    assert english.count(_VOXPOP_INIT) == 1
    english = _ENGLISH_HEAD + english.replace(_VOXPOP_INIT, _UPSTREAM_INIT)
    for name, text in (("basic.py", basic), ("english.py", english)):
        digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
        assert digest == tn.UPSTREAM_SHA256[f"whisper/normalizers/{name}"], name


def test_the_one_spelling_correction():
    assert tn._ENGLISH_SPELLING["archaeology"] == "archeology</span>"  # upstream, kept verbatim
    assert tn._SPELLING_CORRECTIONS == {"archaeology": "archeology"}
    assert tn.normalise("Archaeology") == tn.normalise("archeology") == "archeology"


# --- the normaliser ---------------------------------------------------------------------------

@pytest.mark.parametrize("text, expected", [
    ("Hello, world!", "hello world"),
    ("  spaced \t out\n", "spaced out"),
    ("Colour me surprised!", "color me surprised"),                 # spelling map
    ("I can't go.", "i can not go"),                                  # contractions
    ("Mr. Smith's 2nd car cost $20 million.", "mister smith is 2nd car cost $20000000"),
    ("It was a bright cold day in April, and the clocks were striking thirteen.",
     "it was a bright cold day in april and the clocks were striking 13"),
    ("Um, I think so.", "i think so"),                                # fillers dropped
    ("one two three", "123"),                                         # Whisper's nominal digits
    ("nineteen eighty-four", "1984"),
    ("twenty-first century", "21st century"),
    ("fifty per cent", "50%"),
    ("two and a half hours", "2.5 hours"),
    ("Café naïve résumé", "cafe naive resume"),                       # diacritics dropped
    ("The year 2,024 was long.", "the year 2024 was long"),
    ("The end...", "the end"),                                        # no stray "." (VoxPop)
    ("Wait…what?", "wait what"),
    ("Hmm...", ""),
    ("", ""),
])
def test_normalise(text, expected):
    assert tn.normalise(text) == expected


def test_normalise_keeps_upstream_output_apart_from_edges_and_symbol_only_words():
    for text in ["Hello, world!", "Mr. Smith's 2nd car cost $20 million.", "Wait...what?",
                 "x < 3 and y > 2", "He (the doctor) left."]:
        upstream = tn._WHISPER_EN(text)
        assert tn.normalise(text) == " ".join(w for w in upstream.split() if w != ".")


def test_brackets_transcript_side_drops_them_expected_side_keeps_their_words():
    assert tn.normalise("He (the doctor) left.") == "he left"
    assert tn.normalise_expected("He (the doctor) left.") == "he the doctor left"
    assert tn.normalise("[Music] Hello there.") == "hello there"
    assert tn.normalise_expected("[sic] Hello there.") == "sic hello there"
    assert tn.normalise("x < 3 and y > 2") == "x 2"
    assert tn.normalise_expected("x < 3 and y > 2") == "x 3 and y 2"


def test_bad_input():
    with pytest.raises(TypeError):
        tn.normalise(None)
    with pytest.raises(TypeError):
        tn.normalise_expected(b"bytes")
    with pytest.raises(TypeError):
        tn.align("a", None)
    # a number past Python's 4,300-digit int limit: a clear, catchable error, not an assert
    with pytest.raises(tn.TextNormError):
        tn.normalise("1" * 5000)
    assert issubclass(tn.TextNormError, ValueError)


def test_number_words_never_crash_the_normaliser():
    vocab = ("o oh zero one two three five nine ten eleven nineteen twenty ninety hundred "
             "thousand million first second third twelfth twentieth thousands ones sixes "
             "twenties minus plus pound dollars cent cents per percent and double triple point "
             "a half 1 2 10 1.5 0 007 $5 £3 -4 % the").split()
    rng = random.Random(1609)
    for _ in range(3000):
        text = " ".join(rng.choice(vocab) for _ in range(rng.randint(1, 10)))
        out = tn.normalise(text)
        assert out == out.strip() and "  " not in out


# --- WER and CER, worked by hand ----------------------------------------------------------------

def test_identical_after_normalisation():
    # both sides -> "color me surprised doctor smith": no errors
    a = tn.compare("Colour me surprised, Dr. Smith!", "color me surprised doctor smith")
    assert a.ref == a.hyp == "color me surprised doctor smith"
    assert a.exact and a.wer == 0.0 and a.cer == 0.0 and a.diff() == []


def test_one_substitution():
    # ref: the cat sat on the mat (6 words, 17 letters + 5 spaces = 22 chars)
    # hyp: the cat sat on the hat -> 1 word substituted (mat/hat), 1 char substituted (m/h)
    a = tn.compare("The cat sat on the mat.", "the cat sat on the hat")
    assert (a.hits, a.substitutions, a.deletions, a.insertions) == (5, 1, 0, 0)
    assert a.wer == pytest.approx(1 / 6) and a.ref_chars == 22
    assert a.char_errors == 1 and a.cer == pytest.approx(1 / 22)
    assert not a.exact
    assert a.diff() == [{"op": "substitute", "expected": "mat", "heard": "hat",
                         "ref_start": 5, "ref_end": 6, "hyp_start": 5, "hyp_end": 6}]


def test_deletion_and_insertion():
    # ref: it was a bright cold day in april   (8 words)
    # hyp: it was a bright day in april too    (8 words)
    # cheapest: delete "cold", insert "too" = 2 errors; WER = 2 / 8
    a = tn.compare("It was a bright cold day in April.", "It was a bright day in April, too.")
    assert (a.substitutions, a.deletions, a.insertions) == (0, 1, 1)
    assert a.wer == 0.25
    assert [(d["op"], d["expected"], d["heard"]) for d in a.diff()] == [
        ("delete", "cold", ""), ("insert", "", "too")]


def test_spaces_count_as_characters():
    # words: "black bird" vs "blackbird": no word matches -> 1 substitution + 1 deletion = 2 / 2
    # chars: "black bird" (10, with its space) vs "blackbird": delete the space -> 1 / 10
    a = tn.compare("Black bird.", "blackbird")
    assert a.word_errors == 2 and a.wer == 1.0
    assert a.ref_chars == 10 and a.char_errors == 1 and a.cer == 0.1


def test_kitten_sitting():
    # the classic: k->s, e->i, insert g = 3 char edits over 6 chars; one word substituted
    a = tn.compare("Kitten", "sitting")
    assert a.wer == 1.0 and a.cer == 0.5
    assert (a.char_substitutions, a.char_deletions, a.char_insertions) == (2, 0, 1)


def test_wer_can_exceed_one():
    # ref: yes (1 word); hyp: yes yes yes -> 2 insertions; WER = 2 / 1
    a = tn.compare("Yes.", "Yes, yes, yes.")
    assert a.insertions == 2 and a.wer == 2.0


def test_normaliser_differences_are_not_errors():
    # "twenty dollars" and "$20" -> "$20"; "2nd" and "second" -> "2nd"; Mr. -> mister
    a = tn.compare("Mr. Smith paid twenty dollars on the 2nd of May.",
                   "Mister Smith paid $20 on the second of May")
    assert a.ref == "mister smith paid $20 on the 2nd of may" and a.exact and a.wer == 0.0


def test_brackets_and_ellipses_in_comparison():
    assert tn.compare("He (the doctor) left.", "He, the doctor, left.").exact
    assert tn.compare("Hello there.", "(laughs) Hello there.").exact
    assert tn.compare("The end...", "The end.").exact
    assert tn.compare_transcripts("(laughs) Hi there", "Hi there.").exact


def test_empty_texts():
    a = tn.compare("", "")
    assert a.exact and a.wer == 0.0 and a.cer == 0.0 and a.chunks == ()
    # nothing expected, something heard: undefined (None), not jiwer's bare insertion count
    b = tn.compare("Hmm.", "Yes")
    assert b.ref == "" and b.insertions == 1 and b.wer is None and b.cer is None
    # something expected, nothing heard: every unit deleted
    c = tn.compare("Hello there.", "")
    assert c.deletions == 2 and c.wer == 1.0 and c.ref_chars == 11 and c.cer == 1.0


def test_matches_jiwer_measures_when_the_reference_is_not_empty():
    pairs = [("the cat sat on the mat", "the cat sat on the hat"),
             ("it was a bright cold day in april", "it was a bright day in april too"),
             ("black bird", "blackbird"), ("a b c d e", "e d c b a"), ("hello", "")]
    for ref, hyp in pairs:
        a = tn.align(ref, hyp)
        assert a.wer == pytest.approx(jiwer.wer(ref, hyp))
        assert a.cer == pytest.approx(jiwer.cer(ref, hyp))


def test_pooled_divides_total_errors_by_total_reference_units():
    # 1 error / 6 words + 2 errors / 2 words -> 3 / 8 (not the mean 7/12)
    # 1 char / 22 chars + 1 char / 10 chars  -> 2 / 32
    a = tn.compare("The cat sat on the mat.", "the cat sat on the hat")
    b = tn.compare("Black bird.", "blackbird")
    p = tn.pooled([a, b])
    assert p["wer"] == 0.375 and p["cer"] == 0.0625
    assert (p["items"], p["ref_words"], p["word_errors"], p["ref_chars"], p["char_errors"]) == (
        2, 8, 3, 32, 2)
    assert tn.pooled([])["wer"] == 0.0
    assert tn.pooled([tn.compare("Hmm.", "yes")])["wer"] is None


def test_summary_is_json_ready():
    s = tn.compare("The cat sat on the mat.", "the cat sat on the hat").summary()
    assert json.loads(json.dumps(s)) == s
    assert s["normaliser"] == "whisper-en-1" and s["expected_words"] == 6 and s["heard_words"] == 6


# --- §17.7 failure classes ----------------------------------------------------------------------

def _ref(n: int) -> list[str]:
    return [f"w{i:03d}" for i in range(n)]


def _junk(n: int) -> list[str]:
    return [f"x{i:03d}" for i in range(n)]


def _fail(ref: list[str], hyp: list[str]) -> tn.Failures:
    return tn.failures(tn.align(" ".join(ref), " ".join(hyp)))


def test_skip_is_ten_consecutive_deleted_words():
    ref = _ref(40)
    f = _fail(ref, ref[:10] + ref[20:])           # 10 deleted, WER 0.25
    assert f.classes == ["skip"] and len(f.skips) == 1
    assert (f.skips[0].ref_start, f.skips[0].ref_end, f.skips[0].deletions) == (10, 20, 10)
    assert _fail(ref, ref[:10] + ref[19:]).classes == []          # 9 deleted
    # 5 + 5 deleted, split by a correctly heard word: not consecutive
    assert _fail(ref, ref[:10] + ref[15:16] + ref[21:]).classes == []


def test_skip_counts_deletions_across_a_substitution_in_the_same_stretch():
    # 11 words heard as one wrong word: 1 substitution + 10 deletions with no hit between them
    ref = _ref(40)
    f = _fail(ref, ref[:10] + ["zzz"] + ref[21:])
    assert f.skips and f.skips[0].substitutions == 1 and f.skips[0].deletions == 10


def test_hallucination_is_twenty_consecutive_substituted_or_inserted_words():
    ref = _ref(100)
    f = _fail(ref, ref[:50] + _junk(20) + ref[50:])                # 20 inserted, WER 0.2
    assert f.classes == ["hallucination"] and f.hallucinations[0].insertions == 20
    assert _fail(ref, ref[:50] + _junk(19) + ref[50:]).classes == []
    # 10 words replaced by 20 junk words: 10 substituted + 10 inserted
    g = _fail(ref, ref[:50] + _junk(20) + ref[60:])
    h = g.hallucinations[0]
    assert g.classes == ["hallucination"] and (h.substitutions, h.insertions) == (10, 10)


def test_catastrophic_is_wer_above_030():
    ref = _ref(10)
    assert _fail(ref, ref[:7]).catastrophic is False               # 3 / 10 = 0.30: not above
    assert _fail(ref, ref[:6]).classes == ["catastrophic"]          # 4 / 10
    big = _ref(100)
    assert _fail(big, big[:70]).catastrophic is False               # 30 / 100, compared exactly
    assert _fail(big, big[:70]).classes == ["skip"]
    assert tn.failures(tn.compare("Hmm.", "yes")).catastrophic      # undefined WER
    assert not tn.failures(tn.compare("", "")).failed


def test_one_stretch_can_be_skip_and_hallucination():
    # 30 words heard as 20 junk words: 20 substitutions + 10 deletions; WER 30 / 40
    ref = _ref(40)
    f = _fail(ref, ref[:5] + _junk(20) + ref[35:])
    d = f.to_dict()
    assert json.loads(json.dumps(d)) == d
    assert d["classes"] == ["skip", "hallucination", "catastrophic"]
    assert d["skips"] == d["hallucinations"] == [{
        "ref_start": 5, "ref_end": 35, "hyp_start": 5, "hyp_end": 25,
        "substitutions": 20, "deletions": 10, "insertions": 0}]
    # 15 words heard as 25 junk words: 15 substitutions + 10 insertions, nothing deleted
    g = _fail(_ref(20), _ref(5) + _junk(25))
    assert g.classes == ["hallucination", "catastrophic"]
