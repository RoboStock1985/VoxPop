"""Another app on a test lease (SPEC §9.11): holds the lease as app ``otherapp``.

    py.sh -m tests.helpers.lease_holder --lease-dir <dir> --home <home> --hold-s <s> --gap-s <s> --times <n>

It opens the lease file through its own open file description, takes ``LOCK_EX`` (polling, so a
holder that is already there only delays it), writes the holder note (``app`` = ``otherapp``),
appends ``enter``/``exit`` lines to ``<home>``'s section ledger (§9.6.4), holds for ``--hold-s``,
deletes the note, releases, waits ``--gap-s``, and repeats ``--times`` times. It refuses the real
lease directory. Prints one JSON line per step (``waiting``, ``held``, ``released``, ``done``);
SIGTERM releases and exits 0.
"""
from __future__ import annotations

import argparse
import fcntl
import json
import os
import signal
import sys
import threading
import time
from pathlib import Path

from voxpop_engine import fake_device, lease

APP = "otherapp"
HOST = "otherapp"
LOCK_FLAGS = os.O_RDWR | os.O_CREAT | os.O_CLOEXEC | os.O_NOFOLLOW


def emit(**fields: object) -> None:
    print(json.dumps({"ev": fields.pop("ev"), "pid": os.getpid(), **fields}), flush=True)


def run(lease_dir: str | Path, home: str | Path, *, hold_s: float, gap_s: float, times: int,
        stop: threading.Event | None = None) -> int:
    stop = stop or threading.Event()
    directory = Path(os.path.normpath(lease_dir))
    if lease.is_real_lease_dir(directory):
        print("lease_holder refuses the real GPU lease directory", file=sys.stderr)
        return 1
    directory.mkdir(parents=True, exist_ok=True)
    fd = os.open(directory / lease.LOCK_NAME, LOCK_FLAGS, 0o600)
    ticks = lease.start_ticks(os.getpid()) or 0
    try:
        for n in range(1, times + 1):
            emit(ev="waiting", n=n)
            while not stop.is_set():
                try:
                    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except BlockingIOError:
                    stop.wait(0.05)
            if stop.is_set():
                break
            req_id = f"hold-{n}"
            lease.write_holder_note(directory, lease.Note(
                app=APP, pid=os.getpid(), pid_start_ticks=ticks, purpose="otherapp work",
                since=lease.instant(), host=HOST))
            fake_device.enter_section(home, HOST, req_id)
            emit(ev="held", n=n, hold_s=hold_s)
            stop.wait(hold_s)
            fake_device.exit_section(home, HOST, req_id)
            lease.delete_holder_note(directory)
            fcntl.flock(fd, fcntl.LOCK_UN)
            emit(ev="released", n=n)
            if n < times and not stop.is_set():
                stop.wait(gap_s)
    finally:
        try:
            lease.delete_holder_note(directory)
        except OSError:
            pass
        os.close(fd)
    emit(ev="done", times=times)
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="lease_holder")
    p.add_argument("--lease-dir", required=True)
    p.add_argument("--home", required=True)
    p.add_argument("--hold-s", type=float, default=1.0)
    p.add_argument("--gap-s", type=float, default=0.2)
    p.add_argument("--times", type=int, default=1)
    ns = p.parse_args(argv)
    stop = threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    signal.signal(signal.SIGINT, lambda *_: stop.set())
    return run(ns.lease_dir, ns.home, hold_s=ns.hold_s, gap_s=ns.gap_s, times=ns.times, stop=stop)


if __name__ == "__main__":
    raise SystemExit(main())
