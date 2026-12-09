"""The fake ASR (SPEC §9.4, §8.9.2)."""
import json
import zlib

import pytest
import soundfile as sf

from voxpop_engine import fake_asr as A
from voxpop_engine import faults as faults_mod
from voxpop_engine import fake_tts as T
from voxpop_engine.protocol import HostError

MODEL = "chatterbox-en"
TEXT = "It was a bright cold day in April. The clocks were striking thirteen."
FAST = {"VOXPOP_FAKE_SEC_PER_SEC": "0"}


def F(name, value=None, at=None):
    at = at or ("asr" if name in faults_mod.ASR_FAULTS else "generate")
    return {"name": name, "at": at, "value": value}


@pytest.fixture
def env(vp_root):
    sleeps = []
    tts = T.FakeTts(vp_root / "home", env=FAST, sleep=lambda s: None)
    tts.load(MODEL)
    asr = A.FakeAsr(vp_root / "home", env=FAST, sleep=sleeps.append)
    asr.sleeps = sleeps

    n = []

    def make(text=TEXT, faults=(), flac=True):
        n.append(1)
        res = tts.generate(MODEL, text, params={"seed": 7}, faults=list(faults),
                           out_path=vp_root / "out" / f"t{len(n)}.wav")
        path = res.wav_path
        if flac:
            back, sr = sf.read(path, dtype="float64")
            path = vp_root / "out" / f"t{len(n)}.flac"
            sf.write(path, back, sr, subtype="PCM_24")
        return res, path
    asr.make = make
    asr.root = vp_root
    return asr


def sidecar(res):
    return json.loads(res.sidecar.read_text(encoding="utf-8"))


def test_returns_sidecar_words(env):
    res, flac = env.make()
    doc = env.transcribe(flac, model_key="faster-whisper-large-v3", req_id="w_1:1")
    said = sidecar(res)["said"]
    assert [w["word"] for w in doc["words"]] == [s["word"] + s["punct"] for s in said]
    assert [(w["start_s"], w["end_s"]) for w in doc["words"]] == [(s["start_s"], s["end_s"]) for s in said]
    assert all(0.90 <= w["probability"] <= 0.99 for w in doc["words"])
    assert doc["text"] == " ".join(s["word"] + s["punct"] for s in said)
    assert doc["schema"] == 1 and doc["kind"] == "asr_result" and doc["req_id"] == "w_1:1"
    assert doc["vad"]["intervals"] == sidecar(res)["speech"]
    assert doc["duration"] == pytest.approx(res.duration)
    # deterministic
    assert env.transcribe(flac, model_key="m") ["words"] == doc["words"]


def test_segments_and_judge(env):
    res, flac = env.make()
    doc = env.transcribe(flac, model_key="m")
    assert [s["text"] for s in doc["segments"]] == [
        "It was a bright cold day in April.", "The clocks were striking thirteen."]
    for s in doc["segments"]:
        assert s["no_speech_prob"] == 0.01 and s["avg_logprob"] < 0
        assert s["compression_ratio"] == pytest.approx(
            len(s["text"].encode()) / len(zlib.compress(s["text"].encode())), abs=1e-3)
    j = doc["judge"]
    assert j["model_rev"] == "0" * 40 and j["runtime"] == "fake-asr" and j["device"] == "fake"
    assert j["model_key"] == "m" and j["settings"] == {}


def test_repeat_raises_compression_ratio(env):
    _, plain = env.make("one two three four five six seven")
    _, rep = env.make("one two three four five six seven", [F("repeat", 12)])
    a = env.transcribe(plain, model_key="m")["segments"][0]["compression_ratio"]
    b = env.transcribe(rep, model_key="m")["segments"][0]["compression_ratio"]
    assert b > a


def test_no_sidecar_refused(env):
    res, flac = env.make()
    other = env.root / "out" / "other.wav"
    sf.write(other, [0.25, -0.25, 0.5] * 1000, 24000, subtype="PCM_16")
    with pytest.raises(HostError, match="no record of this audio") as e:
        env.transcribe(other, model_key="m")
    assert e.value.code == "bad_request"
    with pytest.raises(HostError) as e:
        env.transcribe(env.root / "missing.flac", model_key="m")
    assert e.value.code == "bad_request"


