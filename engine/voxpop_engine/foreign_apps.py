"""The other apps that use the GPU (SPEC §10.8.5), kept as data for the foreign-GPU guard.

This is the one module that names the sister app and the owner's other GPU apps; the copy-hygiene
test (§1.1.1) lists it as an exception. Adding an app is a SPEC change.

Each row says how to recognise the app from a process's command line, read-only: VoxPop never
signals another app's process and never connects to its port (§1.7.2, §1.8.10). Rows are tried in
order and the first match wins, so a Chatterbox server isn't also counted as
``chapterstream-other``. A WSL row is tried only on WSL processes, a Windows row only on Windows
processes.

``residency``
  ``process``  the process running implies GPU memory;
  ``memory``   the process names the app, but whether it holds memory is judged from the card's
               foreign memory (``foreign_mb``) or a compute-app listing.

``ports`` are the listeners that corroborate an app already found by its process; a listener alone
never names an app.
"""
from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import PureWindowsPath
from typing import Final, Literal

from .lifecycle import python_module

Side = Literal["wsl", "windows"]
Residency = Literal["process", "memory"]

# The sister app (SPEC §10.8.5, §10.8.7, §11).
SISTER_KEY: Final = "lyrebird"
SISTER_LABEL: Final = "LyreBird"
SISTER_PACKAGE: Final = "lyrebird_engine"
SISTER_WORKER_MODULE: Final = "lyrebird_engine.gpu_worker"
#: The lease status object's field the guard fills in (§10.3.8, §10.8.7).
SHARING_FIELD: Final = "lyrebird_sharing"
SHARING_STATES: Final = ("yes", "no_patch", "mismatch", "not_running", "not_measurable")
NO_PATCH_NOTICE: Final = "LyreBird isn't sharing the GPU lease yet (its patch isn't applied)"
MISMATCH_NOTICE: Final = (
    "LyreBird and VoxPop resolve different GPU lease files, so they can't take turns on the GPU. "
    "VoxPop's GPU work is paused until both use the same lease file.")

#: The key used when memory or activity can't be pinned on any app in the table (§10.8.4), and
#: for a verdict that is ``not_measurable`` (§10.8.6).
UNKNOWN_KEY: Final = "unknown"

_CS_HINT: Final = "Stop ChapterStream's GPU services"
_CS_PORTS: Final = ((8765, 8799),)
_PYTHON_EXE: Final = re.compile(r"^pythonw?[0-9.]*\.exe$", re.I)


@dataclass(frozen=True)
class ProcInfo:
    """One process as a scan reports it (read-only).

    ``argv`` is the WSL command line split (``/proc/<pid>/cmdline``); a Windows process has only
    ``cmdline``, its ``CommandLine`` string. ``cmdline`` is always set: for WSL, the arguments
    joined by spaces, as ``pkill -f`` sees them. ``name`` is the executable's file name, ``exe``
    the Windows ``ExecutablePath`` (None when unknown) and ``parent`` the parent's pid.
    """

    pid: int
    side: Side
    cmdline: str
    argv: tuple[str, ...] = ()
    name: str = ""
    exe: str | None = None
    parent: int | None = None

    @property
    def words(self) -> tuple[str, ...]:
        """``argv``, or the command line split on blanks (quotes dropped) when there is none."""
        if self.argv:
            return self.argv
        return tuple(w.strip('"') for w in self.cmdline.split() if w.strip('"'))

    @property
    def exe_name(self) -> str:
        if self.name:
            return self.name
        source = self.exe or (self.words[0] if self.words else "")
        return PureWindowsPath(source).name if self.side == "windows" else source.rsplit("/", 1)[-1]


@dataclass(frozen=True)
class ForeignApp:
    """One row of §10.8.5's table."""

    key: str
    label: str
    side: Side
    residency: Residency
    hint: str
    ports: tuple[tuple[int, int], ...]
    matches: Callable[[ProcInfo], bool]
    matched_by: str   # the rule in words, for logs and incident notes

    def corroborated_by(self, port: int) -> bool:
        return any(lo <= port <= hi for lo, hi in self.ports)


def is_sister_process(proc: ProcInfo) -> bool:
    """Any process of the sister app's engine (``python -m lyrebird_engine…``)."""
    module = python_module(proc.words) if proc.side == "wsl" else None
    return module is not None and (module == SISTER_PACKAGE
                                   or module.startswith(SISTER_PACKAGE + "."))


def is_sister_worker(proc: ProcInfo) -> bool:
    """The sister app's GPU worker, which exists only while a model is loaded or loading."""
    return proc.side == "wsl" and python_module(proc.words) == SISTER_WORKER_MODULE


def _wsl_contains(*needles: str) -> Callable[[ProcInfo], bool]:
    def match(proc: ProcInfo) -> bool:
        return proc.side == "wsl" and any(n in proc.cmdline for n in needles)
    return match


def is_windows_python(proc: ProcInfo) -> bool:
    return proc.side == "windows" and bool(_PYTHON_EXE.match(proc.exe_name))


def _windows_python_contains(*needles: str) -> Callable[[ProcInfo], bool]:
    lowered = tuple(n.lower() for n in needles)

    def match(proc: ProcInfo) -> bool:
        line = proc.cmdline.lower()
        return is_windows_python(proc) and any(n in line for n in lowered)
    return match


