"""The server shim (SPEC §8.14 steps 1-6, §10.3.9, §10.4.8).

In-process: the command line, the supervisor-gone rule, the install home, the lock's per-env
settings, and the server's environment: built from nothing by ``hostenv.build`` exactly as a
host's of the same environment, plus the ownership marker, with no keys or tokens.

In real processes, with fake servers only and a temporary lease (acceptance): a fake server
started through the shim keeps the shim's pid, leads its own process group and session, carries
the marker, holds the engine's lease open file description (OFD), and gets SIGTERM, never
SIGKILL, when its supervisor dies, even when the supervisor ignored and blocked SIGTERM. The
server keeps the OFD, and the lock with it, alive until it exits. A server whose executable is
under ``<install home>/envs/<key>/`` is the sweep's ``model_server``. Every failure exits 1 and
starts nothing.

The real lease directory is guarded (C10). Only processes these tests start are signalled.
"""
from __future__ import annotations

import fcntl
import json
import os
import shutil
import signal
import subprocess
import sys
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest

from voxpop_engine import hostenv, lease, lifecycle
from voxpop_engine import protocol as P
from voxpop_engine import server_shim as S
from voxpop_engine.backends import MODELS_ENV
from voxpop_engine.lease import LeaseClient

ENGINE_DIR = Path(__file__).resolve().parents[1]
KEY = "zonos3"                      # a model environment's key that serves through a server
NB = fcntl.LOCK_EX | fcntl.LOCK_NB
# Variables a host's environment never holds (§5.4.5) and credentials (dummy values).
JUNK = {"DISPLAY": ":0", "SSH_AUTH_SOCK": "/tmp/vp-no-agent", "http_proxy": "http://127.0.0.1:9",
        "WSL_INTEROP": "/run/WSL/1_interop", "PYTHONPATH": "/nonexistent-vp-shadow"}
SECRETS = {"OPENAI_API_KEY": "sk-proj-" + "q7" * 12, "HF_TOKEN": "hf_" + "Zx9" * 8,
           "SHIM_TEST_SECRET": "not-for-servers-31", "AWS_ACCESS_KEY_ID": "AKIAVPSHIMTEST0000"}
SIGBIT = {sig: 1 << (int(sig) - 1) for sig in (signal.SIGTERM, signal.SIGINT)}


@pytest.fixture(autouse=True)
def _real_lease_guard() -> Iterator[None]:
    real = lease.forbid_real_lease_dir()
    lease.clear_guard_hits()
    try:
        yield
    finally:
        hits = lease.guard_hits()
        lease.allow_paths(real)
        lease.clear_guard_hits()
    assert not hits, f"the real lease directory was touched: {hits}"


@pytest.fixture
def lease_dir(vp_root: Path) -> Path:
    return vp_root / "lease"


@pytest.fixture
def ofd(lease_dir: Path) -> Iterator[dict[str, Any]]:
    """The engine's OFD on the temporary lease (§10.3.2), in a box so a test can close it."""
    client = LeaseClient(lease_dir, fake=True)
    client.run_checks()
    box: dict[str, Any] = {"fd": client.open_ofd()}
    yield box
    if box["fd"] is not None:
        os.close(box["fd"])


@pytest.fixture
def started() -> Iterator[list[Any]]:
    """Processes a test starts: ``Popen`` objects, or ``(pid, start ticks)`` of a grandchild.
    Any still running at the end is killed; only these, never anything else."""
    procs: list[Any] = []
    yield procs
    for item in procs:
        if isinstance(item, subprocess.Popen):
            if item.poll() is None:
                item.kill()
                item.wait(10)
        else:
            pid, ticks = item
            if ticks is not None and lease.process_matches(pid, ticks):
                os.kill(pid, signal.SIGKILL)


# ---------------------------------------------------------------------------
# Helpers and the scripts the processes run
# ---------------------------------------------------------------------------

