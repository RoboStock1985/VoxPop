"""SPEC §18.8: every row of §18.8.3 composes with its priority; the vectors; the fixtures file."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from voxpop_engine import chip
from voxpop_engine.chip import ChipInputs, Work, compose

REPO = Path(__file__).resolve().parents[2]
VECTORS = Path(__file__).parent / "fixtures" / "format_vectors.json"
FIXTURES = REPO / "ui" / "src" / "gallery" / "chip-fixtures.json"

FIELDS = {"state", "reason", "tone", "text", "detail", "gpu_text", "progress", "eta_s",
          "since_at", "actions"}
STATES = {"idle", "working", "waiting", "paused", "recovering", "blocked", "stopping"}

# One input per row, in §18.8.3 order, with the expected (state, reason, tone, text, actions).
ROWS = [
    (1, dict(stopping=True, gpu_section_in_flight=True),
     ("stopping", None, "busy", "Finishing the current line…", [])),
    (1, dict(stopping=True), ("stopping", None, "busy", "Shutting down…", [])),
    (2, dict(wedged=True),
     ("blocked", "gpu_wedged", "alert", "GPU needs a WSL restart", ["restart_help", "open_incident"])),
    (3, dict(hung={"engine": "Chatterbox", "for_s": 400, "expected_s": 90}),
     ("blocked", "host_hung", "alert", "Chatterbox isn't responding", ["keep_waiting", "stop_hung"])),
    (4, dict(incident={"engine": "Chatterbox", "phase": "running a test line"}),
     ("recovering", "incident", "alert", "Recovering from a GPU error", ["open_incident"])),
    (5, dict(breaker={"n": 3, "window": "10 min"}),
     ("paused", "breaker", "alert", "GPU work paused after 3 errors", ["resume", "open_incident"])),
    (6, dict(checker_down={"unchecked": 1, "reason": "x"}),
     ("blocked", "checker_down", "alert", "Checker stopped · 1 take unchecked", [])),
    (7, dict(sleep=True), ("paused", "sleep", "waiting", "Paused for sleep", [])),
    (8, dict(after_sleep=True),
     ("recovering", "after_sleep", "busy", "Checking the GPU after sleep", [])),
    (9, dict(quiet_room=True),
     ("paused", "quiet_room", "waiting", "Quiet room · GPU work paused", [])),
    (10, dict(paused_user=True, lines_waiting=2),
     ("paused", "user", "waiting", "Paused · 2 lines waiting", ["resume"])),
    (10, dict(paused_user=True), ("paused", "user", "waiting", "Paused", ["resume"])),
    (11, dict(paused_restart=True, lines_waiting=1),
     ("paused", "restart", "waiting", "Paused after a restart · 1 line waiting", ["resume"])),
    (12, dict(lease={"app": "Other", "purpose": "generating audio", "held_s": 120}),
     ("waiting", "lease", "waiting", "Waiting for the GPU: Other is using it", ["cancel_wait"])),
    (13, dict(foreign={"app": "Other", "vram_mb": 14540}),
     ("waiting", "foreign_app", "waiting", "Waiting for the GPU: Other has 14.2 GB loaded",
      ["proceed_unproven", "cancel_wait"])),
    (14, dict(memory={"kind": "gpu", "short_mb": 2048, "engine": "E", "need_mb": 1, "headroom_mb": 1,
                      "free_mb": 1}),
     ("waiting", "memory", "waiting", "Waiting for GPU memory · 2.0 GB short", ["cancel_wait"])),
    (14, dict(memory={"kind": "ram", "short_mb": 2048, "engine": "E", "need_mb": 1, "headroom_mb": 1,
                      "free_mb": 1}),
     ("waiting", "memory", "waiting", "Waiting for memory · 2.0 GB short", ["cancel_wait"])),
    (15, dict(loading={"engine": "Chatterbox", "about_s": 90}),
     ("working", "loading", "busy", "Loading Chatterbox · about 2 min", ["pause"])),
    (15, dict(loading={"engine": "Chatterbox"}),
     ("working", "loading", "busy", "Loading Chatterbox", ["pause"])),
    (16, dict(unloading={"engine": "Chatterbox"}),
     ("working", "unloading", "busy", "Unloading Chatterbox", [])),
    (17, dict(rendering=Work(count=1)),
     ("working", "rendering", "busy", "Performing 1 line", ["pause"])),
    (17, dict(rendering=Work(count=3)),
     ("working", "rendering", "busy", "Performing 3 lines", ["pause"])),
    (17, dict(rendering=Work(run={"k": 9, "done": 312, "total": 1840}, eta_s=7200)),
     ("working", "rendering", "busy", "Performing ch 9 · 312/1,840 · about 2 h left",
      ["pause", "cancel_run"])),
    (17, dict(rendering=Work(run={"k": 9, "done": 312, "total": 1840})),
     ("working", "rendering", "busy", "Performing ch 9 · 312/1,840", ["pause", "cancel_run"])),
    (18, dict(checking=Work(count=2)),
     ("working", "checking", "busy", "Checking 2 lines", ["pause"])),
    (18, dict(checking=Work(run={"k": 2, "done": 1, "total": 5}, eta_s=30)),
     ("working", "checking", "busy", "Checking ch 2 · 1/5 · under a minute left",
      ["pause", "cancel_run"])),
    (19, dict(mastering={"k": 4}), ("working", "mastering", "busy", "Mastering ch 4", [])),
    (20, dict(), ("idle", None, "neutral", "Ready", [])),
]


@pytest.mark.parametrize("row,kw,want", ROWS, ids=[f"{r}-{w[3]}" for r, _, w in ROWS])
def test_row(row, kw, want):
    c = compose(ChipInputs(**kw))
    assert set(c) == FIELDS and c["state"] in STATES
    assert (c["state"], c["reason"], c["tone"], c["text"], c["actions"]) == want
    assert 1 <= len(c["text"]) <= 80 and not c["text"].endswith(".")
    assert c["detail"] is None or len(c["detail"]) <= 400
    if c["tone"] in ("waiting", "alert"):
        assert c["detail"]


# Condition per row, each given at once, so only priority decides the winner.
_COND = {
    1: dict(stopping=True),
    2: dict(wedged=True),
    3: dict(hung={"engine": "E", "for_s": 1, "expected_s": 1}),
    4: dict(incident={"engine": "E", "phase": "p"}),
    5: dict(breaker={"n": 1, "window": "w"}),
    6: dict(checker_down={"unchecked": 1, "reason": "r"}),
    7: dict(sleep=True),
    8: dict(after_sleep=True),
    9: dict(quiet_room=True),
    10: dict(paused_user=True),
    11: dict(paused_restart=True),
    12: dict(lease={"app": "A", "purpose": "p", "held_s": 1}),
    13: dict(foreign={"app": "A", "vram_mb": 1}),
    14: dict(memory={"short_mb": 1, "engine": "E", "need_mb": 1, "headroom_mb": 1, "free_mb": 1}),
    15: dict(loading={"engine": "E"}),
    16: dict(unloading={"engine": "E"}),
    17: dict(rendering=Work(count=1)),
    18: dict(checking=Work(count=1)),
    19: dict(mastering={"k": 1}),
}
_REASON = {1: None, 2: "gpu_wedged", 3: "host_hung", 4: "incident", 5: "breaker", 6: "checker_down",
           7: "sleep", 8: "after_sleep", 9: "quiet_room", 10: "user", 11: "restart", 12: "lease",
           13: "foreign_app", 14: "memory", 15: "loading", 16: "unloading", 17: "rendering",
           18: "checking", 19: "mastering"}


@pytest.mark.parametrize("n", range(1, 20))
def test_priority(n):
    """Row n wins over every row after it; the next row shows once n is removed."""
    kw: dict = {}
    for r in range(n, 20):
        kw.update(_COND[r])
    assert compose(ChipInputs(**kw))["reason"] == _REASON[n]
    if n < 19:
        kw2 = {}
        for r in range(n + 1, 20):
            kw2.update(_COND[r])
        assert compose(ChipInputs(**kw2))["reason"] == _REASON[n + 1]
    assert compose(ChipInputs())["state"] == "idle"


def test_stopping_beats_everything():
    kw: dict = {}
    for r in range(1, 20):
        kw.update(_COND[r])
    assert compose(ChipInputs(**kw))["state"] == "stopping"


def test_gpu_text_and_since():
    c = compose(ChipInputs(device_used_mb=14540, device_total_mb=32607, now_at="2026-01-01T00:00:00.000Z"))
    assert c["gpu_text"] == "GPU 14.2/31.8 GB" and c["since_at"] == "2026-01-01T00:00:00.000Z"
    assert compose(ChipInputs())["gpu_text"] is None
    c = compose(ChipInputs(sleep=True, sleep_since_at="2026-02-02T00:00:00.000Z"))
    assert c["since_at"] == "2026-02-02T00:00:00.000Z"


def test_run_progress_and_eta():
    c = compose(ChipInputs(rendering=Work(run={"k": 1, "done": 2, "total": 9}, eta_s=12.5)))
    assert c["progress"] == {"done": 2, "total": 9} and c["eta_s"] == 12.5
    assert compose(ChipInputs(rendering=Work(count=2)))["progress"] is None


def test_long_app_name_and_unknown_app():
    c = compose(ChipInputs(lease={"app": "X" * 40, "purpose": "p", "held_s": 5}))
    assert c["text"] == "Waiting for the GPU: " + "X" * 23 + "… is using it"
    c = compose(ChipInputs(lease={"app": None, "purpose": "p", "held_s": 5}))
    assert "another app is using it" in c["text"]


def test_detail_texts():
    c = compose(ChipInputs(wedged=True))
    assert "every other app running in WSL" in c["detail"]
    c = compose(ChipInputs(hung={"engine": "E", "for_s": 4320, "expected_s": 90}))
    assert "for 1 h 10 min" in c["detail"] and "expected 2 min" in c["detail"]
    c = compose(ChipInputs(memory={"short_mb": 1, "engine": "E", "need_mb": 7168,
                                   "headroom_mb": 2048, "free_mb": 5120}))
    assert c["detail"] == "Starting E needs 7.0 GB with 2.0 GB kept spare, and 5.0 GB is free."


def test_text_clipped_to_80():
    c = compose(ChipInputs(hung={"engine": "E" * 100, "for_s": 1, "expected_s": 1}))
    assert len(c["text"]) == 80 and c["text"].endswith("…")


def test_tooltips():
    assert chip.tooltip("Ready") == "VoxPop — Ready"
    t = chip.tooltip("x" * 100)
    assert len(t) == 63 and t.endswith("…") and t.startswith("VoxPop — ")
    assert len(chip.tooltip("y" * 54)) == 63 and not chip.tooltip("y" * 54).endswith("…")
    assert len(chip.admin_tooltip({"text": "z" * 90})) == 63


# ---- §18.8.4 vectors

def _vectors():
    return json.loads(VECTORS.read_text(encoding="utf-8"))["vectors"]


def test_vector_file_shape():
    d = json.loads(VECTORS.read_text(encoding="utf-8"))
    assert d["schema"] == 1 and d["vectors"]
    assert {v["kind"] for v in d["vectors"]} <= set(chip.FORMATTERS)


@pytest.mark.parametrize("v", _vectors(), ids=lambda v: f"{v['kind']}-{v['input']}")
def test_vector(v):
    assert chip.FORMATTERS[v["kind"]](v["input"]) == v["output"]


def test_spec_examples():
    assert [chip.fmt_for(s) for s in (59, 61, 3599, 4320, 7200)] == [
        "under a minute", "1 min", "1 h", "1 h 10 min", "2 h"]
    assert chip.fmt_about(61) == "about 1 min"
    assert chip.fmt_duration(30) == "1 min"       # half up, not banker's rounding
    assert chip.fmt_duration(90) == "2 min"
    assert chip.fmt_duration(150) == "3 min"      # banker's would give 2


def test_plurals():
    assert chip.lines(1) == "1 line" and chip.lines(2) == "2 lines" and chip.takes(1840) == "1,840 takes"


# ---- §18.8.8

def test_fixtures_up_to_date():
    assert FIXTURES.read_bytes() == chip.fixtures_text().encode("utf-8"), \
        "run: python -m voxpop_engine.chip --fixtures ui/src/gallery/chip-fixtures.json"


def test_fixtures_cover_every_row():
    d = json.loads(FIXTURES.read_text(encoding="utf-8"))
    assert d["schema"] == 1
    assert {c["row"] for c in d["chips"]} == set(range(1, 21))
    for c in d["chips"]:
        assert c["preview"] == (c["row"] in (9, 19) or c["key"] in ("rendering_run", "checking_run"))
        assert set(c["chip"]) == FIELDS


def test_cli_writes_same_bytes(tmp_path):
    out = tmp_path / "f.json"
    assert chip.main(["--fixtures", str(out)]) == 0
    assert out.read_bytes() == FIXTURES.read_bytes()
