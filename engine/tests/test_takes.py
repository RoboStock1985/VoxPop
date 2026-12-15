"""The take writer (SPEC §13.5.1, §13.4.4, §13.4.5, §12.5.2, §9.6.6)."""
from __future__ import annotations

import hashlib
import json

import numpy as np
import pytest
import soundfile as sf

from voxpop_engine import audio, faults, records, states, takes
from voxpop_engine.ids import new_id
from voxpop_engine.library import Library
from voxpop_engine.scheduler import WorkError

SHA = "b" * 64
NOW = "2026-12-09T10:00:00.000Z"
READY = {"ev": "ready", "host": "fake", "env": "control", "fake": True, "device": "cpu",
         "app_version": "0.1.3", "env_lock_sha256": None, "python": "3.12.3", "torch": None}


class Boom(BaseException):
    """What a SIGKILL looks like in process: nothing after it runs."""


def killer():
    def kill():
        raise Boom()
    return kill


class Env:
    def __init__(self, db, paths, library, **kw):
        self.db, self.paths, self.lib = db, paths, library
        self.pid, self.cid = records.ensure_booth(db)
        self.pos = 0
        self.writer = takes.TakeWriter(db, library, tmp_dir=paths.tmp_dir,
                                       crash=faults.CrashPoints(None), **kw)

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
                       (sid, rev, text, text, hashlib.sha256(text.encode()).hexdigest(),
                        "new" if rev == 1 else "booth_edit", NOW))
            states.recompute_segment_state_cx(cx, sid)
        return rev

    def item(self, sid, paid=0, dispatched=True):
        wid = new_id("w")
        with self.db.write() as cx:
            rev = cx.execute("SELECT text_rev FROM segments WHERE id=?", (sid,)).fetchone()[0]
            cx.execute(
                "INSERT INTO work_items (id, kind, lane, status, origin, reason, seq, project_id, chapter_id,"
                " segment_id, text_rev, attempt, seed, engine_key, host_key, model_key, paid, dispatch_n,"
                " params_json, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (wid, "generate", "gpu", "queued", "booth", "booth", states.next_seq(cx), self.pid, self.cid,
                 sid, rev, 1, 7, "fake", "fake", "fake-tts", paid, 0, '{"speed":1.0}', NOW, NOW))
            if dispatched:
                cx.execute("UPDATE work_items SET status='dispatched', dispatch_n=1, started_at=? WHERE id=?",
                           (NOW, wid))
            states.recompute_segment_state_cx(cx, sid)
        return wid

    def wav(self, samples, rate=24000):
        path = self.paths.tmp_dir / f"{new_id('w')}-1.wav"
        sf.write(str(path), np.asarray(samples, dtype=np.float32), rate, format="WAV", subtype="FLOAT")
        return path

    def tone(self, amp=0.5, seconds=1.0, rate=24000):
        t = np.arange(int(seconds * rate)) / rate
        return amp * np.sin(2 * np.pi * 220 * t)

    def event(self, path, frames=None, **over):
        info = sf.info(str(path))
        e = {"out_wav": str(path), "sample_rate": info.samplerate, "channels": 1,
             "frames": info.frames if frames is None else frames, "duration": info.duration,
             "gen_s": 0.5, "rtf": 0.5, "vram_peak_mb": 100.4, "rss_mb": 512.2, "model_rev": "a" * 40,
             "device": "fake", "precision": "fake", "params_resolved": {"speed": 1.0, "temp": 0.8},
             "notes": []}
        e.update(over)
        return e

    def write(self, wid, event, n=1, **kw):
        return self.writer.write(wid, n, event, READY, **kw)

    def count(self, table):
        return self.db.read(f"SELECT count(*) c FROM {table}")[0]["c"]

    def nothing_stored(self):
        assert self.count("takes") == 0 and self.count("file_intents") == 0
        assert not [p for p in (self.paths.work_dir / "takes").rglob("*") if p.is_file()]


@pytest.fixture
def env(db, paths, library):
    return Env(db, paths, library)


