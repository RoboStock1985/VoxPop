"""The status chip, composed by the engine (SPEC §18.8).

`compose(ChipInputs)` takes the first row of §18.8.3 that holds and returns the §18.8.2 chip dict.
The inputs are plain data the callers (status snapshot, admin status) gather from the queue,
arbiter, lease, guard, incidents, hosts and NQ worker; nothing here reads them itself.

`python -m voxpop_engine.chip --fixtures PATH` writes one example chip per row (§18.8.8).
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

SINCE_FIXED = "2026-12-08T18:15:00.000Z"
TOOLTIP_MAX = 63
APP_NAME_MAX = 24
TEXT_MAX = 80
DETAIL_MAX = 400


# ---------------------------------------------------------------- formatting (§18.8.4)

def _half_up(x: float) -> int:
    return math.floor(x + 0.5)


def fmt_count(n: int) -> str:
    return f"{int(n):,}"


def plural(n: int, one: str, many: str | None = None) -> str:
    return f"{fmt_count(n)} {one if n == 1 else (many or one + 's')}"


def lines(n: int) -> str:
    return plural(n, "line")


def takes(n: int) -> str:
    return plural(n, "take")


def fmt_gb(mib: float) -> str:
    """MiB / 1024 to one decimal, then ' GB'."""
    tenths = _half_up(mib / 1024 * 10)
    return f"{tenths // 10:,}.{tenths % 10} GB"


def fmt_duration(seconds: float) -> str:
    """X of §18.8.4 (callers handle the under-a-minute case)."""
    m = _half_up(seconds / 60)
    if m < 60:
        return f"{m} min"
    h, r = divmod(m, 60)
    r = _half_up(r / 10) * 10
    if r == 60:
        h, r = h + 1, 0
    return f"{h} h" if r == 0 else f"{h} h {r} min"


def fmt_for(seconds: float) -> str:
    return "under a minute" if seconds < 60 else fmt_duration(seconds)


def fmt_about(seconds: float) -> str:
    return "under a minute" if seconds < 60 else f"about {fmt_duration(seconds)}"


def fmt_eta(seconds: float) -> str:
    return "under a minute left" if seconds < 60 else f"about {fmt_duration(seconds)} left"


def fmt_app(name: str | None) -> str:
    if not name:
        return "another app"
    return name if len(name) <= APP_NAME_MAX else name[:APP_NAME_MAX - 1] + "…"


def clip(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[:limit - 1] + "…"


def tooltip(text: str) -> str:
    """The launcher's tray tooltip: `VoxPop — <text>`, 63 characters at most (§4.9)."""
    return clip(f"VoxPop — {text}", TOOLTIP_MAX)


def admin_tooltip(chip: dict[str, Any]) -> str:
    """AdminStatus.tooltip (§6): the chip's words, 63 characters at most."""
    return clip(chip["text"], TOOLTIP_MAX)


# Vector kinds -> function, for format_vectors.json (§18.8.4).
FORMATTERS = {
    "count": fmt_count,
    "gb": fmt_gb,
    "duration": fmt_duration,
    "about": fmt_about,
    "eta": fmt_eta,
    "for": fmt_for,
    "app": fmt_app,
}


# ---------------------------------------------------------------- inputs

@dataclass
class Work:
    """Running generation or checking. `run` is None for Booth work, else {"k","done","total"}."""
    count: int = 0                 # lines in flight or waiting (Booth wording)
    run: dict | None = None
    eta_s: float | None = None
    since_at: str | None = None


