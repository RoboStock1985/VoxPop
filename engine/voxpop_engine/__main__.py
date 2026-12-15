"""``python -m voxpop_engine``: the engine process (SPEC §4).

Units: ``main-cli`` (the command line, the VP_* protocol, the launcher secret, sockets),
``engine-startup`` (the §4.5 sequence: ``start``, ``serve``, ``main``), ``engine-shutdown``
(§4.6's drain and phases) and ``engine-wiring`` (step 13 builds the GPU stack, the flow and the
scheduler's events with ``wiring.build``; ``serve`` starts them before ``VP_READY``).

Machine-readable lines go to stdout; logs go to stderr and ``<app home>/logs/engine.log``.
"""
from __future__ import annotations

import argparse
import asyncio
import contextlib
import dataclasses
import datetime
import errno
import faulthandler
import fcntl
import ipaddress
import json
import logging
import logging.handlers
import os
import secrets
import signal
import socket
import sqlite3
import struct
import sys
import threading
import time
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any, Final, NoReturn

from . import (backup, config, credentials, hostenv, library, lifecycle, recovery, redact,
               settings, wiring)
from . import db as database
from . import lease as lease_mod
from .app import build_engine, create_app
from .auth import AuthManager, check_launcher_secret
from .events import EventBus

log = logging.getLogger("voxpop_engine")

LOCALHOST: Final = "127.0.0.1"
SECRET_MAX_BYTES: Final = 4096
LOG_MAX_BYTES: Final = 5 * 1024 * 1024
LOG_BACKUPS: Final = 5
MAX_LINE_BYTES: Final = 64 * 1024
MESSAGE_MAX_CHARS: Final = 200
WSL_NAT_RANGE: Final = ipaddress.ip_network("172.16.0.0/12")
USER_PORTS: Final = range(8680, 8686)       # the desktop ports (§1.7)
DEV_PORTS: Final = range(8690, 8695)        # exact-port dev/test engines
TAGS: Final = ("VP_STARTING", "VP_READY", "VP_ERROR", "VP_STOPPING", "VP_EXIT")
STARTING_STEPS: Final = ("sweep", "database", "migrate", "recover", "gpu", "listen")
_LOG_FORMAT: Final = "%(asctime)s %(levelname)-7s %(name)s: %(message)s"
_SIOCGIFADDR: Final = 0x8915


