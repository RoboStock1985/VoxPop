"""The fake TTS: audio, timing and sidecar (SPEC §9.3.1-§9.3.4). Fakes only."""
import hashlib
import json
import os

import numpy as np
import pytest
import soundfile as sf

from voxpop_engine import fake_tts as T
from voxpop_engine.protocol import HostError

TEXT = "It was a bright cold day in April, and the clocks were striking thirteen.\nWinston slipped; quickly!"
PARAMS = {"exaggeration": 0.5, "cfg_weight": 0.35, "temperature": 0.8}


def r(text=TEXT, voice=None, seed=7, params=PARAMS, faults=(), model="chatterbox-en"):
    return T.render(model, voice, seed, text, params, faults)


def test_models_use_zero_revision_and_real_keys():
    entries = T.model_entries("chatterbox")
    assert {e["model_key"] for e in entries} == {"chatterbox-en", "chatterbox-mtl-v2"}
    assert all(e["model_rev"] == "0" * 40 and e["installed"] for e in entries)
    assert all(e["cancel"] == "step" for e in entries)


def test_voice_band():
    assert T.voice_band(None) == (14.5, 120.0)
    cps, f0 = T.voice_band("anna")
    assert 12.5 <= cps <= 16.5 and 90 <= f0 <= 240
    assert T.voice_band("anna") == (cps, f0) and T.voice_band("bob") != (cps, f0)


def test_tokenise_words_and_pauses():
    w = T.tokenise("Don't stop—it's a well-known 1984, fact.\nNext")
    assert [x.text for x in w] == ["Don't", "stop", "it's", "a", "well-known", "1984", "fact", "Next"]
    assert [x.pause for x in w][:7] == [0.07, 0.30, 0.07, 0.07, 0.07, 0.25, 0.80]
    assert w[-1].pause == 0.35 and w[1].punct == "—"


def test_deterministic_and_seed_sensitive():
    a, b = r(), r()
    assert T.wav_bytes(a.samples, 24000) == T.wav_bytes(b.samples, 24000)
    assert a.said == b.said and a.speech == b.speech
    assert not np.array_equal(a.samples, r(seed=8).samples) or a.said != r(seed=8).said
    assert T.wav_bytes(r(seed=8).samples, 24000) != T.wav_bytes(a.samples, 24000)
    assert r(voice="x").said != a.said


@pytest.mark.parametrize("params", [PARAMS, {"cfg_weight": 0.0}, {"cfg_weight": 1.0},
                                    {"temperature": 2.0, "exaggeration": 1.0}])
@pytest.mark.parametrize("voice", [None, "v1", "v2"])
def test_duration_within_15_percent(params, voice):
    full = {**PARAMS, **params}
    out = r(voice=voice, params=full)
    nominal = T.nominal_duration(TEXT, voice, full)
    assert abs(out.duration - nominal) <= 0.15 * nominal


def test_grid_peak_and_pauses_exact_zero():
    out = r()
    x = out.samples
    assert np.all(x * 4096 == np.round(x * 4096))
    assert np.max(np.abs(x)) == 0.5
    sr = out.sample_rate
    voiced = np.zeros(x.size, bool)
    for s in out.said:
        voiced[round(s["start_s"] * sr):round(s["end_s"] * sr)] = True
    assert not np.any(x[~voiced])               # exact zeros outside the bursts
    assert np.count_nonzero(x[voiced]) > 0.9 * voiced.sum()


def test_sidecar_intervals_match_voiced_samples_within_1ms():
    out = r()
    x, sr = out.samples, out.sample_rate
    assert len(out.said) == 17
    for s in out.said:
        a, b = round(s["start_s"] * sr), round(s["end_s"] * sr)
        nz = np.flatnonzero(x[a:b])
        assert (nz[0]) / sr <= 0.001 and (b - a - 1 - nz[-1]) / sr <= 0.001
    assert out.speech[0][0] == out.said[0]["start_s"]
    assert out.speech[-1][1] == out.said[-1]["end_s"]
    assert 0.12 <= out.said[0]["start_s"] <= 0.2


def test_param_effects():
    base = r()
    assert r(params={**PARAMS, "cfg_weight": 0.0}).duration > base.duration
    f0 = lambda o: np.std([np.log2(s["f0_hz"]) for s in o.said])
    assert f0(r(params={**PARAMS, "exaggeration": 1.0})) > f0(r(params={**PARAMS, "exaggeration": 0.0}))
    jit = lambda o: np.std([s["end_s"] - s["start_s"] for s in o.said])
    assert jit(r(params={**PARAMS, "temperature": 2.0})) != jit(r(params={**PARAMS, "temperature": 0.05}))
    # a setting with no effect still reseeds (params are in the seed), so only the jitter differs
    assert r(params={**PARAMS, "top_p": 0.5}).duration == pytest.approx(base.duration, rel=0.03)


