"""T0 fault test 3: VRAM never settles (SPEC §9.11 #3 with §10.11.2 #3; §10.9.5, §10.9.6).

In-process on fakes: ``wiring.build`` over a throwaway root, real ``gpu_worker --fake`` hosts, and
``device.json`` with ``settle`` false. A line with ``{{fault:cuda}}`` kills its host (exit 2); the
fake VRAM never comes back. After the settle deadline (120 s, scaled) the GPU is wedged: the lane
is ``wedged``, a notice says a WSL restart is needed and what it would also stop, no host was
restarted and no canary ran, and the engine still holds the lease (a probe can't take it). The
NQ worker on the CPU still completes a check queued meanwhile. An engine on the same root with
``settle`` true comes back paused (``wedged_previous_run``).
"""
from __future__ import annotations

import asyncio
import fcntl
import os
import time
from typing import Any

import pytest

from voxpop_engine import fake_device as fd
from voxpop_engine import host_pool as hp
from voxpop_engine import lease, wiring
from voxpop_engine import worker_client as WC

from test_gpu_worker_fake import _real_lease_guard  # noqa: F401  (autouse: the real lease is guarded)

SCALE = 0.1                # the 120 s settle deadline is 12 s (0.05 makes the hosts' own load bound hang)
LINE = "It was a bright cold day in April, and the clocks were striking thirteen."
VOICE = {"preset": "default"}


class Bus:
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


def lease_is_held(directory: Any) -> bool:
    """A probe: its own open file description tries ``LOCK_EX | LOCK_NB`` (never blocks)."""
    fd_ = os.open(os.path.join(directory, lease.LOCK_NAME), os.O_RDWR | os.O_CLOEXEC)
    try:
        try:
            fcntl.flock(fd_, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return True
        fcntl.flock(fd_, fcntl.LOCK_UN)
        return False
    finally:
        os.close(fd_)


@pytest.fixture
def env(paths: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("VOXPOP_FAKE_SEC_PER_SEC", "VOXPOP_FAKE_CRASH_AT", "CUDA_VISIBLE_DEVICES"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("VOXPOP_FAKE_TIME_SCALE", str(SCALE))
    monkeypatch.setattr(WC, "_code_sha256", None)
    real = hp.wire_gpu                     # attended
    monkeypatch.setattr(hp, "wire_gpu",
                        lambda *a, **k: real(*a, last_user_action=lambda: time.time(), **k))
    # The guard reads the dead host's leaked memory as another app's (foreign_mb over the empty
    # baseline), and a settle whose guard says "shared" ends as settled (§10.9.5 step 4). A card
    # that holds exactly what the host held is the case the wedge is for, so the fake baseline
    # is the card as it stands with the fake host's reservation (erratum).
    base = wiring.fake_baseline
    monkeypatch.setattr(wiring, "fake_baseline", lambda clock: {**base(clock), "used_mb": 6000})
    fd.write_device(paths.app_home, settle=False)


def test_a_card_that_never_settles_wedges_the_gpu_and_keeps_the_lease(
        env: None, paths: Any, db: Any, library: Any) -> None:
    bus = Bus()
    w = wiring.build(paths, db, library, bus, fake=True, checks={}, pause_reason="restart",
                     scale=SCALE)
    lease_dir = w.lease.directory

    def perform(text: str) -> dict[str, Any]:
        return w.flow.perform_line(text=text, voice=VOICE)[1]

    def item(i: dict[str, Any]) -> dict[str, Any]:
        row = w.store.get(i["id"])
        assert row is not None
        return row

    def enters() -> list[str]:
        return [e.req_id for e in fd.parse_ledger(fd.ledger_path(paths.app_home).read_text())
                if e.kind == "enter"]

    async def go() -> None:
        await w.start()
        try:
            w.live = True
            w.scheduler.resume()
            # a finished line gives a take, and so a check, for a CPU re-check to be queued later
            ok = perform(LINE)
            await until(lambda: item(ok)["status"] == "done"
                        and w.store.db.read("SELECT COUNT(*) n FROM work_items WHERE kind = 'check'"
                                            " AND status = 'done'")[0]["n"] == 1, 90, "the first line")
            # the host this line used has been switched out or is idle; the card holds nothing
            bad = perform(LINE + " {{fault:cuda}}")
            await until(lambda: w.stack.arbiter.lane.state == "wedged", 90, "the lane to wedge")
            mark = len(enters())

            lane = w.stack.arbiter.lane
            assert lane.state == "wedged"
            assert item(bad)["status"] != "done"
            # the notice says a WSL restart is needed, and what it would also stop
            wedged = [n for n in bus.named("notice") if n["code"] == "gpu_wedged"]
            assert wedged, [n["code"] for n in bus.named("notice")]
            assert "WSL restart" in wedged[-1]["message"]
            assert "every WSL program" in wedged[-1]["message"] or "other WSL" in wedged[-1]["message"] \
                or "also stops" in wedged[-1]["message"]
            # no host restarted, no canary ran
            assert not any(k in ("ready", "busy") for k in
                           (h["state"] for h in w.gpu_status()["hosts"])), w.gpu_status()["hosts"]
            assert not [r for r in enters() if r.startswith("canary.")]
            # the engine still holds the lease: a probe can't take it
            assert lease_is_held(lease_dir)

            # a CPU NQ check queued now completes, with the GPU wedged
            old = w.store.db.read("SELECT * FROM work_items WHERE kind = 'check' AND status = 'done'"
                                  " ORDER BY seq")[0]
            keep = ("project_id", "chapter_id", "segment_id", "take_id", "engine_key", "model_key",
                    "host_key", "text_rev", "attempt", "seed", "params_json", "origin")
            fields = {k: old[k] for k in keep if k in old.keys()}
            chk = w.scheduler.enqueue(kind="check", lane="cpu", reason="recheck",
                                      parent_item_id=old["parent_item_id"], **fields)
            await until(lambda: item(chk)["status"] == "done", 60, "the CPU check")
            assert lane.state == "wedged" and lease_is_held(lease_dir)
            assert len(enters()) == mark                        # still nothing on the GPU
            assert item(bad)["status"] != "done"
        finally:
            await w.scheduler.shutdown(timeout=1.0)
            await w.stack.close()
            await w.shutdown()

    try:
        asyncio.run(go())
    finally:
        w.trail.stop()


def test_an_engine_restarted_on_the_same_root_with_a_settled_card_comes_back_paused(
        env: None, paths: Any, db: Any, library: Any) -> None:
    test_a_card_that_never_settles_wedges_the_gpu_and_keeps_the_lease(env, paths, db, library)
    fd.write_device(paths.app_home, settle=True)
    bus = Bus()
    w = wiring.build(paths, db, library, bus, fake=True, checks={}, pause_reason="restart",
                     scale=SCALE)

    async def go() -> None:
        await w.start()
        try:
            lane = w.stack.arbiter.lane
            assert lane.state == "paused" and lane.pause_reason == "wedged_previous_run"
        finally:
            await w.scheduler.shutdown(timeout=1.0)
            await w.stack.close()
            await w.shutdown()

    try:
        asyncio.run(go())
    finally:
        w.trail.stop()
