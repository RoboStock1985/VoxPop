"""GPU lease v1: the directory, the lock file's identity, the notes, the holder, and the locking.

SPEC §10.2 (files and formats), §10.3 (locking semantics), §10.12 (constants) and §11.3 C1-C6,
C10. Standard library only, so hosts, tools and the conformance script can use it without the
engine.

The lease is an exclusive ``flock`` on ``L/nvidia0.lock``, taken through an open file description
(OFD). VoxPop and the sister app (app id ``lyrebird``) share it, so the card runs one app's GPU
section at a time. The lock is the truth; the holder and waiter notes are advisory.

This module covers:

* the directory: the real one from the password database, never ``$HOME`` (C1); the fake one from
  ``VOXPOP_GPU_LEASE_DIR`` or ``<app home>/tmp/fake-gpu-lease/``, which must never be the real one
  (C10);
* start-up checks 1-4 (§10.2.2) and the lease identity ``(st_dev, st_ino)``;
* holder and waiter notes: atomic writes (``.part``, fsync, rename), and reads that ignore a note
  that isn't valid or live (C2); the holder note is written after acquiring and deleted before
  releasing (C4);
* the holder from ``/proc/locks``, confirmed through ``/proc/<pid>/fdinfo``, and found by an
  fdinfo scan when ``/proc/locks`` hides the lock (its taker has died). Identification only
  reads ``/proc``; it never signals a process;
* a guard that makes any opening of the real lease directory fail, for tests and fake runs (C10);
* the locking (§10.3.1-§10.3.7): one OFD per host (C3); waits that poll ``LOCK_EX | LOCK_NB``
  with the waiter note, on their own ``vp-lease`` thread, and end at once when cancelled (C6);
  release (holder note deleted, then ``LOCK_UN``); and turn-taking, which yields to another app's
  live waiter note for at most 2.0 s after a release, so the apps alternate (C5).

The lease log (§10.10.4) is written by its caller from ``WaitResult`` and ``release``'s
``held_s``; the guard and admission (§10.8.1, §10.7.3) run after ``acquire`` returns.
"""
from __future__ import annotations

import errno
import fcntl
import json
import logging
import math
import os
import re
import secrets
import stat
import sys
import threading
import time
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Final

log = logging.getLogger(__name__)

APP: Final = "voxpop"
SISTER_APP: Final = "lyrebird"
SISTER_MODULE: Final = "lyrebird_engine"
ENGINE_MODULE: Final = "voxpop_engine"

LEASE_DIR_ENV: Final = "VOXPOP_GPU_LEASE_DIR"
REAL_LEASE_PARTS: Final = (".local", "state", "gpu-lease")
FAKE_LEASE_PARTS: Final = ("tmp", "fake-gpu-lease")
LOCK_NAME: Final = "nvidia0.lock"
HOLDER_NAME: Final = "nvidia0.holder.json"
NOTE_VERSION: Final = 1
NOTE_MAX_BYTES: Final = 4096
TEXT_MAX: Final = 40
PART_STALE_S: Final = 600.0
# §10.12, the locking constants (none is a setting).
POLL_START_S: Final = 0.1          # §10.3.4: the sleep after a wait's first failed try,
POLL_GROWTH: Final = 1.5           # growing x1.5 after each failure
POLL_MAX_S: Final = 1.0            # to at most 1.0 s: half the turn-taking window
HOLDER_RECHECK_S: Final = 1.0      # re-identify the holder while waiting
TURN_WINDOW_S: Final = 2.0         # §10.3.7: after a release, yield to another app's waiter
TURN_CHECK_S: Final = 0.1          # note for at most this long, checking this often
CANCEL_WITHIN_S: Final = 1.1       # C6: a cancelled wait ends within this (here: at once)
WAIT_THREAD: Final = "vp-lease"    # every wait runs on its own thread of this name
WAIT_OUTCOMES: Final = ("acquired", "cancelled", "withdrawn", "timeout")
ALLOWED_FILESYSTEMS: Final = frozenset({"ext4", "xfs", "btrfs", "tmpfs"})
VOXPOP_PURPOSES: Final = ("load", "voice.prepare", "tts.generate", "asr.transcribe", "unload",
                          "teardown", "settle", "guard_check", "canary", "probe")
PROC: Final = Path("/proc")

APP_RE: Final = re.compile(r"^[a-z][a-z0-9-]{0,39}$")
_WAITER_RE: Final = re.compile(r"^nvidia0\.wait\.([a-z][a-z0-9-]{0,39})\.json$")
_PART_RE: Final = re.compile(
    r"^nvidia0\.(?:holder|wait\.[a-z][a-z0-9-]{0,39})\.json\.[0-9a-f]{8}\.part$")
_INSTANT_RE: Final = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z$")

# §10.3.2: every later open of the lock file. Start-up check 3 adds O_CREAT (never O_TRUNC or
# O_EXCL), so two apps creating it at once get the same file.
LOCK_OPEN_FLAGS: Final = os.O_RDWR | os.O_CLOEXEC | os.O_NOFOLLOW

REPLACED_NOTICE: Final = (
    "The GPU lease file was replaced while VoxPop was running, so VoxPop and LyreBird may no "
    "longer be sharing it. Quit both apps, then start them again.")


# ---------------------------------------------------------------------------
# Errors
# ---------------------------------------------------------------------------

class LeaseError(Exception):
    """Base of the lease errors. ``code`` names how the caller reports it."""
    code = "lease_problem"

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class LeaseRefused(LeaseError):
    """A lease-directory rule refuses start-up (``VP_ERROR`` code ``startup``, SPEC §4)."""
    code = "startup"


class LeaseProblem(LeaseError):
    """A start-up check (1-4, §10.2.2) failed. The GPU lane pauses with ``pause_reason =
    lease_problem`` and shows ``notice``; no GPU work runs until the owner resumes."""
    code = "lease_problem"

    def __init__(self, check: int, message: str, notice: str | None = None) -> None:
        super().__init__(message)
        self.check = check
        self.notice = notice or message


class RealLeaseDirTouched(LeaseError):
    """A guarded process tried to open or change the real lease directory (C10).

    Deliberately not an ``OSError``, so code that tolerates I/O errors can't swallow it."""
    code = "startup"


# ---------------------------------------------------------------------------
# The lease directory (§10.2.1; C1, C10)
# ---------------------------------------------------------------------------

def real_lease_dir() -> Path:
    """``<pw_dir>/.local/state/gpu-lease``. The home comes from the password database, never
    ``$HOME`` or ``XDG_STATE_HOME``, so every app resolves the same directory (C1)."""
    import pwd
    return Path(pwd.getpwuid(os.getuid()).pw_dir).joinpath(*REAL_LEASE_PARTS)


def _inside(path: str, root: str) -> bool:
    return path == root or path.startswith(root.rstrip("/") + "/")


def _same_inode(a: Path, b: Path) -> bool:
    try:
        sa, sb = os.stat(a), os.stat(b)
    except OSError:
        return False
    return (sa.st_dev, sa.st_ino) == (sb.st_dev, sb.st_ino)


def is_real_lease_dir(path: str | Path) -> bool:
    """Does ``path`` resolve to (or lie inside) the real lease directory?

    Same ``realpath``, the same directory inode (a bind mount), or a lock file that is the real
    one (a hard link). Uses ``stat`` and ``lstat`` only: the real directory is never opened.
    """
    real = real_lease_dir()
    forms = {os.path.normpath(path), os.path.realpath(path)}
    roots = {os.path.normpath(real), os.path.realpath(real)}
    if any(_inside(f, r) for f in forms for r in roots):
        return True
    return _same_inode(Path(path), real) or _same_inode(Path(path) / LOCK_NAME, real / LOCK_NAME)


