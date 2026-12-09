"""Schema v1 and migration 1 (SPEC §12.4, §12.9.1, §12.10.1 rows "Schema" and "Rules")."""
from __future__ import annotations

import hashlib
import json
import re
import secrets
import sqlite3
from pathlib import Path

import pytest

from voxpop_engine import db as dbmod
from voxpop_engine.db import APPLICATION_ID, Database, DatabaseError, split_statements

ROOT = Path(__file__).resolve().parents[2]
SQL_FILE = ROOT / "engine" / "voxpop_engine" / "sql" / "schema_v1.sql"
SPEC = ROOT / "docs" / "SPEC.md"
T = "2026-12-08T18:15:00.000Z"


def _norm(sql: str) -> str:
    sql = re.sub(r"--[^\n]*", "", sql)
    return re.sub(r"\s+", " ", sql).strip()


def _spec_blocks() -> list[str]:
    text = SPEC.read_text(encoding="utf-8")
    start = text.index("### 12.4 Schema v1")
    end = text.index("### 12.5 ", start)
    return re.findall(r"```sql\n(.*?)\n```", text[start:end], flags=re.S)


def rid(p: str) -> str:
    return f"{p}_{secrets.token_hex(8)}"


def sha(s: str) -> str:
    return hashlib.sha256(s.encode()).hexdigest()


def _schema(cx: sqlite3.Connection) -> list[tuple]:
    return sorted(tuple(r) for r in cx.execute(
        "SELECT type, name, tbl_name, sql FROM sqlite_master WHERE name NOT LIKE 'sqlite_%'"))


@pytest.fixture
def db(tmp_path):
    d = Database(tmp_path / "db" / "voxpop.db", backups_dir=tmp_path / "Backups")
    yield d
    d.close()


@pytest.fixture
def cx(db):
    return db._conn()


def refused(cx, sql, args=()):
    with pytest.raises(sqlite3.Error):
        with cx:  # savepoint-free: statement-level failure leaves no change
            cx.execute(sql, args)


# -- the file, the spec and the runner ---------------------------------------


def test_sql_equals_spec_blocks():
    blocks = _spec_blocks()
    assert len(blocks) == 8
    spec_sql = _norm("\n".join(blocks))
    file_sql = _norm(SQL_FILE.read_text(encoding="utf-8"))
    # the file opens with its application_id pragma; the SPEC block holds it too
    assert spec_sql == file_sql


def test_statement_count_and_no_executescript():
    stmts = split_statements(SQL_FILE.read_text(encoding="utf-8"))
    assert len(stmts) == 112
    assert "executescript" not in Path(dbmod.__file__).read_text(encoding="utf-8").replace(
        "never ``executescript``", "")
    with pytest.raises(ValueError):
        split_statements("CREATE TABLE x (a")


def test_migrations_list():
    assert dbmod.MIGRATIONS == [dbmod.migration_1]
    assert dbmod.schema_version() == 1


def test_new_database_equals_schema_file_alone(db, cx):
    plain = sqlite3.connect(":memory:", isolation_level=None)
    plain.execute("PRAGMA foreign_keys=ON")
    plain.execute("BEGIN")
    for s in split_statements(SQL_FILE.read_text(encoding="utf-8")):
        plain.execute(s)
    plain.execute("COMMIT")
    assert _schema(cx) == _schema(plain)
    assert plain.execute("PRAGMA application_id").fetchone()[0] == APPLICATION_ID
    counts = {t: sum(1 for r in _schema(cx) if r[0] == t) for t in ("table", "trigger", "index")}
    assert counts["trigger"] == 29 and counts["table"] >= 40
    assert cx.execute("PRAGMA user_version").fetchone()[0] == 1
    assert cx.execute("PRAGMA foreign_key_check").fetchall() == []
    assert cx.execute("PRAGMA integrity_check").fetchone()[0] == "ok"


