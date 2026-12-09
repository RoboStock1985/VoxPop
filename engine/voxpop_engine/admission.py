"""VRAM and RAM budgets and admission (SPEC §10.7.1-§10.7.6).

Admission is the last check before a GPU command is sent. The arbiter runs it after acquiring the
lease, and after the guard where §10.8.1 requires one, so lease-sharing apps can't change the card
between the check and the command (§10.5.4).

Readings (§10.7.1)
    The whole card from WSL ``nvidia-smi`` (``gpu.DeviceMemory``; the fake device under
    ``--fake``), WSL's ``MemAvailable`` from ``/proc/meminfo`` (``SystemMemory``), and Windows'
    available memory from the launcher's report, sent about every 5 s (``WindowsMemory``). A GPU
    or WSL reading that fails refuses admission ("Can't read GPU memory: <reason>"). A missing
    Windows report, or one older than 30 s, is ``not_measurable``: recorded and shown, but it
    doesn't block.

Budgets (§10.7.2, §10.7.4)
    ``host_vram_mb`` = reserved + context (600 until measured). ``need_mb`` = max(registry guess,
    1.10 × measured peak). ``gen_increment_mb`` = the learned rise, or 1,024. ``ram_peak_mb`` =
    the measured ``VmHWM``, or 2 × weights + 2,048.

Rules (§10.7.3)
    ``load``      free + evictable >= need + 3,072; MemAvailable >= ram_peak + 4,096; Windows
                  available >= 2,048 (when measurable).
    ``generate``  ``voice.prepare``, ``tts.generate``, GPU ``asr.transcribe``:
                  free >= increment + 3,072.
    ``cpu_load``  the CPU ``nq`` worker's load: the RAM and Windows rules only (no lease, no VRAM).

A refusal (``Decision``) names every shortfall in plain words. It also lists the least recently
used idle models whose unloading would cover a VRAM shortfall (``evict``), and sets ``run_guard``
when VoxPop's own usage can't explain the shortfall. ``MemoryWait`` is the lane's
``waiting_memory`` episode: a re-check every 10 s and one ``memory_short`` notice per episode.

Also here:
- the out-of-GPU-memory policy (``OomTracker``, §10.7.5);
- possible spill and memory pressure (§10.7.6);
- the OOM killer's order (``OOM_SCORE_ADJ``, ``choom_argv``, §10.7.4).

A check blocks while it reads (the WSL ``nvidia-smi`` can take up to 5 s), so async callers run it
in a thread.
"""
from __future__ import annotations

import logging
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Any, Final, Literal, Protocol, TypeVar, runtime_checkable

from .gpu import Clock, DeviceMemory, GpuMemory, GpuReadings, SystemClock, Unreadable
from .guard import TRIGGER_OOM, TRIGGER_SHORTFALL
from .lease import instant

log = logging.getLogger(__name__)

_T = TypeVar("_T")

MIB: Final = 1024 * 1024

# VRAM per host and per model (§10.7.2)
BUDGET_MARGIN: Final = 1.10              # need = max(registry guess, 1.10 × measured peak)
DEFAULT_CONTEXT_MB: Final = 600          # a CUDA context, until the environment's first load
DEFAULT_GEN_INCREMENT_MB: Final = 1024   # a generation's rise, until learned

# Admission (§10.7.3)
VRAM_HEADROOM_MB: Final = 3072           # the minimum; Settings → Advanced may only raise it
RAM_HEADROOM_MB: Final = 4096            # likewise
WINDOWS_MIN_AVAILABLE_MB: Final = 2048   # Windows' available memory before a load (fixed)
RECHECK_S: Final = 10.0                  # a refused lane checks again this often
WINDOWS_REPORT_MAX_AGE_S: Final = 30.0   # an older launcher report is not_measurable
VRAM_HEADROOM_SETTING: Final = "vram_headroom_mb"
RAM_HEADROOM_SETTING: Final = "ram_headroom_mb"

# RAM (§10.7.4)
RAM_WEIGHT_PASSES: Final = 2             # weights pass through RAM on the way to the GPU, often twice
RAM_EXTRA_MB: Final = 2048
RAM_STEADY_AFTER_S: Final = 60.0         # a host's VmRSS this long after a load is its steady use

# Out of GPU memory (§10.7.5)
OOM_ITEMS_BEFORE_PAUSE: Final = 3
OOM_PAUSE_REASON: Final = "oom"

# Possible spill and memory pressure (§10.7.6)
SPILL_MIN_GENERATIONS: Final = 20
SPILL_RTF_FACTOR: Final = 2.0
SPILL_NOTICE_INTERVAL_S: Final = 3600.0  # at most one notice per model per hour
PRESSURE_FRACTION: Final = 0.90
MEMORY_PRESSURE: Final = "memory_pressure"
POSSIBLE_VRAM_SPILL: Final = "possible_vram_spill"

# Notices (§10.10.7)
NOTICE_MEMORY_SHORT: Final = "memory_short"
NOTICE_GPU_PAUSED: Final = "gpu_paused"

WAITING_MEMORY: Final = "waiting_memory"

