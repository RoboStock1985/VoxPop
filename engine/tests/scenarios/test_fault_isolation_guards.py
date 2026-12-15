"""T0 fault test 9: fake mode refuses the real lease, and paid SDKs raise (SPEC §9.11 #9 with
§10.11.2 #9 and §5.6 test 10; §9.2, §9.7.1).

With ``HOME`` set to a temporary folder, §9.2's real paths resolve inside it. A fake engine exits
with ``VP_ERROR`` ``startup`` when the lease directory is unset, is the real one, is a symlink to
it, or holds a hard link to the real lock file; and when the home, library or model cache is the
real one, writing nothing. A fake host given a ``--lease-fd`` on the real lock file exits 1 before
``ready``. In the test process the paid SDK constructors raise and the paid-call guard refuses
every provider. A real-mode engine with any ``VOXPOP_FAKE_*`` set exits ``startup`` before
writing anything.
"""
from __future__ import annotations

import os
import sys
import types
from pathlib import Path
from typing import Any

import pytest

from tests.helpers import roots
from tests.helpers.live_engine import SECRET, LiveEngine
from voxpop_engine import lease
from voxpop_engine import protocol as P
from voxpop_engine import settings
from voxpop_engine.paid import guard

from test_gpu_worker_fake import (  # noqa: F401  (autouse: the real lease is guarded)
    Host, _real_lease_guard, finish, home, hosts)

PROVIDERS = ("anthropic", "openai", "elevenlabs", "google")


@pytest.fixture
def live() -> Any:
    made: list[LiveEngine] = []

    def make(*extra: str, **kw: Any) -> LiveEngine:
        e = LiveEngine(*extra, **kw)
        made.append(e)
        return e

    yield make
    for e in made:
        e.kill()
        if e.proc is not None and e.proc.returncode in (0, None):
            import shutil
            shutil.rmtree(e.root, ignore_errors=True)


class Refusal:
    """A fake engine on a temporary HOME whose roots are chosen to be the 'real' ones."""

    def __init__(self, live: Any) -> None:
        self.root = roots.make_root("refuse")
        self.engine = live(port=8693, root=self.root, env={"HOME": str(self.root)})
        self.real_lease = self.root / ".local" / "state" / "gpu-lease"
        self.real_home = self.root / ".local" / "share" / "voxpop"

    def listing(self) -> list[str]:
        return sorted(str(p.relative_to(self.root)) for p in self.root.rglob("*"))

    def refuse(self) -> dict[str, Any]:
        e = self.engine
        before = self.listing()
        e.start()
        assert e.finish() == 1, e.stderr()
        assert e.tags()[-1] == "VP_ERROR" and "VP_READY" not in e.tags(), e.tags()
        body = e.lines[-1][1]
        assert body["code"] == "startup", body
        assert self.listing() == before, "a refused start wrote files"
        assert not self.real_lease.exists() or self.real_lease.is_symlink() \
            or not list(self.real_lease.glob("nvidia0.lock.*"))
        return body


def real_lock(r: Refusal) -> Path:
    r.real_lease.mkdir(parents=True)
    (r.real_lease / lease.LOCK_NAME).write_bytes(b"")
    return r.real_lease


def test_fake_engine_with_an_unset_lease_directory_never_reaches_the_real_one(live: Any) -> None:
    """Erratum: §9.2 says an unset variable is refused; the built engine (lease-files, lb-patch-lease)
    instead falls back to ``<app home>/tmp/fake-gpu-lease``, which can never be the real directory.
    The safety property holds either way: nothing is created at the real lease path."""
    r = Refusal(live)
    r.engine.env.pop("VOXPOP_GPU_LEASE_DIR", None)
    r.engine.start()
    r.engine.wait_ready()
    try:
        assert not r.real_lease.exists(), "the real lease directory was created"
        assert (r.engine.home / "tmp" / "fake-gpu-lease").is_dir()
    finally:
        r.engine.stop_signal()


def test_fake_engine_refuses_the_real_lease_directory(live: Any) -> None:
    r = Refusal(live)
    real_lock(r)
    r.engine.env["VOXPOP_GPU_LEASE_DIR"] = str(r.real_lease)
    assert "lease" in r.refuse()["message"]


def test_fake_engine_refuses_a_symlink_to_the_real_lease_directory(live: Any) -> None:
    r = Refusal(live)
    real_lock(r)
    link = r.root / "link"
    link.symlink_to(r.real_lease, target_is_directory=True)
    r.engine.env["VOXPOP_GPU_LEASE_DIR"] = str(link)
    assert "lease" in r.refuse()["message"]


