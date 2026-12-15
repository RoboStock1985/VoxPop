"""The JSON views routes and events share (SPEC §6.16), in §1.3 and §1.4's formats.

Every view carries every documented field, ``None`` when empty (§1.4.2); instants are 24-character
UTC strings (§1.3); floats are finite or ``None``; booleans are real booleans. Stored paths are
never exposed. Builders take database rows (or the dicts the stores return) and, where a view
joins other tables, a ``Database`` to read them from; they never write.

``json_text(view)`` is the one way to serialise a view (UTF-8, ``allow_nan=False``).
"""
from __future__ import annotations

import json
import math
import re
import sqlite3
from datetime import datetime, timezone
from typing import Any, Final, Iterable, Mapping, Sequence

from .db import Database
from .redact import redact_text

SEGMENT_VIEW_FIELDS: Final = (
    "id", "space", "project_id", "chapter_id", "text", "text_rev", "state", "engine_key",
    "model_key", "voice", "circled_take_id", "take_count", "attempts", "nq_verdict", "last_error",
    "created_at", "updated_at")
TAKE_VIEW_FIELDS: Final = (
    "id", "segment_id", "work_item_id", "source", "attempt", "engine_key", "model_key", "model_rev",
    "voice", "env_key", "env_lock_sha256", "host_version", "device", "precision", "seed", "params",
    "passes", "generative", "spoken_text", "audio_format", "duration_s", "sample_rate", "channels",
    "audio_bytes", "audio_sha256", "audio_state", "qc", "telemetry", "nq", "circled", "stale",
    "fake", "mock", "created_at")
WORK_ITEM_VIEW_FIELDS: Final = (
    "id", "kind", "lane", "priority", "state", "segment_id", "take_id", "engine_key", "model_key",
    "attempt", "infra_attempts", "progress", "eta_s", "wait", "error", "created_at", "started_at",
    "finished_at")
LANE_VIEW_FIELDS: Final = ("lane", "state", "reason", "since", "active_item_ids", "queued", "eta_s")
WORK_SUMMARY_FIELDS: Final = ("paused", "paused_reason", "lanes", "counts", "eta_s", "updated_at")
GPU_STATUS_FIELDS: Final = ("device", "lane", "lease", "hosts", "nq", "guard", "incidents", "tier",
                            "kernel_log")
INCIDENT_VIEW_FIELDS: Final = (
    "id", "state", "opened_at", "closed_at", "engine_key", "host_key", "summary", "memory_pressure",
    "kernel_log", "proceed_unproven_apps", "work_item_ids", "folder_win")
ALERT_VIEW_FIELDS: Final = ("key", "level", "title", "text", "at", "ref")
DRAIN_FIELDS: Final = ("leased_sections", "bound_s")

NQ_VERDICTS: Final = ("pass", "listen", "retry", "not_run")
LANES: Final = ("gpu", "cloud", "cpu", "io")
#: §10.5.2's classes as §6.16's three names: the recovery canary runs ahead of everything.
_PRIORITY_VIEW: Final = {"recovery": "interactive", "interactive": "interactive",
                         "production": "normal", "background": "background"}
#: ``work_items.status`` as the view's ``state`` is the column's own word (§12.6.2).
_CHECK_STATE: Final = {"queued": "queued", "waiting": "queued", "dispatched": "running",
                       "check_before_resend": "running", "done": "done", "failed": "failed",
                       "quarantined": "failed", "cancelled": None}
_ATTENTION_STATUS: Final = ("quarantined", "check_before_resend")
_INSTANT_RE: Final = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z")
#: M0 has one voice: the fixture preset (scheduler's ``perform_line``).
DEFAULT_VOICE: Final = {"preset": "default"}
DISTRO_DEFAULT: Final = "Ubuntu"


# -- primitives (§1.3, §1.4) ---------------------------------------------------------------------

