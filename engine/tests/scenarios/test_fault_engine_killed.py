"""T0, fault test 6 (SPEC §9.11 #6): the engine is SIGKILLed at each crash point of §9.6.6.

Engine 1 (port 8691) performs line A and stops cleanly; its take is circled by the engine's own
NQ auto-circle (erratum E4). Engine 2, same root, ``VOXPOP_FAKE_CRASH_AT=<point>``, performs line B
and kills itself. Engine 3, same root, comes back paused with a reason and recovers B to exactly one
take (erratum E3 for the adoption rule). Fakes only, on throwaway roots.
"""
from __future__ import annotations

import fcntl
import json
import os
import sqlite3
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

import pytest

from tests.helpers import procs
from tests.helpers.live_engine import LiveEngine

PORT = 8691
BASE = f"http://127.0.0.1:{PORT}"
LINE_A = "It was a bright cold day in April, and the clocks were striking thirteen."
LINE_B = "The hallway smelt of boiled cabbage and old rag mats."
POINTS = ("take.part_written", "take.file_placed", "take.in_transaction", "take.committed")


def call(method: str, path: str, body: Any = None) -> tuple[int, Any]:
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(BASE + path, data=data, method=method,
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, json.loads(r.read() or b"null")
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read() or b"null")


def perform(text: str) -> tuple[dict[str, Any], dict[str, Any]]:
    status, body = call("POST", "/api/v1/booth/segments", {
        "text": text, "engine_key": "chatterbox", "model_key": "chatterbox-en",
        "voice": {"preset": "default"}})
    assert status == 202, body
    return body["segment"], body["work_item"]


def wait_for(pred: Any, what: str, timeout: float = 90.0) -> Any:
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        value = pred()
        if value:
            return value
        time.sleep(0.1)
    raise AssertionError(f"timed out waiting for {what}")


