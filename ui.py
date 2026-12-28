"""Memorias - ui: HUD, title, dialogue, overlays, shop, forge, travel, debug (fully procedural)."""
import math
import os

import pygame

from sprites import (
    SCREEN_W, SCREEN_H, FPS, PAL, CLASS_IDS, CLASS_NAMES, ACTOR_KINDS,
    DIR_DOWN, text_surf, icon, soft_glow, ring_surf, actor_surface, vfx_arc,
)
from world_map import (
    MAP_W, MAP_H, TILE, MINI_RGB, MINI_GATE, MINI_POI, ZONE_NAMES, ZONE_DARK,
    CITADEL_MAP_V, world_map_size,
    T_DEEP, T_WATER, T_SHALLOW, T_GRASS, T_GRASS_D, T_FOREST, T_DIRT,
    T_STONE, T_STONE_MOSS, T_STONE_CRACK, T_WOOD,
)
from entities import Companion
from engine import (
    TEXTURE_ORDER, TEXTURE_NAMES, RESOLUTION_ORDER, RESOLUTION_NAMES,
    DISPLAY_MODE_ORDER, DISPLAY_MODE_NAMES, SCALE_FILTER_ORDER, SCALE_FILTER_NAMES,
    UI_SCALE_ORDER, TEXT_SCALE_ORDER, TEXT_SCALE_NAMES, TEXT_SCALE_MULT,
    DIFF_ORDER, DIFF_NAMES, DIFF_DESC, ITEMS, PERKS, CLASS_DATA, SHOP_STOCK,
    PAUSE_ITEMS, MAX_LEVEL, AMBIENT_NAMES, frost_surface,
    PRESET_ORDER, PRESET_NAMES, LIGHTING_ORDER, LIGHTING_NAMES,
    PARTICLE_STEPS, PARTICLE_NAMES,
    CURSOR_COLOR_ORDER, CURSOR_COLOR_NAMES,
    CURSOR_SIZE_ORDER, CURSOR_SIZE_NAMES,
    LANG_ORDER, LANG_NAMES,
    SAVE_SLOT_COUNT, MAP_DISPLAY_NAMES, THUMB_SIZE,
)

# ----------------------------------------------------------------------------- palette
INK = (8, 10, 18)
PANEL = (12, 16, 28)
PANEL_L = (22, 28, 46)
PANEL_BD = (94, 112, 152)
GOLD = (255, 228, 136)
GOLD_D = (218, 178, 88)
AMBER = (255, 184, 88)
CYAN = (124, 220, 255)
CYAN_L = (206, 244, 255)
RED = (248, 112, 104)
GREEN = (150, 238, 166)
BLUE = (118, 164, 250)
PURPLE = (200, 162, 248)
TEXT = (244, 241, 230)      # #F4F1E6 warm ivory
TEXT_SUB = (230, 236, 245)  # #E6ECF5 bright secondary label
DIM = (214, 222, 236)       # legible muted label on dark UI
DARKTXT = (26, 20, 10)      # ONLY for bright gold/yellow/cyan solid badges

TITLE = "MEMORIAS"
SUBTITLE = "ECHOES OF THE HOLLOW KING"
VERSION = "v1.0  ·  every pixel, note and word generated in code"
MINI_W, MINI_H = 180, 135


def frost(screen):
    """Blurred, darkened copy of the current frame for overlay backdrops."""
    return frost_surface(screen)


# ----------------------------------------------------------------------------- tiny drawing toolkit
def _clamp(v, lo=0.0, hi=1.0):
    return lo if v < lo else (hi if v > hi else v)


def _fade(color, alpha):
    a = _clamp(float(alpha) / 255.0)
    return (int(color[0] * a), int(color[1] * a), int(color[2] * a))


def _lerp(c1, c2, t):
    t = _clamp(t)
    return (int(c1[0] + (c2[0] - c1[0]) * t), int(c1[1] + (c2[1] - c1[1]) * t), int(c1[2] + (c2[2] - c1[2]) * t))


def _ui_opt_alpha(s):
    if s is None:
        return None
    try:
        if pygame.display.get_surface() is not None:
            return s.convert_alpha()
    except Exception:
        pass
    return s


def _ui_opt_opaque(s):
    if s is None:
        return None
    try:
        if pygame.display.get_surface() is not None:
            return s.convert()
    except Exception:
        pass
    return s


_TEXT_SCALE = 1.0


def set_text_scale(value):
    global _TEXT_SCALE
    if isinstance(value, str):
        mult = float(TEXT_SCALE_MULT.get(value, 1.0))
    else:
        try:
            mult = float(value)
        except Exception:
            mult = 1.0
    mult = max(0.75, min(1.5, mult))
    if abs(mult - _TEXT_SCALE) > 1e-4:
        _TEXT_SCALE = mult
        _WRAP_CACHE.clear()
    return _TEXT_SCALE


def sync_text_scale(game):
    try:
        st = getattr(game, "settings", None)
        gfx = st.gfx if st is not None else {}
        return set_text_scale(gfx.get("ui_text_scale", "standard"))
    except Exception:
        return set_text_scale(1.0)


def _fs(size):
    return max(8, int(round(float(size) * _TEXT_SCALE)))


def _lh(base_line_h):
    return max(12, int(round(float(base_line_h) * _TEXT_SCALE)))


def _tw(text, size=16, bold=False):
    sz = _fs(size)
    try:
        return text_surf(str(text), sz, (230, 230, 230), bold=bold, shadow=False).get_width()
    except Exception:
        return max(1, int(len(str(text)) * sz * 0.55))


_WRAP_CACHE = {}


def _wrap(text, size, maxw, bold=False):
    key = (str(text), int(size), int(maxw), bool(bold), round(_TEXT_SCALE, 2))
    got = _WRAP_CACHE.get(key)
    if got is not None:
        return got
    out = []
    cur = ""
    for word in str(text).split():
        trial = word if not cur else cur + " " + word
        if not cur or _tw(trial, size, bold) <= maxw:
            cur = trial
        else:
            out.append(cur)
            cur = word
    if cur:
        out.append(cur)
    if len(_WRAP_CACHE) > 512:
        _WRAP_CACHE.clear()
    _WRAP_CACHE[key] = out
    return out