def test_audio_key_survives_flac_and_wav(tmp_path):
    out = r()
    key = T.audio_key(out.samples)
    (tmp_path / "a.wav").write_bytes(T.wav_bytes(out.samples, 24000))
    wav, _ = sf.read(tmp_path / "a.wav", dtype="float64")
    assert T.audio_key(wav) == key
    for sub in ("PCM_16", "PCM_24"):
        sf.write(tmp_path / f"a_{sub}.flac", out.samples, 24000, subtype=sub)
        back, _ = sf.read(tmp_path / f"a_{sub}.flac", dtype="float64")
        assert T.audio_key(back) == key
    ints = np.round(out.samples * 4096).astype("<i2")
    assert key == hashlib.sha256(ints.tobytes()).hexdigest()
    assert T.audio_key(out.samples[::-1]) != key


# --- faults ---------------------------------------------------------------

def F(name, value=None, at="generate"):
    d = {"name": name, "at": at}
    if value is not None:
        d["value"] = value
    return d


def test_garble_truncate_repeat_insert_gap_silent():
    base = r()
    words = [s["word"] for s in base.said]
    g = r(faults=[F("garble", 2)])
    assert sum(a != b for a, b in zip(words, [s["word"] for s in g.said])) == 2
    t = r(faults=[F("truncate", 0.5)])
    assert len(t.said) == 9 and t.frames < base.frames
    assert t.duration - t.said[-1]["end_s"] == pytest.approx(0.03, abs=0.001)
    rp = r(faults=[F("repeat", 3)])
    assert len(rp.said) == len(words) + 3
    ins = r(faults=[F("insert", 3)])
    assert len(ins.said) == len(words) + 3 and "thank" in [s["word"] for s in ins.said]
    gp = r(faults=[F("gap", 2.5)])
    assert gp.duration - base.duration > 2.3
    sl = r(faults=[F("silent")])
    assert not sl.samples.any() and sl.said == [] and sl.speech == []
    assert abs(sl.duration - base.duration) <= 0.15 * base.duration


def test_clip_hot_nan_and_asr_faults():
    c = r(faults=[F("clip")])
    voiced = c.samples[c.samples != 0]
    assert np.max(np.abs(c.samples)) == 1.0
    assert 0.03 < np.mean(np.abs(voiced) == 1.0) < 0.07
    h = r(faults=[F("hot", 1.6)])
    assert np.max(np.abs(h.samples)) == pytest.approx(1.6, abs=0.001)
    assert np.isnan(r(faults=[F("nan")]).samples).any()
    m = r(faults=[F("mishear", 2), F("deaf", at="asr"), F("asr_slow", 3.0, "asr")])
    assert sum(s["heard_as"] is not None for s in m.said) == 2 and len(m.asr["mishear"]) == 2
    assert m.asr["deaf"] and m.asr["slow"] == 3.0 and m.asr["hang_s"] is None
    assert all(s["probability"] == 0.30 for s in m.said if s["heard_as"])


def test_unseeded_and_nondeterministic():
    a = r(faults=[F("unseeded")])
    assert T.wav_bytes(a.samples, 24000) == T.wav_bytes(r(seed=99, faults=[F("unseeded")]).samples, 24000)
    n1, n2 = r(faults=[F("nondeterministic")]), r(faults=[F("nondeterministic")])
    assert T.wav_bytes(n1.samples, 24000) != T.wav_bytes(n2.samples, 24000)


def test_empty_text():
    out = r(text="")
    assert out.said == [] and out.duration == pytest.approx(0.5 * 1.045, abs=0.01)


# --- the backend ----------------------------------------------------------

@pytest.fixture
def tts(vp_root):
    sleeps = []
    t = T.FakeTts(vp_root / "home", env={"VOXPOP_FAKE_SEC_PER_SEC": "0.05"}, sleep=sleeps.append)
    t.sleeps = sleeps
    return t


def test_load_timing_prints_and_cancel(tts, capfd):
    tts.load("chatterbox-en")
    out = capfd.readouterr().out
    assert "loading chatterbox-en" in out and "raw stdout" in out
    assert sum(tts.sleeps) == pytest.approx(0.5, abs=0.001)
    assert max(tts.sleeps) <= 0.02 + 1e-9 and tts.loaded_keys() == ["chatterbox-en"]
    assert tts.reserved_mb() == 6000

    class Cancelled(Exception):
        pass
    calls = []

    def cancel():
        calls.append(1)
        if len(calls) == 5:
            raise Cancelled
    with pytest.raises(Cancelled):
        tts.generate("chatterbox-en", TEXT, cancel=cancel)
    assert len(calls) == 5


