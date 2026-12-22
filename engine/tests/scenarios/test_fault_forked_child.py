"""T0 fault test 7: a host forks a child, then dies (SPEC §9.11 #7 with §10.11.2 #7; §10.9.2).

In-process on fakes (``wiring.build`` over a throwaway root, real ``gpu_worker --fake`` hosts).
One line carries ``{{fault:fork=N}}``: its host forks a child that sleeps, then raises ``cuda``
and exits 2. The child holds no descriptor of the lease file (same device and inode). After the
host exits, a probe finds the lease held through the reap and the settle, in that order; then
the engine releases it and the probe takes it while the child is still alive. The engine never
signals the child.
"""
from __future__ import annotations

import asyncio
import fcntl
import json
import logging
import os
import signal
import time
from pathlib import Path
from typing import Any

import pytest

from voxpop_engine import host_pool as hp
from voxpop_engine import lease, wiring
from voxpop_engine import worker_client as WC

from test_gpu_worker_fake import _real_lease_guard  # noqa: F401  (autouse: the real lease is guarded)

SCALE = 0.1
FORK_S = 90                    # the child outlives the whole test; the test ends it in clean-up
LINE = "It was a bright cold day in April, and the clocks were striking thirteen."
VOICE = {"preset": "default"}


class Bus:
    ui_clients = 0

    def publish(self, event: str, data: dict[str, Any]) -> None:
        pass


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


def children_of(pid: int) -> list[int]:
    """Processes in ``pid``'s session: its children, and theirs, even once it has died and they
    have been re-parented (a host leads its own session, §8.2)."""
    out = []
    for p in Path("/proc").iterdir():
        if p.name.isdigit():
            try:
                stat = (p / "stat").read_text()
            except OSError:
                continue
            if int(stat.rsplit(")", 1)[1].split()[3]) == pid and int(p.name) != pid:
                out.append(int(p.name))
    return out


def alive(pid: int) -> bool:
    try:
        return Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[0] != "Z"
    except OSError:
        return False


def notes(home: Path) -> list[dict[str, Any]]:
    out = [json.loads(p.read_text()) for p in (home / "logs" / "incidents").glob("*/incident.json")]
    return sorted((n for n in out if n["device_incident"] and n["steps"]),
                  key=lambda n: n["detected_at"])


async def until(pred: Any, timeout: float, what: str) -> None:
    end = time.monotonic() + timeout
    while not pred():
        if time.monotonic() > end:
            raise AssertionError(f"timed out waiting for {what}")
        await asyncio.sleep(0.01)