def supervisor_env(paths: Any, fd: int, **extra: str) -> dict[str, str]:
    """What the engine gives a supervisor host (worker_client's ``_environment``), with the
    test as the engine, plus variables that must never reach a server."""
    engine = {k: v for k, v in os.environ.items() if k in ("USER", "LOGNAME")}
    engine["VOXPOP_NETGUARD"] = "1"
    env = hostenv.build(paths, KEY, KEY, engine_environ=engine,
                        extra={MODELS_ENV: str(paths.models_dir), P.LEASE_FD_ENV: str(fd)})
    env.update(JUNK)
    env.update(SECRETS)
    env.update(extra)
    return env


def shim_argv(paths: Any, fd: int | str, *server: str) -> list[str]:
    return [sys.executable, "-s", "-m", S.MODULE, "--home", str(paths.app_home), "--host", KEY,
            "--lease-fd", str(fd), "--", *server]


FAKE_SERVER = r'''
import ctypes, json, os, signal, sys, time
report, fd = sys.argv[1], int(sys.argv[2])
def mask(name):         # as exec left it: Python's start-up changes neither SIGTERM nor a SIG_IGN
    with open("/proc/self/status") as f:
        return next(int(l.split()[1], 16) for l in f if l.startswith(name + ":"))
pdeathsig = ctypes.c_int(0)
ctypes.CDLL(None).prctl(2, ctypes.byref(pdeathsig), 0, 0, 0)       # PR_GET_PDEATHSIG
st = os.fstat(fd)
info = {"pid": os.getpid(), "ppid": os.getppid(), "pgid": os.getpgrp(), "sid": os.getsid(0),
        "pdeathsig": pdeathsig.value, "sigign": mask("SigIgn"), "sigblk": mask("SigBlk"),
        "cwd": os.getcwd(), "env": dict(os.environ), "lease": [st.st_dev, st.st_ino],
        "lease_target": os.readlink(f"/proc/self/fd/{fd}")}
def on_term(signum, frame):
    with open(report + ".term", "w") as f:
        f.write(str(signum))
    os._exit(0)
signal.signal(signal.SIGTERM, on_term)
with open(report + ".part", "w") as f:
    json.dump(info, f)
os.replace(report + ".part", report)
while True:
    time.sleep(0.05)
'''

SUPERVISOR = r'''
import os, signal, subprocess, sys
fd, log = int(sys.argv[1]), sys.argv[2]
signal.signal(signal.SIGTERM, signal.SIG_IGN)        # a careless supervisor: the shim must not
signal.signal(signal.SIGINT, signal.SIG_IGN)         # pass any of this on to its server
signal.pthread_sigmask(signal.SIG_BLOCK, {signal.SIGTERM})
with open(log, "ab") as out:
    shim = subprocess.Popen(sys.argv[3:], stdin=subprocess.DEVNULL, stdout=out, stderr=out,
                            pass_fds=(fd,))
print(shim.pid, flush=True)
sys.stdin.readline()
os._exit(0)          # the supervisor dies; its server's PDEATHSIG fires
'''


def wait_for(check: Callable[[], Any], timeout: float, what: str) -> Any:
    deadline = time.monotonic() + timeout
    while True:
        value = check()
        if value:
            return value
        assert time.monotonic() < deadline, f"timed out waiting for {what}"
        time.sleep(0.05)


def read_report(path: Path, timeout: float = 30.0) -> dict[str, Any]:
    wait_for(path.exists, timeout, f"the fake server's report {path.name}")
    return json.loads(path.read_text())


def running(pid: int) -> bool:
    try:
        state = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[0]
    except (OSError, IndexError):
        return False
    return state not in ("Z", "X")


def fdinfo(pid: int, fd: int) -> dict[str, str]:
    text = Path(f"/proc/{pid}/fdinfo/{fd}").read_text()
    return {k.strip(): v.strip() for k, _, v in (line.partition(":") for line in text.splitlines())}


def lock_is_free(lease_dir: Path) -> bool:
    """A fresh OFD of the lease file tries the lock (as another app would) and lets it go."""
    probe = os.open(lease_dir / lease.LOCK_NAME, os.O_RDWR | os.O_CLOEXEC)
    try:
        fcntl.flock(probe, NB)
    except BlockingIOError:
        return False
    finally:
        os.close(probe)       # closing the probe's OFD releases a lock it took
    return True