def test_generate_writes_wav_and_sidecar(tts, vp_root):
    tts.load("chatterbox-en")
    tts.sleeps.clear()
    res = tts.generate("chatterbox-en", "It was a bright cold day in April.",
                       params={"seed": 1234567}, out_path=vp_root / "out" / "t.wav")
    assert sum(tts.sleeps) == pytest.approx(res.duration * 0.05, abs=0.03)
    back, sr = sf.read(res.wav_path, dtype="float64")
    assert sr == 24000 and T.audio_key(back) == res.audio_key
    side = json.loads(res.sidecar.read_text(encoding="utf-8"))
    assert res.sidecar == vp_root / "home" / "fake" / "sidecars" / f"{res.audio_key}.json"
    assert side["kind"] == "fake_tts_sidecar" and side["schema"] == 1
    assert side["frames"] == res.frames == back.shape[0] and side["seed"] == 1234567
    assert side["voice_key"] is None and side["sample_rate"] == 24000
    assert set(side["asr"]) == {"deaf", "fail", "slow", "hang_s", "mishear"}
    assert res.vram_peak_mb == 6000 and res.params_resolved["seed"] == 1234567
    # repeat: identical, no rewrite error
    again = tts.generate("chatterbox-en", "It was a bright cold day in April.",
                         params={"seed": 1234567})
    assert again.audio_key == res.audio_key
    # a different sidecar under the same key is a collision
    res.sidecar.write_text("{}\n")
    with pytest.raises(HostError, match="fake sidecar collision"):
        tts.generate("chatterbox-en", "It was a bright cold day in April.", params={"seed": 1234567})


def test_slow_multiplies_and_zero_rate_is_instant(tts):
    tts.load("chatterbox-en")
    tts.sleeps.clear()
    tts.generate("chatterbox-en", "Hello there.", params={"seed": 1}, wall_sec_per_sec=0.0)
    assert tts.sleeps == []
    d = tts.generate("chatterbox-en", "Hello there.", params={"seed": 1},
                     faults=[F("slow", 4.0)], wall_sec_per_sec=0.1)
    assert sum(tts.sleeps) == pytest.approx(d.duration * 0.4, abs=0.03)


def test_fault_errors(tts):
    with pytest.raises(HostError) as e:
        tts.load("chatterbox-en", [F("load_fail", at="load")])
    assert e.value.code == "load" and tts.loaded_keys() == []
    with pytest.raises(HostError) as e:
        tts.load("chatterbox-en", [F("oom", at="load")])
    assert e.value.code == "oom"
    with pytest.raises(HostError) as e:
        tts.load("chatterbox-en", [F("cuda", 0.25, "load")])
    assert e.value.code == "cuda" and e.value.fatal
    tts.load("chatterbox-en")
    for fault, code in ((F("oom"), "oom"), (F("nan"), "bad_output"), (F("cuda", 0.5), "cuda")):
        with pytest.raises(HostError) as e:
            tts.generate("chatterbox-en", "Hello there.", params={"seed": 1}, faults=[fault])
        assert e.value.code == code
    with pytest.raises(HostError) as e:
        tts.generate("chatterbox-en", "Hi.", voice_key="zed", faults=[F("voice_unknown")])
    assert e.value.code == "voice_unknown"
    with pytest.raises(HostError) as e:
        tts.generate("chatterbox-mtl-v2", "Hi.")
    assert e.value.code == "not_loaded"


def test_crash_and_fork_hooks(tts):
    tts.load("chatterbox-en")
    killed = []
    tts.kill = lambda: (killed.append(1), (_ for _ in ()).throw(SystemExit))[0]
    with pytest.raises(SystemExit):
        tts.generate("chatterbox-en", TEXT, params={"seed": 1}, faults=[F("crash", 0.25)])
    assert killed
    forks = []
    tts.fork = forks.append
    with pytest.raises(HostError) as e:
        tts.generate("chatterbox-en", "Hi.", faults=[F("fork", 30.0)])
    assert forks == [30.0] and e.value.code == "cuda"


def test_prepare(tts, vp_root):
    tts.sleeps.clear()
    band = tts.prepare("anna")
    assert sum(tts.sleeps) == pytest.approx(0.2, abs=0.001)
    assert (band["cps"], band["f0_hz"]) == T.voice_band("anna")
    good = vp_root / "ref.wav"
    sf.write(good, np.zeros(2400, dtype=np.float32) + 0.1, 24000)
    tts.prepare("anna", good)
    bad = vp_root / "bad.wav"
    bad.write_bytes(b"not audio")
    with pytest.raises(HostError) as e:
        tts.prepare("anna", bad)
    assert e.value.code == "voice_invalid"
    with pytest.raises(HostError) as e:
        tts.prepare("anna", faults=[F("voice_invalid", at="prepare")])
    assert e.value.code == "voice_invalid"
    with pytest.raises(HostError) as e:
        tts.prepare("anna", faults=[F("cuda", 0.5, "prepare")])
    assert e.value.code == "cuda"
    # a prepared voice lets voice_unknown pass
    tts.load("chatterbox-en")
    tts.generate("chatterbox-en", "Hi.", voice_key="anna", faults=[F("voice_unknown")],
                 wall_sec_per_sec=0.0)


def test_bad_params_refused(tts):
    tts.load("chatterbox-en")
    with pytest.raises(Exception):
        tts.generate("chatterbox-en", "Hi.", params={"nope": 1})
