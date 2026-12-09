"""The database file, connection, pragmas, open sequence and migration runner (SPEC §12.2).

Tables and migrations belong to later units; this module owns the plumbing. Migrations are
callables ``(sqlite3.Connection) -> None`` run inside one ``BEGIN IMMEDIATE`` transaction each.
"""
from __future__ import annotations

import logging
import sqlite3
import threading
import time
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Final

from .ids import IdCollisionError, canonical_json  # noqa: F401  (re-exported for the data layer)

log = logging.getLogger("voxpop.db")

APPLICATION_ID: Final = 1448103760  # 0x56504F50, "VPOP"
BUSY_TIMEOUT_MS: Final = 5000
MIN_SQLITE: Final = (3, 38, 0)

APP_VERSION: Final = "0.0.0"  # recorded in `migrations.app_version`; the release unit may override
SQL_DIR: Final = Path(__file__).resolve().parent / "sql"

Migration = Callable[[sqlite3.Connection], None]


def split_statements(sql: str) -> list[str]:
    """Split a ``.sql`` script statement by statement with ``complete_statement`` (SPEC §12.9.1).

    Whole-line comments and blank lines between statements are dropped.
    """
    stmts: list[str] = []
    buf = ""
    for line in sql.splitlines(keepends=True):
        if not buf and (not line.strip() or line.strip().startswith("--")):
            continue
        buf += line
        if sqlite3.complete_statement(buf):
            stmts.append(buf.strip())
            buf = ""
    if buf.strip():
        raise ValueError("trailing incomplete SQL statement: " + buf.strip()[:120])
    return stmts


def run_sql_file(cx: sqlite3.Connection, path: str | Path) -> int:
    """Run a ``.sql`` file inside the caller's transaction; never ``executescript``. Returns the count."""
    stmts = split_statements(Path(path).read_text(encoding="utf-8"))
    for stmt in stmts:
        cx.execute(stmt)
    return len(stmts)


def migration_1(cx: sqlite3.Connection) -> None:
    """Schema v1: ``sql/schema_v1.sql`` (SPEC §12.4)."""
    run_sql_file(cx, SQL_DIR / "schema_v1.sql")


# MIGRATIONS[k-1] takes the database from v(k-1) to vk. Append-only (SPEC §12.9.1).
MIGRATIONS: list[Migration] = [migration_1]


class DatabaseError(RuntimeError):
    """An open-sequence refusal. ``code`` is the ``VP_ERROR`` code ("db"); the text is the message."""

    code = "db"


def schema_version(migrations: Sequence[Migration] | None = None) -> int:
    return len(MIGRATIONS if migrations is None else migrations)


def check_sqlite(cx: sqlite3.Connection | None = None) -> None:
    """Step 1: SQLite >= 3.38.0 built with FTS5."""
    version = sqlite3.sqlite_version
    ok = tuple(int(p) for p in version.split(".")[:3]) >= MIN_SQLITE
    if ok:
        own = cx or sqlite3.connect(":memory:")
        try:
            opts = {r[0] for r in own.execute("PRAGMA compile_options")}
        finally:
            if cx is None:
                own.close()
        ok = "ENABLE_FTS5" in opts
    if not ok:
        raise DatabaseError(f"SQLite {version} can't run VoxPop's database: "
                            "it needs 3.38.0 or newer, built with FTS5.")


def _pragma(cx: sqlite3.Connection, name: str) -> Any:
    return cx.execute(f"PRAGMA {name}").fetchone()[0]


