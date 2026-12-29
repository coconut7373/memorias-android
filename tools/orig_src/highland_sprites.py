"""Memorias — Procedural Sprites for Highland Crossing & Keep.

Contains 100% procedural pygame art (zero external assets) for:
- Gothic Mounted Spear Knights (108x96) & Dismounted Gothic Foot Knights (80x80):
  * Bulky fluted Gothic plate armor, spiked pauldrons, pointed closed sallet helm
  * Blue vs Red factions distinguished by flowing helmet plume (đuôi mũ) AND
    matching colored horse saddle/caparison blanket (yên ngựa) + spear tassel
  * Faction-synchronized warhorse coats with occasional alternate colors
  * States: idle, walk/gallop, charge, windup, attack, guard, hit, dead
- Rich Battlefield Debris (cached for fast chunk baking):
  * dead_horse, helmet_blue, helmet_red, helmet_plain, spear_debris,
    armor_debris, sword_debris, arrow_debris, burnt_wheel, blood_puddle,
    gauntlet_debris, plus animated banner_blue / banner_red
- Fortress & Keep architecture (walls, watchtowers, iron rune gate, houses,
  gothic church/cathedral, training camp, shops, forge, grand waterfall)
"""
import math
import random
from functools import lru_cache
import pygame

DIR_DOWN, DIR_LEFT, DIR_RIGHT, DIR_UP = 0, 1, 2, 3

HIGHLAND_PROP_FRAMES = {
    "banner_blue": (4, 6),
    "banner_red": (4, 6),
    "fortress_forge": (4, 9),
    "grand_waterfall": (4, 10),
    "fortress_gate": (2, 2),
    "wall_pennant": (4, 6),
    "keep_hall": (4, 3),
    "hearth_fireplace": (4, 8),
    "candelabra": (4, 6),
    "altar_table": (4, 5),
    "river_current": (4, 6),
}

HIGHLAND_PROP_NAMES = (
    "dead_horse", "nolan_dead_horse", "helmet_blue", "helmet_red", "helmet_plain",
    "spear_debris", "armor_debris",
    "sword_debris", "arrow_debris", "burnt_wheel", "blood_puddle", "gauntlet_debris",
    "banner_blue", "banner_red",
    "fortress_wall", "fortress_tower", "fortress_gate",
    "fortress_house_a", "fortress_house_b", "fortress_house_c",
    "church", "training_camp",
    "fortress_shop_a", "fortress_shop_b", "fortress_forge",
    "grand_waterfall",
    # Upgraded dense fortress architecture & props
    "townhouse_row", "barracks", "keep_hall", "forge_warehouse", "inn_hall",
    "stone_arch", "knight_statue", "market_carpet", "flower_planter",
    "hedge_row", "wooden_bench", "notice_board", "stone_well",
    "low_stone_wall", "gravestone", "crate_barrel_cluster", "wooden_cart",
    "archery_target", "straw_dummy", "weapon_rack", "war_tent",
    "armor_stand", "iron_sign", "wall_pennant", "wall_vines",
    "plaza_ring", "coal_ore_pile", "wood_fence",
    "fortress_wall_side", "fortress_wall_pillar",
    "grass_tuft", "small_bush",
    # Back townhouse rows & forest-floor details
    "townhouse_row_back",
    "twig_cluster", "fallen_branch", "wild_fern",
    # Interior decorations: Church, Barracks, Inn
    "church_carpet", "altar_table", "candelabra", "flower_urn", "incense_table", "stained_window",
    "bunk_bed", "footlocker", "tactical_table", "sandbag_pile", "crossed_weapons",
    "bar_counter", "tavern_table", "hearth_fireplace", "wine_barrel_rack", "inn_rug", "bookshelf_mini",
    # Synchronized river, bridge, embankment & auto-tiled shoreline sprites
    "river_current", "river_bank_edge", "river_stone_wall", "cobble_bank",
    "river_reed", "stone_bridge_deck", "stone_cliff_edge",
)


def _surf(w, h):
    return pygame.Surface((w, h), pygame.SRCALPHA)


def _contact_shadow(s, cx, cy, rx, ry, alpha=88):
    sh = _surf(rx * 2 + 4, ry * 2 + 4)
    pygame.draw.ellipse(sh, (8, 10, 16, alpha), (2, 2, rx * 2, ry * 2))
    s.blit(sh, (cx - rx - 2, cy - ry - 2))


def _poly(s, col, pts, width=0):
    pygame.draw.polygon(s, col, pts, width)


# ---------------------------------------------------------------------------
# Palettes (Blue vs Red Faction + Warhorse Coats)
# ---------------------------------------------------------------------------
_FACTION_PAL = {
    "blue": {
        "plume_d": (18, 56, 138),
        "plume": (44, 124, 234),
        "plume_l": (124, 194, 255),
        "trim": (38, 106, 206),
        "saddle_d": (20, 52, 118),
        "saddle": (42, 108, 212),
        "saddle_l": (96, 164, 248),
        "gold": (222, 188, 96),
        "glow": (88, 166, 255),
    },
    "red": {
        "plume_d": (126, 18, 28),
        "plume": (218, 46, 52),
        "plume_l": (255, 126, 118),
        "trim": (188, 38, 44),
        "saddle_d": (110, 18, 24),
        "saddle": (196, 42, 48),
        "saddle_l": (244, 102, 98),
        "gold": (226, 188, 92),
        "glow": (255, 96, 88),
    },
}

# Synchronized per faction: variants 0-2 share faction theme, variant 3 is alternate coat
_HORSE_COATS = {
    "blue": (
        # Silver-white / dapple grey warhorses
        ((96, 104, 118), (150, 158, 172), (204, 212, 224), (72, 78, 92)),
        ((86, 94, 108), (138, 146, 162), (186, 194, 208), (58, 64, 76)),
        ((108, 114, 126), (168, 174, 186), (222, 226, 236), (196, 202, 214)),
        # Rare alternate chestnut
        ((76, 46, 30), (118, 72, 46), (156, 100, 66), (44, 26, 18)),
    ),
    "red": (
        # Obsidian / dark bay warhorses
        ((30, 26, 28), (52, 46, 50), (82, 74, 80), (18, 16, 18)),
        ((46, 28, 24), (78, 48, 38), (112, 70, 56), (26, 16, 14)),
        ((38, 26, 26), (64, 42, 40), (96, 62, 58), (22, 16, 16)),
        # Rare alternate ash-grey
        ((78, 82, 92), (118, 122, 134), (164, 168, 180), (46, 50, 58)),
    ),
}

# Shared bulky Gothic steel palette
_G_OUT = (16, 18, 26)
_G_DARK = (56, 62, 76)
_G_MID = (112, 122, 140)
_G_LIGHT = (176, 188, 208)
_G_HI = (228, 236, 248)
_G_UNDER = (30, 34, 44)


def _draw_gothic_plume(s, fp, ox, hy, d, f, state, scale=1.0):
    f = int(f) % 4
    facing_x = -1 if d == DIR_LEFT else (1 if d == DIR_RIGHT else 0)
    sway = (-3, 0, 3, 1)[f] if state not in ("attack", "charge") else -5
    if state == "charge":
        sway = (-6, -4, -7, -5)[f]
    plume_dir = -facing_x if facing_x != 0 else (1 if d == DIR_UP else -1)
    if d == DIR_UP:
        p_pts = [
            (ox, hy - 4 * scale),
            (ox + sway * 0.6 * scale, hy - 14 * scale),
            (ox + (sway + 4) * scale, hy - 12 * scale),
            (ox + (sway * 1.4 + 3) * scale, hy + 2 * scale),
            (ox + sway * 1.7 * scale, hy + 14 * scale),
            (ox + (-2 + sway * 0.7) * scale, hy + 6 * scale),
        ]
    else:
        px0 = ox + (2 if plume_dir > 0 else -2) * scale
        ext = 20.0 if state == "charge" else 17.0
        p_pts = [
            (px0, hy - 5 * scale),
            (px0 + plume_dir * 7 * scale, hy - 13 * scale + sway * 0.3),
            (px0 + plume_dir * (ext - 3) * scale, hy - 8 * scale + sway * 0.6),
            (px0 + plume_dir * (ext + 2) * scale, hy + 2 * scale + sway),
            (px0 + plume_dir * (ext - 4) * scale, hy + 12 * scale + sway * 0.8),
            (px0 + plume_dir * 9 * scale, hy + 4 * scale + sway * 0.5),
            (px0 + plume_dir * 4 * scale, hy - 1 * scale),
        ]
    _poly(s, _G_OUT, [(x, y) for x, y in p_pts])
    _poly(s, fp["plume_d"], [(x, y) for x, y in p_pts])
    inner_p = [
        (p_pts[0][0], p_pts[0][1] + 1),
        (p_pts[1][0], p_pts[1][1] + 1),
        (p_pts[2][0], p_pts[2][1] + 1),
        (p_pts[3][0] - plume_dir * 2 * scale, p_pts[3][1]),
        (p_pts[5][0], p_pts[5][1]),
    ]
    _poly(s, fp["plume"], inner_p)
    pygame.draw.line(
        s, fp["plume_l"],
        (int(p_pts[0][0]), int(p_pts[0][1] - 1)),
        (int(p_pts[2][0]), int(p_pts[2][1] + 1)),
        max(1, int(2 * scale)),
    )


def _draw_gothic_rider_body(s, fp, ox, by, d, f, state, draw_legs=True):
    f = int(f) % 4
    """Draw bulky Gothic knight upper body (and optionally legs if dismounted)."""
    # Legs / greaves (only when on foot; mounted draws armored leg over saddle)
    if draw_legs:
        stride = (0, 3, 0, -3)[f] if state == "walk" else 0
        for side in (-1, 1):
            lx = ox + side * 5
            ly_off = (stride * side) // 2
            pygame.draw.rect(s, _G_OUT, (lx - 4, by - 14 + ly_off, 8, 14), border_radius=2)
            pygame.draw.rect(s, _G_DARK, (lx - 3, by - 13 + ly_off, 6, 12), border_radius=1)
            pygame.draw.line(s, _G_LIGHT, (lx - 1, by - 12 + ly_off), (lx - 1, by - 3 + ly_off), 1)
            # Knee poleyn spike
            pygame.draw.circle(s, _G_MID, (lx, by - 9 + ly_off), 2)

    # Flowing plume behind helmet
    _draw_gothic_plume(s, fp, ox, by - 34, d, f, state, scale=1.08)

    # Short armored tassets & faction tabard strip
    pygame.draw.rect(s, _G_OUT, (ox - 8, by - 18, 16, 10), border_radius=2)
    pygame.draw.rect(s, fp["trim"], (ox - 6, by - 17, 12, 8), border_radius=1)
    pygame.draw.line(s, fp["gold"], (ox - 5, by - 16), (ox + 5, by - 16), 1)
    for side in (-1, 1):
        tx = ox + side * 7
        _poly(s, _G_OUT, [(tx - 4, by - 18), (tx + 4, by - 18), (tx + 5, by - 10), (tx - 3, by - 10)])
        _poly(s, _G_DARK, [(tx - 3, by - 17), (tx + 3, by - 17), (tx + 4, by - 11), (tx - 2, by - 11)])

    # Bulky fluted Gothic cuirass
    _poly(s, _G_OUT, [(ox - 12, by - 30), (ox + 12, by - 30), (ox + 9, by - 16), (ox - 9, by - 16)])
    _poly(s, _G_DARK, [(ox - 10, by - 29), (ox + 10, by - 29), (ox + 8, by - 17), (ox - 8, by - 17)])
    _poly(s, _G_MID, [(ox - 8, by - 28), (ox + 7, by - 28), (ox + 5, by - 19), (ox - 6, by - 19)])
    # Gothic fluting ribs + central chest keel
    pygame.draw.line(s, _G_HI, (ox, by - 28), (ox, by - 18), 2)
    pygame.draw.line(s, _G_LIGHT, (ox - 5, by - 27), (ox - 3, by - 20), 1)
    pygame.draw.line(s, _G_LIGHT, (ox + 5, by - 27), (ox + 3, by - 20), 1)
    # Belt with gold buckle
    pygame.draw.rect(s, _G_UNDER, (ox - 9, by - 18, 18, 3))
    pygame.draw.rect(s, fp["gold"], (ox - 3, by - 18, 6, 3))

    # Spiked layered Gothic pauldrons
    for side in (-1, 1):
        px = ox + side * 11
        pygame.draw.ellipse(s, _G_OUT, (px - 6, by - 32, 12, 11))
        pygame.draw.ellipse(s, _G_MID, (px - 5, by - 31, 10, 9))
        pygame.draw.ellipse(s, _G_HI, (px - 3, by - 30, 5, 4))
        # Gothic shoulder spike fin
        _poly(s, _G_OUT, [(px + side * 2, by - 31), (px + side * 8, by - 37), (px + side * 6, by - 27)])
        _poly(s, _G_LIGHT, [(px + side * 3, by - 30), (px + side * 7, by - 35), (px + side * 5, by - 28)])

    # Closed pointed Gothic sallet/armet helmet
    hx, hy = ox, by - 36
    _poly(s, _G_OUT, [(hx - 8, hy + 5), (hx - 9, hy - 3), (hx - 4, hy - 11), (hx, hy - 13),
                       (hx + 4, hy - 11), (hx + 9, hy - 3), (hx + 8, hy + 5), (hx, hy + 8)])
    _poly(s, _G_DARK, [(hx - 7, hy + 4), (hx - 8, hy - 3), (hx - 3, hy - 10), (hx, hy - 11),
                       (hx + 3, hy - 10), (hx + 8, hy - 3), (hx + 7, hy + 4), (hx, hy + 6)])
    _poly(s, _G_MID, [(hx - 6, hy + 2), (hx - 6, hy - 3), (hx - 2, hy - 9), (hx, hy - 10),
                      (hx + 3, hy - 8), (hx + 5, hy - 2), (hx + 4, hy + 3)])
    pygame.draw.ellipse(s, _G_HI, (hx - 4, hy - 8, 5, 4))
    # Visor slit + Gothic breather marks
    if d == DIR_DOWN:
        pygame.draw.line(s, _G_OUT, (hx - 5, hy - 1), (hx + 5, hy - 1), 2)
        pygame.draw.line(s, fp["plume_l"], (hx - 3, hy - 1), (hx + 3, hy - 1), 1)
        pygame.draw.line(s, _G_OUT, (hx, hy - 1), (hx, hy + 4), 2)
    elif d == DIR_LEFT:
        pygame.draw.line(s, _G_OUT, (hx - 7, hy - 1), (hx - 1, hy - 1), 2)
        pygame.draw.line(s, fp["plume_l"], (hx - 6, hy - 1), (hx - 2, hy - 1), 1)
    elif d == DIR_RIGHT:
        pygame.draw.line(s, _G_OUT, (hx + 1, hy - 1), (hx + 7, hy - 1), 2)
        pygame.draw.line(s, fp["plume_l"], (hx + 2, hy - 1), (hx + 6, hy - 1), 1)


