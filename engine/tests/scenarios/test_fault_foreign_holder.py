"""M0 fault test 1: another app holds the lease (SPEC §9.11 #1 with §10.11.2 #1).

``tests.helpers.lease_holder`` plays ``otherapp``: it holds the test lease for 3 s, five times,
with 0.2 s gaps. Ten lines are queued on the real arbiter and host pool over fake hosts
(``test_arbiter_hosts.Rig``): eight Chatterbox generations, an NQ load and an NQ transcription.

Must hold: while the helper holds, the lane is ``waiting_lease`` and the lease events and the
lease status name the helper's pid and ``otherapp``; the section ledger never shows two
processes inside a section (the helper's own sections included); VoxPop's sections lie inside
its own lease holds; every line completes with its ``lease_wait_s``; a line cancelled during a
lease wait ends ``cancelled`` at ``lease_wait``, never held the lease, and leaves no waiter note.
Tier 2 is not built in M0 (§10.6.2), so this runs on Tier 1: see the errata.
"""
from __future__ import annotations

import asyncio
import os
import signal
import subprocess
import sys
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from voxpop_engine import arbiter as arb
from voxpop_engine import fake_device as fd
from voxpop_engine import lease as ls
from voxpop_engine.arbiter import GpuRequest, GpuResult
from voxpop_engine.config import Paths

from test_arbiter_hosts import Rig, hold_lease, let_go  # noqa: F401
from test_arbiter_hosts import _clean_env, _no_leftover_hosts, lease  # noqa: F401  (fixtures)
from test_gpu_worker_fake import _real_lease_guard  # noqa: F401  (autouse: the real lease is guarded)
from test_host_pool import V3, until

ENGINE_DIR = Path(__file__).resolve().parents[2]
OTHER = "otherapp"


def start_holder(paths: Paths, *, hold_s: float, gap_s: float, times: int) -> subprocess.Popen[bytes]:
    assert paths.lease_dir is not None
    cmd = [sys.executable, "-m", "tests.helpers.lease_holder", "--lease-dir", str(paths.lease_dir),
           "--home", str(paths.app_home), "--hold-s", str(hold_s), "--gap-s", str(gap_s),
           "--times", str(times)]
    return subprocess.Popen(cmd, cwd=ENGINE_DIR, stdout=subprocess.DEVNULL)


def stop_holder(p: subprocess.Popen[bytes]) -> None:
    """Only the helper this test started."""
    if p.poll() is None:
        p.send_signal(signal.SIGTERM)
    try:
        p.wait(timeout=10)
    except subprocess.TimeoutExpired:
        p.kill()
        p.wait()


@pytest.fixture
def holders() -> Iterator[list[subprocess.Popen[bytes]]]:
    started: list[subprocess.Popen[bytes]] = []
    yield started
    for p in started:
        stop_holder(p)


def named(holder: Any, pid: int) -> bool:
    return isinstance(holder, dict) and holder.get("pid") == pid and OTHER in (
        holder.get("app"), holder.get("host"))