def expected_server_env(paths: Any, inherited: dict[str, str], fd: int,
                        supervisor: int) -> dict[str, str]:
    return S.server_environment(S.server_paths(paths.app_home, inherited), KEY, lease_fd=fd,
                                supervisor_pid=supervisor, inherited=inherited)


# ---------------------------------------------------------------------------
# In-process: the command line
# ---------------------------------------------------------------------------

def test_the_command_line_of_section_8_14(paths: Any) -> None:
    args = S.parse_args(["--home", f"{paths.app_home}/./", "--host", KEY, "--lease-fd", "7",
                         "--", "/x/server", "--port", "8686", "--", "y"])
    assert args == S.ShimArgs(home=paths.app_home, host=KEY, lease_fd=7,
                              argv=("/x/server", "--port", "8686", "--", "y"))


@pytest.mark.parametrize("argv, why", [
    (["--home", "{home}", "--host", KEY, "--lease-fd", "3", "/x/server"], "must follow '--'"),
    (["--home", "{home}", "--host", KEY, "--lease-fd", "3", "--"], "no server command"),
    (["--home", "{home}", "--host", KEY, "--lease-fd", "3", "--", ""], "no server command"),
    (["--home", "rel/home", "--host", KEY, "--lease-fd", "3", "--", "s"], "absolute"),
    (["--home", "{home}/nope", "--host", KEY, "--lease-fd", "3", "--", "s"], "not a directory"),
    (["--home", "{home}", "--host", "nope", "--lease-fd", "3", "--", "s"], "model environment"),
    (["--home", "{home}", "--host", "control", "--lease-fd", "3", "--", "s"], "model environment"),
    (["--home", "{home}", "--host", "../x", "--lease-fd", "3", "--", "s"], "model environment"),
    (["--home", "{home}", "--host", KEY, "--lease-fd", "x", "--", "s"], "not a file descriptor"),
    (["--home", "{home}", "--host", KEY, "--lease-fd", "-1", "--", "s"], "not a file descriptor"),
    (["--home", "{home}", "--host", KEY, "--", "s"], "--lease-fd"),
    (["--host", KEY, "--lease-fd", "3", "--", "s"], "--home"),
    (["--home", "{home}", "--host", KEY, "--lease-fd", "3", "--fake", "--", "s"], "--fake"),
])
def test_a_bad_command_line_is_a_shim_error_not_an_argparse_exit(
        paths: Any, argv: list[str], why: str) -> None:
    with pytest.raises(S.ShimError, match=why):
        S.parse_args([a.replace("{home}", str(paths.app_home)) for a in argv])


# ---------------------------------------------------------------------------
# In-process: the supervisor-gone rule (§8.3 step 5, for a shim)
# ---------------------------------------------------------------------------

def test_the_supervisor_gone_rule(tmp_path: Path) -> None:
    proc = tmp_path / "proc"
    (proc / "500").mkdir(parents=True)
    (proc / "500" / "stat").write_text("500 (super visor) S 400 500 500 0 -1 4194560 1 0 0\n")

    def gone(first: int, now: int, parent_pid: str | None = None) -> str | None:
        env = {} if parent_pid is None else {P.PARENT_PID_ENV: parent_pid}
        return S.supervisor_gone(first, env, ppid=now, proc_root=proc)

    assert gone(1, 1) and gone(500, 1) and gone(1, 500)          # reparented to pid 1
    assert "changed" in (gone(500, 501) or "")                   # reparented elsewhere
    assert gone(500, 500) is None                                # started by hand or a test
    assert gone(500, 500, "500") is None                         # the supervisor's own pid
    assert gone(500, 500, "400") is None                         # the engine's: its parent
    assert "neither" in (gone(500, 500, "401") or "")            # a subreaper took the shim
    assert gone(500, 500, "x") is None                           # not a pid: ignored