def test_migrations_row(cx):
    row = cx.execute("SELECT version, applied_at, app_version, backup_name, duration_ms "
                     "FROM migrations").fetchall()
    assert len(row) == 1 and row[0]["version"] == 1 and row[0]["backup_name"] is None
    assert re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z", row[0]["applied_at"])


def test_newer_schema_refused(tmp_path):
    Database(tmp_path / "v.db").close()
    cx = sqlite3.connect(tmp_path / "v.db")
    cx.execute("PRAGMA user_version = 2")
    cx.close()
    with pytest.raises(DatabaseError, match="newer than this VoxPop"):
        Database(tmp_path / "v.db")


def test_failed_migration_rolls_back_everything(tmp_path):
    def bad(cx):
        dbmod.migration_1(cx)
        cx.execute("SELECT * FROM nope")

    with pytest.raises(DatabaseError, match="Migration to schema v1 failed"):
        Database(tmp_path / "b.db", migrations=[bad])
    cx = sqlite3.connect(tmp_path / "b.db")
    assert cx.execute("SELECT count(*) FROM sqlite_master").fetchone()[0] == 0
    assert cx.execute("PRAGMA user_version").fetchone()[0] == 0
    cx.close()


# -- the guards ---------------------------------------------------------------


def _ins(cx, table, **cols):
    names = ",".join(cols)
    cx.execute(f"INSERT INTO {table}({names}) VALUES ({','.join('?' * len(cols))})",
               tuple(cols.values()))


@pytest.fixture
def world(cx):
    """A populated fixture: project, chapter, segment with text, recipe, work item."""
    w = {k: rid(k) for k in "pcsvwqt"}
    _ins(cx, "projects", id=w["p"], kind="booth", title="Booth", folder="Projects/booth_x",
         created_at=T, updated_at=T)
    _ins(cx, "chapters", id=w["c"], project_id=w["p"], position=1.0, kind="booth",
         created_at=T, updated_at=T)
    _ins(cx, "segments", id=w["s"], chapter_id=w["c"], position=1.0, created_at=T, updated_at=T)
    _ins(cx, "segment_texts", segment_id=w["s"], text_rev=1, manuscript_text="Hello there, Café.",
         spoken_text="Hello there, Cafe.", spoken_sha256=sha("Hello there, Cafe."), reason="new",
         created_at=T)
    _ins(cx, "recipes", id=w["q"], recipe_json=json.dumps({"engine_key": "chatterbox"}),
         engine_key="chatterbox", device="cpu", precision="fp32", fake=1, created_at=T)
    _ins(cx, "work_items", id=w["w"], kind="generate", lane="gpu", status="dispatched",
         origin="booth", reason="booth", seq=1, segment_id=w["s"], text_rev=1, attempt=1,
         engine_key="chatterbox", dispatch_n=1, created_at=T, updated_at=T)
    return w


def _take(w, tid):
    return dict(id=tid, segment_id=w["s"], text_rev=1, attempt=1, source="render",
                recipe_id=w["q"], work_item_id=w["w"], req_id=w["w"] + ":1",
                spoken_text="Hello there, Cafe.", spoken_sha256=sha("Hello there, Cafe."),
                path=f"work:takes/x/{tid}.flac", audio_sha256=sha("audio"), bytes=1000,
                sample_rate=24000, frames=24000, duration_s=1.0, created_at=T)


def test_second_booth_refused(cx, world):
    refused(cx, "INSERT INTO projects(id,kind,title,folder,created_at,updated_at) "
                "VALUES (?,?,?,?,?,?)", (rid("p"), "booth", "B2", "x", T, T))


def test_segment_text_revisions_and_fts(cx, world):
    row = cx.execute("SELECT text_rev, spoken_text FROM segments WHERE id=?", (world["s"],)).fetchone()
    assert (row[0], row[1]) == (1, "Hello there, Cafe.")
    refused(cx, "INSERT INTO segment_texts(segment_id,text_rev,manuscript_text,spoken_text,"
                "spoken_sha256,reason,created_at) VALUES (?,?,?,?,?,?,?)",
            (world["s"], 3, "x", "x", sha("x"), "edit", T))
    refused(cx, "UPDATE segment_texts SET spoken_text='y' WHERE segment_id=?", (world["s"],))
    assert cx.execute("SELECT count(*) FROM segments_fts WHERE segments_fts MATCH ?",
                      ('"cafe"*',)).fetchone()[0] == 1


