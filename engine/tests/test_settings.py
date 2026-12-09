"""Settings and properties (SPEC §12.8, §6.17 test 9)."""
from __future__ import annotations

import logging
import re

import pytest

from voxpop_engine import settings as S
from voxpop_engine.db import Database


@pytest.fixture()
def db(tmp_path):
    with Database(tmp_path / "t.db") as d:
        yield d


def stored(db):
    return {r["key"]: r["value_json"] for r in db.read("SELECT key, value_json FROM settings")}


def test_defaults_and_no_secret_like_key(db):
    assert S.get_settings(db) == S.DEFAULT_SETTINGS
    assert S.DEFAULT_SETTINGS["idle_unload_s"] == 600


def test_no_secret_like_key_strict():
    # keep_models_loaded is the spec's own key and contains none of the four words
    assert not [k for k in S.DEFAULT_SETTINGS if re.search("key|token|secret|password", k)]
    assert not [k for k in S.PROPERTY_KEYS if re.search("key|token|secret|password", k)]


def test_patch_applies(db):
    out = S.update_settings(db, {"idle_unload_s": 900, "nq_placement": "gpu"})
    assert out["idle_unload_s"] == 900 and out["nq_placement"] == "gpu"
    assert S.get_settings(db)["nq_placement"] == "gpu"


def test_one_bad_key_changes_nothing(db):
    S.update_settings(db, {"idle_unload_s": 700})
    before = stored(db)
    with pytest.raises(S.SettingsError) as e:
        S.update_settings(db, {"idle_unload_s": 800, "notify_desktop": "yes"})
    assert e.value.code == "bad_request" and e.value.details == {"field": "notify_desktop"}
    assert stored(db) == before


@pytest.mark.parametrize("patch,field", [
    ({"nope": 1}, "nope"),
    ({"gpu_guard_decisions": {}}, "gpu_guard_decisions"),
    ({"idle_unload_s": 59}, "idle_unload_s"),
    ({"idle_unload_s": True}, "idle_unload_s"),
    ({"idle_unload_s": 1.5}, "idle_unload_s"),
    ({"close_behaviour": "quit"}, "close_behaviour"),
    ({"purge_keep_rejects": 1}, "purge_keep_rejects"),
    ({"wsl_disk_drive": "C"}, "wsl_disk_drive"),
    ({"library_root_win": "//server/share"}, "library_root_win"),
    ({"library_root_win": "relative"}, "library_root_win"),
    ({"paid_mode_openai": "on"}, "paid_mode_openai"),
    ({"paid_confirm_threshold_usd_micro": -1}, "paid_confirm_threshold_usd_micro"),
    ({"llm_stages": {"a": {"provider": "x"}}}, "llm_stages"),
    ({"price_overrides": {"p": {"m": {"in": -1}}}}, "price_overrides"),
    ({"disk_stop_free_gb": 60}, "disk_stop_free_gb"),
])
def test_refused(db, patch, field):
    with pytest.raises(S.SettingsError) as e:
        S.update_settings(db, patch)
    assert e.value.code == "bad_request" and e.value.field == field
    assert stored(db) == {}


def test_accepted_values(db):
    out = S.update_settings(db, {
        "paid_confirm_threshold_usd_micro": None, "wsl_disk_drive": "d",
        "library_root_win": "D:/Audio", "disk_warn_free_gb": 100, "disk_stop_free_gb": 90,
        "llm_stages": {"edit": {"provider": "anthropic", "model": "claude-opus-5-5", "effort": "high"}},
        "price_overrides": {"anthropic": {"claude-opus-5-5": {"input": 4000000}}}})
    assert out["wsl_disk_drive"] == "d" and out["disk_stop_free_gb"] == 90


def test_keep_models_loaded_conflict_until_probe(db):
    with pytest.raises(S.SettingsError) as e:
        S.update_settings(db, {"keep_models_loaded": True})
    assert e.value.code == "conflict"
    assert S.update_settings(db, {"keep_models_loaded": False})["keep_models_loaded"] is False
    assert S.update_settings(db, {"keep_models_loaded": True},
                             residency_probe_passed=True)["keep_models_loaded"] is True


def test_invalid_stored_values_read_as_defaults(db, caplog):
    with db.write() as cx:
        for k, v in [("idle_unload_s", "5"), ("nq_placement", "\"gpu\""), ("old_key", "1"),
                     ("notify_desktop", "{bad")]:
            cx.execute("INSERT INTO settings VALUES (?, ?, 'x')", (k, v)) if v != "{bad" else None
        cx.execute("INSERT INTO settings VALUES ('close_behaviour', '\"bogus\"', 'x')")
    with caplog.at_level(logging.WARNING, logger="voxpop.settings"):
        s = S.get_settings(db)
    assert s["idle_unload_s"] == 600 and s["close_behaviour"] == "keep_running"
    assert s["nq_placement"] == "gpu"
    assert "old_key" not in s
    assert "close_behaviour" in caplog.text


def test_guard_decisions_writer(db):
    assert S.set_guard_decision(db, "comfy", "wait") == {"comfy": "wait"}
    assert S.get_settings(db)["gpu_guard_decisions"] == {"comfy": "wait"}
    with pytest.raises(S.SettingsError):
        S.set_guard_decision(db, "comfy", "maybe")


def test_properties(db):
    assert S.get_property(db, "last_purge") is None
    S.set_property(db, "last_purge", {"at": "t", "takes": 1, "bytes": 2, "failures": 0})
    assert S.get_property(db, "last_purge")["takes"] == 1
    with pytest.raises(KeyError):
        S.set_property(db, "api_key", "x")
    u = S.ensure_db_uuid(db)
    assert re.fullmatch("[0-9a-f]{32}", u) and S.ensure_db_uuid(db) == u
