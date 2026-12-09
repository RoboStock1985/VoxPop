"""Registry: models, ParamSpec v1 validation (never clamped), hashes, manifests (SPEC §8.6, §15.7)."""
from __future__ import annotations

import json
import math
from pathlib import Path

import pytest

from voxpop_engine import registry as R

LOCK = Path(__file__).resolve().parents[2] / "setup" / "models.lock.json"
CB = R.MODELS["chatterbox-en"]


def test_keys_and_hosts():
    assert set(R.MODELS) == {"chatterbox-en", "chatterbox-mtl-v2",
                             "faster-whisper-large-v3", "faster-whisper-large-v3-turbo"}
    for host, keys in R.HOSTS.items():
        assert host in R.ENVIRONMENTS
        assert all(R.MODELS[k].engine == host for k in keys)
    assert {"control", "chatterbox", "nq", "chatterbox-v3", "qwen3tts", "voxcpm2", "zonos3",
            "enhance", "lab", "tools", "elevenlabs", "google-tts", "gemini-tts"} <= set(R.ENVIRONMENTS)


def test_revisions_match_lock():
    lock = {e["name"]: e["revision"] for e in json.loads(LOCK.read_text("utf-8"))["models"]}
    for m in R.MODELS.values():
        assert m.model_rev == lock[m.weights]


def test_chatterbox_param_table():
    exp = {"exaggeration": ("float", 0.0, 1.0, 0.5, 0.05), "cfg_weight": ("float", 0.0, 1.0, 0.35, 0.05),
           "temperature": ("float", 0.05, 2.0, 0.8, None), "repetition_penalty": ("float", 1.0, 2.0, 1.2, None),
           "min_p": ("float", 0.0, 1.0, 0.08, None), "top_p": ("float", 0.1, 1.0, 0.92, None),
           "seed": ("int", 0, 4294967295, None, None)}
    assert [p.key for p in CB.params] == list(exp)
    for p in CB.params:
        assert (p.type, p.min, p.max, p.default, p.step) == exp[p.key]
    assert CB.param("language_id") is None
    assert CB.seed == {"min": 0, "max": 2**32 - 1}
    assert CB.param("cfg_weight").role == "voice" and CB.param("temperature").role == "sampling"


def test_mtl_language_param():
    mtl = R.MODELS["chatterbox-mtl-v2"]
    lid = mtl.param("language_id")
    assert lid.type == "choice" and lid.default == "en" and len(lid.choices) == 23
    assert mtl.lab_only and not CB.lab_only
    assert mtl.validate_params({"language_id": "fr"})["language_id"] == "fr"
    with pytest.raises(R.ParamError):
        CB.validate_params({"language_id": "en"})


def test_defaults_resolved():
    out = CB.validate_params(None)
    assert out["exaggeration"] == 0.5 and out["cfg_weight"] == 0.35 and out["seed"] is None
    assert set(out) == {p.key for p in CB.params}
    assert CB.validate_params({"temperature": None})["temperature"] == 0.8


def test_zero_is_a_value():
    out = CB.validate_params({"cfg_weight": 0, "exaggeration": 0.0, "seed": 0})
    assert out["cfg_weight"] == 0.0 and out["exaggeration"] == 0.0 and out["seed"] == 0
    assert isinstance(out["cfg_weight"], float)


@pytest.mark.parametrize("bad", [
    {"nope": 1}, {"exaggeration": 1.01}, {"exaggeration": -0.01}, {"temperature": 0.04},
    {"top_p": 0.05}, {"exaggeration": True}, {"exaggeration": "0.5"}, {"exaggeration": math.nan},
    {"exaggeration": math.inf}, {"seed": -1}, {"seed": 2**32}, {"seed": 1.0}, {"seed": True},
    {"seed": "7"},
])
def test_refused_never_clamped(bad):
    with pytest.raises(R.ParamError) as e:
        CB.validate_params(bad)
    assert e.value.code == "bad_request" and e.value.details["field"] == next(iter(bad))


