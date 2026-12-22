"""Worker protocol v1: framing, commands, events, errors and exit codes (SPEC §8.4-§8.9, §8.11.3, §8.12).

A worker-side module (§8.15): standard library only, plus the registry and the two stdlib-only
helpers the worker side shares with the engine (``ids`` through the registry, ``redact``). A host
uses it to read commands and write events; the engine's worker client uses the same code to write
commands and read events, so the two sides cannot disagree about the wire format.

- Framing (§8.4): :func:`read_lines` reads a raw fd with ``os.read`` (lesson P4) and turns a line
  over 1 MiB into ``None``; :func:`encode_line` and :class:`ProtocolWriter` write one compact UTF-8
  JSON object per line; :func:`loads_line` is the strict decoder both directions use.
- Commands (§8.7): :class:`CommandParser` refuses with ``bad_request`` everything §8.4 lists
  (invalid UTF-8 or JSON, a non-object, an unknown ``cmd``, a missing, malformed or reused
  ``req_id``, an unknown field, a wrong type) and, in real mode, any ``fault``. It checks each
  command against the host's registry entries, and ``params`` with ParamSpec v1 (§8.6).
- Events (§8.8, §8.9.3): one builder per event; :func:`event_problems` checks their shapes.
- Errors (§8.12.1, §8.12.3): :class:`HostError` and :func:`classify_exception`.
- Exit codes (§8.11.3), ``code_sha256`` (§8.5, §8.15), and the client's ``ready`` checks (§8.5).

The host side (§8.3, §8.7.6-§8.7.8, §8.10, §8.11), at the end of this module:
- Start-up hardening (§8.3, §10.3.3, §10.4.5): :func:`start_host` runs steps 1-7 in order
  (socket guard, :func:`claim_stdout`, :class:`HostSignals`, :func:`arm_parent_death_signal`
  with SIGTERM, :func:`parent_is_gone` → exit 3, :func:`check_lease_fd` and
  :func:`protect_lease_fd`, :func:`write_oom_score_adj`); a failed check sends a fatal
  ``internal`` error and exits 1.
- :class:`HostLease`: the lease fd inside a host. The engine holds the lease through the same
  open file description for a section (§10.3.2), so a section's ``LOCK_EX`` is a no-op; when it
  isn't held there the host waits as §10.3.4 says (§8.10 item 4). A host never calls ``LOCK_UN``.
- :class:`HostLoop`: a reader thread that answers ``ping`` and ``cancel`` at once and queues the
  rest, and a main thread that runs one command at a time through a :class:`HostBackend`, with
  every cancel case of §8.11.1, a synchronise point before each terminal event of a section, and
  the drain (§8.11.4, exit 4) that takes ``LOCK_EX`` and never ``LOCK_UN``.
"""
from __future__ import annotations

import collections
import faulthandler
import fcntl
import functools
import hashlib
import io
import json
import math
import os
import re
import signal
import stat
import sys
import threading
import time
import traceback
import unicodedata
from collections.abc import Callable, Iterable, Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import IO, Any, Final, NoReturn

from . import lease, registry
from .redact import redact_text

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

PROTOCOL_VERSION: Final = 1
MAX_LINE_BYTES: Final = 1 << 20          # §8.4: 1 MiB per line, either way; the newline not counted
READ_CHUNK_BYTES: Final = 65536
MESSAGE_MAX_CHARS: Final = 1000          # §8.8 rule 3
STDERR_TAIL_LINES: Final = 20            # §8.4 (the sister app's STDERR_TAIL_LINES)
PROGRESS_MAX_HZ: Final = 10.0            # §8.8 rule 2
FAULT_TOKEN_MARK: Final = "{{fault:"     # §9.5.1: never reaches a host's text

REQ_ID_RE: Final = re.compile(r"[a-z0-9_.:-]{1,64}")      # §1.2.3; always used with fullmatch
VOICE_KEY_RE: Final = REQ_ID_RE                            # the engine's `<voice id>:<16 hex>`
_FAULT_NAME_RE: Final = re.compile(r"[a-z][a-z0-9_]*")
_FAULT_AT_RE: Final = re.compile(r"[a-z]+")
_BCP47_RE: Final = re.compile(r"[a-z]{2,3}(?:-[A-Za-z0-9]{1,8})*")
_ISO639_1_RE: Final = re.compile(r"[a-z]{2}")
_HEX64_RE: Final = re.compile(r"[0-9a-f]{64}")
_TEXT_CONTROL_RE: Final = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f]")   # Cc except \t and \n
_ANY_CONTROL_RE: Final = re.compile(r"[\x00-\x1f\x7f-\x9f]")
_SURROGATE_RE: Final = re.compile("[\ud800-\udfff]")
_JSON_WS: Final = " \t\r\n"

# §8.11.3 exit codes
EXIT_OK: Final = 0
EXIT_STARTUP_FAILED: Final = 1
EXIT_FATAL_CUDA: Final = 2
EXIT_ORPHANED: Final = 3
EXIT_DRAINED: Final = 4
EXIT_SELFCHECK_FAILED: Final = 5
EXIT_NAMES: Final[dict[int, str]] = {
    EXIT_OK: "EXIT_OK", EXIT_STARTUP_FAILED: "EXIT_STARTUP_FAILED",
    EXIT_FATAL_CUDA: "EXIT_FATAL_CUDA", EXIT_ORPHANED: "EXIT_ORPHANED",
    EXIT_DRAINED: "EXIT_DRAINED", EXIT_SELFCHECK_FAILED: "EXIT_SELFCHECK_FAILED",
}

# §8.7 commands
COMMANDS: Final = ("load", "unload", "voice.prepare", "tts.generate", "asr.transcribe",
                   "cancel", "ping", "shutdown")
COMMAND_TASKS: Final[dict[str, str | None]] = {
    "load": None, "unload": None, "voice.prepare": "tts", "tts.generate": "tts",
    "asr.transcribe": "asr", "cancel": None, "ping": None, "shutdown": None,
}
READER_COMMANDS: Final = frozenset({"cancel", "ping"})        # answered by the reader thread at once
LEASED_COMMANDS: Final = frozenset({"load", "unload", "voice.prepare", "tts.generate",
                                    "asr.transcribe"})        # may carry lease_wait_s
CANCELLABLE_COMMANDS: Final = frozenset({"load", "voice.prepare", "tts.generate", "asr.transcribe"})
COMMON_FIELDS: Final = ("cmd", "req_id", "fault", "progress")  # every command may carry these
COMMAND_FIELDS: Final[dict[str, tuple[str, ...]]] = {
    "load": ("model_key", "evict"),
    "unload": ("model_keys",),
    "voice.prepare": ("model_key", "voice_key", "ref_audio", "ref_text", "preset", "embedding"),
    "tts.generate": ("model_key", "voice_key", "text", "language", "seed", "params", "out_wav"),
    "asr.transcribe": ("model_key", "audio", "language", "out_json"),
    "cancel": ("target",),
    "ping": (),
    "shutdown": (),
}

# §8.8 events
EVENTS: Final = ("ready", "progress", "lease", "models", "done", "error", "cancelled")
TERMINAL_EVENTS: Final = frozenset({"done", "error", "cancelled"})
PROGRESS_PHASES: Final = ("loading", "preparing", "generating", "decoding", "transcribing")
LEASE_STATES: Final = ("waiting", "holder", "acquired", "released")
MODELS_REASONS: Final = ("load", "evict", "unload", "load_failed", "oom", "shutdown")
CANCELLED_AT: Final = ("queued", "lease_wait", "section", "after_call")
PING_STATES: Final = ("idle", "waiting_lease", "in_section", "writing", "shutting_down", "draining")
VRAM_METHODS: Final = ("torch_reserved", "device_delta", "fake", "none")
READY_DEVICES: Final = ("cuda", "cpu")
READY_FIELDS: Final = ("protocol", "host", "env", "pid", "fake", "app_version", "code_sha256",
                       "registry_sha256", "env_lock_sha256", "python", "torch", "torch_imported",
                       "cuda_available", "cuda_initialized", "device", "cuda_visible_devices",
                       "lease", "oom_score_adj", "tasks", "limits", "models")
# Every documented field of each command's `done` payload (§8.7.1-§8.7.8, §8.9.3).
DONE_FIELDS: Final[dict[str, tuple[str, ...]]] = {
    "load": ("model_key", "already_loaded", "evicted", "load_s", "warmup_s", "vram_model_mb",
             "vram_reserved_mb", "vram_method", "rss_mb", "rss_peak_mb", "model_rev", "device",
             "precision"),
    "unload": ("unloaded", "vram_reserved_mb", "rss_mb"),
    "voice.prepare": ("model_key", "voice_key", "cached", "prepare_s", "cache_mb",
                      "evicted_voices", "voices_cached"),
    "tts.generate": ("out_wav", "sample_rate", "channels", "frames", "duration", "text_chars",
                     "gen_s", "rtf", "vram_peak_mb", "vram_reserved_mb", "vram_method", "rss_mb",
                     "rss_peak_mb", "seed_used", "model_rev", "device", "precision",
                     "params_resolved", "lease_wait_s", "lease_hold_s", "notes"),
    "asr.transcribe": ("out_json", "out_json_sha256", "word_count", "duration", "transcribe_s",
                       "rtf", "vram_peak_mb", "vram_reserved_mb", "vram_method", "rss_mb",
                       "rss_peak_mb", "device", "precision", "judge", "lease_wait_s",
                       "lease_hold_s", "notes"),
    "cancel": ("target", "found"),
    "ping": ("state", "running", "loaded", "vram_reserved_mb", "rss_mb", "lease_held"),
    "shutdown": ("unloaded",),
}

# §8.12.1: every code a host sends, with its `fatal` (``internal`` is fatal only before `ready`).
ERROR_CODES: Final[dict[str, bool]] = {
    "bad_request": False, "not_loaded": False, "load": False, "oom": False, "cuda": True,
    "voice_unknown": False, "voice_invalid": False, "bad_output": False,
    "lease_timeout": False, "lease_error": True, "shutting_down": False, "internal": False,
}
# §8.12.3: the sister app's markers (its gpu_worker.py:778-781) and CTranslate2's.
CUDA_ERROR_MARKERS: Final = (
    "CUDA error", "CUDA driver error", "CUBLAS_STATUS", "CUDNN_STATUS", "cuDNN error",
    "device-side assert", "illegal memory access", "unspecified launch failure",
    "CUDA failed with error", "cuBLAS failed with status", "cuDNN failed",
)
CODE_MISMATCH_MESSAGE: Final = "The code changed since VoxPop started. Restart VoxPop."

# §8.11.2 `ready.limits`: fake values (scaled by VOXPOP_FAKE_TIME_SCALE, §9.6.5) and real starting values.
LIMIT_KEYS: Final = ("start_s", "load_s", "prepare_s", "generate_base_s", "generate_s_per_char",
                     "transcribe_base_s", "transcribe_s_per_audio_s", "unload_s", "shutdown_s")
FAKE_LIMITS: Final[dict[str, float]] = {
    "start_s": 15, "load_s": 10, "prepare_s": 10, "generate_base_s": 10,
    "generate_s_per_char": 0.05, "transcribe_base_s": 10, "transcribe_s_per_audio_s": 0.5,
    "unload_s": 10, "shutdown_s": 10,
}
REAL_LIMITS: Final[dict[str, float]] = {
    "start_s": 60, "load_s": 600, "prepare_s": 120, "generate_base_s": 60,
    "generate_s_per_char": 0.5, "transcribe_base_s": 30, "transcribe_s_per_audio_s": 2.0,
    "unload_s": 60, "shutdown_s": 120,
}

# §8.15: the files `code_sha256` covers (plus backends/*.py), relative to the package. ``ids.py``
# and ``redact.py`` are added because worker-side modules import them; ``__init__.py`` runs in
# every worker.
PACKAGE_DIR: Final = Path(__file__).resolve().parent
WORKER_MODULES: Final = ("__init__.py", "protocol.py", "gpu_worker.py", "nq_worker.py",
                         "registry.py", "lease.py", "faults.py", "fake_tts.py", "fake_asr.py",
                         "fake_device.py", "server_shim.py", "netguard.py", "ids.py", "redact.py")
WORKER_MODULE_DIRS: Final = ("backends",)


# ---------------------------------------------------------------------------
# Exceptions and messages
# ---------------------------------------------------------------------------

class FramingError(ValueError):
    """A line that is not one valid protocol message (§8.4, §1.4.2)."""


class EventError(ValueError):
    """A host built an event that breaks §8.8's shapes or the line limit (a host bug)."""


def _show(value: Any, limit: int = 64) -> str:
    text = repr(value)
    return text if len(text) <= limit else text[: limit - 1] + "…"


def clean_message(value: BaseException | str | None, limit: int = MESSAGE_MAX_CHARS) -> str:
    """§8.8 rule 3: plain text, the first line only, redacted (§1.5.3), at most ``limit`` chars.

    Redaction runs before truncation, so a secret cut in half can't escape the filter.
    """
    fallback = ""
    if isinstance(value, BaseException):
        fallback = type(value).__name__
        try:
            text = str(value)
        except Exception:  # a broken __str__ must not hide the error itself
            text = ""
    else:
        text = value or ""
    lines = text.strip().splitlines()
    first = _ANY_CONTROL_RE.sub(" ", lines[0]).strip() if lines else ""
    first = redact_text(first or fallback)
    return first if len(first) <= limit else first[: limit - 1] + "…"


