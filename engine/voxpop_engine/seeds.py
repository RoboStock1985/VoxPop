"""The per-take seed schedule (SPEC §17.7, §15.5, §8 ``ParamSpec.seed``).

    seed = lo + (u64 mod (hi - lo + 1))
    u64  = the first 8 bytes, big-endian, of SHA-256(UTF-8("<base_seed>:<key>:<attempt>"))

- ``lo``/``hi``: the engine's seed range from its ``ParamSpec`` (§8): ``{"min", "max"}`` inside
  [0, 2**32 - 1], or null for an engine that takes no seed. Such an engine still records the
  seed it was given (class ``seed_ignored``), so null means the full range.
- ``base_seed``: the project's (minted at creation, :func:`new_base_seed`), a Lab run's or the
  golden set's from its manifest, or :data:`PROBE_BASE_SEED` (0) for a probe.
- ``key``: the segment id, or a probe or Lab item key such as ``golden/g05``; ``smoke`` for the
  smoke test (:data:`SMOKE_KEY`).
- ``attempt``: 1 for the first render of the key, plus 1 for each NQ-driven re-render or
  "Perform again". An infrastructure re-dispatch of the same attempt reuses its seed (§10): the
  caller passes the same attempt and gets the same seed.

SHA-256, not ``hash()``: Python salts ``hash()`` per process, so a seed must not depend on it.
Standard library only, so any process (control, workers, tools) can import it.
"""
from __future__ import annotations

import hashlib
import secrets
from collections.abc import Mapping
from typing import Any, Final

SEED_MIN: Final = 0
SEED_MAX: Final = 2**32 - 1  # 4,294,967,295: fits numpy, SQLite and JavaScript (§8, §15.5)
PROBE_BASE_SEED: Final = 0
SMOKE_KEY: Final = "smoke"


def _check_int(name: str, value: Any, lo: int, hi: int | None = None) -> int:
    # bool is an int subclass; a True/False here is always a caller bug.
    if not isinstance(value, int) or isinstance(value, bool):
        raise TypeError(f"{name} must be an int, not {type(value).__name__}")
    if value < lo or (hi is not None and value > hi):
        upper = "" if hi is None else f"..{hi}"
        raise ValueError(f"{name} must be in {lo}{upper}, not {value}")
    return value


def check_seed_range(lo: int, hi: int) -> tuple[int, int]:
    """Validate an engine seed range: integers with SEED_MIN <= lo <= hi <= SEED_MAX."""
    _check_int("lo", lo, SEED_MIN, SEED_MAX)
    _check_int("hi", hi, SEED_MIN, SEED_MAX)
    if lo > hi:
        raise ValueError(f"empty seed range: lo {lo} > hi {hi}")
    return lo, hi


def seed_range(spec: Mapping[str, Any] | None) -> tuple[int, int]:
    """``(lo, hi)`` from a ``ParamSpec`` seed entry ``{"min": int, "max": int}`` or null.

    Null (the engine takes no seed) gives the full range: the take still records a seed.
    """
    if spec is None:
        return SEED_MIN, SEED_MAX
    if not isinstance(spec, Mapping) or set(spec) != {"min", "max"}:
        raise ValueError(f'a seed range is {{"min": int, "max": int}} or null, not {spec!r}')
    return check_seed_range(spec["min"], spec["max"])


def schedule_message(base_seed: int, key: str, attempt: int) -> bytes:
    """The hashed message: UTF-8 of ``"<base_seed>:<key>:<attempt>"`` (validated)."""
    _check_int("base_seed", base_seed, SEED_MIN, SEED_MAX)
    _check_int("attempt", attempt, 1)
    if not isinstance(key, str):
        raise TypeError(f"key must be a str, not {type(key).__name__}")
    if not key:
        raise ValueError("key must not be empty")
    # base_seed and attempt are decimal digits only, so a ':' inside the key stays unambiguous.
    return f"{base_seed}:{key}:{attempt}".encode("utf-8")


def schedule_u64(base_seed: int, key: str, attempt: int) -> int:
    """The first 8 bytes, big-endian, of the message's SHA-256: 0 <= u64 < 2**64."""
    digest = hashlib.sha256(schedule_message(base_seed, key, attempt)).digest()
    return int.from_bytes(digest[:8], "big")


def schedule_seed(base_seed: int, key: str, attempt: int,
                  lo: int = SEED_MIN, hi: int = SEED_MAX) -> int:
    """The seed for ``attempt`` of ``key`` under ``base_seed``, in the engine range [lo, hi]."""
    lo, hi = check_seed_range(lo, hi)
    return lo + schedule_u64(base_seed, key, attempt) % (hi - lo + 1)


def seed_for(base_seed: int, key: str, attempt: int,
             spec: Mapping[str, Any] | None = None) -> int:
    """:func:`schedule_seed` with the range taken from a ``ParamSpec`` seed entry (or null)."""
    lo, hi = seed_range(spec)
    return schedule_seed(base_seed, key, attempt, lo, hi)


def probe_seed(key: str, attempt: int = 1,
               spec: Mapping[str, Any] | None = None) -> int:
    """A probe's seed: base seed 0 (§17.7), e.g. ``probe_seed("golden/g05", 2)``."""
    return seed_for(PROBE_BASE_SEED, key, attempt, spec)


def new_base_seed() -> int:
    """A new project's base seed, minted once at creation: uniform in [0, 2**32 - 1] (§12)."""
    return secrets.randbelow(SEED_MAX + 1)
