"""Test isolation (SPEC §9.7.1, §9.8.1, §5.5.2, §5.6 test 10)."""
from __future__ import annotations

import os
import socket
import subprocess
import sys
from pathlib import Path

import pytest

from tests.helpers import roots
from tests.helpers.tools import load_tool
from voxpop_engine import netguard
from voxpop_engine.paid import guard
from voxpop_engine.paid.guard import PaidCallRefused


# --- socket guard -----------------------------------------------------------------------

def test_off_machine_connect_blocked() -> None:
    s = socket.socket()
    try:
        with pytest.raises(netguard.NetworkBlocked):
            s.connect(("93.184.216.34", 80))
        with pytest.raises(netguard.NetworkBlocked):
            s.connect_ex(("8.8.8.8", 53))
    finally:
        s.close()


def test_name_lookup_blocked() -> None:
    with pytest.raises(netguard.NetworkBlocked):
        socket.getaddrinfo("example.com", 80)
    with pytest.raises(netguard.NetworkBlocked):
        socket.gethostbyname("example.com")
    socket.getaddrinfo("localhost", 80)


def test_loopback_and_unix_allowed(tmp_path: Path) -> None:
    srv = socket.socket()
    srv.bind(("127.0.0.1", 0))
    srv.listen(1)
    c = socket.create_connection(srv.getsockname())
    c.close()
    srv.close()
    path = str(tmp_path / "s")
    u = socket.socket(socket.AF_UNIX)
    u.bind(path)
    u.listen(1)
    cu = socket.socket(socket.AF_UNIX)
    cu.connect(path)
    cu.close()
    u.close()


def test_own_addresses_fixture(own_addresses) -> None:
    s = socket.socket()
    try:
        with pytest.raises(netguard.NetworkBlocked):
            s.connect(("10.255.255.1", 9))
        own_addresses("10.255.255.1")
        s.settimeout(0.01)
        try:
            s.connect(("10.255.255.1", 9))
        except netguard.NetworkBlocked:
            pytest.fail("allowed address still blocked")
        except OSError:
            pass  # unreachable is fine: the guard let it through
    finally:
        s.close()


def test_allowance_does_not_leak() -> None:
    s = socket.socket()
    try:
        with pytest.raises(netguard.NetworkBlocked):
            s.connect(("10.255.255.1", 9))
    finally:
        s.close()


def test_children_inherit_netguard_env() -> None:
    assert os.environ["VOXPOP_NETGUARD"] == "1"
    code = ("from voxpop_engine import netguard, sys_check as _x" if False else
            "import socket\n"
            "from voxpop_engine import netguard\n"
            "assert netguard.install_from_env()\n"
            "try:\n socket.getaddrinfo('example.com', 80)\n"
            "except netguard.NetworkBlocked: print('blocked')\n")
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                         cwd=Path(__file__).resolve().parents[1], timeout=60)
    assert out.stdout.strip() == "blocked", out.stderr


# --- paid guard -------------------------------------------------------------------------

def _stub_sdks(monkeypatch: pytest.MonkeyPatch) -> None:
    """Stand-ins for the SDKs, which `control` may not have installed."""
    import types
    for mod, names in (("anthropic", ("Anthropic", "AsyncAnthropic")),
                       ("openai", ("OpenAI", "AsyncOpenAI"))):
        m = types.ModuleType(mod)
        for n in names:
            setattr(m, n, type(n, (), {"__init__": lambda self, *a, **k: None}))
        monkeypatch.setitem(sys.modules, mod, m)


def test_guarded_constructors_raise(monkeypatch: pytest.MonkeyPatch) -> None:
    _stub_sdks(monkeypatch)
    names = guard.install()
    assert sorted(names) == sorted(f"{m}.{c}" for m, c in guard.GUARDED)
    for mod, cls in guard.GUARDED:
        with pytest.raises(PaidCallRefused) as ei:
            getattr(sys.modules[mod], cls)(api_key="sk-test")
        assert ei.value.code == "refused_in_mode"


def test_uninstall_restores(monkeypatch: pytest.MonkeyPatch) -> None:
    _stub_sdks(monkeypatch)
    guard.install()
    guard.uninstall()
    sys.modules["anthropic"].Anthropic()
    guard.check("anthropic")  # inactive: no raise
    guard.install()  # leave active for the autouse teardown


def test_adapter_check_raises() -> None:
    with pytest.raises(PaidCallRefused):
        guard.check("anthropic")


def test_paid_packages_are_guarded() -> None:
    for pkg in guard.PAID_PACKAGES:
        assert any(m == pkg for m, _ in guard.GUARDED), pkg


# --- roots and path check ---------------------------------------------------------------

def test_vp_root_layout(vp_root: Path) -> None:
    import re
    assert re.fullmatch(r"/tmp/vp-test-[0-9a-f]{8}", str(vp_root))
    for sub in ("home", "library", "lease", "models"):
        assert (vp_root / sub).is_dir()
    assert list((vp_root / "models").iterdir()) == []


def test_paths_fixture_not_real(paths) -> None:
    roots.assert_paths_not_real(paths)
    assert str(paths.app_home).startswith("/tmp/vp-test-")


def test_real_root_refused() -> None:
    real_home = roots._real_roots()["app home"]
    with pytest.raises(roots.RealRootError):
        roots.assert_not_real(real_home / "db" / "voxpop.db")
    from voxpop_engine import config
    p = config.Paths(app_home=real_home, library_root=Path("/tmp/x"))
    with pytest.raises(roots.RealRootError):
        roots.assert_paths_not_real(p)
    with pytest.raises(roots.RealRootError):
        roots.assert_not_real(roots._real_roots()["lease"])


def test_root_kept_on_failure(tmp_path: Path) -> None:
    """A failing test keeps its root; a passing one removes it."""
    import shutil
    eng = Path(__file__).resolve().parents[1]
    fail_f, ok_f = tmp_path / "fail", tmp_path / "ok"
    (tmp_path / "test_x.py").write_text("\n".join([
        "from pathlib import Path",
        "def test_fail(vp_root):",
        f"    Path({str(fail_f)!r}).write_text(str(vp_root))",
        "    assert False",
        "def test_ok(vp_root):",
        f"    Path({str(ok_f)!r}).write_text(str(vp_root))",
        ""]))
    (tmp_path / "conftest.py").write_text("\n".join([
        "import sys",
        f"sys.path.insert(0, {str(eng)!r})",
        "from tests.conftest import *  # noqa",
        "from tests.conftest import pytest_runtest_makereport  # noqa",
        ""]))
    env = dict(os.environ, PYTHONPATH=str(eng))
    subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "test_x.py"],
                   cwd=tmp_path, env=env, capture_output=True, timeout=120)
    kept = Path((tmp_path / "fail").read_text())
    gone = Path((tmp_path / "ok").read_text())
    try:
        assert kept.is_dir()
        assert not gone.exists()
    finally:
        shutil.rmtree(kept, ignore_errors=True)


# --- environment ------------------------------------------------------------------------

def test_torch_not_importable_in_control() -> None:
    with pytest.raises(ModuleNotFoundError):
        __import__("torch")


def test_load_tool_by_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from tests.helpers import tools
    (tmp_path / "demo.py").write_text("VALUE = 7\n")
    monkeypatch.setattr(tools, "TOOLS_DIR", tmp_path)
    assert tools.load_tool("demo").VALUE == 7
    with pytest.raises(FileNotFoundError):
        tools.load_tool("nope")
