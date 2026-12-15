"""T0 fault test 2: a CUDA incident and the breaker (SPEC §9.11 #2 with §10.11.2 #2; §10.9.2-§10.9.4).

In-process on fakes: ``wiring.build`` makes the real flow, scheduler, arbiter, host pool, incident
procedure, settle and canary over a throwaway root with its own lease directory, and real
``gpu_worker --fake`` hosts (the Chatterbox TTS host; the fake NQ worker runs in CPU placement, see
the erratum: Tier 1 keeps one GPU host at a time). The
owner is attended (§10.9.4: a state-changing request in the last 15 minutes), so B2 is out of play.
Why in-process and not a live ``--fake`` engine: no route records ``last_user_action_at`` yet, so
a live engine is always "unattended" and B2 trips at the second incident (erratum).

Line A carries ``{{fault:cuda}}``; its host exits 2. Then: admission stops, every GPU host is torn
down under the engine's hold, the fake VRAM settles, A is requeued with its infrastructure count at
1 and its attempt unchanged, the lane backs off 30 s x 2^(k-1) (scaled), a canary renders before
any line, and B and C complete. A fails the same way again (the fake fault is deterministic): its
second incident quarantines it (§10.9.3) and the breaker doesn't count that one as B3. A third
incident within 10 minutes (line D) trips B1: the lane pauses with a notice; resuming runs the
canary before the queued line F.
"""
from __future__ import annotations

import asyncio
import json
import time
from pathlib import Path
from typing import Any

import pytest

from voxpop_engine import evidence as ev
from voxpop_engine import fake_device as fd
from voxpop_engine import host_pool as hp
from voxpop_engine import incidents as inc
from voxpop_engine import wiring
from voxpop_engine import worker_client as WC

from test_gpu_worker_fake import _real_lease_guard  # noqa: F401  (autouse: the real lease is guarded)

SCALE = 0.1                    # back-off 3 s, 6 s; hosts' own bounds scale too (§9.6.5)
LINE = "It was a bright cold day in April, and the clocks were striking thirteen."
VOICE = {"preset": "default"}


class Bus:
    """The event bus as the wiring sees it."""
    ui_clients = 0

    def __init__(self) -> None:
        self.events: list[tuple[str, dict[str, Any]]] = []

    def publish(self, event: str, data: dict[str, Any]) -> None:
        self.events.append((event, data))

    def named(self, name: str) -> list[dict[str, Any]]:
        return [d for e, d in self.events if e == name]


async def until(pred: Any, timeout: float, what: str) -> None:
    end = time.monotonic() + timeout
    while not pred():
        if time.monotonic() > end:
            raise AssertionError(f"timed out waiting for {what}")
        await asyncio.sleep(0.05)


def notes(home: Path) -> list[dict[str, Any]]:
    """The device incidents' notes, oldest first (§10.10.6)."""
    out = [json.loads(p.read_text()) for p in (home / "logs" / "incidents").glob("*/incident.json")]
    return sorted((n for n in out if n["device_incident"] and n["steps"]),
                  key=lambda n: n["detected_at"])


def step_names(note: dict[str, Any]) -> list[str]:
    return [s["step"] for s in note["steps"]]


def step(note: dict[str, Any], name: str) -> dict[str, Any]:
    return next(s for s in note["steps"] if s["step"] == name)


