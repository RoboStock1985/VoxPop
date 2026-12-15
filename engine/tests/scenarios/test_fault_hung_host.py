"""T0 fault test 5: a hung host is never killed (SPEC §9.11 #5 with §10.11.2 #5; §10.4.2).

In-process on fakes: ``wiring.build`` over a throwaway root and real ``gpu_worker --fake`` hosts.
Line H carries ``{{fault:hang}}``: its host takes the lease and stops answering. After
``max_hold_s`` the client raises ``hung``, the host is marked hung and the GPU lane is ``hung``
with a ``host_hung`` notice. The host got SIGUSR1 and no other signal, its stacks are in its
stderr evidence, it is still alive and not a zombie, and the lease is still held. A CPU NQ check
for an earlier take completes meanwhile, and "Keep waiting" changes nothing. The variant
``{{fault:hang=2}}``, under "Keep waiting": the host comes back by itself and its late ``done``
becomes the take through ``on_late``. The test ends the hung fake itself (§9.1 rule 6).
"""
from __future__ import annotations

import asyncio
import fcntl
import os
import signal
import time
from typing import Any

import pytest

from voxpop_engine import fake_device as fd
from voxpop_engine import host_pool as hp
from voxpop_engine import lease, wiring
from voxpop_engine import worker_client as WC

from test_gpu_worker_fake import _real_lease_guard  # noqa: F401  (autouse: the real lease is guarded)
from test_host_pool import SignalSpy

LINE = "It was a bright cold day in April, and the clocks were striking thirteen."
VOICE = {"preset": "default"}
HOST = "chatterbox"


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


def proc_state(pid: int) -> str | None:
    try:
        with open(f"/proc/{pid}/stat", encoding="utf-8") as f:
            return f.read().rsplit(")", 1)[1].split()[0]
    except (FileNotFoundError, ProcessLookupError):
        return None


