"""Consistency checks and segment search (SPEC §12.10.1): each check catches its seeded fault."""
from __future__ import annotations

import pytest

from voxpop_engine import dbcheck, records, states
from voxpop_engine.db import Database
from voxpop_engine.ids import new_id

SHA = "a" * 64
NOW = "2026-12-09T10:00:00.000Z"


def recipe(**over):
    r = {"schema": 1, "engine_key": "fake", "model_key": None, "model_rev": None,
         "weights_sha256": None, "provider_model_id": None, "host_key": "fake",
         "host_version": "0.1+fake.1", "patch_set": None, "env_key": "fake", "env_lock_sha256": None,
         "runtime": None, "device": "cpu", "precision": "fp32", "voice_id": None,
         "voice_ref_sha256": None, "provider_voice_id": None, "params": {}, "sample_rate": 24000,
         "fake": True}
    r.update(over)
    return r


class World:
    """A small clean database: booth, two segments, a take with an NQ pass, a block, a voice."""

    def __init__(self, db: Database):
        self.db = db
        self.pid, self.cid = records.ensure_booth(db)
        self.voice = records.ensure_fixture_voice(db)
        self.recipe_id = records.ensure_recipe(db, recipe(voice_id=self.voice))
        self.judge = records.ensure_judge(db, {"model_key": "w", "model_rev": "1",
                                               "compute_type": "int8", "device": "cpu"})
        self.s1 = self.segment("Hello there.", 1)
        self.s2 = self.segment("Café au lait", 2)
        self.take = self.make_take(self.s1)
        self.block = self.make_block()

    def segment(self, text, pos):
        sid = new_id("s")
        with self.db.write() as cx:
            cx.execute("INSERT INTO segments (id, chapter_id, position, created_at, updated_at)"
                       " VALUES (?,?,?,?,?)", (sid, self.cid, pos, NOW, NOW))
            self.revise_cx(cx, sid, text)
        return sid

    def revise(self, sid, text):
        with self.db.write() as cx:
            self.revise_cx(cx, sid, text)

    @staticmethod
    def revise_cx(cx, sid, text):
        rev = cx.execute("SELECT text_rev FROM segments WHERE id=?", (sid,)).fetchone()[0] + 1
        cx.execute("INSERT INTO segment_texts (segment_id, text_rev, manuscript_text, spoken_text,"
                   " spoken_sha256, reason, created_at) VALUES (?,?,?,?,?,?,?)",
                   (sid, rev, text, text, SHA, "new" if rev == 1 else "booth_edit", NOW))
        states.recompute_segment_state_cx(cx, sid)

    def make_take(self, sid):
        tid, wid, nid = new_id("t"), new_id("w"), new_id("n")
        with self.db.write() as cx:
            cx.execute(
                "INSERT INTO work_items (id, kind, lane, status, origin, reason, seq, project_id,"
                " chapter_id, segment_id, text_rev, attempt, seed, engine_key, paid, dispatch_n,"
                " created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (wid, "generate", "cpu", "queued", "booth", "booth", states.next_seq(cx), self.pid,
                 self.cid, sid, 1, 1, 7, "fake", 0, 1, NOW, NOW))
            cx.execute("UPDATE work_items SET status='done', finished_at=? WHERE id=?", (NOW, wid))
            cx.execute(
                "INSERT INTO takes (id, segment_id, text_rev, attempt, source, recipe_id, spoken_text,"
                " spoken_sha256, work_item_id, path, audio_sha256, bytes, sample_rate, frames,"
                " duration_s, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (tid, sid, 1, 1, "render", self.recipe_id, "Hello there.", SHA, wid,
                 f"work:takes/{tid}.wav", SHA, 48000, 24000, 24000, 1.0, NOW))
            cx.execute("INSERT INTO nq_checks (id, kind, take_id, judge_id, state, score,"
                       " expected_sha256, finished_at) VALUES (?,?,?,?,?,?,?,?)",
                       (nid, "take", tid, self.judge, "pass", 9.0, SHA, NOW))
            cx.execute("UPDATE takes SET nq_state='pass', nq_score=9.0, nq_check_id=? WHERE id=?",
                       (nid, tid))
            states.recompute_segment_state_cx(cx, sid)
        return tid

    def make_block(self):
        bid, mid = new_id("b"), new_id("m")
        with self.db.write() as cx:
            cx.execute("INSERT INTO manuscript_revisions (id, project_id, n, reason, created_at)"
                       " VALUES (?,?,?,?,?)", (mid, self.pid, 1, "import", NOW))
            cx.execute("INSERT INTO blocks (id, chapter_id, position, kind, created_at)"
                       " VALUES (?,?,?,?,?)", (bid, self.cid, 1, "paragraph", NOW))
            cx.execute("INSERT INTO block_texts (block_id, manuscript_rev_id, text, text_sha256,"
                       " created_at) VALUES (?,?,?,?,?)", (bid, mid, "A paragraph.", SHA, NOW))
        return bid

    def fault(self, sql, args=(), *, drop=(), fk=True):
        """Seed a fault with raw SQL, optionally dropping triggers or switching foreign keys off."""
        with self.db.write() as cx:
            for trig in drop:
                cx.execute(f"DROP TRIGGER {trig}")
        cx = self.db._conn()
        if not fk:
            cx.execute("PRAGMA foreign_keys=OFF")
        try:
            with self.db.write() as w:
                w.execute(sql, args)
        finally:
            cx.execute("PRAGMA foreign_keys=ON")

    def problems(self, only=None):
        return dbcheck.check_database(self.db, only)


