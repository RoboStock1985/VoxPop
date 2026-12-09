"""NQ gate v0, judge records and NQ check rows (SPEC §16.3, §16.5, §16.12 T0, §12.7 item 4, §13.3.6).

Fakes only: fixture word rows, and the fake TTS and fake ASR in process. Nothing loads a judge.
"""
from __future__ import annotations

import hashlib
import itertools
import json
from types import SimpleNamespace

import pytest

from voxpop_engine import audio, nq, records, states
from voxpop_engine import fake_asr as A
from voxpop_engine import fake_tts as T
from voxpop_engine import faults as faults_mod
from voxpop_engine.ids import canonical_json, derived_id, new_id
from voxpop_engine.protocol import HostError

EXPECTED = "It was a bright cold day in April."
JM = "faster-whisper-large-v3"            # the judge's model key
TTS_MODEL = "chatterbox-en"
LINE = "It was a bright cold day in April. The clocks were striking thirteen."
FAST = {"VOXPOP_FAKE_SEC_PER_SEC": "0"}
NOW = "2026-12-09T10:00:00.000Z"


def W(*items, p=0.95):
    """Word rows (§8.9.2) from ``(word, start_s, end_s)``."""
    return [{"word": w, "start_s": s, "end_s": e, "probability": p} for w, s, e in items]


PASS_ROWS = W(("It", 0.15, 0.27), ("was", 0.34, 0.5), ("a", 0.57, 0.62), ("bright", 0.69, 1.0),
              ("cold", 1.07, 1.4), ("day", 1.47, 1.7), ("in", 1.77, 1.88), ("April.", 1.95, 2.4))
# §16.10 keeps words exactly as the worker returned them: leading spaces, case and punctuation
RAW_ROWS = W((" it", 0.15, 0.27), (" WAS", 0.34, 0.5), (" a", 0.57, 0.62), (" bright,", 0.69, 1.0),
             (" cold", 1.07, 1.4), (" day", 1.47, 1.7), (" in", 1.77, 1.88), (" april", 1.95, 2.4))
MISHEARD_ROWS = [dict(w, word="old") if w["word"] == "cold" else w for w in PASS_ROWS]
# "cold" ends at 2.1 and "day" starts at 4.1: 4.1 - 2.1 is 1.9999999999999996 in floats, 2.0 s really
GAP_ROWS = W(("It", 0.15, 0.27), ("was", 0.34, 0.5), ("a", 0.57, 0.62), ("bright", 0.69, 1.0),
             ("cold", 1.07, 2.1), ("day", 4.1, 4.3), ("in", 4.37, 4.48), ("April.", 4.55, 5.0))
NEAR_GAP_ROWS = [dict(w, start_s=4.09) if w["word"] == "day" else w for w in GAP_ROWS]


# -- gate v0 on fixture word rows (§16.5) ------------------------------------------------------

def test_pass_on_matching_rows():
    v = nq.gate_v0(EXPECTED, PASS_ROWS, vad_speech_s=2.2, duration_s=2.6)
    assert v.state == "pass" and v.reasons == () and v.codes == [] and v.gate == "v0"
    assert v.transcript == "It was a bright cold day in April."
    assert v.words == tuple(PASS_ROWS)
    f = v.figures
    assert set(f) == set(nq.FIGURES)
    assert f["normaliser"] == "whisper-en-1" and f["wer"] == 0.0 and f["cer"] == 0.0
    assert f["expected_words"] == 8 and f["heard_words"] == 8 and f["hits"] == 8
    assert f["max_gap_s"] == 0.07 and f["vad_speech_s"] == 2.2 and f["qc_flags"] == []


def test_pass_normalises_both_sides_and_trims_leading_spaces():
    v = nq.gate_v0(EXPECTED, RAW_ROWS)
    assert v.state == "pass", v.reasons
    assert v.transcript == "it WAS a bright, cold day in april"       # no leading-space joins
    assert v.words[0]["word"] == " it"                                 # rows kept as given
    for expected, heard in [("The colour of the sky.", "The color of the sky"),
                            ("He was twenty-one.", "He was 21."),
                            ("Mr. Smith arrived.", "Mister Smith arrived")]:
        rows = W(*[(w, i * 0.5, i * 0.5 + 0.3) for i, w in enumerate(heard.split())])
        assert nq.gate_v0(expected, rows).state == "pass", (expected, heard)


def test_listen_mismatch_carries_the_word_diff():
    v = nq.gate_v0(EXPECTED, MISHEARD_ROWS)
    assert v.state == "listen" and v.codes == ["mismatch"]
    assert v.reasons[0]["diff"] == [{"op": "substitute", "expected": "cold", "heard": "old",
                                     "ref_start": 4, "ref_end": 5, "hyp_start": 4, "hyp_end": 5}]
    # hand-worked: 1 of 8 words; "cold" -> "old" is 1 edit in "it was a bright cold day in april" (33)
    assert v.figures["wer"] == pytest.approx(1 / 8) and v.figures["cer"] == pytest.approx(1 / 33)
    assert v.figures["substitutions"] == 1 and v.figures["heard_words"] == 8