def test_stores_a_24_bit_flac_whose_row_matches(env):
    sid = env.segment()
    wid = env.item(sid)
    wav = env.wav(env.tone())
    out = env.write(wid, env.event(wav), sent_text="Hello there.", voice_ref_sha256=SHA)
    assert out.outcome == "stored" and out.check_item_id and out.mirror_item_id is None
    t = env.db.read("SELECT * FROM takes")[0]
    path = env.lib.resolve(t["path"])
    assert t["id"] == out.take_id and t["path"] == out.path and path.is_file()
    info = sf.info(str(path))
    assert (info.format, info.subtype, info.samplerate, info.channels) == ("FLAC", "PCM_24", 24000, 1)
    assert info.frames == t["frames"] == 24000
    assert t["bytes"] == path.stat().st_size
    assert t["audio_sha256"] == hashlib.sha256(path.read_bytes()).hexdigest()
    assert t["duration_s"] == pytest.approx(1.0) and t["bit_depth"] == 24 and t["sample_rate"] == 24000
    assert t["source"] == "render" and t["seed"] == 7 and t["work_item_id"] == wid
    assert t["req_id"] == f"{wid}:1" and t["attempt"] == 1 and t["text_rev"] == 1
    assert t["spoken_text"] == "Hello there." and t["engine_text"] is None
    assert t["passes_json"] == "[]" and t["generative"] == 0 and t["paid"] == 0
    assert (t["gen_s"], t["rtf"], t["vram_peak_mb"], t["rss_mb"]) == (0.5, 0.5, 100, 512)
    qc = json.loads(t["qc_json"])
    assert qc["encode_gain_db"] == 0 and qc["fault"] is None and "silence_frac" in qc and "dc_offset" in qc
    # no partial file anywhere, the host's output removed, the intent gone, the item done
    assert not wav.exists()
    assert not [p for p in env.paths.work_dir.rglob("*.part")]
    assert env.count("file_intents") == 0
    assert env.db.read("SELECT status FROM work_items WHERE id=?", (wid,))[0]["status"] == "done"
    # the NQ check is queued and the segment is checking
    chk = env.db.read("SELECT kind, take_id FROM work_items WHERE id=?", (out.check_item_id,))[0]
    assert (chk["kind"], chk["take_id"]) == ("check", t["id"])
    assert env.db.read("SELECT state FROM segments WHERE id=?", (sid,))[0]["state"] == "checking"


def test_peaks_blob_is_two_signed_bytes_per_bin(env):
    wid = env.item(env.segment())
    env.write(wid, env.event(env.wav(env.tone(0.5))))
    blob = env.db.read("SELECT peaks FROM takes")[0]["peaks"]
    arr = np.frombuffer(blob, dtype=np.int8)
    assert len(arr) == 1200
    assert 63 <= arr[1::2].max() <= 64 and -64 <= arr[0::2].min() <= -63   # round(0.5 * 127)
    assert (arr[0::2] <= arr[1::2]).all()


def test_peaks_short_audio_and_clamp():
    b = np.frombuffer(takes.peaks_blob(np.array([[0.0], [1.0], [-1.0]], dtype=np.float32)), dtype=np.int8)
    assert list(b) == [0, 0, 127, 127, -127, -127]


def test_recipe_is_what_ran(env):
    wid = env.item(env.segment())
    env.write(wid, env.event(env.wav(env.tone())), voice_ref_sha256=SHA,
              runtime={"driver": "570.1", "gpu": "RTX 5090"})
    r = json.loads(env.db.read("SELECT recipe_json FROM recipes")[0]["recipe_json"])
    assert r["fake"] is True and r["device"] == "cpu" and r["precision"] == "fake"
    assert r["model_key"] == "fake-tts" and r["model_rev"] == "a" * 40 and r["sample_rate"] == 24000
    assert r["params"] == {"speed": 1.0, "temp": 0.8} and r["env_key"] == "control"
    assert r["host_version"] == "0.1.3+fake.1" and r["voice_ref_sha256"] == SHA
    assert r["runtime"]["driver"] == "570.1" and r["runtime"]["python"] == "3.12.3"
    t = env.db.read("SELECT recipe_id FROM takes")[0]
    assert t["recipe_id"] == records.recipe_id(r)
    # a second take with the same settings shares the recipe
    wid2 = env.item(env.segment("Another."))
    env.write(wid2, env.event(env.wav(env.tone())), voice_ref_sha256=SHA,
              runtime={"driver": "570.1", "gpu": "RTX 5090"})
    assert env.count("recipes") == 1 and env.count("takes") == 2


