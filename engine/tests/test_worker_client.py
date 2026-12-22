"""The engine-side worker client against fake hosts (SPEC §8.13, §8.11.2, §8.12.2, §8.2, §3.2).

§9.7.1's inventory for this file: FIFO matching; bypass commands; the clocks and bounds of
§8.11.2; late answers; every client code of §8.12.2. Also the spawn of §8.2 (argv, an environment
built from nothing, a new session, the lease fd), the stderr tail, the respawn after an exit,
sends that never block, PDEATHSIG through a client in a dying engine, and that the client has no
kill path.

Real hosts (``gpu_worker --fake``, ``nq_worker --fake``) run on a temporary lease directory. A
small stand-in host (``STANDIN``) plays the hosts no fake host can be: a wrong protocol, a host
that never answers a ping or a shutdown, one that never sends ``ready``. The test plays the
engine around the client. Only a host this test started is ever signalled by the test, in
cleanup; the client itself sends nothing but SIGTERM and SIGUSR1.
"""
from __future__ import annotations

import asyncio
import dataclasses
import fcntl
import inspect
import io
import json
import os
import signal
import subprocess
import sys
import time
import tokenize
from collections.abc import Awaitable, Callable, Iterator
from pathlib import Path
from typing import Any

import numpy as np
import pytest
import soundfile as sf

from voxpop_engine import hostenv, registry
from voxpop_engine import nq_worker as NQ
from voxpop_engine import protocol as P
from voxpop_engine import worker_client as WC
from voxpop_engine.config import ENGINE_DIR, Paths
from voxpop_engine.lease import LeaseClient

from test_gpu_worker_fake import _real_lease_guard  # noqa: F401  (autouse: the real lease is guarded)
from test_gpu_worker_faults import SubReaper, reaped_exit_code

EN = "chatterbox-en"
V3 = "faster-whisper-large-v3"
TEXT = "It was a bright cold day in April, and the clocks were striking thirteen."
SHORT = "Hi."
SLOW = "1.0"            # VOXPOP_FAKE_SEC_PER_SEC: wall time = audio time (about 4.5 s for TEXT)
NB = fcntl.LOCK_EX | fcntl.LOCK_NB


# ---------------------------------------------------------------------------
# The stand-in host
# ---------------------------------------------------------------------------

STANDIN = r'''
import faulthandler, json, os, signal, sys, time
cfg = json.loads(sys.argv[1])
faulthandler.register(signal.SIGUSR1, all_threads=True)
def log(text):
    sys.stderr.write(text + "\n"); sys.stderr.flush()
def emit(obj):
    sys.stdout.write(json.dumps(obj) + "\n"); sys.stdout.flush()
if cfg.get("ignore_sigterm"):
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
else:
    def drain(signum, frame):
        log("standin: SIGTERM; draining"); os._exit(4)
    signal.signal(signal.SIGTERM, drain)
for line in cfg.get("stderr", []):
    log(line)
for event in cfg.get("before", []):
    emit(event)
if cfg.get("ready", True):
    from voxpop_engine import protocol as P, registry
    host, fake = cfg["host"], cfg.get("fake", True)
    ready = {"ev": "ready", "protocol": 1, "host": host, "env": "control", "pid": os.getpid(),
             "fake": fake, "app_version": "0.0.1", "code_sha256": P.code_sha256(),
             "registry_sha256": registry.registry_sha256(host, fake=fake),
             "env_lock_sha256": None, "python": "3.12", "torch": None, "torch_imported": False,
             "cuda_available": None, "cuda_initialized": False, "device": cfg["device"],
             "cuda_visible_devices": os.environ.get("CUDA_VISIBLE_DEVICES"),
             "lease": "VOXPOP_LEASE_FD" in os.environ, "oom_score_adj": 0,
             "tasks": ["asr" if host == "nq" else "tts"], "limits": P.default_limits(True),
             "models": registry.registry_entries(host, fake=fake)}
    ready.update(cfg.get("set", {}))
    for name in cfg.get("drop", []):
        ready.pop(name, None)
    emit(ready)
    log("standin: ready sent")
if cfg.get("exit") is not None:
    os._exit(cfg["exit"])
if cfg.get("deaf"):
    time.sleep(600)
for raw in sys.stdin.buffer:
    msg = json.loads(raw)
    if msg["cmd"] == "ping" and not cfg.get("ignore_ping"):
        emit({"ev": "done", "req_id": msg["req_id"], "cmd": "ping", "state": "idle",
              "running": None, "loaded": [], "vram_reserved_mb": 0, "rss_mb": 1.0,
              "lease_held": False})
    elif msg["cmd"] == "shutdown" and not cfg.get("ignore_shutdown"):
        emit({"ev": "done", "req_id": msg["req_id"], "cmd": "shutdown", "unloaded": []})
        os._exit(0)
log("standin: stdin closed")
os._exit(4)
'''


def standin(**cfg: Any) -> Callable[[str, int | None], list[str]]:
    """An ``_argv`` for a client that runs the stand-in host instead of the real module."""
    def argv(python: str, lease_fd: int | None) -> list[str]:
        return [sys.executable, "-c", STANDIN, json.dumps(cfg)]
    return argv


# ---------------------------------------------------------------------------
# The test's engine
# ---------------------------------------------------------------------------

class Lab:
    """Makes clients, collects their log lines, and always ends their hosts."""

    def __init__(self, paths: Paths, engine_fd: int) -> None:
        self.paths = paths
        self.engine_fd = engine_fd
        self.lines: list[str] = []
        self.clients: list[WC.WorkerClient] = []

    def client(self, host: str = "chatterbox", device: str = "cuda", *, fake: bool = True,
               paths: Paths | None = None, lease: Any = "engine",
               argv: Callable[[str, int | None], list[str]] | None = None) -> WC.WorkerClient:
        if lease == "engine":
            lease = WC.LeaseFd(self.engine_fd) if device == "cuda" else None
        client = WC.WorkerClient(paths or self.paths, host=host, fake=fake, device=device,  # type: ignore[arg-type]
                                 log=self.lines.append, lease=lease)
        if argv is not None:
            client._argv = argv  # type: ignore[method-assign]
        self.clients.append(client)
        return client

    def log(self, *fragments: str) -> list[str]:
        return [line for line in self.lines if all(f in line for f in fragments)]

    async def close(self) -> None:
        for client in self.clients:
            pid = client.pid
            if pid is None:
                continue
            if client.state != "hung":
                try:
                    await asyncio.wait_for(client.stop(), 30)
                except Exception:
                    pass
            if client.pid is None:
                continue
            client.request_drain()
            if await until(lambda: client.pid is None, 10, raise_=False):
                continue
            try:
                os.kill(pid, signal.SIGKILL)        # only a host this test started
            except ProcessLookupError:
                pass
            await until(lambda: client.pid is None, 10, raise_=False)