@pytest.mark.parametrize("expected, heard, wer, cer", [
    # "the" -> "a": 1 of 6 words; 3 character edits over "the cat sat on the mat" (22)
    ("The cat sat on the mat.", "the cat sat on a mat", 1 / 6, 3 / 22),
    # "cold" dropped: 1 of 8 words; "cold " is 5 of 33 characters
    (EXPECTED, "It was a bright day in April.", 1 / 8, 5 / 33),
    # one word inserted: 1 of 4 words; " big" is 4 of 16 characters ("the dog ran home")
    ("The dog ran home.", "the big dog ran home", 1 / 4, 4 / 16),
])
def test_wer_and_cer_hand_worked(expected, heard, wer, cer):
    rows = W(*[(w, i * 0.4, i * 0.4 + 0.3) for i, w in enumerate(heard.split())])
    v = nq.gate_v0(expected, rows)
    assert v.state == "listen" and v.codes == ["mismatch"]
    assert v.figures["wer"] == pytest.approx(wer) and v.figures["cer"] == pytest.approx(cer)


def test_listen_gap_at_two_seconds_and_pass_just_below():
    assert 4.1 - 2.1 < 2.0                       # why gaps are rounded to 1 µs first
    v = nq.gate_v0(EXPECTED, GAP_ROWS)
    assert v.state == "listen" and v.codes == ["gap"]
    assert v.reasons[0] == {"code": "gap", "max_gap_s": 2.0,
                            "gaps": [{"after_word": 4, "start_s": 2.1, "end_s": 4.1, "gap_s": 2.0}]}
    assert v.figures["max_gap_s"] == 2.0 and v.figures["wer"] == 0.0
    near = nq.gate_v0(EXPECTED, NEAR_GAP_ROWS)
    assert near.state == "pass" and near.figures["max_gap_s"] == 1.99


def test_gaps_ignore_lead_and_tail_silence_and_overlaps():
    rows = W(("It", 3.0, 3.2), ("was", 3.1, 3.3), ("a", 3.35, 3.4), ("bright", 3.45, 3.7),
             ("cold", 3.75, 4.0), ("day", 4.05, 4.3), ("in", 4.35, 4.4), ("April.", 4.45, 4.9))
    v = nq.gate_v0(EXPECTED, rows, duration_s=9.0)         # 3 s before the first word, 4 s after
    assert v.state == "pass" and v.figures["max_gap_s"] == 0.05


def test_listen_nothing_heard():
    v = nq.gate_v0(EXPECTED, [])
    assert v.state == "listen" and v.codes == ["mismatch", "nothing_heard"]
    assert v.transcript == "" and v.figures["heard_words"] == 0 and v.figures["wer"] == 1.0
    assert v.figures["max_gap_s"] is None
    dots = nq.gate_v0(EXPECTED, W(("...", 0.5, 1.5)))      # Whisper's dots for silence
    assert dots.codes == ["mismatch", "nothing_heard"] and dots.transcript == "..."
    alone = nq.gate_v0("", [])                              # nothing expected, nothing heard
    assert alone.state == "listen" and alone.codes == ["nothing_heard"]


def test_listen_qc_flag():
    v = nq.gate_v0(EXPECTED, PASS_ROWS, qc_flags=["clipping"])
    assert v.state == "listen" and v.codes == ["qc"]
    assert v.reasons[0] == {"code": "qc", "flags": ["clipping"]}
    assert v.figures["qc_flags"] == ["clipping"] and v.figures["wer"] == 0.0


def test_listen_gives_every_reason_that_applies():
    rows = [dict(w, word="old") if w["word"] == "cold" else w for w in GAP_ROWS]
    v = nq.gate_v0(EXPECTED, rows, qc_flags=("encode_gain", "clipping", "clipping"))
    assert v.state == "listen" and v.codes == ["mismatch", "gap", "qc"]
    assert v.reasons[2]["flags"] == ["clipping", "encode_gain"]
    v = nq.gate_v0(EXPECTED, [], qc_flags=["silent"])
    assert v.codes == ["mismatch", "nothing_heard", "qc"]
    assert nq.LISTEN_REASONS == ("mismatch", "gap", "nothing_heard", "qc")


def test_unnormalisable_transcript_is_listen_not_pass():
    v = nq.gate_v0(EXPECTED, W(("1" * 5000, 0.2, 1.0)))
    assert v.state == "listen" and v.codes == ["mismatch"]
    assert v.reasons[0]["diff"] is None and "normalise" in v.reasons[0]["error"]
    assert v.figures["wer"] is None and v.figures["heard_words"] == 1


@pytest.mark.parametrize("rows, duration", [
    (None, None),
    ("It was", None),
    (W(("It", float("nan"), 0.3)), None),
    (W(("It", 0.5, 0.3)), None),
    (W(("It", -0.1, 0.3)), None),
    (W(("It", 0.5, 0.6), ("was", 0.4, 0.7)), None),
    (W(("It", 0.5, 2.11)), 2.0),
    (W(("It", 0.1, 0.3), p=1.5), None),
    (W(("It", 0.1, 0.3), p=True), None),
    ([{"start_s": 0.1, "end_s": 0.3, "probability": 0.9}], None),
    ([{"word": 7, "start_s": 0.1, "end_s": 0.3, "probability": 0.9}], None),
    (PASS_ROWS, float("inf")),
])
def test_unusable_rows_are_not_run(rows, duration):
    v = nq.gate_v0(EXPECTED, rows, duration_s=duration)
    assert v.state == "not_run" and v.codes == ["bad_output"] and v.reasons[0]["message"]
    assert v.transcript is None and v.words == ()
    assert set(v.figures) == set(nq.FIGURES) and all(x is None for x in v.figures.values())


