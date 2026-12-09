"""``python -m voxpop_engine``: the engine process (SPEC §4).

M0 scope (unit ``main-cli``): the command line (§4.1), the ``VP_*`` stdout protocol (§4.7), the
launcher secret (§4.5 step 5), port candidates and socket binding (§4.1, step 15). Start-up
(sweep, lock, database, library, recover, GPU checks) and shutdown are stubs until the units
``engine-startup`` and ``engine-shutdown`` replace ``run_engine`` and ``startup_steps``.

Machine-readable lines go to stdout; logs go to stderr and ``<app home>/logs/engine.log``.
"""
from __future__ import annotations

import argparse
import datetime
import errno
import fcntl
import ipaddress
import json
import logging
import logging.handlers
import os
import secrets
import signal
import socket
import struct
import sys
import threading
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any, Final, NoReturn

from . import config
from .auth import check_launcher_secret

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
        try:
            sys.stdout.write(line.decode("utf-8"))
            sys.stdout.flush()
            return True
        except (OSError, ValueError) as exc:
            if not _emit_failed:
                _emit_failed = True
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
# Run (stubs until engine-startup / engine-shutdown)
# ---------------------------------------------------------------------------

def run_engine(args: argparse.Namespace, paths: config.Paths, port: int,
               sockets: list[socket.socket], ips: list[str], health_token: str,
               stop: threading.Event, reason: list[str]) -> str:
    """STUB (engine-startup/engine-shutdown replace it): print VP_READY, wait for a stop
    request, print VP_STOPPING and return the exit reason."""
    win = config.wsl_to_win(paths.library_root)
    emit("VP_READY", {
        "port": port, "pid": os.getpid(), "version": config.VERSION, "api": ["1.0"],
        "fake": bool(args.fake), "dev_no_auth": bool(args.dev_no_auth), "ips": ips,
        "home": str(paths.app_home), "models": str(paths.models_dir),
        "lease_dir": str(paths.lease_dir) if paths.lease_dir else "",
        "library": str(paths.library_root), "library_win": win,
        "library_source": paths.library_source, "health_token": health_token})
    while not stop.wait(0.2):
        pass
    emit("VP_STOPPING", {"phase": "closing", "deadline_at": None, "sections": [], "hung": []})
    for s in sockets:
        s.close()
    return reason[0] if reason else "shutdown"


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
    try:
        return _start(args)
    except StartupError as exc:
        emit("VP_ERROR", {"code": exc.code, "message": exc.message})
        return 1
    except Exception as exc:  # noqa: BLE001 - reported, never with the exception's text
        log.exception("Unexpected start-up failure")
        emit("VP_ERROR", {"code": "startup", "message":
             f"The engine failed to start ({type(exc).__name__}); the engine log has the details"})
        return 1


def _start(args: argparse.Namespace) -> int:
    try:
        paths = config.default_paths(args.library, args.home, fake=args.fake,
                                     default_library=args.default_library)
    except config.ConfigError as exc:
        raise StartupError(exc.code, exc.message) from exc
    for d in (paths.app_home / "db", paths.log_dir, paths.tmp_dir, paths.work_dir,
              paths.app_home / "cache"):
        d.mkdir(parents=True, exist_ok=True)
    secrets_dir = paths.app_home / "secrets"
    secrets_dir.mkdir(parents=True, exist_ok=True)
    os.chmod(secrets_dir, 0o700)
    configure_logging(paths.log_dir)
    mode = "dev" if args.dev_no_auth else "fake" if args.fake else "real"
    log.info("VoxPop engine %s pid %d mode %s app home %s install home %s", config.VERSION,
             os.getpid(), mode, paths.app_home, paths.installs)
    if args.launcher_stdin:
        read_launcher_secret(sys.stdin.fileno())
    emit_starting("listen", None)
    extra: list[str] = []
    if args.bind_wsl_ip:
        host = wsl_bind_host(eth0_ipv4())
        if host:
            extra.append(host)
    port, sockets, ips = bind_sockets(args.candidates, extra)
    stop, reason = threading.Event(), []

    def request(why: str) -> None:
        if not reason:
            reason.append(why)
        stop.set()

    for sig in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        signal.signal(sig, lambda *_: request("signal"))
    if args.launcher_stdin:
        threading.Thread(target=watch_lifeline, args=(sys.stdin.fileno(),
                         lambda: request("stdin_eof")), name="vp-lifeline", daemon=True).start()
    token = secrets.token_urlsafe(32)
    why = run_engine(args, paths, port, sockets, ips, token, stop, reason)
    emit("VP_EXIT", {"reason": why, "wedged": False})
    return 0


if __name__ == "__main__":
    sys.exit(main())