# ---------------------------------------------------------------------------
# In-process: the server's environment (steps 3 and 5)
# ---------------------------------------------------------------------------

def test_the_servers_environment_is_a_hosts_built_from_nothing_plus_the_marker(
        paths: Any, tmp_path: Path) -> None:
    locks = tmp_path / "envs"
    (locks / KEY).mkdir(parents=True)
    (locks / KEY / "env.lock.json").write_text(json.dumps(
        {"host_env": {"ZONOS_SETTING": "lock value", "ZONOS_ABSENT": "1"}}))
    inherited = supervisor_env(paths, 9, ZONOS_SETTING="from the engine",
                               VOXPOP_OWNER_HOST="other", VOXPOP_OWNER_HOME="/elsewhere/home",
                               LD_LIBRARY_PATH="/not/for/servers")
    env = S.server_environment(S.server_paths(paths.app_home, inherited), KEY, lease_fd=7,
                               supervisor_pid=4242, inherited=inherited, locks_dir=locks)

    # Step 3: the marker, the supervisor as the parent, the fd the server holds.
    assert env[S.OWNER_HOME_ENV] == str(paths.app_home)
    assert env[S.OWNER_HOST_ENV] == KEY
    assert env[P.PARENT_PID_ENV] == "4242"
    assert env[P.LEASE_FD_ENV] == "7"
    # Step 5: the allowlist; no keys or tokens; nothing else from the supervisor's environment.
    assert S.credential_names(env) == []
    assert not set(env) & (set(JUNK) | set(SECRETS) | {"LD_LIBRARY_PATH", "ZONOS_ABSENT"})
    assert env["ZONOS_SETTING"] == "from the engine"     # a lock name: the engine's value
    assert env["PATH"] == f"{paths.app_home}/envs/{KEY}/bin:{hostenv.BASE_PATH}"
    assert env["HOME"] == f"{paths.app_home}/cache/{KEY}/home"
    assert (Path(env["HOME"]).stat().st_mode & 0o777) == 0o700
    assert env["TMPDIR"] == str(paths.tmp_dir)
    assert env["HF_HOME"] == f"{paths.models_dir}/hf" and env["HF_HUB_OFFLINE"] == "1"
    assert env[MODELS_ENV] == str(paths.models_dir)
    # The same allowlist as a host's: what the engine builds for a host of this environment.
    host = hostenv.build(paths, KEY, KEY, engine_environ=inherited,
                         extra={"ZONOS_SETTING": inherited["ZONOS_SETTING"]})
    assert set(env) == set(host) | {P.LEASE_FD_ENV}
    differ = {S.OWNER_HOME_ENV, S.OWNER_HOST_ENV, P.PARENT_PID_ENV, P.LEASE_FD_ENV}
    assert {k: v for k, v in env.items() if k not in differ} == \
           {k: v for k, v in host.items() if k not in differ}


def test_a_credential_name_from_the_lock_is_refused(paths: Any, tmp_path: Path) -> None:
    (tmp_path / KEY).mkdir()
    (tmp_path / KEY / "env.lock.json").write_text(json.dumps({"host_env": {"ZONOS_TOKEN": "x"}}))
    inherited = supervisor_env(paths, 9, ZONOS_TOKEN="t0ken-value")
    with pytest.raises(hostenv.EnvNotAllowed) as caught:
        S.server_environment(S.server_paths(paths.app_home, inherited), KEY, lease_fd=9,
                             supervisor_pid=1234, inherited=inherited, locks_dir=tmp_path)
    assert caught.value.names == ["ZONOS_TOKEN"]


def test_the_install_home_is_voxpop_home_else_the_app_home(paths: Any) -> None:
    inherited = {"VOXPOP_HOME": "/opt/vp-install/", MODELS_ENV: "/opt/vp-models"}
    p = S.server_paths(paths.app_home, inherited)
    assert (p.app_home, p.installs, p.models_dir) == \
           (paths.app_home, Path("/opt/vp-install"), Path("/opt/vp-models"))
    env = S.server_environment(p, KEY, lease_fd=5, supervisor_pid=99, inherited=inherited)
    assert env["PATH"].startswith(f"/opt/vp-install/envs/{KEY}/bin:")
    assert env["HF_HOME"] == "/opt/vp-models/hf"
    for odd in ({}, {"VOXPOP_HOME": "relative/home", MODELS_ENV: "rel"}, {"VOXPOP_HOME": " "}):
        p = S.server_paths(paths.app_home, odd)
        assert (p.installs, p.models_dir) == (paths.app_home, paths.app_home / "models")