def resolve_lease_dir(*, fake: bool, app_home: str | Path | None = None,
                      env: Mapping[str, str] | None = None) -> Path:
    """The lease directory ``L`` by §10.2.1's table. Raises ``LeaseRefused`` (``startup``).

    Real mode: the password-database path; ``VOXPOP_GPU_LEASE_DIR`` set at all is refused, because
    a real engine on a private lease would stop sharing the card without anyone seeing it.
    Fake mode: ``VOXPOP_GPU_LEASE_DIR`` if set, else ``<app home>/tmp/fake-gpu-lease``; a path
    that resolves to the real directory is refused.
    """
    env = os.environ if env is None else env
    if not fake:
        if LEASE_DIR_ENV in env:
            raise LeaseRefused(f"{LEASE_DIR_ENV} must not be set in real mode: a real engine on a "
                               "private lease would stop sharing the GPU.")
        return real_lease_dir()
    raw = env.get(LEASE_DIR_ENV)
    if raw:
        if not os.path.isabs(raw):
            raise LeaseRefused(f"{LEASE_DIR_ENV} must be an absolute path, got {raw!r}.")
        path = Path(os.path.normpath(raw))
    else:
        if app_home is None or not os.path.isabs(app_home):
            raise LeaseRefused("Fake mode needs an absolute app home for its lease directory.")
        path = Path(os.path.normpath(Path(app_home).joinpath(*FAKE_LEASE_PARTS)))
    if is_real_lease_dir(path):
        raise LeaseRefused("Fake mode must not use the real GPU lease directory.")
    return path


# ---------------------------------------------------------------------------
# The guard (C10): an audit hook that refuses any opening of a forbidden directory
# ---------------------------------------------------------------------------

# Audited events that name a path, and which arguments hold it (``os.symlink``: the new link).
_GUARD_EVENTS: Final[dict[str, tuple[int, ...]]] = {
    "open": (0,), "os.mkdir": (0,), "os.rmdir": (0,), "os.remove": (0,), "os.rename": (0, 1),
    "os.chmod": (0,), "os.chown": (0,), "os.link": (0, 1), "os.symlink": (1,),
    "os.truncate": (0,), "os.utime": (0,), "os.listdir": (0,), "os.scandir": (0,),
    "os.chdir": (0,), "os.chflags": (0,), "os.getxattr": (0,), "os.listxattr": (0,),
    "os.removexattr": (0,), "os.setxattr": (0,), "shutil.rmtree": (0,),
    "shutil.copyfile": (0, 1), "shutil.copytree": (0, 1), "shutil.move": (0, 1),
    "glob.glob": (0,), "glob.glob/2": (0,),
}
_guard_roots: list[tuple[str, str]] = []   # (normpath, realpath) of each forbidden directory
_guard_hits: list[str] = []
_guard_installed = False
_guard_lock = threading.Lock()
_guard_local = threading.local()


def _guard_path(value: object) -> str | None:
    if not isinstance(value, (str, bytes, os.PathLike)):
        return None   # an fd or None: no path to check
    try:
        text = os.fsdecode(value)
        return text if os.path.isabs(text) else os.path.join(os.getcwd(), text)
    except (OSError, TypeError, ValueError):
        return None


def _audit(event: str, args: tuple[Any, ...]) -> None:
    if not _guard_roots:
        return
    indexes = _GUARD_EVENTS.get(event)
    if indexes is None or getattr(_guard_local, "busy", False):
        return
    _guard_local.busy = True
    try:
        for index in indexes:
            path = _guard_path(args[index]) if index < len(args) else None
            if path is None:
                continue
            forms = (os.path.normpath(path), os.path.realpath(path))
            for lexical, resolved in tuple(_guard_roots):
                if any(_inside(f, lexical) or _inside(f, resolved) for f in forms):
                    _guard_hits.append(f"{event} {path}")
                    raise RealLeaseDirTouched(
                        f"{event} on {path}: no test or fake-mode run may open the real GPU lease "
                        f"directory {lexical} (SPEC §11.3 C10).")
    finally:
        _guard_local.busy = False


def forbid_paths(*roots: str | Path) -> None:
    """Make every audited open or change under these directories raise ``RealLeaseDirTouched``.

    The check runs before the operation, so a refused open never reaches the directory."""
    global _guard_installed
    with _guard_lock:
        for root in roots:
            pair = (os.path.normpath(root), os.path.realpath(root))
            if pair not in _guard_roots:
                _guard_roots.append(pair)
        if not _guard_installed:
            sys.addaudithook(_audit)
            _guard_installed = True


def forbid_real_lease_dir() -> Path:
    """Arm the guard on the real lease directory: tests, and every fake-mode process, call it
    first (C10). Returns the directory."""
    real = real_lease_dir()
    forbid_paths(real)
    return real


def allow_paths(*roots: str | Path) -> None:
    """Disarm the guard for these directories (all of them when none are given)."""
    with _guard_lock:
        if not roots:
            _guard_roots.clear()
            return
        drop = {os.path.normpath(r) for r in roots}
        _guard_roots[:] = [pair for pair in _guard_roots if pair[0] not in drop]


def forbidden_roots() -> list[str]:
    return [lexical for lexical, _ in _guard_roots]


def guard_hits() -> list[str]:
    """Every refused operation so far, ``"<event> <path>"``, even if the caller swallowed it."""
    return list(_guard_hits)


def clear_guard_hits() -> None:
    _guard_hits.clear()


# ---------------------------------------------------------------------------
# Filesystems, instants and processes
# ---------------------------------------------------------------------------

_OCTAL_RE: Final = re.compile(r"\\([0-7]{3})")


def _unescape_mount(field: str) -> str:
    return _OCTAL_RE.sub(lambda m: chr(int(m.group(1), 8)), field)


def filesystem_type(path: str | Path, *,
                    mountinfo: Path = PROC / "self" / "mountinfo") -> str | None:
    """The type of the filesystem holding ``path`` (which need not exist yet), from mountinfo:
    the longest mount point containing its ``realpath``; the last of stacked mounts wins."""
    target = os.path.realpath(path)
    best, best_len = None, -1
    for line in Path(mountinfo).read_text(encoding="utf-8", errors="replace").splitlines():
        left, sep, right = line.partition(" - ")
        fields, tail = left.split(), right.split()
        if not sep or len(fields) < 5 or not tail:
            continue
        mount_point = _unescape_mount(fields[4])
        if _inside(target, mount_point) and len(mount_point) >= best_len:
            best, best_len = tail[0], len(mount_point)
    return best


def instant(ts: float | None = None) -> str:
    """UTC ISO-8601 with milliseconds and ``Z``, 24 characters (SPEC §1.3)."""
    t = datetime.fromtimestamp(time.time() if ts is None else ts, tz=timezone.utc)
    return t.strftime("%Y-%m-%dT%H:%M:%S.") + f"{t.microsecond // 1000:03d}Z"


def parse_instant(value: object) -> str | None:
    """An instant with an explicit offset, normalised to the 24-character UTC form; else None."""
    if not isinstance(value, str):
        return None
    try:
        t = datetime.fromisoformat(value)
        if t.tzinfo is None:
            return None
        t = t.astimezone(timezone.utc)
    except (ValueError, OverflowError):
        return None
    return t.strftime("%Y-%m-%dT%H:%M:%S.") + f"{t.microsecond // 1000:03d}Z"


def _stat_fields(pid: int, proc_root: Path) -> list[str]:
    """Fields of ``/proc/<pid>/stat`` after the command name, so index 0 is field 3 (state)."""
    raw = (proc_root / str(pid) / "stat").read_bytes().decode("ascii", "replace")
    return raw[raw.rindex(")") + 2:].split()


def start_ticks(pid: int, proc_root: Path = PROC) -> int | None:
    """Field 22 (``starttime``) of ``/proc/<pid>/stat``: guards against pid reuse."""
    try:
        return int(_stat_fields(pid, proc_root)[19])
    except (OSError, ValueError, IndexError):
        return None


