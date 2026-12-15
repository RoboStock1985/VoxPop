"""The server shim: how a supervised model server starts (SPEC §8.14, §10.3.9, §10.4.8).

A served engine (ZONOS3 now; vLLM-Omni or SGLang-Omni later) runs its own server, which can't
speak the worker protocol. Its supervisor, a host (§10.3.9), starts the server through this shim,
with ``pass_fds=(<n>,)`` and its cwd in the repo's ``engine/``::

    <env python> -s -m voxpop_engine.server_shim --home <app home> --host <key> --lease-fd <n> -- <server argv…>

The shim does §8.14's steps, then ``exec``s the server, which keeps the shim's pid:

1. ``setsid()``: the server leads its own session and process group, so teardown stops it as a
   group (PLAN §6 Rule 7). A shim that already leads its own group (its supervisor used
   ``start_new_session=True``) is accepted as it is.
2. SIGTERM, SIGINT, SIGPIPE and SIGXFSZ get their default actions back, unblocked, so the server
   can't inherit an ignored SIGTERM. Then ``PR_SET_PDEATHSIG`` is armed with SIGTERM, which
   survives ``exec``: a server whose supervisor dies is asked to stop, never killed. A supervisor
   that died before that (§8.3 step 5's race) means exit 1: the server never starts.
3. The ownership marker, ``VOXPOP_OWNER_HOME=<app home>`` and ``VOXPOP_OWNER_HOST=<key>``, goes
   into the server's environment for the start-up sweep (§10.4.8). ``VOXPOP_PARENT_PID`` there is
   the supervisor's pid, so the sweep's orphan rule holds for a server as it does for a host.
4. The lease fd is checked as a host checks it (§10.3.3, ``fstat`` and ``/proc/self/fd`` only) and
   kept open across ``exec``: the supervisor and the server share the engine's open file
   description (§10.3.9). The server holds a reference; nothing here calls ``flock``.
5. The server's environment is built from nothing by ``hostenv.build``, as every host's is
   (§5.4.5, §8.2): no keys or tokens. From the inherited environment (the supervisor's, which the
   engine built) it takes only what ``hostenv.build`` takes from the engine's (``USER``,
   ``LOGNAME``, ``VOXPOP_*``), plus the values of the per-environment settings that ``<key>``'s
   lock names (``host_env``, §14.8). The install home is ``VOXPOP_HOME``, else the app home.
6. ``exec``s the server, in its private ``HOME`` (never the repo), or exits 1 if it can't.

Every line it writes goes to stderr, redacted. A worker-side module (§8.15): the standard library
and ``voxpop_engine`` at module level.
"""
from __future__ import annotations

import argparse
import errno
import json
import os
import shlex
import shutil
import signal
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Final, NoReturn

from . import hostenv, registry
from . import protocol as P
from .backends import MODELS_ENV
from .config import REPO_DIR, Paths
from .credentials import is_credential_name
from .redact import redact_text

MODULE: Final = "voxpop_engine.server_shim"
OWNER_HOME_ENV: Final = "VOXPOP_OWNER_HOME"     # §8.14 step 3: the sweep's ownership marker
OWNER_HOST_ENV: Final = "VOXPOP_OWNER_HOST"
INSTALL_HOME_ENV: Final = "VOXPOP_HOME"         # §9.8.1: where envs/ is (config.default_paths)
EXIT_FAILED: Final = 1                          # §8.14 step 6
PR_GET_PDEATHSIG: Final = 2                     # <linux/prctl.h>
PDEATHSIG: Final = signal.SIGTERM               # asked to stop, never killed (PLAN §6 Rule 5)
# Back to their default actions, unblocked, before exec: an ignored or blocked SIGTERM would
# survive exec and defeat PDEATHSIG; Python itself ignores SIGPIPE and SIGXFSZ (which
# subprocess's ``restore_signals`` also undoes).
RESET_SIGNALS: Final = (signal.SIGTERM, signal.SIGINT, signal.SIGPIPE, signal.SIGXFSZ)
ENV_LOCKS_DIR: Final = REPO_DIR / "setup" / "envs"   # <env>/env.lock.json (§14.8)
LOG_NAME: Final = "server_shim"


