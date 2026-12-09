import json
import sqlite3
import threading
from datetime import datetime, timedelta, timezone

import pytest

from voxpop_engine import backup
from voxpop_engine.backup import (BackupError, daily_backup, list_backups, make_backup,
                                  parse_name, prune_backups, sidecar_ok)
from voxpop_engine.db import Database, DatabaseError

T0 = datetime(2026, 12, 8, 18, 15, 0, tzinfo=timezone.utc)


def m1(cx):
    cx.execute("CREATE TABLE properties (key TEXT PRIMARY KEY, value_json TEXT, updated_at TEXT)")
    cx.execute("INSERT INTO properties VALUES ('db_uuid', '\"%s\"', 'x')" % ("ab" * 16))
    cx.execute("CREATE TABLE t (id INTEGER PRIMARY KEY, v TEXT)")


@pytest.fixture
def env(tmp_path):
    home = tmp_path / "home"
    bdir = tmp_path / "Lib" / "Backups"
    db = Database(home / "db" / "voxpop.db", migrations=[m1], backups_dir=bdir)
    yield db, bdir, home
    db.close()


def check(path):
    cx = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)
    try:
        assert cx.execute("PRAGMA quick_check").fetchone()[0] == "ok"
    finally:
        cx.close()
    side = json.loads(path.with_name(path.name + ".json").read_text("utf-8"))
    assert side["kind"] == "backup" and side["record"]["quick_check"] == "ok"
    assert side["record"]["bytes"] == path.stat().st_size
    return side


def test_name_parse():
    n = backup.backup_name("premigrate", T0, 1)
    assert n == "voxpop-20261208-181500Z-premigrate-v1.db"
    assert parse_name(n) == ("20261208-181500", "premigrate", 1)
    assert parse_name("voxpop-20261208-181500Z-daily.db") == ("20261208-181500", "daily", None)
    assert parse_name("other-20261208.db") is None


def test_make_backup_sidecar_and_no_leftovers(env):
    db, bdir, home = env
    with db.write() as cx:
        cx.execute("INSERT INTO t(v) VALUES ('x')")
    p = make_backup(db, bdir, "manual", now=T0)
    side = check(p)
    assert side["db_uuid"] == "ab" * 16 and side["record"]["reason"] == "manual"
    assert side["record"]["schema_version"] == 1
    assert sorted(x.name for x in bdir.iterdir()) == [p.name, p.name + ".json"]
    assert not list((home / "db").glob(".backup-*"))
    with pytest.raises(FileExistsError):
        make_backup(db, bdir, "manual", now=T0)


def test_failed_quick_check_keeps_nothing(env, monkeypatch):
    db, bdir, home = env
    monkeypatch.setattr(backup, "_inspect", lambda c: ("row 1 missing", 1, None))
    with pytest.raises(BackupError):
        make_backup(db, bdir, "daily", now=T0)
    assert list(bdir.iterdir()) == []
    assert not list((home / "db").glob(".backup-*"))


def test_write_commits_while_backup_runs(env, monkeypatch):
    db, bdir, _ = env
    started, release = threading.Event(), threading.Event()
    real = backup._inspect

    def slow(copy):
        started.set()
        assert release.wait(10)
        return real(copy)
    monkeypatch.setattr(backup, "_inspect", slow)
    out = []
    th = threading.Thread(target=lambda: out.append(make_backup(db, bdir, "daily", now=T0)))
    th.start()
    assert started.wait(10)
    with db.write() as cx:           # commits while the backup is mid-flight
        cx.execute("INSERT INTO t(v) VALUES ('during')")
    release.set()
    th.join(10)
    check(out[0])
    assert db.read("SELECT count(*) c FROM t")[0]["c"] == 1


def test_daily_once_per_utc_day_and_prune(env):
    db, bdir, _ = env
    assert daily_backup(db, bdir, now=T0) is not None
    assert daily_backup(db, bdir, now=T0 + timedelta(hours=2)) is None
    for i in range(1, 20):
        assert daily_backup(db, bdir, now=T0 + timedelta(days=i)) is not None
    ds = [b for b in list_backups(bdir) if b[2] == "daily"]
    assert len(ds) == 14
    assert ds[-1][1].startswith("20261227")
    assert len([p for p in bdir.iterdir() if p.name.endswith(".json")]) == 14
    for b in ds:
        check(b[0])


def test_prune_per_reason_and_protections(env):
    db, bdir, _ = env
    for i in range(12):
        make_backup(db, bdir, "premigrate", now=T0 + timedelta(minutes=i), from_version=1,
                    prune=False)
    for i in range(3):
        make_backup(db, bdir, "manual", now=T0 + timedelta(minutes=i), prune=False)
    for i in range(7):
        make_backup(db, bdir, "prerestore", now=T0 + timedelta(minutes=i), prune=False)
    pm = [b[0] for b in list_backups(bdir) if b[2] == "premigrate"]
    pm[0].with_name(pm[0].name + ".json").unlink()          # no sidecar: never pruned
    removed = prune_backups(bdir)
    names = {b[2] for b in list_backups(bdir)}
    left = lambda r: [b[0] for b in list_backups(bdir) if b[2] == r]  # noqa: E731
    assert len(left("manual")) == 3 and len(left("prerestore")) == 5
    assert pm[0] in left("premigrate") and not sidecar_ok(pm[0])
    assert len(left("premigrate")) == 11 and pm[1] in removed and pm[2] not in removed
    assert not pm[1].with_name(pm[1].name + ".json").exists()
    assert names == {"premigrate", "manual", "prerestore"}


def test_premigrate_made_by_migration_and_failure_stops(tmp_path):
    home, bdir = tmp_path / "home", tmp_path / "B"
    Database(home / "db" / "voxpop.db", migrations=[m1], backups_dir=bdir).close()

    def m2(cx):
        cx.execute("CREATE TABLE u (id INTEGER)")
    d = Database(home / "db" / "voxpop.db", migrations=[m1, m2], backups_dir=bdir)
    assert d.premigrate_backup.name.endswith("-premigrate-v1.db")
    side = check(d.premigrate_backup)
    assert side["record"]["schema_version"] == 1
    d.close()
    # failing premigrate stops the migration; database untouched
    def m3(cx):
        cx.execute("CREATE TABLE w (id INTEGER)")
    from unittest import mock
    with mock.patch.object(backup, "_inspect", return_value=("bad", 2, None)):
        with pytest.raises(DatabaseError, match="Couldn't back up the database before migrating"):
            Database(home / "db" / "voxpop.db", migrations=[m1, m2, m3], backups_dir=bdir)
    cx = sqlite3.connect(home / "db" / "voxpop.db")
    assert cx.execute("PRAGMA user_version").fetchone()[0] == 2
    assert cx.execute("SELECT 1 FROM sqlite_master WHERE name='w'").fetchone() is None
    cx.close()