def process_matches(pid: int, ticks: int, proc_root: Path = PROC) -> bool:
    """Is ``pid`` alive (not a zombie) and the same process (same start ticks)?"""
    try:
        fields = _stat_fields(pid, proc_root)
        return fields[0] not in ("Z", "X") and int(fields[19]) == ticks
    except (OSError, ValueError, IndexError):
        return False


# ---------------------------------------------------------------------------
# Notes (§10.2.3, §10.2.4)
# ---------------------------------------------------------------------------

def _is_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


@dataclass(frozen=True)
class Note:
    """A holder note (``host`` set) or a waiter note (``host`` None)."""
    app: str
    pid: int
    pid_start_ticks: int
    purpose: str
    since: str
    host: str | None = None

    @property
    def is_holder(self) -> bool:
        return self.host is not None

    def fields(self) -> dict[str, Any]:
        out: dict[str, Any] = {"v": NOTE_VERSION, "app": self.app, "pid": self.pid,
                               "pid_start_ticks": self.pid_start_ticks}
        if self.host is not None:
            out["host"] = self.host
        out["purpose"] = self.purpose
        out["since"] = self.since
        return out

    def to_bytes(self) -> bytes:
        """What a v1 writer writes: exactly these fields, in this order, as one line of JSON
        with no newline (so a byte fixture survives any checkout's line-ending conversion)."""
        check_writable(self)
        return json.dumps(self.fields()).encode("utf-8")


def _check_text(value: object, what: str) -> None:
    if not isinstance(value, str) or not 1 <= len(value) <= TEXT_MAX:
        raise ValueError(f"{what} must be 1-{TEXT_MAX} characters, got {value!r}.")


def check_writable(note: Note) -> None:
    """Raise ValueError unless ``note`` follows the v1 writer rules."""
    if not isinstance(note.app, str) or not APP_RE.match(note.app):
        raise ValueError(f"app must match {APP_RE.pattern}, got {note.app!r}.")
    if not _is_int(note.pid) or note.pid <= 0:
        raise ValueError(f"pid must be a positive integer, got {note.pid!r}.")
    if not _is_int(note.pid_start_ticks) or note.pid_start_ticks < 0:
        raise ValueError(f"pid_start_ticks must be a non-negative integer, got "
                         f"{note.pid_start_ticks!r}.")
    _check_text(note.purpose, "purpose")
    if note.host is not None:
        _check_text(note.host, "host")
    if not isinstance(note.since, str) or not _INSTANT_RE.match(note.since):
        raise ValueError(f"since must be a 24-character UTC instant, got {note.since!r}.")


def parse_note(data: bytes, *, holder: bool) -> Note | None:
    """A note from its bytes, or None when it must be ignored.

    Ignored: larger than 4 KiB, not valid JSON, not an object, ``v`` other than 1, or a field a
    reader needs that is missing or of the wrong type. Unknown fields are ignored (§1.4.2), and
    ``host`` and ``purpose`` are cut to 40 characters for display.
    """
    if len(data) > NOTE_MAX_BYTES:
        return None
    try:
        obj = json.loads(data)
    except (ValueError, RecursionError):   # RecursionError: deeply nested garbage
        return None
    if not isinstance(obj, dict) or not _is_int(obj.get("v")) or obj["v"] != NOTE_VERSION:
        return None
    app, pid, ticks = obj.get("app"), obj.get("pid"), obj.get("pid_start_ticks")
    purpose, since, host = obj.get("purpose"), parse_instant(obj.get("since")), obj.get("host")
    if not isinstance(app, str) or not APP_RE.match(app):
        return None
    if not _is_int(pid) or pid <= 0 or not _is_int(ticks) or ticks < 0:
        return None
    if not isinstance(purpose, str) or since is None:
        return None
    if holder and not isinstance(host, str):
        return None
    return Note(app=app, pid=pid, pid_start_ticks=ticks, purpose=purpose[:TEXT_MAX], since=since,
                host=host[:TEXT_MAX] if holder else None)


def read_note(path: str | Path, *, holder: bool) -> Note | None:
    """Read and parse one note; None when missing, unreadable, not a regular file or invalid."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_CLOEXEC | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError:
        return None
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or st.st_size > NOTE_MAX_BYTES:
            return None
        data = os.read(fd, NOTE_MAX_BYTES + 1)
    except OSError:
        return None
    finally:
        os.close(fd)
    return parse_note(data, holder=holder)


def holder_note_path(directory: str | Path) -> Path:
    return Path(directory) / HOLDER_NAME


def waiter_note_path(directory: str | Path, app: str = APP) -> Path:
    if not APP_RE.match(app):
        raise ValueError(f"Bad app id {app!r}.")
    return Path(directory) / f"nvidia0.wait.{app}.json"


def _unlink_quietly(path: Path) -> None:
    try:
        os.unlink(path)
    except OSError:
        pass


def write_atomic(directory: str | Path, name: str, data: bytes) -> None:
    """Write ``directory/name`` through ``<name>.<8 hex>.part``: 0600, fsynced, then renamed
    into place (§1.8.8)."""
    directory = Path(directory)
    part = directory / f"{name}.{secrets.token_hex(4)}.part"
    fd = os.open(part, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_CLOEXEC | os.O_NOFOLLOW, 0o600)
    try:
        view = memoryview(data)
        while view:
            view = view[os.write(fd, view):]
        os.fsync(fd)
    except BaseException:
        os.close(fd)
        _unlink_quietly(part)
        raise
    os.close(fd)
    try:
        os.replace(part, directory / name)
    except BaseException:
        _unlink_quietly(part)
        raise


def write_holder_note(directory: str | Path, note: Note) -> None:
    """Only the holder writes it, right after acquiring (a draining host writes its own pid)."""
    if not note.is_holder:
        raise ValueError("A holder note needs a host.")
    write_atomic(directory, HOLDER_NAME, note.to_bytes())


def write_waiter_note(directory: str | Path, note: Note) -> None:
    """Each app writes only its own waiter note."""
    if note.is_holder:
        raise ValueError("A waiter note has no host.")
    write_atomic(directory, waiter_note_path(directory, note.app).name, note.to_bytes())


def delete_holder_note(directory: str | Path) -> bool:
    """Only the holder deletes it, while still holding: right before releasing."""
    try:
        os.unlink(holder_note_path(directory))
        return True
    except FileNotFoundError:
        return False


def delete_waiter_note(directory: str | Path, app: str = APP) -> bool:
    try:
        os.unlink(waiter_note_path(directory, app))
        return True
    except FileNotFoundError:
        return False


def read_holder_note(directory: str | Path) -> Note | None:
    return read_note(holder_note_path(directory), holder=True)


def read_waiter_notes(directory: str | Path) -> list[Note]:
    """Every valid waiter note, whatever its app; a note whose ``app`` differs from the app in
    its file name is ignored."""
    try:
        names = sorted(os.listdir(directory))
    except OSError:
        return []
    notes = []
    for name in names:
        m = _WAITER_RE.match(name)
        if m:
            note = read_note(Path(directory) / name, holder=False)
            if note is not None and note.app == m.group(1):
                notes.append(note)
    return notes


def remove_stale_parts(directory: str | Path, *, now: float | None = None,
                       max_age_s: float = PART_STALE_S) -> list[str]:
    """Delete note ``.part`` files older than 10 minutes (either app may); returns their names.
    Nothing else in the directory is touched, least of all the lock file."""
    now = time.time() if now is None else now
    removed: list[str] = []
    try:
        with os.scandir(directory) as it:
            entries = [e for e in it if _PART_RE.match(e.name)]
    except OSError:
        return removed
    for entry in entries:
        try:
            st = entry.stat(follow_symlinks=False)
            if not stat.S_ISREG(st.st_mode) or now - st.st_mtime <= max_age_s:
                continue
            os.unlink(entry.path)
        except OSError:
            continue
        removed.append(entry.name)
    if removed:
        log.info("Removed %d stale lease note part file(s) from %s: %s", len(removed), directory,
                 ", ".join(removed))
    return removed


# ---------------------------------------------------------------------------
# The holder (§10.3.8)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class LockLine:
    """One line of ``/proc/locks`` (or a ``lock:`` line of fdinfo)."""
    kind: str       # FLOCK, POSIX, OFDLCK, LEASE, DELEG, ...
    access: str     # WRITE, READ or UNLCK
    pid: int        # the taker; -1 for OFD locks. Once the taker has died, fdinfo shows 0 and
                    # /proc/locks hides the line (or shows a process that reused the pid)
    dev: int        # os.makedev(major, minor): comparable with st_dev
    ino: int
    blocked: bool   # a "->" line: a request waiting for the lock, not a holder


def parse_lock_line(text: str) -> LockLine | None:
    """``"3: FLOCK  ADVISORY  WRITE 4242 08:30:1234 0 EOF"``; major and minor are hex."""
    tokens = text.split()
    if len(tokens) < 2 or not tokens[0].endswith(":"):
        return None
    blocked = tokens[1] == "->"
    rest = tokens[2:] if blocked else tokens[1:]
    if len(rest) < 5:
        return None
    parts = rest[4].split(":")
    if len(parts) != 3:
        return None
    try:
        dev = os.makedev(int(parts[0], 16), int(parts[1], 16))
        return LockLine(kind=rest[0], access=rest[2], pid=int(rest[3]), dev=dev,
                        ino=int(parts[2]), blocked=blocked)
    except ValueError:
        return None


def parse_proc_locks(text: str) -> list[LockLine]:
    return [line for line in map(parse_lock_line, text.splitlines()) if line is not None]


def is_lease_line(line: LockLine, identity: tuple[int, int]) -> bool:
    """A held exclusive ``flock`` on the lease identity."""
    return (line.kind == "FLOCK" and line.access == "WRITE" and not line.blocked
            and (line.dev, line.ino) == identity)


def find_lease_lock(identity: tuple[int, int], proc_root: Path = PROC) -> LockLine | None:
    """The ``/proc/locks`` line showing the lease held. None does NOT mean free: the kernel hides
    a lock whose taker's pid has gone, so use ``find_holders`` to decide."""
    text = (proc_root / "locks").read_text(encoding="ascii", errors="replace")
    return next((line for line in parse_proc_locks(text) if is_lease_line(line, identity)), None)


