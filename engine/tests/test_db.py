"""db.py plumbing: pragmas, open sequence refusals, locking, read-only connection (SPEC §12.2)."""
from __future__ import annotations

import sqlite3
import threading

import pytest

from voxpop_engine import db as dbmod
from voxpop_engine.db import APPLICATION_ID, Database, DatabaseError


def m1(cx):
    cx.execute("CREATE TABLE t (id INTEGER PRIMARY KEY, v TEXT) STRICT")


def m2(cx):
    cx.execute("ALTER TABLE t ADD COLUMN w TEXT")


def m2_bad(cx):
    cx.execute("ALTER TABLE t ADD COLUMN w TEXT")
    cx.execute("SELECT * FROM missing_table")


@pytest.fixture
def home(tmp_path):
    return tmp_path


def open_db(home, migs=(m1,), **kw):
    return Database(home / "db" / "voxpop.db", migrations=list(migs),
                    backups_dir=home / "Backups", backups_display="C:\\Lib\\Backups", **kw)


def raw(home, sql):
    cx = sqlite3.connect(home / "db" / "voxpop.db")
    try:
        return cx.execute(sql).fetchone()[0]
    finally:
        cx.close()


def test_new_database_pragmas_and_no_backup(home):
    with open_db(home) as d:
        cx = d._conn()
        assert cx.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
        assert cx.execute("PRAGMA synchronous").fetchone()[0] == 2
        assert cx.execute("PRAGMA foreign_keys").fetchone()[0] == 1
        assert cx.execute("PRAGMA busy_timeout").fetchone()[0] == 5000
        assert cx.execute("PRAGMA application_id").fetchone()[0] == APPLICATION_ID == 0x56504F50
        assert cx.execute("PRAGMA user_version").fetchone()[0] == 1
        assert d.premigrate_backup is None and d.schema_version == 1
    assert not (home / "Backups").exists()
    assert raw(home, "PRAGMA application_id") == APPLICATION_ID


def test_reopen_is_noop_and_close_twice(home):
    open_db(home).close()
    d = open_db(home)
    assert d.migrated_from is None
    d.close()
    d.close()
    with pytest.raises(RuntimeError):
        d.read("SELECT 1")


def test_sqlite_requirement(monkeypatch, home):
    monkeypatch.setattr(dbmod.sqlite3, "sqlite_version", "3.37.2")
    with pytest.raises(DatabaseError) as e:
        open_db(home)
    assert str(e.value) == ("SQLite 3.37.2 can't run VoxPop's database: "
                            "it needs 3.38.0 or newer, built with FTS5.")
    assert e.value.code == "db"


def test_real_sqlite_meets_requirement():
    dbmod.check_sqlite()  # the T0 requirement: >= 3.38 with FTS5


def test_wal_refused(monkeypatch, home):
    orig = dbmod._pragma

    def fake(cx, name):
        return "delete" if name == "journal_mode=WAL" else orig(cx, name)

    monkeypatch.setattr(dbmod, "_pragma", fake)
    with pytest.raises(DatabaseError) as e:
        open_db(home)
    p = home / "db" / "voxpop.db"
    assert str(e.value) == (f"SQLite refused WAL mode for {p}. "
                            "The database must be on WSL's ext4 disk, never under /mnt.")


def test_foreign_sqlite_file_refused_untouched(home):
    p = home / "db" / "voxpop.db"
    p.parent.mkdir()
    cx = sqlite3.connect(p)
    cx.execute("CREATE TABLE x (a)")
    cx.execute("PRAGMA application_id = 1234")
    cx.commit()
    cx.close()
    before = p.read_bytes()
    with pytest.raises(DatabaseError) as e:
        open_db(home)
    assert str(e.value) == f"{p} isn't a VoxPop database (application id 1234). Nothing was changed."
    assert p.read_bytes() == before


def test_unmarked_database_with_tables_refused(home):
    p = home / "db" / "voxpop.db"
    p.parent.mkdir()
    cx = sqlite3.connect(p)
    cx.execute("CREATE TABLE x (a)")
    cx.commit()
    cx.close()
    with pytest.raises(DatabaseError, match="application id 0"):
        open_db(home)


def test_non_sqlite_file_refused(home):
    p = home / "db" / "voxpop.db"
    p.parent.mkdir()
    p.write_bytes(b"this is not a database " * 50)
    with pytest.raises(DatabaseError, match="isn't a VoxPop database"):
        open_db(home)


def test_newer_schema_refused(home):
    open_db(home, (m1, m2)).close()
    with pytest.raises(DatabaseError) as e:
        open_db(home, (m1,))
    assert str(e.value) == ("This database is schema v2, newer than this VoxPop (schema v1). "
                            "Use a newer VoxPop, or restore an older backup from C:\\Lib\\Backups.")


def test_integrity_check_failure(monkeypatch, home):
    open_db(home).close()
    orig = dbmod._pragma
    monkeypatch.setattr(dbmod, "_pragma",
                        lambda cx, n: "row 1 missing" if n == "quick_check" else orig(cx, n))
    with pytest.raises(DatabaseError) as e:
        open_db(home)
    p = home / "db" / "voxpop.db"
    assert str(e.value) == (f"The database {p} failed its integrity check. "
                            "Restore a backup from C:\\Lib\\Backups (§13.8).")


def test_migration_backs_up_first_and_runs(home):
    with open_db(home) as d:
        with d.write() as cx:
            cx.execute("INSERT INTO t (v) VALUES ('keep')")
    d = open_db(home, (m1, m2))
    try:
        assert d.migrated_from == 1 and d.premigrate_backup is not None
        assert d.premigrate_backup.name.endswith("-premigrate-v1.db")
        assert d.read("SELECT v, w FROM t")[0]["v"] == "keep"
        b = sqlite3.connect(d.premigrate_backup)
        assert b.execute("SELECT v FROM t").fetchone()[0] == "keep"
        assert b.execute("PRAGMA user_version").fetchone()[0] == 1
        b.close()
    finally:
        d.close()