class Database:
    """The app's SQLite database. Thread-safe: one RLock around every public method."""

    def __init__(self, path: str | Path, *, migrations: Sequence[Migration] | None = None,
                 backups_dir: str | Path | None = None, backups_display: str | None = None,
                 ) -> None:
        self._path = Path(path)
        self._migrations = list(MIGRATIONS if migrations is None else migrations)
        self._backups_dir = Path(backups_dir) if backups_dir else None
        self._backups_shown = backups_display or (str(backups_dir) if backups_dir else "Backups")
        self._lock = threading.RLock()
        self._cx: sqlite3.Connection | None = None
        self.sqlite_version = sqlite3.sqlite_version
        self.migrated_from: int | None = None  # set when this open ran migrations
        self.premigrate_backup: Path | None = None
        check_sqlite()                                              # 1
        self._path.parent.mkdir(parents=True, exist_ok=True)
        existed = self._path.exists()
        cx = sqlite3.connect(str(self._path), check_same_thread=False, isolation_level=None,
                             timeout=BUSY_TIMEOUT_MS / 1000)
        try:
            cx.row_factory = sqlite3.Row
            self._open(cx, existed)
        except BaseException:
            try:
                cx.close()
            except Exception:  # pragma: no cover
                pass
            raise
        self._cx = cx

    # -- open sequence -----------------------------------------------------

    def _open(self, cx: sqlite3.Connection, existed: bool) -> None:
        path, backups = self._path, self._backups_shown
        # Step 3 is evaluated before the WAL switch, which rewrites the header of any SQLite file,
        # so a foreign file is refused untouched ("Nothing was changed").
        try:
            app_id = _pragma(cx, "application_id")
            version = _pragma(cx, "user_version")
            has_tables = cx.execute("SELECT 1 FROM sqlite_master LIMIT 1").fetchone() is not None
        except sqlite3.DatabaseError as exc:
            if "not a database" in str(exc) or "malformed" in str(exc):
                raise DatabaseError(f"{path} isn't a VoxPop database (application id unreadable). "
                                    "Nothing was changed.") from None
            raise
        fresh = app_id == 0 and version == 0 and not has_tables
        if not fresh and not (app_id == APPLICATION_ID and version >= 1):
            raise DatabaseError(f"{path} isn't a VoxPop database (application id {app_id}). "
                                "Nothing was changed.")
        mode = _pragma(cx, "journal_mode=WAL")                      # 2
        if str(mode).lower() != "wal":
            raise DatabaseError(f"SQLite refused WAL mode for {path}. "
                                "The database must be on WSL's ext4 disk, never under /mnt.")
        cx.execute("PRAGMA synchronous=FULL")
        cx.execute("PRAGMA foreign_keys=ON")
        cx.execute(f"PRAGMA busy_timeout={BUSY_TIMEOUT_MS}")
        check_sqlite(cx)

        target = len(self._migrations)
        if version > target:                                        # 4
            raise DatabaseError(f"This database is schema v{version}, newer than this VoxPop "
                                f"(schema v{target}). Use a newer VoxPop, or restore an older "
                                f"backup from {backups}.")
        if not fresh:
            if _pragma(cx, "quick_check") != "ok":                  # 5
                raise DatabaseError(f"The database {path} failed its integrity check. "
                                    f"Restore a backup from {backups} (§13.8).")
        if not fresh and version < target:                          # 6
            try:
                self.premigrate_backup = self._backup_premigrate(version)
            except Exception as exc:
                raise DatabaseError(f"Couldn't back up the database before migrating it from "
                                    f"v{version} to v{target}: {exc}. Nothing was changed.") from None
        if version < target:                                        # 7
            self.migrated_from = version
            self._migrate(cx, version, target)
            if not fresh:                                           # 8
                self._post_migration_checks(cx, target)

    def _backup_premigrate(self, version: int) -> Path:
        if self._backups_dir is None:
            raise RuntimeError("no backups folder is configured")
        from .backup import premigrate_backup  # late: backup.py imports library, not db
        return premigrate_backup(self, self._backups_dir, version, tmp_dir=self._path.parent,
                                 app_version=APP_VERSION)

    def _migrate(self, cx: sqlite3.Connection, current: int, target: int) -> None:
        for k in range(current + 1, target + 1):
            cx.execute("BEGIN IMMEDIATE")
            started = time.monotonic()
            try:
                if k == 1:
                    cx.execute(f"PRAGMA application_id = {APPLICATION_ID}")
                self._migrations[k - 1](cx)
                if cx.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='migrations'"
                              ).fetchone():
                    now = datetime.now(timezone.utc)
                    cx.execute(
                        "INSERT INTO migrations(version, applied_at, app_version, backup_name, "
                        "duration_ms) VALUES (?,?,?,?,?)",
                        (k, now.strftime("%Y-%m-%dT%H:%M:%S.") + f"{now.microsecond // 1000:03d}Z",
                         APP_VERSION, self.premigrate_backup.name if self.premigrate_backup else None,
                         int((time.monotonic() - started) * 1000)))
                cx.execute(f"PRAGMA user_version = {k}")
                cx.execute("COMMIT")
            except BaseException as exc:
                if cx.in_transaction:
                    cx.execute("ROLLBACK")
                name = self.premigrate_backup.name if self.premigrate_backup else "(none: new database)"
                raise DatabaseError(f"Migration to schema v{k} failed: {exc}. The database is "
                                    f"still at v{k - 1}, and the backup {name} is in "
                                    f"{self._backups_shown}.") from exc
            log.info("Database migrated to schema v%d", k)

    def _post_migration_checks(self, cx: sqlite3.Connection, target: int) -> None:
        name = self.premigrate_backup.name if self.premigrate_backup else "the backup"
        if cx.execute("PRAGMA foreign_key_check").fetchall():
            raise DatabaseError(f"After migrating to v{target}, the database failed "
                                f"foreign_key_check. Restore {name} from {self._backups_shown}.")
        if _pragma(cx, "quick_check") != "ok":
            raise DatabaseError(f"After migrating to v{target}, the database failed "
                                f"quick_check. Restore {name} from {self._backups_shown}.")

    # -- lifecycle -----------------------------------------------------------

    @property
    def path(self) -> Path:
        return self._path

    @property
    def schema_version(self) -> int:
        return len(self._migrations)

    def __enter__(self) -> Database:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    def close(self) -> None:
        """``PRAGMA optimize``, then ``wal_checkpoint(TRUNCATE)``, then close. Safe twice."""
        with self._lock:
            cx, self._cx = self._cx, None
            if cx is None:
                return
            try:
                cx.execute("PRAGMA optimize")
                cx.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            finally:
                cx.close()

    def open_readonly(self) -> sqlite3.Connection:
        """A second connection (``file:<path>?mode=ro``) for backups and checks; caller closes it."""
        cx = sqlite3.connect(f"file:{self._path.as_posix()}?mode=ro", uri=True,
                             check_same_thread=False, isolation_level=None,
                             timeout=BUSY_TIMEOUT_MS / 1000)
        cx.row_factory = sqlite3.Row
        cx.execute(f"PRAGMA busy_timeout={BUSY_TIMEOUT_MS}")
        return cx

    def backup_to(self, dest: str | Path, *, _during_open: bool = False) -> None:
        """``VACUUM INTO`` ``dest`` (which must not exist) via a read-only connection.

        Never takes the write lock, so the engine isn't stalled.
        """
        dest = Path(dest)
        if dest.exists():
            raise FileExistsError(f"Backup target already exists: {dest}")
        dest.parent.mkdir(parents=True, exist_ok=True)
        ro = self.open_readonly()
        try:
            ro.execute("VACUUM INTO ?", (str(dest),))
        finally:
            ro.close()

    def quick_check(self) -> bool:
        with self._lock:
            rows = [r[0] for r in self._conn().execute("PRAGMA quick_check").fetchall()]
        if rows != ["ok"]:
            log.error("quick_check failed for %s: %s", self._path, "; ".join(rows[:20]))
            return False
        return True

    # -- internals -----------------------------------------------------------

    def _conn(self) -> sqlite3.Connection:
        if self._cx is None:
            raise RuntimeError(f"Database {self._path} is closed")
        return self._cx

    @contextmanager
    def write(self) -> Iterator[sqlite3.Connection]:
        """Hold the lock and run the block in one IMMEDIATE transaction (re-entrant: nested joins)."""
        with self._lock:
            cx = self._conn()
            if cx.in_transaction:
                yield cx
                return
            cx.execute("BEGIN IMMEDIATE")
            try:
                yield cx
            except BaseException:
                cx.execute("ROLLBACK")
                raise
            cx.execute("COMMIT")

    def read(self, sql: str, args: Sequence[Any] = ()) -> list[sqlite3.Row]:
        with self._lock:
            return self._conn().execute(sql, args).fetchall()
