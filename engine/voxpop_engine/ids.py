"""Record ids, derived ids, instants and canonical JSON (SPEC §1.2.1, §1.3, §1.4.3).

Standard library only: the GPU worker imports this module too (SPEC §8.15), so it must never
pull in torch or any engine module.
"""
from __future__ import annotations

import hashlib
import json
import re
import secrets
import unicodedata
from datetime import date, datetime, timezone
from typing import Any, Final

ID_HEX_LEN: Final = 16
ID_LEN: Final = 18
ID_RE: Final = re.compile(r"^[a-z]_[0-9a-f]{16}$")
INSTANT_LEN: Final = 24
_INSTANT_RE: Final = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z$")
_DATE_RE: Final = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class IdCollisionError(RuntimeError):
    """A different definition arrived under an existing derived id (``id_collision``)."""

    code = "id_collision"


def _check_prefix(prefix: str) -> None:
    if not (isinstance(prefix, str) and len(prefix) == 1 and "a" <= prefix <= "z"):
        raise ValueError(f"id prefix must be one lowercase letter, not {prefix!r}")


def new_id(prefix: str) -> str:
    """A random id: the prefix, ``_`` and 64 bits from ``secrets.token_hex(8)``."""
    _check_prefix(prefix)
    return f"{prefix}_{secrets.token_hex(8)}"


def is_valid_id(value: object, prefix: str | None = None) -> bool:
    """True when ``value`` matches ``^[a-z]_[0-9a-f]{16}$`` (and has ``prefix``, if given)."""
    if not isinstance(value, str) or not ID_RE.fullmatch(value):
        return False
    return prefix is None or value[0] == prefix


def check_id(value: object, prefix: str | None = None) -> str:
    """Return ``value`` if it is a valid id (of ``prefix``); otherwise raise ValueError."""
    if not is_valid_id(value, prefix):
        want = f"{prefix}_<16 hex>" if prefix else "<a-z>_<16 hex>"
        raise ValueError(f"not a valid id (expected {want}): {value!r}")
    return value  # type: ignore[return-value]


def short_id(value: str) -> str:
    """The first 6 hex digits of an id, for names people read."""
    check_id(value)
    return value[2:8]


def _nfc(obj: Any) -> Any:
    if isinstance(obj, str):
        return unicodedata.normalize("NFC", obj)
    if isinstance(obj, dict):
        out: dict[Any, Any] = {}
        for k, v in obj.items():
            nk = _nfc(k)
            if nk in out:
                raise ValueError(f"keys collide after NFC normalisation: {nk!r}")
            out[nk] = _nfc(v)
        return out
    if isinstance(obj, (list, tuple)):
        return [_nfc(v) for v in obj]
    return obj


def canonical_json(obj: Any) -> str:
    """Canonical JSON (§1.4.3): NFC strings, sorted keys, no whitespace, no ASCII escapes, no NaN."""
    return json.dumps(_nfc(obj), sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False, allow_nan=False)


def canonical_bytes(obj: Any) -> bytes:
    return canonical_json(obj).encode("utf-8")


def derived_id(prefix: str, obj: Any) -> str:
    """Prefix plus the first 16 hex digits of the SHA-256 of the canonical JSON of ``obj``."""
    _check_prefix(prefix)
    return f"{prefix}_{hashlib.sha256(canonical_bytes(obj)).hexdigest()[:ID_HEX_LEN]}"


def derived_id_from_json(prefix: str, canonical: str) -> str:
    """As :func:`derived_id` for a canonical JSON string already in hand (must be canonical)."""
    _check_prefix(prefix)
    return f"{prefix}_{hashlib.sha256(canonical.encode('utf-8')).hexdigest()[:ID_HEX_LEN]}"


# ---------------------------------------------------------------------------
# Time (§1.3)
# ---------------------------------------------------------------------------

def utc_now() -> datetime:
    """Current time (UTC, aware). Module-level so tests can monkeypatch the clock."""
    return datetime.now(timezone.utc)


def iso_utc(dt: datetime) -> str:
    """Aware datetime -> ``2026-12-08T18:15:00.000Z`` (24 characters, fixed width)."""
    if dt.tzinfo is None:
        raise ValueError("naive datetime: pass a timezone-aware datetime")
    u = dt.astimezone(timezone.utc)
    return u.strftime("%Y-%m-%dT%H:%M:%S") + f".{u.microsecond // 1000:03d}Z"


def now_iso() -> str:
    return iso_utc(utc_now())


def parse_iso(text: str) -> datetime:
    """Parse an ISO-8601 instant with ``Z`` or an explicit offset; refuse one with no zone."""
    if not isinstance(text, str):
        raise ValueError(f"timestamp must be a string, not {type(text).__name__}")
    s = text.strip()
    if s.endswith(("Z", "z")):
        s = s[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(s)
    except ValueError:
        raise ValueError(f"not an ISO-8601 timestamp: {text!r}") from None
    if dt.tzinfo is None:
        raise ValueError(f"timestamp has no time zone (expected ...Z): {text!r}")
    return dt.astimezone(timezone.utc)


def check_instant(value: object) -> str:
    """Validate a stored ``_at`` value: exactly the 24-character form, and a real instant."""
    if not isinstance(value, str) or len(value) != INSTANT_LEN or not _INSTANT_RE.fullmatch(value):
        raise ValueError(f"not a 24-character UTC instant (YYYY-MM-DDTHH:MM:SS.mmmZ): {value!r}")
    try:
        parse_iso(value)
    except ValueError:
        raise ValueError(f"not a real instant: {value!r}") from None
    return value


def check_date(value: object) -> str:
    """Validate a stored ``_date`` value: ``YYYY-MM-DD`` and a real calendar date."""
    if not isinstance(value, str) or not _DATE_RE.fullmatch(value):
        raise ValueError(f"not a YYYY-MM-DD date: {value!r}")
    try:
        date.fromisoformat(value)
    except ValueError:
        raise ValueError(f"not a real date: {value!r}") from None
    return value


def day_name(dt: datetime) -> str:
    """``YYYYMMDD`` in UTC."""
    return dt.astimezone(timezone.utc).strftime("%Y%m%d")


def moment_name(dt: datetime) -> str:
    """``YYYYMMDD-HHMMSSZ`` in UTC."""
    return dt.astimezone(timezone.utc).strftime("%Y%m%d-%H%M%SZ")