# The rules and the commands they guard (§10.7.3)
Rule = Literal["load", "generate", "cpu_load"]
LOAD: Final = "load"
GENERATE: Final = "generate"
CPU_LOAD: Final = "cpu_load"
GENERATE_COMMANDS: Final = frozenset({"voice.prepare", "tts.generate", "asr.transcribe"})

Resource = Literal["vram", "ram", "windows"]
WindowsCheck = Literal["ok", "short", "not_measurable", "skipped"]

# The 1.10 margin and the 90% line, in whole numbers, so that 1.10 × 1,000 MiB is exactly 1,100.
_MARGIN_PER_10: Final = round(BUDGET_MARGIN * 10)
_PRESSURE_PER_100: Final = round(PRESSURE_FRACTION * 100)


def rule_for(command: str, *, gpu: bool = True) -> Rule | None:
    """The §10.7.3 rule that runs before ``command``, or None when admission doesn't run (unload,
    cancel, ping, shutdown, a CPU transcription). ``gpu`` is False for the CPU ``nq`` worker."""
    if command == "load":
        return LOAD if gpu else CPU_LOAD
    if gpu and command in GENERATE_COMMANDS:
        return GENERATE
    return None


def _mib(name: str, value: object) -> int:
    """A non-negative whole number of MiB. Anything else raises ValueError: a caller bug, not a
    GPU condition."""
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f"{name} must be a non-negative integer, got {value!r}")
    return value