async def until(predicate: Callable[[], Any], timeout: float, what: str = "",
                *, raise_: bool = True) -> bool:
    deadline = time.monotonic() + timeout
    while not predicate():
        if time.monotonic() > deadline:
            if raise_:
                raise AssertionError(f"timed out waiting for {what}")
            return False
        await asyncio.sleep(0.02)
    return True


def run(lab: Lab, main: Callable[[], Awaitable[Any]], timeout: float = 120) -> Any:
    async def go() -> Any:
        try:
            return await asyncio.wait_for(main(), timeout)
        finally:
            await lab.close()
    return asyncio.run(go())


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Hosts get the default fake pace and scale unless a test sets them; the engine's
    ``code_sha256`` is taken afresh in each test (other work may edit worker code meanwhile)."""
    for name in ("VOXPOP_FAKE_TIME_SCALE", "VOXPOP_FAKE_SEC_PER_SEC", "VOXPOP_FAKE_CRASH_AT",
                 "CUDA_VISIBLE_DEVICES"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(WC, "_code_sha256", None)


@pytest.fixture
def engine_fd(paths: Paths) -> Iterator[int]:
    """The engine's OFD of the test lease file for one host (§10.3.2)."""
    client = LeaseClient(paths.lease_dir, fake=True)
    client.run_checks()
    fd = client.open_ofd()
    yield fd
    os.close(fd)


@pytest.fixture
def other_fd(paths: Paths, engine_fd: int) -> Iterator[int]:
    """Another OFD of the same lock file: another app's hold."""
    client = LeaseClient(paths.lease_dir, fake=True)
    client.run_checks()
    fd = client.open_ofd()
    yield fd
    os.close(fd)


@pytest.fixture
def lab(paths: Paths, engine_fd: int) -> Lab:
    return Lab(paths, engine_fd)


def scale(monkeypatch: pytest.MonkeyPatch, value: float) -> None:
    """VOXPOP_FAKE_TIME_SCALE for clients made and hosts started from now on (§9.6.5)."""
    monkeypatch.setenv("VOXPOP_FAKE_TIME_SCALE", str(value))


def gen(paths: Paths, name: str, *, text: str = TEXT, **extra: Any) -> dict[str, Any]:
    return {"model_key": EN, "voice_key": None, "text": text, "language": "en-GB",
            "seed": 1234567, "params": {}, "out_wav": str(paths.tmp_dir / f"{name}.wav"), **extra}


def environ_of(pid: int) -> dict[str, str]:
    raw = Path(f"/proc/{pid}/environ").read_bytes().decode("utf-8", "replace")
    return dict(item.split("=", 1) for item in raw.split("\0") if "=" in item)


def cmdline_of(pid: int) -> list[str]:
    return Path(f"/proc/{pid}/cmdline").read_bytes().decode().split("\0")[:-1]


def alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


def acquired(events: list[dict[str, Any]]) -> bool:
    return any(e["state"] == "acquired" for e in events)


def engine_release(lab: Lab) -> None:
    """The engine's release after a terminal event (§10.3.6): a host's section ``LOCK_EX``
    went through the OFD it shares with the engine, and a host never unlocks."""
    fcntl.flock(lab.engine_fd, fcntl.LOCK_UN)


# ---------------------------------------------------------------------------
# Spawn (§8.2, §3.2)
# ---------------------------------------------------------------------------