@pytest.fixture()
def w(tmp_path):
    with Database(tmp_path / "t.db") as d:
        yield World(d)


def test_clean_database_passes(w):
    assert w.problems() == []


def test_every_check_runs_and_is_named(w):
    for name in dbcheck.CHECKS:
        assert w.problems([name]) == []


def test_checks_use_a_read_only_connection(w):
    cx = w.db.open_readonly()
    try:
        assert dbcheck.run_checks(cx) == []
        with pytest.raises(Exception):
            cx.execute("DELETE FROM settings")
    finally:
        cx.close()


def only(problems, check):
    got = [p for p in problems if p.check == check]
    assert got, problems
    return got


def test_segment_text_fault(w):
    w.fault("UPDATE segments SET spoken_text = 'tampered' WHERE id = ?", (w.s2,))
    p = only(w.problems(), "segment_text")
    assert [x.record for x in p] == [w.s2]


def test_segment_text_rev_fault(w):
    w.fault("UPDATE segments SET text_rev = 5 WHERE id = ?", (w.s2,))
    assert only(w.problems(["segment_text"]), "segment_text")[0].record == w.s2


def test_block_text_fault(w):
    w.fault("UPDATE blocks SET text = 'tampered' WHERE id = ?", (w.block,))
    assert only(w.problems(), "block_text")[0].record == w.block


def test_segment_state_fault(w):
    w.fault("UPDATE segments SET state = 'failed' WHERE id = ?", (w.s2,))
    p = only(w.problems(), "segment_state")
    assert [x.record for x in p] == [w.s2]


def test_take_nq_fault_state_and_score(w):
    w.fault("UPDATE takes SET nq_state = 'listen' WHERE id = ?", (w.take,))
    assert only(w.problems(), "take_nq")[0].record == w.take


def test_take_nq_fault_score(w):
    w.fault("UPDATE takes SET nq_score = 1.0 WHERE id = ?", (w.take,))
    assert only(w.problems(["take_nq"]), "take_nq")


def test_take_nq_fault_check_of_another_take(w):
    other = w.make_take(w.s2)
    nid = w.db.read("SELECT nq_check_id FROM takes WHERE id = ?", (other,))[0][0]
    w.fault("UPDATE takes SET nq_check_id = ? WHERE id = ?", (nid, w.take))
    assert only(w.problems(["take_nq"]), "take_nq")[0].record == w.take


def test_voice_rights_fault(w):
    w.fault("DELETE FROM voice_rights WHERE voice_id = ?", (w.voice,))
    assert only(w.problems(), "voice_rights")[0].record == w.voice


def test_recipe_column_fault(w):
    w.fault("UPDATE recipes SET device = 'cuda' WHERE id = ?", (w.recipe_id,),
            drop=["recipes_no_update"])
    p = only(w.problems(), "recipe")
    assert p[0].record == w.recipe_id and "device" in p[0].detail


def test_recipe_id_fault(w):
    doc = dbcheck.canonical_json(recipe(precision="bf16"))
    w.fault("INSERT INTO recipes (id, recipe_json, engine_key, device, precision, fake, created_at)"
            " VALUES (?,?,?,?,?,?,?)", ("q_" + "0" * 16, doc, "fake", "cpu", "bf16", 1, NOW))
    p = only(w.problems(), "recipe")
    assert "not derived" in p[0].detail


def test_recipe_not_canonical_fault(w):
    w.fault("UPDATE recipes SET recipe_json = ? WHERE id = ?",
            (dbcheck.canonical_json(recipe(voice_id=w.voice)).replace(",", ", "), w.recipe_id),
            drop=["recipes_no_update"])
    assert any("canonical" in p.detail for p in only(w.problems(), "recipe"))


def test_judge_id_fault(w):
    w.fault("INSERT INTO judges (id, config_json, created_at) VALUES (?,?,?)",
            ("j_" + "0" * 16, '{"a":1}', NOW))
    assert only(w.problems(), "recipe")[0].table == "judges"