class StartupError(Exception):
    """Start-up failed; ``code`` is the VP_ERROR code (startup | port_in_use | ...)."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code, self.message = code, message


# ---------------------------------------------------------------------------
# The VP_* protocol (§4.7)
# ---------------------------------------------------------------------------

_emit_lock = threading.Lock()
_emit_failed = False


def now_iso() -> str:
    t = datetime.datetime.now(datetime.timezone.utc)
    return t.strftime("%Y-%m-%dT%H:%M:%S.") + f"{t.microsecond // 1000:03d}Z"


def format_line(tag: str, payload: dict[str, Any]) -> bytes:
    """``<TAG> <JSON>\\n`` as UTF-8: compact, no NaN, at most 64 KiB. Raises ValueError."""
    if tag not in TAGS:
        raise ValueError(f"unknown protocol tag {tag!r}")
    body = json.dumps(payload, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
    line = f"{tag} {body}\n".encode("utf-8")
    if len(line) > MAX_LINE_BYTES:
        raise ValueError(f"{tag} line is {len(line)} bytes; the limit is {MAX_LINE_BYTES}")
    return line


def emit(tag: str, payload: dict[str, Any]) -> bool:
    """Write one protocol line to stdout. A failed write is logged once and never raises."""
    global _emit_failed
    line = format_line(tag, payload)
    with _emit_lock:
        if _emit_failed:        # stdout is gone: nothing more to write
            return False
        try:
            sys.stdout.write(line.decode("utf-8"))
            sys.stdout.flush()
            return True
        except (OSError, ValueError) as exc:
            if not _emit_failed:
                _emit_failed = True
                # A dead stdout would fail again when the interpreter flushes it at exit (code 120).
                sys.stdout = open(os.devnull, "w", encoding="utf-8")  # noqa: SIM115
                log.error("Writing %s to stdout failed (%s); later failures are not logged",
                          tag, exc)
            return False


def emit_starting(step: str, message: str | None = None) -> None:
    if step not in STARTING_STEPS:
        raise ValueError(f"unknown start-up step {step!r}")
    if message is not None:
        message = message[:MESSAGE_MAX_CHARS]
    emit("VP_STARTING", {"step": step, "message": message, "at": now_iso()})


# ---------------------------------------------------------------------------
# Arguments, logging, the launcher secret
# ---------------------------------------------------------------------------

class _ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        raise StartupError("startup", f"bad command line: {message}")


def _ports_list(text: str) -> list[int]:
    try:
        return [int(p) for p in text.split(",")]
    except ValueError:
        raise argparse.ArgumentTypeError(f"not a comma-separated list of ports: {text!r}")


def parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    """Parse and validate the command line (§4.1); raises StartupError('startup')."""
    p = _ArgumentParser(prog="python -m voxpop_engine",
                        description="VoxPop engine (HTTP API + GPU worker control)")
    p.add_argument("--port", type=int, default=None)
    p.add_argument("--ports", type=_ports_list, default=None)
    p.add_argument("--home")
    p.add_argument("--library")
    p.add_argument("--default-library")
    p.add_argument("--fake", action="store_true")
    p.add_argument("--dev-no-auth", action="store_true")
    p.add_argument("--launcher-stdin", action="store_true")
    p.add_argument("--bind-wsl-ip", action="store_true")
    p.add_argument("--version", action="store_true")
    args = p.parse_args(argv)
    if args.version:
        return args
    if args.port is not None and args.ports is not None:
        raise StartupError("startup", "--port cannot be combined with --ports")
    if args.dev_no_auth:
        if args.launcher_stdin:
            raise StartupError("startup", "--dev-no-auth cannot be combined with --launcher-stdin")
        if args.bind_wsl_ip:
            raise StartupError("startup", "--dev-no-auth cannot be combined with --bind-wsl-ip")
        if not args.fake:
            raise StartupError("startup", "--dev-no-auth requires --fake")
        if args.ports is not None or args.port not in DEV_PORTS:
            raise StartupError("startup", "--dev-no-auth needs --port 8690-8694")
    elif not args.launcher_stdin:
        raise StartupError("startup", "Nobody could sign in: pass --launcher-stdin "
                                      "(or --dev-no-auth --fake for development)")
    args.candidates = candidate_ports(args.port, args.ports)
    return args


def candidate_ports(port: int | None, ports: Sequence[int] | None = None) -> list[int]:
    """The ports to try, in order (§4.1)."""
    if ports is not None:
        if not ports:
            raise StartupError("startup", "--ports needs at least one port")
        if any(p not in USER_PORTS for p in ports):
            raise StartupError("startup", "--ports entries must be in 8680-8685")
        if any(b <= a for a, b in zip(ports, ports[1:])):
            raise StartupError("startup", "--ports must be strictly ascending")
        return list(ports)
    if port is None:
        port = config.DEFAULT_PORT
    if port in USER_PORTS:
        return list(range(port, USER_PORTS.stop))
    if port in DEV_PORTS:
        return [port]
    raise StartupError("startup", f"--port {port} is not in 8680-8685 or 8690-8694")


def configure_logging(log_dir: Path | None) -> None:
    """stderr logging; with ``log_dir`` also the rotating ``engine.log``."""
    root = logging.getLogger()
    formatter = logging.Formatter(_LOG_FORMAT)
    if not any(getattr(h, "_vp_stderr", False) for h in root.handlers):
        handler = logging.StreamHandler(sys.stderr)
        handler.setFormatter(formatter)
        handler._vp_stderr = True  # type: ignore[attr-defined]
        root.addHandler(handler)
        root.setLevel(logging.INFO)
    if log_dir is not None:
        fh = logging.handlers.RotatingFileHandler(
            log_dir / "engine.log", maxBytes=LOG_MAX_BYTES, backupCount=LOG_BACKUPS,
            encoding="utf-8")
        fh.setFormatter(formatter)
        root.addHandler(fh)


def read_launcher_secret(fd: int) -> str:
    """The first stdin line, read byte by byte so nothing after the newline is consumed."""
    data = bytearray()
    while True:
        try:
            chunk = os.read(fd, 1)
        except InterruptedError:
            continue
        except OSError as exc:
            raise StartupError("startup", f"cannot read the launcher secret: {exc}") from exc
        if not chunk:
            raise StartupError("startup", "stdin closed before the launcher secret arrived")
        if chunk == b"\n":
            break
        data += chunk
        if len(data) > SECRET_MAX_BYTES:
            raise StartupError("startup", "the launcher secret line is too long")
    try:
        return check_launcher_secret(data.decode("utf-8").strip())
    except (UnicodeDecodeError, ValueError) as exc:
        raise StartupError("startup", f"invalid launcher secret: {exc}") from exc


def watch_lifeline(fd: int, on_eof: Callable[[], None]) -> None:
    """Block on stdin until EOF (the launcher went away), then call ``on_eof``."""
    while True:
        try:
            chunk = os.read(fd, 4096)
        except InterruptedError:
            continue
        except OSError as exc:
            log.warning("Reading the launcher lifeline failed (%s); treating it as closed", exc)
            chunk = b""
        if not chunk:
            log.info("Launcher lifeline closed (stdin EOF)")
            on_eof()
            return


# ---------------------------------------------------------------------------
# Sockets
# ---------------------------------------------------------------------------

def eth0_ipv4(interface: str = "eth0") -> str | None:
    """The interface's IPv4 address, or None (logged)."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            packed = fcntl.ioctl(probe.fileno(), _SIOCGIFADDR,
                                 struct.pack("256s", interface.encode()[:15]))
    except OSError as exc:
        log.warning("--bind-wsl-ip: %s has no IPv4 address (%s); listening on %s only",
                    interface, exc, LOCALHOST)
        return None
    return socket.inet_ntoa(packed[20:24])


