"""Runtime configuration: paths, ports and defaults.

Imported by every engine module (and by the GPU worker), so it must stay
dependency-free: standard library only, and NEVER torch.
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path
from collections.abc import Mapping
from typing import Any, Final

APP_NAME = "VoxPop"
VERSION = "0.0.1"

# Port map (SPEC §1.7.1): the engine tries these in order.
DEFAULT_PORT = 8680
PORT_FALLBACKS = tuple(range(8681, 8686))
DEV_PORT = 8690
TEST_PORTS = (8691, 8692, 8693)
E2E_PORT = 8694
UI_DEV_PORT = 8695
UI_MOCK_PORT = 8696
ENGINE_PORTS = (DEFAULT_PORT, *PORT_FALLBACKS, DEV_PORT, *TEST_PORTS, E2E_PORT)

ENGINE_DIR = Path(__file__).resolve().parent.parent  # <repo>/engine
REPO_DIR = ENGINE_DIR.parent
UI_DIST_DIR = REPO_DIR / "ui" / "dist"

NVIDIA_SMI = "/usr/lib/wsl/lib/nvidia-smi"

# ---------------------------------------------------------------------------
# Windows <-> WSL path conversion
# ---------------------------------------------------------------------------

_WIN_PATH_RE = re.compile(r"^([A-Za-z]):[\\/]?(.*)$")
_WSL_MNT_RE = re.compile(r"^/mnt/([a-z])(/.*)?$")


def win_to_wsl(path: str | Path) -> Path:
    """'C:\\Users\\me\\Music' or 'C:/Users/me/Music' -> /mnt/c/Users/me/Music.

    Paths that are not Windows-style are returned unchanged (as a Path).
    """
    s = str(path)
    m = _WIN_PATH_RE.match(s)
    if not m:
        return Path(s)
    drive = m.group(1).lower()
    rest = m.group(2).replace("\\", "/").strip("/")
    return Path(f"/mnt/{drive}/{rest}") if rest else Path(f"/mnt/{drive}")


def wsl_to_win(path: str | Path) -> str | None:
    """/mnt/c/Users/me/x.wav -> 'C:\\Users\\me\\x.wav'. None if not under /mnt/<drive>."""
    s = str(path)
    m = _WSL_MNT_RE.match(s)
    if not m:
        return None
    rest = (m.group(2) or "/").replace("/", "\\")
    return f"{m.group(1).upper()}:{rest}"


# ---------------------------------------------------------------------------
# Paths (SPEC §1.8, §3.6, §4.3, §9.2)
# ---------------------------------------------------------------------------

DEFAULT_APP_HOME: Final = "~/.local/share/voxpop"
REAL_LEASE_REL: Final = ".local/state/gpu-lease"
REAL_LIBRARY_WSL: Final = "/mnt/c/Users/david/Music/VoxPop"
LIBRARY_SOURCES = ("cli", "env", "setting", "default")


class ConfigError(Exception):
    """A broken root rule. ``code`` is the VP_ERROR code: 'startup' or 'library'."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def check_port(port: int) -> int:
    """Refuse a --port outside the engine's ranges (SPEC §1.7.1); returns the port."""
    if port not in ENGINE_PORTS:
        raise ConfigError("startup", f"Port {port} is not one of 8680-8685 or 8690-8694.")
    return port


def real_home(env: Mapping[str, str] | None = None) -> Path:
    """The user's home, from $HOME (SPEC §9.2: tests use a temporary HOME), else the
    password database."""
    env = os.environ if env is None else env
    h = env.get("HOME")
    if h:
        return Path(h)
    import pwd
    return Path(pwd.getpwuid(os.getuid()).pw_dir)


def real_roots(env: Mapping[str, str] | None = None) -> dict[str, Path]:
    h = real_home(env)
    return {
        "home": h / ".local" / "share" / "voxpop",
        "models": h / ".local" / "share" / "voxpop" / "models",
        "lease": h / REAL_LEASE_REL,
    }


def _norm(p: Path) -> str:
    return os.path.realpath(p)


def _inside(p: str, root: str) -> bool:
    return p == root or p.startswith(root.rstrip("/") + "/")


def _under_mnt(p: Path) -> bool:
    return _inside(os.path.normpath(p), "/mnt") or _inside(_norm(p), "/mnt")


