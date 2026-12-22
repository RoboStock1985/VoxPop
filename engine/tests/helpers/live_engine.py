"""Live fake engines for tests (SPEC §9.2, §1.7): a real ``python -m voxpop_engine`` process on
a throwaway root, on ports 8691-8693 (8690 and 8694 are used by other tests).

``LiveEngine`` collects the ``VP_*`` lines as they arrive, so a test can wait for ``VP_READY``,
call the API on loopback, and stop the engine by closing stdin, SIGTERM or a plain wait.
"""
from __future__ import annotations

import fcntl
import json
import os
import queue
import signal
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from pathlib import Path
from typing import Any

from tests.helpers import roots

ENGINE_DIR = Path(__file__).resolve().parents[2]
LIVE_PORTS = (8691, 8692, 8693)
SECRET = "s" * 43
LOCK_WAIT_S = 900.0
# Run before the engine's own exec: PR_SET_PDEATHSIG(SIGTERM), then exit 3 if this test process
# is already gone, then exec the engine (same pid, same argv). A dev engine (--dev-no-auth)
# doesn't watch stdin, so without this a killed test run left the engine, and with it its
# workers, running (worker-orphans). SIGTERM is the engine's ordinary shutdown (§4.6).
PDEATHSIG_EXEC = ("import ctypes, os, sys; "
                  "ctypes.CDLL(None, use_errno=True).prctl(1, 15, 0, 0, 0); "
                  "os.getppid() == int(sys.argv[1]) or sys.exit(3); "
                  "os.execv(sys.argv[2], sys.argv[2:])")


def lock_path(port: int) -> Path:
    return Path(tempfile.gettempdir()) / f"voxpop-live-engine-{port}.lock"


def _acquire_port_lock(port: int, timeout: float = LOCK_WAIT_S) -> int:
    """Take the cross-process lock for ``port`` (flock on a file under the temp dir), waiting
    for another test run's engine on that port to stop. Returns the open fd."""
    fd = os.open(lock_path(port), os.O_RDWR | os.O_CREAT, 0o666)
    deadline = time.monotonic() + timeout
    while True:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return fd
        except OSError:
            if time.monotonic() > deadline:
                os.close(fd)
                raise AssertionError(f"port {port} stayed busy for {timeout}s (lock {lock_path(port)})")
            time.sleep(0.1)


def _release_port_lock(fd: int) -> None:
    try:
        fcntl.flock(fd, fcntl.LOCK_UN)
    finally:
        os.close(fd)


def parse_lines(raw: str | bytes) -> list[tuple[str, dict[str, Any]]]:
    text = raw.decode("utf-8") if isinstance(raw, bytes) else raw
    out = []
    for ln in text.splitlines():
        if ln.startswith("VP_"):
            tag, _, body = ln.partition(" ")
            out.append((tag, json.loads(body)))
    return out


