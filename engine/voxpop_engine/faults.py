"""Fault injection for the fake engine: text tokens, the ``fault`` field and crash points (SPEC §9.5, §9.6.6).

A test writes faults into a line's text as ``{{fault:<name>[@<at>][=<value>]}}``. ``strip_faults``
removes every token (before normalisation or anything else reads the text) and returns the clean
text plus the faults as ``{"name", "at", "value"}`` dicts with the catalogue defaults filled in.
``place_faults`` distributes them over the commands a work item causes (§9.5.2).
``CrashPoints`` implements ``VOXPOP_FAKE_CRASH_AT=<point>[#<n>]`` (§9.6.6). Standard library only.
"""
from __future__ import annotations

import os
import re
import signal
from dataclasses import dataclass
from typing import Any, Callable, Final, Mapping

TOKEN_RE: Final = re.compile(
    r"\{\{fault:([a-z][a-z0-9_]*)(?:@([a-z]+))?(?:=([0-9]+(?:\.[0-9]+)?))?\}\}")
MARKER: Final = "{{fault:"
CRASH_ENV: Final = "VOXPOP_FAKE_CRASH_AT"


class FaultError(ValueError):
    """A fault token or crash point is refused (``bad_request`` from the API, §9.5.1)."""

    code = "bad_request"


@dataclass(frozen=True)
class FaultSpec:
    name: str
    ats: tuple[str, ...]            # allowed stages; the first is the default
    kind: str | None = None         # None: takes no value; else float | int | fraction
    default: float | int | None = None   # None with a kind: no default ("for ever")

    @property
    def default_at(self) -> str:
        return self.ats[0]


def _s(name: str, ats: str | tuple[str, ...], kind: str | None = None,
       default: float | int | None = None) -> tuple[str, FaultSpec]:
    return name, FaultSpec(name, (ats,) if isinstance(ats, str) else ats, kind, default)


CATALOGUE: Final[Mapping[str, FaultSpec]] = dict([
    _s("garble", "generate", "int", 1),
    _s("truncate", "generate", "fraction", 0.6),
    _s("repeat", "generate", "int", 3),
    _s("insert", "generate", "int", 3),
    _s("gap", "generate", "float", 2.5),
    _s("silent", "generate"),
    _s("clip", "generate"),
    _s("hot", "generate", "peak", 1.6),
    _s("nan", "generate"),
    _s("oom", ("generate", "load")),
    _s("cuda", ("generate", "load", "prepare"), "fraction", 0.25),
    _s("crash", "generate", "fraction", 0.25),
    _s("load_fail", "load"),
    _s("voice_invalid", "prepare"),
    _s("voice_unknown", "generate"),
    _s("slow", "generate", "float", 20.0),
    _s("hang", "generate", "float", None),
    _s("fork", "generate", "float", 30.0),
    _s("unseeded", "generate"),
    _s("nondeterministic", "generate"),
    _s("mishear", "asr", "int", 1),
    _s("deaf", "asr"),
    _s("asr_fail", "asr"),
    _s("asr_slow", "asr", "float", 20.0),
    _s("asr_hang", "asr", "float", None),
])

ASR_FAULTS: Final = frozenset(n for n, s in CATALOGUE.items() if s.ats == ("asr",))
STAGES: Final = ("load", "prepare", "generate")


def _check_value(spec: FaultSpec, raw: str) -> float | int:
    if spec.kind is None:
        raise FaultError(f"fault '{spec.name}' takes no value")
    num = float(raw)
    if spec.kind == "int":
        if "." in raw or num < 1:
            raise FaultError(f"fault '{spec.name}' needs a whole number of 1 or more, got '{raw}'")
        return int(raw)
    if spec.kind == "fraction":
        if not 0 < num <= 1:
            raise FaultError(f"fault '{spec.name}' needs a fraction in (0, 1], got '{raw}'")
        return num
    if spec.kind == "peak":
        if num <= 1:
            raise FaultError(f"fault '{spec.name}' needs a peak above 1.0, got '{raw}'")
        return num
    if num <= 0:
        raise FaultError(f"fault '{spec.name}' needs a value above 0, got '{raw}'")
    return num


def parse_token(name: str, at: str | None, raw: str | None) -> dict[str, Any]:
    """One token's parts to a fault dict, defaults filled in; ``value`` is left out when none applies."""
    spec = CATALOGUE.get(name)
    if spec is None:
        raise FaultError(f"unknown fault '{name}'")
    if at is not None and at not in spec.ats:
        raise FaultError(f"fault '{name}' cannot be placed at '{at}' (allowed: {', '.join(spec.ats)})")
    fault: dict[str, Any] = {"name": name, "at": at or spec.default_at}
    value = _check_value(spec, raw) if raw is not None else spec.default
    if value is not None:
        fault["value"] = value
    return fault


