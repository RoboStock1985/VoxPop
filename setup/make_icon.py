#!/usr/bin/env python3
"""Generate VoxPop's application icon (standard library only).

Usage:  python make_icon.py [OUT_DIR] [--svg-dir DIR] [--frames] [--check]

Writes OUT_DIR/voxpop.ico (frames 16, 20, 24, 32, 40, 48, 64, 128 and 256 px) and
OUT_DIR/voxpop-256.png. OUT_DIR defaults to <repo>/assets/generated. With --svg-dir it
also writes voxpop.svg (tier A) and voxpop-small.svg (tier C); --frames writes
voxpop-<size>.png for every frame; --check writes nothing and exits 1 when a committed SVG
differs from what would be written or a frame fails validation (SPEC 18.5.2).

The mark is a round pop filter in front of a microphone capsule (SPEC 18.5.1), drawn from
vector shapes at each frame size with 4x4 supersampling and source-over compositing in sRGB.
Only + - * / and math.sqrt are used, so the bytes are the same on every machine.
Runs on any Python 3.10+; it needs only zlib and struct - no Pillow.
"""
from __future__ import annotations

import argparse
import math
import os
import struct
import sys
import zlib
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Sequence

RGBA = tuple[int, int, int, int]

FRAME_SIZES = (16, 20, 24, 32, 40, 48, 64, 128, 256)
PNG_FRAME_MIN = 128
ICO_NAME = "voxpop.ico"
PNG_NAME = "voxpop-256.png"
SVG_NAME = "voxpop.svg"
SVG_SMALL_NAME = "voxpop-small.svg"
SS = 4  # supersampling per axis

Color = tuple[int, int, int]


def _hex(s: str) -> Color:
    return int(s[1:3], 16), int(s[3:5], 16), int(s[5:7], 16)


TILE_TOP, TILE_BOTTOM = "#262A30", "#111316"
CAP_TOP, CAP_BOTTOM = "#ECEAE5", "#BDB9B1"
INK, BG, AMBER = "#ECEAE5", "#0E0F11", "#F2A93B"
SLOT, STAND = "#2B2F35", "#8D9199"
FILTER_C = (100, 140)

# ---------------------------------------------------------------------------
# The mark: a list of layers, in drawing order. Each layer has a shape, a paint
# (flat colour or vertical gradient), an opacity and an optional clip shape.
# ---------------------------------------------------------------------------

# Shapes are tuples: ("rrect", x0, y0, x1, y1, r) | ("circle", cx, cy, r)
# | ("ring", cx, cy, outer, width) | ("frame", x0, y0, x1, y1, r, inset)
# | ("mesh", cx, cy, r)   (diagonal lines clipped to the disc)
Shape = tuple


@dataclass(frozen=True)
class Layer:
    shape: Shape
    color: str | None = None            # flat colour
    gradient: tuple[str, str, float, float, str] | None = None  # top, bottom, y0, y1, svg id
    opacity: float = 1.0


def tier_for(size: int) -> str:
    return "A" if size >= 64 else ("B" if size >= 32 else "C")


def build_layers(tier: str) -> list[Layer]:
    cx, cy = FILTER_C
    layers = [
        Layer(("rrect", 8, 8, 248, 248, 56), gradient=(TILE_TOP, TILE_BOTTOM, 8, 248, "tile-g")),
        Layer(("frame", 8, 8, 248, 248, 56, 2), color="#FFFFFF", opacity=0.06),
        Layer(("rrect", 140, 40, 212, 176, 36), gradient=(CAP_TOP, CAP_BOTTOM, 40, 176, "cap-g")),
    ]
    if tier == "A":
        slots = [(70, 6), (86, 6), (102, 6), (118, 6), (134, 6)]
    elif tier == "B":
        slots = [(86, 8), (102, 8), (118, 8)]
    else:
        slots = []
    for y, h in slots:
        layers.append(Layer(("rrect", 156, y, 196, y + h, 3), color=SLOT))
    if tier in ("A", "B"):
        layers.append(Layer(("rrect", 168, 176, 184, 204, 0), color=STAND))
        layers.append(Layer(("rrect", 144, 204, 208, 216, 6), color=STAND))
    outer, width = {"A": (76, 12), "B": (76, 16), "C": (84, 26)}[tier]
    layers.append(Layer(("ring", cx, cy, outer, width), color=AMBER))
    inner = outer - width
    layers.append(Layer(("circle", cx, cy, inner), color=BG, opacity=0.85 if tier == "C" else 0.72))
    if tier == "A":
        layers.append(Layer(("mesh", cx, cy, inner), color=INK, opacity=0.16))
    return layers


