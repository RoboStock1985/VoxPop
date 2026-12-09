"""Redaction of secrets from log lines and messages (SPEC §5.4.4, §1.8.8).

A registry of live secret values (exact matches, 8+ characters) plus a fixed, ordered list of
patterns. Every match becomes ``[redacted]``. ``RedactingFormatter`` redacts the fully formatted
line (traceback included) and stamps it in UTC; ``install_log_redaction`` puts it on every handler
of the root logger and silences the noisy HTTP libraries.
"""
from __future__ import annotations

import logging
import re
import secrets
import threading
import time
from typing import Final

R: Final = "[redacted]"
MIN_SECRET_LEN: Final = 8
LOG_FORMAT: Final = "%(asctime)s %(levelname)-7s %(name)s: %(message)s"
NOISY_LOGGERS: Final = ("httpx", "httpcore", "urllib3", "anthropic", "openai")

_PATTERN_SPECS: Final = [  # applied in this order, after the registry's exact values
    (r"(?i)\b(authorization|proxy-authorization)([\"']?\s*[:=]\s*[\"']?)"
     r"(?:(?:bearer|basic)\s+)?[^\s,;\"']+", r"\1\2" + R),
    (r"(?i)\b(x-api-key|xi-api-key|x-goog-api-key|api-key|x-vp-launcher)"
     r"([\"']?\s*[:=]\s*[\"']?)[^\s,;\"']+", r"\1\2" + R),
    (r"(?i)(https?://[^\s?#\"'<>]+)\?[^\s#\"'<>]*", r"\1?" + R),
    (r"(?i)\b(vp_session|api_key|apikey|key|token|access_token|secret|password)"
     r"=([^&\s;,\"'#]+)", r"\1=" + R),
    (r"#k=[A-Za-z0-9_-]+", "#k=" + R),
    (r"\bsk-ant-[A-Za-z0-9_-]{8,}", R),
    (r"\bsk-(?:proj-)?[A-Za-z0-9_-]{16,}", R),
    (r"\bsk_[A-Za-z0-9]{20,}", R),
    (r"\bAIza[0-9A-Za-z_-]{35}\b", R),
    (r"\bhf_[A-Za-z0-9]{20,}", R),
    (r"\bvpc_[A-Za-z0-9_-]{20,}", R),
]
PATTERNS: Final = [(re.compile(p), r) for p, r in _PATTERN_SPECS]

_lock = threading.Lock()
_registry: set[str] = set()


def register_secret(value: str | None) -> None:
    """Add a live secret. Values shorter than 8 characters are ignored."""
    if value and len(value) >= MIN_SECRET_LEN:
        with _lock:
            _registry.add(value)


def unregister_secret(value: str | None) -> None:
    with _lock:
        _registry.discard(value or "")


def clear_secrets() -> None:
    with _lock:
        _registry.clear()


def redact_text(text: str) -> str:
    """Replace registered values, then every pattern match, with ``[redacted]``."""
    if not text:
        return text
    with _lock:
        values = sorted(_registry, key=len, reverse=True)
    for v in values:
        text = text.replace(v, R)
    for pat, repl in PATTERNS:
        text = pat.sub(repl, text)
    return text


class RedactingFormatter(logging.Formatter):
    """``<instant> <LEVEL> <logger>: <message>`` in UTC, redacted after full formatting."""

    converter = staticmethod(time.gmtime)

    def __init__(self) -> None:
        super().__init__(LOG_FORMAT, datefmt="%Y-%m-%dT%H:%M:%S")

    def formatTime(self, record: logging.LogRecord, datefmt: str | None = None) -> str:
        return (time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(record.created))
                + f".{int(record.msecs):03d}Z")

    def format(self, record: logging.LogRecord) -> str:
        return redact_text(super().format(record))


def install_log_redaction() -> None:
    """Redacting formatter on every root handler; noisy loggers at WARNING. Idempotent."""
    root = logging.getLogger()
    for handler in root.handlers:
        if not isinstance(handler.formatter, RedactingFormatter):
            handler.setFormatter(RedactingFormatter())
    for name in NOISY_LOGGERS:
        logging.getLogger(name).setLevel(logging.WARNING)


def new_error_ref() -> str:
    """The 8-hex ref of an unexpected (500) error."""
    return secrets.token_hex(4)


def unexpected_error_body(ref: str) -> tuple[str, dict[str, str]]:
    """Message and details of a 500: never any exception text (§5.4.4 item 3)."""
    return (f"The engine hit an unexpected error (ref {ref}). The engine log has the details.",
            {"ref": ref})
