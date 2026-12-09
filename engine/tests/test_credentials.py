from __future__ import annotations

import json
import logging
import os
import resource

from voxpop_engine import credentials


def test_scrub_removes_four_with_one_warning(caplog):
    env = {"ANTHROPIC_API_KEY": "v1", "HF_TOKEN": "v2", "GOOGLE_APPLICATION_CREDENTIALS": "v3",
           "MY_SERVICE_SECRET": "v4", "VOXPOP_FAKE_TOKEN": "keep", "PATH": "/bin"}
    with caplog.at_level(logging.INFO, logger="voxpop_engine"):
        names = credentials.scrub_environment(env)
    assert len(names) == 4
    assert env == {"VOXPOP_FAKE_TOKEN": "keep", "PATH": "/bin"}
    warns = [r for r in caplog.records if r.levelno == logging.WARNING]
    assert len(warns) == 1
    msg = warns[0].getMessage()
    assert "ANTHROPIC_API_KEY" in msg and "v1" not in msg and "v4" not in msg


def test_scrub_nothing_no_warning(caplog):
    with caplog.at_level(logging.INFO, logger="voxpop_engine"):
        assert credentials.scrub_environment({"PATH": "/bin"}) == []
    assert not caplog.records


def test_harden_sets_core_zero():
    old = resource.getrlimit(resource.RLIMIT_CORE)
    try:
        credentials.harden_process({})
        assert resource.getrlimit(resource.RLIMIT_CORE)[0] == 0
    finally:
        resource.setrlimit(resource.RLIMIT_CORE, old)


def test_key_file_disabled_does_not_touch_fs(tmp_path):
    home = tmp_path / "nonexistent"
    assert credentials.key_file_state(home, fake=True)[0] == "disabled"
    assert credentials.key_file_state(home, dev=True)[0] == "disabled"


def test_key_file_states(tmp_path):
    home = tmp_path
    assert credentials.key_file_state(home)[0] == "missing"
    d = home / "secrets"
    d.mkdir()
    os.chmod(d, 0o700)
    f = d / "keys.json"
    f.write_text(json.dumps({"schema": 1, "keys": {}, "clients": {}}))
    os.chmod(f, 0o644)
    assert credentials.key_file_state(home)[0] == "insecure"
    os.chmod(f, 0o600)
    assert credentials.key_file_state(home)[0] == "ok"
    f.write_text(json.dumps({"schema": 9}))
    assert credentials.key_file_state(home)[0] == "unreadable"
    f.write_text("not json")
    assert credentials.key_file_state(home)[0] == "unreadable"
    f.write_text(json.dumps({"schema": 1}))
    os.chmod(d, 0o755)
    assert credentials.key_file_state(home)[0] == "insecure"
