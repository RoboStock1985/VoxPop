"""T2 smoke tests (SPEC §9.7.3, §17.4): parity and NQ, on the real environments.

They run only when the T2 guards hold (conftest). They load no model and create no CUDA context:
each runs ``voxpop_engine.envcheck`` in the environment's own interpreter (standard mode), which
checks the pinned distributions, imports, the CUDA arch list without a context, and the
weights' presence. The real-model smoke (``parity_smoke``) is a step of ``tools/gpu_window.py``.
"""
from __future__ import annotations

import json
import os
import subprocess
from datetime import datetime, timezone
from pathlib import Path

import pytest

from tests_gpu import conftest as gate

ENGINE = Path(__file__).resolve().parent.parent


# ---- the gate itself, on fakes: always runs, touches nothing -------------------------------

def _no_machine():
    raise AssertionError("the real machine must not be built when a flag check refuses")


def _eval(env, flag=True, today="20261210"):
    now = datetime(int(today[:4]), int(today[4:6]), int(today[6:]), 12, tzinfo=timezone.utc)
    return gate.evaluate(flag_given=flag, env=env, now=now, machine_factory=_no_machine,
                         library=lambda: Path("/nonexistent"))


@pytest.mark.no_gate
def test_gate_refuses_without_the_flag():
    assert _eval({"VOXPOP_GPU_WINDOW": "20261210"}, flag=False).startswith("no_go_ahead")


@pytest.mark.no_gate
def test_gate_refuses_without_a_date_a_bad_date_or_an_old_date():
    assert _eval({}).startswith("no_go_ahead")
    assert _eval({"VOXPOP_GPU_WINDOW": "yes"}).startswith("bad_go_ahead")
    assert _eval({"VOXPOP_GPU_WINDOW": "20261209"}).startswith("stale_go_ahead")


@pytest.mark.no_gate
def test_gate_refuses_a_test_lease_dir_and_fake_mode():
    good = {"VOXPOP_GPU_WINDOW": "20261210"}
    assert _eval({**good, "VOXPOP_GPU_LEASE_DIR": "/tmp/x"}).startswith("test_lease_dir")
    assert _eval({**good, "VOXPOP_FAKE_GPU": "1"}).startswith("fake_mode")


# ---- the smoke tests, real environments ----------------------------------------------------

def _envcheck(env_name: str) -> dict:
    home = gate.real_app_home(os.environ)
    python = home / "envs" / env_name / "bin" / "python"
    if not python.exists():
        pytest.skip(f"not_run: environment {env_name} isn't installed at {python.parent.parent}")
    env = {**os.environ, "PYTHONPATH": str(ENGINE), "VOXPOP_HOME": str(home),
           "PYTHONDONTWRITEBYTECODE": "1"}
    proc = subprocess.run([str(python), "-s", "-m", "voxpop_engine.envcheck", "--env", env_name],
                          capture_output=True, text=True, timeout=600, cwd=ENGINE, env=env)
    try:
        doc = json.loads(proc.stdout)
    except ValueError:
        pytest.fail(f"envcheck {env_name} gave no JSON (exit {proc.returncode}): "
                    f"{proc.stderr[-500:]}")
    bad = [c for c in doc["checks"] if c["state"] not in ("pass", "not_measurable")]
    assert doc["state"] == "pass", f"envcheck {env_name} failed: {bad}"
    return doc


def test_parity_smoke_chatterbox_env(gpu_home):
    doc = _envcheck("chatterbox")
    assert doc["env"] == "chatterbox"


def test_nq_smoke_env(gpu_home):
    doc = _envcheck("nq")
    assert doc["env"] == "nq"