def test_blocks_append_only_and_ordered(cx):
    p, c, b, m1, m2, m3 = (rid(x) for x in "pcbmmm")
    _ins(cx, "projects", id=p, kind="book", title="B", folder="Projects/b_x", created_at=T, updated_at=T)
    _ins(cx, "manuscript_revisions", id=m1, project_id=p, n=1, reason="import", created_at=T)
    _ins(cx, "manuscript_revisions", id=m2, project_id=p, n=2, parent_id=m1, reason="edit", created_at=T)
    _ins(cx, "manuscript_revisions", id=m3, project_id=p, n=3, reason="edit", created_at=T)
    _ins(cx, "chapters", id=c, project_id=p, position=1.0, created_at=T, updated_at=T)
    _ins(cx, "blocks", id=b, chapter_id=c, position=1.0, kind="paragraph", created_at=T)
    cx.execute("INSERT INTO block_texts VALUES (?,?,?,?,?)", (b, m1, "Night came in.", sha("a"), T))
    cx.execute("INSERT INTO block_texts VALUES (?,?,?,?,?)", (b, m2, "Night came in off.", sha("b"), T))
    assert cx.execute("SELECT text FROM blocks WHERE id=?", (b,)).fetchone()[0] == "Night came in off."
    b2 = rid("b")
    _ins(cx, "blocks", id=b2, chapter_id=c, position=2.0, kind="paragraph", created_at=T)
    cx.execute("INSERT INTO block_texts VALUES (?,?,?,?,?)", (b2, m3, "x", sha("x"), T))
    refused(cx, "INSERT INTO block_texts VALUES (?,?,?,?,?)", (b2, m1, "older", sha("o"), T))


def test_voice_rights_and_binding(cx):
    v, v2 = rid("v"), rid("v")
    _ins(cx, "voices", id=v, name="Ada", source="clone", folder="Voices/ada_x", created_at=T, updated_at=T)
    _ins(cx, "voice_rights", voice_id=v, basis="own_voice", label="voice_replica",
         self_declared_at=T, declaration_version=1, updated_at=T)
    refused(cx, "INSERT INTO voice_rights(voice_id,basis,label,updated_at) VALUES (?,?,?,?)",
            (rid("v"), "designed", "voice_replica", T))
    _ins(cx, "voices", id=v2, name="Preset", source="preset", bound_engine_key="qwen3tts",
         folder="Voices/preset_x", created_at=T, updated_at=T)
    refused(cx, "INSERT INTO voice_engines(voice_id,engine_key,updated_at) VALUES (?,?,?)",
            (v2, "chatterbox", T))
    _ins(cx, "voice_engines", voice_id=v2, engine_key="qwen3tts", updated_at=T)
    refused(cx, "UPDATE voices SET bound_engine_key='zonos3' WHERE id=?", (v2,))