def _absolute(value: str | Path, what: str, code: str, env: Mapping[str, str] | None = None) -> Path:
    raw = str(value)
    if raw == "~" or raw.startswith("~/"):
        h = real_home(env)
        raw = str(h) if raw == "~" else str(h / raw[2:])
    if not os.path.isabs(raw):
        raise ConfigError(code, f"{what} must be an absolute path, got {str(value)!r}.")
    return Path(os.path.normpath(raw))


def _same_file(a: Path, b: Path) -> bool:
    try:
        sa, sb = a.stat(), b.stat()
    except OSError:
        return False
    return (sa.st_dev, sa.st_ino) == (sb.st_dev, sb.st_ino)


@dataclass(frozen=True)
class Paths:
    app_home: Path       # WSL ext4: db, tmp, logs, work (fast, reliable SQLite WAL)
    library_root: Path   # Windows-visible folder, e.g. /mnt/c/Users/<you>/Music/VoxPop
    ui_dist: Path = UI_DIST_DIR
    # Where the environments are installed (envs/, python/, bin/). run-engine.sh finds
    # them the same way: VOXPOP_HOME or the default, whatever --home says. None = app_home.
    install_home: Path | None = None
    models_root: Path | None = None   # None = <app home>/models
    lease_dir: Path | None = None     # None = not resolved (tests that need no lease)
    library_source: str = "cli"       # cli | env | setting | default
    fake: bool = False

    @property
    def installs(self) -> Path:
        return self.install_home or self.app_home

    @property
    def db_path(self) -> Path:
        return self.app_home / "db" / "voxpop.db"

    @property
    def work_dir(self) -> Path:
        return self.app_home / "work"

    @property
    def models_dir(self) -> Path:
        return self.models_root or self.app_home / "models"

    @property
    def tmp_dir(self) -> Path:
        return self.app_home / "tmp"

    @property
    def log_dir(self) -> Path:
        return self.app_home / "logs"

    @property
    def pid_file(self) -> Path:
        return self.app_home / "engine.pid"

    @property
    def library_dir(self) -> Path:
        return self.library_root / "Library"

    @property
    def exports_dir(self) -> Path:
        return self.library_root / "Exports"

    @property
    def backups_dir(self) -> Path:
        return self.library_root / "Backups"

    def ensure(self) -> None:
        for p in (self.db_path.parent, self.tmp_dir, self.log_dir,
                  self.library_dir, self.exports_dir, self.backups_dir):
            p.mkdir(parents=True, exist_ok=True)


def _check_library(value: str | Path, fake: bool, env: Mapping[str, str] | None) -> Path:
    raw = str(value)
    if raw.startswith("~"):
        raw = str(_absolute(raw, "The library folder", "library", env))
    path = win_to_wsl(raw)
    if not os.path.isabs(str(path)):
        raise ConfigError("library", f"The library folder must be an absolute path, got {raw!r}.")
    path = Path(os.path.normpath(path))
    lowered = str(path).lower()
    if fake:
        if re.match(r"^/mnt/[a-z]/users/[^/]+/music(/|$)", lowered):
            raise ConfigError("library", "A fake engine's library must not lie in a Music folder.")
        return path
    if not _WSL_MNT_RE.match(str(path)):
        raise ConfigError("library", "The library must be on a Windows drive (C:\\... or /mnt/c/...).")
    if any(x.startswith("onedrive") for x in lowered.split("/")):
        raise ConfigError("library", "The library must not be inside a OneDrive folder.")
    return path


