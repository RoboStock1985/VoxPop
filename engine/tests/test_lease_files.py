"""Lease v1 files (SPEC §10.2, §10.3.8; §11.3 C1, C2, C4, C10), on temporary lease directories.

Every test runs with the C10 guard armed on the real lease directory (from the password
database): any open or change there raises before it happens, and the hit is recorded, so it
fails the test even if the code swallowed the exception. Child processes play the sister app or a
second VoxPop client; each arms the guard too. Only processes these tests start are signalled.
"""
from __future__ import annotations

import errno
import json
import logging
import os
import pwd
import select
import signal
import stat
import subprocess
import sys
import time
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from voxpop_engine import lease
from voxpop_engine.lease import LeaseClient, LeaseProblem, LeaseRefused, Note

FIXTURES = Path(__file__).parent / "fixtures" / "lease"
ENGINE_DIR = Path(__file__).resolve().parents[1]
PW_REAL = Path(pwd.getpwuid(os.getuid()).pw_dir) / ".local" / "state" / "gpu-lease"

GOOD = {"v": 1, "app": "voxpop", "pid": 4242, "pid_start_ticks": 1234567, "host": "chatterbox",
        "purpose": "tts.generate", "since": "2026-12-08T18:15:00.000Z"}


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
    assert real == PW_REAL
    assert not hits, f"the real lease directory was touched: {hits}"


# ---------------------------------------------------------------------------
# Child processes
# ---------------------------------------------------------------------------

CHILD = r'''
import json, os, subprocess, sys, time
from voxpop_engine import lease
lease.forbid_real_lease_dir()

def say(**fields):
    print(json.dumps(fields), flush=True)

directory, mode, args = sys.argv[1], sys.argv[2], sys.argv[3:]
lock = os.path.join(directory, lease.LOCK_NAME)
if mode == "hold":                  # another app: its own OFD, no note, until stdin closes
    import fcntl
    fd = os.open(lock, os.O_RDWR | os.O_CLOEXEC)
    fcntl.flock(fd, fcntl.LOCK_EX)
    say(pid=os.getpid())
    sys.stdin.read()
elif mode == "client":              # a second VoxPop client holding a section
    client = lease.LeaseClient(directory, fake=True)
    client.run_checks()
    fd = client.open_ofd()
    assert client.try_acquire(fd, host=args[0], purpose=args[1])
    say(pid=os.getpid())
    sys.stdin.read()
    client.release(fd)
elif mode == "pass-and-exit":       # the taker passes its OFD to a child, then exits
    import fcntl
    fd = os.open(lock, os.O_RDWR | os.O_CLOEXEC)
    fcntl.flock(fd, fcntl.LOCK_EX)
    keeper = subprocess.Popen([sys.executable, "-c", "import sys; sys.stdin.read()"],
                              pass_fds=(fd,))
    say(pid=os.getpid(), keeper=keeper.pid)
    os._exit(0)
elif mode == "alternate":           # C4 across processes
    rounds = int(args[0])
    client = lease.LeaseClient(directory, fake=True)
    client.run_checks()
    fd = client.open_ofd()
    holder = os.path.join(directory, lease.HOLDER_NAME)
    problems = []
    write = lease.write_holder_note
    def checked_write(d, note):
        stale = lease.read_note(holder, holder=True)
        if stale is not None:
            problems.append("note of %d still there after acquiring" % stale.pid)
        write(d, note)
    lease.write_holder_note = checked_write
    say(ready=os.getpid())
    sys.stdin.readline()
    done = 0
    while done < rounds:
        if not client.try_acquire(fd, host="h%d" % os.getpid(), purpose="probe"):
            time.sleep(0.0003)
            continue
        note = lease.read_holder_note(directory)
        if note is None or note.pid != os.getpid() or note.since != client.section.since:
            problems.append("own note missing or wrong: %r" % (note,))
        time.sleep(0.001)
        client.release(fd)
        done += 1
        time.sleep(0.0003)
    say(done=done, problems=problems)
'''


def read_message(proc: subprocess.Popen[str], timeout: float = 30) -> dict[str, Any]:
    assert proc.stdout is not None
    ready, _, _ = select.select([proc.stdout], [], [], timeout)
    if not ready:
        raise AssertionError(f"no message from child {proc.pid} within {timeout} s")
    line = proc.stdout.readline()
    if not line:
        raise AssertionError(f"child {proc.pid} ended without a message (exit {proc.wait(10)})")
    return json.loads(line)


class Children:
    """Child processes these tests start, and grandchildren they report (pid, start ticks)."""

    def __init__(self) -> None:
        self.procs: list[subprocess.Popen[str]] = []
        self.keepers: list[tuple[int, int]] = []

    def start(self, directory: Path, mode: str, *args: str) -> tuple[subprocess.Popen[str],
                                                                     dict[str, Any]]:
        proc = subprocess.Popen([sys.executable, "-c", CHILD, str(directory), mode, *args],
                                cwd=ENGINE_DIR, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                text=True)
        self.procs.append(proc)
        return proc, read_message(proc)

    def stop_all(self) -> None:
        for proc in self.procs:
            if proc.stdin is not None and not proc.stdin.closed:
                try:
                    proc.stdin.close()
                except OSError:
                    pass
        for proc in self.procs:
            try:
                proc.wait(10)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(10)
        for pid, ticks in self.keepers:
            deadline = time.monotonic() + 5
            while lease.process_matches(pid, ticks) and time.monotonic() < deadline:
                time.sleep(0.05)
            if lease.process_matches(pid, ticks):
                os.kill(pid, signal.SIGKILL)


@pytest.fixture
def children() -> Iterator[Children]:
    kids = Children()
    try:
        yield kids
    finally:
        kids.stop_all()


