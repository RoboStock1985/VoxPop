"""Windows desktop integration through WSL interop (SPEC §8): Explorer and the clipboard.

The engine runs inside WSL, but the library lives on a Windows drive (``/mnt/c/...``), so the
user's "reveal", "open folder" and "copy file" buttons run Windows programs through WSL
interop. Every call has a timeout (SIGTERM, then abandoned, never killed: §3.3) and raises ``InteropError`` with a readable reason; paths
that Windows cannot see (anything outside ``/mnt/<drive>/``) raise ``NotWindowsPathError``.

All functions block (they wait for a Windows process); async callers use a thread.
"""
from __future__ import annotations

import base64
import logging
import shutil
from collections.abc import Sequence
from pathlib import Path
from typing import Final

from . import config
from .helpers import HelperError, run_helper

log = logging.getLogger(__name__)

EXPLORER_TIMEOUT_S: Final = 15.0
POWERSHELL_TIMEOUT_S: Final = 30.0   # a cold powershell.exe start can take several seconds
# Used when the Windows PATH is not appended to the WSL PATH (appendWindowsPath=false).
_FALLBACK_EXES: Final = {
    "explorer.exe": "/mnt/c/Windows/explorer.exe",
    "powershell.exe": "/mnt/c/Windows/System32/WindowsPowerShell/v1.0/powershell.exe",
}
# Windows programs started from a Linux working directory complain about UNC paths.
_WINDOWS_CWD: Final = "/mnt/c"


# §3.4: the engine sets this to helpers.tool_environment(paths) so interop tools carry the
# identity marks; None means "inherit the engine's own environment".
_tool_env: dict[str, str] | None = None


def set_tool_env(env: dict[str, str] | None) -> None:
    global _tool_env
    _tool_env = env


class InteropError(RuntimeError):
    """A Windows action could not be performed (the message says why)."""


class NotWindowsPathError(InteropError):
    """The path is not on a Windows drive, so Windows programs cannot open it."""


def windows_path(path: Path) -> str:
    """``/mnt/c/x/y.wav`` -> ``C:\\x\\y.wav``; raises NotWindowsPathError for other paths."""
    win = config.wsl_to_win(Path(path).absolute())
    if win is None:
        raise NotWindowsPathError(
            f"{path} is not on a Windows drive (expected /mnt/<drive>/...), so Windows cannot "
            "open it. Move the library to a Windows folder to use this.")
    return win


def reveal_in_explorer(path: Path) -> None:
    """Open an Explorer window with ``path`` (a file or folder) selected."""
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"Cannot reveal {path}: it does not exist")
    # explorer.exe exits with 1 even when it worked, so its exit code means nothing.
    _run(["explorer.exe", f"/select,{windows_path(path)}"], EXPLORER_TIMEOUT_S, check_exit=False)


def open_folder(path: Path) -> None:
    """Open ``path`` (a folder) in Explorer."""
    path = Path(path)
    if not path.is_dir():
        raise FileNotFoundError(f"Cannot open {path}: it is not an existing folder")
    _run(["explorer.exe", windows_path(path)], EXPLORER_TIMEOUT_S, check_exit=False)


def copy_file_to_clipboard(path: Path) -> None:
    """Put ``path`` on the Windows clipboard as a file (paste it into Explorer or an editor)."""
    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(f"Cannot copy {path}: it is not an existing file")
    literal = windows_path(path).replace("'", "''")  # PowerShell single-quoted string escape
    # -LiteralPath, not -Path: file names may contain [ ] which -Path treats as wildcards.
    run_powershell(f"Set-Clipboard -LiteralPath '{literal}'")


def run_powershell(script: str, timeout: float = POWERSHELL_TIMEOUT_S) -> str:
    """Run a PowerShell script on Windows; returns its stdout or raises InteropError.

    The script travels as ``-EncodedCommand`` (UTF-16LE base64), so no path character can be
    mangled by the WSL -> Windows command-line conversion. Errors become a clean message and
    exit code 1 instead of PowerShell's multi-line error records.
    """
    wrapped = ("$ErrorActionPreference = 'Stop'; $ProgressPreference = 'SilentlyContinue'; "
               f"try {{ {script} }} catch {{ [Console]::Error.WriteLine($_.Exception.Message); "
               "exit 1 }")
    encoded = base64.b64encode(wrapped.encode("utf-16-le")).decode("ascii")
    return _run(["powershell.exe", "-NoProfile", "-NonInteractive", "-EncodedCommand", encoded],
                timeout, check_exit=True)


def _executable(name: str) -> str:
    found = shutil.which(name)
    if found is not None:
        return found
    fallback = _FALLBACK_EXES.get(name)
    if fallback is not None and Path(fallback).is_file():
        return fallback
    raise InteropError(f"{name} is not available — is Windows interop enabled in WSL?")


def _run(args: Sequence[str], timeout: float, *, check_exit: bool) -> str:
    name = args[0]
    command = [_executable(name), *args[1:]]
    cwd = _WINDOWS_CWD if Path(_WINDOWS_CWD).is_dir() else None
    try:
        proc = run_helper(command, timeout=timeout, cwd=cwd, env=_tool_env, name=name)
    except HelperError as exc:  # timeout, cancel, abandoned (never killed, §3.3) or not started
        raise InteropError(str(exc)) from exc
    stdout = proc.text
    if check_exit and proc.returncode != 0:
        detail = (proc.error_text.strip() or stdout.strip()
                  or "no error message")
        raise InteropError(f"{name} failed (exit code {proc.returncode}): "
                           f"{detail.splitlines()[0]}")
    log.debug("%s finished (exit code %d)", name, proc.returncode)
    return stdout
