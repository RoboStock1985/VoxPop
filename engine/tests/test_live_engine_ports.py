"""Two processes starting a live fake engine on the same port take turns (helpers/live_engine)."""
from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path

from tests.helpers import live_engine

ENGINE_DIR = Path(__file__).resolve().parents[1]

CHILD = """
import sys, time
from tests.helpers.live_engine import LiveEngine
e = LiveEngine(port=int(sys.argv[1])).start()
try:
    e.wait_ready()
    print('READY', time.time(), flush=True)
    time.sleep(float(sys.argv[2]))
    e.stop_signal()
    print('STOPPED', time.time(), flush=True)
finally:
    e.kill()
"""


def test_two_processes_on_one_port_take_turns() -> None:
    port = 8693
    procs = [subprocess.Popen([sys.executable, "-c", CHILD, str(port), "1.5"], cwd=ENGINE_DIR,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
             for _ in range(2)]
    spans = []
    for p in procs:
        out, err = p.communicate(timeout=240)
        assert p.returncode == 0, err
        marks = dict(line.split() for line in out.splitlines())
        spans.append((float(marks["READY"]), float(marks["STOPPED"])))
    spans.sort()
    assert spans[0][1] <= spans[1][0] + 0.5, spans   # the second became ready after the first stopped


def test_lock_is_released_when_the_engine_stops() -> None:
    fd = live_engine._acquire_port_lock(8693, timeout=5)
    t0 = time.monotonic()
    try:
        try:
            live_engine._acquire_port_lock(8693, timeout=0.5)
            raise AssertionError("second lock was granted")
        except AssertionError as exc:
            assert "stayed busy" in str(exc)
    finally:
        live_engine._release_port_lock(fd)
    live_engine._release_port_lock(live_engine._acquire_port_lock(8693, timeout=5))
    assert time.monotonic() - t0 < 5
