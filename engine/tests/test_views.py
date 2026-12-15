"""SPEC §6.16's views: every documented field, null when empty, §1.3/§1.4.2's formats."""
from __future__ import annotations

import json
import math
import re

import pytest

from voxpop_engine import records, views
from voxpop_engine.db import Database
from voxpop_engine.ids import new_id

from test_states import Env, NOW, recipe

INSTANT = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z")


@pytest.fixture()
def env(tmp_path):
    with Database(tmp_path / "t.db") as d:
        yield Env(d)


def walk(v, path="$"):
    """Every value in a view: no NaN, instants well formed, no stored paths."""
    if isinstance(v, dict):
        for k, x in v.items():
            if k.endswith("_at") and x is not None:
                assert INSTANT.fullmatch(x) and len(x) == 24, (path, k, x)
            assert k not in ("path", "mirror_path", "words_path", "out_wav"), (path, k)
            walk(x, f"{path}.{k}")
    elif isinstance(v, list):
        for i, x in enumerate(v):
            walk(x, f"{path}[{i}]")
    elif isinstance(v, float):
        assert math.isfinite(v)


def check(view, fields):
    assert tuple(view) == tuple(fields) or set(view) == set(fields), set(view) ^ set(fields)
    walk(view)
    json.loads(views.json_text(view))


def make_take(env, **over):
    sid = env.segment("Hello there.")
    wid = env.item(sid, status="dispatched")
    c = env.complete(wid, **over)
    return sid, wid, c.take_id


def test_segment_view_every_field(env):
    sid = env.segment("Hello there.")
    row = env.db.read("SELECT * FROM segments WHERE id = ?", (sid,))[0]
    v = views.segment_view(env.db, row)
    check(v, views.SEGMENT_VIEW_FIELDS)
    assert v["space"] == "booth" and v["text"] == "Hello there." and v["text_rev"] == 1
    assert v["take_count"] == 0 and v["attempts"] == 0 and v["nq_verdict"] == "not_run"
    for k in ("engine_key", "model_key", "voice", "circled_take_id", "last_error"):
        assert v[k] is None


def test_segment_view_with_takes_and_error(env):
    sid, wid, tid = make_take(env)
    env.nq(tid, "pass")
    env.circle(sid, tid)
    v = views.segment_view(env.db, env.db.read("SELECT * FROM segments WHERE id = ?", (sid,))[0])
    check(v, views.SEGMENT_VIEW_FIELDS)
    assert v["circled_take_id"] == tid and v["take_count"] == 1 and v["attempts"] == 1
    assert v["nq_verdict"] == "pass" and v["engine_key"] == "fake" and v["voice"] == {"preset": "default"}
    sid2 = env.segment("Another.")
    env.item(sid2, status="failed")
    v2 = views.segment_view(env.db, env.db.read("SELECT * FROM segments WHERE id = ?", (sid2,))[0])
    assert v2["last_error"] == {"code": "x", "message": "x"}


def test_take_view_every_field(env):
    sid, wid, tid = make_take(env)
    row = env.db.read("SELECT * FROM takes WHERE id = ?", (tid,))[0]
    v = views.take_view(env.db, row)
    check(v, views.TAKE_VIEW_FIELDS)
    assert v["work_item_id"] == wid and v["source"] == "render" and v["audio_format"] == "flac"
    assert v["engine_key"] == "fake" and v["env_key"] == "fake" and v["host_version"] == "0.1+fake.1"
    assert v["device"] == "cpu" and v["precision"] == "fp32" and v["fake"] is True and v["mock"] is False
    assert v["circled"] is False and v["stale"] is False and v["audio_state"] == "present"
    assert v["nq"] == {"verdict": "not_run", "score": None, "check_state": "queued", "check_id": None,
                       "judge_id": None, "reason": None}
    assert set(v["qc"]) == {"gain_db", "clipped_samples", "peak_dbfs"}
    assert set(v["telemetry"]) == {"gen_s", "rtf", "vram_peak_mb", "rss_mb"}
    assert v["telemetry"]["gen_s"] == 0.5 and v["audio_bytes"] == 48000 and v["sample_rate"] == 24000
    assert isinstance(v["passes"], list) and isinstance(v["params"], dict)
    assert v["voice"] is None or isinstance(v["voice"], dict)


def test_take_view_circled_stale_nq_and_missing(env):
    sid, wid, tid = make_take(env)
    env.nq(tid, "listen")
    env.circle(sid, tid)
    env.revise(sid, "Changed text.")
    with env.db.write() as cx:
        cx.execute("UPDATE takes SET file_state = 'missing' WHERE id = ?", (tid,))
    v = views.take_view(env.db, env.db.read("SELECT * FROM takes WHERE id = ?", (tid,))[0])
    check(v, views.TAKE_VIEW_FIELDS)
    assert v["circled"] and v["stale"] and v["audio_state"] == "missing"
    assert v["nq"]["verdict"] == "listen" and v["nq"]["check_id"] and v["nq"]["judge_id"]