@pytest.fixture
def stack(paths: Any, db: Any, library: Any, monkeypatch: pytest.MonkeyPatch) -> Any:
    for name in ("VOXPOP_FAKE_SEC_PER_SEC", "VOXPOP_FAKE_CRASH_AT", "CUDA_VISIBLE_DEVICES"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("VOXPOP_FAKE_TIME_SCALE", str(SCALE))
    monkeypatch.setattr(WC, "_code_sha256", None)
    real = hp.wire_gpu                     # the owner is attended: a state-changing request just now
    monkeypatch.setattr(hp, "wire_gpu",
                        lambda *a, **k: real(*a, last_user_action=lambda: time.time(), **k))
    bus = Bus()
    w = wiring.build(paths, db, library, bus, fake=True, checks={}, pause_reason="restart",
                     scale=SCALE)
    yield w, bus
    w.trail.stop()


def hosts(w: Any) -> dict[str, str]:
    return {h["host_key"]: h["state"] for h in w.gpu_status()["hosts"]}


def test_a_cuda_incident_walks_the_procedure_in_order_and_a_third_trips_the_breaker(
        stack: Any, paths: Any, db: Any) -> None:
    w, bus = stack
    home = paths.app_home

    def item(i: dict[str, Any]) -> dict[str, Any]:
        row = w.store.get(i["id"])
        assert row is not None
        return row

    def perform(text: str) -> dict[str, Any]:
        return w.flow.perform_line(text=text, voice=VOICE)[1]

    def unfinished() -> int:
        return w.store.db.read("SELECT COUNT(*) n FROM work_items WHERE status IN"
                               " ('queued','waiting','dispatched')")[0]["n"]

    def ledger() -> list[fd.LedgerEntry]:
        return fd.parse_ledger(fd.ledger_path(home).read_text())

    def enters() -> list[str]:
        return [e.req_id for e in ledger() if e.kind == "enter"]

    async def go() -> None:
        await w.start()
        try:
            w.live = True
            w.scheduler.resume()

            mark = 0

            # A (cuda), B and C queued together
            a = perform(LINE + " {{fault:cuda}}")
            b, c = perform(LINE), perform(LINE)
            await until(lambda: notes(home) and notes(home)[0]["outcome"] != "open", 60,
                        "A's first incident, recovered")
            first = notes(home)[0]

            # the incident procedure, in order (§10.9.2)
            assert first["error"]["code"] == "cuda" and first["command"] == "tts.generate"
            assert first["req_id"] == f"{a['id']}:1"
            assert step_names(first)[:9] == ["admission_stopped", "host_stop_sent", "host_reaped",
                                             "settle", "requeued", "breaker", "backoff", "canary",
                                             "resumed"], step_names(first)
            assert first["steps"] == sorted(first["steps"], key=lambda s: s["at"])
            assert step(first, "admission_stopped")["detail"] == {"lease": "kept", "in_section": True}
            # every GPU process stopped (one in Tier 1): the failing host exited 2, never killed
            reaped = [s["detail"] for s in first["steps"] if s["step"] == "host_reaped"]
            assert [d["host"] for d in reaped] == ["chatterbox"], reaped
            assert reaped[0]["returncode"] == 2 and reaped[0]["signal"] is None
            assert step(first, "host_stop_sent")["detail"] == {"host": "chatterbox"}
            assert step(first, "settle")["detail"]["result"] == "settled"
            # A: requeued, infrastructure count 1, the same attempt
            assert first["in_flight"] == [{"work_item_id": a["id"], "infra_incidents": 1,
                                           "action": "requeued", "text_excerpt": LINE[:80]}]
            assert step(first, "requeued")["detail"] == {"work_item_id": a["id"],
                                                         "infra_incidents": 1}
            # back-off 30 s x 2^(k-1), k = 1, scaled
            assert step(first, "backoff")["detail"] == {"seconds": 30 * SCALE, "k": 1}
            assert first["breaker"]["tripped"] is None
            # the canary rendered finite, non-empty audio
            assert first["canary"]["result"] == "pass" and first["canary"]["duration_s"] > 0
            assert first["canary"]["rms_dbfs"] is not None and first["canary"]["rms_dbfs"] < 0
            assert first["outcome"] == "recovered"

            # the lane showed recovering, with the canary pending, and was running again after
            lanes = [(d["gpu"]["lane"]["state"], d["gpu"]["lane"]["reason"]) for d in bus.named("gpu")]
            assert any(s == "recovering" for s, _ in lanes)

            # the canary renders before anything else, in a fresh host; no line ran between
            await until(lambda: f"{a['id']}:2" in enters() or item(a)["status"] == "quarantined",
                        60, "A dispatched again")
            order = [r for r in enters()[mark:] if not r.startswith("arb:load:")]
            assert order[0] == f"{a['id']}:1"                   # the section the fault hit
            assert order[1].startswith("canary.")               # the canary, before every line
            assert f"{a['id']}:1" not in order[1:]
            loads = [r for r in enters()[mark:] if r.startswith("arb:load:")]
            assert len(loads) >= 2                              # a fresh host loaded again
            # A is requeued with its count at 1 and its attempt unchanged (the same seed)
            assert item(a)["attempt"] == 1

            # B and C complete, and A (a deterministic fault) is quarantined by its second incident
            await until(lambda: item(b)["status"] == "done" and item(c)["status"] == "done"
                        and item(a)["status"] == "quarantined", 180, "B and C done, A quarantined")
            assert item(a)["infra_attempts"] == 2 and item(a)["attempt"] == 1
            assert item(b)["infra_attempts"] == 0 and item(c)["infra_attempts"] == 0
            second = notes(home)[1]
            assert second["in_flight"][0]["action"] == "quarantined"
            assert second["in_flight"][0]["infra_incidents"] == 2
            assert second["breaker"]["tripped"] is None            # B3 spared: the item explains it
            assert step(second, "backoff")["detail"] == {"seconds": 30 * SCALE * 2, "k": 2}
            await until(lambda: notes(home)[1]["outcome"] == "recovered", 60, "the second canary")
            assert hosts(w).get("chatterbox") != "busy"

            # a third incident within the window trips the breaker; F queued behind it waits
            d = perform(LINE + " {{fault:cuda}}")
            f = perform(LINE)
            await until(lambda: len(notes(home)) >= 3 and notes(home)[2]["outcome"] != "open",
                        120, "the third incident")
            third = notes(home)[2]
            assert third["in_flight"][0]["work_item_id"] == d["id"]
            assert third["breaker"]["tripped"] == inc.B1 and third["outcome"] == "paused_breaker"
            assert step(third, "breaker")["detail"]["burst"] == 3
            assert "backoff" not in step_names(third)
            lane = w.stack.arbiter.lane
            assert lane.state == "paused" and lane.pause_reason == "breaker"
            alerts = [n for n in bus.named("notice") if n["code"] == "incident"
                      and n["ref"] == {"type": "incident", "id": third["id"]}]
            assert alerts, "a notice names the breaker's incident"
            pause = [n for n in bus.named("notice") if n["code"] == "gpu_paused"]
            assert pause and "3 GPU errors within 10 minutes" in pause[-1]["message"]
            assert "a test line runs first" in pause[-1]["message"]
            assert item(f)["status"] != "done" and f"{f['id']}:1" not in enters()
            assert "chatterbox" not in {k for k, v in hosts(w).items() if v in ("ready", "busy")}

            # resuming runs the canary before the queued line
            before = len(enters())
            assert w.stack.procedure.resume() is True
            await until(lambda: item(f)["status"] == "done", 120, "F done after the resume")
            after = enters()[before:]
            canary_at = next(i for i, r in enumerate(after) if r.startswith("canary."))
            assert after.index(f"{f['id']}:1") > canary_at
            assert item(d)["status"] in ("quarantined", "queued", "waiting", "dispatched")
        finally:
            await w.scheduler.shutdown(timeout=1.0)
            await w.stack.close()
            await w.shutdown()

    asyncio.run(go())

    # the section ledger: never two processes inside a section at once
    entries = fd.parse_ledger(fd.ledger_path(home).read_text())
    # a host that exited 2 in its section never wrote its exit: it was gone when the next process
    # entered (the engine holds the lease through reap and settle, �10.9.2 step 2)
    crashed: dict[int, int] = {}
    for i, e in enumerate(entries):
        if e.kind == "enter" and not any(x.kind == "exit" and x.pid == e.pid and x.req_id == e.req_id
                                         for x in entries):
            later = [x.ns for x in entries[i + 1:] if x.pid != e.pid]
            crashed[e.pid] = min(later) if later else e.ns + 1
    assert len(crashed) >= 3                                     # A twice, D once: three hosts died
    assert fd.replay_ledger(entries, crashed) == []