def test_1_another_app_holding_the_lease_delays_lines_without_overlap(
        paths: Paths, lease: ls.LeaseClient, monkeypatch: pytest.MonkeyPatch,
        holders: list[subprocess.Popen[bytes]]) -> None:
    rig = Rig(paths, lease, monkeypatch)
    waiter = ls.waiter_note_path(lease.directory)
    seen: dict[str, Any] = {"status": [], "results": {}}

    async def main() -> None:
        a = rig.arbiter
        seed = await a.run(rig.tts("seed"))                  # a wav for the transcription
        assert seed.ok, seed
        wav = seed.outcome.event and seed.outcome.event.get("out_wav")
        assert isinstance(wav, str) and os.path.exists(wav)

        def asr(name: str) -> GpuRequest:
            return GpuRequest(id=name, host="nq", priority=arb.PRODUCTION, switch=arb.SWITCH_NOW,
                              command={"cmd": "asr.transcribe", "model_key": V3, "audio": wav,
                                       "language": "en",
                                       "out_json": str(paths.tmp_dir / f"{name}.json")})

        helper = start_holder(paths, hold_s=3.0, gap_s=0.2, times=5)
        holders.append(helper)
        seen["pid"] = helper.pid
        await until(lambda: ls.read_holder_note(lease.directory) is not None, 30, "helper holds")

        futures = [a.submit(rig.tts(f"l{i}", priority=arb.PRODUCTION)) for i in range(8)]
        futures.append(a.submit(GpuRequest(
            id="l8", host="nq", priority=arb.PRODUCTION, switch=arb.SWITCH_NOW,
            command={"cmd": "load", "model_key": V3})))
        futures.append(a.submit(asr("l9")))
        assert len(futures) == 10

        deadline = time.monotonic() + 200
        while not all(f.done() for f in futures):
            assert time.monotonic() < deadline, "the ten lines did not finish"
            if a.lane.state == arb.WAITING_LEASE:
                seen["status"].append(a.lease_status())
                seen["lane"] = a.lane.state
            await asyncio.sleep(0.05)
        for f in futures:
            r = f.result()
            seen["results"][r.request.id] = r
        helper.wait(timeout=30)

        # A waiting line cancels cleanly, and its command never held the lease.
        second = start_holder(paths, hold_s=3.0, gap_s=0.2, times=1)
        holders.append(second)
        seen["pid2"] = second.pid
        await until(lambda: ls.read_holder_note(lease.directory) is not None, 30, "helper 2 holds")
        victim = a.submit(asr("victim"))        # NQ is the resident host: no switch first
        await until(lambda: waiter.exists() and a.lane.state == arb.WAITING_LEASE, 30,
                    "the victim's lease wait")
        seen["during"] = a.lease_status()
        started = time.monotonic()
        assert a.cancel("victim") is True
        seen["victim"] = await asyncio.wait_for(victim, 5)
        await until(lambda: not waiter.exists(), 1.1, "the waiter note deleted")
        seen["cancel_s"] = time.monotonic() - started
        seen["after"] = (a.lane.state, lease.section, rig.pids_of("victim"))
        second.wait(timeout=30)
        seen["next"] = await a.run(asr("after"))

    rig.run(main)

    # While the helper held: the lane waited, and said who held it.
    assert seen["status"], "the lane never showed waiting_lease"
    assert all(named(s["holder"], seen["pid"]) for s in seen["status"]), seen["status"][:2]
    assert all(s["waiting"] and s["waiting"]["host"] for s in seen["status"])
    waiting = [e for e in rig.lease_events if e["state"] in ("waiting", "holder")
               and e["req_id"] != "victim" and e["req_id"] != "after"]
    assert waiting and all(e["holder"] is None or named(e["holder"], seen["pid"])
                           for e in waiting), waiting[:3]
    assert any(named(e["holder"], seen["pid"]) for e in waiting)
    assert {e["req_id"] for e in waiting} >= {"l0"}

    # Every line completed, with its lease_wait_s recorded; the first waited out a hold.
    results: dict[str, GpuResult] = seen["results"]
    assert sorted(results) == sorted(f"l{i}" for i in range(10))
    assert all(r.ok for r in results.values()), {k: r.outcome for k, r in results.items()}
    assert all(isinstance(r.lease_wait_s, float) and r.lease_wait_s >= 0
               for r in results.values())
    assert results["l0"].lease_wait_s >= 1.0, results["l0"].lease_wait_s
    held_in_a_row = [r.lease_wait_s for r in results.values()]
    assert max(held_in_a_row) > 0

    # Never two processes inside a section: the helper's included. VoxPop's own sections lie
    # inside its own lease holds (the helper's are the other app's).
    entries = rig.ledger()
    assert fd.replay_ledger(entries) == []
    other = [e for e in entries if e.host == OTHER]
    assert len([e for e in other if e.kind == "enter"]) >= 5
    spans = [(int(x * 1e9), int(y * 1e9)) for x, y, _, _ in rig.holds]
    inside: dict[int, fd.LedgerEntry] = {}
    for e in entries:
        if e.host == OTHER:
            continue
        if e.kind == "enter":
            inside[e.pid] = e
        else:
            start = inside.pop(e.pid)
            assert any(a <= start.ns and e.ns <= b for a, b in spans), (start, e)
    assert not inside
    assert {e.req_id for e in entries if e.host != OTHER and e.kind == "enter"} >= {
        f"l{i}" for i in range(10)}
    # Hosts never overlapped among themselves either (Tier 1).
    assert rig.sampler.max == 1

    # A waiting line cancels cleanly.
    assert named(seen["during"]["holder"], seen["pid2"]), seen["during"]
    victim = seen["victim"]
    assert (victim.outcome.kind, victim.cancelled_at) == ("cancelled", "lease_wait"), victim
    assert seen["cancel_s"] <= 1.1
    state, section, pids = seen["after"]
    assert state != arb.WAITING_LEASE and section is None and pids == set()
    assert not any(e["req_id"] == "victim" and e["state"] == "acquired"
                   for e in rig.lease_events)
    assert not any(h[2] and rig.pids_of("victim") for h in rig.holds)
    assert seen["next"].ok
    assert not waiter.exists()
