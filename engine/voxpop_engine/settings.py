"""Settings and properties (SPEC §12.8, §6.7, §13.11).

Settings are the owner's preferences: :func:`get_settings` returns :data:`DEFAULT_SETTINGS` with the
valid stored values over it (a stored value that no longer validates is logged and read as its
default); :func:`update_settings` validates a whole patch and stores all of it or none. No key can
hold a secret. Properties are the engine's own state (``db_uuid``, ``last_open`` and so on).
"""
from __future__ import annotations

import copy
import json
import logging
import re
from typing import Any, Callable, Final, Mapping

from .db import Database
from .ids import now_iso

log = logging.getLogger("voxpop.settings")

_PROVIDERS: Final = ("anthropic", "openai", "elevenlabs", "google")
_GUARD_DECISIONS: Final = ("wait", "proceed_unproven")
_EFFORTS: Final = ("low", "medium", "high", "xhigh", "max")
_WIN_LOCAL_PATH = re.compile(r"^[A-Za-z]:[\\/]")


class SettingsError(ValueError):
    """A refused settings change. ``code`` is ``bad_request`` or ``conflict``; ``field`` names the key."""

    def __init__(self, code: str, field: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.field = field
        self.details = {"field": field}


class _Invalid(Exception):
    pass


# -- validators: each returns the normalised value or raises _Invalid ---------------------------

def _int(lo: int, hi: int | None = None) -> Callable[[Any], int]:
    def check(v: Any) -> int:
        if isinstance(v, bool) or not isinstance(v, int) or v < lo or (hi is not None and v > hi):
            raise _Invalid(f"an integer from {lo}" + (f" to {hi}" if hi is not None else ""))
        return v
    return check


def _bool(v: Any) -> bool:
    if not isinstance(v, bool):
        raise _Invalid("true or false")
    return v


def _choice(*options: str) -> Callable[[Any], str]:
    def check(v: Any) -> str:
        if not isinstance(v, str) or v not in options:
            raise _Invalid("one of " + ", ".join(options))
        return v
    return check


def _drive_letter(v: Any) -> str:
    if not isinstance(v, str) or not re.fullmatch(r"[a-z]", v):
        raise _Invalid("one lowercase letter")
    return v


def _win_path(v: Any) -> str:
    if not isinstance(v, str) or not _WIN_LOCAL_PATH.match(v) or "\x00" in v:
        raise _Invalid("a Windows path on a local drive, like C:\\Users\\me\\Music\\VoxPop")
    return v


def _threshold(v: Any) -> int | None:
    return None if v is None else _int(0)(v)


def _guard_decisions(v: Any) -> dict[str, str]:
    if not isinstance(v, dict) or not all(isinstance(k, str) and k and d in _GUARD_DECISIONS
                                          for k, d in v.items()):
        raise _Invalid("an object of app key to wait or proceed_unproven")
    return dict(v)


def _price_overrides(v: Any) -> dict[str, Any]:
    ok = isinstance(v, dict) and all(
        isinstance(p, str) and isinstance(models, dict) and all(
            isinstance(m, str) and isinstance(prices, dict) and all(
                isinstance(k, str) and isinstance(x, int) and not isinstance(x, bool) and x >= 0
                for k, x in prices.items())
            for m, prices in models.items())
        for p, models in v.items())
    if not ok:
        raise _Invalid("an object of provider to model to prices (non-negative integers)")
    return copy.deepcopy(v)


def _llm_stages(v: Any) -> dict[str, Any]:
    ok = isinstance(v, dict) and all(
        isinstance(s, str) and isinstance(e, dict)
        and set(e) <= {"provider", "model", "effort"}
        and all(isinstance(e.get(k), str) and e[k] for k in ("provider", "model"))
        and e.get("effort", "medium") in _EFFORTS
        for s, e in v.items())
    if not ok:
        raise _Invalid('an object of stage to {"provider", "model", "effort"}')
    return copy.deepcopy(v)


# key -> (default, validator)
_REGISTRY: Final[dict[str, tuple[Any, Callable[[Any], Any]]]] = {
    "close_behaviour": ("keep_running", _choice("keep_running", "pause_quit", "ask")),
    "idle_unload_s": (600, _int(60, 86400)),
    "notify_desktop": (True, _bool),
    "nq_placement": ("cpu", _choice("cpu", "gpu")),
    "gpu_guard_decisions": ({}, _guard_decisions),
    "keep_models_loaded": (False, _bool),
    "library_root_win": ("C:\\Users\\david\\Music\\VoxPop", _win_path),
    **{f"paid_mode_{p}": ("mock", _choice("mock", "live")) for p in _PROVIDERS},
    "paid_confirm_threshold_usd_micro": (None, _threshold),
    "price_overrides": ({}, _price_overrides),
    "llm_stages": ({}, _llm_stages),
    "purge_age_floor_days": (14, _int(1, 3650)),
    "purge_keep_rejects": (2, _int(2, 50)),
    "trash_purge_days": (30, _int(1, 3650)),
    "disk_warn_free_gb": (50, _int(10, 100000)),
    "disk_stop_free_gb": (20, _int(5, 100000)),
    "wsl_disk_drive": ("c", _drive_letter),
    "cache_max_gb": (10, _int(1, 1000)),
}

DEFAULT_SETTINGS: Final[dict[str, Any]] = {k: copy.deepcopy(d) for k, (d, _) in _REGISTRY.items()}

#: Keys the PATCH route refuses (changed only by their own route, §6.7).
READ_ONLY_KEYS: Final = frozenset({"gpu_guard_decisions"})
#: Keys with a cross-key rule: disk_stop_free_gb must stay below disk_warn_free_gb.
_SECRET_LIKE = re.compile(r"key|token|secret|password", re.I)
assert not any(_SECRET_LIKE.search(k) for k in DEFAULT_SETTINGS)


def _cross_check(values: Mapping[str, Any]) -> None:
    if values["disk_stop_free_gb"] >= values["disk_warn_free_gb"]:
        raise SettingsError("bad_request", "disk_stop_free_gb",
                            "disk_stop_free_gb must be below disk_warn_free_gb")


# -- settings -----------------------------------------------------------------------------------

def get_settings(db: Database) -> dict[str, Any]:
    """Defaults with the valid stored values over them; an invalid stored value reads as its default."""
    out = copy.deepcopy(DEFAULT_SETTINGS)
    for row in db.read("SELECT key, value_json FROM settings"):
        key = row["key"]
        entry = _REGISTRY.get(key)
        if entry is None:
            log.warning("ignoring stored setting %r: unknown key", key)
            continue
        try:
            out[key] = entry[1](json.loads(row["value_json"]))
        except (_Invalid, ValueError) as exc:
            log.warning("ignoring stored setting %r: no longer valid (%s)", key, exc)
    try:
        _cross_check(out)
    except SettingsError:
        log.warning("stored disk thresholds disagree; reading both as defaults")
        out["disk_warn_free_gb"] = DEFAULT_SETTINGS["disk_warn_free_gb"]
        out["disk_stop_free_gb"] = DEFAULT_SETTINGS["disk_stop_free_gb"]
    return out


def update_settings(db: Database, patch: Mapping[str, Any], *,
                    residency_probe_passed: bool = False) -> dict[str, Any]:
    """Validate the whole patch, then store all of it or none; returns the new settings.

    Raises :class:`SettingsError`: ``bad_request`` for an unknown, read-only or invalid key;
    ``conflict`` for ``keep_models_loaded: true`` before a host pair has passed the residency probe.
    """
    if not isinstance(patch, Mapping):
        raise SettingsError("bad_request", "", "the patch must be an object")
    clean: dict[str, Any] = {}
    for key, value in patch.items():
        entry = _REGISTRY.get(key) if isinstance(key, str) else None
        if entry is None:
            raise SettingsError("bad_request", str(key), f"unknown setting {key!r}")
        if key in READ_ONLY_KEYS:
            raise SettingsError("bad_request", key, f"{key} is read-only here")
        try:
            clean[key] = entry[1](value)
        except _Invalid as exc:
            raise SettingsError("bad_request", key, f"{key} must be {exc}") from None
    if clean.get("keep_models_loaded") is True and not residency_probe_passed:
        raise SettingsError("conflict", "keep_models_loaded",
                            "keep_models_loaded needs a host pair that has passed the residency probe")
    with db.write() as cx:
        merged = get_settings(db)
        merged.update(clean)
        _cross_check(merged)
        now = now_iso()
        for key, value in clean.items():
            cx.execute(
                "INSERT INTO settings (key, value_json, updated_at) VALUES (?, ?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value_json = excluded.value_json, "
                "updated_at = excluded.updated_at",
                (key, json.dumps(value, sort_keys=True, separators=(",", ":")), now))
    return get_settings(db)


def set_guard_decision(db: Database, app: str, decision: str) -> dict[str, str]:
    """The one writer of ``gpu_guard_decisions`` (used by the guard route, §6.7)."""
    if not app or decision not in _GUARD_DECISIONS:
        raise SettingsError("bad_request", "decision", "decision must be wait or proceed_unproven")
    with db.write() as cx:
        current = dict(get_settings(db)["gpu_guard_decisions"])
        current[app] = decision
        cx.execute(
            "INSERT INTO settings (key, value_json, updated_at) VALUES ('gpu_guard_decisions', ?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value_json = excluded.value_json, "
            "updated_at = excluded.updated_at",
            (json.dumps(current, sort_keys=True, separators=(",", ":")), now_iso()))
    return current


# -- properties ---------------------------------------------------------------------------------

PROPERTY_KEYS: Final = ("db_uuid", "created_version", "last_open", "last_clean_shutdown_at",
                        "last_daily_backup", "last_reconcile", "last_purge", "restored_from")


def get_property(db: Database, key: str, default: Any = None) -> Any:
    rows = db.read("SELECT value_json FROM properties WHERE key = ?", (key,))
    if not rows:
        return default
    try:
        return json.loads(rows[0]["value_json"])
    except ValueError:
        log.warning("property %r holds invalid JSON; reading as default", key)
        return default


def set_property(db: Database, key: str, value: Any) -> None:
    if key not in PROPERTY_KEYS:
        raise KeyError(f"unknown property {key!r}")
    if _SECRET_LIKE.search(key):
        raise KeyError(f"property {key!r} looks like a secret")
    with db.write() as cx:
        cx.execute(
            "INSERT INTO properties (key, value_json, updated_at) VALUES (?, ?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value_json = excluded.value_json, "
            "updated_at = excluded.updated_at",
            (key, json.dumps(value, sort_keys=True, separators=(",", ":")), now_iso()))


def ensure_db_uuid(db: Database) -> str:
    """The database's identity: 32 hex digits, minted once (§13.3.5)."""
    with db.write():
        current = get_property(db, "db_uuid")
        if isinstance(current, str) and re.fullmatch(r"[0-9a-f]{32}", current):
            return current
        import secrets
        current = secrets.token_hex(16)
        set_property(db, "db_uuid", current)
        return current