def test_takes_attempts_provenance_circle_nq(cx, world):
    w = world
    t = w["t"]
    _ins(cx, "takes", **_take(w, t))
    refused(cx, f"INSERT INTO takes({','.join(_take(w, 'x'))}) VALUES ({','.join('?' * 17)})",
            tuple(_take(w, rid("t")).values()))  # second take for the same attempt
    refused(cx, "UPDATE takes SET seed=5 WHERE id=?", (t,))
    refused(cx, "DELETE FROM takes WHERE id=?", (t,))
    cx.execute("UPDATE takes SET notes='nice', keep=1, keep_reason='owner' WHERE id=?", (t,))
    cx.execute("UPDATE segments SET circled_take_id=?, circled_by='owner', circled_at=? WHERE id=?",
               (t, T, w["s"]))
    s2 = rid("s")
    _ins(cx, "segments", id=s2, chapter_id=w["c"], position=2.0, created_at=T, updated_at=T)
    refused(cx, "UPDATE segments SET circled_take_id=?, circled_by='owner', circled_at=? WHERE id=?",
            (t, T, s2))
    j, n = rid("j"), rid("n")
    _ins(cx, "judges", id=j, config_json="{}", created_at=T)
    base = "INSERT INTO nq_checks(id,kind,take_id,judge_id,state,expected_sha256,finished_at) VALUES (?,?,?,?,?,?,?)"
    refused(cx, base, (n, "take", t, j, "not_run", sha("e"), T))
    refused(cx, base, (n, "take", t, j, "fail", sha("e"), T))
    _ins(cx, "nq_checks", id=n, kind="take", take_id=t, judge_id=j, state="pass", score=9.4,
         expected_sha256=sha("e"), finished_at=T)


def test_derived_take_needs_parent_and_removed_needs_time(cx, world):
    w = world
    refused(cx, "INSERT INTO takes(id,segment_id,text_rev,attempt,source,spoken_text,spoken_sha256,"
                "path,audio_sha256,bytes,sample_rate,frames,duration_s,created_at) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (rid("t"), w["s"], 1, 1, "derived", "x", sha("x"), "work:a.flac", sha("a"), 10, 24000, 10,
             0.1, T))
    refused(cx, "UPDATE segments SET state='removed' WHERE id=?", (w["s"],))


def test_work_items(cx, world):
    w = world
    refused(cx, "INSERT INTO work_items(id,kind,lane,status,origin,reason,seq,segment_id,text_rev,"
                "attempt,engine_key,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (rid("w"), "generate", "gpu", "queued", "booth", "booth", 2, w["s"], 1, 1, "chatterbox", T, T))
    refused(cx, "UPDATE work_items SET status='done' WHERE id=?", (w["w"],))
    cx.execute("UPDATE work_items SET status='done', finished_at=? WHERE id=? AND status='dispatched' "
               "AND dispatch_n=1", (T, w["w"]))


def test_json_and_strict(cx):
    refused(cx, "INSERT INTO properties(key,value_json,updated_at) VALUES ('x','{bad',?)", (T,))
    refused(cx, "INSERT INTO perf_stats(engine_key,metric,samples,updated_at) VALUES ('e','rtf','many',?)",
            (T,))


def test_renders_seal_and_lexicon(cx, world):
    w = world
    r = rid("r")
    _ins(cx, "takes", **_take(w, w["t"]))
    _ins(cx, "renders", id=r, project_id=w["p"], chapter_id=w["c"], state="building", chain_json="{}",
         created_at=T)
    cx.execute("UPDATE renders SET state='current', path='work:masters/x.flac', audio_sha256=?, "
               "duration_s=10.0, manifest_sha256=? WHERE id=?", (sha("m"), sha("mf"), r))
    refused(cx, "UPDATE renders SET path='work:masters/y.flac' WHERE id=?", (r,))
    cx.execute("INSERT INTO render_segments(render_id,position,segment_id,take_id,text_rev,start_s,end_s)"
               " VALUES (?,?,?,?,?,?,?)", (r, 1, w["s"], w["t"], 1, 1.0, 2.0))
    lx = "INSERT INTO lexicon_entries(id,{}engine_key,term,say_as,status,source,created_at,updated_at) " \
         "VALUES (?,{}?,?,?,?,?,?,?)"
    cx.execute(lx.format("", ""), (rid("l"), "", "Cholmondeley", "Chumly", "accepted", "owner", T, T))
    refused(cx, lx.format("", ""), (rid("l"), "", "Cholmondeley", "Chumley", "accepted", "owner", T, T))
    cx.execute(lx.format("project_id,", "?,"),
               (rid("l"), w["p"], "", "Cholmondeley", "Chumley", "accepted", "owner", T, T))
    assert cx.execute("PRAGMA foreign_key_check").fetchall() == []
