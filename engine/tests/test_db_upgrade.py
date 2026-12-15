"""Schema upgrade and refusal on the committed exit fixtures (SPEC 9.12, 12.10.2).

Each fixture is copied into a temporary root and opened with the current engine: the migrations
succeed, ``quick_check`` is ``ok``, dbcheck finds nothing, and the stored sample rows read back.
A database one schema version newer than the engine is refused with ``VP_ERROR`` ``db`` (1.6).
"""
from __future__ import annotations

import json
import shutil
import sqlite3
from pathlib import Path
from typing import Any

import pytest

from voxpop_engine import dbcheck
from voxpop_engine.db import Database, DatabaseError, schema_version

FIXTURES = Path(__file__).parent / "fixtures" / "db"
NAMES = sorted(p.stem for p in FIXTURES.glob("m*-exit.db"))
MAX_BYTES = 5 * 1024 * 1024


def test_the_m0_fixture_exists() -> None:
    assert "m0-exit" in NAMES


def real_problems(db: Database) -> list[dbcheck.Problem]:
    """dbcheck's findings less one known false positive: ``perf_stats.voice_id`` is ``''`` for "no
    voice" (the schema's default and primary-key sentinel), which ``ids_times`` reads as a bad id.
    Errata fixture-db 1; remove this filter when dbcheck skips that sentinel."""
    return [p for p in dbcheck.check_database(db)
            if not (p.table == "perf_stats" and p.detail.startswith("voice_id: not a valid id: ''"))]


@pytest.fixture
def copy(vp_root: Path) -> Any:
    def make(name: str) -> Path:
        dest = vp_root / "home" / "db" / "voxpop.db"
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(FIXTURES / f"{name}.db", dest)
        return dest
    return make


@pytest.mark.parametrize("name", NAMES)
def test_a_fixture_is_small_and_its_summary_matches(name: str) -> None:
    assert (FIXTURES / f"{name}.db").stat().st_size <= MAX_BYTES
    summary = json.loads((FIXTURES / f"{name}.json").read_text())
    assert summary["schema"] == 1 and summary["user_version"] >= 1
    assert sum(summary["counts"].values()) > 0


@pytest.mark.parametrize("name", NAMES)
def test_a_fixture_opens_with_the_current_engine_and_reads_back(name: str, copy: Any,
                                                                  vp_root: Path) -> None:
    summary = json.loads((FIXTURES / f"{name}.json").read_text())
    path = copy(name)
    with Database(path, backups_dir=vp_root / "backups") as db:
        assert db.schema_version == schema_version()
        assert db.quick_check()
        assert real_problems(db) == []
        for table, count in summary["counts"].items():
            assert db.read(f'SELECT COUNT(*) n FROM "{table}"')[0]["n"] == count, table
        for table, rows in summary["rows"].items():
            for row in rows:
                # the whole stored row must read back (IS compares NULLs too)
                # (a BLOB column is stored as upper-case hex in the summary, as SQL hex() gives it)
                where = " AND ".join(f'(CASE typeof("{k}") WHEN \'blob\' THEN hex("{k}") '
                                     f'ELSE "{k}" END) IS ?' for k in row)
                args = list(row.values())
                got = db.read(f'SELECT COUNT(*) n FROM "{table}" WHERE {where}', args)
                assert got[0]["n"] >= 1, (table, row)


@pytest.mark.parametrize("name", NAMES)
def test_a_newer_schema_is_refused_with_the_db_code(name: str, copy: Any, vp_root: Path) -> None:
    path = copy(name)
    cx = sqlite3.connect(str(path))
    cx.execute(f"PRAGMA user_version = {schema_version() + 1}")
    cx.close()
    with pytest.raises(DatabaseError) as exc:
        Database(path, backups_dir=vp_root / "backups")
    assert exc.value.code == "db" and "newer" in str(exc.value)