class LiveEngine:
    """Start with ``start()`` (or ``with``); ``root`` holds home/, library/, lease/, models/."""

    def __init__(self, *extra: str, port: int = 8691, root: Path | None = None,
                 fake: bool = True, dev: bool = True, env: dict[str, str] | None = None,
                 secret: bool = False) -> None:
        self.port = port
        self.root = root or roots.make_root("live")
        roots.assert_not_real(self.root)
        self.home = self.root / "home"
        self.library = self.root / "library"
        cmd = [sys.executable, "-m", "voxpop_engine"]
        if fake:
            cmd.append("--fake")
        if dev:
            cmd.append("--dev-no-auth")
        else:
            cmd.append("--launcher-stdin")
        cmd += ["--home", str(self.home), "--library", str(self.library), "--port", str(port),
                *extra]
        self.cmd = cmd
        child_env = {k: v for k, v in os.environ.items() if not k.startswith("VOXPOP_")}
        child_env.update({"HOME": str(self.root), "VOXPOP_HOME": str(self.root / "install"),
                          "VOXPOP_GPU_LEASE_DIR": str(self.root / "lease"),
                          "VOXPOP_MODELS": str(self.root / "models")})
        if not fake:
            del child_env["VOXPOP_GPU_LEASE_DIR"]
        child_env.update(env or {})
        self.env = child_env
        self.proc: subprocess.Popen[bytes] | None = None
        self.lines: list[tuple[str, dict[str, Any], float]] = []
        self.started_at = 0.0
        self._queue: queue.Queue[tuple[str, dict[str, Any], float] | None] = queue.Queue()
        self._stderr: list[bytes] = []

    # -- life cycle ---------------------------------------------------------------------------

    def start(self, stdin: bytes | None = None) -> LiveEngine:
        lock_fd = _acquire_port_lock(self.port)
        self.started_at = time.monotonic()
        try:
            argv = [sys.executable, "-c", PDEATHSIG_EXEC, str(os.getpid()), *self.cmd]
            self.proc = subprocess.Popen(argv, cwd=ENGINE_DIR, env=self.env,
                                         stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                         stderr=subprocess.PIPE)
        except BaseException:
            _release_port_lock(lock_fd)
            raise
        proc = self.proc

        def _release_when_stopped() -> None:
            proc.wait()
            _release_port_lock(lock_fd)

        threading.Thread(target=_release_when_stopped, daemon=True).start()
        threading.Thread(target=self._read_stdout, daemon=True).start()
        threading.Thread(target=self._read_stderr, daemon=True).start()
        if stdin is not None:
            assert self.proc.stdin is not None
            self.proc.stdin.write(stdin)
            self.proc.stdin.flush()
        return self

    def _read_stdout(self) -> None:
        assert self.proc is not None and self.proc.stdout is not None
        for raw in self.proc.stdout:
            text = raw.decode("utf-8", "replace").rstrip("\n")
            if text.startswith("VP_"):
                tag, _, body = text.partition(" ")
                item = (tag, json.loads(body), time.monotonic() - self.started_at)
                self.lines.append(item)
                self._queue.put(item)
        self._queue.put(None)

    def _read_stderr(self) -> None:
        assert self.proc is not None and self.proc.stderr is not None
        for raw in self.proc.stderr:
            self._stderr.append(raw)

    def wait_for(self, tag: str, timeout: float = 30.0) -> tuple[dict[str, Any], float]:
        """The first ``tag`` line (its body and seconds since the spawn); AssertionError when
        the output ends or the time runs out first."""
        for t, body, at in self.lines:
            if t == tag:
                return body, at
        deadline = time.monotonic() + timeout
        while True:
            left = deadline - time.monotonic()
            if left <= 0:
                raise AssertionError(f"no {tag} within {timeout}s; got {self.tags()}")
            try:
                item = self._queue.get(timeout=left)
            except queue.Empty:
                continue
            if item is None:
                raise AssertionError(f"output ended without {tag}; got {self.tags()}"
                                     f"\n{self.stderr()}")
            if item[0] == tag:
                return item[1], item[2]

    def wait_ready(self, timeout: float = 30.0) -> dict[str, Any]:
        return self.wait_for("VP_READY", timeout)[0]

    def tags(self) -> list[str]:
        return [t for t, _, _ in self.lines]

    def stderr(self) -> str:
        return b"".join(self._stderr).decode("utf-8", "replace")

    def get(self, path: str, timeout: float = 10.0) -> tuple[int, Any]:
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}")
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.status, json.loads(r.read() or b"null")
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read() or b"null")

    def finish(self, timeout: float = 60.0) -> int:
        """Wait for the process to end (stdin closed first); returns its exit code."""
        assert self.proc is not None
        try:
            if self.proc.stdin and not self.proc.stdin.closed:
                self.proc.stdin.close()
        except OSError:
            pass
        code = self.proc.wait(timeout=timeout)
        self._drain()
        return code

    def stop_signal(self, sig: int = signal.SIGTERM, timeout: float = 60.0) -> int:
        assert self.proc is not None
        self.proc.send_signal(sig)
        code = self.proc.wait(timeout=timeout)
        self._drain()
        return code

    def _drain(self) -> None:
        end = time.monotonic() + 5
        while time.monotonic() < end:
            try:
                if self._queue.get(timeout=0.2) is None:
                    return
            except queue.Empty:
                if self.proc is not None and self.proc.poll() is not None:
                    return

    def kill(self) -> None:
        """Cleanup of a process this helper started."""
        if self.proc is not None and self.proc.poll() is None:
            self.proc.kill()
            self.proc.wait(timeout=30)

    def __enter__(self) -> LiveEngine:
        return self.start()

    def __exit__(self, *exc: object) -> None:
        self.kill()
