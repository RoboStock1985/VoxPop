"""T0: the colours shared by the UI, the launcher and the icon script agree (SPEC 18.3.5)."""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CSS = ROOT / "ui" / "src" / "index.css"
LAUNCHER = ROOT / "launcher" / "VoxPop.cs"
ICON = ROOT / "setup" / "make_icon.py"

# launcher Tokens field -> ui token name
LAUNCHER_TOKENS = {
    "Bg": "bg", "Surface": "surface", "Raised": "raised", "Line": "line", "LineStrong": "line-strong",
    "Ink": "ink", "Ink2": "ink-2", "Ink3": "ink-3", "Amber": "amber", "AmberHover": "amber-hover",
    "AmberInk": "amber-ink", "Fail": "fail",
}


def _css_tokens() -> dict[str, str]:
    text = CSS.read_text(encoding="utf-8")
    return {m[1]: m[2].upper() for m in re.finditer(r"--color-([a-z0-9-]+):\s*(#[0-9a-fA-F]{6})\s*;", text)}


def _launcher_tokens() -> dict[str, str]:
    text = LAUNCHER.read_text(encoding="utf-8")
    block = text[text.index("static class Tokens"):]
    block = block[:block.index("private static Color Hex")]
    return {m[1]: "#" + m[2].upper() for m in re.finditer(r"Color (\w+) = Hex\(0x([0-9a-fA-F]{6})\)", block)}


def test_launcher_tokens_match_the_css() -> None:
    css, cs = _css_tokens(), _launcher_tokens()
    assert set(cs) == set(LAUNCHER_TOKENS), "the launcher's Tokens class changed; update this test"
    for field, name in LAUNCHER_TOKENS.items():
        assert name in css, f"--color-{name} missing from index.css"
        assert cs[field] == css[name], f"Tokens.{field} {cs[field]} != --color-{name} {css[name]}"


def test_icon_colours_match_the_css() -> None:
    css = _css_tokens()
    text = ICON.read_text(encoding="utf-8")
    m = re.search(r'^INK, BG, AMBER = "(#[0-9A-Fa-f]{6})", "(#[0-9A-Fa-f]{6})", "(#[0-9A-Fa-f]{6})"', text, re.M)
    assert m, "make_icon.py no longer defines INK, BG, AMBER on one line"
    assert [c.upper() for c in m.groups()] == [css["ink"], css["bg"], css["amber"]]


def test_no_old_palette_left() -> None:
    text = LAUNCHER.read_text(encoding="utf-8")
    assert "Palette." not in text and "PixelFont" not in text
