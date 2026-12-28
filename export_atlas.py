"""Standalone sprite-atlas exporter for Memorias (GitHub Actions / headless safe).

Exports procedural pixel-art sprites into:
- assets/memorias_0.png  (single power-of-two RGBA PNG sprite sheet, 1px padded)
- assets/memorias.atlas  (Kivy JSON atlas referencing bottom-left UV coordinates)

Uses ONLY the Python standard library (zlib + struct + json) so it runs on
any GitHub Actions ubuntu-latest runner without Pillow, Kivy, or a GPU display.

Usage:
    python3 export_atlas.py
    python3 export_atlas.py --out-dir assets --name memorias --max-size 1024
"""

from __future__ import annotations

import argparse
import json
import os
import struct
import sys
import zlib
from typing import Dict, List, Optional, Tuple

RGBAImage = Tuple[int, int, bytearray]  # (width, height, row-major top-down RGBA bytes)

# Default fallback palette (used when assets.py cannot be imported headlessly).
_PALETTE: Dict[str, Tuple[int, int, int, int]] = {
    ".": (0, 0, 0, 0),
    "K": (22, 24, 34, 255),
    "W": (244, 246, 250, 255),
    "S": (176, 188, 206, 255),
    "D": (96, 108, 128, 255),
    "R": (220, 68, 72, 255),
    "G": (64, 184, 112, 255),
    "B": (72, 136, 232, 255),
    "Y": (246, 202, 76, 255),
    "O": (232, 132, 54, 255),
    "P": (162, 92, 214, 255),
    "C": (86, 212, 224, 255),
    "N": (132, 88, 56, 255),
    "T": (228, 188, 152, 255),
    "g": (46, 132, 78, 255),
    "d": (54, 62, 78, 255),
}

# Built-in crisp 16x16 starter patterns so export_atlas.py works standalone too.
_DEFAULT_PATTERNS: Dict[str, List[str]] = {
    "hero_knight": [
        "......KKKK......",
        ".....KSSSSK.....",
        "....KSSWWSSK....",
        "....KSDDDDSK....",
        "....KSTTTTSK....",
        ".....KTTTTK.....",
        "....KBBBBBBK....",
        "...KSBWWWWBSK...",
        "...KSBBBBBBK....",
        "...K.KBBBBK.K...",
        ".....KDDDDK.....",
        ".....KS..SK.....",
        ".....KS..SK.....",
        "....KDD..DDK....",
        "....KKK..KKK....",
        "................",
    ],
    "hero_mage": [
        "......KKKK......",
        ".....KPPPPK.....",
        "....KPWWWWPK....",
        "....KPPPPPPK....",
        ".....KTTTTK.....",
        ".....KTTTTK.....",
        "....KCCCCCCK....",
        "...KPCPPPCPCK...",
        "...K.KPPPPK.K...",
        ".....KPPPPK.....",
        "....KPPYYPPK....",
        "....KPPPPPPK....",
        "....KPPPPPPK....",
        "...KDD....DDK...",
        "...KKK....KKK...",
        "................",
    ],
    "hero_ranger": [
        "......KKKK......",
        ".....KGGGGK.....",
        "....KGGggGGK....",
        "....KSTTTTSK....",
        ".....KTTTTK.....",
        "....KGGggGGK....",
        "...KNNGGGGNK....",
        "...K.KGGGGK.K...",
        ".....KNNNNK.....",
        ".....KGGGGK.....",
        ".....Kg..gK.....",
        ".....Kg..gK.....",
        "....KNN..NNK....",
        "....KKK..KKK....",
        "................",
        "................",
    ],
    "enemy_slime": [
        "................",
        "................",
        "................",
        "................",
        ".....KKKKKK.....",
        "...KKGGGGGGKK...",
        "..KGGWWWWGGGGK..",
        "..KGGGGGGGGGGK..",
        ".KGGGKGGGGKGGGK.",
        ".KGGGKGGGGKGGGK.",
        ".KGGGGGGGGGGGGK.",
        ".KgGGgGGGGgGGgK.",
        "..KKggggggggKK..",
        "....KKKKKKKK....",
        "................",
        "................",
    ],
    "enemy_goblin": [
        "................",
        ".....KKKKKK.....",
        "...KKGGGGGGKK...",
        "..K.KGRGGRGK.K..",
        "....KGGGGGGK....",
        ".....KggggK.....",
        "....KNNNNNNK....",
        "...KGNNNNNNGK...",
        "....KNNNNNNK....",
        ".....KDDDDK.....",
        ".....Kg..gK.....",
        "....KNN..NNK....",
        "....KKK..KKK....",
        "................",
        "................",
        "................",
    ],
    "icon_potion": [
        "................",
        "......KKKK......",
        ".....KYYYYK.....",
        "......KSSK......",
        "......KWWK......",
        ".....KWWWWK.....",
        "....KWRRRRWK....",
        "...KRRRRRRRRK...",
        "...KRRWWRRRRK...",
        "...KRRRRRRRRK...",
        "...KRRRRRRRRK...",
        "....KRRRRRRK....",
        ".....KKKKKK.....",
        "................",
        "................",
        "................",
    ],
    "tile_grass": [
        "GGGGGGgGGGGGGGGG",
        "GGGGGGGGGGGgGGGG",
        "GGgGGGGGGGGGGGGG",
        "GGGGGGGGGGGGGGgG",
        "GGGGGGGGgGGGGGGG",
        "GGGGGGGGGGGGGGGG",
        "gGGGGGGGGGGGGGGG",
        "GGGGGGGGGGGGgGGG",
        "GGGGgGGGGGGGGGGG",
        "GGGGGGGGGGGGGGGG",
        "GGGGGGGGGGgGGGGG",
        "GGgGGGGGGGGGGGGG",
        "GGGGGGGGGGGGGGGG",
        "GGGGGGgGGGGGGGGG",
        "GGGGGGGGGGGGgGGG",
        "GGGGGGGGGGGGGGGG",
    ],
    "tile_stone": [
        "DDDDDDDDDDDDDDDD",
        "DSSSDSSSSSDSSSSD",
        "DSSSDSSSSSDSSSSD",
        "DDDDDDDDDDDDDDDD",
        "SSSDSSSSSSSDSSSS",
        "SSSDSSSSSSSDSSSS",
        "DDDDDDDDDDDDDDDD",
        "DSSSDSSSSSDSSSSD",
        "DSSSDSSSSSDSSSSD",
        "DDDDDDDDDDDDDDDD",
        "SSSDSSSSSSSDSSSS",
        "SSSDSSSSSSSDSSSS",
        "DDDDDDDDDDDDDDDD",
        "DSSSDSSSSSDSSSSD",
        "DSSSDSSSSSDSSSSD",
        "DDDDDDDDDDDDDDDD",
    ],
}