@pytest.fixture
def lease_dir(vp_root: Path) -> Path:
    return vp_root / "lease"


def make_client(directory: Path, **kw: Any) -> LeaseClient:
    client = LeaseClient(directory, fake=True, **kw)
    client.run_checks()
    return client


def sister_note(name: str, pid: int, ticks: int) -> bytes:
    """A sister-app note fixture, its bytes kept, naming a given process."""
    data = (FIXTURES / name).read_bytes()
    assert b'"pid":5123,' in data and b'"pid_start_ticks":7654321,' in data
    return (data.replace(b'"pid":5123,', f'"pid":{pid},'.encode())
            .replace(b'"pid_start_ticks":7654321,', f'"pid_start_ticks":{ticks},'.encode()))


def dead_pid() -> int:
    done = subprocess.run([sys.executable, "-c", "import os; print(os.getpid())"],
                          capture_output=True, text=True, check=True, timeout=30)
    return int(done.stdout)


# ---------------------------------------------------------------------------
# C1: the directory
# ---------------------------------------------------------------------------

def test_c1_real_dir_comes_from_the_password_database(monkeypatch: pytest.MonkeyPatch,
                                                      tmp_path: Path) -> None:
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    assert lease.real_lease_dir() == PW_REAL

    class Entry:
        pw_dir = "/home/someone-else"

    monkeypatch.setattr(pwd, "getpwuid", lambda uid: Entry())
    assert lease.real_lease_dir() == Path("/home/someone-else/.local/state/gpu-lease")


def test_c1_real_mode_refuses_the_override() -> None:
    assert lease.resolve_lease_dir(fake=False, env={}) == PW_REAL
    for value in ("/tmp/elsewhere", "", str(PW_REAL)):
        with pytest.raises(LeaseRefused) as err:
            lease.resolve_lease_dir(fake=False, env={lease.LEASE_DIR_ENV: value})
        assert err.value.code == "startup"


def test_c1_fake_mode_directory(vp_root: Path) -> None:
    home = vp_root / "home"
    default = home / "tmp" / "fake-gpu-lease"
    assert lease.resolve_lease_dir(fake=True, app_home=home, env={}) == default
    empty = {lease.LEASE_DIR_ENV: ""}
    assert lease.resolve_lease_dir(fake=True, app_home=home, env=empty) == default
    other = vp_root / "lease"
    assert lease.resolve_lease_dir(fake=True, app_home=home,
                                   env={lease.LEASE_DIR_ENV: str(other)}) == other
    with pytest.raises(LeaseRefused):
        lease.resolve_lease_dir(fake=True, app_home=home, env={lease.LEASE_DIR_ENV: "rel/lease"})
    with pytest.raises(LeaseRefused):
        lease.resolve_lease_dir(fake=True, env={})


def test_c1_fake_mode_refuses_the_real_dir(vp_root: Path) -> None:
    link = vp_root / "link-to-real"
    os.symlink(PW_REAL, link)   # only the link is created; the real directory is never opened
    for value in (str(PW_REAL), str(PW_REAL / "sub"), str(PW_REAL) + "/", str(link)):
        with pytest.raises(LeaseRefused) as err:
            lease.resolve_lease_dir(fake=True, app_home=vp_root / "home",
                                    env={lease.LEASE_DIR_ENV: value})
        assert err.value.code == "startup"
    for directory in (PW_REAL, link):
        with pytest.raises(LeaseRefused):
            LeaseClient(directory, fake=True)


def test_c1_fake_mode_refuses_the_real_lock_file_by_inode(vp_root: Path,
                                                          monkeypatch: pytest.MonkeyPatch) -> None:
    real = vp_root / "real-lease"   # stands in for the real directory
    real.mkdir()
    (real / lease.LOCK_NAME).touch()
    monkeypatch.setattr(lease, "real_lease_dir", lambda: real)
    other = vp_root / "other"
    other.mkdir()
    os.link(real / lease.LOCK_NAME, other / lease.LOCK_NAME)   # a hard link shares the flock
    with pytest.raises(LeaseRefused):
        lease.resolve_lease_dir(fake=True, env={lease.LEASE_DIR_ENV: str(other)})
    (other / lease.LOCK_NAME).unlink()
    (other / lease.LOCK_NAME).touch()
    assert lease.resolve_lease_dir(fake=True, env={lease.LEASE_DIR_ENV: str(other)}) == other


