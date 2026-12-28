"""Dual-mode procedural & file-based texture/sprite manager for Memorias (Kivy).

Mode A (zero external files required):
    Generates crisp 16x16 RGBA OpenGL ES 2 Kivy ``Texture`` objects once at
    boot (tiles, characters, enemies, props, icons, and a 1x1 white pixel)
    with nearest-neighbor filtering (``mag_filter='nearest'``).

Mode B (optional future optimization):
    Automatically scans ``assets/`` for ``.atlas`` files and standalone ``.png``
    sprite sheets/images. Any matching key overrides the Mode A procedural
    texture cleanly without duplicating atlas backing images in VRAM.

Memory design for 2GB RAM Android devices:
    - Each 16x16 RGBA texture uses only 1 KB of VRAM.
    - Temporary pixel bytearrays are discarded immediately after upload.
    - ``min_filter`` and ``mag_filter`` are set to ``'nearest'`` (no mipmaps).
    - Textures are created lazily on first ``load_all()`` / ``get()`` call so
      importing this module before Kivy initializes OpenGL is always safe.
"""

from __future__ import annotations

import json
import logging
import os
from typing import Dict, List, Optional, Sequence, Set, Tuple

try:
    from kivy.atlas import Atlas
    from kivy.core.image import Image as CoreImage
    from kivy.graphics.texture import Texture
except Exception:  # pragma: no cover - allows syntax/unit checks without Kivy
    Atlas = None  # type: ignore[assignment]
    CoreImage = None  # type: ignore[assignment]
    Texture = None  # type: ignore[assignment]

logger = logging.getLogger("memorias.assets")

Color = Tuple[int, int, int, int]

TRANSPARENT: Color = (0, 0, 0, 0)
WHITE: Color = (255, 255, 255, 255)
BLACK: Color = (18, 18, 24, 255)

# Palette tuned for clear contrast on small Android screens
PALETTE: Dict[str, Color] = {
    ".": TRANSPARENT,
    "k": BLACK,
    "w": WHITE,
    "g": (86, 152, 76, 255),      # grass mid
    "G": (62, 118, 56, 255),      # grass dark
    "l": (122, 186, 98, 255),     # grass light
    "d": (146, 102, 66, 255),     # dirt mid
    "D": (110, 72, 44, 255),      # dirt dark
    "t": (176, 132, 88, 255),     # dirt light / wood light
    "s": (132, 136, 146, 255),    # stone mid
    "S": (92, 96, 108, 255),      # stone dark
    "c": (174, 178, 188, 255),    # stone light
    "b": (60, 120, 186, 255),     # water/mana blue
    "B": (42, 86, 148, 255),      # deep blue
    "a": (128, 194, 232, 255),    # sky/foam/cyan
    "r": (208, 62, 62, 255),      # red
    "R": (146, 36, 44, 255),      # dark red
    "p": (244, 196, 160, 255),    # skin
    "P": (212, 154, 118, 255),    # skin shade
    "y": (244, 208, 72, 255),     # gold/yellow
    "Y": (196, 148, 36, 255),     # gold shade
    "o": (236, 136, 52, 255),     # orange
    "u": (148, 92, 202, 255),     # purple/memory
    "U": (98, 54, 146, 255),      # dark purple
    "m": (82, 188, 128, 255),     # slime green
    "M": (46, 132, 86, 255),      # slime shade
    "n": (134, 86, 50, 255),      # wood mid
    "N": (88, 54, 30, 255),       # wood dark
    "h": (236, 212, 156, 255),    # sand light
    "H": (206, 178, 120, 255),    # sand mid
    "e": (64, 68, 84, 255),       # shadow/dark cloth
}


