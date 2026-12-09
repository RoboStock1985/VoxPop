"""Credential hygiene at start-up (SPEC §5.4.2, §5.4.1, §5.4.5).

Strips credential-named variables from the engine's own environment (one WARNING, names only),
turns core dumps off, and reports the key file's state without opening it in fake or dev mode.
"""
from __future__ import annotations

import json
import logging
import os
import resource
import stat
from collections.abc import MutableMapping
from pathlib import Path
from typing import Final

log = logging.getLogger("voxpop_engine")

CREDENTIAL_PREFIXES: Final = (
    "ANTHROPIC_", "OPENAI_", "ELEVENLABS_", "ELEVEN_", "XI_", "GOOGLE_", "GEMINI_", "GCLOUD_",
    "CLOUDSDK_", "AWS_", "AZURE_", "HF_TOKEN", "HUGGING_FACE_HUB_TOKEN")
CREDENTIAL_SUFFIXES: Final = ("_KEY", "_TOKEN", "_SECRET", "_PASSWORD", "_CREDENTIALS")
KEY_FILE_SCHEMA: Final = 1


def is_credential_name(name: str) -> bool:
    """True for a variable name §5.4.5 classes as a credential (``VOXPOP_*`` never is)."""
    if name.startswith("VOXPOP_"):
        return False
    return name.startswith(CREDENTIAL_PREFIXES) or name.endswith(CREDENTIAL_SUFFIXES)


def scrub_environment(environ: MutableMapping[str, str] | None = None) -> list[str]:
    """Remove credential variables; one WARNING naming them (never values). Returns the names."""
    env = os.environ if environ is None else environ
    names = sorted(n for n in list(env) if is_credential_name(n))
    for n in names:
        del env[n]
    if names:
        log.warning("Removed %s from the engine's environment; VoxPop reads keys only from "
                    "its key file.", ", ".join(names))
    return names


def disable_core_dumps() -> None:
    """Soft RLIMIT_CORE to 0 (hard limit kept)."""
    _, hard = resource.getrlimit(resource.RLIMIT_CORE)
    resource.setrlimit(resource.RLIMIT_CORE, (0, hard))


def key_file_state(app_home: Path, *, fake: bool = False, dev: bool = False) -> tuple[str, str]:
    """``(state, reason)`` per §5.4.1. In fake or dev mode returns ``disabled`` without touching
    the file system at all."""
    if fake or dev:
        return "disabled", "fake or dev mode: the key file is not read"
    d = app_home / "secrets"
    f = d / "keys.json"
    try:
        fst = f.lstat()
    except FileNotFoundError:
        return "missing", "no key file yet"
    me = os.geteuid()
    try:
        dst = d.lstat()
    except OSError:
        dst = None
    if stat.S_IMODE(fst.st_mode) & 0o077 or fst.st_uid != me:
        return "insecure", "the key file is readable by group or others, or owned by another user"
    if dst is not None and (stat.S_IMODE(dst.st_mode) & 0o077 or dst.st_uid != me):
        return "insecure", "the secrets folder is readable by group or others, or owned by "\
                           "another user"
    try:
        data = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return "unreadable", "the key file is not valid JSON"
    if not isinstance(data, dict) or data.get("schema") != KEY_FILE_SCHEMA:
        return "unreadable", "the key file has a schema this version does not know"
    return "ok", "the key file is readable and secure"


def harden_process(environ: MutableMapping[str, str] | None = None) -> list[str]:
    """Start-up step: scrub the environment, then switch core dumps off."""
    names = scrub_environment(environ)
    disable_core_dumps()
    return names