def instant(value: Any) -> str | None:
    """A stored instant, an epoch (seconds, as the lane and host status use), or a datetime, as
    §1.3's 24-character string. ``None`` stays ``None``. A string in another form is parsed and
    converted; one with no time zone raises ``ValueError``."""
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        raise ValueError("an instant is not a bool")
    if isinstance(value, (int, float)):
        if not math.isfinite(value):
            return None
        dt = datetime.fromtimestamp(float(value), tz=timezone.utc)
    elif isinstance(value, datetime):
        if value.tzinfo is None:
            raise ValueError(f"datetime has no time zone: {value!r}")
        dt = value.astimezone(timezone.utc)
    elif isinstance(value, str):
        if _INSTANT_RE.fullmatch(value):
            return value
        s = value.strip()
        s = s[:-1] + "+00:00" if s[-1:] in ("Z", "z") else s
        dt = datetime.fromisoformat(s)
        if dt.tzinfo is None:
            raise ValueError(f"timestamp has no time zone: {value!r}")
        dt = dt.astimezone(timezone.utc)
    else:
        raise ValueError(f"not an instant: {value!r}")
    return dt.strftime("%Y-%m-%dT%H:%M:%S") + f".{dt.microsecond // 1000:03d}Z"


def num(value: Any) -> float | int | None:
    """A finite number, or ``None`` (§1.4.2: no NaN or Infinity)."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, float) and not math.isfinite(value):
        return None
    return value


def _int(value: Any) -> int | None:
    v = num(value)
    return None if v is None else int(v)


def _float(value: Any) -> float | None:
    v = num(value)
    return None if v is None else float(v)


def _bool(value: Any) -> bool:
    return bool(value)


def _loads(text: Any, default: Any) -> Any:
    if text is None or text == "":
        return default
    if isinstance(text, (dict, list)):
        return text
    try:
        return json.loads(text)
    except (TypeError, ValueError):
        return default


def _row(r: Any) -> dict[str, Any]:
    return dict(r)


def _error(code: Any, message: Any) -> dict[str, str] | None:
    """``{"code", "message"}`` or ``None``; the message is redacted (5.4.4)."""
    if code is None and message is None:
        return None
    return {"code": str(code) if code is not None else "internal_error",
            "message": redact_text(str(message)) if message is not None else ""}


def json_text(view: Any) -> str:
    """A view as JSON text: UTF-8, no NaN or Infinity (§1.4.2)."""
    return json.dumps(view, ensure_ascii=False, allow_nan=False)


def collection(name: str, items: Sequence[Any], *, total: int | None = None,
               next_cursor: str | None = None) -> dict[str, Any]:
    """§1.4.2's wrapper: a collection is never a bare array."""
    return {name: list(items), "next_cursor": next_cursor,
            "total": len(items) if total is None else total}


# -- voices --------------------------------------------------------------------------------------

def voice_object(db: Database, voice_id: str | None = None,
                 recipe: Mapping[str, Any] | None = None) -> dict[str, Any] | None:
    """The voice object of 6.9: ``{"preset": key}`` or ``{"voice_id": id}``. From a recipe (the
    take's) or a voice id; a preset voice is shown by its provider key."""
    vid = voice_id if voice_id is not None else (recipe or {}).get("voice_id")
    if vid is None:
        provider = (recipe or {}).get("provider_voice_id")
        return {"preset": provider} if provider else None
    rows = db.read("SELECT source FROM voices WHERE id = ?", (vid,))
    if rows and rows[0]["source"] == "preset":
        provider = (recipe or {}).get("provider_voice_id")
        if not provider:
            e = db.read("SELECT provider_voice_id FROM voice_engines WHERE voice_id = ?"
                        " ORDER BY engine_key LIMIT 1", (vid,))
            provider = e[0]["provider_voice_id"] if e else None
        return {"preset": provider or DEFAULT_VOICE["preset"]}
    return {"voice_id": vid}


# -- WorkItemView --------------------------------------------------------------------------------

