"""CPU helpers and interop tools that are never killed on a timeout (SPEC §3.3, §3.4, §3.8).

On a timeout or a cancel the engine sends SIGTERM and waits ``GRACE_S`` (10 s). A process still
running then is *abandoned*: its result is discarded, the call raises ``HelperAbandoned`` (so the
work item fails with that reason), the process is logged and left to end by itself, and the next
start's sweep (§10) removes it as a lease-free orphan. There is no forced kill anywhere in this
module, and the run-with-timeout convenience of ``subprocess`` is never used (it force-kills on timeout).

A periodic sampler uses a ``SamplerGuard``: while its previous call (even an abandoned one) is
still running, the next sample is ``not_measurable`` (``NotMeasurable``, §1.5.4).

All functions block; async callers use a thread.
"""
from __future__ import annotations

import logging
import subprocess
import threading
import time
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from . import hostenv
from .config import Paths

log = logging.getLogger(__name__)

GRACE_S: Final = 10.0        # SIGTERM -> abandon
_POLL_S: Final = 0.05
_PIPE_JOIN_S: Final = 5.0    # a grandchild may hold a pipe open; don't wait for it forever


class HelperError(RuntimeError):
    """A helper call failed; the message is the reason a work item records."""


class HelperTimeout(HelperError):
    """Timed out; the helper ended within the grace period after SIGTERM."""


class HelperCancelled(HelperError):
    """Cancelled; the helper ended within the grace period after SIGTERM."""


class HelperAbandoned(HelperError):
    """Timed out or cancelled, and still running after SIGTERM plus the grace period."""

    def __init__(self, message: str, pid: int, args: Sequence[str]) -> None:
        super().__init__(message)
        self.pid = pid
        self.argv = list(args)


class NotMeasurable(HelperError):
    """The sampler's previous call is still running: this sample is ``not_measurable``."""


@dataclass(frozen=True)
class HelperResult:
    args: tuple[str, ...]
    returncode: int
    stdout: bytes
    stderr: bytes

    @property
    def text(self) -> str:
        return self.stdout.decode("utf-8", "replace")

    @property
    def error_text(self) -> str:
        return self.stderr.decode("utf-8", "replace")


class SamplerGuard:
    """Lets only one call at a time through; used so periodic samplers never overlap."""

    def __init__(self) -> None:
        self._lock = threading.Lock()

    def try_acquire(self) -> bool:
        return self._lock.acquire(blocking=False)

    def release(self) -> None:
        self._lock.release()

    @property
    def busy(self) -> bool:
        return self._lock.locked()


_abandoned_lock = threading.Lock()
_abandoned: list[subprocess.Popen[bytes]] = []


def abandoned() -> list[subprocess.Popen[bytes]]:
    """Abandoned helpers that are still running (finished ones are dropped)."""
    with _abandoned_lock:
        _abandoned[:] = [p for p in _abandoned if p.poll() is None]
        return list(_abandoned)


def tool_environment(paths: Paths, engine_pid: int | None = None) -> dict[str, str]:
    """§3.4: the engine's environment plus the cache variables and the identity marks."""
    return hostenv.tool_env(paths, engine_pid=engine_pid)


def run_helper(args: Sequence[str], *, timeout: float,
               env: Mapping[str, str] | None = None, cwd: str | Path | None = None,
               cancel: threading.Event | None = None, grace: float = GRACE_S,
               guard: SamplerGuard | None = None, name: str | None = None) -> HelperResult:
    """Run ``args`` to completion and return its output (any exit code; the caller judges it).

    Raises ``HelperTimeout`` / ``HelperCancelled`` when it was stopped and ended after SIGTERM,
    ``HelperAbandoned`` when it ignored SIGTERM for ``grace`` seconds, ``NotMeasurable`` when
    ``guard`` is busy, and ``HelperError`` when the program cannot be started.
    """
    label = name or str(args[0])
    if guard is not None and not guard.try_acquire():
        raise NotMeasurable(f"{label}: not_measurable, the previous call is still running")
    try:
        proc = subprocess.Popen(
            list(args), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, cwd=cwd, env=None if env is None else dict(env))
    except OSError as exc:
        if guard is not None:
            guard.release()
        raise HelperError(f"Cannot run {label}: {exc}") from exc
    except BaseException:
        if guard is not None:
            guard.release()
        raise
    if guard is not None:
        # The guard stays busy until the process really ends, abandoned or not.
        threading.Thread(target=lambda: (proc.wait(), guard.release()), daemon=True,
                         name=f"helper-guard-{proc.pid}").start()

    chunks: dict[str, bytes] = {}

    def drain(key: str, stream: object) -> None:
        try:
            chunks[key] = stream.read()  # type: ignore[attr-defined]
        except (OSError, ValueError):
            chunks[key] = b""

    readers = [threading.Thread(target=drain, args=(k, s), daemon=True, name=f"helper-{k}")
               for k, s in (("out", proc.stdout), ("err", proc.stderr))]
    for t in readers:
        t.start()

    deadline = time.monotonic() + timeout
    stop: str | None = None
    while proc.poll() is None:
        if cancel is not None and cancel.is_set():
            stop = "was cancelled"
            break
        if time.monotonic() >= deadline:
            stop = f"did not finish within {timeout:g} s"
            break
        try:
            proc.wait(timeout=_POLL_S)
        except subprocess.TimeoutExpired:
            pass

    if stop is None:
        for t in readers:
            t.join(_PIPE_JOIN_S)
        return HelperResult(tuple(args), proc.returncode, chunks.get("out", b""),
                            chunks.get("err", b""))

    log.warning("%s (pid %d) %s; sending SIGTERM", label, proc.pid, stop)
    try:
        proc.terminate()  # SIGTERM
    except OSError:
        pass
    end = time.monotonic() + grace
    while proc.poll() is None and time.monotonic() < end:
        time.sleep(_POLL_S)
    cancelled = stop == "was cancelled"
    if proc.poll() is not None:
        for t in readers:
            t.join(_PIPE_JOIN_S)
        cls = HelperCancelled if cancelled else HelperTimeout
        raise cls(f"{label} {stop}")
    log.error("%s (pid %d) %s and ignored SIGTERM for %g s: abandoned, left to end by itself "
              "(the next start's sweep removes it)", label, proc.pid, stop, grace)
    with _abandoned_lock:
        _abandoned.append(proc)
    raise HelperAbandoned(f"{label} {stop} and ignored SIGTERM for {grace:g} s: abandoned "
                          f"(pid {proc.pid})", proc.pid, args)