def test_backup_failure_changes_nothing(home):
    open_db(home).close()
    with pytest.raises(DatabaseError) as e:
        Database(home / "db" / "voxpop.db", migrations=[m1, m2])  # no backups folder
    assert str(e.value) == ("Couldn't back up the database before migrating it from v1 to v2: "
                            "no backups folder is configured. Nothing was changed.")
    assert raw(home, "PRAGMA user_version") == 1


def test_failed_migration_rolls_back(home):
    open_db(home).close()
    with pytest.raises(DatabaseError) as e:
        open_db(home, (m1, m2_bad))
    msg = str(e.value)
    assert msg.startswith("Migration to schema v2 failed: ")
    assert "The database is still at v1, and the backup voxpop-" in msg
    assert msg.endswith("is in C:\\Lib\\Backups.")
    assert raw(home, "PRAGMA user_version") == 1
    cols = sqlite3.connect(home / "db" / "voxpop.db").execute("PRAGMA table_info(t)").fetchall()
    assert [c[1] for c in cols] == ["id", "v"]


def test_failed_first_migration_new_database(home):
    def bad(cx):
        raise ValueError("boom")
    with pytest.raises(DatabaseError, match=r"Migration to schema v1 failed: boom\. The database is still at v0"):
        open_db(home, (bad,))
    assert raw(home, "PRAGMA user_version") == 0
    assert raw(home, "PRAGMA application_id") == 0


def test_post_migration_foreign_key_check(home):
    def m1fk(cx):
        cx.execute("CREATE TABLE p (id INTEGER PRIMARY KEY)")
        cx.execute("CREATE TABLE c (id INTEGER PRIMARY KEY, p INTEGER REFERENCES p(id))")
        cx.execute("INSERT INTO c VALUES (1, 99)")  # an orphan, unchecked while foreign_keys... inserted below

    def m2n(cx):
        pass

    # create at v1 with FKs off for the orphan
    p = home / "db" / "voxpop.db"
    p.parent.mkdir()
    raw_cx = sqlite3.connect(p)
    raw_cx.execute("PRAGMA application_id = %d" % APPLICATION_ID)
    raw_cx.execute("CREATE TABLE p (id INTEGER PRIMARY KEY)")
    raw_cx.execute("CREATE TABLE c (id INTEGER PRIMARY KEY, p INTEGER REFERENCES p(id))")
    raw_cx.execute("INSERT INTO c VALUES (1, 99)")
    raw_cx.execute("PRAGMA user_version = 1")
    raw_cx.commit()
    raw_cx.close()
    with pytest.raises(DatabaseError) as e:
        open_db(home, (lambda cx: None, m2n))
    assert str(e.value).startswith("After migrating to v2, the database failed foreign_key_check. Restore voxpop-")


def test_write_transaction_commit_rollback_and_nesting(home):
    with open_db(home) as d:
        with d.write() as cx:
            cx.execute("INSERT INTO t (v) VALUES ('a')")
            with d.write() as inner:
                assert inner is cx
                inner.execute("INSERT INTO t (v) VALUES ('b')")
        assert len(d.read("SELECT * FROM t")) == 2
        with pytest.raises(KeyError):
            with d.write() as cx:
                cx.execute("INSERT INTO t (v) VALUES ('c')")
                with d.write():
                    raise KeyError("x")
        assert len(d.read("SELECT * FROM t")) == 2
        assert not d._conn().in_transaction


def test_writes_serialised_across_threads(home):
    with open_db(home) as d:
        errs = []

        def work(n):
            try:
                for i in range(25):
                    with d.write() as cx:
                        cx.execute("INSERT INTO t (v) VALUES (?)", (f"{n}-{i}",))
            except Exception as exc:  # pragma: no cover
                errs.append(exc)

        ts = [threading.Thread(target=work, args=(n,)) for n in range(4)]
        [t.start() for t in ts]
        [t.join() for t in ts]
        assert not errs and d.read("SELECT count(*) c FROM t")[0]["c"] == 100


def test_readonly_connection_and_backup_do_not_hold_write_lock(home):
    with open_db(home) as d:
        with d.write() as cx:
            cx.execute("INSERT INTO t (v) VALUES ('a')")
            # while the write transaction is open (lock held by this thread), a second thread
            # can use the read-only connection and VACUUM INTO without waiting for it
            out = {}

            def other():
                ro = d.open_readonly()
                try:
                    out["rows"] = ro.execute("SELECT count(*) FROM t").fetchone()[0]
                    with pytest.raises(sqlite3.OperationalError):
                        ro.execute("INSERT INTO t (v) VALUES ('x')")
                finally:
                    ro.close()
                d.backup_to(home / "snap.db")

            th = threading.Thread(target=other)
            th.start()
            th.join(10)
            assert not th.is_alive()
        assert out["rows"] == 0  # uncommitted write is invisible
        assert sqlite3.connect(home / "snap.db").execute("PRAGMA application_id").fetchone()[0] == APPLICATION_ID
        with pytest.raises(FileExistsError):
            d.backup_to(home / "snap.db")


def test_close_checkpoints_wal(home):
    d = open_db(home)
    with d.write() as cx:
        cx.execute("INSERT INTO t (v) VALUES ('a')")
    d.close()
    wal = home / "db" / "voxpop.db-wal"
    assert not wal.exists() or wal.stat().st_size == 0