def test_a_tts_host_is_spawned_as_section_8_2_says(lab: Lab, paths: Paths, engine_fd: int,
                                                   monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NOT_FOR_HOSTS", "1")
    monkeypatch.setenv("VOXPOP_PASSED_ON", "1")

    async def main() -> None:
        client = lab.client()
        assert (client.state, client.pid, client.ready_info) == ("stopped", None, None)
        ready = await client.start()
        pid = client.pid
        assert pid is not None and ready is client.ready_info and client.state == "idle"
        assert (ready["host"], ready["device"], ready["fake"], ready["lease"], ready["pid"]) == \
            ("chatterbox", "cuda", True, True, pid)
        assert await client.start() is ready                        # no second process
        assert cmdline_of(pid) == [sys.executable, "-s", "-m", "voxpop_engine.gpu_worker",
                                   "--host", "chatterbox", "--home", str(paths.app_home),
                                   "--fake", "--lease-fd", str(engine_fd)]
        env = environ_of(pid)
        assert env["VOXPOP_PARENT_PID"] == str(os.getpid())
        assert env["VOXPOP_LEASE_FD"] == str(engine_fd)
        assert env["VOXPOP_MODELS"] == str(paths.models_dir)
        assert env["TMPDIR"] == str(paths.tmp_dir)
        assert env["PYTHONNOUSERSITE"] == env["HF_HUB_OFFLINE"] == "1"
        assert env["VOXPOP_PASSED_ON"] == "1"                       # §5's allowlist: VOXPOP_*
        assert "NOT_FOR_HOSTS" not in env and "CUDA_VISIBLE_DEVICES" not in env
        assert os.getsid(pid) == pid                                # a new session
        assert os.readlink(f"/proc/{pid}/cwd") == str(ENGINE_DIR)
        assert os.readlink(f"/proc/{pid}/fd/{engine_fd}").endswith("/nvidia0.lock")
        assert await client.stop() == P.EXIT_OK
        assert (client.state, client.pid, client.returncode) == ("stopped", None, 0)
        assert not alive(pid)
        assert lab.log("stopped (exit 0 (EXIT_OK))")
        assert lab.log(f"[chatterbox {pid}]")                        # its stderr, prefixed

    run(lab, main)


@pytest.mark.parametrize("device", ["cpu", "cuda"])
def test_the_nq_worker_in_each_placement(device: str, lab: Lab, paths: Paths,
                                         engine_fd: int) -> None:
    async def main() -> None:
        client = lab.client("nq", device)
        ready = await client.start()
        pid = client.pid
        assert pid is not None
        argv, env = cmdline_of(pid), environ_of(pid)
        assert argv[:4] == [sys.executable, "-s", "-m", "voxpop_engine.nq_worker"]
        assert argv[argv.index("--device") + 1] == device and "--host" not in argv
        if device == "cpu":
            assert (ready["device"], ready["lease"], ready["cuda_visible_devices"],
                    ready["oom_score_adj"]) == ("cpu", False, "", WC.CPU_NQ_OOM_SCORE_ADJ)
            assert "--lease-fd" not in argv
            assert argv[argv.index("--oom-score-adj") + 1] == "500"
            assert env["CUDA_VISIBLE_DEVICES"] == "" and "VOXPOP_LEASE_FD" not in env
        else:
            assert (ready["device"], ready["lease"], ready["oom_score_adj"]) == ("cuda", True, 0)
            assert argv[argv.index("--lease-fd") + 1] == str(engine_fd)
            assert "--oom-score-adj" not in argv and "CUDA_VISIBLE_DEVICES" not in env
        assert await client.stop() == P.EXIT_OK

    run(lab, main)


def test_refusals_that_need_no_process(lab: Lab, paths: Paths) -> None:
    with pytest.raises(ValueError, match="GPU host"):
        lab.client("chatterbox", "cpu", lease=None)
    with pytest.raises(ValueError, match="lease handle"):
        lab.client("chatterbox", "cuda", lease=None)
    with pytest.raises(ValueError, match="never gets a lease"):
        lab.client("nq", "cpu", lease=WC.LeaseFd(lab.engine_fd))
    with pytest.raises(ValueError, match="unknown host"):
        lab.client("zonos9")
    real = lab.client(fake=False)

    async def main() -> None:
        client = lab.client()
        assert await client.ping() is None                       # never starts a host
        assert await client.stop() is None
        assert await client.cancel("c:1") is False
        with pytest.raises(TypeError, match="bogus"):
            await client.load(EN, bogus=1)
        with pytest.raises(WC.WorkerError) as bad:
            await client.load(EN, req_id="Not An Id")
        assert bad.value.code == "bad_request"
        with pytest.raises(ValueError):
            await client.load(EN, lease_wait_s=-1)
        with pytest.raises(ValueError):
            await client.request({"cmd": "ping"})
        with pytest.raises(WC.WorkerError) as fault:
            await real.load(EN, fault=[{"name": "oom", "at": "load"}])
        assert fault.value.code == "bad_request"
        assert (client.state, client.pid, real.pid) == ("stopped", None, None)

    run(lab, main)


# ---------------------------------------------------------------------------
# The FIFO and the bypass commands (§8.13)
# ---------------------------------------------------------------------------

def test_commands_take_turns_and_each_answer_matches_its_command(lab: Lab, paths: Paths) -> None:
    ref = paths.app_home / "ref.wav"
    sf.write(ref, (np.random.default_rng(7).standard_normal(24000) * 0.1).astype("float32"), 24000)
    voice = "v_0000000000000001:9c1e44aa07b3d2f1"

    async def main() -> None:
        client = lab.client()
        await client.start()
        took: list[tuple[str, float]] = []
        ended: dict[str, float] = {}

        def on_lease(event: dict[str, Any]) -> None:
            if event["state"] == "acquired":
                took.append((event["req_id"], time.monotonic()))

        async def timed(name: str, call: Awaitable[dict[str, Any]]) -> dict[str, Any]:
            result = await call
            ended[name] = time.monotonic()
            return result

        results = await asyncio.gather(
            timed("t:load", client.load(EN, on_lease=on_lease, req_id="t:load")),
            timed("t:prep", client.prepare_voice(
                {"req_id": "t:prep", "model_key": EN, "voice_key": voice,
                 "ref_audio": [str(ref)]}, on_lease=on_lease)),
            timed("t:a", client.generate(gen(paths, "a", voice_key=voice, req_id="t:a"),
                                         on_lease=on_lease)),
            timed("t:b", client.generate(gen(paths, "b"), on_lease=on_lease, req_id="t:b")),
            timed("t:unload", client.request({"cmd": "unload", "model_keys": [EN]},
                                             on_lease=on_lease, req_id="t:unload")))
        order = ["t:load", "t:prep", "t:a", "t:b", "t:unload"]
        assert [r["req_id"] for r in results] == order
        assert [r["cmd"] for r in results] == ["load", "voice.prepare", "tts.generate",
                                                "tts.generate", "unload"]
        assert results[1]["voice_key"] == voice and results[1]["cached"] is False
        assert results[2]["out_wav"] == str(paths.tmp_dir / "a.wav")
        assert results[3]["out_wav"] == str(paths.tmp_dir / "b.wav")
        assert results[4]["unloaded"] == [EN] and client.loaded == {}
        assert [req for req, _ in took] == order                    # one at a time, in order
        for (_, start), before in zip(took[1:], order):
            assert start >= ended[before]
        with pytest.raises(WC.WorkerError) as reused:
            await client.load(EN, req_id="t:load")
        assert reused.value.code == "bad_request" and "already used" in reused.value.message
        loaded = await client.load(EN)
        assert loaded["req_id"].startswith(WC.CLIENT_REQ_PREFIX)
        assert client.loaded == {EN: {"vram_mb": 6000.0, "voices_cached": 0}}

    run(lab, main)


def test_ping_and_cancel_bypass_a_running_generation(lab: Lab, paths: Paths,
                                                     monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("VOXPOP_FAKE_SEC_PER_SEC", SLOW)

    async def main() -> None:
        client = lab.client()
        await client.load(EN)                                      # starts the host itself
        leases: list[dict[str, Any]] = []
        progress: list[dict[str, Any]] = []
        task = asyncio.create_task(client.generate(gen(paths, "a", req_id="t:a"),
                                                   on_lease=leases.append,
                                                   on_progress=progress.append))
        await until(lambda: acquired(leases) and progress, 20, "the section")
        assert client.state == "busy"
        t0 = time.monotonic()
        pong = await client.ping()
        assert time.monotonic() - t0 < 1.0
        assert pong is not None and pong["state"] == "in_section"
        assert pong["running"]["req_id"] == "t:a"
        t0 = time.monotonic()
        assert await client.cancel("t:a") is True
        assert time.monotonic() - t0 < 0.5
        with pytest.raises(WC.Cancelled) as info:
            await task
        assert (info.value.req_id, info.value.at) == ("t:a", "section")
        assert not (paths.tmp_dir / "a.wav").exists()
        assert all(e["req_id"] == "t:a" and 0 <= e["frac"] <= 1 for e in progress)
        assert (await client.ping() or {}).get("state") == "idle"
        assert client.state == "idle"

    run(lab, main)


def test_a_command_still_in_the_client_is_withdrawn_by_cancel(
        lab: Lab, paths: Paths, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("VOXPOP_FAKE_SEC_PER_SEC", SLOW)

    async def main() -> None:
        client = lab.client()
        await client.load(EN)
        leases: list[dict[str, Any]] = []
        first = asyncio.create_task(client.generate(gen(paths, "a", req_id="t:a"),
                                                    on_lease=leases.append))
        await until(lambda: acquired(leases), 20, "the first section")
        second = asyncio.create_task(client.generate(gen(paths, "b", req_id="t:b")))
        await asyncio.sleep(0.1)
        t0 = time.monotonic()
        assert await client.cancel("t:b") is True
        with pytest.raises(WC.Cancelled) as info:
            await second
        assert (info.value.req_id, info.value.at) == ("t:b", "queued")
        assert time.monotonic() - t0 < 1.0 and not first.done()
        assert (await first)["req_id"] == "t:a"
        assert (await client.ping() or {}).get("state") == "idle"   # the host never had t:b
        assert not (paths.tmp_dir / "b.wav").exists()
        assert lab.log("tts.generate t:b cancelled before it was sent")
        assert await client.cancel("t:a") is False                  # finished
        assert await client.cancel("t:nothing") is False

    run(lab, main)


def test_an_abandoned_command_stays_in_line_and_later_answers_still_match(
        lab: Lab, paths: Paths, monkeypatch: pytest.MonkeyPatch) -> None:
    """Lesson G6: the caller gives up; the client cancels the work, keeps the command in its
    FIFO, and its late ``cancelled`` goes to ``on_late`` while the next command gets its own."""
    monkeypatch.setenv("VOXPOP_FAKE_SEC_PER_SEC", SLOW)

    async def main() -> None:
        client = lab.client()
        await client.load(EN)
        leases: list[dict[str, Any]] = []
        late: list[dict[str, Any]] = []
        task = asyncio.create_task(client.generate(gen(paths, "slow", req_id="t:slow"),
                                                   on_lease=leases.append, on_late=late.append))
        await until(lambda: acquired(leases), 20, "the section")
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        nxt = await client.generate(gen(paths, "next", text=SHORT, req_id="t:next"))
        assert (nxt["ev"], nxt["req_id"], nxt["cmd"]) == ("done", "t:next", "tts.generate")
        assert [(e["ev"], e["req_id"], e["at"]) for e in late] == [("cancelled", "t:slow",
                                                                    "section")]
        assert not (paths.tmp_dir / "slow.wav").exists()
        assert lab.log("late answer to tts.generate t:slow: cancelled")

    run(lab, main)


# ---------------------------------------------------------------------------
# The clocks and bounds of §8.11.2, and late answers
# ---------------------------------------------------------------------------

def test_a_section_past_max_hold_s_is_hung_and_its_late_answer_goes_to_on_late(
        lab: Lab, paths: Paths, monkeypatch: pytest.MonkeyPatch) -> None:
    async def main() -> None:
        client = lab.client()                       # its own bounds unscaled: start_s 15 s
        scale(monkeypatch, 0.2)                     # the host's limits: max_hold_s about 2 s
        await client.load(EN)
        pid = client.pid
        assert pid is not None
        leases: list[dict[str, Any]] = []
        late: list[dict[str, Any]] = []
        took: list[float] = []

        def on_lease(event: dict[str, Any]) -> None:
            leases.append(event)
            if event["state"] == "acquired":
                took.append(time.monotonic())

        with pytest.raises(WC.WorkerError) as info:
            await client.generate(gen(paths, "h", text=SHORT, req_id="t:h"),
                                  fault=[{"name": "hang", "value": 4.0}],
                                  on_lease=on_lease, on_late=late.append)
        overrun = time.monotonic() - took[0]
        hold = next(e for e in leases if e["state"] == "acquired")["max_hold_s"]
        assert hold == pytest.approx((10 + 0.05 * len(SHORT)) * 0.2)
        err = info.value
        assert (err.code, err.fatal, err.req_id) == ("hung", False, "t:h")
        assert (err.details["phase"], err.details["in_section"]) == ("section", True)
        assert err.details["bound_s"] == round(hold, 3)
        assert hold - 0.1 <= overrun <= hold + 2.0
        assert client.state == "hung" and alive(pid)
        assert lab.log("sent SIGUSR1 for its stacks")
        await until(lambda: lab.log("most recent call first"), 10, "the stack dump")
        with pytest.raises(WC.WorkerError) as refused:          # nothing more is sent
            await client.generate(gen(paths, "x", text=SHORT, req_id="t:x"))
        assert (refused.value.code, refused.value.details["refused"]) == ("hung", True)
        assert refused.value.req_id == "t:x" and "t:x was not sent" in refused.value.message
        with pytest.raises(WC.WorkerError):
            await client.stop()
        assert (await client.ping() or {}).get("state") == "in_section"   # the reader answers
        await until(lambda: late, 15, "the late answer")
        assert [(e["ev"], e["req_id"]) for e in late] == [("done", "t:h")]
        assert client.state == "idle" and client.pid == pid
        assert lab.log("answered by itself; no longer hung")
        assert not lab.log("SIGTERM") and not lab.log("drain")
        assert (await client.generate(gen(paths, "ok", text=SHORT)))["ev"] == "done"

    run(lab, main)


def test_a_hung_command_whose_host_dies_hears_of_it_through_on_late(lab: Lab,
                                                                    paths: Paths) -> None:
    """The caller's ``max_hold_s`` caps the section (§10's cap); when the hung host is then
    stopped (the owner's Stop, played by the test), ``on_late`` gets ``exited``."""
    async def main() -> None:
        client = lab.client()
        await client.load(EN)
        pid = client.pid
        assert pid is not None
        late: list[dict[str, Any]] = []
        with pytest.raises(WC.WorkerError) as info:
            await client.generate(gen(paths, "h", text=SHORT, req_id="t:h"),
                                  fault=[{"name": "hang"}], max_hold_s=1.0, on_late=late.append)
        assert (info.value.code, info.value.details["bound_s"]) == ("hung", 1.0)
        assert await client.wait_exit(0.2) is None              # still there: nothing was sent
        os.kill(pid, signal.SIGKILL)                # a host this test started
        assert await client.wait_exit(10) == -signal.SIGKILL
        assert [(e["ev"], e["req_id"], e["signal"], e["in_section"]) for e in late] == \
            [("exited", "t:h", "SIGKILL", True)]
        assert client.state == "stopped" and await client.wait_exit() == -signal.SIGKILL

    run(lab, main)


def test_a_wait_for_the_lease_has_no_client_clock(lab: Lab, paths: Paths, other_fd: int,
                                                  monkeypatch: pytest.MonkeyPatch) -> None:
    async def main() -> None:
        client = lab.client()
        scale(monkeypatch, 0.2)                     # the command's bound: about 2 s
        await client.load(EN)
        engine_release(lab)
        fcntl.flock(other_fd, NB)                   # another app holds the lease
        leases: list[dict[str, Any]] = []
        task = asyncio.create_task(client.generate(gen(paths, "w", text=SHORT, req_id="t:w"),
                                                   on_lease=leases.append))
        await until(lambda: leases, 10, "the wait")
        assert leases[0]["state"] == "waiting"
        await asyncio.sleep(3.0)                    # longer than the command's bound
        assert not task.done() and client.state == "busy"
        fcntl.flock(other_fd, fcntl.LOCK_UN)
        done = await asyncio.wait_for(task, 20)
        assert (done["ev"], done["req_id"]) == ("done", "t:w")
        assert acquired(leases) and not lab.log("hung")
        assert lab.log("t:w is waiting for the lease")

    run(lab, main)


def test_lease_wait_s_ends_with_lease_timeout(lab: Lab, paths: Paths, other_fd: int) -> None:
    async def main() -> None:
        client = lab.client()
        await client.load(EN)
        engine_release(lab)
        fcntl.flock(other_fd, NB)
        try:
            with pytest.raises(WC.WorkerError) as info:
                await client.generate(gen(paths, "t", text=SHORT), lease_wait_s=0.3)
        finally:
            fcntl.flock(other_fd, fcntl.LOCK_UN)
        assert (info.value.code, info.value.fatal) == ("lease_timeout", False)
        assert client.state == "idle"

    run(lab, main)


def nq_take(paths: Paths, name: str = "take") -> Path:
    path = paths.app_home / "takes" / f"{name}.flac"
    path.parent.mkdir(exist_ok=True)
    NQ.make_fake_take(paths.app_home, path, TEXT)
    return path


def transcribe_cmd(paths: Paths, audio: Path, name: str) -> dict[str, Any]:
    return {"req_id": name, "model_key": V3, "audio": str(audio), "language": "en",
            "out_json": str(paths.tmp_dir / f"{name.replace(':', '_')}.json")}


def test_an_unleased_command_runs_on_its_limits_bound_from_its_send(
        lab: Lab, paths: Paths, monkeypatch: pytest.MonkeyPatch) -> None:
    """The CPU NQ worker never takes the lease: its clock is ``transcribe_base_s`` plus
    ``transcribe_s_per_audio_s`` times the take's length, from the send."""
    take = nq_take(paths)
    duration = sf.info(str(take)).duration

    async def main() -> None:
        client = lab.client("nq", "cpu")
        scale(monkeypatch, 0.2)
        await client.load(V3)
        late: list[dict[str, Any]] = []
        t0 = time.monotonic()
        with pytest.raises(WC.WorkerError) as info:
            await client.transcribe(transcribe_cmd(paths, take, "t:hang"),
                                    fault=[{"name": "asr_hang", "at": "asr", "value": 4.0}],
                                    on_late=late.append)
        elapsed = time.monotonic() - t0
        bound = (10 + 0.5 * duration) * 0.2
        err = info.value
        assert (err.code, err.details["phase"], err.details["in_section"]) == \
            ("hung", "send", False)
        assert err.details["bound_s"] == pytest.approx(bound, abs=0.002)
        assert bound - 0.1 <= elapsed <= bound + 2.0
        assert client.state == "hung"
        await until(lambda: late, 15, "the late answer")
        assert (late[0]["ev"], late[0]["req_id"]) == ("done", "t:hang")
        assert client.state == "idle"

    run(lab, main)


def test_a_cancel_outside_a_section_has_10_s_then_the_host_is_hung(
        lab: Lab, paths: Paths, monkeypatch: pytest.MonkeyPatch) -> None:
    take = nq_take(paths)
    scale(monkeypatch, 0.2)                         # the client's cancel bound: 2 s

    async def main() -> None:
        client = lab.client("nq", "cpu")
        assert client.time_scale == 0.2
        await client.load(V3)
        late: list[dict[str, Any]] = []
        task = asyncio.create_task(client.transcribe(
            transcribe_cmd(paths, take, "t:c"), audio_s=100.0, on_late=late.append,
            fault=[{"name": "asr_hang", "at": "asr", "value": 4.0}]))
        await asyncio.sleep(0.5)
        t0 = time.monotonic()
        assert await client.cancel("t:c") is True
        with pytest.raises(WC.WorkerError) as info:
            await task
        elapsed = time.monotonic() - t0
        assert (info.value.code, info.value.details["phase"]) == ("hung", "cancel")
        assert info.value.details["bound_s"] == pytest.approx(WC.CANCEL_BOUND_S * 0.2)
        assert 1.9 <= elapsed <= 4.0
        await until(lambda: late, 15, "the late answer")
        assert (late[0]["ev"], late[0]["req_id"]) == ("cancelled", "t:c")   # the cancel won
        assert client.state == "idle"
        assert not Path(transcribe_cmd(paths, take, "t:c")["out_json"]).exists()

    run(lab, main)


def test_an_unanswered_ping_is_recorded_and_not_a_failure(
        lab: Lab, monkeypatch: pytest.MonkeyPatch) -> None:
    scale(monkeypatch, 0.2)                         # the ping bound: 1 s

    async def main() -> None:
        client = lab.client(argv=standin(host="chatterbox", device="cuda", ignore_ping=True))
        await client.start()
        t0 = time.monotonic()
        assert await client.ping() is None
        assert 0.9 <= time.monotonic() - t0 <= 3.0
        assert len(client.missed_pings) == 1 and client.state == "idle"
        assert lab.log("had no answer within 1 s; recorded, not a failure by itself")
        assert await client.stop() == P.EXIT_OK

    run(lab, main)


def test_a_shutdown_past_shutdown_s_is_hung_and_never_signalled_to_stop(lab: Lab) -> None:
    limits = {**P.default_limits(True), "shutdown_s": 0.5}

    async def main() -> None:
        client = lab.client(argv=standin(host="chatterbox", device="cuda", ignore_shutdown=True,
                                         set={"limits": limits}))
        await client.start()
        pid = client.pid
        assert pid is not None
        t0 = time.monotonic()
        with pytest.raises(WC.WorkerError) as info:
            await client.stop()
        assert 0.4 <= time.monotonic() - t0 <= 3.0
        assert (info.value.code, info.value.details["phase"]) == ("hung", "shutdown")
        assert client.state == "hung" and alive(pid)
        await until(lambda: lab.log("most recent call first"), 10, "the stack dump")
        assert not lab.log("standin: SIGTERM")      # no drain request because of a timeout
        with pytest.raises(WC.WorkerError) as again:
            await client.stop()                     # a hung host is sent nothing
        assert again.value.details["refused"] is True
        client.request_drain()                      # the owner's Stop (§10.4.2)
        await until(lambda: client.state == "stopped", 10, "the drain")
        assert client.returncode == 4 and lab.log("standin: SIGTERM; draining")

    run(lab, main)


def test_a_start_timeout_asks_for_a_drain_and_raises_start_timeout(
        lab: Lab, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(WC, "FAKE_START_FLOOR_S", 1.0)
    scale(monkeypatch, 0.1)                         # start_s 1.5 s, the grace 1 s

    async def main() -> None:
        client = lab.client(argv=standin(host="chatterbox", device="cuda", ready=False))
        t0 = time.monotonic()
        with pytest.raises(WC.WorkerError) as info:
            await client.start()
        assert time.monotonic() - t0 >= 1.4
        assert (info.value.code, info.value.fatal) == ("start_timeout", True)
        assert info.value.details["returncode"] == 4
        assert lab.log("sent no ready within 1.5 s; asking it to drain (SIGTERM)")
        assert lab.log("standin: SIGTERM; draining")
        assert client.state == "stopped" and client.returncode == 4

    run(lab, main)


def test_a_start_that_ignores_the_drain_request_is_hung(
        lab: Lab, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(WC, "FAKE_START_FLOOR_S", 1.0)
    scale(monkeypatch, 0.1)

    async def main() -> None:
        client = lab.client(argv=standin(host="chatterbox", device="cuda", ready=False,
                                         ignore_sigterm=True))
        with pytest.raises(WC.WorkerError) as info:
            await client.start()
        pid = client.pid
        assert pid is not None and alive(pid)
        assert (info.value.code, info.value.details["phase"]) == ("hung", "start")
        assert client.state == "hung"
        await until(lambda: lab.log("most recent call first"), 10, "the stack dump")
        with pytest.raises(WC.WorkerError) as refused:
            await client.load(EN)
        assert refused.value.details["refused"] is True
        os.kill(pid, signal.SIGKILL)                # the test's own stand-in
        await until(lambda: client.state == "stopped", 10, "its exit")

    run(lab, main)


# ---------------------------------------------------------------------------
# The client's codes (§8.12.2) and host codes passed through
# ---------------------------------------------------------------------------

def test_a_crash_is_exited_and_the_next_call_starts_a_fresh_host(lab: Lab, paths: Paths) -> None:
    async def main() -> None:
        client = lab.client()
        await client.load(EN)
        first = client.pid
        with pytest.raises(WC.WorkerError) as info:
            await client.generate(gen(paths, "k", req_id="t:k"),
                                  fault=[{"name": "crash", "value": 0.3}])
        err = info.value
        assert (err.code, err.fatal, err.req_id) == ("exited", True, "t:k")
        assert (err.details["returncode"], err.details["signal"]) == (-signal.SIGKILL, "SIGKILL")
        assert err.details["in_section"] is True and err.details["cmd"] == "tts.generate"
        assert err.details["stderr"] == client.stderr_tail[-1]
        assert "killed by SIGKILL" in err.message
        assert (client.state, client.pid, client.loaded) == ("stopped", None, {})
        assert client.returncode == -signal.SIGKILL and lab.log("exited unexpectedly")
        done = await client.load(EN)                # a fresh process on the next call
        assert client.pid not in (None, first) and done["already_loaded"] is False
        assert EN in client.loaded

    run(lab, main)


def test_a_fatal_host_error_passes_through_and_the_host_is_replaced(lab: Lab,
                                                                    paths: Paths) -> None:
    async def main() -> None:
        client = lab.client()
        await client.load(EN)
        first = client.pid
        with pytest.raises(WC.WorkerError) as info:
            await client.generate(gen(paths, "c"), fault=[{"name": "cuda", "value": 0.2}])
        assert (info.value.code, info.value.fatal) == ("cuda", True)
        assert client.state in ("stopping", "stopped")
        done = await client.load(EN)                # waits for the exit, then a new process
        assert client.pid != first and done["already_loaded"] is False
        assert client.returncode is None or client.returncode == P.EXIT_FATAL_CUDA
        assert lab.log(f"chatterbox host {first}: exited after a fatal error (exit 2")
        with pytest.raises(WC.WorkerError) as oom:  # not fatal: the same process carries on
            await client.generate(gen(paths, "o"), fault=[{"name": "oom"}])
        assert (oom.value.code, oom.value.fatal) == ("oom", False)
        assert client.state == "idle"

    run(lab, main)


READY_CASES: dict[str, tuple[dict[str, Any], str]] = {
    "protocol_2": ({"set": {"protocol": 2}}, "protocol_mismatch"),
    "not_ready_first": ({"before": [{"ev": "progress", "req_id": "x:1", "phase": "loading",
                                     "frac": 0}]}, "protocol_mismatch"),
    "malformed": ({"drop": ["limits"]}, "protocol_mismatch"),
    "real_host": ({"fake": False}, "wrong_mode"),
    "other_host": ({"set": {"host": "nq"}}, "wrong_mode"),
    "other_device": ({"set": {"device": "cpu"}}, "wrong_mode"),
    "code_changed": ({"set": {"code_sha256": "0" * 64}}, "code_mismatch"),
    "cuda_at_start": ({"set": {"cuda_initialized": True}}, "cuda_at_start"),
    "cpu_nq_with_a_lease": ({"host": "nq", "device": "cpu", "set": {"lease": True}},
                            "wrong_mode"),
    "cpu_nq_with_a_device": ({"host": "nq", "device": "cpu",
                              "set": {"cuda_visible_devices": None}}, "wrong_mode"),
}


@pytest.mark.parametrize("case", sorted(READY_CASES))
def test_a_ready_that_fails_a_check_gets_shutdown_and_its_code(case: str, lab: Lab) -> None:
    cfg, code = READY_CASES[case]
    cfg = {"host": "chatterbox", "device": "cuda", **cfg}

    async def main() -> None:
        client = lab.client(cfg["host"], cfg["device"], argv=standin(**cfg))
        with pytest.raises(WC.WorkerError) as info:
            await client.start()
        assert (info.value.code, info.value.fatal) == (code, True)
        assert client.state == "stopped"
        assert client.returncode == P.EXIT_OK       # it got shutdown and exited
        assert lab.log(f"refused: {code}")
        if code == "code_mismatch":
            assert info.value.message == P.CODE_MISMATCH_MESSAGE

    run(lab, main)


def test_a_host_started_from_other_code_is_code_mismatch(lab: Lab,
                                                        monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(WC, "_code_sha256", "f" * 64)   # as if the code changed after start

    async def main() -> None:
        client = lab.client()
        with pytest.raises(WC.WorkerError) as info:
            await client.start()
        assert (info.value.code, info.value.message) == ("code_mismatch", P.CODE_MISMATCH_MESSAGE)
        assert client.returncode == P.EXIT_OK

    run(lab, main)


def test_real_mode_checks_the_environment_lock(lab: Lab, paths: Paths, vp_root: Path,
                                               monkeypatch: pytest.MonkeyPatch) -> None:
    """Real mode only with the stand-in: nothing real is loaded or touched."""
    inst = vp_root / "inst"
    python = inst / "envs" / "chatterbox" / "bin" / "python"
    python.parent.mkdir(parents=True)
    python.write_text("")
    real_paths = dataclasses.replace(paths, install_home=inst)
    monkeypatch.setattr(WC, "expected_env_lock", lambda env: ("b" * 64, {"LOCK_HOST_ENV": "1"}))
    monkeypatch.setenv("VOXPOP_FAKE_TIME_SCALE", "0.5")         # fake-only: not passed on

    async def main() -> None:
        wrong = lab.client(fake=False, paths=real_paths, argv=standin(
            host="chatterbox", device="cuda", fake=False, set={"env_lock_sha256": "a" * 64}))
        with pytest.raises(WC.WorkerError) as info:
            await wrong.start()
        assert (info.value.code, info.value.fatal) == ("env_mismatch", True)
        right = lab.client(fake=False, paths=real_paths, argv=standin(
            host="chatterbox", device="cuda", fake=False, set={"env_lock_sha256": "b" * 64}))
        ready = await right.start()
        assert ready["fake"] is False and right.state == "idle"
        assert right.pid is not None
        env = environ_of(right.pid)
        assert env["LOCK_HOST_ENV"] == "1" and "VOXPOP_FAKE_TIME_SCALE" not in env
        assert env["PATH"].startswith(f"{inst}/envs/chatterbox/bin:")
        assert await right.stop() == P.EXIT_OK

    run(lab, main)


def test_a_missing_environment_is_not_installed(lab: Lab, paths: Paths, vp_root: Path) -> None:
    async def main() -> None:
        client = lab.client(fake=False, paths=dataclasses.replace(paths,
                                                                  install_home=vp_root / "none"))
        with pytest.raises(WC.WorkerError) as info:
            await client.start()
        assert (info.value.code, info.value.fatal) == ("not_installed", True)
        assert "setup/setup-engine.sh chatterbox" in info.value.message
        assert (client.state, client.pid) == ("stopped", None)

    run(lab, main)


def test_a_host_that_refuses_its_start_raises_its_own_error(lab: Lab, paths: Paths) -> None:
    """A lease fd that isn't the lease file: the host sends a fatal ``internal`` with
    ``details.reason`` ``lease_fd_invalid`` and exits 1 (§10.3.3)."""
    wrong = paths.tmp_dir / "not-the-lock.txt"
    wrong.write_text("x")
    fd = os.open(wrong, os.O_RDWR | os.O_CLOEXEC)

    async def main() -> None:
        client = lab.client(lease=WC.LeaseFd(fd))
        with pytest.raises(WC.WorkerError) as info:
            await client.start()
        err = info.value
        assert (err.code, err.fatal, err.details["reason"]) == ("internal", True,
                                                                 "lease_fd_invalid")
        assert err.details["returncode"] == P.EXIT_STARTUP_FAILED
        assert client.state == "stopped"

    try:
        run(lab, main)
    finally:
        os.close(fd)


def test_an_exit_during_start_up_is_exited(lab: Lab) -> None:
    async def main() -> None:
        client = lab.client(argv=standin(host="chatterbox", device="cuda", ready=False, exit=3,
                                         stderr=["standin: going away"]))
        with pytest.raises(WC.WorkerError) as info:
            await client.start()
        err = info.value
        assert (err.code, err.fatal, err.details["returncode"]) == ("exited", True, 3)
        assert err.details["stderr"] == "standin: going away"
        assert "EXIT_ORPHANED" in err.message

    run(lab, main)


def test_a_credential_in_the_host_environment_is_env_not_allowed(
        lab: Lab, monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(*args: Any, **kwargs: Any) -> dict[str, str]:
        raise hostenv.EnvNotAllowed(["X_TOKEN"])
    monkeypatch.setattr(WC.hostenv, "build", refuse)

    async def main() -> None:
        client = lab.client()
        with pytest.raises(WC.WorkerError) as info:
            await client.start()
        assert (info.value.code, info.value.fatal) == ("env_not_allowed", True)
        assert client.pid is None

    run(lab, main)


# ---------------------------------------------------------------------------
# Sends, stderr, PDEATHSIG and no kill
# ---------------------------------------------------------------------------

def test_sends_never_block_on_a_host_that_reads_nothing(lab: Lab, paths: Paths,
                                                       monkeypatch: pytest.MonkeyPatch) -> None:
    scale(monkeypatch, 0.2)                         # the ping bound: 1 s

    async def main() -> None:
        client = lab.client(argv=standin(host="chatterbox", device="cuda", deaf=True))
        await client.start()
        ticks = 0

        async def ticker() -> None:
            nonlocal ticks
            while True:
                ticks += 1
                await asyncio.sleep(0.01)

        tick = asyncio.create_task(ticker())
        big = asyncio.create_task(client.generate(gen(paths, "big", text="x" * 900_000)))
        await asyncio.sleep(0.2)                    # 900 KB is far more than a pipe holds
        before = ticks
        assert await client.ping() is None          # sent behind it, and never answered
        assert ticks - before >= 30 and not big.done()
        client.request_drain()
        with pytest.raises(WC.WorkerError) as info:
            await big
        assert (info.value.code, info.value.details["requested"]) == ("exited", "drain")
        assert client.returncode == 4
        tick.cancel()

    run(lab, main)


def test_stderr_is_logged_redacted_with_a_tail_of_20(lab: Lab) -> None:
    lines = [f"line {i}" for i in range(25)] + ["auth token=abcd1234efgh5678 here"]

    async def main() -> None:
        client = lab.client(argv=standin(host="chatterbox", device="cuda", stderr=lines))
        await client.start()
        pid = client.pid
        await until(lambda: lab.log("standin: ready sent"), 10, "the stand-in's stderr")
        assert lab.log(f"[chatterbox {pid}] line 0")
        assert lab.log(f"[chatterbox {pid}] auth token=[redacted] here")
        assert not lab.log("abcd1234efgh5678")
        tail = client.stderr_tail
        assert len(tail) == P.STDERR_TAIL_LINES == 20
        assert tail[-2:] == ["auth token=[redacted] here", "standin: ready sent"]
        assert tail[0] == "line 7"
        assert await client.stop() == P.EXIT_OK
        assert client.stderr_tail == tail           # kept after the exit, for its evidence

    run(lab, main)


ENGINE = r'''
import asyncio, json, sys
from pathlib import Path
from voxpop_engine import worker_client as WC
from voxpop_engine.config import Paths
from voxpop_engine.lease import LeaseClient
cfg = json.loads(sys.argv[1])
paths = Paths(app_home=Path(cfg["home"]), library_root=Path(cfg["library"]),
              models_root=Path(cfg["models"]), lease_dir=Path(cfg["lease"]))
lease = LeaseClient(paths.lease_dir, fake=True)
lease.run_checks()
fd = lease.open_ofd()

async def main():
    client = WC.WorkerClient(paths, host="chatterbox", fake=True, device="cuda",
                             log=lambda line: None, lease=WC.LeaseFd(fd))
    await client.load("chatterbox-en")
    print(client.pid, flush=True)
    await asyncio.sleep(600)

asyncio.run(main())
'''


def test_an_engine_killed_with_sigkill_takes_its_host_along(paths: Paths, engine_fd: int) -> None:
    """The host is spawned from the client's loop thread, so PDEATHSIG (and the stdin EOF) make
    it drain when the engine dies hard: exit 4 (§3.2, §8.11.4)."""
    cfg = json.dumps({"home": str(paths.app_home), "library": str(paths.library_root),
                      "models": str(paths.models_dir), "lease": str(paths.lease_dir)})
    host_pid: int | None = None
    with SubReaper():
        engine = subprocess.Popen([sys.executable, "-c", ENGINE, cfg], cwd=ENGINE_DIR,
                                  stdin=subprocess.DEVNULL, stdout=subprocess.PIPE)
        try:
            assert engine.stdout is not None
            host_pid = int(engine.stdout.readline())
            stat = Path(f"/proc/{host_pid}/stat").read_text()
            assert int(stat.rsplit(")", 1)[1].split()[1]) == engine.pid       # its parent
            engine.kill()                           # the stand-in engine, which we started
            engine.wait(10)
            assert reaped_exit_code(host_pid, 30) == P.EXIT_DRAINED
        finally:
            if engine.poll() is None:
                engine.kill()
                engine.wait(10)
            if host_pid is not None and alive(host_pid):
                os.kill(host_pid, signal.SIGKILL)   # a host this test started


def code_names(source: str) -> set[str]:
    """Every name the code uses: comments and strings (docstrings too) left out."""
    tokens = tokenize.generate_tokens(io.StringIO(source).readline)
    return {t.string for t in tokens if t.type == tokenize.NAME}


def test_the_client_has_no_kill_path() -> None:
    """No SIGKILL, kill, terminate or process-group kill in the code; no asyncio subprocess
    (its transport kills a running child when closed); no lock call on the lease (§8.13)."""
    names = code_names(inspect.getsource(WC))
    forbidden = {"SIGKILL", "kill", "killpg", "terminate", "create_subprocess_exec",
                 "create_subprocess_shell", "flock", "lockf", "LOCK_EX", "LOCK_UN", "SIGINT"}
    assert not names & forbidden, names & forbidden
    assert {"pidfd_send_signal", "send_signal", "SIGTERM", "SIGUSR1"} <= names
    assert not hasattr(WC.WorkerClient, "kill")
    assert WC.SIGNALS_SENT == {signal.SIGTERM, signal.SIGUSR1}
    client = WC.WorkerClient.__new__(WC.WorkerClient)
    with pytest.raises(ValueError, match="never sends"):
        client._signal(None, signal.SIGKILL)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="never sends"):
        client._signal(None, signal.SIGINT)  # type: ignore[arg-type]


def test_the_nq_lock_hides_the_card_only_from_the_cpu_judge(paths: Paths) -> None:
    """The nq lock's CUDA_VISIBLE_DEVICES="" is for CPU mode (§14.8's table); a GPU nq host keeps
    the card (w1-nq-probe's nq_gpu found every GPU judge saw no device)."""
    lock = {"CUDA_VISIBLE_DEVICES": "", "LOCK_HOST_ENV": "1"}
    gpu = WC.WorkerClient(paths, host="nq", fake=False, device="cuda", log=lambda line: None,
                          lease=object())  # type: ignore[arg-type]  # stored only, never used here
    env = gpu._environment(None, lock)
    assert "CUDA_VISIBLE_DEVICES" not in env and env["LOCK_HOST_ENV"] == "1"
    cpu = WC.WorkerClient(paths, host="nq", fake=False, device="cpu", log=lambda line: None,
                          lease=None)
    env = cpu._environment(None, lock)
    assert env["CUDA_VISIBLE_DEVICES"] == "" and env["LOCK_HOST_ENV"] == "1"
