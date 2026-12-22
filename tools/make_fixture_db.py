#!/usr/bin/env python3
"""Save a milestone's exit fixture database (SPEC 9.12, 12.10.2). Run in WSL with the control env:

  MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu -e /bin/bash /mnt/c/repos/VoxPop/engine/py.sh ../tools/make_fixture_db.py --milestone m0

M0: a fake-mode engine on a fresh throwaway root runs SPEC 9.10's slice (a line, then its garble
variant) and fault test 2 (a ``{{fault:cuda}}`` line with two lines behind it). The database is then
copied with ``VACUUM INTO`` (at most 5 MB) to ``engine/tests/fixtures/db/m0-exit.db`` and a JSON summary is
written next to it. Fakes only: no model, no real lease, no paid call.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import sqlite3
import sys
import time
import urllib.request
from pathlib import Path
from typing import Any

ENGINE = Path(__file__).resolve().parent.parent / "engine"
sys.path.insert(0, str(ENGINE))

from tests.helpers.live_engine import LiveEngine  # noqa: E402

OUT_DIR = ENGINE / "tests" / "fixtures" / "db"
MAX_BYTES = 5 * 1024 * 1024
PORT = 8691
LINE = "It was a bright cold day in April, and the clocks were striking thirteen."
SAMPLE_ROWS = 3
SISTER = re.compile(r'lyre\s*bird|music\s*prompter', re.I)


def call(method: str, path: str, body: Any = None) -> Any:
    req = urllib.request.Request(f"http://127.0.0.1:{PORT}{path}",
                                 data=None if body is None else json.dumps(body).encode(),
                                 method=method, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read() or b"null")


def perform(text: str) -> dict[str, Any]:
    return call("POST", "/api/v1/booth/segments", {
        "text": text, "engine_key": "chatterbox", "model_key": "chatterbox-en",
        "voice": {"preset": "default"}})


def ro(home: Path) -> sqlite3.Connection:
    cx = sqlite3.connect(f"file:{home / 'db' / 'voxpop.db'}?mode=ro", uri=True)
    cx.row_factory = sqlite3.Row
    return cx


def until(pred: Any, timeout: float, what: str) -> None:
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if pred():
            return
        time.sleep(0.2)
    raise SystemExit(f"timed out waiting for {what}")


def run_m0(home_out: list[Path]) -> Path:
    with LiveEngine(port=PORT) as eng:
        eng.wait_ready()
        home = eng.home
        home_out.append(eng.root)
        call("POST", "/api/v1/queue/resume", {})
        # the slice (9.10): one line, then the garble variant
        for text in (LINE, LINE + " {{fault:garble}}"):
            seg = perform(text)["segment"]["id"]

            def checked(seg: str = seg) -> bool:
                takes = call("GET", f"/api/v1/segments/{seg}/takes")["takes"]
                return bool(takes) and takes[0]["nq"]["verdict"] not in (None, "not_run")
            until(checked, 90, "a checked take")
        # fault test 2: a CUDA incident with two lines behind it
        for text in (LINE + " {{fault:cuda}}", "Line B, after the incident.", "Line C, after it too."):
            perform(text)

        def counts() -> tuple[int, int]:
            cx = ro(home)
            try:
                inc = cx.execute("SELECT COUNT(*) FROM incidents").fetchone()[0]
                open_ = cx.execute("SELECT COUNT(*) FROM work_items WHERE status IN "
                                   "('queued','waiting','dispatched','check_before_resend')").fetchone()[0]
                return inc, open_
            finally:
                cx.close()

        # a live engine is "unattended", so the second incident trips the breaker (B2): the lane
        # pauses with A quarantined. Resuming runs the canary before anything queued (9.11, test 2).
        until(lambda: call("GET", "/api/v1/queue")["work"]["paused_reason"] == "breaker", 240,
              "the breaker to trip")
        call("POST", "/api/v1/gpu/lane/resume", {})
        until(lambda: counts()[1] == 0 and counts()[0] >= 2, 240, "the lane to drain after resume")
        if eng.stop_signal() != 0:
            raise SystemExit("the engine did not stop cleanly")
    return home / "db" / "voxpop.db"


def save(src: Path, name: str) -> Path:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    dest = OUT_DIR / f"{name}.db"
    dest.unlink(missing_ok=True)
    cx = sqlite3.connect(str(src))
    try:
        cx.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        cx.execute("VACUUM INTO ?", (str(dest),))
    finally:
        cx.close()
    if dest.stat().st_size > MAX_BYTES:
        raise SystemExit(f"{dest} is {dest.stat().st_size} bytes, over the 5 MB limit")
    return dest


def summarise(db: Path, name: str) -> dict[str, Any]:
    cx = sqlite3.connect(str(db))
    cx.row_factory = sqlite3.Row
    try:
        if cx.execute("PRAGMA quick_check").fetchone()[0] != "ok":
            raise SystemExit("quick_check failed on the fixture")
        tables = [r[0] for r in cx.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' "
            "AND sql NOT LIKE 'CREATE VIRTUAL%' ORDER BY name")]
        counts: dict[str, int] = {}
        rows: dict[str, list[dict[str, Any]]] = {}
        for t in tables:
            try:
                counts[t] = cx.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0]
            except sqlite3.DatabaseError:
                continue                    # a shadow table of a virtual one
            if counts[t] and "_fts_" not in t:      # shadow tables hold blobs: counts only
                got = cx.execute(f'SELECT * FROM "{t}" ORDER BY 1 LIMIT {SAMPLE_ROWS}').fetchall()
                # a column quoting the sister app's name (a lease note) is left out of the sample:
                # the copy-hygiene test forbids that name outside docs/ (errata fixture-db 2)
                rows[t] = [{k: (v if not isinstance(v, bytes) else v.hex().upper()) for k, v in dict(r).items()
                            if not (isinstance(v, str) and SISTER.search(v))} for r in got]
        return {"schema": 1, "milestone": name, "user_version": cx.execute("PRAGMA user_version").fetchone()[0],
                "counts": counts, "rows": rows}
    finally:
        cx.close()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--milestone", required=True)
    args = ap.parse_args()
    if args.milestone != "m0":
        raise SystemExit(f"only m0 is defined so far, not {args.milestone!r}")
    roots: list[Path] = []
    try:
        src = run_m0(roots)
        dest = save(src, "m0-exit")
        summary = summarise(dest, "m0")
        (OUT_DIR / "m0-exit.json").write_text(json.dumps(summary, indent=1, sort_keys=True) + "\n")
    finally:
        for r in roots:
            shutil.rmtree(r, ignore_errors=True)
    print(f"{dest} ({dest.stat().st_size} bytes), user_version {summary['user_version']}")
    print(json.dumps(summary["counts"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
