"""Memorias - procedural pixel art, palette, fonts and VFX surfaces. ZERO external assets."""
import math
import random
from functools import lru_cache

import pygame

# ----------------------------------------------------------------------------- constants
SCREEN_W, SCREEN_H = 1280, 720
FPS = 60
TILE = 32
MAP_W, MAP_H = 120, 118
CHUNK_TILES = 10
CHUNK_PX = CHUNK_TILES * TILE

DIR_DOWN, DIR_LEFT, DIR_RIGHT, DIR_UP = 0, 1, 2, 3
DIR_VEC = {DIR_DOWN: (0, 1), DIR_LEFT: (-1, 0), DIR_RIGHT: (1, 0), DIR_UP: (0, -1)}
CLS_KNIGHT, CLS_MAGE, CLS_RANGER = 0, 1, 2
CLASS_NAMES = ("Knight", "Mage", "Ranger")
CLASS_IDS = ("knight", "mage", "ranger")

(T_DEEP, T_WATER, T_SHALLOW, T_GRASS, T_GRASS_D, T_FOREST, T_DIRT, T_ROAD, T_STONE,
 T_STONE_MOSS, T_STONE_CRACK, T_WOOD, T_SAND, T_CAVE, T_CRYSTAL, T_VOID) = range(16)
TILE_COUNT = 16
WATER_TILES = (T_DEEP, T_WATER, T_SHALLOW)
PATH_TILES = (T_DIRT, T_ROAD, T_WOOD)
STONE_TILES = (T_STONE, T_STONE_MOSS, T_STONE_CRACK)

# ----------------------------------------------------------------------------- palette
PAL = {
    "ink": (10, 12, 18), "void": (14, 15, 24), "slate_d": (22, 27, 38), "slate": (34, 42, 56),
    "slate_l": (52, 62, 80), "fog": (92, 104, 122),
    "stone_d": (66, 70, 80), "stone": (100, 104, 112), "stone_l": (142, 146, 152), "stone_hl": (186, 190, 188),
    "grass_d": (38, 74, 52), "grass": (58, 104, 62), "grass_l": (96, 140, 76),
    "moss_d": (46, 76, 48), "moss": (78, 112, 58), "leaf": (104, 150, 76), "leaf_l": (156, 196, 106),
    "emerald_d": (22, 62, 56), "emerald": (32, 98, 80), "emerald_l": (58, 146, 106), "teal": (64, 150, 140),
    "water_d": (14, 36, 56), "water": (24, 66, 88), "water_l": (52, 116, 136), "foam": (168, 216, 214),
    "sand": (158, 140, 102), "sand_d": (120, 104, 78),
    "dirt": (96, 76, 54), "dirt_d": (66, 50, 38), "road": (122, 112, 98), "road_l": (150, 140, 122),
    "wood_d": (60, 40, 30), "wood": (104, 70, 46), "wood_l": (148, 106, 68),
    "roof": (62, 78, 98), "roof_l": (92, 112, 136), "roof_d": (38, 48, 64),
    "amber": (250, 166, 68), "amber_l": (255, 216, 130), "amber_d": (190, 98, 42),
    "gold": (212, 174, 92), "gold_l": (246, 222, 152), "gold_d": (148, 112, 54),
    "blood": (142, 30, 40), "blood_d": (92, 20, 32), "crimson": (206, 56, 60), "rust": (156, 88, 52),
    "arcane": (92, 112, 228), "arcane_l": (152, 178, 255), "cyan": (112, 214, 250), "cyan_l": (196, 240, 255),
    "purple": (124, 74, 180), "purple_d": (66, 40, 104), "purple_l": (184, 140, 236),
    "crystal": (136, 110, 216), "crystal_l": (204, 188, 255), "crystal_d": (74, 58, 132),
    "skin": (226, 180, 140), "skin_d": (178, 128, 96), "skin_l": (246, 214, 176),
    "bone": (226, 220, 198), "bone_d": (164, 156, 132), "steel": (128, 140, 156), "steel_l": (190, 202, 214),
    "steel_d": (74, 84, 102), "white": (242, 240, 230), "black": (8, 10, 14), "orange": (232, 114, 44),
    "acid": (150, 210, 80),
}


def C(name):
    return PAL[name]


# ----------------------------------------------------------------------------- helpers
def _opt_alpha(s):
    """Convert a surface to display pixel format with alpha when a display exists."""
    if s is None:
        return s
    try:
        if pygame.display.get_surface() is not None:
            return s.convert_alpha()
    except Exception:
        pass
    return s


def _opt_opaque(s):
    """Convert an opaque surface to display pixel format when a display exists."""
    if s is None:
        return s
    try:
        if pygame.display.get_surface() is not None:
            return s.convert()
    except Exception:
        pass
    return s


def surface(w, h):
    return pygame.Surface((max(1, int(w)), max(1, int(h))), pygame.SRCALPHA)


def _seed(*key):
    h = 2166136261
    for ch in repr(key):
        h = ((h ^ ord(ch)) * 16777619) & 0xFFFFFFFF
    return h


def _rng(*key):
    return random.Random(_seed(*key))


def _mix(a, b, t):
    return (int(a[0] + (b[0] - a[0]) * t), int(a[1] + (b[1] - a[1]) * t), int(a[2] + (b[2] - a[2]) * t))


def _shade(c, f):
    return (max(0, min(255, int(c[0] * f))), max(0, min(255, int(c[1] * f))), max(0, min(255, int(c[2] * f))))


def _speckle(s, rng, colors, count, x0=0, y0=0, w=TILE, h=TILE, sizes=(1, 2)):
    for _ in range(count):
        c = colors[rng.randrange(len(colors))]
        sz = sizes[rng.randrange(len(sizes))]
        x = x0 + rng.randrange(0, max(1, w - sz + 1))
        y = y0 + rng.randrange(0, max(1, h - sz + 1))
        pygame.draw.rect(s, c, (x, y, sz, sz))


# ----------------------------------------------------------------------------- texture quality config
_TEX_LEVEL = "high"      # "low", "medium", "high"
_GROUND_DETAILS = True   # pebbles, wildflowers, moss tufts, hairline cracks


def get_texture_options():
    return _TEX_LEVEL, _GROUND_DETAILS


def clear_texture_caches():
    _tile_cached.cache_clear()
    edge_overlay.cache_clear()
    prop_surface.cache_clear()


def set_texture_options(level="high", ground_details=True):
    global _TEX_LEVEL, _GROUND_DETAILS
    lv = str(level).lower()
    if lv not in ("low", "medium", "high"):
        lv = "high"
    gd = bool(ground_details)
    changed = (lv != _TEX_LEVEL) or (gd != _GROUND_DETAILS)
    _TEX_LEVEL = lv
    _GROUND_DETAILS = gd
    if changed:
        clear_texture_caches()
    return changed


_FONTS = {}


def font(size, bold=False):
    key = (max(10, int(size)), bool(bold))
    f = _FONTS.get(key)
    if f is None:
        if not pygame.font.get_init():
            pygame.font.init()
        f = None
        for name in ("segoeui", "notosans", "dejavusans", "liberationsans", "trebuchetms", "arial"):
            try:
                f = pygame.font.SysFont(name, key[0], bold=bold)
                break
            except Exception:
                f = None
        if f is None:
            try:
                f = pygame.font.Font(None, key[0] + 4)
            except Exception:
                f = pygame.font.Font(None, 16)
        _FONTS[key] = f
    return f


@lru_cache(maxsize=2048)
def text_surf(text, size=18, color=(240, 240, 232), bold=False, shadow=True):
    text = str(text)
    f = font(size, bold)
    img = f.render(text, True, color)
    if not shadow:
        return _opt_alpha(img)
    key = f.render(text, True, (4, 6, 12))
    out = surface(img.get_width() + 3, img.get_height() + 3)
    out.blit(key, (0, 1))
    out.blit(key, (2, 1))
    out.blit(key, (1, 0))
    out.blit(key, (1, 2))
    out.blit(key, (2, 2))
    out.blit(img, (1, 1))
    return _opt_alpha(out)


# ----------------------------------------------------------------------------- VFX primitives
@lru_cache(maxsize=256)
def soft_glow(radius, color):
    r = max(2, int(radius))
    s = surface(r * 2, r * 2)
    steps = max(8, r // 2)
    for i in range(steps, 0, -1):
        t = i / steps
        a = int(150 * (1 - t) ** 2.0)
        if a <= 0:
            continue
        pygame.draw.circle(s, (color[0], color[1], color[2], a), (r, r), max(1, int(r * t)))
    return _opt_alpha(s)


@lru_cache(maxsize=128)
def shadow_surf(w, h):
    w, h = max(4, int(w)), max(4, int(h))
    s = surface(w, h)
    for i in range(5, 0, -1):
        t = i / 5
        a = int(40 + 70 * (1 - t))
        rect = pygame.Rect(int(w * (1 - t) / 2), int(h * (1 - t) / 2), max(1, int(w * t)), max(1, int(h * t)))
        pygame.draw.ellipse(s, (4, 8, 14, a), rect)
    return _opt_alpha(s)


@lru_cache(maxsize=96)
def vfx_arc(radius, color, width=6, span=140):
    r = max(6, int(radius))
    w = max(2, int(width))
    pad = w + 4
    size = (r + pad) * 2
    s = surface(size, size)
    c = r + pad
    rect = pygame.Rect(c - r, c - r, r * 2, r * 2)
    sp = math.radians(span)
    a0, a1 = -sp / 2, sp / 2
    pygame.draw.arc(s, (color[0], color[1], color[2], 80), rect.inflate(w * 2, w * 2), a0 - 0.12, a1 + 0.12, max(2, w))
    pygame.draw.arc(s, (color[0], color[1], color[2], 235), rect, a0, a1, w)
    inner = _mix(color, (255, 255, 255), 0.65)
    pygame.draw.arc(s, (inner[0], inner[1], inner[2], 245), rect.inflate(-(w // 2), -(w // 2)), a0 + 0.1, a1 - 0.1, max(1, w // 3))
    return _opt_alpha(s)


@lru_cache(maxsize=128)
def ring_surf(radius, color, width=4):
    r = max(3, int(radius))
    w = max(1, int(width))
    pad = w + 2
    s = surface((r + pad) * 2, (r + pad) * 2)
    c = r + pad
    pygame.draw.circle(s, (color[0], color[1], color[2], 70), (c, c), r, w + 4)
    pygame.draw.circle(s, (color[0], color[1], color[2], 235), (c, c), r, w)
    inner = _mix(color, (255, 255, 255), 0.5)
    pygame.draw.circle(s, (inner[0], inner[1], inner[2], 220), (c, c), max(1, r - w), max(1, w // 2))
    return _opt_alpha(s)


# ----------------------------------------------------------------------------- tile art
def _flagstones(s, rng, base, light, dark, mortar, variant, tex_lv="high", details=True):
    if tex_lv == "low":
        s.fill(_mix(base, mortar, 0.32))
        courses = ((1, 14, 15, 0), (16, 15, 15, -7)) if variant % 2 == 0 else ((1, 10, 14, 0), (12, 10, 14, -5), (23, 8, 15, -8))
        for y0, hh, bw, off in courses:
            x = off
            while x < TILE:
                xa, xb = max(0, x + 1), min(TILE, x + bw - 1)
                if xb - xa > 3:
                    col = _shade(base, 0.98 if ((x + y0) % 2 == 0) else 1.03)
                    pygame.draw.rect(s, col, (xa, y0, xb - xa, hh))
                x += bw
        return
    s.fill(mortar)
    courses = ((1, 14, 14, 0), (17, 14, 14, -8)) if variant % 2 == 0 else ((1, 9, 13, 0), (12, 9, 13, -5), (23, 8, 14, -9))
    for y0, hh, bw, off in courses:
        x = off
        while x < TILE:
            xa, xb = max(1, x + 1), min(TILE - 1, x + bw - 1)
            if xb - xa > 3:
                col = _shade(base, rng.uniform(0.90, 1.10) if tex_lv == "high" else rng.uniform(0.94, 1.06))
                pygame.draw.rect(s, col, (xa, y0, xb - xa, hh))
                hl_amt = 0.68 if tex_lv == "high" else 0.48
                dk_amt = 0.72 if tex_lv == "high" else 0.52
                pygame.draw.line(s, _mix(col, light, hl_amt), (xa, y0), (xb - 1, y0))
                pygame.draw.line(s, _mix(col, light, hl_amt * 0.65), (xa, y0), (xa, y0 + hh - 2))
                pygame.draw.line(s, _mix(col, dark, dk_amt), (xa, y0 + hh - 1), (xb - 1, y0 + hh - 1))
                pygame.draw.line(s, _mix(col, dark, dk_amt * 0.55), (xb - 1, y0 + 1), (xb - 1, y0 + hh - 1))
                if tex_lv == "medium":
                    _speckle(s, rng, (_mix(col, dark, 0.30), _mix(col, light, 0.28)), 3, xa, y0 + 2, xb - xa, max(1, hh - 3), (1,))
                else:
                    _speckle(s, rng, (_mix(col, dark, 0.36), _mix(col, light, 0.38)), 5, xa, y0 + 2, xb - xa, max(1, hh - 3), (1, 2))
                    if details and rng.random() < 0.42:
                        # Crisp moss tucked inside mortar seam
                        mx = rng.randrange(xa, max(xa + 1, xb - 2))
                        pygame.draw.rect(s, _mix(PAL["moss_d"], PAL["moss"], rng.random()), (mx, y0 - 1, rng.randrange(2, 5), 2))
            x += bw


def _tile(kind, variant, tex_lv="high", details=True):
    rng = _rng("tile", kind, variant, tex_lv, details)
    s = pygame.Surface((TILE, TILE))
    high = (tex_lv == "high")
    med = (tex_lv == "medium")
    low = (tex_lv == "low")
    if kind == T_DEEP:
        if low:
            s.fill(_mix(PAL["water_d"], PAL["water"], 0.08))
            pygame.draw.line(s, _mix(PAL["water_d"], PAL["water"], 0.22), (2, 10 + (variant % 3) * 4), (24, 10 + (variant % 3) * 4))
            return s
        s.fill(PAL["water_d"])
        n = 14 if med else 22
        for _ in range(n):
            x, y = rng.randrange(TILE), rng.randrange(TILE)
            col = _shade(PAL["water_d"], rng.uniform(0.80, 1.32))
            s.set_at((x, y), col)
            if rng.random() < 0.45:
                s.set_at(((x + 1) % TILE, y), col)
        if high:
            for _ in range(4):
                y = rng.randrange(3, TILE - 3)
                x = rng.randrange(0, TILE - 9)
                col = _mix(PAL["water_d"], PAL["water"], 0.42)
                pygame.draw.line(s, col, (x, y), (x + rng.randrange(6, 12), y))
    elif kind == T_WATER:
        if low:
            s.fill(_mix(PAL["water"], PAL["water_d"], 0.08))
            ry = 8 + (variant % 2) * 10
            pygame.draw.line(s, _mix(PAL["water"], PAL["water_l"], 0.35), (4, ry), (18, ry))
            pygame.draw.line(s, _mix(PAL["water"], PAL["water_l"], 0.28), (12, (ry + 12) % 28 + 2), (26, (ry + 12) % 28 + 2))
            return s
        s.fill(PAL["water"])
        _speckle(s, rng, (PAL["water_d"], _shade(PAL["water"], 1.12)), 14 if med else 24)
        rip_n = 4 if med else 7
        for _ in range(rip_n):
            y = rng.randrange(2, TILE - 2)
            x = rng.randrange(0, TILE - 4)
            ln = rng.randrange(4, 10)
            col = _mix(PAL["water"], PAL["water_l"], 0.58) if rng.random() < 0.6 else PAL["water_d"]
            for i in range(ln):
                s.set_at(((x + i) % TILE, y + int(round(math.sin(i * 0.9 + variant) * 0.9))), col)
        if high:
            for _ in range(3):
                x, y = rng.randrange(4, TILE - 7), rng.randrange(4, TILE - 4)
                pygame.draw.line(s, _mix(PAL["water_l"], PAL["foam"], 0.32), (x, y), (x + 4, y))
    elif kind == T_SHALLOW:
        if low:
            s.fill(_mix(PAL["water"], PAL["foam"], 0.22))
            pygame.draw.rect(s, _mix(PAL["water"], PAL["foam"], 0.32), (0, 0, TILE, 6))
            return s
        s.fill(_mix(PAL["water"], PAL["foam"], 0.24))
        _speckle(s, rng, (PAL["water"], PAL["sand_d"], _mix(PAL["water"], PAL["foam"], 0.40)), 22 if med else 34)
        for _ in range(4 if med else 6):
            y = rng.randrange(3, TILE - 3)
            x = rng.randrange(0, TILE - 6)
            col = _mix(PAL["water_l"], PAL["foam"], 0.62)
            for i in range(rng.randrange(3, 7)):
                s.set_at(((x + i) % TILE, y + int(round(math.sin(i * 1.1 + variant)))), col)
        if high and details:
            for _ in range(3):
                px, py = rng.randrange(3, TILE - 4), rng.randrange(3, TILE - 4)
                pygame.draw.rect(s, _mix(PAL["water"], PAL["sand_d"], 0.50), (px, py, 2, 2))
    elif kind == T_GRASS:
        if low:
            base = _mix(PAL["grass"], PAL["grass_l"], 0.08 if variant % 2 == 0 else 0.02)
            s.fill(base)
            # Soft smooth horizontal gradient band (no speckle, no wildflowers)
            pygame.draw.rect(s, _mix(base, PAL["grass_l"], 0.14), (0, 0, TILE, 10))
            return s
        s.fill(PAL["grass"])
        _speckle(s, rng, (PAL["grass_d"], PAL["grass_l"], PAL["moss"]), 18 if med else 30)
        blades = 12 if med else 22
        for _ in range(blades):
            x, y = rng.randrange(TILE), rng.randrange(TILE - 3)
            col = rng.choice((PAL["grass_d"], _shade(PAL["grass"], 1.24), PAL["grass_l"]))
            s.set_at((x, y), col)
            s.set_at((x, y + 1), col)
            if high and rng.random() < 0.6:
                s.set_at(((x + 1) % TILE, y + 1), _shade(col, 0.85))
        if details and variant % 2 == 0:
            for _ in range(2 if med else 4):
                sx, sy = rng.randrange(2, TILE - 3), rng.randrange(2, TILE - 3)
                s.set_at((sx, sy), PAL["dirt_d"])
            if high and rng.random() < 0.55:
                fx, fy = rng.randrange(4, TILE - 4), rng.randrange(4, TILE - 4)
                fcol = rng.choice(((228, 222, 174), (196, 216, 230), (224, 198, 152)))
                s.set_at((fx, fy), fcol)
                s.set_at((fx, fy + 1), PAL["moss_d"])
    elif kind == T_GRASS_D:
        if low:
            base = _mix(PAL["grass_d"], PAL["moss_d"], 0.12 if variant % 2 else 0.04)
            s.fill(base)
            pygame.draw.rect(s, _mix(base, PAL["grass"], 0.10), (0, 0, TILE, 9))
            return s
        s.fill(PAL["grass_d"])
        _speckle(s, rng, (PAL["moss_d"], _shade(PAL["grass_d"], 1.26), PAL["grass"]), 20 if med else 34)
        for _ in range(10 if med else 18):
            x, y = rng.randrange(TILE), rng.randrange(TILE - 3)
            col = rng.choice((PAL["moss"], PAL["grass"], PAL["emerald_d"]))
            s.set_at((x, y), col)
            s.set_at((x, y + 1), col)
        if high and details and rng.random() < 0.55:
            mx, my = rng.randrange(3, TILE - 6), rng.randrange(3, TILE - 5)
            pygame.draw.ellipse(s, PAL["moss_d"], (mx, my, rng.randrange(4, 7), rng.randrange(3, 5)))
            s.set_at((mx + 1, my + 1), PAL["emerald_l"])
    elif kind == T_FOREST:
        if low:
            base = (38, 62, 49) if variant % 2 == 0 else (35, 59, 47)
            s.fill(base)
            pygame.draw.rect(s, (43, 68, 53), (0, 0, TILE, 10))
            return s
        s.fill((34, 58, 46))
        _speckle(s, rng, ((26, 46, 38), (46, 72, 52), (54, 78, 56)), 20 if med else 34)
        if details:
            for _ in range(5 if med else 10):
                x, y = rng.randrange(TILE - 2), rng.randrange(TILE - 1)
                col = rng.choice((PAL["rust"], PAL["amber_d"], PAL["moss"], PAL["wood_d"]))
                pygame.draw.rect(s, col, (x, y, 2, 1))
        for _ in range(2 if med else 5):
            x, y = rng.randrange(TILE - 4), rng.randrange(TILE)
            pygame.draw.line(s, PAL["wood_d"], (x, y), (x + 3, y + rng.choice((-1, 0, 1))))
        if high and details and variant % 2 == 1:
            mx, my = rng.randrange(4, TILE - 6), rng.randrange(4, TILE - 6)
            pygame.draw.rect(s, PAL["emerald_l"], (mx, my, 2, 2))
            s.set_at((mx + 2, my + 1), PAL["moss"])
    elif kind == T_DIRT:
        if low:
            base = _mix(PAL["dirt"], PAL["sand_d"], 0.12 if variant % 2 else 0.04)
            s.fill(base)
            pygame.draw.rect(s, _mix(base, PAL["road"], 0.12), (0, 10, TILE, 10))
            return s
        s.fill(PAL["dirt"])
        _speckle(s, rng, (PAL["dirt_d"], PAL["sand_d"], _shade(PAL["dirt"], 1.18), PAL["road"]), 20 if med else 34)
        if details:
            for _ in range(2 if med else 6):
                x, y = rng.randrange(TILE - 4), rng.randrange(TILE - 2)
                pygame.draw.rect(s, PAL["sand_d"], (x, y, 3, 2))
                s.set_at((x, y), PAL["sand"])
        if high:
            ry = rng.randrange(6, TILE - 8)
            pygame.draw.line(s, _mix(PAL["dirt"], PAL["dirt_d"], 0.50), (0, ry), (TILE - 1, ry))
            pygame.draw.line(s, _mix(PAL["dirt"], PAL["sand"], 0.30), (0, max(0, ry - 1)), (TILE - 1, max(0, ry - 1)))
    elif kind == T_ROAD:
        if low:
            s.fill(_mix(PAL["road"], PAL["dirt_d"], 0.18))
            for r in range(2):
                pygame.draw.line(s, _mix(PAL["road"], PAL["dirt_d"], 0.40), (0, r * 16 + 15), (TILE - 1, r * 16 + 15))
            return s
        s.fill(PAL["dirt_d"])
        for r in range(4):
            for c in range(4):
                x = c * 8 + (4 if r % 2 else 0) - 2
                y = r * 8
                xa, xb = max(0, x), min(TILE, x + 9)
                if xb - xa < 3:
                    continue
                col = _shade(PAL["road"], rng.uniform(0.84, 1.12))
                pygame.draw.rect(s, col, (xa, y, xb - xa, 7), border_radius=2)
                pygame.draw.line(s, PAL["road_l"], (xa + 1, y), (max(xa + 1, xb - 2), y))
                pygame.draw.line(s, _shade(col, 0.66), (xa + 1, y + 6), (max(xa + 1, xb - 2), y + 6))
                if high and details and rng.random() < 0.32:
                    s.set_at((xa + 1, y + 6), PAL["moss_d"])
    elif kind == T_STONE:
        _flagstones(s, rng, PAL["stone"], PAL["stone_l"], PAL["stone_d"], PAL["slate_d"], variant, tex_lv, details)
    elif kind == T_STONE_MOSS:
        _flagstones(s, rng, _mix(PAL["stone"], PAL["moss_d"], 0.22), PAL["stone_l"], PAL["stone_d"], _mix(PAL["slate_d"], PAL["moss_d"], 0.4), variant, tex_lv, details)
        if not low:
            moss_n = 5 if med else 10
            for _ in range(moss_n):
                x, y = rng.randrange(TILE - 5), rng.randrange(TILE - 3)
                pygame.draw.rect(s, rng.choice((PAL["moss"], PAL["moss_d"], PAL["leaf"], PAL["emerald"])), (x, y, rng.randrange(2, 6), rng.randrange(1, 3)))
    elif kind == T_STONE_CRACK:
        _flagstones(s, rng, _shade(PAL["stone"], 0.88), PAL["stone_l"], PAL["stone_d"], PAL["slate_d"], variant, tex_lv, details)
        if not low:
            cr_n = 1 if med else 3
            for _ in range(cr_n):
                x, y = rng.randrange(4, 24), rng.randrange(4, 24)
                for _ in range(4):
                    nx, ny = x + rng.randrange(-5, 6), y + rng.randrange(1, 5)
                    pygame.draw.line(s, (24, 26, 36), (x, y), (nx, ny))
                    if high:
                        s.set_at((min(31, nx + 1), min(31, ny)), _mix(PAL["stone"], PAL["stone_l"], 0.55))
                    x, y = max(0, min(31, nx)), max(0, min(31, ny))
    elif kind == T_WOOD:
        if low:
            s.fill(PAL["wood"])
            for y0 in (10, 21):
                pygame.draw.line(s, _mix(PAL["wood"], PAL["wood_d"], 0.55), (0, y0), (TILE - 1, y0))
            return s
        s.fill(PAL["wood_d"])
        for y0, hh in ((1, 9), (12, 8), (22, 9)):
            col = _shade(PAL["wood"], rng.uniform(0.84, 1.10))
            pygame.draw.rect(s, col, (0, y0, TILE, hh))
            pygame.draw.line(s, _shade(PAL["wood_l"], 0.96), (0, y0), (TILE - 1, y0))
            pygame.draw.line(s, PAL["wood_d"], (0, y0 + hh - 1), (TILE - 1, y0 + hh - 1))
            gn = 3 if med else 5
            for _ in range(gn):
                gx, gy = rng.randrange(2, TILE - 12), y0 + rng.randrange(2, max(3, hh - 1))
                pygame.draw.line(s, _shade(PAL["wood_d"], 1.24), (gx, gy), (gx + rng.randrange(4, 10), gy))
            if high and details and rng.random() < 0.5:
                jx = rng.randrange(6, TILE - 6)
                pygame.draw.line(s, PAL["wood_d"], (jx, y0), (jx, y0 + hh - 1))
            if high:
                s.set_at((rng.randrange(2, 8), y0 + hh // 2), PAL["steel_l"])
                s.set_at((TILE - rng.randrange(3, 9), y0 + hh // 2), PAL["steel_l"])
    elif kind == T_SAND:
        if low:
            s.fill(_mix(PAL["sand"], PAL["sand_d"], 0.08))
            pygame.draw.line(s, _mix(PAL["sand"], PAL["sand_d"], 0.25), (2, 16), (28, 16))
            return s
        s.fill(PAL["sand"])
        _speckle(s, rng, (PAL["sand_d"], _shade(PAL["sand"], 1.12), PAL["road"]), 18 if med else 32)
        for _ in range(3 if med else 6):
            y, x = rng.randrange(2, TILE - 2), rng.randrange(0, TILE - 8)
            pygame.draw.line(s, PAL["sand_d"], (x, y), (x + rng.randrange(4, 8), y))
        if high and details and rng.random() < 0.45:
            px, py = rng.randrange(4, TILE - 4), rng.randrange(4, TILE - 4)
            s.set_at((px, py), PAL["road"])
            s.set_at((px + 1, py), PAL["sand_d"])
    elif kind == T_CAVE:
        if low:
            s.fill((46, 44, 60))
            return s
        s.fill((44, 42, 58))
        _speckle(s, rng, ((30, 28, 44), (58, 54, 74), (72, 66, 92), (36, 44, 62)), 24 if med else 40)
        for _ in range(2 if med else 4):
            x, y = rng.randrange(TILE - 2), rng.randrange(TILE - 2)
            pygame.draw.line(s, (26, 26, 38), (x, y), (x + rng.randrange(3, 7), y + rng.choice((-2, 2))))
        if high and details and variant % 2 == 1:
            sx, sy = rng.randrange(4, TILE - 4), rng.randrange(4, TILE - 4)
            s.set_at((sx, sy), PAL["teal"])
    elif kind == T_CRYSTAL:
        if low:
            s.fill((48, 42, 84))
            pygame.draw.polygon(s, PAL["crystal_d"], [(16, 8), (22, 16), (16, 24), (10, 16)])
            return s
        s.fill((46, 40, 82))
        _speckle(s, rng, ((36, 32, 68), (64, 54, 108), (52, 62, 112)), 20 if med else 34)
        for _ in range(3 if med else 5):
            x, y = rng.randrange(2, TILE - 10), rng.randrange(2, TILE - 10)
            w, h = rng.randrange(5, 10), rng.randrange(4, 9)
            pts = [(x + w // 2, y), (x + w, y + h // 2), (x + w // 2, y + h), (x, y + h // 2)]
            pygame.draw.polygon(s, rng.choice((PAL["crystal_d"], PAL["crystal"], PAL["purple_d"])), pts)
            pygame.draw.line(s, rng.choice((PAL["crystal_l"], PAL["cyan"])), pts[0], pts[3])
            if high:
                pygame.draw.line(s, (96, 180, 200), pts[0], pts[1])
    elif kind == T_VOID:
        if low:
            s.fill((16, 17, 28))
            return s
        s.fill((15, 16, 26))
        for _ in range(10 if med else 20):
            x, y = rng.randrange(TILE), rng.randrange(TILE)
            col = rng.choice(((22, 24, 38), (28, 30, 46), (19, 20, 32), (34, 34, 52)))
            sz = rng.randrange(2, 6)
            pygame.draw.rect(s, col, (x, y, sz, sz))
        for _ in range(2 if med else 5):
            x, y = rng.randrange(TILE), rng.randrange(TILE)
            pygame.draw.line(s, (42, 44, 64), (x, y), (x + rng.randrange(2, 6), y - rng.randrange(1, 4)))
    else:
        s.fill(PAL["ink"])
    return s


@lru_cache(maxsize=512)
def _tile_cached(kind, variant, tex_lv, details):
    return _opt_opaque(_tile(int(kind) % TILE_COUNT, int(variant) & 3, tex_lv, details))


def tile_surface(kind, variant):
    return _tile_cached(int(kind) % TILE_COUNT, int(variant) & 3, _TEX_LEVEL, _GROUND_DETAILS)


def _edge_px(side, d, k):
    if side == 0:
        return d, k
    if side == 1:
        return TILE - 1 - k, d
    if side == 2:
        return d, TILE - 1 - k
    return k, d


@lru_cache(maxsize=64)
def edge_overlay(group, mask):
    rng = _rng("edge", group, mask)
    s = surface(TILE, TILE)
    for side in range(4):
        if not (mask >> side) & 1:
            continue
        seed = rng.random() * 6.28
        for d in range(TILE):
            wave = 0.5 + 0.5 * math.sin(d * 0.45 + seed) + 0.35 * math.sin(d * 1.3 + seed * 2.1)
            wave = max(0.0, min(1.0, wave / 1.6))
            if group == "water":
                depth = 1 + int(2.8 * wave)
                for k in range(depth + 2):
                    x, y = _edge_px(side, d, k)
                    if k == 0:
                        s.set_at((x, y), (204, 240, 234, 240) if wave > 0.3 else (140, 200, 208, 210))
                    elif k <= depth:
                        s.set_at((x, y), (84, 152, 168, 165))
                    else:
                        s.set_at((x, y), (40, 96, 124, 90))
            elif group == "path":
                depth = 2 + int(3.6 * wave)
                seq = ((56, 100, 62, 240), (46, 86, 56, 225), (76, 82, 52, 190), (96, 80, 56, 130), (100, 82, 58, 70))
                for k in range(depth):
                    x, y = _edge_px(side, d, k)
                    s.set_at((x, y), seq[min(k, len(seq) - 1)])
            else:
                depth = 2 + int(3.4 * (0.5 + 0.5 * math.sin(d * 0.36 + seed * 1.7)))
                seq = ((34, 58, 44, 235), (62, 96, 56, 225), (88, 122, 62, 195), (58, 84, 54, 130))
                for k in range(depth):
                    x, y = _edge_px(side, d, k)
                    s.set_at((x, y), seq[min(k, len(seq) - 1)])
    return _opt_alpha(s)


# ----------------------------------------------------------------------------- decals
@lru_cache(maxsize=96)
def decal_surface(name, variant):
    variant = int(variant)
    rng = _rng("decal", name, variant)
    s = surface(TILE, TILE)
    cx, cy = 16 + rng.randrange(-4, 5), 18 + rng.randrange(-4, 5)
    if name == "tuft":
        for _ in range(5):
            bx, by = cx + rng.randrange(-6, 7), cy + rng.randrange(-2, 3)
            hgt, lean = rng.randrange(4, 8), rng.choice((-1, 0, 1))
            col = rng.choice((PAL["grass_l"], PAL["leaf"], PAL["moss"]))
            for i in range(hgt):
                s.set_at((bx + (lean * i) // 3, by - i), col)
    elif name in ("flower_white", "flower_gold", "flower_violet"):
        col = {"flower_white": PAL["white"], "flower_gold": PAL["gold_l"], "flower_violet": PAL["purple_l"]}[name]
        for _ in range(2 + variant % 2):
            fx, fy = cx + rng.randrange(-8, 9), cy + rng.randrange(-5, 4)
            pygame.draw.line(s, PAL["grass_d"], (fx, fy), (fx, fy + 4))
            for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                s.set_at((fx + dx, fy + dy), col)
            s.set_at((fx, fy), (255, 236, 160) if name == "flower_gold" else PAL["amber_l"])
    elif name == "pebble":
        for _ in range(3):
            px_, py_ = cx + rng.randrange(-7, 8), cy + rng.randrange(-5, 5)
            pygame.draw.ellipse(s, PAL["stone_d"], (px_ - 3, py_ - 2, 6, 4))
            pygame.draw.ellipse(s, PAL["stone"], (px_ - 2, py_ - 2, 4, 3))
            s.set_at((px_ - 1, py_ - 2), PAL["stone_l"])
    elif name == "leaves":
        for _ in range(6):
            lx, ly = cx + rng.randrange(-9, 10), cy + rng.randrange(-7, 8)
            pygame.draw.rect(s, rng.choice((PAL["amber_d"], PAL["rust"], PAL["gold_d"], PAL["moss"])), (lx, ly, 3, 2))
    elif name == "mushroom":
        glow = variant % 2 == 1
        for i in range(2 if variant >= 2 else 1):
            mx, my = cx + i * 6, cy + i * 2
            pygame.draw.rect(s, PAL["bone"], (mx - 1, my, 2, 4))
            pygame.draw.ellipse(s, PAL["cyan"] if glow else PAL["crimson"], (mx - 4, my - 3, 8, 5))
            s.set_at((mx - 2, my - 2), PAL["white"])
            s.set_at((mx + 2, my - 1), PAL["white"])
    elif name == "moss_patch":
        for _ in range(16):
            mx, my = cx + rng.randrange(-9, 10), cy + rng.randrange(-6, 7)
            col = rng.choice((PAL["moss"], PAL["moss_d"], PAL["leaf"]))
            pygame.draw.rect(s, (col[0], col[1], col[2], 175), (mx, my, rng.choice((2, 3, 4)), 2))
    elif name == "crack":
        x, y = cx - 8, cy - 6
        for _ in range(7):
            nx, ny = x + rng.randrange(1, 5), y + rng.randrange(0, 4)
            pygame.draw.line(s, (18, 20, 28), (x, y), (nx, ny))
            x, y = nx, ny
    elif name == "bones":
        pygame.draw.line(s, PAL["bone"], (cx - 6, cy + 2), (cx + 3, cy - 3), 2)
        for dx, dy in ((-7, 1), (-6, 4), (3, -5), (4, -2)):
            s.set_at((cx + dx, cy + dy), PAL["bone"])
        pygame.draw.circle(s, PAL["bone"], (cx + 6, cy + 3), 3)
        s.set_at((cx + 5, cy + 2), PAL["ink"])
        s.set_at((cx + 7, cy + 2), PAL["ink"])
    elif name == "crystal_dust":
        for _ in range(8):
            dx, dy = cx + rng.randrange(-10, 11), cy + rng.randrange(-9, 10)
            col = rng.choice((PAL["crystal_l"], PAL["cyan"], PAL["purple_l"]))
            s.set_at((dx, dy), col)
            if rng.random() < 0.35:
                for ox, oy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    s.set_at((dx + ox, dy + oy), (col[0], col[1], col[2], 150))
    elif name == "lily":
        pygame.draw.circle(s, PAL["emerald"], (cx, cy), 6)
        pygame.draw.circle(s, PAL["emerald_l"], (cx - 1, cy - 1), 5)
        pygame.draw.polygon(s, (0, 0, 0, 0), [(cx, cy), (cx + 8, cy - 3), (cx + 8, cy + 3)])
        if variant % 2 == 0:
            pygame.draw.circle(s, PAL["white"], (cx - 1, cy - 1), 2)
            s.set_at((cx - 1, cy - 1), PAL["amber_l"])
    elif name == "rune":
        col = (110, 190, 230, 150)
        c = 16
        pygame.draw.circle(s, col, (c, c), 9, 1)
        pygame.draw.line(s, col, (c - 4, c + 4), (c, c - 6), 1)
        pygame.draw.line(s, col, (c, c - 6), (c + 5, c + 3), 1)
        pygame.draw.line(s, col, (c - 3, c + 1), (c + 4, c + 1), 1)
    return s


# ----------------------------------------------------------------------------- projectile art
@lru_cache(maxsize=32)
def proj_surface(kind):
    big = kind in ("boss_orb", "boss_shock")
    size = 44 if big else 32
    s = surface(size, size)
    c = size // 2
    if kind in ("arrow", "pierce", "enemy_arrow"):
        heavy = kind == "pierce"
        if heavy:
            s.blit(soft_glow(12, PAL["cyan"]), (c - 12, c - 12))
        shaft = PAL["wood_l"] if kind != "enemy_arrow" else PAL["wood_d"]
        head = PAL["steel_l"] if kind != "enemy_arrow" else PAL["bone"]
        fletch = PAL["cyan"] if kind != "enemy_arrow" else PAL["crimson"]
        x0, x1 = (c - 13, c + 12) if not heavy else (c - 15, c + 15)
        pygame.draw.line(s, PAL["ink"], (x0, c), (x1, c), 5 if heavy else 4)
        pygame.draw.line(s, shaft, (x0, c), (x1 - 4, c), 3 if heavy else 2)
        pygame.draw.polygon(s, PAL["ink"], [(x1 + 3, c), (x1 - 4, c - 6), (x1 - 4, c + 6)])
        pygame.draw.polygon(s, head, [(x1 + 2, c), (x1 - 3, c - 4), (x1 - 3, c + 4)])
        for sgn in (-1, 1):
            pygame.draw.line(s, fletch, (x0 + 1, c), (x0 - 3, c + 4 * sgn), 2)
            if heavy:
                pygame.draw.line(s, PAL["amber_l"], (x0 + 5, c), (x0 + 1, c + 4 * sgn), 2)
    elif kind in ("arcane", "orb", "boss_orb", "meteor"):
        col, light, glowcol = {
            "arcane": (PAL["arcane"], PAL["cyan_l"], PAL["cyan"]),
            "orb": (PAL["purple"], PAL["purple_l"], PAL["purple"]),
            "boss_orb": (PAL["crimson"], (255, 200, 170), PAL["blood"]),
            "meteor": (PAL["orange"], PAL["amber_l"], PAL["amber"]),
        }[kind]
        r = 12 if big else (7 if kind != "meteor" else 6)
        s.blit(soft_glow(r + 6, glowcol), (c - r - 6, c - r - 6))
        for i in range(3):  # tail
            ty = c + (i - 1) * max(2, r // 2)
            pygame.draw.line(s, col, (c - r + 2, ty), (c - r - (10 if kind != "meteor" else 6), ty - (i - 1) * 3), max(1, r // 3))
        pygame.draw.circle(s, _shade(col, 0.55), (c, c), r)
        pygame.draw.circle(s, col, (c - 1, c - 1), max(2, r - 2))
        pygame.draw.circle(s, light, (c - r // 3, c - r // 3), max(2, r // 3))
        pygame.draw.circle(s, PAL["white"], (c - r // 2, c - r // 2), max(1, r // 5))
    elif kind == "shard":
        s.blit(soft_glow(12, PAL["cyan"]), (c - 12, c - 12))
        pts = [(c + 10, c), (c, c - 6), (c - 12, c), (c, c + 6)]
        pygame.draw.polygon(s, PAL["ink"], [(c + 12, c), (c, c - 8), (c - 14, c), (c, c + 8)])
        pygame.draw.polygon(s, PAL["cyan"], pts)
        pygame.draw.polygon(s, PAL["cyan_l"], [(c + 8, c), (c, c - 4), (c - 8, c)])
        pygame.draw.line(s, PAL["white"], (c + 6, c), (c - 6, c), 1)
    elif kind in ("shock", "boss_shock"):
        col = PAL["amber"] if kind == "shock" else PAL["crimson"]
        r = 15 if big else 10
        s.blit(soft_glow(r + 4, col), (c - r - 4, c - r - 4))
        rect = pygame.Rect(c - r, c - r, r * 2, r * 2)
        pygame.draw.arc(s, col, rect, -1.2, 1.2, 5 if big else 4)
        inner = pygame.Rect(c - r + 4, c - r + 4, r * 2 - 8, r * 2 - 8)
        pygame.draw.arc(s, _mix(col, PAL["white"], 0.7), inner, -1.0, 1.0, 2)
    return s


# ----------------------------------------------------------------------------- icons
INKC = (8, 10, 16)


def _flask(s, liquid, light, stopper=(150, 110, 70), sparkle=False):
    pygame.draw.rect(s, INKC, (12, 2, 8, 6), border_radius=1)
    pygame.draw.rect(s, stopper, (14, 4, 4, 2))
    pygame.draw.rect(s, INKC, (11, 7, 10, 8))
    pygame.draw.rect(s, PAL["fog"], (13, 8, 6, 6))
    pygame.draw.circle(s, INKC, (16, 20), 11)
    pygame.draw.circle(s, _shade(liquid, 0.45), (16, 20), 9)
    pygame.draw.circle(s, liquid, (16, 21), 8)
    pygame.draw.rect(s, liquid, (9, 18, 14, 9), border_bottom_left_radius=8, border_bottom_right_radius=8)
    pygame.draw.circle(s, light, (13, 17), 2)
    pygame.draw.line(s, light, (11, 21), (13, 23))
    s.set_at((12, 15), PAL["white"])
    if sparkle:
        _star(s, PAL["gold_l"], 7, 7, 3, 1.2, 4, 0)


def _star(s, col, cx, cy, r1, r2, n=5, rot=-math.pi / 2, ink=False):
    def pts(a, b):
        out = []
        for i in range(n * 2):
            r = a if i % 2 == 0 else b
            ang = rot + i * math.pi / n
            out.append((cx + math.cos(ang) * r, cy + math.sin(ang) * r))
        return out
    if ink:
        pygame.draw.polygon(s, INKC, pts(r1 + 2, r2 + 2))
    pygame.draw.polygon(s, col, pts(r1, r2))


def _orb(s, col, light, cx=16, cy=16, r=9):
    pygame.draw.circle(s, INKC, (cx, cy), r + 2)
    pygame.draw.circle(s, _shade(col, 0.55), (cx, cy), r)
    pygame.draw.circle(s, col, (cx - 1, cy - 1), r - 2)
    pygame.draw.circle(s, light, (cx - r // 3, cy - r // 3), max(2, r // 3))
    pygame.draw.circle(s, PAL["white"], (cx - r // 2, cy - r // 2), 1)


def _bolt(s, col, light):
    outer = [(18, 1), (6, 18), (14, 18), (11, 31), (26, 12), (17, 12), (22, 1)]
    inner = [(18, 5), (10, 16), (16, 16), (14, 26), (22, 15), (16, 15), (20, 5)]
    pygame.draw.polygon(s, INKC, outer)
    pygame.draw.polygon(s, col, inner)
    pygame.draw.polygon(s, light, [(18, 5), (10, 16), (16, 16), (15, 13)])


def _sword(s, blade=None, light=None, glow=None, big=False):
    blade = blade or PAL["steel"]
    light = light or PAL["steel_l"]
    if glow:
        s.blit(soft_glow(15, glow), (1, 1))
    pts = [(20, 2), (29, 2), (29, 11), (12, 28), (5, 21)] if big else [(21, 4), (28, 4), (28, 11), (13, 25), (8, 20)]
    off = 1 if big else 0
    pygame.draw.polygon(s, INKC, [(x + (1 if x > 16 else -1), y + (1 if y > 15 else -1)) for x, y in pts])
    pygame.draw.polygon(s, blade, pts)
    pygame.draw.line(s, light, (26 + off, 5 + off), (10, 21 + off), 2)
    pygame.draw.line(s, INKC, (4, 17 + off * 2), (15, 28), 6)
    pygame.draw.line(s, PAL["gold"], (5, 18 + off * 2), (14, 27), 3)
    pygame.draw.line(s, INKC, (8, 23), (2 + off, 29), 5)
    pygame.draw.line(s, PAL["wood"], (8, 23), (3 + off, 28), 2)
    pygame.draw.circle(s, PAL["gold_l"], (3 + off, 28), 2)


def _shield(s, col=None, trim=None, emblem=None, glow=None):
    col = col or PAL["steel"]
    trim = trim or PAL["gold"]
    if glow:
        s.blit(soft_glow(15, glow), (1, 1))
    pts = [(16, 4), (27, 8), (26, 18), (21, 25), (16, 29), (11, 25), (6, 18), (5, 8)]
    pygame.draw.polygon(s, INKC, [(16, 1), (30, 6), (29, 20), (22, 28), (16, 32), (10, 28), (3, 20), (2, 6)])
    pygame.draw.polygon(s, trim, pts)
    inner = [(16, 7), (24, 10), (23, 17), (19, 23), (16, 25), (13, 23), (9, 17), (8, 10)]
    pygame.draw.polygon(s, col, inner)
    pygame.draw.polygon(s, _shade(col, 0.68), [(16, 14), (23, 14), (19, 23), (16, 25)])
    if emblem == "star":
        _star(s, PAL["gold_l"], 16, 15, 6, 2.5, 4, 0)
    elif emblem == "leaf":
        pygame.draw.ellipse(s, PAL["leaf_l"], (11, 10, 11, 9))
        pygame.draw.line(s, PAL["emerald_d"], (12, 18), (20, 11), 1)
    elif emblem == "flame":
        _flame(s, 16, 21, 6)
    else:
        pygame.draw.circle(s, trim, (16, 15), 3)


def _flame(s, cx, by, size):
    h = size
    for col, k in ((PAL["crimson"], 1.0), (PAL["orange"], 0.74), (PAL["amber_l"], 0.46)):
        w = h * 0.55 * k
        pts = [(cx, by - h * 1.5 * k), (cx + w, by - h * 0.55 * k), (cx + w * 0.55, by), (cx - w * 0.55, by), (cx - w, by - h * 0.55 * k)]
        pygame.draw.polygon(s, col, pts)


def _arrow_ico(s, x0, y0, x1, y1, shaft=None, head=None, glow=None, ink=True):
    shaft = shaft or PAL["wood_l"]
    head = head or PAL["steel_l"]
    if glow:
        s.blit(soft_glow(11, glow), (int((x0 + x1) / 2) - 11, int((y0 + y1) / 2) - 11))
    dx, dy = x1 - x0, y1 - y0
    ln = math.hypot(dx, dy) or 1.0
    ux, uy = dx / ln, dy / ln
    nx, ny = -uy, ux
    if ink:
        pygame.draw.line(s, INKC, (x0, y0), (x1, y1), 5)
    pygame.draw.line(s, shaft, (x0, y0), (x1 - ux * 5, y1 - uy * 5), 2)
    tip = [(x1 + ux * 4, y1 + uy * 4), (x1 - ux * 4 + nx * 5, y1 - uy * 4 + ny * 5), (x1 - ux * 4 - nx * 5, y1 - uy * 4 - ny * 5)]
    if ink:
        pygame.draw.polygon(s, INKC, [(p[0] + (1.5 if p[0] >= x1 else -1.5), p[1] + (1.5 if p[1] >= y1 else -1.5)) for p in tip])
    pygame.draw.polygon(s, head, tip)
    for sgn in (-1, 1):
        fx, fy = x0 + ux * 4, y0 + uy * 4
        pygame.draw.line(s, PAL["cyan"], (fx, fy), (fx - ux * 4 + nx * 4 * sgn, fy - uy * 4 + ny * 4 * sgn), 2)


def _icon_art(name):
    s = surface(32, 32)
    if name == "hp" or name == "perk_vitality":
        pts = [(16, 27), (5, 16), (5, 10), (9, 6), (14, 6), (16, 9), (18, 6), (23, 6), (27, 10), (27, 16)]
        pygame.draw.polygon(s, INKC, [(16, 30), (3, 18), (3, 9), (8, 4), (14, 4), (16, 7), (18, 4), (24, 4), (29, 9), (29, 18)])
        pygame.draw.polygon(s, PAL["crimson"], pts)
        pygame.draw.polygon(s, PAL["blood"], [(16, 25), (8, 17), (8, 12), (11, 9), (16, 13)])
        pygame.draw.polygon(s, (255, 150, 140), [(9, 9), (12, 7), (13, 9), (10, 12)])
        if name == "perk_vitality":
            pygame.draw.rect(s, PAL["gold_l"], (14, 13, 4, 10))
            pygame.draw.rect(s, PAL["gold_l"], (11, 16, 10, 4))
    elif name == "mp" or name == "perk_mana":
        _orb(s, PAL["arcane"], PAL["cyan_l"], 16, 17, 10)
        if name == "perk_mana":
            pygame.draw.rect(s, PAL["cyan_l"], (14, 22, 4, 7))
            pygame.draw.rect(s, PAL["cyan_l"], (12, 24, 8, 3))
    elif name in ("stamina", "dash", "perk_dash", "perk_vigor"):
        _bolt(s, PAL["amber"], PAL["amber_l"])
        if name == "dash":
            for dy in (7, 16, 25):
                pygame.draw.line(s, PAL["cyan"], (2, dy), (9, dy), 2)
        if name == "perk_dash":
            pygame.draw.arc(s, PAL["cyan"], (10, 4, 20, 24), -1.2, 1.2, 2)
        if name == "perk_vigor":
            pygame.draw.rect(s, PAL["acid"], (22, 4, 3, 9))
            pygame.draw.rect(s, PAL["acid"], (19, 7, 9, 3))
    elif name == "xp":
        _star(s, PAL["gold"], 16, 16, 12, 5, 5, ink=True)
        _star(s, PAL["gold_l"], 15, 15, 6, 2.5, 5)
    elif name == "star":
        _star(s, PAL["gold"], 16, 16, 12, 5.5, 5, ink=True)
        _star(s, PAL["gold_l"], 15, 15, 6, 2.5, 5)
    elif name == "gold":
        pygame.draw.circle(s, INKC, (16, 17), 13)
        pygame.draw.circle(s, PAL["gold_d"], (16, 17), 11)
        pygame.draw.circle(s, PAL["gold"], (16, 16), 10)
        pygame.draw.circle(s, PAL["gold_l"], (13, 13), 4)
        pygame.draw.circle(s, PAL["gold_d"], (16, 16), 4, 2)
        _star(s, PAL["gold_d"], 16, 16, 3, 1.4, 4, 0)
    elif name == "potion_hp":
        _flask(s, PAL["crimson"], (255, 150, 140))
    elif name == "potion_mp":
        _flask(s, PAL["arcane"], PAL["cyan_l"])
    elif name == "potion_stamina":
        _flask(s, PAL["acid"], PAL["amber_l"], stopper=PAL["gold_d"])
    elif name == "elixir":
        _flask(s, PAL["purple"], PAL["crystal_l"], stopper=PAL["gold_l"], sparkle=True)
    elif name == "mat_iron":
        pygame.draw.polygon(s, INKC, [(4, 12), (15, 5), (27, 10), (25, 23), (13, 28), (6, 22)])
        pygame.draw.polygon(s, PAL["steel_d"], [(5, 12), (15, 6), (26, 11), (24, 22), (13, 26), (7, 22)])
        pygame.draw.polygon(s, PAL["steel"], [(7, 12), (15, 8), (24, 12), (22, 20), (13, 23)])
        pygame.draw.line(s, PAL["steel_l"], (9, 12), (16, 9), 2)
        for bx, by in ((10, 17), (18, 18), (14, 13)):
            pygame.draw.circle(s, PAL["slate_d"], (bx, by), 2)
            s.set_at((bx - 1, by - 1), PAL["steel_l"])
    elif name == "mat_ember":
        s.blit(soft_glow(13, PAL["orange"]), (3, 4))
        _flame(s, 16, 27, 12)
        pygame.draw.circle(s, INKC, (16, 27), 4)
        pygame.draw.circle(s, PAL["amber"], (16, 27), 2)
    elif name == "mat_crystal":
        _gem(s, 16, 17, 11, PAL["crystal"], PAL["crystal_l"])
        s.blit(soft_glow(11, PAL["purple"]), (5, 5))
    elif name in ("relic_ash", "relic_thorn", "relic_tide"):
        ring = PAL["gold"]
        pygame.draw.circle(s, INKC, (16, 16), 14, 5)
        pygame.draw.circle(s, ring, (16, 16), 13, 3)
        pygame.draw.circle(s, PAL["gold_l"], (16, 16), 13, 1)
        if name == "relic_ash":
            s.blit(soft_glow(10, PAL["amber"]), (6, 6))
            _flame(s, 16, 23, 8)
        elif name == "relic_thorn":
            pygame.draw.ellipse(s, PAL["emerald"], (9, 9, 15, 13), 0)
            pygame.draw.ellipse(s, PAL["leaf_l"], (11, 10, 9, 8))
            pygame.draw.line(s, PAL["emerald_d"], (10, 21), (22, 11), 2)
            pygame.draw.line(s, PAL["gold_l"], (14, 17), (11, 16), 2)
            pygame.draw.line(s, PAL["gold_l"], (17, 14), (20, 15), 2)
        else:
            s.blit(soft_glow(10, PAL["cyan"]), (6, 6))
            pygame.draw.circle(s, PAL["cyan"], (16, 17), 6)
            pygame.draw.circle(s, PAL["cyan_l"], (14, 15), 3)
            pygame.draw.arc(s, PAL["white"], (9, 10, 14, 14), 0.4, 2.6, 2)
    elif name == "sigil_empty":
        pygame.draw.circle(s, INKC, (16, 16), 13, 5)
        pygame.draw.circle(s, PAL["fog"], (16, 16), 12, 3)
        pygame.draw.circle(s, PAL["slate_l"], (16, 16), 4, 2)
    elif name == "skill_cleave":
        s.blit(soft_glow(15, PAL["amber"]), (1, 1))
        pygame.draw.arc(s, PAL["amber"], (3, 3, 26, 26), 0.3, 3.2, 3)
        pygame.draw.arc(s, PAL["steel_l"], (7, 7, 18, 18), -1.6, 1.5, 4)
        pygame.draw.polygon(s, PAL["white"], [(25, 8), (29, 6), (27, 12)])
        pygame.draw.circle(s, PAL["gold"], (16, 16), 3)
    elif name == "skill_aegis":
        _shield(s, PAL["steel"], PAL["gold"], "star", glow=PAL["gold"])
        _star(s, PAL["white"], 23, 8, 4, 1.5, 4, 0)
    elif name == "skill_nova":
        s.blit(soft_glow(16, PAL["cyan"]), (0, 0))
        _star(s, PAL["arcane"], 16, 16, 13, 5, 8, ink=True)
        _star(s, PAL["cyan_l"], 16, 16, 8, 3, 8, 0)
        pygame.draw.circle(s, PAL["white"], (16, 16), 3)
    elif name == "skill_meteor":
        s.blit(soft_glow(14, PAL["orange"]), (2, 0))
        for i in range(4):
            pygame.draw.line(s, PAL["amber_d"], (10 - i * 0, 20 + i * 2), (4 + i, 27 + i), 3)
            pygame.draw.line(s, PAL["amber_l"], (11, 20 + i * 2), (6 + i, 26 + i), 1)
        pygame.draw.circle(s, INKC, (21, 11), 9)
        pygame.draw.circle(s, PAL["crimson"], (21, 11), 8)
        pygame.draw.circle(s, PAL["orange"], (20, 10), 6)
        pygame.draw.circle(s, PAL["amber_l"], (18, 8), 3)
        _star(s, PAL["gold_l"], 8, 8, 4, 1.5, 4, 0)
    elif name == "skill_volley":
        for tx, ty in ((25, 6), (28, 15), (20, 3)):
            _arrow_ico(s, 6, 26, tx, ty, shaft=PAL["wood_l"], head=PAL["steel_l"], glow=PAL["cyan"], ink=False)
    elif name == "skill_pierce":
        _arrow_ico(s, 4, 28, 29, 4, shaft=PAL["amber_l"], head=PAL["white"], glow=PAL["cyan"])
        pygame.draw.line(s, PAL["amber_l"], (3, 20), (10, 27), 2)
    elif name == "atk_sword":
        _sword(s)
    elif name == "heavy":
        _sword(s, PAL["steel_l"], PAL["white"], glow=PAL["amber"], big=True)
    elif name == "atk_staff":
        s.blit(soft_glow(13, PAL["cyan"]), (8, 1))
        pygame.draw.line(s, INKC, (4, 30), (21, 8), 5)
        pygame.draw.line(s, PAL["wood"], (5, 29), (21, 8), 3)
        pygame.draw.circle(s, PAL["gold"], (22, 6), 6)
        pygame.draw.circle(s, PAL["arcane"], (22, 6), 4)
        pygame.draw.circle(s, PAL["cyan_l"], (21, 5), 2)
    elif name == "atk_bow":
        pygame.draw.arc(s, INKC, (2, 3, 22, 26), -1.15, 1.15, 5)
        pygame.draw.arc(s, PAL["wood_l"], (2, 3, 22, 26), -1.15, 1.15, 3)
        pygame.draw.line(s, (225, 225, 220), (14, 5), (14, 27), 1)
        _arrow_ico(s, 3, 16, 29, 16, glow=PAL["cyan"], ink=False)
    elif name == "parry":
        _shield(s, PAL["steel"], PAL["gold"], "star")
        _star(s, PAL["white"], 25, 5, 5, 2, 4, 0)
    elif name == "quest":
        pygame.draw.rect(s, INKC, (5, 5, 22, 24), border_radius=3)
        pygame.draw.rect(s, (218, 204, 168), (7, 7, 18, 20))
        pygame.draw.rect(s, PAL["wood"], (5, 4, 22, 4), border_radius=2)
        pygame.draw.rect(s, PAL["wood_d"], (5, 26, 22, 4), border_radius=2)
        for yy in (12, 16, 20):
            pygame.draw.line(s, (120, 104, 80), (10, yy), (22, yy))
        pygame.draw.circle(s, PAL["crimson"], (21, 23), 4)
        pygame.draw.circle(s, PAL["blood"], (21, 23), 2)
    elif name in ("skull", "boss"):
        col = PAL["bone"] if name == "skull" else (236, 226, 214)
        if name == "boss":
            s.blit(soft_glow(16, PAL["crimson"]), (0, 0))
            pygame.draw.polygon(s, INKC, [(3, 12), (7, 2), (11, 9)])
            pygame.draw.polygon(s, INKC, [(29, 12), (25, 2), (21, 9)])
            pygame.draw.polygon(s, PAL["crimson"], [(5, 11), (7, 4), (10, 9)])
            pygame.draw.polygon(s, PAL["crimson"], [(27, 11), (25, 4), (22, 9)])
        pygame.draw.ellipse(s, INKC, (4, 4, 24, 22))
        pygame.draw.ellipse(s, col, (6, 6, 20, 18))
        pygame.draw.rect(s, INKC, (9, 20, 14, 10), border_radius=2)
        pygame.draw.rect(s, col, (10, 20, 12, 8))
        for jx in (12, 19):
            pygame.draw.line(s, INKC, (jx, 22), (jx, 27), 2)
        eye = PAL["crimson"] if name == "boss" else INKC
        pygame.draw.ellipse(s, INKC, (9, 11, 6, 6))
        pygame.draw.ellipse(s, INKC, (17, 11, 6, 6))
        pygame.draw.circle(s, eye, (12, 14), 2)
        pygame.draw.circle(s, eye, (20, 14), 2)
        pygame.draw.polygon(s, INKC, [(16, 16), (14, 19), (18, 19)])
    elif name == "chest":
        pygame.draw.rect(s, INKC, (3, 12, 26, 17), border_radius=2)
        pygame.draw.arc(s, INKC, (3, 3, 26, 20), 0, math.pi, 6)
        pygame.draw.rect(s, PAL["wood"], (5, 14, 22, 13))
        pygame.draw.rect(s, PAL["wood_d"], (5, 17, 22, 2))
        pygame.draw.rect(s, PAL["gold"], (14, 14, 4, 8))
        pygame.draw.rect(s, PAL["gold_l"], (15, 17, 2, 3))
        pygame.draw.rect(s, PAL["steel_d"], (7, 14, 2, 13))
        pygame.draw.rect(s, PAL["steel_d"], (23, 14, 2, 13))
    elif name == "save":
        pygame.draw.circle(s, INKC, (16, 16), 13)
        pygame.draw.circle(s, PAL["amber_d"], (16, 16), 11)
        pygame.draw.circle(s, PAL["amber"], (16, 16), 9)
        _flame(s, 16, 24, 9)
    elif name == "waystone":
        pts = [(11, 29), (8, 12), (16, 3), (24, 12), (21, 29)]
        pygame.draw.polygon(s, INKC, [(10, 31), (6, 12), (16, 1), (26, 12), (22, 31)])
        pygame.draw.polygon(s, PAL["stone"], pts)
        pygame.draw.polygon(s, PAL["stone_l"], [(11, 29), (8, 12), (16, 3), (15, 29)])
        s.blit(soft_glow(9, PAL["cyan"]), (7, 8))
        pygame.draw.circle(s, PAL["cyan"], (16, 13), 3, 1)
        pygame.draw.line(s, PAL["cyan_l"], (16, 16), (16, 25), 2)
        pygame.draw.line(s, PAL["cyan_l"], (13, 20), (19, 20), 2)
    elif name == "dot":
        pygame.draw.circle(s, INKC, (16, 16), 8)
        pygame.draw.circle(s, PAL["white"], (16, 16), 5)
    elif name == "lock":
        pygame.draw.arc(s, INKC, (8, 3, 16, 20), 0, math.pi, 5)
        pygame.draw.arc(s, PAL["steel"], (8, 4, 16, 20), 0.15, math.pi - 0.15, 2)
        pygame.draw.rect(s, INKC, (5, 13, 22, 16), border_radius=3)
        pygame.draw.rect(s, PAL["gold"], (7, 15, 18, 12), border_radius=2)
        pygame.draw.rect(s, PAL["gold_l"], (8, 16, 16, 3))
        pygame.draw.circle(s, INKC, (16, 21), 2)
        pygame.draw.rect(s, INKC, (15, 21, 2, 4))
    elif name == "key":
        pygame.draw.circle(s, INKC, (10, 11), 8, 5)
        pygame.draw.circle(s, PAL["gold"], (10, 11), 6, 3)
        pygame.draw.line(s, INKC, (14, 15), (27, 28), 5)
        pygame.draw.line(s, PAL["gold"], (14, 15), (27, 28), 2)
        pygame.draw.line(s, INKC, (20, 21), (24, 17), 4)
        pygame.draw.line(s, PAL["gold"], (20, 21), (23, 18), 2)
        pygame.draw.line(s, INKC, (23, 24), (26, 21), 4)
        pygame.draw.line(s, PAL["gold"], (23, 24), (26, 21), 2)
    elif name == "flame":
        s.blit(soft_glow(14, PAL["amber"]), (2, 2))
        _flame(s, 16, 27, 12)
        pygame.draw.circle(s, PAL["amber_l"], (16, 22), 2)
    elif name == "perk_might":
        _sword(s, PAL["steel_l"], PAL["white"], glow=PAL["crimson"])
        pygame.draw.polygon(s, PAL["crimson"], [(5, 13), (10, 6), (15, 13), (12, 13), (12, 19), (8, 19), (8, 13)])
    elif name == "perk_crit":
        pygame.draw.circle(s, INKC, (16, 16), 12, 5)
        pygame.draw.circle(s, PAL["crimson"], (16, 16), 11, 3)
        pygame.draw.line(s, PAL["crimson"], (16, 3), (16, 10), 3)
        pygame.draw.line(s, PAL["crimson"], (16, 22), (16, 29), 3)
        pygame.draw.line(s, PAL["crimson"], (3, 16), (10, 16), 3)
        pygame.draw.line(s, PAL["crimson"], (22, 16), (29, 16), 3)
        pygame.draw.circle(s, PAL["amber_l"], (16, 16), 3)
    elif name == "perk_regen":
        pygame.draw.circle(s, INKC, (16, 16), 13, 5)
        pygame.draw.circle(s, PAL["leaf"], (16, 16), 12, 3)
        pygame.draw.rect(s, PAL["leaf_l"], (13, 8, 6, 16), border_radius=2)
        pygame.draw.rect(s, PAL["leaf_l"], (8, 13, 16, 6), border_radius=2)
        pygame.draw.circle(s, (225, 255, 220), (14, 13), 2)
    elif name == "perk_vamp":
        pts = [(16, 3), (26, 17), (22, 26), (16, 29), (10, 26), (6, 17)]
        pygame.draw.polygon(s, INKC, [(16, 1), (28, 16), (24, 27), (16, 31), (8, 27), (4, 16)])
        pygame.draw.polygon(s, PAL["blood"], pts)
        pygame.draw.polygon(s, PAL["crimson"], [(16, 7), (22, 17), (20, 24), (16, 26), (12, 24), (10, 17)])
        pygame.draw.polygon(s, PAL["white"], [(15, 18), (18, 18), (17, 25), (16, 25)])
        pygame.draw.circle(s, (255, 170, 170), (11, 16), 2)
    elif name == "perk_swift":
        pygame.draw.polygon(s, PAL["cyan"], [(4, 12), (16, 4), (28, 8), (20, 13), (27, 17), (12, 20), (16, 14)])
        pygame.draw.polygon(s, PAL["white"], [(6, 13), (17, 7), (23, 9), (15, 13)])
        for dy in (22, 26):
            pygame.draw.line(s, PAL["cyan_l"], (6, dy), (24, dy), 2)
    elif name == "perk_heavy":
        _sword(s, PAL["steel_l"], PAL["white"], glow=PAL["amber"], big=True)
        pygame.draw.line(s, PAL["amber_l"], (22, 8), (22, 2), 2)
    elif name == "perk_guard":
        _shield(s, PAL["steel"], PAL["gold"], "star", glow=PAL["gold"])
        pygame.draw.rect(s, PAL["gold_l"], (22, 20, 3, 9))
        pygame.draw.rect(s, PAL["gold_l"], (19, 23, 9, 3))
    elif name == "perk_scholar":
        pygame.draw.polygon(s, INKC, [(2, 9), (15, 12), (15, 28), (2, 25)])
        pygame.draw.polygon(s, INKC, [(30, 9), (17, 12), (17, 28), (30, 25)])
        pygame.draw.polygon(s, PAL["arcane"], [(4, 11), (15, 13), (15, 25), (4, 23)])
        pygame.draw.polygon(s, PAL["purple"], [(28, 11), (17, 13), (17, 25), (28, 23)])
        pygame.draw.line(s, PAL["cyan_l"], (6, 15), (13, 17), 1)
        pygame.draw.line(s, PAL["crystal_l"], (19, 17), (26, 15), 1)
        _star(s, PAL["gold_l"], 16, 8, 5, 2, 4, 0)
    else:
        _orb(s, PAL["fog"], PAL["white"], 16, 17, 8)
    return s


def _gem(s, cx, cy, r, col, light):
    pts = [(cx, cy - r), (cx + r * 0.72, cy - r * 0.2), (cx + r * 0.45, cy + r * 0.8), (cx, cy + r), (cx - r * 0.45, cy + r * 0.8), (cx - r * 0.72, cy - r * 0.2)]
    pygame.draw.polygon(s, INKC, [(cx + (x - cx) * 1.18, cy + (y - cy) * 1.18) for x, y in pts])
    pygame.draw.polygon(s, col, pts)
    pygame.draw.polygon(s, _shade(col, 0.62), [pts[0], pts[1], pts[2], (cx, cy), pts[5]])
    pygame.draw.polygon(s, light, [pts[0], (cx, cy - r * 0.1), pts[5]])
    pygame.draw.line(s, light, (cx, cy - r), (cx, cy), 1)


@lru_cache(maxsize=256)
def icon(name, size=32):
    art = _icon_art(str(name))
    size = int(size)
    if size != 32:
        art = pygame.transform.smoothscale(art, (max(4, size), max(4, size)))
    return _opt_alpha(art)


# ----------------------------------------------------------------------------- characters
BODY_DOWN = (
    "................", "................", "......oooo......", ".....ohhhho.....",
    "....ohhHHhho....", "....ohhhhhho....", "....ohssssho....", "....osssssso....",
    "....osesseso....", "....osssssso....", ".....osSSso.....", "......oooo......",
    "....otTTTTto....", "...otTtttttTo...", "...osttttttso...", "....otttttto....",
    "....ougggguo....", ".....oppppo.....", ".....oppppo.....", "....opp..ppo....",
    "...obbo..obbo...", "...oooo..oooo...",
)
BODY_UP = (
    "................", "................", "......oooo......", ".....ohhhho.....",
    "....ohhHHhho....", "....ohhhhhho....", "....ohhhhhho....", "....ohhhhhho....",
    "....ohhhhhho....", "....ohhhhhho....", ".....ohhhho.....", "......oooo......",
    "....otTTTTto....", "...otTtttttTo...", "...osttttttso...", "....otttttto....",
    "....ougggguo....", ".....oppppo.....", ".....oppppo.....", "....opp..ppo....",
    "...obbo..obbo...", "...oooo..oooo...",
)
BODY_SIDE = (
    "................", "................", "......oooo......", ".....ohhhho.....",
    "....ohhHHhho....", "....ohhhhhho....", "....ohhsssso....", "....ohssssso....",
    "....ohesssso....", "....ohssssso....", ".....osssso.....", "......oooo......",
    "....otTTTto.....", "...otTttttto....", "...ostttttto....", "....otttttto....",
    "....ouggggo.....", ".....oppppo.....", ".....oppppo.....", "....oppp.ppo....",
    "...obbo..obbo...", "...oooo..oooo...",
)

_ACTOR_PAL_OVERRIDES = {
    "knight": dict(h=(120, 92, 56), H=(164, 132, 82), t=(72, 92, 128), T=(116, 140, 178), u=(44, 58, 86), p=(56, 62, 82)),
    "mage": dict(h=(206, 206, 214), H=(240, 240, 246), t=(84, 72, 150), T=(132, 118, 206), u=(52, 44, 100), p=(64, 56, 116), b=(48, 42, 84)),
    "ranger": dict(h=(52, 90, 68), H=(80, 128, 92), t=(70, 96, 60), T=(112, 142, 84), u=(44, 62, 42), p=(72, 66, 50), b=(66, 48, 36), g=(150, 120, 70)),
    "villager_a": dict(t=(140, 92, 76), T=(182, 128, 104), u=(94, 58, 52), p=(84, 72, 62), h=(150, 104, 60), H=(196, 148, 92)),
    "villager_b": dict(t=(72, 118, 128), T=(110, 160, 166), u=(48, 82, 94), p=(76, 78, 92), h=(60, 46, 40), H=(96, 76, 64)),
    "villager_c": dict(t=(150, 124, 80), T=(196, 168, 112), u=(100, 82, 56), p=(84, 70, 60), h=(112, 66, 44), H=(156, 100, 66)),
    "elder": dict(t=(96, 86, 118), T=(138, 128, 162), u=(62, 56, 82), p=(70, 66, 84), h=(204, 204, 210), H=(240, 240, 244)),
    "merchant": dict(t=(86, 116, 84), T=(128, 160, 116), u=(54, 78, 58), p=(84, 70, 56), h=(132, 96, 52), H=(172, 132, 76)),
    "blacksmith": dict(t=(126, 86, 62), T=(170, 122, 90), u=(84, 56, 44), p=(70, 62, 58), h=(60, 44, 36), H=(96, 72, 56), s=(206, 160, 124), S=(160, 116, 88)),
    "companion": dict(t=(60, 86, 72), T=(100, 136, 110), u=(38, 58, 50), p=(64, 62, 54), h=(44, 70, 58), H=(72, 106, 88)),
    "skeleton": dict(s=PAL["bone"], S=PAL["bone_d"], h=(56, 54, 60), H=(84, 82, 92), t=(70, 66, 76), T=(108, 102, 112), u=(44, 42, 52), p=(62, 58, 66), b=(52, 46, 40)),
    "archer": dict(s=PAL["bone"], S=PAL["bone_d"], h=(52, 58, 66), H=(84, 92, 102), t=(58, 70, 66), T=(92, 110, 100), u=(38, 48, 46), p=(56, 54, 52)),
    "caster": dict(t=(90, 52, 96), T=(140, 88, 146), u=(56, 32, 66), p=(60, 44, 74), h=(60, 40, 70), H=(92, 64, 100), s=(196, 182, 190), S=(150, 136, 150)),
    "brute": dict(s=(128, 146, 106), S=(94, 112, 80), h=(70, 54, 44), H=(100, 80, 60), t=(104, 76, 54), T=(148, 112, 80), u=(66, 46, 36), p=(74, 58, 48), b=(52, 42, 36)),
    "warden": dict(t=(64, 72, 92), T=(104, 116, 140), u=(38, 44, 60), p=(50, 54, 68), s=(160, 170, 180), S=(110, 120, 134), h=(90, 96, 110), H=(140, 148, 164)),
    "hollow_king": dict(t=(46, 40, 64), T=(86, 74, 118), u=(28, 24, 44), p=(40, 34, 54), s=(176, 176, 190), S=(120, 120, 140), h=(40, 34, 56), H=(80, 68, 110)),
    "champion_gundyr": dict(t=(64, 66, 74), T=(114, 118, 128), u=(36, 38, 46), p=(52, 54, 62), s=(148, 152, 162), S=(92, 96, 108), h=(50, 52, 60), H=(96, 100, 110), e=(255, 96, 42)),
    "artorias": dict(t=(44, 58, 86), T=(86, 108, 146), u=(24, 30, 48), p=(38, 48, 70), s=(132, 148, 176), S=(76, 92, 118), h=(30, 52, 104), H=(58, 92, 160), e=(186, 112, 255)),
    # Mirewood variants (same pixel-art structure, mossy/rusted/teal-rune palette)
    "bog_skeleton": dict(s=(188, 196, 176), S=(128, 140, 118), h=(46, 62, 50), H=(78, 102, 76), t=(78, 66, 56), T=(106, 118, 86), u=(46, 56, 44), p=(64, 58, 50), b=(44, 48, 38), e=(112, 236, 192)),
    "marsh_archer": dict(s=(182, 192, 172), S=(122, 134, 112), h=(42, 66, 56), H=(74, 108, 84), t=(54, 78, 62), T=(84, 118, 86), u=(36, 52, 42), p=(54, 56, 46), e=(120, 238, 196)),
    "marsh_caster": dict(t=(44, 78, 72), T=(74, 126, 108), u=(28, 50, 48), p=(44, 58, 56), h=(36, 60, 52), H=(64, 98, 78), s=(168, 184, 174), S=(118, 138, 126), e=(126, 244, 206)),
    "mire_brute": dict(s=(92, 126, 86), S=(64, 90, 62), h=(52, 64, 44), H=(86, 104, 68), t=(86, 68, 50), T=(118, 104, 68), u=(50, 46, 36), p=(62, 58, 44), b=(42, 38, 30), e=(132, 240, 194)),
    "mossbound_oathkeeper": dict(t=(54, 78, 68), T=(88, 126, 102), u=(32, 48, 44), p=(48, 58, 52), s=(154, 172, 158), S=(104, 124, 108), h=(64, 84, 70), H=(104, 134, 106), e=(130, 248, 210)),
    "oakhollow_wyrm": dict(t=(44, 66, 58), T=(80, 122, 104), u=(24, 40, 38), p=(38, 52, 48), s=(148, 170, 158), S=(96, 118, 106), h=(42, 68, 56), H=(78, 122, 98), e=(138, 250, 216)),
    # Alderbrook (Eastern Outpost Town) NPCs
    "east_elder": dict(t=(122, 78, 56), T=(168, 116, 78), u=(78, 48, 36), p=(64, 58, 56), h=(210, 206, 198), H=(242, 240, 232), g=(228, 198, 126)),
    "bridge_guard": dict(t=(68, 80, 96), T=(108, 124, 148), u=(44, 52, 66), p=(58, 62, 74), h=(88, 96, 112), H=(138, 148, 168), g=(196, 172, 108)),
    "herbalist": dict(t=(64, 112, 78), T=(102, 156, 110), u=(40, 74, 52), p=(72, 64, 52), h=(112, 74, 46), H=(154, 106, 68), g=(206, 196, 134)),
    "east_villager": dict(t=(142, 110, 72), T=(186, 148, 98), u=(92, 68, 46), p=(68, 72, 64), h=(96, 62, 42), H=(138, 94, 62)),
    # East Forest Enemies
    "forest_archer": dict(s=(192, 186, 170), S=(134, 128, 112), h=(44, 72, 48), H=(78, 114, 74), t=(46, 78, 50), T=(78, 118, 72), u=(30, 50, 34), p=(52, 50, 42), e=(190, 236, 146)),
    "moss_guardian": dict(s=(116, 136, 138), S=(78, 96, 100), h=(64, 86, 76), H=(102, 130, 110), t=(78, 94, 104), T=(120, 140, 150), u=(46, 58, 66), p=(56, 66, 72), b=(42, 48, 50), e=(132, 238, 212)),
    "east_elite": dict(s=(148, 168, 154), S=(98, 118, 106), h=(38, 64, 56), H=(72, 112, 92), t=(42, 74, 64), T=(76, 126, 104), u=(24, 46, 42), p=(38, 54, 48), b=(32, 40, 36), e=(240, 206, 102)),
}
_MIRE_BASE_KIND = {
    "mire_slime": "slime",
    "bog_skeleton": "skeleton",
    "marsh_archer": "archer",
    "marsh_caster": "caster",
    "mire_brute": "brute",
    "mossbound_oathkeeper": "warden",
    "oakhollow_wyrm": "hollow_king",
    "champion_gundyr": "hollow_king",
    "artorias": "hollow_king",
    "east_elder": "elder",
    "bridge_guard": "knight",
    "herbalist": "merchant",
    "east_villager": "villager_c",
    "forest_archer": "archer",
    "moss_guardian": "brute",
    "forest_slime": "slime",
    "east_elite": "warden",
}
_ACTOR_BASE_PAL = {
    "o": (18, 16, 24), "s": PAL["skin"], "S": PAL["skin_d"], "l": PAL["skin_l"], "e": (24, 20, 28),
    "h": (88, 62, 44), "H": (128, 94, 64), "t": (86, 98, 120), "T": (130, 146, 168), "u": (52, 62, 82),
    "p": (66, 70, 88), "b": (48, 36, 32), "g": PAL["gold"],
}
_ACTOR_SCALE = {"brute": (56, 68), "warden": (76, 94), "hollow_king": (96, 120), "champion_gundyr": (104, 128), "artorias": (100, 124), "mire_brute": (58, 70), "mossbound_oathkeeper": (78, 96), "oakhollow_wyrm": (98, 122), "moss_guardian": (60, 72), "east_elite": (66, 80)}


def _actor_pal(kind):
    pal = dict(_ACTOR_BASE_PAL)
    pal.update(_ACTOR_PAL_OVERRIDES.get(kind, {}))
    return pal


def _draw_gear(s, kind, d, frame, moving, action, behind):
    pal = _actor_pal(kind)
    steel, steel_l, steel_d = PAL["steel"], PAL["steel_l"], PAL["steel_d"]
    gold, gold_l, gold_d = PAL["gold"], PAL["gold_l"], PAL["gold_d"]
    wood, wood_d, wood_l = PAL["wood"], PAL["wood_d"], PAL["wood_l"]
    em_d, em, em_l = PAL["emerald_d"], PAL["emerald"], PAL["emerald_l"]
    sw = 1 if (moving and frame % 2 == 1) else 0

    def gp(col, x, y, w=1, h=1):
        pygame.draw.rect(s, col, (int(x) * 2, int(y) * 2, int(w) * 2, int(h) * 2))

    def gpoly(col, pts):
        pygame.draw.polygon(s, col, [(p[0] * 2, p[1] * 2) for p in pts])

    def gline(col, x0, y0, x1, y1, w=1):
        pygame.draw.line(s, col, (x0 * 2, y0 * 2), (x1 * 2, y1 * 2), max(1, int(w) * 2))

    def glow(cx, cy, r, col):
        s.blit(soft_glow(r, col), (int(cx * 2 - r), int(cy * 2 - r)))

    def cape(col_main, col_line, col_trim):
        if d == DIR_UP:
            if not behind:
                gpoly(col_main, [(5.5, 12), (13.5, 12), (15, 21), (12.5, 20.5), (9.5, 23), (6.5, 20.5), (4, 21)])
                gline(col_line, 8, 14, 7, 20)
                gline(col_line, 11, 14, 12, 20)
                gp(col_trim, 6, 12, 7, 1)
        elif d == DIR_DOWN:
            if behind:
                gpoly(col_main, [(5, 13), (7.5, 13), (7.5, 21.5), (4.5, 21)])
                gpoly(col_main, [(11.5, 13), (14, 13), (14.5, 21), (11.5, 21.5)])
                gline(col_line, 5.5, 15, 5.5, 20)
                gline(col_line, 13.5, 15, 13.5, 20)
        elif behind:
            gpoly(col_main, [(11.5, 12.5), (14.5, 13.5), (19 - sw, 17.5), (18, 21.5), (15, 20.5), (11.5, 19)])
            gline(col_line, 14, 15 + sw, 17 - sw, 19)
            gline(col_line, 13, 17.5, 15, 19.5)
            gp(col_trim, 11.5, 12.5, 3, 1)

    def bow_front(col_wood, col_arrow):
        if d == DIR_LEFT:
            for i in range(12):
                x = 5 - 2.4 * math.sin(math.pi * i / 11)
                gp(col_wood, round(x), 8 + i, 1, 1)
            pygame.draw.line(s, (226, 226, 214), (11, 16), (11, 38), 1)
            if action == 1:
                gline(PAL["amber_l"], 5, 14, 13, 14)
                gpoly(steel_l, [(13, 12.5), (15.5, 14), (13, 15.5)])
        else:
            for i in range(12):
                x = 15 + 2.4 * math.sin(math.pi * i / 11)
                gp(col_wood, round(x), 8 + i, 1, 1)
            pygame.draw.line(s, (226, 226, 214), (31, 16), (31, 38), 1)
            if action == 1:
                gline(PAL["amber_l"], 8, 14, 18, 14)
                gpoly(steel_l, [(18, 12.5), (20.5, 14), (18, 15.5)])

    def sword_pose(col_blade, col_light, col_guard, great=False):
        if d == DIR_LEFT:
            if action == 1:
                gp(col_blade, 15, 4, 1, 13 + (2 if great else 0))
                gp(col_light, 15, 4, 1, 6)
                gp(col_guard, 14, 16, 3, 1)
            else:
                gp(col_guard, 14, 16, 3, 1)
                gp(wood_l, 15, 17, 1, 3)
                gp(gold_l, 15, 20, 1, 1)
        else:
            if action == 1:
                gp(col_blade, 15, 4, 2 if great else 1, 12 + (2 if great else 0))
                gp(col_light, 15, 4, 1, 6)
                gp(col_guard, 14, 16, 4 if great else 3, 1)
            else:
                gp(col_guard, 14, 16, 3, 1)
                gp(wood_l, 15, 17, 1, 3)
                gp(gold_l, 15, 20, 1, 1)

    def buckler(col_a, col_b, col_c):
        gp(col_c, 4, 14, 4, 5)
        gp(col_c, 5, 19, 2, 1)
        gp(col_a, 5, 15, 2, 4)
        gp(col_b, 5, 16, 2, 2)
        gp(col_a, 5, 15, 1, 1)

    # ------------------------------------------------------------- capes / back layers
    if behind:
        if kind == "knight":
            cape(em_d, em_l, gold)
            return
        if kind == "hollow_king":
            cape(PAL["blood"], PAL["crimson"], gold)
            return
        if kind == "warden":
            cape((40, 46, 64), steel_l, steel_d)
            return
        if kind == "companion":
            cape(em_d, em_l, gold)
            return
        if kind == "merchant":
            if d == DIR_LEFT:
                gpoly(wood_d, [(13, 13), (16, 14.5), (16, 18.5), (13, 18)])
                gline(wood_l, 14, 14, 15, 15)
            elif d == DIR_UP:
                gp(wood_d, 8, 13, 4, 4)
                gp(wood_l, 8, 13, 4, 1)
            return
        return

    # ------------------------------------------------------------- front layers
    if kind in ("knight", "warden", "hollow_king"):
        great = kind != "knight"
        cape_cols = {"knight": (em_d, em_l, gold), "warden": ((40, 46, 64), steel_l, steel_d), "hollow_king": (PAL["blood"], PAL["crimson"], gold)}[kind]
        cape(*cape_cols)
        eye = PAL["amber"] if kind != "hollow_king" else (255, 96, 70)
        if kind == "hollow_king":
            gpoly((30, 26, 44), [(6, 2), (4, 0), (8, 1)])
            gpoly((30, 26, 44), [(13, 2), (15, 0), (11, 1)])
            gp(gold, 7, 1, 7, 2)
            gp(gold_l, 7, 0, 1, 1)
            gp(gold_l, 10, 0, 1, 1)
            gp(gold_l, 13, 0, 1, 1)
            gp(PAL["crimson"], 10, 1, 1, 1)
        # helmet
        if d == DIR_DOWN:
            gp(steel, 7, 3, 7, 3)
            gp(steel_l, 7, 3, 6, 1)
            gp(steel_d, 7, 6, 7, 1)
            gp(steel, 6, 5, 1, 3)
            gp(steel, 14, 5, 1, 3)
            gp(steel_d, 9, 6, 2, 2)
            gp(gold, 9, 2, 2, 2)
            gp(gold_l, 9, 2, 1, 1)
            gp(eye, 8, 8, 1, 1)
            gp(eye, 11, 8, 1, 1)
            gp(gold, 9, 14, 2, 2)
            gp(gold_d, 9, 16, 2, 1)
        elif d == DIR_UP:
            gp(steel, 7, 3, 7, 5)
            gp(steel_l, 7, 3, 6, 1)
            gp(steel_d, 7, 7, 7, 1)
            gp(gold, 9, 2, 2, 2)
        else:
            gp(steel, 7, 3, 7, 4)
            gp(steel_l, 7, 3, 5, 1)
            gp(steel_d, 7, 6, 7, 1)
            gp(steel, 11, 5, 3, 3)
            gp(gold, 9, 2, 2, 2)
            gp(eye, 7, 8, 2, 1)
        if kind == "warden":
            if d == DIR_LEFT:
                gpoly(PAL["bone"], [(10, 3), (12, -1), (13, 3)])
                gpoly(PAL["bone_d"], [(10, 3), (11.5, 0), (12, 3)])
            else:
                gpoly(PAL["bone"], [(7, 3), (4.5, 0), (8.5, 2)])
                gpoly(PAL["bone"], [(13, 3), (15.5, 0), (11.5, 2)])
                gpoly(PAL["bone_d"], [(7, 3), (5.5, 1), (8.5, 2)])
        # pauldrons
        if d == DIR_LEFT:
            gp(steel, 7, 13, 4, 2)
            gp(steel_l, 7, 13, 2, 1)
            gp(gold_d, 10, 15, 1, 1)
        else:
            gp(steel, 5, 13, 2, 2)
            gp(steel_l, 5, 13, 1, 1)
            gp(steel, 14, 13, 2, 2)
            gp(steel_l, 14, 13, 1, 1)
            gp(gold_d, 5, 15, 2, 1)
            gp(gold_d, 13, 15, 2, 1)
        buckler(steel, gold if not great else gold_d, steel_d)
        if kind != "hollow_king":
            gp(em, 5, 16, 1, 1)
        sword_pose(steel_l if not great else (160, 520 // 3, 190), PAL["white"], gold, great)
        return

    if kind in ("mage", "caster", "elder"):
        if kind == "mage":
            robe, robe_l, robe_d, trim, orb, orb_l, orb_glow = PAL["purple"], PAL["purple_l"], PAL["purple_d"], gold, PAL["arcane"], PAL["cyan_l"], PAL["cyan"]
        elif kind == "caster":
            robe, robe_l, robe_d, trim, orb, orb_l, orb_glow = PAL["purple_d"], (140, 88, 146), (36, 22, 58), PAL["bone_d"], PAL["crimson"], PAL["amber_l"], PAL["crimson"]
        else:
            robe, robe_l, robe_d, trim, orb, orb_l, orb_glow = (78, 72, 102), (132, 124, 160), (48, 44, 68), PAL["bone_d"], None, None, None
        if kind == "mage":
            if d == DIR_LEFT:
                gp(robe_d, 4, 4, 12, 1)
                gpoly(robe, [(6, 4), (13, 4), (11, 1), (10, 0), (9, 1)])
                gp(robe_l, 8, 3, 3, 1)
                gp(gold, 7, 4, 5, 1)
            else:
                gp(robe_d, 5, 4, 10, 1)
                gpoly(robe, [(7, 4), (13, 4), (11, 1), (10, 0), (9, 1)])
                gp(robe_l, 8, 3, 3, 1)
                gp(gold, 7, 4, 6, 1)
                gp(gold_l, 10, 2, 1, 1)
        elif kind == "caster":
            if d == DIR_LEFT:
                gp(robe_d, 6, 3, 8, 5)
                gp(robe, 7, 3, 4, 2)
                gp((20, 16, 28), 6, 6, 3, 2)
                gp(PAL["crimson"], 7, 7, 1, 1)
            elif d == DIR_UP:
                gp(robe_d, 6, 3, 8, 6)
                gp(robe, 7, 3, 6, 2)
                gp(robe_l, 7, 3, 4, 1)
            else:
                gp(robe_d, 6, 3, 8, 4)
                gp(robe, 7, 3, 6, 2)
                gp(robe_d, 6, 6, 1, 4)
                gp(robe_d, 13, 6, 1, 4)
                gp((20, 16, 28), 7, 6, 6, 2)
                gp(PAL["crimson"], 8, 7, 1, 1)
                gp(PAL["crimson"], 11, 7, 1, 1)
        else:
            if d == DIR_LEFT:
                gp(PAL["bone"], 6, 10, 3, 4)
                gp(PAL["bone_d"], 6, 13, 2, 2)
            else:
                gp(PAL["bone"], 8, 10, 4, 2)
                gp(PAL["bone"], 9, 12, 2, 2)
                gp(PAL["bone_d"], 8, 13, 4, 1)
        # robe
        if d == DIR_LEFT:
            gpoly(robe, [(6, 15), (13, 15), (13.5, 22.5), (9, 22.5), (5, 22)])
            gline(robe_l, 8, 16, 7, 22)
            gp(trim, 5, 21, 3, 1)
            gline(robe_l, 12, 16, 12.5, 21)
        else:
            gpoly(robe, [(6, 15), (13, 15), (14.5, 22), (12, 22.5), (9.5, 23.5), (7, 22.5), (4.5, 22)])
            gline(robe_l, 9.5, 16, 9.5, 22)
            gp(trim, 5, 21, 3, 1)
            gp(trim, 12, 21, 3, 1)
        # mantle
        gp(robe_d, 6, 12, 8, 2)
        gp(robe_l, 6, 12, 8, 1)
        gp(trim, 8, 13, 4, 1)
        # staff
        gp(wood, 16, 5, 1, 18)
        gp(wood_l, 16, 8, 1, 7)
        gp(trim if kind != "elder" else PAL["bone_d"], 15, 4, 3, 1)
        if orb is not None:
            glow(16.5, 3, 8 if action == 1 else 5, orb_glow)
            gp(orb, 15, 2, 2, 2)
            gp(orb_l, 15, 2, 1, 1)
            gp(orb_glow if action == 1 else orb, 16, 3, 1, 1)
        else:
            gp(PAL["bone"], 15, 2, 2, 2)
            gp(PAL["bone_d"], 15, 3, 2, 1)
        return

    if kind in ("ranger", "archer", "companion"):
        if kind == "archer":
            hood, hood_l, hood_d = (56, 66, 64), (84, 96, 90), (36, 44, 44)
            scarf, scarf_l = PAL["blood"], PAL["crimson"]
        else:
            hood, hood_l, hood_d = em, em_l, em_d
            scarf, scarf_l = PAL["rust"], PAL["amber_d"]
        if d == DIR_DOWN:
            gp(hood, 7, 3, 7, 3)
            gp(hood_l, 7, 3, 6, 1)
            gp(hood_d, 7, 6, 7, 1)
            gp(hood, 6, 5, 1, 4)
            gp(hood, 14, 5, 1, 4)
        elif d == DIR_UP:
            gp(hood, 7, 3, 7, 6)
            gp(hood_l, 7, 3, 6, 1)
            gp(hood_d, 7, 8, 7, 1)
        else:
            gp(hood, 6, 3, 8, 4)
            gp(hood_l, 7, 3, 5, 1)
            gp(hood_d, 6, 7, 8, 1)
            gp(hood, 12, 5, 2, 3)
        gp(scarf, 6, 11, 8, 2)
        gp(scarf_l, 6, 11, 8, 1)
        if d == DIR_DOWN:
            gp(scarf, 13, 13, 2, 3 + sw)
        elif d == DIR_UP:
            gp(scarf, 5, 13, 2, 3 + sw)
        else:
            gpoly(scarf, [(12, 11), (16, 12 + sw), (18.5, 15 + sw), (16, 15 + sw), (12, 13)])
            gline(scarf_l, 13, 12, 16, 13 + sw)
        if kind != "archer":
            if d == DIR_LEFT:
                gp(wood, 8, 14, 4, 2)
                gp(wood_l, 8, 14, 4, 1)
            else:
                gp(wood, 8, 14, 4, 2)
                gp(gold_d, 8, 16, 4, 1)
        if d == DIR_UP:
            gp(wood_d, 13, 12, 2, 4)
            gp(PAL["white"], 13, 11, 1, 1)
            gp(PAL["crimson"], 14, 11, 1, 1)
        elif d == DIR_DOWN:
            gp(wood_d, 13, 11, 2, 2)
            gp(PAL["white"], 13, 10, 1, 1)
            gp(PAL["crimson"], 14, 10, 1, 1)
        else:
            gp(wood_d, 13, 12, 2, 3)
            gp(PAL["white"], 13, 11, 1, 1)
        if kind == "companion":
            gp(gold, 14, 16, 3, 1)
            gp(wood_l, 15, 17, 1, 3)
            if action == 1:
                gp(steel_l, 15, 4, 1, 12)
                gp(PAL["white"], 15, 4, 1, 5)
        else:
            bow_front(wood_l if kind == "ranger" else wood, PAL["amber_l"])
        gp(wood_d, 6, 22, 2, 1)
        gp(wood_d, 11, 22, 2, 1)
        return

    if kind == "skeleton":
        gp(PAL["crimson"], 8 if d != DIR_LEFT else 7, 8, 1, 1)
        if d != DIR_LEFT:
            gp(PAL["crimson"], 11, 8, 1, 1)
        if d == DIR_LEFT:
            gp(PAL["rust"], 7, 13, 4, 2)
        else:
            gp(PAL["rust"], 5, 13, 2, 2)
            gp(PAL["rust"], 14, 13, 2, 2)
        gp(wood_d, 4, 15, 3, 4)
        gp(PAL["rust"], 5, 16, 2, 2)
        gp(wood_l, 4, 17, 3, 1)
        gp(gold_d, 14, 16, 3, 1)
        gp(wood_l, 15, 17, 1, 3)
        if action == 1:
            gp(PAL["fog"], 15, 5, 1, 11)
            gp(PAL["stone_hl"], 15, 5, 1, 4)
        return

    if kind == "brute":
        if d == DIR_LEFT:
            gp(wood_d, 7, 13, 4, 2)
            gp(steel_l, 7, 12, 1, 1)
        else:
            gp(wood_d, 5, 13, 3, 2)
            gp(wood_d, 13, 13, 3, 2)
            gp(steel_l, 5, 12, 1, 1)
            gp(steel_l, 14, 12, 1, 1)
        gline(wood_d, 8, 14, 12, 18)
        gpoly(wood_d, [(7, 17), (13, 17), (12, 22), (8, 22)])
        gp(wood, 9, 17, 2, 1)
        if d != DIR_LEFT:
            gp(PAL["bone"], 8, 10, 1, 1)
            gp(PAL["bone"], 11, 10, 1, 1)
        gp(wood_l, 15, 9, 1, 13)
        if action == 1:
            gp(steel_d, 13, 3, 5, 4)
            gp(steel_l, 13, 3, 4, 1)
        else:
            gp(steel_d, 13, 8, 5, 3)
            gp(steel_l, 13, 8, 4, 1)
        return

    if kind == "villager_b":
        if d == DIR_LEFT:
            gp(PAL["bone"], 8, 14, 3, 4)
            gline(PAL["bone_d"], 8, 15, 8, 17)
        else:
            gp(PAL["bone"], 8, 14, 4, 5)
            gline(PAL["bone_d"], 8, 15, 8, 18)
            gline(PAL["bone_d"], 11, 15, 11, 18)
        return
    if kind == "villager_c":
        gp(PAL["rust"], 6, 3, 8 if d != DIR_LEFT else 7, 2)
        gp(PAL["amber_d"], 6, 3, 8 if d != DIR_LEFT else 7, 1)
        if d == DIR_LEFT:
            gp(PAL["rust"], 11, 5, 2, 3)
        else:
            gp(PAL["rust"], 6, 5, 1, 3)
            gp(PAL["rust"], 13, 5, 1, 3)
        return
    if kind == "merchant":
        gp(wood, 6, 3, 8, 2)
        gp(wood_l, 6, 3, 8, 1)
        gp(wood_d, 5 if d == DIR_LEFT else 6, 5, 8, 1)
        gp(PAL["crimson"], 13, 1, 1, 2)
        if d == DIR_LEFT:
            gp(gold_d, 8, 14, 1, 3)
        else:
            gp(gold_d, 8, 14, 1, 3)
            gp(gold_d, 12, 14, 1, 3)
        return
    if kind == "blacksmith":
        gp(PAL["crimson"], 6, 4, 8, 2)
        gp(PAL["blood"], 6, 5, 8, 1)
        gp(wood_d, 7, 13, 7, 7)
        gp(wood, 8, 14, 5, 5)
        gp(wood_l, 8, 13, 2, 1)
        gp(wood_l, 12, 13, 2, 1)
        gp(wood_l, 16, 12, 1, 10)
        gp(steel, 14, 11, 5, 2)
        gp(steel_l, 14, 11, 4, 1)
        return


def _compose_actor(kind, d, frame, moving, action):
    base_dir = DIR_LEFT if d == DIR_RIGHT else d
    gear_kind = _MIRE_BASE_KIND.get(kind, kind)
    pal = _actor_pal(kind)
    body = surface(40, 48)
    _draw_gear(body, gear_kind, base_dir, frame, moving, action, True)
    rows = BODY_DOWN if base_dir == DIR_DOWN else BODY_UP if base_dir == DIR_UP else BODY_SIDE
    for ry, row in enumerate(rows):
        for rx, ch in enumerate(row):
            col = pal.get(ch)
            if col is not None:
                pygame.draw.rect(body, col, ((rx + 2) * 2, (ry + 1) * 2, 2, 2))
    _draw_gear(body, gear_kind, base_dir, frame, moving, action, False)
    # Mirewood moss & glowing teal rune accents (keeps exact Map 1 artstyle)
    if kind in _MIRE_BASE_KIND:
        moss_col = (72, 126, 78)
        rune_col = (128, 240, 204)
        pygame.draw.rect(body, moss_col, (14, 6, 4, 2))
        pygame.draw.rect(body, moss_col, (22, 26, 4, 2))
        if kind in ("mossbound_oathkeeper", "oakhollow_wyrm"):
            pygame.draw.rect(body, rune_col, (18, 26, 4, 2))
            pygame.draw.rect(body, rune_col, (16, 30, 2, 4))
            pygame.draw.rect(body, rune_col, (22, 30, 2, 4))
            if base_dir != DIR_UP:
                pygame.draw.rect(body, (168, 252, 224), (16, 16, 2, 2))
                pygame.draw.rect(body, (168, 252, 224), (22, 16, 2, 2))
    if d == DIR_RIGHT:
        body = pygame.transform.flip(body, True, False)
    bob = 2 if (moving and frame % 2 == 1) else 0
    out = surface(40, 50)
    out.blit(body, (0, 2 - bob))
    return out


def _slime_sprite(d, frame, moving, action):
    s = surface(40, 36)
    wob = [0, 1, 0, -1][frame & 3] if moving else 0
    squash = 1.18 if action == 1 else 1.0
    bw = int(30 * squash) - (wob if not moving else 0) * 2
    bh = int(22 / squash) + wob
    x0 = 20 - bw // 2
    yb = 33
    pygame.draw.ellipse(s, (4, 8, 12, 95), (5, yb - 5, 30, 7))
    pygame.draw.ellipse(s, (30, 66, 52), (x0 - 2, yb - bh - 2, bw + 4, bh + 4))
    pygame.draw.ellipse(s, (62, 122, 82), (x0, yb - bh, bw, bh))
    pygame.draw.ellipse(s, (92, 156, 98), (x0 + 3, yb - bh + 2, max(4, bw - 14), max(3, bh - 12)))
    pygame.draw.ellipse(s, (150, 200, 128), (x0 + 6, yb - bh + 4, 5, 3))
    pygame.draw.ellipse(s, (40, 88, 66), (x0 + 2, yb - 6, bw - 4, 6))
    if action == 1:
        pygame.draw.ellipse(s, (200, 236, 150), (x0 + bw // 2 - 5, yb - bh + 1, 10, 3))
    if d != DIR_UP:
        if d == DIR_LEFT:
            eyes = (x0 + bw // 2 - 8, x0 + bw // 2 - 3)
        elif d == DIR_RIGHT:
            eyes = (x0 + bw // 2 + 3, x0 + bw // 2 + 8)
        else:
            eyes = (x0 + bw // 2 - 5, x0 + bw // 2 + 5)
        for ex in eyes:
            pygame.draw.circle(s, (16, 24, 24), (ex, yb - bh // 2 - 1), 2)
            s.set_at((ex - 1, yb - bh // 2 - 2), (240, 248, 230))
    return s


def _mire_slime_sprite(d, frame, moving, action):
    s = surface(40, 36)
    wob = [0, 1, 0, -1][frame & 3] if moving else 0
    squash = 1.18 if action == 1 else 1.0
    bw = int(31 * squash) - (wob if not moving else 0) * 2
    bh = int(22 / squash) + wob
    x0 = 20 - bw // 2
    yb = 33
    pygame.draw.ellipse(s, (4, 10, 12, 105), (5, yb - 5, 30, 7))
    pygame.draw.ellipse(s, (20, 46, 38), (x0 - 2, yb - bh - 2, bw + 4, bh + 4))
    pygame.draw.ellipse(s, (38, 86, 66), (x0, yb - bh, bw, bh))
    # Soft glowing teal core inside mire slime
    pygame.draw.ellipse(s, (74, 188, 160), (x0 + bw // 2 - 5, yb - bh // 2 - 4, 10, 8))
    pygame.draw.ellipse(s, (124, 232, 202), (x0 + bw // 2 - 2, yb - bh // 2 - 2, 4, 4))
    pygame.draw.ellipse(s, (68, 126, 86), (x0 + 3, yb - bh + 2, max(4, bw - 14), max(3, bh - 12)))
    pygame.draw.ellipse(s, (28, 62, 50), (x0 + 2, yb - 6, bw - 4, 6))
    if action == 1:
        pygame.draw.ellipse(s, (148, 240, 204), (x0 + bw // 2 - 5, yb - bh + 1, 10, 3))
    if d != DIR_UP:
        if d == DIR_LEFT:
            eyes = (x0 + bw // 2 - 8, x0 + bw // 2 - 3)
        elif d == DIR_RIGHT:
            eyes = (x0 + bw // 2 + 3, x0 + bw // 2 + 8)
        else:
            eyes = (x0 + bw // 2 - 5, x0 + bw // 2 + 5)
        for ex in eyes:
            pygame.draw.circle(s, (12, 22, 20), (ex, yb - bh // 2 - 1), 2)
            s.set_at((ex - 1, yb - bh // 2 - 2), (168, 252, 226))
    return s


def _forest_slime_sprite(d, frame, moving, action):
    """Damp mossy forest slime variant matching pixel-art slime silhouette."""
    s = surface(44, 44)
    bounce = (0, -2, 0, -1)[frame & 3] if moving else (0, -1, 0, 0)[frame & 3]
    stretch = 2 if (moving and frame % 2 == 1) else 0
    bw = 28 + stretch * 2 + (3 if action else 0)
    bh = 20 - stretch + (2 if action else 0)
    cx = 22
    yb = 38 + bounce
    x0 = cx - bw // 2
    # Grounded dark outline + mossy emerald body
    pygame.draw.ellipse(s, (16, 28, 18), (x0 - 2, yb - bh - 2, bw + 4, bh + 4))
    pygame.draw.ellipse(s, (42, 86, 52), (x0, yb - bh, bw, bh))
    pygame.draw.ellipse(s, (74, 134, 78), (x0 + 2, yb - bh + 2, bw - 6, max(6, bh - 7)))
    pygame.draw.ellipse(s, (124, 184, 108), (x0 + 5, yb - bh + 4, max(4, bw // 3), max(3, bh // 3)))
    # Little leaf tuft on crown
    pygame.draw.polygon(s, (92, 160, 74), [(cx - 1, yb - bh - 1), (cx + 5, yb - bh - 5), (cx + 3, yb - bh + 1)])
    pygame.draw.polygon(s, (62, 118, 56), [(cx - 2, yb - bh - 1), (cx - 6, yb - bh - 4), (cx - 4, yb - bh + 1)])
    if d != DIR_UP:
        if d == DIR_LEFT:
            eyes = (cx - 8, cx - 3)
        elif d == DIR_RIGHT:
            eyes = (cx + 3, cx + 8)
        else:
            eyes = (cx - 5, cx + 5)
        for ex in eyes:
            pygame.draw.circle(s, (18, 26, 16), (ex, yb - bh // 2 - 1), 2)
            s.set_at((ex - 1, yb - bh // 2 - 2), (222, 248, 168))
    return s


@lru_cache(maxsize=1024)
def actor_surface(kind, dir=DIR_DOWN, frame=0, moving=False, action=0):
    d = int(dir) & 3
    frame = int(frame) & 3
    if kind not in ACTOR_KINDS:
        kind = _MIRE_BASE_KIND.get(kind, "skeleton")
    if kind == "slime":
        return _slime_sprite(d, frame, bool(moving), int(action))
    if kind == "mire_slime":
        return _mire_slime_sprite(d, frame, bool(moving), int(action))
    if kind == "forest_slime":
        return _forest_slime_sprite(d, frame, bool(moving), int(action))
    if kind == "champion_gundyr":
        return _gundyr_fallback_surf(d, frame, bool(moving), int(action))
    if kind == "artorias":
        return _artorias_fallback_surf(d, frame, bool(moving), int(action))
    surf = _compose_actor(kind, d, frame, bool(moving), int(action))
    target = _ACTOR_SCALE.get(kind)
    if target:
        surf = pygame.transform.scale(surf, target)
    return _opt_alpha(surf)


ACTOR_KINDS = ("knight", "mage", "ranger", "villager_a", "villager_b", "villager_c", "elder", "merchant",
               "blacksmith", "companion", "skeleton", "archer", "caster", "brute", "slime", "warden", "hollow_king", "champion_gundyr", "artorias",
               "mire_slime", "bog_skeleton", "marsh_archer", "marsh_caster", "mire_brute", "mossbound_oathkeeper", "oakhollow_wyrm",
               "east_elder", "bridge_guard", "herbalist", "east_villager",
               "forest_archer", "moss_guardian", "forest_slime", "east_elite")


# ----------------------------------------------------------------------------- props (nature & ruins)
def _leaf_clump(s, cx, cy, r, cols, rng):
    """Layered leaf cluster: deep base, mid body, top-left sun-lit crown and leaf dabs."""
    if len(cols) >= 5:
        deep, dark, mid, light, hl = cols[:5]
    else:
        deep, dark, mid, hl = cols[:4]
        light = _mix(mid, hl, 0.42)
    ix, iy, ir = int(cx), int(cy), max(2, int(r))
    pygame.draw.circle(s, deep, (ix, iy), ir + 1)
    pygame.draw.circle(s, dark, (ix, iy), ir)
    pygame.draw.circle(s, deep, (int(ix + ir * 0.24), int(iy + ir * 0.26)), max(2, int(ir * 0.72)))
    pygame.draw.circle(s, mid, (int(ix - ir * 0.12), int(iy - ir * 0.14)), max(2, int(ir * 0.82)))
    pygame.draw.circle(s, light, (int(ix - ir * 0.30), int(iy - ir * 0.34)), max(2, int(ir * 0.50)))
    if ir >= 8:
        pygame.draw.circle(s, hl, (int(ix - ir * 0.42), int(iy - ir * 0.48)), max(1, int(ir * 0.20)))
    # dappled leaf texture, biased toward the sun-lit upper-left and crisp outer rim
    for _ in range(max(4, int(r * 1.25))):
        a = rng.random() * 6.283
        d = (rng.random() ** 0.65) * r * 0.92
        dx = math.cos(a) * d
        dy = math.sin(a) * d
        if dx + dy > r * 0.34:
            col = rng.choice((dark, _mix(dark, mid, 0.4), deep))
        elif dx + dy < -r * 0.18:
            col = rng.choice((hl, hl, light, light))
        else:
            col = rng.choice((light, hl, mid, mid))
        sz = 2 if r >= 10 else 1
        pygame.draw.rect(s, col, (int(ix + dx), int(iy + dy), sz, sz))


def _tier_cols(cols, tier):
    deep, dark, mid, light, hl = cols
    if tier <= 0:
        return (deep, deep, dark, _mix(dark, mid, 0.55), mid)
    if tier == 1:
        return (deep, dark, dark, mid, _mix(mid, light, 0.5))
    if tier == 2:
        return (dark, mid, _mix(mid, light, 0.25), light, hl)
    if tier == 3:
        return (dark, mid, light, hl, _mix(hl, (255, 246, 190), 0.38))
    return (mid, light, hl, _mix(hl, (255, 246, 190), 0.55), (255, 246, 190))


_TREE_PALETTES = (
    ((10, 32, 30), (18, 54, 46), (30, 86, 64), (58, 126, 80), (132, 180, 96)),
    ((15, 34, 26), (26, 56, 36), (46, 86, 50), (86, 128, 66), (166, 188, 98)),
    ((8, 30, 38), (15, 52, 58), (27, 82, 84), (54, 122, 108), (116, 170, 134)),
)


def _tree_oak(variant, frame):
    rng = _rng("tree_oak", variant)
    w, h = 104, 128
    s = surface(w, h)
    cx = w // 2
    base = h - 5
    sway = (0, 1, 0, -1)[frame % 4]
    # grounded contact shadow (two soft ellipses)
    pygame.draw.ellipse(s, (4, 8, 12, 52), (cx - 46, base - 10, 92, 14))
    pygame.draw.ellipse(s, (4, 8, 12, 96), (cx - 34, base - 13, 68, 14))
    # flared, tapered trunk with crisp dark outline and bark texture
    outer = [(cx - 13, base - 1), (cx - 22, base), (cx - 11, base - 10), (cx - 7, base - 30),
             (cx - 9, h - 68), (cx + 9, h - 68), (cx + 7, base - 30), (cx + 11, base - 10),
             (cx + 22, base), (cx + 13, base - 1)]
    pygame.draw.polygon(s, PAL["ink"], outer)
    trunk = [(cx - 9, base - 2), (cx - 17, base - 1), (cx - 9, base - 8), (cx - 5, base - 30),
             (cx - 7, h - 67), (cx + 7, h - 67), (cx + 5, base - 30), (cx + 9, base - 8),
             (cx + 17, base - 1), (cx + 9, base - 2)]
    pygame.draw.polygon(s, PAL["wood_d"], trunk)
    # sunlit left face + right shade
    lit = [(cx - 8, base - 3), (cx - 15, base - 1), (cx - 8, base - 8), (cx - 4, base - 30),
           (cx - 6, h - 67), (cx, h - 67), (cx, base - 6)]
    pygame.draw.polygon(s, PAL["wood"], lit)
    shade = [(cx + 1, base - 5), (cx + 9, base - 8), (cx + 5, base - 30), (cx + 7, h - 67),
             (cx + 2, h - 67), (cx + 2, base - 30)]
    pygame.draw.polygon(s, (42, 28, 22), shade)
    pygame.draw.line(s, PAL["wood_l"], (cx - 7, base - 9), (cx - 3, base - 32), 2)
    pygame.draw.line(s, PAL["wood_l"], (cx - 3, base - 31), (cx - 3, h - 62), 1)
    for k in range(5):
        yy = base - 16 - k * 9 + rng.randrange(-1, 2)
        xx = cx - 4 + (k % 2) * 5 + rng.randrange(-1, 2)
        pygame.draw.line(s, PAL["wood_d"], (xx, yy), (xx + 1, yy - 4), 1)
    # roots clawing into the soil
    for sgn in (-1, 1):
        root = [(cx + sgn * 9, base - 12), (cx + sgn * 15, base - 7), (cx + sgn * 23, base - 1),
                (cx + sgn * 11, base - 2), (cx + sgn * 7, base - 7)]
        pygame.draw.polygon(s, PAL["ink"], root)
        pygame.draw.polygon(s, PAL["wood_d"], [(cx + sgn * 10, base - 9), (cx + sgn * 14, base - 6),
                                               (cx + sgn * 19, base - 2), (cx + sgn * 11, base - 3)])
        pygame.draw.line(s, PAL["wood_l"] if sgn < 0 else PAL["wood"], (cx + sgn * 9, base - 10),
                         (cx + sgn * 16, base - 3), 1)
    # two solid limbs reaching into the crown (wood stays steady)
    pygame.draw.line(s, PAL["ink"], (cx - 4, h - 66), (cx - 23, h - 80), 8)
    pygame.draw.line(s, PAL["wood_d"], (cx - 4, h - 66), (cx - 23, h - 80), 5)
    pygame.draw.line(s, PAL["ink"], (cx + 4, h - 66), (cx + 24, h - 80), 8)
    pygame.draw.line(s, PAL["wood_d"], (cx + 4, h - 66), (cx + 24, h - 80), 5)
    pygame.draw.line(s, PAL["wood"], (cx - 4, h - 68), (cx - 22, h - 82), 2)

    cols = _TREE_PALETTES[variant % 3]
    # multi-cluster crown: tiers 0-1 (back/shade), AO band, then tiers 2-4 (sun-lit crown)
    back = ((cx - 25, h - 66, 24), (cx + 25, h - 67, 24), (cx, h - 92, 27), (cx - 38, h - 78, 18),
            (cx + 39, h - 79, 18), (cx - 6, h - 76, 25), (cx + 14, h - 96, 21))
    front = ((cx - 27, h - 86, 21, 2), (cx + 29, h - 90, 21, 2), (cx - 10, h - 104, 22, 2),
             (cx + 13, h - 106, 21, 2), (cx - 38, h - 94, 15, 3), (cx - 20, h - 112, 16, 3),
             (cx + 4, h - 115, 17, 3), (cx + 20, h - 102, 15, 3), (cx - 4, h - 92, 19, 3),
             (cx - 29, h - 103, 11, 4), (cx - 8, h - 116, 11, 4), (cx + 9, h - 111, 10, 4))
    for i, (dx, dy, r) in enumerate(back):
        _leaf_clump(s, dx, dy, r, _tier_cols(cols, i % 2), rng)
    # dark lower-edge ambient occlusion where the crown overhangs the trunk
    pygame.draw.ellipse(s, cols[0] + (168,), (cx - 35, h - 62, 70, 18))
    pygame.draw.ellipse(s, cols[0] + (120,), (cx - 24, h - 57, 48, 11))
    for dx, dy, r, tier in front:
        jx = sway if tier >= 4 else 0
        _leaf_clump(s, dx + jx, dy, r, _tier_cols(cols, tier), rng)
    # dangling sprigs and golden leaf flecks on the shaded lower fringe
    for _ in range(7 + variant * 2):
        vx = cx + rng.randrange(-36, 37) + sway
        vy = h - 64 + rng.randrange(-8, 10)
        ln = rng.randrange(6, 15)
        for i in range(ln):
            if i % 3 != 2:
                col = cols[4] if (i + rng.randrange(2)) % 5 == 0 else (cols[2] if i % 2 else cols[3])
                pygame.draw.rect(s, col, (int(vx + math.sin(i * 0.9) * 1.5), int(vy + i), 2, 2))
    return s


def _tree_willow(variant, frame):
    rng = _rng("tree_willow", variant)
    w, h = 108, 136
    s = surface(w, h)
    cx = w // 2
    base = h - 5
    sway = (0, 0.38, 0, -0.38)[frame % 4]
    pygame.draw.ellipse(s, (4, 8, 12, 50), (cx - 48, base - 10, 96, 14))
    pygame.draw.ellipse(s, (4, 8, 12, 94), (cx - 34, base - 13, 68, 15))
    # leaning mossy trunk
    outer = [(cx - 13, base - 1), (cx - 24, base), (cx - 11, base - 10), (cx - 5, base - 32),
             (cx - 9, h - 62), (cx - 11, h - 78), (cx + 7, h - 78), (cx + 6, h - 60),
             (cx + 3, base - 32), (cx + 10, base - 9), (cx + 23, base), (cx + 13, base - 1)]
    pygame.draw.polygon(s, PAL["ink"], outer)
    trunk = [(cx - 9, base - 2), (cx - 18, base - 1), (cx - 9, base - 8), (cx - 3, base - 32),
             (cx - 7, h - 62), (cx - 9, h - 77), (cx + 5, h - 77), (cx + 4, h - 60),
             (cx + 1, base - 32), (cx + 8, base - 8), (cx + 18, base - 1), (cx + 9, base - 2)]
    pygame.draw.polygon(s, (54, 46, 34), trunk)
    pygame.draw.polygon(s, (86, 72, 48), [(cx - 8, base - 3), (cx - 15, base - 1), (cx - 8, base - 8),
                                           (cx - 2, base - 32), (cx - 5, h - 62), (cx - 8, h - 77),
                                           (cx - 2, h - 77), (cx, h - 60), (cx, base - 6)])
    pygame.draw.line(s, (132, 112, 68), (cx - 6, base - 9), (cx - 1, base - 31), 2)
    # gnarled root flares
    for sgn in (-1, 1):
        pts = [(cx + sgn * 8, base - 12), (cx + sgn * 15, base - 7), (cx + sgn * 24, base - 1),
               (cx + sgn * 11, base - 2), (cx + sgn * 6, base - 7)]
        pygame.draw.polygon(s, PAL["ink"], pts)
        pygame.draw.polygon(s, (80, 68, 48), [(cx + sgn * 9, base - 9), (cx + sgn * 14, base - 6),
                                               (cx + sgn * 20, base - 2), (cx + sgn * 11, base - 3)])
    # moss patches creeping up the bark
    for _ in range(12):
        mx = cx + rng.randrange(-7, 8)
        my = rng.randrange(h - 54, base - 8)
        pygame.draw.rect(s, rng.choice((PAL["moss_d"], PAL["moss"], PAL["emerald_l"])), (mx, my, 3, 2))
    # branches arch outward (solid wood stays steady)
    pygame.draw.line(s, PAL["ink"], (cx, h - 74), (cx - 28, h - 94), 8)
    pygame.draw.line(s, (72, 62, 42), (cx, h - 74), (cx - 28, h - 94), 5)
    pygame.draw.line(s, PAL["ink"], (cx + 2, h - 74), (cx + 29, h - 92), 8)
    pygame.draw.line(s, (72, 62, 42), (cx + 2, h - 74), (cx + 29, h - 92), 5)
    # olive / emerald crown, tiered
    cols = ((16, 36, 28), (28, 58, 40), (48, 88, 52), (88, 130, 70), (170, 184, 96)) if variant != 2 else \
           ((10, 34, 34), (18, 54, 52), (30, 82, 72), (62, 118, 92), (140, 172, 108))
    back = ((cx - 22, h - 78, 25), (cx + 22, h - 78, 25), (cx, h - 102, 27), (cx - 39, h - 88, 18),
            (cx + 39, h - 88, 18), (cx - 8, h - 90, 22), (cx + 12, h - 95, 21))
    front = ((cx - 27, h - 98, 20, 2), (cx + 28, h - 99, 20, 2), (cx - 8, h - 112, 19, 3),
             (cx + 10, h - 114, 20, 3), (cx + 1, h - 102, 17, 3), (cx - 30, h - 108, 13, 4),
             (cx - 7, h - 118, 12, 4), (cx + 15, h - 112, 11, 4))
    for i, (dx, dy, r) in enumerate(back):
        _leaf_clump(s, dx, dy, r, _tier_cols(cols, i % 2), rng)
    pygame.draw.ellipse(s, cols[0] + (150,), (cx - 38, h - 74, 76, 17))
    for dx, dy, r, tier in front:
        jx = round(sway) if tier >= 4 else 0
        _leaf_clump(s, dx + jx, dy, r, _tier_cols(cols, tier), rng)
    # long drooping willow curtains (soft, slow breeze sway)
    strands = 28
    for i in range(strands):
        t = (i + 0.5) / strands
        side = (t - 0.5) * 2.0
        root_x = cx + side * 43
        root_y = h - 100 + (abs(side) ** 1.4) * 24 + rng.randrange(0, 8)
        length = int(30 + (1.0 - abs(side)) * 26 + rng.randrange(0, 16))
        drift = side * 4.0 + sway * (1.2 + abs(side) * 0.5)
        for j in range(length):
            if j % 2 == 0 or (j % 5 == 0):
                u = j / float(max(1, length - 1))
                px_ = root_x + drift * u + math.sin(j * 0.34 + i * 1.7 + sway * 1.0) * 0.6
                py_ = root_y + j
                k = j / float(length)
                col = cols[2] if k < 0.5 else (cols[3] if k < 0.82 else cols[4])
                if k > 0.4 and (i + j) % 7 == 0:
                    col = cols[4]
                pygame.draw.rect(s, col, (int(px_), int(py_), 2, 2))
                if j % 6 == 0:
                    pygame.draw.rect(s, cols[1], (int(px_) + 2, int(py_) + 1, 1, 2))
    # glints of gold among the hanging leaves
    for _ in range(5 + variant):
        gx = cx + rng.randrange(-34, 35) + round(sway)
        gy = h - 62 + rng.randrange(-28, 14)
        pygame.draw.rect(s, (236, 214, 130), (gx, gy, 2, 2))
    return s


def _tree_pine(variant, frame):
    rng = _rng("tree_pine", variant)
    w, h = 80, 136
    s = surface(w, h)
    cx = w // 2
    base = h - 5
    pine_sway = (0, 1, 0, -1)[frame % 4]
    pygame.draw.ellipse(s, (4, 8, 12, 50), (cx - 30, base - 10, 60, 13))
    pygame.draw.ellipse(s, (4, 8, 12, 96), (cx - 21, base - 13, 42, 13))
    # tapered flared trunk
    outer = [(cx - 9, base - 1), (cx - 17, base), (cx - 8, base - 9), (cx - 5, base - 28),
             (cx + 5, base - 28), (cx + 8, base - 9), (cx + 17, base), (cx + 9, base - 1)]
    pygame.draw.polygon(s, PAL["ink"], outer)
    pygame.draw.polygon(s, PAL["wood_d"], [(cx - 6, base - 2), (cx - 13, base - 1), (cx - 6, base - 8),
                                           (cx - 3, base - 28), (cx + 3, base - 28), (cx + 3, base - 6)])
    pygame.draw.polygon(s, PAL["wood"], [(cx - 5, base - 3), (cx - 11, base - 1), (cx - 5, base - 8),
                                         (cx - 2, base - 28), (cx + 1, base - 28), (cx, base - 6)])
    pygame.draw.line(s, PAL["wood_l"], (cx - 4, base - 10), (cx - 2, base - 27), 2)
    for sgn in (-1, 1):
        pygame.draw.polygon(s, PAL["ink"], [(cx + sgn * 5, base - 8), (cx + sgn * 12, base - 2),
                                            (cx + sgn * 17, base), (cx + sgn * 7, base - 1)])
    # four-hue conifer palette (deep shadow, shade, body, sun-lit, gold tips)
    cols = (
        ((8, 28, 34), (14, 46, 48), (24, 72, 60), (42, 104, 76), (116, 152, 96)),
        ((12, 30, 28), (22, 50, 38), (38, 76, 48), (66, 108, 62), (156, 170, 92)),
        ((8, 26, 40), (14, 44, 58), (24, 70, 82), (46, 102, 104), (122, 166, 150)),
    )[variant % 3]
    tiers = ((h - 119, 12), (h - 105, 21), (h - 89, 30), (h - 71, 39), (h - 52, 47), (h - 33, 56))
    for i, (tip_y, ww) in enumerate(tiers):
        sway = pine_sway if i <= 1 else 0
        top = (cx + sway, tip_y)
        left = (cx - ww // 2, tip_y + 36)
        right = (cx + ww // 2, tip_y + 36)
        # ragged drooping lower fringe
        pts = [top, (cx + ww // 4, tip_y + 24), (cx + ww // 2, tip_y + 36), (cx + ww // 3, tip_y + 32),
               (cx + ww // 6, tip_y + 39), (cx + 2, tip_y + 34), (cx - ww // 6, tip_y + 39),
               (cx - ww // 3, tip_y + 32), (cx - ww // 2, tip_y + 36), (cx - ww // 3, tip_y + 21),
               (cx - ww // 8, tip_y + 10)]
        pygame.draw.polygon(s, PAL["ink"], pts)
        inner = [(cx + sway, tip_y + 2), (cx + ww // 2 - 3, tip_y + 34), (cx + ww // 4, tip_y + 27),
                 (cx + ww // 8, tip_y + 33), (cx + 1, tip_y + 29), (cx - ww // 8, tip_y + 33),
                 (cx - ww // 4, tip_y + 26), (cx - ww // 2 + 3, tip_y + 34), (cx - ww // 4, tip_y + 21),
                 (cx - ww // 9, tip_y + 12)]
        pygame.draw.polygon(s, cols[2], inner)
        # right/bottom shaded face
        shade = [(cx + sway, tip_y + 3), (cx + ww // 2 - 3, tip_y + 34), (cx + ww // 4, tip_y + 27),
                 (cx + ww // 8, tip_y + 33), (cx + 2, tip_y + 28), (cx + 2, tip_y + 12)]
        pygame.draw.polygon(s, cols[1], shade)
        # top-left sun-lit facets
        lit = [(cx + sway, tip_y + 2), (cx - ww // 4 + 1, tip_y + 22), (cx - ww // 8, tip_y + 15)]
        pygame.draw.polygon(s, cols[3], lit)
        pygame.draw.line(s, cols[4], (cx + sway, tip_y + 3), (cx - ww // 5, tip_y + 20), 1)
        # needle dabs with gold tips along the lit edge
        for _ in range(5 + (i // 2)):
            fx = cx + rng.randrange(-ww // 3, ww // 5)
            fy = tip_y + rng.randrange(12, 30)
            if fx < cx:
                pygame.draw.line(s, rng.choice((cols[3], cols[4], cols[2])), (fx, fy), (fx - 3, fy + 4), 1)
            else:
                pygame.draw.line(s, rng.choice((cols[0], cols[1])), (fx, fy), (fx + 2, fy + 4), 1)
        # shadows cast by the tier above onto the next tier's upper body
        if i > 0:
            pygame.draw.line(s, cols[0], (cx - ww // 3, tip_y + 8), (cx + ww // 4, tip_y + 10), 2)
    return s


def _tree_dead(variant, frame):
    rng = _rng("tree_dead", variant)
    w, h = 74, 112
    s = surface(w, h)
    cx = w // 2
    base = h - 5
    sway = 0  # rigid deadwood: no sway
    pygame.draw.ellipse(s, (4, 8, 12, 50), (cx - 30, base - 10, 60, 13))
    pygame.draw.ellipse(s, (4, 8, 12, 86), (cx - 21, base - 13, 42, 12))
    wood_d, wood, wood_l, hl = (42, 34, 36), (74, 60, 54), (112, 92, 78), (156, 132, 108)
    # gnarled, flared stump
    outer = [(cx - 10, base - 1), (cx - 23, base), (cx - 12, base - 9), (cx - 7, base - 24),
             (cx - 9, h - 46), (cx + 7, h - 46), (cx + 6, base - 24), (cx + 11, base - 9),
             (cx + 22, base), (cx + 10, base - 1)]
    pygame.draw.polygon(s, PAL["ink"], outer)
    trunk = [(cx - 7, base - 2), (cx - 18, base - 1), (cx - 10, base - 8), (cx - 4, base - 24),
             (cx - 6, h - 45), (cx + 5, h - 45), (cx + 4, base - 24), (cx + 8, base - 8),
             (cx + 17, base - 1), (cx + 8, base - 2)]
    pygame.draw.polygon(s, wood_d, trunk)
    pygame.draw.polygon(s, wood, [(cx - 6, base - 3), (cx - 14, base - 1), (cx - 8, base - 8),
                                  (cx - 2, base - 24), (cx - 4, h - 45), (cx + 1, h - 45),
                                  (cx + 1, base - 8)])
    pygame.draw.line(s, wood_l, (cx - 5, base - 10), (cx - 1, base - 25), 2)
    pygame.draw.line(s, hl, (cx - 4, base - 12), (cx - 2, base - 23), 1)
    for sgn in (-1, 1):
        pygame.draw.polygon(s, PAL["ink"], [(cx + sgn * 6, base - 9), (cx + sgn * 14, base - 3),
                                            (cx + sgn * 22, base), (cx + sgn * 8, base - 1)])
    # twisted bare branches: dark silhouette stroke, lit body, top-left highlight
    branches = (
        ((cx, h - 44), (cx - 16 + sway, h - 64), 9),
        ((cx + 1, h - 46), (cx + 18 + sway, h - 66), 8),
        ((cx - 2, h - 48), (cx - 3 + sway, h - 92), 7),
        ((cx - 14 + sway, h - 63), (cx - 27 + sway, h - 83), 5),
        ((cx - 26 + sway, h - 82), (cx - 22 + sway, h - 97), 3),
        ((cx + 17 + sway, h - 65), (cx + 29 + sway, h - 82), 5),
        ((cx + 28 + sway, h - 81), (cx + 23 + sway, h - 96), 3),
        ((cx - 3 + sway, h - 90), (cx + 5 + sway * 2, h - 103), 3),
        ((cx - 3 + sway, h - 84), (cx - 11 + sway * 2, h - 101), 3),
        ((cx + 10 + sway, h - 60), (cx + 12 + sway, h - 81), 3),
    )
    for (x0, y0), (x1, y1), wd in branches:
        pygame.draw.line(s, PAL["ink"], (x0, y0), (x1, y1), wd + 2)
        pygame.draw.line(s, wood_d, (x0, y0), (x1, y1), wd)
        if wd >= 5:
            pygame.draw.line(s, wood, (x0 - 1, y0 - 1), (x1 - 1, y1), max(2, wd - 4))
            pygame.draw.line(s, wood_l, (x0 - wd * 0.25, y0 - 1), (x1 - wd * 0.25, y1), 1)
        else:
            pygame.draw.line(s, wood_l, (x0 - 1, y0 - 1), (x1 - 1, y1), 1)
    # knots and weathered cracks
    for _ in range(4):
        kx = cx + rng.randrange(-5, 6)
        ky = rng.randrange(h - 42, base - 8)
        pygame.draw.circle(s, PAL["ink"], (kx, ky), 2, 1)
        pygame.draw.rect(s, wood_l, (kx - 1, ky - 1, 1, 1))
    # last few amber/rust leaves clinging on
    for _ in range(7 + variant * 2):
        lx = cx + rng.randrange(-30, 31) + sway
        ly = rng.randrange(8, h - 34)
        pygame.draw.rect(s, rng.choice((PAL["amber_d"], PAL["rust"], PAL["gold_d"], PAL["gold"])), (lx, ly, 3, 2))
    return s




# ----------------------------------------------------------------------------- Maniac wasteland props (bones, ash deadwood, debris)
# Weathered ivory-ash bone palette (#d8d0bc - #b5ab96)
_BONE_HI = (216, 208, 188)   # #d8d0bc
_BONE_MID = (199, 190, 169)  # #c7bea9
_BONE_SH = (181, 171, 150)   # #b5ab96
_BONE_DK = (128, 118, 99)    # deep crevice / dirt stain
_ASH_W0 = (38, 33, 32)       # dark ash bark shadow
_ASH_W1 = (68, 60, 56)       # rotten ash wood
_ASH_W2 = (102, 92, 84)      # weathered ash bark
_ASH_W3 = (138, 126, 114)    # dry edge highlight


def _maybe_flip(s, do_flip):
    return pygame.transform.flip(s, True, False) if do_flip else s


def _tree_dead_ash(variant, frame):
    """Bleak ash-grey/rotten-wood dead tree with sharp broken branches and drop shadow."""
    v = int(variant) % 4
    rng = _rng("tree_dead_ash", v)
    heights = (108, 96, 116, 90)
    widths = (76, 68, 78, 66)
    w, h = widths[v], heights[v]
    s = surface(w, h)
    cx = w // 2
    base = h - 5
    sway = 0  # rigid deadwood: no sway

    # Ground shadow (layered soft ellipse)
    pygame.draw.ellipse(s, (4, 8, 12, 54), (cx - 28, base - 9, 56, 12))
    pygame.draw.ellipse(s, (4, 8, 12, 96), (cx - 19, base - 12, 38, 11))

    # Gnarled flared trunk with slight lean per variant
    lean = (0, -3, 2, -2)[v]
    top_y = h - (44 + (v % 2) * 6)
    outer = [
        (cx - 10, base - 1), (cx - 21, base), (cx - 11, base - 9),
        (cx - 7 + lean // 2, base - 24), (cx - 8 + lean, top_y),
        (cx + 6 + lean, top_y), (cx + 6 + lean // 2, base - 24),
        (cx + 10, base - 9), (cx + 20, base), (cx + 9, base - 1),
    ]
    pygame.draw.polygon(s, PAL["ink"], outer)
    trunk = [
        (cx - 8, base - 2), (cx - 16, base - 1), (cx - 9, base - 8),
        (cx - 5 + lean // 2, base - 24), (cx - 6 + lean, top_y + 1),
        (cx + 4 + lean, top_y + 1), (cx + 4 + lean // 2, base - 24),
        (cx + 8, base - 8), (cx + 16, base - 1), (cx + 7, base - 2),
    ]
    pygame.draw.polygon(s, _ASH_W0, trunk)
    pygame.draw.polygon(s, _ASH_W1, [
        (cx - 7, base - 3), (cx - 13, base - 1), (cx - 7, base - 8),
        (cx - 3 + lean // 2, base - 24), (cx - 4 + lean, top_y + 2),
        (cx + 1 + lean, top_y + 2), (cx + 1, base - 8),
    ])
    pygame.draw.line(s, _ASH_W2, (cx - 5, base - 9), (cx - 2 + lean, top_y + 4), 2)
    pygame.draw.line(s, _ASH_W3, (cx - 4, base - 12), (cx - 2 + lean, top_y + 8), 1)
    # Roots gripping ground
    for sgn in (-1, 1):
        pygame.draw.polygon(s, PAL["ink"], [
            (cx + sgn * 6, base - 8), (cx + sgn * 14, base - 3),
            (cx + sgn * 21, base), (cx + sgn * 8, base - 1),
        ])
        pygame.draw.line(s, _ASH_W1, (cx + sgn * 7, base - 6), (cx + sgn * 16, base - 1), 2)

    # Sharp jagged broken branches (distinct silhouette per variant)
    tx, ty = cx + lean, top_y + 2
    if v == 0:
        branches = (
            ((tx, ty + 2), (tx - 15 + sway, ty - 18), 8),
            ((tx + 1, ty), (tx + 17 + sway, ty - 20), 7),
            ((tx - 2, ty - 2), (tx - 4 + sway, ty - 44), 6),
            ((tx - 14 + sway, ty - 17), (tx - 28 + sway, ty - 34), 4),
            ((tx - 27 + sway, ty - 33), (tx - 22 + sway, ty - 46), 2),
            ((tx + 16 + sway, ty - 19), (tx + 28 + sway, ty - 36), 4),
            ((tx + 27 + sway, ty - 35), (tx + 21 + sway, ty - 49), 2),
            ((tx - 4 + sway, ty - 42), (tx + 6 + sway, ty - 56), 2),
            ((tx - 4 + sway, ty - 34), (tx - 12 + sway, ty - 52), 2),
            ((tx + 9 + sway, ty - 12), (tx + 13 + sway, ty - 30), 2),
        )
    elif v == 1:
        # Leaning twin-fork dead tree
        branches = (
            ((tx, ty + 4), (tx - 18 + sway, ty - 16), 8),
            ((tx, ty + 2), (tx + 14 + sway, ty - 26), 7),
            ((tx - 16 + sway, ty - 14), (tx - 24 + sway, ty - 36), 4),
            ((tx - 23 + sway, ty - 34), (tx - 14 + sway, ty - 44), 2),
            ((tx + 13 + sway, ty - 24), (tx + 22 + sway, ty - 40), 4),
            ((tx + 13 + sway, ty - 24), (tx + 4 + sway, ty - 46), 3),
            ((tx - 8 + sway, ty - 6), (tx - 24 + sway, ty - 12), 3),
        )
    elif v == 2:
        # Tall stark spire with jagged snapped arms
        branches = (
            ((tx - 1, ty + 2), (tx - 3 + sway, ty - 52), 7),
            ((tx - 2 + sway, ty - 18), (tx - 22 + sway, ty - 34), 5),
            ((tx - 20 + sway, ty - 33), (tx - 30 + sway, ty - 44), 3),
            ((tx - 1 + sway, ty - 24), (tx + 20 + sway, ty - 40), 5),
            ((tx + 19 + sway, ty - 39), (tx + 28 + sway, ty - 52), 3),
            ((tx - 2 + sway, ty - 42), (tx - 14 + sway, ty - 60), 3),
            ((tx - 2 + sway, ty - 48), (tx + 8 + sway, ty - 65), 2),
            ((tx + 10 + sway, ty - 32), (tx + 12 + sway, ty - 46), 2),
        )
    else:
        # Short gnarled splintered hulk
        branches = (
            ((tx, ty + 4), (tx - 19 + sway, ty - 12), 7),
            ((tx + 1, ty + 2), (tx + 18 + sway, ty - 14), 6),
            ((tx - 1, ty), (tx - 2 + sway, ty - 28), 6),
            ((tx - 17 + sway, ty - 11), (tx - 25 + sway, ty - 28), 3),
            ((tx + 16 + sway, ty - 13), (tx + 24 + sway, ty - 30), 3),
            ((tx - 2 + sway, ty - 24), (tx + 9 + sway, ty - 36), 3),
            ((tx - 2 + sway, ty - 26), (tx - 10 + sway, ty - 35), 2),
        )

    for (x0, y0), (x1, y1), wd in branches:
        pygame.draw.line(s, PAL["ink"], (x0, y0), (x1, y1), wd + 2)
        pygame.draw.line(s, _ASH_W0, (x0, y0), (x1, y1), wd)
        if wd >= 5:
            pygame.draw.line(s, _ASH_W1, (x0 - 1, y0 - 1), (x1 - 1, y1), max(2, wd - 3))
            pygame.draw.line(s, _ASH_W2, (x0 - wd * 0.25, y0 - 1), (x1 - wd * 0.25, y1), 1)
        else:
            pygame.draw.line(s, _ASH_W2, (x0 - 1, y0 - 1), (x1 - 1, y1), 1)
        # Sharp splintered tip dot
        pygame.draw.rect(s, _ASH_W3, (int(x1), int(y1), 2, 2))

    # Rotten bark cracks & hollow knot
    for _ in range(4):
        kx = cx + rng.randrange(-5, 6)
        ky = rng.randrange(top_y + 4, base - 7)
        pygame.draw.line(s, PAL["ink"], (kx, ky), (kx, ky + rng.randrange(3, 7)), 1)
        pygame.draw.rect(s, _ASH_W3, (kx - 1, ky, 1, 1))
    if v in (0, 3):
        pygame.draw.ellipse(s, PAL["ink"], (cx - 4, base - 22, 6, 8))
        pygame.draw.ellipse(s, (24, 20, 20), (cx - 3, base - 21, 4, 6))

    # Subtle ash moss flecks at base roots (no warm leaves)
    for _ in range(3):
        ax_ = cx + rng.randrange(-14, 15)
        ay_ = base - rng.randrange(2, 6)
        pygame.draw.rect(s, _BONE_SH if rng.random() < 0.2 else (78, 76, 68), (ax_, ay_, 2, 1))

    return _maybe_flip(s, v in (1, 3))


def _bone_pile(variant):
    """Scattered heap of weathered dry bones with optional cracked skull."""
    v = int(variant) % 4
    w, h = (38, 22) if v != 1 else (44, 24)
    s = surface(w, h)
    cx, by = w // 2, h - 5
    rng = _rng("bone_pile", v)
    # Soft ash-dirt shadow underneath
    pygame.draw.ellipse(s, (6, 8, 12, 82), (cx - w // 2 + 4, by - 5, w - 8, 9))
    pygame.draw.ellipse(s, (42, 38, 34, 70), (cx - w // 2 + 7, by - 4, w - 14, 6))

    def _femur(x0, y0, x1, y1, thick=3):
        pygame.draw.line(s, PAL["ink"], (x0, y0), (x1, y1), thick + 2)
        pygame.draw.line(s, _BONE_SH, (x0, y0), (x1, y1), thick)
        pygame.draw.line(s, _BONE_HI, (x0, y0 - 1), (x1, y1 - 1), max(1, thick - 2))
        for ex, ey in ((x0, y0), (x1, y1)):
            pygame.draw.circle(s, PAL["ink"], (ex, ey), 3)
            pygame.draw.circle(s, _BONE_MID, (ex, ey), 2)
            pygame.draw.rect(s, _BONE_HI, (ex - 1, ey - 1, 2, 1))

    # Layered crossed bones
    _femur(cx - 12, by - 2, cx + 10, by - 6, 3)
    _femur(cx - 8, by - 7, cx + 13, by - 1, 3)
    if v in (1, 2):
        _femur(cx - 16, by - 4, cx - 2, by - 10, 2)
        _femur(cx + 2, by - 9, cx + 16, by - 3, 2)
    else:
        _femur(cx - 5, by - 10, cx + 9, by - 3, 2)

    # Extra curved rib fragments
    for _ in range(2 + (v % 2)):
        rx = cx + rng.randrange(-10, 9)
        ry = by - rng.randrange(3, 10)
        pygame.draw.arc(s, PAL["ink"], (rx - 5, ry - 4, 10, 8), 0.2, 2.7, 2)
        pygame.draw.arc(s, _BONE_HI, (rx - 4, ry - 4, 8, 6), 0.2, 2.7, 1)

    # Small skull resting atop pile on variants 0 and 2
    if v in (0, 2):
        sx, sy = cx + (-2 if v == 0 else 4), by - 10
        pygame.draw.ellipse(s, PAL["ink"], (sx - 5, sy - 5, 11, 10))
        pygame.draw.ellipse(s, _BONE_SH, (sx - 4, sy - 4, 9, 8))
        pygame.draw.ellipse(s, _BONE_HI, (sx - 3, sy - 4, 6, 5))
        pygame.draw.rect(s, PAL["ink"], (sx - 3, sy - 1, 2, 2))
        pygame.draw.rect(s, PAL["ink"], (sx + 1, sy - 1, 2, 2))
        pygame.draw.rect(s, _BONE_DK, (sx - 1, sy + 1, 2, 1))

    # Stray pebbles / bone splinters
    for _ in range(5):
        px = cx + rng.randrange(-14, 15)
        py = by - rng.randrange(0, 6)
        pygame.draw.rect(s, rng.choice((_BONE_SH, _BONE_MID, _BONE_DK)), (px, py, 2, 1))
    return _maybe_flip(s, v == 3)


def _skull(variant):
    """Weathered human skull (0, 1) or horned beast skull (2, 3) resting on ash grass."""
    v = int(variant) % 4
    w, h = (24, 20) if v < 2 else (30, 22)
    s = surface(w, h)
    cx, by = w // 2, h - 5
    pygame.draw.ellipse(s, (6, 8, 12, 86), (cx - w // 2 + 4, by - 4, w - 8, 7))

    if v < 2:
        # Human skull, slightly sunk in dirt
        pygame.draw.ellipse(s, PAL["ink"], (cx - 6, by - 12, 12, 11))
        pygame.draw.rect(s, PAL["ink"], (cx - 4, by - 4, 8, 4))
        pygame.draw.ellipse(s, _BONE_SH, (cx - 5, by - 11, 10, 9))
        pygame.draw.ellipse(s, _BONE_MID, (cx - 5, by - 11, 9, 7))
        pygame.draw.ellipse(s, _BONE_HI, (cx - 4, by - 11, 6, 4))
        pygame.draw.rect(s, _BONE_SH, (cx - 3, by - 3, 6, 2))
        # Eye sockets & nose
        pygame.draw.rect(s, PAL["ink"], (cx - 3, by - 7, 2, 2))
        pygame.draw.rect(s, PAL["ink"], (cx + 1, by - 7, 2, 2))
        pygame.draw.rect(s, PAL["ink"], (cx, by - 5, 1, 2))
        # Weathering crack
        pygame.draw.line(s, _BONE_DK, (cx + 2, by - 11), (cx + 1, by - 8), 1)
    else:
        # Beast skull with curved horns
        for sgn in (-1, 1):
            pts = [(cx + sgn * 4, by - 9), (cx + sgn * 10, by - 13), (cx + sgn * 12, by - 16),
                   (cx + sgn * 9, by - 10), (cx + sgn * 5, by - 7)]
            pygame.draw.polygon(s, PAL["ink"], pts)
            pygame.draw.line(s, _BONE_SH, (cx + sgn * 5, by - 8), (cx + sgn * 11, by - 15), 2)
            pygame.draw.line(s, _BONE_HI, (cx + sgn * 5, by - 9), (cx + sgn * 10, by - 14), 1)
        snout = [(cx - 5, by - 10), (cx + 5, by - 10), (cx + 3, by - 2), (cx - 3, by - 2)]
        pygame.draw.polygon(s, PAL["ink"], snout)
        pygame.draw.polygon(s, _BONE_SH, [(cx - 4, by - 9), (cx + 4, by - 9), (cx + 2, by - 3), (cx - 2, by - 3)])
        pygame.draw.polygon(s, _BONE_HI, [(cx - 3, by - 9), (cx + 2, by - 9), (cx, by - 4), (cx - 2, by - 5)])
        pygame.draw.rect(s, PAL["ink"], (cx - 3, by - 7, 2, 2))
        pygame.draw.rect(s, PAL["ink"], (cx + 1, by - 7, 2, 2))
        pygame.draw.rect(s, _BONE_DK, (cx - 1, by - 4, 2, 1))

    return _maybe_flip(s, v in (1, 3))


def _ribcage(variant):
    """Protruding curved ribcage (0, 1) or fallen old warrior skeleton (2, 3)."""
    v = int(variant) % 4
    if v < 2:
        w, h = 40, 26
        s = surface(w, h)
        cx, by = w // 2, h - 5
        pygame.draw.ellipse(s, (6, 8, 12, 88), (cx - 16, by - 5, 32, 8))
        # Central spine embedded in dirt
        pygame.draw.line(s, PAL["ink"], (cx - 12, by - 2), (cx + 11, by - 5), 5)
        pygame.draw.line(s, _BONE_SH, (cx - 11, by - 2), (cx + 10, by - 5), 3)
        pygame.draw.line(s, _BONE_HI, (cx - 10, by - 3), (cx + 9, by - 6), 1)
        # 5 curved ribs arching upward
        for i in range(5):
            rx = cx - 9 + i * 4
            ry = by - 3 - (i // 2)
            rh = 11 + (2 if 1 <= i <= 3 else 0)
            pygame.draw.arc(s, PAL["ink"], (rx - 4, ry - rh, 9, rh + 3), 0.1, 2.5, 3)
            pygame.draw.arc(s, _BONE_MID, (rx - 3, ry - rh + 1, 7, rh + 1), 0.1, 2.5, 2)
            pygame.draw.arc(s, _BONE_HI, (rx - 3, ry - rh + 1, 6, rh - 1), 0.4, 2.2, 1)
        return _maybe_flip(s, v == 1)
    else:
        # Fallen warrior skeleton (skull + ribs + pelvis + limb bone)
        w, h = 46, 26
        s = surface(w, h)
        cx, by = w // 2, h - 5
        pygame.draw.ellipse(s, (6, 8, 12, 84), (cx - 19, by - 5, 38, 8))
        # Spine
        pygame.draw.line(s, PAL["ink"], (cx - 11, by - 4), (cx + 13, by - 2), 4)
        pygame.draw.line(s, _BONE_SH, (cx - 10, by - 4), (cx + 12, by - 2), 2)
        # Ribs
        for i in range(4):
            rx = cx - 7 + i * 4
            pygame.draw.arc(s, PAL["ink"], (rx - 3, by - 11, 7, 10), 0.2, 2.6, 2)
            pygame.draw.arc(s, _BONE_HI, (rx - 2, by - 10, 5, 8), 0.3, 2.4, 1)
        # Arm / leg bones splayed out
        pygame.draw.line(s, PAL["ink"], (cx - 5, by - 5), (cx - 12, by - 11), 3)
        pygame.draw.line(s, _BONE_MID, (cx - 5, by - 5), (cx - 12, by - 11), 1)
        pygame.draw.line(s, PAL["ink"], (cx + 12, by - 2), (cx + 20, by - 7), 3)
        pygame.draw.line(s, _BONE_MID, (cx + 12, by - 2), (cx + 20, by - 7), 1)
        # Skull at head end
        sx, sy = cx - 14, by - 6
        pygame.draw.ellipse(s, PAL["ink"], (sx - 5, sy - 5, 10, 9))
        pygame.draw.ellipse(s, _BONE_SH, (sx - 4, sy - 4, 8, 7))
        pygame.draw.ellipse(s, _BONE_HI, (sx - 3, sy - 4, 5, 4))
        pygame.draw.rect(s, PAL["ink"], (sx - 3, sy - 1, 2, 2))
        pygame.draw.rect(s, PAL["ink"], (sx + 1, sy - 1, 1, 2))
        return _maybe_flip(s, v == 3)


def _bone_shard(variant):
    """Small loose bone(s) scattered on grass for subtle depth."""
    v = int(variant) % 4
    w, h = 22, 14
    s = surface(w, h)
    cx, by = w // 2, h - 4
    pygame.draw.ellipse(s, (6, 8, 12, 62), (cx - 8, by - 3, 16, 5))
    if v == 0:
        pygame.draw.line(s, PAL["ink"], (cx - 7, by - 2), (cx + 7, by - 4), 4)
        pygame.draw.line(s, _BONE_SH, (cx - 6, by - 2), (cx + 6, by - 4), 2)
        pygame.draw.line(s, _BONE_HI, (cx - 6, by - 3), (cx + 6, by - 5), 1)
    elif v == 1:
        # Crossed small bones
        pygame.draw.line(s, PAL["ink"], (cx - 6, by - 1), (cx + 6, by - 6), 3)
        pygame.draw.line(s, _BONE_MID, (cx - 6, by - 1), (cx + 6, by - 6), 1)
        pygame.draw.line(s, PAL["ink"], (cx - 5, by - 6), (cx + 5, by - 1), 3)
        pygame.draw.line(s, _BONE_HI, (cx - 5, by - 6), (cx + 5, by - 1), 1)
    elif v == 2:
        # Tiny broken jaw / rib arc
        pygame.draw.arc(s, PAL["ink"], (cx - 6, by - 7, 12, 8), 0.1, 2.8, 3)
        pygame.draw.arc(s, _BONE_HI, (cx - 5, by - 6, 10, 6), 0.2, 2.6, 1)
    else:
        # Paired splinters
        pygame.draw.line(s, PAL["ink"], (cx - 7, by - 2), (cx - 1, by - 5), 3)
        pygame.draw.line(s, _BONE_HI, (cx - 7, by - 3), (cx - 1, by - 6), 1)
        pygame.draw.line(s, PAL["ink"], (cx + 2, by - 4), (cx + 8, by - 1), 3)
        pygame.draw.line(s, _BONE_SH, (cx + 2, by - 4), (cx + 8, by - 1), 1)
    return s


def _stump_dead(variant):
    """Hollow rotten ash tree stump with jagged rim and flared roots."""
    v = int(variant) % 4
    w, h = 34, 28
    s = surface(w, h)
    cx, by = w // 2, h - 5
    pygame.draw.ellipse(s, (4, 8, 12, 88), (cx - 14, by - 6, 28, 10))
    sh = 13 + (v % 2) * 3
    body = [
        (cx - 13, by), (cx - 9, by - 6), (cx - 8, by - sh),
        (cx - 3, by - sh - 2), (cx + 4, by - sh + 1), (cx + 8, by - sh - 1),
        (cx + 9, by - 6), (cx + 13, by),
    ]
    pygame.draw.polygon(s, PAL["ink"], body)
    pygame.draw.polygon(s, _ASH_W0, [
        (cx - 10, by - 1), (cx - 7, by - 6), (cx - 7, by - sh + 1),
        (cx + 7, by - sh + 1), (cx + 7, by - 6), (cx + 10, by - 1),
    ])
    pygame.draw.polygon(s, _ASH_W1, [
        (cx - 9, by - 1), (cx - 6, by - 6), (cx - 6, by - sh + 2),
        (cx + 2, by - sh + 2), (cx + 1, by - 1),
    ])
    # Cut top surface / hollow center
    pygame.draw.ellipse(s, PAL["ink"], (cx - 8, by - sh - 3, 16, 7))
    pygame.draw.ellipse(s, _ASH_W2, (cx - 7, by - sh - 2, 14, 5))
    pygame.draw.ellipse(s, (42, 34, 30), (cx - 4, by - sh - 1, 8, 3))
    pygame.draw.line(s, _ASH_W3, (cx - 5, by - 4), (cx - 5, by - sh + 4), 1)
    return _maybe_flip(s, v in (1, 3))


def _dead_branch(variant):
    """Fallen horizontal/angled dry crooked branch lying on the grass."""
    v = int(variant) % 4
    w, h = 44, 18
    s = surface(w, h)
    cx, by = w // 2, h - 5
    pygame.draw.ellipse(s, (4, 8, 12, 74), (cx - 18, by - 4, 36, 7))
    if v in (0, 2):
        pts = ((cx - 16, by - 2), (cx - 4, by - 4), (cx + 15, by - 2))
        fork = ((cx + 2, by - 3), (cx + 10, by - 9))
    else:
        pts = ((cx - 15, by - 5), (cx - 1, by - 2), (cx + 16, by - 4))
        fork = ((cx - 5, by - 3), (cx - 12, by - 9))
    pygame.draw.lines(s, PAL["ink"], False, pts, 6)
    pygame.draw.lines(s, _ASH_W0, False, pts, 4)
    pygame.draw.lines(s, _ASH_W2, False, [(x, y - 1) for x, y in pts], 2)
    pygame.draw.line(s, PAL["ink"], fork[0], fork[1], 4)
    pygame.draw.line(s, _ASH_W1, fork[0], fork[1], 2)
    pygame.draw.rect(s, _ASH_W3, (fork[1][0], fork[1][1], 2, 1))
    return _maybe_flip(s, v >= 2)


def _ash_tuft(variant):
    """Scorched/dry grass tuft (0, 1) or small cracked ash stone (2, 3)."""
    v = int(variant) % 4
    w, h = 24, 18
    s = surface(w, h)
    cx, by = w // 2, h - 4
    if v < 2:
        pygame.draw.ellipse(s, (6, 8, 10, 62), (cx - 8, by - 3, 16, 5))
        cols = ((44, 38, 34), (72, 62, 52), (104, 90, 74)) if v == 0 else ((36, 32, 30), (64, 56, 48), (92, 82, 68))
        blades = ((-7, -6), (-4, -10), (-1, -11), (2, -9), (5, -10), (7, -6))
        for dx, dy in blades:
            pygame.draw.line(s, cols[0], (cx + dx // 2, by), (cx + dx, by + dy), 3)
            pygame.draw.line(s, cols[1], (cx + dx // 2, by), (cx + dx, by + dy), 2)
            pygame.draw.rect(s, cols[2], (cx + dx, by + dy, 1, 2))
    else:
        pygame.draw.ellipse(s, (4, 8, 12, 72), (cx - 8, by - 3, 16, 6))
        poly = [(cx - 7, by), (cx - 6, by - 6), (cx - 1, by - 8), (cx + 5, by - 5), (cx + 7, by)]
        pygame.draw.polygon(s, PAL["ink"], poly)
        pygame.draw.polygon(s, (62, 58, 56), [(cx - 6, by - 1), (cx - 5, by - 5), (cx - 1, by - 7), (cx + 4, by - 4), (cx + 6, by - 1)])
        pygame.draw.line(s, (108, 102, 96), (cx - 4, by - 5), (cx, by - 6), 1)
        pygame.draw.line(s, PAL["ink"], (cx - 1, by - 6), (cx + 1, by - 2), 1)
        if v == 3:
            pygame.draw.ellipse(s, PAL["ink"], (cx + 5, by - 3, 5, 4))
            pygame.draw.ellipse(s, (78, 74, 70), (cx + 6, by - 2, 3, 2))
    return s


def _bush(variant, frame, big=False):
    rng = _rng("bush", variant, big)
    w, h = (58, 46) if big else (46, 38)
    s = surface(w, h)
    cx = w // 2
    sway = 0
    # Two-layer base contact shadow for stronger grounding on new terrain tiles
    pygame.draw.ellipse(s, (4, 8, 12, 62), (cx - w // 3 - 2, h - 10, 2 * w // 3 + 4, 10))
    pygame.draw.ellipse(s, (4, 8, 12, 112), (cx - w // 3 + 2, h - 9, 2 * w // 3 - 4, 7))
    cols = (((10, 32, 28), (18, 52, 42), (34, 84, 58), (68, 126, 76), (142, 180, 100)),
            ((14, 34, 26), (28, 56, 36), (52, 92, 52), (92, 132, 66), (172, 188, 96)),
            ((8, 30, 38), (16, 52, 58), (30, 84, 86), (62, 122, 108), (132, 172, 138)))[variant % 3]
    for dx, dy, r, tier in ((-10, -10, 11, 1), (10, -10, 11, 1), (0, -18, 13, 2), (-5, -9, 10, 2),
                            (6, -8, 9, 3), (-13, -17, 8, 3), (12, -18, 8, 3)):
        _leaf_clump(s, cx + dx + (sway if tier >= 3 else 0), h - 8 + dy, r * (1.15 if big else 1.0),
                    _tier_cols(cols, tier), rng)
    # Subtle sunlit crown tips using PAL tones (no extra surfaces)
    tip_col = (PAL["leaf_l"], PAL["grass_l"], PAL["emerald_l"])[variant % 3]
    for tx_off, ty_off in ((-9, -24), (-2, -28), (5, -26), (-14, -21), (10, -21)):
        px_t, py_t = cx + tx_off + rng.randrange(-1, 2), h - 8 + ty_off + rng.randrange(-1, 2)
        if 1 <= px_t < w - 2 and 1 <= py_t < h - 2:
            pygame.draw.rect(s, tip_col, (px_t, py_t, 2, 1))
    if variant == 2:
        for _ in range(8):
            fx, fy = cx + rng.randrange(-15, 16), h - 8 + rng.randrange(-26, -4)
            pygame.draw.rect(s, PAL["crimson"] if rng.random() < 0.5 else PAL["gold_l"], (fx, fy, 2, 2))
    elif variant == 1:
        for _ in range(6):
            fx, fy = cx + rng.randrange(-14, 15), h - 8 + rng.randrange(-24, -4)
            pygame.draw.rect(s, PAL["white"] if rng.random() < 0.5 else PAL["purple_l"], (fx, fy, 2, 2))
    return s


def _rock(variant):
    """Faceted boulder with crisp dark outline, sun-lit top-left facets, cracks and a moss cap."""
    rng = _rng("rock", variant)
    w, h = 54, 44
    s = surface(w, h)
    cx = w // 2
    base = h - 5
    pygame.draw.ellipse(s, (4, 8, 12, 54), (cx - 26, base - 9, 52, 12))
    pygame.draw.ellipse(s, (4, 8, 12, 104), (cx - 20, base - 11, 40, 11))
    stone_d, stone, stone_l, hl = PAL["stone_d"], PAL["stone"], PAL["stone_l"], PAL["stone_hl"]
    slate_d, slate_l = PAL["slate_d"], PAL["slate_l"]
    # silhouette + interior facets differ per variant: rounded boulder, jagged spire, layered slab
    outlines = (
        [(cx - 23, base), (cx - 25, base - 12), (cx - 17, base - 27), (cx - 4, base - 34),
         (cx + 10, base - 31), (cx + 22, base - 17), (cx + 23, base - 3), (cx + 17, base)],
        [(cx - 22, base), (cx - 24, base - 10), (cx - 14, base - 24), (cx - 5, base - 38),
         (cx + 3, base - 28), (cx + 14, base - 26), (cx + 23, base - 11), (cx + 21, base - 2), (cx + 12, base)],
        [(cx - 24, base), (cx - 26, base - 11), (cx - 16, base - 23), (cx - 2, base - 29),
         (cx + 13, base - 25), (cx + 25, base - 15), (cx + 23, base - 3), (cx + 15, base)],
    )
    pts = outlines[variant % 3]
    # outline: ink expanded silhouette (draw thick line outline + filled polygon)
    pygame.draw.polygon(s, PAL["ink"], pts)
    inset = [(cx + (px - cx) * 0.90, base + (py - base) * 0.87) for px, py in pts]
    pygame.draw.polygon(s, stone_d, inset)
    top_y = min(p[1] for p in inset)
    left_x = min(p[0] for p in inset)
    right_x = max(p[0] for p in inset)
    # broad sun-lit top-left plane
    plane_hi = [(cx - 20, base - 12), (cx - 15, base - 24), (cx - 4, base - 31), (cx + 5, base - 29),
                (cx - 3, base - 22), (cx - 9, base - 11)]
    plane_hi = [(max(left_x + 1, px), max(top_y + 1, py)) for px, py in plane_hi]
    pygame.draw.polygon(s, stone, plane_hi)
    # bright top-left facet
    hi = [(cx - 16, base - 22), (cx - 5, base - 32), (cx + 2, base - 29), (cx - 6, base - 22), (cx - 11, base - 14)]
    hi = [(max(left_x + 1, px), max(top_y + 1, py)) for px, py in hi]
    pygame.draw.polygon(s, stone_l, hi)
    # top specular ridge
    ridge = [(cx - 15, base - 24), (cx - 4, base - 33), (cx + 1, base - 31)]
    ridge = [(max(left_x + 1, px), max(top_y + 1, py)) for px, py in ridge]
    pygame.draw.lines(s, hl, False, [(int(a), int(b)) for a, b in ridge], 2)
    # right-hand shaded plane + deep shadow wedge at the base
    shade = [(cx + 2, base - 29), (cx + 14, base - 25), (cx + 22, base - 15), (cx + 19, base - 3),
             (cx + 7, base - 4), (cx + 6, base - 18)]
    pygame.draw.polygon(s, _mix(stone_d, slate_d, 0.55), shade)
    pygame.draw.polygon(s, slate_d, [(cx + 6, base - 9), (cx + 20, base - 6), (cx + 17, base - 1),
                                     (cx + 2, base - 2), (cx - 8, base - 5)])
    # secondary facet planes
    pygame.draw.polygon(s, _mix(stone, stone_l, 0.45), [(cx - 9, base - 12), (cx - 1, base - 20), (cx + 6, base - 17),
                                                        (cx + 3, base - 7), (cx - 6, base - 6)])
    pygame.draw.line(s, slate_l, (cx - 9, base - 12), (cx - 2, base - 20), 1)
    pygame.draw.line(s, stone_d, (cx + 6, base - 17), (cx + 7, base - 5), 1)
    # weathered cracks
    for k in range(2 + (variant % 2)):
        sx0 = cx + rng.randrange(-8, 6)
        sy0 = base - rng.randrange(22, 29)
        crack = [(sx0, sy0)]
        px, py = sx0, sy0
        for _ in range(rng.randrange(2, 4)):
            px += rng.randrange(-3, 4)
            py += rng.randrange(4, 7)
            crack.append((px, py))
        pygame.draw.lines(s, PAL["ink"], False, crack, 1)
        if len(crack) > 1:
            pygame.draw.line(s, hl, (crack[0][0] + 1, crack[0][1] + 1), (crack[1][0] + 1, crack[2][1] if len(crack) > 2 else crack[1][1] + 1), 1)
    # crisp dark outline around the silhouette
    pygame.draw.lines(s, PAL["ink"], True, [(int(a), int(b)) for a, b in pts], 2)
    # moss cap hugging the north/top edge (not on the fractured variant)
    if variant % 3 != 1:
        cap = [(cx - 20, base - 23), (cx - 14, base - 31), (cx - 3, base - 36), (cx + 7, base - 32),
               (cx + 2, base - 29), (cx - 7, base - 30), (cx - 14, base - 25), (cx - 17, base - 20)]
        # clamp cap onto the rock body
        cap = [(max(left_x + 1, min(right_x - 1, px)), max(top_y + 1, py)) for px, py in cap]
        pygame.draw.polygon(s, PAL["moss_d"], cap)
        for _ in range(13):
            t = rng.random()
            mx = cx - 18 + t * 25 + rng.randrange(-2, 3)
            my = top_y + 1 + (1.0 - abs(t - 0.42) * 2.0) * 5 + rng.randrange(-1, 3)
            mx = max(left_x + 2, min(right_x - 2, mx))
            my = max(top_y + 1, my)
            pygame.draw.rect(s, rng.choice((PAL["moss"], PAL["leaf"], PAL["emerald_l"], PAL["moss_d"])), (mx, my, 3, 2))
    # loose pebbles at the foot
    pygame.draw.ellipse(s, PAL["ink"], (cx - 24, base - 3, 8, 5))
    pygame.draw.ellipse(s, stone_d, (cx - 23, base - 3, 6, 3))
    pygame.draw.ellipse(s, PAL["ink"], (cx + 16, base - 2, 7, 4))
    pygame.draw.ellipse(s, stone, (cx + 17, base - 2, 5, 2))
    return s


def _rubble(variant):
    """Broken masonry/stone chunks with crisp outlines, highlights, cracks and moss."""
    rng = _rng("rubble", variant)
    w, h = 52, 38
    s = surface(w, h)
    base = h - 5
    pygame.draw.ellipse(s, (4, 8, 12, 56), (6, base - 8, w - 12, 11))
    pygame.draw.ellipse(s, (4, 8, 12, 92), (12, base - 10, w - 24, 10))
    count = 7 + variant * 2
    for i in range(count):
        bw, bh = rng.randrange(8, 17), rng.randrange(5, 11)
        bx = rng.randrange(4, max(5, w - bw - 4))
        by = rng.randrange(base - 16, base - bh + 1)
        lean = rng.randrange(-2, 3)
        pts = [(bx + 1, by + bh), (bx + 1 + abs(lean), by + 1), (bx + bw - 2, by),
               (bx + bw, by + bh - 2), (bx + bw // 2, by + bh)]
        # dark slightly larger outline then body, top-left lit face, right shade and crack
        big = [(bx, by + bh), (bx + lean, by), (bx + bw, by - 1), (bx + bw + 1, by + bh), (bx + bw // 2, by + bh + 1)]
        pygame.draw.polygon(s, PAL["ink"], big)
        body = _shade(PAL["stone"], rng.uniform(0.72, 0.96))
        pygame.draw.polygon(s, body, pts)
        lit = [(bx + 2 + abs(lean), by + 2), (bx + bw - 3, by + 1), (bx + bw // 2, by + 3), (bx + 3, by + bh // 2)]
        pygame.draw.polygon(s, _mix(body, PAL["stone_hl"], 0.58), lit)
        pygame.draw.polygon(s, _mix(body, PAL["slate_d"], 0.62), [(bx + bw - 3, by + 2), (bx + bw - 1, by + bh - 2),
                                                                   (bx + bw // 2, by + bh - 1), (bx + bw // 2, by + bh // 2)])
        pygame.draw.line(s, PAL["slate_l"], (bx + 3 + abs(lean), by + 2), (bx + bw - 4, by + 1), 1)
        if rng.random() < 0.5:
            cx0 = bx + bw // 2 + rng.randrange(-2, 3)
            pygame.draw.line(s, PAL["ink"], (cx0, by + 2), (cx0 + 1, by + bh - 2), 1)
        if rng.random() < 0.55:
            pygame.draw.rect(s, rng.choice((PAL["moss"], PAL["moss_d"], PAL["leaf"])), (bx + 3, by + 1, max(2, bw - 7), 2))
    # a splintered timber / rusted shard occasionally
    if variant == 2:
        pygame.draw.line(s, PAL["ink"], (12, base - 1), (24, base - 7), 4)
        pygame.draw.line(s, PAL["wood"], (13, base - 2), (23, base - 7), 2)
    return s


def _pillar(variant, broken=True):
    rng = _rng("pillar", variant, broken)
    w, h = (38, 78) if broken else (38, 102)
    s = surface(w, h)
    cx = w // 2
    pygame.draw.ellipse(s, (4, 8, 12, 80), (cx - 15, h - 9, 30, 8))
    pygame.draw.rect(s, PAL["stone_d"], (cx - 13, h - 12, 26, 12))
    pygame.draw.rect(s, PAL["stone"], (cx - 11, h - 12, 22, 5))
    pygame.draw.rect(s, PAL["stone_l"], (cx - 11, h - 12, 22, 1))
    pygame.draw.rect(s, PAL["stone_d"], (cx - 10, h - 20, 20, 8))
    top_y = 16 if broken else 24
    pygame.draw.rect(s, PAL["stone_d"], (cx - 8, top_y, 16, h - 20 - top_y))
    for fx in (cx - 7, cx - 3, cx + 1, cx + 5):
        pygame.draw.line(s, PAL["stone_l"] if fx < cx else _shade(PAL["stone"], 0.8), (fx, top_y + 6), (fx, h - 26), 2)
    if broken:
        pts = [(cx - 8, top_y + 8), (cx - 4, top_y - 2), (cx, top_y + 4), (cx + 3, top_y - 6), (cx + 8, top_y + 5), (cx + 8, top_y + 16), (cx - 8, top_y + 16)]
        pygame.draw.polygon(s, PAL["stone"], pts)
        pygame.draw.polygon(s, _mix(PAL["stone"], PAL["stone_l"], 0.55), [(cx - 4, top_y - 2), (cx, top_y + 4), (cx + 3, top_y - 6), (cx + 5, top_y + 2), (cx - 2, top_y + 6)])
        for _ in range(7):
            mx, my = cx + rng.randrange(-7, 8), rng.randrange(h - 42, h - 24)
            pygame.draw.rect(s, rng.choice((PAL["moss"], PAL["moss_d"], PAL["leaf"])), (mx, my, 3, 2))
    else:
        pygame.draw.rect(s, PAL["stone_d"], (cx - 13, top_y - 14, 26, 8))
        pygame.draw.rect(s, PAL["stone"], (cx - 15, top_y - 10, 30, 10))
        pygame.draw.rect(s, PAL["stone_l"], (cx - 15, top_y - 10, 30, 2))
        pygame.draw.circle(s, PAL["stone_d"], (cx - 11, top_y - 4), 3)
        pygame.draw.circle(s, PAL["stone_d"], (cx + 11, top_y - 4), 3)
        pygame.draw.circle(s, PAL["stone_l"], (cx - 12, top_y - 5), 1)
        for _ in range(6):
            mx, my = cx + rng.randrange(-7, 8), rng.randrange(h - 48, h - 24)
            pygame.draw.rect(s, rng.choice((PAL["moss"], PAL["moss_d"])), (mx, my, 2, 3))
    return s


def _arch(variant):
    rng = _rng("arch", variant)
    w, h = 96, 106
    s = surface(w, h)
    for px_ in (10, w - 30):
        pygame.draw.rect(s, PAL["stone_d"], (px_, 42, 20, h - 50))
        pygame.draw.rect(s, PAL["stone"], (px_ + 2, 44, 16, h - 58))
        pygame.draw.rect(s, PAL["stone_l"], (px_ + 2, 44, 5, h - 58))
        pygame.draw.rect(s, PAL["stone_d"], (px_ - 3, 52, 26, 7))
        pygame.draw.rect(s, PAL["stone_d"], (px_ - 4, h - 18, 28, 9))
        pygame.draw.rect(s, PAL["stone"], (px_ - 4, h - 18, 28, 2))
    cx, cy, r_out, r_in = w // 2, 60, 42, 27
    for i in range(13):
        a0 = math.pi + i * math.pi / 13
        a1 = a0 + math.pi / 13 + 0.02
        pts = [(cx + math.cos(a0) * r_out, cy + math.sin(a0) * r_out * 0.9), (cx + math.cos(a1) * r_out, cy + math.sin(a1) * r_out * 0.9),
               (cx + math.cos(a1) * r_in, cy + math.sin(a1) * r_in * 0.9), (cx + math.cos(a0) * r_in, cy + math.sin(a0) * r_in * 0.9)]
        pygame.draw.polygon(s, PAL["stone"] if i % 2 else PAL["stone_d"], pts)
        if i % 2 == 0:
            pygame.draw.line(s, PAL["stone_l"], pts[0], pts[3], 2)
    for _ in range(18):
        a = math.pi + rng.random() * math.pi
        rr = rng.uniform(r_in, r_out)
        mx, my = cx + math.cos(a) * rr, cy + math.sin(a) * rr * 0.9
        pygame.draw.rect(s, rng.choice((PAL["moss"], PAL["moss_d"], PAL["leaf"], PAL["emerald"])), (int(mx), int(my), 3, 2))
    return s


def _statue(variant):
    rng = _rng("statue", variant)
    w, h = 52, 92
    s = surface(w, h)
    cx = 26
    pygame.draw.ellipse(s, (4, 8, 12, 80), (cx - 18, h - 10, 36, 9))
    pygame.draw.rect(s, PAL["stone_d"], (cx - 16, h - 20, 32, 20))
    pygame.draw.rect(s, PAL["stone"], (cx - 14, h - 20, 28, 5))
    pygame.draw.rect(s, PAL["slate_l"], (cx - 8, h - 11, 16, 7))
    pygame.draw.line(s, PAL["stone_l"], (cx - 12, h - 13), (cx - 8, h - 16))
    muted, hi, dk = (104, 112, 108), (126, 134, 128), (62, 68, 74)
    pygame.draw.polygon(s, dk, [(cx - 13, h - 20), (cx - 9, h - 50), (cx - 6, h - 62), (cx + 6, h - 62), (cx + 9, h - 50), (cx + 13, h - 20)])
    pygame.draw.polygon(s, muted, [(cx - 10, h - 22), (cx - 7, h - 50), (cx - 5, h - 60), (cx + 5, h - 60), (cx + 7, h - 50), (cx + 10, h - 22)])
    pygame.draw.polygon(s, hi, [(cx - 6, h - 50), (cx - 4, h - 58), (cx, h - 58), (cx - 1, h - 30), (cx - 7, h - 24)])
    if variant != 1:
        pygame.draw.circle(s, dk, (cx, h - 69), 9)
        pygame.draw.circle(s, muted, (cx, h - 69), 7)
        pygame.draw.rect(s, (40, 44, 50), (cx - 4, h - 70, 8, 3))
    else:
        pygame.draw.rect(s, (32, 36, 44), (cx - 6, h - 66, 12, 6))
    pygame.draw.line(s, dk, (cx - 8, h - 52), (cx - 3, h - 40), 4)
    pygame.draw.line(s, dk, (cx + 8, h - 52), (cx + 3, h - 40), 4)
    if variant != 2:
        pygame.draw.line(s, PAL["steel_d"], (cx, h - 22), (cx, h - 56), 4)
        pygame.draw.line(s, PAL["steel"], (cx - 1, h - 24), (cx - 1, h - 54), 2)
    pygame.draw.line(s, PAL["gold_d"], (cx - 5, h - 42), (cx + 5, h - 42), 3)
    for _ in range(16):
        mx, my = cx + rng.randrange(-12, 13), h - rng.randrange(20, 72)
        pygame.draw.rect(s, rng.choice((PAL["moss"], PAL["moss_d"], PAL["leaf"])), (mx, my, 3, 2))
    return s


def _fountain(variant):
    rng = _rng("fountain", variant)
    w, h = 92, 78
    s = surface(w, h)
    cx = w // 2
    pygame.draw.ellipse(s, (4, 8, 12, 85), (4, h - 16, w - 8, 14))
    pygame.draw.ellipse(s, PAL["stone_d"], (6, h - 30, w - 12, 26))
    pygame.draw.ellipse(s, PAL["stone"], (9, h - 34, w - 18, 22))
    pygame.draw.ellipse(s, PAL["stone_l"], (9, h - 34, w - 18, 7))
    pygame.draw.ellipse(s, PAL["slate_d"], (14, h - 30, w - 28, 14))
    pygame.draw.ellipse(s, PAL["water_d"], (16, h - 29, w - 32, 11))
    pygame.draw.ellipse(s, _mix(PAL["water"], PAL["water_l"], 0.5), (20, h - 27, w - 44, 6))
    # broken central column
    pts = [(cx - 7, h - 28), (cx - 6, h - 48), (cx - 1, h - 56), (cx + 5, h - 50), (cx + 7, h - 28)]
    pygame.draw.polygon(s, PAL["stone_d"], pts)
    pygame.draw.polygon(s, PAL["stone"], [(cx - 4, h - 29), (cx - 4, h - 47), (cx, h - 52), (cx + 2, h - 47), (cx + 3, h - 29)])
    pygame.draw.polygon(s, PAL["stone_l"], [(cx - 1, h - 56), (cx + 5, h - 50), (cx + 2, h - 48), (cx, h - 52)])
    for _ in range(12):
        lx, ly = rng.randrange(20, w - 26), h - rng.randrange(16, 28)
        col = rng.choice((PAL["moss"], PAL["leaf"], PAL["amber_d"], PAL["rust"]))
        pygame.draw.rect(s, col, (lx, ly, 3, 2))
    for _ in range(8):
        mx, my = cx + rng.randrange(-12, 13), h - rng.randrange(12, 44)
        pygame.draw.rect(s, rng.choice((PAL["moss"], PAL["moss_d"])), (mx, my, 3, 2))
    return s


def _ruin_wall(variant):
    rng = _rng("ruin_wall", variant)
    w, h = 32, 62
    s = surface(w, h)
    # Solid mortar backing spanning full width so adjacent tiles fuse seamlessly
    pygame.draw.rect(s, (30, 34, 44), (0, 10, w, h - 10))
    for r, y0 in enumerate(range(12, h - 4, 10)):
        off = 0 if r % 2 == 0 else -8
        for x in range(off, w, 16):
            xa, xb = max(0, x + 1), min(w, x + 15)
            if xb - xa < 4:
                continue
            col = _shade(PAL["stone"], rng.uniform(0.82, 1.04))
            if rng.random() < 0.25:
                col = _mix(col, PAL["moss_d"], 0.35)
            pygame.draw.rect(s, col, (xa, y0 + 1, xb - xa, 8))
            pygame.draw.line(s, _mix(col, PAL["stone_l"], 0.55), (xa, y0 + 1), (xb - 1, y0 + 1))
            pygame.draw.line(s, _mix(col, PAL["slate_d"], 0.6), (xa, y0 + 8), (xb - 1, y0 + 8))
            if rng.random() < 0.5:
                px_ = rng.randrange(xa, max(xa + 1, xb - 3))
                pygame.draw.line(s, _shade(col, 0.7), (px_, y0 + 3), (px_ + 3, y0 + 6))
    # Subtle side edge highlight (left) & shadow (right) without breaking continuity
    pygame.draw.line(s, _mix(PAL["stone"], PAL["stone_l"], 0.25), (0, 11), (0, h - 5))
    pygame.draw.line(s, _mix(PAL["stone"], PAL["slate_d"], 0.45), (w - 1, 11), (w - 1, h - 5))
    # Grounded wall base shadow
    pygame.draw.rect(s, (18, 20, 28, 170), (0, h - 5, w, 5))
    pygame.draw.line(s, (12, 14, 20, 210), (0, h - 1), (w - 1, h - 1))
    # Top stone cap (solid across full width so horizontal & vertical walls join cleanly)
    pygame.draw.rect(s, _shade(PAL["stone"], 0.96), (0, 0, w, 6))
    pygame.draw.line(s, PAL["stone_hl"], (0, 0), (w - 1, 0))
    pygame.draw.line(s, _mix(PAL["stone"], PAL["stone_l"], 0.35), (0, 1), (w - 1, 1))
    pygame.draw.line(s, _shade(PAL["stone_d"], 0.85), (0, 5), (w - 1, 5))
    pygame.draw.rect(s, PAL["stone_d"], (0, 6, w, 7))
    pygame.draw.rect(s, PAL["stone_l"], (0, 6, w, 2))
    pygame.draw.line(s, PAL["stone_hl"], (0, 6), (w - 1, 6))
    pygame.draw.line(s, PAL["slate_d"], (0, 12), (w - 1, 12))
    # Keep moss & hanging vines per variant
    for _ in range(3 + variant * 2):
        mx = rng.randrange(0, w - 3)
        my = rng.choice((2, 4, 5, 7, 10, 13, 22, 32, 42))
        pygame.draw.rect(s, rng.choice((PAL["moss"], PAL["moss_d"], PAL["leaf"])), (mx, my, rng.choice((2, 3, 4)), 2))
        if variant >= 1 and rng.random() < 0.6:
            ln = rng.randrange(4, 18)
            for i in range(ln):
                yy = min(h - 2, my + i)
                s.set_at((min(w - 1, mx + (1 if i % 5 == 3 else 0)), yy), PAL["moss"] if i % 2 else PAL["leaf"])
    return s


# ----------------------------------------------------------------------------- props (village & interactables)
def _house(style):
    rng = _rng("house", style)
    st_idx = int(style) % 5
    # Sizes matched to the 5 reference artworks while keeping ground-anchor proportions crisp
    dims = ((156, 146), (154, 152), (140, 134), (176, 158), (160, 144))
    w, h = dims[st_idx]
    specs = (
        # 0: house_a — Blue-slate timber cottage (1000016055.jpg)
        dict(wall=(186, 170, 142), wall_d=(126, 112, 92), roof=(62, 78, 102), roof_l=(98, 118, 146), roof_d=(34, 44, 62),
             timber=(88, 60, 40), door=(104, 68, 42), outline=(22, 20, 26),
             ivy=True, stone_base=True, full_stone=False, thatch=False, double_door=False, lantern=True,
             barrel=True, crate=True, extra_gable=False, dormer=False, smoke=False,
             oven=False, firewood=False, herbs=False, mortar_bench=False, planters=False,
             turret=False, weapon_rack=False, tavern_sign=False, porch=False, moss_roof=False),
        # 1: house_b — Terracotta hearth/bakery house (1000016054.jpg)
        dict(wall=(182, 166, 138), wall_d=(122, 108, 86), roof=(146, 72, 48), roof_l=(192, 108, 72), roof_d=(88, 42, 30),
             timber=(82, 56, 38), door=(98, 64, 40), outline=(24, 18, 22),
             ivy=False, stone_base=True, full_stone=False, thatch=False, double_door=False, lantern=True,
             barrel=True, crate=False, extra_gable=False, dormer=True, smoke=True,
             oven=True, firewood=True, herbs=True, mortar_bench=False, planters=False,
             turret=False, weapon_rack=False, tavern_sign=False, porch=False, moss_roof=False),
        # 2: house_c — Moss-roofed herbalist cabin (1000016053.jpg)
        dict(wall=(156, 140, 116), wall_d=(102, 88, 72), roof=(78, 104, 58), roof_l=(118, 146, 82), roof_d=(46, 66, 36),
             timber=(76, 52, 36), door=(94, 62, 40), outline=(20, 22, 20),
             ivy=True, stone_base=True, full_stone=False, thatch=False, double_door=False, lantern=False,
             barrel=False, crate=False, extra_gable=False, dormer=True, smoke=False,
             oven=False, firewood=False, herbs=True, mortar_bench=True, planters=True,
             turret=False, weapon_rack=False, tavern_sign=False, porch=False, moss_roof=True),
        # 3: house_d — Outpost guardhouse manor (1000016056.jpg)
        dict(wall=(108, 92, 78), wall_d=(72, 62, 54), roof=(58, 68, 92), roof_l=(92, 106, 134), roof_d=(32, 38, 56),
             timber=(66, 48, 36), door=(92, 60, 38), outline=(18, 20, 26),
             ivy=False, stone_base=True, full_stone=True, thatch=False, double_door=False, lantern=True,
             barrel=True, crate=False, extra_gable=True, dormer=True, smoke=False,
             oven=False, firewood=False, herbs=False, mortar_bench=False, planters=False,
             turret=True, weapon_rack=True, tavern_sign=False, porch=False, moss_roof=True),
        # 4: house_e — Cozy thatched village inn/tavern (1000016057.jpg)
        dict(wall=(188, 172, 140), wall_d=(128, 114, 90), roof=(162, 124, 62), roof_l=(206, 168, 96), roof_d=(104, 76, 36),
             timber=(84, 56, 38), door=(106, 68, 42), outline=(24, 20, 18),
             ivy=True, stone_base=True, full_stone=False, thatch=True, double_door=True, lantern=True,
             barrel=True, crate=True, extra_gable=False, dormer=False, smoke=True,
             oven=False, firewood=True, herbs=False, mortar_bench=False, planters=False,
             turret=False, weapon_rack=False, tavern_sign=True, porch=True, moss_roof=True),
    )
    st = specs[st_idx]
    s = surface(w, h)
    outline = st["outline"]
    body_r = w - (30 if st["turret"] else (22 if (st["oven"] or st["porch"]) else 16))
    body_l = 14
    body_w = body_r - body_l
    cx = (body_l + body_r) // 2
    base_y = h - 7
    roof_h = int(h * 0.40)
    wall_top = roof_h + 10

    def _draw_diamond_window(wx, wy, ww, wh, shutters=False, flowerbox=True):
        # Outer dark frame & timber trim
        pygame.draw.rect(s, outline, (wx - 4, wy - 4, ww + 8, wh + 8))
        pygame.draw.rect(s, st["timber"], (wx - 3, wy - 3, ww + 6, wh + 6))
        if shutters:
            pygame.draw.rect(s, _shade(st["timber"], 0.85), (wx - 8, wy - 2, 5, wh + 4))
            pygame.draw.rect(s, _shade(st["timber"], 0.85), (wx + ww + 3, wy - 2, 5, wh + 4))
        # Warm glowing glass gradient
        pygame.draw.rect(s, PAL["amber"], (wx, wy, ww, wh))
        pygame.draw.rect(s, PAL["amber_l"], (wx + 1, wy + 1, ww - 2, max(4, wh // 2)))
        # Diamond lattice mullions
        step = 6
        for ox in range(-wh, ww, step):
            pygame.draw.line(s, st["timber"], (wx + max(0, ox), wy + max(0, -ox)),
                             (wx + min(ww - 1, ox + wh), wy + min(wh - 1, wh - ox if ox < 0 else wh)), 1)
            pygame.draw.line(s, st["timber"], (wx + max(0, ox), wy + min(wh - 1, wh - 1 + ox if ox < 0 else wh - 1)),
                             (wx + min(ww - 1, ox + wh), wy + max(0, wh - 1 - (min(ww - 1, ox + wh) - ox))), 1)
        pygame.draw.rect(s, st["timber"], (wx, wy, ww, wh), 1)
        if flowerbox:
            pygame.draw.rect(s, outline, (wx - 4, wy + wh, ww + 8, 6))
            pygame.draw.rect(s, PAL["wood"], (wx - 3, wy + wh + 1, ww + 6, 4))
            for fx in range(wx - 1, wx + ww + 1, 4):
                col = rng.choice(((218, 86, 86), (242, 206, 86), (118, 178, 86), (186, 128, 224), (244, 152, 92)))
                pygame.draw.rect(s, col, (fx, wy + wh - 2, 3, 4))

    def _draw_barrel(bx, by):
        pygame.draw.ellipse(s, (8, 10, 14, 90), (bx - 1, by + 11, 14, 5))
        pygame.draw.rect(s, outline, (bx - 1, by - 1, 14, 16), border_radius=4)
        pygame.draw.rect(s, (84, 54, 34), (bx, by, 12, 14), border_radius=3)
        pygame.draw.rect(s, (118, 78, 48), (bx + 2, by + 1, 6, 11), border_radius=2)
        pygame.draw.line(s, (42, 42, 50), (bx, by + 3), (bx + 11, by + 3), 1)
        pygame.draw.line(s, (42, 42, 50), (bx, by + 10), (bx + 11, by + 10), 1)

    def _draw_crate(kx, ky):
        pygame.draw.rect(s, outline, (kx - 1, ky - 1, 13, 13))
        pygame.draw.rect(s, (104, 72, 44), (kx, ky, 11, 11))
        pygame.draw.rect(s, (132, 94, 58), (kx + 1, ky + 1, 9, 4))
        pygame.draw.line(s, (66, 44, 28), (kx, ky), (kx + 10, ky + 10), 1)
        pygame.draw.rect(s, (66, 44, 28), (kx, ky, 11, 11), 1)

    def _draw_firewood(fx, fy):
        for row in range(3):
            cnt = 4 - row
            for i in range(cnt):
                lx = fx + row * 3 + i * 5
                ly = fy - row * 4
                pygame.draw.circle(s, outline, (lx + 2, ly + 2), 3)
                pygame.draw.circle(s, (112, 76, 46), (lx + 2, ly + 2), 2)
                pygame.draw.circle(s, (158, 120, 78), (lx + 1, ly + 1), 1)

    def _draw_herb_bundle(hx, hy, garlic=False):
        if garlic:
            pygame.draw.line(s, (124, 108, 86), (hx, hy), (hx, hy + 5), 1)
            pygame.draw.circle(s, (226, 214, 188), (hx, hy + 8), 3)
            pygame.draw.circle(s, (186, 174, 150), (hx + 1, hy + 9), 1)
        else:
            pygame.draw.line(s, (88, 66, 42), (hx, hy), (hx, hy + 4), 1)
            pygame.draw.polygon(s, (72, 112, 54), [(hx - 3, hy + 10), (hx + 3, hy + 10), (hx, hy + 3)])
            pygame.draw.line(s, (108, 152, 76), (hx - 1, hy + 8), (hx, hy + 4), 1)

    # 1. Ground contact shadow (AO)
    pygame.draw.ellipse(s, (4, 8, 12, 108), (6, h - 16, w - 12, 14))

    # 2. Main wall body with crisp dark outline
    pygame.draw.rect(s, outline, (body_l - 2, wall_top - 2, body_w + 4, base_y - wall_top + 4))
    pygame.draw.rect(s, st["wall_d"], (body_l, wall_top, body_w, base_y - wall_top))
    pygame.draw.rect(s, st["wall"], (body_l + 2, wall_top + 2, body_w - 5, base_y - wall_top - 5))

    # 3. Dressed stone lower story / foundation
    if st["stone_base"]:
        stone_y0 = (wall_top + (base_y - wall_top) // 2 - 4) if st["full_stone"] else (base_y - 18)
        for ry in range(stone_y0, base_y - 3, 7):
            off = 6 if ((ry // 7) % 2) else 0
            for bx in range(body_l + 1 + off, body_r - 3, 13):
                bw_ = min(11, body_r - 2 - bx)
                if bw_ <= 2:
                    continue
                col = _shade(PAL["stone"], rng.uniform(0.82, 1.12))
                pygame.draw.rect(s, col, (bx, ry, bw_, 6))
                pygame.draw.line(s, PAL["stone_l"], (bx, ry), (bx + bw_ - 1, ry), 1)
                pygame.draw.line(s, PAL["stone_d"], (bx, ry + 5), (bx + bw_ - 1, ry + 5), 1)
        # Iron reinforcement brackets on guardhouse manor (house_d)
        if st["full_stone"]:
            for iy in (stone_y0 + 5, base_y - 14):
                for ix in (body_l + 1, body_r - 9):
                    pygame.draw.rect(s, (38, 40, 48), (ix, iy, 8, 3))

    # 4. Half-timber frame posts, beams & diagonal braces
    timber_bot = (wall_top + (base_y - wall_top) // 2 - 4) if st["full_stone"] else (base_y - 12)
    for bx in (body_l + 1, cx - 3, body_r - 7):
        pygame.draw.rect(s, outline, (bx - 1, wall_top, 8, timber_bot - wall_top))
        pygame.draw.rect(s, st["timber"], (bx, wall_top, 6, timber_bot - wall_top))
    pygame.draw.rect(s, st["timber"], (body_l + 1, wall_top, body_w - 2, 5))
    pygame.draw.rect(s, st["timber"], (body_l + 1, timber_bot, body_w - 2, 5))
    # Cross braces
    pygame.draw.line(s, st["timber"], (body_l + 8, timber_bot), (cx - 6, wall_top + 5), 3)
    pygame.draw.line(s, st["timber"], (body_r - 8, timber_bot), (cx + 6, wall_top + 5), 3)

    # 5. Optional right-side crenellated guard turret with shield (house_d)
    if st["turret"]:
        tx0 = body_r - 4
        tw_ = w - tx0 - 6
        ty0 = wall_top + 14
        pygame.draw.rect(s, outline, (tx0 - 1, ty0 - 1, tw_ + 2, base_y - ty0 + 2))
        pygame.draw.rect(s, PAL["stone_d"], (tx0, ty0, tw_, base_y - ty0))
        for ry in range(ty0 + 2, base_y - 3, 7):
            for bx in range(tx0 + 1, tx0 + tw_ - 3, 10):
                pygame.draw.rect(s, _shade(PAL["stone"], rng.uniform(0.84, 1.08)), (bx, ry, min(9, tx0 + tw_ - 2 - bx), 6))
                pygame.draw.line(s, PAL["stone_l"], (bx, ry), (min(tx0 + tw_ - 2, bx + 8), ry), 1)
        # Crenellations (merlons)
        for mx in range(tx0 - 1, tx0 + tw_, 9):
            pygame.draw.rect(s, outline, (mx, ty0 - 8, 7, 9))
            pygame.draw.rect(s, PAL["stone_l"], (mx + 1, ty0 - 7, 5, 7))
        # Heraldic shield mounted on turret
        shx, shy = tx0 + tw_ // 2, ty0 + 24
        pygame.draw.polygon(s, outline, [(shx - 6, shy - 6), (shx + 6, shy - 6), (shx + 6, shy + 2), (shx, shy + 8), (shx - 6, shy + 2)])
        pygame.draw.polygon(s, (152, 160, 176), [(shx - 5, shy - 5), (shx + 5, shy - 5), (shx + 5, shy + 1), (shx, shy + 7), (shx - 5, shy + 1)])
        pygame.draw.line(s, (66, 74, 92), (shx, shy - 5), (shx, shy + 6), 2)

    # 6. Optional right-side outdoor stone oven (house_b)
    if st["oven"]:
        ox0 = body_r - 2
        oy0 = base_y - 34
        pygame.draw.rect(s, outline, (ox0 - 1, oy0 - 1, 20, 35))
        pygame.draw.rect(s, PAL["stone"], (ox0, oy0, 18, 34))
        # Oven terracotta cap
        pygame.draw.polygon(s, st["roof_d"], [(ox0 - 2, oy0 + 1), (ox0 + 21, oy0 + 1), (ox0 + 17, oy0 - 7), (ox0 - 1, oy0 - 7)])
        pygame.draw.polygon(s, st["roof"], [(ox0 - 2, oy0), (ox0 + 20, oy0), (ox0 + 16, oy0 - 6), (ox0, oy0 - 6)])
        # Dark arched oven mouth with ember glow
        pygame.draw.rect(s, (26, 20, 20), (ox0 + 4, oy0 + 10, 10, 10), border_top_left_radius=5, border_top_right_radius=5)
        pygame.draw.rect(s, (226, 112, 42), (ox0 + 6, oy0 + 16, 6, 3))
        # Lower firewood cubby
        pygame.draw.rect(s, (28, 22, 18), (ox0 + 4, oy0 + 24, 10, 8))
        pygame.draw.line(s, (148, 104, 62), (ox0 + 5, oy0 + 28), (ox0 + 13, oy0 + 28), 2)

    # 7. Optional covered wooden side porch (house_e)
    if st["porch"]:
        px0 = body_r - 2
        py0 = base_y - 32
        pygame.draw.rect(s, outline, (px0, py0 + 18, 20, 15))
        pygame.draw.rect(s, PAL["stone"], (px0 + 1, py0 + 19, 18, 13))
        pygame.draw.rect(s, st["timber"], (px0 + 14, py0, 4, 20))
        pygame.draw.polygon(s, st["timber"], [(px0 - 2, py0 + 3), (px0 + 20, py0 + 3), (px0 + 15, py0 - 6), (px0 - 2, py0 - 6)])

    # 8. Roof silhouette + layered courses + moss/thatch texture
    eave_l = body_l - 8
    eave_r = body_r + 8
    roof_pts = [(eave_l, wall_top + 3), (eave_r, wall_top + 3), (body_r - 12, roof_h - 6), (body_l + 12, roof_h - 6)]
    pygame.draw.polygon(s, outline, [(px_ - 1, py_ + 2) for px_, py_ in roof_pts])
    pygame.draw.polygon(s, st["roof_d"], [(px_ + 2, py_ + 4) for px_, py_ in roof_pts])
    pygame.draw.polygon(s, st["roof"], roof_pts)
    if st["thatch"]:
        for r in range(8):
            t = (r + 1) / 8
            y = int(roof_h - 6 + t * (wall_top + 5 - (roof_h - 6)))
            xl = int((body_l + 12) - ((body_l + 12) - eave_l) * t)
            xr = int((body_r - 12) + (eave_r - (body_r - 12)) * t)
            pygame.draw.line(s, st["roof_l"] if r % 2 == 0 else st["roof_d"], (xl, y), (xr, y), 2)
            for xx in range(xl + 3, xr - 2, 5):
                pygame.draw.line(s, st["roof_d"], (xx, y - 5), (xx + rng.choice((-1, 0, 1)), y + 1), 1)
    else:
        for r in range(7):
            t = (r + 1) / 7
            y = int(roof_h - 6 + t * (wall_top + 3 - (roof_h - 6)))
            xl = int((body_l + 12) - ((body_l + 12) - eave_l) * t)
            xr = int((body_r - 12) + (eave_r - (body_r - 12)) * t)
            pygame.draw.line(s, st["roof_l"] if r % 2 == 0 else st["roof_d"], (xl, y), (xr, y), 2)
            for xx in range(xl + (5 if r % 2 else 0), xr - 2, 11):
                pygame.draw.line(s, st["roof_d"], (xx, y - 6), (xx, y), 1)
    # Top-left sunlight rim highlight
    pygame.draw.line(s, st["roof_l"], roof_pts[0], roof_pts[3], 3)
    pygame.draw.line(s, st["roof_l"], roof_pts[3], roof_pts[2], 3)

    # Moss patches on roof
    if st["moss_roof"]:
        for _ in range(18 if st_idx == 2 else 10):
            mx = rng.randrange(body_l + 10, max(body_l + 12, body_r - 10))
            my = rng.randrange(roof_h - 3, wall_top + 1)
            pygame.draw.rect(s, rng.choice((PAL["moss"], PAL["leaf"], (112, 142, 66))), (mx, my, rng.choice((3, 5)), 3))

    # Optional front extra gable (house_d) or dormer window (house_b, house_c, house_d)
    if st["extra_gable"]:
        gp = [(cx - 28, wall_top + 3), (cx + 28, wall_top + 3), (cx, roof_h - 18)]
        pygame.draw.polygon(s, outline, [(px_, py_ + 2) for px_, py_ in gp])
        pygame.draw.polygon(s, st["roof"], gp)
        pygame.draw.line(s, st["roof_l"], gp[0], gp[2], 3)
        pygame.draw.line(s, st["timber"], gp[1], gp[2], 3)
        _draw_diamond_window(cx - 10, roof_h + 4, 20, 14, shutters=False, flowerbox=False)
    elif st["dormer"]:
        dx0 = cx - 10 if st_idx == 2 else cx + 6
        dy0 = roof_h + 1
        gp = [(dx0 - 4, dy0 + 8), (dx0 + 22, dy0 + 8), (dx0 + 9, dy0 - 8)]
        pygame.draw.polygon(s, outline, gp)
        pygame.draw.polygon(s, st["roof"], gp)
        pygame.draw.line(s, st["roof_l"], gp[0], gp[2], 2)
        _draw_diamond_window(dx0 + 1, dy0 + 7, 16, 13, shutters=False, flowerbox=False)

    # 9. Chimney (brick for house_b, mossy stone for others) + soft smoke wisps
    chx = (body_r - 36) if st_idx in (1, 3) else (body_l + 18)
    chim_col = (146, 76, 56) if st_idx == 1 else PAL["stone"]
    chim_d = (98, 48, 36) if st_idx == 1 else PAL["stone_d"]
    chim_l = (182, 106, 76) if st_idx == 1 else PAL["stone_l"]
    pygame.draw.rect(s, outline, (chx - 1, roof_h - 27, 17, 36))
    pygame.draw.rect(s, chim_d, (chx, roof_h - 26, 15, 34))
    pygame.draw.rect(s, chim_col, (chx + 2, roof_h - 26, 11, 28))
    pygame.draw.rect(s, chim_l, (chx - 2, roof_h - 29, 19, 5))
    if st["smoke"]:
        for si, (sx_o, sy_o, sr) in enumerate(((4, -35, 5), (10, -43, 6), (17, -50, 7))):
            sc = (196, 206, 218, 62 - si * 14)
            pygame.draw.circle(s, sc, (chx + 7 + sx_o, roof_h + sy_o), sr)

    # 10. Doorway & stone steps
    dw = 30 if st["double_door"] else 24
    dh = 36
    dx = cx - dw // 2
    pygame.draw.rect(s, outline, (dx - 4, base_y - dh - 4, dw + 8, dh + 4))
    pygame.draw.rect(s, PAL["stone"] if st["full_stone"] else st["timber"], (dx - 3, base_y - dh - 3, dw + 6, dh + 3))
    pygame.draw.rect(s, st["door"], (dx, base_y - dh, dw, dh), border_top_left_radius=10, border_top_right_radius=10)
    pygame.draw.line(s, _shade(st["door"], 0.68), (cx, base_y - dh + 2), (cx, base_y - 2), 2)
    pygame.draw.line(s, (38, 40, 46), (dx + 2, base_y - dh + 10), (dx + dw - 2, base_y - dh + 10), 2)
    pygame.draw.line(s, (38, 40, 46), (dx + 2, base_y - 10), (dx + dw - 2, base_y - 10), 2)
    pygame.draw.circle(s, PAL["gold"], (cx + 5, base_y - 17), 2)
    if st["double_door"]:
        pygame.draw.circle(s, PAL["gold"], (cx - 5, base_y - 17), 2)
    pygame.draw.rect(s, outline, (dx - 8, base_y - 5, dw + 16, 6))
    pygame.draw.rect(s, PAL["stone_l"], (dx - 7, base_y - 4, dw + 14, 4))

    # 11. Windows (diamond lattice + warm amber glow + flowerboxes)
    win_l_x = body_l + 9
    win_r_x = body_r - 31
    win_y = wall_top + 12
    if win_l_x + 22 < dx - 4:
        _draw_diamond_window(win_l_x, win_y, 22, 22, shutters=(st_idx == 2), flowerbox=True)
    if win_r_x > dx + dw + 4:
        _draw_diamond_window(win_r_x, win_y, 22, 22, shutters=(st_idx == 2), flowerbox=True)

    # 12. Warm lanterns beside doorway (2 on house_d, 1 on house_a/b/e)
    if st["lantern"]:
        lxs = (dx - 10, dx + dw + 5) if st_idx == 3 else (dx + dw + 5,)
        for lx in lxs:
            ly = base_y - 29
            pygame.draw.rect(s, outline, (lx - 1, ly - 1, 7, 9))
            pygame.draw.rect(s, (34, 34, 42), (lx, ly, 5, 7))
            pygame.draw.rect(s, PAL["amber_l"], (lx + 1, ly + 1, 3, 5))

    # 13. Style-specific exterior props
    if st["barrel"]:
        _draw_barrel(dx - 19 if st_idx != 3 else dx + dw + 14, base_y - 15)
    if st["crate"]:
        _draw_crate(dx - 32, base_y - 12)
    if st["firewood"]:
        _draw_firewood(dx + dw + 10, base_y - 6)
    if st["herbs"]:
        _draw_herb_bundle(body_l + 10, wall_top + 6, garlic=(st_idx == 2))
        _draw_herb_bundle(body_l + 18, wall_top + 8, garlic=False)
        _draw_herb_bundle(body_r - 12, wall_top + 6, garlic=(st_idx == 2))
    if st["mortar_bench"]:
        bx_m = dx + dw + 10
        pygame.draw.rect(s, outline, (bx_m - 1, base_y - 12, 24, 12))
        pygame.draw.rect(s, PAL["wood"], (bx_m, base_y - 11, 22, 4))
        pygame.draw.rect(s, st["timber"], (bx_m + 2, base_y - 7, 3, 7))
        pygame.draw.rect(s, st["timber"], (bx_m + 17, base_y - 7, 3, 7))
        # Stone mortar & pestle
        pygame.draw.rect(s, PAL["stone_l"], (bx_m + 8, base_y - 16, 7, 5), border_radius=2)
        pygame.draw.line(s, PAL["stone_d"], (bx_m + 11, base_y - 19), (bx_m + 13, base_y - 14), 2)
    if st["planters"]:
        for px_p in (body_l + 4, body_l + 18):
            pygame.draw.rect(s, outline, (px_p - 1, base_y - 10, 12, 10))
            pygame.draw.rect(s, PAL["wood"], (px_p, base_y - 9, 10, 8))
            pygame.draw.rect(s, PAL["leaf"], (px_p + 1, base_y - 12, 8, 4))
    if st["weapon_rack"]:
        rx_w = dx + dw + 29
        if rx_w + 18 < w:
            pygame.draw.rect(s, st["timber"], (rx_w, base_y - 18, 2, 18))
            pygame.draw.rect(s, st["timber"], (rx_w + 14, base_y - 18, 2, 18))
            pygame.draw.rect(s, st["timber"], (rx_w, base_y - 12, 16, 2))
            # Sword & spear blades
            pygame.draw.line(s, (206, 214, 226), (rx_w + 5, base_y - 24), (rx_w + 5, base_y - 4), 2)
            pygame.draw.line(s, (206, 214, 226), (rx_w + 11, base_y - 26), (rx_w + 11, base_y - 4), 2)
    if st["tavern_sign"]:
        sx_t = body_l - 6
        sy_t = wall_top + 10
        pygame.draw.line(s, (38, 40, 48), (sx_t, sy_t), (body_l + 2, sy_t), 2)
        pygame.draw.rect(s, outline, (sx_t - 4, sy_t + 2, 14, 15))
        pygame.draw.rect(s, (124, 84, 48), (sx_t - 3, sy_t + 3, 12, 13))
        # Tiny mug silhouette
        pygame.draw.rect(s, PAL["amber_l"], (sx_t, sy_t + 6, 6, 7))
        pygame.draw.rect(s, (242, 238, 224), (sx_t, sy_t + 5, 6, 2))

    # 14. Trailing green vines/ivy (house_a, house_c, house_e)
    if st["ivy"]:
        for _ in range(28):
            ix = rng.choice((body_l + 2, body_r - 6, body_l + 14, body_r - 16)) + rng.randrange(-3, 4)
            iy = wall_top + rng.randrange(2, max(8, base_y - wall_top - 10))
            pygame.draw.rect(s, rng.choice((PAL["moss"], PAL["emerald"], PAL["leaf"])), (ix, iy, 3, 2))

    return s

def _shop_stall():
    rng = _rng("shop_stall")
    w, h = 122, 100
    s = surface(w, h)
    pygame.draw.ellipse(s, (4, 8, 12, 85), (8, h - 13, w - 16, 11))
    for px_ in (14, w - 23):
        pygame.draw.rect(s, PAL["wood_d"], (px_, 24, 9, h - 30))
        pygame.draw.rect(s, PAL["wood"], (px_ + 1, 24, 4, h - 34))
    pygame.draw.rect(s, PAL["wood_d"], (22, 30, w - 44, 46))
    pygame.draw.rect(s, (44, 34, 44), (24, 32, w - 48, 42))
    for sy in (46, 62):
        pygame.draw.rect(s, PAL["wood"], (26, sy, w - 52, 4))
        for bx in range(32, w - 38, 14):
            col = rng.choice((PAL["crimson"], PAL["arcane"], PAL["amber"], PAL["emerald_l"], PAL["purple_l"], PAL["cyan"]))
            bh = rng.randrange(7, 12)
            pygame.draw.rect(s, col, (bx, sy - bh, 6, bh))
            pygame.draw.rect(s, PAL["wood_l"], (bx + 1, sy - bh - 2, 4, 2))
    pygame.draw.rect(s, PAL["wood_d"], (6, h - 40, w - 12, 15))
    pygame.draw.rect(s, PAL["wood"], (8, h - 40, w - 16, 11))
    pygame.draw.line(s, PAL["wood_l"], (8, h - 40), (w - 9, h - 40), 2)
    pygame.draw.rect(s, PAL["wood_d"], (10, h - 25, w - 20, 19))
    for px_ in range(22, w - 22, 24):
        pygame.draw.line(s, PAL["wood"], (px_, h - 23), (px_, h - 8), 2)
    for gx, col in ((26, PAL["crimson"]), (48, PAL["cyan"]), (70, PAL["amber"]), (92, PAL["leaf"])):
        pygame.draw.rect(s, _shade(col, 0.6), (gx, h - 52, 9, 12), border_radius=2)
        pygame.draw.rect(s, col, (gx + 1, h - 50, 6, 8))
        pygame.draw.rect(s, PAL["wood_l"], (gx + 2, h - 55, 4, 3))
    for i, ax in enumerate(range(2, w - 14, 15)):
        col = PAL["emerald"] if i % 2 == 0 else PAL["gold"]
        pygame.draw.polygon(s, col, [(ax, 34), (ax + 16, 34), (ax + 18, 14), (ax + 4, 14)])
        pygame.draw.polygon(s, _shade(col, 0.72), [(ax, 34), (ax + 16, 34), (ax + 16, 30), (ax, 30)])
        pygame.draw.circle(s, _shade(col, 0.85), (ax + 8, 35), 8)
        pygame.draw.line(s, _shade(col, 1.2), (ax + 5, 15), (ax + 3, 33), 2)
    pygame.draw.rect(s, PAL["wood_d"], (0, 8, w, 7))
    pygame.draw.line(s, PAL["wood_l"], (2, 9), (w - 3, 9), 2)
    lx = w - 26
    pygame.draw.line(s, (30, 30, 36), (lx, 34), (lx, 46), 2)
    pygame.draw.rect(s, (30, 30, 36), (lx - 7, 46, 14, 18), border_radius=3)
    pygame.draw.rect(s, PAL["amber"], (lx - 4, 49, 8, 11))
    pygame.draw.rect(s, PAL["amber_l"], (lx - 2, 51, 4, 5))
    return s


def _forge():
    w, h = 116, 104
    s = surface(w, h)
    pygame.draw.ellipse(s, (4, 8, 12, 85), (8, h - 13, w - 16, 11))
    pygame.draw.rect(s, PAL["stone_d"], (16, 34, 80, h - 40))
    pygame.draw.rect(s, PAL["stone"], (20, 38, 72, h - 48))
    for by in range(42, h - 12, 12):
        pygame.draw.line(s, PAL["stone_d"], (20, by), (91, by), 2)
        for bx in range(20 + ((by // 12) % 2) * 12, 88, 24):
            pygame.draw.line(s, PAL["stone_d"], (bx, by), (bx, min(by + 12, h - 10)), 2)
    pygame.draw.rect(s, PAL["stone_d"], (54, 4, 26, 36))
    pygame.draw.rect(s, PAL["stone"], (57, 4, 20, 32))
    pygame.draw.rect(s, PAL["stone_l"], (51, 2, 32, 6))
    fx, fy = 32, h - 56
    s.blit(soft_glow(30, PAL["amber"]), (fx - 2, fy - 8))
    pygame.draw.rect(s, (16, 12, 16), (fx - 5, fy - 5, 50, 43), border_top_left_radius=22, border_top_right_radius=22)
    pygame.draw.rect(s, (40, 20, 18), (fx, fy, 40, 36), border_top_left_radius=18, border_top_right_radius=18)
    for i, col in enumerate((PAL["crimson"], PAL["orange"], PAL["amber"], PAL["amber_l"])):
        pts = [(fx + 4 + i * 4, fy + 35), (fx + 7 + i * 3, fy + 21 - i * 2), (fx + 13 + i * 2, fy + 26 - i * 2),
               (fx + 20, fy + 10 + i * 4), (fx + 27 - i * 2, fy + 25 - i * 2), (fx + 33 - i * 3, fy + 35)]
        pygame.draw.polygon(s, col, pts)
    pygame.draw.rect(s, PAL["wood_d"], (fx - 3, h - 22, 46, 7))
    ax, ay = 86, h - 5
    pygame.draw.rect(s, PAL["wood_d"], (ax - 13, ay - 11, 26, 11))
    pygame.draw.polygon(s, PAL["slate_d"], [(ax - 17, ay - 21), (ax + 15, ay - 21), (ax + 9, ay - 15), (ax + 13, ay - 11), (ax - 11, ay - 11), (ax - 6, ay - 15)])
    pygame.draw.polygon(s, PAL["steel_d"], [(ax - 15, ay - 25), (ax + 15, ay - 25), (ax + 11, ay - 21), (ax - 17, ay - 21)])
    pygame.draw.line(s, PAL["steel_l"], (ax - 13, ay - 25), (ax + 11, ay - 25), 2)
    pygame.draw.rect(s, PAL["wood_d"], (4, h - 28, 22, 24), border_radius=3)
    pygame.draw.rect(s, PAL["wood"], (6, h - 26, 18, 20))
    pygame.draw.rect(s, PAL["steel_d"], (4, h - 21, 22, 3))
    pygame.draw.ellipse(s, PAL["water"], (8, h - 30, 14, 6))
    pygame.draw.rect(s, PAL["wood_d"], (100, 40, 5, h - 48))
    for yy in (48, 62, 76):
        pygame.draw.line(s, PAL["steel"], (92, yy), (114, yy - 4), 3)
        pygame.draw.line(s, PAL["steel_l"], (94, yy - 1), (112, yy - 4), 1)
        pygame.draw.line(s, PAL["gold_d"], (98, yy + 2), (98, yy - 3), 4)
    return s


def _well():
    rng = _rng("well")
    w, h = 58, 68
    s = surface(w, h)
    cx = 29
    pygame.draw.ellipse(s, (4, 8, 12, 85), (4, h - 10, w - 8, 9))
    pygame.draw.ellipse(s, PAL["stone_d"], (cx - 20, h - 30, 40, 26))
    pygame.draw.ellipse(s, PAL["stone"], (cx - 19, h - 31, 38, 22))
    pygame.draw.ellipse(s, PAL["slate_d"], (cx - 13, h - 28, 26, 14))
    pygame.draw.ellipse(s, PAL["water"], (cx - 11, h - 26, 22, 10))
    pygame.draw.ellipse(s, PAL["water_l"], (cx - 7, h - 24, 10, 4))
    for i in range(8):
        a = i * math.pi / 4 + 0.3
        pygame.draw.line(s, PAL["stone_d"], (cx + math.cos(a) * 13, h - 18 + math.sin(a) * 8), (cx + math.cos(a) * 19, h - 18 + math.sin(a) * 11), 1)
    pygame.draw.line(s, PAL["wood_d"], (cx - 17, 14), (cx - 17, h - 22), 4)
    pygame.draw.line(s, PAL["wood_d"], (cx + 17, 14), (cx + 17, h - 22), 4)
    pygame.draw.line(s, PAL["wood"], (cx - 15, 18), (cx - 15, h - 24), 1)
    pygame.draw.line(s, PAL["wood_d"], (cx - 17, 26), (cx + 17, 26), 4)
    pygame.draw.polygon(s, PAL["roof_d"], [(cx - 25, 16), (cx, 2), (cx + 25, 16)])
    pygame.draw.polygon(s, PAL["roof"], [(cx - 19, 14), (cx, 5), (cx + 19, 14)])
    pygame.draw.line(s, PAL["roof_l"], (cx - 23, 15), (cx, 3), 2)
    pygame.draw.line(s, PAL["wood_l"], (cx, 28), (cx, 40), 1)
    pygame.draw.rect(s, PAL["wood"], (cx - 5, 40, 10, 8))
    pygame.draw.rect(s, PAL["steel_d"], (cx - 5, 42, 10, 2))
    for _ in range(6):
        pygame.draw.rect(s, rng.choice((PAL["moss"], PAL["moss_d"])), (cx - 18 + rng.randrange(0, 34), h - 30 + rng.randrange(0, 12), 3, 2))
    return s


def _signpost():
    s = surface(34, 48)
    pygame.draw.ellipse(s, (4, 8, 12, 80), (8, 42, 18, 6))
    pygame.draw.rect(s, PAL["wood_d"], (14, 12, 6, 34))
    pygame.draw.rect(s, PAL["wood"], (15, 14, 2, 30))
    pygame.draw.polygon(s, PAL["ink"], [(2, 5), (30, 5), (34, 12), (30, 19), (2, 19)])
    pygame.draw.polygon(s, PAL["wood"], [(4, 7), (28, 7), (32, 12), (28, 17), (4, 17)])
    pygame.draw.line(s, PAL["wood_l"], (5, 8), (27, 8))
    pygame.draw.line(s, PAL["wood_d"], (7, 12), (23, 12))
    pygame.draw.line(s, PAL["wood_d"], (7, 15), (18, 15))
    return s


def _lantern_post(frame):
    w, h = 30, 72
    s = surface(w, h)
    cx = 14
    pygame.draw.ellipse(s, (4, 8, 12, 75), (cx - 11, h - 8, 22, 7))
    pygame.draw.rect(s, PAL["slate_d"], (cx - 3, 16, 6, h - 20))
    pygame.draw.rect(s, PAL["slate_l"], (cx - 2, 18, 2, h - 26))
    pygame.draw.rect(s, PAL["stone_d"], (cx - 7, h - 9, 14, 9))
    pygame.draw.rect(s, PAL["stone"], (cx - 6, h - 9, 12, 3))
    pygame.draw.rect(s, PAL["slate_d"], (cx, 14, 13, 3))
    pygame.draw.line(s, PAL["slate_d"], (cx + 2, 23), (cx + 6, 17), 2)
    lx = cx + 11
    pygame.draw.line(s, PAL["slate_d"], (lx, 17), (lx, 22), 2)
    pygame.draw.rect(s, PAL["slate_d"], (lx - 6, 22, 12, 4))
    pygame.draw.rect(s, PAL["slate_d"], (lx - 5, 39, 10, 3))
    pygame.draw.rect(s, PAL["slate_d"], (lx - 5, 26, 10, 13))
    flick = 1 if frame else 0
    s.blit(soft_glow(20, PAL["amber"]), (lx - 20, 32 - 20))
    pygame.draw.rect(s, PAL["amber"], (lx - 4, 27 + flick, 8, 11 - flick))
    pygame.draw.rect(s, PAL["amber_l"], (lx - 2, 29, 4, 6))
    pygame.draw.line(s, PAL["slate_d"], (lx, 26), (lx, 39), 1)
    return s


def _torch_wall(frame):
    s = surface(24, 46)
    fx = 12
    s.blit(soft_glow(19, PAL["amber"]), (fx - 19, 12 - 19))
    pygame.draw.rect(s, PAL["slate_d"], (fx - 5, 32, 10, 5))
    pygame.draw.line(s, PAL["slate_d"], (fx, 34), (fx, 40), 3)
    pygame.draw.line(s, PAL["wood_d"], (fx - 2, 36), (fx - 2, 22), 5)
    pygame.draw.line(s, PAL["wood"], (fx - 3, 34), (fx - 3, 23), 2)
    j = (frame % 3) * 2
    for col, k in ((PAL["crimson"], 1.0), (PAL["orange"], 0.76), (PAL["amber_l"], 0.48)):
        w_ = 9 * k
        pts = [(fx - 1 + (frame % 2), 22 - 16 * k), (fx - 1 + w_ - j * 0.3, 22 - 6 * k), (fx - 1 + w_ * 0.5, 22), (fx - 1 - w_ * 0.5, 22), (fx - 1 - w_ + j * 0.3, 22 - 7 * k)]
        pygame.draw.polygon(s, col, pts)
    return s


def _brazier(frame):
    w, h = 34, 52
    s = surface(w, h)
    cx = 17
    pygame.draw.ellipse(s, (4, 8, 12, 80), (5, h - 8, 24, 6))
    for lx in (cx - 9, cx + 8, cx):
        pygame.draw.line(s, PAL["slate_d"], (cx, h - 18), (lx, h - 3), 3)
    pygame.draw.rect(s, PAL["slate_d"], (cx - 12, 22, 24, 5), border_radius=2)
    pygame.draw.rect(s, PAL["stone_d"], (cx - 13, 26, 26, 8), border_bottom_left_radius=10, border_bottom_right_radius=10)
    pygame.draw.line(s, PAL["steel_d"], (cx - 12, 27), (cx + 12, 27), 2)
    s.blit(soft_glow(22, PAL["amber"]), (cx - 22, 14 - 22))
    pygame.draw.ellipse(s, PAL["amber_d"], (cx - 11, 21, 22, 6))
    j = frame % 3
    for col, k in ((PAL["crimson"], 1.0), (PAL["orange"], 0.78), (PAL["amber_l"], 0.5)):
        w_ = 11 * k
        top = 22 - 20 * k - j * 1.5
        pts = [(cx + (j - 1) * k, top), (cx + w_ * 0.8, 22 - 6 * k), (cx + w_ * 0.4, 22), (cx - w_ * 0.4, 22), (cx - w_ * 0.8, 22 - 6 * k)]
        pygame.draw.polygon(s, col, pts)
    for ex in (cx - 7, cx + 5, cx + 9):
        pygame.draw.rect(s, PAL["amber_l"], (ex, 6 + (j * 3 + ex) % 8, 2, 2))
    return s


def _campfire(frame):
    w, h = 52, 56
    s = surface(w, h)
    cx = 26
    pygame.draw.ellipse(s, (4, 8, 12, 85), (5, h - 13, 42, 10))
    for i in range(9):
        a = i * math.pi / 4.5 + 0.4
        sx_, sy_ = cx + math.cos(a) * 16, h - 13 + math.sin(a) * 7
        pygame.draw.ellipse(s, PAL["stone_d"], (sx_ - 6, sy_ - 4, 12, 8))
        pygame.draw.ellipse(s, PAL["stone"], (sx_ - 5, sy_ - 4, 10, 5))
        s.set_at((int(sx_ - 2), int(sy_ - 3)), PAL["stone_l"])
    pygame.draw.line(s, PAL["wood_d"], (cx - 12, h - 14), (cx + 10, h - 24), 6)
    pygame.draw.line(s, PAL["wood"], (cx - 11, h - 16), (cx + 9, h - 25), 3)
    pygame.draw.line(s, PAL["wood_d"], (cx + 12, h - 14), (cx - 10, h - 24), 6)
    pygame.draw.line(s, PAL["wood"], (cx + 11, h - 16), (cx - 9, h - 25), 3)
    pygame.draw.ellipse(s, PAL["amber_d"], (cx - 12, h - 24, 24, 8))
    s.blit(soft_glow(26, PAL["amber"]), (cx - 26, 14 - 26))
    seq = ((PAL["crimson"], 1.0, 0), (PAL["orange"], 0.8, 1), (PAL["amber"], 0.58, 2), (PAL["amber_l"], 0.36, 3))
    for i, (col, k, off) in enumerate(seq):
        j = (frame + off) % 4
        w_ = 12 * k
        bend = (j - 1.5) * 1.6
        base = h - 23
        pts = [(cx + bend, base - 26 * k - (j % 2) * 3), (cx + w_ + bend * 0.4, base - 9 * k), (cx + w_ * 0.5, base), (cx - w_ * 0.5, base), (cx - w_ + bend * 0.4, base - 10 * k)]
        pygame.draw.polygon(s, col, pts)
    for i in range(4):
        ey = (frame * 9 + i * 13) % 26
        ex = cx - 12 + (i * 7 + frame * 5) % 24
        pygame.draw.rect(s, PAL["amber_l"], (ex, 18 - ey + 10, 2, 2))
    return s


def _waystone(variant, frame):
    active = bool(variant)
    pulse = (0, 1, 2, 1)[frame % 4] if active else 0
    w, h = 54, 88
    s = surface(w, h)
    cx = 27
    pygame.draw.ellipse(s, (4, 8, 12, 85), (5, h - 13, 44, 10))
    for bx, bw in ((cx - 22, 14), (cx + 8, 14), (cx - 8, 16)):
        pygame.draw.ellipse(s, PAL["stone_d"], (bx, h - 15, bw, 11))
        pygame.draw.ellipse(s, PAL["stone"], (bx + 1, h - 15, bw - 2, 6))
    stone, stone_l, stone_d = (92, 100, 118), (132, 142, 162), (50, 56, 78)
    pts = [(cx - 11, h - 10), (cx - 14, 36), (cx - 8, 15), (cx, 6), (cx + 8, 15), (cx + 14, 36), (cx + 11, h - 10)]
    pygame.draw.polygon(s, PAL["ink"], [(cx + (x - cx) * 1.16, h - 10 - (h - 10 - y) * 1.07) for x, y in pts])
    pygame.draw.polygon(s, stone_d, pts)
    pygame.draw.polygon(s, stone, [(cx - 8, h - 11), (cx - 10, 36), (cx - 6, 17), (cx + 1, 10), (cx + 3, 40), (cx, h - 11)])
    pygame.draw.polygon(s, stone_l, [(cx - 8, h - 12), (cx - 10, 36), (cx - 6, 17), (cx - 1, 12), (cx - 4, 36), (cx - 4, h - 12)])
    if active:
        gc, gl = PAL["cyan"], PAL["cyan_l"]
        s.blit(soft_glow(24 + pulse * 3, PAL["cyan"]), (cx - 24 - pulse * 3, 32 - 24 - pulse * 3))
    else:
        gc, gl = (54, 64, 86), (74, 86, 110)
    pygame.draw.circle(s, gc, (cx, 30), 5, 2)
    pygame.draw.line(s, gc, (cx, 38), (cx, 58), 2)
    pygame.draw.line(s, gc, (cx - 5, 45), (cx + 5, 45), 2)
    pygame.draw.line(s, gc, (cx - 5, 56), (cx, 65), 2)
    pygame.draw.line(s, gc, (cx + 5, 56), (cx, 65), 2)
    pygame.draw.circle(s, gl, (cx, 30), 1)
    return s


def _shrine(frame):
    w, h = 62, 92
    s = surface(w, h)
    cx = 31
    pygame.draw.ellipse(s, (4, 8, 12, 85), (6, h - 13, w - 12, 10))
    pygame.draw.rect(s, PAL["stone_d"], (cx - 23, h - 15, 46, 13))
    pygame.draw.rect(s, PAL["stone"], (cx - 23, h - 15, 46, 4))
    pygame.draw.rect(s, PAL["stone_d"], (cx - 18, h - 25, 36, 10))
    pygame.draw.rect(s, PAL["stone"], (cx - 18, h - 25, 36, 3))
    pygame.draw.rect(s, PAL["stone_d"], (cx - 16, 30, 32, h - 53), border_top_left_radius=15, border_top_right_radius=15)
    pygame.draw.rect(s, PAL["stone"], (cx - 13, 33, 26, h - 57), border_top_left_radius=13, border_top_right_radius=13)
    pygame.draw.rect(s, PAL["slate_d"], (cx - 8, 45, 16, h - 70), border_top_left_radius=8, border_top_right_radius=8)
    s.blit(soft_glow(15 + frame, PAL["amber"]), (cx - 15 - frame, h - 60 - 15 - frame))
    _flame(s, cx, h - 36, 8 + frame)
    pygame.draw.polygon(s, PAL["stone_d"], [(cx - 22, 32), (cx, 8), (cx + 22, 32)])
    pygame.draw.polygon(s, PAL["stone"], [(cx - 15, 30), (cx, 13), (cx + 15, 30)])
    pygame.draw.line(s, PAL["stone_l"], (cx - 20, 31), (cx, 10), 2)
    pygame.draw.rect(s, PAL["stone_l"], (cx - 24, 30, 48, 4))
    rng = _rng("shrine")
    for _ in range(14):
        mx, my = cx + rng.randrange(-17, 18), 36 + rng.randrange(0, 34)
        pygame.draw.rect(s, rng.choice((PAL["moss"], PAL["moss_d"], PAL["leaf"])), (mx, my, 3, 2))
    return s


def _relic_pedestal(variant):
    w, h = 46, 60
    s = surface(w, h)
    cx = 23
    pygame.draw.ellipse(s, (4, 8, 12, 85), (6, h - 10, w - 12, 8))
    pygame.draw.rect(s, PAL["stone_d"], (cx - 15, h - 12, 30, 12))
    pygame.draw.rect(s, PAL["stone"], (cx - 15, h - 12, 30, 3))
    pygame.draw.rect(s, PAL["stone_d"], (cx - 9, h - 37, 18, 25))
    pygame.draw.rect(s, PAL["stone"], (cx - 7, h - 37, 12, 23))
    pygame.draw.rect(s, PAL["stone_d"], (cx - 14, h - 43, 28, 7))
    pygame.draw.rect(s, PAL["stone_l"], (cx - 14, h - 43, 28, 2))
    if variant:
        s.blit(soft_glow(19, PAL["amber"]), (cx - 19, 12 - 19))
        pygame.draw.ellipse(s, PAL["amber"], (cx - 6, h - 47, 12, 5))
        pygame.draw.ellipse(s, PAL["amber_l"], (cx - 4, h - 47, 6, 2))
        pygame.draw.line(s, PAL["gold"], (cx, h - 34), (cx, h - 14), 2)
    else:
        pygame.draw.ellipse(s, PAL["slate_d"], (cx - 6, h - 47, 12, 5))
    for i in range(3):
        pygame.draw.rect(s, PAL["gold_d"] if variant else PAL["slate_l"], (cx - 5, h - 31 + i * 5, 10, 1))
    return s


def _chest(variant):
    w, h = 40, 40
    s = surface(w, h)
    pygame.draw.ellipse(s, (4, 8, 12, 85), (3, h - 9, w - 6, 7))
    if variant:
        s.blit(soft_glow(17, PAL["amber"]), (3, 2))
        pygame.draw.rect(s, INKC, (5, 2, 30, 12), border_radius=3)
        pygame.draw.rect(s, PAL["wood_d"], (7, 4, 26, 8))
        pygame.draw.rect(s, PAL["wood"], (8, 4, 24, 3))
        pygame.draw.rect(s, PAL["gold"], (10, 4, 3, 8))
        pygame.draw.rect(s, PAL["gold"], (27, 4, 3, 8))
        pygame.draw.rect(s, INKC, (4, 14, 32, 23), border_radius=2)
        pygame.draw.rect(s, PAL["wood_d"], (6, 14, 28, 8))
        pygame.draw.rect(s, PAL["amber_d"], (8, 14, 24, 3))
        pygame.draw.rect(s, PAL["wood"], (6, 22, 28, 13))
        pygame.draw.rect(s, PAL["wood_d"], (6, 22, 28, 2))
        for bx in (8, 29):
            pygame.draw.rect(s, PAL["steel_d"], (bx, 16, 3, 20))
        pygame.draw.rect(s, PAL["gold"], (17, 22, 6, 7))
        pygame.draw.rect(s, PAL["gold_d"], (19, 24, 2, 3))
    else:
        pygame.draw.rect(s, INKC, (4, 15, 32, 22), border_radius=3)
        pygame.draw.arc(s, INKC, (4, 5, 32, 23), 0, math.pi, 5)
        pygame.draw.rect(s, PAL["wood"], (6, 17, 28, 18), border_radius=2)
        pygame.draw.arc(s, PAL["wood"], (6, 8, 28, 20), 0.12, math.pi - 0.12, 10)
        pygame.draw.line(s, PAL["wood_l"], (8, 16), (14, 11), 2)
        pygame.draw.line(s, PAL["wood_d"], (6, 20), (34, 20), 2)
        for bx in (9, 28):
            pygame.draw.rect(s, PAL["steel_d"], (bx, 15, 3, 20))
        pygame.draw.rect(s, PAL["gold"], (16, 19, 8, 9), border_radius=1)
        pygame.draw.rect(s, PAL["gold_l"], (17, 20, 6, 3))
        pygame.draw.rect(s, INKC, (19, 24, 2, 3))
    return s


def _gate():
    w, h = 92, 144
    s = surface(w, h)
    cx = w // 2
    pygame.draw.rect(s, (22, 26, 38), (0, 12, w, h - 12))
    for dx in (12, cx):
        dw = cx - 12
        pygame.draw.rect(s, (32, 36, 50), (dx, 14, dw, h - 14))
        for bx in range(dx + 6, dx + dw - 4, 10):
            pygame.draw.rect(s, (60, 68, 86), (bx, 15, 4, h - 16))
            pygame.draw.line(s, (92, 100, 124), (bx, 16), (bx, h - 3), 1)
        for by in (48, 90, 128):
            pygame.draw.rect(s, (20, 24, 34), (dx, by, dw, 5))
            pygame.draw.line(s, (80, 90, 112), (dx, by), (dx + dw, by))
    for px_ in (0, w - 14):
        pygame.draw.rect(s, PAL["stone_d"], (px_, 6, 14, h - 6))
        pygame.draw.rect(s, PAL["stone"], (px_ + 2, 6, 5, h - 6))
    pygame.draw.rect(s, PAL["stone_d"], (0, 0, w, 16))
    pygame.draw.rect(s, PAL["stone_l"], (0, 0, w, 4))
    pygame.draw.rect(s, PAL["stone"], (4, 12, w - 8, 4))
    s.blit(soft_glow(36, PAL["crimson"]), (cx - 36, 74 - 36))
    pygame.draw.circle(s, PAL["slate_d"], (cx, 74), 23)
    pygame.draw.circle(s, PAL["crimson"], (cx, 74), 21, 3)
    pygame.draw.circle(s, PAL["amber"], (cx, 74), 15, 2)
    for i in range(6):
        a = i * math.pi / 3
        pygame.draw.line(s, PAL["amber"], (cx + math.cos(a) * 15, 74 + math.sin(a) * 15), (cx + math.cos(a) * 21, 74 + math.sin(a) * 21), 2)
    _star(s, PAL["amber_l"], cx, 74, 9, 3.5, 4, 0)
    for yy in (24, 122):
        for i, xx in enumerate(range(16, w - 16, 9)):
            pygame.draw.circle(s, (104, 112, 132), (xx, yy + (2 if i % 2 else 0)), 3, 1)
    return s


def _bridge_rail():
    s = surface(32, 26)
    pygame.draw.rect(s, PAL["wood_d"], (1, 9, 30, 6))
    pygame.draw.rect(s, PAL["wood"], (1, 9, 30, 3))
    pygame.draw.line(s, PAL["wood_l"], (2, 9), (29, 9))
    for px_ in (3, 14, 25):
        pygame.draw.rect(s, PAL["wood_d"], (px_, 3, 4, 22))
        pygame.draw.rect(s, PAL["wood"], (px_, 3, 2, 20))
        pygame.draw.rect(s, PAL["stone_l"], (px_ - 1, 1, 6, 3))
    rng = _rng("bridge_rail")
    for _ in range(3):
        pygame.draw.rect(s, rng.choice((PAL["moss"], PAL["leaf"])), (rng.randrange(2, 28), rng.randrange(4, 11), 3, 2))
    return s


# ----------------------------------------------------------------------------- props (nature, ruins, interiors, caves)
def _waterfall(frame):
    rng = _rng("waterfall")
    w, h = 124, 152
    s = surface(w, h)
    # basalt cliff face
    pygame.draw.rect(s, (30, 34, 46), (0, 0, w, h))
    for yy in range(0, h, 14):
        off = 0 if (yy // 14) % 2 == 0 else -12
        for xx in range(off, w, 26):
            xa, xb = max(0, xx + 1), min(w, xx + 25)
            if xb - xa < 6:
                continue
            col = _shade((54, 60, 72), rng.uniform(0.82, 1.08))
            pygame.draw.rect(s, col, (xa, yy + 1, xb - xa, 12))
            pygame.draw.line(s, _shade(col, 1.3), (xa, yy + 1), (xb - 1, yy + 1))
            pygame.draw.line(s, _shade(col, 0.62), (xa, yy + 12), (xb - 1, yy + 12))
    # mossy top fringe + side stones
    for _ in range(46):
        mx = rng.randrange(0, w - 3)
        my = rng.choice((0, 1, 2, 3, 103, 104, 118, 134))
        pygame.draw.rect(s, rng.choice((PAL["moss"], PAL["moss_d"], PAL["leaf"], PAL["emerald"])), (mx, my, rng.choice((3, 4, 6)), 2))
    # dark recess behind chute
    pygame.draw.rect(s, (16, 24, 36), (26, 8, 72, h - 26), border_radius=12)
    # falls
    x0, x1 = 32, 92
    y_t, y_b = 2, h - 34
    for x in range(x0, x1):
        t = (x - x0) / max(1, x1 - x0 - 1)
        edge = abs(t - 0.5) * 2
        base = _mix((122, 196, 226), (228, 246, 250), 1.0 - edge * 0.8)
        for y in range(y_t, y_b):
            ph = (y * 0.11 + x * 0.21 + frame * 0.9)
            streak = math.sin(y * 0.35 - frame * 1.6 + x * 1.9)
            v = 0.78 + 0.3 * (0.5 + 0.5 * math.sin(ph * 2.0)) + 0.22 * streak
            if math.sin(x * 0.9 + y * 0.05 + frame) > 0.93:
                v += 0.35
            col = _shade(base, v)
            if y < y_t + 8:
                col = _mix(col, (176, 214, 222), 0.45)
            s.set_at((x, y), col)
    for cx, cw in ((26, 10), (96, 10)):
        pygame.draw.rect(s, (40, 46, 58), (cx, 14, cw, h - 40))
        pygame.draw.line(s, (70, 78, 92), (cx + 1, 18), (cx + 1, h - 30), 2)
        for yy in (30, 52, 74, 98):
            pygame.draw.line(s, (22, 26, 36), (cx, yy), (cx + cw, yy), 2)
    # misty base + pool foam
    s.blit(soft_glow(46, (190, 228, 240)), (w // 2 - 46, h - 54))
    for i in range(4):
        a = (frame + i) % 4
        pygame.draw.ellipse(s, (168, 206, 214, 200), (22 - a * 2, h - 36 + a * 3, 30 + a * 4, 10 + a * 2))
        pygame.draw.ellipse(s, (226, 246, 248, 210), (70 - a * 3, h - 34 + a * 3, 28 + a * 5, 9 + a * 2))
        pygame.draw.ellipse(s, (206, 236, 240, 180), (42, h - 30 + a * 3, 40 + a * 2, 10))
    for _ in range(26):
        mx = rng.randrange(10, w - 10)
        my = h - rng.randrange(14, 40)
        pygame.draw.rect(s, (236, 250, 252), (mx, my + (frame + mx) % 4, 2, 2))
    return s


def _obelisk(frame, variant=0):
    rng = _rng("obelisk", variant)
    w, h = 46, 98
    s = surface(w, h)
    cx = 23
    pygame.draw.ellipse(s, (4, 8, 12, 85), (4, h - 12, w - 8, 10))
    pygame.draw.rect(s, PAL["slate_d"], (cx - 16, h - 12, 32, 12))
    pygame.draw.rect(s, PAL["stone_d"], (cx - 14, h - 11, 28, 4))
    if variant == 1:
        # Weathered mossy grey stone for non-interactive architectural obelisks (no glow)
        stone, stone_l, stone_d = (68, 76, 72), (104, 114, 106), (40, 46, 44)
    else:
        stone, stone_l, stone_d = (58, 66, 86), (98, 108, 134), (34, 40, 56)
    pts = [(cx - 11, h - 11), (cx - 13, 26), (cx, 2), (cx + 13, 26), (cx + 11, h - 11)]
    pygame.draw.polygon(s, stone_d, [(cx, h - 9), (cx - 13, 26), (cx, 3), (cx + 13, 26), (cx + 11, h - 9)])
    pygame.draw.polygon(s, stone, [(cx - 11, h - 12), (cx - 13, 26), (cx, 2), (cx + 1, h - 12)])
    pygame.draw.polygon(s, stone_l, [(cx - 11, h - 13), (cx - 13, 26), (cx, 2), (cx - 6, 28), (cx - 7, h - 13)])
    if variant == 1:
        # Subtle carved stone markings without glowing runes so players don't mistake it for a LoreStele
        carve = (46, 54, 50)
        for i, yy in enumerate((34, 46, 58, 70)):
            pygame.draw.line(s, carve, (cx, yy), (cx - 3 if i % 2 else cx + 3, yy + 4), 1)
            pygame.draw.line(s, carve, (cx - 3 if i % 2 else cx + 3, yy + 4), (cx, yy + 8), 1)
    else:
        pulse = (0, 1, 2, 1)[frame % 4]
        gc = PAL["crystal"]
        gl = PAL["crystal_l"]
        s.blit(soft_glow(14 + pulse * 2, gc), (cx - 14 - pulse * 2, 40 - 14 - pulse * 2))
        for i, yy in enumerate((32, 42, 52, 62, 74)):
            pygame.draw.line(s, gc, (cx, yy), (cx - 4 if i % 2 else cx + 4, yy + 4), 2)
            pygame.draw.line(s, gc, (cx - 4 if i % 2 else cx + 4, yy + 4), (cx, yy + 8), 2)
        pygame.draw.circle(s, gl, (cx, 24), 3)
        pygame.draw.circle(s, PAL["white"], (cx - 1, 23), 1)
    for _ in range(18 if variant == 1 else 12):
        mx, my = cx + rng.randrange(-11, 12), h - rng.randrange(14, 60)
        pygame.draw.rect(s, rng.choice((PAL["moss"], PAL["moss_d"])), (mx, my, 3, 2))
    return s


def _bookshelf(variant, frame):
    rng = _rng("bookshelf", variant)
    w, h = 74, 76
    s = surface(w, h)
    pygame.draw.ellipse(s, (4, 8, 12, 80), (8, h - 11, w - 16, 9))
    wood_d, wood, wood_l = (52, 34, 28), (92, 62, 44), (136, 96, 66)
    pygame.draw.rect(s, PAL["ink"], (2, 2, w - 4, h - 6))
    pygame.draw.rect(s, wood_d, (4, 4, w - 8, h - 10))
    pygame.draw.rect(s, wood, (6, 6, w - 12, h - 15))
    pygame.draw.rect(s, wood_l, (4, 3, w - 8, 3))
    pygame.draw.rect(s, wood_d, (4, h - 9, w - 8, 5))
    palette_cols = ((142, 40, 44), (52, 84, 150), (62, 120, 78), (150, 108, 54), (104, 64, 136), (64, 122, 130), (168, 152, 124), (170, 86, 40))
    for r, (sy, sh) in enumerate(((9, 18), (31, 17), (52, 15))):
        pygame.draw.rect(s, (36, 24, 20), (8, sy + sh, w - 16, 3))
        pygame.draw.line(s, wood_l, (8, sy + sh), (w - 9, sy + sh), 1)
        x = 9
        while x < w - 13:
            bw = rng.randrange(4, 8)
            bh = sh - rng.randrange(0, 5)
            if x + bw > w - 9:
                break
            col = rng.choice(palette_cols)
            if rng.random() < 0.12:
                x += bw + 2  # gap
                continue
            pygame.draw.rect(s, (18, 14, 18), (x, sy + (sh - bh), bw, bh))
            pygame.draw.rect(s, col, (x + 1, sy + (sh - bh) + 1, bw - 1, bh - 1))
            pygame.draw.line(s, _shade(col, 1.35), (x + 1, sy + (sh - bh) + 1), (x + 1, sy + sh - 1), 1)
            if rng.random() < 0.5:
                pygame.draw.rect(s, PAL["gold"], (x + 1, sy + sh - bh + 3, max(1, bw - 2), 1))
            x += bw + 1
    if rng.random() < 0.7:
        for _ in range(5):
            vx = rng.randrange(10, w - 14)
            ln = rng.randrange(6, 20)
            for i in range(ln):
                s.set_at((vx + (1 if i % 4 == 2 else 0), 4 + i), rng.choice((PAL["moss"], PAL["leaf"], PAL["moss_d"])))
    return s


def _lectern(variant, frame):
    w, h = 40, 58
    s = surface(w, h)
    cx = 20
    pygame.draw.ellipse(s, (4, 8, 12, 85), (4, h - 10, w - 8, 8))
    pygame.draw.rect(s, PAL["wood_d"], (cx - 11, h - 11, 22, 10))
    pygame.draw.rect(s, PAL["wood"], (cx - 9, h - 11, 18, 3))
    pygame.draw.rect(s, PAL["wood_d"], (cx - 4, 26, 8, h - 34))
    pygame.draw.rect(s, PAL["wood"], (cx - 3, 28, 3, h - 38))
    pygame.draw.rect(s, PAL["slate_d"], (cx - 8, 22, 16, 6))
    paper = (224, 212, 178) if variant != 2 else (150, 140, 170)
    ink = (70, 58, 46)
    # open book
    pygame.draw.polygon(s, PAL["ink"], [(2, 22), (cx, 18), (cx, 6), (6, 8)])
    pygame.draw.polygon(s, PAL["ink"], [(w - 2, 22), (cx, 18), (cx, 6), (w - 6, 8)])
    pygame.draw.polygon(s, paper, [(4, 21), (cx - 1, 17), (cx - 1, 8), (7, 10)])
    pygame.draw.polygon(s, _shade(paper, 0.86), [(w - 4, 21), (cx + 1, 17), (cx + 1, 8), (w - 7, 10)])
    pygame.draw.line(s, PAL["wood_d"], (cx, 6), (cx, 18), 2)
    for i in range(4):
        yy = 11 + i * 2
        pygame.draw.line(s, ink, (7, yy + 1), (cx - 4, yy), 1)
        pygame.draw.line(s, ink, (cx + 4, yy), (w - 8, yy + 1), 1)
    s.blit(soft_glow(12 if frame % 2 else 9, PAL["cyan"]), (cx - 12, 12))
    pygame.draw.rect(s, PAL["amber"], (4, 18, 4, 3))
    pygame.draw.rect(s, PAL["amber_l"], (5, 18, 2, 1))
    return s


def _log(variant):
    rng = _rng("log", variant)
    w, h = 58, 34
    s = surface(w, h)
    pygame.draw.ellipse(s, (4, 8, 12, 80), (4, h - 9, w - 8, 8))
    pygame.draw.rect(s, PAL["wood_d"], (6, 12, w - 12, 18), border_radius=8)
    pygame.draw.rect(s, PAL["wood"], (7, 13, w - 14, 11), border_radius=5)
    pygame.draw.line(s, PAL["wood_l"], (10, 16), (w - 12, 15), 2)
    for gx in range(14, w - 14, 7):
        pygame.draw.line(s, _shade(PAL["wood_d"], 1.3), (gx, 19), (gx + 5, 20), 1)
    for ex in (7, w - 13):
        pygame.draw.ellipse(s, PAL["wood_l"], (ex, 12, 12, 19))
        pygame.draw.ellipse(s, _shade(PAL["wood"], 1.1), (ex + 2, 15, 8, 13))
        pygame.draw.ellipse(s, PAL["wood_d"], (ex + 4, 18, 4, 7))
        pygame.draw.ellipse(s, PAL["wood_l"], (ex + 5, 20, 2, 3))
    if variant == 0:
        pygame.draw.line(s, PAL["wood_d"], (w - 20, 13), (w - 24, 4), 3)
        pygame.draw.line(s, PAL["wood_d"], (w - 22, 8), (w - 17, 3), 2)
        pygame.draw.ellipse(s, PAL["leaf"], (w - 23, 1, 7, 4))
    for _ in range(7):
        mx, my = rng.randrange(12, w - 12), rng.randrange(13, 22)
        pygame.draw.rect(s, rng.choice((PAL["moss"], PAL["moss_d"], PAL["leaf"])), (mx, my, 3, 2))
    if variant != 2:
        for _ in range(3):
            fx, fy = rng.randrange(10, w - 14), rng.choice((9, 10))
            pygame.draw.circle(s, PAL["crimson"] if variant == 0 else PAL["bone"], (fx, fy), 2)
    return s


def _fern(variant, frame):
    rng = _rng("fern", variant)
    w, h = 40, 36
    s = surface(w, h)
    cx = 20
    # Two-layer base shadow for crisp grounding
    pygame.draw.ellipse(s, (4, 8, 12, 58), (cx - 12, h - 8, 24, 7))
    pygame.draw.ellipse(s, (4, 8, 12, 108), (cx - 8, h - 7, 16, 5))
    sway = (0, 0.4, 0, -0.4)[frame % 4]
    cols = ((PAL["moss_d"], PAL["moss"], PAL["leaf"], PAL["emerald_l"]), (PAL["emerald_d"], PAL["emerald"], PAL["emerald_l"], PAL["leaf_l"]))[variant % 2]
    tip_hl = PAL["leaf_l"] if variant % 2 == 0 else PAL["grass_l"]
    for i in range(7 if variant != 2 else 9):
        a = math.radians(-90 + (i - (3 if variant != 2 else 4)) * 25 + rng.randrange(-5, 6))
        ln = rng.randrange(13, 20 if variant == 0 else 16)
        fx, fy = cx + rng.randrange(-2, 3), h - 7
        for k in range(ln):
            px_ = fx + math.cos(a) * k + math.sin(k * 0.5) * 1.2 * (1 if a > -1.57 else -1) + sway * (k / ln)
            py_ = fy + math.sin(a) * k + 0.045 * k * k
            if k >= ln - 2:
                col = tip_hl
            elif k < ln * 0.25:
                col = cols[0]
            elif k < ln * 0.45:
                col = cols[1]
            else:
                col = cols[2] if k % 3 else cols[3]
            pygame.draw.rect(s, col, (int(px_), int(py_), 2, 2))
            if k > 3 and k % 2 == 0:
                side = 1 if (k // 2) % 2 == 0 else -1
                lx = px_ + side * (2 + k * 0.14)
                pygame.draw.rect(s, tip_hl if k >= ln - 4 else (cols[3] if k % 4 == 0 else cols[2]), (int(lx), int(py_) + (1 if side > 0 else -1), 2, 2))
    return s


def _reeds(variant, frame):
    rng = _rng("reeds", variant)
    w, h = 44, 54
    s = surface(w, h)
    # Grounded base shadow rim beneath reed clump
    pygame.draw.ellipse(s, (4, 8, 12, 68), (5, h - 9, w - 10, 8))
    pygame.draw.ellipse(s, (4, 8, 12, 108), (9, h - 8, w - 18, 5))
    sway = (0, 1, 0, 0)[frame % 4]
    for i in range(7 + variant):
        x = 8 + i * 4 + rng.randrange(-1, 2)
        ln = rng.randrange(22, 42)
        col = rng.choice((PAL["moss"], PAL["emerald"], PAL["grass_l"], PAL["moss_d"]))
        base_col = PAL["moss_d"] if i % 2 == 0 else PAL["emerald_d"]
        for k in range(ln):
            xx = x + int(math.sin(k * 0.09 + i) * 2.4) + (sway if k > ln - 10 else 0)
            if 0 <= xx < w and 0 <= h - 4 - k < h:
                c_draw = base_col if k < 7 else (PAL["leaf_l"] if k >= ln - 2 else col)
                s.set_at((xx, h - 4 - k), c_draw)
                if k % 3 == 0 and xx + 1 < w:
                    s.set_at((xx + 1, h - 4 - k), _shade(c_draw, 1.25))
        if i % 2 == 0:
            top = h - 4 - ln
            hx = x + int(math.sin(ln * 0.09 + i) * 2.4) + sway
            pygame.draw.rect(s, PAL["wood_d"], (hx, top - 7, 3, 9), border_radius=1)
            if 0 <= hx + 1 < w and 0 <= top - 6 < h:
                s.set_at((hx + 1, top - 6), PAL["wood"])
                if 0 <= top - 7 < h:
                    s.set_at((hx + 1, top - 7), PAL["sand_l"] if "sand_l" in PAL else _shade(PAL["wood"], 1.28))
    rng2 = _rng("reeds_water", variant)
    for _ in range(4):
        yy = h - rng2.randrange(2, 8)
        pygame.draw.line(s, PAL["water_l"], (rng2.randrange(3, 12), yy), (rng2.randrange(30, 40), yy), 1)
    return s


def _mushroom_giant(variant, frame):
    w, h = 46, 58
    s = surface(w, h)
    cx = 23
    glowc = (PAL["cyan"], PAL["purple"], PAL["crimson"])[variant % 3]
    glowl = (PAL["cyan_l"], PAL["purple_l"], PAL["amber_l"])[variant % 3]
    pulse = (frame + variant) % 2
    pygame.draw.ellipse(s, (4, 8, 12, 80), (6, h - 10, w - 12, 8))
    s.blit(soft_glow(18 + pulse * 2, glowc), (cx - 18 - pulse * 2, 20 - 18 - pulse * 2))
    pygame.draw.rect(s, (214, 206, 196), (cx - 6, 26, 12, h - 32), border_bottom_left_radius=4, border_bottom_right_radius=4)
    pygame.draw.rect(s, (168, 160, 156), (cx + 1, 28, 4, h - 36))
    pygame.draw.ellipse(s, (34, 40, 56), (cx - 3, 25, 8, 5))
    # cap
    cap = (cx - 19, 30), (cx - 20, 22), (cx - 12, 10), (cx, 5), (cx + 12, 10), (cx + 20, 22), (cx + 19, 30)
    inner = (cx - 16, 28), (cx - 16, 22), (cx - 9, 12), (cx, 8), (cx + 9, 12), (cx + 16, 22), (cx + 16, 28)
    pygame.draw.polygon(s, (30, 36, 50), [(x + (2 if x > cx else -2), y + 2) for x, y in cap])
    pygame.draw.polygon(s, _shade(glowc, 0.62), cap)
    pygame.draw.polygon(s, _shade(glowc, 0.85), inner)
    pygame.draw.ellipse(s, _shade(glowc, 0.48), (cx - 16, 25, 32, 8))
    for sx_, sy_, sr in ((cx - 10, 17, 3), (cx + 7, 14, 2), (cx + 12, 22, 3), (cx - 3, 11, 2), (cx - 14, 25, 2), (cx + 2, 24, 2)):
        pygame.draw.circle(s, glowl, (sx_, sy_), sr)
        s.set_at((sx_ - 1, sy_ - 1), PAL["white"])
    for _ in range(4):
        pygame.draw.rect(s, _shade(glowc, 0.5), (cx - 12 + _, 36 + _ * 4, 3, 2))
    return s


def _stalagmite(variant):
    rng = _rng("stalagmite", variant)
    w, h = 34, 62
    s = surface(w, h)
    cx = 17
    pygame.draw.ellipse(s, (4, 8, 12, 85), (4, h - 9, w - 8, 8))
    pts = [(4, h - 5), (8, h - 26), (13, h - 48), (cx, 4), (22, h - 40), (27, h - 20), (30, h - 5)]
    pygame.draw.polygon(s, (28, 28, 44), pts)
    pygame.draw.polygon(s, (58, 52, 80), [(6, h - 7), (10, h - 28), (14, h - 46), (cx - 1, 8), (cx - 2, h - 8)])
    pygame.draw.polygon(s, (88, 80, 116), [(8, h - 10), (11, h - 30), (14, h - 44), (cx - 3, 16), (cx - 4, h - 12)])
    pygame.draw.line(s, (140, 128, 172), (13, h - 46), (cx - 3, 12), 1)
    if variant != 1:
        s.blit(soft_glow(10, PAL["crystal"]), (cx - 10, h - 34))
        for cx2, cy2 in ((cx - 4, h - 30), (cx + 2, h - 22), (cx - 1, h - 14)):
            pygame.draw.rect(s, PAL["crystal_l"], (cx2, cy2, 2, 2))
    return s


def _crystal_big(frame, variant=0):
    w, h = 58, 74
    s = surface(w, h)
    cx = 29
    c1, c2, c3 = ((PAL["crystal"], PAL["crystal_l"], PAL["crystal_d"]), (PAL["cyan"], PAL["cyan_l"], PAL["purple_d"]), (PAL["purple"], PAL["purple_l"], PAL["purple_d"]))[variant % 3]
    pulse = (0, 1, 2, 1)[frame % 4]
    s.blit(soft_glow(28 + pulse * 3, c1), (cx - 28 - pulse * 3, 34 - 28 - pulse * 3))
    pygame.draw.ellipse(s, (4, 8, 12, 85), (6, h - 11, w - 12, 10))
    for bx, by, bh, bw in ((cx - 11, h - 12, 22, 12), (cx + 2, h - 12, 16, 10)):
        pygame.draw.polygon(s, c3, [(bx - bw, by), (bx - bw + 3, by - 8), (bx + bw - 3, by - 8), (bx + bw, by)])
        pygame.draw.polygon(s, c1, [(bx - bw + 3, by - 8), (bx + bw - 3, by - 8), (bx + bw - 5, by - 2), (bx - bw + 4, by - 2)])
    shards = ((cx - 7, h - 14, 0, 44, 9), (cx + 5, h - 14, 14, 56, 11), (cx - 14, h - 12, -16, 26, 7))
    for sx_, sy_, lean, hh, hw in shards:
        tipx, tipy = sx_ + lean, sy_ - hh
        pts = [(sx_ - hw, sy_), (sx_ - hw + 2, sy_ - hh * 0.55), (tipx, tipy), (sx_ + hw - 2, sy_ - hh * 0.55), (sx_ + hw, sy_)]
        pygame.draw.polygon(s, c3, [(sx_ + hw, sy_), (sx_ + hw - 2, sy_ - hh * 0.55), (tipx, tipy), (sx_ + 1, tipy + 12), (sx_ + 2, sy_)])
        pygame.draw.polygon(s, c1, [(sx_ - hw, sy_), (sx_ - hw + 2, sy_ - hh * 0.55), (tipx, tipy), (sx_ + 1, tipy + 12), (sx_ - 1, sy_)])
        pygame.draw.polygon(s, c2, [(sx_ - hw + 2, sy_ - 2), (sx_ - hw + 4, sy_ - hh * 0.55), (tipx + 1, tipy + 6), (sx_ - 3, tipy + 18), (sx_ - 4, sy_ - 4)])
        pygame.draw.line(s, (255, 255, 255), (tipx + 1, tipy + 4), (sx_ - 3, tipy + 18), 1)
    for _ in range(3 + pulse):
        fx = cx + (frame * 7 + _ * 11 + variant * 5) % 30 - 15
        fy = 8 + (frame * 9 + _ * 13) % 34
        s.set_at((fx, fy), c2)
        s.set_at((fx + 1, fy), c1)
    return s


def _crystal_small(variant, frame):
    w, h = 28, 30
    s = surface(w, h)
    rng = _rng("crystal_small", variant)
    c1, c2, c3 = ((PAL["crystal"], PAL["crystal_l"], PAL["crystal_d"]), (PAL["cyan"], PAL["cyan_l"], PAL["purple_d"]), (PAL["purple"], PAL["purple_l"], PAL["purple_d"]))[variant % 3]
    s.blit(soft_glow(12, c1), (2, 4))
    pygame.draw.ellipse(s, (4, 8, 12, 80), (3, h - 6, w - 6, 6))
    for _ in range(3):
        bx = rng.randrange(8, 22)
        hh = rng.randrange(10, 20)
        hw = rng.randrange(3, 6)
        pts = [(bx - hw, h - 5), (bx - hw + 1, h - 5 - hh * 0.6), (bx, h - 5 - hh), (bx + hw - 1, h - 5 - hh * 0.6), (bx + hw, h - 5)]
        pygame.draw.polygon(s, c3, pts)
        pygame.draw.polygon(s, c1, [(bx - hw, h - 5), (bx - hw + 1, h - 5 - hh * 0.6), (bx, h - 5 - hh), (bx, h - 5)])
        pygame.draw.line(s, c2, (bx, h - 5 - hh + 2), (bx - hw + 2, h - 5 - hh * 0.5), 1)
    if frame % 2:
        s.set_at((w - 5, 5), c2)
    return s


def _crystal_cluster(frame, variant=0):
    w, h = 46, 50
    s = surface(w, h)
    rng = _rng("crystal_cluster", variant)
    c1, c2, c3 = ((PAL["crystal"], PAL["crystal_l"], PAL["crystal_d"]), (PAL["cyan"], PAL["cyan_l"], PAL["purple_d"]), (PAL["purple"], PAL["purple_l"], PAL["purple_d"]))[variant % 3]
    pulse = (0, 1, 0, -1)[frame % 4]
    s.blit(soft_glow(20 + pulse * 2, c1), (3 - pulse * 2, 14 - pulse * 2))
    pygame.draw.ellipse(s, (4, 8, 12, 85), (4, h - 8, w - 8, 7))
    shards = ((12, h - 7, -7, 22, 6), (24, h - 7, 2, 36, 8), (36, h - 7, 9, 25, 6), (18, h - 7, -2, 16, 5), (31, h - 7, 4, 15, 4))
    for sx_, sy_, lean, hh, hw in shards:
        tipx, tipy = sx_ + lean, sy_ - hh
        pygame.draw.polygon(s, c3, [(sx_ - hw, sy_), (sx_ - hw + 2, sy_ - hh * 0.55), (tipx, tipy), (sx_ + hw - 2, sy_ - hh * 0.55), (sx_ + hw, sy_)])
        pygame.draw.polygon(s, c1, [(sx_ - hw, sy_), (sx_ - hw + 2, sy_ - hh * 0.55), (tipx, tipy), (sx_, sy_)])
        pygame.draw.line(s, c2, (tipx + 1, tipy + 2), (sx_ - 2, sy_ - 3), 1)
    for _ in range(4):
        fx = 6 + (rng.randrange(0, 34) + frame * 3) % 34
        fy = 4 + rng.randrange(0, 22)
        pygame.draw.rect(s, c2, (fx, fy, 2, 2))
    return s


# ----------------------------------------------------------------------------- prop registry
from highland_sprites import HIGHLAND_PROP_FRAMES, HIGHLAND_PROP_NAMES, highland_prop_art, spear_knight_surf

PROP_FRAMES = {
    "campfire": (4, 10), "shrine": (3, 6), "waystone": (4, 5), "lantern_post": (2, 4),
    "torch_wall": (3, 10), "brazier": (3, 9), "waterfall": (4, 10), "obelisk": (4, 3),
    "lectern": (2, 3), "fern": (4, 0.9), "reeds": (4, 0.8), "mushroom_giant": (1, 0),
    "crystal_big": (4, 4), "crystal_small": (2, 2), "crystal_cluster": (4, 5),
    "tree_oak": (2, 0.45), "tree_pine": (2, 0.40), "tree_willow": (2, 0.48), "tree_dead": (1, 0), "tree_dead_ash": (1, 0),
    "giant_oak": (2, 0.34), "giant_willow": (2, 0.36), "giant_dead": (1, 0),
    "bookshelf": (1, 1),
}


# ----------------------------------------------------------------------------- abandoned architecture (2D procedural)
def _arch_palette(variant):
    v = int(variant) % 3
    if v == 1:  # Mirewood mossy swamp stone
        return {
            "base": (72, 82, 76), "light": (108, 122, 110), "dark": (42, 50, 46),
            "edge": (24, 30, 28), "moss": (66, 112, 68), "moss_l": (96, 148, 86),
            "wood": (78, 60, 44), "wood_l": (106, 82, 58), "rust": (96, 62, 46),
        }
    if v == 2:  # Maniac ashen cracked stone
        return {
            "base": (76, 74, 78), "light": (112, 108, 114), "dark": (44, 42, 48),
            "edge": (24, 22, 26), "moss": (88, 68, 64), "moss_l": (118, 92, 86),
            "wood": (68, 56, 52), "wood_l": (94, 78, 72), "rust": (116, 66, 52),
        }
    # Citadel weathered limestone & moss
    return {
        "base": (96, 100, 108), "light": (136, 140, 148), "dark": (56, 60, 68),
        "edge": (28, 30, 36), "moss": (74, 114, 62), "moss_l": (108, 150, 84),
        "wood": (96, 70, 48), "wood_l": (128, 94, 64), "rust": (104, 64, 46),
    }


def _ao_shadow(s, cx, cy, rx, ry, alpha=95):
    sh = surface(rx * 2 + 4, ry * 2 + 4)
    pygame.draw.ellipse(sh, (8, 10, 16, alpha), (2, 2, rx * 2, ry * 2))
    s.blit(sh, (cx - rx - 2, cy - ry - 2))


def _ruined_tower(variant=0):
    p = _arch_palette(variant)
    s = surface(84, 108)
    _ao_shadow(s, 42, 96, 34, 11, 105)
    # Cylindrical broken tower body
    pts = [(18, 94), (16, 54), (20, 26), (30, 18), (40, 28), (49, 14), (60, 22), (66, 44), (68, 94)]
    pygame.draw.polygon(s, p["dark"], pts)
    pygame.draw.polygon(s, p["base"], [(18, 94), (17, 54), (21, 27), (30, 19), (40, 29), (49, 15), (56, 20), (54, 94)])
    pygame.draw.polygon(s, p["light"], [(19, 92), (18, 54), (22, 28), (30, 20), (35, 25), (34, 92)])
    pygame.draw.polygon(s, p["edge"], pts, 2)
    # Horizontal stone courses & cracks
    for yy in (40, 56, 72, 84):
        pygame.draw.line(s, p["dark"], (19, yy), (65, yy), 1)
    pygame.draw.line(s, p["edge"], (34, 34), (40, 52), 1)
    pygame.draw.line(s, p["edge"], (40, 52), (37, 68), 1)
    # Arch doorway & dark interior
    pygame.draw.rect(s, (16, 18, 24), (34, 70, 16, 24))
    pygame.draw.ellipse(s, (16, 18, 24), (34, 62, 16, 16))
    pygame.draw.arc(s, p["light"], (33, 61, 18, 18), 0, math.pi, 2)
    # Narrow slit window
    pygame.draw.rect(s, (14, 16, 22), (28, 42, 5, 11))
    # Moss caps & fallen rubble at base
    for mx, my, mr in ((23, 27, 6), (48, 19, 5), (22, 92, 7), (60, 91, 8)):
        pygame.draw.circle(s, p["moss"], (mx, my), mr)
        pygame.draw.circle(s, p["moss_l"], (mx - 1, my - 1), max(2, mr - 2))
    return s


def _broken_wall_corner(variant=0):
    p = _arch_palette(variant)
    s = surface(76, 66)
    _ao_shadow(s, 38, 56, 32, 9, 95)
    # L-shaped jagged stone corner
    left = [(10, 54), (10, 20), (22, 14), (36, 22), (36, 54)]
    right = [(36, 54), (36, 22), (50, 26), (62, 34), (66, 54)]
    pygame.draw.polygon(s, p["base"], left)
    pygame.draw.polygon(s, p["light"], [(10, 54), (10, 20), (22, 14), (24, 54)])
    pygame.draw.polygon(s, p["dark"], right)
    pygame.draw.polygon(s, p["edge"], left, 2)
    pygame.draw.polygon(s, p["edge"], right, 2)
    for yy in (32, 44):
        pygame.draw.line(s, p["dark"], (12, yy), (35, yy), 1)
        pygame.draw.line(s, p["edge"], (37, yy + 3), (62, yy + 3), 1)
    for mx, my, mr in ((16, 19, 5), (27, 19, 4), (48, 28, 5), (60, 52, 6)):
        pygame.draw.circle(s, p["moss"], (mx, my), mr)
        pygame.draw.circle(s, p["moss_l"], (mx - 1, my - 1), max(2, mr - 2))
    return s


def _collapsed_arch(variant=0):
    p = _arch_palette(variant)
    s = surface(88, 72)
    _ao_shadow(s, 44, 62, 36, 10, 95)
    # Left upright pier
    pygame.draw.rect(s, p["base"], (10, 18, 16, 44))
    pygame.draw.rect(s, p["light"], (10, 18, 6, 44))
    pygame.draw.rect(s, p["edge"], (10, 18, 16, 44), 2)
    # Curved broken arch arm
    arm = [(14, 18), (28, 8), (48, 8), (54, 16), (40, 20), (26, 24)]
    pygame.draw.polygon(s, p["base"], arm)
    pygame.draw.polygon(s, p["light"], arm[:4] + [(26, 16)])
    pygame.draw.polygon(s, p["edge"], arm, 2)
    # Right stubby broken pier
    stub = [(60, 62), (60, 42), (72, 36), (78, 44), (78, 62)]
    pygame.draw.polygon(s, p["dark"], stub)
    pygame.draw.polygon(s, p["edge"], stub, 2)
    # Fallen voussoir blocks between piers
    for bx, by, bw, bh in ((34, 52, 12, 8), (46, 54, 10, 7), (41, 47, 9, 6)):
        pygame.draw.rect(s, p["base"], (bx, by, bw, bh))
        pygame.draw.rect(s, p["edge"], (bx, by, bw, bh), 1)
    for mx, my, mr in ((26, 12, 5), (42, 10, 4), (66, 39, 5)):
        pygame.draw.circle(s, p["moss"], (mx, my), mr)
        pygame.draw.circle(s, p["moss_l"], (mx - 1, my - 1), max(1, mr - 2))
    return s


def _broken_colonnade(variant=0):
    p = _arch_palette(variant)
    s = surface(96, 68)
    _ao_shadow(s, 48, 58, 40, 9, 90)
    # Base plinth strip
    pygame.draw.rect(s, p["dark"], (6, 50, 84, 10))
    pygame.draw.rect(s, p["edge"], (6, 50, 84, 10), 1)
    # Three pillars of varied broken heights
    specs = ((14, 14, 38), (42, 26, 26), (70, 18, 34))
    for px, top, hh in specs:
        pygame.draw.rect(s, p["base"], (px, top, 12, hh))
        pygame.draw.rect(s, p["light"], (px, top, 5, hh))
        pygame.draw.line(s, p["dark"], (px + 8, top + 3), (px + 8, top + hh - 2), 1)
        pygame.draw.rect(s, p["edge"], (px, top, 12, hh), 1)
        pygame.draw.circle(s, p["moss"], (px + 6, top), 4)
    # Cracked partial lintel connecting left & middle pillar
    pygame.draw.polygon(s, p["base"], [(10, 14), (29, 12), (46, 24), (44, 28), (24, 19), (10, 19)])
    pygame.draw.polygon(s, p["edge"], [(10, 14), (29, 12), (46, 24), (44, 28), (24, 19), (10, 19)], 1)
    return s


def _abandoned_hut(variant=0):
    p = _arch_palette(variant)
    s = surface(84, 78)
    _ao_shadow(s, 42, 68, 36, 10, 100)
    # Weathered timber walls
    pygame.draw.rect(s, p["wood"], (16, 36, 52, 32))
    pygame.draw.rect(s, p["wood_l"], (16, 36, 18, 32))
    pygame.draw.rect(s, p["edge"], (16, 36, 52, 32), 2)
    for xx in (28, 40, 52, 60):
        pygame.draw.line(s, p["dark"], (xx, 36), (xx, 67), 1)
    # Dark collapsed doorway
    pygame.draw.rect(s, (14, 14, 18), (34, 48, 14, 20))
    pygame.draw.rect(s, p["edge"], (34, 48, 14, 20), 1)
    # Mossy slanted roof with broken hole
    roof = [(8, 40), (24, 18), (58, 16), (76, 40)]
    pygame.draw.polygon(s, p["dark"], roof)
    pygame.draw.polygon(s, p["wood_l"], [(10, 39), (25, 19), (44, 18), (34, 39)])
    pygame.draw.polygon(s, p["edge"], roof, 2)
    # Hole in roof showing dark rafters
    pygame.draw.polygon(s, (16, 16, 20), [(44, 24), (56, 23), (60, 32), (46, 33)])
    for rx, ry, rr in ((22, 24, 6), (34, 20, 7), (52, 36, 5), (18, 66, 6)):
        pygame.draw.circle(s, p["moss"], (rx, ry), rr)
        pygame.draw.circle(s, p["moss_l"], (rx - 1, ry - 1), max(2, rr - 2))
    return s


def _crypt_ruin(variant=0):
    p = _arch_palette(variant)
    s = surface(76, 70)
    _ao_shadow(s, 38, 60, 30, 9, 100)
    body = [(14, 58), (12, 28), (38, 10), (64, 28), (62, 58)]
    pygame.draw.polygon(s, p["base"], body)
    pygame.draw.polygon(s, p["light"], [(14, 58), (12, 28), (38, 10), (38, 58)])
    pygame.draw.polygon(s, p["edge"], body, 2)
    # Arch tomb entrance
    pygame.draw.rect(s, (12, 13, 18), (28, 36, 20, 22))
    pygame.draw.ellipse(s, (12, 13, 18), (28, 26, 20, 20))
    pygame.draw.arc(s, p["light"], (27, 25, 22, 22), 0, math.pi, 2)
    # Cross relief carved above entrance
    pygame.draw.line(s, p["light"], (38, 15), (38, 25), 2)
    pygame.draw.line(s, p["light"], (33, 19), (43, 19), 2)
    for mx, my, mr in ((22, 20, 5), (54, 22, 4), (16, 56, 6), (60, 56, 5)):
        pygame.draw.circle(s, p["moss"], (mx, my), mr)
    return s


def _rusty_gate(variant=0):
    p = _arch_palette(variant)
    s = surface(74, 62)
    _ao_shadow(s, 37, 54, 30, 7, 85)
    # Two stone side posts
    for px in (6, 56):
        pygame.draw.rect(s, p["base"], (px, 14, 12, 42))
        pygame.draw.rect(s, p["light"], (px, 14, 4, 42))
        pygame.draw.rect(s, p["edge"], (px, 14, 12, 42), 2)
        pygame.draw.circle(s, p["moss"], (px + 6, 14), 4)
    # Crooked rusted iron bars
    for i, bx in enumerate((22, 29, 36, 43, 50)):
        tilt = (i - 2) * 1.4
        pygame.draw.line(s, p["rust"], (bx, 52), (int(bx + tilt), 18 + abs(i - 2) * 2), 3)
        pygame.draw.line(s, (150, 92, 64), (bx, 52), (int(bx + tilt), 24 + abs(i - 2) * 2), 1)
    pygame.draw.line(s, p["rust"], (18, 28), (56, 30), 3)
    pygame.draw.line(s, p["rust"], (18, 44), (56, 42), 3)
    return s


def _fallen_statue(variant=0):
    p = _arch_palette(variant)
    s = surface(74, 40)
    _ao_shadow(s, 37, 30, 30, 8, 90)
    # Broken pedestal + toppled torso & head
    pygame.draw.rect(s, p["dark"], (6, 14, 16, 18))
    pygame.draw.rect(s, p["edge"], (6, 14, 16, 18), 1)
    torso = [(22, 26), (34, 14), (52, 16), (56, 28), (24, 30)]
    pygame.draw.polygon(s, p["base"], torso)
    pygame.draw.polygon(s, p["light"], torso[:3] + [(34, 24)])
    pygame.draw.polygon(s, p["edge"], torso, 2)
    pygame.draw.circle(s, p["light"], (60, 22), 6)
    pygame.draw.circle(s, p["edge"], (60, 22), 6, 1)
    for mx, my, mr in ((30, 20, 4), (44, 19, 5), (14, 14, 4)):
        pygame.draw.circle(s, p["moss"], (mx, my), mr)
        pygame.draw.circle(s, p["moss_l"], (mx - 1, my - 1), max(1, mr - 2))
    return s


def _dry_well(variant=0):
    p = _arch_palette(variant)
    s = surface(54, 52)
    _ao_shadow(s, 27, 44, 22, 8, 95)
    # Low stone cylinder
    pygame.draw.rect(s, p["base"], (10, 24, 34, 20))
    pygame.draw.rect(s, p["light"], (10, 24, 11, 20))
    pygame.draw.ellipse(s, p["dark"], (10, 18, 34, 12))
    pygame.draw.ellipse(s, (12, 14, 20), (14, 20, 26, 8))
    pygame.draw.rect(s, p["edge"], (10, 24, 34, 20), 2)
    pygame.draw.ellipse(s, p["edge"], (10, 18, 34, 12), 2)
    # Broken wooden hoist frame
    pygame.draw.line(s, p["wood"], (12, 26), (12, 8), 3)
    pygame.draw.line(s, p["wood"], (42, 26), (42, 12), 3)
    pygame.draw.line(s, p["wood_l"], (10, 10), (43, 14), 3)
    pygame.draw.circle(s, p["moss"], (16, 42), 5)
    pygame.draw.circle(s, p["moss_l"], (38, 22), 4)
    return s


def _mossy_fountain(variant=0):
    p = _arch_palette(variant)
    s = surface(76, 56)
    _ao_shadow(s, 38, 46, 32, 9, 95)
    # Outer basin rim
    pygame.draw.ellipse(s, p["base"], (6, 20, 64, 28))
    pygame.draw.ellipse(s, p["dark"], (12, 24, 52, 18))
    pygame.draw.ellipse(s, p["edge"], (6, 20, 64, 28), 2)
    # Cracked central pedestal
    pygame.draw.rect(s, p["base"], (31, 10, 14, 24))
    pygame.draw.rect(s, p["light"], (31, 10, 5, 24))
    pygame.draw.ellipse(s, p["light"], (24, 6, 28, 10))
    pygame.draw.ellipse(s, p["edge"], (24, 6, 28, 10), 1)
    # Moss & rubble inside dry basin
    for mx, my, mr in ((20, 32, 6), (52, 34, 5), (36, 12, 4), (16, 42, 5)):
        pygame.draw.circle(s, p["moss"], (mx, my), mr)
        pygame.draw.circle(s, p["moss_l"], (mx - 1, my - 1), max(1, mr - 2))
    return s


_PROP_ALIASES = {
    "house_a": ("house", 0), "house_b": ("house", 1), "house_c": ("house", 2), "house_d": ("house", 3), "house_e": ("house", 4),
    "pillar": ("pillar", True), "pillar_intact": ("pillar", False),
    "gate_sealed": ("gate", 0), "fountain_broken": ("fountain", 0),
}

PROP_NAMES = ("tree_oak", "tree_pine", "tree_willow", "tree_dead", "bush", "rock", "rubble", "pillar", "pillar_intact",
              "arch", "statue", "fountain_broken", "ruin_wall", "house_a", "house_b", "house_c", "house_d", "house_e",
              "shop_stall", "forge", "well", "signpost", "lantern_post", "torch_wall", "brazier",
              "campfire", "waystone", "shrine", "relic_pedestal", "chest", "gate_sealed", "bridge_rail",
              "waterfall", "obelisk", "bookshelf", "lectern", "log", "fern", "reeds", "mushroom_giant",
              "stalagmite", "crystal_big", "crystal_small", "crystal_cluster",
              "tree_dead_ash", "bone_pile", "skull", "ribcage", "bone_shard", "stump_dead", "dead_branch", "ash_tuft",
              "giant_oak", "giant_willow", "giant_dead",
              "ruined_tower", "broken_wall_corner", "collapsed_arch", "broken_colonnade",
              "abandoned_hut", "crypt_ruin", "rusty_gate", "fallen_statue", "dry_well", "mossy_fountain") + HIGHLAND_PROP_NAMES
PROP_FRAMES.update(HIGHLAND_PROP_FRAMES)


def _prop_art(name, variant, frame):
    spec = _PROP_ALIASES.get(name)
    if spec is not None:
        name, variant = spec[0], spec[1] if isinstance(spec[1], bool) else variant
        if spec[0] == "house":
            return _house(spec[1])
        if spec[0] == "gate":
            return _gate()
        if spec[0] == "pillar" and isinstance(spec[1], bool):
            return _pillar(variant, broken=spec[1])
    def _scale_tree(surf, factor):
        w, h = surf.get_size()
        return pygame.transform.smoothscale(surf, (max(4, int(round(w * factor))), max(4, int(round(h * factor)))))

    if name == "tree_oak":
        return _scale_tree(_tree_oak(variant, frame), 1.20)
    if name == "tree_pine":
        return _scale_tree(_tree_pine(variant, frame), 1.20)
    if name == "tree_willow":
        return _scale_tree(_tree_willow(variant, frame), 1.20)
    if name == "tree_dead":
        return _scale_tree(_tree_dead(variant, frame), 1.22)
    if name == "tree_dead_ash":
        return _scale_tree(_tree_dead_ash(variant, frame), 1.22)
    if name == "giant_oak":
        return _scale_tree(_tree_oak(variant, frame), 1.62)
    if name == "giant_willow":
        return _scale_tree(_tree_willow(variant, frame), 1.58)
    if name == "giant_dead":
        base_fn = _tree_dead_ash if int(variant) == 2 else _tree_dead
        return _scale_tree(base_fn(variant, 0), 1.68)
    if name == "bone_pile":
        return _bone_pile(variant)
    if name == "skull":
        return _skull(variant)
    if name == "ribcage":
        return _ribcage(variant)
    if name == "bone_shard":
        return _bone_shard(variant)
    if name == "stump_dead":
        return _stump_dead(variant)
    if name == "dead_branch":
        return _dead_branch(variant)
    if name == "ash_tuft":
        return _ash_tuft(variant)
    if name == "bush":
        return _bush(variant, frame, big=variant == 2)
    if name == "rock":
        return _rock(variant)
    if name == "rubble":
        return _rubble(variant)
    if name == "pillar":
        return _pillar(variant, broken=True)
    if name == "pillar_intact":
        return _pillar(variant, broken=False)
    if name == "arch":
        return _arch(variant)
    if name == "statue":
        return _statue(variant)
    if name == "fountain":
        return _fountain(variant)
    if name == "ruin_wall":
        return _ruin_wall(variant)
    if name == "house":
        return _house(variant)
    if name == "shop_stall":
        return _shop_stall()
    if name == "forge":
        return _forge()
    if name == "well":
        return _well()
    if name == "signpost":
        return _signpost()
    if name == "lantern_post":
        return _lantern_post(frame)
    if name == "torch_wall":
        return _torch_wall(frame)
    if name == "brazier":
        return _brazier(frame)
    if name == "campfire":
        return _campfire(frame)
    if name == "waystone":
        return _waystone(variant, frame)
    if name == "shrine":
        return _shrine(frame)
    if name == "relic_pedestal":
        return _relic_pedestal(variant)
    if name == "chest":
        return _chest(variant)
    if name == "gate":
        return _gate()
    if name == "bridge_rail":
        return _bridge_rail()
    if name == "waterfall":
        return _waterfall(frame)
    if name == "obelisk":
        return _obelisk(frame, variant)
    if name == "bookshelf":
        return _bookshelf(variant, frame)
    if name == "lectern":
        return _lectern(variant, frame)
    if name == "log":
        return _log(variant)
    if name == "fern":
        return _fern(variant, frame)
    if name == "reeds":
        return _reeds(variant, frame)
    if name == "mushroom_giant":
        return _mushroom_giant(variant, frame)
    if name == "stalagmite":
        return _stalagmite(variant)
    if name == "crystal_big":
        return _crystal_big(frame, variant)
    if name == "crystal_small":
        return _crystal_small(variant, frame)
    if name == "crystal_cluster":
        return _crystal_cluster(frame, variant)
    if name == "ruined_tower":
        return _ruined_tower(variant)
    if name == "broken_wall_corner":
        return _broken_wall_corner(variant)
    if name == "collapsed_arch":
        return _collapsed_arch(variant)
    if name == "broken_colonnade":
        return _broken_colonnade(variant)
    if name == "abandoned_hut":
        return _abandoned_hut(variant)
    if name == "crypt_ruin":
        return _crypt_ruin(variant)
    if name == "rusty_gate":
        return _rusty_gate(variant)
    if name == "fallen_statue":
        return _fallen_statue(variant)
    if name == "dry_well":
        return _dry_well(variant)
    if name == "mossy_fountain":
        return _mossy_fountain(variant)
    hl_art = highland_prop_art(name, variant, frame)
    if hl_art is not None:
        return hl_art
    # unknown -> small marker blob (never crash)
    s = surface(24, 24)
    pygame.draw.ellipse(s, PAL["slate"], (3, 10, 18, 12))
    pygame.draw.ellipse(s, PAL["slate_l"], (6, 7, 12, 9))
    return s


_PROP_VARIANTS = {
    "tree_dead_ash": 4, "bone_pile": 4, "skull": 4, "ribcage": 4, "dead_horse": 3, "fortress_shop_b": 3,
    "bone_shard": 4, "stump_dead": 4, "dead_branch": 4, "ash_tuft": 4,
}


@lru_cache(maxsize=2048)
def prop_surface(name, variant=0, frame=0):
    info = PROP_FRAMES.get(name)
    frame = int(frame) % (info[0] if info else 1)
    if name in _PROP_VARIANTS:
        variant = int(variant) % _PROP_VARIANTS[name]
    elif name in ("waystone", "chest", "relic_pedestal", "gate_sealed"):
        variant = int(variant) % 2
    else:
        variant = int(variant) % 3
    return _opt_alpha(_prop_art(str(name), variant, frame))


# ----------------------------------------------------------------------------- canopy / arch fade metadata
# Kinds whose upper body occludes actors walking behind them (Ari fades to ~45%).
TREE_KINDS = ("tree_oak", "tree_pine", "tree_willow", "tree_dead", "tree_dead_ash", "giant_oak", "giant_willow", "giant_dead")
CANOPY_KINDS = TREE_KINDS + ("arch",)
# (left, top, width, height) as fractions of the prop image (bottom-centre anchored).
_CANOPY_FRACS = {
    "tree_oak": (0.02, 0.02, 0.96, 0.50),
    "tree_pine": (0.06, 0.04, 0.88, 0.70),
    "tree_willow": (0.01, 0.03, 0.98, 0.72),
    "tree_dead": (0.08, 0.04, 0.84, 0.62),
    "tree_dead_ash": (0.08, 0.04, 0.84, 0.62),
    "giant_oak": (0.02, 0.02, 0.96, 0.56),
    "giant_willow": (0.01, 0.03, 0.98, 0.74),
    "giant_dead": (0.06, 0.04, 0.88, 0.66),
    "arch": (0.25, 0.02, 0.50, 0.60),
}


def prop_canopy_offsets(name, w, h):
    """Return ((left, top, width, height), ...) canopy rects relative to the image top-left."""
    f = _CANOPY_FRACS.get(name)
    if not f:
        return ()
    x0, y0, fw, fh = f
    return ((int(w * x0), int(h * y0), max(4, int(w * fw)), max(4, int(h * fh))),)


def prop_foot_anchor(name, w, h):
    """Strict bottom-centre ground anchor for every prop sprite."""
    data = _FOOT_ANCHORS.get(name)
    if data is None:
        return (w // 2, h)
    fx, fy = data
    return (int(w * fx), int(h * fy))


_FOOT_ANCHORS = {
    "house": (0.5, 0.985), "shop_stall": (0.5, 0.985), "forge": (0.5, 0.985),
    "ruined_tower": (0.5, 0.96), "broken_wall_corner": (0.5, 0.95),
    "collapsed_arch": (0.5, 0.95), "broken_colonnade": (0.5, 0.95),
    "abandoned_hut": (0.5, 0.96), "crypt_ruin": (0.5, 0.95),
    "rusty_gate": (0.5, 0.96), "fallen_statue": (0.5, 0.92),
    "dry_well": (0.5, 0.95), "mossy_fountain": (0.5, 0.95),
}


# ==== END OF SPRITES ====








def clear_surface_caches():
    """Clear all cached pixel surfaces (call only on display pixel-format change)."""
    for fn in (text_surf, soft_glow, shadow_surf, vfx_arc, ring_surf,
               _tile_cached, edge_overlay, icon, actor_surface, prop_surface):
        try:
            fn.cache_clear()
        except Exception:
            pass


# =============================================================================
# REDESIGNED HIGH-RES ARTICULATED PROCEDURAL BOSSES
#   - Champion Gundyr (Maniac Boss — Massive DS3 Tank Plate & 2H Halberd)
#   - Artorias, the Abysswalker (Mirewood Boss — Crouched Prowler & 1H Greatsword)
# =============================================================================

_BR_TAU = math.tau


def _br_clamp(v, a=0.0, b=1.0):
    return a if v < a else (b if v > b else v)


def _br_lerp(a, b, t):
    return a + (b - a) * t


def _br_seg(t, a, b):
    return _br_clamp((t - a) / max(0.0001, b - a))


def _br_smooth(t):
    t = _br_clamp(t)
    return t * t * (3.0 - 2.0 * t)


def _br_ease_out_quart(t):
    t = _br_clamp(t)
    return 1.0 - (1.0 - t) ** 4


def _br_ease_in_cubic(t):
    t = _br_clamp(t)
    return t * t * t


def _br_ease_in_out_cubic(t):
    t = _br_clamp(t)
    return 4.0 * t * t * t if t < 0.5 else 1.0 - ((-2.0 * t + 2.0) ** 3) * 0.5


def _br_eval_keys(keys, u):
    u = _br_clamp(u)
    if u <= keys[0]["t"]:
        return dict(keys[0])
    if u >= keys[-1]["t"]:
        return dict(keys[-1])
    for i in range(len(keys) - 1):
        a, b = keys[i], keys[i + 1]
        if a["t"] <= u <= b["t"]:
            f = (u - a["t"]) / max(0.0001, b["t"] - a["t"])
            ease = b.get("e", "smooth")
            if ease == "snap":
                f = _br_ease_out_quart(f)
            elif ease == "in":
                f = _br_ease_in_cubic(f)
            elif ease == "io":
                f = _br_ease_in_out_cubic(f)
            elif ease == "linear":
                pass
            else:
                f = _br_smooth(f)
            out = {"t": u}
            for k, av in a.items():
                if k in ("t", "e"):
                    continue
                bv = b.get(k, av)
                if isinstance(av, (int, float)) and isinstance(bv, (int, float)):
                    out[k] = _br_lerp(av, bv, f)
                else:
                    out[k] = av if f < 0.5 else bv
            return out
    return dict(keys[0])


def _br_qbez(p0, p1, p2, steps=10):
    pts = []
    for i in range(steps + 1):
        t = i / steps
        mt = 1.0 - t
        x = mt * mt * p0[0] + 2.0 * mt * t * p1[0] + t * t * p2[0]
        y = mt * mt * p0[1] + 2.0 * mt * t * p1[1] + t * t * p2[1]
        pts.append((x, y))
    return pts


def _br_xf(pt, ox, oy, rot=0.0, flip=False, sc=1.0):
    x, y = pt[0], pt[1]
    if rot:
        c, s = math.cos(rot), math.sin(rot)
        x, y = x * c - y * s, x * s + y * c
    if flip:
        x = -x
    return (ox + x * sc, oy + y * sc)


def _br_poly(surf, pts, fill=None, outline=None, width=2):
    if len(pts) < 3:
        return
    ipts = [(int(round(p[0])), int(round(p[1]))) for p in pts]
    if fill is not None:
        pygame.draw.polygon(surf, fill, ipts)
    if outline is not None and width > 0:
        pygame.draw.polygon(surf, outline, ipts, max(1, int(round(width))))


def _br_limb(surf, p1, p2, w1, w2, fill, outline=(13, 11, 16), hl=None, sc=1.0):
    x1, y1 = p1
    x2, y2 = p2
    dx, dy = x2 - x1, y2 - y1
    ln = math.hypot(dx, dy) or 1.0
    nx, ny = -dy / ln, dx / ln
    rw1, rw2 = max(1.0, w1 * sc), max(1.0, w2 * sc)
    poly = [
        (x1 + nx * rw1, y1 + ny * rw1),
        (x2 + nx * rw2, y2 + ny * rw2),
        (x2 - nx * rw2, y2 - ny * rw2),
        (x1 - nx * rw1, y1 - ny * rw1),
    ]
    _br_poly(surf, poly, fill=fill, outline=None)
    pygame.draw.circle(surf, outline, (int(round(x1)), int(round(y1))), max(1, int(round(rw1 + 1.4 * sc))))
    pygame.draw.circle(surf, outline, (int(round(x2)), int(round(y2))), max(1, int(round(rw2 + 1.4 * sc))))
    out_poly = [
        (x1 + nx * (rw1 + 1.4 * sc), y1 + ny * (rw1 + 1.4 * sc)),
        (x2 + nx * (rw2 + 1.4 * sc), y2 + ny * (rw2 + 1.4 * sc)),
        (x2 - nx * (rw2 + 1.4 * sc), y2 - ny * (rw2 + 1.4 * sc)),
        (x1 - nx * (rw1 + 1.4 * sc), y1 - ny * (rw1 + 1.4 * sc)),
    ]
    _br_poly(surf, out_poly, fill=outline)
    pygame.draw.circle(surf, fill, (int(round(x1)), int(round(y1))), max(1, int(round(rw1))))
    pygame.draw.circle(surf, fill, (int(round(x2)), int(round(y2))), max(1, int(round(rw2))))
    _br_poly(surf, poly, fill=fill)
    if hl is not None:
        hx1, hy1 = x1 + nx * rw1 * 0.42, y1 + ny * rw1 * 0.42
        hx2, hy2 = x2 + nx * rw2 * 0.42, y2 + ny * rw2 * 0.42
        pygame.draw.line(surf, hl, (int(round(hx1)), int(round(hy1))), (int(round(hx2)), int(round(hy2))),
                         max(1, int(round(min(rw1, rw2) * 0.42))))


def _br_smear_arc(target, cx, cy, r, a_start, a_end, width, col_outer, col_core, alpha=0.8):
    if alpha <= 0.02 or abs(a_end - a_start) < 0.05:
        return
    steps = 16
    outer_pts = []
    inner_pts = []
    pad = int(r + width + 12)
    s = surface(pad * 2, pad * 2)
    for i in range(steps + 1):
        f = i / steps
        a = _br_lerp(a_start, a_end, f)
        w = math.sin(f * math.pi) * width * 0.55
        outer_pts.append((pad + math.cos(a) * (r + w), pad + math.sin(a) * (r + w)))
        inner_pts.append((pad + math.cos(a) * max(6.0, r - w * 1.1), pad + math.sin(a) * max(6.0, r - w * 1.1)))
    poly = outer_pts + inner_pts[::-1]
    if len(poly) >= 3:
        c1 = (*col_outer[:3], int(max(0, min(255, alpha * 190))))
        pygame.draw.polygon(s, c1, [(int(p[0]), int(p[1])) for p in poly])
        # bright outer edge streak
        c2 = (*col_core[:3], int(max(0, min(255, alpha * 235))))
        pygame.draw.lines(s, c2, False, [(int(p[0]), int(p[1])) for p in outer_pts], max(1, int(width * 0.18)))
    target.blit(s, (int(cx - pad), int(cy - pad)))


def _br_shockwave(target, cx, cy, r, color, alpha, lw=4):
    if alpha <= 0.02 or r < 6:
        return
    rw = max(8, int(r * 2 + lw * 4))
    rh = max(6, int(r * 0.56 + lw * 4))
    s = surface(rw, rh)
    col = (*color[:3], int(max(0, min(255, alpha * 220))))
    pygame.draw.ellipse(s, col, pygame.Rect(lw * 2, lw * 2, max(2, int(r * 2)), max(2, int(r * 0.56))), max(1, int(lw)))
    target.blit(s, (int(cx - rw // 2), int(cy - rh // 2)))


# =============================================================================
# CHAMPION GUNDYR — MASSIVE DS3 TANK POSE & DRAW
# =============================================================================

def _gundyr_pose_data(state, attack_kind, u, anim_t):
    u = _br_clamp(u)
    if attack_kind == "halberd_cleave" and state in ("attack", "telegraph"):
        k = _br_eval_keys([
            {"t": 0.00, "pelvisY": -54, "torsoLean": 0.06, "handX": 18, "handY": -92, "halberdAng": -0.85, "legL": -0.20, "legR": 0.24, "kneeL": 0.22, "kneeR": 0.16, "smear": 0.0, "smearA": 0.0, "smearB": 0.0},
            {"t": 0.19, "pelvisY": -48, "torsoLean": -0.26, "handX": -28, "handY": -138, "halberdAng": -2.45, "legL": -0.45, "legR": 0.12, "kneeL": 0.45, "kneeR": 0.25, "smear": 0.0, "smearA": 0.0, "smearB": 0.0, "e": "io"},
            {"t": 0.28, "pelvisY": -46, "torsoLean": 0.34, "handX": 50, "handY": -66, "halberdAng": 0.42, "legL": -0.48, "legR": 0.52, "kneeL": 0.22, "kneeR": 0.48, "smear": 1.0, "smearA": -2.35, "smearB": 0.55, "e": "snap"},
            {"t": 0.36, "pelvisY": -48, "torsoLean": 0.24, "handX": 28, "handY": -72, "halberdAng": 0.28, "legL": -0.35, "legR": 0.42, "kneeL": 0.25, "kneeR": 0.38, "smear": 0.15, "smearA": -1.8, "smearB": 0.5, "e": "io"},
            {"t": 0.44, "pelvisY": -46, "torsoLean": -0.10, "handX": -18, "handY": -86, "halberdAng": 0.02, "legL": -0.42, "legR": 0.26, "kneeL": 0.42, "kneeR": 0.32, "smear": 0.0, "smearA": 0.0, "smearB": 0.0, "e": "io"},
            {"t": 0.52, "pelvisY": -48, "torsoLean": 0.38, "handX": 66, "handY": -80, "halberdAng": 0.03, "legL": -0.62, "legR": 0.55, "kneeL": 0.18, "kneeR": 0.52, "smear": 0.0, "smearA": 0.0, "smearB": 0.0, "e": "snap"},
            {"t": 0.62, "pelvisY": -50, "torsoLean": 0.10, "handX": 38, "handY": -96, "halberdAng": -0.45, "legL": -0.45, "legR": 0.40, "kneeL": 0.25, "kneeR": 0.35, "smear": 0.0, "smearA": 0.0, "smearB": 0.0, "e": "io"},
            {"t": 0.72, "pelvisY": -47, "torsoLean": -0.28, "handX": -24, "handY": -88, "halberdAng": -2.65, "legL": -0.28, "legR": 0.22, "kneeL": 0.36, "kneeR": 0.30, "smear": 1.0, "smearA": 0.35, "smearB": -2.55, "e": "snap"},
            {"t": 1.00, "pelvisY": -54, "torsoLean": 0.06, "handX": 18, "handY": -92, "halberdAng": -0.85, "legL": -0.20, "legR": 0.24, "kneeL": 0.22, "kneeR": 0.16, "smear": 0.0, "smearA": 0.0, "smearB": 0.0, "e": "io"},
        ], u)
        k["thrustStreak"] = (1.0 - _br_seg(u, 0.48, 0.56)) if 0.48 <= u <= 0.56 else 0.0
        k["blood"] = 0.0
        return k

    if attack_kind == "grab_impale_throw" and state in ("attack", "telegraph"):
        k = _br_eval_keys([
            {"t": 0.00, "pelvisY": -54, "torsoLean": 0.06, "handX": 16, "handY": -90, "halberdAng": -0.82, "legL": -0.20, "legR": 0.24, "kneeL": 0.22, "kneeR": 0.16},
            {"t": 0.18, "pelvisY": -47, "torsoLean": -0.18, "handX": -30, "handY": -86, "halberdAng": -0.02, "legL": -0.50, "legR": 0.18, "kneeL": 0.44, "kneeR": 0.24, "e": "io"},
            {"t": 0.26, "pelvisY": -45, "torsoLean": 0.36, "handX": 54, "handY": -80, "halberdAng": 0.02, "legL": -0.65, "legR": 0.52, "kneeL": 0.18, "kneeR": 0.48, "e": "snap"},
            {"t": 0.35, "pelvisY": -45, "torsoLean": 0.36, "handX": 54, "handY": -80, "halberdAng": -0.04, "legL": -0.62, "legR": 0.50, "kneeL": 0.20, "kneeR": 0.45, "e": "linear"},
            {"t": 0.52, "pelvisY": -58, "torsoLean": -0.24, "handX": 14, "handY": -138, "halberdAng": -1.18, "legL": -0.22, "legR": 0.32, "kneeL": 0.16, "kneeR": 0.18, "e": "io"},
            {"t": 0.58, "pelvisY": -58, "torsoLean": -0.28, "handX": 10, "handY": -144, "halberdAng": -1.28, "legL": -0.22, "legR": 0.32, "kneeL": 0.16, "kneeR": 0.18, "e": "linear"},
            {"t": 0.68, "pelvisY": -46, "torsoLean": 0.42, "handX": 56, "handY": -78, "halberdAng": 0.26, "legL": -0.45, "legR": 0.52, "kneeL": 0.22, "kneeR": 0.50, "e": "snap"},
            {"t": 0.85, "pelvisY": -52, "torsoLean": 0.12, "handX": 24, "handY": -90, "halberdAng": -0.45, "legL": -0.22, "legR": 0.28, "kneeL": 0.24, "kneeR": 0.20, "e": "io"},
            {"t": 1.00, "pelvisY": -54, "torsoLean": 0.06, "handX": 16, "handY": -90, "halberdAng": -0.82, "legL": -0.20, "legR": 0.24, "kneeL": 0.22, "kneeR": 0.16, "e": "io"},
        ], u)
        k["smear"] = (1.0 - _br_seg(u, 0.61, 0.70)) if 0.61 <= u <= 0.70 else 0.0
        k["smearA"], k["smearB"] = -1.30, 0.30
        k["thrustStreak"] = 0.0
        k["blood"] = (1.0 - _br_seg(u, 0.25, 0.44)) if 0.25 <= u <= 0.44 else 0.0
        return k

    if attack_kind == "overhead_slam" and state in ("attack", "telegraph"):
        k = _br_eval_keys([
            {"t": 0.00, "pelvisY": -54, "torsoLean": 0.06, "handX": 18, "handY": -92, "halberdAng": -0.85, "legL": -0.20, "legR": 0.24, "kneeL": 0.22, "kneeR": 0.16},
            {"t": 0.38, "pelvisY": -48, "torsoLean": -0.28, "handX": -18, "handY": -146, "halberdAng": -1.95, "legL": -0.45, "legR": 0.22, "kneeL": 0.36, "kneeR": 0.22, "e": "io"},
            {"t": 0.56, "pelvisY": -43, "torsoLean": 0.44, "handX": 54, "handY": -56, "halberdAng": 0.44, "legL": -0.55, "legR": 0.52, "kneeL": 0.30, "kneeR": 0.60, "e": "snap"},
            {"t": 1.00, "pelvisY": -54, "torsoLean": 0.06, "handX": 18, "handY": -92, "halberdAng": -0.85, "legL": -0.20, "legR": 0.24, "kneeL": 0.22, "kneeR": 0.16, "e": "io"},
        ], u)
        k["smear"] = 0.95 if 0.42 <= u <= 0.59 else 0.0
        k["smearA"], k["smearB"] = -1.90, 0.52
        k["thrustStreak"] = 0.0
        k["blood"] = 0.0
        return k

    if attack_kind == "shoulder_bash" and state in ("attack", "telegraph"):
        k = _br_eval_keys([
            {"t": 0.00, "pelvisY": -54, "torsoLean": 0.06, "handX": 10, "handY": -94, "halberdAng": -1.05, "legL": -0.20, "legR": 0.20, "kneeL": 0.20, "kneeR": 0.20},
            {"t": 0.28, "pelvisY": -44, "torsoLean": -0.22, "handX": -18, "handY": -90, "halberdAng": -1.75, "legL": -0.45, "legR": 0.28, "kneeL": 0.50, "kneeR": 0.32, "e": "io"},
            {"t": 0.46, "pelvisY": -44, "torsoLean": 0.48, "handX": 18, "handY": -80, "halberdAng": -2.25, "legL": -0.68, "legR": 0.45, "kneeL": 0.20, "kneeR": 0.42, "e": "snap"},
            {"t": 1.00, "pelvisY": -54, "torsoLean": 0.06, "handX": 10, "handY": -94, "halberdAng": -1.05, "legL": -0.20, "legR": 0.20, "kneeL": 0.20, "kneeR": 0.20, "e": "io"},
        ], u)
        k["smear"] = 0.0
        k["thrustStreak"] = 0.0
        k["blood"] = 0.0
        return k

    if state == "kick" or attack_kind == "roundhouse_kick":
        k = _br_eval_keys([
            {"t": 0.00, "pelvisY": -54, "torsoLean": 0.06, "handX": 16, "handY": -94, "halberdAng": -0.88, "legL": -0.18, "legR": 0.22, "kneeL": 0.20, "kneeR": 0.20},
            {"t": 0.22, "pelvisY": -50, "torsoLean": -0.25, "handX": -12, "handY": -102, "halberdAng": -1.65, "legL": -0.10, "legR": -0.35, "kneeL": 0.22, "kneeR": 0.90, "e": "io"},
            {"t": 0.36, "pelvisY": -52, "torsoLean": -0.40, "handX": -24, "handY": -98, "halberdAng": -1.95, "legL": -0.12, "legR": 1.35, "kneeL": 0.18, "kneeR": 0.04, "e": "snap"},
            {"t": 1.00, "pelvisY": -54, "torsoLean": 0.06, "handX": 16, "handY": -94, "halberdAng": -0.88, "legL": -0.18, "legR": 0.22, "kneeL": 0.20, "kneeR": 0.20, "e": "io"},
        ], u if u > 0.0 else 0.36)
        k["smear"] = 0.75 if 0.28 <= (u if u > 0 else 0.36) <= 0.42 else 0.0
        k["smearA"], k["smearB"] = -0.50, 0.45
        k["thrustStreak"] = 0.0
        k["blood"] = 0.0
        return k

    if state == "leap" or attack_kind == "leap_slam":
        k = _br_eval_keys([
            {"t": 0.00, "pelvisY": -54, "torsoLean": 0.06, "handX": 16, "handY": -94, "halberdAng": -0.85, "legL": -0.18, "legR": 0.22, "kneeL": 0.20, "kneeR": 0.20},
            {"t": 0.20, "pelvisY": -40, "torsoLean": 0.28, "handX": -12, "handY": -86, "halberdAng": -2.25, "legL": -0.35, "legR": 0.35, "kneeL": 0.72, "kneeR": 0.72, "e": "io"},
            {"t": 0.42, "pelvisY": -58, "torsoLean": -0.22, "handX": 12, "handY": -148, "halberdAng": -1.85, "legL": -0.50, "legR": 0.30, "kneeL": 0.85, "kneeR": 0.65, "e": "io"},
            {"t": 0.62, "pelvisY": -42, "torsoLean": 0.42, "handX": 54, "handY": -58, "halberdAng": 0.42, "legL": -0.55, "legR": 0.52, "kneeL": 0.32, "kneeR": 0.62, "e": "in"},
            {"t": 1.00, "pelvisY": -54, "torsoLean": 0.06, "handX": 16, "handY": -94, "halberdAng": -0.85, "legL": -0.18, "legR": 0.22, "kneeL": 0.20, "kneeR": 0.20, "e": "io"},
        ], u if u > 0.0 else 0.42)
        k["smear"] = 0.90 if 0.45 <= u <= 0.66 else 0.0
        k["smearA"], k["smearB"] = -1.85, 0.50
        k["thrustStreak"] = 0.0
        k["blood"] = 0.0
        return k

    if state in ("walk", "run"):
        c = anim_t * (9.5 if state == "run" else 6.2)
        s = math.sin(c)
        return {
            "pelvisY": -53.0 + abs(math.cos(c)) * -4.5,
            "torsoLean": (0.24 if state == "run" else 0.14) + math.sin(c * 2.0) * 0.03,
            "handX": 22.0 + s * 4.0, "handY": -94.0 + s * 4.0,
            "halberdAng": -0.95 + s * 0.08,
            "legL": s * 0.44, "legR": -s * 0.44,
            "kneeL": max(0.08, -math.cos(c) * 0.55 + 0.25),
            "kneeR": max(0.08, math.cos(c) * 0.55 + 0.25),
            "smear": 0.0, "smearA": 0.0, "smearB": 0.0, "thrustStreak": 0.0, "blood": 0.0,
        }

    if state == "stagger":
        b = math.sin(anim_t * 14.0) * 2.0
        return {
            "pelvisY": -48.0, "torsoLean": -0.26, "handX": -10.0 + b, "handY": -84.0,
            "halberdAng": -1.35, "legL": -0.32, "legR": 0.28, "kneeL": 0.42, "kneeR": 0.35,
            "smear": 0.0, "smearA": 0.0, "smearB": 0.0, "thrustStreak": 0.0, "blood": 0.0,
        }

    if state == "death":
        return {
            "pelvisY": -24.0, "torsoLean": 0.72, "handX": 24.0, "handY": -26.0,
            "halberdAng": 0.55, "legL": -0.55, "legR": 0.48, "kneeL": 1.15, "kneeR": 1.05,
            "smear": 0.0, "smearA": 0.0, "smearB": 0.0, "thrustStreak": 0.0, "blood": 0.0,
        }

    # Idle
    b = math.sin(anim_t * 2.8)
    return {
        "pelvisY": -54.0 + b * 2.2, "torsoLean": 0.06 + b * 0.02,
        "handX": 18.0, "handY": -92.0 + b * 2.8, "halberdAng": -0.82 + b * 0.04,
        "legL": -0.18, "legR": 0.22, "kneeL": 0.22, "kneeR": 0.16,
        "smear": 0.0, "smearA": 0.0, "smearB": 0.0, "thrustStreak": 0.0, "blood": 0.0,
    }


def _gundyr_halberd_surf(phase, angle_q):
    """Legacy cache stub retained for compatibility."""
    w, h = 110, 44
    s = surface(w, h)
    out = (13, 11, 16)
    iron_d = (54, 39, 38) if phase >= 2 else (58, 58, 64)
    iron_m = (89, 61, 55) if phase >= 2 else (90, 86, 88)
    iron_l = (140, 93, 79) if phase >= 2 else (135, 130, 125)
    edge = (255, 152, 72) if phase >= 2 else (217, 212, 204)
    pygame.draw.rect(s, out, (2, 18, 86, 8))
    pygame.draw.rect(s, (63, 48, 40), (4, 19, 82, 6))
    pygame.draw.polygon(s, iron_d, [(56, 22), (76, 22), (78, 36), (62, 40), (50, 32)])
    pygame.draw.line(s, edge, (76, 28), (62, 39), 2)
    pygame.draw.polygon(s, iron_l, [(74, 18), (108, 22), (74, 26)])
    big = surface(220, 220)
    big.blit(s, (110 - 20, 110 - 22))
    return _opt_alpha(pygame.transform.rotate(big, -angle_q))


def _gundyr_body_surf(pose, phase, facing_right, anim_q):
    """High-res fallback icon/portrait surface for Champion Gundyr."""
    cw, ch = 128, 144
    s = surface(cw, ch)
    draw_champion_gundyr(s, cw // 2, ch - 14, phase=phase, state=pose, facing_right=facing_right,
                         anim_t=anim_q * 0.22, scale=0.82)
    return _opt_alpha(s)


def _gundyr_fallback_surf(d, frame, moving, action):
    pose = "walk" if moving else ("telegraph" if action == 1 else "idle")
    return _gundyr_body_surf(pose, 1, d != DIR_LEFT, frame % 6)


def draw_champion_gundyr(target, x, y, phase=1, state="idle", facing_right=True,
                         anim_t=0.0, weapon_angle=-0.4, z_height=0.0, telegraph=0.0,
                         flash=False, tilt=0.0, death_frac=0.0, scale=1.0,
                         attack_kind="", pose_u=0.0):
    """Draw redesigned massive DS3 Champion Gundyr with articulated 2H Halberd & smear arcs."""
    ix, iy = int(x), int(y)
    is_p2 = phase >= 2
    fr = bool(facing_right)
    sc = 0.78 * float(scale)

    # Palette (dark weathered iron/rust Phase 1, blazing red/ember Phase 2)
    col_out = (13, 11, 16)
    iron_dd = (33, 25, 26) if is_p2 else (37, 38, 44)
    iron_d = (54, 39, 38) if is_p2 else (58, 58, 64)
    iron_m = (89, 61, 55) if is_p2 else (90, 86, 88)
    iron_l = (140, 93, 79) if is_p2 else (135, 130, 125)
    iron_hl = (212, 141, 104) if is_p2 else (184, 176, 164)
    rust = (212, 90, 40) if is_p2 else (126, 87, 56)
    cape_d = (46, 16, 16) if is_p2 else (43, 34, 32)
    cape_m = (94, 26, 22) if is_p2 else (68, 53, 48)
    ember = (255, 106, 43)

    # Ground shadow shrinks with airborne leap height
    sh_scale = max(0.35, 1.0 - z_height / 180.0)
    sh_w = max(14, int(84 * sh_scale * scale))
    sh_h = max(6, int(22 * sh_scale * scale))
    try:
        sh = shadow_surf(sh_w, sh_h)
        target.blit(sh, (ix - sh.get_width() // 2, iy - sh.get_height() // 2 + 2))
    except Exception:
        pass

    # Phase 2 ember aura behind body
    if is_p2 and death_frac < 0.85:
        pulse = 0.80 + 0.20 * math.sin(anim_t * 7.5)
        gr = max(16, int(68 * pulse * scale))
        g = soft_glow(gr, (220, 68, 26))
        target.blit(g, (ix - gr, int(iy - z_height - 56 * scale) - gr))

    # Telegraph ring on ground
    if telegraph > 0.0 and death_frac <= 0.0:
        tr = int(40 + 18 * telegraph)
        tcol = (255, 128, 48) if not is_p2 else (255, 76, 36)
        rs = ring_surf(tr, tcol, 3)
        target.blit(rs, (ix - rs.get_width() // 2, iy - rs.get_height() // 2))

    # Compute articulated pose
    pose = _gundyr_pose_data(state, attack_kind, pose_u, anim_t)
    ox, oy = float(ix), float(iy - z_height)
    px, py = 0.0, float(pose["pelvisY"])
    torso_lean = float(pose["torsoLean"]) + math.radians(tilt) * 0.25
    sh_px = px + math.sin(torso_lean) * 52.0
    sh_py = py - math.cos(torso_lean) * 52.0

    # Render onto temporary surface when flash/alpha is active
    use_buf = bool(flash or death_frac > 0.0)
    if use_buf:
        bw = max(240, int(340 * scale))
        bh = max(220, int(280 * scale))
        draw_surf = surface(bw, bh)
        ox, oy = bw * 0.5, bh - 44.0
    else:
        draw_surf = target

    def T(pt):
        return _br_xf(pt, ox, oy, 0.0, not fr, sc)

    def TL(pt, rot=torso_lean):
        return _br_xf(_br_xf(pt, px, py, rot, False, 1.0), ox, oy, 0.0, not fr, sc)

    # Layer 1: Flowing heavy tattered cape
    cape_sway = math.sin(anim_t * 5.2) * 8.0 + (10.0 if state in ("run", "leap") else 0.0)
    cape_pts = (
        [T((sh_px - 18, sh_py + 2)), T((sh_px + 12, sh_py + 4))]
        + [T(p) for p in _br_qbez((sh_px + 12, sh_py + 4), (px - 36 - cape_sway, py + 24), (px - 58 - cape_sway, py + 46), 6)[1:]]
        + [T((px - 38 - cape_sway * 0.7, py + 40)), T((px - 22 - cape_sway * 0.5, py + 48)), T((px - 6, py + 32))]
    )
    _br_poly(draw_surf, cape_pts, fill=cape_d, outline=col_out, width=max(1, 2.2 * sc))
    _br_poly(draw_surf, [T((sh_px - 14, sh_py + 6)), T((sh_px - 2, sh_py + 8)),
                         T((px - 28 - cape_sway * 0.6, py + 36)), T((px - 44 - cape_sway * 0.8, py + 34))], fill=cape_m)
    if is_p2:
        pygame.draw.line(draw_surf, (255, 96, 36), T((px - 56 - cape_sway, py + 45)),
                         T((px - 22 - cape_sway * 0.5, py + 47)), max(1, int(2 * sc)))

    # Layer 2: Heavy armored legs & broad sabatons
    def _draw_leg(hip_x, hip_y, hip_a, knee_b, shade):
        t_len, s_len = 28.0, 29.0
        kx = hip_x + math.sin(hip_a) * t_len
        ky = hip_y + math.cos(hip_a) * t_len
        sa = hip_a - knee_b
        fx = kx + math.sin(sa) * s_len
        fy = ky + math.cos(sa) * s_len
        _br_limb(draw_surf, T((hip_x, hip_y)), T((kx, ky)), 13, 11, iron_dd if shade else iron_d, col_out, None if shade else iron_m, sc)
        _br_limb(draw_surf, T((kx, ky)), T((fx, fy)), 11, 10, iron_d if shade else iron_m, col_out, None if shade else iron_hl, sc)
        kp = T((kx + 4, ky))
        pygame.draw.circle(draw_surf, col_out, (int(kp[0]), int(kp[1])), max(2, int(9 * sc)))
        pygame.draw.circle(draw_surf, iron_m if shade else iron_l, (int(kp[0]), int(kp[1])), max(1, int(7 * sc)))
        boot = [T((fx - 10, fy - 4)), T((fx + 14, fy - 2)), T((fx + 18, fy + 6)), T((fx - 11, fy + 6))]
        _br_poly(draw_surf, boot, fill=iron_dd if shade else iron_d, outline=col_out, width=max(1, 2 * sc))

    _draw_leg(px - 10, py, pose["legL"], pose["kneeL"], True)
    _draw_leg(px + 10, py, pose["legR"], pose["kneeR"], False)

    # Layer 3: Back layered pauldron, wide tassets & sculpted barrel cuirass
    _br_poly(draw_surf, [TL((-36, -34)), TL((-38, -56)), TL((-14, -60)), TL((-4, -36))],
             fill=iron_d, outline=col_out, width=max(1, 2.2 * sc))
    for i in range(-2, 3):
        tx = i * 10
        col_t = iron_dd if abs(i) == 2 else (iron_m if i % 2 == 0 else iron_d)
        _br_poly(draw_surf, [TL((tx - 8, -4)), TL((tx + 8, -4)), TL((tx + 8, 20)), TL((tx - 8, 20))],
                 fill=col_t, outline=col_out, width=max(1, 2 * sc))
        pygame.draw.line(draw_surf, rust, TL((tx - 6, 15)), TL((tx + 6, 15)), max(1, int(1.5 * sc)))

    _br_poly(draw_surf, [TL((-24, 0)), TL((-32, -46)), TL((32, -46)), TL((24, 0))],
             fill=iron_dd, outline=col_out, width=max(1, 2.4 * sc))
    _br_poly(draw_surf, [TL((-22, -16)), TL((-28, -44)), TL((28, -44)), TL((22, -16)), TL((0, -11))],
             fill=iron_m, outline=col_out, width=max(1, 2 * sc))
    _br_poly(draw_surf, [TL((-22, -40)), TL((-3, -40)), TL((-3, -26)), TL((-22, -26))], fill=iron_l)
    _br_poly(draw_surf, [TL((3, -40)), TL((22, -40)), TL((22, -26)), TL((3, -26))], fill=iron_l)
    pygame.draw.lines(draw_surf, rust, False, [TL((-23, -15)), TL((0, -10)), TL((23, -15))], max(1, int(2.2 * sc)))
    if is_p2:
        pygame.draw.lines(draw_surf, ember, False, [TL((-4, -38)), TL((2, -26)), TL((-2, -18))], max(1, int(1.8 * sc)))
        pygame.draw.line(draw_surf, ember, TL((2, -26)), TL((12, -22)), max(1, int(1.6 * sc)))

    # Gorget & Horned Champion Helm
    _br_poly(draw_surf, [TL((-22, -48)), TL((-14, -55)), TL((14, -55)), TL((22, -48)), TL((14, -42)), TL((-14, -42))],
             fill=iron_d, outline=col_out, width=max(1, 2 * sc))
    _br_poly(draw_surf, [TL((-13, -72)), TL((13, -72)), TL((13, -46)), TL((-13, -46))],
             fill=iron_d, outline=col_out, width=max(1, 2.2 * sc))
    _br_poly(draw_surf, [TL((-10, -70)), TL((10, -70)), TL((10, -58)), TL((-10, -58))], fill=iron_m)
    _br_poly(draw_surf, [TL((-3, -70)), TL((-2, -88)), TL((4, -85)), TL((4, -70))],
             fill=iron_l, outline=col_out, width=max(1, 2 * sc))
    # Twin curved crown horns
    _br_poly(draw_surf, [TL((-11, -66)), TL((-22, -76)), TL((-22, -86)), TL((-14, -75)), TL((-8, -68))],
             fill=iron_m, outline=col_out, width=max(1, 2 * sc))
    _br_poly(draw_surf, [TL((11, -66)), TL((22, -76)), TL((22, -86)), TL((14, -75)), TL((8, -68))],
             fill=iron_m, outline=col_out, width=max(1, 2 * sc))
    # Visor & blazing eyes
    _br_poly(draw_surf, [TL((-9, -60)), TL((9, -60)), TL((9, -54)), TL((-9, -54))], fill=(8, 6, 8))
    eye_col = (255, 104, 34) if is_p2 else (184, 107, 66)
    _br_poly(draw_surf, [TL((-6, -58)), TL((-1, -58)), TL((-1, -55)), TL((-6, -55))], fill=eye_col)
    _br_poly(draw_surf, [TL((3, -58)), TL((8, -58)), TL((8, -55)), TL((3, -55))], fill=eye_col)

    # Layer 4: Back arm + Halberd + Smear arcs + Front arm + Massive front pauldron
    hx, hy = float(pose["handX"]), float(pose["handY"])
    w_ang = float(pose["halberdAng"])
    grip2 = (hx - math.cos(w_ang) * 28.0, hy - math.sin(w_ang) * 28.0)
    b_sh = (sh_px - 18.0, sh_py + 4.0)
    b_el = ((b_sh[0] + grip2[0]) * 0.5 - 8.0, (b_sh[1] + grip2[1]) * 0.5 + 10.0)
    _br_limb(draw_surf, T(b_sh), T(b_el), 9, 8, iron_dd, col_out, None, sc)
    _br_limb(draw_surf, T(b_el), T(grip2), 8, 7.5, iron_d, col_out, None, sc)

    # Smear arc & thrust streak
    hp = T((hx, hy))
    if pose.get("smear", 0.0) > 0.02:
        sa, sb = float(pose["smearA"]), float(pose["smearB"])
        if not fr:
            sa, sb = math.pi - sa, math.pi - sb
        _br_smear_arc(draw_surf, hp[0], hp[1], 106 * sc, sa, sb, 32 * sc,
                      (255, 92, 36) if is_p2 else (210, 200, 185),
                      (255, 220, 140) if is_p2 else (255, 255, 255),
                      float(pose["smear"]) * 0.85)
    if pose.get("thrustStreak", 0.0) > 0.02:
        ts = float(pose["thrustStreak"])
        dir_x = 1.0 if fr else -1.0
        _br_poly(draw_surf, [(hp[0], hp[1] - 12 * sc), (hp[0] + dir_x * 165 * sc, hp[1]), (hp[0], hp[1] + 12 * sc)],
                 fill=(255, 118, 48) if is_p2 else (235, 228, 214))

    # Halberd local transform
    def HW(pt):
        return T(_br_xf(pt, hx, hy, w_ang, False, 1.0))

    # Shaft + butt spike + collar bands
    _br_poly(draw_surf, [HW((-48, -4.5)), HW((98, -4.5)), HW((98, 4.5)), HW((-48, 4.5))],
             fill=(63, 48, 40), outline=col_out, width=max(1, 2.2 * sc))
    pygame.draw.line(draw_surf, (97, 73, 60), HW((-44, -2)), HW((94, -2)), max(1, int(2.2 * sc)))
    _br_poly(draw_surf, [HW((-48, -6)), HW((-62, 0)), HW((-48, 6))],
             fill=iron_m, outline=col_out, width=max(1, 2 * sc))
    for cx_b in (-24, 18, 56, 72):
        _br_poly(draw_surf, [HW((cx_b, -5.5)), HW((cx_b + 6, -5.5)), HW((cx_b + 6, 5.5)), HW((cx_b, 5.5))],
                 fill=iron_l, outline=col_out, width=max(1, 1.6 * sc))
    # Broad crescent axe blade
    _br_poly(draw_surf, [HW((64, 3)), HW((92, 3)), HW((98, 18)), HW((86, 32)), HW((68, 33)), HW((58, 22)), HW((60, 8))],
             fill=iron_d, outline=col_out, width=max(1, 2.2 * sc))
    _br_poly(draw_surf, [HW((66, 5)), HW((89, 5)), HW((93, 17)), HW((84, 26)), HW((70, 27)), HW((63, 18))],
             fill=iron_m)
    edge_col = (255, 152, 72) if is_p2 else (220, 214, 206)
    pygame.draw.lines(draw_surf, edge_col, False, [HW((94, 11)), HW((96, 20)), HW((86, 30)), HW((68, 31)), HW((60, 22))],
                      max(1, int(2.4 * sc)))
    # Armor-piercing rear fluke
    _br_poly(draw_surf, [HW((68, -4)), HW((80, -4)), HW((74, -22))],
             fill=iron_m, outline=col_out, width=max(1, 2 * sc))
    # Long spear tip
    _br_poly(draw_surf, [HW((86, -6)), HW((126, 0)), HW((86, 6))],
             fill=iron_l, outline=col_out, width=max(1, 2.2 * sc))
    pygame.draw.line(draw_surf, (255, 190, 107) if is_p2 else (242, 239, 233), HW((89, -3)), HW((122, 0)), max(1, int(1.6 * sc)))

    # Blood/ember burst on grab impale
    if pose.get("blood", 0.0) > 0.04:
        tp = HW((112, 0))
        bl = float(pose["blood"])
        for i in range(6):
            a = -0.8 + i * 0.3
            dist_b = (1.0 - bl) * 42.0 * sc + i * 3.0 * sc
            bx = tp[0] + (1.0 if fr else -1.0) * math.cos(a) * dist_b
            by = tp[1] + math.sin(a) * dist_b
            pygame.draw.circle(draw_surf, (220, 42, 36), (int(bx), int(by)), max(1, int(3.2 * sc)))

    # Front arm clutching Halberd + massive front pauldron
    f_sh = (sh_px + 18.0, sh_py + 6.0)
    f_el = ((f_sh[0] + hx) * 0.5 + 8.0, (f_sh[1] + hy) * 0.5 + 14.0)
    _br_limb(draw_surf, T(f_sh), T(f_el), 11, 9.5, iron_m, col_out, iron_hl, sc)
    _br_limb(draw_surf, T(f_el), T((hx, hy)), 9.5, 8.5, iron_l, col_out, iron_hl, sc)
    pygame.draw.circle(draw_surf, col_out, (int(hp[0]), int(hp[1])), max(2, int(10 * sc)))
    pygame.draw.circle(draw_surf, iron_m, (int(hp[0]), int(hp[1])), max(1, int(8 * sc)))
    _br_poly(draw_surf, [T((sh_px + 2, sh_py - 8)), T((sh_px + 26, sh_py - 16)), T((sh_px + 38, sh_py + 8)),
                         T((sh_px + 26, sh_py + 22)), T((sh_px + 2, sh_py + 14))],
             fill=iron_m, outline=col_out, width=max(1, 2.2 * sc))
    pygame.draw.line(draw_surf, rust, T((sh_px + 6, sh_py + 10)), T((sh_px + 32, sh_py + 6)), max(1, int(2.2 * sc)))
    pygame.draw.lines(draw_surf, iron_hl, False, [T((sh_px + 8, sh_py - 5)), T((sh_px + 24, sh_py - 9)), T((sh_px + 32, sh_py + 4))],
                      max(1, int(1.8 * sc)))

    if use_buf:
        if flash:
            draw_surf.fill((255, 232, 200, 0), special_flags=pygame.BLEND_RGB_ADD)
        if death_frac > 0.0:
            draw_surf.set_alpha(max(0, int(255 * (1.0 - death_frac))))
        target.blit(draw_surf, (int(ix - ox), int(iy - z_height - oy)))

    # Phase 2 blazing eye glint
    if is_p2 and death_frac < 0.7:
        ex_off = 5 if fr else -5
        eye_g = soft_glow(14, (255, 96, 32))
        target.blit(eye_g, (ix + ex_off - 14, int(iy - z_height - 96 * scale) - 14))


# =============================================================================
# ARTORIAS, THE ABYSSWALKER — CROUCHED PROWLER + LIMP LEFT ARM + 60FPS FLIP
# =============================================================================

def _artorias_pose_data(state, attack_kind, u, anim_t, flip_angle=0.0):
    u = _br_clamp(u)
    if attack_kind == "onehand_combo" and state in ("attack", "telegraph"):
        k = _br_eval_keys([
            {"t": 0.00, "pelvisY": -46, "torsoLean": 0.32, "armRHandX": 28, "armRHandY": -66, "swordAng": 0.36, "limpLag": 0.14, "legL": -0.45, "kneeL": 0.65, "legR": 0.36, "kneeR": 0.58, "smear": 0.0, "smearA": 0.0, "smearB": 0.0},
            {"t": 0.22, "pelvisY": -42, "torsoLean": -0.18, "armRHandX": -32, "armRHandY": -96, "swordAng": -2.45, "limpLag": 0.72, "legL": -0.58, "kneeL": 0.72, "legR": 0.22, "kneeR": 0.52, "smear": 0.0, "smearA": 0.0, "smearB": 0.0, "e": "io"},
            {"t": 0.36, "pelvisY": -42, "torsoLean": 0.48, "armRHandX": 54, "armRHandY": -56, "swordAng": 0.45, "limpLag": -0.65, "legL": -0.55, "kneeL": 0.42, "legR": 0.55, "kneeR": 0.65, "smear": 1.0, "smearA": -2.30, "smearB": 0.55, "e": "snap"},
            {"t": 0.48, "pelvisY": -38, "torsoLean": 0.55, "armRHandX": 38, "armRHandY": -32, "swordAng": 0.68, "limpLag": -0.35, "legL": -0.45, "kneeL": 0.55, "legR": 0.45, "kneeR": 0.72, "smear": 0.0, "smearA": 0.0, "smearB": 0.0, "e": "io"},
            {"t": 0.62, "pelvisY": -54, "torsoLean": -0.15, "armRHandX": 32, "armRHandY": -124, "swordAng": -1.45, "limpLag": 0.85, "legL": -0.35, "kneeL": 0.35, "legR": 0.48, "kneeR": 0.30, "smear": 1.0, "smearA": 0.65, "smearB": -1.55, "e": "snap"},
            {"t": 1.00, "pelvisY": -46, "torsoLean": 0.32, "armRHandX": 28, "armRHandY": -66, "swordAng": 0.36, "limpLag": 0.14, "legL": -0.45, "kneeL": 0.65, "legR": 0.36, "kneeR": 0.58, "smear": 0.0, "smearA": 0.0, "smearB": 0.0, "e": "io"},
        ], u)
        k["bodyRot"] = 0.0
        k["plumeSway"] = 24.0 + k["limpLag"] * 22.0
        k["thrustStreak"] = 0.0
        k["buffVortex"] = 0.0
        return k

    if attack_kind == "flip_slam" or state == "flip":
        uf = u if u > 0.0 else _br_clamp(abs(flip_angle) / 360.0)
        k = _br_eval_keys([
            {"t": 0.00, "bodyRot": 0.0, "pelvisY": -46, "torsoLean": 0.35, "armRHandX": 28, "armRHandY": -66, "swordAng": 0.36, "limpLag": 0.15, "legL": -0.45, "kneeL": 0.65, "legR": 0.36, "kneeR": 0.58},
            {"t": 0.16, "bodyRot": 0.0, "pelvisY": -34, "torsoLean": 0.65, "armRHandX": 12, "armRHandY": -42, "swordAng": -2.20, "limpLag": 0.45, "legL": -0.60, "kneeL": 0.95, "legR": 0.50, "kneeR": 0.95, "e": "io"},
            {"t": 0.36, "bodyRot": math.pi * 0.95, "pelvisY": -50, "torsoLean": 0.85, "armRHandX": 18, "armRHandY": -88, "swordAng": -1.60, "limpLag": -0.90, "legL": -0.85, "kneeL": 1.25, "legR": 0.65, "kneeR": 1.25, "e": "linear"},
            {"t": 0.54, "bodyRot": math.pi * 1.88, "pelvisY": -50, "torsoLean": 0.42, "armRHandX": 40, "armRHandY": -112, "swordAng": -0.85, "limpLag": 0.70, "legL": -0.45, "kneeL": 0.60, "legR": 0.40, "kneeR": 0.65, "e": "in"},
            {"t": 0.64, "bodyRot": _BR_TAU, "pelvisY": -36, "torsoLean": 0.62, "armRHandX": 54, "armRHandY": -36, "swordAng": 0.58, "limpLag": -0.60, "legL": -0.58, "kneeL": 0.52, "legR": 0.52, "kneeR": 0.88, "e": "snap"},
            {"t": 1.00, "bodyRot": _BR_TAU, "pelvisY": -46, "torsoLean": 0.35, "armRHandX": 28, "armRHandY": -66, "swordAng": 0.36, "limpLag": 0.15, "legL": -0.45, "kneeL": 0.65, "legR": 0.36, "kneeR": 0.58, "e": "io"},
        ], uf)
        k["plumeSway"] = 36.0
        k["smear"] = 0.95 if 0.22 <= uf <= 0.68 else 0.0
        k["smearA"], k["smearB"] = k["swordAng"] - 1.7, k["swordAng"] + 0.3
        k["thrustStreak"] = 0.0
        k["buffVortex"] = 0.0
        return k

    if attack_kind == "abyss_lunge" and state in ("attack", "telegraph", "run"):
        k = _br_eval_keys([
            {"t": 0.00, "pelvisY": -46, "torsoLean": 0.32, "armRHandX": 28, "armRHandY": -66, "swordAng": 0.36, "limpLag": 0.15, "legL": -0.45, "kneeL": 0.65, "legR": 0.36, "kneeR": 0.58},
            {"t": 0.28, "pelvisY": -34, "torsoLean": 0.52, "armRHandX": -24, "armRHandY": -54, "swordAng": 0.02, "limpLag": 0.65, "legL": -0.70, "kneeL": 0.62, "legR": 0.45, "kneeR": 0.88, "e": "io"},
            {"t": 0.48, "pelvisY": -42, "torsoLean": 0.68, "armRHandX": 56, "armRHandY": -58, "swordAng": 0.02, "limpLag": 1.05, "legL": -0.82, "kneeL": 0.18, "legR": 0.58, "kneeR": 0.42, "e": "snap"},
            {"t": 1.00, "pelvisY": -46, "torsoLean": 0.32, "armRHandX": 28, "armRHandY": -66, "swordAng": 0.36, "limpLag": 0.15, "legL": -0.45, "kneeL": 0.65, "legR": 0.36, "kneeR": 0.58, "e": "io"},
        ], u)
        k["bodyRot"] = 0.0
        k["plumeSway"] = 52.0 if 0.30 <= u <= 0.62 else 16.0
        k["smear"] = 0.0
        k["thrustStreak"] = 0.90 if 0.34 <= u <= 0.56 else 0.0
        k["buffVortex"] = 0.0
        return k

    if attack_kind == "spinning_cleave" and state in ("attack", "telegraph"):
        spin = _br_seg(u, 0.20, 0.62)
        a = _br_lerp(-1.8, -1.8 + _BR_TAU, _br_ease_in_out_cubic(spin)) if spin > 0.0 else _br_lerp(0.36, -1.8, _br_seg(u, 0.0, 0.20))
        return {
            "bodyRot": 0.0, "pelvisY": -42.0, "torsoLean": 0.42,
            "legL": -0.52, "kneeL": 0.58, "legR": 0.52, "kneeR": 0.58,
            "armRHandX": math.cos(a) * 44.0, "armRHandY": -68.0 + math.sin(a) * 18.0, "swordAng": a,
            "limpLag": -0.95 if 0.20 <= u <= 0.62 else 0.16,
            "plumeSway": 50.0 if 0.20 <= u <= 0.62 else 16.0,
            "smear": 1.0 if 0.22 <= u <= 0.64 else 0.0, "smearA": a - 2.1, "smearB": a + 0.15,
            "thrustStreak": 0.0, "buffVortex": 0.0,
        }

    if state == "buff" or attack_kind == "abyss_buff":
        ch = _br_seg(u if u > 0 else (anim_t % 1.0), 0.0, 0.65)
        er = 0.65 <= u <= 0.88
        return {
            "bodyRot": 0.0,
            "pelvisY": _br_lerp(-46.0, -28.0, _br_ease_in_out_cubic(ch)) if not er else -40.0,
            "torsoLean": _br_lerp(0.32, 0.68, ch) if not er else -0.22,
            "legL": -0.50, "kneeL": 0.90, "legR": 0.45, "kneeR": 0.88,
            "armRHandX": 32.0, "armRHandY": -42.0 if not er else -98.0,
            "swordAng": 0.85 if not er else -1.45,
            "limpLag": 0.10 if not er else -0.70,
            "plumeSway": 48.0 if er else 22.0,
            "smear": 0.0, "smearA": 0.0, "smearB": 0.0, "thrustStreak": 0.0,
            "buffVortex": ch if not er else 0.0,
        }

    if state in ("walk", "run"):
        c = anim_t * (10.5 if state == "run" else 7.2)
        s = math.sin(c)
        return {
            "bodyRot": 0.0, "pelvisY": -45.0 + abs(math.cos(c)) * -5.0,
            "torsoLean": (0.48 if state == "run" else 0.40) + math.sin(c * 2.0) * 0.04,
            "legL": s * 0.52 - 0.15, "kneeL": max(0.18, -math.cos(c) * 0.65 + 0.42),
            "legR": -s * 0.52 + 0.05, "kneeR": max(0.18, math.cos(c) * 0.65 + 0.42),
            "armRHandX": 30.0 + s * 6.0, "armRHandY": -60.0 + math.cos(c) * 5.0,
            "swordAng": 0.48 + s * 0.10,
            "limpLag": 0.25 + math.sin(c - 1.2) * 0.22,
            "plumeSway": 18.0 + math.sin(c * 2.0) * 10.0,
            "smear": 0.0, "smearA": 0.0, "smearB": 0.0, "thrustStreak": 0.0, "buffVortex": 0.0,
        }

    if state == "stagger":
        return {
            "bodyRot": 0.0, "pelvisY": -40.0, "torsoLean": -0.22,
            "legL": -0.35, "kneeL": 0.55, "legR": 0.30, "kneeR": 0.50,
            "armRHandX": 14.0, "armRHandY": -58.0, "swordAng": 0.95,
            "limpLag": -0.45, "plumeSway": 10.0,
            "smear": 0.0, "smearA": 0.0, "smearB": 0.0, "thrustStreak": 0.0, "buffVortex": 0.0,
        }

    if state == "death":
        return {
            "bodyRot": 0.0, "pelvisY": -22.0, "torsoLean": 0.85,
            "legL": -0.60, "kneeL": 1.15, "legR": 0.50, "kneeR": 1.10,
            "armRHandX": 34.0, "armRHandY": -20.0, "swordAng": 0.42,
            "limpLag": 0.35, "plumeSway": 6.0,
            "smear": 0.0, "smearA": 0.0, "smearB": 0.0, "thrustStreak": 0.0, "buffVortex": 0.0,
        }

    # Crouched Prowler Idle
    b = math.sin(anim_t * 3.1)
    return {
        "bodyRot": 0.0, "pelvisY": -46.0 + b * 2.5, "torsoLean": 0.32 + b * 0.03,
        "legL": -0.45, "kneeL": 0.65, "legR": 0.36, "kneeR": 0.58,
        "armRHandX": 28.0, "armRHandY": -66.0 + b * 3.0, "swordAng": 0.36 + b * 0.05,
        "limpLag": 0.14 + math.sin(anim_t * 2.6 - 0.8) * 0.08,
        "plumeSway": 14.0 + math.sin(anim_t * 3.0 - 0.4) * 10.0,
        "smear": 0.0, "smearA": 0.0, "smearB": 0.0, "thrustStreak": 0.0, "buffVortex": 0.0,
    }


def _artorias_greatsword_surf(buff_level, angle_q):
    """Legacy cache stub retained for compatibility."""
    w, h = 110, 34
    s = surface(w, h)
    out = (10, 9, 18)
    col = (72, 58, 117) if buff_level >= 1 else (86, 116, 166)
    blade = (41, 20, 69) if buff_level >= 1 else (51, 70, 107)
    edge = (240, 212, 255) if buff_level >= 1 else (234, 242, 255)
    pygame.draw.rect(s, out, (2, 13, 24, 8))
    pygame.draw.polygon(s, col, [(22, 4), (32, 13), (32, 21), (22, 30), (19, 17)])
    pygame.draw.polygon(s, blade, [(30, 11), (92, 13), (108, 17), (92, 21), (30, 23)])
    pygame.draw.line(s, edge, (34, 13), (104, 17), 2)
    big = surface(220, 220)
    big.blit(s, (110 - 20, 110 - 17))
    return _opt_alpha(pygame.transform.rotate(big, -angle_q))


def _artorias_body_surf(pose, buff_level, facing_right, anim_q):
    """High-res fallback icon/portrait surface for Artorias."""
    cw, ch = 128, 144
    s = surface(cw, ch)
    draw_artorias(s, cw // 2, ch - 14, buff_level=buff_level, state=pose, facing_right=facing_right,
                  anim_t=anim_q * 0.22, scale=0.82)
    return _opt_alpha(s)


def _artorias_fallback_surf(d, frame, moving, action):
    pose = "walk" if moving else ("telegraph" if action == 1 else "idle")
    return _artorias_body_surf(pose, 0, d != DIR_LEFT, frame % 6)


def draw_artorias(target, x, y, buff_level=0, state="idle", facing_right=True,
                  anim_t=0.0, weapon_angle=-0.5, z_height=0.0, flip_angle=0.0,
                  telegraph=0.0, flash=False, tilt=0.0, death_frac=0.0, scale=1.0,
                  attack_kind="", pose_u=0.0):
    """Draw redesigned Artorias: crouched prowler, broken limp left arm & 1H Greatsword."""
    ix, iy = int(x), int(y)
    is_buff = buff_level >= 1
    fr = bool(facing_right)
    sc = 0.80 * float(scale)

    col_out = (10, 9, 18)
    steel_dd = (24, 20, 43) if is_buff else (31, 42, 66)
    steel_d = (42, 35, 71) if is_buff else (51, 70, 107)
    steel_m = (72, 58, 117) if is_buff else (86, 116, 166)
    steel_l = (120, 98, 181) if is_buff else (143, 176, 223)
    steel_hl = (195, 163, 255) if is_buff else (202, 220, 245)
    cloth_d = (32, 16, 61) if is_buff else (22, 45, 97)
    cloth_m = (76, 40, 138) if is_buff else (40, 81, 153)
    cloth_l = (158, 94, 255) if is_buff else (93, 143, 224)
    abyss = (196, 110, 255) if is_buff else (138, 79, 255)

    # Ground shadow shrinks with airborne somersault flip
    sh_scale = max(0.32, 1.0 - z_height / 170.0)
    try:
        sh = shadow_surf(max(12, int(74 * sh_scale * scale)), max(5, int(20 * sh_scale * scale)))
        target.blit(sh, (ix - sh.get_width() // 2, iy - sh.get_height() // 2 + 2))
    except Exception:
        pass

    # Abyssal purple-black smoke glow
    if death_frac < 0.85:
        base_r = 46 if not is_buff else 68
        pulse = 0.82 + 0.18 * math.sin(anim_t * (6.0 if not is_buff else 9.0))
        gr = max(14, int(base_r * pulse * scale))
        g = soft_glow(gr, (152, 62, 228) if is_buff else (92, 40, 148))
        target.blit(g, (ix - gr, int(iy - z_height - 50 * scale) - gr))

    if state == "buff" and death_frac <= 0.0:
        r_outer = int(52 + 24 * abs(math.sin(anim_t * 8.0)))
        rs = ring_surf(r_outer, (166, 76, 255), 4)
        target.blit(rs, (ix - rs.get_width() // 2, iy - rs.get_height() // 2))
    elif telegraph > 0.0 and death_frac <= 0.0:
        rs = ring_surf(int(34 + 16 * telegraph), (176, 98, 255), 2)
        target.blit(rs, (ix - rs.get_width() // 2, iy - rs.get_height() // 2))

    pose = _artorias_pose_data(state, attack_kind, pose_u, anim_t, flip_angle=flip_angle)
    use_buf = bool(flash or death_frac > 0.0)
    if use_buf:
        bw = max(240, int(340 * scale))
        bh = max(220, int(280 * scale))
        draw_surf = surface(bw, bh)
        ox, oy = bw * 0.5, bh - 44.0
    else:
        draw_surf = target
        ox, oy = float(ix), float(iy - z_height)

    px, py = 0.0, float(pose["pelvisY"])
    body_rot = float(pose.get("bodyRot", 0.0))
    com_y = py - 22.0
    torso_lean = float(pose["torsoLean"]) + math.radians(tilt) * 0.2
    sp_x = px + math.sin(torso_lean) * 44.0
    sp_y = py - math.cos(torso_lean) * 44.0
    sway = float(pose.get("plumeSway", 18.0))

    def T(pt):
        if body_rot:
            pt = _br_xf(pt, 0.0, com_y, body_rot, False, 1.0)
            pt = (pt[0], pt[1])
            return _br_xf((pt[0], pt[1] - com_y), ox, oy, 0.0, not fr, sc) if False else _br_xf(
                (math.cos(body_rot) * pt[0] - math.sin(body_rot) * (pt[1] - com_y),
                 com_y + math.sin(body_rot) * pt[0] + math.cos(body_rot) * (pt[1] - com_y)),
                ox, oy, 0.0, not fr, sc)
        return _br_xf(pt, ox, oy, 0.0, not fr, sc)

    def _rot_com(pt):
        if not body_rot:
            return pt
        rx, ry = pt[0], pt[1] - com_y
        c, s = math.cos(body_rot), math.sin(body_rot)
        return (rx * c - ry * s, com_y + rx * s + ry * c)

    def P(pt):
        return _br_xf(_rot_com(pt), ox, oy, 0.0, not fr, sc)

    def PL(pt):
        local = _br_xf(pt, px, py, torso_lean, False, 1.0)
        return _br_xf(_rot_com(local), ox, oy, 0.0, not fr, sc)

    # Layer 1: Flowing tattered cobalt scarf / cloak
    cloak = (
        [P((sp_x - 10, sp_y - 2))]
        + [P(p) for p in _br_qbez((sp_x - 10, sp_y - 2), (sp_x - 42 - sway, sp_y + 12), (px - 58 - sway * 0.9, py + 24), 6)[1:]]
        + [P((px - 44 - sway * 0.5, py + 32)), P((px - 22, py + 14)), P((px - 6, py + 16))]
    )
    _br_poly(draw_surf, cloak, fill=cloth_d, outline=col_out, width=max(1, 2.2 * sc))
    _br_poly(draw_surf, [P((sp_x - 10, sp_y + 2)), P((sp_x - 36 - sway * 0.8, sp_y + 16)),
                         P((px - 52 - sway * 0.8, py + 20)), P((px - 28, py + 10))], fill=cloth_m)

    # Layer 2: ICONIC BROKEN / LIMP LEFT ARM (dangling slackly opposite inertia!)
    limp_lag = float(pose["limpLag"])
    l_sh = (sp_x - 16.0, sp_y + 6.0)
    l_el = (l_sh[0] - math.sin(limp_lag) * 20.0 - 8.0, l_sh[1] + math.cos(limp_lag) * 20.0)
    l_ha = (l_el[0] - math.sin(limp_lag * 1.35) * 22.0 - 4.0, l_el[1] + math.cos(limp_lag * 1.35) * 22.0)
    _br_limb(draw_surf, P(l_sh), P(l_el), 7.5, 6.0, steel_dd, col_out, None, sc)
    _br_limb(draw_surf, P(l_el), P(l_ha), 5.5, 4.5, steel_d, col_out, None, sc)
    # Torn cobalt bandage hanging off broken left elbow
    pygame.draw.line(draw_surf, cloth_l, P(l_el), P((l_el[0] - 6 - sway * 0.15, l_el[1] + 18)), max(1, int(2.2 * sc)))
    # Cracked/splintered left pauldron
    _br_poly(draw_surf, [P((l_sh[0] - 10, l_sh[1] - 7)), P((l_sh[0] + 6, l_sh[1] - 7)),
                         P((l_sh[0] + 6, l_sh[1] + 6)), P((l_sh[0] - 10, l_sh[1] + 6))],
             fill=(92, 80, 107), outline=col_out, width=max(1, 1.6 * sc))
    pygame.draw.line(draw_surf, abyss, P((l_sh[0] - 6, l_sh[1] - 5)), P((l_sh[0] - 2, l_sh[1] + 3)), max(1, int(1.4 * sc)))

    # Layer 3: Crouched Prowler Wolf-Knight Legs
    def _draw_art_leg(hip_x, hip_y, hip_a, knee_b, shade):
        t_len, s_len = 25.0, 27.0
        kx = hip_x + math.sin(hip_a) * t_len
        ky = hip_y + math.cos(hip_a) * t_len
        sa = hip_a - knee_b
        fx = kx + math.sin(sa) * s_len
        fy = ky + math.cos(sa) * s_len
        _br_limb(draw_surf, P((hip_x, hip_y)), P((kx, ky)), 9.5, 7.5, steel_dd if shade else steel_d, col_out, None if shade else steel_m, sc)
        _br_limb(draw_surf, P((kx, ky)), P((fx, fy)), 7.5, 6.0, steel_d if shade else steel_m, col_out, None if shade else steel_hl, sc)
        _br_poly(draw_surf, [P((kx - 2, ky - 5)), P((kx + 8, ky)), P((kx - 1, ky + 6))],
                 fill=steel_d if shade else steel_l, outline=col_out, width=max(1, 1.8 * sc))
        _br_poly(draw_surf, [P((fx - 7, fy - 3)), P((fx + 14, fy + 2)), P((fx + 11, fy + 6)), P((fx - 8, fy + 5))],
                 fill=steel_dd if shade else steel_d, outline=col_out, width=max(1, 1.8 * sc))

    _draw_art_leg(px - 6, py, pose["legL"], pose["kneeL"], True)
    _draw_art_leg(px + 6, py, pose["legR"], pose["kneeR"], False)

    # Layer 4: V-taper Wolf-Knight cuirass, tattered surcoat, plume & pointed Gothic helm
    _br_poly(draw_surf, [PL((-12, -4)), PL((12, -4)), PL((18, 28)), PL((6, 20)), PL((0, 30)), PL((-10, 22)), PL((-18, 28))],
             fill=cloth_d, outline=col_out, width=max(1, 2.2 * sc))
    pygame.draw.line(draw_surf, cloth_l, PL((-4, 2)), PL((-4, 22)), max(1, int(1.6 * sc)))
    pygame.draw.line(draw_surf, cloth_l, PL((5, 2)), PL((5, 18)), max(1, int(1.6 * sc)))
    _br_poly(draw_surf, [PL((-14, 0)), PL((-22, -42)), PL((22, -42)), PL((14, 0))],
             fill=steel_dd, outline=col_out, width=max(1, 2.4 * sc))
    _br_poly(draw_surf, [PL((-12, -16)), PL((-18, -40)), PL((18, -40)), PL((12, -16))], fill=steel_m)
    pygame.draw.lines(draw_surf, steel_hl, False, [PL((-10, -36)), PL((0, -22)), PL((10, -36))], max(1, int(1.4 * sc)))
    pygame.draw.lines(draw_surf, steel_hl, False, [PL((-14, -14)), PL((0, -9)), PL((14, -14))], max(1, int(1.4 * sc)))

    # Flowing Cobalt Plume
    plume = (
        [PL((-2, -68))]
        + [PL(p) for p in _br_qbez((-2, -68), (-24 - sway * 0.5, -80), (-48 - sway, -54), 5)[1:]]
        + [PL((-30 - sway * 0.4, -46)), PL((-18 - sway * 0.2, -52)), PL((-4, -56))]
    )
    _br_poly(draw_surf, plume, fill=cloth_d, outline=col_out, width=max(1, 2 * sc))
    pygame.draw.lines(draw_surf, cloth_l, False, [PL(p) for p in _br_qbez((-4, -66), (-22 - sway * 0.5, -74), (-44 - sway * 0.9, -56), 5)],
                      max(1, int(1.8 * sc)))

    # Pointed Wolf-Knight Helm & void visor glint
    _br_poly(draw_surf, [PL((-11, -44)), PL((-10, -60)), PL((0, -76)), PL((12, -58)), PL((11, -44))],
             fill=steel_d, outline=col_out, width=max(1, 2.2 * sc))
    _br_poly(draw_surf, [PL((-2, -72)), PL((9, -58)), PL((8, -46)), PL((-2, -46))], fill=steel_m)
    pygame.draw.line(draw_surf, steel_hl, PL((-1, -72)), PL((7, -58)), max(1, int(1.6 * sc)))
    _br_poly(draw_surf, [PL((-4, -57)), PL((10, -56)), PL((8, -50)), PL((-3, -51))], fill=(8, 4, 16))
    ep = PL((5, -53.5))
    pygame.draw.circle(draw_surf, (224, 163, 255) if is_buff else (156, 114, 232),
                       (int(ep[0]), int(ep[1])), max(1, int((2.6 if is_buff else 1.8) * sc)))

    # Layer 5: Intact RIGHT ARM gripping Massive Cursed Greatsword strictly 1-HANDED
    hx, hy = float(pose["armRHandX"]), float(pose["armRHandY"])
    sw_ang = float(pose["swordAng"])
    hp = P((hx, hy))

    if pose.get("smear", 0.0) > 0.02 and pose.get("thrustStreak", 0.0) <= 0.02:
        sa, sb = float(pose["smearA"]) + body_rot, float(pose["smearB"]) + body_rot
        if not fr:
            sa, sb = math.pi - sa, math.pi - sb
        _br_smear_arc(draw_surf, hp[0], hp[1], 96 * sc, sa, sb, 28 * sc,
                      (168, 72, 255) if is_buff else (104, 132, 224),
                      (235, 196, 255) if is_buff else (220, 235, 255),
                      float(pose["smear"]) * 0.85)
    if pose.get("thrustStreak", 0.0) > 0.02:
        dir_x = 1.0 if fr else -1.0
        _br_poly(draw_surf, [(hp[0] - dir_x * 36 * sc, hp[1] - 11 * sc),
                             (hp[0] + dir_x * 162 * sc, hp[1]),
                             (hp[0] - dir_x * 36 * sc, hp[1] + 11 * sc)],
                 fill=(182, 86, 255) if is_buff else (116, 142, 235))

    def SW(pt):
        return P(_br_xf(pt, hx, hy, sw_ang, False, 1.0))

    # Pommel, grip, winged crossguard & greatsword blade
    _br_poly(draw_surf, [SW((-24, -3.5)), SW((8, -3.5)), SW((8, 3.5)), SW((-24, 3.5))],
             fill=(34, 38, 56), outline=col_out, width=max(1, 2 * sc))
    pm = SW((-26, 0))
    pygame.draw.circle(draw_surf, col_out, (int(pm[0]), int(pm[1])), max(2, int(6.5 * sc)))
    pygame.draw.circle(draw_surf, (197, 142, 255) if is_buff else steel_hl, (int(pm[0]), int(pm[1])), max(1, int(4.8 * sc)))
    _br_poly(draw_surf, [SW((4, -18)), SW((14, -7)), SW((14, 7)), SW((4, 18)), SW((2, 5)), SW((2, -5))],
             fill=(105, 50, 168) if is_buff else steel_m, outline=col_out, width=max(1, 2.2 * sc))
    _br_poly(draw_surf, [SW((12, -8.5)), SW((106, -5.5)), SW((128, 0)), SW((106, 6.5)), SW((12, 8.5))],
             fill=(41, 20, 69) if is_buff else steel_d, outline=col_out, width=max(1, 2.2 * sc))
    pygame.draw.line(draw_surf, (185, 110, 255) if is_buff else steel_l, SW((16, 0)), SW((118, 0)), max(1, int(2.6 * sc)))
    pygame.draw.lines(draw_surf, (240, 212, 255) if is_buff else (234, 242, 255), False,
                      [SW((16, -6.5)), SW((105, -4)), SW((124, 0))], max(1, int(1.6 * sc)))

    # Front right arm & large layered Wolf-Knight pauldron
    r_sh = (sp_x + 14.0, sp_y + 4.0)
    r_el = ((r_sh[0] + hx) * 0.5 + 8.0, (r_sh[1] + hy) * 0.5 + 8.0)
    _br_limb(draw_surf, P(r_sh), P(r_el), 9.0, 7.5, steel_m, col_out, steel_hl, sc)
    _br_limb(draw_surf, P(r_el), P((hx, hy)), 7.5, 6.5, steel_l, col_out, steel_hl, sc)
    pygame.draw.circle(draw_surf, col_out, (int(hp[0]), int(hp[1])), max(2, int(8.2 * sc)))
    pygame.draw.circle(draw_surf, steel_m, (int(hp[0]), int(hp[1])), max(1, int(6.6 * sc)))
    _br_poly(draw_surf, [P((r_sh[0] - 10, r_sh[1] - 8)), P((r_sh[0] + 14, r_sh[1] - 12)),
                         P((r_sh[0] + 20, r_sh[1] + 6)), P((r_sh[0] + 6, r_sh[1] + 14)), P((r_sh[0] - 10, r_sh[1] + 8))],
             fill=steel_m, outline=col_out, width=max(1, 2.2 * sc))
    pygame.draw.lines(draw_surf, steel_hl, False,
                      [P((r_sh[0] - 4, r_sh[1] - 4)), P((r_sh[0] + 10, r_sh[1] - 7)), P((r_sh[0] + 14, r_sh[1] + 4))],
                      max(1, int(1.6 * sc)))

    if use_buf:
        if flash:
            draw_surf.fill((220, 200, 255, 0), special_flags=pygame.BLEND_RGB_ADD)
        if death_frac > 0.0:
            draw_surf.set_alpha(max(0, int(255 * (1.0 - death_frac))))
        target.blit(draw_surf, (int(ix - ox), int(iy - z_height - oy)))
