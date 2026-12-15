"""T2: the guards of the real-GPU tier (SPEC §9.7.3).

Run with ``engine/py.sh -m pytest -q tests_gpu --gpu``. Every test is reported ``not_run`` (a skip
whose reason starts ``not_run:``) unless all of these hold at the session's start and again
before each test:

1. ``--gpu`` was given and ``VOXPOP_GPU_WINDOW`` equals today's UTC date (``YYYYMMDD``), with no
   ``VOXPOP_FAKE_*`` variable and no ``VOXPOP_GPU_LEASE_DIR`` (``tools/gpu_window.check_environment``).
2. The real lease is acquired within 60 s and released (a preflight).
3. The foreign-GPU guard, run while the lease is held, reports the card idle.
4. No other VoxPop engine holds the app home's engine lock.

The checks run in that order and stop at the first failure, so without the go-ahead nothing
touches the real lease, the card or a model: the real machine isn't even built. Tests that never
need the gate (they test the gate itself, on fakes) are marked ``@pytest.mark.no_gate``.

Fixtures: ``gpu_home`` (a fresh ``/tmp/vp-gpu-<8 hex>/``, session scope; its ``library/`` is the
window library) and ``gate_api`` (the gate's functions, for tests of the gate).
"""
from __future__ import annotations

import importlib.util
import os
import sys
import uuid
from collections.abc import Callable, Mapping
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pytest

ENGINE = Path(__file__).resolve().parent.parent
TOOLS = ENGINE.parent / "tools"
if str(ENGINE) not in sys.path:
    sys.path.insert(0, str(ENGINE))

_NOT_RUN: list[tuple[str, str]] = []     # (test id, reason), for the terminal summary
_session: dict[str, Any] = {"machine": None, "home": None}


def pytest_addoption(parser: Any) -> None:
    parser.addoption("--gpu", action="store_true", default=False,
                     help="T2: the owner's go-ahead flag; needs VOXPOP_GPU_WINDOW=<today, UTC>")


def pytest_configure(config: Any) -> None:
    config.addinivalue_line("markers", "no_gate: tests the T2 gate itself, on fakes; always runs")


def load_window_tool() -> Any:
    """``tools/gpu_window.py`` by path (it isn't a package)."""
    name = "gpu_window"
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, TOOLS / "gpu_window.py")
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def real_app_home(env: Mapping[str, str]) -> Path:
    from voxpop_engine import config
    return Path(env.get("VOXPOP_HOME") or config.DEFAULT_APP_HOME)


def evaluate(*, flag_given: bool, env: Mapping[str, str], now: datetime,
             machine_factory: Callable[[], Any], library: Callable[[], Path]) -> str | None:
    """None when every guard holds, else the ``not_run`` reason. Pure but for what
    ``machine_factory`` does, which is only called once the flag checks pass."""
    gw = load_window_tool()
    if not flag_given:
        return "no_go_ahead: --gpu wasn't given"
    try:
        gw.check_environment(env, fake_flag=False, today=gw.utc_date(now))
    except gw.Refused as exc:
        return f"{exc.code}: {exc}"
    machine = machine_factory()
    # Per-check re-run: the engine lock a previous check kept is released first.
    machine.engine.release()
    try:
        gw.start_checks(machine, "gpu-tests", gpu_steps=True, baseline=lambda: None)
    except gw.Refused as exc:
        return f"{exc.code}: {exc}"
    except Exception as exc:    # a lease or guard that can't even be read isn't a go
        return f"gate_error: {type(exc).__name__}: {exc}"
    return None


def _real_machine() -> Any:
    if _session["machine"] is None:
        gw = load_window_tool()
        library = _session_library()
        _session["machine"] = gw.real_machine(real_app_home(os.environ), library)
    return _session["machine"]


def _session_library() -> Path:
    if _session["home"] is None:
        home = Path("/tmp") / f"vp-gpu-{uuid.uuid4().hex[:8]}"
        (home / "library").mkdir(parents=True)
        _session["home"] = home
    return _session["home"] / "library"


def _check(config: Any) -> str | None:
    return evaluate(flag_given=bool(config.getoption("--gpu")), env=os.environ,
                    now=datetime.now(timezone.utc), machine_factory=_real_machine,
                    library=_session_library)


def pytest_sessionstart(session: Any) -> None:
    session.config._t2_start = _check(session.config)


def pytest_sessionfinish(session: Any, exitstatus: Any) -> None:
    machine = _session["machine"]
    if machine is not None:
        try:
            machine.engine.release()
        except Exception:
            pass


@pytest.fixture(autouse=True)
def gpu_guard(request: Any) -> None:
    """Re-check the guards before each test; skip it as ``not_run`` unless they all hold."""
    if request.node.get_closest_marker("no_gate"):
        return
    reason = _check(request.config)
    if reason is not None:
        _NOT_RUN.append((request.node.nodeid, reason))
        pytest.skip(f"not_run: {reason}")


@pytest.fixture
def gpu_home(gpu_guard: None) -> Path:
    """The session's fresh home ``/tmp/vp-gpu-<8 hex>/`` (kept: it holds the evidence). Created
    only after the guards passed for the test, so a ``not_run`` session makes nothing."""
    _session_library()
    return _session["home"]


@pytest.fixture
def gate_api() -> Any:
    class Api:
        evaluate = staticmethod(evaluate)
        tool = staticmethod(load_window_tool)
    return Api


def pytest_terminal_summary(terminalreporter: Any) -> None:
    if _NOT_RUN:
        terminalreporter.section("T2 not_run")
        for nodeid, reason in _NOT_RUN:
            terminalreporter.write_line(f"not_run {nodeid}: {reason}")