class ShimError(Exception):
    """The server can't be started: the shim logs why and exits 1 (§8.14 step 6)."""


@dataclass(frozen=True)
class ShimArgs:
    home: Path              # the app home: absolute, normalised, an existing directory
    host: str               # the host key, which is also the environment's (envs/<key>/)
    lease_fd: int
    argv: tuple[str, ...]   # the server's command line, as given


def log(message: str) -> None:
    """One redacted line to stderr, which the supervisor copies into its log."""
    P.log_line(redact_text(f"{LOG_NAME} [{os.getpid()}]: {message}"))


# ---------------------------------------------------------------------------
# The command line
# ---------------------------------------------------------------------------

class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:      # exit 1 like every other failure, not 2
        raise ShimError(message)


def parse_args(argv: Sequence[str]) -> ShimArgs:
    """``--home <app home> --host <key> --lease-fd <n> -- <server argv…>``; ``ShimError`` if
    anything is missing or malformed. The lease fd itself is checked later (step 4)."""
    argv = list(argv)
    if "--" not in argv:
        raise ShimError("the server's command must follow '--'")
    cut = argv.index("--")
    opts, server = argv[:cut], tuple(argv[cut + 1:])
    parser = _Parser(prog=f"python -m {MODULE}", allow_abbrev=False)
    parser.add_argument("--home", required=True, help="the app home of the engine")
    parser.add_argument("--host", required=True, help="the host key, which names envs/<key>/")
    parser.add_argument("--lease-fd", required=True, help="the engine's lease OFD (pass_fds)")
    ns = parser.parse_args(opts)
    if not os.path.isabs(ns.home):
        raise ShimError(f"--home must be an absolute path, not {ns.home!r}")
    home = Path(os.path.normpath(ns.home))
    if not home.is_dir():
        raise ShimError(f"--home {str(home)!r} is not a directory")
    spec = registry.ENVIRONMENTS.get(ns.host)
    if spec is None or not spec.host:
        raise ShimError(f"--host {ns.host!r} is not a model environment's key (§1.1.4)")
    try:
        lease_fd = int(ns.lease_fd)
    except ValueError:
        raise ShimError(f"--lease-fd {ns.lease_fd!r} is not a file descriptor number") from None
    if lease_fd < 0:
        raise ShimError(f"--lease-fd {ns.lease_fd!r} is not a file descriptor number")
    if not server or not server[0]:
        raise ShimError("no server command follows '--'")
    return ShimArgs(home=home, host=ns.host, lease_fd=lease_fd, argv=server)


# ---------------------------------------------------------------------------
# Steps 1 and 2: the process group, signals and PDEATHSIG
# ---------------------------------------------------------------------------

def lead_own_group() -> str:
    """Step 1: ``setsid()``. ``setsid`` fails with EPERM in a process that already leads its
    group (a supervisor's ``start_new_session=True``); that is accepted. Returns how it went."""
    try:
        os.setsid()
    except PermissionError:
        if os.getpgrp() == os.getpid():
            return "already leads its own process group"
        raise ShimError("setsid() failed, and the shim doesn't lead its own process group") from None
    return "new session"


def reset_signals() -> None:
    """Step 2, first part: ``RESET_SIGNALS`` to their default actions, unblocked. Call it from
    the main thread, and only in the shim's own process."""
    for sig in RESET_SIGNALS:
        signal.signal(sig, signal.SIG_DFL)
    signal.pthread_sigmask(signal.SIG_UNBLOCK, RESET_SIGNALS)


def arm_pdeathsig(sig: int = PDEATHSIG) -> None:
    """Step 2: ``prctl(PR_SET_PDEATHSIG, sig)``, read back with ``PR_GET_PDEATHSIG``. Unlike a
    host, which still has stdin EOF, a server has no other way to learn its supervisor died, so a
    failure raises ``OSError`` and the shim exits 1."""
    import ctypes
    libc = ctypes.CDLL(None, use_errno=True)
    zero = ctypes.c_ulong(0)
    if libc.prctl(P.PR_SET_PDEATHSIG, ctypes.c_ulong(int(sig)), zero, zero, zero) != 0:
        err = ctypes.get_errno()
        raise OSError(err, f"prctl(PR_SET_PDEATHSIG): {os.strerror(err)}")
    armed = ctypes.c_int(0)
    if libc.prctl(PR_GET_PDEATHSIG, ctypes.byref(armed), zero, zero, zero) != 0:
        err = ctypes.get_errno()
        raise OSError(err, f"prctl(PR_GET_PDEATHSIG): {os.strerror(err)}")
    if armed.value != int(sig):
        raise OSError(errno.EINVAL, f"PDEATHSIG reads {armed.value} after arming {int(sig)}")


