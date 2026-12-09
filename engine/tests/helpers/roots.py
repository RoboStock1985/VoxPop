"""Test roots (SPEC §9.8.1, §1.8.9): /tmp/vp-test-<8 hex>/{home,library,lease,models}."""
from __future__ import annotations

import os
import pwd
import secrets
from pathlib import Path

ROOT_PARENT = Path("/tmp")


class RealRootError(AssertionError):
    """A test resolved a path that is (inside) a real VoxPop root."""


def _real_roots() -> dict[str, Path]:
    # The password database, not $HOME: tests may point HOME at a temporary folder.
    h = Path(pwd.getpwuid(os.getuid()).pw_dir)
    return {
        "app home": h / ".local" / "share" / "voxpop",
        "lease": h / ".local" / "state" / "gpu-lease",
        "library": Path("/mnt/c/Users/david/Music/VoxPop"),
    }


def make_root(purpose: str = "test") -> Path:
    root = ROOT_PARENT / f"vp-{purpose}-{secrets.token_hex(4)}"
    for sub in ("home", "library", "lease", "models"):
        (root / sub).mkdir(parents=True)
    return root


def _inside(p: str, root: str) -> bool:
    return p == root or p.startswith(root.rstrip("/") + "/")


def assert_not_real(*paths: object) -> None:
    """Raise RealRootError when any path is, or lies inside, a real root."""
    real = {k: os.path.realpath(v) for k, v in _real_roots().items()}
    for p in paths:
        if p is None:
            continue
        rp = os.path.realpath(str(p))
        for name, r in real.items():
            if _inside(rp, r):
                raise RealRootError(f"{p} resolves inside the real {name} ({r})")


def assert_paths_not_real(paths: object) -> None:
    """Check every path a ``config.Paths`` resolves."""
    names = ("app_home", "library_root", "install_home", "models_root", "lease_dir",
             "db_path", "work_dir", "models_dir", "tmp_dir", "log_dir", "pid_file",
             "library_dir", "exports_dir", "backups_dir")
    assert_not_real(*(getattr(paths, n, None) for n in names))
