"""Leftover processes of one test home (SPEC §9.8.3), the pytest twin of ``ui/e2e/wsl-procs.sh``.

A process belongs to a home when its argv holds ``--home <home>`` (engines and hosts) or its
environment holds ``VOXPOP_OWNER_HOME=<home>`` (servers). ``kill_fake`` SIGKILLs only matches
whose argv holds ``--fake``, never this process, never a zombie, and never anything outside the
home. Reads ``/proc`` only.
"""
from __future__ import annotations

import os
import signal
import time
from dataclasses import dataclass
from pathlib import Path

PROC = Path("/proc")
OWNER_ENV = "VOXPOP_OWNER_HOME"


@dataclass(frozen=True)
class Proc:
    pid: int
    argv: tuple[str, ...]
    state: str
    why: str          # "argv" or "env"

    @property
    def fake(self) -> bool:
        return "--fake" in self.argv

    def __str__(self) -> str:
        return f"{self.pid} [{self.state}] ({self.why}) {' '.join(self.argv)[:200]}"


def _argv(pid: int, proc_root: Path) -> tuple[str, ...] | None:
    try:
        raw = (proc_root / str(pid) / "cmdline").read_bytes()
    except OSError:
        return None
    return tuple(a.decode("utf-8", "replace") for a in raw.split(b"\0") if a)


def _state(pid: int, proc_root: Path) -> str | None:
    try:
        text = (proc_root / str(pid) / "stat").read_text(errors="replace")
    except OSError:
        return None
    return text[text.rfind(")") + 2:].split(" ", 1)[0] or None


def _holds_home(argv: tuple[str, ...], home: str) -> bool:
    for i, a in enumerate(argv):
        if a == "--home" and i + 1 < len(argv) and os.path.normpath(argv[i + 1]) == home:
            return True
        if a.startswith("--home=") and os.path.normpath(a[len("--home="):]) == home:
            return True
    return False


def _owner_env(pid: int, home: str, proc_root: Path) -> bool:
    try:
        raw = (proc_root / str(pid) / "environ").read_bytes()
    except OSError:
        return False
    want = f"{OWNER_ENV}={home}".encode()
    return any(item == want or item == want.rstrip(b"/") for item in raw.split(b"\0"))


def find(home: str | Path, *, proc_root: Path = PROC, include_zombies: bool = False) -> list[Proc]:
    """The live processes of ``home``, not counting this process (or zombies, by default)."""
    home_s = os.path.normpath(str(home))
    me = os.getpid()
    out: list[Proc] = []
    for entry in proc_root.iterdir():
        if not entry.name.isdigit() or int(entry.name) == me:
            continue
        pid = int(entry.name)
        argv = _argv(pid, proc_root)
        state = _state(pid, proc_root)
        if state is None or argv is None:
            continue
        if state in ("Z", "X") and not include_zombies:
            continue
        if _holds_home(argv, home_s):
            out.append(Proc(pid, argv, state, "argv"))
        elif _owner_env(pid, home_s, proc_root):
            out.append(Proc(pid, argv, state, "env"))
    return sorted(out, key=lambda p: p.pid)


def kill_fake(home: str | Path, *, proc_root: Path = PROC) -> list[Proc]:
    """SIGKILL the home's processes whose argv holds ``--fake``; returns the ones signalled."""
    killed = []
    for p in find(home, proc_root=proc_root):
        if not p.fake:
            continue
        try:
            os.kill(p.pid, signal.SIGKILL)
            killed.append(p)
        except ProcessLookupError:
            pass
    return killed


def assert_none_left(home: str | Path, *, grace_s: float = 2.0, clean_up: bool = True) -> None:
    """Fail when any process of ``home`` is still there after ``grace_s``. Only then, and only
    when ``clean_up``, kill the fake ones (§9.8.3), so the next test starts clean."""
    deadline = time.monotonic() + grace_s
    left = find(home)
    while left and time.monotonic() < deadline:
        time.sleep(0.05)
        left = find(home)
    if not left:
        return
    if clean_up:
        kill_fake(home)
    raise AssertionError("processes left over for " + str(home) + ":\n  "
                         + "\n  ".join(str(p) for p in left))
