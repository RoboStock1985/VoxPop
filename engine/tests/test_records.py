"""Records: the Booth, recipes, judges and the fixture voice (SPEC §12.5.1-§12.5.3)."""
from __future__ import annotations

import pytest

from voxpop_engine import records
from voxpop_engine.db import Database
from voxpop_engine.ids import IdCollisionError, canonical_json


@pytest.fixture()
def db(tmp_path):
    with Database(tmp_path / "t.db") as d:
        yield d


def recipe(**over):
    r = {"schema": 1, "engine_key": "fake", "model_key": None, "model_rev": None,
         "weights_sha256": None, "provider_model_id": None, "host_key": "fake",
         "host_version": "0.1+fake.1", "patch_set": None, "env_key": "fake", "env_lock_sha256": None,
         "runtime": None, "device": "cpu", "precision": "fp32", "voice_id": None,
         "voice_ref_sha256": None, "provider_voice_id": None, "params": {"speed": 1.0},
         "sample_rate": 24000, "fake": True}
    r.update(over)
    return r


def test_booth_once(tmp_path):
    ids = set()
    for _ in range(3):
        with Database(tmp_path / "t.db") as d:
            ids.add(records.ensure_booth(d))
            records.ensure_booth(d)
    assert len(ids) == 1
    with Database(tmp_path / "t.db") as d:
        assert d.read("SELECT count(*) c FROM projects WHERE kind='booth'")[0]["c"] == 1
        assert d.read("SELECT count(*) c FROM chapters WHERE kind='booth'")[0]["c"] == 1
        p = d.read("SELECT * FROM projects")[0]
        assert p["title"] == "Booth" and p["folder"] == f"Projects/booth_{p['id'][2:8]}"
        assert 0 <= records.project_base_seed(d, p["id"]) <= records.SEED_MAX


def test_recipe_dedup_and_columns(db):
    a = records.ensure_recipe(db, recipe())
    b = records.ensure_recipe(db, recipe(params={"speed": 1.0}))
    assert a == b and a.startswith("q_") and len(a) == 18
    assert db.read("SELECT count(*) c FROM recipes")[0]["c"] == 1
    row = db.read("SELECT * FROM recipes")[0]
    assert row["recipe_json"] == canonical_json(recipe()) and row["fake"] == 1
    assert records.ensure_recipe(db, recipe(precision="bf16")) != a
    assert db.read("SELECT count(*) c FROM recipes")[0]["c"] == 2


def test_recipe_collision(db, monkeypatch):
    # rows are immutable (triggers), so force two definitions onto one id
    monkeypatch.setattr(records, "derived_id_from_json", lambda prefix, canon: f"{prefix}_{'0' * 16}")
    records.ensure_recipe(db, recipe())
    records.ensure_recipe(db, recipe())
    with pytest.raises(IdCollisionError) as e:
        records.ensure_recipe(db, recipe(precision="bf16"))
    assert e.value.code == "id_collision"


def test_recipe_validation(db):
    bad = recipe()
    del bad["params"]
    with pytest.raises(ValueError):
        records.ensure_recipe(db, bad)
    with pytest.raises(ValueError):
        records.ensure_recipe(db, recipe(device="tpu"))
    with pytest.raises(ValueError):
        records.ensure_recipe(db, recipe(extra=1))


JUDGE = {"model_key": "whisper-large-v3", "model_rev": "a" * 40, "compute_type": "float16",
         "device": "cuda", "beam_size": 5}


def test_judge_dedup_and_collision(db, monkeypatch):
    a = records.ensure_judge(db, JUDGE)
    assert records.ensure_judge(db, dict(reversed(list(JUDGE.items())))) == a
    assert a.startswith("j_") and db.read("SELECT count(*) c FROM judges")[0]["c"] == 1
    assert records.ensure_judge(db, {**JUDGE, "beam_size": 1}) != a
    monkeypatch.setattr(records, "derived_id_from_json", lambda prefix, canon: f"{prefix}_{'1' * 16}")
    records.ensure_judge(db, JUDGE)
    with pytest.raises(IdCollisionError):
        records.ensure_judge(db, {**JUDGE, "beam_size": 2})
    with pytest.raises(ValueError):
        records.ensure_judge(db, {"model_key": "x"})


def test_fixture_voice(db):
    v = records.ensure_fixture_voice(db)
    assert records.ensure_fixture_voice(db) == v
    assert db.read("SELECT count(*) c FROM voices")[0]["c"] == 1
    assert db.read("SELECT state FROM voice_engines WHERE voice_id=?", (v,))[0]["state"] == "ready"
    assert db.read("SELECT label FROM voice_rights WHERE voice_id=?", (v,))[0]["label"] == "ai_voice"
    # a recipe may reference it (foreign key)
    records.ensure_recipe(db, recipe(voice_id=v))