class _PixelCanvas:
    """Compact top-down RGBA pixel buffer with immediate GL texture upload."""

    __slots__ = ("width", "height", "buf")

    def __init__(self, width: int, height: int, fill: Color = TRANSPARENT) -> None:
        self.width = width
        self.height = height
        self.buf = bytearray(fill * (width * height))

    def set_px(self, x: int, y: int, color: Color) -> None:
        if 0 <= x < self.width and 0 <= y < self.height:
            idx = (y * self.width + x) * 4
            self.buf[idx] = color[0]
            self.buf[idx + 1] = color[1]
            self.buf[idx + 2] = color[2]
            self.buf[idx + 3] = color[3]

    def fill_rect(self, x: int, y: int, w: int, h: int, color: Color) -> None:
        x0 = max(0, x)
        y0 = max(0, y)
        x1 = min(self.width, x + w)
        y1 = min(self.height, y + h)
        row_bytes = bytes(color) * max(0, x1 - x0)
        if not row_bytes:
            return
        stride = self.width * 4
        for py in range(y0, y1):
            start = py * stride + x0 * 4
            self.buf[start : start + len(row_bytes)] = row_bytes

    def draw_pattern(self, rows: Sequence[str], palette: Dict[str, Color] = PALETTE) -> None:
        for y, row in enumerate(rows):
            if y >= self.height:
                break
            for x, ch in enumerate(row):
                if x >= self.width:
                    break
                color = palette.get(ch)
                if color is not None and color[3] > 0:
                    self.set_px(x, y, color)

    def to_texture(self) -> "Texture":
        """Upload pixels to an OpenGL ES 2 nearest-neighbor Kivy Texture."""
        if Texture is None:
            raise RuntimeError("Kivy graphics Texture is unavailable in this environment.")

        # Flip rows vertically so (0, 0) in _PixelCanvas maps to top-left on screen.
        stride = self.width * 4
        flipped = bytearray(len(self.buf))
        for y in range(self.height):
            src = (self.height - 1 - y) * stride
            dst = y * stride
            flipped[dst : dst + stride] = self.buf[src : src + stride]

        tex = Texture.create(size=(self.width, self.height), colorfmt="rgba")
        tex.blit_buffer(bytes(flipped), colorfmt="rgba", bufferfmt="ubyte")
        _apply_nearest_filter(tex)
        return tex


def _apply_nearest_filter(tex: "Texture") -> None:
    tex.mag_filter = "nearest"
    tex.min_filter = "nearest"
    try:
        tex.wrap = "clamp_to_edge"
    except Exception:
        pass


def _build_from_pattern(rows: Sequence[str], size: int = 16) -> _PixelCanvas:
    canvas = _PixelCanvas(size, size, TRANSPARENT)
    canvas.draw_pattern(rows)
    return canvas


def _tile_grass(variant: int = 0) -> _PixelCanvas:
    c = _PixelCanvas(16, 16, PALETTE["g"])
    blades = (
        [(2, 3), (6, 2), (11, 4), (4, 10), (9, 12), (13, 9)]
        if variant == 0
        else [(1, 6), (5, 3), (12, 2), (3, 13), (8, 8), (14, 12)]
    )
    for x, y in blades:
        c.set_px(x, y, PALETTE["l"])
        c.set_px(x, y + 1, PALETTE["G"])
    # Subtle pixel dither
    for x, y in ((0, 0), (7, 5), (14, 1), (10, 14), (2, 12)):
        c.set_px(x, y, PALETTE["G"])
    return c


def _tile_dirt() -> _PixelCanvas:
    c = _PixelCanvas(16, 16, PALETTE["d"])
    for x, y in ((2, 2), (8, 4), (13, 3), (4, 9), (10, 11), (1, 14), (14, 13)):
        c.set_px(x, y, PALETTE["D"])
    for x, y in ((5, 3), (11, 7), (3, 12), (7, 13)):
        c.set_px(x, y, PALETTE["t"])
    return c


def _tile_stone() -> _PixelCanvas:
    c = _PixelCanvas(16, 16, PALETTE["s"])
    c.fill_rect(0, 0, 16, 1, PALETTE["c"])
    c.fill_rect(0, 8, 16, 1, PALETTE["S"])
    c.fill_rect(7, 0, 1, 8, PALETTE["S"])
    c.fill_rect(14, 8, 1, 8, PALETTE["S"])
    for x, y in ((3, 3), (11, 5), (4, 12), (9, 10)):
        c.set_px(x, y, PALETTE["c"])
    for x, y in ((1, 6), (13, 2), (6, 14)):
        c.set_px(x, y, PALETTE["S"])
    return c


def _tile_wall() -> _PixelCanvas:
    c = _PixelCanvas(16, 16, PALETTE["S"])
    # Top brick row
    c.fill_rect(0, 0, 16, 7, PALETTE["s"])
    c.fill_rect(0, 0, 16, 1, PALETTE["c"])
    c.fill_rect(7, 0, 1, 7, PALETTE["k"])
    c.fill_rect(15, 0, 1, 7, PALETTE["k"])
    c.fill_rect(0, 7, 16, 1, PALETTE["k"])
    # Bottom brick row
    c.fill_rect(0, 8, 16, 7, PALETTE["s"])
    c.fill_rect(0, 8, 16, 1, PALETTE["c"])
    c.fill_rect(3, 8, 1, 7, PALETTE["k"])
    c.fill_rect(11, 8, 1, 7, PALETTE["k"])
    c.fill_rect(0, 15, 16, 1, PALETTE["k"])
    return c


