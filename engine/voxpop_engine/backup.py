"""Database backups: ``daily`` and ``premigrate`` (SPEC §13.8.1-§13.8.2).

A backup is made like this: ``VACUUM INTO`` a hidden temporary copy beside the database (on a
read-only connection, so writes carry on), ``quick_check`` the copy, hash it, copy it to
``<Backups>/<name>.<8 hex>.part``, fsync, link it into place (never over an existing name), write
its ``.db.json`` sidecar, delete the temporary copy, prune. Names are
``voxpop-<YYYYMMDD-HHMMSSZ>-<reason>[-v<from>].db``. A backup holds the database only, never a key.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import secrets
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import TYPE_CHECKING, Final

from .library import _fsync_dir, _fsync_file, _link_no_clobber

if TYPE_CHECKING:  # pragma: no cover
    from .db import Database

log = logging.getLogger("voxpop.backup")

REASONS: Final = ("daily", "approval", "premigrate", "prerestore", "manual")
#: How many of each reason are kept; ``manual`` is never pruned automatically.
KEEP: Final = {"daily": 14, "approval": 14, "premigrate": 10, "prerestore": 5}
SIDECAR_SCHEMA: Final = 1
_NAME_RE: Final = re.compile(
    r"^voxpop-(\d{8})-(\d{6})Z-(daily|approval|premigrate|prerestore|manual)(?:-v(\d+))?\.db$")


class BackupError(RuntimeError):
    """A backup couldn't be made (the database copy failed quick_check, a name clashed, ...)."""


def backup_name(reason: str, when: datetime, from_version: int | None = None) -> str:
    if reason not in REASONS:
        raise ValueError(f"unknown backup reason {reason!r}")
    suffix = f"-v{int(from_version)}" if reason == "premigrate" and from_version is not None else ""
    return f"voxpop-{when.astimezone(timezone.utc):%Y%m%d-%H%M%SZ}-{reason}{suffix}.db"


def parse_name(name: str) -> tuple[str, str, int | None] | None:
    """``(stamp, reason, from_version)`` for a backup file name, else None."""
    m = _NAME_RE.match(name)
    if not m:
        return None
    return f"{m[1]}-{m[2]}", m[3], int(m[4]) if m[4] else None


def _iso(dt: datetime) -> str:
    dt = dt.astimezone(timezone.utc)
    return dt.strftime("%Y-%m-%dT%H:%M:%S.") + f"{dt.microsecond // 1000:03d}Z"


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _inspect(copy: Path) -> tuple[str, int, str | None]:
    """Open the copy read-only: (quick_check result, schema version, db_uuid or None)."""
    cx = sqlite3.connect(f"file:{copy.as_posix()}?mode=ro", uri=True)
    try:
        rows = [r[0] for r in cx.execute("PRAGMA quick_check").fetchall()]
        result = "ok" if rows == ["ok"] else "; ".join(map(str, rows[:5]))
        version = cx.execute("PRAGMA user_version").fetchone()[0]
        uuid = None
        try:
            row = cx.execute("SELECT value_json FROM properties WHERE key='db_uuid'").fetchone()
            if row:
                val = json.loads(row[0])
                uuid = val if isinstance(val, str) else None
        except (sqlite3.Error, ValueError):
            pass
        return result, version, uuid
    finally:
        cx.close()


def _write_atomic(final: Path, data: bytes) -> None:
    part = final.with_name(f"{final.name}.{secrets.token_hex(4)}.part")
    try:
        with open(part, "wb") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        if not _link_no_clobber(part, final):
            raise FileExistsError(f"Backup file already exists: {final}")
    finally:
        part.unlink(missing_ok=True)
    _fsync_dir(final.parent)


