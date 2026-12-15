"""Start-up recovery (SPEC §13.5.2 steps 1-7, §12.11, §4.5 step 12)."""
from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from voxpop_engine import faults, nq, recovery
from voxpop_engine.db import Database
from voxpop_engine.ids import new_id
from test_takes import NOW, Boom, Env, killer
from test_nq import PASS_ROWS, asr_doc, make_take


def crash_env(db, paths, library, point):
    e = Env(db, paths, library)
    e.writer.crash = faults.CrashPoints(point, kill=killer())
    return e


def crashed_write(db, paths, library, point, paid=0):
    env = crash_env(db, paths, library, point)
    wid = env.item(env.segment(), paid=paid)
    with pytest.raises(Boom):
        env.write(wid, env.event(env.wav(env.tone())))
    return env, wid


def reopen(db, paths):
    db.close()
    return Database(paths.db_path)


def leftovers(paths):
    return [p for p in paths.work_dir.rglob("*") if p.is_file() and p.name.endswith(".part")]


def flacs(paths):
    return [p for p in (paths.work_dir / "takes").rglob("*.flac")]


def row(db, sql, args=()):
    return db.read(sql, args)[0]


def n(db, table):
    return row(db, f"SELECT count(*) c FROM {table}")["c"]


# -- each crash point of §13.5.1 ---------------------------------------------------------------

def test_crash_with_only_a_part_requeues_and_sweeps(db, paths, library):
    env, wid = crashed_write(db, paths, library, "take.part_written")
    assert len(leftovers(paths)) == 1
    rep = recovery.recover(db, library)
    assert leftovers(paths) == [] and flacs(paths) == []
    assert n(db, "takes") == 0 and n(db, "file_intents") == 0
    it = row(db, "SELECT status, dispatch_n, error_message FROM work_items WHERE id=?", (wid,))
    assert (it["status"], it["dispatch_n"]) == ("queued", 1)             # keeps dispatch_n
    assert it["error_message"] == "Interrupted by an engine restart"
    assert rep.requeued == [wid] and rep.paused and rep.pause_reason == "restart_recovery"
    assert list(paths.tmp_dir.iterdir()) == []                            # the host's wav is gone


@pytest.mark.parametrize("point", ["take.file_placed", "take.in_transaction"])
def test_crash_after_rename_adopts_the_take(db, paths, library, point):
    env, wid = crashed_write(db, paths, library, point)
    if point == "take.in_transaction":
        db = reopen(db, paths)
    try:
        notes = []
        rep = recovery.recover(db, library, publish=notes.append)
        assert n(db, "takes") == 1 and n(db, "file_intents") == 0
        t = row(db, "SELECT adopted, peaks, path, nq_state FROM takes")
        assert t["adopted"] == "crash" and t["peaks"] and len(flacs(paths)) == 1
        assert library.resolve(t["path"]).is_file()
        assert row(db, "SELECT status FROM work_items WHERE id=?", (wid,))["status"] == "done"
        assert row(db, "SELECT count(*) c FROM work_items WHERE kind='check'")["c"] == 1
        assert rep.adopted_takes and leftovers(paths) == [] and rep.paused
        assert notes and notes[0]["code"] == "restart_recovery"
        assert row(db, "SELECT state FROM segments")["state"] != "queued"   # the take counts
        # a second run changes nothing
        again = recovery.recover(db, library)
        assert not again.changed and n(db, "takes") == 1
    finally:
        if point == "take.in_transaction":
            db.close()


def test_crash_after_commit_needs_nothing_but_the_sweep(db, paths, library):
    env, wid = crashed_write(db, paths, library, "take.committed")
    assert any(paths.tmp_dir.iterdir())                                  # host output not yet deleted
    rep = recovery.recover(db, library)
    assert n(db, "takes") == 1 and row(db, "SELECT adopted FROM takes")["adopted"] is None
    assert row(db, "SELECT status FROM work_items WHERE id=?", (wid,))["status"] == "done"
    assert list(paths.tmp_dir.iterdir()) == [] and rep.tmp_swept >= 1
    assert not rep.changed and rep.pause_reason is None and rep.notice() is None


