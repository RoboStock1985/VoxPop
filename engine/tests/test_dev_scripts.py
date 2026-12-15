"""The dev scripts and the process/lease-holder helpers (SPEC §9.13, §9.7.2, §9.8.3, §9.11).

Fakes only: ``selfcheck.sh`` runs the worker's fake loop, ``dev-engine.sh`` starts a fake engine on
a throwaway root, and ``lease_holder`` works on a test lease directory.
"""
from __future__ import annotations

import fcntl
import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import pytest

from tests.helpers import procs, roots
from voxpop_engine import fake_device, lease

ENGINE_DIR = Path(__file__).resolve().parents[1]
SELFCHECK = ENGINE_DIR / "selfcheck.sh"
DEV_ENGINE = ENGINE_DIR / "dev-engine.sh"


@pytest.fixture
def root():
    r = roots.make_root("devs")
    yield r
    shutil.rmtree(r, ignore_errors=True)


def _sleeper(*argv: str, env: dict[str, str] | None = None) -> subprocess.Popen[bytes]:
    code = "import time; time.sleep(60)"
    return subprocess.Popen([sys.executable, "-c", code, *argv],
                            env={**os.environ, **(env or {})})


def _reap(p: subprocess.Popen[bytes]) -> None:
    if p.poll() is None:
        p.kill()
    p.wait(timeout=10)


# --- helpers/procs.py ----------------------------------------------------------------------------

def test_procs_finds_by_argv_and_env_and_kills_only_fake(root):
    home = str(root / "home")
    other = str(root / "other")
    fake_p = _sleeper("--home", home, "--fake")
    real_p = _sleeper("--home", home)
    env_p = _sleeper(env={procs.OWNER_ENV: home})
    elsewhere = _sleeper("--home", other, "--fake")
    try:
        time.sleep(0.3)
        found = {p.pid: p for p in procs.find(home)}
        assert set(found) == {fake_p.pid, real_p.pid, env_p.pid}
        assert found[env_p.pid].why == "env" and found[fake_p.pid].why == "argv"
        killed = procs.kill_fake(home)
        assert [p.pid for p in killed] == [fake_p.pid]
        fake_p.wait(timeout=10)
        assert real_p.poll() is None and env_p.poll() is None and elsewhere.poll() is None
        with pytest.raises(AssertionError, match="processes left over"):
            procs.assert_none_left(home, grace_s=0.2)
        assert real_p.poll() is None            # not fake: never killed
    finally:
        for p in (fake_p, real_p, env_p, elsewhere):
            _reap(p)
    procs.assert_none_left(home, grace_s=0.5)
    assert procs.find(other) == []


def test_procs_assert_none_left_cleans_up_fake_leftovers(root):
    home = str(root / "home")
    p = _sleeper("--home", home, "--fake")
    try:
        time.sleep(0.3)
        with pytest.raises(AssertionError):
            procs.assert_none_left(home, grace_s=0.1)
        p.wait(timeout=10)
        assert p.returncode == -signal.SIGKILL
    finally:
        _reap(p)


# --- helpers/lease_holder.py ---------------------------------------------------------------------

def test_lease_holder_plays_another_app(root):
    ldir, home = root / "lease", root / "home"
    cmd = [sys.executable, "-m", "tests.helpers.lease_holder", "--lease-dir", str(ldir),
           "--home", str(home), "--hold-s", "0.6", "--gap-s", "0.2", "--times", "2"]
    p = subprocess.Popen(cmd, cwd=ENGINE_DIR, stdout=subprocess.PIPE, text=True)
    held_seen = 0
    try:
        assert p.stdout is not None
        probe = os.open(ldir / lease.LOCK_NAME, os.O_RDWR | os.O_CREAT | os.O_CLOEXEC, 0o600)
        for ln in p.stdout:
            ev = json.loads(ln)
            if ev["ev"] == "held":
                held_seen += 1
                with pytest.raises(BlockingIOError):
                    fcntl.flock(probe, fcntl.LOCK_EX | fcntl.LOCK_NB)
                note = lease.read_holder_note(ldir)
                assert note is not None
                assert (note.app, note.pid, note.host) == ("otherapp", p.pid, "otherapp")
            if ev["ev"] == "released":
                fcntl.flock(probe, fcntl.LOCK_EX | fcntl.LOCK_NB)   # free between sections
                fcntl.flock(probe, fcntl.LOCK_UN)
        assert p.wait(timeout=10) == 0
        os.close(probe)
    finally:
        _reap(p)
    assert held_seen == 2
    entries = fake_device.parse_ledger(fake_device.ledger_path(home).read_text())
    assert [e.kind for e in entries] == ["enter", "exit", "enter", "exit"]
    assert fake_device.replay_ledger(entries) == []
    assert lease.read_holder_note(ldir) is None


def test_lease_holder_waits_for_a_holder_and_stops_on_sigterm(root):
    ldir, home = root / "lease", root / "home"
    fd = os.open(ldir / lease.LOCK_NAME, os.O_RDWR | os.O_CREAT | os.O_CLOEXEC, 0o600)
    fcntl.flock(fd, fcntl.LOCK_EX)
    p = subprocess.Popen([sys.executable, "-m", "tests.helpers.lease_holder", "--lease-dir",
                          str(ldir), "--home", str(home), "--hold-s", "30", "--times", "3"],
                         cwd=ENGINE_DIR, stdout=subprocess.PIPE, text=True)
    try:
        assert p.stdout is not None
        assert json.loads(p.stdout.readline())["ev"] == "waiting"
        time.sleep(0.4)
        assert p.poll() is None and lease.read_holder_note(ldir) is None
        fcntl.flock(fd, fcntl.LOCK_UN)
        assert json.loads(p.stdout.readline())["ev"] == "held"
        p.send_signal(signal.SIGTERM)
        assert p.wait(timeout=10) == 0
        assert lease.read_holder_note(ldir) is None
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)      # released
    finally:
        os.close(fd)
        _reap(p)