@pytest.fixture
def stack(paths: Any, db: Any, library: Any, monkeypatch: pytest.MonkeyPatch) -> Any:
    for name in ("VOXPOP_FAKE_SEC_PER_SEC", "VOXPOP_FAKE_CRASH_AT", "CUDA_VISIBLE_DEVICES"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("VOXPOP_FAKE_TIME_SCALE", str(SCALE))
    monkeypatch.setattr(WC, "_code_sha256", None)
    real = hp.wire_gpu
    monkeypatch.setattr(hp, "wire_gpu",
                        lambda *a, **k: real(*a, last_user_action=lambda: time.time(), **k))
    w = wiring.build(paths, db, library, Bus(), fake=True, checks={}, pause_reason="restart",
                     scale=SCALE)
    yield w
    w.trail.stop()


def test_a_forked_child_never_holds_the_lease_and_the_engine_releases_it_after_reap_and_settle(
        stack: Any, paths: Any, caplog: pytest.LogCaptureFixture) -> None:
    w = stack
    home = paths.app_home
    lease_dir = w.lease.directory
    lock = os.stat(os.path.join(lease_dir, lease.LOCK_NAME))
    caplog.set_level(logging.DEBUG)
    seen: dict[str, Any] = {"child": None, "host": None, "hosts": set(), "held": [], "child_signalled": False}
    sent: list[tuple[int, int]] = []
    real_kill = os.kill

    def spy_kill(pid: int, sig: int) -> None:
        sent.append((pid, sig))
        real_kill(pid, sig)

    async def go() -> None:
        await w.start()
        try:
            w.live = True
            w.scheduler.resume()
            line = w.flow.perform_line(text=LINE + f" {{{{fault:fork={FORK_S}}}}}", voice=VOICE)[1]
            client = w.stack.pool.client("chatterbox")

            def host_pid() -> int | None:
                if client.pid is not None and seen["host"] is None:
                    seen["host"] = client.pid
                    seen["hosts"].add(client.pid)
                return seen["host"]

            # the host forks its child: find it as soon as it exists
            def child_found() -> bool:
                pid = host_pid()
                if pid is not None and seen["child"] is None:
                    kids = children_of(pid)
                    if kids:
                        seen["child"] = kids[0]
                return seen["child"] is not None

            await until(child_found, 90, "the host's forked child")
            child, host = seen["child"], seen["host"]

            # sample the lease from the moment the host dies until the engine lets it go
            while alive(host):
                await asyncio.sleep(0.005)
            t_dead = time.monotonic()
            samples: list[tuple[float, bool]] = []
            while True:
                held = lease_is_held(lease_dir)
                samples.append((time.monotonic() - t_dead, held))
                if not held or time.monotonic() - t_dead > 60:
                    break
                await asyncio.sleep(0.01)
            seen["samples"] = samples
            seen["child_alive_at_release"] = alive(child)
            # its descriptors once its fork hooks have run: read in the instant after fork(), the
            # child could still show the lease fd its after_in_child hook was about to close (a
            # flaky sample, seen by worker-orphans), so they are read here, the child still alive
            seen["child_fds"] = [os.stat(e) for e in Path(f"/proc/{child}/fd").iterdir()
                                 if _stat_ok(e)] if alive(child) else []
            await until(lambda: notes(home) and notes(home)[0]["outcome"] != "open", 90,
                        "the incident to be recovered")
            seen["hosts"].add(client.pid or 0)
            seen["note"] = notes(home)[0]
            seen["line"] = line
            seen["child_alive_after"] = alive(child)
        finally:
            await w.scheduler.shutdown(timeout=1.0)
            await w.stack.close()
            await w.shutdown()

    orig = os.kill
    os.kill = spy_kill                                    # records every signal this process sends
    try:
        asyncio.run(go())
    finally:
        os.kill = orig
        child = seen["child"]
        if child is not None and alive(child):
            real_kill(child, signal.SIGKILL)              # the test's own child: clean-up (§9.1 rule 6)

    # no descriptor of the child is the lease file
    assert seen["child_fds"], "the child has no descriptors at all?"
    assert not [s for s in seen["child_fds"] if (s.st_dev, s.st_ino) == (lock.st_dev, lock.st_ino)]
    # held after the host died, until the engine released it; then free with the child still alive
    samples = seen["samples"]
    assert samples[0][1] is True and samples[-1][1] is False, samples[-3:]
    assert seen["child_alive_at_release"] is True
    # the engine reaped the host, then the card settled, then the lease went (the note's order)
    names = [s["step"] for s in seen["note"]["steps"]]
    assert names.index("host_reaped") < names.index("settle"), names
    reaped = next(s for s in seen["note"]["steps"] if s["step"] == "host_reaped")["detail"]
    assert reaped["returncode"] == 2 and reaped["signal"] is None
    assert next(s for s in seen["note"]["steps"] if s["step"] == "settle")["detail"]["result"] == "settled"
    # the lease stayed held for a real while (reap and settle), not a blink
    assert samples[-1][0] > 0.0
    # the engine never signalled the child
    assert not [p for p, _ in sent if p == seen["child"]], sent
    assert not any(str(seen["child"]) in r.getMessage() and "signal" in r.getMessage().lower()
                   for r in caplog.records)


def _stat_ok(entry: Path) -> bool:
    try:
        os.stat(entry)
        return True
    except OSError:
        return False