def _may_be_lock(link: str) -> bool:
    """A cheap filter before reading fdinfo: the fd's file is named like the lock file
    (``nvidia0.lock (deleted)`` included)."""
    name = os.path.basename(link)
    return name == LOCK_NAME or name.startswith(LOCK_NAME + " ")


def pid_holds_lease(pid: int, identity: tuple[int, int], proc_root: Path = PROC) -> bool:
    """Does an fd of ``pid`` refer to the OFD holding the lease, i.e. does its fdinfo list the
    lock? (fdinfo lists it for every fd of that OFD, in every process, with the taker's pid or
    0.)"""
    proc = proc_root / str(pid)
    try:
        fds = os.listdir(proc / "fd")
    except OSError:
        return False
    for fd in fds:
        try:
            if not _may_be_lock(os.readlink(proc / "fd" / fd)):
                continue
            text = (proc / "fdinfo" / fd).read_text(encoding="ascii", errors="replace")
        except OSError:
            continue
        for row in text.splitlines():
            if row.startswith("lock:"):
                line = parse_lock_line(row[5:])
                if line is not None and is_lease_line(line, identity):
                    return True
    return False


def holder_pids(identity: tuple[int, int], named_pid: int = 0, proc_root: Path = PROC, *,
                uid: int | None = None) -> tuple[int, ...]:
    """The holder processes: the pid ``/proc/locks`` names when its fdinfo confirms it; else
    every process of this user whose fdinfo lists the lock (the taker may have died while
    another process keeps the OFD)."""
    if named_pid > 0 and pid_holds_lease(named_pid, identity, proc_root):
        return (named_pid,)
    uid = os.getuid() if uid is None else uid
    try:
        names = os.listdir(proc_root)
    except OSError:
        return ()
    found = []
    for name in names:
        if not name.isdigit():
            continue
        try:
            if os.stat(proc_root / name).st_uid != uid:
                continue
        except OSError:
            continue
        if pid_holds_lease(int(name), identity, proc_root):
            found.append(int(name))
    return tuple(sorted(found))


@dataclass(frozen=True)
class Holders:
    """Who holds the lease: the pid ``/proc/locks`` names (None when it shows no line) and the
    holder processes confirmed through fdinfo (empty when none can be found)."""
    lock_pid: int | None
    pids: tuple[int, ...]


def find_holders(identity: tuple[int, int], proc_root: Path = PROC, *,
                 uid: int | None = None) -> Holders | None:
    """The lease's holders, or None when it is free.

    ``/proc/locks`` is read first. It hides a lock whose taker's pid has gone (seen on kernel
    6.18), so when it shows no line this user's processes are scanned through fdinfo: a host
    that keeps the OFD after its engine died still holds the lease, and must never be taken
    for lease-free.
    """
    line = find_lease_lock(identity, proc_root)
    if line is not None:
        return Holders(line.pid, holder_pids(identity, line.pid, proc_root, uid=uid))
    pids = holder_pids(identity, 0, proc_root, uid=uid)
    return Holders(None, pids) if pids else None


@dataclass(frozen=True)
class HolderProcess:
    """A holder process, classified by its command line (the sweep's matching, §10.4.8)."""
    pid: int
    kind: str          # "ours" (this engine or its hosts), "earlier_run", SISTER_APP or "other"
    name: str          # its executable's name
    host: str | None   # a VoxPop host's --host

    @property
    def app(self) -> str:
        return APP if self.kind in ("ours", "earlier_run") else self.kind


def _read_environ(proc: Path) -> dict[str, str]:
    try:
        raw = (proc / "environ").read_bytes()
    except OSError:
        return {}
    env = {}
    for entry in raw.split(b"\0"):
        key, sep, value = entry.partition(b"=")
        if sep:
            env[key.decode("utf-8", "replace")] = value.decode("utf-8", "replace")
    return env


def _option(argv: Sequence[str], name: str) -> str | None:
    value = None
    for index, arg in enumerate(argv):
        if arg == name and index + 1 < len(argv):
            value = argv[index + 1]
        elif arg.startswith(name + "="):
            value = arg[len(name) + 1:]
    return value


def _module_of(module: str | None, package: str) -> bool:
    return module is not None and (module == package or module.startswith(package + "."))


def classify_process(pid: int, *, engine_pid: int | None = None,
                     proc_root: Path = PROC) -> HolderProcess | None:
    """Classify a holder process; None if it is gone (or a zombie)."""
    # Imported here: the sweep (lifecycle) will import this module for its lease checks.
    from .lifecycle import python_module

    engine_pid = os.getpid() if engine_pid is None else engine_pid
    proc = proc_root / str(pid)
    try:
        argv = [a.decode("utf-8", "replace")
                for a in (proc / "cmdline").read_bytes().split(b"\0") if a]
        fields = _stat_fields(pid, proc_root)
        alive, ppid = fields[0] not in ("Z", "X"), int(fields[1])
    except (OSError, ValueError, IndexError):
        return None
    if not alive:
        return None
    env = _read_environ(proc)
    module = python_module(argv)
    voxpop = _module_of(module, ENGINE_MODULE) or "VOXPOP_OWNER_HOME" in env
    if pid == engine_pid or (voxpop and (ppid == engine_pid
                                         or env.get("VOXPOP_PARENT_PID") == str(engine_pid))):
        kind = "ours"
    elif voxpop:
        kind = "earlier_run"
    elif _module_of(module, SISTER_MODULE):
        kind = SISTER_APP
    else:
        kind = "other"
    try:
        name = os.path.basename(os.readlink(proc / "exe"))
    except OSError:
        name = os.path.basename(argv[0]) if argv else "unknown"
    host = _option(argv, "--host") if kind in ("ours", "earlier_run") else None
    return HolderProcess(pid=pid, kind=kind, name=name, host=host)