def _text(surface, text, x, y, size=18, color=TEXT, bold=False, anchor="tl", shadow=True, alpha=255):
    col = color if alpha >= 255 else _fade(color, alpha)
    surf = text_surf(str(text), _fs(size), col, bold=bold, shadow=shadow)
    w, h = surf.get_size()
    ay, ax = anchor[0], anchor[1]
    px = x - (w // 2 if ax == "c" else (w if ax == "r" else 0))
    py = y - (h // 2 if ay == "m" else (h if ay == "b" else 0))
    surface.blit(surf, (int(px), int(py)))
    return w


def _panel(surface, x, y, w, h, fill=PANEL, border=PANEL_BD, radius=10, width=1):
    iw, ih = int(w), int(h)
    rect = pygame.Rect(int(x), int(y), iw, ih)
    # clamp the corner radius so thin separators and small badges never trip pygame's rect renderer
    r = max(0, min(int(radius), iw // 2, ih // 2))
    if fill is not None:
        pygame.draw.rect(surface, fill, rect, border_radius=r)
    if border is not None and width > 0:
        pygame.draw.rect(surface, border, rect, width, border_radius=r)
    return rect


_VEILS = {}
_SHADES = {}


def _veil(surface, color=(6, 8, 16), alpha=130):
    try:
        sw, sh = surface.get_size()
    except Exception:
        sw, sh = SCREEN_W, SCREEN_H
    key = (int(sw), int(sh), tuple(color), int(alpha))
    s = _VEILS.get(key)
    if s is None:
        try:
            s = _ui_opt_alpha(pygame.Surface((int(sw), int(sh)), pygame.SRCALPHA))
            s.fill(tuple(color) + (int(alpha),))
        except Exception:
            s = None
        if len(_VEILS) > 24:
            _VEILS.clear()
        _VEILS[key] = s
    if s is not None:
        surface.blit(s, (0, 0))


def _shade(surface, x, y, w, h, color=(5, 7, 14), alpha=170):
    key = (int(w), int(h), tuple(color), int(alpha))
    s = _SHADES.get(key)
    if s is None:
        try:
            s = _ui_opt_alpha(pygame.Surface((int(w), int(h)), pygame.SRCALPHA))
            s.fill(tuple(color) + (int(alpha),))
        except Exception:
            s = None
        if len(_SHADES) > 48:
            _SHADES.clear()
        _SHADES[key] = s
    if s is not None:
        surface.blit(s, (int(x), int(y)))


def bar(surface, x, y, w, h, frac, color, bg=None, border=None):
    """Reusable progress bar with a dark trough, glossy fill and optional border."""
    w, h = int(w), int(h)
    rect = pygame.Rect(int(x), int(y), w, h)
    rad = max(1, min(6, h // 2))
    bgc = bg if bg is not None else (16, 18, 28)
    pygame.draw.rect(surface, bgc, rect, border_radius=rad)
    f = _clamp(float(frac))
    inner_w = max(0, w - 2)
    fw = int(round(inner_w * f))
    if fw > 0:
        fill_r = pygame.Rect(rect.x + 1, rect.y + 1, fw, max(1, h - 2))
        pygame.draw.rect(surface, color, fill_r, border_radius=max(1, rad - 1))
        if h >= 9:
            hi = tuple(min(255, int(c * 1.22 + 20)) for c in color[:3])
            pygame.draw.rect(surface, hi, pygame.Rect(rect.x + 2, rect.y + 2, max(1, fw - 2), max(1, (h - 2) // 3)), border_radius=1)
    if border is not None:
        pygame.draw.rect(surface, border, rect, 1, border_radius=rad)
    return rect


# ----------------------------------------------------------------------------- UI scale helpers
_HOT_XFORM = None   # (src_x, src_y, dst_x, dst_y, scale) or None
_UI_REGION_CACHE = {}
_UI_SCALED_CACHE = {}


def _ui_scale(game):
    try:
        v = float(game.settings.gfx.get("ui_scale", 1.0))
        if v != v:
            return 1.0
        return max(0.85, min(1.30, v))
    except Exception:
        return 1.0


def _screen_size(game):
    scr = getattr(game, "screen", None)
    if scr is not None:
        try:
            w, h = scr.get_size()
            if w > 0 and h > 0:
                return (int(w), int(h))
        except Exception:
            pass
    return (SCREEN_W, SCREEN_H)


def _fit_scale(raw_scale, lw, lh, avail_w, avail_h, margin=8):
    """Smart clamp UI scale so panels and text never overflow screen edges."""
    lw = max(1.0, float(lw))
    lh = max(1.0, float(lh))
    mw = max(1.0, float(avail_w) - margin * 2.0)
    mh = max(1.0, float(avail_h) - margin * 2.0)
    s = min(float(raw_scale), mw / lw, mh / lh)
    return max(0.55, min(1.35, s))


def _get_region_buf(key, w, h):
    w, h = max(1, int(w)), max(1, int(h))
    s = _UI_REGION_CACHE.get(key)
    if s is None or s.get_size() != (w, h):
        try:
            s = pygame.Surface((w, h), pygame.SRCALPHA)
        except Exception:
            return None
        _UI_REGION_CACHE[key] = s
    s.fill((0, 0, 0, 0))
    return s


def _get_scaled_buf(key, w, h):
    w, h = max(1, int(w)), max(1, int(h))
    s = _UI_SCALED_CACHE.get(key)
    if s is None or s.get_size() != (w, h):
        try:
            s = pygame.Surface((w, h), pygame.SRCALPHA)
        except Exception:
            return None
        _UI_SCALED_CACHE[key] = s
    return s


def _draw_scaled_region(game, target, cache_key, lx, ly, lw, lh, anchor, draw_fn, raw_scale=None, margin=6):
    """Render a UI panel cleanly scaled by ui_scale with smart edge clamping & exact hitbox mapping."""
    global _HOT_XFORM
    tw, th = _screen_size(game)
    rs = _ui_scale(game) if raw_scale is None else float(raw_scale)
    s = _fit_scale(rs, lw, lh, tw, th, margin=margin)
    dw = max(1, int(round(lw * s)))
    dh = max(1, int(round(lh * s)))
    if anchor == "tl":
        dx, dy = margin, margin
    elif anchor == "tr":
        dx, dy = tw - dw - margin, margin
    elif anchor == "tc":
        dx, dy = (tw - dw) // 2, margin
    elif anchor == "bc":
        dx, dy = (tw - dw) // 2, th - dh - margin
    elif anchor == "br":
        dx, dy = tw - dw - margin, th - dh - margin
    elif anchor == "bl":
        dx, dy = margin, th - dh - margin
    elif anchor == "mr":
        dx, dy = tw - dw - margin, (th - dh) // 2
    else:  # "mc"
        dx, dy = (tw - dw) // 2, (th - dh) // 2
    dx = max(0, min(tw - dw, int(dx)))
    dy = max(0, min(th - dh, int(dy)))

    if abs(s - 1.0) < 0.005 and tw == SCREEN_W and th == SCREEN_H:
        draw_fn(target)
        return (dx, dy, dw, dh, 1.0)

    buf = _get_region_buf(("src", cache_key), SCREEN_W, SCREEN_H)
    if buf is None:
        draw_fn(target)
        return (dx, dy, dw, dh, 1.0)

    prev_xf = _HOT_XFORM
    _HOT_XFORM = (lx, ly, dx, dy, s)
    try:
        draw_fn(buf)
    finally:
        _HOT_XFORM = prev_xf

    crop = pygame.Rect(int(lx), int(ly), int(lw), int(lh))
    try:
        sub = buf.subsurface(crop)
    except Exception:
        sub = buf
    if dw == lw and dh == lh:
        target.blit(sub, (dx, dy))
    else:
        dst = _get_scaled_buf(("dst", cache_key), dw, dh)
        if dst is not None:
            dst.fill((0, 0, 0, 0))
            try:
                pygame.transform.smoothscale(sub, (dw, dh), dst)
                target.blit(dst, (dx, dy))
                return (dx, dy, dw, dh, s)
            except Exception:
                pass
        try:
            scaled = pygame.transform.smoothscale(sub, (dw, dh))
            target.blit(scaled, (dx, dy))
        except Exception:
            target.blit(sub, (dx, dy))
    return (dx, dy, dw, dh, s)


def _hot(game, key, x, y, w, h):
    if _HOT_XFORM is not None:
        sx, sy, dx, dy, sc = _HOT_XFORM
        nx = dx + (float(x) - sx) * sc
        ny = dy + (float(y) - sy) * sc
        nw = max(1.0, float(w) * sc)
        nh = max(1.0, float(h) * sc)
        game.ui_hot[key] = pygame.Rect(int(round(nx)), int(round(ny)), int(round(nw)), int(round(nh)))
    else:
        game.ui_hot[key] = pygame.Rect(int(x), int(y), int(w), int(h))


def _button(surface, x, y, w, h, label, active=False, disabled=False, size=18, sub=None, hover=False):
    if disabled:
        f, b, tc = (16, 18, 28), (58, 66, 86), (144, 154, 176)
    elif active:
        f, b, tc = (54, 44, 22), GOLD, GOLD
    else:
        f, b, tc = (20, 26, 46), (88, 104, 142), TEXT
    if hover and not disabled:
        b = _lerp(b, (255, 255, 255), 0.38)
        f = _lerp(f, (66, 78, 112), 0.26)
    rect = _panel(surface, x, y, w, h, f, b, 10)
    if sub:
        _text(surface, label, x + 18, y + h // 2 - 16, size, tc, True)
        _text(surface, sub, x + 18, y + h // 2 + 4, 12, TEXT_SUB if not disabled else (136, 146, 168))
    else:
        _text(surface, label, x + w // 2, y + h // 2, size, tc, True, "mc")
    return rect


def _fmt_time(sec):
    sec = int(max(0.0, float(sec)))
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    if h > 0:
        return "%d:%02d:%02d" % (h, m, s)
    return "%02d:%02d" % (m, s)


# ----------------------------------------------------------------------------- cached art
_PORTRAITS = {}
_CARD_SPRITES = {}
_MINI_BASE = {}
_VIGNETTE = None


def _portrait_surf(kind, meta=None):
    m = meta if isinstance(meta, dict) else {}
    raw_k = str(kind or "elder")
    if raw_k == "gothic_soldier":
        role = str(m.get("role", "fortress_guard"))
        var = int(m.get("variant", 0))
        cache_key = ("gothic_soldier", role, var)
        s = _PORTRAITS.get(cache_key)
        if s is None:
            try:
                from highland_sprites import gothic_soldier_surf
                st = "spar" if role == "sparring" else "idle"
                base = gothic_soldier_surf(DIR_DOWN, st, 0, var, role)
                bw, bh = base.get_size()
                f = min(106.0 / max(1, bw), 116.0 / max(1, bh))
                s = pygame.transform.scale(base, (max(1, int(bw * f)), max(1, int(bh * f))))
            except Exception:
                s = None
            _PORTRAITS[cache_key] = s
        return s
    if raw_k in ("nolan", "nolan_highland"):
        mounted = bool(m.get("mounted", False))
        phase = int(m.get("phase", 1))
        cache_key = ("nolan", mounted, phase)
        s = _PORTRAITS.get(cache_key)
        if s is None:
            try:
                from highland_sprites import draw_nolan
                base = pygame.Surface((152, 136), pygame.SRCALPHA)
                draw_nolan(base, 76, 122, buff_level=(1 if phase >= 2 else 0), phase=phase,
                           mounted=mounted, state="idle", facing_right=True, anim_t=0.0, scale=0.95)
                bw, bh = base.get_size()
                f = min(108.0 / max(1, bw), 116.0 / max(1, bh))
                s = pygame.transform.scale(base, (max(1, int(bw * f)), max(1, int(bh * f))))
            except Exception:
                s = None
            _PORTRAITS[cache_key] = s
        if s is not None:
            return s
    if raw_k == "spear_knight":
        fac = str(m.get("faction", "blue"))
        hv = int(m.get("horse_variant", 0))
        mounted = bool(m.get("mounted", True))
        cache_key = ("spear_knight", fac, hv, mounted)
        s = _PORTRAITS.get(cache_key)
        if s is None:
            try:
                from highland_sprites import spear_knight_surf
                base = spear_knight_surf(fac, DIR_DOWN, "idle", 0, False, mounted, hv)
                bw, bh = base.get_size()
                f = min(108.0 / max(1, bw), 116.0 / max(1, bh))
                s = pygame.transform.scale(base, (max(1, int(bw * f)), max(1, int(bh * f))))
            except Exception:
                s = None
            _PORTRAITS[cache_key] = s
        return s
    if raw_k in ("notice_board", "gravestone", "stele", "signpost"):
        prop_k = "gravestone" if raw_k == "stele" else raw_k
        cache_key = ("prop", prop_k)
        s = _PORTRAITS.get(cache_key)
        if s is None:
            try:
                from highland_sprites import highland_prop_art
                from sprites import prop_surface
                base = highland_prop_art(prop_k, 0, 0) or prop_surface(prop_k, 0, 0)
                if base is not None:
                    bw, bh = base.get_size()
                    f = min(104.0 / max(1, bw), 108.0 / max(1, bh))
                    s = pygame.transform.scale(base, (max(1, int(bw * f)), max(1, int(bh * f))))
            except Exception:
                s = None
            _PORTRAITS[cache_key] = s
        if s is not None:
            return s

    k = raw_k if raw_k in ACTOR_KINDS else "elder"
    s = _PORTRAITS.get(k)
    if s is None:
        try:
            base = actor_surface(k, DIR_DOWN, 0, False, 1)
            bw, bh = base.get_size()
            f = min(106.0 / max(1, bw), 108.0 / max(1, bh))
            s = pygame.transform.scale(base, (max(1, int(bw * f)), max(1, int(bh * f))))
        except Exception:
            s = None
        _PORTRAITS[k] = s
    return s


def _card_sprite(i):
    s = _CARD_SPRITES.get(i)
    if s is None:
        try:
            base = actor_surface(CLASS_IDS[i % 3], DIR_DOWN, 0, False, 0)
            bw, bh = base.get_size()
            f = 92.0 / max(1, bh)
            s = pygame.transform.scale(base, (max(1, int(bw * f)), 92))
        except Exception:
            s = None
        _CARD_SPRITES[i] = s
    return s


def _mini_fit(world, box_w=MINI_W, box_h=MINI_H):
    mw, mh = world_map_size(world)
    mw = max(1, int(mw))
    mh = max(1, int(mh))
    scale = min(box_w / float(mw), box_h / float(mh))
    dw = max(1, int(round(mw * scale)))
    dh = max(1, int(round(mh * scale)))
    ox = (box_w - dw) // 2
    oy = (box_h - dh) // 2
    return mw, mh, ox, oy, dw, dh


def _mini_blend(c1, c2, t):
    return (
        int(c1[0] + (c2[0] - c1[0]) * t),
        int(c1[1] + (c2[1] - c1[1]) * t),
        int(c1[2] + (c2[2] - c1[2]) * t),
    )


def _render_mini_surface(world, box_w, box_h):
    mw, mh, ox, oy, dw, dh = _mini_fit(world, box_w, box_h)
    small = pygame.Surface((mw, mh))
    small.fill((10, 12, 20))
    mini_colors = getattr(world, "mini_colors", None)
    excl = getattr(world, "exclusion", None) or {}
    bridge_cells = excl.get("bridges") or ()
    is_expanded = int(getattr(world, "map_v", 0) or 0) >= CITADEL_MAP_V
    water_set = (T_DEEP, T_WATER, T_SHALLOW)
    bridge_set = (T_STONE, T_STONE_MOSS, T_STONE_CRACK, T_WOOD)
    green_set = (T_GRASS, T_GRASS_D, T_FOREST, T_DIRT)
    has_grid = hasattr(world, "grid") and isinstance(world.grid, list)
    for ty in range(mh):
        mc_row = mini_colors[ty] if (mini_colors and ty < len(mini_colors)) else None
        g_row = world.grid[ty] if (has_grid and ty < len(world.grid)) else None
        for tx in range(mw):
            tk = g_row[tx] if (g_row is not None and tx < len(g_row)) else world.tile(tx, ty)
            col = mc_row[tx] if (mc_row is not None and tx < len(mc_row)) else MINI_RGB.get(tk, (20, 22, 30))
            if tk in water_set:
                tint = (44, 124, 168) if tk == T_WATER else ((82, 162, 188) if tk == T_SHALLOW else (24, 62, 98))
                col = _mini_blend(col, tint, 0.35)
            elif tk in bridge_set and col != MINI_GATE and col != MINI_POI:
                is_bridge = (tx, ty) in bridge_cells and tk == T_WOOD
                if not is_bridge and 0 < tx < mw - 1 and 0 < ty < mh - 1:
                    n_w = world.tile(tx, ty - 1) in water_set or world.tile(tx, max(0, ty - 2)) in water_set
                    s_w = world.tile(tx, ty + 1) in water_set or world.tile(tx, min(mh - 1, ty + 2)) in water_set
                    w_w = world.tile(tx - 1, ty) in water_set or world.tile(max(0, tx - 2), ty) in water_set
                    e_w = world.tile(tx + 1, ty) in water_set or world.tile(min(mw - 1, tx + 2), ty) in water_set
                    if (n_w and s_w) or (w_w and e_w):
                        is_bridge = True
                if is_bridge:
                    col = (196, 186, 162) if tk != T_WOOD else (178, 134, 88)
            if is_expanded and tk in green_set and col != MINI_GATE and col != MINI_POI:
                # 2 new green expansion zones lightly distinguished
                if 22 <= tx <= 48 and 2 <= ty <= 26:
                    col = _mini_blend(col, (88, 158, 108), 0.32)
                elif 120 <= tx <= 168 and 6 <= ty <= 158:
                    col = _mini_blend(col, (76, 136, 98), 0.28)
            small.set_at((tx, ty), col)
    canvas = pygame.Surface((box_w, box_h))
    canvas.fill((7, 10, 20))
    scaled = pygame.transform.smoothscale(small, (dw, dh))
    canvas.blit(scaled, (ox, oy))
    return _ui_opt_opaque(canvas)


def _mini_base(world):
    mw, mh = world_map_size(world)
    key = (id(world), mw, mh, int(getattr(world, "map_v", 0) or 0))
    s = _MINI_BASE.get(key)
    if s is not None:
        return s
    try:
        s = _render_mini_surface(world, MINI_W, MINI_H)
    except Exception:
        s = None
    if len(_MINI_BASE) > 4:
        _MINI_BASE.clear()
    _MINI_BASE[key] = s
    return s


def _vignette():
    global _VIGNETTE
    if _VIGNETTE is None:
        try:
            s = _ui_opt_alpha(pygame.Surface((SCREEN_W, SCREEN_H), pygame.SRCALPHA))
            depth = 104
            for i in range(depth):
                a = int(126 * (1.0 - i / float(depth)) ** 2.1)
                if a <= 0:
                    continue
                pygame.draw.rect(s, (156, 16, 22, a), pygame.Rect(i, i, SCREEN_W - 2 * i, SCREEN_H - 2 * i), 1)
            _VIGNETTE = s
        except Exception:
            _VIGNETTE = False
    return _VIGNETTE or None


# ----------------------------------------------------------------------------- title screen
def _title_class_card(surface, x, y, i, active, hover):
    data = CLASS_DATA[CLASS_IDS[i]]
    col = data["color"]
    w, h = 270, 296
    if active:
        y -= 8
        h += 8
        _shade(surface, x - 4, y - 4, w + 8, h + 8, col, 54)
    fill = (20, 26, 44) if active else (14, 18, 32)
    border = col if active else ((84, 98, 136) if not hover else (140, 156, 196))
    _panel(surface, x, y, w, h, fill, None, 14)
    _panel(surface, x, y, w, h, None, border, 14, 2 if active else 1)
    if active:
        _panel(surface, x + 14, y, w - 28, 3, col, None, 2)
    art = _card_sprite(i)
    if art is not None:
        aw, ah = art.get_size()
        surface.blit(art, (x + (w - aw) // 2, y + (18 if active else 12)))
    cy = y + 112
    _text(surface, data["name"].upper(), x + w // 2, cy, 25, col if active else TEXT, True, "mc")
    ly = cy + 26
    for line in _wrap(data["blurb"], 13, w - 34)[:3]:
        _text(surface, line, x + w // 2, ly, 13, (196, 200, 214) if active else DIM, False, "tc")
        ly += 17
    # signature skills
    sy = y + 206
    for k in range(2):
        ic = icon(data["skills"][k], 20)
        surface.blit(ic, (x + 22 + k * 122, sy))
        _text(surface, data["skill_names"][k], x + 46 + k * 122, sy + 10, 12, GOLD if active else (176, 180, 196), False, "ml")
    # compact stat strip
    _panel(surface, x + 14, y + 236, w - 28, 1, None, (44, 54, 78), 0, 1)
    stats = "HP %d   MP %d   ST %d" % (data["hp"], data["mp"], data["stamina"])
    _text(surface, stats, x + w // 2, y + 250, 13, (216, 220, 232), False, "mc")
    stats2 = "ATK %d   DEF %d   CRIT %d%%" % (data["atk_base"], data["defense"], int(round(data["crit"] * 100)))
    _text(surface, stats2, x + w // 2, y + 268, 12, (160, 170, 192), False, "mc")


_MENU_HOVER_ANIM = {}

_DIFF_DESC_VI = {
    "story": "Hành trình nhẹ nhàng, tận hưởng cốt truyện và khám phá.",
    "normal": "Trải nghiệm cân bằng đúng như thiết kế ban đầu.",
    "heroic": "Kẻ địch hung hãn hơn, đòi hỏi né tránh và căn thời điểm.",
    "maniac": "Ác mộng tột đỉnh — sát thương cực lớn, không dành cho người yếu tim.",
}


def _is_vi(game):
    try:
        return game.settings.gfx.get("language", "en") == "vi"
    except Exception:
        return False


def _has_any_save(game):
    if bool(getattr(game, "has_save", False)):
        return True
    slots = getattr(game, "save_slots_meta", None) or ()
    return any(m is not None for m in slots)


def _menu_btn_anim(key, focused, dt):
    cur = float(_MENU_HOVER_ANIM.get(key, 0.0))
    target = 1.0 if focused else 0.0
    step = min(1.0, max(0.05, float(dt) * 12.0))
    nxt = cur + (target - cur) * step
    if abs(nxt - target) < 0.01:
        nxt = target
    _MENU_HOVER_ANIM[key] = nxt
    return nxt


def _draw_main_menu_button(surface, x, y, w, h, label, anim=0.0, dimmed=False, size=22):
    """Balanced centered menu button with smooth bright-gold hover/focus transition."""
    t = _clamp(anim)
    if t > 0.02:
        # Subtle warm golden outer glow when hovered or keyboard-focused
        glow_a = int(34 * t) if not dimmed else int(24 * t)
        _shade(surface, x - 6, y - 4, w + 12, h + 8, (255, 214, 118), glow_a)
    base_fill = (16, 20, 34) if dimmed else (20, 25, 42)
    hot_fill = (44, 38, 24) if dimmed else (54, 44, 24)
    base_bd = (66, 76, 102) if dimmed else (94, 108, 142)
    hot_bd = (255, 224, 130)
    base_tc = (148, 158, 180) if dimmed else (228, 232, 242)
    hot_tc = (255, 234, 166)

    fill = _lerp(base_fill, hot_fill, t)
    border = _lerp(base_bd, hot_bd, t)
    tc = _lerp(base_tc, hot_tc, t)
    bw = 2 if t > 0.45 else 1
    rect = _panel(surface, x, y, w, h, fill, border, 12, width=bw)
    if t > 0.15:
        # Crisp golden highlight bar along the top inner edge
        inset = int(20 + (1.0 - t) * 28)
        bar_w = max(8, w - inset * 2)
        bar_col = _lerp(border, (255, 242, 190), t * 0.6)
        _panel(surface, x + inset, y + 1, bar_w, 2, bar_col, None, 1)
        # Subtle side diamond markers
        dy = y + h // 2
        d_off = int(14 - t * 2)
        pygame.draw.polygon(surface, hot_bd, [(x + d_off, dy), (x + d_off + 5, dy - 4),
                                              (x + d_off + 10, dy), (x + d_off + 5, dy + 4)])
        pygame.draw.polygon(surface, hot_bd, [(x + w - d_off, dy), (x + w - d_off - 5, dy - 4),
                                              (x + w - d_off - 10, dy), (x + w - d_off - 5, dy + 4)])
    _text(surface, label, x + w // 2, y + h // 2, size, tc, True, "mc")
    return rect


def bake_menu_backdrop(game):
    """Pre-bake dark veil + ember logo glow into the static Android menu background surface."""
    surface = game.screen
    sw, sh = _screen_size(game)
    cx = sw // 2
    cy = sh // 2
    _veil(surface, (5, 7, 15), 152)
    bw, bh, gap = 316, 52, 14
    buttons_h = 4 * bh + 3 * gap
    total_h = 158 + 36 + buttons_h
    top_y = max(36, cy - total_h // 2 - 12)
    glow = soft_glow(320, (246, 210, 130))
    if glow is not None:
        surface.blit(glow, (cx - 320, top_y - 190))


def _draw_fps_badge(game, surface):
    try:
        if not game.settings.gfx.get("fps_counter", False):
            return
        sw, sh = _screen_size(game)
        fps_v = float(getattr(game, "fps", 0.0) or 0.0)
        ms_v = float(getattr(game, "frame_ms", 0.0) or 0.0)
        u_ms = float(getattr(game, "_prof_upd_ms", 0.0) or 0.0)
        d_ms = float(getattr(game, "_prof_draw_ms", 0.0) or 0.0)
        ui_ms = float(getattr(game, "_prof_ui_ms", 0.0) or 0.0)
        fl_ms = float(getattr(game, "_prof_flip_ms", 0.0) or 0.0)
        import os as _os
        gm = _os.environ.get("MEMORIAS_GPU_MODE", "SW")
        fps_txt = "%d FPS (%.0fms) [%s] U:%.1f D:%.1f UI:%.1f F:%.1f" % (
            int(round(fps_v)), ms_v, gm, u_ms, d_ms, ui_ms, fl_ms
        )
        fcol = GREEN if fps_v >= 50.0 else ((250, 196, 120) if fps_v >= 30.0 else RED)
        fbw = max(220, _tw(fps_txt, 11, True) + 20)
        fbh = max(22, _fs(11) + 10)
        fbx = sw - fbw - 10
        fby = sh - fbh - 10
        pygame.draw.rect(surface, (8, 10, 20), (fbx, fby, fbw, fbh))
        pygame.draw.rect(surface, (78, 92, 128), (fbx, fby, fbw, fbh), 1)
        _text(surface, fps_txt, fbx + fbw // 2, fby + fbh // 2, 11, fcol, True, "mc")
    except Exception:
        pass


def draw_main_menu(game):
    """Clean 4-button Main Menu centered over the live Citadel background."""
    sync_text_scale(game)
    surface = game.screen
    sw, sh = _screen_size(game)
    cx = sw // 2
    cy = sh // 2
    dt = float(getattr(game, "dt", 0.016) or 0.016)
    game.ui_hot = {}
    baked = bool(getattr(game, "_menu_bg_baked", False))

    if not baked:
        # Dark atmospheric veil + vignette for crisp foreground contrast (PC / live background)
        _veil(surface, (5, 7, 15), 146)
        vig = _vignette()
        if vig is not None:
            try:
                vs = vig if vig.get_size() == (sw, sh) else pygame.transform.smoothscale(vig, (sw, sh))
                surface.blit(vs, (0, 0))
            except Exception:
                pass

    is_vi = _is_vi(game)
    has_save = _has_any_save(game)
    settings_open = bool(getattr(game, "settings_open", False))
    hover = "" if settings_open else (getattr(game, "menu_hover", "") or "")
    items = (
        ("main_start", "BẮT ĐẦU" if is_vi else "START", False),
        ("main_load", "TẢI GAME" if is_vi else "LOAD", not has_save),
        ("settings_open", "CÀI ĐẶT" if is_vi else "SETTINGS", False),
        ("main_quit", "THOÁT" if is_vi else "QUIT", False),
    )
    sel_idx = int(getattr(game, "main_menu_index", 0)) % len(items)

    # Vertical stack geometry anchored to exact viewport center
    bw, bh, gap = 316, 52, 14
    buttons_h = len(items) * bh + (len(items) - 1) * gap
    header_h = 158
    total_h = header_h + 36 + buttons_h
    top_y = max(36, cy - total_h // 2 - 12)

    if not baked:
        # Soft ember glow behind the MEMORIAS logo
        glow = soft_glow(320, (246, 210, 130))
        if glow is not None:
            surface.blit(glow, (cx - 320, top_y - 190))

    _text(surface, TITLE, cx, top_y, 78, GOLD, True, "tc")
    _panel(surface, cx - 230, top_y + 88, 460, 2, None, GOLD_D, 1, 1)
    _text(surface, SUBTITLE, cx, top_y + 98, 18, (216, 194, 146), True, "tc")
    tagline = ("Nhập vai hành động thủ công giữa ký ức, phế tích và tro tàn"
               if is_vi else "A hand-crafted action RPG of memory, ruin and embers")
    _text(surface, tagline, cx, top_y + 124, 14, (166, 176, 200), False, "tc")

    # 4 centered menu buttons
    bx = cx - bw // 2
    by0 = top_y + header_h + 32
    for i, (key, label, dimmed) in enumerate(items):
        by = by0 + i * (bh + gap)
        focused = (not settings_open) and (hover == key or (hover == "" and sel_idx == i))
        anim = 0.0 if baked else _menu_btn_anim(key, focused, dt)
        _draw_main_menu_button(surface, bx, by, bw, bh, label, anim=anim, dimmed=dimmed, size=20)
        if not settings_open:
            _hot(game, key, bx, by, bw, bh)

    _draw_fps_badge(game, surface)
    # Subtle save status line right beneath the 4 buttons
    note_y = by0 + buttons_h + 22
    if has_save and getattr(game, "save_meta", None):
        meta = game.save_meta
        try:
            ci = int(meta.get("cls", 0)) % 3
            cname = meta.get("cls_name") or CLASS_NAMES[ci]
            slot_no = int(meta.get("slot", 1))
            d_key = meta.get("diff", "normal")
            d_name = DIFF_NAMES.get(d_key, "Normal")
            dinfo = "Slot %02d  ·  Lv %d %s  ·  %s  ·  %s" % (
                slot_no, int(meta.get("level", 1)), cname, d_name, _fmt_time(meta.get("playtime", 0)))
            prefix = "Bản lưu gần nhất:  " if is_vi else "Latest save:  "
            _text(surface, prefix + dinfo, cx, note_y, 13, (164, 212, 188), False, "tc")
        except Exception:
            pass
    elif not has_save:
        empty_txt = "Chưa có bản lưu nào" if is_vi else "No saved games yet"
        _text(surface, empty_txt, cx, note_y, 13, (148, 158, 180), False, "tc")

    # Controls hint & version anchored to bottom
    hint = ("W/S hoặc ↑/↓  chọn      ENTER / SPACE  xác nhận      ESC  thoát"
            if is_vi else "W/S or ↑/↓  navigate      ENTER / SPACE  select      ESC  quit")
    _text(surface, hint, cx, sh - 44, 13, (168, 176, 196), False, "tc")
    _text(surface, VERSION, cx, sh - 20, 11, DIM, False, "tc")


def draw_hero_select(game):
    """Dedicated Hero class & difficulty selection screen centered for any resolution."""
    sync_text_scale(game)
    surface = game.screen
    sw, sh = _screen_size(game)
    cx_s = sw // 2
    cy_s = sh // 2
    game.ui_hot = {}

    _veil(surface, (5, 7, 15), 156)
    vig = _vignette()
    if vig is not None:
        try:
            vs = vig if vig.get_size() == (sw, sh) else pygame.transform.smoothscale(vig, (sw, sh))
            surface.blit(vs, (0, 0))
        except Exception:
            pass

    is_vi = _is_vi(game)
    settings_open = bool(getattr(game, "settings_open", False))
    hover = "" if settings_open else (getattr(game, "menu_hover", "") or "")

    # Center entire composition vertically in viewport (works cleanly at 720p, 900p, 1080p)
    block_h = 590
    top_y = max(24, cy_s - block_h // 2 - 10)

    glow = soft_glow(280, (246, 210, 130))
    if glow is not None:
        surface.blit(glow, (cx_s - 280, top_y - 170))

    heading = "CHỌN ANH HÙNG" if is_vi else "CHOOSE YOUR HERO"
    sub = ("Chọn class, độ khó rồi nhấn Bắt đầu để bước vào hành trình"
           if is_vi else "Select your class and trial, then begin your journey")
    _text(surface, heading, cx_s, top_y, 44, GOLD, True, "tc")
    _panel(surface, cx_s - 220, top_y + 54, 440, 2, None, GOLD_D, 1, 1)
    _text(surface, sub, cx_s, top_y + 64, 14, (176, 186, 210), False, "tc")

    # 3 hero class cards
    card_y = top_y + 104
    total = 3 * 270 + 2 * 24
    x0 = (sw - total) // 2
    for i in range(3):
        cx = x0 + i * (270 + 24)
        active = (game.class_sel == i)
        _title_class_card(surface, cx, card_y, i, active, hover == ("class%d" % i))
        if not settings_open:
            _hot(game, "class%d" % i, cx, card_y - 8, 270, 304)

    # Class navigation arrows
    lx, rx = x0 - 58, x0 + total + 14
    ay = card_y + 124
    _button(surface, lx, ay, 44, 52, "<", active=(hover == "class_prev"), size=24, hover=(hover == "class_prev"))
    _button(surface, rx, ay, 44, 52, ">", active=(hover == "class_next"), size=24, hover=(hover == "class_next"))
    if not settings_open:
        _hot(game, "class_prev", lx, ay, 44, 52)
        _hot(game, "class_next", rx, ay, 44, 52)

    # Difficulty selector
    diff_lbl_y = card_y + 324
    _text(surface, "CHỌN ĐỘ KHÓ" if is_vi else "CHOOSE YOUR TRIAL", cx_s, diff_lbl_y, 12, (166, 178, 204), True, "bc")
    nd = len(DIFF_ORDER)
    dw, dgap = 148, 10
    total_dw = nd * dw + (nd - 1) * dgap
    dx0 = (sw - total_dw) // 2
    dy = diff_lbl_y + 10
    for i, key in enumerate(DIFF_ORDER):
        dx = dx0 + i * (dw + dgap)
        active = (game.diff_sel == i)
        _button(surface, dx, dy, dw, 40, DIFF_NAMES[key], active=active, size=16, hover=(hover == ("diff%d" % i)))
        if not settings_open:
            _hot(game, "diff%d" % i, dx, dy, dw, 40)
    _button(surface, dx0 - 40, dy + 4, 32, 32, "<", hover=(hover == "diff_prev"), size=16)
    _button(surface, dx0 + total_dw + 8, dy + 4, 32, 32, ">", hover=(hover == "diff_next"), size=16)
    if not settings_open:
        _hot(game, "diff_prev", dx0 - 40, dy + 4, 32, 32)
        _hot(game, "diff_next", dx0 + total_dw + 8, dy + 4, 32, 32)

    dkey = DIFF_ORDER[game.diff_sel % nd]
    dcol = (248, 120, 120) if dkey == "maniac" else (210, 200, 174)
    desc_txt = _DIFF_DESC_VI.get(dkey, DIFF_DESC[dkey]) if is_vi else DIFF_DESC[dkey]
    _text(surface, desc_txt, cx_s, dy + 52, 14, dcol, False, "tc")

    # Action buttons: PLAY / BẮT ĐẦU and BACK / QUAY LẠI
    btn_y = dy + 88
    play_w, back_w, bh, bgap = 260, 190, 52, 18
    bx0 = cx_s - (play_w + bgap + back_w) // 2
    play_lbl = "BẮT ĐẦU" if is_vi else "PLAY"
    back_lbl = "QUAY LẠI" if is_vi else "BACK"
    _button(surface, bx0, btn_y, play_w, bh, play_lbl, active=True, size=20, hover=(hover == "hero_play"))
    _button(surface, bx0 + play_w + bgap, btn_y, back_w, bh, back_lbl, active=False, size=18, hover=(hover == "hero_back"))
    if not settings_open:
        _hot(game, "hero_play", bx0, btn_y, play_w, bh)
        _hot(game, "hero_back", bx0 + play_w + bgap, btn_y, back_w, bh)

    hint = ("A/D  chọn Hero      W/S  chọn độ khó      ENTER  vào game      ESC  quay lại"
            if is_vi else "A/D  choose class      W/S  choose trial      ENTER  play      ESC  back")
    _text(surface, hint, cx_s, sh - 44, 13, (168, 176, 196), False, "tc")
    _text(surface, VERSION, cx_s, sh - 20, 11, DIM, False, "tc")


def draw_load_menu(game):
    """Dedicated 10-slot Load File menu opened from the Main Menu."""
    sync_text_scale(game)
    surface = game.screen
    game.ui_hot = {}
    _veil(surface, (5, 7, 15), 146)
    hover = "" if getattr(game, "settings_open", False) else (getattr(game, "menu_hover", "") or "")
    _draw_save_slots_panel(game, surface, hover, empty_note=(not _has_any_save(game)))


def draw_title(game):
    """Legacy alias forwarding to the clean 4-button Main Menu."""
    draw_main_menu(game)


# ----------------------------------------------------------------------------- play HUD helpers
_FACES = {}


def _hud_face(cls_i):
    s = _FACES.get(cls_i)
    if s is None:
        try:
            base = actor_surface(CLASS_IDS[cls_i % 3], DIR_DOWN, 0, False, 0)
            bw, bh = base.get_size()
            f = 58.0 / max(1, bh)
            s = _ui_opt_alpha(pygame.transform.scale(base, (max(1, int(bw * f)), 58)))
        except Exception:
            s = None
        _FACES[cls_i] = s
    return s


_SWEEP = {"surf": None}


def _sweep_overlay(surface, x, y, size, frac, color=(6, 8, 18), alpha=176):
    """Darken a clockwise pie slice covering the remaining cooldown fraction."""
    f = _clamp(frac)
    if f <= 0.004:
        return
    s = _SWEEP["surf"]
    if s is None:
        try:
            s = _ui_opt_alpha(pygame.Surface((64, 64), pygame.SRCALPHA))
        except Exception:
            return
        _SWEEP["surf"] = s
    try:
        s.fill((0, 0, 0, 0))
    except Exception:
        return
    # same centre and radius as the slot's rounded body so nothing spills outside
    c = 32.0
    r = size * 0.5 - 0.5
    n = 24
    span = max(0.02, f) * math.tau
    pts = [(c, c)]
    for k in range(n + 1):
        a = -math.pi * 0.5 + span * (k / float(n))
        pts.append((c + math.cos(a) * r, c + math.sin(a) * r))
    try:
        pygame.draw.polygon(s, tuple(color[:3]) + (int(alpha),), pts)
    except Exception:
        return
    surface.blit(s, (int(x + size * 0.5 - 32), int(y + size * 0.5 - 32)))


def _hud_vitals(game, surface, p):
    x, y, w, h = 14, 12, 372, 122
    _shade(surface, x, y, w, h, (7, 10, 20), 228)
    _panel(surface, x, y, w, h, None, (92, 110, 150), 12, 1)
    cls_i = int(getattr(p, "cls", 0)) % 3
    ccol = CLASS_DATA[CLASS_IDS[cls_i]]["color"]
    _panel(surface, 22, 22, 66, 66, (17, 21, 36), ccol, 13, 2)
    face = _hud_face(cls_i)
    if face is not None:
        fw, fh = face.get_size()
        surface.blit(face, (22 + (66 - fw) // 2, 22 + 66 - fh - 2))
    _text(surface, "Ari", 100, 21, 20, TEXT, True, "tl")
    _text(surface, p.cls_name, 100 + _tw("Ari ", 20, True) + 2, 26, 13, ccol, False, "tl")
    _text(surface, "Lv %d" % p.level, 376, 23, 15, GOLD, True, "tr")

    hpf = _clamp(p.hp / max(1.0, float(p.max_hp)))
    hp_col = RED if hpf > 0.3 else (255, 118, 96)
    bar(surface, 100, 48, 274, 17, hpf, hp_col, border=(22, 14, 20))
    _text(surface, "%d / %d" % (int(max(0, p.hp)), int(p.max_hp)), 100 + 137, 48 + 8, 11,
          (252, 250, 246), True, "mc")
    bar(surface, 100, 69, 274, 11, _clamp(p.mp / max(1.0, float(p.max_mp))), BLUE, border=(12, 16, 30))
    _text(surface, "MP %d / %d" % (int(max(0, p.mp)), int(p.max_mp)), 100 + 137, 69 + 5, 10,
          (240, 246, 255), True, "mc")
    st_col = (255, 224, 128) if getattr(p, "sprinting", False) else ((198, 120, 88) if getattr(p, "sprint_exhausted", False) else (236, 196, 96))
    bar(surface, 100, 84, 274, 11, _clamp(p.stamina / max(1.0, float(p.max_stamina))), st_col,
        border=(30, 24, 12))
    _text(surface, "ST %d / %d" % (int(max(0, p.stamina)), int(p.max_stamina)), 100 + 137, 84 + 5, 10,
          (252, 248, 236), True, "mc", shadow=True)
    _text(surface, "XP %d / %d" % (int(p.xp), int(p.xp_next)), 22, 97, 11, TEXT_SUB, False, "tl")
    _text(surface, "next level", 374, 97, 11, DIM, False, "tr")
    xf = _clamp(p.xp / max(1.0, float(p.xp_next)))
    bar(surface, 22, 112, 352, 7, xf, (132, 186, 250), border=(18, 24, 40))


def _hud_boss(game, surface):
    boss = getattr(game, "boss", None)
    if boss is None or not getattr(boss, "alive", True):
        return
    subtitle = getattr(boss, "boss_subtitle", "")
    bkind = getattr(boss, "kind", "")
    phase2 = getattr(boss, "phase", 1) >= 2
    show_horse_bar = (bkind == "nolan_highland" and getattr(boss, "mounted", False)
                      and getattr(boss, "horse_alive", False) and getattr(boss, "horse_max_hp", 0.0) > 0.0)
    x, y, w, h = 396, 14, 488, (72 if subtitle else 58) + (18 if show_horse_bar else 0)
    _shade(surface, x, y, w, h, (8, 6, 16), 234)
    if bkind == "champion_gundyr":
        bcol = (245, 92, 38) if phase2 else (196, 98, 64)
        border_col = (232, 116, 62) if phase2 else (136, 118, 108)
        tcol = (255, 212, 178) if phase2 else (240, 232, 224)
        p2_col = (255, 164, 96)
    elif bkind == "nolan_highland":
        enr = bool(getattr(boss, "enraged_p1", False))
        bcol = (238, 128, 48) if phase2 else ((218, 162, 74) if enr else (112, 142, 172))
        border_col = (242, 158, 78) if phase2 else ((220, 176, 98) if enr else (138, 152, 168))
        tcol = (255, 224, 182) if phase2 else (228, 232, 238)
        p2_col = (255, 178, 92)
    elif bkind == "artorias":
        bcol = (178, 76, 245) if phase2 else (78, 114, 186)
        border_col = (178, 104, 242) if phase2 else (94, 122, 178)
        tcol = (232, 204, 255) if phase2 else (210, 226, 255)
        p2_col = (224, 152, 255)
    else:
        bcol = (226, 112, 226) if phase2 else (218, 70, 74)
        border_col = (182, 112, 196) if phase2 else (122, 92, 112)
        tcol = (244, 214, 255) if phase2 else (255, 230, 214)
        p2_col = (255, 200, 252)
    _panel(surface, x, y, w, h, None, border_col, 12, 1)
    title = getattr(boss, "boss_title", "") or getattr(boss, "name", "Boss")
    _text(surface, title, x + w // 2, y + 7, 15, tcol, True, "tc")
    if subtitle:
        _text(surface, subtitle, x + w // 2, y + 25, 11, (196, 190, 208) if not phase2 else p2_col, False, "tc")
    if phase2:
        _text(surface, "PHASE II", x + w - 16, y + 10, 11, p2_col, True, "tr")
    by = y + (44 if subtitle else 31)
    bf = _clamp(boss.hp / max(1.0, float(boss.max_hp)))
    bar(surface, x + 16, by, w - 32, 14, bf, bcol, border=(26, 16, 24))
    _text(surface, "%d / %d" % (int(max(0, boss.hp)), int(boss.max_hp)), x + w // 2, by + 7, 11,
          (255, 246, 240), True, "mc")
    if show_horse_bar:
        hy = by + 18
        hhp = float(getattr(boss, "horse_hp", 0.0))
        hmhp = max(1.0, float(getattr(boss, "horse_max_hp", 1.0)))
        bar(surface, x + 48, hy, w - 96, 9, _clamp(hhp / hmhp), (218, 178, 78), border=(34, 26, 14))
        _text(surface, "Warhorse %d / %d" % (int(max(0, hhp)), int(hmhp)), x + w // 2, hy + 4, 9,
              (255, 246, 218), True, "mc")


def _hud_relics(game, surface, p):
    x, y, w, h = 1070, 196, 196, 98
    _shade(surface, x, y, w, h, (7, 10, 20), 228)
    _panel(surface, x, y, w, h, None, (92, 110, 150), 12, 1)
    have = len(getattr(game, "relics", ()))
    _text(surface, "ANCIENT RELICS  %d / 3" % have, x + w // 2, y + 8, 11, (196, 190, 170), True, "tc")
    owned = getattr(game, "relics", ())
    for i, key in enumerate(("ash", "thorn", "tide")):
        sx = x + 16 + i * 58
        sy = y + 26
        if key in owned:
            _panel(surface, sx, sy, 42, 36, (42, 32, 20), GOLD_D, 8, 1)
            surface.blit(icon("relic_" + key, 28), (sx + 7, sy + 4))
        else:
            _panel(surface, sx, sy, 42, 36, (16, 20, 34), (52, 62, 88), 8, 1)
            surface.blit(icon("lock", 16), (sx + 13, sy + 10))
    gy = y + 70
    surface.blit(icon("gold", 18), (x + 14, gy))
    _text(surface, "%d" % int(p.gold), x + 36, gy + 8, 14, GOLD, True, "ml")
    _text(surface, "W+%d  A+%d" % (p.weapon_lvl, p.armor_lvl), x + w - 14, gy + 8, 12,
          (170, 180, 202), False, "mr")


# ----------------------------------------------------------------------------- minimap
_MINI_LIVE = {}


_MINI_FOG_SURF = None
_MINI_FOG_KEY = None
_MINI_FOG_ALPHA = 240


def _mini_fog_surface():
    global _MINI_FOG_SURF
    if _MINI_FOG_SURF is None:
        try:
            _MINI_FOG_SURF = pygame.Surface((MINI_W, MINI_H), pygame.SRCALPHA).convert_alpha()
        except Exception:
            try:
                _MINI_FOG_SURF = pygame.Surface((MINI_W, MINI_H), pygame.SRCALPHA)
            except Exception:
                _MINI_FOG_SURF = None
    return _MINI_FOG_SURF


def _update_mini_fog(game):
    """Dirty-update single cached MINI_W x MINI_H fog overlay only when tile/map/nofog changes."""
    global _MINI_FOG_KEY
    fog_surf = _mini_fog_surface()
    if fog_surf is None:
        return None
    world = getattr(game, "world", None)
    wmw, wmh, ox, oy, dw, dh = _mini_fit(world, MINI_W, MINI_H)
    map_id = getattr(game, "map_id", "citadel")
    fog_ver = int(getattr(game, "_fog_version", 0))
    nofog = bool(getattr(game, "dev_nofog", False))
    key = (map_id, fog_ver, nofog, wmw, wmh, ox, oy, dw, dh)
    if key == _MINI_FOG_KEY and not getattr(game, "_fog_dirty", False):
        return fog_surf
    _MINI_FOG_KEY = key
    if hasattr(game, "_fog_dirty"):
        game._fog_dirty = False
    if nofog:
        fog_surf.fill((0, 0, 0, 0))
        return fog_surf
    fog_surf.fill((5, 7, 14, _MINI_FOG_ALPHA))
    fg = getattr(game, "_fog_grid", None)
    if not fg:
        return fog_surf
    mh = len(fg)
    mw = len(fg[0]) if mh > 0 else 0
    if mw <= 0 or mh <= 0:
        return fog_surf
    clear = (0, 0, 0, 0)
    # Run-length clear contiguous explored horizontal spans mapped inside aspect-fitted (ox, oy, dw, dh)
    for ty in range(mh):
        row = fg[ty]
        py0 = oy + int(ty * dh / mh)
        py1 = oy + int((ty + 1) * dh / mh)
        rh = py1 - py0
        if rh <= 0:
            continue
        tx = 0
        row_w = len(row)
        while tx < row_w:
            if row[tx]:
                start = tx
                while tx < row_w and row[tx]:
                    tx += 1
                px0 = ox + int(start * dw / mw)
                px1 = ox + int(tx * dw / mw)
                rw = px1 - px0
                if rw > 0:
                    fog_surf.fill(clear, (px0, py0, rw, rh))
            else:
                tx += 1
    return fog_surf


def _mini_bufs(world):
    mw, mh = world_map_size(world)
    key = (id(world), mw, mh, int(getattr(world, "map_v", 0) or 0))
    entry = _MINI_LIVE.get(key)
    if entry is None:
        base = _mini_base(world)
        live = None
        if base is not None:
            try:
                live = pygame.Surface((MINI_W, MINI_H)).convert()
            except Exception:
                try:
                    live = pygame.Surface((MINI_W, MINI_H))
                except Exception:
                    live = None
        if len(_MINI_LIVE) > 4:
            _MINI_LIVE.clear()
        entry = {"base": base, "live": live}
        _MINI_LIVE[key] = entry
    return entry


def _draw_minimap(game, surface):
    x, y, w, h = 1070, 12, 196, 176
    _shade(surface, x, y, w, h, (7, 10, 20), 228)
    _panel(surface, x, y, w, h, None, (92, 110, 150), 12, 1)
    bufs = _mini_bufs(game.world)
    base, live = bufs.get("base"), bufs.get("live")
    mx, my = x + 8, y + 8
    _now_m = float(getattr(game, "time", 0.0) or 0.0)
    _is_and = "ANDROID_ARGUMENT" in __import__("os").environ or "ANDROID_PRIVATE" in __import__("os").environ
    if base is not None and live is not None and _is_and:
        _last_m = float(getattr(game, "_minimap_last_t", -99.0))
        if _now_m - _last_m < 0.5 and getattr(game, "_minimap_ready", False):
            surface.blit(live, (mx, my))
            return
        game._minimap_last_t = _now_m
        game._minimap_ready = True
    if base is not None and live is not None:
        live.blit(base, (0, 0))
        _mw, _mh, ox, oy, dw, dh = _mini_fit(game.world, MINI_W, MINI_H)
        sx = dw / float(_mw * TILE)
        sy = dh / float(_mh * TILE)
        def _to_mini(wx, wy):
            return ox + int((wx / float(_mw * TILE)) * dw), oy + int((wy / float(_mh * TILE)) * dh)
        p = game.player
        has_fog_fn = hasattr(game, "fog_is_explored")
        def _is_exp(wx, wy):
            return game.fog_is_explored(wx, wy) if has_fog_fn else True

        # camera viewport footprint (clipped naturally by fog overlay below)
        cam = game.camera
        try:
            _vw = int(getattr(game, "view_w", SCREEN_W))
            _vh = int(getattr(game, "view_h", SCREEN_H))
            vx, vy = _to_mini(cam.x, cam.y)
            vr = (vx, vy, max(2, int(_vw * sx)), max(2, int(_vh * sy)))
            pygame.draw.rect(live, (184, 196, 220), vr, 1)
        except Exception:
            pass
        # points of interest (only in explored tiles)
        disc = getattr(game, "discovered", ())
        for poi in getattr(game.world, "pois", ()):
            if not _is_exp(poi.x, poi.y):
                continue
            px, py = _to_mini(poi.x, poi.y)
            if poi.id in disc:
                pygame.draw.circle(live, (250, 220, 130), (px, py), 3)
                pygame.draw.circle(live, (40, 30, 16), (px, py), 3, 1)
            else:
                pygame.draw.circle(live, (112, 120, 144), (px, py), 1)
        # campfires (only in explored tiles)
        for cf in getattr(game, "campfires", ()):
            if not _is_exp(cf.x, cf.y):
                continue
            pygame.draw.circle(live, (255, 160, 80), _to_mini(cf.x, cf.y), 2)
        # shrines (only in explored tiles)
        for sh in getattr(game, "shrines", ()):
            if not _is_exp(sh.x, sh.y):
                continue
            shx, shy = _to_mini(sh.x, sh.y)
            sh_col = (140, 240, 190) if not getattr(sh, "used", False) else (92, 132, 118)
            pygame.draw.polygon(live, sh_col, [(shx, shy - 3), (shx + 2, shy), (shx, shy + 3), (shx - 2, shy)])
            pygame.draw.polygon(live, (18, 40, 30), [(shx, shy - 3), (shx + 2, shy), (shx, shy + 3), (shx - 2, shy)], 1)
        # waystones (only in explored tiles)
        for ws in getattr(game, "waystones", ()):
            if not _is_exp(ws.x, ws.y):
                continue
            wx, wy = _to_mini(ws.x, ws.y)
            if ws.unlocked:
                pygame.draw.polygon(live, (130, 220, 255), [(wx, wy - 4), (wx + 3, wy), (wx, wy + 4), (wx - 3, wy)])
                pygame.draw.polygon(live, (18, 40, 60), [(wx, wy - 4), (wx + 3, wy), (wx, wy + 4), (wx - 3, wy)], 1)
            else:
                pygame.draw.polygon(live, (98, 124, 146), [(wx, wy - 3), (wx + 2, wy), (wx, wy + 3), (wx - 2, wy)])
        # unopened treasure chests (only in explored tiles)
        for ch in getattr(game, "chests", ()):
            if getattr(ch, "opened", False) or not _is_exp(ch.x, ch.y):
                continue
            cx_m, cy_m = _to_mini(ch.x, ch.y)
            pygame.draw.rect(live, (238, 196, 92), (cx_m - 1, cy_m - 1, 3, 3))
        # active relic pedestals pulse (only in explored tiles)
        pulse = 0.5 + 0.5 * math.sin(getattr(game, "time", 0.0) * 5.0)
        for rp in getattr(game, "relic_pedestals", ()):
            if getattr(rp, "active", False) and _is_exp(rp.x, rp.y):
                col = _lerp((190, 120, 40), (255, 236, 150), pulse)
                pygame.draw.circle(live, col, _to_mini(rp.x, rp.y), 3)
        # active dropped items (only in explored tiles)
        drops_pool = getattr(game, "drops", None)
        if drops_pool is not None and hasattr(drops_pool, "items"):
            for dr in drops_pool.items:
                if getattr(dr, "active", False) and _is_exp(dr.x, dr.y):
                    pygame.draw.circle(live, (160, 235, 255), _to_mini(dr.x, dr.y), 1)
        # NPCs (only in explored tiles)
        for npc in getattr(game, "npcs", ()):
            if _is_exp(npc.x, npc.y):
                pygame.draw.circle(live, (176, 224, 240), _to_mini(npc.x, npc.y), 2)
        # nearby hostile creatures, companions & boss (only in explored tiles)
        if p is not None:
            for e in getattr(game, "enemies", ()):
                if not e.alive or e.is_boss:
                    continue
                if abs(e.x - p.x) > 980.0 or abs(e.y - p.y) > 760.0:
                    continue
                if not _is_exp(e.x, e.y):
                    continue
                ec = (255, 110, 96) if getattr(e, "aggro", False) else (184, 76, 76)
                pygame.draw.circle(live, ec, _to_mini(e.x, e.y), 2 if getattr(e, "elite", False) else 1)
            for c in getattr(game, "companions", ()):
                if getattr(c, "joined", False) and _is_exp(c.x, c.y):
                    pygame.draw.circle(live, (150, 230, 170), _to_mini(c.x, c.y), 2)
            # boss beacon (only if explored)
            boss = getattr(game, "boss", None)
            if boss is not None and getattr(boss, "alive", False) and getattr(boss, "aggro", False) and _is_exp(boss.x, boss.y):
                bx, by = _to_mini(boss.x, boss.y)
                pygame.draw.circle(live, (240, 70, 78), (bx, by), 3 + int(pulse * 2))
                pygame.draw.circle(live, (255, 220, 210), (bx, by), 2)

        # Single blit of cached MINI_W x MINI_H fog surface over minimap
        fog_surf = _update_mini_fog(game)
        if fog_surf is not None:
            live.blit(fog_surf, (0, 0))

        # player marker + subtle facing direction arrow drawn above fog
        if p is not None:
            px, py = _to_mini(p.x, p.y)
            ang = float(getattr(p, "aim_angle", 0.0))
            tip_x = px + math.cos(ang) * 7.0
            tip_y = py + math.sin(ang) * 7.0
            left_x = px + math.cos(ang + 2.45) * 4.5
            left_y = py + math.sin(ang + 2.45) * 4.5
            right_x = px + math.cos(ang - 2.45) * 4.5
            right_y = py + math.sin(ang - 2.45) * 4.5
            arrow = [(int(round(tip_x)), int(round(tip_y))),
                     (int(round(left_x)), int(round(left_y))),
                     (int(round(right_x)), int(round(right_y)))]
            pygame.draw.circle(live, (120, 220, 255), (px, py), 4 + int(pulse * 2), 1)
            pygame.draw.polygon(live, (18, 28, 44), arrow)
            pygame.draw.polygon(live, (255, 250, 232), arrow, 0)
            pygame.draw.circle(live, (120, 228, 255), (px, py), 2)

        surface.blit(live, (mx, my))
    else:
        _text(surface, "The map is silent...", mx + MINI_W // 2, my + MINI_H // 2, 13, DIM, False, "mc")
    _panel(surface, mx, my, MINI_W, MINI_H, None, (92, 108, 146), 3, 1)
    zname = getattr(game, "zone_name", "") or ZONE_NAMES.get(getattr(game, "zone", 0), "The Wilds")
    map_subtitles = {
        "citadel": "Ruined Citadel of Memorias",
        "mirewood": "Mirewood — Forgotten Marsh",
        "maniac": "Maniac Trial — Ashen Wastes",
    }
    sub_lbl = map_subtitles.get(getattr(game, "map_id", "citadel"), "Ruined Citadel of Memorias")
    _text(surface, zname, x + w // 2, y + 152, 13, (224, 202, 148), True, "tc")
    _text(surface, sub_lbl, x + w // 2, y + 163, 10, DIM, False, "tc")


# ----------------------------------------------------------------------------- skills / quick slots
def _skill_badge(surface, x, y, label, w=None, color=(10, 13, 24)):
    w = int(w if w is not None else 15 + max(0, len(str(label)) - 1) * 6)
    _panel(surface, x, y, w, 14, color, (86, 100, 136), 4, 1)
    _text(surface, str(label), x + w // 2, y + 7, 9, (230, 234, 244), True, "mc")


def _hud_skills(game, surface, p):
    x, y, w, h = 412, 642, 456, 66
    _shade(surface, x, y, w, h, (7, 10, 20), 230)
    _panel(surface, x, y, w, h, None, (92, 110, 150), 13, 1)
    # four quick consumable slots
    for i in range(4):
        sx = 422 + i * 50
        sy = 651
        key = p.quick[i] if i < len(p.quick) else None
        info = ITEMS.get(key) if key else None
        count = int(p.inventory.get(key, 0)) if info is not None else 0
        usable = info is not None and count > 0
        _panel(surface, sx, sy, 48, 48, (18, 23, 40) if usable else (12, 15, 27),
               (100, 116, 158) if usable else (46, 54, 78), 9, 1)
        if info is not None:
            surface.blit(icon(info["icon"], 30), (sx + 9, sy + 8))
            if not usable:
                _shade(surface, sx + 2, sy + 2, 44, 44, (8, 10, 20), 150)
            _text(surface, "x%d" % count, sx + 45, sy + 45, 11, (240, 240, 236) if usable else (110, 114, 128),
                  True, "br")
        _skill_badge(surface, sx + 2, sy + 2, str(i + 1))
    _panel(surface, 628, 650, 1, 50, (58, 70, 100), None, 0)
    # two signature skills with radial cooldown sweeps
    for i in range(2):
        sx = 638 + i * 58
        sy = 649
        cd = float(p.skill_cd[i])
        mx = max(0.01, float(p.skill_cd_max[i]))
        frac = _clamp(cd / mx)
        cost = int(p.skill_cost[i])
        afford = p.mp >= cost
        active = float(p.skill_timers[i]) > 0.0
        border = GOLD if active else ((128, 172, 240) if afford else (64, 72, 96))
        _panel(surface, sx, sy, 52, 52, (16, 20, 38), border, 10, 2 if active else 1)
        surface.blit(icon(p.skill_icons[i], 36), (sx + 8, sy + 6))
        if getattr(game, "diff", None) == "maniac":
            _shade(surface, sx + 2, sy + 2, 48, 48, (24, 6, 8), 200)
            _text(surface, "LOCK", sx + 26, sy + 26, 11, (248, 113, 113), True, "cc")
        elif not afford:
            _shade(surface, sx + 2, sy + 2, 48, 48, (8, 10, 22), 148)
        if frac > 0.004:
            _sweep_overlay(surface, sx, sy, 52, frac)
            txt = ("%.1f" % cd) if cd < 10.0 else ("%d" % int(math.ceil(cd)))
            _text(surface, txt, sx + 26, sy + 27, 13, (255, 252, 240), True, "mc")
        _skill_badge(surface, sx + 2, sy + 2, "Q" if i == 0 else "E")
        _text(surface, str(cost), sx + 49, sy + 49, 10, CYAN_L if afford else (255, 132, 118), True, "br")
    # dash slot
    dx, dy, ds = 758, 653, 42
    dtot = 0.55 * max(0.05, float(getattr(p, "dash_cd_mult", 1.0)))
    dfrac = _clamp(p.dash_timer / dtot)
    dcan = p.stamina >= 20.0
    _panel(surface, dx, dy, ds, ds, (16, 20, 36), (110, 150, 210) if dcan else (60, 68, 90), 9, 1)
    surface.blit(icon("dash", 28), (dx + 7, dy + 6))
    if not dcan:
        _shade(surface, dx + 2, dy + 2, ds - 4, ds - 4, (8, 10, 22), 140)
    if dfrac > 0.004:
        _sweep_overlay(surface, dx, dy, ds, dfrac)
        if p.dash_timer > 0.25:
            _text(surface, "%.1f" % p.dash_timer, dx + ds // 2, dy + ds // 2, 11, (240, 244, 255), True, "mc")
    _text(surface, "SPACE", dx + ds // 2, 700, 9, TEXT_SUB, True, "bc")
    # mouse hints
    _text(surface, "LMB  Strike", 808, 655, 10, TEXT_SUB, False, "ml")
    _text(surface, "hold = heavy", 808, 669, 10, DIM, False, "ml")
    _text(surface, "RMB  Parry", 808, 683, 10, TEXT_SUB, False, "ml")


# ----------------------------------------------------------------------------- play HUD
def draw_play_hud(game):
    sync_text_scale(game)
    surface = game.screen
    p = game.player
    if p is None:
        return
    game.ui_hot = {}
    # low-health crimson vignette
    if p.alive and (p.hp / max(1.0, float(p.max_hp)) <= 0.3 or p.hurt_t > 0.24):
        v = _vignette()
        if v is not None:
            surface.blit(v, (0, 0))
    sw, sh = _screen_size(game)
    cx_s = sw // 2
    _draw_scaled_region(game, surface, "hud_vitals", 14, 12, 372, 122, "tl",
                        lambda buf: _hud_vitals(game, buf, p), margin=14)
    _, sk_y, _, _, sk_s = _draw_scaled_region(game, surface, "hud_skills", 412, 642, 456, 66, "bc",
                                              lambda buf: _hud_skills(game, buf, p), margin=14)
    if getattr(game, "boss", None) is not None and getattr(game.boss, "alive", True):
        _draw_scaled_region(game, surface, "hud_boss", 396, 14, 488, 58, "tc",
                            lambda buf: _hud_boss(game, buf), margin=14)
    _draw_scaled_region(game, surface, "hud_minimap", 1070, 12, 196, 282, "tr",
                        lambda buf: (_draw_minimap(game, buf), _hud_relics(game, buf, p)), margin=14)

    # combo counter
    if p.combo >= 2:
        af = _clamp(1.0 - max(0.0, p.last_hit - 1.8) / 0.6)
        if af > 0.02:
            ccol = GOLD if p.combo >= 8 else (232, 236, 244)
            _text(surface, "%d HIT COMBO" % p.combo, cx_s, sk_y - 18 - int((1.0 - af) * 8), 15, ccol, True, "bc",
                  alpha=int(255 * af))

    # context interaction prompt
    prompt = getattr(game, "prompt_text", None)
    if prompt and game.state == "play":
        pw = _tw(prompt, 15, True) + 68
        px = cx_s - pw // 2
        py = max(80, sk_y - 76)
        _shade(surface, px, py, pw, 38, (8, 10, 20), 212)
        _panel(surface, px, py, pw, 38, None, (196, 168, 104), 11, 1)
        _panel(surface, px + 8, py + 7, 24, 24, (38, 31, 18), GOLD, 6, 1)
        _text(surface, "F", px + 20, py + 19, 14, GOLD, True, "mc")
        _text(surface, prompt, px + 42, py + 19, 15, (246, 240, 224), True, "ml")
        _hot(game, "interact", px, py, pw, 38)

    # zone banner
    bt = float(getattr(game, "zone_banner_t", 0.0) or 0.0)
    if bt > 0.0 and game.state == "play":
        af = _clamp((2.9 - bt) / 0.3) * _clamp(bt / 0.65)
        if af > 0.02:
            zname = getattr(game, "zone_name", "") or ZONE_NAMES.get(getattr(game, "zone", 0), "The Wilds")
            tw = _tw(zname, 30, True)
            _shade(surface, cx_s - tw // 2 - 70, 80, tw + 140, 58, (8, 10, 20), int(152 * af))
            ly = 111
            lw = 74
            _shade(surface, cx_s - tw // 2 - lw - 16, ly, lw, 2, GOLD_D, int(200 * af))
            _shade(surface, cx_s + tw // 2 + 16, ly, lw, 2, GOLD_D, int(200 * af))
            _text(surface, zname, cx_s, 94, 30, (250, 226, 168), True, "tc", alpha=int(255 * af))
            _text(surface, "·  entering  ·", cx_s, 128, 11, (190, 172, 132), False, "tc", alpha=int(235 * af))

    # live FPS + ms profiler badge (Settings > Graphics > FPS Counter)
    _draw_fps_badge(game, surface)


# ----------------------------------------------------------------------------- dialogue
_DIALOGUE_HINTS = ("ENTER / SPACE  continue   ·   click the card", "ESC  skip")


def _draw_dialogue_panel(game, surface, d, hover):
    lines = d.get("lines") or []
    idx = int(d.get("i", 0))
    if idx < 0:
        idx = 0
    if idx >= len(lines):
        idx = max(0, len(lines) - 1)
    cur = str(lines[idx]) if lines else ""
    x, w = 128, 1024
    maxw = w - 172 - 34
    wrapped = _wrap(cur, 20, maxw)
    lh = _lh(31)
    need_h = max(206, 36 + max(1, len(wrapped)) * lh + 66)
    h = min(296, need_h)
    y = 692 - h

    _shade(surface, x, y, w, h, (7, 10, 20), 248)
    _panel(surface, x, y, w, h, None, (188, 174, 136), 14, 2)
    _panel(surface, x + 12, y + 10, w - 24, 1, None, (76, 88, 120), 0, 1)

    # portrait
    px, py, pw, ph = x + 22, y + (h - 154) // 2, 126, 154
    portrait = d.get("portrait") or d.get("speaker") or "elder"
    art = _portrait_surf(portrait, d.get("portrait_meta"))
    pcol = (206, 190, 146)
    _panel(surface, px, py, pw, ph, (17, 22, 40), (92, 104, 138), 12, 1)
    _panel(surface, px, py, pw, 3, pcol, None, 2)
    if art is not None:
        aw, ah = art.get_size()
        surface.blit(art, (px + (pw - aw) // 2, py + ph - ah - 8))
        # soft vignette strip at portrait base
        _shade(surface, px + 2, py + ph - 26, pw - 4, 24, (12, 16, 28), 140)

    # name plate
    speaker = str(d.get("speaker", ""))
    nh = max(36, _fs(19) + 18)
    nw = max(190, _tw(speaker, 19, True) + 56)
    ny = y - nh // 2 + 1
    _shade(surface, x + 28, ny, nw, nh, (10, 14, 26), 250)
    _panel(surface, x + 28, ny, nw, nh, None, GOLD, 11, 2)
    _text(surface, speaker, x + 28 + nw // 2, ny + nh // 2, 19, GOLD, True, "mc", shadow=True)

    # page text
    tx, ty = x + 172, y + 34
    max_lines = max(1, (h - 94) // max(1, lh))
    ly = ty
    for line in wrapped[:max_lines]:
        _text(surface, line, tx, ly, 20, (248, 244, 232), False, "tl", shadow=True)
        ly += lh

    # page dots
    ndots = min(len(lines), 12)
    dx = tx
    for i in range(ndots):
        col = GOLD if i == idx else (96, 112, 148)
        pygame.draw.circle(surface, col, (dx + i * 15, y + h - 32), 4 if i == idx else 3)
    _text(surface, "%d / %d" % (min(len(lines), idx + 1), max(1, len(lines))), tx + max(ndots, 1) * 15 + 10,
          y + h - 32, 11, TEXT_SUB, False, "ml", shadow=True)
    _text(surface, _DIALOGUE_HINTS[0], tx, y + h - 19, 11, DIM, False, "tl", shadow=True)

    # clickable buttons
    bw, bh = 150, 36
    bx = x + w - bw - 18
    by = y + h - 52
    _button(surface, bx, by, bw, bh, "Continue", active=True, size=15, hover=(hover == "dialogue_next"))
    _hot(game, "dialogue_next", bx, by, bw, bh)
    _button(surface, bx - 102, by, 92, bh, "Skip", size=14, hover=(hover == "dialogue_skip"))
    _hot(game, "dialogue_skip", bx - 102, by, 92, bh)
    _text(surface, _DIALOGUE_HINTS[1], bx - 102, by - 18, 11, TEXT_SUB, False, "tl", shadow=True)


def draw_dialogue(game):
    sync_text_scale(game)
    d = game.dialogue
    game.ui_hot = {}
    if not d:
        return
    surface = game.screen
    sw, sh = _screen_size(game)
    hover = getattr(game, "menu_hover", "") or ""
    _shade(surface, 0, 0, sw, 26, (4, 6, 12), 168)
    _shade(surface, 0, sh - 24, sw, 24, (4, 6, 12), 180)
    _draw_scaled_region(game, surface, "dialogue", 128, 364, 1024, 336, "bc",
                        lambda buf: _draw_dialogue_panel(game, buf, d, hover), margin=10)


# ----------------------------------------------------------------------------- toasts
def draw_toasts(game):
    sync_text_scale(game)
    surface = game.screen
    toasts = getattr(game, "toasts", None) or ()
    y = 204 if game.state == "play" else 44
    shown = 0
    for t in toasts:
        if shown >= 5:
            break
        try:
            txt = str(t.get("text", ""))
            col = tuple(t.get("color", (240, 240, 232)))
            age = float(t.get("t", 0.0))
            life = float(t.get("life", 3.8))
        except Exception:
            continue
        af = _clamp(age / 0.2) * _clamp((life - age) / 0.5)
        th = max(28, _fs(15) + 12)
        if af > 0.02:
            tw = min(SCREEN_W - 80, _tw(txt, 15, True) + 46)
            x = (SCREEN_W - tw) // 2
            _shade(surface, x, y, tw, th, (8, 10, 18), int(200 * af))
            _shade(surface, x, y, 4, th, col, int(240 * af))
            _text(surface, txt, x + 20, y + th // 2, 15, col, True, "ml", alpha=int(255 * af))
        y += th + 5
        shown += 1


# ----------------------------------------------------------------------------- debug overlay
def _pool_active(pool):
    try:
        return sum(1 for it in pool.items if it.active)
    except Exception:
        return 0


def draw_debug(game):
    sync_text_scale(game)
    surface = game.screen
    p = game.player
    st = game.state
    x = 14
    y = 142 if st in ("play", "dialogue", "pause", "inventory", "shop", "blacksmith", "travel", "levelup") else 14
    w, h = 420, 306
    _shade(surface, x, y, w, h, (4, 6, 12), 216)
    _panel(surface, x, y, w, h, None, (98, 114, 152), 8, 1)
    _text(surface, "DEV MODE  (Shift+F3)", x + 10, y + 7, 12, (150, 220, 255), True, "tl")
    lines = []
    lines.append("fps %.1f   frame %.2f ms   sim time %.1f" % (game.fps, game.frame_ms, game.time))
    lines.append("state %s   diff %s   world %.1fs" % (st, getattr(game, "diff", "?"), getattr(game, "time", 0.0)))
    if p is not None:
        tx, ty = int(p.x // TILE), int(p.y // TILE)
        lines.append("player  x %.1f  y %.1f  tile %d,%d" % (p.x, p.y, tx, ty))
        lines.append("hp %.0f/%.0f  mp %.0f/%.0f  st %.0f/%.0f  hp%% %d" % (
            p.hp, p.max_hp, p.mp, p.max_mp, p.stamina, p.max_stamina,
            int(100 * p.hp / max(1.0, float(p.max_hp)))))
        lines.append("lvl %d  gold %d  w+%d a+%d  relics %d  dash %.2f" % (
            p.level, p.gold, p.weapon_lvl, p.armor_lvl, len(game.relics), p.dash_timer))
    cam = game.camera
    lines.append("camera  ox %d  oy %d   zone %s (%s)" % (cam.ox(), cam.oy(), game.zone, game.zone_name))
    alive = sum(1 for e in game.enemies if e.alive)
    boss = game.boss
    b_states = []
    for e in game.enemies:
        if getattr(e, "is_boss", False):
            b_states.append("%s:%s" % (getattr(e, "boss_title", "Boss")[:10], "ACTIVE" if e.aggro else ("SEALED" if getattr(e, "sealed", False) else "IDLE")))
    l_int = float(game.settings.gfx.get("lighting_intensity", 1.0)) * 100.0
    lines.append("enemies %d alive / %d   kills %d   boss %s" % (
        alive, len(game.enemies), game.kills, (boss.name if boss is not None else "-")))
    lines.append("boss_state %s   light_int %d%%   culled_zones %d" % (
        ", ".join(b_states) if b_states else "-", int(l_int), getattr(game, "_zone_culled", 0)))
    lines.append("drawn %d   culled %d   props %d" % (
        getattr(game, "active_count", 0), getattr(game, "culled_count", 0), len(game.world.props)))
    lines.append("particles %d  texts %d  slashes %d  rings %d" % (
        _pool_active(game.particles), _pool_active(game.texts), _pool_active(game.slashes), _pool_active(game.rings)))
    lines.append("projectiles %d  afterimg %d  drops %d  toasts %d" % (
        _pool_active(game.projectiles), _pool_active(game.afterimages), _pool_active(game.drops), len(game.toasts)))
    lines.append("prompt: %s   hover: %s" % (getattr(game, "prompt_text", None), getattr(game, "menu_hover", "") or "-"))
    lines.append("hitstop %.2f  slowmo %.2f  ui_hot %d" % (
        getattr(game, "_hitstop", 0.0), getattr(game, "_slow_t", 0.0), len(game.ui_hot)))
    fog_pct = game.fog_explored_percent() if hasattr(game, "fog_explored_percent") else 0.0
    lines.append("flags %d  waystones %d  defeated %d  map_exp %.1f%%" % (
        len(game.flags), len(game.waystones_unlocked), len(game.defeated), fog_pct))
    lgt = getattr(game, "lighting", None)
    if lgt is not None:
        ls = lgt.stats
        ss = lgt.shaft_stats
        ws = lgt.water_stats
        lines.append("lighting %s  lights %d  rays %d (dyn %d) cached %d bloom %d" % (
            ls.get("mode", "?"), ls.get("lights", 0), ls.get("rays", 0), ls.get("dynamic_rays", 0),
            ls.get("cached", 0), ls.get("bloom", 0)))
        lines.append("gi %d  shafts %d  motes %d  cloud-off %d  water %d  glints %d  streaks %d" % (
            ls.get("gi_edges", 0), ss.get("beams", 0), ss.get("motes", 0),
            getattr(lgt, "cloud_offset", 0), ws.get("tiles", 0), ws.get("glints", 0), ws.get("streaks", 0)))
    ly = y + 27
    for line in lines[:14]:
        _text(surface, line, x + 10, ly, 11, (214, 222, 236), False, "tl")
        ly += 19

    # Optional hitbox / collider / mouse tile overlay
    if getattr(game, "dev_hitboxes", False) and st == "play":
        cx_w, cy_w = cam.ox(), cam.oy()
        if p is not None:
            hb = p.hitbox()
            pygame.draw.rect(surface, (80, 255, 140), (int(hb.x - cx_w), int(hb.y - cy_w), hb.w, hb.h), 1)
        for e in game.enemies:
            if e.alive:
                r = pygame.Rect(int(e.x - 10 - cx_w), int(e.y - 12 - cy_w), 20, 12)
                pygame.draw.rect(surface, (255, 90, 90), r, 1)
        for g in game.gates:
            if not g.opened:
                pygame.draw.rect(surface, (255, 220, 80), (int(g.rect.x - cx_w), int(g.rect.y - cy_w), g.rect.w, g.rect.h), 2)
        raw_dbg = pygame.mouse.get_pos()
        mx, my = game.map_mouse(raw_dbg) if hasattr(game, "map_mouse") else raw_dbg
        wx, wy = mx + cx_w, my + cy_w
        _text(surface, "Mouse tile (%d, %d)" % (int(wx // TILE), int(wy // TILE)), mx + 12, my + 12, 11, (255, 240, 160), True, "tl")

    # Compact clickable Dev Mode panel on the right side
    if not getattr(game, "settings_open", False):
        px, py, pw = SCREEN_W - 236, 12, 224
        btns = [
            ("dev_god", "God Mode: " + ("ON" if getattr(game, "dev_god", False) else "OFF"), getattr(game, "dev_god", False)),
            ("dev_heal", "Heal Full (HP/MP/ST)", False),
            ("dev_noclip", "Noclip: " + ("ON" if getattr(game, "dev_noclip", False) else "OFF"), getattr(game, "dev_noclip", False)),
            ("dev_fast", "Speed 2x: " + ("ON" if getattr(game, "dev_fast", False) else "OFF"), getattr(game, "dev_fast", False)),
            ("dev_ohko", "1-Hit Kill: " + ("ON" if getattr(game, "dev_ohko", False) else "OFF"), getattr(game, "dev_ohko", False)),
            ("dev_hitboxes", "Hitboxes: " + ("ON" if getattr(game, "dev_hitboxes", False) else "OFF"), getattr(game, "dev_hitboxes", False)),
            ("dev_nofog", "Fog of War: " + ("OFF" if getattr(game, "dev_nofog", False) else "ON"), getattr(game, "dev_nofog", False)),
            ("dev_unlock_ws", "Unlock All Waystones", False),
            ("dev_tp_village", "TP → Spawn / Village", False),
            ("dev_tp_train", "TP → Training Camp", False),
            ("dev_tp_alder", "TP → Alderbrook", False),
            ("dev_tp_boss", "TP → Boss Arena", False),
            ("dev_close", "Close (Shift+F3)", False),
        ]
        ph = 32 + len(btns) * 28
        _shade(surface, px, py, pw, ph, (6, 9, 18), 224)
        _panel(surface, px, py, pw, ph, None, (120, 180, 255), 10, 1)
        _text(surface, "DEV TOOLS (Shift+F3)", px + pw // 2, py + 15, 12, (150, 220, 255), True, "cc")
        hover = getattr(game, "menu_hover", "")
        for i, (hk, label, is_on) in enumerate(btns):
            by = py + 28 + i * 28
            _button(surface, px + 8, by, pw - 16, 24, label, active=is_on, size=12, hover=(hover == hk))
            _hot(game, hk, px + 8, by, pw - 16, 24)


# ----------------------------------------------------------------------------- level up
def draw_levelup(game):
    sync_text_scale(game)
    surface = game.screen
    game.ui_hot = {}
    p = game.player
    if p is None:
        return
    _veil(surface, (7, 9, 20), 108)
    glow = soft_glow(280, (120, 176, 255))
    if glow is not None:
        surface.blit(glow, (SCREEN_W // 2 - 280, -150))
    _text(surface, "LEVEL UP", SCREEN_W // 2, 30, 52, GOLD, True, "tc")
    _text(surface, "Level %d  —  choose a boon to carry into the dark" % p.level, SCREEN_W // 2, 96, 18,
          (214, 222, 240), True, "tc")
    pending = int(getattr(game, "_pending_perks", 1) or 1)
    if pending > 1:
        _text(surface, "%d boons waiting" % pending, SCREEN_W // 2, 120, 13, (166, 210, 250), False, "tc")

    hover = getattr(game, "menu_hover", "") or ""
    choices = list(getattr(game, "perk_choices", []) or [])
    cw, ch, gap = 330, 344, 26
    total = 3 * cw + 2 * gap
    x0 = (SCREEN_W - total) // 2
    y = 150
    for i in range(3):
        cx = x0 + i * (cw + gap)
        key = choices[i] if i < len(choices) else None
        info = PERKS.get(key, {"name": "???", "desc": "A mystery.", "icon": "star"})
        hotkey = "perk%d" % i
        hv = (hover == hotkey)
        cy = y - (6 if hv else 0)
        if hv:
            _shade(surface, cx - 4, cy - 4, cw + 8, ch + 10, (120, 170, 255), 48)
        _panel(surface, cx, cy, cw, ch, (17, 22, 40) if not hv else (23, 30, 52),
               GOLD if hv else (96, 118, 164), 16, 2 if hv else 1)
        _panel(surface, cx + 22, cy, cw - 44, 3, (140, 186, 255) if not hv else GOLD, None, 2)
        ic = icon(info.get("icon", "star"), 68)
        surface.blit(ic, (cx + (cw - 68) // 2, cy + 24))
        _text(surface, str(info.get("name", "?")), cx + cw // 2, cy + 108, 24, (238, 230, 204), True, "tc")
        _panel(surface, cx + 34, cy + 142, cw - 68, 1, None, (52, 64, 94), 0, 1)
        ty = cy + 158
        for line in _wrap(info.get("desc", ""), 15, cw - 56)[:4]:
            _text(surface, line, cx + cw // 2, ty, 15, (202, 210, 226), False, "tc")
            ty += _lh(20)
        rank = int(p.perks.get(key, 0)) if key is not None else 0
        rank_txt = ("Rank %d  →  %d" % (rank, rank + 1)) if rank > 0 else "New boon"
        _text(surface, rank_txt, cx + cw // 2, cy + 256, 13, GREEN if rank > 0 else (150, 200, 255), True, "tc")
        ky = cy + 282
        _panel(surface, cx + cw // 2 - 19, ky, 38, 32, (30, 24, 14) if hv else (16, 20, 34),
               GOLD if hv else (112, 126, 164), 8, 1)
        _text(surface, str(i + 1), cx + cw // 2, ky + 15, 17, GOLD if hv else TEXT, True, "mc")
        _hot(game, hotkey, cx, y, cw, ch)
    _text(surface, "Press  1 · 2 · 3  or click a card to claim your boon", SCREEN_W // 2, 526, 15,
          (206, 214, 232), True, "tc")
    _text(surface, "Boons are permanent for this journey.", SCREEN_W // 2, 550, 12, TEXT_SUB, False, "tc")


# ----------------------------------------------------------------------------- pause
RELIC_INFO = (
    ("ash", "Cinder", "relic_ash", "+10% power, +1 guard"),
    ("thorn", "Thornheart", "relic_thorn", "+6% power, +30 health"),
    ("tide", "Tideglass", "relic_tide", "+8% power, +1 guard, +10 health"),
)

PAUSE_LABELS = {
    "pause_resume": ("Resume Journey", "Return to the citadel"),
    "pause_save": ("Save Game", "Choose one of 10 save slots"),
    "pause_load": ("Load Game", "Restore from any saved slot"),
    "pause_settings": ("Graphics & Audio", "Live settings drawer · O / F2"),
    "pause_title": ("Return to Title", "The last checkpoint is kept"),
    "pause_quit": ("Quit to Desktop", "Close Memorias"),
}

PAUSE_LABELS_VI = {
    "pause_resume": ("Tiếp tục", "Quay lại hành trình"),
    "pause_save": ("Lưu game", "Chọn 1 trong 10 slot để lưu"),
    "pause_load": ("Tải game", "Khôi phục từ slot đã lưu"),
    "pause_settings": ("Cài đặt", "Đồ hoạ & âm thanh · O / F2"),
    "pause_title": ("Về màn hình chính", "Bản lưu gần nhất vẫn được giữ"),
    "pause_quit": ("Thoát game", "Đóng Memorias"),
}


def _stat_row(surface, x, y, label, value):
    _text(surface, label, x, y, 13, TEXT_SUB, False, "tl")
    _text(surface, value, x + 312, y, 13, (232, 230, 220), True, "tr")


def _objective_row(surface, x, y, text, done, maxw):
    col = (110, 204, 142) if done else (76, 90, 122)
    _panel(surface, x, y - 1, 13, 13, (14, 18, 30), col, 3, 1)
    if done:
        surface.blit(icon("star", 13), (x, y - 1))
    lines = _wrap(text, 12, maxw)
    for k, ln in enumerate(lines[:2]):
        _text(surface, ln, x + 21, y, 12, (220, 226, 238) if done else (168, 178, 200), done, "tl")
        if k == 1:
            break
    return y + max(1, len(lines[:2])) * 16 + 8


def _draw_pause_panel(game, surface, p, hover):
    _text(surface, "JOURNEY PAUSED", 88, 34, 38, GOLD, True, "tl")
    _text(surface, "The citadel holds its breath.", 90, 78, 13, (158, 168, 192), False, "tl")
    if p is None:
        return
    L = (88, 100, 696, 540)
    R = (804, 100, 388, 540)
    _panel(surface, *L, fill=(11, 15, 28), border=(76, 92, 130), radius=16, width=1)
    _panel(surface, *R, fill=(11, 15, 28), border=(76, 92, 130), radius=16, width=1)
    # character header
    cls_i = int(p.cls) % 3
    ccol = CLASS_DATA[CLASS_IDS[cls_i]]["color"]
    _panel(surface, L[0] + 20, L[1] + 18, 74, 74, (17, 21, 36), ccol, 13, 2)
    face = _hud_face(cls_i)
    if face is not None:
        fw, fh = face.get_size()
        surface.blit(face, (L[0] + 20 + (74 - fw) // 2, L[1] + 18 + 74 - fh - 2))
    _text(surface, "Ari  ·  %s" % p.cls_name, L[0] + 108, L[1] + 18, 24, TEXT, True, "tl")
    dkey = getattr(game, "diff", "normal")
    _text(surface, "Level %d   ·   %s   ·   %d gold   ·   %d / %d HP" % (
        p.level, DIFF_NAMES.get(dkey, "Normal"), p.gold, int(p.hp), int(p.max_hp)),
        L[0] + 108, L[1] + 50, 13, (198, 204, 220), False, "tl")
    _text(surface, "Zone: %s" % (getattr(game, "zone_name", "") or "The Wilds"), L[0] + 108, L[1] + 70, 13,
          (160, 172, 198), False, "tl")
    _panel(surface, L[0] + 20, L[1] + 104, L[2] - 40, 1, None, (52, 64, 94), 0, 1)

    # chronicle column
    ax = L[0] + 22
    ay = L[1] + 116
    _text(surface, "CHRONICLE", ax, ay, 12, (250, 210, 132), True, "tl")
    relics_n = len(getattr(game, "relics", ()))
    ws_n = len(getattr(game, "waystones_unlocked", ()))
    ws_total = max(1, len(getattr(game, "waystones", ())))
    poi_n = len(getattr(game, "discovered", ()))
    poi_total = max(1, len(getattr(game, "world", None).pois)) if getattr(game, "world", None) is not None else 6
    rows = [
        ("Time played", _fmt_time(getattr(game, "time", 0.0))),
        ("Enemies felled", str(int(getattr(game, "kills", 0)))),
        ("Relics recovered", "%d / 3" % relics_n),
        ("Waystones attuned", "%d / %d" % (ws_n, ws_total)),
        ("Points of interest", "%d / %d" % (poi_n, poi_total)),
    ]
    ry = ay + 24
    for label, value in rows:
        _stat_row(surface, ax, ry, label, value)
        ry += 23

    # objectives column
    bx = L[0] + 356
    by = L[1] + 116
    _text(surface, "OBJECTIVES", bx, by, 12, (250, 210, 132), True, "tl")
    flags = getattr(game, "flags", {})
    objs = [
        ("Recover the three ancient relics (%d/3)" % relics_n, relics_n >= 3),
        ("Unseal the Grand Sanctuary gate", bool(flags.get("gate_open")) or len(getattr(game, "gates", ())) > 0 and all(getattr(g, "opened", False) for g in game.gates)),
        ("Defeat the Hollow King", bool(flags.get("victory"))),
        ("Attune every waystone (%d/%d)" % (ws_n, ws_total), ws_n >= ws_total),
        ("Rest at a campfire to save", bool(getattr(game, "has_save", False))),
    ]
    oy = by + 24
    for text, done in objs:
        oy = _objective_row(surface, bx, oy, text, done, L[0] + L[2] - bx - 24)
        if oy > L[1] + 340:
            break
    _panel(surface, L[0] + 20, L[1] + 348, L[2] - 40, 1, None, (52, 64, 94), 0, 1)

    # boons
    _text(surface, "BOONS", ax, L[1] + 360, 12, (250, 210, 132), True, "tl")
    perks = p.perks or {}
    if perks:
        names = []
        for k in sorted(perks.keys(), key=lambda z: PERKS.get(z, {}).get("name", z)):
            nm = PERKS.get(k, {}).get("name", k)
            names.append("%s  ×%d" % (nm, int(perks[k])))
        by2 = L[1] + 382
        for line in _wrap("   ·   ".join(names), 13, L[2] - 48)[:3]:
            _text(surface, line, ax, by2, 13, (212, 220, 236), False, "tl")
            by2 += _lh(19)
    else:
        _text(surface, "No boons claimed yet — every level offers a choice of three.", ax, L[1] + 382, 13,
              TEXT_SUB, False, "tl")
    _panel(surface, L[0] + 20, L[1] + 444, L[2] - 40, 1, None, (52, 64, 94), 0, 1)

    # relics
    _text(surface, "RELICS", ax, L[1] + 456, 12, (250, 210, 132), True, "tl")
    owned = getattr(game, "relics", ())
    for i, (key, nm, icn, bonus) in enumerate(RELIC_INFO):
        rx = ax + i * 218
        ry2 = L[1] + 478
        has = key in owned
        _panel(surface, rx, ry2, 208, 46, (30, 24, 16) if has else (16, 20, 34),
               GOLD_D if has else (50, 58, 84), 9, 1)
        if has:
            surface.blit(icon(icn, 30), (rx + 8, ry2 + 8))
            _text(surface, nm, rx + 44, ry2 + 7, 13, GOLD, True, "tl")
            _text(surface, bonus, rx + 44, ry2 + 25, 11, (190, 188, 172), False, "tl")
        else:
            surface.blit(icon("lock", 18), (rx + 14, ry2 + 14))
            _text(surface, "Undiscovered", rx + 44, ry2 + 15, 12, DIM, False, "tl")

    # menu column
    _text(surface, "MENU", R[0] + R[2] // 2, R[1] + 20, 13, (250, 210, 132), True, "tc")
    items = PAUSE_ITEMS
    is_vi = False
    try:
        is_vi = game.settings.gfx.get("language", "en") == "vi"
    except Exception:
        pass
    label_map = PAUSE_LABELS_VI if is_vi else PAUSE_LABELS
    sel = int(getattr(game, "menu_index", 0)) % len(items)
    step = 49 if len(items) > 5 else 60
    bh_item = 42 if len(items) > 5 else 50
    fsize_item = 16 if len(items) > 5 else 18
    for i, key in enumerate(items):
        ix = R[0] + 24
        iy = R[1] + 44 + i * step
        iw, ih = R[2] - 48, bh_item
        label, sub = label_map.get(key, PAUSE_LABELS.get(key, (key, "")))
        active = (i == sel) or (hover == key)
        _button(surface, ix, iy, iw, ih, label, active=active, size=fsize_item, sub=sub, hover=active)
        _hot(game, key, ix, iy, iw, ih)
    _panel(surface, R[0] + 24, R[1] + 344, R[2] - 48, 1, None, (52, 64, 94), 0, 1)
    _text(surface, "W/S  select      ENTER  confirm      ESC  resume", R[0] + R[2] // 2, R[1] + 354, 11,
          (178, 190, 214), False, "tc")
    tips = [
        "WASD move  ·  Shift sprint  ·  Space dash  ·  LMB strike / hold",
        "RMB parry / block  ·  Q and E skills  ·  1-4 quick items",
        "F interact  ·  I inventory  ·  O settings  ·  M mute",
        "F5 save  ·  F9 load  ·  F3 debug  ·  Esc pause",
    ]
    ty = R[1] + 378
    for tip in tips:
        for ln in _wrap(tip, 11, R[2] - 48)[:2]:
            _text(surface, ln, R[0] + R[2] // 2, ty, 11, TEXT_SUB, False, "tc")
            ty += _lh(15)
        ty += 5


def draw_pause(game):
    sync_text_scale(game)
    surface = game.screen
    game.ui_hot = {}
    p = game.player
    _veil(surface, (6, 8, 18), 86)
    if p is None:
        return
    hover = getattr(game, "menu_hover", "") or ""
    _draw_scaled_region(game, surface, "pause", 80, 24, 1120, 624, "mc",
                        lambda buf: _draw_pause_panel(game, buf, p, hover), margin=10)


# ----------------------------------------------------------------------------- 10-slot save / load screen
_SAVE_UI_TEXT = {
    "en": {
        "title_save": "SAVE GAME",
        "title_load": "LOAD GAME",
        "sub_save": "Choose a slot to store your current journey (captures gameplay preview)",
        "sub_load": "Select a saved chronicle to resume your journey",
        "empty": "SLOT %02d — EMPTY",
        "empty_sub_save": "Click or press Enter to save here",
        "empty_sub_load": "No saved data",
        "no_preview": "No Preview",
        "legacy": "LEGACY",
        "btn_save": "SAVE",
        "btn_load": "LOAD",
        "btn_delete": "DELETE SAVE",
        "btn_back": "BACK",
        "btn_cancel": "CANCEL",
        "btn_confirm_del": "DELETE",
        "btn_confirm_ovr": "OVERWRITE",
        "confirm_del_title": "Delete Slot %02d?",
        "confirm_del_body": "This save file and its screenshot thumbnail will be removed permanently.",
        "confirm_ovr_title": "Overwrite Slot %02d?",
        "confirm_ovr_body": "The existing save data and thumbnail in this slot will be replaced.",
        "hint": "↑/↓/←/→ or W/S  select   ·   ENTER  confirm   ·   DEL  delete   ·   ESC  back",
        "active_tag": "ACTIVE",
        "level_fmt": "Lv.%d",
        "map_names": {"citadel": "The Citadel", "mirewood": "Mirewood", "maniac": "Ashen Trial"},
        "diff_names": {"story": "Story", "normal": "Normal", "heroic": "Heroic", "maniac": "Maniac"},
    },
    "vi": {
        "title_save": "LƯU GAME",
        "title_load": "TẢI GAME",
        "sub_save": "Chọn 1 slot để lưu tiến trình (tự chụp ảnh màn hình gameplay)",
        "sub_load": "Chọn slot đã lưu để tiếp tục hành trình",
        "empty": "SLOT %02d — TRỐNG",
        "empty_sub_save": "Nhấn chuột hoặc Enter để lưu tại đây",
        "empty_sub_load": "Chưa có dữ liệu lưu",
        "no_preview": "Không có ảnh xem trước",
        "legacy": "CŨ",
        "btn_save": "LƯU",
        "btn_load": "LOAD",
        "btn_delete": "XOÁ SAVE",
        "btn_back": "QUAY LẠI",
        "btn_cancel": "HUỶ",
        "btn_confirm_del": "XOÁ",
        "btn_confirm_ovr": "GHI ĐÈ",
        "confirm_del_title": "Xoá dữ liệu Slot %02d?",
        "confirm_del_body": "File save và ảnh xem trước của slot này sẽ bị xoá vĩnh viễn.",
        "confirm_ovr_title": "Ghi đè lên Slot %02d?",
        "confirm_ovr_body": "Dữ liệu save và ảnh xem trước hiện tại trong slot này sẽ bị thay thế.",
        "hint": "↑/↓/←/→ hoặc W/S  chọn   ·   ENTER  xác nhận   ·   DEL  xoá   ·   ESC  quay lại",
        "active_tag": "HIỆN TẠI",
        "level_fmt": "Cấp %d",
        "map_names": {"citadel": "Thành Cổ (Citadel)", "mirewood": "Rừng Mirewood", "maniac": "Thử Thách Tro Tàn"},
        "diff_names": {"story": "Story", "normal": "Normal", "heroic": "Heroic", "maniac": "Maniac"},
    },
}


def _diff_badge_color(diff):
    if diff == "maniac":
        return (248, 108, 108)
    if diff == "heroic":
        return (255, 192, 108)
    if diff == "story":
        return (138, 224, 176)
    return (160, 206, 255)


def _draw_save_slots_panel(game, surface, hover, empty_note=False):
    lang = "en"
    try:
        lang = game.settings.gfx.get("language", "en")
    except Exception:
        pass
    T = _SAVE_UI_TEXT.get(lang, _SAVE_UI_TEXT["en"])
    mode = getattr(game, "slots_mode", "load")
    is_save = (mode == "save")
    sel_idx = max(0, min(SAVE_SLOT_COUNT - 1, int(getattr(game, "slots_selected", 0))))
    active_slot = int(getattr(game, "active_slot", 1))
    slots_meta = getattr(game, "save_slots_meta", None)
    if not slots_meta or len(slots_meta) < SAVE_SLOT_COUNT:
        slots_meta = [None] * SAVE_SLOT_COUNT
    confirm = getattr(game, "slots_confirm", None)

    # Outer frame
    sw, sh = _screen_size(game)
    pw, ph = 1152, 664
    px = max(16, (sw - pw) // 2)
    py = max(16, (sh - ph) // 2)
    _panel(surface, px, py, pw, ph, fill=(10, 14, 26), border=(84, 100, 138), radius=16, width=1)

    # Header
    title_txt = T["title_save"] if is_save else T["title_load"]
    sub_txt = T["sub_save"] if is_save else T["sub_load"]
    _text(surface, title_txt, px + 26, py + 16, 32, GOLD, True, "tl")
    _text(surface, sub_txt, px + 28, py + 54, 13, (176, 188, 212), False, "tl")
    if not is_save and (empty_note or all(m is None for m in slots_meta)):
        note_txt = "Chưa có bản lưu nào" if lang == "vi" else "No saved games yet"
        nw = max(210, _tw(note_txt, 13, True) + 34)
        nx, ny = px + pw - nw - 26, py + 24
        _panel(surface, nx, ny, nw, 34, fill=(36, 28, 22), border=GOLD_D, radius=8, width=1)
        _text(surface, note_txt, nx + nw // 2, ny + 17, 13, GOLD, True, "mc")
    _panel(surface, px + 24, py + 76, pw - 48, 1, None, (54, 66, 98), 0, 1)

    # Grid layout: 2 columns x 5 rows (10 slots) inside 1280x720
    gx, gy = px + 20, py + 84
    cols, rows = 2, 5
    gap_x, gap_y = 20, 10
    cw = (pw - 40 - gap_x) // cols   # 546
    ch = 92
    scroll_px = int(getattr(game, "slots_scroll", 0)) * 28

    # Clip region for gentle scrolling if needed
    clip_rect = pygame.Rect(gx - 2, gy - 2, pw - 36, 504)
    old_clip = surface.get_clip()
    surface.set_clip(clip_rect)

    for idx in range(SAVE_SLOT_COUNT):
        slot = idx + 1
        col = idx % cols
        row = idx // cols
        cx = gx + col * (cw + gap_x)
        cy = gy + row * (ch + gap_y) - scroll_px
        meta = slots_meta[idx]
        is_empty = (meta is None)
        is_sel = (idx == sel_idx)
        key = "save_slot_%02d" % slot
        is_hov = (hover == key)

        # Card surface styling
        if is_sel or is_hov:
            fill = (28, 34, 54) if not is_empty else (22, 26, 42)
            bd = GOLD
            bd_w = 2
        elif is_empty:
            fill = (13, 16, 28)
            bd = (46, 54, 78)
            bd_w = 1
        else:
            fill = (17, 22, 38)
            bd = (74, 88, 122)
            bd_w = 1

        _panel(surface, cx, cy, cw, ch, fill=fill, border=bd, radius=10, width=bd_w)
        if confirm is None and clip_rect.collidepoint(cx + cw // 2, cy + ch // 2):
            _hot(game, key, cx, cy, cw, ch)

        # Thumbnail box (16:9 ratio: 136x76)
        tx, ty, tw, th = cx + 8, cy + 8, 136, 76
        if not is_empty:
            thumb = None
            try:
                thumb = game.get_slot_thumbnail(slot)
            except Exception:
                thumb = None
            if thumb is not None:
                try:
                    if thumb.get_size() != (tw, th):
                        ts = pygame.transform.smoothscale(thumb, (tw, th))
                    else:
                        ts = thumb
                    surface.blit(ts, (tx, ty))
                except Exception:
                    thumb = None
            if thumb is None:
                _panel(surface, tx, ty, tw, th, fill=(10, 12, 22), border=(56, 66, 92), radius=6, width=1)
                for k, ln in enumerate(_wrap(T["no_preview"], 11, tw - 12)[:2]):
                    _text(surface, ln, tx + tw // 2, ty + th // 2 - 7 + k * 14, 11, (124, 134, 160), False, "mc")
            else:
                pygame.draw.rect(surface, (112, 128, 162) if not (is_sel or is_hov) else GOLD_D,
                                 (tx, ty, tw, th), 1, border_radius=4)
        else:
            _panel(surface, tx, ty, tw, th, fill=(11, 13, 24), border=(40, 48, 68), radius=6, width=1)
            _text(surface, "%02d" % slot, tx + tw // 2, ty + th // 2, 24, (58, 68, 96), True, "mc")

        # Card text column
        rx = cx + 156
        rw = cw - 168
        if is_empty:
            _text(surface, T["empty"] % slot, rx, cy + 28, 16, (128, 138, 166) if not (is_sel or is_hov) else (220, 212, 182), True, "tl")
            sub_e = T["empty_sub_save"] if is_save else T["empty_sub_load"]
            _text(surface, sub_e, rx, cy + 54, 12, (92, 102, 128), False, "tl")
        else:
            cls_i = int(meta.get("cls", 0)) % 3
            cls_name = meta.get("cls_name") or CLASS_NAMES[cls_i]
            lvl_txt = T["level_fmt"] % int(meta.get("level", 1))
            diff = str(meta.get("diff", "normal"))
            diff_txt = T["diff_names"].get(diff, DIFF_NAMES.get(diff, "Normal"))
            diff_col = _diff_badge_color(diff)
            map_id = str(meta.get("map_id", "citadel"))
            map_txt = T["map_names"].get(map_id, MAP_DISPLAY_NAMES.get(map_id, map_id))
            zname = str(meta.get("zone_name", "") or "")
            loc_txt = ("%s · %s" % (map_txt, zname)) if (zname and zname != map_txt) else map_txt
            ptime_txt = _fmt_time(meta.get("playtime", 0.0))
            saved_at = str(meta.get("saved_at", "") or "")

            # Line 1: Slot number + Hero class + Level (+ active/legacy badge)
            badge_w = 64
            _panel(surface, rx, cy + 10, badge_w, 20, fill=(36, 44, 68), border=GOLD_D if is_sel else (88, 104, 140), radius=5, width=1)
            _text(surface, "SLOT %02d" % slot, rx + badge_w // 2, cy + 20, 10, GOLD if is_sel else TEXT, True, "mc")
            _text(surface, "%s  ·  %s" % (cls_name, lvl_txt), rx + badge_w + 10, cy + 11, 15, TEXT, True, "tl")
            if meta.get("legacy"):
                _panel(surface, rx + rw - 54, cy + 10, 54, 18, fill=(58, 42, 22), border=AMBER, radius=4, width=1)
                _text(surface, T["legacy"], rx + rw - 27, cy + 19, 9, AMBER, True, "mc")
            elif slot == active_slot:
                _panel(surface, rx + rw - 64, cy + 10, 64, 18, fill=(24, 52, 42), border=GREEN, radius=4, width=1)
                _text(surface, T["active_tag"], rx + rw - 32, cy + 19, 9, GREEN, True, "mc")

            # Line 2: Difficulty badge + Map / Zone
            _panel(surface, rx, cy + 38, 68, 19, fill=(28, 18, 22) if diff == "maniac" else (22, 28, 46), border=diff_col, radius=4, width=1)
            _text(surface, diff_txt, rx + 34, cy + 47, 10, diff_col, True, "mc")
            loc_lines = _wrap(loc_txt, 13, rw - 78)
            _text(surface, loc_lines[0] if loc_lines else map_txt, rx + 78, cy + 40, 13, (216, 224, 240), False, "tl")

            # Line 3: Playtime + Saved timestamp
            foot = ptime_txt + (("   ·   " + saved_at) if saved_at else "")
            _text(surface, foot, rx, cy + 65, 11, (156, 170, 196), False, "tl")

    surface.set_clip(old_clip)

    # Footer bar
    fy = py + ph - 66
    _panel(surface, px + 24, fy - 10, pw - 48, 1, None, (54, 66, 98), 0, 1)
    sel_meta = slots_meta[sel_idx]
    can_primary = True if is_save else (sel_meta is not None)
    can_delete = (sel_meta is not None) and not (sel_meta.get("legacy") and not os.path.isfile(game._slot_json_path(sel_idx + 1))) if hasattr(game, "_slot_json_path") else (sel_meta is not None)

    primary_lbl = T["btn_save"] if is_save else T["btn_load"]
    _button(surface, px + 24, fy, 152, 46, primary_lbl, active=can_primary, disabled=not can_primary,
            size=16, hover=(hover == "slots_primary"))
    if confirm is None and can_primary:
        _hot(game, "slots_primary", px + 24, fy, 152, 46)

    _button(surface, px + 190, fy, 168, 46, T["btn_delete"], active=False, disabled=not can_delete,
            size=15, hover=(hover == "slots_delete"))
    if confirm is None and can_delete:
        _hot(game, "slots_delete", px + 190, fy, 168, 46)

    _text(surface, T["hint"], px + pw // 2 + 40, fy + 23, 12, (166, 178, 204), False, "mc")

    _button(surface, px + pw - 176, fy, 152, 46, T["btn_back"], active=False, size=15,
            hover=(hover == "slots_back"))
    if confirm is None:
        _hot(game, "slots_back", px + pw - 176, fy, 152, 46)

    # Modal confirmation box (delete / overwrite)
    if confirm is not None:
        action, cslot = confirm
        _veil(surface, (4, 6, 12), 165)
        mw, mh = 460, 196
        mx = px + (pw - mw) // 2
        my = py + (ph - mh) // 2
        bd_c = RED if action == "delete" else GOLD
        _panel(surface, mx, my, mw, mh, fill=(14, 18, 34), border=bd_c, radius=14, width=2)
        if action == "delete":
            _text(surface, T["confirm_del_title"] % cslot, mx + mw // 2, my + 32, 22, RED, True, "tc")
            body = T["confirm_del_body"]
            yes_lbl = T["btn_confirm_del"]
        else:
            _text(surface, T["confirm_ovr_title"] % cslot, mx + mw // 2, my + 32, 22, GOLD, True, "tc")
            body = T["confirm_ovr_body"]
            yes_lbl = T["btn_confirm_ovr"]
        for k, ln in enumerate(_wrap(body, 14, mw - 56)[:3]):
            _text(surface, ln, mx + mw // 2, my + 74 + k * 20, 14, TEXT_SUB, False, "tc")
        _button(surface, mx + 52, my + mh - 60, 166, 42, yes_lbl, active=True, size=15,
                hover=(hover == "slots_confirm_yes"))
        _hot(game, "slots_confirm_yes", mx + 52, my + mh - 60, 166, 42)
        _button(surface, mx + mw - 218, my + mh - 60, 166, 42, T["btn_cancel"], active=False, size=15,
                hover=(hover == "slots_confirm_no"))
        _hot(game, "slots_confirm_no", mx + mw - 218, my + mh - 60, 166, 42)


def draw_save_slots(game):
    sync_text_scale(game)
    surface = game.screen
    game.ui_hot = {}
    _veil(surface, (6, 8, 18), 118)
    hover = getattr(game, "menu_hover", "") or ""
    _draw_save_slots_panel(game, surface, hover)



# ----------------------------------------------------------------------------- live settings drawer
_LIGHTING_DESC = {
    "off": "Unlit presentation — full daylight palette, no masks",
    "basic": "Zone ambient tint only (half-res, cheapest)",
    "soft": "Half-res darkness + soft additive light pools and halos",
    "ray": "Quarter-res ray-cast cones, GI bounce, bloom, shafts",
}

_GFX_ROWS = (
    ("volumetric", "Volumetric Sunbeams", "Diagonal shafts through canopies and arches, glowing dust"),
    ("cloud_shadows", "Cloud & Ground Shadows", "Drifting cloud-shadow bands over the whole view"),
    ("water_reflections", "Water Reflections", "Specular glints, foam streaks and rippled light streaks"),
    ("bloom", "Bloom & Glow", "Multi-pass additive halos around emissive sources"),
    ("vsync", "VSync", "Sync presentation to the display refresh"),
    ("fps_counter", "FPS Counter", "Live frame-rate badge in the corner"),
)


def _on_off(flag):
    return "ON" if flag else "OFF"


def _draw_slider(surface, x, y, w, value, hover=False, color=GOLD, disabled=False):
    v = _clamp(float(value))
    if disabled:
        bar(surface, x, y, w, 8, v, (62, 70, 90), bg=(18, 21, 34), border=(56, 64, 84))
        kx = int(x + v * (w - 12)) + 6
        pygame.draw.circle(surface, (14, 18, 32), (kx, y + 4), 8)
        pygame.draw.circle(surface, (96, 104, 126), (kx, y + 4), 6)
        return
    bar(surface, x, y, w, 8, v, color, bg=(22, 26, 44), border=(80, 94, 130))
    kx = int(x + v * (w - 12)) + 6
    pygame.draw.circle(surface, (14, 18, 32), (kx, y + 4), 8)
    pygame.draw.circle(surface, (255, 244, 208) if hover else color, (kx, y + 4), 6)
    pygame.draw.circle(surface, (255, 255, 255), (kx - 2, y + 2), 2)


_SETTINGS_HOVER_DESC = {
    "gfx_resolution": "Target/render resolution (clamped if > màn hình). Click APPLY or press Enter.",
    "gfx_display_mode": "Windowed: resize window · Borderless: desktop + scaled render · Fullscreen: hardware mode if supported, else scale.",
    "gfx_scale_filter": "Crisp Pixel keeps sharp edges; Smooth softens scaled frames.",
    "gfx_ui_scale": "Live UI scale (90%–125%) with smart clamping to prevent overflow.",
    "gfx_vsync": "Sync frame flips to monitor refresh rate. Click APPLY to activate.",
    "display_apply": "Apply Resolution, Display Mode, and VSync changes now (Enter).",
    "display_revert": "Revert unapplied Display changes back to the currently active settings.",
    "gfx_lighting": "Cycle dynamic lighting quality: Off, Basic, or Soft (no Ray-Traced).",
    "gfx_texture_quality": "Switch procedural tile & sprite detail between Low, Medium, and High.",
    "gfx_ground_details": "Toggle pebbles, wildflowers, cracks, and fine moss surface details.",
    "gfx_volumetric": "Toggle soft diagonal sunbeam shafts through forest canopies.",
    "gfx_cloud_shadows": "Toggle slow drifting cloud-shadow bands across the world.",
    "gfx_water_reflections": "Toggle gentle ripples and muted light reflections on water.",
    "gfx_bloom": "Toggle soft halo glow around lanterns, campfires, and crystals.",
    "gfx_zone_fog": "Toggle atmospheric fog tinting around cavern and swamp borders.",
    "gfx_particle_density": "Adjust ambient motes, sparks, and burst effect counts.",
    "gfx_screen_shake_on": "Enable or disable all camera shake effects during combat.",
    "gfx_camera_lookahead": "Shift camera toward your mouse cursor for wider sightlines (independent of Screen Shake).",
    "gfx_screen_shake": "Scale shake intensity (0%–100%). Release or scroll to test. Disabled when OFF.",
    "gfx_damage_numbers": "Show or hide floating combat damage numbers above targets.",
    "gfx_ui_text_scale": "Adjust UI readability size: Small, Standard, or Large.",
    "gfx_fps_counter": "Display a compact FPS counter in the corner of the screen.",
    "audio_master": "Master output gain applied to all sound channels.",
    "audio_sfx": "Volume for combat hits, skills, footsteps, and UI feedback.",
    "audio_ambient": "Volume for wind, river water, and crackling campfire beds.",
    "audio_mute": "Mute or unmute all audio immediately (hotkey: M).",
    "settings_reset": "Restore all Display, Graphics, Audio, and Gameplay defaults.",
}


def _row_cycle(game, surface, x, y, w, hk, label, value_text, hover, compact=False):
    hv = (hover == hk)
    rh = 30 if compact else 32
    if hv:
        _shade(surface, x - 4, y - 2, w + 8, rh + 2, (104, 132, 186), 42)
    lbl_sz = 12 if compact else 13
    btn_sz = 11 if compact else 12
    _text(surface, label, x, y + rh // 2, lbl_sz, TEXT, True, "ml", shadow=True)
    min_bw = 96 if compact else 156
    bw = max(min_bw, _tw(value_text, btn_sz, True) + (18 if compact else 26))
    bw = min(bw, max(72, w - 76))
    _button(surface, x + w - bw, y + 1, bw, rh - 2, value_text, active=True, size=btn_sz, hover=hv)
    _hot(game, hk, x + w - bw, y + 1, bw, rh - 2)


def _row_toggle(game, surface, x, y, w, hk, label, flag, hover, compact=False):
    hv = (hover == hk)
    rh = 28 if compact else 30
    if hv:
        _shade(surface, x - 4, y - 1, w + 8, rh + 2, (104, 132, 186), 42)
    lbl_sz = 12 if compact else 13
    btn_sz = 11 if compact else 12
    bw = 54 if compact else max(76, _tw("OFF", btn_sz, True) + 32)
    _text(surface, label, x, y + rh // 2, lbl_sz, TEXT, True, "ml", shadow=True)
    _button(surface, x + w - bw, y + 1, bw, rh - 4, "ON" if flag else "OFF", active=flag, size=btn_sz, hover=hv)
    _hot(game, hk, x + w - bw, y + 1, bw, rh - 4)


def _settings_display_tab(game, surface, st, gfx, hover, cx, cw):
    _text(surface, "DISPLAY & SCALING", cx, 108, 12, GOLD, True, "tl", shadow=True)
    dmode_cur = gfx.get("display_mode", "borderless")
    if dmode_cur in ("borderless", "fullscreen"):
        note = "Borderless/FS uses desktop size; Resolution sets Render Resolution."
    else:
        note = "F11 / Alt+Enter: Fullscreen · Enter: Apply pending changes."
    _text(surface, note, cx, 128, 11, TEXT_SUB, False, "tl", shadow=True)
    y = 154
    res = gfx.get("resolution", "1280x720")
    desk = getattr(game, "_desktop_size", (SCREEN_W, SCREEN_H))
    if res == "native":
        res_label = "Native (%dx%d)" % (desk[0], desk[1])
    else:
        res_label = RESOLUTION_NAMES.get(res, res)
        try:
            rw_t, rh_t = str(res).lower().split("x")
            if int(rw_t) > desk[0] or int(rh_t) > desk[1]:
                res_label += " (> màn hình)"
        except Exception:
            pass
    _row_cycle(game, surface, cx, y, cw, "gfx_resolution", "Resolution", res_label, hover)
    y += 40
    dmode = gfx.get("display_mode", "borderless")
    _row_cycle(game, surface, cx, y, cw, "gfx_display_mode", "Display Mode",
               DISPLAY_MODE_NAMES.get(dmode, dmode.title()), hover)
    y += 40
    sflt = gfx.get("scale_filter", "crisp")
    _row_cycle(game, surface, cx, y, cw, "gfx_scale_filter", "Scale Filter",
               SCALE_FILTER_NAMES.get(sflt, sflt.title()), hover)
    y += 40
    uisc = float(gfx.get("ui_scale", 1.0))
    _row_cycle(game, surface, cx, y, cw, "gfx_ui_scale", "UI Scale",
               "%d%%" % int(round(uisc * 100)), hover)
    y += 40
    _row_toggle(game, surface, cx, y, cw, "gfx_vsync", "VSync", bool(gfx.get("vsync", True)), hover)
    y += 42

    try:
        is_pending, changed_keys = game.display_pending()
    except Exception:
        is_pending, changed_keys = (False, [])

    # Fixed-height status band so Active Display and footer buttons never shift vertically
    if is_pending:
        warn_msg = "Chờ Apply (%s) · Game sẽ tự khởi động lại trong giây lát" % ", ".join(changed_keys)
        _panel(surface, cx, y, cw, 26, (68, 40, 12), (250, 172, 64), 6, 1)
        _text(surface, warn_msg, cx + cw // 2, y + 13, 10, (255, 224, 148), True, "mc", shadow=True)
    y += 34

    ap_sz = getattr(game, "_applied_size", (SCREEN_W, SCREEN_H))
    ap_rsz = getattr(game, "_applied_render_size", ap_sz)
    ap_mode = getattr(game, "_applied_display_mode", dmode)
    ap_vs = bool(getattr(game, "_applied_vsync", bool(gfx.get("vsync", True))))
    vw = int(getattr(game, "view_w", SCREEN_W))
    vh = int(getattr(game, "view_h", SCREEN_H))
    clamped_tag = " (> màn hình)" if getattr(game, "_res_clamped", False) else ""

    box_h = 92
    _panel(surface, cx, y, cw, box_h, (14, 19, 36), (82, 100, 142), 9, 1)
    _text(surface, "ACTIVE DISPLAY", cx + 12, y + 10, 11, GOLD, True, "tl", shadow=True)
    _text(surface, "Đang áp dụng: %dx%d · %s" % (
        ap_rsz[0], ap_rsz[1], DISPLAY_MODE_NAMES.get(ap_mode, ap_mode)),
        cx + 12, y + 30, 11, TEXT, True, "tl", shadow=True)
    _text(surface, "Window: %dx%d%s  ·  Canvas: %dx%d" % (
        ap_sz[0], ap_sz[1], clamped_tag, vw, vh),
        cx + 12, y + 50, 11, TEXT_SUB, False, "tl", shadow=True)
    _text(surface, "Desktop: %dx%d  ·  %s  ·  VSync: %s" % (
        desk[0], desk[1], SCALE_FILTER_NAMES.get(sflt, sflt), _on_off(ap_vs)),
        cx + 12, y + 69, 11, TEXT_SUB, False, "tl", shadow=True)


def _settings_gfx_tab(game, surface, st, gfx, hover, drag, cx, cw, t):
    _text(surface, "QUALITY PRESET", cx, 108, 12, GOLD, True, "tl", shadow=True)
    cur_preset = st.preset
    gap = 6
    chip_w = (cw - gap * 4) // 5
    for i, name in enumerate(PRESET_ORDER):
        key = "preset_%s" % name
        x = cx + i * (chip_w + gap)
        act = (cur_preset == name)
        lab = PRESET_NAMES.get(name, name)
        _button(surface, x, 128, chip_w, 28, lab, active=act, size=11,
                hover=(hover == key and name != "custom"))
        if name != "custom":
            _hot(game, key, x, 128, chip_w, 28)

    y = 168
    lit = gfx.get("lighting", "soft")
    if lit not in LIGHTING_ORDER:
        lit = "soft"
    _row_cycle(game, surface, cx, y, cw, "gfx_lighting", "Lighting Quality",
               LIGHTING_NAMES.get(lit, "Soft"), hover)
    y += 36
    tq = gfx.get("texture_quality", "high")
    _row_cycle(game, surface, cx, y, cw, "gfx_texture_quality", "Texture Quality",
               TEXTURE_NAMES.get(tq, "High"), hover)
    y += 36
    pd = float(gfx.get("particle_density", 1.0))
    _row_cycle(game, surface, cx, y, cw, "gfx_particle_density", "Particle Density",
               PARTICLE_NAMES.get(pd, "%d%%" % int(pd * 100)), hover)
    y += 38
    _panel(surface, cx, y, cw, 1, None, (70, 86, 124), 0, 1)
    y += 10

    # Clean 2-column grid for all 8 graphics toggles (ample vertical space)
    gfx_toggles = (
        ("ground_details", "Ground Details"),
        ("volumetric", "Volumetric Beams"),
        ("cloud_shadows", "Cloud Shadows"),
        ("water_reflections", "Water Reflections"),
        ("bloom", "Bloom & Glow"),
        ("zone_fog", "Zone Fog"),
        ("cursor_reticle", "Pixel Reticle"),
        ("aim_guide", "Aim Guide Line"),
    )
    col_gap = 16
    col_w = (cw - col_gap) // 2
    for idx, (key, label) in enumerate(gfx_toggles):
        col = idx % 2
        row = idx // 2
        tx = cx + col * (col_w + col_gap)
        ty = y + row * 33
        _row_toggle(game, surface, tx, ty, col_w, "gfx_%s" % key, label,
                    bool(gfx.get(key, False)), hover, compact=True)
    y += 4 * 33 + 6
    _panel(surface, cx, y, cw, 1, None, (70, 86, 124), 0, 1)
    y += 10

    # Reticle Color & Size side-by-side in 2 columns
    cc = gfx.get("cursor_color", "ivory")
    cs = gfx.get("cursor_size", "standard")
    _row_cycle(game, surface, cx, y, col_w, "gfx_cursor_color", "Reticle Color",
               CURSOR_COLOR_NAMES.get(cc, "Ivory"), hover, compact=True)
    _row_cycle(game, surface, cx + col_w + col_gap, y, col_w, "gfx_cursor_size", "Reticle Size",
               CURSOR_SIZE_NAMES.get(cs, "Standard"), hover, compact=True)
    y += 38

    lg = gfx.get("language", "en")
    _row_cycle(game, surface, cx, y, cw, "gfx_language", "Language",
               LANG_NAMES.get(lg, "English"), hover)


def _settings_audio_tab(game, surface, st, au, hover, drag, cx, cw):
    _text(surface, "AUDIO MIXER", cx, 108, 12, GOLD, True, "tl", shadow=True)
    _text(surface, "Drag sliders or use mouse wheel to fine-tune volume levels.",
          cx, 128, 11, TEXT_SUB, False, "tl", shadow=True)
    rows = (
        ("audio_master", "master", "MASTER VOLUME", "Final output gain for every channel"),
        ("audio_sfx", "sfx", "SFX VOLUME", "Combat, spells, UI cues and movement"),
        ("audio_ambient", "ambient", "AMBIENT VOLUME", "Seamless wind, river water and campfire beds"),
    )
    y = 158
    muted = bool(au.get("muted", False))
    for hk, ak, label, desc in rows:
        v = float(au.get(ak, 0.0))
        hv = (hover == hk or drag == hk)
        _text(surface, label, cx, y, 12, TEXT, True, "tl", shadow=True)
        if ak == "master" and muted:
            _text(surface, "MUTED", cx + cw, y, 12, (255, 134, 124), True, "tr", shadow=True)
        else:
            _text(surface, "%d%%" % int(round(v * 100.0)), cx + cw, y, 12, GOLD, True, "tr", shadow=True)
        _draw_slider(surface, cx, y + 26, cw, v, hover=hv,
                     color=(244, 140, 110) if (ak == "master" and muted) else GOLD)
        _hot(game, hk, cx, y + 16, cw, 30)
        _text(surface, desc, cx, y + 42, 11, TEXT_SUB, False, "tl", shadow=True)
        y += 74
    _panel(surface, cx, y + 2, cw, 1, None, (70, 86, 124), 0, 1)

    my = y + 20
    _text(surface, "MUTE ALL AUDIO", cx, my, 13, TEXT, True, "tl", shadow=True)
    _text(surface, "Press M on any screen to toggle mute.", cx, my + 20, 11, TEXT_SUB, False, "tl", shadow=True)
    _button(surface, cx + cw - 114, my - 2, 114, 34, "MUTED" if muted else "MUTE", active=muted, size=13,
            hover=(hover == "audio_mute"))
    _hot(game, "audio_mute", cx + cw - 114, my - 2, 114, 34)


def _settings_gameplay_tab(game, surface, st, gfx, hover, drag, cx, cw):
    _text(surface, "GAMEPLAY & READABILITY", cx, 108, 12, GOLD, True, "tl", shadow=True)
    y = 140
    sh_on = bool(gfx.get("screen_shake_on", True))
    _row_toggle(game, surface, cx, y, cw, "gfx_screen_shake_on", "Screen Shake", sh_on, hover)
    y += 42
    shake = float(gfx.get("screen_shake", 1.0))
    lbl_col = TEXT if sh_on else (164, 174, 196)
    val_txt = ("%d%%" % int(round(shake * 100))) if sh_on else "Disabled"
    val_col = GOLD if sh_on else (216, 174, 166)
    _text(surface, "Shake Intensity", cx, y, 12, lbl_col, True, "tl", shadow=True)
    _text(surface, val_txt, cx + cw, y, 12, val_col, True, "tr", shadow=True)
    _draw_slider(surface, cx, y + 24, cw, shake,
                 hover=sh_on and (hover == "gfx_screen_shake" or drag == "gfx_screen_shake"),
                 disabled=not sh_on)
    _hot(game, "gfx_screen_shake", cx, y + 14, cw, 30)
    y += 46
    _row_toggle(game, surface, cx, y, cw, "gfx_camera_lookahead", "Camera Look-Ahead",
                bool(gfx.get("camera_lookahead", True)), hover)
    y += 40
    _panel(surface, cx, y, cw, 1, None, (70, 86, 124), 0, 1)
    y += 14
    _row_toggle(game, surface, cx, y, cw, "gfx_damage_numbers", "Floating Damage Numbers",
                bool(gfx.get("damage_numbers", True)), hover)
    y += 40
    ts = gfx.get("ui_text_scale", "standard")
    _row_cycle(game, surface, cx, y, cw, "gfx_ui_text_scale", "UI Text Size",
               TEXT_SCALE_NAMES.get(ts, "Standard"), hover)
    y += 40
    _row_toggle(game, surface, cx, y, cw, "gfx_fps_counter", "Show FPS Counter",
                bool(gfx.get("fps_counter", False)), hover)
    y += 48
    cf_lines = _wrap("Soulslike pacing (-22% move, -18% dash). i-Frames & attack reach stay intact.", 11, cw - 24)
    cf_lh = _lh(17)
    cf_top = _fs(11) + 16
    cf_h = max(68, cf_top + len(cf_lines) * cf_lh + 14)
    _panel(surface, cx, y, cw, cf_h, (20, 27, 48), (118, 140, 186), 9, 1)
    _panel(surface, cx + 12, y, cw - 24, 2, GOLD, None, 1)
    _text(surface, "COMBAT FEEL", cx + 12, y + 10, 11, GOLD, True, "tl", shadow=True)
    ly = y + cf_top
    for ln in cf_lines:
        _text(surface, ln, cx + 12, ly, 11, TEXT, False, "tl", shadow=True)
        ly += cf_lh


def _draw_settings_panel(game, surface):
    """High-contrast 4-tab right-side drawer (500px wide) with safe bottom margins."""
    st = game.settings
    hover = getattr(game, "menu_hover", "") or ""
    drag = getattr(game, "settings_drag", None)
    tab = getattr(game, "settings_tab", "graphics")
    if tab not in ("display", "graphics", "audio", "gameplay"):
        tab = "graphics"
    x0, y0, w, h = 772, 8, 500, 704
    _shade(surface, x0 + 2, y0 + 4, w, h, (2, 4, 10), 165)
    _shade(surface, x0, y0, w, h, (8, 11, 22), 244)
    _panel(surface, x0, y0, w, h, None, (108, 128, 174), 14, 1)
    _panel(surface, x0 + 18, y0, w - 36, 2, GOLD_D, None, 1)
    cx = x0 + 18
    cw = w - 36

    # header
    _text(surface, "SETTINGS", cx, 19, 22, GOLD, True, "tl", shadow=True)
    _text(surface, "Preset: %s" % PRESET_NAMES.get(st.preset, "Custom"), cx + 132, 27, 12,
          TEXT_SUB, True, "tl", shadow=True)
    _button(surface, x0 + w - 96, 18, 78, 28, "CLOSE", size=12, hover=(hover == "settings_close"))
    _hot(game, "settings_close", x0 + w - 96, 18, 78, 28)

    # 4 balanced tabs with prominent active highlight
    tabs = (("display", "DISPLAY"), ("graphics", "GRAPHICS"), ("audio", "AUDIO"), ("gameplay", "GAME"))
    gap = 8
    tw = (cw - gap * 3) // 4
    for i, (tid, lab) in enumerate(tabs):
        tx = cx + i * (tw + gap)
        act = (tab == tid)
        hk = "settings_tab_%s" % tid
        hv = (hover == hk)
        if act:
            fill = (68, 54, 22)
            bd = GOLD
            tc = (255, 244, 200)
            _panel(surface, tx, 56, tw, 34, fill, bd, 9, 2)
            _panel(surface, tx + 10, 86, tw - 20, 3, GOLD, None, 1)
            _text(surface, lab, tx + tw // 2, 72, 12, tc, True, "mc", shadow=True)
        else:
            fill = (22, 28, 48) if not hv else (34, 44, 72)
            bd = (84, 102, 140) if not hv else (150, 174, 220)
            _panel(surface, tx, 56, tw, 34, fill, bd, 9, 1)
            _text(surface, lab, tx + tw // 2, 73, 12, TEXT_SUB, True, "mc", shadow=True)
        _hot(game, hk, tx, 56, tw, 34)
    _panel(surface, cx, 98, cw, 1, None, (70, 86, 124), 0, 1)

    if tab == "display":
        _settings_display_tab(game, surface, st, st.gfx, hover, cx, cw)
    elif tab == "audio":
        _settings_audio_tab(game, surface, st, st.audio, hover, drag, cx, cw)
    elif tab == "gameplay":
        _settings_gameplay_tab(game, surface, st, st.gfx, hover, drag, cx, cw)
    else:
        _settings_gfx_tab(game, surface, st, st.gfx, hover, drag, cx, cw,
                          getattr(game, "time", 0.0) or 0.0)

    try:
        pending_any, pending_keys = game.display_pending()
    except Exception:
        pending_any, pending_keys = (False, [])

    # Hover description tooltip box (fixed above the single unified APPLY / REVERT bar)
    bottom_anchor = 574
    desc = _SETTINGS_HOVER_DESC.get(hover, "Hover any option for details. Changes auto-save to settings.json.")
    tip_lines = _wrap(desc, 11, cw - 24)[:2]
    tip_lh = _lh(16)
    tip_h = max(40, len(tip_lines) * tip_lh + 14)
    tip_y = bottom_anchor - tip_h
    _panel(surface, cx, tip_y, cw, tip_h, (16, 22, 42), (96, 118, 166), 8, 1)
    for li, line in enumerate(tip_lines):
        _text(surface, line, cx + 12, tip_y + 7 + li * tip_lh, 11, TEXT_SUB, False, "tl", shadow=True)

    # Single fixed APPLY + REVERT bar (ONLY place registering display_apply / display_revert _hot)
    ap_y, ap_h = 582, 34
    rev_w = 104
    ap_w = cw - rev_w - 8
    hv_ap = (hover == "display_apply")
    if pending_any:
        pulse = 0.5 + 0.5 * math.sin((getattr(game, "time", 0.0) or 0.0) * 5.0)
        fill_col = _lerp((124, 82, 16), (170, 116, 24), 0.35 * pulse + (0.42 if hv_ap else 0.0))
        bd_col = _lerp((250, 204, 86), (255, 248, 208), 0.4 * pulse + (0.45 if hv_ap else 0.0))
        _panel(surface, cx, ap_y, ap_w, ap_h, fill_col, bd_col, 9, 2)
        _text(surface, "APPLY & RESTART *", cx + ap_w // 2, ap_y + ap_h // 2, 12, (255, 248, 214), True, "mc", shadow=True)
    else:
        fill_col = (26, 33, 54) if not hv_ap else (40, 50, 78)
        bd_col = (74, 88, 122) if not hv_ap else (130, 152, 198)
        txt_col = (176, 188, 212) if not hv_ap else (232, 240, 255)
        _panel(surface, cx, ap_y, ap_w, ap_h, fill_col, bd_col, 9, 1)
        _text(surface, "APPLY & RESTART", cx + ap_w // 2, ap_y + ap_h // 2, 12, txt_col, True, "mc", shadow=True)
    _hot(game, "display_apply", cx, ap_y, ap_w, ap_h)

    rev_x = cx + ap_w + 8
    _button(surface, rev_x, ap_y, rev_w, ap_h, "REVERT", active=False, disabled=(not pending_any),
            size=12, hover=(pending_any and hover == "display_revert"))
    _hot(game, "display_revert", rev_x, ap_y, rev_w, ap_h)

    # Reset Defaults button
    _button(surface, cx, 624, cw, 34, "RESET DEFAULTS", active=False, size=12,
            hover=(hover == "settings_reset"))
    _hot(game, "settings_reset", cx, 624, cw, 34)

    # footer (bottom safe-margin >= 22px inside drawer bottom y=712)
    _panel(surface, cx, 666, cw, 1, None, (70, 86, 124), 0, 1)
    _text(surface, "TAB  next tab    ENTER  apply    ESC  close    R  reset", cx + cw // 2, 682, 11,
          TEXT_SUB, False, "mc", shadow=True)


def draw_settings(game):
    sync_text_scale(game)
    """High-contrast 4-tab right-side drawer scaled cleanly by ui_scale."""
    surface = game.screen
    _draw_scaled_region(game, surface, "settings", 772, 8, 500, 704, "mr",
                        lambda buf: _draw_settings_panel(game, buf), margin=8)


# ----------------------------------------------------------------------------- inventory
def _kv_row(surface, x, y, w, label, value, size=13, vcol=(232, 230, 220)):
    _text(surface, label, x, y, size, TEXT_SUB, False, "tl")
    _text(surface, value, x + w, y, size, vcol, True, "tr")


def _screen_heading(surface, title, subtitle):
    _text(surface, title, 88, 30, 34, GOLD, True, "tl")
    _text(surface, subtitle, 90, 74, 13, (160, 170, 194), False, "tl")


def _draw_inventory_panel(game, surface, p, hover):
    dkey = getattr(game, "diff", "normal")
    _screen_heading(surface, "SATCHEL & ARMS", "Ari  ·  %s  ·  Level %d  ·  %s" % (p.cls_name, p.level, DIFF_NAMES.get(dkey, "Normal")))
    cls_i = int(p.cls) % 3
    ccol = CLASS_DATA[CLASS_IDS[cls_i]]["color"]

    # ------------------------------------------------------------------ left: character sheet
    L = (88, 100, 330, 540)
    _panel(surface, *L, fill=(11, 15, 28), border=(76, 92, 130), radius=16, width=1)
    lx = L[0] + 22
    _text(surface, "ARI", lx, 114, 24, ccol, True, "tl")
    _text(surface, p.cls_name.upper(), lx + _tw("ARI ", 24, True) + 4, 122, 13, (200, 206, 222), True, "tl")
    _text(surface, "Level %d  ·  %s" % (p.level, DIFF_NAMES.get(dkey, "Normal")), lx, 146, 13,
          (160, 170, 194), False, "tl")
    surface.blit(icon("gold", 20), (lx, 168))
    _text(surface, "%d gold" % p.gold, lx + 26, 178, 15, GOLD, True, "ml")
    _panel(surface, lx, 198, L[2] - 44, 1, None, (52, 64, 94), 0, 1)

    _text(surface, "ATTRIBUTES", lx, 206, 12, (250, 210, 132), True, "tl")
    stats = [
        ("Max Health", "%d" % int(p.max_hp)),
        ("Max Mana", "%d" % int(p.max_mp)),
        ("Max Stamina", "%d" % int(p.max_stamina)),
        ("Attack Power", "%.1f" % float(getattr(p, "attack_power", 0.0))),
        ("Defense", "%d" % int(p.defense)),
        ("Critical Hit", "%d%%  (x%.1f)" % (int(round(p.crit * 100.0)), p.crit_mult)),
        ("Attack Interval", "%.2fs" % float(getattr(p, "atk_interval", 0.4))),
    ]
    sy = 230
    for label, value in stats:
        _kv_row(surface, lx, sy, L[2] - 44, label, value, 13)
        sy += 22
    _panel(surface, lx, 386, L[2] - 44, 1, None, (52, 64, 94), 0, 1)
    _text(surface, "EQUIPMENT", lx, 394, 12, (250, 210, 132), True, "tl")
    wy = 418
    for i, (nm, lvl, icn, per) in enumerate((
            ("Weapon", p.weapon_lvl, "atk_sword", "+12% attack power per rank"),
            ("Armor", p.armor_lvl, "parry", "+2 defense per rank"))):
        ry = wy + i * 30
        _panel(surface, lx, ry, 34, 26, (18, 22, 38), (86, 100, 138), 6, 1)
        surface.blit(icon(icn, 20), (lx + 7, ry + 3))
        _text(surface, "%s  +%d" % (nm, lvl), lx + 42, ry - 1, 13, TEXT, True, "tl")
        _text(surface, per, lx + 42, ry + 13, 11, TEXT_SUB, False, "tl")
    _panel(surface, lx, 480, L[2] - 44, 1, None, (52, 64, 94), 0, 1)
    _text(surface, "RELICS & BLESSINGS", lx, 488, 12, (250, 210, 132), True, "tl")
    _kv_row(surface, lx, 512, L[2] - 44, "Relic power", "+%d%%" % int(round(p.relic_power * 100.0)), 12, GOLD)
    _kv_row(surface, lx, 530, L[2] - 44, "Relic guard", "+%d" % int(p.relic_guard), 12, GOLD)
    _kv_row(surface, lx, 548, L[2] - 44, "Relic vitality", "+%d HP" % int(p.relic_hp), 12, GOLD)

    # ------------------------------------------------------------------ centre: satchel grid
    C = (438, 100, 470, 540)
    _panel(surface, *C, fill=(11, 15, 28), border=(76, 92, 130), radius=16, width=1)
    _text(surface, "SATCHEL", 462, 114, 12, (250, 210, 132), True, "tl")
    _text(surface, "Click a consumable to use it, or a material to inspect it.", 884, 116, 11, TEXT_SUB, False, "tr")
    item_list = list(ITEMS.items())
    gx, gy, cw, ch, gap = 462, 142, 98, 98, 10
    for idx, (key, info) in enumerate(item_list):
        col, row = idx % 4, idx // 4
        cx = gx + col * (cw + gap)
        cy = gy + row * (ch + gap)
        count = int(p.inventory.get(key, 0))
        owned = count > 0
        sel = (getattr(game, "_inv_sel", None) == key)
        hk = "inv_item_" + key
        hv = (hover == hk)
        fill = (24, 30, 52) if owned else (13, 16, 28)
        if sel:
            border, bw = GOLD, 2
        elif hv and owned:
            border, bw = (130, 172, 240), 2
        elif owned:
            border, bw = (92, 108, 150), 1
        else:
            border, bw = (42, 50, 72), 1
        _panel(surface, cx, cy, cw, ch, fill, border, 10, bw)
        ic = icon(info["icon"], 42)
        surface.blit(ic, (cx + (cw - 42) // 2, cy + 10))
        if not owned:
            _shade(surface, cx + 2, cy + 2, cw - 4, ch - 4, (8, 10, 18), 118)
        _text(surface, info["name"], cx + cw // 2, cy + 62, 11, TEXT if owned else (120, 126, 142), True, "tc")
        _text(surface, "x%d" % count, cx + cw - 8, cy + ch - 7, 11, (244, 238, 220) if owned else (110, 116, 132),
              True, "br")
        if owned:
            _hot(game, hk, cx, cy, cw, ch)

    # description well
    dx, dy, dw, dh = 462, 398, 422, 144
    _panel(surface, dx, dy, dw, dh, (8, 11, 22), (58, 70, 102), 12, 1)
    sel_key = getattr(game, "_inv_sel", None)
    sinfo = ITEMS.get(sel_key) if sel_key else None
    if sinfo is not None:
        surface.blit(icon(sinfo["icon"], 46), (dx + 16, dy + 14))
        _text(surface, sinfo["name"], dx + 74, dy + 14, 19, GOLD, True, "tl")
        kind_txt = "Consumable" if sinfo["kind"] == "consumable" else "Smithing material"
        _text(surface, "%s  ·  %d gold  ·  carrying %d / %d" % (
            kind_txt, sinfo["price"], int(p.inventory.get(sel_key, 0)), sinfo["max"]),
            dx + 74, dy + 38, 11, TEXT_SUB, False, "tl")
        ty = dy + 64
        for ln in _wrap(sinfo["desc"], 14, dw - 34)[:3]:
            _text(surface, ln, dx + 18, ty, 14, (214, 220, 234), False, "tl")
            ty += _lh(19)
        if sinfo["kind"] == "consumable":
            _text(surface, "Click a quick slot on the right to bind this item for battle.", dx + 18, dy + dh - 22,
                  11, (146, 190, 236), False, "tl")
    else:
        _text(surface, "Nothing selected", dx + dw // 2, dy + 44, 16, TEXT_SUB, True, "mc")
        _text(surface, "Click a consumable to use it at once, or select one and", dx + dw // 2, dy + 74, 12,
              TEXT_SUB, False, "mc")
        _text(surface, "click a quick slot to bind it to keys 1-4.", dx + dw // 2, dy + 92, 12,
              TEXT_SUB, False, "mc")
        if getattr(game, "_inv_sel", None) and not sinfo:
            _text(surface, "(that item is no longer in the satchel)", dx + dw // 2, dy + 116, 11,
                  TEXT_SUB, False, "mc")
    cbx, cby, cbw, cbh = 577, 572, 192, 38
    _button(surface, cbx, cby, cbw, cbh, "Close  (I / Esc)", active=(hover == "inv_close"), size=14)
    _hot(game, "inv_close", cbx, cby, cbw, cbh)

    # ------------------------------------------------------------------ right: quick slots, relics, boons
    R = (928, 100, 264, 540)
    _panel(surface, *R, fill=(11, 15, 28), border=(76, 92, 130), radius=16, width=1)
    rx = R[0] + 20
    _text(surface, "QUICK SLOTS", rx, 114, 12, (250, 210, 132), True, "tl")
    _text(surface, "keys 1 - 4", R[0] + R[2] - 20, 116, 11, TEXT_SUB, False, "tr")
    for i in range(4):
        sy2 = 138 + i * 58
        qkey = p.quick[i] if i < len(p.quick) else None
        qinfo = ITEMS.get(qkey) if qkey else None
        qh = "inv_quick%d" % i
        hv = (hover == qh)
        _panel(surface, rx, sy2, R[2] - 40, 50, (22, 28, 48) if hv else (16, 20, 36),
               GOLD if hv else (70, 84, 120), 10, 2 if hv else 1)
        _panel(surface, rx + 5, sy2 + 5, 40, 40, (11, 14, 26), (60, 72, 102), 7, 1)
        if qinfo is not None:
            surface.blit(icon(qinfo["icon"], 30), (rx + 10, sy2 + 9))
            _text(surface, qinfo["name"], rx + 54, sy2 + 11, 13, TEXT, True, "tl")
            _text(surface, "carrying %d" % int(p.inventory.get(qkey, 0)), rx + 54, sy2 + 28, 11,
                  TEXT_SUB, False, "tl")
        else:
            _text(surface, "Empty", rx + 54, sy2 + 18, 13, DIM, False, "tl")
        _skill_badge(surface, rx + 3, sy2 + 3, str(i + 1), 16)
        _hot(game, qh, rx, sy2, R[2] - 40, 50)
    _panel(surface, rx, 380, R[2] - 40, 1, None, (52, 64, 94), 0, 1)
    _text(surface, "RELICS", rx, 390, 12, (250, 210, 132), True, "tl")
    owned = getattr(game, "relics", ())
    for i, (key, nm, icn, bonus) in enumerate(RELIC_INFO):
        ry3 = 412 + i * 30
        if key in owned:
            surface.blit(icon(icn, 24), (rx - 2, ry3 - 2))
            _text(surface, nm, rx + 28, ry3 + 3, 12, GOLD, True, "ml")
            _text(surface, "claimed", R[0] + R[2] - 20, ry3 + 4, 11, (124, 190, 150), False, "mr")
        else:
            surface.blit(icon("lock", 16), (rx + 3, ry3 + 2))
            _text(surface, "Sealed relic", rx + 28, ry3 + 3, 12, DIM, False, "ml")
    _panel(surface, rx, 510, R[2] - 40, 1, None, (52, 64, 94), 0, 1)
    _text(surface, "BOONS", rx, 520, 12, (250, 210, 132), True, "tl")
    perks = p.perks or {}
    if perks:
        names = []
        for k in sorted(perks.keys(), key=lambda z: PERKS.get(z, {}).get("name", z)):
            names.append("%s ×%d" % (PERKS.get(k, {}).get("name", k), int(perks[k])))
        by3 = 542
        for ln in _wrap("  ·  ".join(names), 11, R[2] - 44)[:4]:
            _text(surface, ln, rx, by3, 11, (206, 214, 230), False, "tl")
            by3 += _lh(15)
    else:
        _text(surface, "None claimed yet.", rx, 542, 11, TEXT_SUB, False, "tl")


def draw_inventory(game):
    sync_text_scale(game)
    surface = game.screen
    game.ui_hot = {}
    p = game.player
    if p is None:
        return
    hover = getattr(game, "menu_hover", "") or ""
    _veil(surface, (6, 8, 18), 84)
    _draw_scaled_region(game, surface, "inventory", 68, 22, 1144, 676, "mc",
                        lambda buf: _draw_inventory_panel(game, buf, p, hover), margin=10)


# ----------------------------------------------------------------------------- shop
def draw_shop(game):
    sync_text_scale(game)
    surface = game.screen
    game.ui_hot = {}
    p = game.player
    if p is None:
        return
    hover = getattr(game, "menu_hover", "") or ""
    _veil(surface, (6, 8, 18), 86)
    _screen_heading(surface, "ILYA'S PROVISIONS",
                    "Ilya the Peddler  —  \"Everything a pilgrim needs, and a few things they merely want.\"")

    W = (88, 100, 760, 540)
    _panel(surface, *W, fill=(11, 15, 28), border=(76, 92, 130), radius=16, width=1)
    _text(surface, "WARES", 110, 114, 12, (250, 210, 132), True, "tl")
    _text(surface, "Press 1 - 5 or click a row to buy", 826, 116, 11, TEXT_SUB, False, "tr")
    for i, key in enumerate(SHOP_STOCK):
        info = ITEMS[key]
        rx, ry, rw, rh = 108, 140 + i * 92, 720, 84
        have = int(p.inventory.get(key, 0))
        afford = p.gold >= info["price"]
        full = have >= info["max"]
        can = afford and not full
        hk = "shop%d" % i
        hv = (hover == hk)
        anim = getattr(game, "ui_anim", {}).get(hk)
        sx_off = 0
        bd_col = GOLD if hv else (78, 94, 134)
        bg_col = (21, 27, 48) if hv else (15, 19, 34)
        bd_w = 2 if hv else 1
        if anim is not None:
            akind, at, adur = anim
            k = max(0.0, min(1.0, at / max(0.01, adur)))
            if akind == "err":
                sx_off = int(math.sin(k * 28.0) * 6.0 * k)
                bd_col = (240, 96, 88)
                bg_col = (44, 18, 22)
                bd_w = 2
            else:
                bd_col = (128, 240, 214) if k > 0.45 else GOLD
                bg_col = (24, 42, 48)
                bd_w = 3
        rx += sx_off
        _panel(surface, rx, ry, rw, rh, bg_col, bd_col, 12, bd_w)
        _panel(surface, rx + 14, ry + 28, 28, 28, (34, 29, 20), GOLD_D, 6, 1)
        _text(surface, str(i + 1), rx + 28, ry + 42, 14, GOLD, True, "mc")
        surface.blit(icon(info["icon"], 46), (rx + 52, ry + 19))
        _text(surface, info["name"], rx + 110, ry + 11, 18, TEXT if can else (196, 198, 206), True, "tl")
        _text(surface, info["desc"], rx + 110, ry + 36, 12, (156, 166, 190), False, "tl")
        _text(surface, "Owned  %d / %d" % (have, info["max"]), rx + 110, ry + 58, 11,
              (130, 196, 152) if can else (150, 130, 120), False, "tl")
        price = info["price"]
        pcol = GOLD if afford else (236, 104, 92)
        _text(surface, str(price), rx + rw - 16, ry + 42, 19, pcol, True, "mr")
        pw = _tw(str(price), 19, True)
        surface.blit(icon("gold", 18), (rx + rw - 24 - pw - 18, ry + 33))
        if full:
            _text(surface, "Satchel full", rx + rw - 16, ry + 64, 11, (255, 150, 120), False, "mr")
        elif afford:
            _text(surface, "Click to buy", rx + rw - 16, ry + 64, 11, (140, 190, 152), False, "mr")
        else:
            _text(surface, "Need %d more gold" % (price - p.gold), rx + rw - 16, ry + 64, 11, (236, 118, 104),
                  False, "mr")
        _hot(game, hk, rx, ry, rw, rh)
    # Floating "-XX gold" feedback popups
    for txt, t, dur, fidx in getattr(game, "ui_gold_fx", ()):
        prog = 1.0 - max(0.0, min(1.0, t / max(0.01, dur)))
        fy = 152 + fidx * 92 - int(prog * 24)
        _text(surface, txt, 816, fy, 13, (255, 196, 112), True, "mr")

    P = (868, 100, 324, 540)
    _panel(surface, *P, fill=(11, 15, 28), border=(76, 92, 130), radius=16, width=1)
    px = P[0] + 22
    _text(surface, "YOUR PURSE", px, 114, 12, (250, 210, 132), True, "tl")
    surface.blit(icon("gold", 28), (px, 140))
    _text(surface, "%d" % int(p.gold), px + 38, 155, 28, GOLD, True, "ml")
    _text(surface, "gold", P[0] + P[2] - 22, 158, 12, TEXT_SUB, False, "mr")
    _panel(surface, px, 188, P[2] - 44, 1, None, (52, 64, 94), 0, 1)
    _text(surface, "SATCHEL", px, 200, 12, (250, 210, 132), True, "tl")
    for i, (key, info) in enumerate(ITEMS.items()):
        ry = 226 + i * 24
        count = int(p.inventory.get(key, 0))
        surface.blit(icon(info["icon"], 18), (px, ry - 2))
        _text(surface, info["name"], px + 26, ry, 12, (200, 206, 220) if count > 0 else DIM, False, "tl")
        _text(surface, "×%d" % count, P[0] + P[2] - 22, ry, 12, (232, 230, 220) if count > 0 else (104, 110, 128),
              True, "tr")
    _panel(surface, px, 400, P[2] - 44, 1, None, (52, 64, 94), 0, 1)
    _text(surface, "PEDDLER'S NOTES", px, 412, 12, (250, 210, 132), True, "tl")
    notes = ("Potions act at once. Open your satchel (I) to bind favourites to quick slots 1-4.  "
             "Dorn the smith turns iron, embers and crystals into lasting strength.")
    ny = 436
    for ln in _wrap(notes, 11, P[2] - 44)[:7]:
        _text(surface, ln, px, ny, 11, TEXT_SUB, False, "tl")
        ny += 16
    lvx, lvy, lvw, lvh = px, 588, P[2] - 44, 40
    _button(surface, lvx, lvy, lvw, lvh, "Leave  (Esc)", active=(hover == "shop_leave"), size=15)
    _hot(game, "shop_leave", lvx, lvy, lvw, lvh)


# ----------------------------------------------------------------------------- blacksmith
def _smith_requirement(surface, x, y, w, icn, label, need, have):
    ok = have >= need
    dim = need <= 0
    surface.blit(icon(icn, 20), (x, y - 2))
    _text(surface, label, x + 28, y, 13, (206, 212, 226) if not dim else (150, 158, 178), False, "ml")
    txt = "need %d   (have %d)" % (need, have)
    _text(surface, txt, x + w, y, 12, (132, 196, 154) if ok else (244, 110, 98), True, "mr")


def _smith_card(surface, game, x, y, w, h, kind, hotkey, label, icn, hover):
    p = game.player
    lvl = p.weapon_lvl if kind == "weapon" else p.armor_lvl
    cost = game.smith_cost(kind)
    can = game.can_upgrade(kind)
    hv = (hover == hotkey)
    card_col = (250, 198, 110) if kind == "weapon" else (140, 186, 244)
    anim = getattr(game, "ui_anim", {}).get(hotkey)
    bd_col = (188, 164, 112) if hv else (88, 102, 140)
    bg_col = (20, 25, 46) if hv else (15, 19, 35)
    bd_w = 2 if hv else 1
    if anim is not None:
        akind, at, adur = anim
        k = max(0.0, min(1.0, at / max(0.01, adur)))
        if akind == "err":
            x += int(math.sin(k * 28.0) * 6.0 * k)
            bd_col = (240, 96, 88)
            bd_w = 3
        else:
            bd_col = (128, 242, 214) if k > 0.5 else GOLD
            bg_col = (24, 34, 52)
            bd_w = 3
    _panel(surface, x, y, w, h, bg_col, bd_col, 16, bd_w)
    _panel(surface, x + 30, y, w - 60, 3, card_col, None, 2)
    _text(surface, label, x + w // 2, y + 18, 24, card_col, True, "tc")
    if icn is not None:
        surface.blit(icon(icn, 64), (x + w // 2 - 32, y + 50))
    _text(surface, "Forged Rank   +%d  /  10" % lvl, x + w // 2, y + 124, 16, TEXT, True, "tc")
    if kind == "weapon":
        now = "+%d%% attack power" % (12 * lvl)
        nxt = "+%d%% attack power" % (12 * (lvl + 1)) if lvl < 10 else "Masterwork"
        extra = "Charged heavy strikes also benefit."
    else:
        now = "+%d defense" % (2 * lvl)
        nxt = "+%d defense" % (2 * (lvl + 1)) if lvl < 10 else "Masterwork"
        extra = "Every rank softens blows from every foe."
    _text(surface, "Now:  " + now, x + w // 2, y + 150, 13, (200, 208, 226), False, "tc")
    _text(surface, "Next:  " + nxt, x + w // 2, y + 170, 13, (150, 196, 240), False, "tc")
    _text(surface, extra, x + w // 2, y + 188, 11, TEXT_SUB, False, "tc")
    _panel(surface, x + 34, y + 210, w - 68, 1, None, (52, 64, 94), 0, 1)
    _text(surface, "UPGRADE COST", x + 50, y + 222, 12, (250, 210, 132), True, "tl")
    if cost is None:
        _text(surface, "Masterwork rank reached — nothing finer can be forged.", x + w // 2, y + 280, 14,
              GOLD, True, "mc")
    else:
        rows = (
            ("gold", "Gold", cost["gold"], int(p.gold)),
            ("mat_iron", "Iron Ingot", cost["iron"], int(p.inventory.get("iron", 0))),
            ("mat_ember", "Ember Shard", cost["ember"], int(p.inventory.get("ember", 0))),
            ("mat_crystal", "Crystal Shard", cost["crystal"], int(p.inventory.get("crystal", 0))),
        )
        ry = y + 250
        for icn2, nm, need, have in rows:
            _smith_requirement(surface, x + 54, ry, w - 108, icn2, nm, need, have)
            ry += 25
    bx, by, bw, bh = x + 86, y + h - 58, w - 172, 42
    keynum = "1" if kind == "weapon" else "2"
    _confirm = (getattr(game, "_smith_confirm", None) == kind)
    _blabel = ("Confirm Upgrade [%s]" % keynum) if _confirm else ("%s  [%s]" % (("Forge Weapon" if kind == "weapon" else "Temper Armor"), keynum))
    _button(surface, bx, by, bw, bh, _blabel,
            active=can, disabled=not can, size=16, hover=hv)
    _hot(game, hotkey, bx, by, bw, bh)


def draw_blacksmith(game):
    sync_text_scale(game)
    surface = game.screen
    game.ui_hot = {}
    p = game.player
    if p is None:
        return
    hover = getattr(game, "menu_hover", "") or ""
    _veil(surface, (7, 8, 16), 88)
    _screen_heading(surface, "DORN'S FORGE",
                    "Dorn the Smith  —  \"Bring me iron, ember and crystal, and I'll wake what sleeps in your steel.\"")
    _smith_card(surface, game, 128, 100, 500, 400, "weapon", "smith_weapon", "WEAPON", "atk_sword", hover)
    _smith_card(surface, game, 652, 100, 500, 400, "armor", "smith_armor", "ARMOR", "parry", hover)

    B = (128, 520, 1024, 120)
    _panel(surface, *B, fill=(11, 15, 28), border=(76, 92, 130), radius=16, width=1)
    _text(surface, "YOUR MATERIALS", 150, 534, 12, (250, 210, 132), True, "tl")
    mats = (("gold", "%d" % int(p.gold)), ("mat_iron", "%d" % int(p.inventory.get("iron", 0))),
            ("mat_ember", "%d" % int(p.inventory.get("ember", 0))),
            ("mat_crystal", "%d" % int(p.inventory.get("crystal", 0))))
    for i, (icn, txt) in enumerate(mats):
        cx = 150 + i * 116
        _panel(surface, cx, 558, 104, 52, (16, 20, 36), (70, 84, 120), 10, 1)
        surface.blit(icon(icn, 26), (cx + 10, 571))
        _text(surface, txt, cx + 44, 584, 18, GOLD if i == 0 else (232, 230, 220), True, "ml")
    _text(surface, "SMITH'S COUNSEL", 646, 534, 12, (250, 210, 132), True, "tl")
    ny = 556
    for ln in _wrap("Each rank is permanent and restores 20% health and mana. Materials drop from elites, chests and caches.", 11, 286)[:4]:
        _text(surface, ln, 646, ny, 11, TEXT_SUB, False, "tl")
        ny += _lh(15)
    lvx, lvy, lvw, lvh = 958, 560, 172, 46
    _button(surface, lvx, lvy, lvw, lvh, "Leave  (Esc)", active=(hover == "smith_leave"), size=15)
    _hot(game, "smith_leave", lvx, lvy, lvw, lvh)


# ----------------------------------------------------------------------------- waystone travel
_TRAVEL_MAPS = {}


def _travel_map(world):
    mw, mh = world_map_size(world)
    key = (id(world), mw, mh, int(getattr(world, "map_v", 0) or 0))
    entry = _TRAVEL_MAPS.get(key)
    if entry is None:
        try:
            big = _render_mini_surface(world, 396, 297)
        except Exception:
            big = None
        if len(_TRAVEL_MAPS) > 4:
            _TRAVEL_MAPS.clear()
        entry = {"base": big}
        _TRAVEL_MAPS[key] = entry
    return entry.get("base")


def draw_travel(game):
    sync_text_scale(game)
    surface = game.screen
    game.ui_hot = {}
    p = game.player
    if p is None:
        return
    hover = getattr(game, "menu_hover", "") or ""
    _veil(surface, (6, 8, 18), 88)
    frm = getattr(game, "travel_from", None)
    sub = "The old stones remember every place you have awakened."
    if frm is not None:
        sub = "Current waystone: %s.  Choose where the old road should carry you." % getattr(frm, "name", "waystone")
    _screen_heading(surface, "WAYSTONE NETWORK", sub)

    L = (88, 100, 440, 540)
    _panel(surface, *L, fill=(11, 15, 28), border=(76, 92, 130), radius=16, width=1)
    _text(surface, "THE CITADEL", 110, 114, 12, (250, 210, 132), True, "tl")
    mx, my, mw, mh = 110, 138, 396, 297
    big = _travel_map(game.world)
    if big is not None:
        surface.blit(big, (mx, my))
    else:
        _panel(surface, mx, my, mw, mh, (14, 18, 32), (60, 74, 106), 6, 1)
    _panel(surface, mx, my, mw, mh, None, (96, 112, 150), 5, 1)
    dests = game._travel_destinations()
    _mw, _mh, _ox, _oy, _dw, _dh = _mini_fit(game.world, mw, mh)
    for i, ws in enumerate(dests[:9]):
        wx = mx + _ox + int((ws.x / float(_mw * TILE)) * _dw)
        wy = my + _oy + int((ws.y / float(_mh * TILE)) * _dh)
        is_cur = frm is not None and getattr(frm, "id", None) == ws.id
        col = GOLD if is_cur else (132, 214, 250)
        pygame.draw.circle(surface, (24, 30, 48), (wx, wy), 12)
        pygame.draw.circle(surface, col, (wx, wy), 10)
        _text(surface, str(i + 1), wx, wy, 11, DARKTXT, True, "mc", shadow=False)
    _kv_row(surface, 110, 452, 396, "Waystones attuned",
            "%d / %d" % (len(getattr(game, "waystones_unlocked", ())), max(1, len(getattr(game, "waystones", ())))),
            13, GOLD)
    pygame.draw.circle(surface, (132, 214, 250), (118, 490), 6)
    _text(surface, "Attuned waystone", 130, 490, 12, (170, 180, 202), False, "ml")
    pygame.draw.circle(surface, GOLD, (300, 490), 6)
    _text(surface, "Current location", 312, 490, 12, (170, 180, 202), False, "ml")
    _panel(surface, 110, 508, 396, 1, None, (52, 64, 94), 0, 1)
    ny = 520
    for ln in _wrap("Waystones are bound to one another across the citadel. Step onto any stone you have awakened and the old road opens before you.", 12, 396)[:5]:
        _text(surface, ln, 110, ny, 12, TEXT_SUB, False, "tl")
        ny += _lh(16)

    R = (548, 100, 644, 540)
    _panel(surface, *R, fill=(11, 15, 28), border=(76, 92, 130), radius=16, width=1)
    _text(surface, "DESTINATIONS", 572, 114, 12, (250, 210, 132), True, "tl")
    _text(surface, "Press 1 - 9 or click a waystone", 1152, 116, 11, TEXT_SUB, False, "tr")
    if not dests:
        _text(surface, "No waystones have been attuned yet.", 870, 300, 15, DIM, False, "mc")
    for i, ws in enumerate(dests[:9]):
        rx, ry, rw, rh = 568, 142 + i * 70, 604, 62
        hk1 = "travel_slot%d" % i
        hk2 = "travel_" + str(getattr(ws, "id", i))
        hv = (hover == hk1) or (hover == hk2)
        is_cur = frm is not None and getattr(frm, "id", None) == getattr(ws, "id", None)
        fill = (21, 27, 48) if hv else ((26, 25, 20) if is_cur else (15, 19, 34))
        border = GOLD if hv else ((160, 140, 92) if is_cur else (78, 94, 134))
        _panel(surface, rx, ry, rw, rh, fill, border, 12, 2 if hv else 1)
        _panel(surface, rx + 14, ry + 16, 30, 30, (30, 26, 18), GOLD_D, 7, 1)
        _text(surface, str(i + 1), rx + 29, ry + 31, 15, GOLD, True, "mc")
        surface.blit(icon("waystone", 36), (rx + 54, ry + 13))
        _text(surface, ws.name, rx + 102, ry + 11, 18, TEXT, True, "tl")
        zname = ZONE_NAMES.get(getattr(ws, "zone", -1), "Unknown reaches")
        _text(surface, zname, rx + 102, ry + 36, 12, TEXT_SUB, False, "tl")
        if is_cur:
            _text(surface, "YOU ARE HERE", rx + rw - 18, ry + 31, 12, GOLD, True, "mr")
        else:
            _text(surface, "Travel  ▸", rx + rw - 18, ry + 31, 13, (146, 206, 250), True, "mr")
        _hot(game, hk1, rx, ry, rw, rh)
        _hot(game, hk2, rx, ry, rw, rh)
    if len(dests) > 1:
        _text(surface, "Travel is instantaneous. Campfires heal and save; shrines bless; chests hide iron, embers and crystal.",
              570, 538, 11, TEXT_SUB, False, "tl")
    lvx, lvy, lvw, lvh = 568, 582, 220, 42
    _button(surface, lvx, lvy, lvw, lvh, "Leave  (Esc)", active=(hover == "travel_leave"), size=15)
    _hot(game, "travel_leave", lvx, lvy, lvw, lvh)


# ----------------------------------------------------------------------------- death
def draw_death(game):
    sync_text_scale(game)
    surface = game.screen
    game.ui_hot = {}
    t = float(getattr(game, "death_t", 0.0) or 0.0)
    af = _clamp(t / 0.9)
    _veil(surface, (16, 4, 9), 184)
    v = _vignette()
    if v is not None:
        surface.blit(v, (0, 0))
    p = game.player
    a = int(255 * _clamp((t - 0.15) / 0.7))
    _text(surface, "YOU HAVE FALLEN", SCREEN_W // 2, 128, 58, (232, 86, 82), True, "tc", alpha=a)
    _text(surface, "The citadel remembers.  Ari's thread is not yet cut.", SCREEN_W // 2, 204, 16,
          (212, 190, 184), False, "tc", alpha=a)
    pa = _clamp((t - 0.45) / 0.6)
    if pa > 0.05:
        px, py, pw, ph = 392, 250, 496, 170
        _shade(surface, px, py, pw, ph, (10, 12, 22), int(198 * pa))
        _panel(surface, px, py, pw, ph, None, (108, 86, 96), 14, 1)
        _text(surface, "WHAT THE DARK CLAIMED", px + pw // 2, py + 16, 12, (208, 170, 150), True, "tc",
              alpha=int(255 * pa))
        if p is not None:
            rows = [
                ("Class & Level", "%s  ·  Level %d" % (p.cls_name, p.level)),
                ("Relics recovered", "%d / 3" % len(getattr(game, "relics", ()))),
                ("Enemies felled", "%d" % int(getattr(game, "kills", 0))),
                ("Time survived", _fmt_time(getattr(game, "time", 0.0))),
                ("Gold carried", "%d" % int(p.gold)),
            ]
            ry = py + 44
            for label, val in rows:
                _text(surface, label, px + 34, ry, 13, TEXT_SUB, False, "tl", alpha=int(255 * pa))
                _text(surface, val, px + pw - 34, ry, 13, (232, 222, 214), True, "tr", alpha=int(255 * pa))
                ry += 23
    ca = _clamp((t - 0.85) / 0.5)
    if ca > 0.05:
        has_save = bool(getattr(game, "has_save", False))
        hover = getattr(game, "menu_hover", "") or ""
        bx1, by1, bw, bh = 388, 456, 242, 52
        bx2 = 650
        _button(surface, bx1, by1, bw, bh, "Load Last Save", active=has_save, disabled=not has_save, size=19,
                hover=(hover == "death_load" and has_save))
        _button(surface, bx2, by1, bw, bh, "Return to Title", size=19, hover=(hover == "death_title"))
        _hot(game, "death_load", bx1, by1, bw, bh)
        _hot(game, "death_title", bx2, by1, bw, bh)
        _text(surface, "ENTER / SPACE  load last save       ESC  return to title", SCREEN_W // 2, 528, 12,
              TEXT_SUB, False, "tc", alpha=int(255 * ca))
        if not has_save:
            _text(surface, "No campfire checkpoint was recorded — the road returns you to the title.",
                  SCREEN_W // 2, 552, 12, (212, 152, 124), False, "tc", alpha=int(255 * ca))
    _text(surface, "\"Even hollowed things were loved once.\"", SCREEN_W // 2, 616, 14, TEXT_SUB,
          False, "tc", alpha=a)


# ----------------------------------------------------------------------------- victory
def draw_victory(game):
    sync_text_scale(game)
    surface = game.screen
    game.ui_hot = {}
    t = float(getattr(game, "ending_t", 0.0) or 0.0)
    p = game.player
    hover = getattr(game, "menu_hover", "") or ""
    af = _clamp(t / 1.1)
    _veil(surface, (10, 9, 12), 168)
    glow = soft_glow(260, (250, 214, 138))
    if glow is not None and af > 0.1:
        surface.blit(glow, (SCREEN_W // 2 - 260, -160))
    a = int(255 * _clamp(t / 1.0))
    _text(surface, "THE HOLLOW KING IS SILENCED", SCREEN_W // 2, 36, 44, GOLD, True, "tc", alpha=a)
    _text(surface, "The echoes of Memorias fade into a quiet, golden morning.", SCREEN_W // 2, 96, 16,
          (220, 204, 170), False, "tc", alpha=a)
    b = int(255 * _clamp((t - 0.5) / 1.0))
    story = getattr(game, "_victory_text", None)
    if story is None:
        story = [
            "Vael's crown lies shattered on the sanctuary floor, and for the first time in an age the citadel exhales. The three relics dim in Ari's pack, their long argument finally settled.",
            "Kael kneels beside the empty throne, then rises lighter than he has stood in years. Beyond the broken gate, the waystones hum one note together: a road home, and every road after it.",
        ]
        try:
            game._victory_text = story
        except Exception:
            pass
    sy = 132
    for para in story:
        for ln in _wrap(para, 15, 820)[:3]:
            _text(surface, ln, SCREEN_W // 2, sy, 15, (206, 208, 216), False, "tc", alpha=b)
            sy += 21
        sy += 6
    owned = getattr(game, "relics", ())
    for i, (key, nm, icn, bonus) in enumerate(RELIC_INFO):
        rx = SCREEN_W // 2 - 118 + i * 90
        _shade(surface, rx, 236, 62, 62, (22, 20, 18), int(212 * af))
        _panel(surface, rx, 236, 62, 62, None, GOLD_D if key in owned else (70, 70, 80), 14, 2 if key in owned else 1)
        surface.blit(icon(icn if key in owned else "lock", 36), (rx + 13, 249))
    # chronicle panel
    pa = _clamp((t - 0.9) / 0.8)
    if pa > 0.05 and p is not None:
        px, py, pw, ph = 390, 314, 500, 182
        _shade(surface, px, py, pw, ph, (12, 13, 24), int(214 * pa))
        _panel(surface, px, py, pw, ph, None, (148, 126, 82), 14, 1)
        _text(surface, "CHRONICLE OF THE FINAL PILGRIMAGE", px + pw // 2, py + 14, 11, (222, 196, 140), True,
              "tc", alpha=int(255 * pa))
        dkey = getattr(game, "diff", "normal")
        rows = [
            ("Class & Level", "%s  ·  Level %d" % (p.cls_name, p.level)),
            ("Difficulty", DIFF_NAMES.get(dkey, "Normal")),
            ("Time on the pilgrimage", _fmt_time(getattr(game, "time", 0.0))),
            ("Enemies felled", "%d" % int(getattr(game, "kills", 0))),
            ("Waystones attuned", "%d / %d" % (len(getattr(game, "waystones_unlocked", ())),
                                                max(1, len(getattr(game, "waystones", ()))))),
            ("Relics returned", "%d / 3" % len(owned)),
        ]
        ry = py + 40
        for label, val in rows:
            _text(surface, label, px + 34, ry, 13, (160, 166, 186), False, "tl", alpha=int(255 * pa))
            _text(surface, val, px + pw - 34, ry, 13, (238, 232, 220), True, "tr", alpha=int(255 * pa))
            ry += 22
    ca = _clamp((t - 1.4) / 0.6)
    if ca > 0.05:
        bx, by, bw, bh = SCREEN_W // 2 - 150, 522, 300, 50
        _button(surface, bx, by, bw, bh, "Continue Exploring", active=True, size=19,
                hover=(hover == "victory_continue"))
        _hot(game, "victory_continue", bx, by, bw, bh)
        _text(surface, "ENTER / SPACE / ESC  return to the citadel", SCREEN_W // 2, 588, 12, TEXT_SUB,
              False, "tc", alpha=int(255 * ca))
    _text(surface, "Thank you for playing Memorias.", SCREEN_W // 2, 650, 15, (222, 200, 156), True, "tc",
          alpha=int(255 * _clamp((t - 1.8) / 0.8)))
    _text(surface, VERSION, SCREEN_W // 2, 688, 11, DIM, False, "tc", alpha=int(255 * _clamp((t - 1.8) / 0.8)))


def draw_hud(game):
    """Contract alias for the in-game HUD painter (same as draw_play_hud)."""
    draw_play_hud(game)


# ==== END OF UI ====


def draw_reticle(game):
    """Crisp Memorias pixel reticle + optional faint aim/charge guide line."""
    surface = game.screen
    gfx = getattr(game, "settings", None).gfx if getattr(game, "settings", None) is not None else {}
    raw = pygame.mouse.get_pos()
    mx, my = game.map_mouse(raw) if hasattr(game, "map_mouse") else raw
    sw, sh = surface.get_size()
    if sw > 0 and sh > 0:
        mx = max(0, min(sw - 1, int(mx)))
        my = max(0, min(sh - 1, int(my)))
    col_key = gfx.get("cursor_color", "ivory")
    sz_key = gfx.get("cursor_size", "standard")
    col_map = {"ivory": (244, 240, 224), "gold": (250, 224, 140), "cyan": (116, 232, 224)}
    col = col_map.get(col_key, (244, 240, 224))
    r = {"small": 6, "standard": 9, "large": 13}.get(sz_key, 9)
    gap = max(2, r // 3)

    # Slight color shift when hovering an enemy in range
    wx, wy = game.camera.to_world((mx, my))
    on_enemy = False
    for e in getattr(game, "enemies", ()):
        if getattr(e, "alive", False) and math.hypot(e.x - wx, (e.y - 16.0) - wy) <= max(26.0, getattr(e, "radius", 16.0) + 12.0):
            on_enemy = True
            break
    if on_enemy:
        col = (255, 128, 104)

    # Optional faint aim/charge guide line from Ari's weapon center (y - 16)
    p = getattr(game, "player", None)
    if p is not None and getattr(p, "alive", False) and gfx.get("aim_guide", True):
        px, py = game.camera.to_screen(p.x, p.y - 16.0)
        dx, dy = mx - px, my - py
        dist = math.hypot(dx, dy)
        if dist > 26.0:
            steps = 8 if not getattr(p, "charging", False) else 12
            alpha_col = (col[0], col[1], col[2])
            for i in range(1, steps):
                t = i / float(steps)
                gx = int(px + dx * t)
                gy = int(py + dy * t)
                dot_r = 2 if getattr(p, "charging", False) else 1
                pygame.draw.circle(surface, alpha_col, (gx, gy), dot_r)

    # Crisp dark-outlined pixel crosshair
    dk = (14, 16, 24)
    # Outline
    pygame.draw.line(surface, dk, (mx - r - 1, my), (mx - gap + 1, my), 3)
    pygame.draw.line(surface, dk, (mx + gap - 1, my), (mx + r + 1, my), 3)
    pygame.draw.line(surface, dk, (mx, my - r - 1), (mx, my - gap + 1), 3)
    pygame.draw.line(surface, dk, (mx, my + gap - 1), (mx, my + r + 1), 3)
    # Foreground pixel ticks
    pygame.draw.line(surface, col, (mx - r, my), (mx - gap, my), 1)
    pygame.draw.line(surface, col, (mx + gap, my), (mx + r, my), 1)
    pygame.draw.line(surface, col, (mx, my - r), (mx, my - gap), 1)
    pygame.draw.line(surface, col, (mx, my + gap), (mx, my + r), 1)
    # Center pixel dot
    surface.set_at((int(mx), int(my)), dk)
    pygame.draw.rect(surface, col, (int(mx) - 1, int(my) - 1, 2, 2))


# ----------------------------------------------------------------------------- loading overlay (DS1/DS3 style)
LOADING_ENTRIES = [
    {
        "icon": "stamina",
        "name_en": "Emerald Sigil of Vigor",
        "name_vi": "Ấn Lục Bảo Bền Bỉ",
        "category_en": "COMBAT",
        "category_vi": "CHIẾN ĐẤU",
        "text_en": "Every swing, parry, and dash draws from Stamina. Lower your guard between exchanges to let it recover swiftly.",
        "text_vi": "Mỗi đòn đánh, đỡ đòn và cú né đều tiêu hao Thể lực. Hạ thế thủ giữa các nhịp giao tranh để hồi phục nhanh hơn.",
    },
    {
        "icon": "heavy",
        "name_en": "Cracked Greatsword Rune",
        "name_vi": "Cổ Tự Trọng Kiếm",
        "category_en": "TECHNIQUE",
        "category_vi": "KỸ THUẬT",
        "text_en": "Hold the Left Mouse Button to charge a Heavy Attack. A fully charged blow staggers armored foes and cleaves shields.",
        "text_vi": "Giữ chuột trái để tích lực Đòn Đánh Nặng. Cú chém đủ lực có thể phá vỡ thế thủ và làm choáng kẻ địch giáp nặng.",
    },
    {
        "icon": "dash",
        "name_en": "Ashen Step Charm",
        "name_vi": "Bùa Bộ Pháp Tro Tàn",
        "category_en": "EVASION",
        "category_vi": "NÉ TRÁNH",
        "text_en": "Press Space to dash through danger. The opening moments grant brief invulnerability frames—time it into the strike.",
        "text_vi": "Nhấn Space để lướt xuyên qua nguy hiểm. Khoảnh khắc đầu của cú né có i-frames miễn sát thương—hãy canh đúng nhịp đòn.",
    },
    {
        "icon": "parry",
        "name_en": "Iron Buckler Crest",
        "name_vi": "Huy Hiệu Khiên Sắt",
        "category_en": "DEFENSE",
        "category_vi": "PHÒNG THỦ",
        "text_en": "Tap Right Mouse Button as an enemy blow lands to perform a timed parry, turning lethal force back upon your foe.",
        "text_vi": "Nhấp chuột phải đúng lúc đòn địch giáng xuống để phản đòn (parry), hóa giải sát thương chí mạng và mở ra cơ hội phản công.",
    },
    {
        "icon": "save",
        "name_en": "Kindled Bonfire",
        "name_vi": "Đống Lửa Trại Bùng Cháy",
        "category_en": "SANCTUARY",
        "category_vi": "THÁNH ĐỊA",
        "text_en": "Resting at a bonfire restores your body and binds your journey. Yet its warmth also stirs ordinary foes in nearby lands.",
        "text_vi": "Nghỉ ngơi bên lửa trại giúp hồi phục toàn diện và lưu hành trình. Nhưng hơi ấm ấy cũng đánh thức quái thường ở vùng lân cận.",
    },
    {
        "icon": "potion_hp",
        "name_en": "Crimson Flask",
        "name_vi": "Bình Huyết Lệ",
        "category_en": "PROVISION",
        "category_vi": "VẬT PHẨM",
        "text_en": "A warm draft sealed in dark glass. Drink wisely during a lull in battle, for greed is often punished more sharply than fear.",
        "text_vi": "Thứ dược tửu ấm áp niêm phong trong bình thủy tinh sẫm. Hãy uống khi giao tranh tạm lắng, vì sự tham lam thường phải trả giá đắt.",
    },
    {
        "icon": "relic_ash",
        "name_en": "Relic of Ash",
        "name_vi": "Thánh Tích Tro Tàn",
        "category_en": "RELIC",
        "category_vi": "THÁNH TÍCH",
        "text_en": "Recovered from the Sunken Courtyard. Even cold, its cinder hums with the memory of the citadel before the long silence.",
        "text_vi": "Thu hồi từ Sân Chìm. Dù đã nguội lạnh, tàn tro vẫn ngân vang ký ức của tòa thành cổ trước khi chìm vào tĩnh lặng.",
    },
    {
        "icon": "relic_thorn",
        "name_en": "Thornheart",
        "name_vi": "Tâm Gai",
        "category_en": "RELIC",
        "category_vi": "THÁNH TÍCH",
        "text_en": "Born amid the Library of Thorns. Scholars swore its roots drink ink and whisper forgotten oaths to those who linger too long.",
        "text_vi": "Kết tinh nơi Thư Viện Gai. Học giả xưa tin rằng rễ của nó hút mực và thì thầm những lời thề đã lãng quên.",
    },
    {
        "icon": "relic_tide",
        "name_en": "Tideglass",
        "name_vi": "Thủy Kính Triều",
        "category_en": "RELIC",
        "category_vi": "THÁNH TÍCH",
        "text_en": "Hidden in the grotto beneath the falls. Together with Ash and Thorn, it breaks the ancient seal upon the Grand Sanctuary.",
        "text_vi": "Ẩn sâu trong hang dưới thác nước. Hợp cùng Tro và Gai, nó sẽ phá vỡ phong ấn cổ trên Đại Thánh Đường.",
    },
    {
        "icon": "waystone",
        "name_en": "Attuned Waystone",
        "name_vi": "Đá Dẫn Lối Đồng Điệu",
        "category_en": "WORLD",
        "category_vi": "THẾ GIỚI",
        "text_en": "Cyan lanterns burn near ancient tombs and waystones. Attune each monolith to travel swiftly across the broken realm of Memorias.",
        "text_vi": "Đèn lồng lam cháy quanh mộ cổ và đá dẫn lối. Đồng điệu từng trụ đá để dịch chuyển nhanh khắp cõi Memorias tan vỡ.",
    },
    {
        "icon": "atk_sword",
        "name_en": "Highland Frontier",
        "name_vi": "Biên Cương Highland",
        "category_en": "REALM",
        "category_vi": "VÙNG ĐẤT",
        "text_en": "Beyond the north gate lies Highland Fortress. Wind-scoured ramparts watch over the battlefield where steel never truly rusted.",
        "text_vi": "Bên kia cổng bắc là Pháo đài Highland. Tường thành lộng gió canh giữ chiến trường nơi lưỡi thép chưa từng thực sự ngủ yên.",
    },
    {
        "icon": "mat_crystal",
        "name_en": "Mirewood Spores",
        "name_vi": "Bào Tử Mirewood",
        "category_en": "REALM",
        "category_vi": "VÙNG ĐẤT",
        "text_en": "Fog clings to the drowned roots of Mirewood. Step carefully around the marshes; even the silence watches from the reeds.",
        "text_vi": "Sương mù bám chặt lấy những bộ rễ ngập nước ở Mirewood. Hãy thận trọng giữa đầm lầy—cả sự im lặng cũng đang rình rập.",
    },
    {
        "icon": "boss",
        "name_en": "Unbroken Judge",
        "name_vi": "Vị Phán Quan Bất Khuất",
        "category_en": "LORE",
        "category_vi": "TRUYỀN THUYẾT",
        "text_en": "Defeated bosses and elites do not return when you rest. In the Maniac Trial, only steel, timing, and patience endure.",
        "text_vi": "Boss và tinh anh đã gục ngã sẽ không hồi sinh khi bạn nghỉ ngơi. Trong Thử Thách Maniac, chỉ thép, nhịp độ và kiên nhẫn mới tồn tại.",
    },
    {
        "icon": "flame",
        "name_en": "Echoes of Memorias",
        "name_vi": "Tiếng Vọng Memorias",
        "category_en": "LORE",
        "category_vi": "TRUYỀN THUYẾT",
        "text_en": "Amber lanterns mark the paths of the living; purple steles preserve old words. Remember what the Hollow King sought to erase.",
        "text_vi": "Đèn lồng hổ phách đánh dấu lối đi người sống; bia đá tím lưu giữ lời xưa. Hãy ghi nhớ điều Vua Rỗng từng muốn xóa nhòa.",
    },
]

_SERIF_FONT_CACHE = {}
_LOADING_ICON_CACHE = {}
_LOADING_WRAP_CACHE = {}


def _get_serif_font(size, bold=False, italic=False):
    key = (int(size), bool(bold), bool(italic))
    f = _SERIF_FONT_CACHE.get(key)
    if f is not None:
        return f
    if not pygame.font.get_init():
        try:
            pygame.font.init()
        except Exception:
            pass
    font_candidates = (
        "georgia",
        "timesnewroman",
        "times",
        "garamond",
        "palatinolinotype",
        "palatino",
        "bookantiqua",
        "dejavuserif",
        "liberationserif",
        "notoserif",
        "serif",
    )
    matched = None
    for name in font_candidates:
        try:
            p = pygame.font.match_font(name, bold=bold, italic=italic)
            if p:
                matched = p
                break
        except Exception:
            continue
    try:
        if matched:
            f = pygame.font.Font(matched, max(10, int(size)))
        else:
            f = pygame.font.Font(None, max(10, int(size)))
            if bold:
                f.set_bold(True)
            if italic:
                f.set_italic(True)
    except Exception:
        f = pygame.font.Font(None, max(10, int(size)))
    _SERIF_FONT_CACHE[key] = f
    return f


def _get_loading_icon(icon_name, size=84):
    key = (str(icon_name), int(size))
    surf = _LOADING_ICON_CACHE.get(key)
    if surf is not None:
        return surf
    try:
        base = icon(str(icon_name), 32)
        if base is not None:
            surf = pygame.transform.scale(base, (max(8, int(size)), max(8, int(size))))
            surf = _ui_opt_alpha(surf)
    except Exception:
        surf = None
    _LOADING_ICON_CACHE[key] = surf
    return surf


def _wrap_serif_text(text, font, max_w):
    key = (text, id(font), int(max_w))
    cached = _LOADING_WRAP_CACHE.get(key)
    if cached is not None:
        return cached
    words = str(text or "").split()
    lines = []
    cur = ""
    for w in words:
        test = (cur + " " + w).strip()
        if font.size(test)[0] <= max_w or not cur:
            cur = test
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    if len(_LOADING_WRAP_CACHE) > 256:
        _LOADING_WRAP_CACHE.clear()
    _LOADING_WRAP_CACHE[key] = lines
    return lines


class LoadingScreen:
    """Dark Souls 1 / 3 inspired minimal loading screen.

    Pure Pygame, zero heavy dependencies. Supports smooth 30-60 FPS rendering
    even when a background thread is loading assets or world state.
    """

    MIN_DURATION = 0.9
    BG_DEEP = (5, 5, 7)          # #050507
    BG_FLOOR = (10, 10, 10)      # #0a0a0a
    TITLE_GOLD = (238, 224, 186)
    IVORY = (244, 241, 230)
    SILVER = (192, 196, 204)
    MUTED = (126, 124, 118)
    RULE_COL = (124, 110, 82)
    EMBER_CORE = (255, 244, 206)
    EMBER_MID = (246, 168, 62)
    EMBER_OUT = (198, 72, 22)

    def __init__(self, entries=None):
        self.entries = list(entries) if entries is not None else LOADING_ENTRIES
        self.active = False
        self.title = ""
        self.subtitle = ""
        self.kind = "default"
        self.vi = False
        self.elapsed = 0.0
        self.min_duration = self.MIN_DURATION
        self.duration = 1.15
        self.indeterminate = False
        self._ready_to_close = False
        self._fade_out_t = 0.0
        self._fade_out_dur = 0.30
        self._progress = 0.0
        self._stage = "" 
        self._entry_idx = 0
        self._last_entry_idx = -1
        self._entry_t = 0.0
        self._entry_fade_dur = 0.32
        self._pending_next = False
        self._sparks = []
        self._spark_acc = 0.0
        self._flame_t = 0.0
        self._rng = None

    def _get_rng(self):
        if self._rng is None:
            import random
            self._rng = random.Random()
        return self._rng

    @property
    def is_active(self):
        return bool(self.active)

    def start(self, title="", subtitle="", dur=1.1, kind="default", vi=False, indeterminate=False):
        rng = self._get_rng()
        self.active = True
        self.title = str(title or "")
        self.subtitle = str(subtitle or "")
        self.kind = str(kind or "default")
        self.vi = bool(vi)
        self.elapsed = 0.0
        self.min_duration = max(0.8, min(1.2, float(dur) if dur is not None else 1.0))
        self.duration = max(self.min_duration, float(dur) if dur is not None else 1.1)
        self.indeterminate = bool(indeterminate)
        self._ready_to_close = False
        self._fade_out_t = 0.0
        self._progress = 0.0
        self._stage = ""
        self._entry_t = 0.0
        self._pending_next = False
        self._sparks = []
        self._spark_acc = 0.0
        if self.entries:
            if len(self.entries) > 1 and 0 <= self._last_entry_idx < len(self.entries):
                choices = [i for i in range(len(self.entries)) if i != self._last_entry_idx]
                self._entry_idx = rng.choice(choices)
            else:
                self._entry_idx = rng.randrange(len(self.entries))
            self._last_entry_idx = self._entry_idx

    def next_entry(self):
        if not self.active or len(self.entries) <= 1:
            return
        self._entry_idx = (self._entry_idx + 1) % len(self.entries)
        self._last_entry_idx = self._entry_idx
        self._entry_t = 0.0
        self._pending_next = False

    def handle_event(self, event):
        if not self.active:
            return False
        et = event.type
        if et == pygame.KEYDOWN:
            if event.key in (pygame.K_SPACE, pygame.K_RETURN, pygame.K_KP_ENTER):
                self.next_entry()
                return True
        elif et == pygame.MOUSEBUTTONDOWN and getattr(event, "button", 1) == 1:
            self.next_entry()
            return True
        return False

    def set_progress(self, ratio, stage=""):
        try:
            self._progress = max(self._progress, min(1.0, float(ratio)))
        except Exception:
            pass
        if stage:
            self._stage = str(stage)

    def finish(self):
        self._progress = 1.0
        self._ready_to_close = True

    def cancel(self):
        """Hide immediately (used when resuming from pause)."""
        self.active = False
        self._ready_to_close = False
        self._fade_out_t = 0.0
        self._sparks.clear()

    def update(self, dt):
        if not self.active:
            return
        dt = max(0.0, min(0.08, float(dt)))
        self.elapsed += dt
        self._flame_t += dt
        self._entry_t += dt

        if not ("ANDROID_ARGUMENT" in os.environ or "ANDROID_PRIVATE" in os.environ):
            # Spawn rising embers/sparks from the bonfire sword
            rng = self._get_rng()
            self._spark_acc += dt
            while self._spark_acc >= 0.095:
                self._spark_acc -= 0.095
                self._sparks.append([
                    rng.uniform(-9.0, 9.0),      # dx from bonfire center
                    rng.uniform(-6.0, 0.0),      # dy from ash mound
                    rng.uniform(-10.0, 10.0),    # vx
                    rng.uniform(-34.0, -18.0),   # vy
                    rng.uniform(0.65, 1.35),     # max life
                    0.0,                         # age
                    1 if rng.random() < 0.55 else 2,  # pixel size
                ])
            alive = []
            for sp in self._sparks:
                sp[5] += dt
                if sp[5] < sp[4]:
                    sp[0] += sp[2] * dt + math.sin(self._flame_t * 4.0 + sp[4] * 7.0) * 6.0 * dt
                    sp[1] += sp[3] * dt
                    sp[2] *= (1.0 - 1.2 * dt)
                    alive.append(sp)
            self._sparks = alive[-24:]

        # Timed completion vs indeterminate thread completion
        if self.indeterminate:
            if self._ready_to_close and self.elapsed >= self.min_duration:
                self._fade_out_t += dt
                if self._fade_out_t >= self._fade_out_dur:
                    self.active = False
        else:
            if self.elapsed >= self.duration:
                self.active = False

    def _screen_alpha(self):
        if self.indeterminate:
            if self._fade_out_t > 0.0:
                return _clamp(1.0 - self._fade_out_t / max(0.01, self._fade_out_dur))
            return _clamp(self.elapsed / 0.22)
        p = _clamp(self.elapsed / max(0.01, self.duration))
        if p < 0.14:
            return p / 0.14
        if p > 0.80:
            return (1.0 - p) / 0.20
        return 1.0

    def _entry_alpha(self):
        return _clamp(self._entry_t / max(0.01, self._entry_fade_dur))

    def _draw_bonfire_sword(self, surface, cx, cy, alpha_f):
        """Pixel-crisp flickering Bonfire sword planted in ash mound with rising sparks."""
        # Frame-by-frame flicker (10 fps stepping for authentic DS pixel fire feel)
        frame = int(self._flame_t * 10.0) % 4
        flick_a = (-1, 1, 0, 2)[frame]
        flick_b = (1, -1, 1, 0)[frame]
        a = int(255 * alpha_f)

        # Warm ambient glow halo behind flame
        halo_r = 28 + (frame % 2) * 3
        halo = pygame.Surface((halo_r * 2, halo_r * 2), pygame.SRCALPHA)
        for step in (3, 2, 1):
            rr = int(halo_r * step / 3.0)
            ga = int((14 if step == 3 else (22 if step == 2 else 34)) * alpha_f)
            pygame.draw.circle(halo, (240, 128, 36, ga), (halo_r, halo_r), rr)
        surface.blit(halo, (cx - halo_r, cy - 10 - halo_r))

        # Ash mound & glowing coals
        pygame.draw.ellipse(surface, (42, 38, 36, a), (cx - 18, cy + 4, 36, 11))
        pygame.draw.ellipse(surface, (28, 25, 24, a), (cx - 14, cy + 5, 28, 8))
        for ox, oy, col in (
            (-8, 8, (186, 68, 24)),
            (-2, 10, (242, 146, 48)),
            (5, 9, (224, 102, 32)),
            (10, 8, (164, 58, 20)),
            (0, 7, (255, 214, 102)),
        ):
            ea = int((150 + 60 * math.sin(self._flame_t * 7.0 + ox)) * alpha_f)
            pygame.draw.rect(surface, (col[0], col[1], col[2], max(0, min(255, ea))), (cx + ox, cy + oy, 3, 2))

        # Coiled sword planted slightly angled into the ash
        blade_col = (146, 148, 154, a)
        blade_hi = (206, 208, 214, a)
        grip_col = (84, 70, 56, a)
        # Blade (slight tilt)
        pygame.draw.line(surface, blade_col, (cx - 1, cy + 6), (cx + 4, cy - 22), 3)
        pygame.draw.line(surface, blade_hi, (cx, cy + 5), (cx + 4, cy - 21), 1)
        # Guard
        pygame.draw.line(surface, (164, 148, 118, a), (cx - 1, cy - 20), (cx + 9, cy - 17), 2)
        # Handle & pommel
        pygame.draw.line(surface, grip_col, (cx + 4, cy - 20), (cx + 6, cy - 28), 2)
        pygame.draw.circle(surface, (164, 148, 118, a), (cx + 6, cy - 29), 2)

        # Frame-by-frame layered flame around the blade base
        outer_pts = [
            (cx - 1 + flick_a, cy - 14 + flick_b),
            (cx + 8, cy - 4),
            (cx + 10 - flick_b, cy + 6),
            (cx - 9, cy + 6),
            (cx - 11 + flick_b, cy - 3),
        ]
        pygame.draw.polygon(surface, (self.EMBER_OUT[0], self.EMBER_OUT[1], self.EMBER_OUT[2], int(210 * alpha_f)), outer_pts)

        mid_pts = [
            (cx + flick_b, cy - 9 + flick_a),
            (cx + 6, cy - 1),
            (cx + 6, cy + 6),
            (cx - 6, cy + 6),
            (cx - 7, cy - 1),
        ]
        pygame.draw.polygon(surface, (self.EMBER_MID[0], self.EMBER_MID[1], self.EMBER_MID[2], int(235 * alpha_f)), mid_pts)

        core_pts = [
            (cx - flick_b, cy - 2 + flick_b),
            (cx + 3, cy + 3),
            (cx + 2, cy + 6),
            (cx - 2, cy + 6),
            (cx - 3, cy + 3),
        ]
        pygame.draw.polygon(surface, (self.EMBER_CORE[0], self.EMBER_CORE[1], self.EMBER_CORE[2], a), core_pts)

        # Rising sparks
        for sx, sy, _vx, _vy, life, age, sz in self._sparks:
            ep = age / max(0.01, life)
            sa = int(235 * (1.0 - ep) * alpha_f)
            if sa > 8:
                scol = self.EMBER_CORE if ep < 0.35 else (self.EMBER_MID if ep < 0.72 else self.EMBER_OUT)
                pygame.draw.rect(surface, (scol[0], scol[1], scol[2], sa), (int(cx + sx), int(cy + sy), sz, sz))

    def draw(self, surface, vi=None):
        if not self.active or surface is None:
            return
        use_vi = self.vi if vi is None else bool(vi)
        w, h = surface.get_size()
        alpha_f = self._screen_alpha()
        if alpha_f <= 0.01:
            return
        alpha = int(255 * alpha_f)

        # Lightweight direct-draw LoadingScreen on Android (avoids 2400x1080 SRCALPHA stalls)
        if "ANDROID_ARGUMENT" in os.environ or "ANDROID_PRIVATE" in os.environ:
            surface.fill(self.BG_DEEP)
            f_title = _get_serif_font(max(24, min(42, h // 14)), bold=True)
            t_surf = f_title.render(self.title.upper() or "MEMORIAS", True, self.TITLE_GOLD)
            surface.blit(t_surf, t_surf.get_rect(center=(w // 2, h // 2 - 28)))
            if self.subtitle:
                f_sub = _get_serif_font(max(13, min(18, h // 40)), italic=True)
                s_surf = f_sub.render(self.subtitle, True, self.SILVER)
                surface.blit(s_surf, s_surf.get_rect(center=(w // 2, h // 2 + 6)))
            bar_w = max(200, min(520, int(w * 0.52)))
            bar_h = max(8, min(12, h // 72))
            bx = (w - bar_w) // 2
            by = h // 2 + 38
            pygame.draw.rect(surface, (36, 34, 30), (bx, by, bar_w, bar_h))
            fill_w = int(bar_w * max(0.02, min(1.0, self._progress)))
            pygame.draw.rect(surface, self.EMBER_MID, (bx, by, fill_w, bar_h))
            pygame.draw.rect(surface, self.RULE_COL, (bx, by, bar_w, bar_h), 1)
            pct_txt = f"{int(max(0.0, min(1.0, self._progress)) * 100)}%"
            if self._stage:
                pct_txt = f"{self._stage.upper()}  {pct_txt}"
            f_pct = _get_serif_font(max(12, min(16, h // 44)), bold=False)
            p_surf = f_pct.render(pct_txt, True, self.MUTED)
            surface.blit(p_surf, p_surf.get_rect(center=(w // 2, by + bar_h + 18)))
            return

        # Deep solemn obsidian backdrop (#050507 -> #0a0a0a bottom shelf)
        layer = pygame.Surface((w, h), pygame.SRCALPHA)
        layer.fill((self.BG_DEEP[0], self.BG_DEEP[1], self.BG_DEEP[2], int(252 * alpha_f)))
        shelf_h = max(84, h // 6)
        pygame.draw.rect(layer, (self.BG_FLOOR[0], self.BG_FLOOR[1], self.BG_FLOOR[2], int(255 * alpha_f)), (0, h - shelf_h, w, shelf_h))
        pygame.draw.line(layer, (42, 38, 34, int(110 * alpha_f)), (0, h - shelf_h), (w, h - shelf_h), 1)

        # Subtle top context label (location / action)
        pad_x = max(44, min(110, w // 12))
        if self.title:
            f_ctx = _get_serif_font(max(13, min(16, h // 48)), bold=False)
            ctx_surf = f_ctx.render(self.title.upper(), True, self.MUTED)
            ctx_surf.set_alpha(int(190 * alpha_f))
            layer.blit(ctx_surf, (pad_x, max(28, h // 16)))
            if self.subtitle:
                f_sub = _get_serif_font(max(11, min(13, h // 58)), italic=True)
                sub_surf = f_sub.render(self.subtitle, True, (112, 110, 106))
                sub_surf.set_alpha(int(150 * alpha_f))
                layer.blit(sub_surf, (pad_x, max(28, h // 16) + ctx_surf.get_height() + 4))

        # Main centered DS1/DS3 item & lore showcase
        if self.entries:
            entry = self.entries[self._entry_idx % len(self.entries)]
            e_alpha_f = alpha_f * self._entry_alpha()
            e_alpha = int(255 * e_alpha_f)

            item_name = entry.get("name_vi" if use_vi else "name_en", "")
            category = entry.get("category_vi" if use_vi else "category_en", "")
            desc = entry.get("text_vi" if use_vi else "text_en", "")
            icon_key = entry.get("icon", "relic_ash")

            # Layout metrics
            frame_sz = max(92, min(132, min(w // 8, h // 5)))
            gap = max(28, min(48, w // 28))
            text_max_w = max(240, min(520, w - pad_x * 2 - frame_sz - gap))
            total_w = frame_sz + gap + text_max_w
            start_x = (w - total_w) // 2
            center_y = (h - shelf_h // 2) // 2 + 8

            # Recessed pixel-art item pedestal on the left
            fx = start_x
            fy = center_y - frame_sz // 2
            pygame.draw.rect(layer, (14, 14, 16, int(235 * e_alpha_f)), (fx, fy, frame_sz, frame_sz))
            pygame.draw.rect(layer, (76, 68, 52, int(150 * e_alpha_f)), (fx, fy, frame_sz, frame_sz), 1)
            pygame.draw.rect(layer, (36, 32, 26, int(120 * e_alpha_f)), (fx + 4, fy + 4, frame_sz - 8, frame_sz - 8), 1)
            # Tiny muted corner ticks
            ck = 6
            tc = (196, 174, 126, int(140 * e_alpha_f))
            for cx0, cy0, sx, sy in (
                (fx, fy, 1, 1),
                (fx + frame_sz - 1, fy, -1, 1),
                (fx, fy + frame_sz - 1, 1, -1),
                (fx + frame_sz - 1, fy + frame_sz - 1, -1, -1),
            ):
                pygame.draw.line(layer, tc, (cx0, cy0), (cx0 + ck * sx, cy0), 1)
                pygame.draw.line(layer, tc, (cx0, cy0), (cx0, cy0 + ck * sy), 1)

            ic_sz = max(56, int(frame_sz * 0.66))
            ic_surf = _get_loading_icon(icon_key, ic_sz)
            if ic_surf is not None:
                ic_copy = ic_surf.copy()
                ic_copy.set_alpha(e_alpha)
                layer.blit(ic_copy, (fx + (frame_sz - ic_sz) // 2, fy + (frame_sz - ic_sz) // 2))

            # Text column on the right
            tx = start_x + frame_sz + gap
            f_title = _get_serif_font(max(22, min(32, h // 24)), bold=False)
            f_cat = _get_serif_font(max(11, min(13, h // 58)), bold=False)
            f_desc = _get_serif_font(max(15, min(19, h // 40)), bold=False)

            title_surf = f_title.render(item_name, True, self.TITLE_GOLD)
            title_surf.set_alpha(e_alpha)

            desc_lines = _wrap_serif_text(desc, f_desc, text_max_w)
            line_h = f_desc.get_linesize() + 4
            block_h = title_surf.get_height() + 18 + (len(desc_lines) * line_h)
            ty = center_y - block_h // 2

            layer.blit(title_surf, (tx, ty))
            ty += title_surf.get_height() + 6

            # Hairline pale-gold rule beneath item name
            rule_w = min(text_max_w, max(160, title_surf.get_width() + 24))
            pygame.draw.line(layer, (self.RULE_COL[0], self.RULE_COL[1], self.RULE_COL[2], int(155 * e_alpha_f)), (tx, ty), (tx + rule_w, ty), 1)
            if category:
                cat_surf = f_cat.render(category, True, self.MUTED)
                cat_surf.set_alpha(int(200 * e_alpha_f))
                layer.blit(cat_surf, (tx + rule_w + 10, ty - cat_surf.get_height() // 2))
            ty += 12

            for line in desc_lines:
                ls = f_desc.render(line, True, self.SILVER)
                ls.set_alpha(e_alpha)
                layer.blit(ls, (tx, ty))
                ty += line_h

        # Bottom-left subtle flip hint
        if len(self.entries) > 1:
            f_hint = _get_serif_font(max(11, min(12, h // 60)))
            hint_txt = "SPACE / CLICK  ·  MỤC TIẾP" if use_vi else "SPACE / CLICK  ·  NEXT"
            hint_surf = f_hint.render(hint_txt, True, (110, 108, 104))
            hint_surf.set_alpha(int(145 * alpha_f))
            layer.blit(hint_surf, (pad_x, h - shelf_h // 2 - hint_surf.get_height() // 2))

        # Bottom-right Bonfire sword + small LOADING... text
        f_load = _get_serif_font(max(12, min(14, h // 54)))
        pulse = 0.62 + 0.38 * (0.5 + 0.5 * math.sin(self._flame_t * 3.8))
        load_surf = f_load.render("L O A D I N G . . .", True, self.IVORY)
        load_surf.set_alpha(int(215 * alpha_f * pulse))
        lx = w - pad_x - load_surf.get_width()
        ly = h - shelf_h // 2 - load_surf.get_height() // 2 + 2
        layer.blit(load_surf, (lx, ly))
        self._draw_bonfire_sword(layer, lx - 34, ly + load_surf.get_height() // 2 + 2, alpha_f)

        # Ultra-minimal thin progress hairline at the very bottom (NO percentage numbers)
        bar_h = 2
        by = h - bar_h
        pygame.draw.rect(layer, (34, 32, 30, int(220 * alpha_f)), (0, by, w, bar_h))
        if self.indeterminate:
            if self._progress > 0.01:
                fill_w = max(0, int(w * _clamp(self._progress)))
                if fill_w > 0:
                    pygame.draw.rect(layer, (self.TITLE_GOLD[0], self.TITLE_GOLD[1], self.TITLE_GOLD[2], int(195 * alpha_f)), (0, by, fill_w, bar_h))
                    pygame.draw.rect(layer, (self.EMBER_CORE[0], self.EMBER_CORE[1], self.EMBER_CORE[2], int(235 * alpha_f)), (max(0, fill_w - 18), by, min(18, fill_w), bar_h))
            else:
                seg_w = max(90, w // 5)
                pos = ((self._flame_t * 0.65) % 1.35) - 0.175
                sx = int(pos * w)
                pygame.draw.rect(layer, (self.TITLE_GOLD[0], self.TITLE_GOLD[1], self.TITLE_GOLD[2], int(185 * alpha_f)), (sx, by, seg_w, bar_h))
        else:
            bar_p = _clamp(self.elapsed / max(0.01, self.duration))
            bar_p = 1.0 - (1.0 - bar_p) ** 1.8
            fill_w = max(0, int(w * bar_p))
            if fill_w > 0:
                pygame.draw.rect(layer, (self.TITLE_GOLD[0], self.TITLE_GOLD[1], self.TITLE_GOLD[2], int(195 * alpha_f)), (0, by, fill_w, bar_h))
                pygame.draw.rect(layer, (self.EMBER_CORE[0], self.EMBER_CORE[1], self.EMBER_CORE[2], int(235 * alpha_f)), (max(0, fill_w - 18), by, min(18, fill_w), bar_h))

        surface.blit(layer, (0, 0))

    def run_with_loader(self, surface, loader_fn, clock=None, fps=60, min_duration=1.0, title="", subtitle="", kind="boot", vi=False):
        """Run loader_fn on a daemon thread using queue.Queue while pumping Pygame events every frame."""
        import queue
        import threading
        self.start(title=title, subtitle=subtitle, dur=min_duration, kind=kind, vi=vi, indeterminate=True)
        msg_q = queue.Queue()
        state = {"value": None, "error": None, "done": False}

        def _worker():
            try:
                val = loader_fn()
                msg_q.put(("done", val))
            except Exception as exc:
                msg_q.put(("error", exc))

        t = threading.Thread(target=_worker, daemon=True)
        t.start()
        clk = clock if clock is not None else pygame.time.Clock()
        target_fps = max(30, min(60, int(fps)))
        while self.is_active:
            dt = min(clk.tick(target_fps) / 1000.0, 0.033)
            try:
                pygame.event.pump()
            except Exception:
                pass
            for ev in pygame.event.get():
                if ev.type == pygame.QUIT:
                    self.cancel()
                    raise KeyboardInterrupt
                self.handle_event(ev)
            while True:
                try:
                    kind_m, payload = msg_q.get_nowait()
                except queue.Empty:
                    break
                if kind_m == "done":
                    state["value"] = payload
                    state["done"] = True
                elif kind_m == "error":
                    state["error"] = payload
                    state["done"] = True
                elif kind_m == "progress" and isinstance(payload, tuple) and len(payload) >= 1:
                    self.set_progress(payload[0], payload[1] if len(payload) > 1 else "")
            if state["done"] and not self._ready_to_close:
                self.finish()
            self.update(dt)
            if self.is_active:
                self.draw(surface, vi=vi)
                pygame.display.flip()
        t.join(timeout=0.5)
        if state["error"] is not None:
            raise state["error"]
        return state["value"]


LOADING_SCREEN = LoadingScreen()


def draw_loading(game):
    """Entry point used by Game.draw(); delegates to LoadingScreen."""
    info = getattr(game, "loading", None)
    ls = getattr(game, "_loading_screen", None)
    if ls is None:
        ls = LOADING_SCREEN
    if not info and not ls.is_active:
        return
    if info and not ls.is_active:
        vi = bool(game._is_vi()) if hasattr(game, "_is_vi") else False
        ls.start(
            title=info.get("title", ""),
            subtitle=info.get("subtitle", ""),
            dur=info.get("dur", 1.1),
            kind=info.get("kind", "default"),
            vi=vi,
        )
        ls.elapsed = float(info.get("t", 0.0))
    vi = bool(game._is_vi()) if hasattr(game, "_is_vi") else None
    ls.draw(game.screen, vi=vi)