def priority_name(item: Mapping[str, Any]) -> str:
    """The item's priority as §6.16's ``interactive``, ``normal`` or ``background``."""
    name = item.get("priority_class")
    if name is None:
        from . import scheduler
        name = scheduler.priority_class(int(item.get("priority") or 0))
    return _PRIORITY_VIEW.get(name, "normal")


def work_item_view(item: Mapping[str, Any], *, progress: float | None = None,
                   eta_s: float | None = None, wait_holder: Mapping[str, Any] | None = None,
                   wait_eta_s: float | None = None) -> dict[str, Any]:
    """§6.16's WorkItemView of a ``work_items`` row (or the scheduler's dict of one).
    ``progress`` and ``eta_s`` come from the running item's live state, else ``None``; the
    ``wait`` object exists while the item is ``waiting`` (its reason is the row's)."""
    it = _row(item)
    wait = None
    if it.get("status") == "waiting" or (it.get("status") == "queued" and it.get("wait_reason")):
        wait = {"reason": it.get("wait_reason"), "holder": dict(wait_holder) if wait_holder else None,
                "since": instant(it.get("updated_at")), "eta_s": _float(wait_eta_s)}
    prog = _float(progress)
    if prog is not None:
        prog = min(1.0, max(0.0, prog))
    return {
        "id": it["id"], "kind": it["kind"], "lane": it["lane"], "priority": priority_name(it),
        "state": it["status"], "segment_id": it.get("segment_id"), "take_id": it.get("take_id"),
        "engine_key": it.get("engine_key"), "model_key": it.get("model_key"),
        "attempt": _int(it.get("attempt")), "infra_attempts": min(2, _int(it.get("infra_attempts")) or 0),
        "progress": prog, "eta_s": _float(eta_s), "wait": wait,
        "error": _error(it.get("error_code"), it.get("error_message")),
        "created_at": instant(it.get("created_at")), "started_at": instant(it.get("started_at")),
        "finished_at": instant(it.get("finished_at"))}


# -- TakeView ------------------------------------------------------------------------------------

def _qc(take: Mapping[str, Any]) -> dict[str, Any]:
    qc = _loads(take.get("qc_json"), {})
    clipped = qc.get("clipped_samples")
    if clipped is None:
        clipped = qc.get("clipped")
    return {"gain_db": _float(qc.get("encode_gain_db", qc.get("gain_db"))),
            "clipped_samples": _int(clipped), "peak_dbfs": _float(take.get("peak_dbfs"))}


def _passes(take: Mapping[str, Any]) -> list[dict[str, Any]]:
    out = []
    for p in _loads(take.get("passes_json"), []):
        out.append({"name": p.get("name", p.get("pass")), "version": p.get("version"),
                    "generative": _bool(p.get("generative")),
                    "settings": dict(p.get("settings", p.get("params")) or {})})
    return out


def nq_object(db: Database, take: Mapping[str, Any]) -> dict[str, Any]:
    """The TakeView's ``nq``: the take's verdict (``not_run`` until a check finishes), the
    newest ``check`` item's state, and the circled check's judge and reason."""
    verdict = take.get("nq_state") or "not_run"
    check_id = take.get("nq_check_id")
    judge_id = reason = None
    if check_id:
        rows = db.read("SELECT judge_id, reasons_json FROM nq_checks WHERE id = ?", (check_id,))
        if rows:
            judge_id = rows[0]["judge_id"]
            reasons = _loads(rows[0]["reasons_json"], [])
            if reasons:
                first = reasons[0]
                if isinstance(first, dict):
                    first = first.get("message") or first.get("code")
                reason = redact_text(str(first)) if first is not None else None
    items = db.read("SELECT status FROM work_items WHERE kind = 'check' AND take_id = ?"
                    " ORDER BY seq DESC, created_at DESC LIMIT 1", (take["id"],))
    check_state = _CHECK_STATE.get(items[0]["status"]) if items else None
    return {"verdict": verdict, "score": _float(take.get("nq_score")), "check_state": check_state,
            "check_id": check_id, "judge_id": judge_id, "reason": reason}