def test_fake_engine_refuses_a_hard_link_to_the_real_lock_file(live: Any) -> None:
    r = Refusal(live)
    real_lock(r)
    alias = r.root / "alias"
    alias.mkdir()
    os.link(r.real_lease / lease.LOCK_NAME, alias / lease.LOCK_NAME)   # same device and inode
    r.engine.env["VOXPOP_GPU_LEASE_DIR"] = str(alias)
    r.refuse()


def test_fake_engine_refuses_the_real_home_and_the_real_model_cache(live: Any) -> None:
    r = Refusal(live)
    e = r.engine
    e.cmd[e.cmd.index("--home") + 1] = str(r.real_home)
    assert "real app home" in r.refuse()["message"]
    r = Refusal(live)
    r.engine.env["VOXPOP_MODELS"] = str(r.real_home / "models")
    r.refuse()


def test_fake_engine_refuses_the_real_library(live: Any) -> None:
    r = Refusal(live)
    r.engine.cmd[r.engine.cmd.index("--library") + 1] = "/mnt/c/Users/david/Music/VoxPop"
    before = r.listing()
    r.engine.start()
    assert r.engine.finish() == 1
    assert r.engine.tags()[-1] == "VP_ERROR" and r.listing() == before
    assert r.engine.lines[-1][1]["code"] in ("startup", "library")   # erratum: §4.7 names `library`


def test_a_real_mode_engine_with_a_fake_variable_refuses_before_writing(live: Any) -> None:
    for name in ("VOXPOP_FAKE_TIME_SCALE", "VOXPOP_FAKE_CRASH_AT", "VOXPOP_FAKE_SEC_PER_SEC"):
        e = live(port=8693, fake=False, dev=False, env={name: "1"})
        e.start(SECRET.encode() + b"\n")
        assert e.finish() == 1, e.stderr()
        body = e.lines[-1][1]
        assert e.tags()[-1] == "VP_ERROR" and body["code"] == "startup", body
        assert "VOXPOP_FAKE_" in body["message"]
        assert not (e.home / "db").exists()


WRAP = r'''
import sys
from pathlib import Path
from voxpop_engine import lease
stand_in = Path(sys.argv[1])
lease.real_lease_dir = lambda: stand_in     # this process's "real" lease directory
from voxpop_engine import gpu_worker
gpu_worker.main(sys.argv[2:])
'''


def test_a_fake_host_given_the_real_lock_file_exits_1_before_ready(
        home: Path, vp_root: Path, hosts: list[Any]) -> None:
    stand_in = vp_root / "stand-in" / "gpu-lease"
    stand_in.mkdir(parents=True)
    (stand_in / lease.LOCK_NAME).write_bytes(b"")
    fd = os.open(stand_in / lease.LOCK_NAME, os.O_RDWR | os.O_CLOEXEC)
    try:
        argv = [sys.executable, "-c", WRAP, str(stand_in), "--host", "chatterbox",
                "--home", str(home), "--fake", "--lease-fd", str(fd)]
        host = Host(home, fd, argv=argv, wait_ready=False)
        hosts.append(host)
        assert finish(host) == P.EXIT_STARTUP_FAILED == 1, host.stderr
        assert len(host.events) == 1                       # no ready
        event = host.events[0]
        assert (event["ev"], event["code"], event["fatal"]) == ("error", "internal", True)
        assert event["details"] == {"reason": P.LEASE_FD_INVALID}
        assert "real lease file" in event["message"]
    finally:
        os.close(fd)


def test_paid_sdk_constructors_raise_and_the_guard_refuses_every_provider(
        monkeypatch: pytest.MonkeyPatch) -> None:
    for mod, names in (("anthropic", ("Anthropic", "AsyncAnthropic")),
                       ("openai", ("OpenAI", "AsyncOpenAI"))):
        m = types.ModuleType(mod)
        for n in names:
            setattr(m, n, type(n, (), {"__init__": lambda self, *a, **k: None}))
        monkeypatch.setitem(sys.modules, mod, m)
    assert guard.active() or guard.install()
    guard.uninstall()
    guard.install()
    for mod, cls in guard.GUARDED:
        with pytest.raises(guard.PaidCallRefused) as ei:
            getattr(sys.modules[mod], cls)(api_key="sk-test")
        assert ei.value.code == "refused_in_mode"
    for provider in PROVIDERS:
        with pytest.raises(guard.PaidCallRefused):
            guard.check(provider)
    assert set(settings._PROVIDERS) == set(PROVIDERS)