def test_work_item_view_every_field(env):
    sid = env.segment()
    wid = env.item(sid)
    row = env.db.read("SELECT * FROM work_items WHERE id = ?", (wid,))[0]
    v = views.work_item_view(row)
    check(v, views.WORK_ITEM_VIEW_FIELDS)
    assert v["state"] == "queued" and v["priority"] in ("normal", "background", "interactive")
    assert v["wait"] is None and v["error"] is None and v["progress"] is None and v["eta_s"] is None
    assert v["started_at"] is None and v["finished_at"] is None
    w = views.work_item_view({**dict(row), "status": "waiting", "wait_reason": "host_switch"},
                             progress=1.7, eta_s=float("nan"))
    assert w["wait"]["reason"] == "host_switch" and w["wait"]["holder"] is None
    assert w["progress"] == 1.0 and w["eta_s"] is None
    f = views.work_item_view({**dict(row), "status": "failed", "error_code": "oom",
                              "error_message": "boom", "infra_attempts": 5})
    assert f["error"] == {"code": "oom", "message": "boom"} and f["infra_attempts"] == 2


def test_priority_names():
    base = {"id": "w_x"}
    assert views.priority_name({**base, "priority_class": "recovery"}) == "interactive"
    assert views.priority_name({**base, "priority_class": "production"}) == "normal"
    assert views.priority_name({**base, "priority_class": "background"}) == "background"


def test_check_state_of_a_take(env):
    sid, wid, tid = make_take(env)
    with env.db.write() as cx:
        from voxpop_engine import states
        cx.execute(
            "INSERT INTO work_items (id, kind, lane, status, origin, reason, seq, project_id, chapter_id,"
            " segment_id, take_id, dispatch_n, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (new_id("w"), "check", "cpu", "dispatched", "booth", "nq", states.next_seq(cx), env.pid,
             env.cid, sid, tid, 1, NOW, NOW))
    v = views.take_view(env.db, env.db.read("SELECT * FROM takes WHERE id = ?", (tid,))[0])
    assert v["nq"]["check_state"] == "running"


def test_work_summary_and_lanes(env):
    s1, s2 = env.segment(), env.segment()
    env.item(s1)
    run = env.item(s2, status="dispatched")
    q = env.item(env.segment(), status="quarantined")
    v = views.work_summary(env.db, gpu_lane={"state": "paused", "pause_reason": "owner",
                                             "message": None, "since": 1_765_000_000.0})
    check(v, views.WORK_SUMMARY_FIELDS)
    assert v["paused"] is True and v["paused_reason"] == "owner"
    assert v["counts"] == {"queued": 1, "running": 1, "waiting": 0, "attention": 1}
    assert [x["lane"] for x in v["lanes"]] == ["gpu", "cloud", "cpu", "io"]
    for lane in v["lanes"]:
        check(lane, views.LANE_VIEW_FIELDS)
    cpu = next(x for x in v["lanes"] if x["lane"] == "cpu")
    assert cpu["state"] == "running" and cpu["active_item_ids"] == [run] and cpu["queued"] == 1
    gpu = v["lanes"][0]
    assert gpu["state"] == "paused" and gpu["reason"] == "owner" and INSTANT.fullmatch(gpu["since"])
    assert q  # the quarantined item is counted under attention
    assert views.work_summary(env.db)["paused"] is False