def take_view(db: Database, take: Mapping[str, Any]) -> dict[str, Any]:
    """§6.16's TakeView of a ``takes`` row. The recipe's columns come from ``recipes``; the file
    path is never exposed."""
    t = _row(take)
    recipe_row = db.read("SELECT recipe_json, engine_key, model_key, model_rev, env_lock_sha256,"
                         " device, precision, fake FROM recipes WHERE id = ?", (t["recipe_id"],)
                         ) if t.get("recipe_id") else []
    r = _row(recipe_row[0]) if recipe_row else {}
    rj = _loads(r.get("recipe_json"), {})
    seg = db.read("SELECT circled_take_id, text_rev FROM segments WHERE id = ?", (t["segment_id"],))
    circled = bool(seg) and seg[0]["circled_take_id"] == t["id"]
    stale = bool(seg) and int(t["text_rev"]) != int(seg[0]["text_rev"])
    qc = _loads(t.get("qc_json"), {})
    fake = bool(r.get("fake")) if r else False
    return {
        "id": t["id"], "segment_id": t["segment_id"], "work_item_id": t.get("work_item_id"),
        "source": t["source"], "attempt": _int(t.get("attempt")),
        "engine_key": r.get("engine_key"), "model_key": r.get("model_key"),
        "model_rev": r.get("model_rev"), "voice": voice_object(db, recipe=rj) if r else None,
        "env_key": rj.get("env_key"), "env_lock_sha256": r.get("env_lock_sha256"),
        "host_version": rj.get("host_version"), "device": r.get("device"),
        "precision": r.get("precision"), "seed": _int(t.get("seed")),
        "params": dict(rj.get("params") or {}), "passes": _passes(t),
        "generative": _bool(t.get("generative")), "spoken_text": t["spoken_text"],
        "audio_format": "flac", "duration_s": _float(t.get("duration_s")),
        "sample_rate": _int(t.get("sample_rate")), "channels": _int(t.get("channels")),
        "audio_bytes": _int(t.get("bytes")), "audio_sha256": t.get("audio_sha256"),
        "audio_state": "missing" if t.get("file_state") in ("missing", "corrupt", "purged") else "present",
        "qc": _qc(t),
        "telemetry": {"gen_s": _float(t.get("gen_s")), "rtf": _float(t.get("rtf")),
                      "vram_peak_mb": _int(t.get("vram_peak_mb")), "rss_mb": _int(t.get("rss_mb"))},
        "nq": nq_object(db, t), "circled": circled, "stale": stale, "fake": fake,
        "mock": _bool(qc.get("mock") or rj.get("mock")), "created_at": instant(t.get("created_at"))}


# -- SegmentView ---------------------------------------------------------------------------------