def test_engine_text_and_fault_and_notes_recorded(env):
    wid = env.item(env.segment("Hello there."))
    env.write(wid, env.event(env.wav(env.tone()), notes=["capped"]), sent_text="Hello, there.",
              fault={"name": "truncate"})
    t = env.db.read("SELECT engine_text, qc_json FROM takes")[0]
    assert t["engine_text"] == "Hello, there."
    qc = json.loads(t["qc_json"])
    assert qc["fault"] == {"name": "truncate"} and qc["notes"] == ["capped"]


def test_overshoot_gets_a_recorded_gain_never_a_clip(env):
    wid = env.item(env.segment())
    env.write(wid, env.event(env.wav(env.tone(amp=1.6))))
    t = env.db.read("SELECT * FROM takes")[0]
    assert t["peak_dbfs"] == pytest.approx(-0.1, abs=0.05)
    data, _ = audio.read_audio(env.lib.resolve(t["path"]))
    assert np.abs(data).max() <= 1.0
    passes = json.loads(t["passes_json"])
    assert len(passes) == 1 and passes[0]["pass"] == "encode_gain" and passes[0]["generative"] is False
    assert passes[0]["params"]["gain_db"] == pytest.approx(-4.1 + 0.0, abs=0.1) and t["generative"] == 0
    assert json.loads(t["qc_json"])["encode_gain_db"] == passes[0]["params"]["gain_db"]


@pytest.mark.parametrize("kind", ["nan", "inf", "empty", "garbage", "missing"])
def test_bad_audio_stores_nothing(env, kind):
    sid = env.segment()
    wid = env.item(sid)
    if kind == "nan":
        x = env.tone(); x[10] = np.nan
        path = env.wav(x)
    elif kind == "inf":
        x = env.tone(); x[10] = np.inf
        path = env.wav(x)
    elif kind == "empty":
        path = env.wav(np.zeros(0))
    elif kind == "garbage":
        path = env.paths.tmp_dir / "junk.wav"
        path.write_bytes(b"not audio")
    else:
        path = env.paths.tmp_dir / "gone.wav"
    ev = {"out_wav": str(path), "sample_rate": 24000, "model_rev": "a" * 40, "device": "fake",
          "precision": "fake"}
    with pytest.raises(WorkError) as e:
        env.write(wid, ev)
    assert e.value.code == "bad_audio"
    env.nothing_stored()
    assert env.db.read("SELECT status FROM work_items WHERE id=?", (wid,))[0]["status"] == "dispatched"
    assert env.count("recipes") == 0


@pytest.mark.parametrize("field,value", [("model_key", "other"), ("model_rev", "c" * 40),
                                          ("device", "cuda"), ("precision", "bf16"),
                                          ("sample_rate", 44100)])
def test_mismatched_result_fails_with_provenance_mismatch(env, field, value):
    wid = env.item(env.segment())
    expected = {"model_key": "fake-tts", "model_rev": "a" * 40, "device": "cpu", "precision": "fake",
                "sample_rate": 24000}
    expected[field] = value
    with pytest.raises(WorkError) as e:
        env.write(wid, env.event(env.wav(env.tone())), expected=expected)
    assert e.value.code == "provenance_mismatch" and field in e.value.message
    env.nothing_stored()
    assert env.count("recipes") == 0


def test_result_rate_disagreeing_with_file_is_a_mismatch(env):
    wid = env.item(env.segment())
    with pytest.raises(WorkError) as e:
        env.write(wid, env.event(env.wav(env.tone()), sample_rate=48000))
    assert e.value.code == "provenance_mismatch"
    env.nothing_stored()


def test_matching_expectations_pass(env):
    wid = env.item(env.segment())
    out = env.write(wid, env.event(env.wav(env.tone())),
                    expected={"model_key": "fake-tts", "model_rev": "a" * 40, "device": "cpu",
                              "precision": "fake", "sample_rate": 24000})
    assert out.stored


def test_result_for_a_missing_file_name(env):
    wid = env.item(env.segment())
    with pytest.raises(WorkError) as e:
        env.write(wid, {"sample_rate": 24000})
    assert e.value.code == "bad_audio"


def test_file_outside_tmp_is_refused(env, vp_root):
    wid = env.item(env.segment())
    other = vp_root / "elsewhere.wav"
    sf.write(str(other), env.tone().astype(np.float32), 24000, format="WAV", subtype="FLOAT")
    with pytest.raises(WorkError) as e:
        env.write(wid, env.event(other))
    assert e.value.code == "bad_audio" and other.exists()