def wsl_bind_host(address: str | None) -> str | None:
    """``address`` if it is inside 172.16.0.0/12 (WSL's NAT range), else None with a log line.
    In mirrored networking eth0 can carry the PC's LAN address, which is never bound."""
    if address is None:
        return None
    if ipaddress.ip_address(address) in WSL_NAT_RANGE:
        return address
    log.warning("--bind-wsl-ip: eth0 address %s is outside 172.16.0.0/12 (WSL NAT range); "
                "not listening on it", address)
    return None


def _listen(host: str, port: int) -> socket.socket:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind((host, port))
        sock.listen(socket.SOMAXCONN)
    except BaseException:
        sock.close()
        raise
    return sock


def bind_sockets(ports: Sequence[int], extra_hosts: Sequence[str] = ()
                 ) -> tuple[int, list[socket.socket], list[str]]:
    """Listen on 127.0.0.1 (and ``extra_hosts``) on the first free port of ``ports``.

    EADDRINUSE or EACCES on 127.0.0.1 skips the port. A busy port on an extra host moves to the
    next candidate; any other extra-host error skips that host with a warning. Raises
    StartupError('port_in_use') naming the ports when all are busy.
    """
    for port in ports:
        sockets: list[socket.socket] = []
        try:
            sockets.append(_listen(LOCALHOST, port))
        except OSError as exc:
            if exc.errno in (errno.EADDRINUSE, errno.EACCES):
                log.warning("Port %d is in use; trying the next one", port)
                continue
            raise StartupError("startup", f"cannot listen on {LOCALHOST}:{port}: {exc}") from exc
        bound: list[str] = []
        in_use = False
        for host in extra_hosts:
            try:
                sockets.append(_listen(host, port))
                bound.append(host)
            except OSError as exc:
                if exc.errno == errno.EADDRINUSE:
                    in_use = True
                    break
                log.warning("Cannot listen on %s:%d (%s); continuing without it", host, port, exc)
        if in_use:
            for s in sockets:
                s.close()
            log.warning("Port %d is in use on the WSL address; trying the next one", port)
            continue
        return port, sockets, bound
    raise StartupError("port_in_use", f"ports {', '.join(map(str, ports))} are all in use")


# ---------------------------------------------------------------------------
# Start-up (§4.5 steps 7-18)
# ---------------------------------------------------------------------------

PENDING_LIBRARY: Final = "/mnt/c/Users/voxpop-pending/Music/VoxPop"   # never created or read


@dataclasses.dataclass(eq=False)
class Started:
    """What ``start`` built: everything ``serve`` and the shutdown need."""
    args: argparse.Namespace
    paths: config.Paths
    engine: Any
    app: Any
    lock: lifecycle.EngineLock
    sockets: list[socket.socket]
    port: int
    ips: list[str]
    health_token: str
    gpu_checks: dict[str, Any]
    report: Any


def resolve_paths(args: argparse.Namespace, stored: str | None = None) -> config.Paths:
    try:
        return config.default_paths(args.library, args.home, fake=args.fake,
                                    stored_library=stored, default_library=args.default_library)
    except config.ConfigError as exc:
        raise StartupError(exc.code, exc.message) from exc


def stored_library(db: Any) -> str | None:
    """The library the owner chose in Settings (``library_root_win``), as it was stored."""
    rows = db.read("SELECT value_json FROM settings WHERE key = 'library_root_win'")
    if not rows:
        return None
    try:
        value = json.loads(rows[0]["value_json"])
    except ValueError:
        return None
    return value if isinstance(value, str) and value else None