@dataclass
class ChipInputs:
    now_at: str = SINCE_FIXED      # used for `since_at` when a condition has none
    device_used_mb: float | None = None
    device_total_mb: float | None = None
    # row 1
    stopping: bool = False
    gpu_section_in_flight: bool = False
    # row 2
    wedged: bool = False
    wedged_list: str | None = None          # what §10 found running in WSL
    wedged_since_at: str | None = None
    # row 3
    hung: dict | None = None                # engine, for_s, expected_s, since_at
    # row 4
    incident: dict | None = None            # engine, phase, since_at
    # row 5
    breaker: dict | None = None             # n, window, since_at
    # row 6
    checker_down: dict | None = None        # unchecked, reason, since_at
    # rows 7-11
    sleep: bool = False
    sleep_since_at: str | None = None
    after_sleep: bool = False
    after_sleep_since_at: str | None = None
    quiet_room: bool = False
    quiet_room_since_at: str | None = None
    paused_user: bool = False
    paused_restart: bool = False
    paused_since_at: str | None = None
    lines_waiting: int = 0
    # rows 12-14
    lease: dict | None = None               # app, purpose, held_s, since_at
    foreign: dict | None = None             # app, vram_mb, since_at
    memory: dict | None = None              # kind gpu|ram, short_mb, engine, need_mb, headroom_mb, free_mb
    # rows 15-16
    loading: dict | None = None             # engine, about_s, since_at
    unloading: dict | None = None           # engine, since_at
    # rows 17-19
    rendering: Work | None = None
    checking: Work | None = None
    mastering: dict | None = None           # k, since_at


# ---------------------------------------------------------------- composing

def _chip(i: ChipInputs, state: str, reason: str | None, tone: str, text: str,
          detail: str | None, actions: list[str], since: str | None,
          progress: dict | None = None, eta_s: float | None = None) -> dict[str, Any]:
    gpu_text = None
    if i.device_used_mb is not None and i.device_total_mb is not None:
        gpu_text = f"GPU {fmt_gb(i.device_used_mb)[:-3]}/{fmt_gb(i.device_total_mb)}"
    if detail is None and tone in ("waiting", "alert"):
        detail = text
    return {
        "state": state,
        "reason": reason,
        "tone": tone,
        "text": clip(text, TEXT_MAX),
        "detail": None if detail is None else clip(detail, DETAIL_MAX),
        "gpu_text": gpu_text,
        "progress": progress,
        "eta_s": eta_s,
        "since_at": since or i.now_at,
        "actions": actions,
    }


def _work_chip(i: ChipInputs, w: Work, reason: str, verb_booth: str, verb_run: str) -> dict[str, Any]:
    actions = ["pause"]
    if w.run is None:
        text = f"{verb_booth} {lines(w.count)}"
        progress = None
    else:
        r = w.run
        text = f"{verb_run} ch {r['k']} · {fmt_count(r['done'])}/{fmt_count(r['total'])}"
        if w.eta_s is not None:
            text += f" · {fmt_eta(w.eta_s)}"
        progress = {"done": r["done"], "total": r["total"]}
        actions.append("cancel_run")
    return _chip(i, "working", reason, "busy", text, None, actions, w.since_at, progress, w.eta_s)