def default_paths(library_root: str | Path | None = None,
                  app_home: str | Path | None = None, *,
                  fake: bool = False,
                  stored_library: str | Path | None = None,
                  default_library: str | Path | None = None,
                  env: Mapping[str, str] | None = None) -> Paths:
    """Resolve every root by SPEC §4.3's precedence and apply each refusal.

    ``library_root`` is --library, ``app_home`` is --home. Env: VOXPOP_HOME, VOXPOP_MODELS,
    VOXPOP_LIBRARY, VOXPOP_GPU_LEASE_DIR. Raises ConfigError ('startup' or 'library').
    """
    env = os.environ if env is None else env
    real = real_roots(env)

    # Install home, app home, model cache.
    install = _absolute(env.get("VOXPOP_HOME") or DEFAULT_APP_HOME, "The install home", "startup", env)
    if _under_mnt(install):
        raise ConfigError("startup", "The install home must not lie under /mnt/ (use ext4).")
    if fake and not app_home:
        raise ConfigError("startup", "Fake mode requires --home.")
    home = _absolute(app_home, "The app home", "startup", env) if app_home else install
    if _under_mnt(home):
        raise ConfigError("startup", "The app home must not lie under /mnt/: SQLite WAL needs ext4.")
    models = None
    if env.get("VOXPOP_MODELS"):
        models = _absolute(env["VOXPOP_MODELS"], "The model cache", "startup", env)
    # The model cache may lie under /mnt/ (the owner keeps models in E:\AI Models, 2026-12-16): it holds
    # only weights, so it costs slower loads, not safety. The homes above still need ext4.
    models_eff = models or home / "models"

    # Lease directory.
    if fake:
        if _inside(_norm(home), _norm(real["home"])):
            raise ConfigError("startup", "Fake mode must not use the real app home.")
        if _inside(_norm(models_eff), _norm(real["models"])):
            raise ConfigError("startup", "Fake mode must not use the real model cache.")
        raw_lease = env.get("VOXPOP_GPU_LEASE_DIR")
        lease = (_absolute(raw_lease, "The lease directory", "startup", env) if raw_lease
                 else home / "tmp" / "fake-gpu-lease")
        if (_inside(_norm(lease), _norm(real["lease"]))
                or _same_file(lease / "nvidia0.lock", real["lease"] / "nvidia0.lock")):
            raise ConfigError("startup", "Fake mode must not use the real GPU lease directory.")
    else:
        if "VOXPOP_GPU_LEASE_DIR" in env:
            raise ConfigError("startup", "VOXPOP_GPU_LEASE_DIR must not be set in real mode.")
        if any(k.startswith("VOXPOP_FAKE_") for k in env):
            raise ConfigError("startup", "A VOXPOP_FAKE_* variable is set in real mode.")
        lease = real["lease"]

    # Library.
    if fake:
        if not library_root:
            raise ConfigError("library", "Fake mode requires --library.")
        source, raw_lib = "cli", library_root
    else:
        for source, raw_lib in (("cli", library_root), ("env", env.get("VOXPOP_LIBRARY")),
                                ("setting", stored_library), ("default", default_library)):
            if raw_lib:
                break
        else:
            raise ConfigError("library", "No library folder is set. Start VoxPop from its "
                                         "desktop icon, or pass --library.")
    lib = _check_library(raw_lib, fake, env)
    return Paths(app_home=home, library_root=lib, install_home=install, models_root=models,
                 lease_dir=lease, library_source=source, fake=fake)


GPU_MODES = ("polite", "balanced", "performance")
CLOSE_BEHAVIOURS = ("keep_running", "pause_quit", "ask")

DEFAULT_SETTINGS: dict[str, Any] = {
    "gpu_mode": "balanced",          # polite | balanced | performance
    "idle_unload_min": 10,           # balanced mode only
    "polite_unload_s": 30,           # polite mode: unload this soon after the queue empties
    "vram_headroom_mb": 2048,
    "close_behaviour": "keep_running",
    "strict_order": False,
    "reduce_motion": False,
}

# Environment for the GPU worker process: the HF cache is shared and read-only,
# so never let a model load reach the network.
WORKER_ENV = {
    "HF_HUB_OFFLINE": "1",
    "TRANSFORMERS_OFFLINE": "1",
    "TOKENIZERS_PARALLELISM": "false",
    "PYTHONUNBUFFERED": "1",
    "PYTORCH_CUDA_ALLOC_CONF": "expandable_segments:True",
}


@dataclass
class RuntimeOptions:
    """Parsed engine CLI options (see __main__.py)."""
    port: int = DEFAULT_PORT
    paths: Paths | None = None
    fake: bool = False               # use the fake GPU worker (no torch, no GPU)
    dev_no_auth: bool = False        # disable auth (development only; 127.0.0.1 only)
    launcher_stdin: bool = False     # first stdin line = launcher secret; EOF = shut down
    bind_wsl_ip: bool = False        # also bind eth0 so the Windows-side relay can reach us
    launcher_secret: str | None = None
