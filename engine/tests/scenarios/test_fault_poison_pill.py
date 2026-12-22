"""T0 fault test 4: a line crashes its host twice (SPEC §9.11 #4 with §10.11.2 #4; §10.9.3).

In-process on fakes (as test 2: ``wiring.build`` over a throwaway root, real ``gpu_worker --fake``
hosts), the studio attended (§10.9.4). Line P carries ``{{fault:cuda}}``: its host exits 2 each
time. P is dispatched exactly twice (``<item>:1`` and ``<item>:2``), quarantined by its second
incident with the engine key and a text excerpt, and never dispatched again. Q and R complete.
"""
from __future__ import annotations

import asyncio
import json
import time
from pathlib import Path
from typing import Any

import pytest

from voxpop_engine import fake_device as fd
from voxpop_engine import host_pool as hp
from voxpop_engine import settings, wiring
from voxpop_engine import worker_client as WC

from test_gpu_worker_fake import _real_lease_guard  # noqa: F401  (autouse: the real lease is guarded)

SCALE = 0.1
LINE = "It was a bright cold day in April, and the clocks were striking thirteen."
VOICE = {"preset": "default"}


class Bus:
    ui_clients = 0

    def __init__(self) -> None:
        self.events: list[tuple[str, dict[str, Any]]] = []

    def publish(self, event: str, data: dict[str, Any]) -> None:
        self.events.append((event, data))


async def until(pred: Any, timeout: float, what: str) -> None:
    end = time.monotonic() + timeout
    while not pred():
        if time.monotonic() > end:
            raise AssertionError(f"timed out waiting for {what}")
        await asyncio.sleep(0.05)


def notes(home: Path) -> list[dict[str, Any]]:
    out = [json.loads(p.read_text()) for p in (home / "logs" / "incidents").glob("*/incident.json")]
    return sorted((n for n in out if n["device_incident"] and n["steps"]),
                  key=lambda n: n["detected_at"])


@pytest.fixture
def stack(paths: Any, db: Any, library: Any, monkeypatch: pytest.MonkeyPatch) -> Any:
    for name in ("VOXPOP_FAKE_SEC_PER_SEC", "VOXPOP_FAKE_CRASH_AT", "CUDA_VISIBLE_DEVICES"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("VOXPOP_FAKE_TIME_SCALE", str(SCALE))
    monkeypatch.setattr(WC, "_code_sha256", None)
    real = hp.wire_gpu                     # attended: a state-changing request just now
    monkeypatch.setattr(hp, "wire_gpu",
                        lambda *a, **k: real(*a, last_user_action=lambda: time.time(), **k))
    bus = Bus()
    w = wiring.build(paths, db, library, bus, fake=True, checks={}, pause_reason="restart",
                     scale=SCALE)
    yield w, bus
    w.trail.stop()


def test_a_line_that_crashes_its_host_twice_is_quarantined_and_the_rest_complete(
        stack: Any, paths: Any) -> None:
    w, _ = stack
    home = paths.app_home

    def item(i: dict[str, Any]) -> dict[str, Any]:
        row = w.store.get(i["id"])
        assert row is not None
        return row

    def perform(text: str) -> dict[str, Any]:
        return w.flow.perform_line(text=text, voice=VOICE)[1]

    def enters() -> list[str]:
        return [e.req_id for e in fd.parse_ledger(fd.ledger_path(home).read_text())
                if e.kind == "enter"]

    async def go() -> None:
        await w.start()
        try:
            w.live = True
            w.scheduler.resume()
            p = perform(LINE + " {{fault:cuda}}")
            q, r = perform(LINE), perform(LINE)
            await until(lambda: item(p)["status"] == "quarantined" and item(q)["status"] == "done"
                        and item(r)["status"] == "done", 180, "P quarantined, Q and R done")

            # exactly two dispatches of P: <item>:<n>, n counting the item's dispatches from 1
            # (§1.2.3, §9.11 #4; worker-orphans erratum 7 replaces fault-vram-poison's ":1" twice)
            assert [x for x in enters() if x.startswith(p["id"])] == [f"{p['id']}:1",
                                                                       f"{p['id']}:2"]
            row = item(p)
            assert row["infra_attempts"] == 2

            inc = notes(home)
            assert len(inc) == 2
            assert [n["in_flight"][0]["action"] for n in inc] == ["requeued", "quarantined"]
            last = inc[1]["in_flight"][0]
            assert last["work_item_id"] == p["id"] and last["infra_incidents"] == 2
            assert last["text_excerpt"] == LINE[:80]
            assert row["engine_key"] == "chatterbox"
            assert inc[1]["error"]["code"] == "cuda"

            # never dispatched again, even once the lane has settled and Q and R are done
            await asyncio.sleep(1.0)
            assert item(p)["status"] == "quarantined"
            assert len([x for x in enters() if x.startswith(p["id"])]) == 2
            assert len(notes(home)) == 2
        finally:
            await w.scheduler.shutdown(timeout=1.0)
            await w.stack.close()
            await w.shutdown()

    asyncio.run(go())
