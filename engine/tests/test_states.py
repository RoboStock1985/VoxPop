"""States, completion transactions and measurements (SPEC §12.6, §12.7 items 3-4, §12.4.6, §12.10.1)."""
from __future__ import annotations

import pytest

from voxpop_engine import records, states
from voxpop_engine.db import Database
from voxpop_engine.ids import new_id, now_iso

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


class Env:
    def __init__(self, db):
        self.db = db
        self.pid, self.cid = records.ensure_booth(db)
        self.pos = 0

    def segment(self, text="Hello there."):
        self.pos += 1
        sid = new_id("s")
        with self.db.write() as cx:
            cx.execute("INSERT INTO segments (id, chapter_id, position, created_at, updated_at)"
                       " VALUES (?,?,?,?,?)", (sid, self.cid, self.pos, NOW, NOW))
        self.revise(sid, text)
        return sid

    def revise(self, sid, text):
        with self.db.write() as cx:
            rev = cx.execute("SELECT text_rev FROM segments WHERE id=?", (sid,)).fetchone()[0] + 1
            cx.execute("INSERT INTO segment_texts (segment_id, text_rev, manuscript_text, spoken_text,"
                       " spoken_sha256, reason, created_at) VALUES (?,?,?,?,?,?,?)",
                       (sid, rev, text, text, SHA, "new" if rev == 1 else "booth_edit", NOW))
            states.recompute_segment_state_cx(cx, sid)
        return rev

    def item(self, sid, rev=None, attempt=1, status="queued", paid=0, kind="generate"):
        wid = new_id("w")
        with self.db.write() as cx:
            if rev is None:
                rev = cx.execute("SELECT text_rev FROM segments WHERE id=?", (sid,)).fetchone()[0]
            cx.execute(
                "INSERT INTO work_items (id, kind, lane, status, origin, reason, seq, project_id, chapter_id,"
                " segment_id, text_rev, attempt, seed, engine_key, paid, dispatch_n, created_at, updated_at)"
                " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (wid, kind, "cpu", "queued", "booth", "booth", states.next_seq(cx), self.pid, self.cid, sid,
                 rev, attempt, 7, "fake", paid, 0, NOW, NOW))
            states.recompute_segment_state_cx(cx, sid)
        if status != "queued":
            self.set_status(wid, status)
        return wid

    def set_status(self, wid, status):
        with self.db.write() as cx:
            sid = cx.execute("SELECT segment_id FROM work_items WHERE id=?", (wid,)).fetchone()[0]
            if status == "dispatched":
                cx.execute("UPDATE work_items SET status='dispatched', dispatch_n=dispatch_n+1,"
                           " started_at=? WHERE id=?", (NOW, wid))
            elif status in ("failed", "quarantined"):
                cx.execute("UPDATE work_items SET status=?, finished_at=?, error_code='x', error_message='x'"
                           " WHERE id=?", (status, NOW, wid))
            elif status in ("cancelled", "done"):
                cx.execute("UPDATE work_items SET status=?, finished_at=? WHERE id=?", (status, NOW, wid))
            else:
                cx.execute("UPDATE work_items SET status=? WHERE id=?", (status, wid))
            states.recompute_segment_state_cx(cx, sid)

    def state(self, sid):
        return self.db.read("SELECT state FROM segments WHERE id=?", (sid,))[0]["state"]

    def take_row(self, **over):
        t = {"spoken_text": "Hello there.", "spoken_sha256": SHA, "path": f"takes/{new_id('t')}.wav",
             "audio_sha256": SHA, "bytes": 48000, "sample_rate": 24000, "frames": 24000,
             "duration_s": 1.0, "gen_s": 0.5}
        t.update(over)
        return t

    def complete(self, wid, n=None, **take):
        if n is None:
            n = self.db.read("SELECT dispatch_n FROM work_items WHERE id=?", (wid,))[0]["dispatch_n"]
        return states.complete_generate(self.db, wid, n, self.take_row(**take), recipe(), {"ok": True}, now=NOW)

    def add_take(self, sid, nq="not_run", rev=None, attempt=1):
        """A bare take for state tests (via a done generate item)."""
        wid = self.item(sid, rev=rev, attempt=attempt, status="dispatched")
        c = self.complete(wid)
        tid = c.take_id
        if nq != "not_run":
            self.nq(tid, nq)
        return tid

    def nq(self, tid, state):
        with self.db.write() as cx:
            judge = records.ensure_judge(self.db, {"model_key": "w", "model_rev": "1",
                                                   "compute_type": "int8", "device": "cpu"})
            nid = new_id("n")
            cx.execute("INSERT INTO nq_checks (id, kind, take_id, judge_id, state, expected_sha256, finished_at)"
                       " VALUES (?,?,?,?,?,?,?)", (nid, "take", tid, judge, state, SHA, NOW))
            cx.execute("UPDATE takes SET nq_state=?, nq_check_id=? WHERE id=?", (state, nid, tid))

    def circle(self, sid, tid, by="nq"):
        with self.db.write() as cx:
            cx.execute("UPDATE segments SET circled_take_id=?, circled_by=?, circled_at=? WHERE id=?",
                       (tid, by, NOW, sid))
            states.recompute_segment_state_cx(cx, sid)

    def flag(self, sid, state="open"):
        with self.db.write() as cx:
            cx.execute("INSERT INTO flags (id, chapter_id, segment_id, source, category, message, state,"
                       " reason_code, created_at, updated_at, resolved_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                       (new_id("f"), self.cid, sid, "nq", "x", "m", state,
                        "r" if state == "accepted" else None, NOW, NOW,
                        NOW if state in ("accepted", "closed", "withdrawn") else None))
            states.recompute_segment_state_cx(cx, sid)

    def mismatches(self):
        return states.state_mismatches(self.db)