def _tile_water() -> _PixelCanvas:
    c = _PixelCanvas(16, 16, PALETTE["b"])
    for y in (3, 9, 14):
        c.fill_rect((y * 2) % 9, y, 4, 1, PALETTE["a"])
        c.fill_rect((y * 3 + 4) % 10, y + 1, 3, 1, PALETTE["B"])
    return c


def _tile_sand() -> _PixelCanvas:
    c = _PixelCanvas(16, 16, PALETTE["h"])
    for x, y in ((2, 4), (7, 2), (12, 6), (4, 11), (10, 13), (14, 10)):
        c.set_px(x, y, PALETTE["H"])
    for x, y in ((6, 8), (13, 1)):
        c.set_px(x, y, PALETTE["y"])
    return c


def _tile_wood_floor() -> _PixelCanvas:
    c = _PixelCanvas(16, 16, PALETTE["n"])
    for y in (0, 4, 8, 12):
        c.fill_rect(0, y, 16, 1, PALETTE["N"])
        c.fill_rect(0, y + 1, 16, 1, PALETTE["t"])
    c.fill_rect(5, 0, 1, 4, PALETTE["N"])
    c.fill_rect(12, 4, 1, 4, PALETTE["N"])
    c.fill_rect(3, 8, 1, 4, PALETTE["N"])
    c.fill_rect(10, 12, 1, 4, PALETTE["N"])
    return c


def _tile_path() -> _PixelCanvas:
    c = _tile_dirt()
    c.fill_rect(2, 2, 4, 3, PALETTE["c"])
    c.fill_rect(9, 4, 5, 3, PALETTE["s"])
    c.fill_rect(4, 10, 5, 3, PALETTE["s"])
    c.fill_rect(11, 11, 3, 3, PALETTE["c"])
    return c


# Compact 16x16 pixel art maps
_PLAYER_IDLE_0 = [
    ".....kkkkkk.....",
    "....kbbbbbbk....",
    "...kbbbbbbbbk...",
    "...kppppppppk...",
    "...kpwkppkwpk...",
    "...kpkppppkpk...",
    "....kppppppk....",
    "...kkoooooook...",
    "..kboobbbboobk..",
    "..kboobbbboobk..",
    "...kkoooooook...",
    "....kbbbbbbk....",
    "....keekkeek....",
    "....keekkeek....",
    "...knnkk.kknk...",
    "....kkk...kkk...",
]

_PLAYER_IDLE_1 = [
    "................",
    ".....kkkkkk.....",
    "....kbbbbbbk....",
    "...kbbbbbbbbk...",
    "...kppppppppk...",
    "...kpwkppkwpk...",
    "...kpkppppkpk...",
    "....kppppppk....",
    "...kkoooooook...",
    "..kboobbbboobk..",
    "..kboobbbboobk..",
    "...kkoooooook...",
    "....kbbbbbbk....",
    "....keekkeek....",
    "...knnkk.kknk...",
    "....kkk...kkk...",
]

_PLAYER_WALK_0 = [
    ".....kkkkkk.....",
    "....kbbbbbbk....",
    "...kbbbbbbbbk...",
    "...kppppppppk...",
    "...kpwkppkwpk...",
    "...kpkppppkpk...",
    "....kppppppk....",
    "...kkoooooook...",
    "..kboobbbboobk..",
    "..kboobbbboobk..",
    "...kkoooooook...",
    "....kbbbbbbk....",
    "...keek..keek...",
    "..knnkk...keek..",
    "...kkk...knnkk..",
    "..........kkk...",
]

_PLAYER_WALK_1 = [
    ".....kkkkkk.....",
    "....kbbbbbbk....",
    "...kbbbbbbbbk...",
    "...kppppppppk...",
    "...kpwkppkwpk...",
    "...kpkppppkpk...",
    "....kppppppk....",
    "...kkoooooook...",
    "..kboobbbboobk..",
    "..kboobbbboobk..",
    "...kkoooooook...",
    "....kbbbbbbk....",
    "...keek..keek...",
    "..keek...knnkk..",
    "..knnkk...kkk...",
    "...kkk..........",
]

_NPC_ELDER = [
    ".....kkkkkk.....",
    "....kcccccck....",
    "...kcccccccck...",
    "...kppppppppk...",
    "...kpkkppkkpk...",
    "...kwwwwwwwwk...",
    "...kwwwwwwwwk...",
    "....kwwwwwwk....",
    "...kkuuuuuukk...",
    "..kcuuuuuuuuck..",
    "..kcuuuuuuuuck..",
    "...kkuuuuuukk...",
    "...kUUUUUUUUk...",
    "...kUUUUUUUUk...",
    "...knnkk.kknk...",
    "....kkk...kkk...",
]