def make_dirs(paths: config.Paths) -> None:
    """Step 3: ``db/ logs/ tmp/ work/ cache/``, and ``secrets/`` with mode 0700."""
    try:
        for d in (paths.app_home / "db", paths.log_dir, paths.tmp_dir, paths.work_dir,
                  paths.app_home / "cache"):
            d.mkdir(parents=True, exist_ok=True)
        secrets_dir = paths.app_home / "secrets"
        secrets_dir.mkdir(parents=True, exist_ok=True)
        os.chmod(secrets_dir, 0o700)
    except OSError as exc:
        raise StartupError("startup", f"Cannot create the app home's folders under "
                                      f"{paths.app_home}: {exc.strerror or exc}") from exc


def gpu_checks(paths: config.Paths) -> dict[str, Any]:
    """Step 13: the lease directory and lock file (§10.2.2). The GPU wiring adds the lease client's
    checks and the version record (``wiring.build``) and the kernel log's (``GpuWiring.start``).
    No host starts and no CUDA context is created. A failed check pauses the GPU lane; it never
    fails the start."""
    out: dict[str, Any] = {"lease_dir": {"state": "not_run", "reason": None},
                           "kernel_log": {"state": "not_run", "reason": "not checked yet"},
                           "version_record": {"state": "not_run", "reason": "not checked yet"}}
    lease_dir = paths.lease_dir
    if lease_dir is None:
        out["lease_dir"] = {"state": "failed", "reason": "no lease directory is resolved"}
        return out
    try:
        lease_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
        fd = os.open(lease_dir / lease_mod.LOCK_NAME, os.O_RDWR | os.O_CREAT | os.O_CLOEXEC, 0o600)
        os.close(fd)
        out["lease_dir"] = {"state": "ok", "reason": None}
    except OSError as exc:
        out["lease_dir"] = {"state": "failed", "reason": f"{lease_dir}: {exc.strerror or exc}"}
    return out


def start(args: argparse.Namespace) -> Started:
    """§4.5 steps 2-15. Raises StartupError; after step 8 a failure first removes the pidfile and
    releases the lock."""
    configure_logging(None)
    # 2: credentials out of the environment, core dumps off, §1.8.3's variables, the roots.
    log.disabled = True       # the warning is logged once the file handler exists (step 4)
    try:
        removed = credentials.scrub_environment()
    finally:
        log.disabled = False
    credentials.disable_core_dumps()
    pending = False
    try:
        paths = config.default_paths(args.library, args.home, fake=args.fake,
                                     default_library=args.default_library)
    except config.ConfigError as exc:
        if exc.code != "library" or args.fake:
            raise StartupError(exc.code, exc.message) from exc
        pending = True            # the library may be a stored setting: read after step 9
        paths = resolve_paths(args, PENDING_LIBRARY)
    os.environ.update(hostenv.cache_vars(paths, "control"))
    make_dirs(paths)                                                             # 3
    configure_logging(paths.log_dir)                                             # 4
    redact.install_log_redaction()
    if removed:
        log.warning("Removed %s from the engine's environment; VoxPop reads keys only from "
                    "its key file.", ", ".join(removed))
    mode = "dev" if args.dev_no_auth else "fake" if args.fake else "real"
    log.info("VoxPop engine %s pid %d mode %s app home %s install home %s", config.VERSION,
             os.getpid(), mode, paths.app_home, paths.installs)
    secret = read_launcher_secret(sys.stdin.fileno()) if args.launcher_stdin else None   # 5
    extra: list[str] = []                                                        # 6
    if args.bind_wsl_ip:
        host = wsl_bind_host(eth0_ipv4())
        if host:
            extra.append(host)

    emit_starting("sweep", "Looking for an engine from an earlier run.")         # 7
    try:
        swept = lifecycle.sweep(paths, progress=lambda m: emit_starting("sweep", m))
    except lifecycle.StaleEngine as exc:
        raise StartupError("engine_running", exc.message) from exc

    lock = lifecycle.EngineLock(lifecycle.lock_path(paths))                      # 8
    try:
        lock.acquire()
    except lifecycle.EngineLockHeld as exc:
        raise StartupError("engine_running", "Another VoxPop engine of this app home is "
                           "running. Try again when it has stopped.") from exc
    db: Any = None
    try:
        lifecycle.write_pidfile(paths)
        emit_starting("database", "Opening the database.")                       # 9
        try:
            db = database.Database(paths.db_path,
                                   backups_dir=None if pending else paths.backups_dir)
            settings.ensure_db_uuid(db)
        except database.DatabaseError as exc:
            raise StartupError("db", str(exc)) from exc
        except sqlite3.Error as exc:
            raise StartupError("db", f"The database can't be opened ({type(exc).__name__}); "
                                     "the engine log has the details.") from exc
        if pending:                                                              # 10
            chosen = stored_library(db)
            if chosen is None:
                raise StartupError("library", "No library folder is set. Start VoxPop from its "
                                              "desktop icon, or pass --library.")
            paths = resolve_paths(args, chosen)
        lib = library.Library(paths)
        try:
            lib.ensure_dirs()
        except OSError as exc:
            raise StartupError("library", f"Cannot create the library's folders under "
                                          f"{paths.library_root}: {exc.strerror or exc}") from exc
        if db.migrated_from:                                         # 11
            emit_starting("migrate", f"Updated the database from schema v{db.migrated_from}.")
        emit_starting("recover", "Checking for interrupted work.")               # 12
        events = EventBus()
        try:
            report = recovery.recover(db, lib, publish=lambda n: events.publish("notice", n))
        except Exception as exc:
            log.exception("Recovery failed")
            raise StartupError("db", f"Recovering interrupted work failed "
                                     f"({type(exc).__name__}); the engine log has the details."
                               ) from exc
        emit_starting("gpu", "Checking the GPU lease.")                          # 13
        checks = gpu_checks(paths)
        # 14: the services. The queue always comes back paused (PLAN §9.5).
        lane_reason = report.pause_reason or "restart"
        for name, check in checks.items():
            if check["state"] == "failed":
                lane_reason = f"{name}_failed"
                log.warning("GPU start-up check %s failed: %s", name, check["reason"])
        # The GPU stack, the flow and its scheduler (engine-wiring); nothing starts yet.
        gpu = wiring.build(paths, db, lib, events, fake=bool(args.fake), checks=checks,
                           pause_reason=lane_reason, leftovers=swept.leftovers)
        auth = AuthManager(launcher_secret=secret, disabled=bool(args.dev_no_auth))
        token = secrets.token_urlsafe(32)
        redact.register_secret(token)
        engine = build_engine(paths, db, fake=bool(args.fake), auth=auth, events=events,
                              library=lib, recovery_report=report, gpu_startup=checks,
                              health_token=token, **gpu.parts())
        gpu.attach(engine)
        app = create_app(engine)
        emit_starting("listen", "Opening the port.")                             # 15
        port, sockets, ips = bind_sockets(args.candidates, extra)
        auth.set_port(port)
    except BaseException:
        if db is not None:
            try:
                db.close()
            except Exception:  # noqa: BLE001
                log.exception("Closing the database failed")
        lifecycle.remove_pidfile(paths)
        lock.release()
        raise
    return Started(args, paths, engine, app, lock, sockets, port, ips, token, checks, report)