@pytest.fixture()
def env(tmp_path):
    with Database(tmp_path / "t.db") as d:
        yield Env(d)


# -- segment state rows ---------------------------------------------------------------------

def test_pending_queued_rendering_failed(env):
    s = env.segment()
    assert env.state(s) == "pending"
    w = env.item(s)
    assert env.state(s) == "queued"
    env.set_status(w, "waiting")
    assert env.state(s) == "queued"
    env.set_status(w, "queued")
    env.set_status(w, "dispatched")
    assert env.state(s) == "rendering"
    env.set_status(w, "failed")
    assert env.state(s) == "failed"
    w2 = env.item(s, attempt=2)
    assert env.state(s) == "queued"
    env.set_status(w2, "cancelled")
    assert env.state(s) == "pending"      # the last item ended cancelled, not failed
    w3 = env.item(s, attempt=3, status="dispatched")
    env.set_status(w3, "quarantined")
    assert env.state(s) == "failed"
    assert env.mismatches() == []


def test_removed_and_skipped_win(env):
    s = env.segment()
    env.item(s, status="dispatched")
    with env.db.write() as cx:
        cx.execute("UPDATE chapters SET narrate=0, skip_reason='x' WHERE id=?", (env.cid,))
        assert states.recompute_segment_state_cx(cx, s) == "skipped"
        cx.execute("UPDATE chapters SET narrate=1, skip_reason=NULL WHERE id=?", (env.cid,))
        cx.execute("UPDATE segments SET removed_at=?, state='removed' WHERE id=?", (NOW, s))
        assert states.segment_state(cx, s) == "removed"


def test_skipped_by_block(env):
    s = env.segment()
    bid = new_id("b")
    with env.db.write() as cx:
        cx.execute("INSERT INTO blocks (id, chapter_id, position, kind, narrate, skip_reason, created_at)"
                   " VALUES (?,?,1,'paragraph',0,'x',?)", (bid, env.cid, NOW))
        cx.execute("UPDATE segments SET block_id=? WHERE id=?", (bid, s))
        assert states.recompute_segment_state_cx(cx, s) == "skipped"