# ---------------------------------------------------------------------------
# Rasteriser
# ---------------------------------------------------------------------------

SQRT2 = math.sqrt(2.0)
MESH_STEP, MESH_HALF = 10.0, 0.75


def _in_rrect(x: float, y: float, x0: float, y0: float, x1: float, y1: float, r: float) -> bool:
    if x < x0 or x > x1 or y < y0 or y > y1:
        return False
    dx = max(x0 + r - x, x - (x1 - r), 0.0)
    dy = max(y0 + r - y, y - (y1 - r), 0.0)
    return dx * dx + dy * dy <= r * r


def _mesh_hit(x: float, y: float, cx: float, cy: float) -> bool:
    for u in ((x - cx) + (y - cy), (x - cx) - (y - cy)):
        d = u / SQRT2 / MESH_STEP
        frac = d - math.floor(d + 0.5)
        if abs(frac) * MESH_STEP <= MESH_HALF:
            return True
    return False


def _contains(shape: Shape, x: float, y: float) -> bool:
    kind = shape[0]
    if kind == "rrect":
        return _in_rrect(x, y, *shape[1:])
    if kind == "circle":
        dx, dy = x - shape[1], y - shape[2]
        return dx * dx + dy * dy <= shape[3] * shape[3]
    if kind == "ring":
        dx, dy = x - shape[1], y - shape[2]
        d2 = dx * dx + dy * dy
        inner = shape[3] - shape[4]
        return inner * inner < d2 <= shape[3] * shape[3]
    if kind == "frame":
        x0, y0, x1, y1, r, k = shape[1:]
        return _in_rrect(x, y, x0, y0, x1, y1, r) and not _in_rrect(x, y, x0 + k, y0 + k, x1 - k, y1 - k, r - k)
    if kind == "mesh":
        dx, dy = x - shape[1], y - shape[2]
        return dx * dx + dy * dy <= shape[3] * shape[3] and _mesh_hit(x, y, shape[1], shape[2])
    raise ValueError(f"unknown shape {kind}")


def _bbox(shape: Shape) -> tuple[float, float, float, float]:
    kind = shape[0]
    if kind in ("rrect", "frame"):
        return shape[1], shape[2], shape[3], shape[4]
    cx, cy, r = shape[1], shape[2], shape[3]
    return cx - r, cy - r, cx + r, cy + r


def _paint_at(layer: Layer, y: float) -> Color:
    if layer.gradient is None:
        return _hex(layer.color or "#000000")
    top, bottom, y0, y1, _ = layer.gradient
    t = min(max((y - y0) / (y1 - y0), 0.0), 1.0)
    a, b = _hex(top), _hex(bottom)
    return tuple(a[i] + (b[i] - a[i]) * t for i in range(3))  # type: ignore[return-value]


@dataclass(frozen=True)
class Raster:
    """Top-down RGBA pixels."""
    width: int
    height: int
    rgba: bytes

    def pixel(self, x: int, y: int) -> RGBA:
        i = (y * self.width + x) * 4
        r, g, b, a = self.rgba[i:i + 4]
        return r, g, b, a