def render_pattern(rows: List[str], palette: Dict[str, Tuple[int, int, int, int]]) -> RGBAImage:
    """Convert an ASCII pixel grid into a top-down RGBA bytearray."""
    h = len(rows)
    w = max((len(r) for r in rows), default=1)
    buf = bytearray(w * h * 4)
    for y, row in enumerate(rows):
        for x, ch in enumerate(row):
            r, g, b, a = palette.get(ch, (0, 0, 0, 0))
            idx = (y * w + x) * 4
            buf[idx] = r
            buf[idx + 1] = g
            buf[idx + 2] = b
            buf[idx + 3] = a
    return (w, h, buf)


def load_sprites_from_assets_module() -> Dict[str, RGBAImage]:
    """Attempt to harvest raw procedural sprite buffers from assets.py.

    Falls back to ``_DEFAULT_PATTERNS`` when running standalone or when
    assets.py only constructs live OpenGL textures.
    """
    sprites: Dict[str, RGBAImage] = {}
    repo_dir = os.path.dirname(os.path.abspath(__file__))
    if repo_dir not in sys.path:
        sys.path.insert(0, repo_dir)

    try:
        import assets  # type: ignore[import-not-found]
    except Exception:
        assets = None

    if assets is not None:
        # 1) Optional explicit exporter hook if present in assets.py.
        exporter = getattr(assets, "export_procedural_rgba", None)
        if callable(exporter):
            try:
                raw_dict = exporter()
                if isinstance(raw_dict, dict):
                    for key, val in raw_dict.items():
                        if isinstance(val, tuple) and len(val) == 3:
                            w, h, data = val
                            sprites[str(key)] = (int(w), int(h), bytearray(data))
            except Exception:
                pass

        # 2) Optional raw ASCII pattern table + palette if exposed.
        if not sprites:
            raw_patterns = getattr(assets, "PROCEDURAL_PATTERNS", None) or getattr(
                assets, "_PATTERNS", None
            )
            palette = getattr(assets, "PALETTE", None) or _PALETTE
            if isinstance(raw_patterns, dict):
                for key, rows in raw_patterns.items():
                    if isinstance(rows, (list, tuple)) and rows and isinstance(rows[0], str):
                        sprites[str(key)] = render_pattern(list(rows), palette)

    if not sprites:
        for key, rows in _DEFAULT_PATTERNS.items():
            sprites[key] = render_pattern(rows, _PALETTE)
    return sprites


def _next_pow2(n: int) -> int:
    p = 1
    while p < n:
        p *= 2
    return p


