"""Engine start-up (SPEC §4.5, §4.7, §9.2): live fake engines on 8691-8693, one fixture per
start-up error code. Fake workers only: nothing here loads a model or touches the real GPU."""
from __future__ import annotations

import fcntl
import os
import socket
import sqlite3
from pathlib import Path
from typing import Any

import pytest

from tests.helpers.live_engine import SECRET, LiveEngine
from tests.helpers import roots
from voxpop_engine import db as dbmod

BUDGET_S = 5.0


@pytest.fixture
def live() -> Any:
    made: list[LiveEngine] = []

    def make(*extra: str, **kw: Any) -> LiveEngine:
        e = LiveEngine(*extra, **kw)
        made.append(e)
        return e

    yield make
    for e in made:
        e.kill()
        if e.proc is not None and e.proc.returncode in (0, None):
            import shutil
            shutil.rmtree(e.root, ignore_errors=True)


def error_of(e: LiveEngine, *, stdin: bytes | None = None) -> dict[str, Any]:
    e.start(stdin)
    code = e.finish()
    assert code == 1, e.stderr()
    assert e.tags()[-1] == "VP_ERROR" and "VP_READY" not in e.tags(), e.tags()
    return e.lines[-1][1]


# --- the happy path -------------------------------------------------------------------------

def test_fake_engine_starts_in_order_within_budget(live: Any) -> None:
    e = live(port=8691).start()
    ready, at = e.wait_for("VP_READY")
    assert at < BUDGET_S, f"VP_READY took {at:.1f}s"
    steps = [b["step"] for t, b, _ in e.lines if t == "VP_STARTING"]
    assert steps == ["sweep", "database", "recover", "gpu", "listen"]
    assert all(set(b) == {"step", "message", "at"} for t, b, _ in e.lines if t == "VP_STARTING")
    assert e.tags()[-1] == "VP_READY"
    assert ready["port"] == 8691 and ready["fake"] is True and ready["dev_no_auth"] is True
    assert ready["home"] == str(e.home) and ready["library"] == str(e.library)
    assert ready["lease_dir"] == str(e.root / "lease") and len(ready["health_token"]) == 43
    assert ready["library_source"] == "cli" and ready["ips"] == []
    status, body = e.get("/api/health")
    assert status == 200 and body["app"] == "voxpop" and body["state"] == "ready"
    assert e.stop_signal() == 0
    assert e.lines[-1][:2] == ("VP_EXIT", {"reason": "signal", "wedged": False})


def test_start_creates_home_folders_pidfile_and_lock(live: Any) -> None:
    e = live(port=8692).start()
    ready = e.wait_ready()
    for d in ("db", "logs", "tmp", "work", "cache", "secrets"):
        assert (e.home / d).is_dir(), d
    assert (e.home / "secrets").stat().st_mode & 0o777 == 0o700
    assert (e.home / "engine.pid").read_text().strip() == str(ready["pid"])
    assert (e.home / "db" / "voxpop.db").is_file() and (e.home / "engine.lock").is_file()
    for d in ("Projects", "Voices", "Recordings", "Lab", "Exports", "Backups"):
        assert (e.library / d).is_dir(), d
    log_text = (e.home / "logs" / "engine.log").read_text()
    first = log_text.splitlines()[0]
    assert "pid" in first and "mode dev" in first and str(e.home) in first
    assert ready["health_token"] not in log_text and ready["health_token"] not in e.stderr()
    assert e.stop_signal() == 0
    assert not (e.home / "engine.pid").exists()
    with open(e.home / "engine.lock", "rb") as fh:       # released at exit
        fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)


def test_queue_comes_back_paused_and_lease_is_made(live: Any) -> None:
    e = live(port=8693, env={"VOXPOP_GPU_LEASE_DIR": str(roots.ROOT_PARENT / "x")})
    lease = e.root / "newlease"
    e.env["VOXPOP_GPU_LEASE_DIR"] = str(lease)
    e.start()
    ready = e.wait_ready()
    assert ready["lease_dir"] == str(lease)
    assert (lease / "nvidia0.lock").is_file() and lease.stat().st_mode & 0o777 == 0o700
    status, body = e.get("/api/v1/gpu")
    assert status == 200
    e.stop_signal()


def test_launcher_stdin_secret_and_eof_shutdown(live: Any) -> None:
    e = live(port=8691, dev=False).start(SECRET.encode() + b"\n")
    e.wait_ready()
    status, body = e.get("/api/health")
    assert status == 200 and body["launch_token"]
    assert e.finish() == 0
    assert e.lines[-1][:2] == ("VP_EXIT", {"reason": "stdin_eof", "wedged": False})