def test_the_locks_host_env_names(tmp_path: Path) -> None:
    def names(content: str | None) -> list[str]:
        (tmp_path / KEY).mkdir(exist_ok=True)
        lock = tmp_path / KEY / "env.lock.json"
        if content is None:
            lock.unlink(missing_ok=True)
        else:
            lock.write_text(content)
        return S.lock_host_env_names(KEY, tmp_path)

    assert names(None) == [] and names("{not json") == [] and names("[1]") == []
    assert names('{"host_env": ["A"]}') == []
    assert names('{"host_env": {"B": "1", "A": "2"}}') == ["A", "B"]


def test_resolving_the_servers_program(tmp_path: Path) -> None:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    prog = bin_dir / "fake-server"
    prog.write_text("#!/bin/sh\n")
    prog.chmod(0o755)
    (bin_dir / "plain").write_text("not executable")
    assert S.resolve_program("fake-server", f"/nonexistent:{bin_dir}") == str(prog)
    assert S.resolve_program(str(prog), "") == str(prog)
    with pytest.raises(S.ShimError, match="not on the server's PATH"):
        S.resolve_program("no-such-server", str(bin_dir))
    with pytest.raises(S.ShimError, match="not an executable file"):
        S.resolve_program(str(bin_dir / "plain"), "")
    with pytest.raises(S.ShimError, match="not an executable file"):
        S.resolve_program(str(bin_dir), "")


def test_the_shim_is_a_worker_side_module() -> None:
    """§8.15: in ``code_sha256``, and only the standard library and voxpop_engine at module level
    (the T1 self-check imports it in every host environment)."""
    from voxpop_engine import gpu_worker
    assert "server_shim.py" in [rel for rel, _ in P.worker_module_files()]
    source = Path(S.__file__).read_text(encoding="utf-8")
    names = gpu_worker.module_level_imports(source)
    assert names <= set(sys.stdlib_module_names) | gpu_worker.MODULE_LEVEL_ALLOWED, names


# ---------------------------------------------------------------------------
# Real processes (acceptance)
# ---------------------------------------------------------------------------

