"""T0 scans of setup/ (SPEC 14.3, 2.6)."""
from __future__ import annotations

import os
import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SETUP = REPO / "setup"
SUFFIXES = {".sh", ".ps1", ".py"}


def _code_lines():
    for p in sorted(SETUP.rglob("*")):
        if p.suffix not in SUFFIXES or "__pycache__" in p.parts or not p.is_file():
            continue
        for n, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
            if line.lstrip().startswith("#"):
                continue
            yield p, n, line


def test_no_forbidden_installs() -> None:
    bad = []
    for p, n, raw in _code_lines():
        # setup-engine.sh calls uv through its pinned path variable; treat "$UV" / ${UV} as uv.
        line = re.sub(r'"?\$\{?UV\}?"?(?![A-Za-z0-9_])', "uv", raw)
        if re.search(r"\bpip3?\s+install\b", line) and "uv pip install" not in line:
            bad.append((p.name, n, line))
        if re.search(r"\buv\s+(add|lock)\b", line):
            bad.append((p.name, n, line))
        if "uv pip install" in line and "--no-deps" not in line:
            bad.append((p.name, n, line))
        if re.search(r"\binstall\b", line) and re.search(r"chatterbox", line, re.I) \
                and re.search(r"\b(pip|uv)\b", line):
            bad.append((p.name, n, line))
    assert not bad, bad


def test_scan_catches_a_violation() -> None:
    assert re.search(r"\buv\s+(add|lock)\b", "uv lock --upgrade")
    assert re.search(r"\bpip3?\s+install\b", "python -m pip install x")


def test_every_built_env_has_setup_dir() -> None:
    home = Path(os.environ.get("VOXPOP_HOME") or Path.home() / ".local/share/voxpop")
    built = {p.name for p in (home / "envs").iterdir() if p.is_dir()} if (home / "envs").is_dir() else set()
    built.add("control")
    for key in sorted(built - {"tools"}):
        d = SETUP / "envs" / key
        assert d.is_dir(), key
        assert (d / "env.lock.json").is_file(), key
    assert (SETUP / "envs" / "tools").is_dir()