def _draw_gothic_lance(s, fp, ox, by, d, f, state, mounted=False):
    f = int(f) % 4
    spear_ext = 0.0
    spear_ang = 0.0
    if state == "windup":
        spear_ext = -8.0
        spear_ang = -0.24
    elif state == "charge":
        spear_ext = 11.0
        spear_ang = 0.02
    elif state == "attack":
        spear_ext = 18.0 if f in (0, 1) else 10.0
        spear_ang = 0.04
    elif state == "guard":
        spear_ext = 2.0
        spear_ang = -0.35
    elif state == "hit":
        spear_ext = -4.0

    shaft_len = 36 if mounted else 28
    if d == DIR_LEFT:
        ang = math.pi - spear_ang
        hand_x, hand_y = ox - 7, by - 20
    elif d == DIR_RIGHT:
        ang = spear_ang
        hand_x, hand_y = ox + 7, by - 20
    elif d == DIR_UP:
        ang = -math.pi / 2 + spear_ang * 0.5
        hand_x, hand_y = ox + 9, by - 22
    else:
        ang = math.pi / 2 - spear_ang * 0.5
        hand_x, hand_y = ox + 9, by - 19

    ca, sa = math.cos(ang), math.sin(ang)
    nx, ny = -sa, ca
    x0 = hand_x + ca * (-12 + spear_ext * 0.5)
    y0 = hand_y + sa * (-12 + spear_ext * 0.5)
    x1 = hand_x + ca * (shaft_len - 8 + spear_ext)
    y1 = hand_y + sa * (shaft_len - 8 + spear_ext)

    # Heavy wooden shaft
    pygame.draw.line(s, (26, 18, 14), (int(x0), int(y0)), (int(x1), int(y1)), 5)
    pygame.draw.line(s, (108, 76, 48), (int(x0), int(y0)), (int(x1), int(y1)), 2)

    # Gothic conical steel vamp-plate guard near hand
    gx, gy = hand_x + ca * (4 + spear_ext * 0.4), hand_y + sa * (4 + spear_ext * 0.4)
    _poly(s, _G_OUT, [(gx + ca * 5, gy + sa * 5), (gx - ca * 4 + nx * 5, gy - sa * 4 + ny * 5),
                      (gx - ca * 4 - nx * 5, gy - sa * 4 - ny * 5)])
    _poly(s, _G_LIGHT, [(gx + ca * 4, gy + sa * 4), (gx - ca * 3 + nx * 4, gy - sa * 3 + ny * 4),
                        (gx - ca * 3 - nx * 4, gy - sa * 3 - ny * 4)])

    # Faction pennant/tassel fluttering near lance head
    tx = hand_x + ca * (shaft_len - 12 + spear_ext)
    ty = hand_y + sa * (shaft_len - 12 + spear_ext)
    pen_wob = (0, 2, -1, 1)[f]
    _poly(s, _G_OUT, [(tx, ty), (tx - ca * 11 + nx * 2, ty + 7 + pen_wob), (tx - ca * 5, ty + 3)])
    _poly(s, fp["plume"], [(tx, ty + 1), (tx - ca * 9 + nx * 1, ty + 6 + pen_wob), (tx - ca * 4, ty + 3)])
    pygame.draw.line(s, fp["plume_l"], (int(tx), int(ty + 1)), (int(tx - ca * 6), int(ty + 4 + pen_wob // 2)), 1)

    # Gleaming broad Gothic spearhead
    tip_x = hand_x + ca * (shaft_len + 4 + spear_ext)
    tip_y = hand_y + sa * (shaft_len + 4 + spear_ext)
    head_pts = [(tip_x, tip_y), (x1 + nx * 4.5, y1 + ny * 4.5), (x1 - nx * 4.5, y1 - ny * 4.5)]
    _poly(s, _G_OUT, head_pts)
    _poly(s, _G_LIGHT, [(tip_x - ca * 1, tip_y - sa * 1), (x1 + nx * 3.0, y1 + ny * 3.0), (x1 - nx * 3.0, y1 - ny * 3.0)])
    pygame.draw.line(s, (248, 250, 255), (int(x1), int(y1)), (int(tip_x), int(tip_y)), 1)

    # Charge / Thrust speed streak VFX
    if (state == "attack" and f in (0, 1)) or state == "charge":
        st_x0 = hand_x + ca * (10 + spear_ext * 0.4)
        st_y0 = hand_y + sa * (10 + spear_ext * 0.4)
        pygame.draw.line(s, (*fp["plume_l"], 200), (int(st_x0), int(st_y0)), (int(tip_x + ca * 5), int(tip_y + sa * 5)), 3)


@lru_cache(maxsize=2048)
def spear_knight_surf(faction="blue", direction=DIR_DOWN, state="idle", frame=0,
                      aggro=False, mounted=True, horse_variant=0, horse_low=False):
    """Cached procedural sprite for Gothic Mounted & Dismounted Spear Knights.

    - Mounted: 108x96 canvas (warhorse + colored saddle/caparison + Gothic rider)
    - Dismounted: 80x80 canvas (bulky Gothic foot knight with spear)
    Bottom-center anchored at (w // 2, h - 8).
    """
    fp = _FACTION_PAL.get(faction, _FACTION_PAL["blue"])
    d = int(direction) % 4
    f6 = int(frame) % 6
    f = int(frame) % 4

    # ---------------- Dead state ----------------
    if state == "dead":
        w, h = 84, 60
        s = _surf(w, h)
        cx, foot_y = w // 2, h - 10
        _contact_shadow(s, cx, foot_y + 1, 24, 7, 78)
        # Fallen Gothic cuirass
        pygame.draw.ellipse(s, _G_OUT, (cx - 19, foot_y - 12, 32, 12))
        pygame.draw.ellipse(s, _G_DARK, (cx - 17, foot_y - 11, 28, 10))
        pygame.draw.ellipse(s, _G_MID, (cx - 14, foot_y - 10, 22, 7))
        # Plume lying on the ground
        pygame.draw.ellipse(s, fp["plume_d"], (cx + 9, foot_y - 10, 14, 7))
        pygame.draw.ellipse(s, fp["plume"], (cx + 10, foot_y - 9, 10, 5))
        # Pointed Gothic helm
        pygame.draw.circle(s, _G_OUT, (cx + 13, foot_y - 7), 6)
        pygame.draw.circle(s, _G_MID, (cx + 13, foot_y - 7), 5)
        pygame.draw.circle(s, _G_LIGHT, (cx + 12, foot_y - 8), 3)
        # Dropped spear
        pygame.draw.line(s, (34, 24, 18), (cx - 26, foot_y - 2), (cx + 22, foot_y - 13), 4)
        pygame.draw.line(s, (108, 76, 48), (cx - 26, foot_y - 2), (cx + 22, foot_y - 13), 2)
        _poly(s, _G_LIGHT, [(cx + 22, foot_y - 13), (cx + 29, foot_y - 15), (cx + 23, foot_y - 10)])
        return s

    # ---------------- Dismount transition state (88x76) ----------------
    if state == "dismount":
        w, h = 88, 76
        s = _surf(w, h)
        cx, foot_y = w // 2, h - 8
        _contact_shadow(s, cx, foot_y + 1, 22, 7, 94)
        # Dust cloud kick-up
        pygame.draw.ellipse(s, (186, 172, 148, 120), (cx - 28, foot_y - 14, 56, 18))
        # Knight crouching/staggering up from fall with lance braced
        ox = cx + (-2 if d == DIR_LEFT else 2)
        by = foot_y + 4
        _draw_gothic_rider_body(s, fp, ox, by, d, f, "hit", draw_legs=True)
        _draw_gothic_lance(s, fp, ox, by, d, f, "guard", mounted=False)
        return s

    # ---------------- Dismounted Foot Knight (80x80) ----------------
    if not mounted:
        w, h = 80, 80
        s = _surf(w, h)
        cx, foot_y = w // 2, h - 8
        bob = (0, -1, -1, 0)[f] if state == "idle" else ((0, -2, 0, -2)[f] if state == "walk" else (1 if state == "windup" else 0))
        lean = (-1, 0, 1, 0)[f] if state == "walk" else (4 if state == "attack" else (-2 if state in ("windup", "hit") else 0))
        facing_x = -1 if d == DIR_LEFT else (1 if d == DIR_RIGHT else 0)
        _contact_shadow(s, cx, foot_y + 2, 14, 5, 98)
        if aggro:
            gl = _surf(46, 50)
            pygame.draw.ellipse(gl, (*fp["glow"], 66), (4, 6, 38, 38))
            s.blit(gl, (cx - 23, foot_y - 46))
        ox = cx + (lean * (facing_x if facing_x != 0 else 1)) // 2
        by = foot_y + bob
        _draw_gothic_rider_body(s, fp, ox, by, d, f, state, draw_legs=True)
        _draw_gothic_lance(s, fp, ox, by, d, f, state, mounted=False)
        if state == "attack":
            # Crisp short lance smear arc
            arc_s = _surf(w, h)
            if d == DIR_RIGHT:
                pygame.draw.arc(arc_s, (245, 238, 210, 170), (ox - 6, by - 44, 46, 36), -0.9, 0.9, 3)
            elif d == DIR_LEFT:
                pygame.draw.arc(arc_s, (245, 238, 210, 170), (ox - 40, by - 44, 46, 36), 2.2, 4.0, 3)
            else:
                pygame.draw.arc(arc_s, (245, 238, 210, 160), (ox - 24, by - 46, 48, 36), 0.2, 2.9, 3)
            s.blit(arc_s, (0, 0))
        if state in ("hit", "guard"):
            flash = _surf(w, h)
            flash.blit(s, (0, 0))
            tint = (255, 224, 200, 0) if state == "hit" else (255, 240, 168, 0)
            flash.fill(tint, special_flags=pygame.BLEND_RGB_ADD)
            return flash
        return s

    # ---------------- Mounted Gothic Knight (108x96) ----------------
    w, h = 108, 96
    s = _surf(w, h)
    cx, foot_y = w // 2, h - 8
    coats = _HORSE_COATS.get(faction, _HORSE_COATS["blue"])
    c_d, c_m, c_l, c_mane = coats[int(horse_variant) % len(coats)]

    # Gallop bob & lean
    gallop = state in ("walk", "charge")
    bob = (0, -2, -4, -2, 0, 1)[f6] if gallop else (0, -1, -1, 0)[f]
    lean = 4 if state == "charge" else (5 if state == "attack" else (-3 if state == "windup" else 0))

    # Ground shadow (wide oval under warhorse)
    _contact_shadow(s, cx, foot_y + 2, 28, 9, 108)
    if aggro:
        gl = _surf(76, 68)
        pygame.draw.ellipse(gl, (*fp["glow"], 64), (4, 8, 68, 52))
        s.blit(gl, (cx - 38, foot_y - 56))

    # Side-facing horse drawn facing RIGHT then flipped for DIR_LEFT
    if d in (DIR_LEFT, DIR_RIGHT):
        hs = _surf(w, h)
        hx = cx
        hy = foot_y + bob

        # Animated galloping legs
        if state == "charge":
            ca = (-10, -4, 4, 10, 4, -4)[f6]
            cb = (8, 2, -6, -10, -4, 2)[f6]
            legs = [
                (hx - 18, hy - 18, hx - 22 + ca, hy),
                (hx - 10, hy - 17, hx - 12 + cb, hy),
                (hx + 14, hy - 18, hx + 18 + cb, hy),
                (hx + 20, hy - 17, hx + 24 + ca, hy),
            ]
        elif gallop:
            ph = (-8, -3, 4, 9, 5, -2)[f6]
            ph2 = (7, 3, -5, -8, -4, 4)[f6]
            legs = [
                (hx - 17, hy - 18, hx - 17 + ph2, hy),
                (hx - 10, hy - 18, hx - 10 + ph, hy),
                (hx + 13, hy - 18, hx + 13 + ph, hy),
                (hx + 19, hy - 18, hx + 19 + ph2, hy),
            ]
        else:
            legs = [
                (hx - 17, hy - 18, hx - 19, hy),
                (hx - 10, hy - 18, hx - 9, hy),
                (hx + 12, hy - 18, hx + 11, hy),
                (hx + 18, hy - 18, hx + 20, hy),
            ]
        # Back legs first (darker)
        for i in (0, 2):
            lx0, ly0, lx1, ly1 = legs[i]
            pygame.draw.line(hs, _G_OUT, (lx0, ly0), (lx1, ly1), 8)
            pygame.draw.line(hs, c_d, (lx0, ly0), (lx1, ly1), 5)
            pygame.draw.rect(hs, _G_OUT, (lx1 - 4, ly1 - 3, 8, 5), border_radius=1)
        # Front legs
        for i in (1, 3):
            lx0, ly0, lx1, ly1 = legs[i]
            pygame.draw.line(hs, _G_OUT, (lx0, ly0), (lx1, ly1), 8)
            pygame.draw.line(hs, c_m, (lx0, ly0), (lx1, ly1), 5)
            pygame.draw.rect(hs, _G_DARK, (lx1 - 4, ly1 - 4, 8, 5), border_radius=1)

        # Flowing warhorse tail
        tail_sway = (-4, -1, 2, 4, 1, -2)[f6] if state != "charge" else (-7, -5, -8, -6, -7, -4)[f6]
        _poly(hs, _G_OUT, [(hx - 24, hy - 34), (hx - 37, hy - 26 + tail_sway), (hx - 34, hy - 16 + tail_sway), (hx - 22, hy - 27)])
        _poly(hs, c_mane, [(hx - 24, hy - 33), (hx - 35, hy - 25 + tail_sway), (hx - 32, hy - 18 + tail_sway), (hx - 23, hy - 28)])

        # Muscular warhorse torso
        pygame.draw.ellipse(hs, _G_OUT, (hx - 28, hy - 42, 54, 27))
        pygame.draw.ellipse(hs, c_d, (hx - 26, hy - 40, 50, 23))
        pygame.draw.ellipse(hs, c_m, (hx - 24, hy - 39, 44, 18))
        pygame.draw.ellipse(hs, c_l, (hx - 14, hy - 38, 28, 9))

        # Colored Faction Saddle / Caparison Blanket (yên ngựa & vải phủ lưng)
        _poly(hs, _G_OUT, [(hx - 23, hy - 39), (hx + 16, hy - 39), (hx + 19, hy - 20), (hx - 24, hy - 20)])
        _poly(hs, fp["saddle_d"], [(hx - 22, hy - 38), (hx + 15, hy - 38), (hx + 17, hy - 21), (hx - 23, hy - 21)])
        _poly(hs, fp["saddle"], [(hx - 20, hy - 37), (hx + 13, hy - 37), (hx + 14, hy - 23), (hx - 21, hy - 23)])
        # Gold heraldic trim border along blanket
        pygame.draw.line(hs, fp["gold"], (hx - 21, hy - 23), (hx + 14, hy - 23), 2)
        pygame.draw.line(hs, fp["saddle_l"], (hx - 18, hy - 35), (hx + 10, hy - 35), 2)
        # Central shield diamond emblem on blanket
        _poly(hs, fp["gold"], [(hx - 3, hy - 33), (hx + 2, hy - 28), (hx - 3, hy - 24), (hx - 8, hy - 28)])

        # Arched neck & head
        head_ext = 4 if state == "charge" else 0
        neck_pts = [(hx + 12, hy - 36), (hx + 22 + head_ext, hy - 54), (hx + 32 + head_ext, hy - 50), (hx + 25, hy - 28)]
        _poly(hs, _G_OUT, neck_pts)
        _poly(hs, c_d, [(hx + 14, hy - 36), (hx + 23 + head_ext, hy - 52), (hx + 30 + head_ext, hy - 49), (hx + 24, hy - 30)])
        _poly(hs, c_m, [(hx + 17, hy - 38), (hx + 24 + head_ext, hy - 51), (hx + 29 + head_ext, hy - 48), (hx + 23, hy - 34)])
        # Mane
        _poly(hs, c_mane, [(hx + 13, hy - 38), (hx + 20 + head_ext, hy - 54), (hx + 24 + head_ext, hy - 53), (hx + 18, hy - 37)])
        # Head + ears
        hd_x, hd_y = hx + 27 + head_ext, hy - 51
        _poly(hs, _G_OUT, [(hd_x - 3, hd_y - 6), (hd_x + 15, hd_y + 1), (hd_x + 13, hd_y + 9), (hd_x - 3, hd_y + 5)])
        _poly(hs, c_m, [(hd_x - 2, hd_y - 4), (hd_x + 13, hd_y + 2), (hd_x + 11, hd_y + 7), (hd_x - 2, hd_y + 4)])
        # Steel Gothic chamfron (horse forehead armor)
        _poly(hs, _G_OUT, [(hd_x, hd_y - 5), (hd_x + 12, hd_y + 1), (hd_x + 8, hd_y + 5), (hd_x - 1, hd_y + 1)])
        _poly(hs, _G_LIGHT, [(hd_x + 1, hd_y - 3), (hd_x + 10, hd_y + 1), (hd_x + 7, hd_y + 3), (hd_x, hd_y + 1)])
        # Ear
        _poly(hs, _G_OUT, [(hd_x - 2, hd_y - 6), (hd_x - 5, hd_y - 12), (hd_x + 2, hd_y - 8)])
        _poly(hs, c_d, [(hd_x - 1, hd_y - 6), (hd_x - 4, hd_y - 10), (hd_x + 1, hd_y - 7)])
        # Armored steel peytral (chest guard)
        pygame.draw.arc(hs, _G_LIGHT, (hx + 12, hy - 40, 18, 22), -0.9, 1.3, 3)

        # Rider sitting on colored saddle
        rx = hx - 2 + lean
        ry = hy - 22
        _draw_gothic_rider_body(hs, fp, rx, ry, DIR_RIGHT, f, state, draw_legs=False)
        # Armored riding leg & stirrup over saddle
        pygame.draw.rect(hs, _G_OUT, (rx - 4, ry - 15, 9, 17), border_radius=2)
        pygame.draw.rect(hs, _G_MID, (rx - 3, ry - 14, 7, 15), border_radius=1)
        pygame.draw.rect(hs, _G_HI, (rx - 2, ry - 12, 3, 10))
        _draw_gothic_lance(hs, fp, rx, ry, DIR_RIGHT, f, state, mounted=True)

        # Lance smear arc trail during attack or charge
        if state in ("attack", "charge"):
            smear_a = 185 if state == "attack" else 135
            pygame.draw.line(hs, (255, 248, 224, smear_a), (rx + 18, ry - 18), (rx + 50, ry - 16), 3)
            pygame.draw.arc(hs, (245, 234, 198, smear_a - 40), (rx + 6, ry - 36, 46, 36), -0.6, 0.6, 2)
        # Charge dust ring lines under hooves
        if state == "charge":
            pygame.draw.ellipse(hs, (206, 194, 174, 145), (hx - 40, foot_y - 6, 18, 8))
            pygame.draw.ellipse(hs, (226, 214, 192, 125), (hx - 26, foot_y - 4, 14, 6))

        if d == DIR_LEFT:
            hs = pygame.transform.flip(hs, True, False)
        s.blit(hs, (0, 0))
    else:
        # Front / Rear view (DIR_DOWN / DIR_UP)
        hx = cx
        hy = foot_y + bob
        # 4 legs tucked under chest
        ph = (-3, 2, 3, -2)[f] if gallop else 0
        for side in (-1, 1):
            lx = hx + side * 10
            pygame.draw.line(s, _G_OUT, (lx, hy - 22), (lx, hy + (ph * side)), 8)
            pygame.draw.line(s, c_m, (lx, hy - 22), (lx, hy + (ph * side)), 5)
            pygame.draw.rect(s, _G_DARK, (lx - 4, hy - 4 + (ph * side), 8, 5), border_radius=1)
        # Horse barrel body
        pygame.draw.ellipse(s, _G_OUT, (hx - 18, hy - 44, 36, 30))
        pygame.draw.ellipse(s, c_d, (hx - 16, hy - 42, 32, 26))
        pygame.draw.ellipse(s, c_m, (hx - 14, hy - 40, 28, 20))
        # Colored saddle blanket visible on both sides
        pygame.draw.rect(s, _G_OUT, (hx - 17, hy - 38, 34, 18), border_radius=4)
        pygame.draw.rect(s, fp["saddle"], (hx - 15, hy - 36, 30, 14), border_radius=3)
        pygame.draw.line(s, fp["gold"], (hx - 15, hy - 24), (hx + 15, hy - 24), 2)
        if d == DIR_DOWN:
            # Horse head facing forward
            pygame.draw.ellipse(s, _G_OUT, (hx - 10, hy - 54, 20, 24))
            pygame.draw.ellipse(s, c_m, (hx - 8, hy - 52, 16, 20))
            _poly(s, _G_LIGHT, [(hx - 5, hy - 50), (hx + 5, hy - 50), (hx + 3, hy - 36), (hx - 3, hy - 36)])
        else:
            # Horse rump + tail when facing UP
            _poly(s, c_mane, [(hx - 5, hy - 36), (hx + 5, hy - 36), (hx + 7, hy - 14), (hx - 7, hy - 14)])
        # Rider seated above horse
        rx, ry = hx, hy - 28
        _draw_gothic_rider_body(s, fp, rx, ry, d, f, state, draw_legs=False)
        _draw_gothic_lance(s, fp, rx, ry, d, f, state, mounted=True)

    if state in ("hit", "guard") or horse_low:
        flash = _surf(w, h)
        flash.blit(s, (0, 0))
        if state == "hit":
            flash.fill((255, 224, 200, 0), special_flags=pygame.BLEND_RGB_ADD)
        elif state == "guard":
            flash.fill((255, 242, 168, 0), special_flags=pygame.BLEND_RGB_ADD)
        elif horse_low and (f % 2 == 0):
            flash.fill((96, 64, 24, 0), special_flags=pygame.BLEND_RGB_ADD)
        return flash

    return s


# ---------------------------------------------------------------------------
# Battlefield Debris Props (Cached for Ultra-Fast Chunk Baking)
# ---------------------------------------------------------------------------
def _dead_horse(variant=0):
    s = _surf(74, 46)
    coats = [
        ((76, 48, 32), (108, 72, 48), (44, 28, 20)),   # chestnut
        ((82, 86, 94), (124, 128, 140), (52, 56, 62)),  # grey
        ((42, 30, 26), (70, 48, 38), (22, 16, 14)),     # dark bay
    ]
    c_d, c_m, c_mane = coats[variant % len(coats)]
    flip = (variant % 2 == 1)
    _contact_shadow(s, 37, 32, 28, 9, 94)
    st = _surf(46, 18)
    pygame.draw.ellipse(st, (82, 20, 22, 132), (3, 2, 40, 14))
    s.blit(st, (14, 24))
    # Sprawled legs
    pygame.draw.line(s, (22, 18, 20), (20, 29), (10, 39), 6)
    pygame.draw.line(s, c_d, (20, 29), (10, 39), 3)
    pygame.draw.line(s, (22, 18, 20), (46, 29), (58, 38), 6)
    pygame.draw.line(s, c_d, (46, 29), (58, 38), 3)
    # Torso
    pygame.draw.ellipse(s, (20, 18, 22), (14, 15, 40, 20))
    pygame.draw.ellipse(s, c_d, (16, 16, 36, 17))
    pygame.draw.ellipse(s, c_m, (19, 17, 26, 10))
    # Faction-colored saddle / tattered blanket
    saddle_col = (44, 106, 208) if variant % 3 == 0 else ((192, 42, 48) if variant % 3 == 1 else (92, 68, 44))
    _poly(s, (24, 20, 22), [(26, 16), (42, 16), (44, 27), (25, 27)])
    _poly(s, saddle_col, [(27, 17), (41, 17), (42, 26), (26, 26)])
    pygame.draw.line(s, (222, 188, 96), (26, 25), (42, 25), 1)
    # Neck & head
    _poly(s, (20, 18, 22), [(47, 20), (63, 24), (64, 31), (50, 29)])
    _poly(s, c_d, [(48, 21), (62, 25), (62, 30), (50, 28)])
    pygame.draw.line(s, c_mane, (49, 20), (59, 23), 3)
    pygame.draw.line(s, c_mane, (16, 21), (6, 28), 4)
    # Broken arrow / spear protruding
    pygame.draw.line(s, (98, 68, 44), (34, 19), (27, 5), 2)
    pygame.draw.line(s, (208, 218, 232), (27, 5), (25, 2), 2)
    if flip:
        s = pygame.transform.flip(s, True, False)
    return s


def _helmet_debris(color_key="plain", variant=0):
    s = _surf(28, 24)
    _contact_shadow(s, 14, 18, 8, 3, 85)
    tilt = (-20, 15, 34)[variant % 3]
    h_s = _surf(22, 20)
    pygame.draw.ellipse(h_s, (22, 26, 36), (4, 5, 13, 12))
    pygame.draw.ellipse(h_s, (86, 96, 112), (5, 6, 11, 10))
    pygame.draw.ellipse(h_s, (166, 178, 198), (6, 7, 6, 5))
    pygame.draw.line(h_s, (20, 24, 32), (6, 11), (13, 11), 2)
    if color_key in ("blue", "red"):
        fp = _FACTION_PAL[color_key]
        _poly(h_s, fp["plume_d"], [(11, 5), (18, 2), (21, 7), (15, 10)])
        _poly(h_s, fp["plume"], [(12, 5), (17, 3), (19, 6), (14, 8)])
    rot = pygame.transform.rotate(h_s, tilt)
    s.blit(rot, (14 - rot.get_width() // 2, 14 - rot.get_height() // 2))
    return s


def _spear_debris(variant=0):
    s = _surf(40, 36)
    if variant % 2 == 0:
        _contact_shadow(s, 19, 30, 7, 3, 75)
        pygame.draw.line(s, (34, 24, 18), (19, 31), (26, 6), 4)
        pygame.draw.line(s, (112, 78, 48), (19, 31), (26, 6), 2)
        _poly(s, (200, 212, 228), [(26, 6), (28, 1), (23, 5)])
    else:
        _contact_shadow(s, 20, 25, 15, 3, 62)
        pygame.draw.line(s, (34, 24, 18), (5, 26), (34, 20), 3)
        pygame.draw.line(s, (108, 76, 48), (5, 26), (34, 20), 2)
        _poly(s, (204, 214, 228), [(34, 20), (38, 19), (33, 22)])
    return s


def _armor_debris(variant=0):
    s = _surf(34, 26)
    _contact_shadow(s, 17, 19, 12, 4, 80)
    if variant % 2 == 0:
        _poly(s, (22, 26, 36), [(8, 8), (24, 8), (26, 19), (10, 20)])
        _poly(s, (96, 108, 126), [(9, 9), (23, 9), (24, 18), (11, 19)])
        pygame.draw.line(s, (190, 202, 220), (12, 11), (19, 11), 2)
        pygame.draw.line(s, (60, 68, 82), (16, 10), (16, 18), 1)
    else:
        col = (44, 106, 208) if variant == 1 else (192, 44, 48)
        _poly(s, (22, 20, 24), [(7, 9), (23, 7), (25, 17), (11, 20)])
        _poly(s, col, [(8, 10), (22, 8), (23, 16), (12, 18)])
        pygame.draw.line(s, (222, 188, 96), (9, 11), (21, 9), 1)
    return s


def _sword_debris(variant=0):
    """Broken / planted Gothic greatswords & blades."""
    s = _surf(36, 34)
    if variant % 2 == 0:
        # Planted in the dirt
        _contact_shadow(s, 18, 28, 7, 3, 74)
        pygame.draw.line(s, _G_OUT, (18, 29), (21, 8), 5)
        pygame.draw.line(s, _G_LIGHT, (18, 28), (21, 9), 3)
        pygame.draw.line(s, _G_OUT, (13, 11), (29, 10), 4)
        pygame.draw.line(s, (168, 146, 92), (14, 11), (28, 10), 2)
        pygame.draw.line(s, (68, 44, 28), (21, 10), (22, 4), 3)
        pygame.draw.circle(s, (186, 162, 98), (22, 3), 2)
    else:
        # Fallen shattered blade on ground
        _contact_shadow(s, 18, 22, 12, 3, 60)
        pygame.draw.line(s, _G_OUT, (6, 22), (24, 17), 5)
        pygame.draw.line(s, _G_LIGHT, (7, 22), (23, 17), 3)
        pygame.draw.line(s, _G_OUT, (10, 15), (12, 26), 3)
        pygame.draw.line(s, (168, 146, 92), (10, 16), (12, 25), 2)
        # Broken tip shard nearby
        _poly(s, _G_OUT, [(26, 18), (32, 15), (30, 20)])
        _poly(s, _G_LIGHT, [(27, 18), (31, 16), (29, 19)])
    return s


def _arrow_debris(variant=0):
    """Cluster of arrows planted at angles into the battlefield soil."""
    s = _surf(34, 30)
    _contact_shadow(s, 17, 24, 10, 3, 55)
    offsets = ((10, 24, 5, 8), (18, 25, 22, 6), (25, 23, 30, 10))
    if variant % 2 == 1:
        offsets = ((9, 25, 13, 9), (16, 24, 11, 7), (23, 25, 29, 8))
    for i, (x0, y0, x1, y1) in enumerate(offsets):
        pygame.draw.line(s, (44, 30, 20), (x0, y0), (x1, y1), 3)
        pygame.draw.line(s, (132, 96, 62), (x0, y0), (x1, y1), 1)
        fcol = (72, 148, 236) if (i + variant) % 2 == 0 else (218, 62, 64)
        pygame.draw.line(s, fcol, (x1, y1), (x1 - 2, y1 + 3), 2)
    return s


def _burnt_wheel(variant=0):
    """Charred broken wooden wagon wheel & burnt plank."""
    s = _surf(46, 38)
    _contact_shadow(s, 23, 28, 18, 6, 95)
    # Ash/char patch underneath
    ash = _surf(42, 18)
    pygame.draw.ellipse(ash, (24, 22, 22, 135), (2, 2, 38, 14))
    s.blit(ash, (2, 20))
    # Tilted wooden wheel ellipse
    pygame.draw.ellipse(s, (18, 14, 12), (8, 11, 30, 21), 5)
    pygame.draw.ellipse(s, (64, 44, 30), (9, 12, 28, 19), 3)
    # Spokes
    cx, cy = 23, 21
    for ang in (0, 0.8, 1.6, 2.4, 3.2, 4.0, 4.8):
        pygame.draw.line(s, (48, 32, 22), (cx, cy), (int(cx + math.cos(ang) * 13), int(cy + math.sin(ang) * 8)), 2)
    # Hub
    pygame.draw.circle(s, (22, 18, 16), (cx, cy), 4)
    pygame.draw.circle(s, (88, 68, 52), (cx, cy), 2)
    if variant % 2 == 1:
        # Burnt cross-plank + tiny ember glow
        pygame.draw.line(s, (34, 24, 20), (4, 30), (34, 24), 4)
        pygame.draw.circle(s, (186, 78, 32, 190), (24, 26), 2)
    return s


def _blood_puddle(variant=0):
    """Dark crimson/mud battle stain & splatter."""
    s = _surf(44, 28)
    rng = random.Random(f"hl_blood:{variant}")
    c_dark = (58, 14, 18, 145)
    c_mid = (96, 20, 24, 130)
    c_mud = (54, 40, 30, 110)
    pygame.draw.ellipse(s, c_mud, (4, 6, 36, 16))
    pygame.draw.ellipse(s, c_dark, (8, 7, 26, 13))
    pygame.draw.ellipse(s, c_mid, (12, 9, 16, 8))
    for _ in range(5):
        bx = rng.randint(4, 38)
        by = rng.randint(4, 22)
        br = rng.randint(2, 4)
        pygame.draw.circle(s, c_dark, (bx, by), br)
    return s


def _gauntlet_debris(variant=0):
    """Dropped Gothic steel gauntlet or greave."""
    s = _surf(28, 22)
    _contact_shadow(s, 14, 16, 9, 3, 78)
    if variant % 2 == 0:
        # Gauntlet
        _poly(s, _G_OUT, [(6, 12), (16, 8), (22, 11), (19, 17), (9, 17)])
        _poly(s, _G_MID, [(7, 12), (16, 9), (20, 11), (18, 16), (10, 16)])
        pygame.draw.line(s, _G_HI, (10, 11), (17, 10), 1)
    else:
        # Greave (shin plate)
        _poly(s, _G_OUT, [(5, 13), (22, 9), (24, 14), (7, 18)])
        _poly(s, _G_DARK, [(6, 13), (21, 10), (22, 13), (8, 17)])
        pygame.draw.line(s, _G_LIGHT, (8, 13), (20, 11), 1)
    return s


def _war_banner(faction="blue", frame=0):
    fp = _FACTION_PAL.get(faction, _FACTION_PAL["blue"])
    s = _surf(38, 66)
    _contact_shadow(s, 12, 60, 8, 3, 88)
    pygame.draw.line(s, (32, 24, 18), (12, 60), (15, 6), 4)
    pygame.draw.line(s, (108, 78, 52), (12, 60), (15, 6), 2)
    pygame.draw.circle(s, (222, 188, 96), (15, 5), 3)
    wave = (0, 3, 1, -2)[frame % 4]
    pts = [
        (16, 10),
        (30, 11 + wave // 2),
        (34, 19 + wave),
        (26, 24 + wave // 2),
        (33, 32 + wave),
        (24, 36 + wave // 2),
        (16, 31),
    ]
    _poly(s, (20, 24, 34), pts)
    _poly(s, fp["plume_d"], [(x, y) for x, y in pts])
    _poly(s, fp["plume"], [(17, 12), (28, 13 + wave // 2), (29, 21 + wave // 2), (17, 27)])
    pygame.draw.line(s, fp["plume_l"], (17, 13), (27, 14 + wave // 2), 2)
    return s


# ---------------------------------------------------------------------------
# Fortress & Keep Architecture Props
# ---------------------------------------------------------------------------
def _fortress_wall(variant=0):
    s = _surf(64, 72)
    _contact_shadow(s, 32, 66, 32, 6, 95)
    pygame.draw.rect(s, (24, 28, 36), (0, 14, 64, 54))
    pygame.draw.rect(s, (92, 98, 110), (1, 15, 62, 52))
    for row, ry in enumerate(range(20, 66, 10)):
        pygame.draw.line(s, (62, 68, 80), (1, ry), (63, ry), 1)
        off = 8 if row % 2 else 0
        for rx in range(off, 64, 16):
            pygame.draw.line(s, (62, 68, 80), (rx, ry), (rx, ry + 10), 1)
    pygame.draw.rect(s, (64, 76, 68), (1, 56, 62, 11))
    pygame.draw.rect(s, (74, 104, 78), (4 + variant * 6, 58, 14, 5), border_radius=2)
    pygame.draw.rect(s, (68, 96, 72), (38, 60, 12, 4), border_radius=2)
    pygame.draw.rect(s, (124, 132, 146), (0, 8, 64, 10))
    pygame.draw.line(s, (176, 184, 198), (0, 9), (64, 9), 2)
    for mx in (2, 18, 34, 50):
        pygame.draw.rect(s, (26, 30, 38), (mx, 1, 12, 11))
        pygame.draw.rect(s, (112, 120, 134), (mx + 1, 2, 10, 9))
        pygame.draw.line(s, (186, 196, 212), (mx + 1, 2), (mx + 10, 2), 2)
    return s


def _fortress_tower(variant=0):
    s = _surf(88, 138)
    _contact_shadow(s, 44, 130, 38, 10, 110)
    pygame.draw.rect(s, (22, 26, 34), (14, 34, 60, 98), border_radius=4)
    pygame.draw.rect(s, (96, 102, 116), (16, 36, 56, 94), border_radius=3)
    pygame.draw.rect(s, (132, 140, 156), (18, 36, 16, 94))
    pygame.draw.rect(s, (72, 78, 92), (54, 36, 18, 94))
    for ry in range(48, 126, 12):
        pygame.draw.line(s, (58, 64, 76), (16, ry), (72, ry), 1)
    for wy in (56, 84, 108):
        pygame.draw.rect(s, (22, 26, 36), (41, wy, 6, 12), border_radius=2)
        if wy == 56:
            pygame.draw.rect(s, (242, 196, 108), (42, wy + 2, 4, 5))
    pygame.draw.rect(s, (24, 28, 36), (8, 22, 72, 18), border_radius=3)
    pygame.draw.rect(s, (118, 126, 142), (10, 24, 68, 14), border_radius=2)
    for mx in (10, 26, 42, 58):
        pygame.draw.rect(s, (26, 30, 38), (mx, 14, 12, 12))
        pygame.draw.rect(s, (138, 146, 164), (mx + 1, 15, 10, 10))
    roof_col = (54, 82, 126) if variant % 2 == 0 else (112, 48, 52)
    _poly(s, (22, 24, 32), [(44, 0), (14, 22), (74, 22)])
    _poly(s, roof_col, [(44, 3), (17, 21), (71, 21)])
    _poly(s, tuple(min(255, c + 36) for c in roof_col), [(44, 3), (17, 21), (42, 21)])
    pygame.draw.circle(s, (226, 194, 106), (44, 3), 3)
    return s


def _fortress_gate(frame=0):
    s = _surf(96, 118)
    _contact_shadow(s, 48, 112, 44, 8, 110)
    pygame.draw.rect(s, (22, 26, 34), (4, 8, 88, 106), border_radius=6)
    pygame.draw.rect(s, (108, 116, 130), (6, 10, 84, 102), border_radius=5)
    pygame.draw.line(s, (176, 184, 200), (8, 12), (88, 12), 2)
    for mx in (8, 28, 48, 68):
        pygame.draw.rect(s, (26, 30, 38), (mx, 1, 16, 12))
        pygame.draw.rect(s, (124, 132, 148), (mx + 1, 2, 14, 10))
    arch_rect = (22, 34, 52, 78)
    if frame == 0:
        pygame.draw.rect(s, (20, 22, 30), arch_rect, border_top_left_radius=26, border_top_right_radius=26)
        for bx in range(28, 72, 8):
            pygame.draw.line(s, (68, 76, 92), (bx, 38), (bx, 110), 3)
        for by in (56, 74, 92):
            pygame.draw.line(s, (68, 76, 92), (24, by), (72, by), 3)
        glow = _surf(40, 40)
        pygame.draw.circle(glow, (186, 112, 255, 110), (20, 20), 18)
        s.blit(glow, (28, 56))
        pygame.draw.circle(s, (226, 198, 255), (48, 76), 10, 2)
        pygame.draw.rect(s, (242, 212, 124), (43, 73, 10, 9), border_radius=2)
        pygame.draw.arc(s, (242, 212, 124), (44, 67, 8, 9), 0, math.pi, 2)
    else:
        pygame.draw.rect(s, (34, 40, 48), arch_rect, border_top_left_radius=26, border_top_right_radius=26)
        pygame.draw.rect(s, (56, 66, 74), (26, 42, 44, 70), border_top_left_radius=22, border_top_right_radius=22)
        for bx in range(28, 72, 8):
            pygame.draw.line(s, (96, 106, 124), (bx, 36), (bx, 46), 3)
    return s


def _fortress_house(style=0, variant=0):
    widths = (96, 112, 88)
    heights = (98, 110, 92)
    w, h = widths[style % 3], heights[style % 3]
    s = _surf(w, h)
    _contact_shadow(s, w // 2, h - 6, w // 2 - 4, 8, 100)
    roof_cols = [
        ((52, 84, 132), (82, 124, 178)),
        ((146, 54, 48), (192, 84, 74)),
        ((94, 86, 78), (138, 128, 114)),
    ]
    rc_d, rc_l = roof_cols[style % 3]
    wall_top = h // 2 - 6
    wall_h = h - wall_top - 8
    pygame.draw.rect(s, (24, 28, 36), (10, wall_top, w - 20, wall_h), border_radius=3)
    pygame.draw.rect(s, (164, 158, 148), (12, wall_top + 2, w - 24, wall_h - 4), border_radius=2)
    pygame.draw.rect(s, (112, 118, 128), (12, wall_top + 2, 7, wall_h - 4))
    pygame.draw.rect(s, (112, 118, 128), (w - 19, wall_top + 2, 7, wall_h - 4))
    pygame.draw.line(s, (84, 58, 38), (12, wall_top + 18), (w - 12, wall_top + 18), 3)
    dx = w // 2 - 9
    pygame.draw.rect(s, (78, 52, 34), (dx, h - 28, 18, 20), border_top_left_radius=4, border_top_right_radius=4)
    pygame.draw.rect(s, (118, 82, 52), (dx + 2, h - 26, 14, 18), border_top_left_radius=3, border_top_right_radius=3)
    pygame.draw.circle(s, (232, 196, 108), (dx + 13, h - 17), 2)
    pygame.draw.rect(s, (124, 130, 142), (dx - 2, h - 9, 22, 4))
    for wx in (22, w - 34):
        pygame.draw.rect(s, (42, 36, 34), (wx, wall_top + 8, 12, 12), border_radius=2)
        pygame.draw.rect(s, (248, 212, 126), (wx + 2, wall_top + 10, 8, 8))
        pygame.draw.line(s, (62, 50, 42), (wx + 6, wall_top + 10), (wx + 6, wall_top + 18), 1)
    pygame.draw.ellipse(s, (96, 66, 42), (16, h - 15, 9, 8))
    pygame.draw.rect(s, (82, 86, 98), (w - 28, 10, 10, 26))
    pygame.draw.rect(s, (128, 134, 148), (w - 30, 8, 14, 5))
    _poly(s, (22, 24, 34), [(w // 2, 6), (4, wall_top + 8), (w - 4, wall_top + 8)])
    _poly(s, rc_d, [(w // 2, 9), (8, wall_top + 6), (w - 8, wall_top + 6)])
    _poly(s, rc_l, [(w // 2, 9), (8, wall_top + 6), (w // 2 - 2, wall_top + 6)])
    for ty in range(18, wall_top + 4, 9):
        pygame.draw.line(s, (28, 30, 40), (14, ty), (w - 14, ty), 1)
    return s


def _church(variant=0):
    s = _surf(148, 178)
    _contact_shadow(s, 74, 170, 66, 12, 110)
    pygame.draw.rect(s, (24, 28, 36), (18, 76, 112, 94), border_radius=4)
    pygame.draw.rect(s, (172, 174, 180), (20, 78, 108, 90), border_radius=3)
    pygame.draw.rect(s, (142, 146, 154), (94, 78, 34, 90))
    for bx in (24, 50, 92, 118):
        pygame.draw.rect(s, (126, 130, 140), (bx, 82, 8, 86))
    _poly(s, (22, 26, 36), [(74, 48), (12, 82), (136, 82)])
    _poly(s, (56, 78, 118), [(74, 52), (16, 80), (132, 80)])
    _poly(s, (88, 118, 166), [(74, 52), (16, 80), (74, 80)])
    pygame.draw.rect(s, (24, 28, 36), (52, 26, 44, 110))
    pygame.draw.rect(s, (186, 188, 194), (54, 28, 40, 106))
    pygame.draw.rect(s, (148, 152, 162), (76, 28, 18, 106))
    _poly(s, (22, 26, 36), [(74, 6), (48, 32), (100, 32)])
    _poly(s, (54, 82, 128), [(74, 9), (51, 31), (97, 31)])
    pygame.draw.line(s, (242, 206, 108), (74, 1), (74, 13), 3)
    pygame.draw.line(s, (242, 206, 108), (69, 6), (79, 6), 3)
    glow = _surf(40, 40)
    pygame.draw.circle(glow, (126, 198, 255, 85), (20, 20), 17)
    s.blit(glow, (54, 82))
    pygame.draw.circle(s, (46, 52, 68), (74, 102), 13)
    pygame.draw.circle(s, (96, 172, 242), (74, 102), 10)
    pygame.draw.circle(s, (242, 206, 106), (74, 102), 5)
    pygame.draw.rect(s, (68, 46, 32), (61, 130, 26, 38), border_top_left_radius=13, border_top_right_radius=13)
    pygame.draw.rect(s, (108, 76, 50), (64, 133, 20, 35), border_top_left_radius=10, border_top_right_radius=10)
    pygame.draw.rect(s, (142, 146, 156), (56, 165, 36, 5))
    for wx in (35, 106):
        pygame.draw.rect(s, (46, 52, 68), (wx, 98, 9, 24), border_top_left_radius=5, border_top_right_radius=5)
        pygame.draw.rect(s, (128, 196, 252), (wx + 2, 100, 5, 20), border_top_left_radius=3, border_top_right_radius=3)
    return s


def _training_camp(variant=0):
    s = _surf(138, 104)
    _contact_shadow(s, 69, 92, 62, 12, 65)
    pygame.draw.ellipse(s, (132, 112, 82), (8, 28, 122, 68))
    pygame.draw.ellipse(s, (152, 130, 96), (14, 34, 110, 56))
    _poly(s, (26, 26, 34), [(42, 12), (10, 52), (74, 52)])
    _poly(s, (218, 212, 196), [(42, 15), (14, 50), (70, 50)])
    _poly(s, (66, 112, 182), [(42, 15), (14, 50), (34, 50)])
    _poly(s, (46, 36, 28), [(35, 50), (42, 32), (49, 50)])
    pygame.draw.line(s, (92, 66, 42), (76, 44), (126, 44), 4)
    for fx in (78, 94, 110, 124):
        pygame.draw.rect(s, (74, 52, 34), (fx, 38, 5, 16))
    pygame.draw.line(s, (88, 62, 38), (112, 54), (106, 76), 3)
    pygame.draw.line(s, (88, 62, 38), (112, 54), (120, 76), 3)
    pygame.draw.ellipse(s, (236, 228, 206), (102, 46, 20, 22))
    pygame.draw.ellipse(s, (198, 52, 54), (106, 50, 12, 14))
    pygame.draw.ellipse(s, (242, 206, 86), (109, 53, 6, 8))
    pygame.draw.rect(s, (92, 64, 38), (74, 62, 6, 24))
    pygame.draw.line(s, (112, 78, 48), (64, 66), (90, 66), 5)
    pygame.draw.circle(s, (182, 152, 112), (77, 56), 6)
    pygame.draw.rect(s, (82, 58, 36), (26, 66, 28, 4))
    pygame.draw.rect(s, (82, 58, 36), (26, 78, 28, 4))
    for sx in (31, 39, 47):
        pygame.draw.line(s, (196, 206, 222), (sx, 56), (sx, 82), 2)
    return s


def _fortress_shop(style=0):
    s = _surf(76, 68)
    _contact_shadow(s, 38, 62, 34, 6, 95)
    pygame.draw.rect(s, (68, 46, 30), (10, 20, 5, 42))
    pygame.draw.rect(s, (68, 46, 30), (61, 20, 5, 42))
    pygame.draw.rect(s, (34, 24, 18), (8, 38, 60, 24), border_radius=2)
    pygame.draw.rect(s, (118, 82, 50), (10, 40, 56, 20))
    pygame.draw.circle(s, (226, 64, 72), (22, 37), 4)
    pygame.draw.circle(s, (72, 156, 236), (31, 37), 4)
    pygame.draw.rect(s, (232, 214, 166), (40, 34, 10, 6), border_radius=1)
    pygame.draw.circle(s, (98, 214, 128), (55, 37), 4)
    palettes = [
        ((46, 108, 198), (236, 232, 220)),
        ((186, 52, 56), (242, 232, 212)),
        ((206, 152, 46), (244, 238, 224)),
        ((118, 72, 178), (236, 232, 240)),
    ]
    c1, c2 = palettes[style % len(palettes)]
    for i in range(6):
        col = c1 if i % 2 == 0 else c2
        x0 = 6 + i * 11
        _poly(s, col, [(x0, 12), (x0 + 11, 12), (x0 + 12, 26), (x0 - 1, 26)])
    pygame.draw.rect(s, (26, 24, 30), (5, 11, 66, 16), 2)
    return s


def _fortress_forge(frame=0):
    s = _surf(104, 88)
    _contact_shadow(s, 52, 82, 46, 8, 100)
    pygame.draw.rect(s, (24, 28, 36), (14, 24, 54, 56), border_radius=4)
    pygame.draw.rect(s, (88, 92, 104), (16, 26, 50, 52), border_radius=3)
    pygame.draw.rect(s, (24, 28, 36), (24, 4, 22, 26))
    pygame.draw.rect(s, (78, 82, 94), (26, 6, 18, 22))
    glow_r = 16 + (frame % 2) * 3
    gl = _surf(glow_r * 2 + 8, glow_r * 2 + 8)
    pygame.draw.circle(gl, (255, 146, 52, 95), (glow_r + 4, glow_r + 4), glow_r)
    s.blit(gl, (41 - glow_r - 4, 62 - glow_r - 4))
    pygame.draw.rect(s, (30, 18, 14), (28, 50, 26, 24), border_top_left_radius=12, border_top_right_radius=12)
    flame_h = (12, 16, 14, 18)[frame % 4]
    _poly(s, (255, 128, 34), [(32, 72), (41, 72 - flame_h), (50, 72)])
    _poly(s, (255, 224, 104), [(36, 72), (41, 72 - flame_h + 5), (46, 72)])
    pygame.draw.rect(s, (78, 54, 34), (76, 66, 14, 14))
    _poly(s, (26, 30, 38), [(71, 58), (97, 58), (92, 66), (76, 66)])
    _poly(s, (108, 116, 132), [(73, 59), (95, 59), (91, 65), (77, 65)])
    pygame.draw.rect(s, (78, 54, 36), (72, 34, 24, 16), border_radius=2)
    pygame.draw.rect(s, (62, 132, 198), (74, 36, 20, 12))
    return s


def _grand_waterfall(frame=0):
    s = _surf(192, 140)
    pygame.draw.rect(s, (56, 62, 74), (0, 0, 192, 104))
    pygame.draw.rect(s, (84, 92, 106), (0, 0, 192, 18))
    pygame.draw.line(s, (148, 158, 174), (0, 2), (192, 2), 3)
    pygame.draw.rect(s, (38, 108, 188), (22, 8, 148, 114))
    pygame.draw.rect(s, (66, 156, 228), (30, 8, 132, 112))
    off = (frame * 14) % 28
    for sx in range(32, 160, 14):
        for sy in range(-28 + off, 118, 28):
            col = (194, 234, 255) if (sx // 14) % 2 == 0 else (128, 204, 248)
            pygame.draw.line(s, col, (sx, max(8, sy)), (sx, min(118, sy + 18)), 4)
    for fx in range(24, 168, 14):
        pygame.draw.ellipse(s, (222, 244, 255), (fx, 4 + (frame % 2), 18, 10))
    for fx in range(12, 174, 16):
        rad = 10 + ((fx + frame * 7) % 6)
        pygame.draw.ellipse(s, (206, 238, 255, 220), (fx, 110 - rad // 2, 26, rad))
    return s




# ---------------------------------------------------------------------------
# Upgraded Dense Fortress Keep Architecture & Props (Q1-Q14)
# ---------------------------------------------------------------------------
def _townhouse_row_base(variant=0):
    """Row of 3 attached medieval townhouses (184x108)."""
    w, h = 184, 108
    s = _surf(w, h)
    _contact_shadow(s, w // 2, h - 5, 86, 9, 104)
    pal_sets = [
        (((54, 82, 128), (82, 118, 168)), ((142, 56, 48), (186, 86, 74)), ((88, 82, 74), (128, 120, 108))),
        (((136, 62, 52), (178, 92, 78)), ((62, 86, 122), (96, 126, 168)), ((104, 78, 56), (146, 114, 84))),
        (((84, 80, 72), (124, 118, 106)), ((52, 88, 118), (84, 126, 162)), ((132, 54, 52), (174, 84, 78))),
    ]
    roofs = pal_sets[variant % len(pal_sets)]
    plasters = [(164, 156, 142), (154, 146, 134), (170, 162, 148)]
    seg_w = 56
    for i in range(3):
        x0 = 8 + i * seg_w
        y_off = (0, -6, 2)[(i + variant) % 3]
        wall_top = 46 + y_off
        wall_h = h - 7 - wall_top
        rc_d, rc_l = roofs[i]
        # Plaster & stone body
        pygame.draw.rect(s, (22, 24, 32), (x0, wall_top, seg_w, wall_h))
        pygame.draw.rect(s, plasters[(i + variant) % 3], (x0 + 2, wall_top + 2, seg_w - 4, wall_h - 4))
        # Stone base foundation
        pygame.draw.rect(s, (96, 100, 110), (x0 + 2, h - 22, seg_w - 4, 13))
        pygame.draw.line(s, (66, 70, 80), (x0 + 2, h - 22), (x0 + seg_w - 2, h - 22), 1)
        # Half-timber beams
        pygame.draw.line(s, (78, 54, 36), (x0 + 2, wall_top + 19), (x0 + seg_w - 2, wall_top + 19), 3)
        pygame.draw.line(s, (78, 54, 36), (x0 + 2, wall_top + 2), (x0 + 2, h - 9), 3)
        pygame.draw.line(s, (78, 54, 36), (x0 + seg_w - 3, wall_top + 2), (x0 + seg_w - 3, h - 9), 3)
        # Upper warm glowing windows
        for wx in (x0 + 10, x0 + seg_w - 22):
            pygame.draw.rect(s, (44, 36, 32), (wx, wall_top + 6, 11, 10), border_radius=1)
            pygame.draw.rect(s, (246, 206, 116), (wx + 2, wall_top + 8, 7, 6))
        # Door
        dx = x0 + seg_w // 2 - 7
        pygame.draw.rect(s, (64, 42, 28), (dx, h - 26, 14, 17), border_top_left_radius=3, border_top_right_radius=3)
        pygame.draw.rect(s, (108, 74, 46), (dx + 2, h - 24, 10, 15), border_top_left_radius=2, border_top_right_radius=2)
        pygame.draw.circle(s, (226, 192, 104), (dx + 9, h - 16), 1)
        # Flower box under window
        if i == 1:
            pygame.draw.rect(s, (76, 52, 34), (x0 + 9, wall_top + 16, 13, 4))
            pygame.draw.circle(s, (216, 76, 86), (x0 + 12, wall_top + 15), 2)
            pygame.draw.circle(s, (242, 212, 92), (x0 + 17, wall_top + 15), 2)
        # Chimney
        if i in (0, 2):
            cx = x0 + (12 if i == 0 else seg_w - 20)
            pygame.draw.rect(s, (82, 86, 98), (cx, wall_top - 36, 9, 24))
            pygame.draw.rect(s, (124, 130, 144), (cx - 2, wall_top - 38, 13, 4))
        # Steep gable roof
        peak_y = 14 + y_off
        _poly(s, (22, 24, 32), [(x0 + seg_w // 2, peak_y), (x0 - 2, wall_top + 4), (x0 + seg_w + 2, wall_top + 4)])
        _poly(s, rc_d, [(x0 + seg_w // 2, peak_y + 3), (x0 + 1, wall_top + 2), (x0 + seg_w - 1, wall_top + 2)])
        _poly(s, rc_l, [(x0 + seg_w // 2, peak_y + 3), (x0 + 1, wall_top + 2), (x0 + seg_w // 2 - 1, wall_top + 2)])
        for ty in range(peak_y + 10, wall_top + 2, 8):
            pygame.draw.line(s, (28, 30, 40), (x0 + 6, ty), (x0 + seg_w - 6, ty), 1)
    return s


def _townhouse_row(variant=0):
    """Row of 3 attached medieval townhouses scaled +40% (258x152)."""
    base = _townhouse_row_base(variant)
    nw = int(round(base.get_width() * 1.4))
    nh = int(round(base.get_height() * 1.4))
    return pygame.transform.smoothscale(base, (nw, nh))


def _townhouse_row_back_base(variant=0):
    """Back facade of 3 attached medieval townhouses (184x108), roofs & chimneys mirrored."""
    w, h = 184, 108
    s = _surf(w, h)
    _contact_shadow(s, w // 2, h - 5, 86, 8, 92)
    pal_sets = [
        (((54, 82, 128), (82, 118, 168)), ((142, 56, 48), (186, 86, 74)), ((88, 82, 74), (128, 120, 108))),
        (((136, 62, 52), (178, 92, 78)), ((62, 86, 122), (96, 126, 168)), ((104, 78, 56), (146, 114, 84))),
        (((84, 80, 72), (124, 118, 106)), ((52, 88, 118), (84, 126, 162)), ((132, 54, 52), (174, 84, 78))),
    ]
    # Reverse roof order so back aligns logically with front silhouette when viewed from north
    roofs = list(reversed(pal_sets[variant % len(pal_sets)]))
    plasters = [(146, 138, 126), (138, 132, 120), (152, 144, 132)]
    seg_w = 56
    for i in range(3):
        x0 = 8 + i * seg_w
        src_i = 2 - i
        y_off = (0, -6, 2)[(src_i + variant) % 3]
        wall_top = 46 + y_off
        wall_h = h - 7 - wall_top
        rc_d, rc_l = roofs[i]
        # Slightly darker back plaster wall
        pygame.draw.rect(s, (22, 24, 32), (x0, wall_top, seg_w, wall_h))
        pygame.draw.rect(s, plasters[(src_i + variant) % 3], (x0 + 2, wall_top + 2, seg_w - 4, wall_h - 4))
        # Damp stone base foundation + moss stains
        pygame.draw.rect(s, (78, 84, 92), (x0 + 2, h - 22, seg_w - 4, 13))
        pygame.draw.ellipse(s, (60, 78, 56, 120), (x0 + 6, h - 18, 16, 7))
        pygame.draw.ellipse(s, (56, 74, 54, 110), (x0 + 30, h - 16, 18, 6))
        pygame.draw.line(s, (58, 62, 70), (x0 + 2, h - 22), (x0 + seg_w - 2, h - 22), 1)
        # Half-timber framing
        pygame.draw.line(s, (66, 48, 32), (x0 + 2, wall_top + 19), (x0 + seg_w - 2, wall_top + 19), 2)
        pygame.draw.line(s, (66, 48, 32), (x0 + 2, wall_top + 2), (x0 + 2, h - 9), 2)
        pygame.draw.line(s, (66, 48, 32), (x0 + seg_w - 3, wall_top + 2), (x0 + seg_w - 3, h - 9), 2)
        # Gutter downspout on side seam
        pygame.draw.line(s, (52, 56, 66), (x0 + 4, wall_top + 3), (x0 + 4, h - 10), 2)
        # Small shuttered / barred back windows (dimmer, curtains)
        for wx in (x0 + 12, x0 + seg_w - 22):
            pygame.draw.rect(s, (38, 32, 28), (wx, wall_top + 8, 9, 8), border_radius=1)
            if (i + variant) % 2 == 0 and wx == x0 + 12:
                pygame.draw.rect(s, (164, 142, 98), (wx + 2, wall_top + 10, 5, 4))
            else:
                pygame.draw.rect(s, (62, 58, 64), (wx + 2, wall_top + 10, 5, 4))
                pygame.draw.line(s, (36, 36, 42), (wx + 4, wall_top + 9), (wx + 4, wall_top + 15), 1)
        # Simple wooden back door
        dx = x0 + seg_w // 2 - 5
        pygame.draw.rect(s, (54, 38, 26), (dx, h - 23, 11, 14))
        pygame.draw.rect(s, (88, 62, 42), (dx + 2, h - 21, 7, 12))
        pygame.draw.line(s, (48, 32, 22), (dx + 2, h - 15), (dx + 9, h - 15), 1)
        # Ivy / climbing vines
        if i in (0, 2):
            vx = x0 + (seg_w - 10 if i == 0 else 8)
            for vy in range(wall_top + 6, h - 12, 6):
                pygame.draw.circle(s, (48, 82, 46), (vx + (vy % 4), vy), 3)
                pygame.draw.circle(s, (68, 108, 62), (vx + (vy % 3) + 1, vy - 1), 2)
        # Back-alley clutter: firewood, crates/sacks, clothesline
        if i == 0:
            # Firewood stack
            pygame.draw.rect(s, (92, 62, 38), (x0 + 6, h - 15, 14, 7))
            for lx in (x0 + 8, x0 + 12, x0 + 16):
                pygame.draw.circle(s, (132, 96, 62), (lx, h - 11), 2)
        elif i == 1:
            # Clothesline
            pygame.draw.line(s, (68, 62, 54), (x0 + 6, wall_top + 24), (x0 + seg_w - 6, wall_top + 26), 1)
            pygame.draw.rect(s, (192, 184, 168), (x0 + 14, wall_top + 25, 6, 8))
            pygame.draw.rect(s, (124, 142, 164), (x0 + 26, wall_top + 26, 7, 7))
        else:
            # Wooden crate & burlap sack
            pygame.draw.rect(s, (104, 74, 44), (x0 + 34, h - 17, 10, 9))
            pygame.draw.line(s, (64, 44, 24), (x0 + 34, h - 17), (x0 + 44, h - 8), 1)
            pygame.draw.ellipse(s, (152, 134, 98), (x0 + 26, h - 15, 9, 7))
        # Mirrored double chimneys on roofs
        if src_i in (0, 2):
            cx = x0 + (seg_w - 20 if src_i == 0 else 12)
            pygame.draw.rect(s, (74, 78, 90), (cx, wall_top - 36, 9, 24))
            pygame.draw.rect(s, (112, 118, 132), (cx - 2, wall_top - 38, 13, 4))
            # Thin chimney smoke wisp
            pygame.draw.circle(s, (198, 202, 210, 88), (cx + 4, wall_top - 42), 3)
            pygame.draw.circle(s, (212, 216, 224, 56), (cx + 7, wall_top - 47), 4)
        # Steep gable roof (lit from opposite side to show back shading)
        peak_y = 14 + y_off
        _poly(s, (22, 24, 32), [(x0 + seg_w // 2, peak_y), (x0 - 2, wall_top + 4), (x0 + seg_w + 2, wall_top + 4)])
        _poly(s, rc_d, [(x0 + seg_w // 2, peak_y + 3), (x0 + 1, wall_top + 2), (x0 + seg_w - 1, wall_top + 2)])
        _poly(s, rc_l, [(x0 + seg_w // 2, peak_y + 3), (x0 + seg_w // 2 + 1, wall_top + 2), (x0 + seg_w - 1, wall_top + 2)])
        for ty in range(peak_y + 10, wall_top + 2, 8):
            pygame.draw.line(s, (26, 28, 36), (x0 + 6, ty), (x0 + seg_w - 6, ty), 1)
    return s


def _townhouse_row_back(variant=0):
    """Back facade of 3 attached townhouses scaled +40% (258x152)."""
    base = _townhouse_row_back_base(variant)
    nw = int(round(base.get_width() * 1.4))
    nh = int(round(base.get_height() * 1.4))
    return pygame.transform.smoothscale(base, (nw, nh))


def _barracks(variant=0):
    """Fortified stone military barracks (162x106)."""
    w, h = 162, 106
    s = _surf(w, h)
    _contact_shadow(s, w // 2, h - 5, 76, 9, 108)
    # Stone walls
    pygame.draw.rect(s, (22, 26, 34), (8, 38, w - 16, 60), border_radius=3)
    pygame.draw.rect(s, (108, 114, 126), (10, 40, w - 20, 56), border_radius=2)
    pygame.draw.rect(s, (82, 88, 100), (10, 74, w - 20, 22))
    for ry in range(48, 94, 10):
        pygame.draw.line(s, (66, 72, 84), (10, ry), (w - 10, ry), 1)
    # Slate pitched roof with battlements
    _poly(s, (22, 26, 34), [(w // 2, 8), (2, 42), (w - 2, 42)])
    _poly(s, (62, 76, 104), [(w // 2, 12), (6, 40), (w - 6, 40)])
    _poly(s, (88, 106, 138), [(w // 2, 12), (6, 40), (w // 2, 40)])
    for mx in range(12, w - 18, 18):
        pygame.draw.rect(s, (24, 28, 36), (mx, 34, 11, 8))
        pygame.draw.rect(s, (124, 132, 146), (mx + 1, 35, 9, 6))
    # Double wooden reinforced door
    dx = w // 2 - 14
    pygame.draw.rect(s, (34, 24, 18), (dx, 66, 28, 32), border_top_left_radius=8, border_top_right_radius=8)
    pygame.draw.rect(s, (98, 68, 42), (dx + 3, 69, 22, 29), border_top_left_radius=6, border_top_right_radius=6)
    pygame.draw.line(s, (42, 30, 20), (w // 2, 69), (w // 2, 98), 2)
    pygame.draw.rect(s, (132, 138, 152), (dx - 3, 95, 34, 4))
    # Narrow lit barrack windows
    for wx in (26, 48, 104, 126):
        pygame.draw.rect(s, (32, 34, 42), (wx, 54, 10, 14), border_radius=2)
        pygame.draw.rect(s, (242, 198, 112), (wx + 2, 56, 6, 10))
        pygame.draw.line(s, (56, 48, 42), (wx + 5, 56), (wx + 5, 66), 1)
    # Flanking blue/red garrison shields
    for sx, col in ((56, (44, 108, 206)), (96, (192, 48, 52))):
        _poly(s, (22, 24, 32), [(sx, 68), (sx + 10, 68), (sx + 10, 77), (sx + 5, 83), (sx, 77)])
        _poly(s, col, [(sx + 1, 69), (sx + 9, 69), (sx + 9, 76), (sx + 5, 81), (sx + 1, 76)])
        pygame.draw.line(s, (226, 192, 96), (sx + 5, 70), (sx + 5, 80), 1)
    return s


def _keep_hall(frame=0):
    """Grand Commander Keep Hall behind the waterfall (216x152)."""
    w, h = 216, 152
    s = _surf(w, h)
    _contact_shadow(s, w // 2, h - 6, 100, 12, 115)
    # Side wings
    pygame.draw.rect(s, (22, 26, 34), (18, 56, 180, 88), border_radius=4)
    pygame.draw.rect(s, (118, 124, 138), (20, 58, 176, 84), border_radius=3)
    pygame.draw.rect(s, (92, 98, 112), (140, 58, 56, 84))
    for ry in range(70, 140, 12):
        pygame.draw.line(s, (74, 80, 94), (20, ry), (196, ry), 1)
    # Twin corner turrets
    for tx, col in ((8, (54, 84, 132)), (168, (132, 48, 52))):
        pygame.draw.rect(s, (22, 26, 34), (tx, 26, 40, 118), border_radius=3)
        pygame.draw.rect(s, (110, 118, 132), (tx + 2, 28, 36, 114), border_radius=2)
        pygame.draw.rect(s, (142, 150, 166), (tx + 4, 28, 10, 114))
        _poly(s, (22, 24, 32), [(tx + 20, 0), (tx - 2, 30), (tx + 42, 30)])
        _poly(s, col, [(tx + 20, 3), (tx + 1, 29), (tx + 39, 29)])
        pygame.draw.circle(s, (232, 196, 106), (tx + 20, 3), 3)
        # Turret window
        pygame.draw.rect(s, (30, 32, 42), (tx + 16, 48, 8, 14), border_radius=2)
        pygame.draw.rect(s, (248, 210, 118), (tx + 18, 50, 4, 10))
    # Central main hall & spire roof
    _poly(s, (22, 24, 32), [(w // 2, 16), (34, 62), (w - 34, 62)])
    _poly(s, (56, 82, 126), [(w // 2, 20), (38, 60), (w - 38, 60)])
    _poly(s, (88, 122, 172), [(w // 2, 20), (38, 60), (w // 2, 60)])
    pygame.draw.line(s, (236, 202, 108), (w // 2, 10), (w // 2, 24), 3)
    # Grand arched doorway
    pygame.draw.rect(s, (26, 28, 36), (w // 2 - 22, 92, 44, 52), border_top_left_radius=22, border_top_right_radius=22)
    pygame.draw.rect(s, (84, 58, 36), (w // 2 - 18, 96, 36, 48), border_top_left_radius=18, border_top_right_radius=18)
    pygame.draw.line(s, (42, 30, 20), (w // 2, 96), (w // 2, 144), 2)
    pygame.draw.rect(s, (152, 158, 172), (w // 2 - 26, 140, 52, 5))
    # Glowing Gothic rose window above door
    glow = _surf(38, 38)
    ga = 80 + (frame % 2) * 18
    pygame.draw.circle(glow, (148, 206, 255, ga), (19, 19), 16)
    s.blit(glow, (w // 2 - 19, 58))
    pygame.draw.circle(s, (40, 46, 62), (w // 2, 77), 11)
    pygame.draw.circle(s, (112, 182, 248), (w // 2, 77), 8)
    pygame.draw.circle(s, (242, 208, 112), (w // 2, 77), 4)
    # Animated fluttering crest banners on front wall
    sw = (0, 2, 1, -2)[frame % 4]
    for bx, col in ((64, (44, 108, 212)), (142, (196, 44, 48))):
        _poly(s, (24, 24, 32), [(bx, 76), (bx + 12, 76), (bx + 12 + sw, 106), (bx + 6 + sw, 98), (bx + sw, 106)])
        _poly(s, col, [(bx + 1, 77), (bx + 11, 77), (bx + 11 + sw, 103), (bx + 6 + sw, 96), (bx + 1 + sw, 103)])
    return s


def _forge_warehouse(variant=0):
    """Timber & stone ore/coal warehouse shed next to forge (134x92)."""
    w, h = 134, 92
    s = _surf(w, h)
    _contact_shadow(s, w // 2, h - 5, 62, 8, 98)
    # Back stone wall & timber frame
    pygame.draw.rect(s, (24, 26, 34), (10, 34, 114, 52), border_radius=2)
    pygame.draw.rect(s, (94, 92, 96), (12, 36, 110, 48))
    # Open shed bay on left
    pygame.draw.rect(s, (42, 34, 28), (18, 46, 48, 38))
    # Stacked ore crates & coal inside bay
    pygame.draw.rect(s, (108, 76, 46), (22, 62, 18, 18))
    pygame.draw.rect(s, (78, 54, 32), (22, 62, 18, 18), 2)
    pygame.draw.ellipse(s, (38, 40, 46), (42, 66, 20, 14))
    pygame.draw.circle(s, (186, 112, 62), (48, 70), 3)
    # Timber logs stacked on right
    for ly in (72, 64, 56):
        for lx in range(74, 110, 9):
            pygame.draw.ellipse(s, (38, 26, 18), (lx, ly, 10, 9))
            pygame.draw.ellipse(s, (118, 82, 50), (lx + 1, ly + 1, 8, 7))
            pygame.draw.ellipse(s, (168, 128, 86), (lx + 2, ly + 2, 5, 4))
    # Slanted wooden roof
    _poly(s, (24, 22, 26), [(4, 36), (12, 12), (122, 12), (130, 36)])
    _poly(s, (92, 64, 42), [(8, 34), (15, 15), (119, 15), (126, 34)])
    for ry in (19, 25, 31):
        pygame.draw.line(s, (62, 42, 28), (12, ry), (122, ry), 2)
    return s


def _inn_hall(variant=0):
    """Cozy Fortress Inn / Tavern with hanging mug sign (142x112)."""
    w, h = 142, 112
    s = _surf(w, h)
    _contact_shadow(s, w // 2, h - 5, 66, 9, 105)
    # Walls
    pygame.draw.rect(s, (22, 26, 34), (12, 44, 118, 62), border_radius=3)
    pygame.draw.rect(s, (176, 162, 138), (14, 46, 114, 58))
    pygame.draw.rect(s, (104, 106, 116), (14, 82, 114, 22))
    # Timber beams
    pygame.draw.line(s, (82, 54, 34), (14, 68), (128, 68), 3)
    for tx in (14, 44, 96, 126):
        pygame.draw.line(s, (82, 54, 34), (tx, 46), (tx, 104), 3)
    # Warm inviting arched door
    dx = w // 2 - 12
    pygame.draw.rect(s, (64, 40, 26), (dx, 74, 24, 30), border_top_left_radius=8, border_top_right_radius=8)
    pygame.draw.rect(s, (118, 78, 44), (dx + 2, 76, 20, 28), border_top_left_radius=6, border_top_right_radius=6)
    pygame.draw.circle(s, (236, 198, 106), (dx + 17, 90), 2)
    # Glowing tavern windows
    for wx in (22, 104):
        pygame.draw.rect(s, (42, 34, 30), (wx, 52, 16, 12), border_radius=2)
        pygame.draw.rect(s, (255, 204, 102), (wx + 2, 54, 12, 8))
        pygame.draw.line(s, (64, 48, 36), (wx + 8, 54), (wx + 8, 62), 1)
    # Hanging Inn sign (gold mug)
    pygame.draw.line(s, (42, 36, 32), (104, 72), (126, 72), 3)
    pygame.draw.rect(s, (64, 44, 28), (112, 74, 14, 14), border_radius=2)
    pygame.draw.rect(s, (236, 194, 92), (115, 77, 8, 8), border_radius=1)
    # Chimney
    pygame.draw.rect(s, (86, 88, 100), (24, 6, 12, 28))
    pygame.draw.rect(s, (132, 136, 148), (22, 4, 16, 5))
    # Steep warm terracotta/brown roof
    _poly(s, (22, 22, 30), [(w // 2, 8), (4, 48), (w - 4, 48)])
    _poly(s, (132, 62, 46), [(w // 2, 12), (8, 46), (w - 8, 46)])
    _poly(s, (168, 88, 66), [(w // 2, 12), (8, 46), (w // 2, 46)])
    for ty in range(20, 44, 8):
        pygame.draw.line(s, (36, 26, 24), (16, ty), (w - 16, ty), 1)
    return s


def _stone_arch(variant=0):
    """Walkable district divider stone archway (96x86)."""
    s = _surf(96, 86)
    _contact_shadow(s, 14, 80, 12, 4, 90)
    _contact_shadow(s, 82, 80, 12, 4, 90)
    # Pillars
    for px in (4, 72):
        pygame.draw.rect(s, (24, 28, 36), (px, 18, 20, 64), border_radius=2)
        pygame.draw.rect(s, (108, 114, 128), (px + 2, 20, 16, 60))
        pygame.draw.line(s, (152, 160, 174), (px + 3, 22), (px + 3, 78), 2)
    # Overhead arch span
    pygame.draw.rect(s, (24, 28, 36), (2, 4, 92, 22), border_radius=4)
    pygame.draw.rect(s, (118, 124, 138), (4, 6, 88, 18), border_radius=3)
    pygame.draw.line(s, (172, 180, 196), (6, 8), (90, 8), 2)
    # Keystone crest
    _poly(s, (136, 144, 158), [(48, 3), (40, 18), (56, 18)])
    if variant % 2 == 0:
        pygame.draw.circle(s, (72, 134, 222), (48, 12), 4)
    else:
        pygame.draw.circle(s, (212, 74, 78), (48, 12), 4)
    return s


def _knight_statue(variant=0):
    """Heroic knight stone monument on pedestal (48x78)."""
    s = _surf(48, 78)
    _contact_shadow(s, 24, 72, 18, 5, 100)
    # Pedestal
    pygame.draw.rect(s, (26, 30, 38), (8, 50, 32, 24), border_radius=2)
    pygame.draw.rect(s, (132, 136, 146), (10, 52, 28, 20))
    pygame.draw.rect(s, (162, 166, 176), (8, 48, 32, 6))
    pygame.draw.rect(s, (112, 116, 126), (14, 58, 20, 8))
    # Carved stone knight figure
    pygame.draw.rect(s, (124, 130, 140), (19, 30, 10, 20), border_radius=2)
    _poly(s, (154, 160, 172), [(16, 22), (32, 22), (29, 36), (19, 36)])
    pygame.draw.circle(s, (164, 170, 182), (24, 16), 6)
    pygame.draw.line(s, (68, 72, 82), (20, 16), (28, 16), 2)
    # Stone sword planted in front
    pygame.draw.line(s, (192, 198, 210), (24, 24), (24, 52), 3)
    pygame.draw.line(s, (176, 182, 194), (18, 29), (30, 29), 2)
    return s


def _market_carpet(variant=0):
    """Colorful woven cloth mat under shop stalls (88x42)."""
    s = _surf(88, 42)
    pals = [
        ((42, 92, 168), (222, 188, 96)),
        ((164, 48, 52), (236, 206, 132)),
        ((58, 126, 78), (226, 198, 116)),
        ((134, 68, 156), (228, 198, 128)),
    ]
    c_main, c_trim = pals[variant % len(pals)]
    pygame.draw.rect(s, (24, 22, 24, 140), (4, 6, 80, 30), border_radius=3)
    pygame.draw.rect(s, c_main, (5, 7, 78, 28), border_radius=2)
    pygame.draw.rect(s, c_trim, (9, 11, 70, 20), 2)
    # Tassels on sides
    for ty in range(10, 34, 6):
        pygame.draw.line(s, c_trim, (2, ty), (5, ty), 2)
        pygame.draw.line(s, c_trim, (83, ty), (86, ty), 2)
    return s


def _flower_planter(variant=0):
    """Stone planter box filled with colorful blooms (36x28)."""
    s = _surf(36, 28)
    _contact_shadow(s, 18, 24, 15, 4, 80)
    pygame.draw.rect(s, (28, 30, 38), (4, 13, 28, 12), border_radius=2)
    pygame.draw.rect(s, (134, 138, 146), (5, 14, 26, 10))
    pygame.draw.ellipse(s, (56, 98, 58), (6, 7, 24, 11))
    cols = [(228, 86, 96), (244, 212, 92), (112, 168, 248)]
    c = cols[variant % len(cols)]
    for fx, fy in ((11, 10), (18, 8), (24, 11), (15, 13), (21, 12)):
        pygame.draw.circle(s, c, (fx, fy), 2)
    return s


def _hedge_row(variant=0):
    """Trimmed garden hedge (50x28)."""
    s = _surf(50, 28)
    _contact_shadow(s, 25, 24, 22, 4, 84)
    c_d = (36, 74, 42) if variant % 2 == 0 else (42, 82, 46)
    c_l = (62, 118, 66) if variant % 2 == 0 else (72, 128, 72)
    pygame.draw.rect(s, (20, 36, 24), (3, 6, 44, 18), border_radius=6)
    pygame.draw.rect(s, c_d, (5, 8, 40, 14), border_radius=5)
    pygame.draw.rect(s, c_l, (7, 9, 36, 7), border_radius=3)
    return s


def _wooden_bench(variant=0):
    """Resting wooden bench (42x22)."""
    s = _surf(42, 22)
    _contact_shadow(s, 21, 19, 18, 3, 82)
    pygame.draw.rect(s, (42, 30, 20), (6, 12, 5, 8))
    pygame.draw.rect(s, (42, 30, 20), (31, 12, 5, 8))
    pygame.draw.rect(s, (32, 22, 16), (3, 7, 36, 8), border_radius=2)
    pygame.draw.rect(s, (124, 86, 52), (4, 8, 34, 6), border_radius=1)
    pygame.draw.line(s, (158, 114, 72), (5, 9), (37, 9), 1)
    return s


def _notice_board(variant=0):
    """Lore & quest notice board with pinned parchments (46x52)."""
    s = _surf(46, 52)
    _contact_shadow(s, 23, 48, 18, 4, 88)
    pygame.draw.rect(s, (62, 42, 26), (8, 14, 5, 34))
    pygame.draw.rect(s, (62, 42, 26), (33, 14, 5, 34))
    pygame.draw.rect(s, (34, 24, 16), (4, 8, 38, 28), border_radius=2)
    pygame.draw.rect(s, (112, 78, 46), (6, 10, 34, 24))
    # Little roof overhang
    _poly(s, (56, 40, 28), [(2, 10), (23, 2), (44, 10)])
    # Pinned parchments
    pygame.draw.rect(s, (238, 226, 192), (9, 13, 10, 12))
    pygame.draw.rect(s, (226, 214, 182), (22, 15, 11, 10))
    pygame.draw.rect(s, (242, 232, 202), (16, 22, 9, 9))
    pygame.draw.circle(s, (196, 52, 52), (14, 14), 1)
    pygame.draw.circle(s, (44, 108, 206), (27, 16), 1)
    return s


def _stone_well(variant=0):
    """Medieval stone well with wooden roof frame (50x56)."""
    s = _surf(50, 56)
    _contact_shadow(s, 25, 50, 20, 6, 96)
    pygame.draw.rect(s, (58, 40, 26), (8, 14, 5, 28))
    pygame.draw.rect(s, (58, 40, 26), (37, 14, 5, 28))
    pygame.draw.ellipse(s, (26, 30, 38), (6, 30, 38, 22))
    pygame.draw.ellipse(s, (118, 124, 136), (8, 32, 34, 18))
    pygame.draw.ellipse(s, (46, 108, 168), (13, 35, 24, 11))
    pygame.draw.ellipse(s, (118, 186, 238), (17, 37, 12, 5))
    # Roof
    _poly(s, (26, 22, 24), [(25, 2), (2, 18), (48, 18)])
    _poly(s, (98, 66, 44), [(25, 5), (5, 17), (45, 17)])
    pygame.draw.line(s, (186, 178, 156), (25, 16), (25, 36), 1)
    return s


def _low_stone_wall(variant=0):
    """Low courtyard stone wall for Church enclosure (64x28)."""
    s = _surf(64, 28)
    _contact_shadow(s, 32, 24, 30, 4, 82)
    pygame.draw.rect(s, (26, 30, 38), (0, 6, 64, 18), border_radius=2)
    pygame.draw.rect(s, (118, 124, 136), (1, 7, 62, 16))
    pygame.draw.rect(s, (152, 158, 172), (0, 4, 64, 5))
    for rx in range(12, 64, 16):
        pygame.draw.line(s, (74, 80, 92), (rx, 9), (rx, 23), 1)
    if variant % 2 == 1:
        pygame.draw.rect(s, (68, 106, 72), (8, 18, 16, 4), border_radius=2)
    return s


def _gravestone(variant=0):
    """Church memorial gravestone / knight plaque (26x34)."""
    s = _surf(26, 34)
    _contact_shadow(s, 13, 30, 9, 3, 78)
    if variant % 2 == 0:
        pygame.draw.rect(s, (26, 30, 38), (6, 8, 14, 22), border_top_left_radius=7, border_top_right_radius=7)
        pygame.draw.rect(s, (124, 128, 138), (8, 10, 10, 19), border_top_left_radius=5, border_top_right_radius=5)
        pygame.draw.line(s, (78, 82, 92), (13, 13), (13, 21), 1)
        pygame.draw.line(s, (78, 82, 92), (10, 16), (16, 16), 1)
    else:
        pygame.draw.rect(s, (118, 122, 132), (11, 6, 4, 24))
        pygame.draw.rect(s, (118, 122, 132), (6, 11, 14, 4))
    return s


def _crate_barrel_cluster(variant=0):
    """Wooden barrels, sacks, and cargo crates (44x32)."""
    s = _surf(44, 32)
    _contact_shadow(s, 22, 28, 18, 4, 78)
    # Crate
    pygame.draw.rect(s, (34, 24, 16), (6, 12, 18, 16))
    pygame.draw.rect(s, (124, 86, 52), (8, 14, 14, 12))
    pygame.draw.line(s, (78, 54, 34), (8, 14), (22, 26), 1)
    # Barrel
    pygame.draw.ellipse(s, (34, 24, 16), (22, 10, 15, 18))
    pygame.draw.ellipse(s, (112, 74, 44), (23, 11, 13, 16))
    pygame.draw.line(s, (62, 66, 74), (23, 16), (36, 16), 2)
    pygame.draw.line(s, (62, 66, 74), (23, 22), (36, 22), 2)
    if variant % 2 == 1:
        pygame.draw.ellipse(s, (186, 168, 132), (14, 19, 12, 9))
    return s


def _wooden_cart(variant=0):
    """Loaded wooden supply cart (62x42)."""
    s = _surf(62, 42)
    _contact_shadow(s, 31, 36, 26, 6, 90)
    # Cart bed
    pygame.draw.rect(s, (34, 24, 16), (8, 14, 42, 18), border_radius=2)
    pygame.draw.rect(s, (118, 82, 50), (10, 16, 38, 14))
    # Sacks / goods
    pygame.draw.ellipse(s, (192, 174, 138), (13, 8, 16, 12))
    pygame.draw.rect(s, (138, 96, 56), (30, 10, 14, 10))
    # Pull handles
    pygame.draw.line(s, (78, 54, 34), (50, 22), (60, 26), 3)
    # Wheels
    for wx in (16, 40):
        pygame.draw.circle(s, (28, 20, 14), (wx, 31), 9)
        pygame.draw.circle(s, (108, 74, 44), (wx, 31), 7, 2)
        pygame.draw.circle(s, (58, 42, 28), (wx, 31), 2)
    return s


def _archery_target(variant=0):
    """Standalone straw archery target (32x38)."""
    s = _surf(32, 38)
    _contact_shadow(s, 16, 34, 10, 3, 76)
    pygame.draw.line(s, (86, 60, 38), (16, 14), (8, 34), 3)
    pygame.draw.line(s, (86, 60, 38), (16, 14), (24, 34), 3)
    pygame.draw.ellipse(s, (236, 228, 204), (6, 6, 20, 20))
    pygame.draw.ellipse(s, (196, 52, 54), (10, 10, 12, 12))
    pygame.draw.ellipse(s, (242, 206, 86), (13, 13, 6, 6))
    return s


def _straw_dummy(variant=0):
    """Training straw dummy (28x42)."""
    s = _surf(28, 42)
    _contact_shadow(s, 14, 38, 9, 3, 78)
    pygame.draw.rect(s, (84, 58, 36), (12, 18, 4, 20))
    pygame.draw.line(s, (108, 76, 46), (4, 19), (24, 19), 5)
    pygame.draw.rect(s, (194, 164, 108), (9, 14, 10, 14), border_radius=3)
    pygame.draw.circle(s, (206, 176, 118), (14, 9), 6)
    return s


def _weapon_rack(variant=0):
    """Rack of swords, spears, and shields (42x38)."""
    s = _surf(42, 38)
    _contact_shadow(s, 21, 34, 17, 4, 80)
    pygame.draw.rect(s, (78, 54, 34), (4, 24, 34, 4))
    pygame.draw.rect(s, (78, 54, 34), (4, 10, 34, 4))
    pygame.draw.rect(s, (62, 42, 26), (5, 8, 4, 26))
    pygame.draw.rect(s, (62, 42, 26), (33, 8, 4, 26))
    for sx in (13, 21, 29):
        pygame.draw.line(s, (198, 208, 224), (sx, 4), (sx, 32), 2)
        pygame.draw.line(s, (176, 152, 92), (sx - 3, 12), (sx + 3, 12), 2)
    return s


def _war_tent(variant=0):
    """Military canvas pavilion tent (72x64)."""
    s = _surf(72, 64)
    _contact_shadow(s, 36, 56, 32, 8, 86)
    col_a = (62, 108, 176) if variant % 2 == 0 else (178, 54, 58)
    _poly(s, (26, 26, 34), [(36, 6), (4, 52), (68, 52)])
    _poly(s, (226, 218, 202), [(36, 9), (8, 50), (64, 50)])
    _poly(s, col_a, [(36, 9), (8, 50), (32, 50)])
    _poly(s, (42, 34, 28), [(28, 50), (36, 30), (44, 50)])
    pygame.draw.circle(s, (232, 198, 104), (36, 5), 3)
    return s


def _armor_stand(variant=0):
    """Forge armor/shield rack & steel quench barrel (44x48)."""
    s = _surf(44, 48)
    _contact_shadow(s, 22, 42, 17, 5, 84)
    # Quench water barrel
    pygame.draw.ellipse(s, (34, 24, 16), (22, 24, 18, 20))
    pygame.draw.ellipse(s, (108, 72, 42), (23, 25, 16, 18))
    pygame.draw.ellipse(s, (56, 124, 188), (25, 27, 12, 8))
    # Stand & breastplate
    pygame.draw.line(s, (78, 54, 34), (13, 10), (13, 42), 3)
    _poly(s, (24, 28, 36), [(6, 14), (20, 14), (18, 28), (8, 28)])
    _poly(s, (148, 158, 176), [(7, 15), (19, 15), (17, 27), (9, 27)])
    pygame.draw.circle(s, (164, 174, 192), (13, 9), 4)
    return s


def _iron_sign(variant=0):
    """Wrought-iron hanging blacksmith sign (32x46)."""
    s = _surf(32, 46)
    _contact_shadow(s, 10, 42, 6, 3, 72)
    pygame.draw.rect(s, (38, 42, 50), (8, 8, 4, 34))
    pygame.draw.line(s, (46, 50, 58), (10, 12), (26, 12), 3)
    pygame.draw.rect(s, (30, 32, 40), (14, 15, 14, 14), border_radius=2)
    pygame.draw.rect(s, (226, 142, 52), (16, 17, 10, 10))
    return s


def _wall_pennant(variant=0, frame=0):
    """Animated small blue/red cloth wall pennant (28x46)."""
    s = _surf(28, 46)
    sw = (0, 2, 1, -2)[frame % 4]
    col = (44, 112, 212) if (variant % 2 == 0) else (196, 48, 52)
    pygame.draw.line(s, (48, 38, 30), (4, 6), (24, 6), 3)
    _poly(s, (22, 24, 32), [(6, 7), (22, 7), (20 + sw, 40), (14 + sw, 32), (8 + sw, 40)])
    _poly(s, col, [(8, 8), (20, 8), (18 + sw, 37), (14 + sw, 30), (9 + sw, 37)])
    pygame.draw.line(s, (232, 198, 106), (14, 9), (14 + sw // 2, 28), 1)
    return s


def _wall_vines(variant=0):
    """Ivy & moss vines draped over stone walls (48x42)."""
    s = _surf(48, 42)
    rng = random.Random(f"hl_vines:{variant}")
    for _ in range(18):
        vx = rng.randint(4, 42)
        vy = rng.randint(4, 36)
        r = rng.randint(3, 6)
        c = rng.choice(((42, 86, 48, 195), (58, 112, 62, 190), (34, 70, 42, 185)))
        pygame.draw.circle(s, c, (vx, vy), r)
    return s


def _plaza_ring(variant=0):
    """Concentric decorative stone mosaic ring baked around waterfall pool (256x180)."""
    s = _surf(256, 180)
    cx, cy = 128, 90
    pygame.draw.ellipse(s, (78, 84, 96, 130), (6, 8, 244, 164), 6)
    pygame.draw.ellipse(s, (162, 168, 182, 115), (14, 14, 228, 152), 3)
    pygame.draw.ellipse(s, (88, 96, 112, 120), (32, 26, 192, 128), 5)
    pygame.draw.ellipse(s, (192, 178, 138, 90), (42, 34, 172, 112), 2)
    return s


def _coal_ore_pile(variant=0):
    """Coal, iron ore, and timber pile decal for forge yard (48x30)."""
    s = _surf(48, 30)
    _contact_shadow(s, 24, 24, 20, 6, 85)
    pygame.draw.ellipse(s, (34, 36, 42), (4, 10, 26, 16))
    pygame.draw.ellipse(s, (56, 60, 68), (8, 8, 18, 12))
    pygame.draw.circle(s, (186, 108, 56), (14, 14), 3)
    pygame.draw.circle(s, (148, 158, 176), (22, 16), 3)
    for ly in (18, 12):
        pygame.draw.rect(s, (108, 74, 44), (26, ly, 18, 6), border_radius=2)
    return s


def _wood_fence(variant=0):
    """Wooden training yard fence segment (64x24)."""
    s = _surf(64, 24)
    _contact_shadow(s, 32, 21, 30, 3, 68)
    for fx in (4, 24, 44, 60):
        pygame.draw.rect(s, (38, 26, 18), (fx - 2, 4, 5, 17))
        pygame.draw.rect(s, (96, 68, 42), (fx - 1, 5, 3, 15))
    pygame.draw.line(s, (88, 62, 38), (2, 9), (62, 9), 3)
    pygame.draw.line(s, (112, 78, 48), (2, 16), (62, 16), 3)
    return s




def _fortress_wall_side(variant=0):
    """Vertical 3D block fortress wall for East/West perimeter (88x72)."""
    w, h = 88, 72
    s = _surf(w, h)
    _contact_shadow(s, w // 2, h - 5, 42, 7, 102)
    # Thick outer stone mass (3-tile block silhouette)
    pygame.draw.rect(s, (20, 24, 32), (2, 2, w - 4, h - 6), border_radius=2)
    # Top walkway deck (bright flat parapet seen from above)
    pygame.draw.rect(s, (124, 132, 146), (14, 4, w - 28, h - 18))
    for ry in range(12, h - 16, 12):
        pygame.draw.line(s, (88, 96, 110), (14, ry), (w - 14, ry), 1)
    # Vertical left & right beveled stone faces
    pygame.draw.rect(s, (82, 88, 100), (4, 4, 12, h - 12))
    pygame.draw.rect(s, (62, 68, 80), (w - 16, 4, 12, h - 12))
    # Front-facing thick vertical masonry lip
    pygame.draw.rect(s, (74, 80, 92), (4, h - 18, w - 8, 12))
    for rx in range(14, w - 12, 18):
        pygame.draw.line(s, (50, 54, 66), (rx, h - 18), (rx, h - 6), 1)
    # Vertical battlements (crenellations) along outer & inner edges
    for my in (6, 26, 46):
        pygame.draw.rect(s, (24, 28, 36), (3, my, 13, 14))
        pygame.draw.rect(s, (148, 156, 170), (4, my + 1, 11, 12))
        pygame.draw.rect(s, (24, 28, 36), (w - 16, my, 13, 14))
        pygame.draw.rect(s, (112, 120, 134), (w - 15, my + 1, 11, 12))
    # Moss patches near base
    if variant % 2 == 0:
        pygame.draw.rect(s, (64, 98, 68), (8, h - 12, 16, 5), border_radius=2)
    else:
        pygame.draw.rect(s, (64, 98, 68), (w - 26, h - 11, 16, 4), border_radius=2)
    return s


def _fortress_wall_pillar(variant=0):
    """3D stone buttress pillar connecting fortress wall segments (40x88)."""
    w, h = 40, 88
    s = _surf(w, h)
    _contact_shadow(s, w // 2, h - 6, 18, 6, 108)
    # Solid rectangular stone shaft
    pygame.draw.rect(s, (20, 24, 32), (5, 14, 30, 68), border_radius=2)
    pygame.draw.rect(s, (108, 116, 130), (7, 16, 26, 64))
    pygame.draw.rect(s, (142, 150, 166), (7, 16, 8, 64))
    pygame.draw.rect(s, (72, 78, 92), (25, 16, 8, 64))
    for ry in range(28, 78, 12):
        pygame.draw.line(s, (58, 64, 76), (7, ry), (33, ry), 1)
    # Stepped stone cap / crown
    pygame.draw.rect(s, (22, 26, 34), (2, 6, 36, 14), border_radius=2)
    pygame.draw.rect(s, (136, 144, 158), (4, 8, 32, 10))
    pygame.draw.line(s, (192, 200, 214), (4, 9), (36, 9), 2)
    if variant % 2 == 1:
        pygame.draw.rect(s, (68, 102, 72), (8, 70, 14, 6), border_radius=2)
    return s


def _grass_tuft(variant=0):
    """Grass blade tuft decal (22x16), 6 variants incl. Gothic dry moss/straw tones."""
    s = _surf(22, 16)
    pals = [
        ((54, 102, 52, 210), (92, 148, 74, 220)),
        ((62, 110, 54, 210), (108, 162, 82, 220)),
        ((48, 92, 50, 205), (84, 138, 68, 215)),
        ((96, 98, 56, 205), (142, 134, 78, 215)),   # dry autumn grass
        ((42, 74, 48, 210), (68, 108, 66, 215)),    # dark Gothic moss
        ((82, 92, 48, 205), (124, 128, 72, 215)),   # weathered highland tuft
    ]
    c_d, c_l = pals[variant % len(pals)]
    pygame.draw.line(s, c_d, (7, 14), (4, 5), 2)
    pygame.draw.line(s, c_l, (10, 14), (9, 3), 2)
    pygame.draw.line(s, c_d, (12, 14), (15, 4), 2)
    pygame.draw.line(s, c_l, (15, 14), (19, 7), 2)
    return s


def _small_bush(variant=0):
    """Small rounded leafy shrub / bush decal (34x24), 4 Gothic variants."""
    s = _surf(34, 24)
    _contact_shadow(s, 17, 19, 13, 4, 72)
    pals = [
        ((36, 76, 42), (56, 108, 58), (88, 148, 76)),
        ((42, 84, 46), (66, 118, 64), (96, 154, 82)),
        ((32, 62, 40), (48, 86, 52), (74, 118, 70)),
        ((64, 72, 38), (92, 96, 52), (124, 122, 68)),
    ]
    c_d, c_m, c_l = pals[variant % len(pals)]
    pygame.draw.ellipse(s, (22, 36, 24), (4, 6, 26, 15))
    pygame.draw.ellipse(s, c_d, (5, 7, 24, 13))
    pygame.draw.ellipse(s, c_m, (7, 6, 18, 10))
    pygame.draw.ellipse(s, c_l, (9, 7, 10, 5))
    if variant % 4 == 2:
        pygame.draw.circle(s, (224, 112, 124), (11, 10), 2)
        pygame.draw.circle(s, (238, 210, 104), (21, 12), 2)
    elif variant % 4 == 3:
        pygame.draw.circle(s, (186, 156, 224), (15, 9), 2)
    return s


def _twig_cluster(variant=0):
    """Crossed dry twigs with a few fallen leaves (26x18), 4 variants."""
    s = _surf(26, 18)
    v = variant % 4
    w_d = (68, 48, 32, 220)
    w_l = (106, 76, 48, 225)
    leaf = [(142, 104, 52), (122, 82, 42), (88, 112, 54), (154, 96, 48)][v]
    pygame.draw.line(s, w_d, (4, 13), (21, 6), 2)
    pygame.draw.line(s, w_l, (6, 6), (20, 14), 2)
    if v in (1, 3):
        pygame.draw.line(s, w_d, (10, 15), (17, 3), 2)
    pygame.draw.ellipse(s, leaf, (5 + v * 2, 10, 5, 3))
    pygame.draw.ellipse(s, leaf, (16 - v, 5 + v, 4, 3))
    return s


def _fallen_branch(variant=0):
    """Medium broken mossy branch lying on grass (38x18), 3 variants."""
    s = _surf(38, 18)
    _contact_shadow(s, 19, 13, 15, 3, 60)
    v = variant % 3
    if v == 0:
        pygame.draw.line(s, (56, 38, 26), (4, 11), (32, 8), 5)
        pygame.draw.line(s, (92, 66, 42), (5, 10), (31, 7), 3)
        pygame.draw.line(s, (74, 52, 34), (18, 9), (25, 3), 2)
    elif v == 1:
        pygame.draw.line(s, (56, 38, 26), (6, 7), (33, 12), 5)
        pygame.draw.line(s, (92, 66, 42), (7, 6), (32, 11), 3)
        pygame.draw.line(s, (74, 52, 34), (14, 9), (9, 14), 2)
    else:
        pygame.draw.line(s, (52, 36, 24), (5, 10), (33, 10), 6)
        pygame.draw.line(s, (88, 62, 40), (6, 9), (32, 9), 3)
        pygame.draw.line(s, (72, 50, 32), (22, 9), (28, 4), 2)
    # Moss patch
    pygame.draw.ellipse(s, (58, 98, 52), (10 + v * 4, 6, 8, 4))
    pygame.draw.ellipse(s, (84, 128, 66), (11 + v * 4, 6, 5, 2))
    return s


def _wild_fern(variant=0):
    """Low woodland fern / wildflower clump (28x22), 3 variants."""
    s = _surf(28, 22)
    _contact_shadow(s, 14, 18, 10, 3, 56)
    v = variant % 3
    c_d = (38, 78, 46)
    c_m = (64, 114, 64)
    c_l = (96, 152, 82)
    for ang, ln in ((-2.4, 12), (-1.9, 14), (-1.57, 13), (-1.2, 14), (-0.7, 12)):
        ex = int(14 + math.cos(ang) * ln)
        ey = int(18 + math.sin(ang) * ln)
        pygame.draw.line(s, c_d, (14, 18), (ex, ey), 3)
        pygame.draw.line(s, c_m, (14, 18), (ex, ey), 2)
    pygame.draw.circle(s, c_l, (14, 8), 2)
    if v == 1:
        pygame.draw.circle(s, (238, 232, 206), (9, 9), 2)
        pygame.draw.circle(s, (242, 208, 112), (19, 10), 2)
    elif v == 2:
        pygame.draw.circle(s, (164, 142, 232), (14, 7), 2)
        pygame.draw.circle(s, (212, 138, 184), (10, 12), 2)
    return s


# ---------------------------------------------------------------------------
# Interior Decoration Sprites (Church, Barracks, Inn)
# ---------------------------------------------------------------------------
def _church_carpet(variant=0):
    """Ceremonial runner carpet for Highland Cathedral aisle (72x240)."""
    s = _surf(72, 240)
    col_d = (108, 24, 32) if variant % 2 == 0 else (28, 46, 92)
    col_m = (148, 36, 44) if variant % 2 == 0 else (44, 68, 128)
    gold = (204, 172, 88)
    pygame.draw.rect(s, (28, 20, 22), (4, 0, 64, 240))
    pygame.draw.rect(s, col_d, (6, 2, 60, 236))
    pygame.draw.rect(s, col_m, (12, 8, 48, 224))
    pygame.draw.rect(s, gold, (10, 6, 52, 228), 2)
    for y in range(24, 220, 36):
        _poly(s, gold, [(36, y), (46, y + 10), (36, y + 20), (26, y + 10)], 2)
    return s


def _altar_table(frame=0):
    """Stone cathedral altar with cloth, glowing candles & ancient tome (76x48)."""
    s = _surf(76, 48)
    _contact_shadow(s, 38, 42, 32, 6, 96)
    pygame.draw.rect(s, (24, 26, 34), (6, 18, 64, 24), border_radius=2)
    pygame.draw.rect(s, (104, 108, 118), (8, 20, 60, 20))
    pygame.draw.rect(s, (132, 136, 148), (6, 14, 64, 8), border_radius=2)
    # Ceremonial runner cloth
    pygame.draw.rect(s, (144, 34, 42), (24, 16, 28, 24))
    pygame.draw.rect(s, (206, 174, 88), (24, 16, 28, 24), 2)
    # Ancient book
    pygame.draw.rect(s, (68, 42, 28), (30, 11, 16, 8))
    pygame.draw.rect(s, (232, 222, 192), (32, 12, 12, 6))
    # Candles with gentle flicker
    flick = (0, -1, 1, 0)[frame % 4]
    for cx in (14, 20, 56, 62):
        pygame.draw.rect(s, (226, 218, 196), (cx - 1, 8, 3, 7))
        pygame.draw.circle(s, (255, 208, 96), (cx, 6 + flick), 2)
    return s


def _candelabra(frame=0):
    """Tall wrought-iron candelabra with 3 flickering candles (26x48)."""
    s = _surf(26, 48)
    _contact_shadow(s, 13, 44, 8, 3, 78)
    pygame.draw.line(s, (42, 44, 52), (13, 44), (13, 14), 3)
    pygame.draw.line(s, (184, 152, 74), (13, 44), (13, 14), 1)
    pygame.draw.line(s, (48, 50, 58), (5, 16), (21, 16), 2)
    flick = (0, -1, 0, 1)[frame % 4]
    for cx, cy in ((5, 11), (13, 8), (21, 11)):
        pygame.draw.rect(s, (234, 228, 206), (cx - 1, cy, 3, 6))
        pygame.draw.circle(s, (255, 216, 110), (cx, cy - 2 + flick), 3)
        pygame.draw.circle(s, (255, 248, 200), (cx, cy - 2 + flick), 1)
    return s


def _flower_urn(variant=0):
    """Ceremonial stone urn with flowers (26x34)."""
    s = _surf(26, 34)
    _contact_shadow(s, 13, 30, 8, 3, 74)
    pygame.draw.rect(s, (88, 92, 102), (8, 22, 10, 8), border_radius=2)
    pygame.draw.ellipse(s, (112, 116, 128), (6, 14, 14, 12))
    pygame.draw.ellipse(s, (56, 98, 58), (5, 6, 16, 12))
    fc = (232, 226, 210) if variant % 2 == 0 else (186, 146, 224)
    for fx, fy in ((9, 9), (14, 7), (17, 11), (12, 12)):
        pygame.draw.circle(s, fc, (fx, fy), 2)
    return s


def _incense_table(variant=0):
    """Small wooden side table with incense censer and scroll (38x28)."""
    s = _surf(38, 28)
    _contact_shadow(s, 19, 24, 16, 3, 72)
    pygame.draw.rect(s, (62, 42, 28), (4, 10, 30, 14), border_radius=2)
    pygame.draw.rect(s, (108, 76, 48), (6, 8, 26, 6))
    # Scroll
    pygame.draw.rect(s, (226, 214, 182), (8, 6, 10, 4), border_radius=1)
    # Brass censer + wisp
    pygame.draw.circle(s, (186, 152, 74), (25, 7), 4)
    pygame.draw.circle(s, (212, 220, 232, 110), (26, 2), 2)
    return s


def _stained_window(variant=0):
    """Glowing stained-glass window light shaft decal (44x56)."""
    s = _surf(44, 56)
    col = (96, 156, 242) if variant % 2 == 0 else (148, 122, 238)
    pygame.draw.rect(s, (32, 34, 42), (6, 2, 32, 36), border_top_left_radius=14, border_top_right_radius=14)
    pygame.draw.rect(s, col, (9, 5, 26, 30), border_top_left_radius=11, border_top_right_radius=11)
    pygame.draw.line(s, (222, 196, 116), (22, 5), (22, 35), 2)
    pygame.draw.line(s, (222, 196, 116), (9, 20), (35, 20), 2)
    # Soft blue light pool projected onto floor
    _poly(s, (*col, 52), [(9, 36), (35, 36), (42, 55), (2, 55)])
    return s


def _bunk_bed(variant=0):
    """Barracks wooden bunk bed / cot with wool blanket (38x52)."""
    s = _surf(38, 52)
    _contact_shadow(s, 19, 46, 16, 4, 84)
    pygame.draw.rect(s, (56, 38, 24), (4, 6, 30, 40), border_radius=2)
    pygame.draw.rect(s, (92, 64, 40), (6, 8, 26, 36))
    # Pillow
    pygame.draw.rect(s, (212, 206, 192), (8, 10, 22, 8), border_radius=2)
    # Blanket
    bc = (54, 72, 102) if variant % 2 == 0 else (98, 48, 48)
    pygame.draw.rect(s, bc, (8, 20, 22, 22), border_radius=1)
    pygame.draw.line(s, (186, 164, 116), (8, 23), (30, 23), 2)
    return s


def _footlocker(variant=0):
    """Soldier's iron-bound personal chest (30x22)."""
    s = _surf(30, 22)
    _contact_shadow(s, 15, 19, 12, 3, 76)
    pygame.draw.rect(s, (52, 36, 24), (3, 6, 24, 13), border_radius=2)
    pygame.draw.rect(s, (92, 62, 38), (5, 8, 20, 9))
    pygame.draw.line(s, (148, 152, 164), (5, 11), (25, 11), 2)
    pygame.draw.rect(s, (196, 166, 84), (13, 10, 4, 4))
    return s


def _tactical_table(variant=0):
    """Barracks central war-map table with map, candle & flag pins (82x46)."""
    s = _surf(82, 46)
    _contact_shadow(s, 41, 40, 36, 6, 92)
    pygame.draw.rect(s, (46, 30, 20), (6, 10, 70, 30), border_radius=3)
    pygame.draw.rect(s, (96, 66, 40), (8, 12, 66, 24))
    # Highland map parchment
    pygame.draw.rect(s, (218, 202, 164), (16, 15, 50, 18))
    pygame.draw.line(s, (78, 122, 162), (38, 15), (42, 33), 3)
    # Blue vs red unit markers
    pygame.draw.circle(s, (58, 118, 212), (26, 23), 3)
    pygame.draw.circle(s, (198, 56, 56), (33, 24), 3)
    pygame.draw.circle(s, (255, 214, 106), (62, 18), 2)
    return s


def _sandbag_pile(variant=0):
    """Stacked training sandbags (42x24)."""
    s = _surf(42, 24)
    _contact_shadow(s, 21, 20, 18, 4, 72)
    for sx, sy in ((6, 12), (18, 12), (28, 12), (11, 7), (22, 7)):
        pygame.draw.ellipse(s, (112, 96, 68), (sx, sy, 12, 7))
        pygame.draw.ellipse(s, (156, 138, 102), (sx + 1, sy + 1, 10, 5))
    return s


def _crossed_weapons(variant=0):
    """Wall-mounted shield & crossed swords (36x36)."""
    s = _surf(36, 36)
    pygame.draw.line(s, (164, 172, 188), (6, 6), (30, 30), 3)
    pygame.draw.line(s, (164, 172, 188), (30, 6), (6, 30), 3)
    pygame.draw.circle(s, (48, 56, 72), (18, 18), 10)
    pygame.draw.circle(s, (184, 155, 74), (18, 18), 10, 2)
    _poly(s, (184, 155, 74), [(18, 11), (22, 18), (18, 25), (14, 18)])
    return s


def _bar_counter(variant=0):
    """Wooden tavern bar counter with beer mugs, bottles & oil lamp (116x40)."""
    s = _surf(116, 40)
    _contact_shadow(s, 58, 35, 54, 5, 92)
    pygame.draw.rect(s, (48, 30, 20), (4, 14, 108, 22), border_radius=2)
    pygame.draw.rect(s, (92, 60, 36), (6, 16, 104, 18))
    pygame.draw.rect(s, (124, 86, 52), (4, 10, 108, 8), border_radius=2)
    # Beer mugs & bottles
    for mx in (20, 34, 78):
        pygame.draw.rect(s, (162, 128, 72), (mx, 6, 6, 7))
        pygame.draw.rect(s, (238, 232, 208), (mx, 5, 6, 2))
    for bx, bc in ((48, (64, 126, 72)), (55, (148, 58, 48)), (62, (92, 116, 64))):
        pygame.draw.rect(s, bc, (bx, 3, 5, 9))
    # Oil lamp glow
    pygame.draw.circle(s, (255, 204, 96), (96, 7), 4)
    pygame.draw.circle(s, (255, 244, 196), (96, 7), 2)
    return s


def _tavern_table(variant=0):
    """Long wooden inn table with bread, plates & flickering candle (68x36)."""
    s = _surf(68, 36)
    _contact_shadow(s, 34, 31, 30, 5, 84)
    pygame.draw.rect(s, (52, 34, 22), (4, 10, 60, 20), border_radius=2)
    pygame.draw.rect(s, (108, 74, 44), (6, 8, 56, 16))
    # Plates & bread
    pygame.draw.circle(s, (218, 212, 198), (18, 15), 4)
    pygame.draw.circle(s, (218, 212, 198), (48, 15), 4)
    pygame.draw.ellipse(s, (192, 142, 72), (28, 12, 10, 6))
    # Candle
    pygame.draw.rect(s, (232, 224, 198), (33, 6, 3, 5))
    pygame.draw.circle(s, (255, 212, 98), (34, 5), 2)
    return s


def _hearth_fireplace(frame=0):
    """Warm stone tavern hearth with animated fire (64x52)."""
    s = _surf(64, 52)
    _contact_shadow(s, 32, 46, 26, 6, 94)
    pygame.draw.rect(s, (42, 44, 52), (6, 6, 52, 40), border_radius=3)
    pygame.draw.rect(s, (106, 110, 122), (8, 8, 48, 36))
    pygame.draw.rect(s, (28, 20, 18), (16, 20, 32, 22), border_top_left_radius=8, border_top_right_radius=8)
    flick = (0, -2, 1, -1)[frame % 4]
    pygame.draw.ellipse(s, (232, 96, 32), (20, 26 + flick, 24, 14))
    pygame.draw.ellipse(s, (255, 182, 58), (24, 29 + flick, 16, 10))
    pygame.draw.ellipse(s, (255, 242, 176), (28, 32, 8, 5))
    return s


def _wine_barrel_rack(variant=0):
    """Stacked oak wine/ale barrels on rack (48x36)."""
    s = _surf(48, 36)
    _contact_shadow(s, 24, 32, 20, 4, 80)
    for bx, by in ((6, 16), (26, 16), (16, 6)):
        pygame.draw.ellipse(s, (56, 36, 22), (bx, by, 18, 16))
        pygame.draw.ellipse(s, (112, 74, 42), (bx + 2, by + 2, 14, 12))
        pygame.draw.ellipse(s, (68, 72, 82), (bx + 2, by + 2, 14, 12), 2)
    return s


def _inn_rug(variant=0):
    """Warm woven wool rug for Silver Boar Inn (96x64)."""
    s = _surf(96, 64)
    c1 = (132, 58, 44) if variant % 2 == 0 else (68, 92, 62)
    c2 = (168, 86, 56) if variant % 2 == 0 else (94, 118, 78)
    pygame.draw.rect(s, (52, 28, 22), (2, 2, 92, 60), border_radius=3)
    pygame.draw.rect(s, c1, (4, 4, 88, 56), border_radius=2)
    pygame.draw.rect(s, c2, (10, 10, 76, 44))
    pygame.draw.rect(s, (216, 186, 118), (8, 8, 80, 48), 2)
    return s


def _bookshelf_mini(variant=0):
    """Compact wooden bookshelf / quest board corner piece (38x46)."""
    s = _surf(38, 46)
    _contact_shadow(s, 19, 42, 16, 3, 76)
    pygame.draw.rect(s, (52, 34, 22), (4, 4, 30, 38), border_radius=2)
    pygame.draw.rect(s, (92, 62, 38), (6, 6, 26, 34))
    colors = [(146, 48, 48), (48, 78, 124), (72, 112, 68), (192, 162, 86)]
    for sy in (9, 19, 29):
        pygame.draw.rect(s, (38, 26, 18), (7, sy, 24, 8))
        for i, bx in enumerate(range(8, 28, 5)):
            pygame.draw.rect(s, colors[(i + sy + variant) % len(colors)], (bx, sy + 1, 4, 6))
    return s


# ---------------------------------------------------------------------------
# Highland Gothic Soldiers Armor (Gate Wardens, Sparring, Commander)
# ---------------------------------------------------------------------------
@lru_cache(maxsize=512)
def gothic_soldier_surf(direction=DIR_DOWN, state="idle", frame=0, variant=0, role="fortress_guard"):
    """Procedural Gothic plate armor guard sprite (50x60).

    Palette: dark gunmetal steel, antique bronze/gold trim (#b89b4a),
    deep slate-blue or burgundy tabard/cape (distinct from battlefield blue/red).
    """
    w, h = 50, 60
    s = _surf(w, h)
    d = int(direction) % 4
    f = int(frame) % 4
    cx, foot_y = w // 2, h - 7
    is_cmd = (role == "commander")

    steel_o = (20, 22, 28)
    steel_d = (56, 62, 72)
    steel_m = (92, 100, 114)
    steel_l = (146, 156, 174)
    bronze = (184, 155, 74)
    # Distinct Highland garrison colors (never bright blue/red)
    if variant % 2 == 0 and not is_cmd:
        tab_d, tab_m = (32, 42, 62), (48, 62, 88)     # slate navy-black
    else:
        tab_d, tab_m = (72, 26, 36), (108, 38, 52)    # deep burgundy wine

    bob = (0, -1, 0, -1)[f] if state == "idle" else ((0, -2, 0, -2)[f] if state == "walk" else 0)
    stride = (0, 3, 0, -3)[f] if state == "walk" else 0
    atk_off = 5 if state in ("attack", "spar") and f in (1, 2) else 0

    _contact_shadow(s, cx, foot_y + 1, 13, 5, 96)
    by = foot_y + bob

    # Flowing commander cape behind torso
    if is_cmd or d == DIR_UP:
        cape_sway = (-2, 0, 2, 0)[f]
        _poly(s, steel_o, [(cx - 11, by - 36), (cx + 11, by - 36), (cx + 14 + cape_sway, by - 4), (cx - 14 + cape_sway, by - 4)])
        _poly(s, tab_d, [(cx - 10, by - 34), (cx + 10, by - 34), (cx + 12 + cape_sway, by - 6), (cx - 12 + cape_sway, by - 6)])
        _poly(s, bronze, [(cx - 10, by - 7), (cx + 10, by - 7), (cx + 11, by - 5), (cx - 11, by - 5)])

    # Legs / greaves
    for side in (-1, 1):
        lx = cx + side * 5 + (stride * side if d in (DIR_LEFT, DIR_RIGHT) else 0)
        ly = by - 2 + (abs(stride) // 2 if d in (DIR_DOWN, DIR_UP) and side == (1 if f < 2 else -1) else 0)
        pygame.draw.rect(s, steel_o, (lx - 4, ly - 15, 8, 16), border_radius=2)
        pygame.draw.rect(s, steel_d, (lx - 3, ly - 14, 6, 14), border_radius=1)
        pygame.draw.rect(s, steel_m, (lx - 2, ly - 13, 3, 10))

    # Long tabard skirt & leather belt
    _poly(s, steel_o, [(cx - 9, by - 22), (cx + 9, by - 22), (cx + 11, by - 7), (cx - 11, by - 7)])
    _poly(s, tab_m, [(cx - 8, by - 21), (cx + 8, by - 21), (cx + 9, by - 8), (cx - 9, by - 8)])
    pygame.draw.line(s, bronze, (cx - 9, by - 9), (cx + 9, by - 9), 2)
    pygame.draw.rect(s, (58, 38, 26), (cx - 9, by - 22, 18, 4))
    pygame.draw.rect(s, bronze, (cx - 2, by - 22, 4, 4))

    # Fluted Gothic cuirass torso
    _poly(s, steel_o, [(cx - 11, by - 36), (cx + 11, by - 36), (cx + 9, by - 20), (cx - 9, by - 20)])
    _poly(s, steel_d, [(cx - 10, by - 35), (cx + 10, by - 35), (cx + 8, by - 21), (cx - 8, by - 21)])
    _poly(s, steel_m, [(cx - 7, by - 34), (cx + 7, by - 34), (cx + 6, by - 23), (cx - 6, by - 23)])
    # Fluted vertical ribs + rim highlight
    pygame.draw.line(s, steel_l, (cx - 3, by - 33), (cx - 2, by - 23), 1)
    pygame.draw.line(s, steel_l, (cx + 3, by - 33), (cx + 2, by - 23), 1)
    pygame.draw.line(s, bronze, (cx - 8, by - 35), (cx + 8, by - 35), 2)

    # Layered pauldrons (shoulder plates)
    for side in (-1, 1):
        px = cx + side * 11
        pygame.draw.ellipse(s, steel_o, (px - 5, by - 37, 10, 10))
        pygame.draw.ellipse(s, steel_m, (px - 4, by - 36, 8, 8))
        pygame.draw.arc(s, bronze, (px - 4, by - 36, 8, 8), 0.2, 2.9, 1)

    # Pointed kettle-sallet helmet with dark visor slit
    hy = by - 44
    _poly(s, steel_o, [(cx, hy - 10), (cx - 9, hy - 2), (cx - 8, hy + 8), (cx + 8, hy + 8), (cx + 9, hy - 2)])
    _poly(s, steel_d, [(cx, hy - 8), (cx - 8, hy - 1), (cx - 7, hy + 6), (cx + 7, hy + 6), (cx + 8, hy - 1)])
    _poly(s, steel_m, [(cx - 1, hy - 7), (cx - 6, hy - 1), (cx - 5, hy + 5), (cx + 4, hy + 5), (cx + 2, hy - 2)])
    # Helmet rim highlight
    pygame.draw.line(s, steel_l, (cx - 6, hy - 2), (cx, hy - 7), 1)
    if d == DIR_DOWN:
        pygame.draw.rect(s, (16, 16, 22), (cx - 5, hy + 1, 10, 2))
    elif d == DIR_RIGHT:
        pygame.draw.rect(s, (16, 16, 22), (cx, hy + 1, 7, 2))
    elif d == DIR_LEFT:
        pygame.draw.rect(s, (16, 16, 22), (cx - 7, hy + 1, 7, 2))
    # Subtle crest/plume for commander
    if is_cmd:
        pl_s = (-1, 0, 1, 0)[f]
        _poly(s, tab_m, [(cx, hy - 9), (cx - 4 + pl_s, hy - 16), (cx + 3 + pl_s, hy - 13)])

    # Weapon: halberd for gate guards / commander, sword + crest shield for sparring
    if role == "sparring":
        sx = cx + (-12 if d == DIR_LEFT else 12)
        pygame.draw.line(s, steel_l, (sx, by - 22), (sx + (atk_off if d != DIR_LEFT else -atk_off), by - 36 - atk_off), 2)
        # Shield
        shx = cx + (8 if d == DIR_LEFT else -8)
        _poly(s, steel_o, [(shx - 5, by - 29), (shx + 5, by - 29), (shx + 4, by - 19), (shx, by - 15), (shx - 4, by - 19)])
        _poly(s, tab_d, [(shx - 4, by - 28), (shx + 4, by - 28), (shx + 3, by - 20), (shx, by - 16), (shx - 3, by - 20)])
        pygame.draw.line(s, bronze, (shx, by - 27), (shx, by - 17), 1)
    else:
        hx = cx + (-12 if d == DIR_LEFT else 12)
        pygame.draw.line(s, (72, 50, 32), (hx, by - 2), (hx + (atk_off if d != DIR_LEFT else -atk_off), by - 50), 3)
        # Halberd steel axe blade + spear point
        bx = hx + (atk_off if d != DIR_LEFT else -atk_off)
        _poly(s, steel_l, [(bx, by - 54), (bx + 3, by - 45), (bx - 3, by - 45)])
        _poly(s, steel_m, [(bx + 1, by - 46), (bx + 7, by - 42), (bx + 1, by - 37)])
        pygame.draw.circle(s, bronze, (bx, by - 45), 2)

    return s


# ---------------------------------------------------------------------------
# Synchronized River, Moat, Bridge & Auto-Tiled Shoreline Sprites
# Matches Map 1 (sprites.py PAL water_d/water/water_l/foam & stone tones)
# ---------------------------------------------------------------------------
RIVER_DEEP = (14, 36, 56)
RIVER_MID = (24, 66, 88)
RIVER_LIGHT = (52, 116, 136)
RIVER_FOAM = (168, 216, 214)
BRIDGE_STONE_D = (72, 76, 86)
BRIDGE_STONE = (116, 120, 128)
BRIDGE_STONE_L = (154, 158, 166)
BRIDGE_MOSS = (84, 112, 86)


def _river_current(variant=0, frame=0):
    """4-frame translucent water ripple drifting consistently North -> South (32x32)."""
    s = _surf(32, 32)
    f = frame % 4
    dy = f * 8  # strictly downward flow (North -> South)
    rng = random.Random(5100 + variant * 97)
    if variant == 2:
        # Gentle moat trickle (shallow soft cyan shimmer, slow drift south-west/south)
        for i in range(3):
            bx = 5 + i * 9 + rng.randint(-1, 1)
            by = (i * 11 + dy) % 32
            col = (RIVER_FOAM[0], RIVER_FOAM[1], RIVER_FOAM[2], 78)
            pygame.draw.line(s, col, (bx, by), (bx, (by + 4) % 31), 1)
            if i % 2 == 0:
                s.set_at((min(31, bx + 1), (by + 2) % 32), (RIVER_LIGHT[0], RIVER_LIGHT[1], RIVER_LIGHT[2], 110))
        return s
    # Variant 0 = main deep channel streaks; Variant 1 = shallower side-bank ripple
    n_streaks = 4 if variant == 0 else 3
    for i in range(n_streaks):
        bx = 4 + ((i * 7 + variant * 5 + rng.randint(-1, 2)) % 24)
        by = (i * 9 + dy + rng.randint(-2, 2)) % 32
        ln = 6 if variant == 0 else 4
        alpha_m = 105 if variant == 0 else 86
        alpha_f = 128 if variant == 0 else 104
        for k in range(ln):
            py = (by + k) % 32
            px = bx + (1 if (k == 2 and i % 2 == 0) else 0)
            if 0 <= px < 32:
                if k == ln - 1:
                    s.set_at((px, py), (RIVER_FOAM[0], RIVER_FOAM[1], RIVER_FOAM[2], alpha_f))
                elif k >= ln - 3:
                    s.set_at((px, py), (RIVER_LIGHT[0], RIVER_LIGHT[1], RIVER_LIGHT[2], alpha_m))
                else:
                    s.set_at((px, py), (RIVER_LIGHT[0], RIVER_LIGHT[1], RIVER_LIGHT[2], 64))
    # Subtle soft horizontal crest line drifting south
    cy = (dy + 4 + variant * 7) % 30 + 1
    cx = 6 + (variant * 6) % 14
    pygame.draw.line(s, (RIVER_FOAM[0], RIVER_FOAM[1], RIVER_FOAM[2], 74), (cx, cy), (cx + 5, cy), 1)
    return s


def _river_bank_edge(mask=0):
    """Auto-tiled riverbank transition overlay (32x32). Bitmask: N=1, E=2, S=4, W=8."""
    s = _surf(32, 32)
    m = int(mask) & 15
    if m == 0:
        return s
    rng = random.Random(6200 + m * 31)
    rim_dark = (46, 52, 42, 210)
    rim_earth = (84, 72, 54, 195)
    rim_moss = (66, 102, 62, 200)
    foam_hi = (RIVER_FOAM[0], RIVER_FOAM[1], RIVER_FOAM[2], 195)
    foam_lo = (RIVER_LIGHT[0], RIVER_LIGHT[1], RIVER_LIGHT[2], 125)

    def _px(side, d, k):
        if side == 0:  # N
            return d, k
        if side == 1:  # E
            return 31 - k, d
        if side == 2:  # S
            return d, 31 - k
        return k, d  # W

    for side in range(4):
        if not ((m >> side) & 1):
            continue
        ph = rng.random() * 6.28
        for d in range(32):
            w = 0.5 + 0.5 * math.sin(d * 0.42 + ph) + 0.25 * math.sin(d * 1.1 + ph * 1.7)
            depth = 2 + int(w * 1.6)
            for k in range(depth + 2):
                x, y = _px(side, d, k)
                if k == 0:
                    s.set_at((x, y), rim_dark)
                elif k == 1:
                    s.set_at((x, y), rim_moss if (d + m) % 3 == 0 else rim_earth)
                elif k == 2 and depth >= 3:
                    s.set_at((x, y), foam_hi if w > 0.55 else foam_lo)
                elif k == depth:
                    s.set_at((x, y), foam_hi if (d % 4 != 0) else foam_lo)
                elif k == depth + 1:
                    s.set_at((x, y), foam_lo)
    return s


def _river_stone_wall(variant=0):
    """Weathered stone embankment / retaining wall along riverfront near fortress (32x34)."""
    w, h = 32, 34
    s = _surf(w, h)
    v = int(variant) & 3
    rng = random.Random(7100 + v * 53)
    if v in (0, 1):
        # Horizontal retaining wall (North / South moat edge)
        pygame.draw.rect(s, (22, 26, 34, 90), (0, 26, w, 7))
        pygame.draw.rect(s, (62, 66, 76), (0, 10, w, 18))
        pygame.draw.rect(s, (108, 112, 122), (0, 6, w, 7))
        pygame.draw.line(s, (148, 152, 162), (0, 6), (w - 1, 6), 1)
        pygame.draw.line(s, (42, 46, 54), (0, 13), (w - 1, 13), 1)
        pygame.draw.line(s, (34, 38, 46), (0, 27), (w - 1, 27), 1)
        for bx in (0, 10, 20, 30):
            pygame.draw.line(s, (44, 48, 56), (bx, 13), (bx, 20), 1)
            pygame.draw.line(s, (44, 48, 56), ((bx + 5) % 32, 20), ((bx + 5) % 32, 27), 1)
        pygame.draw.line(s, (44, 48, 56), (0, 20), (w - 1, 20), 1)
        # Moss & wet waterline
        for _ in range(7):
            mx = rng.randrange(1, w - 3)
            my = rng.randrange(7, 25)
            col = BRIDGE_MOSS if my < 18 else (48, 80, 92)
            pygame.draw.rect(s, col, (mx, my, rng.randint(2, 4), 2))
        pygame.draw.line(s, (RIVER_FOAM[0], RIVER_FOAM[1], RIVER_FOAM[2], 140), (0, 28), (w - 1, 28), 1)
    else:
        # Vertical retaining wall (West / East riverbank near Nolan courtyard)
        pygame.draw.rect(s, (22, 26, 34, 85), (2, 2, 16, h - 2))
        pygame.draw.rect(s, (66, 70, 80), (6, 0, 18, h))
        pygame.draw.rect(s, (112, 116, 126), (9, 0, 12, h))
        pygame.draw.line(s, (152, 156, 166), (10, 0), (10, h - 1), 1)
        pygame.draw.line(s, (40, 44, 52), (6, 0), (6, h - 1), 1)
        pygame.draw.line(s, (40, 44, 52), (23, 0), (23, h - 1), 1)
        for by in range(4, h, 8):
            pygame.draw.line(s, (44, 48, 58), (6, by), (23, by), 1)
        for _ in range(6):
            mx = rng.randrange(7, 21)
            my = rng.randrange(2, h - 4)
            pygame.draw.rect(s, BRIDGE_MOSS, (mx, my, 2, 3))
        if v == 2:
            # West-facing wet foam line
            pygame.draw.line(s, (RIVER_FOAM[0], RIVER_FOAM[1], RIVER_FOAM[2], 130), (5, 0), (5, h - 1), 1)
        else:
            pygame.draw.line(s, (RIVER_FOAM[0], RIVER_FOAM[1], RIVER_FOAM[2], 130), (24, 0), (24, h - 1), 1)
    return s


def _cobble_bank(variant=0):
    """Cluster of wet river pebbles & smooth cobble stones for riverbank beaches (30x22)."""
    s = _surf(30, 22)
    rng = random.Random(7300 + int(variant) * 41)
    cols = ((108, 112, 118), (132, 134, 138), (86, 92, 98), (146, 142, 132), (96, 108, 102))
    n = 5 + (variant % 3)
    for _ in range(n):
        rx = rng.randint(3, 6)
        ry = rng.randint(2, 4)
        px = rng.randint(rx + 1, 28 - rx)
        py = rng.randint(ry + 1, 20 - ry)
        c = rng.choice(cols)
        pygame.draw.ellipse(s, (26, 32, 36, 95), (px - rx, py - ry + 2, rx * 2, ry * 2))
        pygame.draw.ellipse(s, c, (px - rx, py - ry, rx * 2, ry * 2))
        hi = (min(255, c[0] + 34), min(255, c[1] + 34), min(255, c[2] + 30))
        pygame.draw.arc(s, hi, (px - rx + 1, py - ry, max(2, rx * 2 - 2), max(2, ry + 1)), 0.4, 2.8, 1)
    return s


def _river_reed(variant=0):
    """Tall river grass / reed tuft growing along banks and shallow water (24x28)."""
    s = _surf(24, 28)
    rng = random.Random(7500 + int(variant) * 67)
    _contact_shadow(s, 12, 23, 8, 3, 70)
    blades = 6 + (variant % 3)
    for i in range(blades):
        bx = 6 + i * 2 + rng.randint(-1, 1)
        by = 24
        bh = rng.randint(12, 20)
        lean = rng.randint(-4, 4)
        col = rng.choice(((54, 98, 58), (68, 118, 66), (44, 82, 52), (82, 128, 70)))
        pygame.draw.line(s, col, (bx, by), (bx + lean, by - bh), 2 if i % 2 == 0 else 1)
        if i % 3 == 0 and variant % 2 == 0:
            # Cattail / seed head
            pygame.draw.line(s, (92, 62, 38), (bx + lean, by - bh + 2), (bx + lean, by - bh + 6), 2)
    return s


def _stone_bridge_deck(variant=0):
    """Synchronized ashlar stone bridge tile matching Map 1 stone bridge palette (32x32)."""
    s = _surf(32, 32)
    v = int(variant) & 3
    rng = random.Random(7700 + v * 29)
    s.fill(BRIDGE_STONE)
    # Ashlar flagstone blocks
    rows = (0, 8, 16, 24)
    for ri, ry in enumerate(rows):
        offset = 0 if ri % 2 == 0 else 8
        for cx in range(-8, 36, 16):
            bx = cx + offset
            shade = rng.randint(-9, 10)
            col = (
                max(0, min(255, BRIDGE_STONE[0] + shade)),
                max(0, min(255, BRIDGE_STONE[1] + shade)),
                max(0, min(255, BRIDGE_STONE[2] + shade)),
            )
            pygame.draw.rect(s, col, (bx + 1, ry + 1, 14, 6))
            pygame.draw.line(s, BRIDGE_STONE_L, (bx + 1, ry + 1), (bx + 14, ry + 1), 1)
            pygame.draw.line(s, BRIDGE_STONE_D, (bx, ry + 7), (bx + 15, ry + 7), 1)
            pygame.draw.line(s, BRIDGE_STONE_D, (bx + 15, ry), (bx + 15, ry + 7), 1)
    # Subtle cracks / moss along stone seams
    if v in (1, 3):
        pygame.draw.rect(s, BRIDGE_MOSS, (rng.randint(2, 22), rng.choice((7, 15, 23)), 4, 2))
    if v == 2:
        px = rng.randint(6, 22)
        py = rng.randint(6, 22)
        pygame.draw.line(s, (54, 58, 66), (px, py), (px + 4, py + 2), 1)
        pygame.draw.line(s, (54, 58, 66), (px + 4, py + 2), (px + 2, py + 5), 1)
    return s


def _stone_cliff_edge(variant=0):
    """Natural rocky cliff outcrop framing outer Highland east/west banks (40x32)."""
    s = _surf(40, 32)
    v = int(variant) & 3
    rng = random.Random(7900 + v * 37)
    _contact_shadow(s, 20, 26, 17, 5, 85)
    pts = [(2, 25), (6, 13), (15, 7), (26, 8), (34, 14), (38, 25), (28, 28), (11, 28)]
    pygame.draw.polygon(s, (66, 70, 78), pts)
    pygame.draw.polygon(s, (92, 96, 106), [(5, 23), (8, 13), (15, 8), (24, 9), (26, 20), (14, 24)])
    pygame.draw.polygon(s, (124, 128, 136), [(8, 13), (15, 8), (24, 9), (21, 13), (12, 14)])
    # Grass / moss cap
    pygame.draw.polygon(s, (64, 104, 62), [(9, 12), (15, 7), (24, 8), (27, 11), (18, 11)])
    pygame.draw.polygon(s, (84, 126, 72), [(12, 10), (16, 7), (22, 8), (20, 10)])
    # Cracks
    for _ in range(3):
        cx = rng.randint(10, 28)
        cy = rng.randint(14, 22)
        pygame.draw.line(s, (42, 46, 54), (cx, cy), (cx + rng.randint(-3, 4), cy + 5), 1)
    return s


@lru_cache(maxsize=512)
def highland_prop_art(name, variant=0, frame=0):
    if name == "dead_horse":
        return _dead_horse(variant)
    if name == "nolan_dead_horse":
        return _nolan_dead_horse()
    if name == "helmet_blue":
        return _helmet_debris("blue", variant)
    if name == "helmet_red":
        return _helmet_debris("red", variant)
    if name == "helmet_plain":
        return _helmet_debris("plain", variant)
    if name == "spear_debris":
        return _spear_debris(variant)
    if name == "armor_debris":
        return _armor_debris(variant)
    if name == "sword_debris":
        return _sword_debris(variant)
    if name == "arrow_debris":
        return _arrow_debris(variant)
    if name == "burnt_wheel":
        return _burnt_wheel(variant)
    if name == "blood_puddle":
        return _blood_puddle(variant)
    if name == "gauntlet_debris":
        return _gauntlet_debris(variant)
    if name == "banner_blue":
        return _war_banner("blue", frame)
    if name == "banner_red":
        return _war_banner("red", frame)
    if name == "fortress_wall":
        return _fortress_wall(variant)
    if name == "fortress_tower":
        return _fortress_tower(variant)
    if name == "fortress_gate":
        return _fortress_gate(frame)
    if name == "fortress_house_a":
        return _fortress_house(0, variant)
    if name == "fortress_house_b":
        return _fortress_house(1, variant)
    if name == "fortress_house_c":
        return _fortress_house(2, variant)
    if name == "church":
        return _church(variant)
    if name == "training_camp":
        return _training_camp(variant)
    if name == "fortress_shop_a":
        return _fortress_shop(0)
    if name == "fortress_shop_b":
        return _fortress_shop(1 + (variant % 3))
    if name == "fortress_forge":
        return _fortress_forge(frame)
    if name == "grand_waterfall":
        return _grand_waterfall(frame)
    if name == "townhouse_row":
        return _townhouse_row(variant)
    if name == "barracks":
        return _barracks(variant)
    if name == "keep_hall":
        return _keep_hall(frame)
    if name == "forge_warehouse":
        return _forge_warehouse(variant)
    if name == "inn_hall":
        return _inn_hall(variant)
    if name == "stone_arch":
        return _stone_arch(variant)
    if name == "knight_statue":
        return _knight_statue(variant)
    if name == "market_carpet":
        return _market_carpet(variant)
    if name == "flower_planter":
        return _flower_planter(variant)
    if name == "hedge_row":
        return _hedge_row(variant)
    if name == "wooden_bench":
        return _wooden_bench(variant)
    if name == "notice_board":
        return _notice_board(variant)
    if name == "stone_well":
        return _stone_well(variant)
    if name == "low_stone_wall":
        return _low_stone_wall(variant)
    if name == "gravestone":
        return _gravestone(variant)
    if name == "crate_barrel_cluster":
        return _crate_barrel_cluster(variant)
    if name == "wooden_cart":
        return _wooden_cart(variant)
    if name == "archery_target":
        return _archery_target(variant)
    if name == "straw_dummy":
        return _straw_dummy(variant)
    if name == "weapon_rack":
        return _weapon_rack(variant)
    if name == "war_tent":
        return _war_tent(variant)
    if name == "armor_stand":
        return _armor_stand(variant)
    if name == "iron_sign":
        return _iron_sign(variant)
    if name == "wall_pennant":
        return _wall_pennant(variant, frame)
    if name == "wall_vines":
        return _wall_vines(variant)
    if name == "plaza_ring":
        return _plaza_ring(variant)
    if name == "coal_ore_pile":
        return _coal_ore_pile(variant)
    if name == "wood_fence":
        return _wood_fence(variant)
    if name == "fortress_wall_side":
        return _fortress_wall_side(variant)
    if name == "fortress_wall_pillar":
        return _fortress_wall_pillar(variant)
    if name == "grass_tuft":
        return _grass_tuft(variant)
    if name == "small_bush":
        return _small_bush(variant)
    if name == "townhouse_row_back":
        return _townhouse_row_back(variant)
    if name == "twig_cluster":
        return _twig_cluster(variant)
    if name == "fallen_branch":
        return _fallen_branch(variant)
    if name == "wild_fern":
        return _wild_fern(variant)
    if name == "church_carpet":
        return _church_carpet(variant)
    if name == "altar_table":
        return _altar_table(frame)
    if name == "candelabra":
        return _candelabra(frame)
    if name == "flower_urn":
        return _flower_urn(variant)
    if name == "incense_table":
        return _incense_table(variant)
    if name == "stained_window":
        return _stained_window(variant)
    if name == "bunk_bed":
        return _bunk_bed(variant)
    if name == "footlocker":
        return _footlocker(variant)
    if name == "tactical_table":
        return _tactical_table(variant)
    if name == "sandbag_pile":
        return _sandbag_pile(variant)
    if name == "crossed_weapons":
        return _crossed_weapons(variant)
    if name == "bar_counter":
        return _bar_counter(variant)
    if name == "tavern_table":
        return _tavern_table(variant)
    if name == "hearth_fireplace":
        return _hearth_fireplace(frame)
    if name == "wine_barrel_rack":
        return _wine_barrel_rack(variant)
    if name == "inn_rug":
        return _inn_rug(variant)
    if name == "bookshelf_mini":
        return _bookshelf_mini(variant)
    if name == "river_current":
        return _river_current(variant, frame)
    if name == "river_bank_edge":
        return _river_bank_edge(variant)
    if name == "river_stone_wall":
        return _river_stone_wall(variant)
    if name == "cobble_bank":
        return _cobble_bank(variant)
    if name == "river_reed":
        return _river_reed(variant)
    if name == "stone_bridge_deck":
        return _stone_bridge_deck(variant)
    if name == "stone_cliff_edge":
        return _stone_cliff_edge(variant)
    return None


# ---------------------------------------------------------------------------
# Houseless Knight Nolan & Gothic Warhorse (Highland Fortress Gate Boss)
# ---------------------------------------------------------------------------
def _nolan_dead_horse():
    """Fallen large Gothic armored warhorse baked onto Courtyard chunk (136x78)."""
    w, h = 136, 78
    s = _surf(w, h)
    cx, cy = w // 2, 48
    _contact_shadow(s, cx, cy + 8, 50, 14, 108)
    # Ash & dust smudge under fallen steed
    dust = _surf(88, 28)
    pygame.draw.ellipse(dust, (96, 88, 78, 118), (4, 3, 80, 22))
    s.blit(dust, (cx - 44, cy - 2))

    out = (18, 20, 26)
    coat_d = (44, 46, 52)
    coat_m = (72, 74, 82)
    mane_c = (28, 30, 36)
    steel_d = (52, 58, 68)
    steel_m = (88, 96, 110)
    steel_l = (140, 150, 166)
    rust = (118, 74, 44)
    cap_d = (46, 52, 62)
    cap_m = (68, 76, 88)
    mud = (74, 60, 46)
    leather = (68, 48, 32)

    # Sprawled heavy legs
    pygame.draw.line(s, out, (cx - 28, cy + 2), (cx - 52, cy + 20), 9)
    pygame.draw.line(s, coat_d, (cx - 28, cy + 2), (cx - 52, cy + 20), 5)
    pygame.draw.line(s, out, (cx - 12, cy + 6), (cx - 32, cy + 24), 8)
    pygame.draw.line(s, coat_d, (cx - 12, cy + 6), (cx - 32, cy + 24), 4)
    pygame.draw.line(s, out, (cx + 18, cy + 4), (cx + 42, cy + 22), 9)
    pygame.draw.line(s, coat_d, (cx + 18, cy + 4), (cx + 42, cy + 22), 5)
    # Iron horseshoes
    for hx, hy in ((cx - 52, cy + 20), (cx - 32, cy + 24), (cx + 42, cy + 22)):
        pygame.draw.circle(s, steel_d, (hx, hy), 3)

    # Heavy warhorse torso
    pygame.draw.ellipse(s, out, (cx - 38, cy - 22, 74, 34))
    pygame.draw.ellipse(s, coat_d, (cx - 35, cy - 20, 68, 30))
    pygame.draw.ellipse(s, coat_m, (cx - 28, cy - 18, 48, 17))

    # Tattered ash-grey / slate caparison blanket with mud stains
    _poly(s, out, [(cx - 24, cy - 20), (cx + 16, cy - 20), (cx + 20, cy + 6), (cx + 8, cy + 2),
                   (cx - 2, cy + 7), (cx - 14, cy + 3), (cx - 26, cy + 7)])
    _poly(s, cap_d, [(cx - 22, cy - 18), (cx + 14, cy - 18), (cx + 18, cy + 4), (cx + 8, cy),
                     (cx - 2, cy + 5), (cx - 14, cy + 1), (cx - 24, cy + 5)])
    _poly(s, cap_m, [(cx - 16, cy - 16), (cx + 8, cy - 16), (cx + 10, cy - 4), (cx - 18, cy - 4)])
    # Mud & patch straps
    pygame.draw.ellipse(s, mud, (cx - 18, cy - 2, 12, 5))
    pygame.draw.ellipse(s, mud, (cx + 2, cy - 1, 9, 4))
    pygame.draw.line(s, leather, (cx - 20, cy - 10), (cx + 14, cy - 10), 2)
    pygame.draw.line(s, rust, (cx - 4, cy - 19), (cx - 4, cy + 4), 2)

    # Shaggy tail
    pygame.draw.line(s, mane_c, (cx - 36, cy - 10), (cx - 58, cy + 2), 6)
    pygame.draw.line(s, (56, 58, 66), (cx - 38, cy - 10), (cx - 56, cy), 2)

    # Armored neck (crinet) & head with chipped chamfron
    _poly(s, out, [(cx + 22, cy - 12), (cx + 46, cy - 6), (cx + 54, cy + 6), (cx + 30, cy + 6)])
    _poly(s, coat_d, [(cx + 24, cy - 10), (cx + 44, cy - 4), (cx + 51, cy + 5), (cx + 31, cy + 4)])
    # Rusted crinet plates
    for px in (cx + 24, cx + 31, cx + 38):
        pygame.draw.line(s, steel_d, (px, cy - 10), (px - 2, cy + 2), 4)
        pygame.draw.line(s, steel_m, (px, cy - 10), (px - 1, cy - 2), 2)
    pygame.draw.line(s, rust, (cx + 31, cy - 6), (cx + 33, cy - 1), 2)
    # Chipped steel chamfron on face
    _poly(s, steel_d, [(cx + 42, cy - 6), (cx + 56, cy + 2), (cx + 52, cy + 7), (cx + 38, cy + 1)])
    _poly(s, steel_l, [(cx + 44, cy - 5), (cx + 51, cy - 1), (cx + 48, cy + 1)])
    # Shaggy mane
    pygame.draw.line(s, mane_c, (cx + 20, cy - 13), (cx + 42, cy - 7), 4)
    # Closed dim eye slit
    pygame.draw.line(s, (24, 24, 28), (cx + 45, cy + 1), (cx + 48, cy + 2), 2)
    return s


@lru_cache(maxsize=256)
def nolan_greatsword_surf(phase=1, enraged=False, angle_q=0):
    """Cached chipped iron greatsword of Nolan with cloth-wrapped hilt (step 5 deg)."""
    w, h = 78, 22
    s = _surf(w, h)
    out = (14, 16, 22)
    steel_d = (56, 60, 68)
    steel_m = (102, 108, 120)
    steel_l = (166, 174, 188)
    rust = (118, 72, 42)
    cloth_d = (98, 86, 68)
    cloth_l = (138, 122, 96)
    glow_c = (248, 152, 68) if (phase >= 2 or enraged) else (132, 206, 248)

    # Pommel & cloth-wrapped hilt
    pygame.draw.rect(s, out, (2, 9, 19, 5))
    pygame.draw.rect(s, cloth_d, (3, 10, 16, 3))
    for gx in (5, 9, 13, 16):
        pygame.draw.line(s, cloth_l, (gx, 10), (gx + 1, 12), 1)
    pygame.draw.circle(s, steel_m, (3, 11), 2)

    # Plain worn Gothic crossguard
    pygame.draw.polygon(s, out, [(18, 4), (24, 9), (24, 14), (18, 19), (16, 11)])
    pygame.draw.polygon(s, steel_d, [(19, 6), (23, 10), (23, 13), (19, 17), (18, 11)])
    s.set_at((20, 7), rust)

    # Heavy chipped iron blade with visible notches
    blade_out = [(22, 7), (44, 8), (47, 10), (50, 8), (66, 8), (76, 11), (66, 15),
                 (56, 15), (54, 13), (51, 15), (22, 16)]
    blade_in = [(23, 8), (43, 9), (47, 11), (50, 9), (65, 9), (74, 11), (65, 14),
                (57, 14), (54, 12), (51, 14), (23, 15)]
    pygame.draw.polygon(s, out, blade_out)
    pygame.draw.polygon(s, steel_d, blade_in)
    pygame.draw.line(s, steel_m, (24, 11), (72, 11), 2)
    pygame.draw.line(s, steel_l, (25, 9), (43, 9), 1)
    pygame.draw.line(s, steel_l, (51, 9), (65, 9), 1)
    # Faint rust & cold-blue or hot-ember edge glint (NO purple Abyss)
    s.set_at((33, 13), rust)
    s.set_at((61, 13), rust)
    pygame.draw.line(s, glow_c, (52, 10), (72, 11), 1)
    if phase >= 2 or enraged:
        pygame.draw.line(s, (255, 214, 128), (62, 11), (73, 11), 1)

    pad_w = 160
    big = _surf(pad_w, pad_w)
    big.blit(s, (pad_w // 2 - 14, pad_w // 2 - 11))
    return pygame.transform.rotate(big, -angle_q)


@lru_cache(maxsize=512)
def nolan_body_surf(pose="idle", phase=1, enraged=False, facing_right=True, anim_q=0):
    """Cached 2x chunky pixel-art body for Houseless Knight Nolan (96x120 px, matches Artorias).

    Enlarged Highland gothic_soldier armor with rusted cracked sallet helm,
    tattered plume, burlap neck scarf, frayed cloak, belt rope/pouch/canteen,
    and mud/ash grime on hem & boots.
    """
    cw, ch = 48, 60
    s = _surf(cw, ch)
    out = (14, 16, 22)
    steel_dd = (32, 36, 44)
    steel_d = (54, 60, 70)
    steel_m = (88, 96, 110)
    steel_l = (142, 152, 168)
    rust = (122, 74, 44)
    bronze = (164, 134, 72)
    cloak_d = (40, 44, 52)
    cloak_m = (60, 66, 78)
    cloak_l = (84, 92, 106)
    scarf_d = (106, 92, 68)
    scarf_m = (142, 124, 92)
    mud = (72, 58, 44)
    rope = (138, 112, 72)
    eye_col = (252, 158, 68) if (phase >= 2 or enraged) else (136, 212, 250)

    MOUNTED_POSES = ("mounted", "mounted_idle", "mounted_gallop", "mounted_charge",
                     "mounted_attack", "mounted_telegraph", "mounted_roar", "mounted_kick",
                     "mounted_buff", "mounted_stagger")
    is_mounted = pose in MOUNTED_POSES
    q = anim_q % 6
    stride = (-3, -1, 2, 3, 1, -2)[q] if pose in ("walk", "run") else 0
    if pose == "idle":
        bob = (0, 0, -1, -1, 0, 0)[q]
    elif pose in ("walk", "run"):
        bob = 1 if q % 2 == 1 else 0
    elif pose in ("buff", "kneel"):
        bob = 2
    elif pose == "mounted_gallop":
        bob = (-1, -2, -1, 0, -2, 0)[q]
    elif pose == "mounted_charge":
        bob = (-1, -2, -1, 0, -2, -1)[q]
    elif pose == "mounted_roar":
        bob = -2
    elif pose == "mounted_kick":
        bob = -1
    elif is_mounted:
        bob = (0, 0, -1, -1, 0, 0)[q]
    else:
        bob = 0
    if is_mounted:
        # Lean forward in the saddle during charge/gallop/attack; sit back on roar
        lean_x = 3 if pose in ("mounted_charge", "mounted_attack") else (
            2 if pose in ("mounted_gallop", "mounted_kick") else (
            -1 if pose == "mounted_roar" else (1 if pose == "mounted_telegraph" else 0)))
        hunch = 2 if pose in ("mounted_charge", "mounted_buff") else (1 if pose in ("mounted_gallop", "mounted_attack", "mounted_telegraph") else 0)
        by = 54
    else:
        lean_x = 0
        hunch = 4 if pose == "kneel" else (3 if pose in ("buff", "stagger", "death") else (1 if pose == "telegraph" else 0))
        by = 54 + (3 if pose == "death" else (4 if pose == "kneel" else 0))
    cx = 24
    sway = (-2, -1, 1, 3, 2, 0)[q] + (4 if pose in ("mounted_gallop", "mounted_charge", "mounted_attack") else (3 if pose in ("run", "flip", "mounted") or is_mounted else 0))

    # Layer 1: Tattered slate-ash cloak fluttering behind
    pts = [
        (cx - 6, by - 36 + bob + hunch),
        (cx + 5, by - 36 + bob + hunch),
        (cx - 12 - sway, by - 25),
        (cx - 18 - sway, by - 13),
        (cx - 15 - sway // 2, by - 9),
        (cx - 11 - sway // 2, by - 14),
        (cx - 8 - sway // 3, by - 8),
        (cx - 4, by - 15),
    ]
    pygame.draw.polygon(s, out, pts)
    pygame.draw.polygon(s, cloak_d, [(x + 1, y) for x, y in pts])
    pygame.draw.polygon(s, cloak_m, [pts[0], (cx + 2, by - 34 + bob), (cx - 12 - sway, by - 17), (cx - 16 - sway, by - 14)])
    pygame.draw.line(s, cloak_l, (cx - 5, by - 34 + bob), (cx - 15 - sway, by - 16), 1)
    # Mud & ash grime along tattered cloak hem
    pygame.draw.line(s, mud, (cx - 16 - sway // 2, by - 10), (cx - 10 - sway // 3, by - 9), 2)

    # Layer 2: Heavy Gothic greaves & boots (with mud)
    if is_mounted:
        # True seated cavalry pose: saddle contact shadow, forward-bent armored thigh,
        # poleyn knee cop, bent shin tucked back into an iron stirrup & leather strap.
        saddle_y = by - 15 + bob
        # Subtle saddle & thigh shadow hugging the horse flank
        pygame.draw.ellipse(s, (16, 18, 22, 110), (cx - 9, saddle_y + 1, 20, 9))
        # Leather saddle strap & iron stirrup hanging straight down from hip
        stir_x = cx + (1 if pose not in ("mounted_roar",) else 3)
        stir_y = saddle_y + 12
        pygame.draw.line(s, (72, 50, 32), (cx + 1, saddle_y + 2), (stir_x, stir_y - 1), 2)
        pygame.draw.rect(s, out, (stir_x - 3, stir_y - 2, 6, 4))
        pygame.draw.rect(s, bronze, (stir_x - 2, stir_y - 1, 4, 2))

        # Horizontal armored thigh (cuisses) extending forward across the saddle
        thigh_pts = [
            (cx - 6, saddle_y - 2),
            (cx + 8, saddle_y - 1),
            (cx + 10, saddle_y + 5),
            (cx - 5, saddle_y + 6),
        ]
        pygame.draw.polygon(s, out, thigh_pts)
        pygame.draw.polygon(s, steel_d, [(cx - 5, saddle_y - 1), (cx + 7, saddle_y), (cx + 8, saddle_y + 4), (cx - 4, saddle_y + 5)])
        pygame.draw.line(s, steel_l, (cx - 3, saddle_y), (cx + 6, saddle_y + 1), 1)

        # Articulated knee cop (poleyn) bent sharply downward (~100 deg)
        kx, ky = cx + 8, saddle_y + 3
        pygame.draw.circle(s, out, (kx, ky), 4)
        pygame.draw.circle(s, steel_m, (kx, ky), 3)
        pygame.draw.circle(s, steel_l, (kx - 1, ky - 1), 1)

        # Bent lower leg (greave) tucked slightly back into the stirrup
        shin_pts = [
            (kx - 2, ky + 1),
            (kx + 3, ky + 1),
            (stir_x + 2, stir_y + 1),
            (stir_x - 3, stir_y + 1),
        ]
        pygame.draw.polygon(s, out, shin_pts)
        pygame.draw.polygon(s, steel_dd, [(kx - 1, ky + 2), (kx + 2, ky + 2), (stir_x + 1, stir_y), (stir_x - 2, stir_y)])
        pygame.draw.line(s, steel_m, (kx, ky + 2), (stir_x, stir_y - 1), 1)
        # Armored boot (sabaton) resting firmly inside stirrup with mud flecks
        boot_pts = [
            (stir_x - 3, stir_y - 1),
            (stir_x + 5, stir_y + 1),
            (stir_x + 5, stir_y + 4),
            (stir_x - 3, stir_y + 3),
        ]
        pygame.draw.polygon(s, out, boot_pts)
        pygame.draw.polygon(s, steel_d, [(stir_x - 2, stir_y), (stir_x + 4, stir_y + 1), (stir_x + 4, stir_y + 3), (stir_x - 2, stir_y + 2)])
        pygame.draw.line(s, mud, (stir_x - 1, stir_y + 2), (stir_x + 3, stir_y + 2), 1)
        # Gloved bridle arm reaching forward slightly toward reins
        rein_y = saddle_y - 4 + hunch
        pygame.draw.line(s, out, (cx + 2 + lean_x, by - 28 + bob + hunch), (cx + 12 + lean_x, rein_y), 5)
        pygame.draw.line(s, steel_d, (cx + 2 + lean_x, by - 28 + bob + hunch), (cx + 12 + lean_x, rein_y), 3)
        pygame.draw.circle(s, out, (cx + 12 + lean_x, rein_y), 3)
        pygame.draw.circle(s, steel_m, (cx + 12 + lean_x, rein_y), 2)
    elif pose in ("flip", "leap", "dismount"):
        for ox, oy in ((-5, -6), (1, -9)):
            pygame.draw.rect(s, out, (cx + ox, by - 16 + oy, 5, 13))
            pygame.draw.rect(s, steel_d, (cx + ox + 1, by - 15 + oy, 3, 11))
            pygame.draw.rect(s, mud, (cx + ox + 1, by - 6 + oy, 3, 2))
    elif pose == "death":
        pygame.draw.rect(s, out, (cx - 8, by - 9, 16, 9))
        pygame.draw.rect(s, steel_d, (cx - 7, by - 8, 14, 7))
    elif pose == "kneel":
        pygame.draw.rect(s, out, (cx - 6, by - 12, 6, 9))
        pygame.draw.rect(s, steel_d, (cx - 5, by - 11, 4, 7))
        pygame.draw.rect(s, out, (cx + 1, by - 10, 6, 10))
        pygame.draw.rect(s, steel_m, (cx + 2, by - 9, 4, 8))
        pygame.draw.rect(s, mud, (cx + 2, by - 3, 4, 2))
    else:
        for fx in (cx - 5 + stride, cx + 1 - stride):
            pygame.draw.rect(s, out, (fx, by - 18 + bob, 5, 18))
            pygame.draw.rect(s, steel_dd, (fx + 1, by - 17 + bob, 3, 16))
            pygame.draw.rect(s, steel_m, (fx + 1, by - 16 + bob, 2, 10))
            pygame.draw.rect(s, steel_l, (fx + 1, by - 15 + bob, 1, 5))
            # Mud splatters on iron boots
            pygame.draw.rect(s, mud, (fx + 1, by - 4 + bob, 3, 3))

    # Layer 3: Enlarged Highland Gothic fluted cuirass & frayed waist tabard
    tx = cx + lean_x
    ty = by - 34 + bob + hunch if is_mounted else by - 36 + bob + hunch
    cx_hip = cx
    cx = tx
    pygame.draw.rect(s, out, (cx - 8, ty, 16, 19))
    pygame.draw.rect(s, steel_dd, (cx - 7, ty + 1, 14, 17))
    pygame.draw.rect(s, steel_d, (cx - 6, ty + 1, 12, 13))
    pygame.draw.rect(s, steel_m, (cx - 5, ty + 2, 10, 8))
    # Fluted Gothic ribs + bronze trim
    pygame.draw.line(s, steel_l, (cx - 2, ty + 2), (cx - 2, ty + 11), 1)
    pygame.draw.line(s, steel_l, (cx + 2, ty + 2), (cx + 2, ty + 11), 1)
    pygame.draw.line(s, bronze, (cx - 6, ty + 1), (cx + 6, ty + 1), 1)
    # Subtle rust patch
    s.set_at((cx + 4, ty + 7), rust)
    s.set_at((cx - 4, ty + 9), rust)

    # Tattered waist tabard + rope belt + small pouch + old canteen
    pygame.draw.polygon(s, cloak_d, [(cx - 6, ty + 14), (cx + 6, ty + 14), (cx + 7, ty + 24),
                                     (cx + 2, ty + 20), (cx - 2, ty + 24), (cx - 7, ty + 21)])
    pygame.draw.line(s, mud, (cx - 5, ty + 21), (cx + 6, ty + 22), 1)
    # Frayed rope belt
    pygame.draw.line(s, rope, (cx - 7, ty + 14), (cx + 7, ty + 14), 2)
    # Small travel pouch (left hip)
    pygame.draw.rect(s, out, (cx - 9, ty + 14, 5, 6))
    pygame.draw.rect(s, (88, 66, 44), (cx - 8, ty + 15, 3, 4))
    # Old canteen / waterskin (right hip)
    pygame.draw.circle(s, out, (cx + 7, ty + 17), 3)
    pygame.draw.circle(s, (108, 84, 58), (cx + 7, ty + 17), 2)

    # Layer 4: Gothic Pauldrons + arms (both intact, heavy warrior stance)
    pygame.draw.polygon(s, out, [(cx + 5, ty), (cx + 12, ty - 2), (cx + 13, ty + 7), (cx + 6, ty + 8)])
    pygame.draw.polygon(s, steel_m, [(cx + 6, ty + 1), (cx + 11, ty), (cx + 12, ty + 6), (cx + 7, ty + 7)])
    pygame.draw.line(s, bronze, (cx + 6, ty + 1), (cx + 11, ty), 1)

    pygame.draw.polygon(s, out, [(cx - 12, ty + 1), (cx - 6, ty), (cx - 5, ty + 8), (cx - 11, ty + 8)])
    pygame.draw.polygon(s, steel_d, [(cx - 11, ty + 2), (cx - 7, ty + 1), (cx - 6, ty + 6), (cx - 10, ty + 7)])
    pygame.draw.line(s, steel_dd, (cx - 9, ty + 8), (cx - 10, ty + 15), 3)

    # Layer 5: Burlap/wool tattered neck scarf covering half chin (wandering knight vibe)
    hy = ty - 12
    pygame.draw.rect(s, out, (cx - 6, ty - 3, 13, 6))
    pygame.draw.rect(s, scarf_d, (cx - 5, ty - 2, 11, 4))
    pygame.draw.line(s, scarf_m, (cx - 4, ty - 1), (cx + 5, ty - 1), 1)
    # Scarf tail fluttering behind
    pygame.draw.line(s, scarf_d, (cx - 5, ty - 1), (cx - 13 - sway // 2, ty + 3), 3)
    pygame.draw.line(s, scarf_m, (cx - 6, ty - 1), (cx - 12 - sway // 2, ty + 2), 1)

    # Layer 6: Rusted Sallet / Knight Helm (NO tall horns or pointed crown!)
    # Small tattered old plume at back of sallet
    plume = [(cx - 2, hy + 2), (cx - 8 - sway // 2, hy), (cx - 12 - sway, hy + 5), (cx - 7, hy + 5)]
    pygame.draw.polygon(s, out, plume)
    pygame.draw.polygon(s, (78, 74, 70), plume[:3])
    pygame.draw.line(s, (118, 110, 102), (cx - 3, hy + 2), (cx - 10 - sway, hy + 4), 1)
    # Rounded sallet dome with slight rear tail
    helm_pts = [(cx - 7, hy + 10), (cx - 5, hy + 3), (cx, hy + 1), (cx + 5, hy + 3), (cx + 6, hy + 10)]
    pygame.draw.polygon(s, out, helm_pts)
    pygame.draw.polygon(s, steel_d, [(cx - 6, hy + 9), (cx - 4, hy + 4), (cx, hy + 2), (cx + 4, hy + 4), (cx + 5, hy + 9)])
    pygame.draw.line(s, steel_l, (cx - 2, hy + 3), (cx + 3, hy + 4), 1)
    # Subtle crack & rust fleck on one side of helm
    pygame.draw.line(s, (22, 20, 24), (cx - 3, hy + 3), (cx - 1, hy + 6), 1)
    s.set_at((cx - 4, hy + 5), rust)
    # Deep shadowed visor slit + cold blue or ember-amber eye glow
    pygame.draw.rect(s, (12, 12, 18), (cx - 1, hy + 6, 6, 3))
    pygame.draw.rect(s, eye_col, (cx + 2, hy + 7, 2, 1))

    out_s = pygame.transform.scale(s, (cw * 2, ch * 2))
    if not facing_right:
        out_s = pygame.transform.flip(out_s, True, False)
    return out_s


@lru_cache(maxsize=512)
def nolan_horse_surf(state="idle", anim_q=0, facing_right=True, phase=1):
    """Cached Gothic armored warhorse for Nolan (136x112 px, ~1.25x SpearKnight horse).

    Smooth 6-frame gallop cycle, reused via pygame.transform.flip for Left/Right.
    States: 'idle', 'gallop', 'charge', 'roar', 'kick_telegraph', 'kick'.
    """
    w, h = 136, 112
    s = _surf(w, h)
    cx, foot_y = w // 2, h - 10
    q = anim_q % 6

    out = (16, 18, 24)
    coat_d = (40, 42, 48)
    coat_m = (68, 70, 78)
    coat_l = (96, 100, 110)
    mane_c = (26, 28, 34)
    steel_d = (52, 58, 68)
    steel_m = (90, 98, 112)
    steel_l = (146, 156, 174)
    rust = (118, 72, 42)
    cap_d = (44, 50, 60)
    cap_m = (66, 74, 86)
    mud = (74, 60, 46)
    leather = (68, 48, 32)
    eye_col = (252, 158, 68) if phase >= 2 else (136, 212, 250)

    # Motion parameters
    if state == "gallop":
        bob = (-2, -5, -3, 0, -4, -1)[q]
        body_tilt = (-2, -4, 0, 3, 1, -1)[q]
        stride = (-14, -6, 10, 16, 6, -8)[q]
        rear_off = (0, 0)
        head_drop = 2
    elif state == "charge":
        bob = (-3, -6, -2, 0, -5, -2)[q]
        body_tilt = 5
        stride = (-18, -8, 14, 20, 8, -10)[q]
        rear_off = (0, 0)
        head_drop = 14
    elif state == "roar":
        bob = -12
        body_tilt = -18
        stride = 0
        rear_off = (0, -24)
        head_drop = -12
    elif state == "kick_telegraph":
        bob = -2
        body_tilt = 6
        stride = 0
        rear_off = (-6, -10)
        head_drop = 4
    elif state == "kick":
        bob = -4
        body_tilt = 14
        stride = 0
        rear_off = (-22, -20)
        head_drop = 8
    else:  # idle
        bob = (0, 0, -1, -1, 0, 0)[q]
        body_tilt = 0
        stride = 0
        rear_off = (0, 0)
        head_drop = 0

    _contact_shadow(s, cx, foot_y + 1, 44, 11, 110)

    bx = cx
    by = foot_y - 34 + bob
    sway = (-3, -1, 2, 4, 2, -1)[q]

    # Back legs (rear)
    for idx, ox in enumerate((-26, -18)):
        rx = bx + ox
        ry = by + 10
        if state == "kick":
            kx, ky = rx - 22 + idx * 4, ry + 2 + idx * 2
            pygame.draw.line(s, out, (rx, ry), (kx, ky), 9)
            pygame.draw.line(s, coat_d, (rx, ry), (kx, ky), 5)
            pygame.draw.circle(s, steel_m, (kx, ky), 4)
        elif state == "kick_telegraph":
            kx, ky = rx - 8 + idx * 3, ry + 14
            pygame.draw.line(s, out, (rx, ry), (kx, ky), 8)
            pygame.draw.line(s, coat_d, (rx, ry), (kx, ky), 4)
        elif state in ("gallop", "charge"):
            swing = stride if idx == 0 else -stride // 2
            kx, ky = rx + swing, foot_y - (4 if swing > 6 else 0)
            pygame.draw.line(s, out, (rx, ry), (kx, ky), 8)
            pygame.draw.line(s, coat_d, (rx, ry), (kx, ky), 4)
            pygame.draw.circle(s, mud, (kx, ky - 2), 3)
        else:
            pygame.draw.line(s, out, (rx, ry), (rx - 2, foot_y), 8)
            pygame.draw.line(s, coat_d, (rx, ry), (rx - 2, foot_y), 4)
            pygame.draw.circle(s, steel_d, (rx - 2, foot_y), 3)

    # Front legs
    for idx, ox in enumerate((18, 26)):
        fx = bx + ox
        fy = by + 10 + (body_tilt // 3)
        if state == "roar":
            kx, ky = fx + 12 + idx * 4, fy - 14 - idx * 4
            pygame.draw.line(s, out, (fx, fy), (kx, ky), 9)
            pygame.draw.line(s, coat_m, (fx, fy), (kx, ky), 5)
            pygame.draw.circle(s, steel_m, (kx, ky), 4)
        elif state in ("gallop", "charge"):
            swing = -stride if idx == 0 else stride // 2
            kx, ky = fx + swing, foot_y - (5 if swing < -6 else 0)
            pygame.draw.line(s, out, (fx, fy), (kx, ky), 8)
            pygame.draw.line(s, coat_m, (fx, fy), (kx, ky), 4)
            pygame.draw.circle(s, mud, (kx, ky - 2), 3)
        else:
            pygame.draw.line(s, out, (fx, fy), (fx + 2, foot_y), 8)
            pygame.draw.line(s, coat_m, (fx, fy), (fx + 2, foot_y), 4)
            pygame.draw.circle(s, steel_d, (fx + 2, foot_y), 3)

    # Shaggy tail flowing in wind
    tail_pts = [(bx - 30, by - 4), (bx - 48 - sway, by + 2), (bx - 56 - sway, by + 16), (bx - 44 - sway // 2, by + 14)]
    pygame.draw.polygon(s, out, tail_pts)
    pygame.draw.polygon(s, mane_c, tail_pts[:3])
    pygame.draw.line(s, (56, 58, 66), (bx - 32, by - 2), (bx - 50 - sway, by + 8), 2)

    # Muscular warhorse torso
    torso_y = by - 16
    pygame.draw.ellipse(s, out, (bx - 34, torso_y, 68, 32))
    pygame.draw.ellipse(s, coat_d, (bx - 32, torso_y + 2, 64, 28))
    pygame.draw.ellipse(s, coat_m, (bx - 24, torso_y + 4, 44, 15))
    pygame.draw.ellipse(s, coat_l, (bx - 16, torso_y + 6, 20, 6))

    # Rusted Gothic chest armor (peytral)
    _poly(s, out, [(bx + 18, torso_y + 4), (bx + 36, torso_y + 10), (bx + 33, torso_y + 28), (bx + 16, torso_y + 24)])
    _poly(s, steel_d, [(bx + 20, torso_y + 6), (bx + 34, torso_y + 11), (bx + 31, torso_y + 26), (bx + 18, torso_y + 22)])
    pygame.draw.line(s, steel_l, (bx + 24, torso_y + 8), (bx + 31, torso_y + 13), 2)
    pygame.draw.line(s, rust, (bx + 22, torso_y + 20), (bx + 29, torso_y + 23), 2)

    # Tattered ash-grey / slate caparison blanket with frayed hem & patched straps
    _poly(s, out, [(bx - 26, torso_y + 2), (bx + 16, torso_y + 2), (bx + 18, torso_y + 30),
                   (bx + 8, torso_y + 25), (bx - 2, torso_y + 31), (bx - 12, torso_y + 26), (bx - 28, torso_y + 32)])
    _poly(s, cap_d, [(bx - 24, torso_y + 4), (bx + 14, torso_y + 4), (bx + 16, torso_y + 27),
                     (bx + 8, torso_y + 23), (bx - 2, torso_y + 29), (bx - 12, torso_y + 24), (bx - 26, torso_y + 29)])
    _poly(s, cap_m, [(bx - 18, torso_y + 6), (bx + 8, torso_y + 6), (bx + 10, torso_y + 17), (bx - 20, torso_y + 17)])
    # Patched leather girth & mud splatters
    pygame.draw.line(s, leather, (bx - 22, torso_y + 14), (bx + 14, torso_y + 14), 2)
    pygame.draw.line(s, leather, (bx - 4, torso_y + 3), (bx - 4, torso_y + 26), 2)
    pygame.draw.ellipse(s, mud, (bx - 20, torso_y + 21, 10, 4))
    pygame.draw.ellipse(s, mud, (bx + 2, torso_y + 19, 8, 4))
    # Saddle ridge
    pygame.draw.rect(s, leather, (bx - 12, torso_y - 2, 22, 6), border_radius=2)
    pygame.draw.rect(s, steel_d, (bx - 13, torso_y - 4, 4, 6))

    # Neck & head with rusted crinet & chipped steel chamfron
    nx, ny = bx + 26, torso_y + 8 + head_drop // 2
    hx, hy = bx + 44, torso_y - 16 + head_drop
    neck_pts = [(nx - 6, ny - 6), (hx - 6, hy - 4), (hx + 6, hy + 8), (nx + 8, ny + 14)]
    pygame.draw.polygon(s, out, neck_pts)
    pygame.draw.polygon(s, coat_d, [(nx - 4, ny - 4), (hx - 4, hy - 2), (hx + 4, hy + 6), (nx + 6, ny + 12)])
    # Crinet armor bands (with 1 missing/rusted gap)
    for t in (0.25, 0.55, 0.8):
        px = int(nx + (hx - nx) * t)
        py = int(ny + (hy - ny) * t)
        pygame.draw.line(s, steel_d, (px - 5, py - 2), (px + 4, py + 6), 4)
        pygame.draw.line(s, steel_m, (px - 4, py - 2), (px + 2, py + 4), 2)
    pygame.draw.line(s, rust, (nx + 8, ny - 2), (nx + 12, ny + 2), 2)
    # Shaggy mane
    pygame.draw.line(s, mane_c, (nx - 6, ny - 6), (hx - 8 - sway // 2, hy - 6), 6)
    pygame.draw.line(s, (54, 56, 64), (nx - 6, ny - 6), (hx - 6 - sway // 2, hy - 4), 2)

    # Horse head
    head_pts = [(hx - 6, hy - 8), (hx + 14, hy - 2), (hx + 18, hy + 8), (hx + 6, hy + 10), (hx - 6, hy + 6)]
    pygame.draw.polygon(s, out, head_pts)
    pygame.draw.polygon(s, coat_d, [(hx - 4, hy - 6), (hx + 12, hy), (hx + 16, hy + 7), (hx + 6, hy + 8), (hx - 4, hy + 4)])
    # Chipped Gothic chamfron forehead plate
    _poly(s, steel_d, [(hx - 4, hy - 6), (hx + 13, hy - 1), (hx + 12, hy + 4), (hx - 2, hy)])
    _poly(s, steel_l, [(hx - 1, hy - 5), (hx + 8, hy - 2), (hx + 6, hy)])
    # Glowing eye synced with Nolan (cold blue or warm amber in Phase 2)
    pygame.draw.rect(s, (14, 14, 18), (hx + 3, hy + 1, 4, 3))
    pygame.draw.rect(s, eye_col, (hx + 5, hy + 2, 2, 1))
    # Pointed armored ears
    _poly(s, out, [(hx - 4, hy - 7), (hx - 1, hy - 15), (hx + 3, hy - 7)])
    _poly(s, coat_m, [(hx - 2, hy - 7), (hx - 1, hy - 12), (hx + 1, hy - 7)])
    # Reins leather strap
    pygame.draw.line(s, leather, (hx + 10, hy + 8), (bx - 4, torso_y + 4), 2)

    if not facing_right:
        s = pygame.transform.flip(s, True, False)
    return s


def draw_nolan(target, x, y, buff_level=0, phase=1, enraged=False, mounted=False,
               horse_state="idle", state="idle", facing_right=True, anim_t=0.0,
               weapon_angle=-0.5, z_height=0.0, flip_angle=0.0, telegraph=0.0,
               flash=False, tilt=0.0, death_frac=0.0, scale=1.0, roar_buff_t=0.0):
    """Draw Houseless Knight Nolan (mounted on Gothic Warhorse or on foot).

    NO purple Abyss aura — uses pale ash/slate-blue in Phase 1 and warm ember/ash-orange in Phase 2.
    """
    ix, iy = int(x), int(y)
    sh_scale = max(0.32, 1.0 - z_height / 170.0)
    sh_w = int((86 if mounted else 62) * sh_scale * scale)
    sh_h = int((24 if mounted else 20) * sh_scale * scale)
    try:
        from sprites import shadow_surf, soft_glow, ring_surf
        sh = shadow_surf(max(10, sh_w), max(5, sh_h), 130)
        target.blit(sh, (ix - sh.get_width() // 2, iy - sh.get_height() // 2 + 2))
    except Exception:
        soft_glow = None
        ring_surf = None

    is_hot = (phase >= 2 or buff_level >= 1 or enraged)
    # Subtle ambient glow (ash-blue or warm ember — NO purple Abyss!)
    if death_frac < 0.85 and soft_glow is not None:
        base_r = 46 if not is_hot else 64
        pulse = 0.84 + 0.16 * math.sin(anim_t * (5.5 if not is_hot else 8.5))
        gr = int(base_r * pulse * scale)
        gcol = (188, 108, 46) if is_hot else (88, 128, 162)
        g = soft_glow(gr, gcol)
        target.blit(g, (ix - gr, int(iy - z_height - (64 if mounted else 50) * scale) - gr))

    # War Roar buff aura ring around hooves (+20% DMG, +18% speed)
    if roar_buff_t > 0.0 and death_frac <= 0.0 and ring_surf is not None:
        r_buff = int((56 if mounted else 42) + 8 * math.sin(anim_t * 7.0))
        rs_b = ring_surf(r_buff, (238, 198, 104), 3)
        target.blit(rs_b, (ix - rs_b.get_width() // 2, iy - rs_b.get_height() // 2 + 2))

    # Phase 2 "Last Will" channel ring or attack telegraph warning
    if state == "buff" and death_frac <= 0.0 and ring_surf is not None:
        r_outer = int(52 + 24 * abs(math.sin(anim_t * 8.0)))
        rs = ring_surf(r_outer, (248, 148, 56), 4)
        target.blit(rs, (ix - rs.get_width() // 2, iy - rs.get_height() // 2))
    elif telegraph > 0.0 and death_frac <= 0.0 and ring_surf is not None:
        tr = int((44 if mounted else 34) + 18 * telegraph)
        tcol = (248, 168, 72) if is_hot else (228, 204, 146)
        rs = ring_surf(tr, tcol, 2)
        target.blit(rs, (ix - rs.get_width() // 2, iy - rs.get_height() // 2))

    anim_q = int(anim_t * 9.0) % 6
    rider_oy = 0

    # Render Gothic Warhorse underneath when mounted
    if mounted and death_frac < 0.9:
        horse = nolan_horse_surf(horse_state, anim_q, facing_right, phase=phase)
        if flash:
            horse = horse.copy()
            horse.fill((220, 210, 190, 0), special_flags=pygame.BLEND_RGB_ADD)
        if scale != 1.0:
            horse = pygame.transform.scale(horse, (max(10, int(horse.get_width() * scale)),
                                                   max(10, int(horse.get_height() * scale))))
        if death_frac > 0.0:
            horse = horse.copy()
            horse.set_alpha(max(0, int(255 * (1.0 - death_frac))))
        hy_draw = int(iy - z_height - horse.get_height() + 12 * scale)
        target.blit(horse, (ix - horse.get_width() // 2, hy_draw))
        # Sync seated rider height directly to nolan_horse_surf bob/rear offset
        if horse_state == "roar":
            rider_oy = int(-42 * scale)
        elif horse_state == "gallop":
            _hb = (-2, -5, -3, 0, -4, -1)[anim_q]
            rider_oy = int((-31 + _hb * 0.55) * scale)
        elif horse_state == "charge":
            _hb = (-3, -6, -2, 0, -5, -2)[anim_q]
            rider_oy = int((-30 + _hb * 0.55) * scale)
        elif horse_state == "kick":
            rider_oy = int(-33 * scale)
        else:
            rider_oy = int(-30 * scale)

    rider_ox = int((-6 if facing_right else 6) * scale) if mounted else 0
    if mounted:
        # Always keep seated riding legs when mounted — NEVER fall back to standing legs!
        if state == "death":
            body_pose = "death"
        elif state in ("attack", "telegraph", "buff", "stagger"):
            body_pose = "mounted_" + state
        elif horse_state in ("gallop", "charge", "roar", "kick"):
            body_pose = "mounted_" + horse_state
        else:
            body_pose = "mounted_idle"
    else:
        body_pose = state
    body = nolan_body_surf(body_pose, phase, enraged, facing_right, anim_q)
    if flash:
        body = body.copy()
        body.fill((235, 220, 200, 0), special_flags=pygame.BLEND_RGB_ADD)
    total_rot = flip_angle + (tilt if facing_right else -tilt)
    if abs(total_rot) > 0.5:
        body = pygame.transform.rotate(body, total_rot if facing_right else -total_rot)
    if scale != 1.0:
        body = pygame.transform.scale(body, (max(8, int(body.get_width() * scale)),
                                             max(8, int(body.get_height() * scale))))
    if death_frac > 0.0:
        body = body.copy()
        body.set_alpha(max(0, int(255 * (1.0 - death_frac))))

    if abs(flip_angle) > 1.0:
        target.blit(body, (ix + rider_ox - body.get_width() // 2, int(iy - z_height + rider_oy - 52 * scale) - body.get_height() // 2))
    else:
        by_draw = int(iy - z_height + rider_oy - body.get_height() + 12 * scale)
        target.blit(body, (ix + rider_ox - body.get_width() // 2, by_draw))

    # Nolan's chipped iron greatsword
    if death_frac < 0.85:
        ang_deg = math.degrees(weapon_angle) + (flip_angle if facing_right else -flip_angle)
        ang_q = int(round(ang_deg / 5.0) * 5) % 360
        sword = nolan_greatsword_surf(phase, enraged, ang_q)
        if flash:
            sword = sword.copy()
            sword.fill((235, 220, 200, 0), special_flags=pygame.BLEND_RGB_ADD)
        if death_frac > 0.0:
            sword = sword.copy()
            sword.set_alpha(max(0, int(255 * (1.0 - death_frac))))
        sx = ix + rider_ox + (int(12 * scale) if facing_right else int(-12 * scale))
        sy = int(iy - z_height + rider_oy - (48 if mounted else 52) * scale)
        target.blit(sword, (sx - sword.get_width() // 2, sy - sword.get_height() // 2))