def db_rows(home: Path, sql: str, args: tuple[Any, ...] = ()) -> list[sqlite3.Row]:
    db = sqlite3.connect(f"file:{home / 'db' / 'voxpop.db'}?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    try:
        return db.execute(sql, args).fetchall()
    finally:
        db.close()


def takes_of(home: Path, segment_id: str) -> list[sqlite3.Row]:
    return db_rows(home, "SELECT * FROM takes WHERE segment_id = ?", (segment_id,))


def checked_takes(segment_id: str) -> list[dict[str, Any]]:
    _, body = call("GET", f"/api/v1/segments/{segment_id}/takes")
    return body["takes"]


def flacs(home: Path) -> list[Path]:
    return sorted((home / "work").rglob("*.flac")) if (home / "work").exists() else []


class HostWatch(threading.Thread):
    """Notes every process of this home that is not the engine, until stopped."""

    def __init__(self, home: Path, engine_pid: int) -> None:
        super().__init__(daemon=True)
        self.home, self.engine_pid = str(home), engine_pid
        self.pids: set[int] = set()
        self._stop_evt = threading.Event()

    def run(self) -> None:
        while not self._stop_evt.is_set():
            for p in procs.find(self.home):
                if p.pid != self.engine_pid:
                    self.pids.add(p.pid)
            time.sleep(0.02)

    def stop(self) -> None:
        self._stop_evt.set()
        self.join(timeout=5)


@pytest.mark.parametrize("point", POINTS)
def test_engine_killed_at_each_crash_point_recovers_to_one_take(point: str) -> None:
    # -- engine 1: line A, its take circled, a clean stop ----------------------------------------
    with LiveEngine(port=PORT) as e1:
        root = e1.root
        e1.wait_ready()
        home = e1.home
        call("POST", "/api/v1/queue/resume", {})
        seg_a, _ = perform(LINE_A)
        take_a = wait_for(lambda: next((t for t in checked_takes(seg_a["id"])
                                        if t["nq"]["verdict"] not in (None, "not_run")), None),
                          "A's checked take")
        wait_for(lambda: db_rows(home, "SELECT circled_take_id FROM segments WHERE id = ?",
                                 (seg_a["id"],))[0][0], "A's circle")
        seg_row = db_rows(home, "SELECT circled_take_id, circled_by FROM segments WHERE id = ?",
                          (seg_a["id"],))[0]
        assert seg_row["circled_take_id"] == take_a["id"]
        a_before = db_rows(home, "SELECT * FROM takes WHERE id = ?", (take_a["id"],))[0]
        a_files = flacs(home)
        assert len(a_files) == 1
        a_bytes = a_files[0].read_bytes()
        assert e1.stop_signal() == 0
        procs.assert_none_left(str(home))

    # -- engine 2: the same root, crash at <point> during line B ---------------------------------
    e2 = LiveEngine(port=PORT, root=root, env={"VOXPOP_FAKE_CRASH_AT": point})
    with e2:
        e2.wait_ready()
        assert e2.proc is not None
        watch = HostWatch(home, e2.proc.pid)
        watch.start()
        try:
            call("POST", "/api/v1/queue/resume", {})
            seg_b, item_b = perform(LINE_B)
            code = e2.proc.wait(timeout=90)
        finally:
            time.sleep(0.2)
            watch.stop()
        assert code == -9, f"engine 2 should die of SIGKILL, got {code}\n{e2.stderr()[-2000:]}"
        # the hosts drain and exit by themselves (PDEATHSIG SIGTERM); nothing here killed them
        assert watch.pids, "no host was seen"
        end = time.monotonic() + 30
        while time.monotonic() < end and any(Path(f"/proc/{p}").exists()
                                             and "Z" not in _state(p) for p in watch.pids):
            time.sleep(0.1)
        alive = [p for p in watch.pids if Path(f"/proc/{p}").exists() and "Z" not in _state(p)]
        assert alive == [], f"hosts outlived the engine: {alive}"
        procs.assert_none_left(str(home), clean_up=False)

    # -- the database straight after the kill: never two takes of B ------------------------------
    b_now = takes_of(home, seg_b["id"])
    assert len(b_now) <= 1
    if point == "take.committed":
        assert len(b_now) == 1
    else:
        assert len(b_now) == 0, "no take row before COMMIT"

    # -- engine 3: same root, no crash variable --------------------------------------------------
    with LiveEngine(port=PORT, root=root) as e3:
        e3.wait_ready()
        status, queue = call("GET", "/api/v1/queue")
        assert status == 200 and queue["work"]["paused"] is True, queue
        # E3: recovery changed something unless the take had committed, which leaves the plain reason
        want = "restart" if point == "take.committed" else "restart_recovery"
        assert queue["work"]["paused_reason"] == want, queue
        # A's take, its file and its circle are intact
        a_after = db_rows(home, "SELECT * FROM takes WHERE id = ?", (take_a["id"],))[0]
        assert tuple(a_after) == tuple(a_before)
        assert db_rows(home, "SELECT circled_take_id FROM segments WHERE id = ?",
                       (seg_a["id"],))[0][0] == take_a["id"]
        assert len(takes_of(home, seg_a["id"])) == 1
        # nothing half-written
        left = [p for p in (list(home.rglob("*.part")) + list(e3.library.rglob("*.part")))]
        assert left == [], left
        files = flacs(home)
        rows = db_rows(home, "SELECT id, path FROM takes")
        assert len(files) == len(rows), (files, [r["path"] for r in rows])
        # one take per attempt for B, adopted or not, never a second file
        b_rows = takes_of(home, seg_b["id"])
        assert len(b_rows) <= 1
        item = db_rows(home, "SELECT status FROM work_items WHERE id = ?", (item_b["id"],))[0]
        if point in ("take.file_placed", "take.in_transaction", "take.committed"):
            # E3: the take intent was registered before the rename, so recovery adopts it
            assert len(b_rows) == 1 and item["status"] == "done"
        else:
            assert len(b_rows) == 0 and item["status"] in ("queued", "waiting")
        # resume: B ends with exactly one take, the lease is free, the ledger is whole
        call("POST", "/api/v1/queue/resume", {})
        wait_for(lambda: len(takes_of(home, seg_b["id"])) == 1, "B's take")
        wait_for(lambda: db_rows(home, "SELECT status FROM work_items WHERE id = ?",
                                 (item_b["id"],))[0][0] == "done", "B done")
        time.sleep(1.0)
        assert len(takes_of(home, seg_b["id"])) == 1
        assert len(flacs(home)) == 2
        assert [p for p in home.rglob("*.part")] == []
        assert a_files[0].read_bytes() == a_bytes
        assert e3.stop_signal() == 0
        procs.assert_none_left(str(home))
        lock = root / "lease" / "nvidia0.lock"
        if lock.exists():
            fd = os.open(lock, os.O_RDWR)
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            finally:
                os.close(fd)


def _state(pid: int) -> str:
    try:
        return Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[0]
    except (OSError, IndexError):
        return "Z"
