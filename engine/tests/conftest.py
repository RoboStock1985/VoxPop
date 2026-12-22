"""Shared pytest fixtures for the engine test-suite.

Every test gets a fresh root ``/tmp/vp-test-<8 hex>/`` (SPEC §9.8.1), so no test ever touches
the real app home (``~/.local/share/voxpop``), library, lease or model cache. The root is kept
when the test fails. Autouse guards (SPEC §9.7.1): socket guard, paid guard, path check.

Fixtures (function-scoped: each test gets fresh, isolated state)
----------------------------------------------------------------
``vp_root``  the test's ``/tmp/vp-test-<8 hex>/`` root (home, library, lease, models).
``paths``    ``config.Paths`` over ``vp_root``; every path is checked against the real roots.
``own_addresses``
             call it (``own_addresses()``) to allow this machine's own interface addresses
             through the socket guard, or pass addresses to allow just those.
``db``       a migrated ``Database`` on ``paths.db_path``; closed after the test.
``library``  ``Library(paths)`` with its directories created.
``windows_temp_dir``
             a fresh folder in the Windows temp dir (drvfs, /mnt/c/...), removed afterwards.
             Skips when WSL interop is unavailable.

Leftover processes (SPEC §9.8.3, §9.1 rule 6): every root made through
``tests.helpers.roots.make_root`` in this session is remembered. After each test, any process of
a root the test made (argv ``--home`` inside it, or ``VOXPOP_OWNER_HOME`` inside it) must be gone
within ``LEFTOVER_GRACE_S``; otherwise the test fails, and only then are the fake ones SIGKILLed.
At the end of the session every remembered root is checked once more, so no test-started worker
outlives the run (unit worker-orphans).

Modules are imported inside the fixtures so a module that does not exist yet (or is broken)
only fails the tests that use it, instead of breaking collection of the whole suite.
"""
from __future__ import annotations

import os
import shutil
import signal
import subprocess
import time
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from tests.helpers import roots as _roots
from voxpop_engine import netguard
from voxpop_engine.paid import guard as paid_guard

# ---------------------------------------------------------------------------
# Leftover processes of this session's roots (SPEC §9.8.3; unit worker-orphans)
# ---------------------------------------------------------------------------

LEFTOVER_GRACE_S = 5.0          # a worker whose engine stopped drains well within this
_SESSION_ROOTS: list[Path] = []
_SESSION_LEFTOVERS: list[str] = []
_make_root = _roots.make_root


def _tracked_make_root(purpose: str = "test") -> Path:
    root = _make_root(purpose)
    _SESSION_ROOTS.append(root)
    return root


_roots.make_root = _tracked_make_root     # LiveEngine and the fixtures call it through the module


def _inside(path: str, root: str) -> bool:
    path = os.path.normpath(path)
    return path == root or path.startswith(root + "/")


def _home_arg(argv: list[str]) -> str | None:
    for i, a in enumerate(argv):
        if a == "--home" and i + 1 < len(argv):
            return argv[i + 1]
        if a.startswith("--home="):
            return a[len("--home="):]
    return None


def leftover_processes(roots: list[Path]) -> list[tuple[int, str, str]]:
    """``(pid, state, argv)`` of every live process (zombies excluded, never this one) whose argv
    holds ``--home`` inside one of ``roots``, or whose environment holds ``VOXPOP_OWNER_HOME``
    inside one. Reads ``/proc`` only."""
    wanted = [os.path.normpath(str(r)) for r in roots]
    me = os.getpid()
    found: list[tuple[int, str, str]] = []
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit() or int(entry.name) == me:
            continue
        try:
            argv = [a.decode("utf-8", "replace")
                    for a in (entry / "cmdline").read_bytes().split(b"\0") if a]
            stat = (entry / "stat").read_text(errors="replace")
        except OSError:
            continue
        state = stat[stat.rfind(")") + 2:].split(" ", 1)[0]
        if not argv or state in ("Z", "X"):
            continue
        home = _home_arg(argv)
        mine = home is not None and any(_inside(home, r) for r in wanted)
        if not mine and home is None:
            try:
                env = (entry / "environ").read_bytes().split(b"\0")
            except OSError:
                env = []
            for item in env:
                if item.startswith(b"VOXPOP_OWNER_HOME="):
                    owner = item[len(b"VOXPOP_OWNER_HOME="):].decode("utf-8", "replace")
                    mine = any(_inside(owner, r) for r in wanted)
                    break
        if mine:
            found.append((int(entry.name), state, " ".join(argv)[:240]))
    return found