# ---------------------------------------------------------------------------
# Serve (steps 16-18) and the minimal shutdown
# ---------------------------------------------------------------------------

def ready_payload(st: Started) -> dict[str, Any]:
    p = st.paths
    return {
        "port": st.port, "pid": os.getpid(), "version": config.VERSION, "api": ["1.0"],
        "fake": bool(st.args.fake), "dev_no_auth": bool(st.args.dev_no_auth), "ips": st.ips,
        "home": str(p.app_home), "models": str(p.models_dir),
        "lease_dir": str(p.lease_dir) if p.lease_dir else "",
        "library": str(p.library_root), "library_win": config.wsl_to_win(p.library_root),
        "library_source": p.library_source, "health_token": st.health_token}


async def background_maintenance(st: Started) -> None:
    """Step 18: the daily backup when it is due. A failure is a notice, never fatal."""
    eng = st.engine
    try:
        made = await asyncio.to_thread(backup.daily_backup, eng.db, st.paths.backups_dir,
                                       tmp_dir=st.paths.tmp_dir, app_version=config.VERSION)
        if made is not None:
            await asyncio.to_thread(settings.set_property, eng.db, "last_daily_backup",
                                    now_iso())
    except Exception as exc:  # noqa: BLE001
        log.exception("The daily backup failed")
        eng.events.publish("notice", {"level": "warn", "code": "daily_backup_failed",
                                      "message": f"The daily backup failed ({type(exc).__name__}). "
                                                 "The engine log has the details."})


EXIT_REASONS: Final = ("shutdown", "stdin_eof", "signal", "error")
HUNG_REMINDER_S: Final = 60.0       # §4.6 step 3: a reminder in the log while the engine waits
SETTLE_AFTER_EOF_S: Final = 125.0   # §10.4.7: a started teardown or settle still finishes
CPU_FINISH_S: Final = 10.0          # §4.6 step 2: CPU work in flight finishes if it can within this
STOPPING_MIN_GAP_S: Final = 1.0     # VP_STOPPING is printed at most once a second (§4.7)
POLL_S: Final = 0.1