@pytest.mark.parametrize("how", ["not_dispatched", "wrong_n", "cancelled"])
def test_late_result_deletes_host_output_and_stores_nothing(env, how):
    wid = env.item(env.segment(), dispatched=(how != "not_dispatched"))
    n = 1
    if how == "wrong_n":
        n = 2
    if how == "cancelled":
        with env.db.write() as cx:
            cx.execute("UPDATE work_items SET status='cancelled', finished_at=? WHERE id=?", (NOW, wid))
    wav = env.wav(env.tone())
    out = env.write(wid, env.event(wav), n=n)
    assert out.outcome == "late" and not out.stored
    assert not wav.exists()
    env.nothing_stored()


def test_unknown_item_is_late(env):
    wav = env.wav(env.tone())
    assert env.write("w_" + "0" * 16, env.event(wav)).outcome == "late"
    assert not wav.exists()


def test_item_changed_after_the_first_check_is_late_and_cleans_up(env, monkeypatch):
    wid = env.item(env.segment())
    wav = env.wav(env.tone())
    real = env.writer._intent

    def intent_then_cancel(*a, **k):
        real(*a, **k)
        with env.db.write() as cx:
            cx.execute("UPDATE work_items SET status='cancelled', finished_at=? WHERE id=?", (NOW, wid))
    monkeypatch.setattr(env.writer, "_intent", intent_then_cancel)
    out = env.write(wid, env.event(wav))
    assert out.outcome == "late" and not wav.exists()
    env.nothing_stored()


def test_stale_text_revision_keeps_the_take_and_leaves_the_segment(env):
    sid = env.segment("Old text.")
    wid = env.item(sid)
    env.revise(sid, "New text.")
    before = env.db.read("SELECT state FROM segments WHERE id=?", (sid,))[0]["state"]
    out = env.write(wid, env.event(env.wav(env.tone())))
    assert out.outcome == "stale" and out.stored and out.check_item_id is None
    t = env.db.read("SELECT text_rev, spoken_text FROM takes")[0]
    assert (t["text_rev"], t["spoken_text"]) == (1, "Old text.")
    assert env.db.read("SELECT state, circled_take_id FROM segments WHERE id=?", (sid,))[0]["state"] == before
    assert env.lib.resolve(out.path).is_file()


def test_paid_take_queues_its_mirror(env):
    wid = env.item(env.segment(), paid=1)
    out = env.write(wid, env.event(env.wav(env.tone())))
    assert out.mirror_item_id
    t = env.db.read("SELECT paid, mirror_state FROM takes")[0]
    assert (t["paid"], t["mirror_state"]) == (1, "pending")


def test_perf_stats_updated(env):
    wid = env.item(env.segment("Hello there."))
    env.write(wid, env.event(env.wav(env.tone()), gen_s=1.2, vram_peak_mb=4000))
    assert states.get_perf(env.db, "fake", "fake-tts", None, "vram_peak_mb")["ema"] == 4000
    assert states.get_perf(env.db, "fake", "fake-tts", None, "bytes_per_s")["ema"] > 0
    assert states.get_perf(env.db, "fake", "fake-tts", None, "sec_per_char")["ema"] == pytest.approx(0.1)


# -- crash points (§9.6.6) ----------------------------------------------------------------

def crash_env(db, paths, library, point):
    e = Env(db, paths, library)
    e.writer.crash = faults.CrashPoints(point, kill=killer())
    return e


@pytest.mark.parametrize("point", ["take.part_written", "take.file_placed", "take.in_transaction",
                                    "take.committed"])
def test_crash_points_leave_one_resolvable_state(db, paths, library, point):
    env = crash_env(db, paths, library, point)
    wid = env.item(env.segment())
    with pytest.raises(Boom):
        env.write(wid, env.event(env.wav(env.tone())))
    files = [p for p in (paths.work_dir / "takes").rglob("*") if p.is_file()]
    parts = [p for p in files if p.name.endswith(".part")]
    flacs = [p for p in files if p.suffix == ".flac"]
    row = env.count("takes")
    intents = env.count("file_intents")
    status = db.read("SELECT status FROM work_items WHERE id=?", (wid,))[0]["status"]
    if point == "take.part_written":          # a .part with no intent: maintenance sweeps it
        assert (len(parts), len(flacs), row, intents, status) == (1, 0, 0, 0, "dispatched")
    elif point == "take.file_placed":         # a complete file and its intent, no row
        assert (len(parts), len(flacs), row, intents, status) == (0, 1, 0, 1, "dispatched")
    elif point == "take.in_transaction":      # rolled back at restart: the same as file_placed
        db.close()
        from voxpop_engine.db import Database
        db2 = Database(paths.db_path)
        try:
            assert db2.read("SELECT count(*) c FROM takes")[0]["c"] == 0
            assert db2.read("SELECT count(*) c FROM file_intents")[0]["c"] == 1
            assert db2.read("SELECT status FROM work_items WHERE id=?", (wid,))[0]["status"] == "dispatched"
        finally:
            db2.close()
        assert (len(parts), len(flacs)) == (0, 1)
    else:                                     # committed: row, file, no intent, item done
        assert (len(parts), len(flacs), row, intents, status) == (0, 1, 1, 0, "done")
        t = db.read("SELECT path, audio_sha256 FROM takes")[0]
        assert hashlib.sha256(library.resolve(t["path"]).read_bytes()).hexdigest() == t["audio_sha256"]


