"""lifecycle.py tests: identity over /proc fixtures and real dummy processes, pid file, lock."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from voxpop_engine import config, lifecycle

FIXTURES = Path(__file__).parent / "fixtures" / "proc"


def build_proc(root: Path, name: str, paths: config.Paths) -> Path:
    """Materialise fixtures/proc/<name>.json as a fake /proc tree under ``root``."""
    text = (FIXTURES / f"{name}.json").read_text()
    text = text.replace("{APP}", str(paths.app_home)).replace("{INSTALL}", str(paths.installs))
    proc_root = root / f"proc-{name}"
    proc_root.mkdir()
    for p in json.loads(text)["procs"]:
        d = proc_root / str(p["pid"])
        d.mkdir()
        (d / "cmdline").write_bytes(b"".join(a.encode() + b"\0" for a in p["argv"]))
        (d / "environ").write_bytes(b"".join(f"{k}={v}".encode() + b"\0"
                                             for k, v in p["env"].items()))
        # field 3 state, 4 ppid, ... field 22 starttime; the name has a space and parenthesis
        rest = [p.get("state", "S"), str(p["ppid"])] + ["0"] * 17 + [str(1000 + p["pid"])] + ["0"]
        (d / "stat").write_text(f"{p['pid']} (py thon) " + " ".join(rest) + "\n")
        os.symlink(p.get("cwd", "/"), d / "cwd")
        os.symlink(p.get("exe", "/usr/bin/python3"), d / "exe")
    return proc_root


def roles(paths: config.Paths, proc_root: Path) -> dict[int, str]:
    return {i.pid: i.role for i in lifecycle.find_processes(paths, proc_root=proc_root,
                                                           self_pid=-1)}


def test_matcher_over_voxpop_fixture(paths: config.Paths, tmp_path: Path) -> None:
    root = build_proc(tmp_path, "voxpop", paths)
    assert roles(paths, root) == {
        100: "engine", 101: "gpu_host", 102: "gpu_host", 103: "nq_worker",
        104: "model_server", 105: "helper", 110: "engine"}  # 110: relative --home vs cwd
    info = {i.pid: i for i in lifecycle.find_processes(paths, proc_root=root, self_pid=-1)}
    assert info[100].start_ticks == 1100
    assert not info[101].orphan          # parent 100 is its ppid and alive
    assert info[102].orphan              # ppid 1 is not VOXPOP_PARENT_PID 100
    assert info[103].orphan is False and not info[100].orphan
    # no VOXPOP_PARENT_PID: orphan only when the parent is pid 1
    assert not info[104].orphan


def test_orphan_without_parent_env_and_gone_parent(paths: config.Paths, tmp_path: Path) -> None:
    root = build_proc(tmp_path, "voxpop", paths)
    (root / "105" / "stat").write_text("105 (x) S 1 " + "0 " * 30)
    (root / "101" / "stat").write_text("101 (x) S 100 " + "0 " * 30)
    import shutil
    shutil.rmtree(root / "100")
    info = {i.pid: i for i in lifecycle.find_processes(paths, proc_root=root, self_pid=-1)}
    assert info[105].orphan      # no env, parent is pid 1
    assert info[101].orphan      # its parent is gone


def test_self_is_excluded(paths: config.Paths, tmp_path: Path) -> None:
    root = build_proc(tmp_path, "voxpop", paths)
    found = lifecycle.find_processes(paths, proc_root=root, self_pid=100)
    assert 100 not in {i.pid for i in found}


def test_other_apps_never_match(paths: config.Paths, tmp_path: Path) -> None:
    root = build_proc(tmp_path, "other_apps", paths)
    assert roles(paths, root) == {}


def test_other_uid_is_skipped(paths: config.Paths, tmp_path: Path, monkeypatch: Any) -> None:
    root = build_proc(tmp_path, "voxpop", paths)
    real_uid = os.getuid()
    monkeypatch.setattr(os, "getuid", lambda: real_uid + 1)
    assert roles(paths, root) == {}


def test_same_process_guards_pid_reuse(paths: config.Paths, tmp_path: Path) -> None:
    root = build_proc(tmp_path, "voxpop", paths)
    info = next(i for i in lifecycle.find_processes(paths, proc_root=root, self_pid=-1)
                if i.pid == 100)
    assert lifecycle.same_process(info, root)
    stat = (root / "100" / "stat").read_text().replace(" 1100 ", " 9999 ")
    (root / "100" / "stat").write_text(stat)
    assert not lifecycle.same_process(info, root)
    (root / "100" / "stat").unlink()
    assert not lifecycle.same_process(info, root)


@pytest.mark.parametrize(("argv", "module"), [
    (["/venv/bin/python", "-m", "voxpop_engine", "--fake"], "voxpop_engine"),
    (["python3.12", "-u", "-W", "ignore", "-m", "voxpop_engine"], "voxpop_engine"),
    (["python", "-X", "dev", "-mvoxpop_engine.gpu_worker"], "voxpop_engine.gpu_worker"),
    (["python", "--check-hash-based-pycs", "always", "-m", "m"], "m"),
    (["python", "-c", "pass", "-m", "voxpop_engine"], None),
    (["python", "script.py", "-m", "voxpop_engine"], None),
    (["python", "-", "-m", "voxpop_engine"], None),
    (["bash", "-m", "voxpop_engine"], None),
    (["python", "-m"], None),
    ([], None),
])
def test_python_module_parsing(argv: list[str], module: str | None) -> None:
    assert lifecycle.python_module(argv) == module


# -- a real process that only looks like an engine ---------------------------------------------

@pytest.fixture
def dummy_engine(tmp_path: Path) -> Iterator[Any]:
    pkg = tmp_path / "dummy" / "voxpop_engine"
    pkg.mkdir(parents=True)
    (pkg / "__init__.py").write_text("")
    (pkg / "__main__.py").write_text(
        "import time\nprint('ready', flush=True)\nwhile True:\n    time.sleep(0.05)\n")
    procs: list[subprocess.Popen[bytes]] = []

    def start(*args: str) -> subprocess.Popen[bytes]:
        env = {k: v for k, v in os.environ.items() if k != "VOXPOP_HOME"}
        p = subprocess.Popen([sys.executable, "-m", "voxpop_engine", *args],
                             cwd=tmp_path / "dummy", env=env, stdout=subprocess.PIPE)
        procs.append(p)
        assert p.stdout is not None and p.stdout.readline() == b"ready\n"
        return p

    try:
        yield start
    finally:
        for p in procs:
            p.kill()
            p.wait(timeout=10)
            if p.stdout:
                p.stdout.close()


def test_real_process_matching(paths: config.Paths, dummy_engine: Any, tmp_path: Path) -> None:
    mine = dummy_engine("--home", str(paths.app_home))
    other = dummy_engine("--home", str(tmp_path / "other"))
    found = {i.pid: i for i in lifecycle.find_processes(paths)}
    assert found[mine.pid].role == "engine"
    assert other.pid not in found
    assert mine.pid not in {i.pid for i in lifecycle.find_processes(paths, self_pid=mine.pid)}
    assert lifecycle.same_process(found[mine.pid])
    mine.kill()
    mine.wait(timeout=10)
    assert not lifecycle.same_process(found[mine.pid])


# -- pid file and lock -------------------------------------------------------------------------

def test_pidfile_is_written_and_removed_only_by_its_owner(paths: config.Paths) -> None:
    lifecycle.write_pidfile(paths)
    assert paths.pid_file.read_text() == f"{os.getpid()}\n"
    assert not paths.pid_file.with_name("engine.pid.part").exists()
    assert not lifecycle.remove_pidfile(paths, pid=os.getpid() + 1)
    assert paths.pid_file.exists()
    assert lifecycle.remove_pidfile(paths)
    assert not paths.pid_file.exists()
    assert not lifecycle.remove_pidfile(paths)


def test_lock_is_exclusive_and_the_file_is_kept(paths: config.Paths) -> None:
    first = lifecycle.acquire_engine_lock(paths)
    assert first.held and lifecycle.lock_path(paths) == paths.app_home / "engine.lock"
    with pytest.raises(lifecycle.EngineLockHeld):
        lifecycle.acquire_engine_lock(paths)
    first.release()
    assert lifecycle.lock_path(paths).exists()   # never deleted
    with lifecycle.acquire_engine_lock(paths) as again:
        assert again.held
    assert lifecycle.lock_path(paths).exists()


def test_lock_is_not_inherited_by_children(paths: config.Paths) -> None:
    lock = lifecycle.acquire_engine_lock(paths)
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
    try:
        lock.release()
        again = lifecycle.acquire_engine_lock(paths)   # the child must not hold it
        again.release()
    finally:
        child.kill()
        child.wait(timeout=10)
