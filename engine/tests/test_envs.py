"""Environment health from the stamp, no subprocess (SPEC §14.7, §6.8)."""
from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path
from typing import Any

import pytest

from voxpop_engine import config, envs

LOCK = config.REPO_DIR / "setup" / "envs" / "control" / "env.lock.json"


def build_env(paths: Any, key: str = "control", *, standard: str | None = "pass",
              stale: bool = False, packages: bool = True) -> Path:
    root = paths.installs / "envs" / key
    (root / "bin").mkdir(parents=True)
    (root / "bin" / "python").write_text("")
    (root / "pyvenv.cfg").write_text("home = /x\n")
    site = root / "lib" / "python3.12" / "site-packages"
    site.mkdir(parents=True)
    if packages:
        want = envs._locked_set(LOCK.parent / "requirements.lock.txt")
        for name, version in want.items():
            (site / f"{name.replace('-', '_')}-{version}.dist-info").mkdir()
    stamp: dict[str, Any] = {"schema": 1, "env": key, "size_bytes": 1234,
                             "env_lock_sha256": "0" * 64 if stale
                             else hashlib.sha256(LOCK.read_bytes()).hexdigest()}
    if standard:
        stamp["standard_check"] = {"state": standard, "at": "2026-12-09T10:01:12.000Z"}
    (root / envs.STAMP_NAME).write_text(json.dumps(stamp))
    return root


def test_not_installed(paths: Any) -> None:
    h = envs.health_check(paths, "control")
    assert (h.state, h.installed) == ("not_run", False)
    assert "setup-engine.sh control" in h.reason


def test_healthy_from_stamp_without_subprocess(paths: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    build_env(paths)

    def boom(*a: Any, **k: Any) -> None:
        raise AssertionError("subprocess")
    monkeypatch.setattr(subprocess, "Popen", boom)
    h = envs.health_check(paths, "control")
    assert (h.state, h.installed, h.size_bytes) == ("pass", True, 1234)
    assert h.checked_at == "2026-12-09T10:01:12.000Z"


def test_missing_standard_check_is_not_run(paths: Any) -> None:
    build_env(paths, standard=None)
    h = envs.health_check(paths, "control")
    assert (h.state, h.installed) == ("not_run", True)
    assert envs.quick_check(paths, "control").state == "pass"


def test_failed_standard_check(paths: Any) -> None:
    build_env(paths, standard="fail")
    assert envs.health_check(paths, "control").state == "fail"


def test_stale_lock_is_env_stale(paths: Any) -> None:
    build_env(paths, stale=True)
    h = envs.health_check(paths, "control")
    assert h.state == "fail" and "env_stale" in h.reason and h.installed


def test_distribution_drift_fails(paths: Any) -> None:
    build_env(paths, packages=False)
    h = envs.quick_check(paths, "control")
    assert h.state == "fail" and "differ from the lock" in h.reason


def test_missing_interpreter_fails(paths: Any) -> None:
    root = build_env(paths)
    (root / "bin" / "python").unlink()
    assert envs.quick_check(paths, "control").state == "fail"


def test_unknown_env_and_garbage_stamp(paths: Any) -> None:
    assert envs.quick_check(paths, "nope").state == "fail"
    root = paths.installs / "envs" / "control"
    root.mkdir(parents=True)
    (root / envs.STAMP_NAME).write_text("{not json")
    h = envs.quick_check(paths, "control")
    assert h.state == "not_run" and not h.installed


def test_catalogue_order_and_fields(paths: Any) -> None:
    assert envs.engine_keys() == ["chatterbox"]
    v = envs.engine_view(paths, "chatterbox", fake=False)
    assert v["kind"] == "local" and v["host_key"] == "chatterbox" and v["env_key"] == "chatterbox"
    assert v["installed"] is False and v["health"]["state"] == "not_run"
    assert [m["key"] for m in v["models"]] == ["chatterbox-en", "chatterbox-mtl-v2"]
    assert v["models"][0]["default"] and v["models"][1]["lab_only"]
    assert v["pilot"] == "baseline" and v["capabilities"] is None


def test_fake_reports_installed(paths: Any) -> None:
    v = envs.engine_view(paths, "chatterbox", fake=True)
    assert v["fake"] and v["installed"] and v["health"]["state"] == "pass"
    assert v["models"][0]["model_rev"] == "0" * 40
