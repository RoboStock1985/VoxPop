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

Modules are imported inside the fixtures so a module that does not exist yet (or is broken)
only fails the tests that use it, instead of breaking collection of the whole suite.
"""
from __future__ import annotations

import shutil
import subprocess
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from tests.helpers import roots as _roots
from voxpop_engine import netguard
from voxpop_engine.paid import guard as paid_guard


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