def _gpu_parts(engine: Any) -> tuple[Any, Any, Any]:
    """(stack, arbiter, pool) from the engine's parts; any may be None (no GPU stack yet)."""
    stack = engine.parts.get("gpu_stack")
    arbiter = getattr(stack, "arbiter", None) or engine.parts.get("arbiter")
    return stack, arbiter, getattr(stack, "pool", None)


def stopping_payload(engine: Any, phase: str, *, now: float | None = None) -> dict[str, Any]:
    """§4.7's ``VP_STOPPING`` body from what the arbiter and the pool report right now."""
    _, arbiter, pool = _gpu_parts(engine)
    sections: list[dict[str, Any]] = []
    hung: list[dict[str, Any]] = []
    deadline: float | None = None
    flight = getattr(arbiter, "in_flight", None)
    if flight is not None:
        end = flight.since + flight.timeout_s
        sections.append({"host": flight.host, "command": flight.cmd,
                         "label": str(getattr(flight, "label", None) or flight.cmd)[:80],
                         "deadline_at": lease_mod.instant(end)})
        deadline = end
    for host in tuple(getattr(arbiter, "hosts_hung", ()) or ()):
        h = pool.hung(host) if pool is not None else None
        if h is None:
            continue
        hung.append({"host": host, "since": lease_mod.instant(h.since),
                     "bound_s": round(h.bound_s, 3)})
        end = h.since + h.bound_s * (1 + h.waits)       # Keep waiting adds one period
        deadline = end if deadline is None else max(deadline, end)
    return {"phase": phase, "deadline_at": None if deadline is None else lease_mod.instant(deadline),
            "sections": sections, "hung": hung}


def drain_seconds(engine: Any) -> float | None:
    """§10.4.7 ``drain_s``: the in-flight command's remaining timeout plus each live host's
    teardown timeout and the 120 s settle. None without a GPU stack."""
    stack, arbiter, pool = _gpu_parts(engine)
    if stack is None and arbiter is None:
        return None
    total = 0.0
    flight = getattr(arbiter, "in_flight", None)
    if flight is not None:
        total += max(0.0, flight.since + flight.timeout_s - time.time())
    try:
        for host in (pool.gpu_hosts() if pool is not None else ()):
            if pool.host_state(host) not in (None, "absent", "stopped"):
                total += pool.teardown_timeout(host) + 120.0
    except Exception:  # noqa: BLE001
        log.exception("Estimating the drain failed")
    return total