def test_word_ending_inside_the_slack_is_fine():
    assert nq.gate_v0("It", W(("It", 0.5, 2.1)), duration_s=2.0).state == "pass"
    assert nq.gate_v0(EXPECTED, PASS_ROWS, vad_speech_s=float("nan")).codes == ["bad_output"]


def test_gate_v0_result_reads_the_asr_document():
    v = nq.gate_v0_result(EXPECTED, asr_doc(PASS_ROWS, speech=2.25))
    assert v.state == "pass" and v.figures["vad_speech_s"] == 2.25
    assert nq.gate_v0_result(EXPECTED, dict(asr_doc(PASS_ROWS), vad=None)).figures["vad_speech_s"] is None
    flat = {k: v for k, v in asr_doc(PASS_ROWS).items() if k != "vad"} | {"vad_speech_s": 2.0}
    assert nq.gate_v0_result(EXPECTED, flat).figures["vad_speech_s"] == 2.0
    for bad in (None, {"kind": "tts_result"}, dict(asr_doc(PASS_ROWS), words=None),
                dict(asr_doc(PASS_ROWS), duration=1.0)):
        assert nq.gate_v0_result(EXPECTED, bad).codes == ["bad_output"]


def test_not_run_reasons_and_error_codes():
    for code in nq.NOT_RUN_REASONS:
        v = nq.not_run(code, "why")
        assert v.state == "not_run" and v.reasons == ({"code": code, "message": "why", "error": None},)
    with pytest.raises(ValueError):
        nq.not_run("retry")
    cases = {"exited": "worker_crashed", "hung": "timeout", "lease_timeout": "timeout",
             "not_installed": "worker_unavailable", "start_timeout": "worker_unavailable",
             "env_mismatch": "worker_unavailable", "cuda_at_start": "worker_unavailable",
             "load": "load_failed", "not_loaded": "load_failed", "bad_output": "bad_output",
             "internal": "transcribe_failed", "bad_request": "transcribe_failed",
             "oom": "transcribe_failed", "cuda": "transcribe_failed",
             "unreadable": "unreadable", "timeout": "timeout", "something_new": "transcribe_failed"}
    for error, code in cases.items():
        v = nq.not_run_for_error(error, "m")
        assert v.state == "not_run" and v.codes == [code] and v.reasons[0]["error"] == error, error
    assert len(nq.not_run("timeout", "x" * 5000).reasons[0]["message"]) == nq.MESSAGE_MAX


def test_gate_v0_never_gives_retry():
    verdicts = [nq.gate_v0(EXPECTED, rows, qc_flags=q)
                for rows in (PASS_ROWS, RAW_ROWS, MISHEARD_ROWS, GAP_ROWS, NEAR_GAP_ROWS, [], None)
                for q in ((), ("clipping",))]
    verdicts += [nq.not_run_for_error(e) for e in ("exited", "hung", "internal")]
    assert {v.state for v in verdicts} == set(nq.OUTCOMES) and "retry" not in nq.OUTCOMES
    with pytest.raises(ValueError):
        nq.check_row(check_id=new_id("n"), take_id=new_id("t"), judge_id="j_" + "0" * 16,
                     verdict=nq.Verdict("retry"), expected=EXPECTED, finished_at=NOW)


# -- the engine's QC flags ------------------------------------------------------------------------

def test_qc_flags_from_qc_json():
    assert nq.QC_CLIP_MAX_SAMPLES == audio.CLIP_MAX_SAMPLES
    assert nq.qc_flags(None) == [] and nq.qc_flags("{}") == []
    writer = {"dc_offset": 0.002, "silence_frac": 0.31, "encode_gain_db": 0.0, "fault": "garble",
              "passes": []}
    assert nq.qc_flags(writer) == [] and nq.qc_flags(canonical_json(writer)) == []
    assert nq.qc_flags(dict(writer, encode_gain_db=-1.2, passes=["encode_gain"])) == ["encode_gain"]
    assert nq.qc_flags({"passes": ["encode_gain"]}) == ["encode_gain"]
    assert nq.qc_flags({"gain_db": -0.5, "clipped_samples": 0, "peak_dbfs": -0.1}) == ["encode_gain"]
    assert nq.qc_flags({"clipped_samples": 10}) == []
    assert nq.qc_flags({"clipped_samples": 11}) == ["clipping"]
    assert nq.qc_flags({"flags": ["dc_offset", "clipping"], "clipped_samples": 50}) == ["clipping", "dc_offset"]
    with pytest.raises(TypeError):
        nq.qc_flags({"flags": "clipping"})
    with pytest.raises(ValueError):
        nq.qc_flags("[]")
    with pytest.raises(ValueError):
        nq.gate_v0(EXPECTED, PASS_ROWS, qc_flags=[""])


# -- gate v0 on fake faults (§16.12 T0, §9.5.3) --------------------------------------------------