_NPC_MERCHANT = [
    ".....kkkkkk.....",
    "....kYYYYYYk....",
    "...kyyyyyyyyk...",
    "...kppppppppk...",
    "...kpkppppkpk...",
    "....kppppppk....",
    "...kknnnnnnkk...",
    "..krnnnnnnnnrk..",
    "..krnyyyyyynrk..",
    "...kknnnnnnkk...",
    "....knnnnnnk....",
    "....keekkeek....",
    "....keekkeek....",
    "...knnkk.kknk...",
    "....kkk...kkk...",
    "................",
]

_ENEMY_SLIME_0 = [
    "................",
    "................",
    "................",
    "................",
    ".....kkkkkk.....",
    "...kkmmmmmmkk...",
    "..kmmwwmmmmmmk..",
    ".kmmmwmmmmmmmmk.",
    ".kmmmkmmmmkmmmk.",
    "kmmmmkmmmmkmmmmk",
    "kmmmmmmmmmmmmmmk",
    "kMMMmmmmmmmmMMMk",
    ".kMMMMMMMMMMMMk.",
    "..kkkkkkkkkkkk..",
    "................",
    "................",
]

_ENEMY_SLIME_1 = [
    "................",
    "................",
    "................",
    "................",
    "................",
    "....kkkkkkkk....",
    "..kkmmmmmmmmkk..",
    ".kmmwwmmmmmmmmk.",
    ".kmmmkmmmmkmmmk.",
    "kmmmmkmmmmkmmmmk",
    "kmmmmmmmmmmmmmmk",
    "kMMMmmmmmmmmMMMk",
    "kMMMMMMMMMMMMMMk",
    ".kkkkkkkkkkkkkk.",
    "................",
    "................",
]

_ENEMY_SHADOW = [
    "................",
    ".....kkkkkk.....",
    "...kkUUUUUUkk...",
    "..kUUeeeeeeUUk..",
    "..kUekeeeeekUk..",
    ".kUeeweeeewUUUk.",
    ".kUUeeeeeeeeUUk.",
    ".kUUeeeeeeeeUUk.",
    ".kUUUeeeeeeUUUk.",
    ".kUUUeeeeeeUUUk.",
    "..kUUUeeeeUUUk..",
    "..kUU.kUUk.UUk..",
    "...kk..kk..kk...",
    "................",
    "................",
    "................",
]

_ENEMY_BAT = [
    "................",
    "................",
    ".kk..........kk.",
    "kUUk........kUUk",
    "kUUUk..kk..kUUUk",
    ".kUUUkkUUkkUUUk.",
    ".kUUUUrUUUrUUUk.",
    "..kUUUUUUUUUUk..",
    "...kUUUwwUUUk...",
    "....kkUUUUkk....",
    "......kkkk......",
    "................",
    "................",
    "................",
    "................",
    "................",
]

_PROP_TREE = [
    ".....kkkkkk.....",
    "...kkgllllgkk...",
    "..kgllgllgllgk..",
    ".kgllgllllgllgk.",
    ".kgggllllllgggk.",
    ".kgGggggggggGgk.",
    ".kGGGGggggGGGGk.",
    "..kGGGGGGGGGGk..",
    "...kkkGGGGkkk...",
    "......knnk......",
    "......knNk......",
    "......knNk......",
    "......knNk......",
    ".....knNNnk.....",
    ".....kkkkkk.....",
    "................",
]

_PROP_BUSH = [
    "................",
    "................",
    "................",
    "................",
    ".....kkkkkk.....",
    "...kkgllllgkk...",
    "..kgllgrlgllgk..",
    ".kgllgllllgllgk.",
    ".kgggllrlgglggk.",
    ".kGGGGggggGGGGk.",
    "..kGGGGGGGGGGk..",
    "...kkkkkkkkkk...",
    "................",
    "................",
    "................",
    "................",
]

_PROP_ROCK = [
    "................",
    "................",
    "................",
    "................",
    ".....kkkkkk.....",
    "...kkcccccckk...",
    "..kcccssssscck..",
    ".kccssssssssssk.",
    ".kcssssssssssSk.",
    ".kSSSSSSSSSSSSk.",
    "..kSSSSSSSSSSk..",
    "...kkkkkkkkkk...",
    "................",
    "................",
    "................",
    "................",
]