def test_take_then_checking_then_verdicts(env):
    s = env.segment()
    t = env.add_take(s)
    assert env.state(s) == "checking"          # the NQ check item is queued
    chk = env.db.read("SELECT id FROM work_items WHERE kind='check' AND take_id=?", (t,))[0]["id"]
    env.set_status(chk, "done")
    assert env.state(s) == "listen"            # takes exist, none circled
    env.nq(t, "pass")
    env.circle(s, t)
    assert env.state(s) == "pass"
    env.flag(s, "open")
    assert env.state(s) == "listen"
    env.flag(s, "accepted")                    # resolved flags do not count; the open one still does
    assert env.state(s) == "listen"
    with env.db.write() as cx:
        cx.execute("UPDATE flags SET state='withdrawn', resolved_at=? WHERE state='open'", (NOW,))
        states.recompute_segment_state_cx(cx, s)
    assert env.state(s) == "pass"
    assert env.mismatches() == []


def test_retry_failed_and_listen_verdicts(env):
    s = env.segment()
    t = env.add_take(s, nq="retry")
    env.set_status(env.db.read("SELECT id FROM work_items WHERE kind='check'")[0]["id"], "done")
    env.circle(s, t)
    assert env.state(s) == "failed"
    s2 = env.segment("Two.")
    t2 = env.add_take(s2, nq="listen")
    env.set_status(env.db.read("SELECT id FROM work_items WHERE kind='check' AND take_id=?", (t2,))[0]["id"], "done")
    env.circle(s2, t2)
    assert env.state(s2) == "listen"
    s3 = env.segment("Three.")
    t3 = env.add_take(s3)                       # not_run never counts as pass
    env.set_status(env.db.read("SELECT id FROM work_items WHERE kind='check' AND take_id=?", (t3,))[0]["id"], "done")
    env.circle(s3, t3)
    assert env.state(s3) == "listen"


def test_old_circle_is_stale(env):
    s = env.segment()
    t = env.add_take(s, nq="pass")
    env.set_status(env.db.read("SELECT id FROM work_items WHERE kind='check'")[0]["id"], "done")
    env.circle(s, t)
    assert env.state(s) == "pass"
    env.revise(s, "Changed text.")
    assert env.state(s) == "pending"
    env.item(s)
    assert env.state(s) == "queued"
    assert env.mismatches() == []


def test_chapter_recompute_and_counts(env):
    s1, s2 = env.segment("a"), env.segment("b")
    env.item(s1)
    with env.db.write() as cx:
        cx.execute("UPDATE segments SET state='pass' WHERE id=?", (s2,))   # corrupt on purpose
    assert len(env.mismatches()) == 1
    with env.db.write() as cx:
        assert states.recompute_chapter_cx(cx, env.cid) == 1
    assert env.mismatches() == []
    assert states.chapter_counts(env.db, env.cid) == {"queued": 1, "pending": 1}


def test_scripted_scenario_recompute_equals_stored(env):
    segs = [env.segment(f"Line {i}.") for i in range(6)]
    ws = [env.item(s) for s in segs]
    env.set_status(ws[0], "dispatched")
    env.set_status(ws[1], "dispatched")
    env.set_status(ws[2], "waiting")
    env.set_status(ws[3], "dispatched"); env.set_status(ws[3], "failed")
    c = env.complete(ws[0])
    env.nq(c.take_id, "pass")
    env.circle(segs[0], c.take_id)
    env.revise(segs[1], "Late edit.")             # in flight on the old revision
    c1 = env.complete(ws[1])
    assert c1.outcome == "stale"
    env.complete(ws[4], n=1)                      # late: never dispatched
    assert env.mismatches() == []


# -- completion -----------------------------------------------------------------------------

def test_completion_stores_take_queues_check(env):
    s = env.segment()
    w = env.item(s, status="dispatched")
    c = env.complete(w)
    assert c.outcome == "stored" and c.applied and c.check_item_id and c.mirror_item_id is None
    row = env.db.read("SELECT * FROM takes WHERE id=?", (c.take_id,))[0]
    assert (row["segment_id"], row["text_rev"], row["attempt"], row["seed"]) == (s, 1, 1, 7)
    assert row["work_item_id"] == w and row["req_id"] == f"{w}:1" and row["source"] == "render"
    item = env.db.read("SELECT * FROM work_items WHERE id=?", (w,))[0]
    assert item["status"] == "done" and item["finished_at"] and item["result_json"] == '{"ok":true}'
    chk = env.db.read("SELECT * FROM work_items WHERE id=?", (c.check_item_id,))[0]
    assert chk["kind"] == "check" and chk["take_id"] == c.take_id and chk["status"] == "queued"
    assert env.state(s) == "checking"
    assert env.db.read("SELECT count(*) c FROM recipes")[0]["c"] == 1