@dataclass(frozen=True)
class LeaseState:
    """What the lease files say right now (§10.3.8). ``holder`` is the status object's holder."""
    held: bool
    ours: bool
    holder: dict[str, Any] | None
    other_waiters: tuple[dict[str, str], ...] = ()
    lock_pid: int | None = None             # the pid /proc/locks shows; None: no line shown
    holder_pids: tuple[int, ...] = ()
    note: Note | None = None                # the live holder note, if any

    def as_status(self) -> dict[str, Any]:
        """The lease status object's fields these files decide; the arbiter adds ``waiting``
        (its own wait) and the guard ``lyrebird_sharing`` (§10.8.7)."""
        return {"held": self.held, "ours": self.ours,
                "holder": dict(self.holder) if self.holder is not None else None,
                "other_waiters": [dict(w) for w in self.other_waiters]}


def lease_state(directory: str | Path, identity: tuple[int, int], *, app: str = APP,
                engine_pid: int | None = None, proc_root: Path = PROC) -> LeaseState:
    """Identify the holder (§10.3.8) and read the notes, ignoring any that aren't live.

    A holder note is live when the lease is held, its ``pid`` is alive with the same start
    ticks, and that pid is a holder process or the one ``/proc/locks`` names. A waiter note is
    live when its pid is alive with the same start ticks. ``other_waiters`` lists the live waiter
    notes of other apps (this app's own wait is the arbiter's ``waiting``).
    """
    waiters = tuple({"app": n.app, "since": n.since}
                    for n in sorted(read_waiter_notes(directory), key=lambda n: n.since)
                    if n.app != app and process_matches(n.pid, n.pid_start_ticks, proc_root))
    holders = find_holders(identity, proc_root)
    if holders is None:
        return LeaseState(held=False, ours=False, holder=None, other_waiters=waiters)
    pids = holders.pids
    note = read_holder_note(directory)
    if note is not None and not (
            process_matches(note.pid, note.pid_start_ticks, proc_root)
            and (note.pid in pids or note.pid == holders.lock_pid
                 or pid_holds_lease(note.pid, identity, proc_root))):
        note = None
    pid = note.pid if note is not None else (pids[0] if pids else None)
    proc = classify_process(pid, engine_pid=engine_pid, proc_root=proc_root) if pid else None
    earlier = proc is not None and proc.kind == "earlier_run"
    if note is not None:
        holder = {"app": note.app, "pid": note.pid, "host": note.host, "purpose": note.purpose,
                  "since": note.since, "source": "note", "earlier_run": earlier}
    elif proc is not None:
        holder = {"app": proc.app, "pid": proc.pid,
                  "host": proc.host if proc.kind != "other" else proc.name,
                  "purpose": None, "since": None, "source": "proc", "earlier_run": earlier}
    else:
        shown = holders.lock_pid if holders.lock_pid is not None and holders.lock_pid > 0 else None
        holder = {"app": "unknown", "pid": shown, "host": None, "purpose": None, "since": None,
                  "source": "unknown", "earlier_run": False}
    return LeaseState(held=True, ours=proc is not None and proc.kind == "ours", holder=holder,
                      other_waiters=waiters, lock_pid=holders.lock_pid, holder_pids=pids,
                      note=note)


# ---------------------------------------------------------------------------
# The client: start-up checks, OFDs, sections and notes
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Section:
    """A held lease: the OFD it is held through and what the holder note says. ``started`` is
    ``time.monotonic()`` at acquiring, for ``held_s``."""
    fd: int
    host: str
    purpose: str
    since: str
    started: float = field(default=0.0, compare=False)


def _makedirs_private(path: Path) -> None:
    """Create ``path`` and any missing parent with mode 0700 (the XDG base-directory rule)."""
    missing = []
    current = path
    while not os.path.lexists(current) and current.parent != current:
        missing.append(current)
        current = current.parent
    for directory in reversed(missing):
        try:
            os.mkdir(directory, 0o700)
        except FileExistsError:
            pass