_PROP_CHEST_CLOSED = [
    "................",
    "................",
    "...kkkkkkkkkk...",
    "..knnttttttnnk..",
    ".knnttttttttnnk.",
    ".kyyyyyyyyyyyyk.",
    ".kNNNNyyyyNNNNk.",
    ".knnnnkyyknnnnk.",
    ".knnnnkyyknnnnk.",
    ".knnnnkkkkNNNNk.",
    ".kNNNNNNNNNNNNk.",
    ".kYYYYYYYYYYYYk.",
    "..kkkkkkkkkkkk..",
    "................",
    "................",
    "................",
]

_PROP_CHEST_OPEN = [
    "..kkkkkkkkkkkk..",
    ".kyyyyyyyyyyyyk.",
    ".kNNNNNNNNNNNNk.",
    ".kNeeeeeeeeeeNk.",
    ".kNeeyyyyyyeeNk.",
    ".kNeyyyyyyyyYNk.",
    ".kyyyyyyyyyyyyk.",
    ".kNNNNyyyyNNNNk.",
    ".knnnnkyyknnnnk.",
    ".knnnnkyyknnnnk.",
    ".kNNNNNNNNNNNNk.",
    ".kYYYYYYYYYYYYk.",
    "..kkkkkkkkkkkk..",
    "................",
    "................",
    "................",
]

_PROP_MEMORY_ORB = [
    "................",
    "................",
    "......aaaa......",
    "....kkaaaakk....",
    "...kaawuuuaak...",
    "..kauwuuuuuuak..",
    "..kauuuuuuuuak..",
    "..kbuuuuuuuubk..",
    "..kbuuuUUuuubk..",
    "...kbUUUUUUbk...",
    "....kkBBBBkk....",
    "......kkkk......",
    ".....a....a.....",
    "................",
    "................",
    "................",
]

_PROP_TORCH = [
    "................",
    ".......yy.......",
    "......yooy......",
    ".....yorooy.....",
    ".....yooooy.....",
    "......krrk......",
    "......kSSk......",
    "......knnk......",
    "......knNk......",
    "......knNk......",
    "......knNk......",
    "......knNk......",
    "......knNk......",
    "......kkkk......",
    "................",
    "................",
]

_PROP_SIGN = [
    "................",
    "..kkkkkkkkkkkk..",
    ".kttttttttttttk.",
    ".ktnnnntnnnnttk.",
    ".kttttttttttttk.",
    ".ktntttttnnnttk.",
    ".kNNNNNNNNNNNNk.",
    "..kkkkkkkkkkkk..",
    "......knnk......",
    "......knNk......",
    "......knNk......",
    "......knNk......",
    "......knNk......",
    "......kkkk......",
    "................",
    "................",
]

_PROP_DOOR = [
    "...kkkkkkkkkk...",
    "..kNNNNNNNNNNk..",
    ".kNttttttttttNk.",
    ".kNtnnnnnnnntNk.",
    ".kNtnnnnnnnntNk.",
    ".kNtnnnnnnnntNk.",
    ".kNtnnnnnnnntNk.",
    ".kNtnnnnnnnytNk.",
    ".kNtnnnnnnnYtNk.",
    ".kNtnnnnnnnntNk.",
    ".kNtnnnnnnnntNk.",
    ".kNtnnnnnnnntNk.",
    ".kNtnnnnnnnntNk.",
    ".kNnnnnnnnnnnNk.",
    ".kSSSSSSSSSSSSk.",
    ".kkkkkkkkkkkkkk.",
]

_ICON_HEART = [
    "................",
    "................",
    "...kkk....kkk...",
    "..krrrk..krrrk..",
    ".krwrrrkkrwrrrk.",
    ".krrrrrrrrrrrrk.",
    ".krrrrrrrrrrrrk.",
    ".krrRRRRRRRRrrk.",
    "..kRRRRRRRRRRk..",
    "...kRRRRRRRRk...",
    "....kRRRRRRk....",
    ".....kRRRRk.....",
    "......kRRk......",
    ".......kk.......",
    "................",
    "................",
]

_ICON_HEART_EMPTY = [
    "................",
    "................",
    "...kkk....kkk...",
    "..kSSSk..kSSSk..",
    ".kSeeeSkkSeeeSk.",
    ".kSeeeeeeeeeeSk.",
    ".kSeeeeeeeeeeSk.",
    ".kSeeeeeeeeeeSk.",
    "..keeeeeeeeeek..",
    "...keeeeeeeek...",
    "....keeeeeek....",
    ".....keeeek.....",
    "......keek......",
    ".......kk.......",
    "................",
    "................",
]

_ICON_MANA = [
    "................",
    ".......kk.......",
    "......kbbk......",
    ".....kbaabk.....",
    "....kbawabbk....",
    "...kbaabbbbbk...",
    "..kbbbbbbbbbbk..",
    "..kbbbbbbbbBBk..",
    "..kBBBBBBBBBBk..",
    "...kBBBBBBBBk...",
    "....kkBBBBkk....",
    "......kkkk......",
    "................",
    "................",
    "................",
    "................",
]