def test_completion_deletes_file_intent_and_queues_mirror(env):
    s = env.segment()
    w = env.item(s, status="dispatched", paid=1)
    tid = new_id("t")
    with env.db.write() as cx:
        cx.execute("INSERT INTO file_intents (kind, record_id, files_json, apply_json, created_at)"
                   " VALUES ('take',?,'[]','{}',?)", (tid, NOW))
    c = states.complete_generate(env.db, w, 1, env.take_row(id=tid), recipe(), None, now=NOW)
    assert c.take_id == tid and c.mirror_item_id
    assert env.db.read("SELECT count(*) c FROM file_intents")[0]["c"] == 0
    t = env.db.read("SELECT paid, mirror_state FROM takes WHERE id=?", (tid,))[0]
    assert (t["paid"], t["mirror_state"]) == (1, "pending")
    m = env.db.read("SELECT kind, lane, paid FROM work_items WHERE id=?", (c.mirror_item_id,))[0]
    assert (m["kind"], m["lane"], m["paid"]) == ("mirror", "io", 1)


def test_late_result_changes_nothing(env):
    s = env.segment()
    w = env.item(s, status="dispatched")
    for status in ("queued", "cancelled"):          # re-queued after an infra failure, then cancelled
        with env.db.write() as cx:
            cx.execute("UPDATE work_items SET status='queued' WHERE id=?", (w,)) if status == "queued" else \
                cx.execute("UPDATE work_items SET status='cancelled', finished_at=? WHERE id=?", (NOW, w))
        before = env.db.read("SELECT count(*) c FROM takes")[0]["c"], env.db.read("SELECT count(*) c FROM work_items")[0]["c"]
        c = env.complete(w, n=1)
        assert c.outcome == "late" and not c.applied and c.take_id is None
        assert (env.db.read("SELECT count(*) c FROM takes")[0]["c"],
                env.db.read("SELECT count(*) c FROM work_items")[0]["c"]) == before
    assert env.db.read("SELECT status FROM work_items WHERE id=?", (w,))[0]["status"] == "cancelled"


def test_wrong_dispatch_is_late(env):
    s = env.segment()
    w = env.item(s, status="dispatched")           # dispatch_n 1
    with env.db.write() as cx:                      # re-dispatched: now dispatch 2
        cx.execute("UPDATE work_items SET status='queued' WHERE id=?", (w,))
        cx.execute("UPDATE work_items SET status='dispatched', dispatch_n=2 WHERE id=?", (w,))
    assert env.complete(w, n=1).outcome == "late"
    assert env.db.read("SELECT count(*) c FROM takes")[0]["c"] == 0
    assert env.complete(w, n=2).outcome == "stored"


def test_stale_result_keeps_take_leaves_segment(env):
    s = env.segment("Old text.")
    w = env.item(s, status="dispatched")
    env.revise(s, "New text.")
    assert env.state(s) == "pending"
    c = env.complete(w)
    assert c.outcome == "stale" and c.applied and c.take_id and c.check_item_id is None
    t = env.db.read("SELECT text_rev FROM takes WHERE id=?", (c.take_id,))[0]
    assert t["text_rev"] == 1
    seg = env.db.read("SELECT state, text_rev, circled_take_id FROM segments WHERE id=?", (s,))[0]
    assert (seg["state"], seg["text_rev"], seg["circled_take_id"]) == ("pending", 2, None)
    assert env.db.read("SELECT count(*) c FROM work_items WHERE kind='check'")[0]["c"] == 0