@pytest.fixture
def fakes(vp_root):
    tts = T.FakeTts(vp_root / "home", env=FAST, sleep=lambda s: None)
    tts.load(TTS_MODEL)
    asr = A.FakeAsr(vp_root / "home", env=FAST, sleep=lambda s: None)
    n = itertools.count()

    def take(*names, text=LINE):
        faults = faults_mod.normalise_faults([{"name": f} for f in names])
        return tts.generate(TTS_MODEL, text, params={"seed": 7}, faults=faults,
                            out_path=vp_root / "out" / f"t{next(n)}.wav")

    def judge(res, text=LINE, qc=(), asr_faults=()):
        doc = asr.transcribe(res.wav_path, model_key=JM, faults=[{"name": f} for f in asr_faults])
        return nq.gate_v0_result(text, doc, qc_flags=qc), doc

    return SimpleNamespace(take=take, judge=judge, asr=asr, root=vp_root)


@pytest.mark.parametrize("fault, codes", [
    (None, []),
    ("garble", ["mismatch"]),
    ("truncate", ["mismatch"]),
    ("gap", ["gap"]),
    ("insert", ["mismatch"]),
    ("repeat", ["mismatch"]),
    ("silent", ["mismatch", "nothing_heard"]),
])
def test_fake_faults(fakes, fault, codes):
    v, doc = fakes.judge(fakes.take(*([fault] if fault else [])))
    assert v.state == ("pass" if not codes else "listen") and v.codes == codes
    assert nq.judge_from_report(doc["judge"]) == nq.fake_judge(JM)
    f = v.figures
    if fault == "garble":
        assert [d["op"] for d in v.reasons[0]["diff"]] == ["substitute"] and f["substitutions"] == 1
    elif fault == "truncate":
        assert f["deletions"] > 0 and f["insertions"] == f["substitutions"] == 0
    elif fault == "insert":
        assert f["insertions"] == 3 and f["deletions"] == f["substitutions"] == 0
    elif fault == "gap":
        assert f["max_gap_s"] >= 2.5 and f["wer"] == 0.0
    elif fault is None:
        assert f["wer"] == 0.0 and f["max_gap_s"] < nq.GAP_S and f["vad_speech_s"] > 0


def test_fake_asr_faults(fakes):
    res = fakes.take()
    assert fakes.judge(res, asr_faults=["deaf"])[0].codes == ["mismatch", "nothing_heard"]
    assert fakes.judge(res, asr_faults=["mishear"])[0].codes == ["mismatch"]


def test_clipped_take_is_listen_through_the_engine_qc(fakes):
    clean, clipped = fakes.take(), fakes.take("clip")
    for res, flags, codes in ((clean, [], []), (clipped, ["clipping"], ["qc"])):
        qc = {"clipped_samples": audio.analyze(res.samples, res.sample_rate)["clipped_samples"]}
        assert nq.qc_flags(qc) == flags
        assert fakes.judge(res, qc=nq.qc_flags(qc))[0].codes == codes


def test_worker_failures_are_not_run(fakes):
    res = fakes.take()
    with pytest.raises(HostError) as err:
        fakes.judge(res, asr_faults=["asr_fail"])
    v = nq.not_run_for_error(err.value.code, str(err.value))
    assert v.state == "not_run" and v.codes == ["transcribe_failed"] and v.reasons[0]["error"] == "internal"
    # the worker process dying mid-check is the client's `exited` (§8.12.2): a crash
    v = nq.not_run_for_error("exited", "nq worker exited (signal 9); last stderr line: ...")
    assert v.state == "not_run" and v.codes == ["worker_crashed"]
    # `hot`: the writer gains the take down, so the fake ASR no longer knows its samples
    hot = fakes.take("hot")
    flac = fakes.root / "out" / "hot.flac"
    qc = audio.encode_take(hot.wav_path, flac, fault="hot")["qc"]
    assert nq.qc_flags(qc) == ["encode_gain"]
    with pytest.raises(HostError) as err:
        fakes.asr.transcribe(flac, model_key=JM)
    assert nq.not_run_for_error(err.value.code, str(err.value)).codes == ["transcribe_failed"]


# -- judges (§16.3) -----------------------------------------------------------------------------

REAL_CPU = {"asr": "faster-whisper", "asr_version": "1.2.1", "ctranslate2_version": "4.9.2",
            "model_key": JM, "model_rev": "edaa852ec7e145841d8ffdb056a99866b5f0a478",
            "device": "cpu", "compute_type": "int8", "cpu_threads": 8, "gpu_name": None,
            "cublas_version": None, "cudnn_version": None, "onnxruntime_version": "1.20.1",
            "av_version": "14.0.1", "settings": {"beam_size": 5, "word_timestamps": True,
                                                 "random_seed": 0}, "input": "take_file"}
REAL_GPU = dict(REAL_CPU, device="cuda", compute_type="float16", cpu_threads=None,
                gpu_name="NVIDIA GeForce RTX 5090", cublas_version="12.8.4.1",
                cudnn_version="9.10.2.21")
CPU_CHANGES = {"asr": "whisper.cpp", "asr_version": "1.2.2", "ctranslate2_version": "4.9.3",
               "model_key": "faster-whisper-large-v3-turbo", "model_rev": "f" * 40,
               "compute_type": "int8_float32", "cpu_threads": 4, "onnxruntime_version": "1.20.2",
               "av_version": "14.0.2", "settings": {"beam_size": 1, "word_timestamps": True,
                                                    "random_seed": 0},
               "input": "pcm_16k"}