def segment_view(db: Database, segment: Mapping[str, Any]) -> dict[str, Any]:
    """§6.16's SegmentView of a ``segments`` row."""
    s = _row(segment)
    sid = s["id"]
    chapter = db.read("SELECT c.project_id, p.kind FROM chapters c JOIN projects p ON p.id = c.project_id"
                      " WHERE c.id = ?", (s["chapter_id"],))
    kind = chapter[0]["kind"] if chapter else None
    space = "booth" if kind == "booth" else "lab" if kind == "lab" else "project"
    gens = db.read("SELECT engine_key, model_key, voice_id, status, error_code, error_message, attempt"
                   " FROM work_items WHERE segment_id = ? AND kind = 'generate' AND status <> 'cancelled'"
                   " ORDER BY seq DESC LIMIT 1", (sid,))
    takes = db.read("SELECT id, attempt, nq_state, recipe_id, created_at FROM takes WHERE segment_id = ?"
                    " ORDER BY created_at DESC, rowid DESC", (sid,))
    engine = model = None
    voice: dict[str, Any] | None = None
    if gens:
        engine, model = gens[0]["engine_key"], gens[0]["model_key"]
        voice = voice_object(db, voice_id=gens[0]["voice_id"]) if gens[0]["voice_id"] else dict(DEFAULT_VOICE)
    if takes and takes[0]["recipe_id"] and engine is None:
        rr = db.read("SELECT recipe_json, engine_key, model_key FROM recipes WHERE id = ?",
                     (takes[0]["recipe_id"],))
        if rr:
            engine, model = rr[0]["engine_key"], rr[0]["model_key"]
            voice = voice_object(db, recipe=_loads(rr[0]["recipe_json"], {}))
    attempts = max([int(g["attempt"] or 0) for g in
                    db.read("SELECT attempt FROM work_items WHERE segment_id = ? AND kind = 'generate'"
                            " AND status <> 'cancelled'", (sid,))] + [int(t["attempt"] or 0) for t in takes]
                   or [0])
    circled = s.get("circled_take_id")
    verdict = "not_run"
    if circled:
        verdict = next((t["nq_state"] for t in takes if t["id"] == circled), "not_run")
    elif takes:
        verdict = takes[0]["nq_state"]
    err = None
    if gens and gens[0]["status"] in ("failed", "quarantined"):
        err = _error(gens[0]["error_code"], gens[0]["error_message"])
    return {
        "id": sid, "space": space,
        "project_id": chapter[0]["project_id"] if chapter else None,
        "chapter_id": s.get("chapter_id"),
        "text": s.get("manuscript_text", ""), "text_rev": _int(s.get("text_rev")), "state": s["state"],
        "engine_key": engine, "model_key": model, "voice": voice, "circled_take_id": circled,
        "take_count": len(takes), "attempts": attempts, "nq_verdict": verdict, "last_error": err,
        "created_at": instant(s.get("created_at")), "updated_at": instant(s.get("updated_at"))}


# -- LaneView and WorkSummary --------------------------------------------------------------------

def lane_view(lane: str, status: Mapping[str, Any] | None = None, *,
              active_item_ids: Iterable[str] = (), queued: int = 0,
              eta_s: float | None = None) -> dict[str, Any]:
    """§6.16's LaneView. ``status`` is the lane's §10.5.6 object (the GPU lane's, from the
    arbiter): its ``state``, ``message`` (else ``pause_reason``) as ``reason`` and ``since``."""
    st = dict(status or {})
    return {"lane": lane, "state": st.get("state") or ("running" if list(active_item_ids) else "idle"),
            "reason": st.get("message") or st.get("pause_reason"), "since": instant(st.get("since")),
            "active_item_ids": list(active_item_ids), "queued": int(queued), "eta_s": _float(eta_s)}


def work_summary(db: Database, *, gpu_lane: Mapping[str, Any] | None = None,
                 paused: bool = False, paused_reason: str | None = None,
                 eta_s: float | None = None, now: str | None = None) -> dict[str, Any]:
    """§6.16's WorkSummary, counted from ``work_items``. ``gpu_lane`` is the arbiter's lane status
    (§10.5.6); other lanes show ``running`` while an item is dispatched, else ``idle``.
    ``attention`` counts quarantined items, items waiting for "check before re-sending", and
    hung lanes' items."""
    rows = db.read("SELECT id, lane, status FROM work_items WHERE status IN"
                   " ('queued','waiting','dispatched','quarantined','check_before_resend')")
    counts = {"queued": 0, "running": 0, "waiting": 0, "attention": 0}
    active: dict[str, list[str]] = {k: [] for k in LANES}
    queued: dict[str, int] = {k: 0 for k in LANES}
    for r in rows:
        status, lane = r["status"], r["lane"]
        if status == "queued":
            counts["queued"] += 1
            queued[lane] += 1
        elif status == "waiting":
            counts["waiting"] += 1
            queued[lane] += 1
        elif status == "dispatched":
            counts["running"] += 1
            active[lane].append(r["id"])
        elif status in _ATTENTION_STATUS:
            counts["attention"] += 1
            if status == "check_before_resend":
                active[lane].append(r["id"])
    gpu = dict(gpu_lane or {})
    if gpu.get("state") in ("paused", "wedged", "hung") and not paused:
        paused = gpu["state"] == "paused"
        paused_reason = paused_reason or gpu.get("pause_reason")
    lanes = [lane_view(k, gpu if k == "gpu" else None, active_item_ids=active[k], queued=queued[k],
                       eta_s=eta_s if k == "gpu" else None) for k in LANES]
    return {"paused": bool(paused), "paused_reason": paused_reason if paused else None,
            "lanes": lanes, "counts": counts, "eta_s": _float(eta_s),
            "updated_at": instant(now) if now else instant(datetime.now(timezone.utc))}