_ICON_COIN = [
    "................",
    "................",
    ".....kkkkkk.....",
    "...kkyyyyyykk...",
    "..kyywwyyyyyyk..",
    "..kyywYYYYYyyk..",
    ".kyyyYyyyyyYyyk.",
    ".kyyyYyyyyyYyyk.",
    ".kyyyYyyyyyYyyk.",
    ".kyyyYyyyyyYyyk.",
    "..kyyYYYYYYyyk..",
    "..kyyyyyyyyYYk..",
    "...kkYYYYYYkk...",
    ".....kkkkkk.....",
    "................",
    "................",
]

_ICON_MEMORY = [
    "................",
    ".......kk.......",
    "......kaak......",
    ".....kawuak.....",
    "....kauuuuak....",
    "...kbuuuuuubk...",
    "..kbuuuwwuuubk..",
    "..kbuuuwwuuubk..",
    "...kbuuuuuubk...",
    "....kbuuuubk....",
    ".....kBUUBk.....",
    "......kBBk......",
    ".......kk.......",
    "................",
    "................",
    "................",
]

_ICON_SWORD = [
    "................",
    "............kkk.",
    "...........kwwk.",
    "..........kwcck.",
    ".........kwcck..",
    "........kwcck...",
    ".......kwcck....",
    "...kk.kwcck.....",
    "...kykccck......",
    "....kyyyk.......",
    "...kNkyyk.......",
    "..kNnk..k.......",
    ".kNNk...........",
    ".kkk............",
    "................",
    "................",
]

_ICON_SHIELD = [
    "................",
    "..kkkkkkkkkkkk..",
    ".kccbbbbbbbbcck.",
    ".kcbbbbwwbbbbcS.",
    ".kcbbyyyyyybbcS.",
    ".kcbbbyyybbbbcS.",
    ".kcbbbyyybbbbcS.",
    ".kcbbbyyybbbbcS.",
    "..kcbbbbbbbbcS..",
    "..kSbbbbbbbbSk..",
    "...kSbbbbbbSk...",
    "....kSbbbbSk....",
    ".....kSbbSk.....",
    "......kSSk......",
    ".......kk.......",
    "................",
]

_ICON_POTION = [
    "................",
    "......kkkk......",
    ".....kttttk.....",
    ".....knnnnk.....",
    "......kcck......",
    "......kcck......",
    ".....kcaack.....",
    "....kcrrrrck....",
    "...kcrrwrrrck...",
    "...kcrrrrrrck...",
    "...kcrrRRRRck...",
    "....kcRRRRck....",
    ".....kkkkkk.....",
    "................",
    "................",
    "................",
]

_ICON_SETTINGS = [
    "................",
    "......kkkk......",
    "..kk..kcck..kk..",
    ".kcckksccskkcck.",
    ".kcccssssssccck.",
    "..kcsskkkkssck..",
    ".kcsskecckessck.",
    ".ksskecccckessk.",
    ".ksskecccckessk.",
    ".kcsskecckessck.",
    "..kcsskkkkssck..",
    ".kcccssssssccck.",
    ".kcckksccskkcck.",
    "..kk..kSSk..kk..",
    "......kkkk......",
    "................",
]

_ICON_SAVE = [
    "................",
    ".kkkkkkkkkkkkk..",
    ".kbbbbbbbbbbbsk.",
    ".kbbkkkkkkkkbsk.",
    ".kbbkcccccckbsk.",
    ".kbbkcckkcckbsk.",
    ".kbbkcccccckbsk.",
    ".kbbbbbbbbbbbsk.",
    ".kbbkkkkkkkkbsk.",
    ".kbbkwwwwwwkbsk.",
    ".kbbkwwwwwwkbsk.",
    ".kbbkwwwwwwkbsk.",
    ".kbbkkkkkkkkbsk.",
    ".kBBBBBBBBBBBSk.",
    ".kkkkkkkkkkkkkk.",
    "................",
]