GPU_CHANGES = {"gpu_name": "NVIDIA GeForce RTX 4090", "cublas_version": "12.8.4.2",
               "cudnn_version": "9.10.2.22"}


def test_fake_judge_is_the_fake_asr_report():
    rec = nq.judge_from_report(A.judge_dict(JM))
    assert rec == nq.fake_judge(JM) and list(rec) == sorted(nq.JUDGE_FIELDS)
    assert rec["asr"] == "fake" and rec["device"] == "fake" and rec["model_rev"] == "0" * 40
    jid = nq.judge_id(rec)
    assert jid.startswith("j_") and len(jid) == 18 and jid == derived_id("j", rec)


def test_equal_fields_give_one_id():
    shuffled = dict(reversed(list(REAL_CPU.items())))
    shuffled["settings"] = dict(reversed(list(REAL_CPU["settings"].items())))
    assert nq.judge_id(shuffled) == nq.judge_id(REAL_CPU) == nq.judge_id(nq.judge_record(REAL_CPU))
    assert nq.judge_id(nq.fake_judge(JM)) == nq.judge_id(nq.judge_from_report(A.judge_dict(JM)))


def test_any_field_change_gives_a_new_id():
    assert set(CPU_CHANGES) | set(GPU_CHANGES) | {"device"} == set(nq.JUDGE_FIELDS)
    records_ = [REAL_CPU, REAL_GPU]
    records_ += [dict(REAL_CPU, **{k: v}) for k, v in CPU_CHANGES.items()]
    records_ += [dict(REAL_GPU, **{k: v}) for k, v in GPU_CHANGES.items()]
    threadless = dict(REAL_CPU, cpu_threads=None)
    records_ += [threadless, dict(threadless, device="cuda")]   # the device alone
    ids = [nq.judge_id(r) for r in records_]
    assert len(set(ids)) == len(ids)


def test_fake_and_real_ids_never_collide():
    keys = [JM, "faster-whisper-large-v3-turbo", "parakeet-tdt-0.6b-v2", "fake"]
    fake = {nq.judge_id(nq.fake_judge(k)) for k in keys}
    real = {nq.judge_id(dict(r, model_key=k)) for k in keys for r in (REAL_CPU, REAL_GPU)}
    none = {nq.judge_id(nq.no_judge(k, p)) for k in keys for p in nq.PLACEMENTS}
    assert len(fake) == len(keys) and len(real) == 2 * len(keys) and len(none) == 2 * len(keys)
    assert not fake & real and not fake & none and not real & none
    # a real judge can't be dressed as the fake, nor the fake as a real one
    with pytest.raises(nq.JudgeError):
        nq.judge_record(dict(REAL_CPU, asr="fake"))
    with pytest.raises(nq.JudgeError):
        nq.judge_record(dict(nq.fake_judge(JM), device="cpu"))
    with pytest.raises(nq.JudgeError):
        nq.judge_from_report(dict(A.judge_dict(JM), device="cpu"))


@pytest.mark.parametrize("change", [
    {"cpu_threads": 0}, {"cpu_threads": True}, {"cpu_threads": 2.0}, {"device": "tpu"},
    {"gpu_name": "NVIDIA GeForce RTX 5090"}, {"cudnn_version": "9.1"}, {"model_rev": None},
    {"asr": ""}, {"model_key": None}, {"settings": []}, {"settings": {"t": float("nan")}},
    {"asr_version": 1}, {"input": None},
])
def test_judge_record_refusals(change):
    with pytest.raises(nq.JudgeError):
        nq.judge_record(dict(REAL_CPU, **change))


def test_judge_record_field_set_is_exact():
    with pytest.raises(nq.JudgeError):
        nq.judge_record({k: v for k, v in REAL_CPU.items() if k != "av_version"})
    with pytest.raises(nq.JudgeError):
        nq.judge_record(dict(REAL_CPU, beam_size=5))
    with pytest.raises(nq.JudgeError):
        nq.judge_record(dict(REAL_GPU, cpu_threads=8))          # CUDA: cpu_threads null
    with pytest.raises(nq.JudgeError):
        nq.judge_record(["asr"])                                # type: ignore[arg-type]
    assert nq.judge_record(REAL_GPU)["gpu_name"] == "NVIDIA GeForce RTX 5090"


def test_judge_from_report_shapes():
    assert nq.judge_from_report(REAL_CPU) == nq.judge_record(REAL_CPU)
    old = {"model_key": JM, "model_rev": "a" * 40, "runtime": "faster-whisper",
           "runtime_version": "1.2.1", "ctranslate2": "4.9.2", "compute_type": "float16",
           "device": "cuda", "cuda_build": "12.8", "cudnn": "9.10", "settings": {"beam_size": 5}}
    rec = nq.judge_from_report(old)
    assert rec["asr"] == "faster-whisper" and rec["asr_version"] == "1.2.1"
    assert rec["ctranslate2_version"] == "4.9.2" and rec["cublas_version"] == "12.8"
    assert rec["cudnn_version"] == "9.10" and rec["input"] == "take_file" and rec["cpu_threads"] is None
    cpu = nq.judge_from_report(dict(old, device="cpu", compute_type="int8"))
    assert cpu["cublas_version"] is None and cpu["cudnn_version"] is None
    with pytest.raises(nq.JudgeError):
        nq.judge_from_report(dict(old, extra=1))
    with pytest.raises(nq.JudgeError):
        nq.judge_from_report({k: v for k, v in old.items() if k != "cudnn"})