def test_a_fake_server_leads_its_group_carries_the_marker_shares_the_lease_and_gets_sigterm(
        paths: Any, vp_root: Path, lease_dir: Path, ofd: dict[str, Any],
        started: list[Any]) -> None:
    """The acceptance test: test (the engine) → supervisor → shim → exec'd fake server."""
    fd = ofd["fd"]
    fcntl.flock(fd, NB)                       # the engine's section, on the shared OFD
    report, log = vp_root / "server.json", vp_root / "shim.log"
    env = supervisor_env(paths, fd)
    supervisor = subprocess.Popen(
        [sys.executable, "-c", SUPERVISOR, str(fd), str(log),
         *shim_argv(paths, fd, sys.executable, "-c", FAKE_SERVER, str(report), str(fd))],
        cwd=ENGINE_DIR, stdin=subprocess.PIPE, stdout=subprocess.PIPE, pass_fds=(fd,), env=env)
    started.append(supervisor)
    assert supervisor.stdout is not None and supervisor.stdin is not None
    pid = int(supervisor.stdout.readline())
    started.append((pid, lease.start_ticks(pid)))
    info = read_report(report)

    # Step 6: exec, not fork. Step 1: its own session and process group.
    assert info["pid"] == pid and info["ppid"] == supervisor.pid
    assert info["pgid"] == pid and info["sid"] == pid
    assert (os.getpgid(pid), os.getsid(pid)) == (pid, pid)
    # Step 2: PDEATHSIG survived exec; SIGTERM and SIGINT are neither ignored nor blocked,
    # although the supervisor ignored both and blocked SIGTERM.
    assert info["pdeathsig"] == signal.SIGTERM
    assert not info["sigign"] & (SIGBIT[signal.SIGTERM] | SIGBIT[signal.SIGINT])
    assert not info["sigblk"] & SIGBIT[signal.SIGTERM]
    # Steps 3 and 5: exactly the environment the shim builds: the marker, no keys, no junk.
    server_env = {k: v for k, v in info["env"].items() if k != "LC_CTYPE"}
    assert server_env == expected_server_env(paths, env, fd, supervisor.pid)
    assert server_env[S.OWNER_HOME_ENV] == str(paths.app_home)
    assert server_env[S.OWNER_HOST_ENV] == KEY
    assert server_env[P.PARENT_PID_ENV] == str(supervisor.pid)
    assert not set(server_env) & (set(SECRETS) | set(JUNK))
    marks = dict(item.split("=", 1) for item in
                 Path(f"/proc/{pid}/environ").read_text().split("\0") if "=" in item)
    assert marks[S.OWNER_HOME_ENV] == str(paths.app_home) and marks[S.OWNER_HOST_ENV] == KEY
    assert info["cwd"] == server_env["HOME"]             # never the repo
    # Step 4: the same lease file, through the same OFD: a seek on the engine's fd moves the
    # server's offset, and the engine's lock shows on the server's fd.
    st = os.fstat(fd)
    assert info["lease"] == [st.st_dev, st.st_ino]
    assert os.path.basename(info["lease_target"]) == lease.LOCK_NAME
    os.lseek(fd, 4321, os.SEEK_SET)
    try:
        assert fdinfo(pid, fd)["pos"] == "4321"
    finally:
        os.lseek(fd, 0, os.SEEK_SET)
    assert lifecycle.lease_involvement(pid) == lifecycle.LEASE_HOLDER
    found = {p.pid: p for p in lifecycle.find_processes(paths)}
    assert pid in found and not found[pid].orphan     # the sweep sees it as this home's child

    # The supervisor dies: the kernel sends the server SIGTERM (not SIGKILL); it stops itself.
    supervisor.stdin.write(b"go\n")
    supervisor.stdin.flush()
    assert supervisor.wait(10) == 0
    term = vp_root / "server.json.term"
    wait_for(term.exists, 10, "the server's SIGTERM")
    assert term.read_text() == str(int(signal.SIGTERM))
    wait_for(lambda: not running(pid), 10, "the server to exit")

    text = log.read_text()
    assert f"server_shim [{pid}]: execs the {KEY} server (new session; PDEATHSIG SIGTERM" in text
    assert "WARNING: not passing " + ", ".join(sorted(SECRETS)) in text
    assert not [v for v in SECRETS.values() if v in text]
    assert not lock_is_free(lease_dir)        # the engine still holds its section
    fcntl.flock(fd, fcntl.LOCK_UN)


def test_the_server_keeps_the_engines_ofd_and_its_lock_until_it_exits(
        paths: Any, vp_root: Path, lease_dir: Path, ofd: dict[str, Any],
        started: list[Any]) -> None:
    """§10.3.9: the server holds a reference to the engine's OFD. Here the test is the
    supervisor, and starts the shim in a new session already (the EPERM path of step 1)."""
    fd = ofd["fd"]
    fcntl.flock(fd, NB)
    report, log = vp_root / "server.json", vp_root / "shim.log"
    with open(log, "wb") as out:
        proc = subprocess.Popen(
            shim_argv(paths, fd, sys.executable, "-c", FAKE_SERVER, str(report), str(fd)),
            cwd=ENGINE_DIR, stdin=subprocess.DEVNULL, stdout=out, stderr=out, pass_fds=(fd,),
            env=supervisor_env(paths, fd), start_new_session=True)
    started.append(proc)
    info = read_report(report)
    assert info["pid"] == proc.pid and info["pgid"] == proc.pid and info["sid"] == proc.pid
    assert info["env"][P.PARENT_PID_ENV] == str(os.getpid())
    assert "already leads its own process group" in log.read_text()

    os.close(fd)                              # the engine's last reference goes...
    ofd["fd"] = None
    assert not lock_is_free(lease_dir)        # ...but the server's keeps the OFD and its lock
    assert lifecycle.lease_involvement(proc.pid) == lifecycle.LEASE_HOLDER
    proc.send_signal(signal.SIGTERM)          # the test's own child
    assert proc.wait(10) == 0
    assert (vp_root / "server.json.term").read_text() == str(int(signal.SIGTERM))
    assert lock_is_free(lease_dir)            # the last reference closed: the lock went with it