def test_part_with_the_right_hash_is_renamed_into_place(db, paths, library):
    env, wid = crashed_write(db, paths, library, "take.file_placed")
    final = flacs(paths)[0]
    part = final.with_name(final.name + ".deadbeef.part")
    intent = row(db, "SELECT files_json FROM file_intents")
    files = json.loads(intent["files_json"])
    files[0]["part"] = library.to_stored(part)
    with db.write() as cx:
        cx.execute("UPDATE file_intents SET files_json=?", (json.dumps(files),))
    os.replace(final, part)                                              # crashed before the rename
    recovery.recover(db, library)
    assert final.is_file() and not part.exists() and n(db, "takes") == 1
    assert row(db, "SELECT adopted FROM takes")["adopted"] == "crash"


@pytest.mark.parametrize("damage", ["corrupt", "missing"])
def test_lost_files_delete_the_intent_and_requeue(db, paths, library, damage):
    env, wid = crashed_write(db, paths, library, "take.file_placed")
    f = flacs(paths)[0]
    if damage == "corrupt":
        f.write_bytes(b"garbage")
    else:
        f.unlink()
    rep = recovery.recover(db, library)
    assert n(db, "takes") == 0 and n(db, "file_intents") == 0 and flacs(paths) == []
    assert row(db, "SELECT status FROM work_items WHERE id=?", (wid,))["status"] == "queued"
    assert len(rep.lost_intents) == 1 and rep.paused


def test_late_intent_is_not_applied_and_its_file_goes(db, paths, library):
    env, wid = crashed_write(db, paths, library, "take.file_placed")
    with db.write() as cx:                    # the dispatch moved on before the stop
        cx.execute("UPDATE work_items SET dispatch_n = 2 WHERE id=?", (wid,))
    rep = recovery.recover(db, library)
    assert n(db, "takes") == 0 and flacs(paths) == [] and n(db, "file_intents") == 0
    assert rep.lost_intents and row(db, "SELECT dispatch_n FROM work_items")["dispatch_n"] == 2


# -- step 2 ---------------------------------------------------------------------------------

def test_paid_item_is_held_never_requeued(db, paths, library):
    env = Env(db, paths, library)
    wid = env.item(env.segment(), paid=1)
    rep = recovery.recover(db, library)
    it = row(db, "SELECT status, dispatch_n, error_message FROM work_items WHERE id=?", (wid,))
    assert it["status"] == "check_before_resend" and it["dispatch_n"] == 1
    assert rep.held == [wid] and rep.requeued == [] and rep.paused
    assert "held" in rep.notice()["message"]
    assert not recovery.recover(db, library).changed                     # stays held, quietly


def test_waiting_goes_back_to_queued_and_clean_start_is_unchanged(db, paths, library):
    env = Env(db, paths, library)
    wid = env.item(env.segment(), dispatched=False)
    with db.write() as cx:
        cx.execute("UPDATE work_items SET status='waiting', wait_reason='lane_paused' WHERE id=?", (wid,))
    rep = recovery.recover(db, library)
    it = row(db, "SELECT status, wait_reason FROM work_items WHERE id=?", (wid,))
    assert (it["status"], it["wait_reason"]) == ("queued", None) and rep.reset_waiting == [wid]
    assert not rep.changed and rep.pause_reason is None


def test_dispatched_with_cancel_requested_is_cancelled(db, paths, library):
    env = Env(db, paths, library)
    wid = env.item(env.segment())
    with db.write() as cx:
        cx.execute("UPDATE work_items SET cancel_requested_at=? WHERE id=?", (NOW, wid))
    rep = recovery.recover(db, library)
    assert row(db, "SELECT status FROM work_items WHERE id=?", (wid,))["status"] == "cancelled"
    assert rep.cancelled == [wid]


def test_redispatch_gets_a_new_req_id(db, paths, library):
    env = Env(db, paths, library)
    wid = env.item(env.segment())
    recovery.recover(db, library)
    assert row(db, "SELECT dispatch_n FROM work_items WHERE id=?", (wid,))["dispatch_n"] == 1
    # the scheduler's next dispatch increments it: req_id '<id>:2'