class LeaseClient:
    """VoxPop's lease client over one lease directory.

    ``fake`` selects the directory rules: a fake client refuses the real directory; a real one
    accepts only the password-database path. ``run_checks()`` runs start-up checks 1-3 and fixes
    the lease identity; ``open_ofd()`` is check 4, one OFD per host (§10.3.2).

    Sections (§10.3.4-§10.3.7): ``start_wait()`` runs ``acquire()`` on a ``vp-lease`` thread;
    ``release()`` ends the section and starts the turn-taking window that the next ``acquire``
    honours; ``close_ofd()`` closes a host's OFD once it no longer holds the lease. Only this
    client calls ``flock`` on the OFDs it opened (a draining host's ``LOCK_EX`` aside).
    """

    def __init__(self, directory: str | Path, *, fake: bool, app: str = APP,
                 engine_pid: int | None = None, proc_root: Path = PROC) -> None:
        if not os.path.isabs(directory):
            raise LeaseRefused(f"The lease directory must be an absolute path, got {directory!r}.")
        if not APP_RE.match(app):
            raise ValueError(f"Bad app id {app!r}.")
        self.directory = Path(os.path.normpath(directory))
        self.fake = fake
        self.app = app
        self.proc_root = proc_root
        if fake:
            if is_real_lease_dir(self.directory):
                raise LeaseRefused("Fake mode must not use the real GPU lease directory.")
        elif os.path.realpath(self.directory) != os.path.realpath(real_lease_dir()):
            raise LeaseRefused(f"A real engine must use the lease directory {real_lease_dir()} "
                               f"(from the password database), not {self.directory}.")
        self.pid = os.getpid() if engine_pid is None else engine_pid
        ticks = start_ticks(self.pid, proc_root)
        if ticks is None:
            raise LeaseError(f"Cannot read the start time of process {self.pid}.")
        self.pid_start_ticks = ticks
        self._identity: tuple[int, int] | None = None
        self._section: Section | None = None
        self._waiting: Note | None = None
        self._released_at: float | None = None
        self._lock = threading.Lock()

    # -- start-up checks (§10.2.2) -------------------------------------------------------

    @property
    def lock_path(self) -> Path:
        return self.directory / LOCK_NAME

    @property
    def identity(self) -> tuple[int, int]:
        """``(st_dev, st_ino)`` of the lock file, fixed for the life of this engine."""
        if self._identity is None:
            raise LeaseError("The lease start-up checks have not run.")
        return self._identity

    def run_checks(self) -> tuple[int, int]:
        """Start-up checks 1-3, in order; raises ``LeaseProblem``. Re-runnable (on resume): a lock
        file that is no longer the one first checked fails as check 4. Also deletes stale
        ``.part`` files and a stale waiter note of this app's."""
        directory = self.directory
        self._check_filesystem(directory)                                   # 1
        try:
            _makedirs_private(directory)
        except OSError as exc:
            raise LeaseProblem(2, f"Cannot create the GPU lease directory {directory}: "
                                  f"{exc.strerror}.") from exc
        self._check_directory(directory)                                    # 2
        identity = self._check_lock_file()                                  # 3
        with self._lock:
            if self._identity is None:
                self._identity = identity
            elif self._identity != identity:
                raise LeaseProblem(4, f"{self.lock_path} is not the lock file first checked.",
                                   REPLACED_NOTICE)
        remove_stale_parts(directory)
        self._remove_stale_own_waiter()
        return identity

    def _check_filesystem(self, directory: Path) -> None:
        if _inside(os.path.normpath(directory), "/mnt") or _inside(os.path.realpath(directory),
                                                                    "/mnt"):
            raise LeaseProblem(1, f"The GPU lease directory {directory} is under /mnt/, where "
                                  "file locks aren't reliable, so GPU work is paused.")
        try:
            fstype = filesystem_type(directory, mountinfo=self.proc_root / "self" / "mountinfo")
        except OSError:
            fstype = None
        if fstype not in ALLOWED_FILESYSTEMS:
            raise LeaseProblem(1, f"The GPU lease directory {directory} is on a "
                                  f"{fstype or 'unknown'} filesystem, where file locks aren't "
                                  "reliable, so GPU work is paused. It must be on ext4, xfs, btrfs "
                                  "or tmpfs.")

    def _check_directory(self, directory: Path) -> None:
        try:
            st = os.lstat(directory)
        except OSError as exc:
            raise LeaseProblem(2, f"Cannot read the GPU lease directory {directory}: "
                                  f"{exc.strerror}.") from exc
        if stat.S_ISLNK(st.st_mode) or not stat.S_ISDIR(st.st_mode):
            raise LeaseProblem(2, f"The GPU lease directory {directory} is not a directory (or "
                                  "is a symlink), so GPU work is paused.")
        if st.st_uid != os.getuid():
            raise LeaseProblem(2, f"The GPU lease directory {directory} belongs to another user, "
                                  "so GPU work is paused.")
        mode = stat.S_IMODE(st.st_mode)
        if mode & 0o077:
            try:
                os.chmod(directory, mode & ~0o077)
            except OSError as exc:
                raise LeaseProblem(2, f"Cannot make the GPU lease directory {directory} private: "
                                      f"{exc.strerror}.") from exc
            log.warning("The GPU lease directory %s had mode %04o; removed group and other "
                        "permissions (now %04o).", directory, mode, mode & ~0o077)

    def _check_lock_file(self) -> tuple[int, int]:
        path = self.lock_path
        try:
            fd = os.open(path, LOCK_OPEN_FLAGS | os.O_CREAT, 0o600)
        except OSError as exc:
            what = ("is a symlink" if exc.errno == errno.ELOOP
                    else f"can't be opened ({exc.strerror})")
            raise LeaseProblem(3, f"The GPU lease file {path} {what}, so GPU work is "
                                  "paused.") from exc
        try:
            st = os.fstat(fd)
        finally:
            os.close(fd)
        if not stat.S_ISREG(st.st_mode):
            raise LeaseProblem(3, f"The GPU lease file {path} is not a regular file, so GPU work "
                                  "is paused.")
        if st.st_uid != os.getuid():
            raise LeaseProblem(3, f"The GPU lease file {path} belongs to another user, so GPU "
                                  "work is paused.")
        return (st.st_dev, st.st_ino)

    def open_ofd(self) -> int:
        """Check 4: a new OFD on the lock file (``O_CLOEXEC``; pass it to a host with
        ``pass_fds``), whose ``fstat`` must still show the lease identity."""
        identity = self.identity
        try:
            fd = os.open(self.lock_path, LOCK_OPEN_FLAGS)
        except OSError as exc:
            raise LeaseProblem(4, f"Cannot open {self.lock_path}: {exc.strerror}.",
                               REPLACED_NOTICE) from exc
        try:
            st = os.fstat(fd)
        except OSError:
            os.close(fd)
            raise
        if (st.st_dev, st.st_ino) != identity:
            os.close(fd)
            raise LeaseProblem(4, f"{self.lock_path} was replaced while VoxPop was running.",
                               REPLACED_NOTICE)
        return fd

    # -- sections (§10.2.3, §10.3.4, §10.3.6; C4) -------------------------------------------

    @property
    def section(self) -> Section | None:
        return self._section

    def try_acquire(self, fd: int, *, host: str, purpose: str) -> bool:
        """One ``LOCK_EX | LOCK_NB`` attempt through ``fd``. On success: delete this app's waiter
        note, then write the holder note (after acquiring, C4). False when someone else holds it
        (also through another of this engine's OFDs)."""
        _check_text(host, "host")
        _check_text(purpose, "purpose")
        with self._lock:
            if self._section is not None and self._section.fd == fd:
                return True   # LOCK_EX again on the holding OFD changes nothing
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return False
        section = Section(fd=fd, host=host, purpose=purpose, since=instant(),
                          started=time.monotonic())
        with self._lock:
            self._section = section
            waiting, self._waiting = self._waiting, None
        if waiting is not None:
            self._quietly("delete the waiter note", delete_waiter_note, self.directory, self.app)
        self._write_holder(section)
        return True

    def set_purpose(self, purpose: str) -> None:
        """A holder keeping the lease across steps (teardown, then settle) rewrites ``purpose``,
        keeping ``since``."""
        _check_text(purpose, "purpose")
        with self._lock:
            if self._section is None:
                raise LeaseError("The lease is not held.")
            self._section = replace(self._section, purpose=purpose)
            section = self._section
        self._write_holder(section)

    def release(self, fd: int) -> float:
        """Release (§10.3.6): delete the holder note, then ``LOCK_UN`` (C4), so a new holder's
        note is never deleted by the old one. Only the fd that holds the lease may release it.

        Returns ``held_s`` for the ``released`` event and the lease log, which the caller
        publishes and writes. The release starts the turn-taking window (§10.3.7) that this
        client's next ``acquire`` honours."""
        with self._lock:
            section = self._section
        if section is None or section.fd != fd:
            raise LeaseError("This fd does not hold the lease.")
        self._quietly("delete the holder note", delete_holder_note, self.directory)
        fcntl.flock(fd, fcntl.LOCK_UN)
        now = time.monotonic()
        with self._lock:
            self._section = None
            self._released_at = now
        return max(0.0, now - section.started)

    def close_ofd(self, fd: int) -> None:
        """Close this engine's fd for a host once the host has been reaped and the lease released
        (§10.3.2, §10.3.6). Refused while that fd holds the lease: closing it could end the hold
        with the holder note left behind (C4)."""
        with self._lock:
            if self._section is not None and self._section.fd == fd:
                raise LeaseError("Release the lease before closing the fd that holds it.")
        os.close(fd)

    # -- waits and turn-taking (§10.3.4, §10.3.7; C5, C6) ------------------------------------

    @property
    def released_at(self) -> float | None:
        """``time.monotonic()`` of this client's last release: the turn-taking window's start."""
        return self._released_at

    def yield_to(self) -> list[Note]:
        """The other apps' live waiter notes this client yields to after releasing (§10.3.7).
        An app named on the live holder note is no longer yielded to, and this app's own note
        never is: VoxPop never yields to itself."""
        waiters = [n for n in read_waiter_notes(self.directory)
                   if n.app != self.app
                   and process_matches(n.pid, n.pid_start_ticks, self.proc_root)]
        if waiters:
            holder = read_holder_note(self.directory)
            if holder is not None and process_matches(holder.pid, holder.pid_start_ticks,
                                                      self.proc_root):
                waiters = [n for n in waiters if n.app != holder.app]
        return waiters

    def acquire(self, fd: int, *, host: str, purpose: str,
                cancel: WaitCancel | threading.Event | None = None,
                on_event: Callable[[dict[str, Any]], None] | None = None,
                timeout_s: float | None = None) -> WaitResult:
        """Wait for the lease through ``fd`` (§10.3.4). Blocking: it runs on a ``vp-lease``
        thread (``start_wait``) and refuses to run on an event loop.

        Within 2.0 s of this client's last release it first yields to other apps' live waiter
        notes (§10.3.7). Then it tries ``LOCK_EX | LOCK_NB``, sleeping 0.1 s after the first
        failure, x1.5 after each further one, at most 1.0 s. The first failure writes the waiter
        note and publishes ``waiting``; the holder is re-identified every 1.0 s and ``holder``
        published when it changed; success publishes ``acquired``. ``on_event`` gets dicts shaped
        like the host protocol's lease events without ``ev`` and ``req_id`` (§8.10):
        ``{"state": "waiting" | "holder", "holder": {...} | None, "waited_s": s}`` and
        ``{"state": "acquired", "waited_s": s}``.

        The wait ends with the lease, or when ``cancel`` is set (``cancelled``, or ``withdrawn``
        through ``WaitCancel.withdraw``), or at ``timeout_s`` after one last try (``timeout``).
        Lease v1 waits have no timeout (§10.3.4): ``timeout_s`` exists only for a command's
        ``lease_wait_s`` (§8.6). Ending without the lease deletes the waiter note, except after
        ``withdraw()``, which keeps it for the wait that follows at once (call ``end_wait()``
        if none does). A cancel that comes after the lock was taken finds the result
        ``acquired``: the caller then releases.
        """
        _check_text(host, "host")
        _check_text(purpose, "purpose")
        if timeout_s is not None and not timeout_s >= 0:
            raise ValueError(f"timeout_s must be 0 or more seconds, or None; got {timeout_s!r}.")
        _refuse_event_loop()
        _ = self.identity                   # raises until the start-up checks have run
        return _Wait(self, fd, host, purpose, WaitCancel() if cancel is None else cancel,
                     on_event, timeout_s).run()

    def start_wait(self, fd: int, *, host: str, purpose: str,
                   on_event: Callable[[dict[str, Any]], None] | None = None,
                   on_done: Callable[[LeaseWait], None] | None = None,
                   timeout_s: float | None = None) -> LeaseWait:
        """Run ``acquire`` on its own ``vp-lease`` thread, never on the event loop (§10.3.4).
        ``on_event`` and ``on_done`` are called on that thread; the handle cancels or withdraws
        the wait and gives its ``WaitResult``."""
        _check_text(host, "host")
        _check_text(purpose, "purpose")
        if timeout_s is not None and not timeout_s >= 0:
            raise ValueError(f"timeout_s must be 0 or more seconds, or None; got {timeout_s!r}.")
        _ = self.identity
        wait = LeaseWait(self, fd, host=host, purpose=purpose, on_event=on_event,
                         on_done=on_done, timeout_s=timeout_s)
        wait.thread.start()
        return wait

    def _write_holder(self, section: Section) -> None:
        note = Note(app=self.app, pid=self.pid, pid_start_ticks=self.pid_start_ticks,
                    purpose=section.purpose, since=section.since, host=section.host)
        self._quietly("write the holder note", write_holder_note, self.directory, note)

    @staticmethod
    def _quietly(what: str, func: Any, *args: Any) -> None:
        """Notes are advisory (the lock is the truth): a failed write or delete is logged."""
        try:
            func(*args)
        except OSError as exc:
            log.warning("Could not %s in the GPU lease directory: %s", what, exc)

    # -- waiter note (§10.2.4) ---------------------------------------------------------------

    @property
    def waiting(self) -> Note | None:
        return self._waiting

    def begin_wait(self, purpose: str) -> Note:
        """Write this app's waiter note when a wait starts (the first ``EWOULDBLOCK``); a wait
        already under way keeps its note and ``since``."""
        _check_text(purpose, "purpose")
        with self._lock:
            if self._waiting is not None:
                return self._waiting
            note = Note(app=self.app, pid=self.pid, pid_start_ticks=self.pid_start_ticks,
                        purpose=purpose, since=instant())
            self._waiting = note
        self._quietly("write the waiter note", write_waiter_note, self.directory, note)
        return note

    def end_wait(self) -> None:
        """Delete this app's waiter note: the wait ended without the lease (cancel, withdrawal,
        shutdown) and no other wait follows at once."""
        with self._lock:
            waiting, self._waiting = self._waiting, None
        if waiting is not None:
            self._quietly("delete the waiter note", delete_waiter_note, self.directory, self.app)

    def _remove_stale_own_waiter(self) -> None:
        if self._waiting is not None:
            return
        path = waiter_note_path(self.directory, self.app)
        if not os.path.lexists(path):
            return
        note = read_note(path, holder=False)
        if note is None or not process_matches(note.pid, note.pid_start_ticks, self.proc_root):
            self._quietly("delete a stale waiter note", os.unlink, path)
            log.info("Removed a stale waiter note of %s from %s.", self.app, self.directory)

    # -- status (§10.3.8) --------------------------------------------------------------------

    def read_state(self) -> LeaseState:
        return lease_state(self.directory, self.identity, app=self.app, engine_pid=self.pid,
                           proc_root=self.proc_root)


