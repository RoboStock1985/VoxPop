"""T0 input-hash test (SPEC 2.5, 2.6): THIRD_PARTY_NOTICES.md records the SHA-256 of every input."""
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("make_notices", ROOT / "tools/make_notices.py")
mn = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mn)


def test_notices_current():
    assert mn.stale() == [], "inputs changed: regenerate THIRD_PARTY_NOTICES.md with tools/make_notices.py"


def test_every_input_listed():
    rec = mn.header_hashes(mn.OUT.read_text("utf-8"))
    paths = mn.input_paths()
    assert set(rec) == set(paths)
    for must in ("ui/package-lock.json", "setup/models.lock.json", "engine/voxpop_engine/textnorm.py",
                 "ui/src/assets/fonts/fonts.lock.json"):
        assert must in rec
    for k in mn.ENV_KEYS:
        assert f"setup/envs/{k}/env.lock.json" in rec


def test_detects_changed_input(tmp_path, monkeypatch):
    text = mn.OUT.read_text("utf-8")
    first = next(iter(mn.header_hashes(text).items()))
    fake = tmp_path / "N.md"
    fake.write_text(text.replace(first[1], "0" * 64), "utf-8")
    monkeypatch.setattr(mn, "OUT", fake)
    assert any(first[0] in s for s in mn.stale())