def test_credentials_are_removed_from_the_environment(live: Any) -> None:
    e = live(port=8692, env={"ANTHROPIC_API_KEY": "sk-secret-value"}).start()
    e.wait_ready()
    e.stop_signal()
    log_text = (e.home / "logs" / "engine.log").read_text()
    assert "ANTHROPIC_API_KEY" in log_text and "sk-secret-value" not in log_text
    assert "sk-secret-value" not in e.stderr()


# --- §4.7 error codes: startup ----------------------------------------------------------------

@pytest.mark.parametrize("stdin", [b"", b"short\n"])
def test_bad_launcher_secret_is_startup(live: Any, stdin: bytes) -> None:
    body = error_of(live(port=8691, dev=False), stdin=stdin)
    assert body["code"] == "startup"


def test_unexpected_exception_is_startup_without_its_text(live: Any) -> None:
    e = live(port=8691)
    e.home.mkdir(parents=True, exist_ok=True)
    (e.home / "engine.lock").mkdir()          # opening it as a file raises IsADirectoryError
    body = error_of(e)
    assert body["code"] == "startup" and "IsADirectoryError" in body["message"]
    assert "engine.lock" not in body["message"]
    assert not (e.home / "engine.pid").exists()


def test_folders_that_cannot_be_made_is_startup(live: Any) -> None:
    e = live(port=8692)
    e.home.mkdir(parents=True, exist_ok=True)
    (e.home / "db").write_text("a file where a folder belongs")
    assert error_of(e)["code"] == "startup"


class Refusal:
    """A fake engine on a temporary HOME whose roots are chosen to be the 'real' ones."""

    def __init__(self, live: Any, **env: str) -> None:
        self.root = roots.make_root("refuse")
        self.engine = live(port=8693, root=self.root,
                           env={"HOME": str(self.root), **env})

    def home_real(self) -> Path:
        return self.root / ".local" / "share" / "voxpop"

    def listing(self) -> list[str]:
        return sorted(str(p.relative_to(self.root)) for p in self.root.rglob("*"))


def refused(live: Any, extra: list[str], *, env: dict[str, str] | None = None,
            home: str | None = None, library: str | None = None, port: int = 8693) -> dict[str, Any]:
    r = Refusal(live, **(env or {}))
    e = r.engine
    if home is not None:
        e.cmd[e.cmd.index("--home") + 1] = home.replace("<root>", str(r.root))
    if library is not None:
        e.cmd[e.cmd.index("--library") + 1] = library
    e.cmd += extra
    before = r.listing()
    body = error_of(e)
    assert body["code"] == "startup", body
    assert r.listing() == before, "a refused start wrote files"
    return body


def test_fake_refuses_the_real_app_home(live: Any) -> None:
    body = refused(live, [], home="<root>/.local/share/voxpop")
    assert "real app home" in body["message"]


def test_fake_refuses_a_real_model_cache(live: Any) -> None:
    r = Refusal(live)
    e = r.engine
    e.env["VOXPOP_MODELS"] = str(r.home_real() / "models")
    before = r.listing()
    assert error_of(e)["code"] == "startup" and r.listing() == before


def test_fake_refuses_the_real_lease_directory(live: Any) -> None:
    r = Refusal(live)
    e = r.engine
    e.env["VOXPOP_GPU_LEASE_DIR"] = str(r.root / ".local" / "state" / "gpu-lease")
    before = r.listing()
    body = error_of(e)
    assert body["code"] == "startup" and "lease" in body["message"] and r.listing() == before


def test_fake_refuses_a_lease_file_that_is_the_real_one(live: Any) -> None:
    r = Refusal(live)
    real = r.root / ".local" / "state" / "gpu-lease"
    real.mkdir(parents=True)
    (real / "nvidia0.lock").write_bytes(b"")
    alias = r.root / "alias"
    alias.mkdir()
    os.link(real / "nvidia0.lock", alias / "nvidia0.lock")     # same device and inode
    e = r.engine
    e.env["VOXPOP_GPU_LEASE_DIR"] = str(alias)
    before = r.listing()
    body = error_of(e)
    assert body["code"] == "startup" and r.listing() == before


def test_fake_refuses_the_real_library(live: Any) -> None:
    for lib in ("/mnt/c/Users/david/Music/VoxPop", "/mnt/c/users/DAVID/music/voxpop"):
        r = Refusal(live)
        r.engine.cmd[r.engine.cmd.index("--library") + 1] = lib
        before = r.listing()
        assert error_of(r.engine)["code"] == "library" and r.listing() == before


def test_fake_needs_its_own_home_and_library(live: Any) -> None:
    r = Refusal(live)
    e = r.engine
    i = e.cmd.index("--home")
    del e.cmd[i:i + 2]
    assert error_of(e)["code"] == "startup"


