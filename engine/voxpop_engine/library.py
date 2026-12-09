"""Stored paths, file names and atomic placement (SPEC §1.8.6, §1.8.8, §13.2.2).

The database stores a file as ``<root>:<relative path>`` where root is ``work`` (the ext4 working
set under the app home) or ``library`` (the Windows-visible library root). A relative path uses
``/``, is NFC, has no empty, ``.`` or ``..`` segment, is at most 200 characters, and every segment
is a legal Windows name. Resolving a stored path refuses every escape from its root, symlinks
included.

A file is written to ``<name>.<8 hex>.part`` in its destination folder, flushed and fsynced, then
linked/renamed into place and the folder fsynced. A library file is never overwritten: a clash
becomes ``-2``, ``-3``, ...
"""
from __future__ import annotations

import os
import re
import secrets
import shutil
import unicodedata
from collections.abc import Callable
from pathlib import Path
from typing import Final

from . import config

ROOT_WORK: Final = "work"
ROOT_LIBRARY: Final = "library"
ROOTS: Final = (ROOT_WORK, ROOT_LIBRARY)
MAX_REL_LEN: Final = 200
MAX_NAME_LEN: Final = 255
LIBRARY_FOLDERS: Final = ("Projects", "Voices", "Recordings", "Lab", "Exports", "Backups")
QUARANTINE_DIR: Final = "_quarantine"

_COMPOUND_SUFFIXES: Final = (".codes.npy", ".tar.gz")
_MAX_UNIQUE_ATTEMPTS: Final = 10_000
_BAD_CHARS: Final = frozenset('<>:"/\\|?*')
_RESERVED: Final = frozenset(
    {"CON", "PRN", "AUX", "NUL", "CONIN$", "CONOUT$"}
    | {f"{d}{n}" for d in ("COM", "LPT") for n in "123456789\u00b9\u00b2\u00b3"})
_ID_RE: Final = re.compile(r"^[a-z][a-z0-9]{0,3}_([0-9a-f]{6,64})$")
_PART_RE: Final = re.compile(r"\.[0-9a-f]{8}\.part$")


# -- names ----------------------------------------------------------------------------------

def slugify(text: str, max_len: int = 40) -> str:
    """Lowercase ``[a-z0-9-]`` slug, at most ``max_len`` (40) characters, never empty
    ('untitled'). Accents are folded; a cut falls at a word boundary when that keeps half."""
    if not isinstance(text, str):
        raise ValueError(f"slugify needs a string, got {type(text).__name__}")
    if isinstance(max_len, bool) or not isinstance(max_len, int) or max_len < 1:
        raise ValueError(f"max_len must be a positive whole number, got {max_len!r}")
    folded = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    slug = re.sub(r"[^a-z0-9]+", "-", folded.lower()).strip("-")
    if len(slug) > max_len:
        cut = slug[:max_len]
        if slug[max_len] != "-" and "-" in cut:
            head = cut.rsplit("-", 1)[0]
            if len(head) >= max_len // 2:
                cut = head
        slug = cut.strip("-")
    return slug or "untitled"[:max_len]


def check_name(name: str) -> str:
    """Return ``name`` if it is a legal Windows file name, else raise ValueError."""
    if not isinstance(name, str) or not name:
        raise ValueError(f"Not a file name: {name!r}")
    if len(name) > MAX_NAME_LEN:
        raise ValueError(f"File name is longer than {MAX_NAME_LEN} characters: {name[:30]!r}...")
    if name in (".", ".."):
        raise ValueError(f"Not a plain file name: {name!r}")
    for ch in name:
        if ch in _BAD_CHARS or ord(ch) < 32 or ord(ch) == 127:
            raise ValueError(f"Illegal character {ch!r} in file name {name!r}")
    if name[-1] in ". ":
        raise ValueError(f"File name ends with a dot or space: {name!r}")
    if name.split(".", 1)[0].rstrip(" ").upper() in _RESERVED:
        raise ValueError(f"Reserved device name: {name!r}")
    if unicodedata.normalize("NFC", name) != name:
        raise ValueError(f"File name is not NFC: {name!r}")
    return name


def is_legal_name(name: str) -> bool:
    try:
        check_name(name)
    except ValueError:
        return False
    return True


def short_id(record_id: str) -> str:
    """'p_3f9a0c2b7d14e865' -> '3f9a0c' (the 6 hex characters in folder names)."""
    match = _ID_RE.match(record_id) if isinstance(record_id, str) else None
    if match is None:
        raise ValueError(f"Expected an id like p_<hex>, got {record_id!r}")
    return match.group(1)[:6]


def check_id(record_id: str) -> str:
    short_id(record_id)
    return record_id


def folder_name(title: str, record_id: str) -> str:
    """``<slug>_<id6>``: a project or voice folder, fixed when the record is created."""
    return f"{slugify(title)}_{short_id(record_id)}"