def _parent_of(pid: int, proc_root: Path) -> int | None:
    try:
        stat = (proc_root / str(pid) / "stat").read_text(encoding="utf-8", errors="replace")
        return int(stat.rsplit(")", 1)[1].split()[1])
    except (OSError, ValueError, IndexError):
        return None


def supervisor_gone(first_ppid: int, environ: Mapping[str, str], *, ppid: int | None = None,
                    proc_root: Path = Path("/proc")) -> str | None:
    """Why the supervisor is already gone, or None: §8.3 step 5's check, for a shim. Run it after
    PDEATHSIG is armed. ``first_ppid`` is ``getppid()`` read when the shim started.

    The supervisor is the shim's parent. It is gone when the parent is pid 1 or has changed since
    the shim started, or when ``VOXPOP_PARENT_PID`` names a process that is neither the parent
    nor the parent's parent: a reparenting to a subreaper, which only that pid reveals. The
    variable holds the supervisor's own pid, or the engine's when the supervisor passed its own
    environment on. Unset or not a pid, only the first two rules apply."""
    now = os.getppid() if ppid is None else ppid
    if 1 in (first_ppid, now):
        return "the shim's parent is pid 1"
    if now != first_ppid:
        return f"the shim's parent changed from pid {first_ppid} to pid {now}"
    expected = (environ.get(P.PARENT_PID_ENV) or "").strip()
    if not expected.isdigit():
        return None
    if int(expected) in (now, _parent_of(now, proc_root)):
        return None
    return (f"the shim's parent (pid {now}) is neither pid {expected} ({P.PARENT_PID_ENV}) "
            f"nor a child of it")


# ---------------------------------------------------------------------------
# Steps 3 to 5: the lease fd and the server's environment
# ---------------------------------------------------------------------------

def keep_lease_fd(fd: int) -> int:
    """Step 4: ``fd`` must be open on a regular ``nvidia0.lock`` (``protocol.check_lease_fd``);
    it is then made inheritable, so it survives ``exec``. Returns the fd."""
    try:
        number = P.check_lease_fd(fd, fake=False)
    except P.StartupError as exc:
        raise ShimError(str(exc)) from None
    os.set_inheritable(number, True)
    return number


def _absolute(value: str | None) -> Path | None:
    raw = (value or "").strip()
    return Path(os.path.normpath(raw)) if raw and os.path.isabs(raw) else None


def server_paths(home: Path, environ: Mapping[str, str]) -> Paths:
    """The roots ``hostenv.build`` reads: the app home (``--home``); the install home, which is
    the engine's ``VOXPOP_HOME`` when hosts inherited it, else the app home (as
    ``Paths.installs`` defaults); and the model cache, ``VOXPOP_MODELS`` (§8.2), else
    ``<app home>/models``."""
    return Paths(app_home=home, library_root=home,      # hostenv.build never reads the library
                 install_home=_absolute(environ.get(INSTALL_HOME_ENV)) or home,
                 models_root=_absolute(environ.get(MODELS_ENV)))


def lock_host_env_names(env: str, locks_dir: Path = ENV_LOCKS_DIR) -> list[str]:
    """The names of the per-environment settings ``env``'s lock gives its hosts (``host_env`` in
    ``setup/envs/<env>/env.lock.json``, §14.8). None when there is no lock or it has none."""
    try:
        doc = json.loads((locks_dir / env / "env.lock.json").read_bytes())
    except (OSError, ValueError):
        return []
    host_env = doc.get("host_env") if isinstance(doc, dict) else None
    return sorted(str(name) for name in host_env) if isinstance(host_env, dict) else []