def has_fault_token(text: str) -> bool:
    """True when the text contains ``{{fault:`` (real mode refuses such a text, §9.2)."""
    return MARKER in text


def strip_faults(text: str) -> tuple[str, list[dict[str, Any]]]:
    """Remove every fault token; return ``(clean_text, faults)`` in order of appearance.

    Raises FaultError for an unknown name, a malformed token (any ``{{fault:`` the grammar does not
    match) or a name given twice. Nothing but the tokens is changed in the text.
    """
    faults: list[dict[str, Any]] = []
    seen: set[str] = set()
    for m in TOKEN_RE.finditer(text):
        fault = parse_token(*m.groups())
        if fault["name"] in seen:
            raise FaultError(f"fault '{fault['name']}' given twice")
        seen.add(fault["name"])
        faults.append(fault)
    clean = TOKEN_RE.sub("", text)
    if MARKER in clean:
        raise FaultError("malformed fault token")
    return clean, faults


def normalise_faults(faults: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    """Validate a ``fault`` field set directly by a protocol test (§9.5.2); defaults filled in."""
    out: list[dict[str, Any]] = []
    for f in faults or []:
        if not isinstance(f, dict) or not isinstance(f.get("name"), str):
            raise FaultError("a fault needs a name")
        extra = set(f) - {"name", "at", "value"}
        if extra:
            raise FaultError(f"unknown fault field(s): {', '.join(sorted(extra))}")
        raw = f.get("value")
        if raw is not None and (isinstance(raw, bool) or not isinstance(raw, (int, float))):
            raise FaultError(f"fault '{f['name']}' value must be a number")
        out.append(parse_token(f["name"], f.get("at"), None if raw is None else repr(raw)))
    return out


def place_faults(faults: list[dict[str, Any]], *, model_loaded: bool = True) -> dict[str, list[dict[str, Any]]]:
    """Place faults by stage (§9.5.2): ``{"load": [...], "prepare": [...], "generate": [...]}``.

    ``at: load`` goes on the ``load`` command, or on ``tts.generate`` when the model is already
    loaded; ``at: prepare`` on ``voice.prepare``; ASR faults and everything else on ``tts.generate``.
    """
    placed: dict[str, list[dict[str, Any]]] = {s: [] for s in STAGES}
    for f in faults:
        at = f.get("at") or CATALOGUE[f["name"]].default_at
        if at == "load" and not model_loaded:
            stage = "load"
        elif at == "prepare":
            stage = "prepare"
        else:
            stage = "generate"
        placed[stage].append(f)
    return placed


# ---------------------------------------------------------------------------
# Crash points (§9.6.6)
# ---------------------------------------------------------------------------

CRASH_POINTS: set[str] = {"take.part_written", "take.file_placed",
                          "take.in_transaction", "take.committed"}
_POINT_RE = re.compile(r"^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)*$")


def register_crash_point(name: str) -> None:
    """A section adds a crash point by name when it needs one."""
    if not _POINT_RE.match(name):
        raise ValueError(f"bad crash point name {name!r}")
    CRASH_POINTS.add(name)


def parse_crash_spec(spec: str) -> tuple[str, int]:
    """``<point>[#<n>]`` to ``(point, n)``; an unknown point or a bad n raises FaultError."""
    point, sep, n_text = spec.partition("#")
    if point not in CRASH_POINTS:
        raise FaultError(f"unknown crash point '{point}' in {CRASH_ENV}")
    n = 1
    if sep:
        if not n_text.isascii() or not n_text.isdigit() or int(n_text) < 1:
            raise FaultError(f"bad count '{n_text}' in {CRASH_ENV}")
        n = int(n_text)
    return point, n


def _sigkill_self() -> None:
    os.kill(os.getpid(), signal.SIGKILL)


class CrashPoints:
    """Kills the process the n-th time the chosen point is reached. Inactive when unset."""

    def __init__(self, spec: str | None = None, *, kill: Callable[[], None] = _sigkill_self):
        self.point: str | None = None
        self.n = 1
        self.count = 0
        self._kill = kill
        if spec:
            self.point, self.n = parse_crash_spec(spec)

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None, **kw: Any) -> "CrashPoints":
        """Read ``VOXPOP_FAKE_CRASH_AT``; an unknown point raises FaultError (VP_ERROR ``startup``)."""
        return cls((os.environ if env is None else env).get(CRASH_ENV), **kw)

    def reach(self, point: str) -> None:
        if point not in CRASH_POINTS:
            raise FaultError(f"unknown crash point '{point}'")
        if point != self.point:
            return
        self.count += 1
        if self.count == self.n:
            self._kill()