# -- stored paths ---------------------------------------------------------------------------

def check_rel(rel: str) -> str:
    """Validate a relative path: '/'-separated, NFC, no empty/'.'/'..' segment, legal names,
    at most 200 characters. Returns it unchanged."""
    if not isinstance(rel, str) or not rel:
        raise ValueError("Empty relative path")
    if len(rel) > MAX_REL_LEN:
        raise ValueError(f"Relative path is longer than {MAX_REL_LEN} characters")
    if unicodedata.normalize("NFC", rel) != rel:
        raise ValueError("Relative path is not NFC")
    for segment in rel.split("/"):
        if segment in ("", ".", ".."):
            raise ValueError(f"Bad segment {segment!r} in relative path {rel!r}")
        check_name(segment)
    return rel


def make_stored(root: str, rel: str) -> str:
    if root not in ROOTS:
        raise ValueError(f"Unknown root {root!r}")
    return f"{root}:{check_rel(rel)}"


def parse_stored(stored: str) -> tuple[str, str]:
    """``'library:Projects/x/a.flac'`` -> ``('library', 'Projects/x/a.flac')``; ValueError on
    anything else (absolute paths, drive letters, backslashes, '..', odd names)."""
    if not isinstance(stored, str):
        raise ValueError("A stored path must be a string")
    root, sep, rel = stored.partition(":")
    if not sep or root not in ROOTS:
        raise ValueError(f"Not a stored path: {stored[:60]!r}")
    return root, check_rel(rel)


class Library:
    """Resolve and write files under the two roots of a ``config.Paths``."""

    def __init__(self, paths: config.Paths) -> None:
        self._paths = paths

    @property
    def paths(self) -> config.Paths:
        return self._paths

    def root_dir(self, root: str) -> Path:
        if root == ROOT_WORK:
            return self._paths.work_dir
        if root == ROOT_LIBRARY:
            return self._paths.library_root
        raise ValueError(f"Unknown root {root!r}")

    def ensure_dirs(self) -> None:
        """Create the library root, its six folders and the work directory."""
        self._paths.library_root.mkdir(parents=True, exist_ok=True)
        for name in LIBRARY_FOLDERS:
            (self._paths.library_root / name).mkdir(exist_ok=True)
        self._paths.work_dir.mkdir(parents=True, exist_ok=True)

    # -- stored paths ---------------------------------------------------------------------

    def resolve(self, stored: str) -> Path:
        """The real path of a stored path. Refuses anything that would leave its root, including
        a symlink that points outside it. The file need not exist."""
        root, rel = parse_stored(stored)
        base = self.root_dir(root)
        path = base.joinpath(*rel.split("/"))
        real_base = Path(os.path.realpath(base))
        real = Path(os.path.realpath(path))
        if real != real_base and real_base not in real.parents:
            raise ValueError(f"Stored path leaves its root: {stored!r}")
        return path

    def to_stored(self, path: str | Path) -> str:
        """The stored form of an absolute path under either root (ValueError otherwise)."""
        p = Path(path)
        if not p.is_absolute():
            raise ValueError(f"Not an absolute path: {str(path)[:60]!r}")
        for root in (ROOT_LIBRARY, ROOT_WORK):
            base = self.root_dir(root)
            try:
                rel = p.relative_to(base)
            except ValueError:
                continue
            return make_stored(root, "/".join(rel.parts))
        raise ValueError(f"Path is under neither root: {str(path)[:60]!r}")

    @staticmethod
    def to_windows(path: str | Path) -> str | None:
        """WSL path -> Windows path (``/mnt/c/x`` -> ``C:\\x``); None outside /mnt/<drive>."""
        return config.wsl_to_win(path)

    # -- layout ---------------------------------------------------------------------------

    @staticmethod
    def project_dir(title: str, project_id: str) -> str:
        return f"Projects/{folder_name(title, project_id)}"

    @staticmethod
    def voice_dir(name: str, voice_id: str) -> str:
        return f"Voices/{folder_name(name, voice_id)}"

    @staticmethod
    def work_take(project_id: str, chapter_id: str, take_id: str, ext: str = "flac") -> str:
        return _work("takes", project_id, chapter_id, take_id, ext)

    @staticmethod
    def work_nq(project_id: str, chapter_id: str, check_id: str) -> str:
        return _work("nq", project_id, chapter_id, check_id, "json")

    @staticmethod
    def work_master(project_id: str, chapter_id: str, render_id: str) -> str:
        return _work("masters", project_id, chapter_id, render_id, "flac")

    @staticmethod
    def work_lab(run_id: str, copy_id: str) -> str:
        return make_stored(ROOT_WORK, f"lab/{check_id(run_id)}/{check_id(copy_id)}.flac")

    @staticmethod
    def work_quarantine(stamp: str, original_rel: str) -> str:
        """``work:_quarantine/<YYYYMMDD-HHMMSSZ>/<original relative path>``."""
        if not re.fullmatch(r"\d{8}-\d{6}Z", stamp):
            raise ValueError(f"Bad quarantine stamp {stamp!r}")
        return make_stored(ROOT_WORK, f"{QUARANTINE_DIR}/{stamp}/{check_rel(original_rel)}")

    # -- unique names ---------------------------------------------------------------------

    @staticmethod
    def unique_path(directory: Path, filename: str, max_name_len: int = MAX_NAME_LEN) -> Path:
        """``directory/filename`` if free, else ``name-2.ext``, ``name-3.ext``, ... Longer names
        are made to fit by cutting the stem. Raises FileExistsError if none is free."""
        check_name(filename)
        directory = Path(directory)
        if len(filename) > max_name_len:
            raise ValueError(f"File name is longer than {max_name_len} characters")
        for candidate in _candidates(filename, max_name_len):
            path = directory / candidate
            if not path.exists():
                return path
        raise FileExistsError(f"No free name for {filename!r} in {directory}")

    # -- writing --------------------------------------------------------------------------

    def store_file(self, tmp: Path, dest_dir: str, filename: str) -> str:
        """Copy ``tmp`` into the stored folder ``dest_dir`` (e.g. ``library:Projects/x``) under
        ``filename`` (made unique with ``-2``, ...), atomically. Returns the stored path used.
        The source stays in place."""
        tmp = Path(tmp)
        if not tmp.is_file():
            raise FileNotFoundError(f"Source file is missing: {tmp}")
        return self.place(dest_dir, filename, lambda part: shutil.copyfile(tmp, part))

    def place(self, dest_dir: str, filename: str, write: Callable[[Path], object]) -> str:
        """Run ``write(part)`` for ``<filename>.<8 hex>.part`` in the folder, fsync it, move it to
        a free name and fsync the folder. Never overwrites; leaves no ``.part`` on failure."""
        root, rel_dir = parse_stored(dest_dir)
        check_name(filename)
        room = MAX_REL_LEN - len(rel_dir) - 1
        if len(filename) > room:
            raise ValueError(f"Stored path would be longer than {MAX_REL_LEN} characters")
        directory = self.resolve(dest_dir)
        directory.mkdir(parents=True, exist_ok=True)
        part = directory / f"{filename}.{secrets.token_hex(4)}.part"
        try:
            write(part)
            _fsync_file(part)
            for candidate in _candidates(filename, room):
                final = directory / candidate
                if _link_no_clobber(part, final):
                    break
            else:
                raise FileExistsError(f"No free name for {filename!r} in {directory}")
        finally:
            part.unlink(missing_ok=True)
        _fsync_dir(directory)
        return make_stored(root, f"{rel_dir}/{final.name}")