# ---------------------------------------------------------------------------
# Waits (§10.3.4, §10.3.7; C5, C6)
# ---------------------------------------------------------------------------

def poll_delays() -> Iterator[float]:
    """The sleeps between one wait's tries: 0.1 s, growing x1.5 after each failure to at most
    1.0 s (§10.3.4). Every new wait starts again at 0.1 s."""
    delay = POLL_START_S
    while True:
        yield delay
        delay = min(delay * POLL_GROWTH, POLL_MAX_S)


def _refuse_event_loop() -> None:
    """A wait never runs on the event loop (§10.3.4). asyncio is looked up, not imported, so a
    host that doesn't use it doesn't pay for it."""
    aio = sys.modules.get("asyncio")
    if aio is None:
        return
    try:
        aio.get_running_loop()
    except RuntimeError:
        return
    raise LeaseError("A lease wait must not run on the event loop; use start_wait().")


class WaitCancel:
    """Ends a lease wait from any thread. The wait wakes at once (C6 allows 1.1 s).

    ``cancel()``: the work item was cancelled, the lane paused, or the engine is shutting down or
    suspending; the waiter note is deleted. ``withdraw()``: the wait gives way to a
    higher-priority request whose wait follows at once (§10.5.4), so the note is kept for it.
    The first call wins.
    """

    def __init__(self) -> None:
        self._event = threading.Event()
        self._lock = threading.Lock()
        self.outcome = "cancelled"
        self.keep_note = False

    def cancel(self) -> None:
        self._end("cancelled", keep_note=False)

    def withdraw(self) -> None:
        self._end("withdrawn", keep_note=True)

    def _end(self, outcome: str, *, keep_note: bool) -> None:
        with self._lock:
            if not self._event.is_set():
                self.outcome, self.keep_note = outcome, keep_note
                self._event.set()

    def is_set(self) -> bool:
        return self._event.is_set()

    def wait(self, timeout: float | None = None) -> bool:
        return self._event.wait(timeout)


@dataclass(frozen=True)
class WaitResult:
    """How a wait ended (§10.3.4), with the figures the lease log needs (§10.10.4).

    ``outcome`` is one of ``WAIT_OUTCOMES``. ``wait_s`` covers the whole call, the turn-taking
    yield (``yield_s``) included. ``attempts`` counts ``flock`` tries. ``foreign_holders``: who
    held the lease while this wait waited, each ``{"app", "pid", "purpose", "seen_s"}``.
    ``overlap``: this engine held the lease through another of its OFDs (``arbiter_overlap``).
    """
    outcome: str
    wait_s: float
    yield_s: float = 0.0
    attempts: int = 0
    section: Section | None = None
    foreign_holders: tuple[dict[str, Any], ...] = ()
    overlap: bool = False

    @property
    def acquired(self) -> bool:
        return self.outcome == "acquired"