class HostError(Exception):
    """A failure a host answers with an ``error`` event (§8.12.1).

    It holds strings and plain data only, never the exception it came from, so an ``oom`` can
    drop every reference to the failed call's tensors (§8.12.3). ``req_id`` and ``cmd`` say which
    command it answers (null for a framing error, §8.8 rule 4).
    """

    def __init__(self, code: str, message: BaseException | str | None, *,
                 details: Mapping[str, Any] | None = None, fatal: bool | None = None,
                 req_id: str | None = None, cmd: str | None = None) -> None:
        if code not in ERROR_CODES:
            raise ValueError(f"unknown host error code {code!r}")
        text = clean_message(message) or code
        super().__init__(text)
        self.code = code
        self.message = text
        self.fatal = ERROR_CODES[code] if fatal is None else bool(fatal)
        self.details: dict[str, Any] | None = None if details is None else dict(details)
        self.req_id = req_id
        self.cmd = cmd

    def event(self, req_id: Any = ..., cmd: Any = ...) -> dict[str, Any]:
        """The ``error`` event; ``req_id``/``cmd`` override the stored ones when given."""
        return error_event(self.req_id if req_id is ... else req_id,
                           self.cmd if cmd is ... else cmd,
                           self.code, self.message, fatal=self.fatal, details=self.details)

    def __repr__(self) -> str:
        return f"HostError({self.code!r}, {self.message!r}, req_id={self.req_id!r})"


def _class_names(exc: BaseException) -> set[str]:
    return {c.__name__ for c in type(exc).__mro__}


def classify_exception(exc: BaseException, *, default: str = "internal", context: str | None = None,
                       oom: Iterable[type[BaseException] | str] = ()) -> HostError:
    """Map an exception from a backend to its §8.12 code without importing torch (§8.12.3).

    - ``OutOfMemoryError`` (``torch.cuda.OutOfMemoryError``) and any equivalent an adapter
      documents in ``oom`` (exception types, or message substrings such as CTranslate2's
      out-of-memory text) are ``oom``, never fatal.
    - ``AcceleratorError``, and a ``RuntimeError`` holding one of ``CUDA_ERROR_MARKERS``, are
      ``cuda``, fatal: the host sends the error and exits 2 at once.
    - Anything else is ``default``: ``load`` for a failed load, otherwise ``internal``.

    The result holds only strings: build it, drop ``exc``, then free memory (§8.12.3).
    """
    if isinstance(exc, HostError):
        return exc
    if default not in ERROR_CODES:
        raise ValueError(f"unknown host error code {default!r}")
    names = _class_names(exc)
    try:
        text = str(exc)
    except Exception:
        text = ""
    extra = tuple(oom)
    if "OutOfMemoryError" in names or any(
            (isinstance(o, str) and o in text) or (isinstance(o, type) and isinstance(exc, o))
            for o in extra):
        code = "oom"
    elif "AcceleratorError" in names or (
            isinstance(exc, RuntimeError) and any(m in text for m in CUDA_ERROR_MARKERS)):
        code = "cuda"
    else:
        code = default
    first = clean_message(exc)
    if code not in ("oom", "cuda") and not first.startswith(type(exc).__name__):
        first = f"{type(exc).__name__}: {first}"
    message = f"{context}: {first}" if context else first
    return HostError(code, message)


# ---------------------------------------------------------------------------
# Framing (§8.4)
# ---------------------------------------------------------------------------

def read_lines(fd: int, chunk_size: int = READ_CHUNK_BYTES,
               max_bytes: int = MAX_LINE_BYTES) -> Iterator[bytes | None]:
    """Lines from a raw file descriptor until EOF; ``None`` stands for an oversized line.

    The reader thread uses ``os.read``, never a buffered reader (lesson P4): a daemon thread
    blocked in a buffered ``readline`` holds the stream's lock, and interpreter shutdown then
    aborts the process (the sister app's ``read_lines``). A line's bytes, its newline not
    counted, may be at most ``max_bytes``; a longer one is discarded up to its newline and
    yields ``None`` once, however the reads split it (the sister app checked only the
    unterminated remainder, so a long line completed by a large read could slip through).
    Each yielded line keeps its ``\\n``; a last line without one is yielded as it is.
    """
    buffer = bytearray()
    discarding = False
    while True:
        chunk = os.read(fd, chunk_size)
        if not chunk:
            if buffer and not discarding:
                yield bytes(buffer)
            return
        start = 0
        while (newline := chunk.find(b"\n", start)) >= 0:
            piece = chunk[start:newline]
            start = newline + 1
            if discarding:
                discarding = False          # the oversized line ends here; None already sent
            elif len(buffer) + len(piece) > max_bytes:
                buffer.clear()
                yield None
            else:
                line = bytes(buffer) + piece + b"\n"
                buffer.clear()
                yield line
        if not discarding:
            rest = chunk[start:]
            if len(buffer) + len(rest) > max_bytes:
                buffer.clear()
                discarding = True
                yield None
            else:
                buffer += rest


def _refuse_constant(name: str) -> Any:
    raise ValueError(f"{name} is not allowed")


def _finite_float(text: str) -> float:
    value = float(text)
    if not math.isfinite(value):
        raise ValueError(f"the number {text[:32]} is out of range")
    return value


def _no_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key, value in pairs:
        if key in out:
            raise ValueError(f"the field {_show(key)} appears twice")
        out[key] = value
    return out


def _has_lone_surrogate(obj: Any) -> bool:
    stack = [obj]
    while stack:
        value = stack.pop()
        if isinstance(value, str):
            if _SURROGATE_RE.search(value):
                return True
        elif isinstance(value, dict):
            stack.extend(value.keys())
            stack.extend(value.values())
        elif isinstance(value, list):
            stack.extend(value)
    return False


def is_blank(raw: bytes | bytearray | str) -> bool:
    """A line holding only JSON whitespace (skipped, as the sister app did)."""
    if isinstance(raw, str):
        return not raw.strip(_JSON_WS)
    return not bytes(raw).strip(_JSON_WS.encode("ascii"))


def loads_line(raw: bytes | bytearray | str) -> Any:
    """Decode one protocol line strictly (§8.4, §1.4.2), for commands and events alike.

    Refused with ``FramingError``: more than 1 MiB, invalid UTF-8, invalid JSON, NaN or
    Infinity (or a number too large for a double), a field given twice, a lone surrogate, or
    nesting too deep to parse.
    """
    if isinstance(raw, str):
        text = raw
        size = len(raw.rstrip("\n").encode("utf-8", "surrogatepass"))
    else:
        data = bytes(raw)
        size = len(data) - (1 if data.endswith(b"\n") else 0)
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            raise FramingError("is not valid UTF-8") from None
    if size > MAX_LINE_BYTES:
        raise FramingError(f"is longer than {MAX_LINE_BYTES} bytes")
    text = text.strip(_JSON_WS)
    try:
        value = json.loads(text, parse_constant=_refuse_constant, parse_float=_finite_float,
                           object_pairs_hook=_no_duplicate_keys)
    except json.JSONDecodeError as exc:
        raise FramingError(f"is not valid JSON ({exc.msg} at column {exc.colno})") from None
    except RecursionError:
        raise FramingError("is not valid JSON (nested too deeply)") from None
    except ValueError as exc:
        raise FramingError(f"is not valid JSON ({exc})") from None
    if _has_lone_surrogate(value):
        raise FramingError("is not valid JSON (a lone surrogate)")
    return value


