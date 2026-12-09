"""run-engine.sh (SPEC 4.2): env checks and the exact environment allowlist, against a temp home
whose `control` python is a stub script. No real engine, model or GPU is touched."""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / "engine" / "run-engine.sh"
LOCK = REPO / "setup" / "envs" / "control" / "env.lock.json"


def run(home: Path, extra_env: dict[str, str] | None = None, args: tuple[str, ...] = ()):
    env = {"PATH": "/usr/bin:/bin", "HOME": str(home / "h"), "VOXPOP_HOME": str(home),
           "SECRET_TOKEN": "x", "BASH_ENV": "/nonexistent", "HTTPS_PROXY": "http://p"}
    env.update(extra_env or {})
    return subprocess.run(["/bin/bash", str(SCRIPT), *args], env=env, capture_output=True,
                          text=True, timeout=30, cwd="/")


def make_env(home: Path, sha: str | None = None) -> None:
    b = home / "envs" / "control" / "bin"
    b.mkdir(parents=True)
    py = b / "python"
    py.write_text('#!/bin/sh\necho "ARGS:$*"\necho "CWD:$(pwd)"\n/usr/bin/env\n')
    py.chmod(0o755)
    sha = sha or hashlib.sha256(LOCK.read_bytes()).hexdigest()
    (home / "envs" / "control" / "voxpop-env.json").write_text(
        json.dumps({"env_lock_sha256": sha}), encoding="utf-8")


def test_lf_only_and_executable_bit_not_needed() -> None:
    assert b"\r" not in SCRIPT.read_bytes()


def test_no_env(tmp_path: Path) -> None:
    r = run(tmp_path)
    assert r.returncode == 3
    line = r.stdout.strip()
    assert line.startswith("VP_ERROR ")
    doc = json.loads(line[len("VP_ERROR "):])
    assert doc["code"] == "no_env"
    assert "setup-engine.sh control" in doc["message"]


def test_env_mismatch(tmp_path: Path) -> None:
    make_env(tmp_path, sha="0" * 64)
    r = run(tmp_path)
    assert r.returncode == 3
    doc = json.loads(r.stdout.strip()[len("VP_ERROR "):])
    assert doc["code"] == "env_mismatch"


def test_missing_stamp_is_mismatch(tmp_path: Path) -> None:
    make_env(tmp_path)
    (tmp_path / "envs" / "control" / "voxpop-env.json").unlink()
    r = run(tmp_path)
    assert r.returncode == 3 and '"env_mismatch"' in r.stdout


def test_stub_sees_only_allowlist(tmp_path: Path) -> None:
    make_env(tmp_path)
    r = run(tmp_path, {"VOXPOP_FOO": "1", "USER": "u", "LOGNAME": "u",
                       "WSL_DISTRO_NAME": "Ubuntu", "WSL_INTEROP": "/run/x"},
            args=("--port", "1"))
    assert r.returncode == 0, r.stderr
    lines = r.stdout.splitlines()
    assert lines[0] == "ARGS:-s -m voxpop_engine --port 1"
    assert lines[1] == f"CWD:{REPO / 'engine'}"
    got = dict(ln.split("=", 1) for ln in lines[2:] if "=" in ln)
    got.pop("PWD", None)
    got.pop("SHLVL", None)
    got.pop("_", None)
    assert got == {
        "HOME": str(tmp_path / "h"), "USER": "u", "LOGNAME": "u",
        "PATH": f"{tmp_path}/bin:/usr/local/bin:/usr/bin:/bin",
        "LANG": "C.UTF-8", "PYTHONUNBUFFERED": "1", "PYTHONDONTWRITEBYTECODE": "1",
        "WSL_DISTRO_NAME": "Ubuntu", "WSL_INTEROP": "/run/x",
        "VOXPOP_HOME": str(tmp_path), "VOXPOP_FOO": "1",
    }


def test_unset_optional_vars_are_absent(tmp_path: Path) -> None:
    make_env(tmp_path)
    r = run(tmp_path)
    assert r.returncode == 0
    assert "USER=" not in r.stdout and "WSL_INTEROP=" not in r.stdout
    assert "SECRET_TOKEN" not in r.stdout and "BASH_ENV" not in r.stdout