def _build_procedural_canvases() -> Dict[str, _PixelCanvas]:
    """Define all Mode A procedural pixel-art assets."""
    return {
        # 1x1 white pixel for tinted UI fills, shadows, and particles
        "icon_pixel": _PixelCanvas(1, 1, WHITE),
        # Tiles
        "tile_grass": _tile_grass(0),
        "tile_grass_alt": _tile_grass(1),
        "tile_dirt": _tile_dirt(),
        "tile_stone": _tile_stone(),
        "tile_wall": _tile_wall(),
        "tile_water": _tile_water(),
        "tile_sand": _tile_sand(),
        "tile_wood_floor": _tile_wood_floor(),
        "tile_path": _tile_path(),
        # Characters
        "player_idle_0": _build_from_pattern(_PLAYER_IDLE_0),
        "player_idle_1": _build_from_pattern(_PLAYER_IDLE_1),
        "player_walk_0": _build_from_pattern(_PLAYER_WALK_0),
        "player_walk_1": _build_from_pattern(_PLAYER_WALK_1),
        "npc_elder": _build_from_pattern(_NPC_ELDER),
        "npc_merchant": _build_from_pattern(_NPC_MERCHANT),
        # Enemies
        "enemy_slime_0": _build_from_pattern(_ENEMY_SLIME_0),
        "enemy_slime_1": _build_from_pattern(_ENEMY_SLIME_1),
        "enemy_shadow": _build_from_pattern(_ENEMY_SHADOW),
        "enemy_bat": _build_from_pattern(_ENEMY_BAT),
        # Props
        "prop_tree": _build_from_pattern(_PROP_TREE),
        "prop_bush": _build_from_pattern(_PROP_BUSH),
        "prop_rock": _build_from_pattern(_PROP_ROCK),
        "prop_chest_closed": _build_from_pattern(_PROP_CHEST_CLOSED),
        "prop_chest_open": _build_from_pattern(_PROP_CHEST_OPEN),
        "prop_memory_orb": _build_from_pattern(_PROP_MEMORY_ORB),
        "prop_torch": _build_from_pattern(_PROP_TORCH),
        "prop_sign": _build_from_pattern(_PROP_SIGN),
        "prop_door": _build_from_pattern(_PROP_DOOR),
        # Icons
        "icon_heart": _build_from_pattern(_ICON_HEART),
        "icon_heart_empty": _build_from_pattern(_ICON_HEART_EMPTY),
        "icon_mana": _build_from_pattern(_ICON_MANA),
        "icon_coin": _build_from_pattern(_ICON_COIN),
        "icon_memory": _build_from_pattern(_ICON_MEMORY),
        "icon_sword": _build_from_pattern(_ICON_SWORD),
        "icon_shield": _build_from_pattern(_ICON_SHIELD),
        "icon_potion": _build_from_pattern(_ICON_POTION),
        "icon_settings": _build_from_pattern(_ICON_SETTINGS),
        "icon_save": _build_from_pattern(_ICON_SAVE),
    }