def test_c1_real_mode_client_takes_only_the_password_database_dir(
        vp_root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    real = vp_root / "real-lease"   # stands in for the real directory
    monkeypatch.setattr(lease, "real_lease_dir", lambda: real)
    with pytest.raises(LeaseRefused):
        LeaseClient(vp_root / "lease", fake=False)
    client = LeaseClient(real, fake=False)
    assert client.run_checks() == client.identity   # checks 1-3 are the same in both modes
    assert (real / lease.LOCK_NAME).is_file()


def test_c1_tests_refuse_the_real_dir() -> None:
    from tests.helpers import roots
    with pytest.raises(roots.RealRootError):
        roots.assert_not_real(PW_REAL / lease.LOCK_NAME)


# ---------------------------------------------------------------------------
# Start-up checks 1-4 (§10.2.2)
# ---------------------------------------------------------------------------

def test_checks_create_private_dirs_and_the_lock_file(vp_root: Path) -> None:
    directory = vp_root / "home" / "tmp" / "fake-gpu-lease" / "nested"
    client = LeaseClient(directory, fake=True)
    identity = client.run_checks()
    for d in (vp_root / "home" / "tmp", directory.parent, directory):
        assert stat.S_IMODE(os.lstat(d).st_mode) == 0o700, d
    st = os.lstat(directory / lease.LOCK_NAME)
    assert stat.S_ISREG(st.st_mode) and stat.S_IMODE(st.st_mode) == 0o600 and st.st_size == 0
    assert identity == (st.st_dev, st.st_ino) == client.identity
    assert client.run_checks() == identity


def test_check1_refuses_mnt_before_creating_anything() -> None:
    directory = Path("/mnt/c/vp-test-never-created/lease")
    client = LeaseClient(directory, fake=True)
    with pytest.raises(LeaseProblem) as err:
        client.run_checks()
    assert err.value.check == 1 and err.value.code == "lease_problem"
    assert not os.path.lexists(directory.parent)


@pytest.mark.parametrize("path, fstype", [
    ("/home/u/.local/state/gpu-lease", "ext4"), ("/mnt/c/Users/x", "9p"),
    ("/tmp/vp-x/lease", "tmpfs"), ("/srv/fuse/lease", "fuse.sshfs"),
    ("/srv/my disk/lease", "xfs"), ("/srv/stack/lease", "nfs4"), ("/srv/stackb/lease", "tmpfs")])
def test_filesystem_type_from_mountinfo(path: str, fstype: str) -> None:
    assert lease.filesystem_type(path, mountinfo=FIXTURES / "mountinfo.txt") == fstype


def test_check1_accepts_the_test_root(vp_root: Path) -> None:
    assert lease.filesystem_type(vp_root / "lease") in lease.ALLOWED_FILESYSTEMS


@pytest.mark.parametrize("fstype", ["9p", "fuse.sshfs", "nfs4", "cifs", "overlay", None])
def test_check1_refuses_unreliable_filesystems(lease_dir: Path, monkeypatch: pytest.MonkeyPatch,
                                               fstype: str | None) -> None:
    monkeypatch.setattr(lease, "filesystem_type", lambda path, mountinfo: fstype)
    with pytest.raises(LeaseProblem) as err:
        make_client(lease_dir)
    assert err.value.check == 1
    assert not (lease_dir / lease.LOCK_NAME).exists()


def test_check2_removes_group_and_other_bits(lease_dir: Path,
                                             caplog: pytest.LogCaptureFixture) -> None:
    os.chmod(lease_dir, 0o755)
    with caplog.at_level(logging.WARNING, logger="voxpop_engine.lease"):
        make_client(lease_dir)
    assert stat.S_IMODE(os.lstat(lease_dir).st_mode) == 0o700
    assert any("removed group and other permissions" in r.getMessage() for r in caplog.records)


def test_check2_refuses_a_symlink_or_a_file(vp_root: Path) -> None:
    target = vp_root / "target"
    target.mkdir()
    link = vp_root / "link"
    link.symlink_to(target)
    afile = vp_root / "afile"
    afile.write_text("")
    for directory in (link, afile):
        with pytest.raises(LeaseProblem) as err:
            make_client(directory)
        assert err.value.check == 2, directory
    assert not (target / lease.LOCK_NAME).exists()


def test_checks_2_and_3_refuse_another_users_files(lease_dir: Path,
                                                   monkeypatch: pytest.MonkeyPatch) -> None:
    client = LeaseClient(lease_dir, fake=True)
    with monkeypatch.context() as m:
        m.setattr(os, "getuid", lambda: os.geteuid() + 1)
        with pytest.raises(LeaseProblem) as err:
            client.run_checks()
        assert err.value.check == 2
        with pytest.raises(LeaseProblem) as err:
            client._check_lock_file()
        assert err.value.check == 3


def test_check3_refuses_an_odd_lock_file(vp_root: Path) -> None:
    (vp_root / "elsewhere").write_text("")
    makers = {
        "symlink": lambda p: p.symlink_to(vp_root / "elsewhere"),
        "dangling": lambda p: p.symlink_to(vp_root / "missing"),
        "directory": lambda p: p.mkdir(),
        "fifo": lambda p: os.mkfifo(p),
    }
    for name, make in makers.items():
        directory = vp_root / f"lease-{name}"
        directory.mkdir(mode=0o700)
        make(directory / lease.LOCK_NAME)
        with pytest.raises(LeaseProblem) as err:
            make_client(directory)
        assert err.value.check == 3, name
    assert not (vp_root / "missing").exists()
    assert (vp_root / "elsewhere").read_text() == ""


def test_check4_detects_a_replaced_lock_file(lease_dir: Path) -> None:
    client = make_client(lease_dir)
    keep = client.open_ofd()   # keeps the first inode alive, so its number can't be reused
    try:
        os.close(client.open_ofd())
        lock = lease_dir / lease.LOCK_NAME
        (lease_dir / "replacement").touch()
        os.replace(lease_dir / "replacement", lock)
        with pytest.raises(LeaseProblem) as err:   # replaced
            client.open_ofd()
        assert err.value.check == 4 and err.value.notice == lease.REPLACED_NOTICE
        lock.unlink()
        with pytest.raises(LeaseProblem) as err:   # removed
            client.open_ofd()
        assert err.value.check == 4 and err.value.notice == lease.REPLACED_NOTICE
        with pytest.raises(LeaseProblem) as err:   # the identity is for the engine's life
            client.run_checks()
        assert err.value.check == 4 and err.value.notice == lease.REPLACED_NOTICE
    finally:
        os.close(keep)


def test_stale_part_files_are_removed_and_nothing_else(lease_dir: Path) -> None:
    client = make_client(lease_dir)
    old = time.time() - lease.PART_STALE_S - 5
    stale = ["nvidia0.holder.json.0123abcd.part",
             f"nvidia0.wait.{lease.SISTER_APP}.json.89abcdef.part"]
    keep = ["nvidia0.holder.json.fedcba98.part",    # fresh
            "notes.json.0123abcd.part",             # not a note's part file
            "nvidia0.holder.json.part"]             # no random part
    for name in stale + keep:
        (lease_dir / name).write_text("{}")
    for name in stale + keep[1:]:
        os.utime(lease_dir / name, (old, old))
    before = os.stat(lease_dir / lease.LOCK_NAME)
    client.run_checks()
    left = set(os.listdir(lease_dir))
    assert not left & set(stale) and set(keep) <= left
    assert_lock_untouched(lease_dir, before)


def assert_lock_untouched(lease_dir: Path, before: os.stat_result) -> None:
    after = os.stat(lease_dir / lease.LOCK_NAME)
    assert (after.st_ino, after.st_size, after.st_mtime_ns) == (
        before.st_ino, 0, before.st_mtime_ns)


def test_lock_file_is_never_written_truncated_or_replaced(lease_dir: Path) -> None:
    client = make_client(lease_dir)
    before = os.stat(lease_dir / lease.LOCK_NAME)
    fd = client.open_ofd()
    try:
        assert client.try_acquire(fd, host="chatterbox", purpose="tts.generate")
        client.set_purpose("teardown")
        client.release(fd)
    finally:
        os.close(fd)
    client.run_checks()
    assert_lock_untouched(lease_dir, before)


# ---------------------------------------------------------------------------
# Notes (§10.2.3, §10.2.4) and C2
# ---------------------------------------------------------------------------

def test_voxpop_notes_match_the_byte_fixtures() -> None:
    holder = Note(app="voxpop", pid=4242, pid_start_ticks=1234567, host="chatterbox",
                  purpose="tts.generate", since="2026-12-08T18:15:00.000Z")
    waiter = Note(app="voxpop", pid=4242, pid_start_ticks=1234567, purpose="tts.generate",
                  since="2026-12-08T18:15:02.250Z")
    assert holder.to_bytes() == (FIXTURES / "voxpop_holder.json").read_bytes()
    assert waiter.to_bytes() == (FIXTURES / "voxpop_waiter.json").read_bytes()
    assert lease.parse_note(holder.to_bytes(), holder=True) == holder
    assert lease.parse_note(waiter.to_bytes(), holder=False) == waiter
    assert list(json.loads(holder.to_bytes())) == ["v", "app", "pid", "pid_start_ticks", "host",
                                                   "purpose", "since"]
    assert list(json.loads(waiter.to_bytes())) == ["v", "app", "pid", "pid_start_ticks",
                                                   "purpose", "since"]


def test_c2_reads_the_sister_apps_note_fixtures() -> None:
    holder = lease.parse_note((FIXTURES / "sister_holder.json").read_bytes(), holder=True)
    assert holder == Note(app=lease.SISTER_APP, pid=5123, pid_start_ticks=7654321,
                          host="audiocraft", purpose="generate", since="2026-12-08T18:15:00.000Z")
    waiter = lease.parse_note((FIXTURES / "sister_waiter.json").read_bytes(), holder=False)
    assert waiter == Note(app=lease.SISTER_APP, pid=5123, pid_start_ticks=7654321,
                          purpose="generate", since="2026-12-08T18:14:58.100Z")


@pytest.mark.parametrize("change", [
    {"v": 2}, {"v": True}, {"v": "1"}, {"v": None}, {"app": "VoxPop"}, {"app": ""},
    {"pid": "4242"}, {"pid": 0}, {"pid": True}, {"pid_start_ticks": -1},
    {"pid_start_ticks": 1.5}, {"purpose": 7}, {"host": None}, {"since": "2026-12-08T18:15:00"},
    {"since": "yesterday"}, {"since": 0}])
def test_invalid_notes_are_ignored(change: dict[str, Any]) -> None:
    assert lease.parse_note(json.dumps({**GOOD, **change}).encode(), holder=True) is None


def test_note_parsing_edges() -> None:
    assert lease.parse_note(b"{not json", holder=True) is None
    assert lease.parse_note(b"[1]", holder=True) is None
    assert lease.parse_note(b"\xff\xfe", holder=True) is None
    assert lease.parse_note(b"[" * 4000, holder=True) is None   # nesting too deep to decode
    assert lease.parse_note(json.dumps({**GOOD, "pad": "x" * 5000}).encode(), holder=True) is None
    no_v = {k: v for k, v in GOOD.items() if k != "v"}
    assert lease.parse_note(json.dumps(no_v).encode(), holder=True) is None
    # Unknown fields are ignored, offsets go to UTC, long text is cut to 40 characters.
    note = lease.parse_note(json.dumps({**GOOD, "future": {"x": 1}, "host": "h" * 50,
                                        "since": "2026-12-08T19:15:00.000+01:00"}).encode(),
                            holder=True)
    assert note is not None and note.since == "2026-12-08T18:15:00.000Z" and note.host == "h" * 40
    no_host = {k: v for k, v in GOOD.items() if k != "host"}
    assert lease.parse_note(json.dumps(no_host).encode(), holder=False) is not None
    assert lease.parse_note(json.dumps(no_host).encode(), holder=True) is None


def test_read_note_ignores_odd_files(lease_dir: Path) -> None:
    good = lease_dir / "good.json"
    good.write_bytes(json.dumps(GOOD).encode())
    assert lease.read_note(good, holder=True) is not None
    link = lease_dir / "link.json"
    link.symlink_to(good)
    fifo = lease_dir / "fifo.json"
    os.mkfifo(fifo)
    big = lease_dir / "big.json"
    big.write_bytes(b" " * 5000 + json.dumps(GOOD).encode())
    for path in (link, fifo, big, lease_dir / "missing.json"):
        assert lease.read_note(path, holder=True) is None, path


@pytest.mark.parametrize("change", [{"app": "Vox"}, {"host": ""}, {"host": "h" * 41},
                                    {"purpose": "p" * 41}, {"since": "2026-12-08T18:15:00Z"},
                                    {"pid": 0}, {"pid_start_ticks": -1}])
def test_writer_refuses_bad_notes(change: dict[str, Any]) -> None:
    fields = {k: v for k, v in GOOD.items() if k != "v"}
    with pytest.raises(ValueError):
        Note(**{**fields, **change}).to_bytes()


def test_note_writes_are_atomic_and_private(lease_dir: Path,
                                            monkeypatch: pytest.MonkeyPatch) -> None:
    note = Note(app="voxpop", pid=4242, pid_start_ticks=1, host="chatterbox", purpose="load",
                since=lease.instant())
    lease.write_holder_note(lease_dir, note)
    assert stat.S_IMODE(os.lstat(lease_dir / lease.HOLDER_NAME).st_mode) == 0o600
    assert lease.read_holder_note(lease_dir) == note

    def broken_fsync(fd: int) -> None:
        raise OSError(errno.EIO, "simulated")

    monkeypatch.setattr(os, "fsync", broken_fsync)
    with pytest.raises(OSError):
        lease.write_holder_note(lease_dir, replace(note, purpose="unload"))
    assert lease.read_holder_note(lease_dir) == note
    assert not [n for n in os.listdir(lease_dir) if n.endswith(".part")]


def test_c2_live_sister_holder_note_is_read(lease_dir: Path, children: Children) -> None:
    client = make_client(lease_dir)
    _, info = children.start(lease_dir, "hold")
    pid = info["pid"]
    ticks = lease.start_ticks(pid)
    assert ticks is not None
    (lease_dir / lease.HOLDER_NAME).write_bytes(sister_note("sister_holder.json", pid, ticks))
    state = client.read_state()
    assert state.held and not state.ours
    assert state.holder == {"app": lease.SISTER_APP, "pid": pid, "host": "audiocraft",
                            "purpose": "generate", "since": "2026-12-08T18:15:00.000Z",
                            "source": "note", "earlier_run": False}
    fd = client.open_ofd()
    try:
        assert not client.try_acquire(fd, host="chatterbox", purpose="tts.generate")
    finally:
        os.close(fd)
    assert lease.read_holder_note(lease_dir).app == lease.SISTER_APP   # never touched by us


def test_c2_notes_that_are_not_live_are_ignored(lease_dir: Path, children: Children) -> None:
    client = make_client(lease_dir)
    proc, info = children.start(lease_dir, "hold")
    pid = info["pid"]
    ticks = lease.start_ticks(pid)
    assert ticks is not None
    exe = os.path.basename(os.readlink(f"/proc/{pid}/exe"))
    me, my_ticks = os.getpid(), lease.start_ticks(os.getpid())
    assert my_ticks is not None
    v2 = json.dumps({**json.loads(sister_note("sister_holder.json", pid, ticks)), "v": 2})
    holder = lease_dir / lease.HOLDER_NAME
    for data in (sister_note("sister_holder.json", pid, ticks + 1),   # pid reused
                 sister_note("sister_holder.json", me, my_ticks),     # alive, but not a holder
                 sister_note("sister_holder.json", dead_pid(), 1),    # gone
                 v2.encode(), b"not json"):
        holder.write_bytes(data)
        state = client.read_state()
        assert state.held and state.note is None, data
        assert state.holder == {"app": "other", "pid": pid, "host": exe, "purpose": None,
                                "since": None, "source": "proc", "earlier_run": False}
    holder.write_bytes(sister_note("sister_holder.json", pid, ticks))
    assert proc.stdin is not None
    proc.stdin.close()
    proc.wait(10)
    state = client.read_state()   # the holder has gone: even its own note isn't live
    assert not state.held and state.holder is None and state.note is None


def test_c2_waiter_notes(lease_dir: Path, children: Children) -> None:
    client = make_client(lease_dir)
    _, info = children.start(lease_dir, "hold")
    pid = info["pid"]
    ticks = lease.start_ticks(pid)
    assert ticks is not None
    waiter = lease.waiter_note_path(lease_dir, lease.SISTER_APP)
    waiter.write_bytes(sister_note("sister_waiter.json", pid, ticks))
    assert client.read_state().other_waiters == (
        {"app": lease.SISTER_APP, "since": "2026-12-08T18:14:58.100Z"},)
    waiter.write_bytes(sister_note("sister_waiter.json", pid, ticks + 1))
    assert client.read_state().other_waiters == ()
    mismatch = {**json.loads(sister_note("sister_waiter.json", pid, ticks)), "app": "voxpop"}
    waiter.write_bytes(json.dumps(mismatch).encode())   # app differs from the file name
    assert client.read_state().other_waiters == ()
    # This app's own wait: written when it starts, deleted when it ends, never an "other".
    note = client.begin_wait("tts.generate")
    own = lease.waiter_note_path(lease_dir)
    assert lease.read_note(own, holder=False) == note and note.pid == os.getpid()
    assert client.begin_wait("load") == note
    assert client.read_state().other_waiters == ()
    client.end_wait()
    assert not own.exists() and client.waiting is None


def test_acquire_ends_the_wait_before_writing_the_holder_note(
        lease_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    client = make_client(lease_dir)
    client.begin_wait("tts.generate")
    events: list[str] = []
    real_delete, real_write = lease.delete_waiter_note, lease.write_holder_note

    def delete(*args: Any) -> bool:
        events.append("waiter deleted")
        return real_delete(*args)

    def write(*args: Any) -> None:
        events.append("holder written")
        real_write(*args)

    monkeypatch.setattr(lease, "delete_waiter_note", delete)
    monkeypatch.setattr(lease, "write_holder_note", write)
    fd = client.open_ofd()
    try:
        assert client.try_acquire(fd, host="chatterbox", purpose="tts.generate")
        assert events == ["waiter deleted", "holder written"]
        assert not lease.waiter_note_path(lease_dir).exists() and client.waiting is None
        client.release(fd)
    finally:
        os.close(fd)


def test_startup_removes_only_a_stale_own_waiter_note(lease_dir: Path,
                                                      children: Children) -> None:
    os.chmod(lease_dir, 0o700)
    own = lease.waiter_note_path(lease_dir)
    lease.write_waiter_note(lease_dir, Note(app="voxpop", pid=dead_pid(), pid_start_ticks=1,
                                            purpose="load", since=lease.instant()))
    sister = lease.waiter_note_path(lease_dir, lease.SISTER_APP)
    sister.write_bytes(sister_note("sister_waiter.json", 999999, 1))
    make_client(lease_dir)
    assert not own.exists() and sister.exists()   # another app's note is never ours to delete
    _, info = children.start(lease_dir, "hold")   # a live VoxPop waiter (say, a probe) is kept
    ticks = lease.start_ticks(info["pid"])
    assert ticks is not None
    live = Note(app="voxpop", pid=info["pid"], pid_start_ticks=ticks, purpose="probe",
                since=lease.instant())
    lease.write_waiter_note(lease_dir, live)
    make_client(lease_dir)
    assert lease.read_note(own, holder=False) == live


# ---------------------------------------------------------------------------
# The holder from /proc/locks (§10.3.8)
# ---------------------------------------------------------------------------

def test_parse_proc_locks_fixture(tmp_path: Path) -> None:
    text = (FIXTURES / "proc_locks.txt").read_text()
    lines = lease.parse_proc_locks(text)
    assert len(lines) == 10   # the <none> line is skipped
    assert [x.pid for x in lines if x.blocked] == [5123, 6000]

    def pids(major: int, minor: int, ino: int) -> list[int]:
        return [x.pid for x in lines if lease.is_lease_line(x, (os.makedev(major, minor), ino))]

    assert pids(8, 0x30, 262147) == [4242]   # not the POSIX or OFD lock, nor the waiting request
    assert pids(0, 0x4a, 18) == []           # a shared lock with a request waiting on it
    assert pids(8, 0x30, 999) == [0]         # the taker has died
    assert pids(0x103, 2, 821) == [168]      # a major above 255, printed in hex
    root = tmp_path / "proc"
    root.mkdir()
    (root / "locks").write_text(text)
    found = lease.find_lease_lock((os.makedev(8, 0x30), 262147), proc_root=root)
    assert found is not None and found.pid == 4242
    assert lease.find_lease_lock((os.makedev(8, 0x30), 1), proc_root=root) is None


def test_holder_identified_in_this_process(lease_dir: Path) -> None:
    client = make_client(lease_dir)
    fd = client.open_ofd()
    other = client.open_ofd()
    try:
        assert client.read_state() == lease.LeaseState(held=False, ours=False, holder=None)
        assert client.try_acquire(fd, host="chatterbox", purpose="tts.generate")
        assert not client.try_acquire(other, host="qwen3", purpose="load")   # another OFD
        line = lease.find_lease_lock(client.identity)
        assert line is not None and line.pid == os.getpid()
        assert lease.holder_pids(client.identity, line.pid) == (os.getpid(),)
        assert lease.find_holders(client.identity) == lease.Holders(os.getpid(), (os.getpid(),))
        state = client.read_state()
        assert state.held and state.ours and client.section is not None
        assert state.holder == {"app": "voxpop", "pid": os.getpid(), "host": "chatterbox",
                                "purpose": "tts.generate", "since": client.section.since,
                                "source": "note", "earlier_run": False}
        assert state.as_status() == {"held": True, "ours": True, "holder": state.holder,
                                     "other_waiters": []}
        os.unlink(lease_dir / lease.HOLDER_NAME)   # without a note, /proc still names us
        state = client.read_state()
        assert state.ours and state.holder is not None
        assert (state.holder["source"], state.holder["app"], state.holder["pid"]) == (
            "proc", "voxpop", os.getpid())
        client.release(fd)
        assert not client.read_state().held
    finally:
        os.close(fd)
        os.close(other)


def test_holder_found_through_fdinfo_after_the_taker_exits(lease_dir: Path,
                                                           children: Children) -> None:
    client = make_client(lease_dir)
    proc, info = children.start(lease_dir, "pass-and-exit")
    proc.wait(10)   # the taker has gone (and been reaped)
    keeper = info["keeper"]
    ticks = lease.start_ticks(keeper)
    assert ticks is not None
    children.keepers.append((keeper, ticks))
    line = lease.find_lease_lock(client.identity)
    assert line is None or line.pid != keeper   # the kernel hides it (6.18) or shows another pid
    holders = lease.find_holders(client.identity)
    assert holders is not None and holders.pids == (keeper,)
    state = client.read_state()
    assert state.held and not state.ours and state.holder is not None
    assert (state.holder["pid"], state.holder["source"]) == (keeper, "proc")
    assert proc.stdin is not None
    proc.stdin.close()   # the keeper reads the same pipe: EOF ends it
    deadline = time.monotonic() + 10
    while lease.process_matches(keeper, ticks) and time.monotonic() < deadline:
        time.sleep(0.05)
    assert not client.read_state().held


def fake_proc(root: Path, pid: int, argv: list[str], *, ppid: int = 1, state: str = "S",
              env: dict[str, str] | None = None,
              fds: dict[str, tuple[str, str]] | None = None) -> None:
    """A fake /proc/<pid>: cmdline, stat (start ticks 777), environ, and fds as
    ``{fd: (target, fdinfo text)}``."""
    d = root / str(pid)
    (d / "fdinfo").mkdir(parents=True)
    (d / "fd").mkdir()
    (d / "cmdline").write_bytes(b"\0".join(a.encode() for a in argv) + b"\0")
    fields = [state, str(ppid)] + ["0"] * 17 + ["777"] + ["0"] * 10   # field 22 = 777
    (d / "stat").write_text(f"{pid} (a (b) c) " + " ".join(fields))
    (d / "environ").write_bytes(b"\0".join(f"{k}={v}".encode() for k, v in (env or {}).items()))
    for fd, (target, text) in (fds or {}).items():
        os.symlink(target, d / "fd" / fd)
        (d / "fdinfo" / fd).write_text(text)


def test_classify_holder_processes(tmp_path: Path) -> None:
    root = tmp_path / "proc"
    py = "/i/envs/engine/bin/python"
    fake_proc(root, 100, [py, "-m", "voxpop_engine", "--home", "/h"])
    fake_proc(root, 101, [py, "-m", "voxpop_engine.gpu_worker", "--host", "chatterbox"], ppid=100)
    fake_proc(root, 102, ["python3", "-m", "voxpop_engine.gpu_worker", "--host=qwen3"],
              env={"VOXPOP_PARENT_PID": "90"})
    fake_proc(root, 103, [py, "-m", "voxpop_engine"])
    fake_proc(root, 104, ["/e/bin/python", "-m", lease.SISTER_MODULE])
    fake_proc(root, 105, ["/e/bin/python", "-m", lease.SISTER_MODULE + ".gpu_worker"], ppid=104)
    fake_proc(root, 106, ["/usr/bin/comfy-server", "--listen"])
    fake_proc(root, 107, ["/srv/model-server"], env={"VOXPOP_OWNER_HOME": "/old/home"})
    fake_proc(root, 108, ["python3", "-m", "voxpop_engine.gpu_worker"],
              env={"VOXPOP_PARENT_PID": "100"})
    fake_proc(root, 109, ["python3", "x.py"], state="Z")
    got = {pid: lease.classify_process(pid, engine_pid=100, proc_root=root)
           for pid in range(100, 111)}
    assert {pid: (h.kind, h.app, h.host) for pid, h in got.items() if h is not None} == {
        100: ("ours", "voxpop", None),
        101: ("ours", "voxpop", "chatterbox"),
        102: ("earlier_run", "voxpop", "qwen3"),
        103: ("earlier_run", "voxpop", None),
        104: (lease.SISTER_APP, lease.SISTER_APP, None),
        105: (lease.SISTER_APP, lease.SISTER_APP, None),
        106: ("other", "other", None),
        107: ("earlier_run", "voxpop", None),
        108: ("ours", "voxpop", None),
    }
    assert got[109] is None and got[110] is None
    assert got[106] is not None and got[106].name == "comfy-server"


def test_earlier_run_holder_from_a_proc_fixture(tmp_path: Path, lease_dir: Path) -> None:
    root = tmp_path / "proc"
    ident = (os.makedev(8, 0x30), 262147)
    row = "1: FLOCK  ADVISORY  WRITE 0 08:30:262147 0 EOF"   # the engine that took it has died
    fake_proc(root, 103, ["/e/bin/python", "-m", "voxpop_engine.gpu_worker", "--host", "voxcpm2"],
              fds={"5": ("/dev/null", "pos:\t0\nflags:\t02\n"),
                   "7": ("/x/lease/nvidia0.lock", f"pos:\t0\nflags:\t02100002\nlock:\t{row}\n")})
    fake_proc(root, 104, ["/usr/bin/bash"],
              fds={"0": ("/dev/pts/0", f"pos:\t0\nflags:\t02\nlock:\t{row}\n")})   # not the lock
    (root / "locks").write_text("")   # the kernel hides a lock whose taker has gone
    assert lease.find_holders(ident, root) == lease.Holders(None, (103,))
    state = lease.lease_state(lease_dir, ident, proc_root=root, engine_pid=999)
    assert state.held and state.holder_pids == (103,) and not state.ours
    assert state.holder == {"app": "voxpop", "pid": 103, "host": "voxcpm2", "purpose": None,
                            "since": None, "source": "proc", "earlier_run": True}
    note = Note(app="voxpop", pid=103, pid_start_ticks=777, host="voxcpm2", purpose="teardown",
                since="2026-12-08T18:15:00.000Z")   # a draining host writes its own pid
    lease.write_holder_note(lease_dir, note)
    state = lease.lease_state(lease_dir, ident, proc_root=root, engine_pid=999)
    assert state.note == note and state.holder is not None
    assert (state.holder["source"], state.holder["purpose"], state.holder["earlier_run"]) == (
        "note", "teardown", True)


def test_unknown_holder_when_no_process_can_be_found(tmp_path: Path, lease_dir: Path) -> None:
    root = tmp_path / "proc"
    root.mkdir()
    ident = (os.makedev(8, 0x30), 262147)
    (root / "locks").write_text("4: FLOCK  ADVISORY  WRITE 4242 08:30:262147 0 EOF\n")
    state = lease.lease_state(lease_dir, ident, proc_root=root, engine_pid=1)
    assert state.held and not state.ours
    assert state.holder == {"app": "unknown", "pid": 4242, "host": None, "purpose": None,
                            "since": None, "source": "unknown", "earlier_run": False}
    (root / "locks").write_text("4: FLOCK  ADVISORY  WRITE 0 08:30:262147 0 EOF\n")
    unknown = lease.lease_state(lease_dir, ident, proc_root=root, engine_pid=1).holder
    assert unknown is not None and unknown["pid"] is None


# ---------------------------------------------------------------------------
# C4: the holder note is written after acquiring and deleted before releasing
# ---------------------------------------------------------------------------

def test_c4_note_is_written_after_acquiring_and_deleted_before_releasing(
        lease_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    client = make_client(lease_dir)
    identity = client.identity
    events: list[tuple[Any, ...]] = []
    real_write, real_delete = lease.write_holder_note, lease.delete_holder_note

    def holder_pid() -> int | None:
        line = lease.find_lease_lock(identity)
        return line.pid if line is not None else None

    def write(directory: Path, note: Note) -> None:
        events.append(("write", holder_pid(), note.purpose))
        real_write(directory, note)

    def delete(directory: Path) -> bool:
        deleted = real_delete(directory)
        events.append(("delete", holder_pid(), deleted))
        return deleted

    monkeypatch.setattr(lease, "write_holder_note", write)
    monkeypatch.setattr(lease, "delete_holder_note", delete)
    fd = client.open_ofd()
    try:
        assert client.try_acquire(fd, host="chatterbox", purpose="teardown")
        assert client.section is not None
        since = client.section.since
        client.set_purpose("settle")   # keeps since
        note = lease.read_holder_note(lease_dir)
        assert note is not None and (note.purpose, note.since) == ("settle", since)
        client.release(fd)
    finally:
        os.close(fd)
    me = os.getpid()
    assert events == [("write", me, "teardown"), ("write", me, "settle"), ("delete", me, True)]
    assert lease.find_lease_lock(identity) is None
    assert not (lease_dir / lease.HOLDER_NAME).exists()


def test_c4_release_without_holding_never_deletes_the_note(lease_dir: Path,
                                                           children: Children) -> None:
    client = make_client(lease_dir)
    _, info = children.start(lease_dir, "client", "audiocraft", "generate")
    fd = client.open_ofd()
    try:
        assert not client.try_acquire(fd, host="chatterbox", purpose="tts.generate")
        with pytest.raises(lease.LeaseError):
            client.release(fd)
        note = lease.read_holder_note(lease_dir)
        assert note is not None and note.pid == info["pid"]
    finally:
        os.close(fd)


def test_c4_never_a_note_naming_the_wrong_holder_across_processes(lease_dir: Path,
                                                                  children: Children) -> None:
    make_client(lease_dir)
    rounds = 40
    a, _ = children.start(lease_dir, "alternate", str(rounds))
    b, _ = children.start(lease_dir, "alternate", str(rounds))
    for proc in (a, b):
        assert proc.stdin is not None
        proc.stdin.write("go\n")
        proc.stdin.flush()
    results = [read_message(proc, timeout=60) for proc in (a, b)]
    assert [r["done"] for r in results] == [rounds, rounds]
    assert results[0]["problems"] == [] and results[1]["problems"] == []
    assert not (lease_dir / lease.HOLDER_NAME).exists()


def test_c4_a_crashed_holders_note_is_ignored_then_replaced(lease_dir: Path,
                                                            children: Children) -> None:
    client = make_client(lease_dir)
    proc, info = children.start(lease_dir, "client", "chatterbox", "tts.generate")
    stale = lease.read_holder_note(lease_dir)
    assert stale is not None and stale.pid == info["pid"]
    proc.kill()   # our own child, killed while holding
    proc.wait(10)
    state = client.read_state()
    assert not state.held and state.holder is None
    assert lease.read_holder_note(lease_dir) == stale   # still there, but not live
    fd = client.open_ofd()
    try:
        assert client.try_acquire(fd, host="qwen3", purpose="load")
        state = client.read_state()
        assert state.ours and state.note is not None and state.note.pid == os.getpid()
        assert state.holder is not None and state.holder["host"] == "qwen3"
        client.release(fd)
    finally:
        os.close(fd)


# ---------------------------------------------------------------------------
# C10: no test and no fake-mode run opens the real lease directory
# ---------------------------------------------------------------------------

def test_c10_guard_is_armed_on_the_real_directory() -> None:
    assert str(PW_REAL) in lease.forbidden_roots()


def test_c10_guard_blocks_every_kind_of_access(vp_root: Path) -> None:
    forbidden = vp_root / "forbidden"
    forbidden.mkdir()
    outside = vp_root / "outside.txt"
    outside.write_text("x")
    link = vp_root / "link"
    link.symlink_to(forbidden)
    attempts = [
        lambda: open(forbidden / "a", "w"),
        lambda: os.open(forbidden / "b", os.O_RDWR | os.O_CREAT, 0o600),
        lambda: os.listdir(forbidden),
        lambda: os.scandir(forbidden),
        lambda: os.mkdir(forbidden / "d"),
        lambda: os.rename(outside, forbidden / "moved"),
        lambda: (forbidden / "t").touch(),
        lambda: open(link / "via-link", "w"),
        lambda: os.chmod(forbidden, 0o700),
    ]
    lease.forbid_paths(forbidden)
    try:
        for attempt in attempts:
            with pytest.raises(lease.RealLeaseDirTouched):
                attempt()
        assert len(lease.guard_hits()) == len(attempts)
    finally:
        lease.allow_paths(forbidden)
        lease.clear_guard_hits()
    assert os.listdir(forbidden) == [] and outside.read_text() == "x"


def test_c10_a_fake_mode_run_never_touches_the_real_directory(vp_root: Path) -> None:
    directory = lease.resolve_lease_dir(fake=True, app_home=vp_root / "home", env={})
    assert directory == vp_root / "home" / "tmp" / "fake-gpu-lease"
    client = LeaseClient(directory, fake=True)
    client.run_checks()
    fd = client.open_ofd()
    try:
        client.begin_wait("tts.generate")
        assert client.try_acquire(fd, host="chatterbox", purpose="tts.generate")
        assert client.read_state().ours
        client.release(fd)
    finally:
        os.close(fd)
    assert lease.guard_hits() == []
