"""Socket guard for tests and fake mode (SPEC §9.7.1).

Only loopback (127.0.0.0/8, ::1) and Unix sockets are allowed. Any other ``connect``,
``connect_ex`` or name lookup raises ``NetworkBlocked``. ``allow_addresses`` adds this
machine's own interface addresses (the ``own_addresses`` test fixture). A process started
with ``VOXPOP_NETGUARD=1`` calls ``install_from_env()`` first thing (SPEC §8.3 step 1).
"""
from __future__ import annotations

import ipaddress
import os
import socket
from typing import Any

ENV_VAR = "VOXPOP_NETGUARD"
_LOOKUP_OK = {"", "localhost", "0.0.0.0", "::"}


class NetworkBlocked(OSError):
    """A connection or lookup that leaves the loopback was refused."""


_allowed: set[str] = set()
_orig: dict[str, Any] = {}


def _host_ok(host: Any, *, lookup: bool = False) -> bool:
    if host is None:
        return True
    if isinstance(host, (bytes, bytearray)):
        host = bytes(host).decode("ascii", "replace")
    host = str(host).split("%", 1)[0]
    if host in _allowed:
        return True
    if lookup and host.lower() in _LOOKUP_OK:
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def _check_address(sock: socket.socket, address: Any) -> None:
    if sock.family == getattr(socket, "AF_UNIX", None):
        return
    if isinstance(address, tuple) and address:
        if _host_ok(address[0]):
            return
        raise NetworkBlocked(f"netguard: connection to {address[0]!r} blocked (loopback only)")
    raise NetworkBlocked(f"netguard: connection to {address!r} blocked (loopback only)")


def _check_lookup(host: Any) -> None:
    if not _host_ok(host, lookup=True):
        raise NetworkBlocked(f"netguard: lookup of {host!r} blocked (loopback only)")


def installed() -> bool:
    return bool(_orig)


def allow_addresses(*addresses: str) -> None:
    _allowed.update(addresses)


def reset_allowed() -> None:
    _allowed.clear()


def install() -> None:
    """Patch the socket module (idempotent)."""
    if _orig:
        return
    _orig.update(connect=socket.socket.connect, connect_ex=socket.socket.connect_ex,
                 getaddrinfo=socket.getaddrinfo, gethostbyname=socket.gethostbyname,
                 gethostbyname_ex=socket.gethostbyname_ex)

    def connect(self: socket.socket, address: Any) -> Any:
        _check_address(self, address)
        return _orig["connect"](self, address)

    def connect_ex(self: socket.socket, address: Any) -> Any:
        _check_address(self, address)
        return _orig["connect_ex"](self, address)

    def getaddrinfo(host: Any, *a: Any, **k: Any) -> Any:
        _check_lookup(host)
        return _orig["getaddrinfo"](host, *a, **k)

    def gethostbyname(host: Any) -> Any:
        _check_lookup(host)
        return _orig["gethostbyname"](host)

    def gethostbyname_ex(host: Any) -> Any:
        _check_lookup(host)
        return _orig["gethostbyname_ex"](host)

    socket.socket.connect = connect  # type: ignore[method-assign]
    socket.socket.connect_ex = connect_ex  # type: ignore[method-assign]
    socket.getaddrinfo = getaddrinfo  # type: ignore[assignment]
    socket.gethostbyname = gethostbyname  # type: ignore[assignment]
    socket.gethostbyname_ex = gethostbyname_ex  # type: ignore[assignment]


def uninstall() -> None:
    if not _orig:
        return
    socket.socket.connect = _orig["connect"]  # type: ignore[method-assign]
    socket.socket.connect_ex = _orig["connect_ex"]  # type: ignore[method-assign]
    socket.getaddrinfo = _orig["getaddrinfo"]
    socket.gethostbyname = _orig["gethostbyname"]
    socket.gethostbyname_ex = _orig["gethostbyname_ex"]
    _orig.clear()


def install_from_env(env: dict[str, str] | None = None) -> bool:
    """Install the guard when VOXPOP_NETGUARD=1. Returns whether it is installed."""
    env = os.environ if env is None else env
    if env.get(ENV_VAR) == "1":
        install()
    return installed()