def render_frame(size: int) -> Raster:
    scale = 256.0 / size
    layers = build_layers(tier_for(size))
    # Straight-alpha float canvas: r, g, b in 0..255, a in 0..1.
    px = [[0.0, 0.0, 0.0, 0.0] for _ in range(size * size)]
    for layer in layers:
        bx0, by0, bx1, by1 = _bbox(layer.shape)
        ix0, ix1 = max(int(bx0 / scale) - 1, 0), min(int(bx1 / scale) + 2, size)
        iy0, iy1 = max(int(by0 / scale) - 1, 0), min(int(by1 / scale) + 2, size)
        for py in range(iy0, iy1):
            for pxl in range(ix0, ix1):
                hits = 0
                for j in range(SS):
                    y = (py + (j + 0.5) / SS) * scale
                    for i in range(SS):
                        if _contains(layer.shape, (pxl + (i + 0.5) / SS) * scale, y):
                            hits += 1
                if hits == 0:
                    continue
                sa = hits / (SS * SS) * layer.opacity
                sr, sg, sb = _paint_at(layer, (py + 0.5) * scale)
                d = px[py * size + pxl]
                da = d[3]
                oa = sa + da * (1.0 - sa)
                k = da * (1.0 - sa)
                d[0] = (sr * sa + d[0] * k) / oa
                d[1] = (sg * sa + d[1] * k) / oa
                d[2] = (sb * sa + d[2] * k) / oa
                d[3] = oa
    out = bytearray()
    for r, g, b, a in px:
        out += bytes((int(r + 0.5), int(g + 0.5), int(b + 0.5), int(a * 255.0 + 0.5)))
    return Raster(size, size, bytes(out))


def build_frames() -> list[Raster]:
    return [render_frame(s) for s in FRAME_SIZES]


def validate_frame(img: Raster) -> None:
    n = img.width
    if img.height != n or len(img.rgba) != n * n * 4:
        raise ValueError(f"frame {n}px is not {n}x{n}")
    for x, y in ((0, 0), (n - 1, 0), (0, n - 1), (n - 1, n - 1)):
        if img.pixel(x, y)[3] != 0:
            raise ValueError(f"frame {n}px corner ({x},{y}) is not transparent")
    if img.pixel(n // 2, n // 2)[3] != 255:
        raise ValueError(f"frame {n}px centre pixel is not opaque")
    if tier_for(n) == "C":
        amber = _hex(AMBER)
        if not any(abs(img.pixel(x, y)[0] - amber[0]) < 24 and abs(img.pixel(x, y)[1] - amber[1]) < 24
                   and abs(img.pixel(x, y)[2] - amber[2]) < 24 and img.pixel(x, y)[3] == 255
                   for y in range(n) for x in range(n)):
            raise ValueError(f"frame {n}px has no amber pixels")


# ---------------------------------------------------------------------------
# SVG
# ---------------------------------------------------------------------------

def _n(v: float) -> str:
    s = f"{v:.2f}".rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def _rrect_path(x0: float, y0: float, x1: float, y1: float, r: float) -> str:
    a = f"A{_n(r)} {_n(r)} 0 0 1"
    return (f"M{_n(x0 + r)} {_n(y0)}H{_n(x1 - r)}{a} {_n(x1)} {_n(y0 + r)}V{_n(y1 - r)}{a} {_n(x1 - r)} {_n(y1)}"
            f"H{_n(x0 + r)}{a} {_n(x0)} {_n(y1 - r)}V{_n(y0 + r)}{a} {_n(x0 + r)} {_n(y0)}Z")


def _mesh_path(cx: float, cy: float, r: float) -> str:
    parts: list[str] = []
    kmax = int(r / (MESH_STEP * SQRT2))
    reach = r * 1.0
    for sign in (1, -1):
        for k in range(-kmax, kmax + 1):
            s = k * MESH_STEP * SQRT2
            if sign == 1:   # x + y = s (relative to the centre)
                a, b = (cx + s / 2 + reach, cy + s / 2 - reach), (cx + s / 2 - reach, cy + s / 2 + reach)
            else:           # x - y = s
                a, b = (cx + s / 2 - reach, cy - s / 2 - reach), (cx + s / 2 + reach, cy - s / 2 + reach)
            parts.append(f"M{_n(a[0])} {_n(a[1])}L{_n(b[0])} {_n(b[1])}")
    return "".join(parts)


def _fill_attrs(layer: Layer) -> str:
    fill = f"url(#{layer.gradient[4]})" if layer.gradient else (layer.color or "#000000").upper()
    s = f'fill="{fill}"'
    if layer.opacity != 1.0:
        s += f' fill-opacity="{_n(layer.opacity)}"'
    return s


def build_svg(tier: str) -> str:
    layers = build_layers(tier)
    defs: list[str] = []
    body: list[str] = []
    for layer in layers:
        if layer.gradient:
            top, bottom, y0, y1, gid = layer.gradient
            defs.append(f'<linearGradient id="{gid}" gradientUnits="userSpaceOnUse" x1="0" y1="{_n(y0)}" x2="0" y2="{_n(y1)}">'
                        f'<stop offset="0" stop-color="{top}"/><stop offset="1" stop-color="{bottom}"/></linearGradient>')
        sh = layer.shape
        if sh[0] == "rrect":
            x0, y0, x1, y1, r = sh[1:]
            rx = f' rx="{_n(r)}"' if r else ""
            body.append(f'<rect x="{_n(x0)}" y="{_n(y0)}" width="{_n(x1 - x0)}" height="{_n(y1 - y0)}"{rx} {_fill_attrs(layer)}/>')
        elif sh[0] == "frame":
            x0, y0, x1, y1, r, k = sh[1:]
            d = _rrect_path(x0, y0, x1, y1, r) + _rrect_path(x0 + k, y0 + k, x1 - k, y1 - k, r - k)
            body.append(f'<path fill-rule="evenodd" d="{d}" {_fill_attrs(layer)}/>')
        elif sh[0] == "ring":
            cx, cy, outer, w = sh[1:]
            body.append(f'<circle cx="{_n(cx)}" cy="{_n(cy)}" r="{_n(outer - w / 2)}" fill="none" '
                        f'stroke="{(layer.color or "").upper()}" stroke-width="{_n(w)}"/>')
        elif sh[0] == "circle":
            cx, cy, r = sh[1:]
            body.append(f'<circle cx="{_n(cx)}" cy="{_n(cy)}" r="{_n(r)}" {_fill_attrs(layer)}/>')
        elif sh[0] == "mesh":
            cx, cy, r = sh[1:]
            defs.append(f'<clipPath id="screen-clip"><circle cx="{_n(cx)}" cy="{_n(cy)}" r="{_n(r)}"/></clipPath>')
            body.append(f'<path clip-path="url(#screen-clip)" fill="none" stroke="{(layer.color or "").upper()}" '
                        f'stroke-opacity="{_n(layer.opacity)}" stroke-width="{_n(MESH_HALF * 2)}" d="{_mesh_path(cx, cy, r)}"/>')
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 256 256" width="256" height="256">\n'
            "<defs>\n" + "\n".join(defs) + "\n</defs>\n" + "\n".join(body) + "\n</svg>\n")