def test_deaf(env):
    res, flac = env.make(faults=[F("deaf")])
    doc = env.transcribe(flac, model_key="m")
    assert doc["words"] == [] and doc["text"] == "" and doc["vad"]["intervals"]
    assert doc["segments"][0]["no_speech_prob"] == 0.95
    # from the command's own fault
    _, plain = env.make()
    d2 = env.transcribe(plain, model_key="m", faults=[F("deaf", at="asr")])
    assert d2["words"] == []


def test_silent_nothing_said(env):
    _, flac = env.make(faults=[F("silent")])
    doc = env.transcribe(flac, model_key="m")
    assert doc["words"] == [] and doc["vad"] == {"speech_s": 0, "intervals": []}
    assert doc["segments"][0]["no_speech_prob"] == 0.95


def test_mishear(env):
    res, flac = env.make(faults=[F("mishear", 2)])
    said = sidecar(res)["said"]
    doc = env.transcribe(flac, model_key="m")
    bad = [i for i, w in enumerate(doc["words"]) if w["probability"] == 0.30]
    assert len(bad) == 2
    assert all(doc["words"][i]["word"] == said[i]["word"][::-1] + said[i]["punct"] for i in bad)
    # command-level mishear on an unharmed take
    _, plain = env.make()
    d2 = env.transcribe(plain, model_key="m", faults=[F("mishear", 3)])
    assert sum(w["probability"] == 0.30 for w in d2["words"]) == 3


def test_fail_slow_hang(env):
    _, flac = env.make(faults=[F("asr_fail")])
    with pytest.raises(HostError) as e:
        env.transcribe(flac, model_key="m")
    assert e.value.code == "internal"
    _, plain = env.make()
    env.env = {"VOXPOP_FAKE_SEC_PER_SEC": "0.1"}
    env.sleeps.clear()
    d = env.transcribe(plain, model_key="m")
    base = sum(env.sleeps)
    assert base == pytest.approx(0.5 * 0.1 * d["duration"], abs=0.03)
    env.sleeps.clear()
    env.transcribe(plain, model_key="m", faults=[F("asr_slow", 4)])
    assert sum(env.sleeps) == pytest.approx(base * 4, abs=0.06)
    env.sleeps.clear()
    env.env = FAST
    env.transcribe(plain, model_key="m", faults=[F("asr_hang", 30)])
    assert env.sleeps[0] == 30
    # a sidecar-recorded asr_slow is honoured too
    _, slow = env.make(faults=[F("asr_slow", 2)])
    env.env = {"VOXPOP_FAKE_SEC_PER_SEC": "0.1"}
    env.sleeps.clear()
    env.transcribe(slow, model_key="m")
    assert sum(env.sleeps) == pytest.approx(base * 2, abs=0.04)


def test_tts_faults_are_ignored_and_cancel(env):
    _, flac = env.make()
    env.transcribe(flac, model_key="m", faults=[F("garble")])
    env.env = {"VOXPOP_FAKE_SEC_PER_SEC": "1"}
    env.sleep = lambda s: None

    class Stop(Exception):
        pass

    def cancel():
        raise Stop
    with pytest.raises(Stop):
        env.transcribe(flac, model_key="m", cancel=cancel)


def test_out_json_written_atomically(env):
    _, flac = env.make()
    out = env.root / "out" / "r.json"
    doc = env.transcribe(flac, model_key="m", out_json=out)
    assert json.loads(out.read_text(encoding="utf-8")) == json.loads(json.dumps(doc))
    assert not list(out.parent.glob("*.part"))


def test_bad_output_validation():
    with pytest.raises(HostError) as e:
        A.validate_words([{"word": "a", "start_s": 1.0, "end_s": 0.5, "probability": 0.9}], 5)
    assert e.value.code == "bad_output"
    with pytest.raises(HostError):
        A.validate_words([{"word": "a", "start_s": 0, "end_s": 9, "probability": 0.9}], 5)
    with pytest.raises(HostError):
        A.validate_words([{"word": "a", "start_s": 2, "end_s": 3, "probability": 0.9},
                          {"word": "b", "start_s": 1, "end_s": 3, "probability": 0.9}], 5)
    with pytest.raises(HostError):
        A.validate_words([{"word": "a", "start_s": 0, "end_s": 1, "probability": 1.5}], 5)