def setup_env(paths: Any, monkeypatch: pytest.MonkeyPatch, scale: float) -> None:
    for name in ("VOXPOP_FAKE_SEC_PER_SEC", "VOXPOP_FAKE_CRASH_AT", "CUDA_VISIBLE_DEVICES"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("VOXPOP_FAKE_TIME_SCALE", str(scale))
    monkeypatch.setattr(WC, "_code_sha256", None)
    real = hp.wire_gpu                     # attended
    monkeypatch.setattr(hp, "wire_gpu",
                        lambda *a, **k: real(*a, last_user_action=lambda: time.time(), **k))
    fd.write_device(paths.app_home)


def run_scenario(paths: Any, db: Any, library: Any, scale: float, fault: str, body: Any) -> None:
    bus = Bus()
    w = wiring.build(paths, db, library, bus, fake=True, checks={}, pause_reason="restart",
                     scale=scale)

    async def go() -> None:
        await w.start()
        pid = None
        try:
            w.live = True
            w.scheduler.resume()
            ok = w.flow.perform_line(text=LINE, voice=VOICE)[1]
            await until(lambda: (w.store.get(ok["id"]) or {}).get("status") == "done"
                        and w.store.db.read("SELECT COUNT(*) n FROM work_items WHERE kind = 'check'"
                                            " AND status = 'done'")[0]["n"] == 1, 90, "the first line")
            hung_line = w.flow.perform_line(text=LINE + " " + fault, voice=VOICE)[1]
            pid = await body(w, bus, hung_line)
        finally:
            hung = w.stack.pool.hung(HOST)                         # the test ends the hung fake
            pid = pid or (hung.pid if hung is not None else None)
            if pid is not None and proc_state(pid) is not None:
                os.kill(pid, signal.SIGKILL)
            await w.scheduler.shutdown(timeout=1.0)
            await w.stack.close()
            await w.shutdown()

    try:
        asyncio.run(go())
    finally:
        w.trail.stop()


def queue_check(w: Any) -> dict[str, Any]:
    old = w.store.db.read("SELECT * FROM work_items WHERE kind = 'check' AND status = 'done'"
                          " ORDER BY seq")[0]
    keep = ("project_id", "chapter_id", "segment_id", "take_id", "engine_key", "model_key",
            "host_key", "text_rev", "attempt", "seed", "params_json", "origin")
    fields = {k: old[k] for k in keep if k in old.keys()}
    return w.scheduler.enqueue(kind="check", lane="cpu", reason="recheck",
                               parent_item_id=old["parent_item_id"], **fields)


def test_a_hung_host_gets_only_sigusr1_keeps_the_lease_and_is_never_killed(
        paths: Any, db: Any, library: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    setup_env(paths, monkeypatch, 0.1)
    spy = SignalSpy(monkeypatch)
    seen: dict[str, Any] = {}

    async def body(w: Any, bus: Bus, h: dict[str, Any]) -> int:
        pool = w.stack.pool
        arbiter = w.stack.arbiter                  # its ``lane`` is replaced on each change
        lease_dir = w.lease.directory
        await until(lambda: arbiter.lane.state == "hung" and pool.hung(HOST) is not None, 60,
                    "the hang")
        pid = pool.hung(HOST).pid
        assert pid is not None
        assert pool.host_state(HOST) == hp.HUNG
        # the GPU lane is paused for the hang, with a notice naming the host
        notices = [n for n in bus.named("notice") if n["code"] == "host_hung"]
        assert notices and (notices[-1]["alert_key"] or "").startswith("host_hung:chatterbox:")
        assert notices[-1]["level"] == "error" and "hasn't answered" in notices[-1]["message"]
        # the lease is held while the host is hung
        assert lease_is_held(lease_dir)
        # a CPU NQ check for the earlier take completes meanwhile
        chk = queue_check(w)
        await until(lambda: (w.store.get(chk["id"]) or {}).get("status") == "done", 60, "the CPU check")
        # the stacks SIGUSR1 asked for arrive in the host's stderr (the hung evidence)
        await until(lambda: any("most recent call first" in line for line in
                                pool.hung_evidence(HOST)["stderr"]), 20, "the stacks")
        evidence = pool.hung_evidence(HOST)
        assert evidence["threads"]
        # "Keep waiting" changes nothing
        pool.keep_waiting(HOST)
        await asyncio.sleep(1.0)
        # alive, not a zombie, still hung, the lease still held, the line still not done
        assert hp.process_alive(pid) and proc_state(pid) not in (None, "Z")
        assert pool.hung(HOST) is not None and arbiter.lane.state == "hung" and lease_is_held(lease_dir)
        assert (w.store.get(h["id"]) or {})["status"] != "done"
        # nothing but SIGUSR1 was ever sent to it, and its log shows no handled signal but that
        assert spy.to(pid) and set(spy.to(pid)) == {"SIGUSR1"}, spy.to(pid)
        text = "\n".join(evidence["stderr"])
        assert "SIGTERM" not in text and "SIGKILL" not in text
        seen["ok"] = True
        return pid

    run_scenario(paths, db, library, 0.1, "{{fault:hang}}", body)
    assert seen["ok"]


def test_a_hung_host_that_comes_back_under_keep_waiting_has_its_late_answer_become_the_take(
        paths: Any, db: Any, library: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    scale = 0.05                           # the 30 s floor is 1.5 s: shorter than hang=2
    setup_env(paths, monkeypatch, scale)
    spy = SignalSpy(monkeypatch)
    seen: dict[str, Any] = {}

    async def body(w: Any, bus: Bus, h: dict[str, Any]) -> int:
        pool = w.stack.pool
        arbiter = w.stack.arbiter                  # its ``lane`` is replaced on each change
        await until(lambda: pool.hung(HOST) is not None and pool.hung(HOST).cmd == "tts.generate",
                    60, "the hang")
        pid = pool.hung(HOST).pid
        assert lease_is_held(w.lease.directory)
        pool.keep_waiting(HOST)                                  # the owner's choice
        await until(lambda: (w.store.get(h["id"]) or {}).get("status") == "done", 60,
                    "the late answer to become the take")
        row = w.store.get(h["id"])
        takes = w.store.db.read("SELECT COUNT(*) n FROM takes WHERE segment_id = ?",
                                (row["segment_id"],))[0]["n"]
        assert takes == 1          # the late answer is the take
        await until(lambda: pool.hung(HOST) is None and arbiter.lane.state != "hung", 20, "the hang to clear")
        assert hp.process_alive(pid) and proc_state(pid) not in (None, "Z")
        assert set(spy.to(pid)) == {"SIGUSR1"}, spy.to(pid)
        seen["ok"] = True
        return pid

    run_scenario(paths, db, library, scale, "{{fault:hang=2}}", body)
    assert seen["ok"]