def server_environment(paths: Paths, host: str, *, lease_fd: int, supervisor_pid: int,
                       inherited: Mapping[str, str],
                       locks_dir: Path = ENV_LOCKS_DIR) -> dict[str, str]:
    """Steps 3 and 5: the server's environment, built from nothing by ``hostenv.build`` for
    environment and host ``host``, as a host's is, plus the ownership marker.

    ``inherited`` is the supervisor's environment. Only ``USER``, ``LOGNAME`` and ``VOXPOP_*``
    come from it (as from the engine's for a host), plus the values of the names ``host``'s lock
    lists in ``host_env``, when the engine gave them to the supervisor. ``VOXPOP_LEASE_FD`` is the
    fd the server holds. Raises ``hostenv.EnvNotAllowed`` if a credential name would get in."""
    carried = {name: inherited[name] for name in lock_host_env_names(host, locks_dir)
               if name in inherited}
    extra = {**carried, P.LEASE_FD_ENV: str(lease_fd), OWNER_HOST_ENV: host}
    env = hostenv.build(paths, host, host, engine_environ=inherited, extra=extra,
                        engine_pid=supervisor_pid)
    env[OWNER_HOME_ENV] = str(paths.app_home)       # the marker always wins
    env[OWNER_HOST_ENV] = host
    return env


def credential_names(environ: Mapping[str, str]) -> list[str]:
    """The credential-named variables (§5.4.5) in ``environ``: never passed to a server."""
    return sorted(name for name in environ if is_credential_name(name))


# ---------------------------------------------------------------------------
# Step 6: exec
# ---------------------------------------------------------------------------

def resolve_program(program: str, path: str) -> str:
    """The server's executable as an absolute path. A name with a slash is taken as it is
    (relative to the shim's cwd); a bare name is looked up on the server's own ``PATH``."""
    if "/" in program:
        found = os.path.abspath(program)
    else:
        hit = shutil.which(program, path=path)
        if hit is None:
            raise ShimError(f"{program!r} is not on the server's PATH ({path})")
        found = os.path.abspath(hit)
    if not os.path.isfile(found) or not os.access(found, os.X_OK):
        raise ShimError(f"{found} is not an executable file")
    return found


def main(argv: Sequence[str] | None = None) -> int:
    """Steps 1-6, then ``exec``. Returns 1 (the exit code) only when the server can't start."""
    first_ppid = os.getppid()                   # the supervisor, read before anything else
    inherited = dict(os.environ)
    try:
        args = parse_args(sys.argv[1:] if argv is None else argv)
        how = lead_own_group()                                              # 1
        reset_signals()                                                     # 2
        arm_pdeathsig(PDEATHSIG)
        gone = supervisor_gone(first_ppid, inherited)
        if gone:
            raise ShimError(f"its supervisor is gone ({gone})")
        lease_fd = keep_lease_fd(args.lease_fd)                             # 4
        env = server_environment(server_paths(args.home, inherited), args.host,  # 3 and 5
                                 lease_fd=lease_fd, supervisor_pid=first_ppid,
                                 inherited=inherited)
        program = resolve_program(args.argv[0], env["PATH"])
    except (ShimError, hostenv.EnvNotAllowed, OSError) as exc:
        log(f"cannot start the server: {exc}")
        return EXIT_FAILED
    dropped = credential_names(inherited)
    if dropped:
        log(f"WARNING: not passing {', '.join(dropped)} to the server: keys and tokens never "
            f"reach a server (§5.4.5)")
    shown = shlex.join([program, *args.argv[1:]]).replace("\n", "\\n").replace("\r", "\\r")
    log(f"execs the {args.host} server ({how}; PDEATHSIG SIGTERM; lease fd {lease_fd}; "
        f"supervisor pid {first_ppid}): {shown}")
    try:
        os.chdir(env["HOME"])        # the private HOME hostenv.build made, never the repo
        os.execve(program, list(args.argv), env)                            # 6
    except OSError as exc:
        log(f"cannot start the server: exec {program}: {exc}")
    return EXIT_FAILED


if __name__ == "__main__":
    sys.exit(main())