@pytest.mark.parametrize("port", ["8686", "8695", "80"])
def test_fake_engine_refuses_ports_outside_its_ranges(live: Any, port: str) -> None:
    e = live(port=8693)
    e.cmd[e.cmd.index("--port") + 1] = port
    assert error_of(e)["code"] == "startup"


def test_real_mode_refuses_fake_variables(live: Any) -> None:
    e = live(port=8693, fake=False, dev=False, env={"VOXPOP_FAKE_TIME_SCALE": "1"})
    body = error_of(e, stdin=SECRET.encode() + b"\n")
    assert body["code"] == "startup" and "VOXPOP_FAKE_" in body["message"]
    assert not (e.home / "db").exists()


def test_real_mode_refuses_a_lease_directory_variable(live: Any) -> None:
    e = live(port=8693, fake=False, dev=False, env={"VOXPOP_GPU_LEASE_DIR": "/tmp/x"})
    assert error_of(e, stdin=SECRET.encode() + b"\n")["code"] == "startup"


def test_app_home_under_mnt_is_startup(live: Any) -> None:
    refused(live, [], home="/mnt/c/vp-test-home")


# --- §4.7 error codes: engine_running, db, library, port_in_use --------------------------------

def test_engine_running_when_the_lock_is_held(live: Any) -> None:
    e = live(port=8691)
    e.home.mkdir(parents=True, exist_ok=True)
    with open(e.home / "engine.lock", "wb") as held:
        fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
        body = error_of(e)
        assert body["code"] == "engine_running"
        assert not (e.home / "engine.pid").exists()
        assert "VP_STARTING" in e.tags()[0]
        assert e.lines[0][1]["step"] == "sweep"


def test_db_that_is_not_a_database(live: Any) -> None:
    e = live(port=8692)
    (e.home / "db").mkdir(parents=True, exist_ok=True)
    (e.home / "db" / "voxpop.db").write_bytes(b"this is not a database" * 100)
    body = error_of(e)
    assert body["code"] == "db"
    assert not (e.home / "engine.pid").exists()          # failure after step 8 cleans up
    with open(e.home / "engine.lock", "rb") as fh:
        fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)   # and releases the lock
    assert e.tags() == ["VP_STARTING", "VP_STARTING", "VP_ERROR"]


def test_db_with_a_newer_schema(live: Any) -> None:
    e = live(port=8693)
    (e.home / "db").mkdir(parents=True, exist_ok=True)
    cx = sqlite3.connect(e.home / "db" / "voxpop.db")
    cx.execute(f"PRAGMA application_id = {dbmod.APPLICATION_ID}")
    cx.execute("CREATE TABLE t (x)")
    cx.execute("PRAGMA user_version = 999")
    cx.commit()
    cx.close()
    body = error_of(e)
    assert body["code"] == "db" and "newer" in body["message"]


def test_library_that_cannot_be_made(live: Any) -> None:
    e = live(port=8691)
    e.cmd[e.cmd.index("--library") + 1] = "/proc/vp-no-such-library"
    body = error_of(e)
    assert body["code"] == "library"
    assert not (e.home / "engine.pid").exists()


def test_fake_library_in_a_music_folder(live: Any) -> None:
    e = live(port=8692)
    e.cmd[e.cmd.index("--library") + 1] = "/mnt/c/Users/someone/Music/VoxPop"
    assert error_of(e)["code"] == "library"


def test_real_mode_without_a_library(live: Any) -> None:
    e = live(port=8693, fake=False, dev=False)
    body = error_of(e, stdin=SECRET.encode() + b"\n")
    del body
    # the --library given by the helper is a /tmp path, which real mode refuses as a library
    assert e.lines[-1][1]["code"] == "library"


def test_real_mode_with_no_library_anywhere(live: Any) -> None:
    e = live(port=8693, fake=False, dev=False)
    i = e.cmd.index("--library")
    del e.cmd[i:i + 2]
    body = error_of(e, stdin=SECRET.encode() + b"\n")
    assert body["code"] == "library" and "library" in body["message"].lower()
    assert not (e.home / "engine.pid").exists()


def test_port_in_use(live: Any) -> None:
    blocker = socket.socket()
    blocker.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    blocker.bind(("127.0.0.1", 8693))
    blocker.listen()
    try:
        e = live(port=8693)
        body = error_of(e)
    finally:
        blocker.close()
    assert body["code"] == "port_in_use" and "8693" in body["message"]
    assert e.tags()[-2:] == ["VP_STARTING", "VP_ERROR"] and e.lines[-2][1]["step"] == "listen"
    assert not (e.home / "engine.pid").exists()
