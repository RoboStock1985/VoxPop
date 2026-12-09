"""Disk readings and the ok / low / stop / floor levels (SPEC §13.10, M0 part).

Three readings: free space on the Windows drive that holds the WSL disk's ``ext4.vhdx``, free
space inside ext4 (the app home) and free space on the library's drive. The working set's free
space is the smaller of the first two; the library's is the third. The level is the worst of the
working-set and library figures. Nothing here frees space, runs ``wsl`` or touches ``.wslconfig``.
Readings are cached for at most ``CACHE_SECONDS`` so admission checks stay cheap.
"""
from __future__ import annotations

import shutil
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Final, NamedTuple

GB: Final = 1024 ** 3
FLOOR_FREE_GB: Final = 5          # fixed (§13.10)
CACHE_SECONDS: Final = 10.0
LEVELS: Final = ("ok", "low", "stop", "floor")

#: Item kinds that wait with ``disk_low`` at the ``stop`` level (§13.10).
STOP_KINDS: Final = frozenset({"generate", "master", "encode", "listening_copy", "score"})


class Usage(NamedTuple):
    total: int
    used: int
    free: int


UsageFn = Callable[[str], Usage]


def _usage(path: str) -> Usage:
    u = shutil.disk_usage(path)
    return Usage(u.total, u.used, u.free)


@dataclass(frozen=True)
class DiskReading:
    """Free bytes per reading; ``None`` when a reading couldn't be taken."""
    wsl_drive_free: int | None
    ext4_free: int | None
    library_free: int | None
    taken_at: float = 0.0

    @property
    def working_free(self) -> int | None:
        known = [v for v in (self.wsl_drive_free, self.ext4_free) if v is not None]
        return min(known) if known else None


def level_for(free_bytes: int | None, warn_gb: int = 50, stop_gb: int = 20) -> str:
    """The level of one free figure. An unknown figure is ``ok`` (it can't be judged)."""
    if free_bytes is None:
        return "ok"
    if free_bytes < FLOOR_FREE_GB * GB:
        return "floor"
    if free_bytes < stop_gb * GB:
        return "stop"
    if free_bytes < warn_gb * GB:
        return "low"
    return "ok"


def worst(*levels: str) -> str:
    return max(levels, key=LEVELS.index)


def read_disk(app_home: str | Path, library_root: str | Path, wsl_disk_drive: str = "c", *,
              usage: UsageFn = _usage, clock: Callable[[], float] = time.monotonic) -> DiskReading:
    """Take the three readings. Each failure (missing mount, say) leaves that figure ``None``."""
    def free(path: str) -> int | None:
        try:
            return int(usage(path).free)
        except OSError:
            return None
    drive = str(wsl_disk_drive).strip().lower()[:1] or "c"
    return DiskReading(free(f"/mnt/{drive}"), free(str(app_home)), free(str(library_root)), clock())


@dataclass(frozen=True)
class DiskStatus:
    level: str
    working_free: int | None
    library_free: int | None
    reading: DiskReading

    def admits(self, kind: str) -> bool:
        """May an item of this kind be admitted? Only ``stop`` and ``floor`` refuse (§13.10)."""
        return not (kind in STOP_KINDS and self.level in ("stop", "floor"))

    @property
    def writes_wait(self) -> bool:
        """At the floor every file write waits, except commits and logs (backups included)."""
        return self.level == "floor"


class DiskMonitor:
    def __init__(self, app_home: str | Path, library_root: str | Path, *,
                 wsl_disk_drive: str = "c", warn_gb: int = 50, stop_gb: int = 20,
                 usage: UsageFn = _usage, clock: Callable[[], float] = time.monotonic) -> None:
        if stop_gb >= warn_gb:
            raise ValueError("disk_stop_free_gb must be below disk_warn_free_gb")
        self._args = (app_home, library_root, wsl_disk_drive)
        self.warn_gb, self.stop_gb = warn_gb, stop_gb
        self._usage, self._clock = usage, clock
        self._lock = threading.Lock()
        self._status: DiskStatus | None = None

    def status(self, *, max_age: float = CACHE_SECONDS) -> DiskStatus:
        with self._lock:
            now = self._clock()
            if self._status is not None and 0 <= now - self._status.reading.taken_at < max_age:
                return self._status
            r = read_disk(*self._args, usage=self._usage, clock=self._clock)
            level = worst(level_for(r.working_free, self.warn_gb, self.stop_gb),
                          level_for(r.library_free, self.warn_gb, self.stop_gb))
            self._status = DiskStatus(level, r.working_free, r.library_free, r)
            return self._status

    def would_cross_stop(self, estimate_bytes: int) -> bool:
        """True when writing ``estimate_bytes`` would take either free figure below ``stop``."""
        s = self.status()
        limit = self.stop_gb * GB
        return any(f is not None and f - estimate_bytes < limit
                   for f in (s.working_free, s.library_free))