def make_backup(db: Database, backups_dir: str | Path, reason: str, *,
                tmp_dir: str | Path | None = None, now: datetime | None = None,
                from_version: int | None = None, chapter_id: str | None = None,
                app_version: str = "0.0.0", prune: bool = True) -> Path:
    """Make one backup and return its path. Raises ``BackupError`` (or ``OSError``)."""
    when = now or datetime.now(timezone.utc)
    name = backup_name(reason, when, from_version)
    backups = Path(backups_dir)
    final = backups / name
    tmp = Path(tmp_dir) if tmp_dir else db.path.parent
    backups.mkdir(parents=True, exist_ok=True)
    if final.exists():
        raise FileExistsError(f"Backup already exists: {final}")
    copy = tmp / f".backup-{secrets.token_hex(4)}.db"
    part = backups / f"{name}.{secrets.token_hex(4)}.part"
    try:
        db.backup_to(copy)
        result, version, uuid = _inspect(copy)
        if result != "ok":
            raise BackupError(f"The backup copy failed its integrity check ({result}); "
                              "no backup was kept.")
        digest, size = _sha256(copy), copy.stat().st_size
        with open(copy, "rb") as src, open(part, "wb") as dst:
            while chunk := src.read(1 << 20):
                dst.write(chunk)
        _fsync_file(part)
        if not _link_no_clobber(part, final):
            raise FileExistsError(f"Backup already exists: {final}")
        part.unlink(missing_ok=True)
        _fsync_dir(backups)
        sidecar = {"schema": SIDECAR_SCHEMA, "app": "VoxPop", "version": app_version,
                   "kind": "backup", "db_uuid": uuid, "written_at": _iso(datetime.now(timezone.utc)),
                   "record": {"schema_version": version, "reason": reason,
                              "chapter_id": chapter_id, "bytes": size, "sha256": digest,
                              "quick_check": result}}
        _write_atomic(final.with_name(name + ".json"),
                      json.dumps(sidecar, sort_keys=True, ensure_ascii=False).encode("utf-8"))
    finally:
        copy.unlink(missing_ok=True)
        part.unlink(missing_ok=True)
        for ext in ("-wal", "-shm", "-journal"):
            Path(str(copy) + ext).unlink(missing_ok=True)
    log.info("Database backed up to %s (%s)", final, reason)
    if prune:
        try:
            prune_backups(backups)
        except OSError as exc:  # pragma: no cover
            log.warning("Pruning backups failed: %s", exc)
    return final


def sidecar_ok(backup: Path) -> bool:
    """True when the backup's sidecar exists and parses as a backup sidecar."""
    try:
        data = json.loads(backup.with_name(backup.name + ".json").read_text("utf-8"))
        return data.get("kind") == "backup" and isinstance(data.get("record"), dict)
    except (OSError, ValueError, AttributeError):
        return False


def list_backups(backups_dir: str | Path) -> list[tuple[Path, str, str, int | None]]:
    """``(path, stamp, reason, from_version)`` for each backup, oldest first."""
    try:
        names = sorted(p.name for p in Path(backups_dir).iterdir() if p.is_file())
    except FileNotFoundError:
        return []
    out = []
    for n in names:
        parsed = parse_name(n)
        if parsed:
            out.append((Path(backups_dir) / n, *parsed))
    return sorted(out, key=lambda t: (t[1], t[0].name))


def prune_backups(backups_dir: str | Path, keep: dict[str, int] | None = None) -> list[Path]:
    """Per reason, keep the newest N; delete older backups with their sidecars. A backup whose
    sidecar is missing or unreadable is never deleted (it still counts toward the kept number).
    The newest backup of each reason is always kept."""
    limits = KEEP if keep is None else keep
    removed: list[Path] = []
    all_backups = list_backups(backups_dir)
    for reason, n in limits.items():
        mine = [b[0] for b in all_backups if b[2] == reason]
        for old in mine[:-max(n, 1)]:
            if not sidecar_ok(old):
                continue
            try:
                old.with_name(old.name + ".json").unlink(missing_ok=True)
                old.unlink()
            except OSError as exc:
                log.warning("Cannot delete old backup %s: %s", old, exc)
                continue
            removed.append(old)
    return removed


def daily_backup(db: Database, backups_dir: str | Path, *, tmp_dir: str | Path | None = None,
                 now: datetime | None = None, app_version: str = "0.0.0") -> Path | None:
    """Make today's (UTC) ``daily`` backup unless one exists. Returns its path or None."""
    when = now or datetime.now(timezone.utc)
    day = f"{when.astimezone(timezone.utc):%Y%m%d}"
    if any(b[2] == "daily" and b[1].startswith(day) for b in list_backups(backups_dir)):
        return None
    try:
        return make_backup(db, backups_dir, "daily", tmp_dir=tmp_dir, now=when,
                           app_version=app_version)
    except FileExistsError:
        return None


def premigrate_backup(db: Database, backups_dir: str | Path, from_version: int, *,
                      tmp_dir: str | Path | None = None, now: datetime | None = None,
                      app_version: str = "0.0.0") -> Path:
    return make_backup(db, backups_dir, "premigrate", tmp_dir=tmp_dir, now=now,
                       from_version=from_version, app_version=app_version)