def _work(kind: str, project_id: str, chapter_id: str, record_id: str, ext: str) -> str:
    return make_stored(
        ROOT_WORK,
        f"{kind}/{check_id(project_id)}/{check_id(chapter_id)}/{check_id(record_id)}.{ext}")


def is_part_file(name: str) -> bool:
    """True for a leftover ``<name>.<8 hex>.part`` (§13 sweeps these)."""
    return bool(_PART_RE.search(name))


def _candidates(filename: str, max_len: int):
    """``filename``, then ``stem-2.ext``, ``stem-3.ext``, ... each at most ``max_len`` long."""
    yield filename
    lower = filename.lower()
    suffix = next((s for s in _COMPOUND_SUFFIXES
                   if lower.endswith(s) and len(filename) > len(s)), None)
    if suffix is None:
        suffix = Path(filename).suffix
    stem = filename[:len(filename) - len(suffix)] if suffix else filename
    suffix = filename[len(stem):]
    for n in range(2, _MAX_UNIQUE_ATTEMPTS + 2):
        tail = f"-{n}{suffix}"
        head = stem[:max(max_len - len(tail), 0)].rstrip(". ")
        if not head:
            return
        yield head + tail


def _link_no_clobber(part: Path, final: Path) -> bool:
    """Give ``part`` the name ``final`` unless that exists. True when done (``part`` is then
    unlinked by the caller). Uses a hard link, which fails atomically on a clash; where the
    filesystem has no hard links, falls back to a check followed by ``os.replace``."""
    if final.exists():
        return False
    try:
        os.link(part, final)
        return True
    except FileExistsError:
        return False
    except OSError:
        if final.exists():
            return False
        os.replace(part, final)
        return True


def _fsync_file(path: Path) -> None:
    with open(path, "rb+") as fh:
        fh.flush()
        os.fsync(fh.fileno())


def _fsync_dir(directory: Path) -> None:
    """Make the new name durable. Best effort: filesystems such as DrvFs refuse it."""
    try:
        fd = os.open(directory, os.O_RDONLY)
    except OSError:
        return
    try:
        os.fsync(fd)
    except OSError:
        pass
    finally:
        os.close(fd)