def test_no_judge_marks_a_check_that_never_reached_a_worker():
    rec = nq.no_judge(JM, "cpu_int8")
    assert rec["asr"] == "none" and rec["device"] == "cpu" and rec["compute_type"] == "int8"
    assert rec["model_rev"] is None
    assert nq.no_judge(JM, "gpu_fp16")["device"] == "cuda"
    with pytest.raises(nq.JudgeError):
        nq.no_judge(JM, "tpu_int4")


def test_store_judge_once(db):
    a = nq.store_judge(db, REAL_CPU)
    assert nq.store_judge(db, dict(reversed(list(REAL_CPU.items())))) == a == nq.judge_id(REAL_CPU)
    assert nq.store_judge(db, A.judge_dict(JM)) == nq.judge_id(nq.fake_judge(JM)) != a
    rows = db.read("SELECT id, config_json FROM judges ORDER BY id")
    assert len(rows) == 2
    assert {r["id"]: r["config_json"] for r in rows}[a] == canonical_json(nq.judge_record(REAL_CPU))


# -- check rows (§12.4.5, §12.7 item 4, §13.3.6) ---------------------------------------------------

def sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def asr_doc(words, *, duration=2.6, speech=2.2, judge=None):
    """An ``asr.transcribe`` result document (§8.9.2) around fixture word rows."""
    return {"schema": 1, "kind": "asr_result", "req_id": "w_0123456789abcdef:1", "model_key": JM,
            "judge": judge or A.judge_dict(JM), "language": "en", "duration": duration,
            "text": " ".join(w["word"].strip() for w in words), "words": words,
            "segments": [{"start_s": 0.0, "end_s": 2.4, "text": EXPECTED, "avg_logprob": -0.1,
                          "no_speech_prob": 0.01, "compression_ratio": 1.1, "temperature": 0.0}],
            "vad": {"speech_s": speech, "intervals": [[0.15, 2.4]]}}


def recipe():
    return {"schema": 1, "engine_key": "fake", "model_key": None, "model_rev": None,
            "weights_sha256": None, "provider_model_id": None, "host_key": "fake",
            "host_version": "0.1+fake.1", "patch_set": None, "env_key": "fake",
            "env_lock_sha256": None, "runtime": None, "device": "cpu", "precision": "fp32",
            "voice_id": None, "voice_ref_sha256": None, "provider_voice_id": None, "params": {},
            "sample_rate": 24000, "fake": True}


def make_take(db, text=EXPECTED, qc=None, dispatch=True):
    """A Booth line with one take (through the generate completion) and its queued check item,
    dispatched once unless ``dispatch`` is false."""
    pid, cid = records.ensure_booth(db)
    sid, wid = new_id("s"), new_id("w")
    with db.write() as cx:
        pos = cx.execute("SELECT COALESCE(MAX(position), 0) + 1 FROM segments WHERE chapter_id = ?",
                         (cid,)).fetchone()[0]
        cx.execute("INSERT INTO segments (id, chapter_id, position, created_at, updated_at)"
                   " VALUES (?,?,?,?,?)", (sid, cid, pos, NOW, NOW))
        cx.execute("INSERT INTO segment_texts (segment_id, text_rev, manuscript_text, spoken_text,"
                   " spoken_sha256, reason, created_at) VALUES (?,1,?,?,?,'new',?)",
                   (sid, text, text, sha(text), NOW))
        cx.execute("INSERT INTO work_items (id, kind, lane, status, origin, reason, seq, project_id,"
                   " chapter_id, segment_id, text_rev, attempt, seed, engine_key, created_at,"
                   " updated_at) VALUES (?,'generate','gpu','queued','booth','booth',?,?,?,?,1,1,7,"
                   "'fake',?,?)", (wid, states.next_seq(cx), pid, cid, sid, NOW, NOW))
        cx.execute("UPDATE work_items SET status = 'dispatched', dispatch_n = 1, started_at = ?"
                   " WHERE id = ?", (NOW, wid))
    take = {"spoken_text": text, "spoken_sha256": sha(text), "path": f"takes/{new_id('t')}.flac",
            "audio_sha256": "c" * 64, "bytes": 48000, "sample_rate": 24000, "frames": 62400,
            "duration_s": 2.6, "qc_json": canonical_json(qc or {})}
    done = states.complete_generate(db, wid, 1, take, recipe(), {"ok": True}, now=NOW)
    assert done.outcome == "stored" and done.check_item_id
    if dispatch:
        with db.write() as cx:
            cx.execute("UPDATE work_items SET status = 'dispatched', dispatch_n = dispatch_n + 1,"
                       " started_at = ? WHERE id = ?", (NOW, done.check_item_id))
    return SimpleNamespace(take_id=done.take_id, item=done.check_item_id, project_id=pid,
                           chapter_id=cid, segment_id=sid)


def one(db, sql, args=()):
    rows = db.read(sql, args)
    assert len(rows) == 1, rows
    return rows[0]