def test_params_must_be_object():
    with pytest.raises(R.ParamError):
        CB.validate_params([1])  # type: ignore[arg-type]


def test_spec_types():
    b = R.ParamSpec("flag", "F", "bool", False)
    c = R.ParamSpec("mode", "M", "choice", 1, choices=(R.Choice(1, "one"), R.Choice("x", "ex")))
    t = R.ParamSpec("note", "N", "text", "", max_len=3)
    req = R.ParamSpec("need", "R", "int", None, min=0, max=5)
    specs = (b, c, t, req)
    assert R.validate_params(specs, {"need": 2}) == {"flag": False, "mode": 1, "note": "", "need": 2}
    with pytest.raises(R.ParamError):
        R.validate_params(specs, {})  # need: null default, not optional
    for bad in ({"flag": 0}, {"flag": "true"}, {"mode": True}, {"mode": "1"}, {"mode": 2},
                {"note": "abcd"}, {"note": 5}, {"note": "é"}):
        with pytest.raises(R.ParamError):
            R.validate_params(specs, {"need": 1, **bad})
    assert R.validate_params(specs, {"need": 1, "flag": True, "mode": "x", "note": "é"})["mode"] == "x"


def test_bad_specs_rejected():
    with pytest.raises(R.RegistryError):
        R.ParamSpec("Bad", "x", "int", 1, min=0, max=2)
    with pytest.raises(R.RegistryError):
        R.ParamSpec("k", "x", "int", 9, min=0, max=2)
    with pytest.raises(R.RegistryError):
        R.ParamSpec("k", "x", "choice", None)


def test_whisper_entries():
    for k in ("faster-whisper-large-v3", "faster-whisper-large-v3-turbo"):
        m = R.MODELS[k]
        assert m.engine == "nq" and m.task == "asr" and m.params == () and m.voice is None
        assert m.devices == {"cpu": "int8", "cuda": "float16"}
        assert m.validate_params({}) == {}
        with pytest.raises(R.ParamError):
            m.validate_params({"seed": 1})


def test_fake_rev_and_hash():
    assert R.registry_entries("chatterbox", fake=True)[0]["model_rev"] == "0" * 40
    h = R.registry_sha256("chatterbox")
    assert len(h) == 64 and h == R.registry_sha256("chatterbox")
    assert h != R.registry_sha256("chatterbox", fake=True)
    assert h != R.registry_sha256("nq")
    # The hash of a host's reported list equals the engine's, whatever "installed" says.
    reported = [dict(e, installed=False) for e in reversed(R.registry_entries("chatterbox"))]
    assert R.entries_sha256(reported) == h
    reported[0]["max_chars"] += 1
    assert R.entries_sha256(reported) != h
    with pytest.raises(R.RegistryError):
        R.registry_sha256("nope")


def test_entries_are_json_serialisable():
    for host in R.HOSTS:
        json.dumps(R.registry_entries(host), allow_nan=False)


def test_manifest_without_and_with_probes(tmp_path):
    m = R.manifest("chatterbox-en", tmp_path)
    assert m["capabilities"]["safe_chars"] == 350 and m["capabilities"]["narrates"] is True
    assert m["capabilities"]["determinism_class"] == "not_run"
    assert m["offered_params"] == ["seed"]
    (tmp_path / "chatterbox.json").write_text(json.dumps({"models": {"chatterbox-en": {
        "probes": {"exaggeration": {"effect": True}, "cfg_weight": {"effect": False}},
        "capabilities": {"determinism_class": "bitwise"}}}}), "utf-8")
    m = R.manifest("chatterbox-en", tmp_path)
    assert m["offered_params"] == ["exaggeration", "seed"]
    assert m["capabilities"]["determinism_class"] == "bitwise"
    mtl = R.manifest("chatterbox-mtl-v2", tmp_path)
    assert mtl["capabilities"]["narrates"] is False and mtl["capabilities"]["known_issues"]


def test_unknown_model():
    with pytest.raises(R.ParamError):
        R.get_model("nope")