# -- nq_words intent --------------------------------------------------------------------------

def test_nq_words_intent_is_adopted(db, library, monkeypatch):
    t = make_take(db)
    monkeypatch.setattr(nq, "apply_check_cx", lambda *a, **k: (_ for _ in ()).throw(Boom()))
    with pytest.raises(Boom):
        nq.check_take(db, library, t.take_id, result=asr_doc(PASS_ROWS), work_item_id=t.item,
                      dispatch_n=1)
    monkeypatch.undo()
    assert n(db, "file_intents") == 1 and n(db, "nq_checks") == 0
    rep = recovery.recover(db, library)
    assert n(db, "nq_checks") == 1 and n(db, "file_intents") == 0
    c = row(db, "SELECT words_path FROM nq_checks")
    assert library.resolve(c["words_path"]).is_file()
    assert row(db, "SELECT status FROM work_items WHERE id=?", (t.item,))["status"] == "done"
    assert row(db, "SELECT nq_state FROM takes")["nq_state"] == "pass" and rep.adopted


def test_nq_words_intent_with_lost_file_requeues_the_check(db, library, monkeypatch):
    t = make_take(db)
    monkeypatch.setattr(nq, "apply_check_cx", lambda *a, **k: (_ for _ in ()).throw(Boom()))
    with pytest.raises(Boom):
        nq.check_take(db, library, t.take_id, result=asr_doc(PASS_ROWS), work_item_id=t.item,
                      dispatch_n=1)
    monkeypatch.undo()
    words = json.loads(row(db, "SELECT files_json FROM file_intents")["files_json"])[0]["path"]
    library.resolve(words).unlink()
    recovery.recover(db, library)
    assert n(db, "nq_checks") == 0 and n(db, "file_intents") == 0
    it = row(db, "SELECT status, dispatch_n FROM work_items WHERE id=?", (t.item,))
    assert (it["status"], it["dispatch_n"]) == ("queued", 1)


# -- steps 3-5 ---------------------------------------------------------------------------------

def test_sweeps_parts_placeholders_and_tmp(db, paths, library):
    work = paths.work_dir / "takes" / "x"
    work.mkdir(parents=True)
    (work / "a.flac.0123abcd.part").write_bytes(b"half")
    (work / "keep.flac").write_bytes(b"real")
    (work / "notapart.part").write_bytes(b"x")                           # no 8-hex suffix: not ours
    exp = paths.library_root / "Exports"
    (exp / "book.m4b").write_bytes(b"")                                  # the empty placeholder
    (exp / "book.m4b.89abcdef.part").write_bytes(b"half")
    (exp / "done.m4b").write_bytes(b"real")
    (paths.tmp_dir / "sub").mkdir()
    (paths.tmp_dir / "sub" / "f.wav").write_bytes(b"x")
    (paths.tmp_dir / "g.wav").write_bytes(b"x")
    rep = recovery.recover(db, library)
    assert not (work / "a.flac.0123abcd.part").exists() and (work / "keep.flac").exists()
    assert (work / "notapart.part").exists()
    assert not (exp / "book.m4b").exists() and not (exp / "book.m4b.89abcdef.part").exists()
    assert (exp / "done.m4b").read_bytes() == b"real"
    assert list(paths.tmp_dir.iterdir()) == [] and paths.tmp_dir.is_dir()
    assert len(rep.parts_swept) == 3 and not rep.changed


def test_finishes_a_purge_left_in_purging(db, paths, library):
    env = Env(db, paths, library)
    wid = env.item(env.segment())
    out = env.write(wid, env.event(env.wav(env.tone())))
    p = library.resolve(out.path)
    with db.write() as cx:
        cx.execute("UPDATE takes SET file_state='purging' WHERE id=?", (out.take_id,))
    rep = recovery.recover(db, library)
    t = row(db, "SELECT file_state, file_state_at FROM takes")
    assert t["file_state"] == "purged" and t["file_state_at"] and not p.exists()
    assert rep.purges_finished == [out.take_id] and rep.paused