def test_check_take_pass_stores_row_word_rows_and_verdict(db, library):
    t = make_take(db)
    doc = asr_doc(PASS_ROWS)
    r = nq.check_take(db, library, t.take_id, result=doc, started_at=NOW,
                      finished_at="2026-12-09T10:00:01.300Z", env_lock_sha256="b" * 64,
                      work_item_id=t.item, dispatch_n=1)
    assert r.outcome == "stored" and r.stored and r.verdict.state == "pass"
    assert r.judge_id == nq.judge_id(nq.fake_judge(JM))
    row = one(db, "SELECT * FROM nq_checks")
    assert dict(row) == {
        "id": r.check_id, "kind": "take", "take_id": t.take_id, "render_id": None,
        "judge_id": r.judge_id, "role": "primary", "profile": "tts", "thresholds_version": None,
        "state": "pass", "score": None, "reasons_json": "[]", "components_json": row["components_json"],
        "expected_sha256": sha(EXPECTED), "heard_text": "It was a bright cold day in April.",
        "words_path": f"work:nq/{t.project_id}/{t.chapter_id}/{r.check_id}.json",
        "work_item_id": t.item, "started_at": NOW, "finished_at": "2026-12-09T10:00:01.300Z"}
    comps = json.loads(row["components_json"])
    assert set(comps) == {"gate", "env_lock_sha256", "rtf", *nq.FIGURES}
    assert comps["gate"] == "v0" and comps["wer"] == 0.0 and comps["cer"] == 0.0
    assert comps["expected_words"] == comps["heard_words"] == 8 and comps["max_gap_s"] == 0.07
    assert comps["vad_speech_s"] == 2.2 and comps["env_lock_sha256"] == "b" * 64
    assert comps["rtf"] == 0.5                      # 1.3 s over the take's 2.6 s
    # the word-rows file (§13.3.6), placed with no .part or intent left behind
    path = library.resolve(row["words_path"])
    words = json.loads(path.read_text(encoding="utf-8"))
    assert words == {"schema": 1, "kind": "nq_words", "check_id": r.check_id,
                     "judge_id": r.judge_id, "take_id": t.take_id, "render_id": None,
                     "audio_sha256": "c" * 64, "language": "en",
                     "transcript": "It was a bright cold day in April.", "words": PASS_ROWS,
                     "segments": doc["segments"]}
    assert list(path.parent.glob("*.part")) == []
    assert db.read("SELECT count(*) AS n FROM file_intents")[0]["n"] == 0
    take = one(db, "SELECT nq_state, nq_score, nq_check_id FROM takes WHERE id = ?", (t.take_id,))
    assert dict(take) == {"nq_state": "pass", "nq_score": None, "nq_check_id": r.check_id}
    item = one(db, "SELECT status, finished_at, result_json FROM work_items WHERE id = ?", (t.item,))
    assert item["status"] == "done" and item["finished_at"] == "2026-12-09T10:00:01.300Z"
    assert json.loads(item["result_json"]) == {"check_id": r.check_id, "state": "pass"}
    one(db, "SELECT 1 FROM judges WHERE id = ? AND config_json = ?",
        (r.judge_id, canonical_json(nq.fake_judge(JM))))
    # the line is no longer checking: a take of this revision, none circled yet (§12.6.1 row 10)
    assert one(db, "SELECT state FROM segments WHERE id = ?", (t.segment_id,))["state"] == "listen"


def test_check_take_listen_records_reasons(db, library):
    t = make_take(db)
    r = nq.check_take(db, library, t.take_id, result=asr_doc(MISHEARD_ROWS))
    assert r.verdict.codes == ["mismatch"]
    row = one(db, "SELECT state, reasons_json, heard_text FROM nq_checks")
    assert row["state"] == "listen" and row["heard_text"] == "It was a bright old day in April."
    reasons = json.loads(row["reasons_json"])
    assert [x["code"] for x in reasons] == ["mismatch"] and reasons[0]["diff"][0]["heard"] == "old"
    assert one(db, "SELECT nq_state FROM takes")["nq_state"] == "listen"


def test_check_take_qc_comes_from_the_take(db, library):
    t = make_take(db, qc={"dc_offset": 0.0, "silence_frac": 0.2, "encode_gain_db": -2.0,
                          "fault": None, "passes": ["encode_gain"]})
    r = nq.check_take(db, library, t.take_id, result=asr_doc(PASS_ROWS))
    assert r.verdict.state == "listen" and r.verdict.codes == ["qc"]
    assert json.loads(one(db, "SELECT reasons_json FROM nq_checks")["reasons_json"]) == [
        {"code": "qc", "flags": ["encode_gain"]}]


def test_not_run_check_records_its_reason_and_no_file(db, library):
    t = make_take(db)
    with pytest.raises(nq.JudgeError):                  # no worker reported a judge
        nq.check_take(db, library, t.take_id, error=("exited", "signal 9"))
    with pytest.raises(ValueError):
        nq.check_take(db, library, t.take_id)
    r = nq.check_take(db, library, t.take_id, error=("exited", "nq worker exited (signal 9)"),
                      judge=nq.fake_judge(JM), work_item_id=t.item, dispatch_n=1)
    assert r.outcome == "stored" and r.verdict.state == "not_run" and r.words_path is None
    row = one(db, "SELECT * FROM nq_checks")
    assert row["state"] == "not_run" and row["words_path"] is None and row["heard_text"] is None
    assert json.loads(row["reasons_json"]) == [
        {"code": "worker_crashed", "message": "nq worker exited (signal 9)", "error": "exited"}]
    comps = json.loads(row["components_json"])
    assert comps["gate"] == "v0" and all(comps[k] is None for k in nq.FIGURES)
    take = one(db, "SELECT nq_state, nq_check_id FROM takes")
    assert take["nq_state"] == "not_run" and take["nq_check_id"] == r.check_id
    assert one(db, "SELECT status FROM work_items WHERE id = ?", (t.item,))["status"] == "done"
    assert not (library.paths.work_dir / "nq").exists()
    # a worker that never started: the "none" judge, never sharing an id with one that ran
    t2 = make_take(db, dispatch=False)
    r2 = nq.check_take(db, library, t2.take_id, error=("not_installed", "setup-engine.sh nq"),
                       judge=nq.no_judge(JM, "cpu_int8"))
    assert r2.verdict.codes == ["worker_unavailable"]
    assert json.loads(one(db, "SELECT config_json FROM judges WHERE id = ?",
                          (r2.judge_id,))["config_json"])["asr"] == "none"