def test_a_server_under_envs_key_is_the_sweeps_model_server(
        paths: Any, vp_root: Path, ofd: dict[str, Any], started: list[Any]) -> None:
    """§8.14 step 3, §10.4.8: the marker plus an executable under <install home>/envs/."""
    shell = paths.installs / "envs" / KEY / "bin" / "sh"
    shell.parent.mkdir(parents=True)
    shutil.copy2(os.path.realpath(shutil.which("dash") or "/bin/sh"), shell)
    fd = ofd["fd"]
    fcntl.flock(fd, NB)
    with open(vp_root / "shim.log", "wb") as out:
        proc = subprocess.Popen(shim_argv(paths, fd, str(shell), "-c", "read line"),
                                cwd=ENGINE_DIR, stdin=subprocess.PIPE, stdout=out, stderr=out,
                                pass_fds=(fd,), env=supervisor_env(paths, fd))
    started.append(proc)
    wait_for(lambda: os.path.realpath(f"/proc/{proc.pid}/exe") == str(shell), 30,
             "the shim to exec the server")
    info = {p.pid: p for p in lifecycle.find_processes(paths)}[proc.pid]
    assert info.role == "model_server" and not info.orphan
    assert (os.getpgid(proc.pid), os.getsid(proc.pid)) == (proc.pid, proc.pid)
    assert lifecycle.lease_involvement(proc.pid) == lifecycle.LEASE_HOLDER
    assert proc.stdin is not None
    proc.stdin.close()                        # EOF: the fake server's `read` returns
    proc.wait(10)
    fcntl.flock(fd, fcntl.LOCK_UN)


@pytest.mark.parametrize("case", ["bad_args", "fd_not_open", "fd_not_a_lease", "no_program",
                                  "not_on_path", "supervisor_gone"])
def test_a_failure_exits_1_and_starts_nothing(
        paths: Any, vp_root: Path, ofd: dict[str, Any], case: str) -> None:
    fd = ofd["fd"]
    report = vp_root / "server.json"
    server = [sys.executable, "-c", FAKE_SERVER, str(report), str(fd)]
    env = supervisor_env(paths, fd)
    argv, pass_fds = shim_argv(paths, fd, *server), (fd,)
    other = vp_root / "other.lock"
    other.write_text("")
    other_fd = os.open(other, os.O_RDWR | os.O_CLOEXEC)
    try:
        if case == "bad_args":
            argv[argv.index("--home") + 1] = "relative/home"
        elif case == "fd_not_open":
            pass_fds = ()
        elif case == "fd_not_a_lease":
            argv, pass_fds = shim_argv(paths, other_fd, *server), (other_fd,)
        elif case == "no_program":
            argv = shim_argv(paths, fd, str(vp_root / "no-such-server"))
        elif case == "not_on_path":
            argv = shim_argv(paths, fd, "no-such-server-anywhere")
        else:                                  # VOXPOP_PARENT_PID names no ancestor
            env[P.PARENT_PID_ENV] = "999999999"
        run = subprocess.run(argv, cwd=ENGINE_DIR, stdin=subprocess.DEVNULL,
                             capture_output=True, pass_fds=pass_fds, env=env, timeout=60)
    finally:
        os.close(other_fd)
    assert run.returncode == S.EXIT_FAILED, run.stderr.decode()
    assert "cannot start the server" in run.stderr.decode()
    assert not report.exists()