def _ceil_div(a: int, b: int) -> int:
    return -(-a // b)


# ---------------------------------------------------------------------------
# Budgets (§10.7.2, §10.7.4)
# ---------------------------------------------------------------------------

def host_vram_mb(reserved_mb: int, context_mb: int | None = None) -> int:
    """A host's VRAM: torch's reservation as the host reports it (§8), plus its environment's CUDA
    context, which is 600 MiB until the environment's first load measures it."""
    context = DEFAULT_CONTEXT_MB if context_mb is None else _mib("context_mb", context_mb)
    return _mib("reserved_mb", reserved_mb) + context


def with_margin(peak_mb: int) -> int:
    """1.10 × ``peak_mb``, rounded up."""
    return _ceil_div(_mib("peak_mb", peak_mb) * _MARGIN_PER_10, 10)


def need_mb(guess_mb: int, measured_peak_mb: int | None = None) -> int:
    """A model's ``need_mb``: the larger of its registry guess (§14, §15) and 1.10 × its measured
    peak."""
    guess = _mib("guess_mb", guess_mb)
    return guess if measured_peak_mb is None else max(guess, with_margin(measured_peak_mb))


def gen_increment_mb(learned_mb: int | None = None) -> int:
    """A generation's ``gen_increment_mb``: the learned rise, or 1,024 until it's measured."""
    return DEFAULT_GEN_INCREMENT_MB if learned_mb is None else _mib("learned_mb", learned_mb)


def generation_rise_mb(reserved_before_mb: int, peak_mb: int) -> int:
    """One generation's rise, which the increment is learned from: the peak during it less the
    reservation before it. Never negative."""
    return max(0, _mib("peak_mb", peak_mb) - _mib("reserved_before_mb", reserved_before_mb))


def default_ram_peak_mb(weight_bytes: int) -> int:
    """``ram_peak_mb`` until measured: 2 × the model's weight bytes (from ``models/MANIFEST.json``)
    + 2,048 MiB. Weights pass through RAM on their way to the GPU, often twice."""
    if isinstance(weight_bytes, bool) or not isinstance(weight_bytes, int) or weight_bytes < 0:
        raise ValueError(f"weight_bytes must be a non-negative integer, got {weight_bytes!r}")
    return _ceil_div(RAM_WEIGHT_PASSES * weight_bytes, MIB) + RAM_EXTRA_MB


def ram_peak_mb(measured_mb: int | None, weight_bytes: int) -> int:
    """A model's ``ram_peak_mb``: its measured loading peak (``VmHWM``, kept in the perf store), or
    the default from its weights."""
    if measured_mb is None:
        return default_ram_peak_mb(weight_bytes)
    return _mib("measured_mb", measured_mb)


# ---------------------------------------------------------------------------
# Readings (§10.7.1, §10.7.3, §10.7.4)
# ---------------------------------------------------------------------------

@runtime_checkable
class SystemMemory(Protocol):
    """WSL's memory, for the RAM rule."""

    def mem_available_mb(self) -> int | Unreadable:
        """``MemAvailable`` in MiB, or ``Unreadable`` with the reason."""
        ...


def parse_meminfo(text: str) -> dict[str, int]:
    """``/proc/meminfo`` (or ``/proc/<pid>/status``) as {field: number}. The numbers are in kB
    where the line says so. Lines without a number are skipped."""
    out: dict[str, int] = {}
    for line in text.splitlines():
        name, sep, rest = line.partition(":")
        parts = rest.split()
        if sep and parts and parts[0].isdigit():
            out[name.strip()] = int(parts[0])
    return out


def _read_text(path: Path) -> str | Unreadable:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        return Unreadable(f"{path}: {exc.strerror or exc}")


class ProcMemInfo:
    """The real ``SystemMemory``: ``<proc_root>/meminfo``. Reading it starts no process. Under
    ``--fake`` it stays real: the fake device has no RAM (§9.6.1)."""

    def __init__(self, proc_root: Path = Path("/proc")) -> None:
        self.proc_root = Path(proc_root)

    def mem_available_mb(self) -> int | Unreadable:
        path = self.proc_root / "meminfo"
        text = _read_text(path)
        if isinstance(text, Unreadable):
            return text
        kb = parse_meminfo(text).get("MemAvailable")
        if kb is None:
            return Unreadable(f"{path} has no MemAvailable line")
        return kb // 1024   # rounded down: available memory is never overstated


@dataclass(frozen=True)
class ProcessMemory:
    """A host's RAM from ``/proc/<pid>/status``, in MiB rounded up (§10.7.4)."""

    peak_mb: int   # VmHWM: read right after a load, the loading peak (ram_peak_mb)
    rss_mb: int    # VmRSS: read RAM_STEADY_AFTER_S after a load, its steady use


def read_process_memory(pid: int, proc_root: Path = Path("/proc")) -> ProcessMemory | Unreadable:
    """A host's ``VmHWM`` and ``VmRSS``; ``Unreadable`` when it has gone or shows neither."""
    path = Path(proc_root) / str(pid) / "status"
    text = _read_text(path)
    if isinstance(text, Unreadable):
        return text
    fields = parse_meminfo(text)
    if "VmHWM" not in fields or "VmRSS" not in fields:
        return Unreadable(f"{path} has no VmHWM and VmRSS")
    return ProcessMemory(peak_mb=_ceil_div(fields["VmHWM"], 1024),
                         rss_mb=_ceil_div(fields["VmRSS"], 1024))


@dataclass(frozen=True)
class WindowsReading:
    """Windows' memory as the launcher last reported it. ``available_mb`` is ``win_free_ram_mb``,
    the available physical memory from ``GlobalMemoryStatusEx`` (§4, §6.6)."""

    state: Literal["ok", "not_measurable"]
    available_mb: int | None = None
    total_mb: int | None = None
    age_s: float | None = None
    reason: str | None = None   # why it's not_measurable


class WindowsMemory:
    """The launcher's memory report (``POST /api/v1/admin/host``, about every 5 s). With no report
    (dev, tests), or with one older than 30 s, the Windows check is ``not_measurable`` and doesn't
    block (§10.7.3)."""

    def __init__(self, clock: Clock | None = None, *,
                 max_age_s: float = WINDOWS_REPORT_MAX_AGE_S) -> None:
        self.clock = clock or SystemClock()
        self.max_age_s = max_age_s
        self._last: tuple[int, int, float] | None = None   # replaced whole, so readers need no lock

    def report(self, free_mb: int, total_mb: int) -> None:
        """Store the launcher's figures. Raises ValueError for anything but whole MiB (the route
        answers 400)."""
        self._last = (_mib("win_free_ram_mb", free_mb), _mib("win_total_ram_mb", total_mb),
                      self.clock.monotonic())

    def reading(self) -> WindowsReading:
        last = self._last
        if last is None:
            return WindowsReading("not_measurable", reason="no memory report from the launcher")
        free, total, at = last
        age = max(0.0, self.clock.monotonic() - at)
        if age > self.max_age_s:
            return WindowsReading("not_measurable", age_s=age,
                                  reason=f"the launcher's memory report is {age:.0f} s old")
        return WindowsReading("ok", available_mb=free, total_mb=total, age_s=age)


# ---------------------------------------------------------------------------
# Plain words (§18.8.3, §18.8.4)
# ---------------------------------------------------------------------------

def format_gb(mb: int) -> str:
    """MiB ÷ 1024 to one decimal, rounded half up, then " GB" ("14.2 GB")."""
    tenths = (mb * 10 * 2 + 1024) // (1024 * 2)   # floor(mb × 10 / 1024 + 0.5) in whole numbers
    return f"{tenths // 10:,}.{tenths % 10} GB"


def format_gb_short(mb: int) -> str:
    """A shortfall: rounded up to the next 0.1 GB, so a shortfall never reads "0.0 GB"."""
    tenths = _ceil_div(mb * 10, 1024)
    return f"{tenths // 10:,}.{tenths % 10} GB"


# ---------------------------------------------------------------------------
# The rules (§10.7.3)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Headroom:
    """The memory kept spare on top of a need. Settings → Advanced may raise either value. A value
    below the minimum (PLAN §6 Rule 3) is raised to the minimum and logged."""

    vram_mb: int = VRAM_HEADROOM_MB
    ram_mb: int = RAM_HEADROOM_MB

    def __post_init__(self) -> None:
        for name, minimum in (("vram_mb", VRAM_HEADROOM_MB), ("ram_mb", RAM_HEADROOM_MB)):
            value = _mib(name, getattr(self, name))
            if value < minimum:
                log.warning("%s headroom %d MiB is below the minimum; using %d MiB",
                            name.split("_")[0].upper(), value, minimum)
                object.__setattr__(self, name, minimum)

    @classmethod
    def from_settings(cls, settings: Mapping[str, Any]) -> Headroom:
        """From the settings keys ``vram_headroom_mb`` and ``ram_headroom_mb``. A key that is
        missing reads as its minimum."""
        return cls(vram_mb=settings.get(VRAM_HEADROOM_SETTING, VRAM_HEADROOM_MB),
                   ram_mb=settings.get(RAM_HEADROOM_SETTING, RAM_HEADROOM_MB))


@dataclass(frozen=True)
class IdleModel:
    """One of VoxPop's loaded models that no command is using: a candidate to unload."""

    key: str
    vram_mb: int
    last_used: float   # monotonic time of its last use; the least recently used goes first


@dataclass(frozen=True)
class Shortfall:
    """One check that failed."""

    resource: Resource
    need_mb: int           # the model's need, the increment, the RAM peak, or Windows' 2,048
    headroom_mb: int       # kept spare on top of it (none for Windows)
    available_mb: int      # free (+ evictable), MemAvailable, or Windows' available memory
    evictable_mb: int = 0  # the part of available_mb that a load's own evictions free

    @property
    def required_mb(self) -> int:
        return self.need_mb + self.headroom_mb

    @property
    def short_mb(self) -> int:
        return self.required_mb - self.available_mb


@dataclass(frozen=True)
class Decision:
    """One admission check's outcome.

    ``message`` is the lane's plain words ("" when admitted). ``detail`` is the sentence for the
    notice and the GPU popover. ``shortfalls`` lists every check that failed, VRAM first, and
    ``unreadable`` every reading that failed. ``evict`` lists the least recently used idle models
    whose unloading would cover the VRAM shortfall; it is empty when unloading them all wouldn't.
    ``run_guard`` is set when VoxPop's own usage doesn't explain the VRAM shortfall (§10.8.1)."""

    rule: Rule
    admitted: bool
    message: str = ""
    detail: str = ""
    shortfalls: tuple[Shortfall, ...] = ()
    unreadable: tuple[str, ...] = ()
    free_mb: int | None = None             # the card's free memory, when read
    need_mb: int | None = None             # the VRAM need: the model's need, or the increment
    mem_available_mb: int | None = None    # WSL's MemAvailable, when read
    windows: WindowsCheck = "skipped"
    windows_reason: str | None = None      # why the Windows check is not_measurable
    evict: tuple[IdleModel, ...] = ()
    run_guard: bool = False

    @property
    def guard_trigger(self) -> str | None:
        return TRIGGER_SHORTFALL if self.run_guard else None

    def shortfall(self, resource: Resource) -> Shortfall | None:
        return next((s for s in self.shortfalls if s.resource == resource), None)

    def lease_log(self) -> dict[str, Any]:
        """The lease log line's ``admission`` object (§10.10.4). It records a Windows check that is
        short or ``not_measurable``, and the reason for a refusal."""
        out: dict[str, Any] = {"free_mb": self.free_mb, "need_mb": self.need_mb}
        if self.windows in ("short", "not_measurable"):
            out["windows"] = self.windows
            if self.windows_reason:
                out["windows_reason"] = self.windows_reason
        if not self.admitted:
            out["refused"] = self.message
        return out


def plan_eviction(short_mb: int, idle: Iterable[IdleModel]) -> tuple[IdleModel, ...]:
    """The least recently used idle models whose VRAM together covers ``short_mb``. Empty when
    nothing is short, or when unloading every idle model wouldn't cover it: then nothing is
    unloaded (§10.7.3)."""
    if short_mb <= 0:
        return ()
    chosen: list[IdleModel] = []
    total = 0
    for model in sorted(idle, key=lambda m: (m.last_used, m.key)):
        chosen.append(model)
        total += model.vram_mb
        if total >= short_mb:
            return tuple(chosen)
    return ()


def _vram_check(device: GpuMemory | Unreadable, need: int, headroom: int, evictable: int
                ) -> tuple[int | None, Shortfall | None, str | None]:
    if isinstance(device, Unreadable):
        return None, None, f"Can't read GPU memory: {device.reason}"
    free = int(device["free_mb"])
    if free + evictable >= need + headroom:
        return free, None, None
    return free, Shortfall("vram", need, headroom, free + evictable, evictable), None


def _ram_check(mem_available: int | Unreadable, peak: int, headroom: int
               ) -> tuple[int | None, Shortfall | None, str | None]:
    if isinstance(mem_available, Unreadable):
        return None, None, f"Can't read WSL memory: {mem_available.reason}"
    available = int(mem_available)
    if available >= peak + headroom:
        return available, None, None
    return available, Shortfall("ram", peak, headroom, available), None


def _windows_check(windows: WindowsReading | None
                   ) -> tuple[WindowsCheck, str | None, Shortfall | None]:
    if windows is None or windows.state != "ok" or windows.available_mb is None:
        reason = windows.reason if windows is not None else "no memory report from the launcher"
        return "not_measurable", reason, None
    if windows.available_mb >= WINDOWS_MIN_AVAILABLE_MB:
        return "ok", None, None
    return "short", None, Shortfall("windows", WINDOWS_MIN_AVAILABLE_MB, 0, windows.available_mb)


def _short_message(s: Shortfall) -> str:
    what = "GPU memory" if s.resource == "vram" else "memory"
    return f"Waiting for {what} · {format_gb_short(s.short_mb)} short"


def _detail(s: Shortfall, rule: Rule, engine: str) -> str:
    if s.resource == "vram" and rule == GENERATE:
        return (f"Generating with {engine} needs about {format_gb(s.need_mb)} more with "
                f"{format_gb(s.headroom_mb)} kept spare, and {format_gb(s.available_mb)} is free.")
    if s.resource == "vram":
        text = (f"Starting {engine} needs {format_gb(s.need_mb)} with {format_gb(s.headroom_mb)} "
                f"kept spare, and {format_gb(s.available_mb - s.evictable_mb)} is free")
        if s.evictable_mb:
            text += f", plus {format_gb(s.evictable_mb)} from the idle models it unloads"
        return text + "."
    if s.resource == "ram":
        return (f"Starting {engine} needs {format_gb(s.need_mb)} of WSL memory with "
                f"{format_gb(s.headroom_mb)} kept spare, and {format_gb(s.available_mb)} is "
                f"available.")
    return (f"Starting {engine} needs {format_gb(s.need_mb)} of Windows memory available, and "
            f"Windows has {format_gb(s.available_mb)}.")


def _decide(rule: Rule, engine: str, problems: list[tuple[str, Shortfall | None]], *,
            free_mb: int | None = None, need: int | None = None,
            mem_available_mb: int | None = None, windows: WindowsCheck = "skipped",
            windows_reason: str | None = None, idle: Iterable[IdleModel] = (),
            own_mb: int = 0, evictable_mb: int = 0) -> Decision:
    """Build the decision. ``problems`` holds the failed checks in check order: an unreadable
    reading's message (with no shortfall), or "" with a shortfall."""
    shortfalls = tuple(s for _, s in problems if s is not None)
    unreadable = tuple(m for m, s in problems if s is None)
    if not problems:
        return Decision(rule, True, free_mb=free_mb, need_mb=need,
                        mem_available_mb=mem_available_mb, windows=windows,
                        windows_reason=windows_reason)
    first_message, first = problems[0]
    message = first_message if first is None else _short_message(first)
    detail = first_message if first is None else _detail(first, rule, engine)
    evict: tuple[IdleModel, ...] = ()
    run_guard = False
    vram = next((s for s in shortfalls if s.resource == "vram"), None)
    if vram is not None:
        idle = tuple(idle)
        evict = plan_eviction(vram.short_mb, idle)
        # VoxPop's own memory that isn't already counted as free: if the shortfall fits inside
        # it, VoxPop's own models explain it; otherwise another app (or the desktop) may be
        # growing, so the guard runs.
        own_other = max(_mib("own_mb", own_mb) - evictable_mb, sum(m.vram_mb for m in idle))
        run_guard = vram.short_mb > own_other
    return Decision(rule, False, message, detail, shortfalls, unreadable, free_mb=free_mb,
                    need_mb=need, mem_available_mb=mem_available_mb, windows=windows,
                    windows_reason=windows_reason, evict=evict, run_guard=run_guard)


def admit_load(device: GpuMemory | Unreadable, mem_available: int | Unreadable,
               windows: WindowsReading | None, *, need_mb: int, ram_peak_mb: int,
               evictable_mb: int = 0, idle: Iterable[IdleModel] = (), own_mb: int = 0,
               engine: str = "the model", headroom: Headroom | None = None) -> Decision:
    """The ``load`` rule, over readings already taken.

    ``evictable_mb`` is the VRAM of the idle models this load evicts (the command's ``evict``).
    ``idle`` lists VoxPop's other idle models, the candidates to unload first. ``own_mb`` is the
    VRAM of all VoxPop's hosts (``host_vram_mb`` summed)."""
    headroom = headroom or Headroom()
    need = _mib("need_mb", need_mb)
    peak = _mib("ram_peak_mb", ram_peak_mb)
    evictable = _mib("evictable_mb", evictable_mb)
    problems: list[tuple[str, Shortfall | None]] = []
    free, vram, unreadable = _vram_check(device, need, headroom.vram_mb, evictable)
    if unreadable or vram:
        problems.append((unreadable or "", vram))
    available, ram, unreadable = _ram_check(mem_available, peak, headroom.ram_mb)
    if unreadable or ram:
        problems.append((unreadable or "", ram))
    win_state, win_reason, win = _windows_check(windows)
    if win:
        problems.append(("", win))
    return _decide(LOAD, engine, problems, free_mb=free, need=need, mem_available_mb=available,
                   windows=win_state, windows_reason=win_reason, idle=idle, own_mb=own_mb,
                   evictable_mb=evictable)


def admit_generate(device: GpuMemory | Unreadable, *,
                   gen_increment_mb: int = DEFAULT_GEN_INCREMENT_MB,
                   idle: Iterable[IdleModel] = (), own_mb: int = 0, engine: str = "the model",
                   headroom: Headroom | None = None) -> Decision:
    """The ``generate`` rule (``voice.prepare``, ``tts.generate``, GPU ``asr.transcribe``): VRAM
    only. ``idle`` must not include the model the command uses."""
    headroom = headroom or Headroom()
    need = _mib("gen_increment_mb", gen_increment_mb)
    free, vram, unreadable = _vram_check(device, need, headroom.vram_mb, 0)
    problems: list[tuple[str, Shortfall | None]] = []
    if unreadable or vram:
        problems.append((unreadable or "", vram))
    return _decide(GENERATE, engine, problems, free_mb=free, need=need, idle=idle, own_mb=own_mb)


def admit_cpu_load(mem_available: int | Unreadable, windows: WindowsReading | None, *,
                   ram_peak_mb: int, engine: str = "the model",
                   headroom: Headroom | None = None) -> Decision:
    """The CPU ``nq`` worker's load: the RAM and Windows rules only. It has no lease and no VRAM."""
    headroom = headroom or Headroom()
    peak = _mib("ram_peak_mb", ram_peak_mb)
    problems: list[tuple[str, Shortfall | None]] = []
    available, ram, unreadable = _ram_check(mem_available, peak, headroom.ram_mb)
    if unreadable or ram:
        problems.append((unreadable or "", ram))
    win_state, win_reason, win = _windows_check(windows)
    if win:
        problems.append(("", win))
    return _decide(CPU_LOAD, engine, problems, mem_available_mb=available, windows=win_state,
                   windows_reason=win_reason)


def _guarded_read(what: str, read: Callable[[], _T]) -> _T | Unreadable:
    """A reading that raised, against its contract, still refuses with a reason. A skipped check
    is never silent (§0 rule 3)."""
    try:
        return read()
    except Exception as exc:   # noqa: BLE001 - any failure is a failed reading
        log.warning("Reading %s raised: %r", what, exc)
        return Unreadable(f"{type(exc).__name__}: {exc}")


class Admission:
    """The §10.7.3 checks over live readings. Under ``--fake`` the engine passes the fake device's
    ``DeviceMemory`` (``gpu.readings_for``). Each check reads only what its rule needs: a CPU load
    never queries the card, and a generation never reads RAM."""

    def __init__(self, device: DeviceMemory, *, system: SystemMemory | None = None,
                 windows: WindowsMemory | None = None, clock: Clock | None = None,
                 headroom: Headroom | None = None) -> None:
        self.clock = clock or SystemClock()
        self.device = device
        self.system = system if system is not None else ProcMemInfo()
        self.windows = windows if windows is not None else WindowsMemory(self.clock)
        self.headroom = headroom or Headroom()

    @classmethod
    def from_readings(cls, readings: GpuReadings, **kwargs: Any) -> Admission:
        return cls(readings.device, clock=readings.clock, **kwargs)

    def _device(self) -> GpuMemory | Unreadable:
        return _guarded_read("GPU memory", self.device.read)

    def _mem_available(self) -> int | Unreadable:
        return _guarded_read("WSL memory", self.system.mem_available_mb)

    def check_load(self, *, need_mb: int, ram_peak_mb: int, evictable_mb: int = 0,
                   idle: Iterable[IdleModel] = (), own_mb: int = 0,
                   engine: str = "the model") -> Decision:
        return admit_load(self._device(), self._mem_available(), self.windows.reading(),
                          need_mb=need_mb, ram_peak_mb=ram_peak_mb, evictable_mb=evictable_mb,
                          idle=idle, own_mb=own_mb, engine=engine, headroom=self.headroom)

    def check_generate(self, *, gen_increment_mb: int = DEFAULT_GEN_INCREMENT_MB,
                       idle: Iterable[IdleModel] = (), own_mb: int = 0,
                       engine: str = "the model") -> Decision:
        return admit_generate(self._device(), gen_increment_mb=gen_increment_mb, idle=idle,
                              own_mb=own_mb, engine=engine, headroom=self.headroom)

    def check_cpu_load(self, *, ram_peak_mb: int, engine: str = "the model") -> Decision:
        return admit_cpu_load(self._mem_available(), self.windows.reading(),
                              ram_peak_mb=ram_peak_mb, engine=engine, headroom=self.headroom)


# ---------------------------------------------------------------------------
# The waiting_memory episode (§10.7.1, §10.7.3)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class WaitStep:
    """What the lane does after a refusal: release the lease, show ``message``, unload ``evict``,
    run the guard if ``run_guard``, and check again at ``retry_at`` (monotonic)."""

    message: str
    retry_at: float
    notice: dict[str, Any] | None   # the episode's one memory_short notice, else None
    evict: tuple[IdleModel, ...]
    run_guard: bool                 # at most once per episode


class MemoryWait:
    """The lane's ``waiting_memory`` episode. It starts at the first refusal and ends when
    admission passes or the owner cancels the wait. Each refusal sets the next check
    ``recheck_s`` later. The fake engine passes ``fake_device.scaled(RECHECK_S)``, since this is a
    §10 safety timer (§9.6.5). Only the episode's first refusal raises a notice."""

    def __init__(self, clock: Clock | None = None, *, recheck_s: float = RECHECK_S) -> None:
        if not recheck_s > 0:
            raise ValueError(f"recheck_s must be positive, got {recheck_s!r}")
        self.clock = clock or SystemClock()
        self.recheck_s = recheck_s
        self.active = False
        self.since: float | None = None       # wall clock, for the GPU status
        self.message: str | None = None
        self.detail: str | None = None
        self.retry_at: float | None = None    # monotonic
        self.refusals = 0
        self._retry_at_wall: float | None = None
        self._guarded = False

    def refused(self, decision: Decision) -> WaitStep:
        if decision.admitted:
            raise ValueError("MemoryWait.refused() takes a refusal")
        first = not self.active
        if first:
            self.active = True
            self.since = self.clock.time()
        self.refusals += 1
        self.message = decision.message
        self.detail = decision.detail or decision.message
        self.retry_at = self.clock.monotonic() + self.recheck_s
        self._retry_at_wall = self.clock.time() + self.recheck_s
        run_guard = decision.run_guard and not self._guarded
        self._guarded = self._guarded or run_guard
        notice = ({"level": "info", "code": NOTICE_MEMORY_SHORT, "message": self.detail}
                  if first else None)
        return WaitStep(decision.message, self.retry_at, notice, decision.evict, run_guard)

    def due(self) -> bool:
        """True when a re-check is due."""
        return (self.active and self.retry_at is not None
                and self.clock.monotonic() >= self.retry_at)

    def end(self) -> bool:
        """Admission passed, or the wait was cancelled: the episode ends. Returns True if one was
        open."""
        was_active = self.active
        self.active = False
        self.since = self.message = self.detail = self.retry_at = self._retry_at_wall = None
        self.refusals = 0
        self._guarded = False
        return was_active

    def status(self) -> dict[str, Any] | None:
        """The GPU status's lane fields while waiting (§10.5.6), else None."""
        if not self.active or self.since is None:
            return None
        return {"state": WAITING_MEMORY, "message": self.message, "since": instant(self.since),
                "retry_at": instant(self._retry_at_wall)}


# ---------------------------------------------------------------------------
# Out of GPU memory (§10.7.5)
# ---------------------------------------------------------------------------

def oom_message(need_mb: int | None = None, free_mb: int | None = None) -> str:
    """ "Out of GPU memory: needs about <x> GB, <y> GB free", leaving out a figure not known."""
    parts = []
    if need_mb is not None:
        parts.append(f"needs about {format_gb(_mib('need_mb', need_mb))}")
    if free_mb is not None:
        parts.append(f"{format_gb(_mib('free_mb', free_mb))} free")
    return "Out of GPU memory" + (": " + ", ".join(parts) if parts else "")


def oom_eviction(idle: Iterable[IdleModel], *, need_mb: int | None = None,
                 free_mb: int | None = None,
                 headroom_mb: int = VRAM_HEADROOM_MB) -> tuple[IdleModel, ...]:
    """The idle models to unload before retrying a command that ran out of memory, least recently
    used first. With the need and the free memory known, these are the fewest that cover
    need + headroom - free. Otherwise, or when no subset covers it, all of them: the retry is the
    command's only one."""
    ordered = tuple(sorted(idle, key=lambda m: (m.last_used, m.key)))
    if need_mb is not None and free_mb is not None:
        short = _mib("need_mb", need_mb) + _mib("headroom_mb", headroom_mb) - _mib("free_mb", free_mb)
        if short <= 0:
            return ()
        return plan_eviction(short, ordered) or ordered
    return ordered


@dataclass(frozen=True)
class OomStep:
    """What the arbiter does with an ``oom`` error.

    ``retry``: the host has already freed memory inside the section; unload VoxPop's least
    recently used idle models (``oom_eviction``) and send the command once more, as a new section.
    ``fail``: fail the work item with ``message`` and run the guard (``guard_trigger``). If
    ``pause_lane`` is set, pause the lane with reason ``oom`` and publish ``notice``."""

    action: Literal["retry", "fail"]
    message: str | None = None
    run_guard: bool = False
    pause_lane: bool = False
    notice: dict[str, Any] | None = None

    @property
    def guard_trigger(self) -> str | None:
        return TRIGGER_OOM if self.run_guard else None


class OomTracker:
    """§10.7.5 across the lane's work items. A work item's first ``oom`` is retried once; its
    second fails the item. Three work items failing with ``oom`` in a row pause the lane. Any other
    outcome breaks the run, and so does resuming the lane. An ``oom`` is never an incident."""

    def __init__(self, limit: int = OOM_ITEMS_BEFORE_PAUSE) -> None:
        if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1:
            raise ValueError(f"limit must be a positive integer, got {limit!r}")
        self.limit = limit
        self.streak = 0
        self._retried: set[str] = set()

    def on_oom(self, work_item_id: str, *, need_mb: int | None = None,
               free_mb: int | None = None) -> OomStep:
        if work_item_id not in self._retried:
            self._retried.add(work_item_id)
            return OomStep("retry")
        self._retried.discard(work_item_id)
        self.streak += 1
        pause = self.streak >= self.limit
        notice = None
        if pause:
            notice = {"level": "warn", "code": NOTICE_GPU_PAUSED,
                      "message": (f"GPU work paused: {self.streak} work items in a row ran out of "
                                  f"GPU memory. Resume when the card has room.")}
        return OomStep("fail", oom_message(need_mb, free_mb), run_guard=True, pause_lane=pause,
                       notice=notice)

    def on_outcome(self, work_item_id: str) -> None:
        """Record any other end of a work item: it finished, or failed for another reason."""
        self._retried.discard(work_item_id)
        self.streak = 0

    def on_resume(self) -> None:
        """The owner resumed the lane: the run starts again from zero."""
        self.streak = 0


# ---------------------------------------------------------------------------
# Possible spill and memory pressure (§10.7.6)
# ---------------------------------------------------------------------------

def possible_spill(rtf: float, median_rtf: float | None, generations: int) -> bool:
    """A generation is a possible VRAM spill when its (model, voice) pair already has at least 20
    generations and its real-time factor is more than 2.0 × the pair's median (the perf store's
    ``rtf`` median, taken before this generation is added)."""
    return (generations >= SPILL_MIN_GENERATIONS and median_rtf is not None and median_rtf > 0
            and rtf > SPILL_RTF_FACTOR * median_rtf)


@dataclass(frozen=True)
class SpillCheck:
    flagged: bool                   # possible_vram_spill on the telemetry and the rolling record
    notice: dict[str, Any] | None   # at most one per model per hour


class SpillWatch:
    """Flags possible spills and limits their notices to one per model per hour. It's not an
    incident, and nothing is retried for it."""

    def __init__(self, clock: Clock | None = None, *,
                 interval_s: float = SPILL_NOTICE_INTERVAL_S) -> None:
        self.clock = clock or SystemClock()
        self.interval_s = interval_s
        self._last_notice: dict[str, float] = {}

    def check(self, model_key: str, rtf: float, median_rtf: float | None, generations: int, *,
              label: str | None = None) -> SpillCheck:
        if not possible_spill(rtf, median_rtf, generations):
            return SpillCheck(False, None)
        now = self.clock.monotonic()
        last = self._last_notice.get(model_key)
        if last is not None and now - last < self.interval_s:
            return SpillCheck(True, None)
        self._last_notice[model_key] = now
        factor = rtf / median_rtf if median_rtf else 0.0
        message = (f"{label or model_key} generated {factor:.1f}× slower than usual. The GPU may "
                   f"be spilling into system memory; nothing was retried.")
        return SpillCheck(True, {"level": "info", "code": POSSIBLE_VRAM_SPILL, "message": message})


def memory_pressure(reading: GpuMemory | Unreadable | None) -> bool:
    """A device incident is tagged ``memory_pressure`` when the last device reading before
    detection used more than 90% of ``total_mb``. No reading means no tag."""
    if not isinstance(reading, Mapping):
        return False
    total, used = reading.get("total_mb"), reading.get("used_mb")
    if not isinstance(total, int) or not isinstance(used, int) or total <= 0:
        return False
    return used * 100 > total * _PRESSURE_PER_100


# ---------------------------------------------------------------------------
# The OOM killer's order (§10.7.4)
# ---------------------------------------------------------------------------

#: ``oom_score_adj`` by process. Expendable helpers raise their own, so the kernel kills them
#: before a GPU host (PLAN §6 Rule 3).
OOM_SCORE_ADJ: Final[Mapping[str, int]] = MappingProxyType({
    "engine": 0, "gpu_host": 0,      # unchanged
    "nq_cpu": 500,                   # writes /proc/self/oom_score_adj at start-up
    "lab_scorer": 600,               # M4+, the same way
    "ffmpeg": 700, "deepfilternet": 700,   # started through choom (DeepFilterNet3 is M3)
    "compile": 800,                  # compile and JIT jobs, M4+, through choom
})
CHOOM: Final = "/usr/bin/choom"


def _adj(adj: int) -> int:
    if isinstance(adj, bool) or not isinstance(adj, int) or not 0 <= adj <= 1000:
        raise ValueError(f"oom_score_adj must be an integer from 0 to 1000, got {adj!r}")
    return adj


def choom_argv(argv: Sequence[str], adj: int) -> list[str]:
    """``argv`` started through ``choom`` (util-linux) with its ``oom_score_adj`` set to ``adj``."""
    return [CHOOM, "-n", str(_adj(adj)), "--", *argv]


def raise_oom_score_adj(adj: int, *, proc_root: Path = Path("/proc")) -> bool:
    """Raise this process's ``oom_score_adj`` to ``adj``; the ``nq`` worker passes 500 at start-up.
    It never lowers the value: lowering needs a privilege, and it would undo the order. Returns
    True when written. A failure is logged and returns False; the process carries on unchanged."""
    path = Path(proc_root) / "self" / "oom_score_adj"
    adj = _adj(adj)
    try:
        current = int(path.read_text().strip())
        if adj <= current:
            return False
        path.write_text(f"{adj}\n")
    except (OSError, ValueError) as exc:
        log.warning("Couldn't raise oom_score_adj to %d: %s", adj, exc)
        return False
    return True