class LeaseWait:
    """A wait running on its own ``vp-lease`` thread, from ``LeaseClient.start_wait``."""

    def __init__(self, client: LeaseClient, fd: int, *, host: str, purpose: str,
                 on_event: Callable[[dict[str, Any]], None] | None,
                 on_done: Callable[[LeaseWait], None] | None,
                 timeout_s: float | None) -> None:
        self.fd, self.host, self.purpose = fd, host, purpose
        self.control = WaitCancel()
        self._client = client
        self._on_event, self._on_done, self._timeout_s = on_event, on_done, timeout_s
        self._finished = threading.Event()
        self._result: WaitResult | None = None
        self._error: BaseException | None = None
        self.thread = threading.Thread(target=self._run, name=WAIT_THREAD, daemon=True)

    def _run(self) -> None:
        try:
            self._result = self._client.acquire(
                self.fd, host=self.host, purpose=self.purpose, cancel=self.control,
                on_event=self._on_event, timeout_s=self._timeout_s)
        except BaseException as exc:   # kept for result(); the thread must not die silently
            self._error = exc
            log.exception("The GPU lease wait for host %s failed.", self.host)
        finally:
            self._finished.set()
        if self._on_done is not None:
            try:
                self._on_done(self)
            except Exception:
                log.exception("A GPU lease wait's done callback failed.")

    def cancel(self) -> None:
        """End the wait and delete the waiter note (C6)."""
        self.control.cancel()

    def withdraw(self) -> None:
        """End the wait for a higher-priority one that follows at once; the note is kept."""
        self.control.withdraw()

    @property
    def done(self) -> bool:
        return self._finished.is_set()

    def result(self, timeout: float | None = None) -> WaitResult:
        """The wait's result; raises ``TimeoutError`` if it is still waiting after ``timeout``,
        or the error that ended it."""
        if not self._finished.wait(timeout):
            raise TimeoutError(f"The GPU lease wait for host {self.host} is still waiting.")
        if self._error is not None:
            raise self._error
        assert self._result is not None
        return self._result


_CANCEL: Final = "cancel"   # a stop whose outcome comes from the cancel object


class _Wait:
    """One wait's state; ``LeaseClient.acquire`` runs it on the caller's thread."""

    def __init__(self, client: LeaseClient, fd: int, host: str, purpose: str, cancel: Any,
                 on_event: Callable[[dict[str, Any]], None] | None,
                 timeout_s: float | None) -> None:
        self.client, self.fd, self.host, self.purpose = client, fd, host, purpose
        self.cancel, self.on_event = cancel, on_event
        self.start = time.monotonic()
        self.deadline = math.inf if timeout_s is None else self.start + timeout_s
        self.attempts = 0
        self.yield_s = 0.0
        self.overlap = False
        self.identify_at = math.inf
        self.holder: dict[str, Any] | None = None
        self.foreign: dict[tuple[Any, ...], dict[str, Any]] = {}
        self.current: tuple[Any, ...] | None = None     # the foreign holder being timed
        self.current_since = 0.0

    def run(self) -> WaitResult:
        try:
            stop = self.take_turn()
            if stop is not None:
                return self.stop(stop)
            delays = poll_delays()
            while True:
                if self.cancel.is_set():
                    return self.stop(_CANCEL)
                self.attempts += 1
                if self.client.try_acquire(self.fd, host=self.host, purpose=self.purpose):
                    return self.acquired()
                if time.monotonic() >= self.deadline:
                    return self.stop("timeout")
                if self.attempts == 1:
                    self.first_failure()
                elif self.client.waiting is None:
                    self.client.begin_wait(self.purpose)   # another wait of this app ended
                stop = self.sleep(time.monotonic() + next(delays))
                if stop is not None:
                    return self.stop(stop)
        except BaseException:
            self.client.end_wait()
            raise

    def take_turn(self) -> str | None:
        """§10.3.7: within 2.0 s of this client's release, don't try while another app's live
        waiter note exists, unless the holder note names that app; checked every 0.1 s.
        Returns why the wait must stop, or None to go on."""
        released_at = self.client.released_at
        if released_at is None:
            return None
        until = released_at + TURN_WINDOW_S
        begun: float | None = None
        try:
            while True:
                now = time.monotonic()
                if now >= until or not self.client.yield_to():
                    return None
                if now >= self.deadline:
                    return "timeout"
                if begun is None:
                    begun = now
                if self.cancel.wait(min(TURN_CHECK_S, until - now, self.deadline - now)):
                    return _CANCEL
        finally:
            if begun is not None:   # 0.0 unless it really yielded
                self.yield_s = time.monotonic() - begun

    def first_failure(self) -> None:
        section = self.client.section
        if section is not None and section.fd != self.fd:
            self.overlap = True
            log.error("arbiter_overlap: host %s is waiting for the GPU lease, which host %s "
                      "holds through another of this engine's descriptors.", self.host,
                      section.host)
        self.client.begin_wait(self.purpose)
        self.identify("waiting")

    def sleep(self, until: float) -> str | None:
        """Sleep until the next try (or the deadline, for one last try), re-identifying the
        holder on time; a lease found free is tried at once. Returns why the wait must stop, or
        None to try again."""
        until = min(until, self.deadline)
        while True:
            now = time.monotonic()
            if now >= until:
                return None
            if now >= self.identify_at:
                if self.identify("holder"):
                    return None
                continue
            if self.cancel.wait(min(until, self.identify_at) - now):
                return _CANCEL

    def identify(self, state: str) -> bool:
        """Identify the holder (§10.3.8), every 1.0 s while waiting: publish ``waiting`` the
        first time, then ``holder`` whenever it changed. A lease found free publishes nothing
        (the wait is about to try); returns True for it."""
        now = time.monotonic()
        self.identify_at = now + HOLDER_RECHECK_S
        try:
            found: LeaseState | None = self.client.read_state()
        except Exception:   # advisory: a wait must go on even if /proc can't be read
            log.exception("Could not identify the GPU lease holder.")
            found = None
        self.track(found, now)
        free = found is not None and not found.held
        holder = found.holder if found is not None and found.held else None
        if state == "waiting" or (not free and holder != self.holder):
            self.holder = holder
            self.publish({"state": state, "holder": holder,
                          "waited_s": round(now - self.start, 3)})
        return free

    def track(self, found: LeaseState | None, now: float) -> None:
        """Time each foreign holder seen while waiting, for the lease log."""
        if self.current is not None:
            entry = self.foreign[self.current]
            entry["seen_s"] = round(entry["seen_s"] + now - self.current_since, 3)
        self.current = None
        if found is None or not found.held or found.ours or found.holder is None:
            return
        holder = found.holder
        key = (holder.get("app"), holder.get("pid"), holder.get("purpose"))
        self.foreign.setdefault(key, {"app": key[0], "pid": key[1], "purpose": key[2],
                                      "seen_s": 0.0})
        self.current, self.current_since = key, now

    def acquired(self) -> WaitResult:
        result = self.result("acquired", self.client.section)
        self.publish({"state": "acquired", "waited_s": round(result.wait_s, 3)})
        return result

    def stop(self, reason: str) -> WaitResult:
        """End without the lease. The waiter note is deleted unless the wait was withdrawn for
        one that follows at once."""
        if reason == _CANCEL:
            outcome = getattr(self.cancel, "outcome", "cancelled")
            keep = bool(getattr(self.cancel, "keep_note", False))
        else:
            outcome, keep = reason, False
        if not keep:
            self.client.end_wait()
        return self.result(outcome, None)

    def result(self, outcome: str, section: Section | None) -> WaitResult:
        now = time.monotonic()
        self.track(None, now)
        return WaitResult(outcome=outcome, wait_s=now - self.start, yield_s=self.yield_s,
                          attempts=self.attempts, section=section,
                          foreign_holders=tuple(dict(f) for f in self.foreign.values()),
                          overlap=self.overlap)

    def publish(self, event: dict[str, Any]) -> None:
        if self.on_event is None:
            return
        try:
            self.on_event(event)
        except Exception:   # a listener's failure must not leave the lease or a note behind
            log.exception("A GPU lease event listener failed on %r.", event.get("state"))
