"""T0 fault test 8: the CPU NQ worker never initialises CUDA (SPEC §9.11 #8; §8.2, §8.3, §16).

In-process on fakes (``wiring.build`` over a throwaway root, NQ placement CPU). A line carrying
``{{fault:asr_slow}}`` makes its check's transcription slow, so the worker is mid-transcription
while the test looks at it. The worker was spawned with ``--device cpu``, no ``--lease-fd`` and
``CUDA_VISIBLE_DEVICES`` set and empty; ``ready`` says so; its ``/proc`` shows no ``libcuda`` and
no ``/dev/dxg`` or ``/dev/nvidia*`` descriptor. Started by hand with the variable unset, set to
``0``, or with a ``--lease-fd``, ``nq_worker --device cpu`` exits 1 naming the problem.
(T1 checks the real libraries' imports, §9.7.2; window 1 a real CPU transcription, §16.)
"""
from __future__ import annotations

import asyncio
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import pytest

from voxpop_engine import host_pool as hp
from voxpop_engine import protocol as P
from voxpop_engine import wiring
from voxpop_engine import worker_client as WC

from test_gpu_worker_fake import ENGINE_DIR, _real_lease_guard  # noqa: F401  (autouse)

SCALE = 0.1
LINE = "It was a bright cold day in April, and the clocks were striking thirteen."
VOICE = {"preset": "default"}
GPU_DEVICE_FILES = ("/dev/dxg", "/dev/nvidia")


class Bus:
    ui_clients = 0

    def publish(self, event: str, data: dict[str, Any]) -> None:
        pass


async def until(pred: Any, timeout: float, what: str) -> None:
    end = time.monotonic() + timeout
    while not pred():
        if time.monotonic() > end:
            raise AssertionError(f"timed out waiting for {what}")
        await asyncio.sleep(0.02)


def cmdline(pid: int) -> list[str]:
    return Path(f"/proc/{pid}/cmdline").read_bytes().decode().split("\0")[:-1]


def environ(pid: int) -> dict[str, str]:
    raw = Path(f"/proc/{pid}/environ").read_bytes().decode().split("\0")
    return dict(item.split("=", 1) for item in raw if "=" in item)


def fd_targets(pid: int) -> list[str]:
    out = []
    for entry in Path(f"/proc/{pid}/fd").iterdir():
        try:
            out.append(os.readlink(entry))
        except FileNotFoundError:
            pass
    return out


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


def test_the_cpu_nq_worker_never_initialises_cuda(stack: Any) -> None:
    w = stack
    seen: dict[str, Any] = {}

    async def go() -> None:
        await w.start()
        try:
            w.live = True
            w.scheduler.resume()
            client = w.stack.pool.cpu_nq()
            line = w.flow.perform_line(text=LINE + " {{fault:asr_slow=100}}", voice=VOICE)[1]

            def transcribing() -> bool:
                rows = w.store.db.read("SELECT status FROM work_items WHERE kind = 'check'")
                return client.ready_info is not None and any(r["status"] == "dispatched" for r in rows)

            await until(transcribing, 90, "a slow transcription to be running")
            pid = client.pid
            assert pid is not None
            seen["ready"] = client.ready_info
            seen["argv"] = cmdline(pid)
            seen["env"] = environ(pid)
            seen["maps"] = Path(f"/proc/{pid}/maps").read_text()
            seen["fds"] = fd_targets(pid)
            seen["line"] = line
        finally:
            await w.scheduler.shutdown(timeout=1.0)
            await w.stack.close()
            await w.shutdown()

    asyncio.run(go())

    argv = seen["argv"]
    assert argv[argv.index("--device") + 1] == "cpu"
    assert "--lease-fd" not in argv and "--fake" in argv
    assert P.LEASE_FD_ENV not in seen["env"]
    assert seen["env"]["CUDA_VISIBLE_DEVICES"] == ""
    ready = seen["ready"]
    assert ready["device"] == "cpu" and ready["cuda_visible_devices"] == ""
    assert ready["cuda_initialized"] is False and ready["lease"] is False
    assert "libcuda" not in seen["maps"] and "libnvidia" not in seen["maps"]
    assert seen["fds"] and not [t for t in seen["fds"] if t.startswith(GPU_DEVICE_FILES)], seen["fds"]


@pytest.mark.parametrize("case", ["unset", "set to 0", "a lease fd"])
def test_nq_worker_device_cpu_refuses_by_hand(case: str, home_dir: Path) -> None:
    env = {k: v for k, v in os.environ.items() if k != "CUDA_VISIBLE_DEVICES"}
    pass_fds: tuple[int, ...] = ()
    argv = [sys.executable, "-m", "voxpop_engine.nq_worker", "--home", str(home_dir),
            "--device", "cpu", "--fake"]
    lock = None
    if case == "set to 0":
        env["CUDA_VISIBLE_DEVICES"] = "0"
    else:
        env["CUDA_VISIBLE_DEVICES"] = "" if case == "a lease fd" else env.get("X", "")
        if case == "unset":
            del env["CUDA_VISIBLE_DEVICES"]
    if case == "a lease fd":
        lock = os.open(home_dir / "some.lock", os.O_RDWR | os.O_CREAT | os.O_CLOEXEC)
        os.set_inheritable(lock, True)
        pass_fds = (lock,)
        argv += ["--lease-fd", str(lock)]
    try:
        out = subprocess.run(argv, env=env, cwd=ENGINE_DIR, capture_output=True, text=True,
                             stdin=subprocess.DEVNULL, timeout=60, pass_fds=pass_fds)
    finally:
        if lock is not None:
            os.close(lock)
    assert out.returncode == P.EXIT_STARTUP_FAILED == 1, out.stderr
    named = "--lease-fd" if case == "a lease fd" else "CUDA_VISIBLE_DEVICES"
    assert named in out.stdout + out.stderr, (out.stdout, out.stderr)
    assert '"ev": "ready"' not in out.stdout and '"ev":"ready"' not in out.stdout


@pytest.fixture
def home_dir(vp_root: Path) -> Path:
    path = vp_root / "home"
    (path / "tmp").mkdir(parents=True, exist_ok=True)
    return path