def settle_leftovers(roots: list[Path], grace_s: float = LEFTOVER_GRACE_S
                     ) -> list[tuple[int, str, str]]:
    """Wait up to ``grace_s`` for the processes of ``roots`` to go. Whatever is left is
    returned, and the fake ones (argv holds ``--fake``) are SIGKILLed: test clean-up of the
    test's own home (§9.1 rule 6), never anything outside it."""
    deadline = time.monotonic() + grace_s
    left = leftover_processes(roots)
    while left and time.monotonic() < deadline:
        time.sleep(0.05)
        left = leftover_processes(roots)
    for pid, _, argv in left:
        if " --fake" in f" {argv} ":
            try:
                os.kill(pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
    return left


@pytest.fixture(autouse=True)
def _no_leftover_processes(request: pytest.FixtureRequest) -> Iterator[None]:
    """§9.8.3: a test fails if a process of its root is left after it ends (its engine stopped,
    its fixtures torn down); only then are the fake ones killed, so the next test starts clean.
    Autouse, so it is torn down after the fixtures the test asked for."""
    first = len(_SESSION_ROOTS)
    yield
    made = _SESSION_ROOTS[first:]
    if not made:
        return
    left = settle_leftovers(made)
    if not left:
        return
    text = "\n  ".join(f"{pid} [{state}] {argv}" for pid, state, argv in left)
    _SESSION_LEFTOVERS.append(f"{request.node.nodeid}:\n  {text}")
    failed = any(getattr(request.node, f"rep_{w}", None) is not None
                 and getattr(request.node, f"rep_{w}").failed for w in ("setup", "call"))
    if not failed:
        pytest.fail(f"processes of this test's root outlived it (killed the fake ones):\n  {text}",
                    pytrace=False)


def pytest_sessionfinish(session: pytest.Session, exitstatus: int) -> None:
    """The last check: nothing started under this session's roots outlives the run."""
    if not _SESSION_ROOTS:
        return
    left = settle_leftovers(list(_SESSION_ROOTS), grace_s=2.0)
    if left:
        _SESSION_LEFTOVERS.append("end of session:\n  " + "\n  ".join(
            f"{pid} [{state}] {argv}" for pid, state, argv in left))
        if session.exitstatus == 0:
            session.exitstatus = 1


def pytest_terminal_summary(terminalreporter: Any) -> None:
    if _SESSION_LEFTOVERS:
        terminalreporter.section("leftover test processes (SPEC §9.8.3)")
        for item in _SESSION_LEFTOVERS:
            terminalreporter.write_line(item)


@pytest.hookimpl(tryfirst=True, hookwrapper=True)
def pytest_runtest_makereport(item: Any, call: Any) -> Iterator[None]:
    outcome = yield
    rep = outcome.get_result()
    setattr(item, f"rep_{rep.when}", rep)


@pytest.fixture(autouse=True)
def _socket_guard(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Loopback and Unix sockets only; children inherit VOXPOP_NETGUARD=1."""
    netguard.install()
    netguard.reset_allowed()
    monkeypatch.setenv(netguard.ENV_VAR, "1")
    try:
        yield
    finally:
        netguard.reset_allowed()


@pytest.fixture(autouse=True)
def _paid_guard() -> Iterator[None]:
    """Every paid SDK client constructor raises PaidCallRefused."""
    paid_guard.install()
    try:
        yield
    finally:
        paid_guard.uninstall()


def _interface_addresses() -> list[str]:
    out = subprocess.run(["ip", "-o", "addr", "show"], capture_output=True, text=True,
                         timeout=10).stdout
    found = []
    for line in out.splitlines():
        parts = line.split()
        if "inet" in parts or "inet6" in parts:
            found.append(parts[parts.index("inet" if "inet" in parts else "inet6") + 1].split("/")[0])
    return found


@pytest.fixture
def own_addresses() -> Any:
    """``own_addresses(*addrs)`` allows those addresses through the socket guard; with no
    arguments it allows this machine's own interface addresses. Returns the list allowed."""
    def allow(*addrs: str) -> list[str]:
        chosen = list(addrs) or _interface_addresses()
        netguard.allow_addresses(*chosen)
        return chosen
    return allow


@pytest.fixture
def vp_root(request: pytest.FixtureRequest) -> Iterator[Path]:
    """Fresh /tmp/vp-test-<8 hex>/ with home/, library/, lease/, models/; kept on failure."""
    root = _roots.make_root("test")
    _roots.assert_not_real(root)
    yield root
    failed = any(getattr(request.node, f"rep_{w}", None) is not None
                 and getattr(request.node, f"rep_{w}").failed for w in ("setup", "call"))
    if not failed:
        shutil.rmtree(root, ignore_errors=True)


@pytest.fixture
def paths(vp_root: Path) -> Any:
    """Test app home + library root, with all standard directories created."""
    from voxpop_engine import config

    p = config.Paths(app_home=vp_root / "home", library_root=vp_root / "library",
                     models_root=vp_root / "models", lease_dir=vp_root / "lease")
    _roots.assert_paths_not_real(p)
    p.ensure()
    return p


@pytest.fixture
def db(paths: Any) -> Iterator[Any]:
    """A freshly migrated Database in the temporary app home (closed after the test)."""
    from voxpop_engine.db import Database

    database = Database(paths.db_path)
    try:
        yield database
    finally:
        database.close()


@pytest.fixture
def library(paths: Any) -> Any:
    """A Library rooted in the temporary library folder, directories created."""
    from voxpop_engine.library import Library

    lib = Library(paths)
    lib.ensure_dirs()
    return lib


@pytest.fixture
def windows_temp_dir() -> Iterator[Path]:
    """A unique folder in the Windows temp dir (drvfs), removed after the test."""
    try:
        out = subprocess.run(["cmd.exe", "/c", "echo %TEMP%"], capture_output=True, text=True,
                             timeout=20, cwd="/mnt/c").stdout.strip()
    except (OSError, subprocess.SubprocessError):
        out = ""
    if not out or "%" in out:
        pytest.skip("Windows interop is not available")
    drive, rest = out[0].lower(), out[2:].replace("\\", "/")
    base = Path(f"/mnt/{drive}{rest}")
    if not base.is_dir():
        pytest.skip(f"Windows temp dir not reachable: {out}")
    directory = base / f"vp-test-{uuid.uuid4().hex[:8]}"
    directory.mkdir()
    try:
        yield directory
    finally:
        shutil.rmtree(directory, ignore_errors=True)
