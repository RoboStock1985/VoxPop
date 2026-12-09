"""helpers.py tests (SPEC §3.3, §3.4, §3.8): fake helpers only, never killed."""
from __future__ import annotations

import os
import re
import signal
import sys
import threading
import time
from pathlib import Path
from typing import Any

import pytest

from voxpop_engine import helpers

# A fake helper that ignores SIGTERM and runs until a "release" file appears (so the test can
# end it without any forced kill).
STUBBORN = ("import signal,sys,time,os;signal.signal(signal.SIGTERM,signal.SIG_IGN);"
            "print('up',flush=True)\n"
            "while not os.path.exists(sys.argv[1]): time.sleep(0.05)")


@pytest.fixture
def no_kill(monkeypatch: pytest.MonkeyPatch) -> list[int]:
    """Record every signal sent through os.kill (Popen.send_signal uses it)."""
    sent: list[int] = []
    real_kill = os.kill

    def kill(pid: int, sig: int) -> None:
        sent.append(sig)
        real_kill(pid, sig)

    monkeypatch.setattr(os, "kill", kill)
    return sent


def test_normal_run_returns_output_and_exit_code() -> None:
    r = helpers.run_helper([sys.executable, "-c", "import sys;print('hi');sys.stderr.write('e');"
                            "sys.exit(3)"], timeout=20)
    assert (r.returncode, r.text.strip(), r.error_text) == (3, "hi", "e")


def test_missing_program_is_a_helper_error() -> None:
    with pytest.raises(helpers.HelperError, match="Cannot run"):
        helpers.run_helper(["/no/such/program"], timeout=5)


def test_timeout_sends_sigterm_and_a_well_behaved_helper_ends(no_kill: list[int]) -> None:
    with pytest.raises(helpers.HelperTimeout, match="did not finish within 0.3 s"):
        helpers.run_helper([sys.executable, "-c", "import time;time.sleep(60)"], timeout=0.3,
                           grace=10)
    assert no_kill == [signal.SIGTERM]


def test_cancel_sends_sigterm(no_kill: list[int]) -> None:
    ev = threading.Event()
    threading.Timer(0.3, ev.set).start()
    with pytest.raises(helpers.HelperCancelled, match="was cancelled"):
        helpers.run_helper([sys.executable, "-c", "import time;time.sleep(60)"], timeout=60,
                           cancel=ev)
    assert no_kill == [signal.SIGTERM]


def test_helper_ignoring_sigterm_is_abandoned_and_logged(
        tmp_path: Path, no_kill: list[int], caplog: pytest.LogCaptureFixture) -> None:
    release = tmp_path / "release"
    t0 = time.monotonic()
    with caplog.at_level("ERROR", logger="voxpop_engine.helpers"):
        with pytest.raises(helpers.HelperAbandoned) as ei:
            helpers.run_helper([sys.executable, "-c", STUBBORN, str(release)], timeout=0.3,
                               grace=0.5)
    assert time.monotonic() - t0 < 5
    exc = ei.value
    assert "did not finish within 0.3 s" in str(exc) and "ignored SIGTERM" in str(exc)
    assert "abandoned" in caplog.text and str(exc.pid) in caplog.text
    assert no_kill == [signal.SIGTERM]            # SIGTERM only, never a forced kill
    (proc,) = [p for p in helpers.abandoned() if p.pid == exc.pid]
    assert proc.poll() is None                    # left running, not killed
    release.write_text("x")                       # let it end by itself
    assert proc.wait(timeout=20) == 0
    assert helpers.abandoned() == []


def test_sampler_does_not_overlap_and_guard_outlives_an_abandoned_call(tmp_path: Path) -> None:
    guard = helpers.SamplerGuard()
    release = tmp_path / "release"
    with pytest.raises(helpers.HelperAbandoned) as ei:
        helpers.run_helper([sys.executable, "-c", STUBBORN, str(release)], timeout=0.2,
                           grace=0.3, guard=guard)
    with pytest.raises(helpers.NotMeasurable, match="not_measurable"):
        helpers.run_helper([sys.executable, "-c", "pass"], timeout=5, guard=guard)
    release.write_text("x")
    proc = [p for p in helpers.abandoned() if p.pid == ei.value.pid]
    if proc:
        proc[0].wait(timeout=20)
    for _ in range(100):
        if not guard.busy:
            break
        time.sleep(0.05)
    assert helpers.run_helper([sys.executable, "-c", "print(1)"], timeout=10,
                              guard=guard).text.strip() == "1"
    assert not guard.busy


def test_guard_is_released_after_a_normal_run_and_a_failed_start() -> None:
    guard = helpers.SamplerGuard()
    helpers.run_helper([sys.executable, "-c", "pass"], timeout=10, guard=guard)
    with pytest.raises(helpers.HelperError):
        helpers.run_helper(["/no/such/program"], timeout=5, guard=guard)
    for _ in range(100):
        if not guard.busy:
            break
        time.sleep(0.05)
    assert not guard.busy


def test_children_carry_the_identity_marks(paths: Any) -> None:
    env = helpers.tool_environment(paths, engine_pid=4242)
    r = helpers.run_helper([sys.executable, "-c",
                            "import os;print(os.environ['VOXPOP_OWNER_HOME'],"
                            "os.environ['VOXPOP_PARENT_PID'])"], timeout=20, env=env)
    assert r.text.split() == [str(paths.app_home), "4242"]


def test_no_forced_kill_in_the_source() -> None:
    for mod in (helpers, __import__("voxpop_engine.interop", fromlist=["x"])):
        src = Path(mod.__file__).read_text(encoding="utf-8")
        assert not re.search(r"SIGKILL|\.kill\(|subprocess\.run\(|\bkill\b.*-9|-KILL", src), mod