def compose(i: ChipInputs) -> dict[str, Any]:
    """The first row of §18.8.3 that holds."""
    if i.stopping:
        text = "Finishing the current line…" if i.gpu_section_in_flight else "Shutting down…"
        return _chip(i, "stopping", None, "busy", text, None, [], None)
    if i.wedged:
        lst = i.wedged_list or "every other app running in WSL"
        detail = ("The GPU didn't release its memory after an error, so GPU work is paused. "
                  f"Restarting WSL frees it. A restart also stops {lst}. VoxPop never restarts "
                  "WSL itself; after you do, start VoxPop again and it comes back paused.")
        return _chip(i, "blocked", "gpu_wedged", "alert", "GPU needs a WSL restart", detail,
                     ["restart_help", "open_incident"], i.wedged_since_at)
    if i.hung:
        h = i.hung
        eng = h["engine"]
        detail = (f"{eng} has been inside one GPU call for {fmt_for(h['for_s'])}, longer than its "
                  f"expected {fmt_for(h['expected_s'])}. VoxPop never stops an engine inside a GPU "
                  "call on its own, because that can leave the GPU needing a WSL restart. Its "
                  "stack traces are in the log.")
        return _chip(i, "blocked", "host_hung", "alert", f"{eng} isn't responding", detail,
                     ["keep_waiting", "stop_hung"], h.get("since_at"))
    if i.incident:
        n = i.incident
        detail = (f"A GPU error stopped {n['engine']}. VoxPop is {n['phase']}. Lines in flight go "
                  "back in the queue, and this doesn't count against their NQ retries.")
        return _chip(i, "recovering", "incident", "alert", "Recovering from a GPU error", detail,
                     ["open_incident"], n.get("since_at"))
    if i.breaker:
        b = i.breaker
        detail = (f"{fmt_count(b['n'])} GPU errors in {b['window']}, so GPU work is paused. Each "
                  "error has an incident note. Resuming runs a test line first.")
        return _chip(i, "paused", "breaker", "alert",
                     f"GPU work paused after {fmt_count(b['n'])} errors", detail,
                     ["resume", "open_incident"], b.get("since_at"))
    if i.checker_down:
        c = i.checker_down
        detail = (f"The checker (NQ) stopped and couldn't restart: {c['reason']}. New takes are "
                  "kept but stay unchecked until it runs again.")
        return _chip(i, "blocked", "checker_down", "alert",
                     f"Checker stopped · {takes(c['unchecked'])} unchecked", detail, [],
                     c.get("since_at"))
    if i.sleep:
        return _chip(i, "paused", "sleep", "waiting", "Paused for sleep",
                     "Windows is going to sleep. Work stopped at a line boundary, and a test line "
                     "runs after it wakes.", [], i.sleep_since_at)
    if i.after_sleep:
        return _chip(i, "recovering", "after_sleep", "busy", "Checking the GPU after sleep",
                     "A test line runs in a fresh engine before work continues.", [],
                     i.after_sleep_since_at)
    if i.quiet_room:
        return _chip(i, "paused", "quiet_room", "waiting", "Quiet room · GPU work paused",
                     "The mic is armed, so GPU and heavy CPU work wait until you disarm it.", [],
                     i.quiet_room_since_at)
    if i.paused_user:
        text = f"Paused · {lines(i.lines_waiting)} waiting" if i.lines_waiting else "Paused"
        return _chip(i, "paused", "user", "waiting", text,
                     "You paused GPU work. Nothing new starts until you resume.", ["resume"],
                     i.paused_since_at)
    if i.paused_restart:
        return _chip(i, "paused", "restart", "waiting",
                     f"Paused after a restart · {lines(i.lines_waiting)} waiting",
                     "VoxPop restarted while work was in progress, so it came back paused. Takes "
                     "already saved are safe; resume when you're ready.", ["resume"],
                     i.paused_since_at)
    if i.lease:
        l = i.lease
        app = fmt_app(l.get("app"))
        detail = (f"{app} holds the GPU lease ({l['purpose']}), and has for {fmt_for(l['held_s'])}. "
                  "VoxPop starts as soon as it's free; the apps take turns between lines.")
        return _chip(i, "waiting", "lease", "waiting", f"Waiting for the GPU: {app} is using it",
                     detail, ["cancel_wait"], l.get("since_at"))
    if i.foreign:
        f = i.foreign
        app = fmt_app(f.get("app"))
        gb = fmt_gb(f["vram_mb"])
        detail = (f"{app} has a model loaded on the GPU ({gb}). Starting beside it is unproven on "
                  "this machine, so VoxPop waits. You can proceed anyway; VoxPop remembers that "
                  f"for {app} and notes it in every incident report.")
        return _chip(i, "waiting", "foreign_app", "waiting",
                     f"Waiting for the GPU: {app} has {gb} loaded", detail,
                     ["proceed_unproven", "cancel_wait"], f.get("since_at"))
    if i.memory:
        m = i.memory
        text = ("Waiting for GPU memory" if m.get("kind", "gpu") == "gpu" else "Waiting for memory")
        text += f" · {fmt_gb(m['short_mb'])} short"
        detail = (f"Starting {m['engine']} needs {fmt_gb(m['need_mb'])} with "
                  f"{fmt_gb(m['headroom_mb'])} kept spare, and {fmt_gb(m['free_mb'])} is free.")
        return _chip(i, "waiting", "memory", "waiting", text, detail, ["cancel_wait"],
                     m.get("since_at"))
    if i.loading:
        n = i.loading
        text = f"Loading {n['engine']}"
        if n.get("about_s") is not None:
            text += f" · {fmt_about(n['about_s'])}"
        return _chip(i, "working", "loading", "busy", text, None, ["pause"], n.get("since_at"),
                     eta_s=n.get("about_s"))
    if i.unloading:
        n = i.unloading
        return _chip(i, "working", "unloading", "busy", f"Unloading {n['engine']}", None, [],
                     n.get("since_at"))
    if i.rendering:
        return _work_chip(i, i.rendering, "rendering", "Performing", "Performing")
    if i.checking:
        return _work_chip(i, i.checking, "checking", "Checking", "Checking")
    if i.mastering:
        return _chip(i, "working", "mastering", "busy", f"Mastering ch {i.mastering['k']}", None,
                     [], i.mastering.get("since_at"))
    return _chip(i, "idle", None, "neutral", "Ready", None, [], None)