def test_duplicate_completion_one_take(env):
    s = env.segment()
    w = env.item(s, status="dispatched")
    first = env.complete(w)
    second = env.complete(w)
    assert first.outcome == "stored" and second.outcome == "duplicate" and not second.applied
    assert env.db.read("SELECT count(*) c FROM takes")[0]["c"] == 1
    assert env.db.read("SELECT count(*) c FROM work_items WHERE kind='check'")[0]["c"] == 1


def test_bad_take_rolls_back(env):
    s = env.segment()
    w = env.item(s, status="dispatched")
    with pytest.raises(ValueError):
        states.complete_generate(env.db, w, 1, {"spoken_text": "x"}, recipe(), None)
    bad = env.take_row(bytes=0)                     # violates a CHECK, after the item was updated
    with pytest.raises(Exception):
        states.complete_generate(env.db, w, 1, bad, recipe(), None)
    assert env.db.read("SELECT status FROM work_items WHERE id=?", (w,))[0]["status"] == "dispatched"
    assert env.db.read("SELECT count(*) c FROM takes")[0]["c"] == 0
    assert env.complete(w).outcome == "stored"


def test_completion_updates_measurements(env):
    s = env.segment("Hello there.")                 # 12 characters
    w = env.item(s, status="dispatched")
    env.complete(w, gen_s=1.2, duration_s=2.0, bytes=96000, vram_peak_mb=4000)
    assert states.get_perf(env.db, "fake", None, None, "sec_per_char")["ema"] == pytest.approx(0.1)
    assert states.get_perf(env.db, "fake", None, None, "rtf")["ema"] == pytest.approx(0.6)
    assert states.get_perf(env.db, "fake", None, None, "bytes_per_s")["ema"] == pytest.approx(48000)
    assert states.get_perf(env.db, "fake", None, None, "vram_peak_mb")["ema"] == 4000


# -- measurements ---------------------------------------------------------------------------

def test_perf_ema_and_median(env):
    db = env.db
    r = states.update_perf(db, "e", "m", "v", "rtf", 10.0, NOW)
    assert r["ema"] == 10.0 and r["median"] == 10.0 and r["samples"] == 1
    r = states.update_perf(db, "e", "m", "v", "rtf", 20.0, NOW)
    assert r["ema"] == pytest.approx(0.3 * 20 + 0.7 * 10) and r["median"] == 15.0 and r["samples"] == 2
    r = states.update_perf(db, "e", "m", "v", "rtf", 0.0, NOW)       # EMA falls at once for plain metrics
    assert r["ema"] == pytest.approx(0.7 * 13)
    assert r["median"] == 10.0
    assert states.get_perf(db, "e", "m", "v", "rtf")["samples"] == 3
    assert states.get_perf(db, "e", "m", "other", "rtf") is None


@pytest.mark.parametrize("metric", ["vram_peak_mb", "rss_load_peak_mb"])
def test_perf_rise_at_once_decay_slowly(env, metric):
    db = env.db
    states.update_perf(db, "e", "m", None, metric, 1000, NOW)
    assert states.update_perf(db, "e", "m", None, metric, 3000, NOW)["ema"] == 3000     # rises at once
    r = states.update_perf(db, "e", "m", None, metric, 1000, NOW)
    assert r["ema"] == pytest.approx(0.3 * 1000 + 0.7 * 3000)                            # decays through the EMA
    assert r["median"] == 1000.0


def test_perf_window_capped_at_64(env):
    for i in range(100):
        r = states.update_perf(env.db, "e", None, None, "load_s", float(i), NOW)
    assert len(r["window"]) == 64 and r["window"][0] == 36.0 and r["window"][-1] == 99.0
    assert r["median"] == 67.5 and r["samples"] == 100
    row = env.db.read("SELECT model_key, voice_id FROM perf_stats")[0]
    assert (row["model_key"], row["voice_id"]) == ("", "")


def test_perf_rejects_unusable_readings(env):
    for bad in (float("nan"), float("inf"), -1.0, None, True):
        assert states.update_perf(env.db, "e", None, None, "rtf", bad, NOW) is None
    assert env.db.read("SELECT count(*) c FROM perf_stats")[0]["c"] == 0
    with pytest.raises(ValueError):
        states.update_perf(env.db, "", None, None, "rtf", 1.0)