def test_committed_row_always_has_its_file(env):
    """The row is committed only after the file is in place (file first, row second)."""
    wid = env.item(env.segment())
    seen = {}
    real = states.complete_generate

    def spy(db, item_id, n, take, recipe, result=None, **kw):
        seen["exists"] = env.lib.resolve(take["path"]).is_file()
        seen["part"] = [p for p in env.paths.work_dir.rglob("*.part")]
        seen["intent"] = env.count("file_intents")
        return real(db, item_id, n, take, recipe, result, **kw)
    import voxpop_engine.takes as tk
    tk.states.complete_generate = spy
    try:
        env.write(wid, env.event(env.wav(env.tone())))
    finally:
        tk.states.complete_generate = real
    assert seen == {"exists": True, "part": [], "intent": 1}


def test_transaction_failure_removes_file_and_intent(env, monkeypatch):
    wid = env.item(env.segment())

    def boom(*a, **k):
        raise RuntimeError("db exploded")
    monkeypatch.setattr(takes.states, "complete_generate", boom)
    with pytest.raises(WorkError) as e:
        env.write(wid, env.event(env.wav(env.tone())))
    assert e.value.code == "internal_error"
    env.nothing_stored()
    assert env.db.read("SELECT status FROM work_items WHERE id=?", (wid,))[0]["status"] == "dispatched"


def test_io_error_fails_with_write_failed(env, monkeypatch):
    wid = env.item(env.segment())

    def nope(*a, **k):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(takes.audio, "encode_take", nope)
    with pytest.raises(WorkError) as e:
        env.write(wid, env.event(env.wav(env.tone())))
    assert e.value.code == "write_failed"
    env.nothing_stored()


def test_disk_floor_holds_writing_then_proceeds(db, paths, library):
    class Disk:
        def __init__(self):
            self.calls = 0

        def status(self, max_age=10):
            self.calls += 1
            return type("S", (), {"writes_wait": self.calls < 3})()
    disk, naps = Disk(), []
    env = Env(db, paths, library, disk=disk, sleep=naps.append)
    wid = env.item(env.segment())
    assert env.write(wid, env.event(env.wav(env.tone()))).stored
    assert len(naps) == 2


def test_disk_floor_that_never_clears_fails_the_item(db, paths, library):
    class Disk:
        def status(self, max_age=10):
            return type("S", (), {"writes_wait": True})()
    env = Env(db, paths, library, disk=Disk(), disk_wait_s=0.0, sleep=lambda s: None)
    wid = env.item(env.segment())
    with pytest.raises(WorkError) as e:
        env.write(wid, env.event(env.wav(env.tone())))
    assert e.value.code == "write_failed"
    env.nothing_stored()


def test_publish_after_commit(db, paths, library):
    got = []
    env = Env(db, paths, library, publish=got.append)
    wid = env.item(env.segment())
    out = env.write(wid, env.event(env.wav(env.tone())))
    assert got and got[0]["take_id"] == out.take_id


def test_apply_adapter_returns_result_json(env):
    import asyncio
    wid = env.item(env.segment())
    wav = env.wav(env.tone())
    item = dict(env.db.read("SELECT * FROM work_items WHERE id=?", (wid,))[0])
    result = type("R", (), {"outcome": type("O", (), {"event": env.event(wav)})()})()
    out = asyncio.run(env.writer.apply(item, result, context=lambda i, r: {"ready": READY}))
    assert out["outcome"] == "stored" and out["take_id"].startswith("t_")