def encode_line(obj: Mapping[str, Any]) -> bytes:
    """One message as compact UTF-8 JSON plus ``\\n`` (§8.4, §1.4.2).

    ``EventError`` for NaN or Infinity, a lone surrogate, a value JSON can't hold, or a line over
    1 MiB. Used for events and, by the client, for commands.
    """
    try:
        text = json.dumps(obj, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
        data = text.encode("utf-8")
    except (TypeError, ValueError, RecursionError) as exc:   # UnicodeEncodeError is a ValueError
        raise EventError(f"can't be encoded: {exc}") from None
    if len(data) > MAX_LINE_BYTES:
        raise EventError(f"is {len(data)} bytes; the limit is {MAX_LINE_BYTES}")
    return data + b"\n"


def decode_event(raw: bytes | bytearray | str) -> dict[str, Any]:
    """The client's reader: one stdout line as an event object (unknown fields kept, §1.6)."""
    value = loads_line(raw)
    if not isinstance(value, dict) or not isinstance(value.get("ev"), str):
        raise FramingError("is not a JSON object with a string 'ev'")
    return value


def log_line(message: str) -> None:
    """Write one line to stderr, which the client copies into the engine log (§8.4)."""
    try:
        sys.stderr.write(message.rstrip("\n") + "\n")
        sys.stderr.flush()
    except (OSError, ValueError, AttributeError):
        pass  # stderr is gone with the engine; nobody is left to read it


def stderr_log_line(host: str, pid: int, line: str) -> str:
    """How the client logs one host stderr line: ``[<host> <pid>] <line>``, redacted (§8.4)."""
    return redact_text(f"[{host} {pid}] {line.rstrip(chr(10)).rstrip(chr(13))}")


class ProtocolWriter:
    """The only writer of protocol events: one JSON object per line, flushed, thread-safe.

    ``out`` is a raw fd, a binary stream or a text stream. Guards (§8.8): a malformed or
    unencodable terminal event is replaced by ``error`` ``internal`` for the same command, so
    the command still gets exactly one terminal event; any other malformed event is logged and
    dropped (``ready`` raises ``EventError`` instead, since start-up must then fail); nothing is
    sent for a ``req_id`` after its terminal event; ``ready`` goes at most once. A write error
    (the engine closed the pipe) marks the writer broken, calls ``on_broken`` once, and every
    later ``emit`` returns False: §8.17 makes a broken event pipe a drain, not an exit.
    """

    def __init__(self, out: int | IO[bytes] | IO[str], *,
                 on_broken: Callable[[OSError], None] | None = None,
                 log: Callable[[str], None] | None = None) -> None:
        self._out = out
        self._lock = threading.Lock()
        self._on_broken = on_broken
        self._log = log or log_line
        self._ended: set[str] = set()
        self.broken = False
        self.ready_sent = False

    def emit(self, event: Mapping[str, Any]) -> bool:
        """Send one event; True when it was written."""
        event = dict(event)
        name = event.get("ev")
        problems = event_problems(event)
        line = b""
        if not problems:
            try:
                line = encode_line(event)
            except EventError as exc:
                problems = [f"the event {exc}"]
        if problems:
            self._log(f"protocol: refusing a malformed {_show(name)} event: {'; '.join(problems)}")
            if name == "ready":
                raise EventError("; ".join(problems))
            req_id = event.get("req_id")
            if name not in ("done", "error", "cancelled") or not _is_req_id(req_id):
                return False
            cmd = event.get("cmd") if event.get("cmd") in COMMANDS else None
            event = error_event(req_id, cmd, "internal",
                                f"the host built a malformed {name} event: {problems[0]}")
            line = encode_line(event)
        failure: OSError | None = None
        with self._lock:
            if self.broken:
                return False
            if event["ev"] == "ready":
                if self.ready_sent:
                    raise EventError("ready was already sent")
                self.ready_sent = True
            req_id = event.get("req_id")
            if isinstance(req_id, str) and req_id in self._ended:
                self._log(f"protocol: dropped a {event['ev']} event for {req_id}, which already ended")
                return False
            try:
                self._write(line)
            except OSError as exc:
                self.broken = True
                failure = exc
            else:
                if event["ev"] in TERMINAL_EVENTS and isinstance(req_id, str):
                    self._ended.add(req_id)
        if failure is not None:
            self._log(f"protocol: the event pipe is closed ({failure})")
            if self._on_broken is not None:
                self._on_broken(failure)
            return False
        return True

    def set_on_broken(self, callback: Callable[[OSError], None] | None) -> None:
        """Attach the drain trigger once the host loop exists (§8.11.4); it is called once, the
        first time a write fails. A write that failed earlier shows in ``broken``."""
        self._on_broken = callback

    def ended(self, req_id: str) -> bool:
        """Whether ``req_id`` has had its terminal event."""
        with self._lock:
            return req_id in self._ended

    def _write(self, line: bytes) -> None:
        out = self._out
        if isinstance(out, int):
            view = memoryview(line)
            while view:
                written = os.write(out, view)
                view = view[written:]
        elif isinstance(out, io.TextIOBase):
            out.write(line.decode("utf-8"))
            out.flush()
        else:
            out.write(line)  # type: ignore[arg-type]
            out.flush()


# ---------------------------------------------------------------------------
# Commands (§8.4, §8.7)
# ---------------------------------------------------------------------------

def _is_req_id(value: Any) -> bool:
    return isinstance(value, str) and REQ_ID_RE.fullmatch(value) is not None


def _is_num(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def allowed_fields(cmd: str) -> frozenset[str]:
    """Every field ``cmd`` may carry; any other is refused (§8.4)."""
    extra = ("lease_wait_s",) if cmd in LEASED_COMMANDS else ()
    return frozenset(COMMON_FIELDS + COMMAND_FIELDS[cmd] + extra)


@dataclass(frozen=True, eq=False)
class Command:
    """A validated command. ``args`` holds every field the command may carry (``cmd`` and
    ``req_id`` aside), defaults applied: absent and null mean the same."""
    cmd: str
    req_id: str
    args: dict[str, Any]
    model: registry.ModelInfo | None = None
    params_resolved: dict[str, Any] | None = None

    def __getitem__(self, key: str) -> Any:
        return self.args[key]

    @property
    def fault(self) -> list[dict[str, Any]] | None:
        return self.args["fault"]

    @property
    def progress(self) -> bool:
        return bool(self.args["progress"])

    @property
    def lease_wait_s(self) -> float | None:
        return self.args.get("lease_wait_s")

    @property
    def by_reader(self) -> bool:
        """Answered by the reader thread at once (``cancel``, ``ping``)."""
        return self.cmd in READER_COMMANDS


class _Refuser:
    """Builds the ``bad_request`` for one command, naming it when its req_id is usable."""

    def __init__(self, req_id: str | None, cmd: str | None) -> None:
        self.req_id = req_id
        self.cmd = cmd

    def __call__(self, message: str, field: str | None = None, **details: Any) -> HostError:
        body = ({"field": field[:64]} if field else {}) | details
        return HostError("bad_request", message, details=body or None,
                         req_id=self.req_id, cmd=self.cmd)


class CommandParser:
    """Parses and validates command lines for one host (§8.4, §8.7). Not thread-safe: only the
    reader thread parses.

    ``models`` are the registry entries the host serves; ``tmp_dir`` is ``<app home>/tmp``,
    which output paths must be inside (unchecked when None). ``fake`` is the host's mode: a
    real host refuses any ``fault``. ``req_id``s are remembered for the life of the parser,
    which is the life of the host process.
    """

    def __init__(self, *, fake: bool,
                 models: Iterable[registry.ModelInfo] | Mapping[str, registry.ModelInfo] = (),
                 tmp_dir: str | Path | None = None) -> None:
        if isinstance(models, Mapping):
            models = models.values()
        self.fake = bool(fake)
        self.models: dict[str, registry.ModelInfo] = {m.model_key: m for m in models}
        self.tmp_dir = None if tmp_dir is None else os.path.realpath(tmp_dir)
        self._seen: set[str] = set()

    @classmethod
    def for_host(cls, host: str, *, fake: bool, tmp_dir: str | Path | None = None) -> CommandParser:
        return cls(fake=fake, models=registry.host_models(host), tmp_dir=tmp_dir)

    def seen(self, req_id: str) -> bool:
        return req_id in self._seen

    def parse(self, raw: bytes | bytearray | str | None) -> Command | None:
        """One line from :func:`read_lines` as a :class:`Command`; None for a blank line.

        Raises ``HostError`` ``bad_request``. Its ``req_id`` names the command whenever the line
        carried a well-formed, unused one, so the client's command still gets its terminal
        event; otherwise it is null (a framing error, §8.8 rule 4). A ``req_id`` is used up by
        the first line that carries it, even one refused for another reason.
        """
        if raw is None:
            raise HostError("bad_request", f"command longer than {MAX_LINE_BYTES} bytes; discarded",
                            details={"limit_bytes": MAX_LINE_BYTES})
        if is_blank(raw):
            return None
        try:
            obj = loads_line(raw)
        except FramingError as exc:
            raise HostError("bad_request", f"the command {exc}") from None
        if not isinstance(obj, dict):
            raise HostError("bad_request", "a command must be a JSON object with a string 'cmd'")
        req_id, req_problem = self._claim_req_id(obj)
        name = obj.get("cmd")
        if not isinstance(name, str):
            raise HostError("bad_request", "a command must be a JSON object with a string 'cmd'",
                            details={"field": "cmd"}, req_id=req_id)
        if name not in COMMANDS:
            raise HostError("bad_request", f"unknown command {_show(name)}",
                            details={"field": "cmd"}, req_id=req_id)
        if req_problem is not None:
            raise HostError("bad_request", req_problem, details={"field": "req_id"}, cmd=name)
        assert req_id is not None
        refuse = _Refuser(req_id, name)
        allowed = allowed_fields(name)
        for key in obj:
            if key not in allowed:
                raise refuse(f"unknown field {_show(key)} for {name}", key)
        args: dict[str, Any] = {"fault": self._fault(obj.get("fault"), refuse)}
        progress = obj.get("progress")
        if progress is not None and not isinstance(progress, bool):
            raise refuse("progress must be true or false", "progress")
        args["progress"] = bool(progress)
        if name in LEASED_COMMANDS:
            wait = obj.get("lease_wait_s")
            if wait is not None and not (_is_num(wait) and wait >= 0):
                raise refuse("lease_wait_s must be a number of seconds (0 or more) or null",
                             "lease_wait_s")
            args["lease_wait_s"] = None if wait is None else float(wait)
        handler = getattr(self, "_cmd_" + name.replace(".", "_"))
        model, resolved = handler(obj, args, refuse)
        return Command(name, req_id, args, model, resolved)

    # -- req_id and fault ------------------------------------------------------

    def _claim_req_id(self, obj: dict[str, Any]) -> tuple[str | None, str | None]:
        value = obj.get("req_id")
        if value is None:
            return None, "the command has no req_id"
        if not _is_req_id(value):
            return None, "req_id must be 1-64 characters of [a-z0-9_.:-]"
        if value in self._seen:
            return None, f"req_id {value!r} was already used"
        self._seen.add(value)
        return value, None

    def _fault(self, value: Any, refuse: _Refuser) -> list[dict[str, Any]] | None:
        """§8.7, §9.5.2: honoured only by ``--fake`` hosts; a real host refuses a non-null one.
        The shape is checked here; the catalogue (names, stages) is ``faults``'s."""
        if value is None:
            return None
        if not self.fake:
            raise refuse("fault is honoured only by --fake hosts; a real host refuses it", "fault")
        if not isinstance(value, list):
            raise refuse("fault must be a list of fault objects", "fault")
        out = []
        for item in value:
            if not isinstance(item, dict):
                raise refuse("each fault must be an object", "fault")
            extra = sorted(set(item) - {"name", "at", "value"})
            if extra:
                raise refuse(f"unknown fault field {_show(extra[0])}", "fault")
            name, at, val = item.get("name"), item.get("at"), item.get("value")
            if not isinstance(name, str) or not _FAULT_NAME_RE.fullmatch(name):
                raise refuse("each fault needs a snake_case name", "fault")
            if at is not None and not (isinstance(at, str) and _FAULT_AT_RE.fullmatch(at)):
                raise refuse(f"fault {name}: at must be a stage such as 'generate'", "fault")
            if val is not None and not _is_num(val):
                raise refuse(f"fault {name}: value must be a finite number", "fault")
            out.append({"name": name, "at": at, "value": val})
        return out

    # -- field checks ------------------------------------------------------------

    def _model(self, obj: dict[str, Any], field: str, refuse: _Refuser,
               task: str | None = None) -> registry.ModelInfo:
        key = obj.get(field)
        if key is None:
            raise refuse(f"{field} is required", field)
        if not isinstance(key, str):
            raise refuse(f"{field} must be a string", field)
        model = self.models.get(key)
        if model is None:
            raise refuse(f"unknown model {_show(key)}: this host serves {sorted(self.models)}", field)
        if task is not None and model.task != task:
            raise refuse(f"{key} is a {model.task} model; {refuse.cmd} needs a {task} model", field)
        return model

    def _model_keys(self, obj: dict[str, Any], field: str, refuse: _Refuser) -> list[str] | None:
        value = obj.get(field)
        if value is None:
            return None
        if not isinstance(value, list):
            raise refuse(f"{field} must be a list of model keys", field)
        out: list[str] = []
        for key in value:
            if not isinstance(key, str):
                raise refuse(f"{field} must be a list of model keys", field)
            if key not in self.models:
                raise refuse(f"unknown model {_show(key)} in {field}", field)
            if key in out:
                raise refuse(f"{key} is listed twice in {field}", field)
            out.append(key)
        return out

    def _out_path(self, value: Any, field: str, suffix: str, refuse: _Refuser) -> str:
        """§8.7.4, §8.9.1: absolute, inside ``<app home>/tmp/``, not existing, its folder existing."""
        path = _abs_path(value, field, refuse)
        name = os.path.basename(path)
        if not name.endswith(suffix) or len(name) <= len(suffix):
            raise refuse(f"{field} must name a {suffix} file", field)
        parent = os.path.dirname(path)
        if self.tmp_dir is not None:
            real_parent = os.path.realpath(parent)
            if os.path.commonpath([real_parent, self.tmp_dir]) != self.tmp_dir:
                raise refuse(f"{field} must be inside {self.tmp_dir}", field)
        if os.path.lexists(path):
            raise refuse(f"{field} already exists", field)
        if not os.path.isdir(parent):
            raise refuse(f"{field}'s folder doesn't exist", field)
        return path

    # -- commands ----------------------------------------------------------------

    def _cmd_load(self, obj: dict[str, Any], args: dict[str, Any], refuse: _Refuser) -> tuple:
        model = self._model(obj, "model_key", refuse)
        evict = self._model_keys(obj, "evict", refuse) or []
        if model.model_key in evict:
            raise refuse(f"load can't evict {model.model_key}, the model it loads", "evict")
        args.update(model_key=model.model_key, evict=evict)
        return model, None

    def _cmd_unload(self, obj: dict[str, Any], args: dict[str, Any], refuse: _Refuser) -> tuple:
        args["model_keys"] = self._model_keys(obj, "model_keys", refuse)   # None: every model
        return None, None

    def _cmd_voice_prepare(self, obj: dict[str, Any], args: dict[str, Any],
                           refuse: _Refuser) -> tuple:
        model = self._model(obj, "model_key", refuse, task="tts")
        voice_key = _key(obj.get("voice_key"), "voice_key", refuse, required=True)
        inputs = {
            "ref_audio": _abs_paths(obj.get("ref_audio"), "ref_audio", refuse),
            "ref_text": _opt_text(obj.get("ref_text"), "ref_text", refuse),
            "preset": _opt_name(obj.get("preset"), "preset", refuse),
            "embedding": _opt_numbers(obj.get("embedding"), "embedding", refuse),
        }
        accepted = sorted((model.voice or {}).get("inputs", ()))
        for name, value in inputs.items():
            if value is not None and name not in accepted:
                raise refuse(f"{model.model_key} takes no {name}; its voice inputs are {accepted}",
                             name)
        if all(value is None for value in inputs.values()):
            raise refuse(f"voice.prepare needs one of {accepted}", accepted[0] if accepted else None)
        args.update(model_key=model.model_key, voice_key=voice_key, **inputs)
        return model, None

    def _cmd_tts_generate(self, obj: dict[str, Any], args: dict[str, Any],
                          refuse: _Refuser) -> tuple:
        model = self._model(obj, "model_key", refuse, task="tts")
        voice_key = _key(obj.get("voice_key"), "voice_key", refuse, required=False)
        if voice_key is None and not (model.voice or {}).get("default_voice"):
            raise refuse(f"{model.model_key} has no built-in voice; voice_key is required",
                         "voice_key")
        text = _tts_text(obj.get("text"), model, refuse)
        language = _language(obj.get("language"), model, refuse, bcp47=True)
        seed = _seed(obj.get("seed"), model, refuse)
        params = obj.get("params")
        params = {} if params is None else params
        if not isinstance(params, dict):
            raise refuse("params must be an object", "params")
        if "seed" in params:
            raise refuse("the seed goes in the command's seed field, not in params", "params",
                         param="seed")
        try:
            resolved = model.validate_params(params)
        except registry.ParamError as exc:   # §8.6: refused, never clamped
            extra = {k: v for k, v in exc.details.items() if k != "field"}
            raise refuse(str(exc), "params", param=exc.key, **extra) from None
        if model.param("seed") is not None:
            resolved["seed"] = seed
        out_wav = self._out_path(obj.get("out_wav"), "out_wav", ".wav", refuse)
        args.update(model_key=model.model_key, voice_key=voice_key, text=text, language=language,
                    seed=seed, params=dict(params), out_wav=out_wav)
        return model, resolved

    def _cmd_asr_transcribe(self, obj: dict[str, Any], args: dict[str, Any],
                            refuse: _Refuser) -> tuple:
        model = self._model(obj, "model_key", refuse, task="asr")
        audio = _abs_path(obj.get("audio"), "audio", refuse)
        language = _language(obj.get("language"), model, refuse, bcp47=False)
        out_json = self._out_path(obj.get("out_json"), "out_json", ".json", refuse)
        args.update(model_key=model.model_key, audio=audio, language=language, out_json=out_json)
        return model, None

    def _cmd_cancel(self, obj: dict[str, Any], args: dict[str, Any], refuse: _Refuser) -> tuple:
        target = obj.get("target")
        if target is None:
            raise refuse("cancel needs a target", "target")
        if not _is_req_id(target):
            raise refuse("target must be a req_id", "target")
        args["target"] = target
        return None, None

    def _cmd_ping(self, obj: dict[str, Any], args: dict[str, Any], refuse: _Refuser) -> tuple:
        return None, None

    def _cmd_shutdown(self, obj: dict[str, Any], args: dict[str, Any], refuse: _Refuser) -> tuple:
        return None, None


def _abs_path(value: Any, field: str, refuse: _Refuser) -> str:
    if value is None:
        raise refuse(f"{field} is required", field)
    if not isinstance(value, str):
        raise refuse(f"{field} must be a string", field)
    if not value.startswith("/") or "\x00" in value or os.path.normpath(value) != value:
        raise refuse(f"{field} must be an absolute, normalised path", field)
    return value


def _abs_paths(value: Any, field: str, refuse: _Refuser) -> list[str] | None:
    if value is None:
        return None
    if not isinstance(value, list) or not value:
        raise refuse(f"{field} must be a non-empty list of absolute paths", field)
    return [_abs_path(item, field, refuse) for item in value]


def _key(value: Any, field: str, refuse: _Refuser, *, required: bool) -> str | None:
    if value is None:
        if required:
            raise refuse(f"{field} is required", field)
        return None
    if not isinstance(value, str) or not VOICE_KEY_RE.fullmatch(value):
        raise refuse(f"{field} must be 1-64 characters of [a-z0-9_.:-]", field)
    return value


def _opt_text(value: Any, field: str, refuse: _Refuser) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise refuse(f"{field} must be a string", field)
    if not unicodedata.is_normalized("NFC", value):
        raise refuse(f"{field} must be NFC-normalised", field)
    if _TEXT_CONTROL_RE.search(value):
        raise refuse(f"{field} holds a control character", field)
    return value


def _opt_name(value: Any, field: str, refuse: _Refuser) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str) or not value or len(value) > 200 or _ANY_CONTROL_RE.search(value):
        raise refuse(f"{field} must be a short name", field)
    return value


def _opt_numbers(value: Any, field: str, refuse: _Refuser) -> list[float] | None:
    if value is None:
        return None
    if not isinstance(value, list) or not value or not all(_is_num(v) for v in value):
        raise refuse(f"{field} must be a non-empty list of finite numbers", field)
    return [float(v) for v in value]


def _tts_text(value: Any, model: registry.ModelInfo, refuse: _Refuser) -> str:
    """§8.7.4: NFC; not empty after trimming; no control character but \\n and \\t; at most
    ``max_chars``. The host never changes it. A fault token never reaches a host (§9.5.1)."""
    if value is None:
        raise refuse("text is required", "text")
    if not isinstance(value, str):
        raise refuse("text must be a string", "text")
    if not unicodedata.is_normalized("NFC", value):
        raise refuse("text must be NFC-normalised", "text")
    if not value.strip():
        raise refuse("text is empty", "text")
    control = _TEXT_CONTROL_RE.search(value)
    if control:
        raise refuse(f"text holds the control character U+{ord(control.group()):04X}", "text")
    if FAULT_TOKEN_MARK in value:
        raise refuse("text holds a fault token; the dispatcher removes them", "text")
    if len(value) > model.max_chars:
        raise refuse(f"text is {len(value)} characters; {model.model_key} takes at most "
                     f"{model.max_chars}", "text", limit_chars=model.max_chars)
    return value


def _language(value: Any, model: registry.ModelInfo, refuse: _Refuser, *, bcp47: bool) -> str:
    """tts: a BCP 47 tag whose primary subtag the model speaks; asr: an ISO 639-1 code, never
    automatic detection (§8.7.4, §8.7.5)."""
    if value is None:
        raise refuse("language is required", "language")
    pattern, what = (_BCP47_RE, "a BCP 47 tag such as en-GB") if bcp47 else \
        (_ISO639_1_RE, "an ISO 639-1 code such as en")
    if not isinstance(value, str) or not pattern.fullmatch(value):
        raise refuse(f"language must be {what}", "language")
    primary = value.split("-", 1)[0]
    if primary not in model.languages:
        raise refuse(f"{model.model_key} doesn't speak {primary!r}", "language",
                     languages=list(model.languages))
    return value


def _seed(value: Any, model: registry.ModelInfo, refuse: _Refuser) -> int | None:
    """§8.6, §8.7.4: within the model's range; null only for a model that takes no seed."""
    if model.seed is None:
        if value is not None:
            raise refuse(f"{model.model_key} takes no seed", "seed")
        return None
    if value is None:
        raise refuse("seed is required", "seed")
    if not _is_int(value):
        raise refuse("seed must be an integer", "seed")
    low, high = model.seed["min"], model.seed["max"]
    if not low <= value <= high:
        raise refuse(f"seed must be between {low} and {high}", "seed", min=low, max=high)
    return value


# ---------------------------------------------------------------------------
# Events (§8.5, §8.8, §8.9.3, §8.10)
# ---------------------------------------------------------------------------

def _one_of(options: Iterable[str]) -> Callable[[Any], bool]:
    allowed = frozenset(options)
    return lambda v: isinstance(v, str) and v in allowed


def _opt(check: Callable[[Any], bool]) -> Callable[[Any], bool]:
    return lambda v: v is None or check(v)


def _is_str(value: Any) -> bool:
    return isinstance(value, str)


def _is_bool(value: Any) -> bool:
    return isinstance(value, bool)


def _is_hex64(value: Any) -> bool:
    return isinstance(value, str) and _HEX64_RE.fullmatch(value) is not None


def _is_seconds(value: Any) -> bool:
    return _is_num(value) and value >= 0


def _is_loaded_list(value: Any) -> bool:
    return isinstance(value, list) and all(
        isinstance(m, dict) and isinstance(m.get("model_key"), str)
        and "vram_mb" in m and _opt(_is_num)(m["vram_mb"]) and _is_int(m.get("voices_cached"))
        for m in value)


_READY_CHECKS: Final[dict[str, Callable[[Any], bool]]] = {
    "protocol": _is_int, "host": _is_str, "env": _is_str, "pid": _is_int, "fake": _is_bool,
    "app_version": _is_str, "code_sha256": _is_hex64, "registry_sha256": _is_hex64,
    "env_lock_sha256": _opt(_is_hex64), "python": _is_str, "torch": _opt(_is_str),
    "torch_imported": _is_bool, "cuda_available": _opt(_is_bool), "cuda_initialized": _is_bool,
    "device": _one_of(READY_DEVICES), "cuda_visible_devices": _opt(_is_str), "lease": _is_bool,
    "oom_score_adj": _is_int,
    "tasks": lambda v: isinstance(v, list) and all(isinstance(t, str) for t in v),
    "limits": lambda v: isinstance(v, dict) and all(_is_num(x) for x in v.values()),
    "models": lambda v: isinstance(v, list) and all(isinstance(m, dict) for m in v),
}
_EVENT_CHECKS: Final[dict[str, dict[str, Callable[[Any], bool]]]] = {
    "ready": _READY_CHECKS,
    "progress": {"req_id": _is_req_id, "phase": _one_of(PROGRESS_PHASES),
                 "frac": lambda v: _is_num(v) and 0 <= v <= 1},
    "lease": {"req_id": _is_req_id, "state": _one_of(LEASE_STATES)},
    "models": {"req_id": _opt(_is_req_id), "reason": _one_of(MODELS_REASONS),
               "loaded": _is_loaded_list, "vram_reserved_mb": _opt(_is_num),
               "rss_mb": _opt(_is_num)},
    "done": {"req_id": _is_req_id, "cmd": _one_of(COMMANDS)},
    "error": {"req_id": _opt(_is_req_id), "cmd": _opt(_one_of(COMMANDS)),
              "code": _one_of(ERROR_CODES), "fatal": _is_bool,
              "message": lambda v: isinstance(v, str) and len(v) <= MESSAGE_MAX_CHARS,
              "details": _opt(lambda v: isinstance(v, dict))},
    "cancelled": {"req_id": _is_req_id, "cmd": _one_of(COMMANDS), "at": _one_of(CANCELLED_AT)},
}
_LEASE_CHECKS: Final[dict[str, dict[str, Callable[[Any], bool]]]] = {
    "waiting": {"holder": _opt(lambda v: isinstance(v, dict)), "waited_s": _is_seconds},
    "holder": {"holder": _opt(lambda v: isinstance(v, dict)), "waited_s": _is_seconds},
    "acquired": {"waited_s": _is_seconds, "max_hold_s": _is_seconds},
    "released": {"held_s": _is_seconds},
}
_DONE_VALUE_CHECKS: Final[dict[str, Callable[[Any], bool]]] = {
    "vram_method": _one_of(VRAM_METHODS),
    "params_resolved": lambda v: isinstance(v, dict),
    "notes": lambda v: isinstance(v, list) and all(isinstance(n, str) for n in v),
}
_PING_STATE: Final = _one_of(PING_STATES)


def _check_fields(event: Mapping[str, Any], checks: Mapping[str, Callable[[Any], bool]],
                  problems: list[str]) -> None:
    for name, check in checks.items():
        if name not in event:
            problems.append(f"lacks {name!r}")
        elif not check(event[name]):
            problems.append(f"bad {name!r}: {_show(event[name])}")


def event_problems(event: Any) -> list[str]:
    """What is wrong with an event's shape (§8.5, §8.8, §8.10); empty when nothing is.

    Every documented field must be present (null where allowed) with its type; fields beyond
    the documented ones are allowed (clients ignore them, §1.6).
    """
    if not isinstance(event, Mapping):
        return ["an event must be an object"]
    name = event.get("ev")
    if not isinstance(name, str) or name not in _EVENT_CHECKS:
        return [f"unknown event {_show(name)}"]
    problems: list[str] = []
    _check_fields(event, _EVENT_CHECKS[name], problems)
    state, cmd = event.get("state"), event.get("cmd")
    if name == "ready" and "req_id" in event:
        problems.append("ready carries no req_id")
    elif name == "lease" and isinstance(state, str) and state in _LEASE_CHECKS:
        _check_fields(event, _LEASE_CHECKS[state], problems)
    elif name == "done" and isinstance(cmd, str) and cmd in DONE_FIELDS:
        problems += [f"done for {cmd} lacks {f!r}" for f in DONE_FIELDS[cmd] if f not in event]
        for field, check in _DONE_VALUE_CHECKS.items():
            if field in event and event[field] is not None and not check(event[field]):
                problems.append(f"bad {field!r}: {_show(event[field])}")
        if cmd == "ping" and "state" in event and not _PING_STATE(event["state"]):
            problems.append(f"bad ping state {_show(event['state'])}")
    return problems


def _checked(event: dict[str, Any]) -> dict[str, Any]:
    problems = event_problems(event)
    if problems:
        raise EventError(f"{event.get('ev')} event: {'; '.join(problems)}")
    return event


def ready_event(*, host: str, env: str, pid: int, fake: bool, code_sha256: str,
                registry_sha256: str, env_lock_sha256: str | None, python: str,
                torch: str | None, torch_imported: bool, cuda_available: bool | None,
                cuda_initialized: bool, device: str, cuda_visible_devices: str | None,
                lease: bool, oom_score_adj: int, tasks: Iterable[str],
                limits: Mapping[str, float], models: Iterable[Mapping[str, Any]],
                app_version: str | None = None) -> dict[str, Any]:
    """§8.5's ``ready``, sent once, first. ``app_version`` defaults to ``config.VERSION``."""
    if app_version is None:
        from .config import VERSION
        app_version = VERSION
    return _checked({
        "ev": "ready", "protocol": PROTOCOL_VERSION, "host": host, "env": env, "pid": pid,
        "fake": fake, "app_version": app_version, "code_sha256": code_sha256,
        "registry_sha256": registry_sha256, "env_lock_sha256": env_lock_sha256,
        "python": python, "torch": torch, "torch_imported": torch_imported,
        "cuda_available": cuda_available, "cuda_initialized": cuda_initialized,
        "device": device, "cuda_visible_devices": cuda_visible_devices, "lease": lease,
        "oom_score_adj": oom_score_adj, "tasks": list(tasks), "limits": dict(limits),
        "models": [dict(m) for m in models],
    })


def progress_event(req_id: str, phase: str, frac: float) -> dict[str, Any]:
    return _checked({"ev": "progress", "req_id": req_id, "phase": phase, "frac": frac})


def lease_event(req_id: str, state: str, *, holder: Mapping[str, Any] | None = None,
                waited_s: float | None = None, max_hold_s: float | None = None,
                held_s: float | None = None) -> dict[str, Any]:
    """§8.10 item 3: ``waiting``/``holder`` carry ``holder`` and ``waited_s``; ``acquired``
    carries ``waited_s`` and ``max_hold_s``; ``released`` carries ``held_s``."""
    event: dict[str, Any] = {"ev": "lease", "req_id": req_id, "state": state}
    if state in ("waiting", "holder"):
        event.update(holder=None if holder is None else dict(holder), waited_s=waited_s)
    elif state == "acquired":
        event.update(waited_s=waited_s, max_hold_s=max_hold_s)
    elif state == "released":
        event.update(held_s=held_s)
    return _checked(event)


def models_event(req_id: str | None, reason: str, loaded: Iterable[Mapping[str, Any]],
                 vram_reserved_mb: float | None, rss_mb: float | None) -> dict[str, Any]:
    """Sent whenever the set of loaded models changes (§8.8 rule 5). ``loaded`` items are
    ``{"model_key", "vram_mb", "voices_cached"}``."""
    return _checked({"ev": "models", "req_id": req_id, "reason": reason,
                     "loaded": [dict(m) for m in loaded], "vram_reserved_mb": vram_reserved_mb,
                     "rss_mb": rss_mb})


def done_event(req_id: str, cmd: str, payload: Mapping[str, Any] | None = None,
               **fields: Any) -> dict[str, Any]:
    """``{"ev": "done", "req_id", "cmd", …payload}``; every documented field of ``cmd``'s
    payload must be present (``DONE_FIELDS``)."""
    body = dict(payload or {})
    body.update(fields)
    clash = sorted({"ev", "req_id", "cmd"} & body.keys())
    if clash:
        raise EventError(f"a done payload can't set {clash}")
    return _checked({"ev": "done", "req_id": req_id, "cmd": cmd, **body})


def error_event(req_id: str | None, cmd: str | None, code: str, message: BaseException | str | None,
                *, fatal: bool | None = None,
                details: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """§8.8: ``fatal`` defaults to the code's (§8.12.1); ``message`` is cleaned (rule 3)."""
    if code not in ERROR_CODES:
        raise EventError(f"unknown host error code {code!r}")
    return _checked({"ev": "error", "req_id": req_id, "cmd": cmd, "code": code,
                     "message": clean_message(message) or code,
                     "fatal": ERROR_CODES[code] if fatal is None else bool(fatal),
                     "details": None if details is None else dict(details)})


def cancelled_event(req_id: str, cmd: str, at: str) -> dict[str, Any]:
    return _checked({"ev": "cancelled", "req_id": req_id, "cmd": cmd, "at": at})


class ProgressLimiter:
    """§8.8 rule 2 for one command: ``frac`` is 0 when the work starts and 1 before ``done``,
    never decreases, and updates between those go at least 0.1 s apart (at most 10 a second).

    ``emit`` receives each event to send (a :meth:`ProtocolWriter.emit`). Out-of-range or
    decreasing values from a backend are held at the bounds: progress is a display, not data.
    """

    def __init__(self, req_id: str, phase: str, emit: Callable[[dict[str, Any]], Any], *,
                 max_hz: float = PROGRESS_MAX_HZ,
                 clock: Callable[[], float] = time.monotonic) -> None:
        if phase not in PROGRESS_PHASES:
            raise ValueError(f"unknown progress phase {phase!r}")
        self.req_id = req_id
        self.phase = phase
        self.frac = 0.0
        self.started = False
        self.finished = False
        self._emit = emit
        self._clock = clock
        self._interval = 1.0 / max_hz
        self._last_t = 0.0

    def _send(self, frac: float) -> None:
        self.frac = frac
        self._last_t = self._clock()
        self._emit(progress_event(self.req_id, self.phase, frac))

    def start(self) -> None:
        if not self.started:
            self.started = True
            self._send(0.0)

    def update(self, frac: float, phase: str | None = None) -> bool:
        """Report ``frac``; True when an event was sent."""
        if phase is not None:
            if phase not in PROGRESS_PHASES:
                raise ValueError(f"unknown progress phase {phase!r}")
            self.phase = phase
        if self.finished:
            return False
        if not self.started:
            self.start()
        value = min(max(float(frac), 0.0), 1.0) if _is_num(frac) else self.frac
        too_soon = self._clock() - self._last_t < self._interval - 1e-6   # float tolerance
        if value <= self.frac or value >= 1.0 or too_soon:
            return False
        self._send(value)
        return True

    def finish(self) -> None:
        """Send ``frac`` 1, once, before the command's ``done``."""
        if not self.finished:
            self.start()
            self.finished = True
            self._send(1.0)


# ---------------------------------------------------------------------------
# ready: limits, code_sha256 and the client's checks (§8.5, §8.11.2, §8.15)
# ---------------------------------------------------------------------------

def default_limits(fake: bool, time_scale: float = 1.0) -> dict[str, float]:
    """§8.11.2's ``ready.limits``; fake values are multiplied by ``time_scale`` (§9.6.5)."""
    if not fake:
        return dict(REAL_LIMITS)
    if not (_is_num(time_scale) and time_scale > 0):
        raise ValueError(f"time_scale must be a positive number, not {time_scale!r}")
    return {key: value * time_scale for key, value in FAKE_LIMITS.items()}


def worker_module_files(package_dir: str | Path | None = None) -> list[tuple[str, Path]]:
    """The worker-side files that exist, as (path relative to the package, path), in path order."""
    root = PACKAGE_DIR if package_dir is None else Path(package_dir)
    found = [(name, root / name) for name in WORKER_MODULES if (root / name).is_file()]
    for folder in WORKER_MODULE_DIRS:
        if (root / folder).is_dir():
            found += [(f"{folder}/{p.name}", p) for p in (root / folder).glob("*.py") if p.is_file()]
    return sorted(found, key=lambda item: item[0])


def code_sha256(package_dir: str | Path | None = None) -> str:
    """§8.5: SHA-256 over the worker-side modules' source in path order (§8.15).

    Each file enters as ``<relative path>\\n<byte length>\\n<bytes>``, so moving code between
    files still changes the hash. The engine computes it once at start and compares every
    host's ``ready`` against that value.
    """
    digest = hashlib.sha256()
    for rel, path in worker_module_files(package_dir):
        data = path.read_bytes()
        digest.update(f"{rel}\n{len(data)}\n".encode("utf-8"))
        digest.update(data)
    return digest.hexdigest()


def check_ready(event: Any, *, host: str, fake: bool, device: str, code_sha256: str,
                registry_sha256: str, env_lock_sha256: str | None = None,
                cpu_nq: bool = False) -> tuple[str, str] | None:
    """The client's checks of ``ready`` (§8.5), in table order: None when it passes, else
    ``(client error code, message)``. A malformed ``ready`` is ``protocol_mismatch``."""
    if not isinstance(event, Mapping) or event.get("ev") != "ready":
        return "protocol_mismatch", "the host's first event was not ready"
    version = event.get("protocol")
    if not _is_int(version) or version != PROTOCOL_VERSION:
        return "protocol_mismatch", (f"the host speaks protocol {_show(version)}; "
                                     f"the engine speaks {PROTOCOL_VERSION}")
    problems = event_problems(event)
    if problems:
        return "protocol_mismatch", "ready is malformed: " + "; ".join(problems[:3])
    if event["fake"] is not bool(fake):
        return "wrong_mode", f"the host has fake={event['fake']}; the engine runs fake={bool(fake)}"
    if event["host"] != host or event["device"] != device:
        return "wrong_mode", (f"asked for host {host} on {device}; got {event['host']} on "
                              f"{event['device']}")
    if event["code_sha256"] != code_sha256 or event["registry_sha256"] != registry_sha256:
        return "code_mismatch", CODE_MISMATCH_MESSAGE
    if not fake and (env_lock_sha256 is None or event["env_lock_sha256"] != env_lock_sha256):
        return "env_mismatch", "the host's environment isn't the one its lock file describes"
    if event["cuda_initialized"]:
        return "cuda_at_start", "the host initialised CUDA before ready"
    if cpu_nq and (event["cuda_visible_devices"] != "" or event["lease"]):
        return "wrong_mode", "a CPU NQ worker must have CUDA_VISIBLE_DEVICES='' and no lease"
    return None


# ---------------------------------------------------------------------------
# Exit (§8.11.3)
# ---------------------------------------------------------------------------

def describe_exit(returncode: int | None) -> str:
    """A host's return code for logs: a §8.11.3 name, or the signal that killed it."""
    if returncode is None:
        return "still running"
    if returncode < 0:
        try:
            return f"killed by {signal.Signals(-returncode).name}"
        except ValueError:
            return f"killed by signal {-returncode}"
    name = EXIT_NAMES.get(returncode)
    return f"exit {returncode} ({name})" if name else f"exit {returncode}"


def exit_now(code: int) -> NoReturn:
    """End the host with ``os._exit``, never interpreter finalisation (§8.11.3): after a CUDA
    error finalisation would run destructors on a broken context, and the reader thread may be
    blocked in ``read`` (the sister app's ``_exit_now``). Every event is already flushed by
    the writer."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.flush()
        except (OSError, ValueError, AttributeError):
            pass
    os._exit(code)


# ---------------------------------------------------------------------------
# The host: start-up hardening (§8.3, §10.3.3, §10.4.5) and signals (§8.11.5)
# ---------------------------------------------------------------------------

PARENT_PID_ENV: Final = "VOXPOP_PARENT_PID"
LEASE_FD_ENV: Final = "VOXPOP_LEASE_FD"
PR_SET_PDEATHSIG: Final = 1                      # <linux/prctl.h>
LEASE_FD_INVALID: Final = "lease_fd_invalid"     # §10.3.3; sent as a fatal `internal` (errata)
DRAIN_SIGNALS: Final = (signal.SIGTERM, signal.SIGINT)
IDLE_POLL_S: Final = 0.05      # the main thread notices a drain signal at least this often
TEARDOWN_PURPOSE: Final = "teardown"
PROGRESS_PHASE_OF: Final[dict[str, str]] = {"load": "loading", "voice.prepare": "preparing",
                                            "tts.generate": "generating",
                                            "asr.transcribe": "transcribing"}
HOST_READER_THREAD: Final = "vp-host-stdin"


class StartupError(Exception):
    """A start-up check failed before ``ready`` (exit 1, §8.11.3). ``reason`` is a short code
    sent in the error's ``details`` (``lease_fd_invalid``, ``cuda_visible``, ...)."""

    def __init__(self, message: str, *, reason: str = "startup") -> None:
        super().__init__(message)
        self.reason = reason


def _raw_stderr(text: str) -> None:
    """One ``os.write`` to fd 2: safe in a signal handler, which must take no stream lock."""
    try:
        os.write(2, text.encode("utf-8", "replace"))
    except OSError:
        pass


def claim_stdout() -> int:
    """§8.3 step 2 (the sister app's ``_claim_stdout``): the protocol stream becomes a private,
    non-inheritable duplicate of fd 1, and fd 1 is pointed at stderr, so any ``print``,
    native-library output or child output lands in the log (lesson P5). Returns the new fd."""
    for stream in (sys.stdout, sys.__stdout__):
        try:
            if stream is not None:
                stream.flush()
        except (OSError, ValueError):
            pass
    protocol_fd = os.dup(1)
    os.set_inheritable(protocol_fd, False)
    os.dup2(2, 1)
    sys.stdout = sys.stderr
    return protocol_fd


def arm_parent_death_signal(sig: int = signal.SIGTERM, *,
                            log: Callable[[str], None] = log_line) -> bool:
    """§8.3 step 4: the kernel sends ``sig`` when the engine's spawning thread exits. SIGTERM,
    not the sister app's uncatchable signal, so a host whose engine dies drains (PLAN §6 Rule 5).
    A failure is logged and stdin EOF still starts the drain. Returns whether it is armed."""
    try:
        import ctypes
        libc = ctypes.CDLL(None, use_errno=True)
        if libc.prctl(PR_SET_PDEATHSIG, ctypes.c_ulong(int(sig)), ctypes.c_ulong(0),
                      ctypes.c_ulong(0), ctypes.c_ulong(0)) != 0:
            err = ctypes.get_errno()
            raise OSError(err, os.strerror(err))
    except (OSError, AttributeError) as exc:
        log(f"WARNING: could not arm PR_SET_PDEATHSIG ({exc}); relying on stdin EOF instead")
        return False
    return True


def parent_is_gone(environ: Mapping[str, str] | None = None, *,
                   log: Callable[[str], None] = log_line) -> bool:
    """§8.3 step 5 (the sister app's ``_parent_is_gone``): ``getppid()`` is 1, or differs from
    ``VOXPOP_PARENT_PID`` when that is set. The engine then exited before PDEATHSIG was armed
    and the host was reparented (to pid 1, or to a subreaper only that pid reveals)."""
    ppid = os.getppid()
    if ppid == 1:
        return True
    env = os.environ if environ is None else environ
    expected = (env.get(PARENT_PID_ENV) or "").strip()
    if not expected:
        return False     # started by hand or by a test: only the pid-1 rule applies
    if not expected.isdigit():
        log(f"WARNING: ignoring {PARENT_PID_ENV}={expected!r} (not a pid)")
        return False
    return ppid != int(expected)


def engine_pid(environ: Mapping[str, str] | None = None) -> int:
    """The engine's pid: ``VOXPOP_PARENT_PID`` when it is a pid, else the parent's."""
    env = os.environ if environ is None else environ
    value = (env.get(PARENT_PID_ENV) or "").strip()
    return int(value) if value.isdigit() else os.getppid()


ORPHAN_POLL_S: Final = 0.25      # how often a host, and a fake's long wait, look for the engine


def _quiet(_: str) -> None:
    pass


def engine_is_gone(environ: Mapping[str, str] | None = None) -> bool:
    """:func:`parent_is_gone` without its log line, for the frequent checks below."""
    return parent_is_gone(environ, log=_quiet)


def sleep_unless_orphaned(seconds: float, *, environ: Mapping[str, str] | None = None,
                          poll_s: float = ORPHAN_POLL_S) -> bool:
    """``time.sleep(seconds)``, in slices of at most ``poll_s``, that ends early once the host's
    engine is gone (:func:`engine_is_gone`). Returns True when it ended early.

    The fakes' long waits use it (worker-orphans errata): a fake ``hang`` ignores cancel,
    SIGTERM and stdin (§9.5.3) while its engine lives, but with no engine left nothing could
    ever end it, and §4.6 step 3 has a hung host drain once the engine has exited."""
    end = time.monotonic() + max(0.0, float(seconds))
    while True:
        if engine_is_gone(environ):
            return True
        left = end - time.monotonic()
        if left <= 0:
            return False
        time.sleep(min(left, poll_s))


def watch_engine(on_gone: Callable[[], None], *, environ: Mapping[str, str] | None = None,
                 poll_s: float = ORPHAN_POLL_S) -> threading.Thread:
    """Start a daemon thread that calls ``on_gone()`` once when the engine is gone
    (:func:`engine_is_gone`), then ends. Defence in depth for §8.11.4 (worker-orphans errata):
    PDEATHSIG and stdin EOF normally start the drain first, but neither helps when the drain
    signal is ignored and the pipe's write end lives on in another process."""
    def run() -> None:
        while not engine_is_gone(environ):
            time.sleep(poll_s)
        on_gone()

    thread = threading.Thread(target=run, name="vp-host-engine-watch", daemon=True)
    thread.start()
    return thread


def check_lease_fd(fd: int | str | None, *, fake: bool) -> int:
    """§8.3 step 6, §10.3.3 step 1, §9.2: ``fd`` must be open on a regular file named
    ``nvidia0.lock``, and a fake host refuses the real lease file. Only ``/proc/self/fd`` and
    ``fstat`` are read: a host never opens the lease file itself. Returns the fd number;
    raises ``StartupError`` (``lease_fd_invalid``)."""
    def refuse(why: str) -> StartupError:
        return StartupError(f"the lease fd {fd!r} {why}", reason=LEASE_FD_INVALID)

    if isinstance(fd, bool) or fd is None:
        raise refuse("is missing")
    try:
        number = int(fd)
    except (TypeError, ValueError):
        raise refuse("is not a file descriptor number") from None
    if number < 0:
        raise refuse("is not a file descriptor number")
    try:
        target = os.readlink(f"/proc/self/fd/{number}")
        st = os.fstat(number)
    except OSError:
        raise refuse("is not open") from None
    if not stat.S_ISREG(st.st_mode):
        raise refuse("is not a regular file")
    if os.path.basename(target) != lease.LOCK_NAME:
        raise refuse(f"is not a {lease.LOCK_NAME} file ({target})")
    if fake and lease.is_real_lease_dir(os.path.dirname(target)):
        raise refuse("is the real lease file, which a fake host refuses (§9.2)")
    return number


def _close_fd_quietly(fd: int) -> None:
    try:
        os.close(fd)
    except OSError:
        pass


def protect_lease_fd(fd: int) -> None:
    """§10.3.3 steps 2-4: the lease fd is non-inheritable (no exec'd child gets it), closed in
    any forked child, and ``multiprocessing`` starts fresh ``spawn`` processes without it."""
    os.set_inheritable(fd, False)
    os.register_at_fork(after_in_child=functools.partial(_close_fd_quietly, fd))
    import multiprocessing
    multiprocessing.set_start_method("spawn", force=True)


def write_oom_score_adj(value: int | str | None) -> None:
    """§8.3 step 7: write ``--oom-score-adj`` (0-1000) to ``/proc/self/oom_score_adj``."""
    if value is None:
        return
    try:
        number = int(value)
    except (TypeError, ValueError):
        raise StartupError(f"--oom-score-adj {value!r} is not a number",
                           reason="bad_arguments") from None
    if isinstance(value, bool) or not 0 <= number <= 1000:
        raise StartupError(f"--oom-score-adj must be 0-1000, not {value!r}",
                           reason="bad_arguments")
    try:
        with open("/proc/self/oom_score_adj", "w", encoding="ascii") as f:
            f.write(str(number))
    except OSError as exc:
        raise StartupError(f"cannot write /proc/self/oom_score_adj: {exc.strerror or exc}",
                           reason="oom_score_adj") from None


class HostSignals:
    """§8.3 step 3, §8.11.5, §10.4.5: SIGTERM and SIGINT only record that a drain is due, and
    log it; SIGUSR1 dumps every thread's stack to stderr (``faulthandler``, ``chain=False``) and
    does nothing else; ``faulthandler`` also reports fatal signals.

    The handler takes no lock and logs with one ``os.write``, so it is safe whatever the main
    thread was doing when the signal came; :class:`HostLoop` polls ``signum``."""

    def __init__(self) -> None:
        self.signum: int | None = None     # the first drain signal received
        self.received: list[int] = []
        self._previous: dict[int, Any] = {}
        self._dump = False

    def install(self, *, dump: bool = True) -> HostSignals:
        """Main thread only. ``dump=False`` leaves ``faulthandler`` alone (in-process tests)."""
        if dump:
            faulthandler.enable(file=sys.stderr, all_threads=True)
            faulthandler.register(signal.SIGUSR1, file=sys.stderr, all_threads=True, chain=False)
            self._dump = True
        for sig in DRAIN_SIGNALS:
            self._previous[sig] = signal.signal(sig, self._handle)
        return self

    def restore(self) -> None:
        """Put the previous handlers back (in-process tests)."""
        for sig, previous in self._previous.items():
            signal.signal(sig, signal.SIG_DFL if previous is None else previous)
        self._previous.clear()
        if self._dump:
            faulthandler.unregister(signal.SIGUSR1)
            self._dump = False

    def _handle(self, signum: int, frame: Any) -> None:
        self.received.append(signum)
        if self.signum is None:
            self.signum = signum
        _raw_stderr(f"host {os.getpid()}: received {signal.Signals(signum).name}; draining\n")


# ---------------------------------------------------------------------------
# The lease inside a host (§8.10, §10.3.2, §10.3.3, §10.4.6)
# ---------------------------------------------------------------------------

class LeaseCallError(Exception):
    """A lease call failed with anything but ``EWOULDBLOCK`` (§8.12.1 ``lease_error``)."""


class HostLease:
    """A GPU host's side of the lease, on the open file description (OFD) the engine passed.

    - The engine takes the lease through this same OFD before it sends a leased command and
      releases it after the terminal event (§10.3.2, §10.3.6), so a section's first
      ``LOCK_EX | LOCK_NB`` here is a no-op that succeeds at once (``acquired``, 0 s waited).
    - If it fails, another OFD holds the lease: the engine didn't take it first (a test playing
      the engine, or an engine fault). The host then waits as §10.3.4 says (§8.10 item 4): tries
      0.1 s apart growing x1.5 to 1.0 s, ``waiting`` with the holder, ``holder`` when it changes
      (checked every 1.0 s), a stop check between tries, and ``lease_wait_s``.
    - It never calls ``LOCK_UN``: the engine releases, or the host's exit ends its reference.
    - In a section it writes no notes; the engine owns them. A drain whose engine is gone writes
      the holder note (own pid, purpose ``teardown``) and deletes it just before exiting
      (§10.4.6).
    """

    def __init__(self, fd: int, *, host: str, app: str = lease.APP, engine_pid: int | None = None,
                 log: Callable[[str], None] = log_line,
                 clock: Callable[[], float] = time.monotonic) -> None:
        self.fd = fd
        self.host = host
        self.app = app
        self.engine_pid = engine_pid
        self._log = log
        self._clock = clock
        st = os.fstat(fd)
        self.identity = (st.st_dev, st.st_ino)
        try:
            self.directory: str | None = os.path.dirname(os.readlink(f"/proc/self/fd/{fd}"))
        except OSError:
            self.directory = None
        self.held = False            # this OFD holds the lock, as far as this host knows
        self.holder_note_written = False

    def try_lock(self) -> bool:
        """One ``LOCK_EX | LOCK_NB`` on the host's OFD: False on ``EWOULDBLOCK``."""
        try:
            fcntl.flock(self.fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return False
        except OSError as exc:
            raise LeaseCallError(f"flock(LOCK_EX) on the lease fd failed: "
                                 f"{exc.strerror or exc}") from None
        self.held = True
        return True

    def identify(self) -> tuple[bool, dict[str, Any] | None]:
        """``(held, holder)`` from §10.3.8's identification; ``(True, None)`` when it can't be
        read (the holder object is then null, §8.10 item 3)."""
        if self.directory is None:
            return True, None
        try:
            found = lease.lease_state(self.directory, self.identity, app=self.app,
                                      engine_pid=self.engine_pid)
        except Exception as exc:     # advisory: a wait goes on without it
            self._log(f"lease: could not identify the holder ({type(exc).__name__}: {exc})")
            return True, None
        if not found.held:
            return False, None
        return True, None if found.holder is None else dict(found.holder)

    def wait(self, *, stop: Callable[[], bool], wake: threading.Event | None = None,
             timeout_s: float | None = None,
             on_event: Callable[[str, dict[str, Any] | None, float], None] | None = None,
             ) -> tuple[str, float]:
        """Take the lease for a section: ``(outcome, waited_s)``, where ``outcome`` is
        ``acquired``; ``stopped`` (``stop()`` became true: a cancel, ``shutdown`` or drain; the
        lease was never taken); or ``timeout`` (``timeout_s`` ran out after one last try).
        ``on_event(state, holder, waited_s)`` gets ``waiting`` once, then ``holder`` on each
        change. ``wake`` is set to end a sleep early. Raises ``LeaseCallError``."""
        start = self._clock()
        if stop():
            return "stopped", 0.0
        if self.try_lock():
            return "acquired", 0.0
        deadline = math.inf if timeout_s is None else start + timeout_s

        def publish(state: str, holder: dict[str, Any] | None) -> None:
            if on_event is not None:
                on_event(state, holder, round(max(0.0, self._clock() - start), 3))

        _, holder = self.identify()
        publish("waiting", holder)
        identify_at = self._clock() + lease.HOLDER_RECHECK_S
        for delay in lease.poll_delays():
            until = min(self._clock() + delay, deadline)
            while True:
                now = self._clock()
                if stop():
                    return "stopped", now - start
                if now >= until:
                    break
                if now >= identify_at:
                    identify_at = now + lease.HOLDER_RECHECK_S
                    held, found = self.identify()
                    if not held:
                        break                  # found free: try at once
                    if found != holder:
                        holder = found
                        publish("holder", holder)
                    continue
                pause = min(min(until, identify_at) - now, IDLE_POLL_S)
                if wake is not None:
                    wake.wait(pause)
                else:
                    time.sleep(pause)
            if self.try_lock():
                return "acquired", self._clock() - start
            if self._clock() >= deadline:
                return "timeout", self._clock() - start
        raise AssertionError("poll_delays() never ends")   # pragma: no cover

    def teardown(self, *, engine_gone: bool) -> float:
        """A drain's ``LOCK_EX`` (§8.11.4 step 4, §10.4.6 step 3): one non-blocking try, then
        §10.3.4's polling with no time limit, so a context is never torn down during another
        app's section. A no-op when the engine holds the lease through this OFD. When the engine
        is gone, the holder note names this host (own pid, ``teardown``). Never ``LOCK_UN``.
        Returns the seconds waited."""
        start = self._clock()
        if not self.try_lock():
            _, holder = self.identify()
            self._log(f"drain: waiting for the GPU lease before tearing down; holder {holder}")
            for delay in lease.poll_delays():
                time.sleep(delay)
                if self.try_lock():
                    break
            self._log(f"drain: took the GPU lease after {self._clock() - start:.1f} s")
        if engine_gone:
            self._write_teardown_note()
        return self._clock() - start

    def _write_teardown_note(self) -> None:
        if self.directory is None:
            return
        pid = os.getpid()
        ticks = lease.start_ticks(pid)
        try:
            if ticks is None:
                raise OSError(f"cannot read the start time of process {pid}")
            note = lease.Note(app=self.app, pid=pid, pid_start_ticks=ticks,
                              purpose=TEARDOWN_PURPOSE, since=lease.instant(), host=self.host)
            lease.write_holder_note(self.directory, note)
        except (OSError, ValueError) as exc:     # notes are advisory; the lock is the truth
            self._log(f"drain: could not write the holder note ({exc})")
            return
        self.holder_note_written = True

    def finish(self) -> None:
        """Just before the exit: delete the holder note this host wrote (§10.4.6 step 5)."""
        if self.holder_note_written and self.directory is not None:
            try:
                lease.delete_holder_note(self.directory)
            except OSError as exc:
                self._log(f"drain: could not delete the holder note ({exc})")
            self.holder_note_written = False


# ---------------------------------------------------------------------------
# The host loop (§8.7, §8.10, §8.11)
# ---------------------------------------------------------------------------

class CommandCancelled(Exception):
    """Raised at a command's checkpoints once a cancel, ``shutdown`` or drain asked it to stop
    (§8.11.1). ``at`` becomes the ``cancelled`` event's ``at``."""

    def __init__(self, at: str = "section") -> None:
        if at not in CANCELLED_AT:
            raise ValueError(f"unknown cancel point {at!r}")
        super().__init__(at)
        self.at = at


_STAGE_STATE: Final[dict[str, str]] = {"lease_wait": "waiting_lease", "section": "in_section",
                                       "writing": "writing"}


class _Entry:
    """One main-thread command: queued, then running (stage ``lease_wait``, ``section``,
    ``writing``). ``cancel`` is set by a cancel, ``shutdown`` or a drain; ``cancelled_by`` says
    which came first."""
    __slots__ = ("command", "cancel", "cancelled_by", "stage", "started", "last_progress")

    def __init__(self, command: Command) -> None:
        self.command = command
        self.cancel = threading.Event()
        self.cancelled_by: str | None = None
        self.stage = "queued"
        self.started: float | None = None
        self.last_progress: float | None = None

    def stop(self, by: str) -> None:
        if self.cancelled_by is None:
            self.cancelled_by = by
        self.cancel.set()


def rss_mb() -> float | None:
    """This process's resident memory in MiB, from ``/proc/self/statm`` (no library call)."""
    try:
        with open("/proc/self/statm", "rb") as f:
            pages = int(f.read().split()[1])
    except (OSError, ValueError, IndexError):
        return None
    return round(pages * os.sysconf("SC_PAGE_SIZE") / 1048576, 1)


class CommandContext:
    """What a backend's handler gets for one command. Main thread only.

    - ``step()`` is the model's per-step hook (``cancel: "step"``): it raises
      ``CommandCancelled("section")`` once a cancel, ``shutdown`` or drain asked the command to
      stop. ``unload`` is never stopped once it runs.
    - ``progress(frac, phase)`` reports progress; it is sent only when the command asked for it,
      through §8.8 rule 2's limiter (0 at the start and 1 before ``done`` are sent for it).
    - ``output(path)`` registers an output file before it is written: a command that ends
      cancelled or failed leaves none (§8.11.1).
    - ``gpu_done()`` marks the end of GPU work (§8.10 item 2, §10.3.5): it synchronises, the
      command is then ``writing``, and a cancel that came during the call wins there
      (``after_call``), so a discarded output is never written.
    """

    def __init__(self, loop: HostLoop, entry: _Entry) -> None:
        self._loop = loop
        self._entry = entry
        self.command = entry.command
        self.req_id = entry.command.req_id
        self.cmd = entry.command.cmd
        self.model = entry.command.model
        self.cancellable = self.cmd in CANCELLABLE_COMMANDS
        self.cancel_mode = loop.backend.cancel_mode(entry.command)
        self.leased = False                    # running inside a lease section
        self.lease_wait_s: float | None = None
        self.acquired_at: float | None = None
        self.synchronized = False
        self.outputs: list[str] = []
        self.progress_limiter: ProgressLimiter | None = None

    def __getitem__(self, key: str) -> Any:
        return self.command[key]

    @property
    def stage(self) -> str:
        return self._entry.stage

    @property
    def cancel_requested(self) -> bool:
        """A cancel, ``shutdown`` or drain asked this command to stop (never for ``unload``)."""
        return self.cancellable and self._loop.stop_requested(self._entry)

    def step(self) -> None:
        """The model step hook: stops the command here once a stop was asked for."""
        self._entry.last_progress = self._loop.clock()
        if self.cancel_requested:
            raise CommandCancelled("section")

    def progress(self, frac: float, phase: str | None = None) -> None:
        self._entry.last_progress = self._loop.clock()
        limiter = self._limiter(phase)
        if limiter is not None:
            limiter.update(frac, phase)

    def _limiter(self, phase: str | None = None) -> ProgressLimiter | None:
        if not self.command.progress:
            return None
        if self.progress_limiter is None:
            first = phase or PROGRESS_PHASE_OF.get(self.cmd)
            if first is None:
                return None
            self.progress_limiter = ProgressLimiter(self.req_id, first, self._loop.writer.emit,
                                                    clock=self._loop.clock)
            self.progress_limiter.start()
        return self.progress_limiter

    def output(self, path: str | os.PathLike[str]) -> str:
        p = os.fspath(path)
        if p not in self.outputs:
            self.outputs.append(p)
        return p

    def gpu_done(self) -> None:
        self._loop.synchronize(self)
        self._loop.set_stage(self._entry, "writing")
        if self.cancel_requested:
            raise CommandCancelled("after_call")

    @property
    def lease_hold_s(self) -> float | None:
        if self.acquired_at is None:
            return None
        return round(max(0.0, self._loop.clock() - self.acquired_at), 3)

    def emit(self, event: Mapping[str, Any]) -> bool:
        return self._loop.writer.emit(event)


class HostBackend:
    """What a host plugs into :class:`HostLoop`; subclass it. Handlers run on the main thread,
    one command at a time. ``status`` is read only at command boundaries, so ``ping`` never
    calls a model library or CUDA (§8.7.7)."""

    def handle(self, ctx: CommandContext) -> Mapping[str, Any]:
        """Run ``load``, ``unload``, ``voice.prepare``, ``tts.generate`` or ``asr.transcribe``
        and return its ``done`` payload (every ``DONE_FIELDS`` field; the loop fills
        ``lease_wait_s`` and ``lease_hold_s`` when absent). Use ``ctx.step()``,
        ``ctx.progress()``, ``ctx.output()`` and ``ctx.gpu_done()``. Raise ``HostError`` for an
        expected failure; any other exception goes through :meth:`classify` (§8.12.3)."""
        raise HostError("bad_request", f"this host does not serve {ctx.cmd}")

    def needs_lease(self, command: Command) -> bool:
        """Whether ``command`` runs as a leased section (§8.10 item 1). A ``voice.prepare``
        cache hit says no."""
        return command.cmd in LEASED_COMMANDS

    def cancel_mode(self, command: Command) -> str:
        """``step`` or ``call`` (§8.6): the model's; ``call`` without a model."""
        return command.model.cancel if command.model is not None else "call"

    def audio_duration_s(self, command: Command) -> float | None:
        """An ``asr.transcribe`` input's duration, for its bound; None when unknown."""
        return None

    def max_hold_s(self, command: Command, limits: Mapping[str, float]) -> float:
        """The section's bound, sent in ``acquired`` (§8.11.2): ``ready.limits`` with the
        model's ``limits`` over them."""
        merged = dict(limits)
        if command.model is not None:
            merged.update({k: v for k, v in command.model.limits.items() if _is_num(v)})
        if command.cmd == "tts.generate":
            return merged["generate_base_s"] + merged["generate_s_per_char"] * len(command["text"])
        if command.cmd == "asr.transcribe":
            audio_s = self.audio_duration_s(command) or 0.0
            return merged["transcribe_base_s"] + merged["transcribe_s_per_audio_s"] * audio_s
        key = {"load": "load_s", "voice.prepare": "prepare_s"}.get(command.cmd, "unload_s")
        return merged[key]

    def synchronize(self) -> None:
        """Return once the device has finished (§8.10 item 2, §10.3.5): torch hosts call
        ``torch.cuda.synchronize()``; CTranslate2 and ONNX results are already in host memory.
        Fake backends record the call."""

    def has_cuda_context(self) -> bool:
        """Whether this process created a CUDA context (a fake one counts): a drain without one
        exits at once (§8.11.4)."""
        return False

    def status(self) -> Mapping[str, Any]:
        """``{"loaded": [{"model_key", "vram_mb", "voices_cached"}], "vram_reserved_mb"}``,
        cached at command boundaries for ``ping`` and ``models`` events."""
        return {"loaded": [], "vram_reserved_mb": None}

    def unload_all(self) -> list[str]:
        """Unload every model and free memory (``empty_cache``), for ``shutdown`` and a drain.
        Returns the keys unloaded."""
        return []

    def discard(self, ctx: CommandContext, payload: Mapping[str, Any] | None) -> None:
        """Undo a command whose result is discarded because a cancel came after its call; the
        loop deletes the output files itself. A ``load`` may unload here."""

    def classify(self, exc: BaseException, command: Command) -> HostError:
        """§8.12.3; an adapter passes its documented out-of-memory equivalents here."""
        return classify_exception(exc, default="load" if command.cmd == "load" else "internal")

    def free_memory(self, error: HostError) -> None:
        """After an ``oom``, once every reference to the failed call is gone (§8.12.3)."""


class HostLoop:
    """The host's command loop: a reader thread and the main thread (§8.7, §8.10, §8.11).

    - The reader thread reads stdin with :func:`read_lines` and parses each line. It answers
      ``ping`` and ``cancel`` at once (§8.7.6, §8.7.7), refuses commands during ``shutdown`` or a
      drain (``shutting_down``), and queues everything else.
    - The main thread runs the queue in order, one command at a time: the lease section
      (:class:`HostLease`), the backend's handler, the synchronise point, the terminal event.
    - A drain (§8.11.4) starts on SIGTERM or SIGINT, stdin EOF without ``shutdown``, a failed
      write to the event pipe, or ``lease_error``. ``run`` returns the exit code (§8.11.3); the
      host's ``main`` passes it to :func:`exit_now`.
    """

    def __init__(self, backend: HostBackend, writer: ProtocolWriter, parser: CommandParser, *,
                 host: str, lease: HostLease | None = None,
                 limits: Mapping[str, float] | None = None, signals: HostSignals | None = None,
                 environ: Mapping[str, str] | None = None, log: Callable[[str], None] = log_line,
                 clock: Callable[[], float] = time.monotonic, poll_s: float = IDLE_POLL_S) -> None:
        self.backend = backend
        self.writer = writer
        self.parser = parser
        self.host = host
        self.lease = lease
        self.limits = dict(default_limits(parser.fake) if limits is None else limits)
        self.signals = signals
        self.environ = os.environ if environ is None else environ
        self.clock = clock
        self._log = log
        self._poll_s = poll_s
        self._lock = threading.RLock()
        self._wake = threading.Event()
        self._queue: collections.deque[_Entry] = collections.deque()
        self._running: _Entry | None = None
        self._stopping: str | None = None          # "shutting_down" or "draining"
        self._drain_reason: str | None = None
        self._signal_seen = False
        self._eof = False
        self._lease_failed = False
        self._status: dict[str, Any] = {"loaded": [], "vram_reserved_mb": None}
        self.reader: threading.Thread | None = None
        writer.set_on_broken(lambda exc: self.request_drain("the event pipe is closed"))

    # -- running -----------------------------------------------------------------------------

    def run(self, stdin_fd: int, ready: Mapping[str, Any] | None = None) -> int:
        """Send ``ready``, then serve until ``shutdown`` (0), a drain (4) or a fatal CUDA error
        (2). Main thread. A malformed ``ready`` raises ``EventError`` (a start-up failure)."""
        if self.signals is not None and self.signals.signum is not None:
            self._log("a drain signal came before ready: exiting")
            return EXIT_DRAINED
        if ready is not None:
            self.writer.emit(ready)
        if self.writer.broken:
            self.request_drain("the event pipe is closed")
        self._refresh_status()
        self.reader = threading.Thread(target=self._read, args=(stdin_fd,),
                                       name=HOST_READER_THREAD, daemon=True)
        self.reader.start()
        try:
            return self._serve()
        except Exception:      # a host bug: still tear down safely, holding the lease
            self._log(f"host loop failed:\n{traceback.format_exc()}")
            self.request_drain("internal error in the host loop")
            return self._drain(self._drain_reason or "internal error")

    def _serve(self) -> int:
        while True:
            self._wake.clear()
            reason = self._drain_due()
            if reason is not None:
                return self._drain(reason)
            entry = self._take()
            if entry is None:
                self._wake.wait(self._poll_s)
                continue
            if entry.command.cmd == "shutdown":
                return self._shutdown(entry)
            code = self._run_command(entry)
            if code is not None:
                return code

    def _take(self) -> _Entry | None:
        with self._lock:
            if not self._queue:
                return None
            entry = self._queue.popleft()
            entry.started = self.clock()
            self._running = entry
            return entry

    # -- stop requests -------------------------------------------------------------------------

    def request_drain(self, reason: str) -> None:
        """Start a drain (§8.11.4) from any thread but a signal handler. Ignored during
        ``shutdown``, when the engine holds the lease and the host already stops."""
        with self._lock:
            if self._stopping == "shutting_down":
                self._log(f"{reason} during shutdown: nothing changes")
                return
            if self._drain_reason is None:
                self._drain_reason = reason
                self._log(f"drain requested: {reason}")
            running = self._running
        if running is not None:
            running.stop("drain")
        self._wake.set()

    def _drain_due(self) -> str | None:
        signals = self.signals
        if signals is not None and signals.signum is not None and not self._signal_seen:
            self._signal_seen = True
            self.request_drain(signal.Signals(signals.signum).name)
        return self._drain_reason

    def stop_requested(self, entry: _Entry) -> bool:
        """Whether ``entry`` must stop at its next checkpoint (lock-free: read by checkpoints)."""
        if entry.cancel.is_set() or self._drain_reason is not None:
            return True
        signals = self.signals
        return (signals is not None and signals.signum is not None
                and self._stopping != "shutting_down")

    def set_stage(self, entry: _Entry, stage: str) -> None:
        with self._lock:
            entry.stage = stage

    # -- the reader thread -----------------------------------------------------------------------

    def _read(self, fd: int) -> None:
        try:
            for raw in read_lines(fd):
                try:
                    self._on_line(raw)
                except Exception:
                    self._log(f"protocol: failed to handle a command:\n{traceback.format_exc()}")
                    self.writer.emit(error_event(None, None, "internal",
                                                 "the host failed to handle a command line"))
        except OSError as exc:
            self._log(f"protocol: reading stdin failed ({exc})")
        finally:
            with self._lock:
                self._eof = True
                shutting_down = self._stopping == "shutting_down"
            if shutting_down:
                self._log("stdin closed after shutdown")
            else:
                self.request_drain("stdin closed without shutdown")

    def _on_line(self, raw: bytes | None) -> None:
        try:
            command = self.parser.parse(raw)
        except HostError as err:
            self.writer.emit(err.event())
            return
        if command is None:
            return
        if command.cmd == "ping":
            self.writer.emit(self._ping(command))
            return
        if command.cmd == "cancel":
            self._cancel(command)
            return
        refused: str | None = None
        ended: list[_Entry] = []
        with self._lock:
            draining = self._drain_reason is not None or (
                self.signals is not None and self.signals.signum is not None)
            if self._stopping is not None or draining:
                refused = self._stopping or "draining"
            elif command.cmd == "shutdown":
                self._stopping = "shutting_down"
                ended = list(self._queue)
                self._queue.clear()
                if self._running is not None:
                    self._running.stop("shutdown")
                self._queue.append(_Entry(command))
            else:
                self._queue.append(_Entry(command))
        if refused is not None:
            what = "shutting down" if refused == "shutting_down" else "draining"
            self.writer.emit(HostError("shutting_down", f"{command.cmd} refused: the host is {what}")
                             .event(command.req_id, command.cmd))
        for entry in ended:
            self.writer.emit(HostError("shutting_down", "the host is shutting down")
                             .event(entry.command.req_id, entry.command.cmd))
        self._wake.set()

    def _cancel(self, command: Command) -> None:
        """§8.7.6: ``done`` with ``found`` at once; a queued target then ends ``cancelled``
        ``queued`` here, a running one at its next checkpoint (§8.11.1)."""
        target = command["target"]
        found = False
        dropped: _Entry | None = None
        with self._lock:
            for entry in self._queue:
                if entry.command.req_id == target:
                    found = True
                    if entry.command.cmd != "shutdown":     # shutdown can't be cancelled
                        dropped = entry
                    break
            if dropped is not None:
                self._queue.remove(dropped)
            running = self._running
            if not found and running is not None and running.command.req_id == target:
                found = True
                running.stop("cancel")
        self.writer.emit(done_event(command.req_id, "cancel", target=target, found=found))
        if dropped is not None:
            self.writer.emit(cancelled_event(target, dropped.command.cmd, "queued"))
        self._log(f"cancel {target}: " + ("found" if found else "no such queued or running command"))

    def _ping(self, command: Command) -> dict[str, Any]:
        """§8.7.7, on the reader thread: values cached at the last command boundary."""
        now = self.clock()
        signals = self.signals
        with self._lock:
            running = self._running
            if self._stopping == "draining" or self._drain_reason is not None or (
                    signals is not None and signals.signum is not None
                    and self._stopping is None):
                state = "draining"
            elif self._stopping == "shutting_down":
                state = "shutting_down"
            elif running is None:
                state = "idle"
            else:
                state = _STAGE_STATE.get(running.stage, "in_section")
            info = None if running is None else {
                "req_id": running.command.req_id, "cmd": running.command.cmd,
                "since_s": round(max(0.0, now - (running.started or now)), 3),
                "last_progress_s": None if running.last_progress is None
                else round(max(0.0, now - running.last_progress), 3)}
            status = self._status
            held = self.lease is not None and self.lease.held
        return done_event(command.req_id, "ping", state=state, running=info,
                          loaded=[dict(m) for m in status["loaded"]],
                          vram_reserved_mb=status["vram_reserved_mb"], rss_mb=rss_mb(),
                          lease_held=held)

    # -- the main thread: one command --------------------------------------------------------------

    def _run_command(self, entry: _Entry) -> int | None:
        command = entry.command
        ctx = CommandContext(self, entry)
        failure: HostError | None = None
        payload: Mapping[str, Any] | None = None
        try:
            if entry.cancel.is_set() or self._drain_reason is not None:
                return self._not_started(ctx)
            if self.lease is not None and self.backend.needs_lease(command):
                if self._enter_section(ctx):
                    return None
            else:
                self.set_stage(entry, "section")
            ctx._limiter()
            payload = self.backend.handle(ctx)
        except CommandCancelled as stop:
            return self._end_cancelled(ctx, stop.at)
        except HostError as err:
            failure = err
        except Exception as exc:
            self._log(f"{command.cmd} {command.req_id} failed:\n{traceback.format_exc()}")
            failure = self.backend.classify(exc, command)    # strings only: drops the tensors
        if failure is not None:
            return self._end_failed(ctx, failure)
        return self._end_done(ctx, payload)

    def _not_started(self, ctx: CommandContext) -> None:
        if ctx._entry.cancelled_by == "cancel":
            self._finish(ctx, cancelled_event(ctx.req_id, ctx.cmd, "queued"))
        else:
            self._finish(ctx, HostError("shutting_down", "the host is stopping")
                         .event(ctx.req_id, ctx.cmd))
        return None

    def _enter_section(self, ctx: CommandContext) -> bool:
        """§8.10 items 2-4: wait for the lease. True when the command already ended (cancelled
        while waiting, ``lease_timeout`` or ``lease_error``), False when its section began."""
        assert self.lease is not None
        entry = ctx._entry
        self.set_stage(entry, "lease_wait")

        def on_event(state: str, holder: dict[str, Any] | None, waited_s: float) -> None:
            self.writer.emit(lease_event(ctx.req_id, state, holder=holder, waited_s=waited_s))

        try:
            outcome, waited = self.lease.wait(stop=lambda: self.stop_requested(entry),
                                              wake=entry.cancel,
                                              timeout_s=ctx.command.lease_wait_s,
                                              on_event=on_event)
        except LeaseCallError as exc:
            self._lease_failed = True
            self._finish(ctx, HostError("lease_error", str(exc)).event(ctx.req_id, ctx.cmd))
            self.request_drain("lease_error")
            return True
        if outcome == "stopped":
            self._finish(ctx, cancelled_event(ctx.req_id, ctx.cmd, "lease_wait"))
            return True
        if outcome == "timeout":
            limit = ctx.command.lease_wait_s
            self._finish(ctx, HostError("lease_timeout", f"no lease within lease_wait_s ({limit} s)",
                                        details={"waited_s": round(waited, 3)})
                         .event(ctx.req_id, ctx.cmd))
            return True
        ctx.leased = True
        ctx.lease_wait_s = round(waited, 3)
        ctx.acquired_at = self.clock()
        bound = round(self.backend.max_hold_s(ctx.command, self.limits), 3)
        self.writer.emit(lease_event(ctx.req_id, "acquired", waited_s=ctx.lease_wait_s,
                                     max_hold_s=bound))
        self.set_stage(entry, "section")
        return False

    def synchronize(self, ctx: CommandContext) -> None:
        """The synchronise point before a section's outputs and terminal event (§10.3.5)."""
        if ctx.leased and not ctx.synchronized:
            ctx.synchronized = True
            self.backend.synchronize()

    def _sync_or_fatal(self, ctx: CommandContext) -> HostError | None:
        try:
            self.synchronize(ctx)
        except Exception as exc:
            self._log(f"synchronising after {ctx.cmd} {ctx.req_id} failed: "
                      f"{type(exc).__name__}: {exc}")
            return self.backend.classify(exc, ctx.command)
        return None

    def _delete_outputs(self, ctx: CommandContext) -> None:
        paths = list(ctx.outputs)
        for field_name in ("out_wav", "out_json"):
            value = ctx.command.args.get(field_name)
            if isinstance(value, str) and value not in paths:
                paths.append(value)
        for path in paths:
            try:
                os.unlink(path)
                self._log(f"{ctx.cmd} {ctx.req_id}: deleted {path}")
            except FileNotFoundError:
                pass
            except OSError as exc:
                self._log(f"{ctx.cmd} {ctx.req_id}: could not delete {path} ({exc})")

    def _end_done(self, ctx: CommandContext, payload: Mapping[str, Any] | None) -> int | None:
        if ctx.cancel_requested:      # cancel wins after the call: its output is discarded
            try:
                self.backend.discard(ctx, payload)
            except Exception:
                self._log(f"discarding {ctx.cmd} {ctx.req_id} failed:\n{traceback.format_exc()}")
            return self._end_cancelled(ctx, "after_call")
        problem = self._sync_or_fatal(ctx)
        if problem is not None:
            return self._end_failed(ctx, problem)
        body = dict(payload or {})
        if ctx.cmd in ("tts.generate", "asr.transcribe"):
            body.setdefault("lease_wait_s", ctx.lease_wait_s)
            body.setdefault("lease_hold_s", ctx.lease_hold_s)
        try:
            event = done_event(ctx.req_id, ctx.cmd, body)
        except EventError as exc:
            event = error_event(ctx.req_id, ctx.cmd, "internal",
                                f"the host built a malformed done event: {exc}")
        if event["ev"] == "done":
            limiter = ctx._limiter()
            if limiter is not None:
                limiter.finish()
        else:
            self._delete_outputs(ctx)
        self._finish(ctx, event)
        return None

    def _end_cancelled(self, ctx: CommandContext, at: str) -> int | None:
        problem = self._sync_or_fatal(ctx)
        if problem is not None and problem.fatal:
            return self._end_failed(ctx, problem)
        self._delete_outputs(ctx)
        self._finish(ctx, cancelled_event(ctx.req_id, ctx.cmd, at))
        return None

    def _end_failed(self, ctx: CommandContext, failure: HostError) -> int | None:
        if failure.fatal and failure.code != "lease_error":
            # §8.12.1 `cuda`: the error, then exit 2 at once, holding whatever it holds.
            self._log(f"fatal {failure.code} in {ctx.cmd} {ctx.req_id}: {failure.message}")
            with self._lock:
                self._running = None
            self.writer.emit(failure.event(ctx.req_id, ctx.cmd))
            return EXIT_FATAL_CUDA
        if ctx.cancel_requested:      # a library swallowed the stop: cancel wins (§8.11.1)
            at = ("section" if ctx.stage != "writing" and ctx.cancel_mode == "step"
                  else "after_call")
            return self._end_cancelled(ctx, at)
        if failure.code == "oom":
            try:
                self.backend.free_memory(failure)
            except Exception:
                self._log(f"freeing memory after oom failed:\n{traceback.format_exc()}")
        problem = self._sync_or_fatal(ctx)
        if problem is not None and problem.fatal:
            return self._end_failed(ctx, problem)
        self._delete_outputs(ctx)
        self._log(f"error ({failure.code}) for {ctx.cmd} {ctx.req_id}: {failure.message}")
        self._finish(ctx, failure.event(ctx.req_id, ctx.cmd))
        if failure.code == "lease_error":
            self._lease_failed = True
            self.request_drain("lease_error")
        return None

    def _finish(self, ctx: CommandContext, event: Mapping[str, Any]) -> None:
        """The command's terminal event. The engine releases the lease after it (§10.3.6)."""
        if ctx.leased and self.lease is not None:
            self.lease.held = False
        self._refresh_status()
        with self._lock:
            if self._running is ctx._entry:
                self._running = None
        self.writer.emit(event)

    def _refresh_status(self) -> None:
        try:
            status = self.backend.status()
            cached = {"loaded": [dict(m) for m in status.get("loaded") or ()],
                      "vram_reserved_mb": status.get("vram_reserved_mb")}
        except Exception:
            self._log(f"reading the backend's status failed:\n{traceback.format_exc()}")
            return
        with self._lock:
            self._status = cached

    def _models_event(self, req_id: str | None) -> None:
        with self._lock:
            status = self._status
        self.writer.emit(models_event(req_id, "shutdown", status["loaded"],
                                      status["vram_reserved_mb"], rss_mb()))

    # -- shutdown and drain ----------------------------------------------------------------------

    def _shutdown(self, entry: _Entry) -> int:
        """§8.7.8: the engine holds the lease; never lock or unlock. Unload, free, synchronise,
        ``done`` with ``unloaded``, exit 0."""
        command = entry.command
        self._log("shutdown requested")
        try:
            unloaded = list(self.backend.unload_all())
            self.backend.synchronize()
        except Exception as exc:
            failure = self.backend.classify(exc, command)
            self._log(f"shutdown: tearing down failed: {failure.code}: {failure.message}")
            with self._lock:
                self._running = None
            self.writer.emit(failure.event(command.req_id, "shutdown"))
            return EXIT_FATAL_CUDA if failure.fatal else EXIT_OK
        self._refresh_status()
        if unloaded:
            self._models_event(command.req_id)
        with self._lock:
            self._running = None
        self.writer.emit(done_event(command.req_id, "shutdown", unloaded=unloaded))
        return EXIT_OK

    def _drain(self, reason: str) -> int:
        """§8.11.4, §10.4.6: no more commands; the running one has already stopped; then, with
        a CUDA context, ``LOCK_EX`` (never ``LOCK_UN``), unload, synchronise; exit 4."""
        with self._lock:
            self._stopping = "draining"
            queued = list(self._queue)
            self._queue.clear()
        self._log(f"draining ({reason})")
        for entry in queued:
            self.writer.emit(HostError("shutting_down", "the host is draining")
                             .event(entry.command.req_id, entry.command.cmd))
        try:
            context = bool(self.backend.has_cuda_context())
        except Exception:
            self._log(f"has_cuda_context failed:\n{traceback.format_exc()}")
            context = True
        if not context:
            self._log("drain: no CUDA context; exiting")
            return EXIT_DRAINED
        try:
            if self.lease is not None and not self._lease_failed:
                engine_gone = self._eof or self.writer.broken or parent_is_gone(self.environ)
                try:
                    self.lease.teardown(engine_gone=engine_gone)
                except LeaseCallError as exc:
                    self._log(f"drain: {exc}; tearing down without further lease calls")
                    self._lease_failed = True
            try:
                unloaded = list(self.backend.unload_all())
                self.backend.synchronize()
            except Exception as exc:
                failure = self.backend.classify(exc, Command("shutdown", "drain", {}))
                self._log(f"drain: tearing down failed: {failure.code}: {failure.message}")
                return EXIT_FATAL_CUDA if failure.code == "cuda" else EXIT_DRAINED
            self._refresh_status()
            if unloaded:
                self._models_event(None)
            self._log(f"drained: unloaded {unloaded}")
            return EXIT_DRAINED
        finally:
            if self.lease is not None:
                self.lease.finish()


# ---------------------------------------------------------------------------
# A host's start and end (§8.3, §8.11.3)
# ---------------------------------------------------------------------------

@dataclass
class HostStart:
    """What :func:`start_host` leaves for steps 8-9 and the loop."""
    protocol_fd: int
    writer: ProtocolWriter
    signals: HostSignals
    lease_fd: int | None
    pdeathsig: bool


def fail_startup(writer: ProtocolWriter | None, exc: BaseException, *,
                 log: Callable[[str], None] = log_line) -> NoReturn:
    """Exit 1 before ``ready`` (§8.11.3): a fatal ``internal`` error naming the problem first
    (``details.reason``, e.g. ``lease_fd_invalid``) when stdout works."""
    reason = getattr(exc, "reason", "startup")
    log(f"cannot start: {exc}")
    if writer is not None:
        try:
            writer.emit(error_event(None, None, "internal", f"the host cannot start: {exc}",
                                    fatal=True, details={"reason": reason}))
        except Exception:
            pass
    exit_now(EXIT_STARTUP_FAILED)


def start_host(*, fake: bool, gpu: bool = True, lease_fd: int | str | None = None,
               oom_score_adj: int | str | None = None,
               environ: Mapping[str, str] | None = None,
               log: Callable[[str], None] = log_line) -> HostStart:
    """§8.3 steps 1-7, in this order and nothing else: the socket guard when
    ``VOXPOP_NETGUARD=1``; claim stdout; signal handlers; PDEATHSIG with SIGTERM; exit 3 if the
    parent is already gone; the lease fd (GPU processes: checked, non-inheritable, closed in
    forks, ``spawn``) or, for the CPU NQ worker, no lease fd and ``CUDA_VISIBLE_DEVICES`` set
    to the empty string; ``--oom-score-adj``. A failed check exits 1 (:func:`fail_startup`).
    Steps 8 (the backend) and 9 (``ready``) are the host's."""
    env = os.environ if environ is None else environ
    from . import netguard
    netguard.install_from_env(dict(env))                                    # 1
    protocol_fd = claim_stdout()                                            # 2
    writer = ProtocolWriter(protocol_fd, log=log)
    signals = HostSignals().install()                                       # 3
    armed = arm_parent_death_signal(log=log)                                # 4
    if parent_is_gone(env, log=log):                                        # 5
        log("the parent process is already gone; exiting")
        exit_now(EXIT_ORPHANED)
    fd: int | None = None
    try:
        if gpu:                                                             # 6
            fd = check_lease_fd(lease_fd, fake=fake)
            protect_lease_fd(fd)
        else:
            if lease_fd is not None:
                raise StartupError("the CPU NQ worker takes no --lease-fd", reason="cpu_lease_fd")
            if env.get("CUDA_VISIBLE_DEVICES") != "":
                raise StartupError("the CPU NQ worker needs CUDA_VISIBLE_DEVICES set to the "
                                   "empty string", reason="cuda_visible")
        write_oom_score_adj(oom_score_adj)                                  # 7
    except StartupError as exc:
        fail_startup(writer, exc, log=log)
    return HostStart(protocol_fd=protocol_fd, writer=writer, signals=signals, lease_fd=fd,
                     pdeathsig=armed)


def serve(start: HostStart, backend: HostBackend, parser: CommandParser, *, host: str,
          ready: Mapping[str, Any], limits: Mapping[str, float] | None = None,
          stdin_fd: int = 0, log: Callable[[str], None] = log_line) -> NoReturn:
    """Run :class:`HostLoop` on this (main) thread and end the process with its exit code
    through :func:`exit_now`, never interpreter finalisation (§8.11.3)."""
    host_lease = None if start.lease_fd is None else HostLease(
        start.lease_fd, host=host, engine_pid=engine_pid(), log=log)
    loop = HostLoop(backend, start.writer, parser, host=host, lease=host_lease, limits=limits,
                    signals=start.signals, log=log)
    watch_engine(lambda: loop.request_drain("the engine is gone"))     # worker-orphans errata
    try:
        code = loop.run(stdin_fd, ready=ready)
    except EventError as exc:
        fail_startup(start.writer, StartupError(f"a malformed ready: {exc}", reason="ready"),
                     log=log)
    except BaseException:          # a host bug: still never run interpreter finalisation
        log(f"host {os.getpid()} failed:\n{traceback.format_exc()}")
        exit_now(EXIT_STARTUP_FAILED)
    log(f"host {os.getpid()} exits: {describe_exit(code)}")
    exit_now(code)