# -- GpuStatus -----------------------------------------------------------------------------------

def _lease_view(lease: Mapping[str, Any] | None) -> dict[str, Any]:
    lease = dict(lease or {})
    holder = lease.get("holder")
    if lease.get("ours"):
        state = "ours"
    elif lease.get("held"):
        state = "other"
    elif lease.get("waiting"):
        state = "waiting"
    else:
        state = "free"
    since = None
    out_holder = None
    if holder:
        since = instant(holder.get("since"))
        out_holder = {"app": holder.get("app"), "pid": _int(holder.get("pid")),
                      "host_key": holder.get("host", holder.get("host_key")),
                      "purpose": holder.get("purpose"), "since": since}
    waiters = [{"app": w.get("app"), "since": instant(w.get("since"))}
               for w in lease.get("other_waiters") or []]
    return {"state": state, "holder": out_holder, "waiters": waiters, "since": since}


def _host_view(h: Mapping[str, Any], info: Mapping[str, Any]) -> dict[str, Any]:
    return {"host_key": h.get("host"), "env_key": info.get("env_key"), "state": h.get("state"),
            "pid": _int(h.get("pid")), "fake": _bool(info.get("fake")),
            "models": [{"model_key": m.get("model_key"), "vram_mb": _int(m.get("vram_mb")),
                        "loaded_at": instant(m.get("loaded_at", h.get("loaded_at")))}
                       for m in h.get("models") or []],
            "vram_mb": _int(h.get("vram_mb")), "rss_mb": _int(h.get("rss_mb")),
            "idle_unload_at": instant(h.get("idle_unload_at")), "bound_s": _float(info.get("bound_s"))}


def gpu_status_view(status: Mapping[str, Any], *, device_name: str | None = None,
                    hosts_info: Mapping[str, Mapping[str, Any]] | None = None,
                    nq: Mapping[str, Any] | None = None, last_incident_id: str | None = None,
                    kernel_log: str = "unavailable", active_item_ids: Iterable[str] = (),
                    queued: int = 0, eta_s: float | None = None) -> dict[str, Any]:
    """§6.16's GpuStatus from §10.5.6's status object (``Arbiter.gpu_status`` or the pool's).
    ``hosts_info`` maps a host key to ``env_key``, ``fake`` and ``bound_s`` (what the pool's
    status doesn't carry); ``nq`` is ``{"placement", "host_state", "judge_id"}``."""
    dev = status.get("device")
    device = None
    if dev:
        total, used = _int(dev.get("total_mb")), _int(dev.get("used_mb"))
        free = _int(dev.get("free_mb"))
        if free is None and total is not None and used is not None:
            free = total - used
        device = {"name": dev.get("name", device_name), "total_mb": total, "used_mb": used,
                  "free_mb": free, "sampled_at": instant(dev.get("sampled_at", dev.get("at")))}
    guard = status.get("guard") or {}
    remembered_default = "proceed_unproven"
    guard_view = {
        "state": guard.get("verdict"), "checked_at": instant(guard.get("checked_at")),
        "apps": [{"app": a.get("app"), "label": a.get("label"), "vram_mb": _int(a.get("vram_mb")),
                  "decision": a.get("decision", remembered_default if a.get("remembered") else None)}
                 for a in guard.get("apps") or []]}
    inc = status.get("incidents") or {}
    opened = inc.get("open")
    tier = (status.get("tier") or {}).get("mode", "tier1")
    n = dict(nq or {})
    info = hosts_info or {}
    in_flight = status.get("in_flight")
    active = list(active_item_ids)
    if not active and in_flight and in_flight.get("req_id"):
        active = [str(in_flight["req_id"]).split(":")[0]]
    return {
        "device": device,
        "lane": lane_view("gpu", status.get("lane"), active_item_ids=active, queued=queued, eta_s=eta_s),
        "lease": _lease_view(status.get("lease")),
        "hosts": [_host_view(h, info.get(h.get("host"), {})) for h in status.get("hosts") or []],
        "nq": {"placement": n.get("placement"), "host_state": n.get("host_state"),
               "judge_id": n.get("judge_id")},
        "guard": guard_view,
        "incidents": {"open": len(opened) if isinstance(opened, (list, tuple)) else _int(opened) or 0,
                      "last_id": last_incident_id},
        "tier": tier if tier in ("tier1", "tier2") else "tier1",
        "kernel_log": kernel_log if kernel_log in ("readable", "unavailable") else "unavailable"}