def _in_folder(path: str | None, folder: str) -> bool:
    if not path:
        return False
    parts = [p.lower() for p in re.split(r"[\\/]+", path)]
    return folder.lower() in parts[:-1]


def _comfyui(proc: ProcInfo) -> bool:
    """SPEC: a ``python.exe`` whose command line contains ``ComfyUI\\main.py`` or
    ``ComfyUI/main.py``. Also (errata): one that runs a bare ``main.py`` from an interpreter inside
    a ``ComfyUI`` folder, which is how the owner's start script launches it
    (``venv\\Scripts\\python.exe main.py --listen ... --port 8188`` in ``C:\\repos\\ComfyUI``)."""
    if _windows_python_contains("ComfyUI\\main.py", "ComfyUI/main.py")(proc):
        return True
    if not is_windows_python(proc):
        return False
    words = proc.words
    runs_main = any(w.lower() == "main.py" for w in words[1:])
    exe = proc.exe or (words[0] if words else None)
    return runs_main and _in_folder(exe, "ComfyUI")


def _sister_worker(proc: ProcInfo) -> bool:
    return is_sister_worker(proc)


#: §10.8.5's table, in the order rows are tried.
APPS: Final[tuple[ForeignApp, ...]] = (
    ForeignApp(SISTER_KEY, SISTER_LABEL, "wsl", "process",
               "Unload models from LyreBird's tray menu", ((8642, 8649),), _sister_worker,
               f"python -m {SISTER_WORKER_MODULE}"),
    ForeignApp("chapterstream-chatterbox", "ChapterStream's Chatterbox", "wsl", "process",
               _CS_HINT, _CS_PORTS, _wsl_contains("chatterbox_server/server.py"),
               "command line contains chatterbox_server/server.py"),
    ForeignApp("chapterstream-musicgen", "ChapterStream's MusicGen", "wsl", "process",
               _CS_HINT, _CS_PORTS, _wsl_contains("musicgen_server/server.py"),
               "command line contains musicgen_server/server.py"),
    ForeignApp("chapterstream-audiogen", "ChapterStream's AudioGen", "wsl", "process",
               _CS_HINT, _CS_PORTS, _wsl_contains("audiogen_server/server.py"),
               "command line contains audiogen_server/server.py"),
    ForeignApp("chapterstream-whisper", "ChapterStream (Whisper)", "windows", "memory",
               "Wait about 3 minutes after ChapterStream's last check", (),
               _windows_python_contains("backend/main.py", "backend\\main.py"),
               "python.exe running backend/main.py or backend\\main.py"),
    ForeignApp("qwen-llm", "ChapterStream's Qwen model", "wsl", "process",
               "Stop the Qwen service", ((8010, 8011),),
               _wsl_contains("vllm.entrypoints.openai.api_server", "sglang.launch_server"),
               "vllm.entrypoints.openai.api_server or sglang.launch_server"),
    ForeignApp("comfyui", "ComfyUI", "windows", "memory", "Close ComfyUI", ((8188, 8188),),
               _comfyui,
               "python.exe running ComfyUI\\main.py (or main.py inside a ComfyUI folder)"),
    ForeignApp("chapterstream-other", "One of ChapterStream's GPU services", "wsl", "process",
               _CS_HINT, _CS_PORTS, _wsl_contains("server.py --port 87"),
               "command line contains server.py --port 87"),
)

#: The tenant VoxPop can't name. It can be proceeded past once, never remembered (§10.8.6).
UNKNOWN: Final = ForeignApp(UNKNOWN_KEY, "An app VoxPop can't identify", "windows", "memory",
                            "Look in Task Manager's GPU memory column for the app using the card",
                            (), lambda proc: False, "memory or activity no listed app explains")

BY_KEY: Final[dict[str, ForeignApp]] = {a.key: a for a in (*APPS, UNKNOWN)}


def match_process(proc: ProcInfo, apps: Sequence[ForeignApp] = APPS) -> ForeignApp | None:
    """The first row (in table order) that matches ``proc``, else None."""
    for app in apps:
        if app.side == proc.side and app.matches(proc):
            return app
    return None


def match_windows(procs: Sequence[ProcInfo],
                  apps: Sequence[ForeignApp] = APPS) -> dict[int, ForeignApp]:
    """Windows pid -> app. A ``python.exe`` whose parent matched inherits the parent's app: a
    venv's ``python.exe`` is a launcher that starts the real interpreter as its child, and the
    child is the process holding the CUDA context (the one nvidia-smi.exe lists)."""
    found: dict[int, ForeignApp] = {}
    for proc in procs:
        if proc.side == "windows":
            app = match_process(proc, apps)
            if app is not None:
                found[proc.pid] = app
    by_pid = {p.pid: p for p in procs if p.side == "windows"}
    for proc in procs:   # one level: launcher -> interpreter
        if proc.side != "windows" or proc.pid in found or proc.parent is None:
            continue
        parent_app = found.get(proc.parent)
        parent = by_pid.get(proc.parent)
        if parent_app is not None and parent is not None and is_windows_python(proc) \
                and is_windows_python(parent):
            found[proc.pid] = parent_app
    return found