def _collect_atlas_pages(atlas_path: str) -> Set[str]:
    """Read PNG page filenames referenced by a Kivy ``.atlas`` JSON file."""
    pages: Set[str] = set()
    atlas_dir = os.path.dirname(os.path.abspath(atlas_path))
    try:
        with open(atlas_path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        if isinstance(data, dict):
            for img_name in data.keys():
                if isinstance(img_name, str):
                    pages.add(os.path.normpath(os.path.join(atlas_dir, img_name)))
    except Exception as exc:
        logger.warning("Could not parse atlas metadata %s: %s", atlas_path, exc)
    return pages


class AssetManager:
    """Cached dual-mode Kivy texture manager (procedural + optional PNG/atlas)."""

    def __init__(self, assets_dir: Optional[str] = None) -> None:
        if assets_dir:
            self.assets_dir = os.path.abspath(assets_dir)
        else:
            self.assets_dir = os.path.join(
                os.path.dirname(os.path.abspath(__file__)), "assets"
            )
        self._textures: Dict[str, "Texture"] = {}
        self._atlases: List["Atlas"] = []
        self._loaded: bool = False
        self._mode_b_loaded: int = 0

    @property
    def is_loaded(self) -> bool:
        return self._loaded

    def load_all(self, force_reload: bool = False) -> Dict[str, "Texture"]:
        """Load Mode A procedural textures, then override with Mode B files if found."""
        if self._loaded and not force_reload:
            return self._textures

        if force_reload:
            self.clear_cache()

        # Mode A: Always generate procedural fallback textures first.
        canvases = _build_procedural_canvases()
        for key, canvas in canvases.items():
            self._textures[key] = canvas.to_texture()
        # Drop references to temporary bytearrays immediately.
        canvases.clear()

        # Mode B: Automatically load .atlas and standalone .png files if present.
        self._mode_b_loaded = self._load_external_assets()
        self._loaded = True

        logger.info(
            "Loaded %d textures (%d external override(s) from %s; ~%.1f KB VRAM est.)",
            len(self._textures),
            self._mode_b_loaded,
            self.assets_dir,
            self.estimate_vram_bytes() / 1024.0,
        )
        return self._textures

    def _load_external_assets(self) -> int:
        if not os.path.isdir(self.assets_dir):
            return 0
        if Atlas is None and CoreImage is None:
            return 0

        loaded_count = 0
        atlas_pages: Set[str] = set()

        # Pass 1: Load Kivy .atlas sprite sheets.
        atlas_files: List[str] = []
        png_files: List[str] = []
        for root, _, files in os.walk(self.assets_dir):
            for fname in sorted(files):
                full_path = os.path.join(root, fname)
                lower = fname.lower()
                if lower.endswith(".atlas"):
                    atlas_files.append(full_path)
                elif lower.endswith(".png"):
                    png_files.append(full_path)

        for atlas_path in atlas_files:
            atlas_pages.update(_collect_atlas_pages(atlas_path))
            if Atlas is None:
                continue
            try:
                atlas = Atlas(atlas_path)
                self._atlases.append(atlas)
                for key, region in atlas.textures.items():
                    _apply_nearest_filter(region)
                    self._textures[key] = region
                    loaded_count += 1
            except Exception as exc:
                logger.warning("Failed to load atlas %s: %s", atlas_path, exc)

        # Pass 2: Load standalone PNGs (skipping pages already owned by an atlas).
        if CoreImage is not None:
            for png_path in png_files:
                if os.path.normpath(png_path) in atlas_pages:
                    continue
                try:
                    # nocache=True avoids Kivy keeping a duplicate internal cache entry.
                    img = CoreImage(png_path, nocache=True)
                    tex = img.texture
                    if tex is None:
                        continue
                    _apply_nearest_filter(tex)

                    stem = os.path.splitext(os.path.basename(png_path))[0]
                    rel_stem = os.path.splitext(
                        os.path.relpath(png_path, self.assets_dir)
                    )[0].replace(os.sep, "/")

                    self._textures[stem] = tex
                    if rel_stem != stem:
                        self._textures[rel_stem] = tex
                    loaded_count += 1
                except Exception as exc:
                    logger.warning("Failed to load PNG %s: %s", png_path, exc)

        return loaded_count

    def get(self, key: str, fallback_key: str = "icon_pixel") -> "Texture":
        """Return a cached Texture by key (lazily booting the cache on first call)."""
        if not self._loaded:
            self.load_all()
        tex = self._textures.get(key)
        if tex is not None:
            return tex
        if fallback_key in self._textures:
            return self._textures[fallback_key]
        return next(iter(self._textures.values()))

    def has(self, key: str) -> bool:
        if not self._loaded:
            self.load_all()
        return key in self._textures

    def keys(self) -> List[str]:
        if not self._loaded:
            self.load_all()
        return sorted(self._textures.keys())

    def get_animation(self, prefix: str) -> List["Texture"]:
        """Return ordered animation frames matching ``<prefix>_0``, ``<prefix>_1``, ..."""
        if not self._loaded:
            self.load_all()
        frames: List["Texture"] = []
        idx = 0
        while True:
            key = f"{prefix}_{idx}"
            if key in self._textures:
                frames.append(self._textures[key])
                idx += 1
            else:
                break
        if not frames and prefix in self._textures:
            frames.append(self._textures[prefix])
        return frames

    def estimate_vram_bytes(self) -> int:
        """Estimate unique RGBA VRAM footprint across cached textures."""
        seen_ids: Set[int] = set()
        total = 0
        for tex in self._textures.values():
            parent = getattr(tex, "parent", None)
            base = parent if parent is not None else tex
            oid = id(base)
            if oid in seen_ids:
                continue
            seen_ids.add(oid)
            size = getattr(base, "size", None)
            if isinstance(size, (tuple, list)) and len(size) == 2:
                total += int(size[0]) * int(size[1]) * 4
        return total

    def clear_cache(self) -> None:
        """Release cached references so GC/GL can reclaim VRAM on pause/reset."""
        self._textures.clear()
        self._atlases.clear()
        self._loaded = False
        self._mode_b_loaded = 0


# Module-level default singleton and convenience helpers.
_default_assets = AssetManager()


def load_all(force_reload: bool = False) -> Dict[str, "Texture"]:
    return _default_assets.load_all(force_reload=force_reload)


def get(key: str, fallback_key: str = "icon_pixel") -> "Texture":
    return _default_assets.get(key, fallback_key=fallback_key)


def get_animation(prefix: str) -> List["Texture"]:
    return _default_assets.get_animation(prefix)


def clear_cache() -> None:
    _default_assets.clear_cache()


def estimate_vram_bytes() -> int:
    return _default_assets.estimate_vram_bytes()