# ---------------------------------------------------------------- fixtures (§18.8.8)

_MEM = {"device_used_mb": 14540, "device_total_mb": 32607}


def _canonical() -> list[tuple[int, str, bool, ChipInputs]]:
    def mk(**kw: Any) -> ChipInputs:
        return ChipInputs(now_at=SINCE_FIXED, **{**_MEM, **kw})

    s = SINCE_FIXED
    run = {"k": 9, "done": 312, "total": 1840}
    return [
        (1, "stopping_in_flight", False, mk(stopping=True, gpu_section_in_flight=True)),
        (1, "stopping_idle", False, mk(stopping=True)),
        (2, "gpu_wedged", False, mk(wedged=True, wedged_list="ComfyUI and Narrator Pro")),
        (3, "host_hung", False, mk(hung={"engine": "Chatterbox", "for_s": 412,
                                         "expected_s": 90, "since_at": s})),
        (4, "incident", False, mk(incident={"engine": "Chatterbox",
                                            "phase": "waiting for GPU memory to settle"})),
        (5, "breaker", False, mk(breaker={"n": 3, "window": "10 min"})),
        (6, "checker_down", False, mk(checker_down={"unchecked": 12,
                                                    "reason": "its environment is missing"})),
        (7, "sleep", False, mk(sleep=True)),
        (8, "after_sleep", False, mk(after_sleep=True)),
        (9, "quiet_room", True, mk(quiet_room=True)),
        (10, "paused_user", False, mk(paused_user=True, lines_waiting=4)),
        (10, "paused_user_empty", False, mk(paused_user=True)),
        (11, "paused_restart", False, mk(paused_restart=True, lines_waiting=1)),
        (12, "lease", False, mk(lease={"app": "Narrator Pro", "purpose": "generating audio",
                                       "held_s": 120})),
        (13, "foreign_app", False, mk(foreign={"app": "Image Studio", "vram_mb": 9830})),
        (14, "memory_gpu", False, mk(memory={"kind": "gpu", "short_mb": 2150, "engine": "Chatterbox",
                                             "need_mb": 7168, "headroom_mb": 2048,
                                             "free_mb": 7066})),
        (14, "memory_ram", False, mk(memory={"kind": "ram", "short_mb": 1024, "engine": "Chatterbox",
                                             "need_mb": 8192, "headroom_mb": 4096,
                                             "free_mb": 11264})),
        (15, "loading", False, mk(loading={"engine": "Chatterbox", "about_s": 45})),
        (15, "loading_eta", False, mk(loading={"engine": "Chatterbox", "about_s": 150})),
        (16, "unloading", False, mk(unloading={"engine": "Chatterbox"})),
        (17, "rendering_booth", False, mk(rendering=Work(count=3, eta_s=20))),
        (17, "rendering_run", True, mk(rendering=Work(run=run, eta_s=7200))),
        (18, "checking_booth", False, mk(checking=Work(count=1))),
        (18, "checking_run", True, mk(checking=Work(run=run, eta_s=3599))),
        (19, "mastering", True, mk(mastering={"k": 9})),
        (20, "idle", False, mk()),
    ]


def fixtures() -> dict[str, Any]:
    return {"schema": 1, "chips": [
        {"row": row, "key": key, "preview": preview, "chip": compose(inp)}
        for row, key, preview, inp in _canonical()]}


def fixtures_text() -> str:
    return json.dumps(fixtures(), indent=2, ensure_ascii=False) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m voxpop_engine.chip")
    ap.add_argument("--fixtures", metavar="PATH", required=True)
    args = ap.parse_args(argv)
    Path(args.fixtures).write_bytes(fixtures_text().encode("utf-8"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
