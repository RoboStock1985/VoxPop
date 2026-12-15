"""T0, the M0 slice test (SPEC §9.10 steps 1-9) on a live fake engine on port 8691.

One line goes from the API to a played FLAC take with its provenance and NQ verdict:
perform-line route -> arbiter -> fake TTS host -> fake NQ worker -> take + row -> events -> audio.
Then the garble variant, and a clean stop. Fakes only: nothing loads a model or touches the real
lease (the engine runs ``--fake`` on a throwaway root with its own lease directory).
"""
from __future__ import annotations

import fcntl
import json
import os
import re
import sqlite3
import threading
import time
import urllib.error
import urllib.request
from typing import Any

import pytest

from tests.helpers import procs
from tests.helpers.live_engine import LiveEngine
from voxpop_engine import audio, fake_device

PORT = 8691
LINE = "It was a bright cold day in April, and the clocks were striking thirteen."
ZERO_REV = "0" * 40
BASE = f"http://127.0.0.1:{PORT}"


# -- tiny HTTP and SSE client ---------------------------------------------------------------------

def call(method: str, path: str, body: Any = None, headers: dict[str, str] | None = None,
         raw: bool = False) -> tuple[int, Any, Any]:
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(BASE + path, data=data, method=method,
                                 headers={"Content-Type": "application/json", **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            payload = r.read()
            return r.status, (payload if raw else json.loads(payload or b"null")), r.headers
    except urllib.error.HTTPError as exc:
        payload = exc.read()
        return exc.code, (payload if raw else json.loads(payload or b"null")), exc.headers


class Sse:
    """An event stream read on a thread: ``(event, data)`` pairs in arrival order."""

    def __init__(self, topics: str = "booth") -> None:
        self.events: list[tuple[str, dict[str, Any]]] = []
        self._resp = urllib.request.urlopen(f"{BASE}/api/v1/events?topics={topics}", timeout=60)
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self) -> None:
        name = ""
        try:
            for raw in self._resp:
                line = raw.decode("utf-8").rstrip("\n")
                if line.startswith("event: "):
                    name = line[7:]
                elif line.startswith("data: ") and name:
                    self.events.append((name, json.loads(line[6:])))
        except (OSError, ValueError):
            pass

    def wait(self, pred: Any, timeout: float = 60.0) -> None:
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            if any(pred(e, d) for e, d in list(self.events)):
                return
            time.sleep(0.05)
        raise AssertionError(f"event not seen; got {[e for e, _ in self.events]}")

    def close(self) -> None:
        try:
            self._resp.close()
        except OSError:
            pass


def perform(text: str) -> tuple[dict[str, Any], dict[str, Any]]:
    status, body, _ = call("POST", "/api/v1/booth/segments", {
        "text": text, "engine_key": "chatterbox", "model_key": "chatterbox-en",
        "voice": {"preset": "default"}})
    assert status == 202, body
    return body["segment"], body["work_item"]


def finish_take(segment_id: str, timeout: float = 90.0) -> dict[str, Any]:
    """The segment's only take once its NQ check has a verdict."""
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        _, body, _ = call("GET", f"/api/v1/segments/{segment_id}/takes")
        takes = body["takes"]
        if takes and takes[0]["nq"]["verdict"] not in (None, "not_run"):
            return takes[0]
        time.sleep(0.1)
    raise AssertionError(f"no checked take for {segment_id}: {body}")


def seed_of(item_id: str, home: Any) -> int:
    db = sqlite3.connect(f"file:{home / 'db' / 'voxpop.db'}?mode=ro", uri=True)
    try:
        return db.execute("SELECT seed FROM work_items WHERE id = ?", (item_id,)).fetchone()[0]
    finally:
        db.close()


def words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9']+", text.lower())


# -- the slice ------------------------------------------------------------------------------------

def test_one_line_from_the_api_to_a_played_flac_take_with_provenance_and_verdict() -> None:
    with LiveEngine(port=PORT) as eng:
        eng.wait_ready()
        home = eng.home
        stream = Sse()
        try:
            # 1. perform the line (on the paused-at-start queue: resume first, §4)
            call("POST", "/api/v1/queue/resume", {})
            segment, item = perform(LINE)

            # 2. the item's events arrive in order; the ledger has one enter/exit pair
            take = finish_take(segment["id"])
            # the take event arrives when the take is made, and again when its NQ check lands
            stream.wait(lambda e, d: sum(1 for x, _ in stream.events if x == "take") >= 2)
            seen = [e for e, d in stream.events if e in ("work_item", "take")]
            statuses = [(d.get("work_item") or d).get("state") for e, d in stream.events
                        if e == "work_item" and (d.get("work_item") or d).get("id") == item["id"]]
            assert statuses[0] == "queued" and "done" in statuses, statuses
            assert "take" in seen and seen.index("take") > seen.index("work_item")
            entries = fake_device.parse_ledger(fake_device.ledger_path(home).read_text())
            gen = [e for e in entries if e.req_id.startswith(item["id"])]
            assert [e.kind for e in gen] == ["enter", "exit"]
            assert fake_device.replay_ledger(entries) == []

            # 3. exactly one take, with its provenance
            _, body, _ = call("GET", f"/api/v1/segments/{segment['id']}/takes")
            assert len(body["takes"]) == 1
            assert (take["engine_key"], take["model_key"]) == ("chatterbox", "chatterbox-en")
            assert take["model_rev"] == ZERO_REV
            assert (take["device"], take["precision"]) == ("cuda", "fake")
            assert take["env_lock_sha256"] is None or re.fullmatch(r"[0-9a-f]{64}",
                                                                   take["env_lock_sha256"])
            assert take["seed"] == seed_of(item["id"], home) and take["spoken_text"] == LINE
            assert take["params"] and take["passes"] is not None
            assert all(isinstance(p["generative"], bool) for p in take["passes"])

            # 4. the file is a FLAC that decodes to what the host reported
            status, flac, headers = call("GET", f"/api/v1/takes/{take['id']}/audio", raw=True)
            assert status == 200 and flac[:4] == b"fLaC"
            assert headers["Content-Type"].startswith("audio/flac")
            path = home / "flac-check.flac"
            path.write_bytes(flac)
            frames, rate = audio.read_audio(path)
            assert rate == take["sample_rate"]
            assert abs(len(frames) / rate - take["duration_s"]) <= 1 / rate
            work = [p for p in (home / "work" / "takes").rglob("*.flac")]
            assert len(work) == 1 and work[0].read_bytes()[:4] == b"fLaC"

            # 5. no temporary WAV and no .part file is left
            tmp = home / "tmp"
            left = [p for p in tmp.rglob("*") if p.suffix in (".wav", ".part")] if tmp.exists() else []
            assert left == []

            # 6. one NQ check, the fake judge, an exact transcript, the exact-match state
            db = sqlite3.connect(f"file:{home / 'db' / 'voxpop.db'}?mode=ro", uri=True)
            db.row_factory = sqlite3.Row
            checks = db.execute("SELECT c.*, j.config_json FROM nq_checks c JOIN judges j "
                                "ON j.id = c.judge_id WHERE c.take_id = ?", (take["id"],)).fetchall()
            db.close()
            assert len(checks) == 1
            assert json.loads(checks[0]["config_json"])["asr"] == "fake"
            assert take["nq"]["verdict"] == "pass" and take["nq"]["check_id"] == checks[0]["id"]

            # 7. the audio route honours Range
            status, part, headers = call("GET", f"/api/v1/takes/{take['id']}/audio",
                                         headers={"Range": "bytes=0-99"}, raw=True)
            assert status == 206 and len(part) == 100 and part == flac[:100]
            assert headers["Content-Range"] == f"bytes 0-99/{len(flac)}"
            assert headers["Accept-Ranges"] == "bytes"

            # 8. the fault variant: garble is a NQ mismatch and never reaches the texts
            segment2, _ = perform(LINE + " {{fault:garble}}")
            take2 = finish_take(segment2["id"])
            assert take2["nq"]["verdict"] in ("listen", "fail")
            assert "{{fault:" not in take2["spoken_text"]
            _, detail, _ = call("GET", f"/api/v1/takes/{take2['id']}")
            assert "{{fault:" not in json.dumps(detail["take"]["nq"])
            assert words(take2["spoken_text"]) == words(LINE)
        finally:
            stream.close()

        # 9. stop: exit 0 after VP_EXIT, none of its processes left, the lease file free
        assert eng.stop_signal() == 0
        assert eng.lines[-1][0] == "VP_EXIT"
        procs.assert_none_left(str(eng.home))
        lock = eng.root / "lease" / "nvidia0.lock"
        if lock.exists():
            fd = os.open(lock, os.O_RDWR)
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            finally:
                os.close(fd)