# -- IncidentView, AlertView, Drain --------------------------------------------------------------

def folder_win(wsl_path: str | None, distro: str = DISTRO_DEFAULT) -> str | None:
    """A WSL path as the ``\\\\wsl.localhost\\<distro>\\...`` form people can open (§1.8.8)."""
    if not wsl_path:
        return None
    s = str(wsl_path)
    if s.startswith("/mnt/") and len(s) > 5 and s[5].isalpha() and (len(s) == 6 or s[6] == "/"):
        return f"{s[5].upper()}:" + (s[6:].replace("/", "\\") or "\\")
    return f"\\\\wsl.localhost\\{distro}" + s.replace("/", "\\")


def incident_view(incident: Mapping[str, Any], *, folder: str | None = None,
                  distro: str = DISTRO_DEFAULT) -> dict[str, Any]:
    """§6.16's IncidentView of an ``incidents`` row. ``folder`` is the incident folder's WSL
    path (its stored path is never exposed); it becomes ``folder_win``."""
    i = _row(incident)
    ids = [w["id"] if isinstance(w, dict) else w for w in _loads(i.get("work_items_json"), [])]
    unproven = [a["app"] if isinstance(a, dict) else a
                for a in _loads(i.get("proceed_unproven_json"), [])]
    return {"id": i["id"], "state": i["state"], "opened_at": instant(i.get("opened_at")),
            "closed_at": instant(i.get("closed_at")), "engine_key": i.get("engine_key"),
            "host_key": i.get("host_key"), "summary": redact_text(str(i.get("summary") or "")),
            "memory_pressure": _bool(i.get("memory_pressure")), "kernel_log": i.get("kernel_log"),
            "proceed_unproven_apps": unproven, "work_item_ids": ids,
            "folder_win": folder_win(folder, distro)}


def alert_view(alert: Mapping[str, Any]) -> dict[str, Any]:
    """§6.16's AlertView (§7.7)."""
    a = dict(alert)
    return {"key": a.get("key"), "level": a.get("level"), "title": a.get("title"),
            "text": redact_text(str(a["text"])) if a.get("text") is not None else None,
            "at": instant(a.get("at")), "ref": a.get("ref")}


def drain_view(leased_sections: int | None = None, bound_s: float | None = None) -> dict[str, Any]:
    """§6.16's Drain (6.6)."""
    return {"leased_sections": _int(leased_sections), "bound_s": _float(bound_s)}


__all__ = [n for n in dir() if n.endswith("_view") or n in (
    "instant", "num", "json_text", "collection", "work_summary", "voice_object", "nq_object",
    "folder_win", "priority_name")] + [n for n in dir() if n.endswith("_FIELDS")]