@pytest.mark.parametrize("bad", ["/etc/passwd", "C:\\x\\a.wav", "work:../x", "nowhere:a.wav"])
def test_stored_path_fault(w, bad):
    w.fault("UPDATE takes SET mirror_path = ? WHERE id = ?", (bad, w.take),
            drop=["takes_provenance_immutable"])
    assert only(w.problems(), "paths")[0].record == w.take


def test_take_path_fault(w):
    w.fault("UPDATE takes SET path = 'C:/abs.wav' WHERE id = ?", (w.take,),
            drop=["takes_provenance_immutable"])
    assert only(w.problems(), "paths")


def test_folder_fault(w):
    w.fault("UPDATE voices SET folder = '/abs/Voices/x' WHERE id = ?", (w.voice,))
    assert only(w.problems(), "paths")[0].record == w.voice


@pytest.mark.parametrize("bad", ["yesterday", "2026-12-09T10:00:00Z", "2026-13-09T10:00:00.000Z"])
def test_time_fault(w, bad):
    w.fault("UPDATE blocks SET created_at = ? WHERE id = ?", (bad, w.block))
    assert only(w.problems(), "ids_times")[0].record == w.block


def test_id_fault(w):
    w.fault("UPDATE segments SET block_id = 'b_nothex' WHERE id = ?", (w.s2,), fk=False)
    assert only(w.problems(), "ids_times")[0].record == w.s2


def test_check_only_filters(w):
    w.fault("UPDATE segments SET spoken_text = 'tampered' WHERE id = ?", (w.s2,))
    assert w.problems(["voice_rights"]) == []
    assert w.problems(["segment_text"])


# -- search ------------------------------------------------------------------------------------

def found(w, q, **kw):
    cx = w.db.open_readonly()
    try:
        return {r["id"] for r in dbcheck.search_segments(cx, q, **kw)}
    finally:
        cx.close()


@pytest.mark.parametrize("text,expected", [
    ("", None), ("   ", None), ("***", None), ('"', None),
    ("door", '"door"*'), ("door*", '"door"*'), ("door-slam", '"door"* AND "slam"*'),
    ("text:door", '"text"* AND "door"*'),
    ("NOT door OR NEAR(x)", '"NOT"* AND "door"* AND "OR"* AND "NEAR"* AND "x"*'),
    ("snake_case", '"snake"* AND "case"*'), ("café 90s", '"café"* AND "90s"*'),
])
def test_fts_query_sanitises(text, expected):
    assert dbcheck.fts_query(text) == expected


def test_search_after_insert_edit_and_removal(w):
    assert found(w, "hello") == {w.s1}
    s3 = w.segment("Quiet harbour", 3)
    assert found(w, "harbour") == {s3}
    w.revise(s3, "Loud market")
    assert found(w, "harbour") == set()
    assert found(w, "market") == {s3}
    w.fault("DELETE FROM segment_texts WHERE segment_id = ?", (s3,), drop=["segment_texts_no_delete"])
    w.fault("DELETE FROM segments WHERE id = ?", (s3,), fk=False)
    assert found(w, "market") == set()


def test_search_folds_accents_both_ways(w):
    assert found(w, "cafe") == {w.s2}
    assert found(w, "CAFÉ") == {w.s2}
    w.revise(w.s1, "Plain cafe here")
    assert found(w, "café") == {w.s1, w.s2}


def test_search_words_are_anded_prefixes(w):
    assert found(w, "caf lai") == {w.s2}
    assert found(w, "cafe hello") == set()


def test_search_skips_removed_segments(w):
    w.fault("UPDATE segments SET state = 'removed', removed_at = ? WHERE id = ?", (NOW, w.s2))
    assert found(w, "cafe") == set()
    assert found(w, "cafe", include_removed=True) == {w.s2}


def test_search_scopes_and_limit(w):
    assert found(w, "hello", chapter_id=w.cid) == {w.s1}
    assert found(w, "hello", chapter_id=new_id("c")) == set()
    assert found(w, "hello", project_id=w.pid) == {w.s1}
    assert len(found(w, "a", limit=1)) == 1


@pytest.mark.parametrize("q", ['"', '"unbalanced', "*", "NEAR(", "-", "a OR", "x:y", "(", "AND", "^a", "a*b",
                               "'; DROP TABLE segments; --"])
def test_hostile_search_input_is_harmless(w, q):
    found(w, q)          # no exception
    assert w.db.read("SELECT COUNT(*) FROM segments")[0][0] == 2
    assert w.problems() == []


def test_hostile_input_still_matches_words(w):
    assert found(w, '"hello"') == {w.s1}
    assert found(w, "-hello*") == {w.s1}
    assert found(w, "NOT hello") == set()
