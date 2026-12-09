"""T0: setup/make_icon.py is deterministic, valid and in step with the committed SVGs (SPEC 18.5.2, 4.13)."""
from __future__ import annotations

import hashlib
import importlib.util
import struct
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location("make_icon", REPO / "setup" / "make_icon.py")
assert SPEC and SPEC.loader
mi = importlib.util.module_from_spec(SPEC)
sys.modules["make_icon"] = mi
SPEC.loader.exec_module(mi)

PUBLIC = REPO / "ui" / "public"


@pytest.fixture(scope="module")
def built(tmp_path_factory: pytest.TempPathFactory) -> Path:
    out = tmp_path_factory.mktemp("icon")
    assert mi.main([str(out), "--frames"]) == 0
    return out


def test_same_bytes_twice(built: Path, tmp_path: Path) -> None:
    assert mi.main([str(tmp_path)]) == 0
    for name in (mi.ICO_NAME, mi.PNG_NAME):
        assert hashlib.sha256((built / name).read_bytes()).hexdigest() == hashlib.sha256((tmp_path / name).read_bytes()).hexdigest()


def test_ico_has_nine_frames(built: Path) -> None:
    data = (built / mi.ICO_NAME).read_bytes()
    reserved, kind, count = struct.unpack_from("<HHH", data)
    assert (reserved, kind, count) == (0, 1, 9)
    sizes = []
    for i in range(count):
        w, h, _, _, _, bpp, length, offset = struct.unpack_from("<BBBBHHII", data, 6 + 16 * i)
        size = w or 256
        sizes.append(size)
        assert h == w and bpp == 32
        image = data[offset:offset + length]
        assert image.startswith(b"\x89PNG") == (size >= 128)
    assert sizes == [16, 20, 24, 32, 40, 48, 64, 128, 256]


def test_frames_files_written(built: Path) -> None:
    for s in mi.FRAME_SIZES:
        assert (built / f"voxpop-{s}.png").read_bytes().startswith(b"\x89PNG")


def test_frames_validate() -> None:
    for s in (16, 24, 48, 256):
        mi.validate_frame(mi.render_frame(s))


def test_validation_rejects_opaque_corner() -> None:
    img = mi.render_frame(16)
    bad = mi.Raster(16, 16, bytes([255, 0, 0, 255]) + img.rgba[4:])
    with pytest.raises(ValueError):
        mi.validate_frame(bad)


def test_committed_svgs_match() -> None:
    for name, data in mi.svg_files().items():
        assert (PUBLIC / name).read_bytes().replace(b"\r\n", b"\n") == data


def test_check_passes_and_writes_nothing(tmp_path: Path) -> None:
    assert mi.main([str(tmp_path / "out"), "--check", "--svg-dir", str(PUBLIC)]) == 0
    assert not (tmp_path / "out").exists()


def test_check_fails_on_changed_svg(tmp_path: Path) -> None:
    for name, data in mi.svg_files().items():
        (tmp_path / name).write_bytes(data)
    (tmp_path / mi.SVG_NAME).write_bytes(mi.svg_files()[mi.SVG_NAME] + b" ")
    assert mi.main(["--check", "--svg-dir", str(tmp_path)]) == 1


def test_svg_shape() -> None:
    a, c = mi.svg_files()[mi.SVG_NAME].decode(), mi.svg_files()[mi.SVG_SMALL_NAME].decode()
    assert 'viewBox="0 0 256 256"' in a and "screen-clip" in a
    assert "screen-clip" not in c


def test_usage_error_exits_2() -> None:
    with pytest.raises(SystemExit) as e:
        mi.main(["--nope"])
    assert e.value.code == 2