def svg_files() -> dict[str, bytes]:
    return {SVG_NAME: build_svg("A").encode("utf-8"), SVG_SMALL_NAME: build_svg("C").encode("utf-8")}


# ---------------------------------------------------------------------------
# Encoders (adapted from the sister app's icon script)
# ---------------------------------------------------------------------------

def _png_chunk(kind: bytes, data: bytes) -> bytes:
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)


def encode_png(img: Raster) -> bytes:
    """8-bit RGBA, non-interlaced PNG (filter type 0 on every row; the art compresses well anyway)."""
    stride = img.width * 4
    raw = b"".join(b"\x00" + img.rgba[y * stride:(y + 1) * stride] for y in range(img.height))
    header = struct.pack(">IIBBBBB", img.width, img.height, 8, 6, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n"
            + _png_chunk(b"IHDR", header)
            + _png_chunk(b"IDAT", zlib.compress(raw, 9))
            + _png_chunk(b"IEND", b""))


def encode_dib(img: Raster) -> bytes:
    """Classic ICO image: BITMAPINFOHEADER + bottom-up 32-bit BGRA + 1-bit AND mask.

    biHeight is twice the image height because it covers both the colour (XOR) bitmap
    and the AND mask. The mask marks fully transparent pixels with 1 so that consumers
    which ignore alpha still cut the shape out correctly.
    """
    w, h = img.width, img.height
    mask_stride = ((w + 31) // 32) * 4  # each mask row is padded to 32 bits
    xor = bytearray()
    mask = bytearray()
    for y in range(h - 1, -1, -1):  # DIBs are stored bottom-up
        mask_row = bytearray(mask_stride)
        for x in range(w):
            r, g, b, a = img.pixel(x, y)
            if a == 0:
                xor.extend((0, 0, 0, 0))
                mask_row[x // 8] |= 0x80 >> (x % 8)
            else:
                xor.extend((b, g, r, a))
        mask.extend(mask_row)
    header = struct.pack("<IiiHHIIiiII", 40, w, h * 2, 1, 32, 0, len(xor) + len(mask), 0, 0, 0, 0)
    return header + bytes(xor) + bytes(mask)


def encode_ico(frames: Sequence[Raster]) -> bytes:
    """ICONDIR + one ICONDIRENTRY per frame + the frame images."""
    if not frames:
        raise ValueError("an icon needs at least one frame")
    images: list[bytes] = []
    for img in frames:
        if img.width != img.height or not 1 <= img.width <= 256:
            raise ValueError(f"unsupported icon frame size {img.width}x{img.height}")
        images.append(encode_png(img) if img.width >= PNG_FRAME_MIN else encode_dib(img))

    out = bytearray(struct.pack("<HHH", 0, 1, len(frames)))
    offset = 6 + 16 * len(frames)
    for img, data in zip(frames, images):
        dim = 0 if img.width == 256 else img.width  # 0 means 256 in an ICONDIRENTRY
        out += struct.pack("<BBBBHHII", dim, dim, 0, 0, 1, 32, len(data), offset)
        offset += len(data)
    for data in images:
        out += data
    return bytes(out)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def write_atomic(path: Path, data: bytes) -> None:
    """Write via a temp file + os.replace, so a reader (the launcher build) never sees half a file."""
    tmp = path.with_name(path.name + ".part")
    with open(tmp, "wb") as fh:
        fh.write(data)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, path)


def default_out_dir() -> Path:
    return Path(__file__).resolve().parent.parent / "assets" / "generated"


def _wrote(path: Path, data: bytes) -> None:
    write_atomic(path, data)
    print(f"make_icon: wrote {path} ({len(data)} bytes)")


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate VoxPop's icon (.ico + 256 px .png, optional SVGs).")
    parser.add_argument("out_dir", nargs="?", type=Path, default=None,
                        help="output directory (default: <repo>/assets/generated)")
    parser.add_argument("--svg-dir", type=Path, default=None, help="also write voxpop.svg and voxpop-small.svg here")
    parser.add_argument("--frames", action="store_true", help="also write voxpop-<size>.png for every frame")
    parser.add_argument("--check", action="store_true",
                        help="write nothing; fail if a committed SVG differs or a frame is invalid")
    args = parser.parse_args(argv)
    out_dir: Path = args.out_dir if args.out_dir is not None else default_out_dir()

    try:
        frames = build_frames()
        for f in frames:
            validate_frame(f)
        svgs = svg_files() if args.svg_dir is not None else {}
        if args.check:
            bad = []
            for name, data in svgs.items():
                p = args.svg_dir / name
                # git may check text out with CRLF on Windows; the drawing is what matters.
                if not p.is_file() or p.read_bytes().replace(b"\r\n", b"\n") != data:
                    bad.append(name)
            if bad:
                raise ValueError("committed SVG differs from the drawing: " + ", ".join(bad))
            print(f"make_icon: check ok ({len(frames)} frames" + (f", {len(svgs)} svgs)" if svgs else ")"))
            return 0
        ico = encode_ico(frames)
        out_dir.mkdir(parents=True, exist_ok=True)
        _wrote(out_dir / ICO_NAME, ico)
        _wrote(out_dir / PNG_NAME, encode_png(frames[-1]))
        if args.frames:
            for f in frames:
                _wrote(out_dir / f"voxpop-{f.width}.png", encode_png(f))
        if svgs:
            args.svg_dir.mkdir(parents=True, exist_ok=True)
            for name, data in svgs.items():
                _wrote(args.svg_dir / name, data)
    except (OSError, ValueError) as exc:
        print(f"make_icon: error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