class Drain:
    """§4.6 steps 1-4 for one shutdown: stop admitting, finish the current line, wait out a hung
    host, then stop the hosts under the engine's hold. ``run()`` returns ``(left_running,
    wedged)``. Nothing here signals a process."""

    def __init__(self, engine: Any, *, poll_s: float = POLL_S, reminder_s: float = HUNG_REMINDER_S,
                 settle_after_eof_s: float = SETTLE_AFTER_EOF_S,
                 cpu_finish_s: float = CPU_FINISH_S) -> None:
        self.engine, self.poll_s = engine, poll_s
        self.reminder_s, self.settle_after_eof_s = reminder_s, settle_after_eof_s
        self.cpu_finish_s = cpu_finish_s
        self.left: list[dict[str, Any]] = []
        self._last: tuple[str, str] | None = None
        self._last_at = 0.0

    def _print(self, phase: str) -> None:
        payload = stopping_payload(self.engine, phase)
        key = (phase, json.dumps(payload, sort_keys=True))
        now = time.monotonic()
        if key == self._last:
            return
        if self._last is not None and self._last[0] == phase and now - self._last_at < STOPPING_MIN_GAP_S:
            return
        self._last, self._last_at = key, now
        emit("VP_STOPPING", payload)

    def _leave(self, host: str, pid: int | None) -> None:
        if not any(x["host"] == host for x in self.left):
            self.left.append({"host": host, "pid": pid})

    def _eof(self) -> bool:
        """stdin EOF, or the launcher's ``session_ending`` shutdown (Windows is signing out):
        stop waiting for commands in flight (§4.6, §10.4.7)."""
        if self.engine.stdin_eof.is_set():
            return True
        parts = getattr(self.engine, "parts", None) or {}
        return parts.get("shutdown_mode") == "session_ending"

    async def _sleep(self) -> None:
        await asyncio.sleep(self.poll_s)

    def stop_admitting(self) -> None:
        """Step 1: every lane pauses; queued work stays queued and comes back paused."""
        sched = self.engine.parts.get("scheduler")
        if sched is not None and not sched.paused:
            try:
                sched.pause("quit")
            except Exception:  # noqa: BLE001
                log.exception("Pausing the queue for shutdown failed")
        _, arbiter, _ = _gpu_parts(self.engine)
        if arbiter is not None:
            try:
                arbiter.pause("quit")
            except Exception:  # noqa: BLE001
                log.exception("Pausing the GPU lane for shutdown failed")

    async def finish_current_line(self) -> None:
        """Step 2: the command in flight runs to its end (and its take is saved)."""
        _, arbiter, pool = _gpu_parts(self.engine)
        if arbiter is None:
            return
        while getattr(arbiter, "in_flight", None) is not None and not self._eof():
            if tuple(getattr(arbiter, "hosts_hung", ()) or ()):
                return                                      # step 3 takes over
            self._print("draining")
            await self._sleep()

    async def wait_out_hung(self) -> None:
        """Step 3: wait for the owner's choice; stdin EOF leaves the host running."""
        _, arbiter, pool = _gpu_parts(self.engine)
        if arbiter is None or pool is None:
            return
        last_reminder = time.monotonic()
        while True:
            hung = [h for h in tuple(getattr(arbiter, "hosts_hung", ()) or ())
                    if pool.hung(h) is not None]
            flight = getattr(arbiter, "in_flight", None)
            if not hung and flight is None:
                return
            if flight is not None and not hung:             # it answered; back to step 2
                self._print("draining")
                await self._sleep()
                if self._eof():
                    self._abandon_inflight(arbiter)
                    return
                continue
            if self._eof():
                for h in hung:
                    rec = pool.hung(h)
                    self._leave(h, getattr(rec, "pid", None))
                log.warning("stdin closed while waiting on hung host(s) %s: left running", hung)
                return
            self._print("hung")
            if time.monotonic() - last_reminder >= self.reminder_s:
                last_reminder = time.monotonic()
                log.warning("Still waiting for the owner's choice on hung host(s): %s", hung)
            await self._sleep()

    def _abandon_inflight(self, arbiter: Any) -> None:
        flight = getattr(arbiter, "in_flight", None)
        if flight is not None:
            self._leave(flight.host, None)

    async def finish_work(self) -> None:
        """Step 2's tail: the work items still running (the take of the command that just
        ended, a CPU check) get up to ``cpu_finish_s``, never cancelled, before step 4 stops
        the hosts; none after stdin EOF. Items still queued in the arbiter stay queued."""
        sched = self.engine.parts.get("scheduler")
        shutdown = getattr(sched, "shutdown", None)
        if shutdown is None:
            return
        try:
            await shutdown(timeout=0.0 if self._eof() else self.cpu_finish_s)
        except Exception:  # noqa: BLE001 - the shutdown goes on either way
            log.exception("Finishing the running work failed")

    async def stop_hosts(self) -> bool:
        """Step 4: every other host gets ``shutdown`` under the engine's hold. Returns wedged."""
        stack, arbiter, pool = _gpu_parts(self.engine)
        if stack is None:
            return False
        self._print("stopping_hosts")
        abandon = bool(self.left) or getattr(arbiter, "in_flight", None) is not None
        task = asyncio.ensure_future(self._close_stack(stack, abandon))
        try:
            while not task.done():
                if self._eof():
                    await asyncio.wait({task}, timeout=self.settle_after_eof_s)
                    if not task.done():
                        log.error("A teardown was still running %.0f s after stdin closed",
                                  self.settle_after_eof_s)
                        task.cancel()
                    break
                await asyncio.wait({task}, timeout=self.poll_s)
        finally:
            if not task.done():
                task.cancel()
        if task.done() and not task.cancelled():
            exc = task.exception()
            if exc is not None:
                log.error("Stopping the hosts failed", exc_info=exc)
            else:
                for rec in task.result() or ():
                    self._leave(rec["host"], rec.get("pid"))
        wedged = getattr(pool, "wedged", None)       # HostPool's is a property
        return bool(wedged() if callable(wedged) else wedged)

    async def _close_stack(self, stack: Any, abandon: bool) -> list[dict[str, Any]]:
        if not abandon:
            return await stack.close()
        # A command is being abandoned: the arbiter would wait for it forever, so skip its close.
        await stack.sleep.close()
        await stack.procedure.close()
        left = await stack.pool.close()
        stack.lease.close()
        return left

    async def run(self) -> tuple[list[dict[str, Any]], bool]:
        self.stop_admitting()
        self._print("draining")
        await self.finish_current_line()
        await self.wait_out_hung()
        await self.finish_work()
        wedged = await self.stop_hosts()
        return self.left, wedged