def pack_sprites(
    sprites: Dict[str, RGBAImage], padding: int = 1, max_size: int = 1024
) -> Tuple[int, int, bytearray, Dict[str, List[int]]]:
    """Shelf-pack RGBA sprites into one power-of-two atlas sheet.

    Returns ``(atlas_w, atlas_h, rgba_bytes, kivy_regions)`` where
    ``kivy_regions`` uses Kivy's bottom-left ``[x, y, w, h]`` UV origin.
    """
    items = sorted(sprites.items(), key=lambda kv: (-kv[1][1], kv[0]))
    if not items:
        raise ValueError("No sprites available to pack.")

    # Estimate minimal square power-of-two size and grow if needed.
    total_area = sum((img[0] + padding * 2) * (img[1] + padding * 2) for _, img in items)
    side = max(64, _next_pow2(int(total_area ** 0.5) + 1))

    placements: Dict[str, Tuple[int, int, int, int]] = {}
    while side <= max_size:
        x = padding
        y = padding
        shelf_h = 0
        fit = True
        placements.clear()

        for name, (sw, sh, _data) in items:
            if sw + padding * 2 > side or sh + padding * 2 > side:
                fit = False
                break
            if x + sw + padding > side:
                x = padding
                y += shelf_h + padding
                shelf_h = 0
            if y + sh + padding > side:
                fit = False
                break
            placements[name] = (x, y, sw, sh)
            x += sw + padding
            if sh > shelf_h:
                shelf_h = sh

        if fit:
            break
        side *= 2
    else:
        raise RuntimeError(f"Sprites do not fit within max atlas size {max_size}x{max_size}.")

    atlas_w = side
    atlas_h = side
    atlas_buf = bytearray(atlas_w * atlas_h * 4)
    kivy_regions: Dict[str, List[int]] = {}

    for name, (px, py, sw, sh) in placements.items():
        _w, _h, src = sprites[name]
        for row in range(sh):
            src_start = row * sw * 4
            dst_start = ((py + row) * atlas_w + px) * 4
            atlas_buf[dst_start : dst_start + sw * 4] = src[src_start : src_start + sw * 4]

        # Convert top-down row coordinate to Kivy's bottom-left atlas origin.
        y_kivy = atlas_h - (py + sh)
        kivy_regions[name] = [px, y_kivy, sw, sh]

    return atlas_w, atlas_h, atlas_buf, kivy_regions


def _png_chunk(chunk_type: bytes, data: bytes) -> bytes:
    crc = zlib.crc32(chunk_type + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + chunk_type + data + struct.pack(">I", crc)


def write_png_rgba(path: str, width: int, height: int, rgba_bytes: bytearray) -> None:
    """Write a valid 32-bit RGBA PNG file using only Python stdlib."""
    raw = bytearray()
    stride = width * 4
    for y in range(height):
        raw.append(0)  # Filter type 0 (None)
        start = y * stride
        raw.extend(rgba_bytes[start : start + stride])

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    idat = zlib.compress(bytes(raw), level=9)
    png_bytes = (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", ihdr)
        + _png_chunk(b"IDAT", idat)
        + _png_chunk(b"IEND", b"")
    )

    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(png_bytes)


def export_atlas(out_dir: str, name: str = "memorias", padding: int = 1, max_size: int = 1024) -> Tuple[str, str]:
    sprites = load_sprites_from_assets_module()
    atlas_w, atlas_h, rgba_buf, regions = pack_sprites(sprites, padding=padding, max_size=max_size)

    os.makedirs(out_dir, exist_ok=True)
    png_filename = f"{name}_0.png"
    png_path = os.path.join(out_dir, png_filename)
    atlas_path = os.path.join(out_dir, f"{name}.atlas")

    write_png_rgba(png_path, atlas_w, atlas_h, rgba_buf)
    with open(atlas_path, "w", encoding="utf-8") as fh:
        json.dump({png_filename: regions}, fh, indent=2, sort_keys=True)

    print(
        f"Exported {len(regions)} sprites -> {png_path} ({atlas_w}x{atlas_h}) and {atlas_path}"
    )
    return png_path, atlas_path


def main() -> int:
    parser = argparse.ArgumentParser(description="Export Memorias procedural sprites to a Kivy PNG atlas.")
    parser.add_argument("--out-dir", default="assets", help="Output directory (default: assets)")
    parser.add_argument("--name", default="memorias", help="Atlas base name (default: memorias)")
    parser.add_argument("--padding", type=int, default=1, help="Pixel padding between sprites (default: 1)")
    parser.add_argument("--max-size", type=int, default=1024, help="Max atlas dimension in pixels (default: 1024)")
    args = parser.parse_args()

    export_atlas(
        out_dir=args.out_dir,
        name=args.name,
        padding=max(0, args.padding),
        max_size=max(64, args.max_size),
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())