def test_bad_worker_output_is_not_run(db, library):
    t = make_take(db)
    r = nq.check_take(db, library, t.take_id, result=asr_doc(W(("It", 0.5, 0.3))))
    assert r.verdict.codes == ["bad_output"] and r.words_path is None
    assert one(db, "SELECT state FROM nq_checks")["state"] == "not_run"


def test_not_run_never_replaces_a_verdict_that_ran(db, library):
    t = make_take(db, dispatch=False)
    first = nq.check_take(db, library, t.take_id, result=asr_doc(PASS_ROWS))
    nq.check_take(db, library, t.take_id, error=("hung", "no answer in 120 s"), judge=nq.fake_judge(JM))
    take = one(db, "SELECT nq_state, nq_check_id FROM takes")
    assert take["nq_state"] == "pass" and take["nq_check_id"] == first.check_id
    last = nq.check_take(db, library, t.take_id, result=asr_doc(MISHEARD_ROWS))
    take = one(db, "SELECT nq_state, nq_check_id FROM takes")
    assert take["nq_state"] == "listen" and take["nq_check_id"] == last.check_id
    assert [r["state"] for r in db.read("SELECT state FROM nq_checks ORDER BY rowid")] == [
        "pass", "not_run", "listen"]


def test_late_and_duplicate_checks_change_nothing(db, library):
    t = make_take(db)
    late = nq.check_take(db, library, t.take_id, result=asr_doc(PASS_ROWS), work_item_id=t.item,
                         dispatch_n=2)
    assert late.outcome == "late" and not late.stored and late.words_path is None
    assert db.read("SELECT count(*) AS n FROM nq_checks")[0]["n"] == 0
    assert db.read("SELECT count(*) AS n FROM file_intents")[0]["n"] == 0
    assert list((library.paths.work_dir / "nq").rglob("*.json*")) == []
    assert one(db, "SELECT status FROM work_items WHERE id = ?", (t.item,))["status"] == "dispatched"
    assert one(db, "SELECT nq_state FROM takes")["nq_state"] == "not_run"
    ok = nq.check_take(db, library, t.take_id, result=asr_doc(PASS_ROWS), work_item_id=t.item,
                       dispatch_n=1)
    again = nq.check_take(db, library, t.take_id, result=asr_doc(MISHEARD_ROWS),
                          work_item_id=t.item, dispatch_n=1)
    assert ok.outcome == "stored" and again.outcome == "duplicate"
    assert db.read("SELECT count(*) AS n FROM nq_checks")[0]["n"] == 1
    assert len(list((library.paths.work_dir / "nq").rglob("*.json"))) == 1
    assert one(db, "SELECT nq_state FROM takes")["nq_state"] == "pass"


def test_the_intent_alone_can_finish_an_interrupted_check(db, library, monkeypatch):
    """A crash after the word-rows file is placed: start-up recovery applies the intent's rows."""
    t = make_take(db)

    def crash(*a, **k):
        raise RuntimeError("killed")
    monkeypatch.setattr(nq, "apply_check_cx", crash)
    with pytest.raises(RuntimeError):
        nq.check_take(db, library, t.take_id, result=asr_doc(PASS_ROWS), work_item_id=t.item,
                      dispatch_n=1)
    monkeypatch.undo()
    intent = one(db, "SELECT * FROM file_intents")
    assert intent["kind"] == "nq_words" and intent["work_item_id"] == t.item
    assert intent["dispatch_n"] == 1
    (f,) = json.loads(intent["files_json"])
    placed = library.resolve(f["path"])
    data = placed.read_bytes()
    assert f["sha256"] == hashlib.sha256(data).hexdigest() and f["bytes"] == len(data)
    assert f["part"].startswith(f["path"] + ".") and f["part"].endswith(".part")
    assert not library.resolve(f["part"]).exists()
    assert db.read("SELECT count(*) AS n FROM nq_checks")[0]["n"] == 0
    row = json.loads(intent["apply_json"])["nq_check"]
    with db.write() as cx:
        assert nq.apply_check_cx(cx, row, dispatch_n=intent["dispatch_n"]) == "stored"
    assert one(db, "SELECT id, state, words_path FROM nq_checks")["words_path"] == f["path"]
    assert db.read("SELECT count(*) AS n FROM file_intents")[0]["n"] == 0
    assert one(db, "SELECT nq_state FROM takes")["nq_state"] == "pass"