async def serve(st: Started) -> tuple[str, list[dict[str, Any]], bool]:
    """Steps 16-18, then §4.6's shutdown. Returns (reason, left_running, wedged)."""
    import uvicorn

    class Server(uvicorn.Server):
        @contextlib.contextmanager
        def capture_signals(self) -> Any:      # the engine owns its signals (§4.5 step 16)
            yield

        def install_signal_handlers(self) -> None:
            pass

    engine = st.engine
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        loop.add_signal_handler(sig, engine.request_shutdown, "signal")
    try:
        faulthandler.register(signal.SIGUSR1, all_threads=True)
    except (AttributeError, ValueError, RuntimeError):  # pragma: no cover
        log.warning("SIGUSR1 stack dumps are not available")
    if st.args.launcher_stdin:
        threading.Thread(target=watch_lifeline, args=(sys.stdin.fileno(),
                         lambda: engine.request_shutdown("stdin_eof")),
                         name="vp-lifeline", daemon=True).start()
    engine.parts.setdefault("admin_drain", lambda: {
        "leased_sections": 1 if getattr(_gpu_parts(engine)[1], "in_flight", None) else 0,
        "bound_s": drain_seconds(engine)})
    gpu = engine.parts.get("gpu_wiring")
    if gpu is not None:
        await gpu.start()          # the trail, §10.9.9's start, the stack and the scheduler
    cfg = uvicorn.Config(st.app, log_config=None, access_log=False, lifespan="on",
                         timeout_graceful_shutdown=5)
    server = Server(cfg)
    serving = asyncio.create_task(server.serve(sockets=st.sockets))
    while not server.started and not serving.done():
        await asyncio.sleep(0.01)
    if serving.done():
        if gpu is not None:
            await gpu.shutdown()
        serving.result()
        raise StartupError("startup", "The server stopped before it was ready.")
    emit("VP_READY", ready_payload(st))                                          # 17
    maintenance = asyncio.create_task(background_maintenance(st))                # 18
    waiter = asyncio.create_task(engine.wait_for_shutdown())
    await asyncio.wait({serving, waiter}, return_when=asyncio.FIRST_COMPLETED)
    if serving.done() and not waiter.done():
        engine.request_shutdown("error")
    reason = engine.exit_reason or "shutdown"
    if reason not in EXIT_REASONS:      # the admin route's `launcher` and `session_ending`
        reason = "shutdown"
    left: list[dict[str, Any]] = []
    wedged = False
    try:
        left, wedged = await Drain(engine).run()                                 # 1-4
    except Exception:  # noqa: BLE001 - the shutdown goes on either way
        log.exception("The drain failed")
    emit("VP_STOPPING", {"phase": "closing", "deadline_at": None, "sections": [], "hung": []})
    engine.events.close()                                                        # 5
    server.should_exit = True
    await serving
    maintenance.cancel()
    waiter.cancel()
    return reason, left, wedged


def shutdown_engine(st: Started) -> None:
    """§4.6 step 5's tail: the database closes (checkpointing the WAL), the pidfile goes, the
    lock is released."""
    try:
        st.engine.db.close()
    except Exception:  # noqa: BLE001
        log.exception("Closing the database failed")
    lifecycle.remove_pidfile(st.paths)
    st.lock.release()


def main(argv: Sequence[str] | None = None) -> int:
    try:
        args = parse_args(sys.argv[1:] if argv is None else argv)
        if args.version:
            sys.stdout.write(f"voxpop {config.VERSION}\n")
            sys.stdout.flush()
            return 0
    except StartupError as exc:
        configure_logging(None)
        emit("VP_ERROR", {"code": exc.code, "message": exc.message})
        return 1
    st: Started | None = None
    try:
        st = start(args)
        reason, left, wedged = asyncio.run(serve(st))
    except StartupError as exc:
        if st is not None:
            shutdown_engine(st)
        emit("VP_ERROR", {"code": exc.code, "message": exc.message})
        return 1
    except Exception as exc:  # noqa: BLE001 - reported, never with the exception's text
        log.exception("Unexpected start-up failure")
        if st is not None:
            shutdown_engine(st)
        emit("VP_ERROR", {"code": "startup", "message":
             f"The engine failed to start ({type(exc).__name__}); the engine log has the details"})
        return 1
    shutdown_engine(st)
    for s in st.sockets:
        s.close()
    body: dict[str, Any] = {"reason": reason, "wedged": wedged}
    if left:
        body["left_running"] = left
    emit("VP_EXIT", body)
    return 1 if reason == "error" else 0


if __name__ == "__main__":
    sys.exit(main())
