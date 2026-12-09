"""T0: the launcher's version constant and assembly versions equal config.VERSION (SPEC 4.13)."""
from __future__ import annotations

import re
from pathlib import Path

from voxpop_engine import config

LAUNCHER = Path(__file__).resolve().parents[2] / "launcher" / "VoxPop.cs"


def _src() -> str:
    return LAUNCHER.read_text(encoding="utf-8")


def test_version_constant() -> None:
    m = re.search(r'internal const string Version = "([^"]+)";', _src())
    assert m, "Program.Version constant missing"
    assert m[1] == config.VERSION


def test_assembly_versions() -> None:
    src = _src()
    for attr in ("AssemblyVersion", "AssemblyFileVersion"):
        m = re.search(rf'\[assembly: {attr}\("([^"]+)"\)\]', src)
        assert m, f"{attr} missing"
        assert m[1] == config.VERSION + ".0", f"{attr} {m[1]} != {config.VERSION}.0"