def test_lease_holder_refuses_the_real_lease_directory(root):
    real = lease.real_lease_dir()
    p = subprocess.run([sys.executable, "-m", "tests.helpers.lease_holder", "--lease-dir",
                        str(real), "--home", str(root / "home"), "--times", "1"],
                       cwd=ENGINE_DIR, capture_output=True, text=True, timeout=30)
    assert p.returncode == 1 and "refuses" in p.stderr
    assert p.stdout == ""


# --- selfcheck.sh --------------------------------------------------------------------------------

def _selfcheck(*args: str, env: dict[str, str] | None = None) -> tuple[int, list[dict], str]:
    r = subprocess.run(["/bin/bash", str(SELFCHECK), *args], capture_output=True, text=True,
                       env={**os.environ, **(env or {})}, timeout=240)
    return r.returncode, [json.loads(ln) for ln in r.stdout.splitlines() if ln.strip()], r.stderr


def test_selfcheck_control_passes_with_json_lines():
    code, lines, _ = _selfcheck("control")
    assert code == 0, lines
    kinds = [ln["kind"] for ln in lines]
    assert kinds[-1] == "selfcheck_summary" and set(kinds[:-1]) == {"selfcheck"}
    summary = lines[-1]
    assert summary["env"] == "control" and summary["result"] == "pass"
    assert [s["name"] for s in summary["steps"]] == ["fake", "no_torch"]
    worker = lines[0]
    assert (worker["host"], worker["env"], worker["mode"], worker["result"]) == (
        "chatterbox", "control", "fake", "pass")
    names = {c["name"] for c in worker["checks"]}
    assert {"round_trip", "torch_not_imported"} <= names
    assert all(c["state"] == "pass" for ln in lines[:-1] for c in ln["checks"])


def test_selfcheck_reports_a_missing_environment_and_a_bad_name(root):
    code, lines, _ = _selfcheck("nq", env={"VOXPOP_HOME": str(root / "install")})
    assert code == 1
    assert lines[0]["result"] == "fail" and lines[0]["checks"][0]["name"] == "environment"
    assert lines[-1]["kind"] == "selfcheck_summary" and lines[-1]["result"] == "fail"
    code, lines, err = _selfcheck("bogus")
    assert code == 2 and lines == [] and "unknown environment" in err


def test_selfcheck_nq_fake_loop_runs_on_the_named_interpreter(root):
    # An 'nq' interpreter that is control's python behind a wrapper: the fake loop must pass;
    # the real-imports step must not (control has no faster-whisper), and the exit code says so.
    py = root / "install" / "envs" / "nq" / "bin" / "python"
    py.parent.mkdir(parents=True)
    py.write_text(f'#!/bin/sh\nexec "{sys.executable}" "$@"\n')
    py.chmod(0o755)
    code, lines, _ = _selfcheck("nq", env={"VOXPOP_HOME": str(root / "install")})
    assert lines[0]["host"] == "nq" and lines[0]["mode"] == "fake"
    assert lines[0]["result"] == "pass", lines[0]
    assert lines[1]["mode"] == "real" and lines[1]["result"] == "fail"
    assert code == 1


# --- dev-engine.sh -------------------------------------------------------------------------------

def _port_free(port: int) -> bool:
    with socket.socket() as s:
        return s.connect_ex(("127.0.0.1", port)) != 0


def test_dev_engine_starts_on_8690_on_a_fresh_root_and_stops_cleanly():
    if not _port_free(8690):
        pytest.skip("port 8690 is in use")
    old = Path("/tmp/vp-dev-0dc0ffee")
    keep = Path("/tmp/vp-dev-notahexroot")
    for d in (old, keep):
        d.mkdir(exist_ok=True)
        os.utime(d, (time.time() - 3 * 86400,) * 2)
    p = subprocess.Popen(["/bin/bash", str(DEV_ENGINE)], stdout=subprocess.PIPE,
                         stderr=subprocess.PIPE, text=True)
    dev_root: Path | None = None
    try:
        assert p.stdout is not None
        ready = None
        deadline = time.monotonic() + 60
        for ln in p.stdout:
            if ln.startswith("dev root:"):
                dev_root = Path(ln.split(":", 1)[1].strip())
            if ln.startswith("VP_READY"):
                ready = json.loads(ln.partition(" ")[2])
                break
            assert time.monotonic() < deadline
        assert ready is not None and dev_root is not None
        assert dev_root.parent == Path("/tmp") and dev_root.name.startswith("vp-dev-")
        assert len(dev_root.name) == len("vp-dev-") + 8
        assert sorted(c.name for c in dev_root.iterdir()) == ["home", "lease", "library", "models"]
        assert not old.exists() and keep.exists()
        with urllib.request.urlopen("http://127.0.0.1:8690/api/health", timeout=10) as r:
            assert r.status in (200, 204)
        p.send_signal(signal.SIGTERM)
        assert p.wait(timeout=60) == 0
        procs.assert_none_left(dev_root / "home")
    finally:
        _reap(p)
        for d in (old, keep):
            shutil.rmtree(d, ignore_errors=True)
        if dev_root and dev_root.name.startswith("vp-dev-"):
            shutil.rmtree(dev_root, ignore_errors=True)