def test_gpu_status_view_every_field():
    status = {
        "lane": {"state": "waiting_card", "pause_reason": None, "message": "Waiting",
                 "since": "2026-12-08T18:15:00.000Z", "retry_at": None, "canary_pending": False},
        "lease": {"held": True, "ours": False,
                  "holder": {"app": "chapterstream", "pid": 99, "host": "chatterbox",
                             "purpose": "tts", "since": "2026-12-08T18:00:00.000Z"},
                  "other_waiters": [{"app": "otherapp", "since": "2026-12-08T18:10:00.000Z"}],
                  "waiting": None},
        "guard": {"verdict": "shared", "checked_at": "2026-12-08T18:15:00.000Z",
                  "apps": [{"app": "cs", "label": "CS", "evidence": [], "remembered": True, "hint": None}]},
        "device": {"total_mb": 32607, "used_mb": 14540, "free_mb": 18067, "at": "2026-12-08T18:15:00.000Z"},
        "hosts": [{"host": "chatterbox", "pid": 4321, "state": "idle", "cuda_context": True,
                   "models": [{"model_key": "chatterbox-en", "vram_mb": 3400,
                               "last_used_at": "2026-12-08T18:14:40.000Z"}],
                   "vram_mb": 4000, "rss_mb": 5200, "loaded_at": "2026-12-08T18:02:00.000Z",
                   "idle_unload_at": None, "earlier_run": False}],
        "in_flight": {"host": "chatterbox", "command": "tts.generate", "req_id": "w_abc:1",
                      "since": "x", "timeout_at": "y"},
        "tier": {"mode": "tier1", "pairs": []},
        "incidents": {"open": ["i_1"], "last_24h": 1, "quarantined_items": 0}}
    v = views.gpu_status_view(status, device_name="RTX 5090",
                              hosts_info={"chatterbox": {"env_key": "chatterbox", "fake": True, "bound_s": 12}},
                              nq={"placement": "cpu", "host_state": "ready", "judge_id": "j_1"},
                              last_incident_id="i_1")
    check(v, views.GPU_STATUS_FIELDS)
    assert v["device"] == {"name": "RTX 5090", "total_mb": 32607, "used_mb": 14540, "free_mb": 18067,
                           "sampled_at": "2026-12-08T18:15:00.000Z"}
    assert v["lease"]["state"] == "other" and v["lease"]["holder"]["host_key"] == "chatterbox"
    assert v["lease"]["waiters"] == [{"app": "otherapp", "since": "2026-12-08T18:10:00.000Z"}]
    assert v["hosts"][0]["fake"] is True and v["hosts"][0]["bound_s"] == 12.0
    assert v["hosts"][0]["models"][0]["loaded_at"] == "2026-12-08T18:02:00.000Z"
    assert v["guard"]["state"] == "shared" and v["guard"]["apps"][0]["decision"] == "proceed_unproven"
    assert v["incidents"] == {"open": 1, "last_id": "i_1"} and v["tier"] == "tier1"
    assert v["lane"]["active_item_ids"] == ["w_abc"]


def test_gpu_status_view_empty_is_all_null():
    v = views.gpu_status_view({})
    check(v, views.GPU_STATUS_FIELDS)
    assert v["device"] is None and v["hosts"] == [] and v["lease"]["state"] == "free"
    assert v["lease"]["holder"] is None and v["guard"]["state"] is None
    assert v["nq"] == {"placement": None, "host_state": None, "judge_id": None}
    assert v["incidents"] == {"open": 0, "last_id": None}


def test_incident_view_and_folder_win(env):
    iid = new_id("i")
    with env.db.write() as cx:
        cx.execute("INSERT INTO incidents (id, kind, state, summary, opened_at, kernel_log)"
                   " VALUES (?,?,?,?,?,?)", (iid, "host_crash", "open", "It broke", NOW, "unavailable"))
    row = env.db.read("SELECT * FROM incidents WHERE id = ?", (iid,))[0]
    v = views.incident_view(row, folder="/home/u/.local/share/voxpop/incidents/x")
    check(v, views.INCIDENT_VIEW_FIELDS)
    assert v["folder_win"] == "\\\\wsl.localhost\\Ubuntu\\home\\u\\.local\\share\\voxpop\\incidents\\x"
    assert v["closed_at"] is None and v["memory_pressure"] is False and v["work_item_ids"] == []
    assert views.incident_view(row)["folder_win"] is None
    assert views.folder_win("/mnt/c/repos/x") == "C:\\repos\\x"


def test_alert_and_drain_views():
    a = views.alert_view({"key": "k", "level": "warn", "title": "T", "text": "t",
                          "at": "2026-12-08T18:15:00+01:00"})
    check(a, views.ALERT_VIEW_FIELDS)
    assert a["at"] == "2026-12-08T17:15:00.000Z" and a["ref"] is None
    check(views.drain_view(), views.DRAIN_FIELDS)
    assert views.drain_view(2, 30)["bound_s"] == 30.0


def test_instant_and_number_rules():
    assert views.instant(0) == "1970-01-01T00:00:00.000Z"
    assert views.instant(None) is None
    with pytest.raises(ValueError):
        views.instant("2026-12-08T18:15:00")
    assert views.num(float("inf")) is None and views.num(True) is None and views.num(3) == 3
    with pytest.raises(ValueError):
        views.json_text({"x": float("nan")})
    assert views.collection("takes", [1, 2], total=9) == {"takes": [1, 2], "next_cursor": None, "total": 9}


def test_error_message_is_redacted():
    from voxpop_engine import redact
    redact.register_secret("s3cr3t-token-value")
    try:
        v = views.work_item_view({"id": "w_x", "kind": "generate", "lane": "gpu", "status": "failed",
                                  "priority_class": "production", "error_code": "e",
                                  "error_message": "bad s3cr3t-token-value here"})
    finally:
        redact.unregister_secret("s3cr3t-token-value")
    assert "s3cr3t" not in v["error"]["message"]
