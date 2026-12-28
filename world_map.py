"""Memorias - handcrafted procedural world: tiles, zones, props, colliders, A*, baked chunks."""
import heapq
import math
import random
import time
from collections import deque
from operator import attrgetter

_PROP_SORT_KEY = attrgetter("sort_y", "x")

import pygame

from sprites import (
    SCREEN_W, SCREEN_H, TILE, MAP_W, MAP_H, CHUNK_TILES, CHUNK_PX,
    DIR_DOWN, DIR_LEFT, DIR_RIGHT, DIR_UP,
    T_DEEP, T_WATER, T_SHALLOW, T_GRASS, T_GRASS_D, T_FOREST, T_DIRT, T_ROAD, T_STONE,
    T_STONE_MOSS, T_STONE_CRACK, T_WOOD, T_SAND, T_CAVE, T_CRYSTAL, T_VOID,
    WATER_TILES, PATH_TILES, STONE_TILES, PAL,
    tile_surface, edge_overlay, decal_surface, prop_surface, PROP_FRAMES,
    prop_canopy_offsets, CANOPY_KINDS,
)

# ----------------------------------------------------------------------------- zones / constants
(Z_VILLAGE, Z_FOREST, Z_RIVER, Z_COURTYARD, Z_CLOISTER, Z_LIBRARY,
 Z_CAVERN, Z_SECRET, Z_SANCTUARY, Z_WILDS, Z_DEEPWOOD, Z_EAST_TOWN) = range(12)
ZONE_NAMES = {
    Z_VILLAGE: "Village Square", Z_FOREST: "Whispering Forest", Z_RIVER: "Silverrun River",
    Z_COURTYARD: "Sunken Courtyard", Z_CLOISTER: "Ruined Cloister", Z_LIBRARY: "Library of Thorns",
    Z_CAVERN: "Echo Caverns", Z_SECRET: "Hidden Grotto", Z_SANCTUARY: "Grand Sanctuary",
    Z_WILDS: "The Wilds", Z_DEEPWOOD: "Mossdeep Sepulcher", Z_EAST_TOWN: "Alderbrook",
}
ZONE_DARK = (Z_CAVERN, Z_SECRET, Z_SANCTUARY)
BLOCK_TILES = frozenset({T_DEEP, T_WATER, T_VOID})
BLOCKED_UNSET = None

# Map 1 (Citadel / WorldMap) expansion: +52 tiles North, +52 tiles East (120x118 -> 172x170)
CITADEL_MAP_W = 172
CITADEL_MAP_H = 170
CITADEL_OFFSET_X = 0
CITADEL_OFFSET_Y = 52
CITADEL_MAP_V = 2


def _shift(tx, ty):
    """Shift a Citadel (Map 1) tile coordinate by the expansion offset."""
    return (tx + CITADEL_OFFSET_X, ty + CITADEL_OFFSET_Y)

MINI_RGB = {
    T_DEEP: (14, 36, 56), T_WATER: (24, 66, 88), T_SHALLOW: (52, 116, 136),
    T_GRASS: (68, 116, 70), T_GRASS_D: (50, 94, 60), T_FOREST: (36, 68, 52),
    T_DIRT: (104, 84, 60), T_ROAD: (132, 120, 104), T_STONE: (122, 126, 134),
    T_STONE_MOSS: (92, 114, 98), T_STONE_CRACK: (98, 100, 110), T_WOOD: (126, 88, 58),
    T_SAND: (172, 152, 114), T_CAVE: (68, 62, 92), T_CRYSTAL: (124, 104, 206),
    T_VOID: (16, 17, 28),
}
MINI_WALL = (152, 156, 168)
MINI_GATE = (232, 120, 84)
MINI_POI = (250, 220, 130)


def _h(*key):
    v = 2166136261
    for ch in repr(key):
        v = ((v ^ ord(ch)) * 16777619) & 0xFFFFFFFF
    return v


def _rng(*key):
    return random.Random(_h(*key))


# ----------------------------------------------------------------------------- data holders
class Prop:
    __slots__ = ("kind", "variant", "x", "y", "sort_y", "foot_x", "foot_y", "frames", "fps", "light",
                 "rect", "solid", "canopy", "fade", "fade_target", "scatter", "removed")

    def __init__(self, kind, variant, x, y, frames, fps, light, rect, solid, canopy=(), scatter=False):
        self.kind = kind
        self.variant = variant
        self.x = x
        self.y = y
        self.foot_x = float(x)
        self.foot_y = float(y)
        self.sort_y = float(y)
        self.frames = frames
        self.fps = fps
        self.light = light
        self.rect = rect
        self.solid = solid
        self.canopy = tuple(canopy)
        self.fade = 0.0
        self.fade_target = 0.0
        self.scatter = bool(scatter)
        self.removed = False


class POI:
    __slots__ = ("id", "name", "kind", "x", "y", "zone")

    def __init__(self, id, name, kind, x, y, zone):
        self.id = id
        self.name = name
        self.kind = kind
        self.x = x
        self.y = y
        self.zone = zone


# ----------------------------------------------------------------------------- solid collider table (dx, dy, w, h from anchor)
_SOLID = {
    "tree_oak": ((-15, -14, 30, 13),),
    "tree_willow": ((-15, -13, 30, 11),),
    "tree_pine": ((-12, -12, 24, 11),),
    "tree_dead": ((-11, -11, 22, 11),),
    "giant_oak": ((-22, -18, 44, 16),),
    "giant_willow": ((-21, -17, 42, 15),),
    "giant_dead": ((-18, -16, 36, 15),),
    "rock": ((-14, -12, 28, 12),),
    "pillar": ((-13, -12, 26, 12),),
    "pillar_intact": ((-13, -12, 26, 12),),
    "arch": ((-38, -12, 20, 12), (18, -12, 20, 12)),
    "statue": ((-14, -12, 28, 12),),
    "fountain_broken": ((-40, -26, 80, 24),),
    "ruin_wall": ((-16, -32, 32, 32),),
    "shop_stall": ((-52, -20, 104, 18),),
    "forge": ((-46, -20, 92, 18),),
    "well": ((-18, -14, 36, 12),),
    "lantern_post": ((-5, -7, 10, 7),),
    "brazier": ((-11, -8, 22, 8),),
    "bridge_rail": ((-15, -9, 30, 7),),
    "obelisk": ((-13, -11, 26, 11),),
    "bookshelf": ((-34, -12, 68, 11),),
    "lectern": ((-11, -8, 22, 8),),
    "log": ((-23, -10, 46, 10),),
    "mushroom_giant": ((-7, -7, 14, 7),),
    "stalagmite": ((-11, -9, 22, 9),),
    "crystal_big": ((-18, -12, 36, 11),),
    "crystal_cluster": ((-16, -10, 32, 10),),
    # Abandoned 2D procedural architecture (compact ground footprints only)
    "ruined_tower": ((-26, -18, 52, 18),),
    "broken_wall_corner": ((-26, -14, 52, 14),),
    "collapsed_arch": ((-32, -12, 16, 12), (16, -12, 16, 12)),
    "broken_colonnade": ((-38, -12, 76, 12),),
    "abandoned_hut": ((-28, -18, 56, 18),),
    "crypt_ruin": ((-24, -16, 48, 16),),
    "rusty_gate": ((-30, -10, 60, 10),),
    "fallen_statue": ((-26, -10, 52, 10),),
    "dry_well": ((-18, -12, 36, 12),),
    "mossy_fountain": ((-28, -14, 56, 14),),
}
_HOUSE_HALF = {"house_a": 64, "house_b": 62, "house_c": 56, "house_d": 72, "house_e": 66}
_INTER_SOLID = {
    "waystone": (-12, -10, 24, 11), "campfire": (-14, -9, 28, 11), "shrine": (-20, -11, 40, 12),
    "chest": (-15, -9, 30, 11), "relic_pedestal": (-13, -8, 26, 10), "obelisk": (-13, -11, 26, 11),
}

LIGHT_FIRE = (150, (255, 178, 96))
LIGHT_FIRE_BIG = (210, (255, 160, 80))
LIGHT_LANTERN = (135, (255, 196, 120))
LIGHT_CYAN = (120, (120, 200, 240))
LIGHT_MOSS_LANTERN = (155, (118, 232, 188))
LIGHT_CRYSTAL = (120, (150, 130, 255))
LIGHT_CRYSTAL_CYAN = (110, (110, 210, 250))
LIGHT_PORTAL = (170, (255, 110, 90))


# ----------------------------------------------------------------------------- WorldMap
def world_map_size(world):
    """Return (map_w, map_h) for a world instance, falling back to shared MAP_W/MAP_H."""
    if world is None:
        return MAP_W, MAP_H
    return (
        int(getattr(world, "map_w", MAP_W)),
        int(getattr(world, "map_h", MAP_H)),
    )


class WorldMap:
    def __init__(self, map_w=None, map_h=None, defer_bake=False):
        is_citadel = (type(self) is WorldMap)
        self._defer_bake = bool(defer_bake)
        self._pending_prop_sizes = []
        self._bake_queue = []
        self._bake_total = 0
        self.map_w = MAP_W if map_w is None else int(map_w)
        self.map_h = MAP_H if map_h is None else int(map_h)
        self.offset_x = 0
        self.offset_y = 0
        self.map_v = 1
        self.grid = [[T_VOID] * self.map_w for _ in range(self.map_h)]
        self.zone_grid = [[Z_WILDS] * self.map_w for _ in range(self.map_h)]
        self.props = []
        self.chunks = {}
        self.colliders = []
        self.wall_colliders = []
        self.walkable_floors = set()
        self.collider_cells = {}
        self.prop_cells = {}
        self.blocked = [bytearray(self.map_w) for _ in range(self.map_h)]
        self.mini_colors = [[(16, 17, 28)] * self.map_w for _ in range(self.map_h)]
        self._reserved = set()
        self._solid_placed = []
        self._wall_cells = set()
        self._mini_over = {}
        self._collider_src = []
        self._inter_specs = []
        self.exclusion = {"roads": set(), "bridges": set(), "doors": set()}
        self.reachability = {"ok": True, "pois": {}, "removed": 0}
        self.lore_steles = []
        self.player_start = (20.5 * TILE, 21.6 * TILE)
        self._design()
        self._build_data()
        self._structures()
        self._scatter()
        if hasattr(self, "_add_highland_entrance_props"):
            self._add_highland_entrance_props()
        if is_citadel and map_w is None and map_h is None:
            self._shift_world_to_expanded(CITADEL_MAP_W, CITADEL_MAP_H, CITADEL_OFFSET_X, CITADEL_OFFSET_Y)
            self._build_citadel_expansion()
            self._rebuild_colliders()
        self._finish_grid()
        self._validate_reachability()
        self.canopy_props = [p for p in self.props if p.canopy and not p.removed]
        if self._defer_bake:
            self.prepare_bake_queue()
        else:
            self._bake_chunks()

    def _add_highland_entrance_props(self):
        if type(self) is not WorldMap:
            return
        from sprites import PROP_FRAMES, prop_surface
        for (kind, tx, ty, light) in (
            ("lantern_post", 18.2, 10.2, LIGHT_LANTERN),
            ("lantern_post", 22.8, 10.2, LIGHT_LANTERN),
            ("lantern_post", 18.2, 6.2, LIGHT_LANTERN),
            ("lantern_post", 22.8, 6.2, LIGHT_LANTERN),
            ("signpost", 22.6, 11.4, None),
        ):
            frames, fps = PROP_FRAMES.get(kind, (1, 1))
            if getattr(self, "_defer_bake", False):
                w, h = TILE, TILE
            else:
                img = prop_surface(kind, 0, 0)
                w, h = img.get_size()
            x, y = tx * TILE, ty * TILE
            r = pygame.Rect(int(x - w // 2), int(y - h), w, h)
            sr = pygame.Rect(int(x - 10), int(y - 10), 20, 10)
            p = Prop(kind, 0, x, y, frames, fps, light, r, sr)
            if getattr(self, "_defer_bake", False):
                self._pending_prop_sizes.append((p, kind, 0))
            self.props.append(p)
            self.colliders.append(sr)


    def _shift_world_to_expanded(self, new_w, new_h, ox, oy):
        """Expand Map 1 (Citadel) and shift all tiles, props, colliders, and spawns by (ox, oy)."""
        T = TILE
        old_w, old_h = self.map_w, self.map_h
        new_grid = [[T_VOID] * new_w for _ in range(new_h)]
        for ty in range(old_h):
            src_row = self.grid[ty]
            dst_row = new_grid[ty + oy]
            dst_row[ox:ox + old_w] = src_row
        self.grid = new_grid
        self.zone_grid = [[Z_WILDS] * new_w for _ in range(new_h)]
        self.blocked = [bytearray(new_w) for _ in range(new_h)]
        self.mini_colors = [[(16, 17, 28)] * new_w for _ in range(new_h)]

        self._reserved = {(tx + ox, ty + oy) for (tx, ty) in self._reserved}
        self._wall_cells = {(tx + ox, ty + oy) for (tx, ty) in self._wall_cells}
        self._mini_over = {(tx + ox, ty + oy): v for (tx, ty), v in self._mini_over.items()}

        dx_px, dy_px = ox * T, oy * T
        new_prop_cells = {}
        for idx, p in enumerate(self.props):
            p.x += dx_px
            p.y += dy_px
            p.foot_x += dx_px
            p.foot_y += dy_px
            p.sort_y += dy_px
            p.rect = p.rect.move(dx_px, dy_px)
            if p.canopy:
                p.canopy = tuple(cr.move(dx_px, dy_px) for cr in p.canopy)
            new_prop_cells.setdefault((int(p.x // T), int((p.y - 1) // T)), []).append(idx)
        self.prop_cells = new_prop_cells

        self._inter_specs = [(kind, *_shift(tx, ty)) for (kind, tx, ty) in self._inter_specs]

        psx, psy = _shift(self.player_start[0] / T, self.player_start[1] / T)
        self.player_start = (psx * T, psy * T)

        for lst in (
            self.npc_spawns,
            self.enemy_spawns,
            self.waystones,
            self.campfires,
            self.shrines,
            self.chests,
            self.lore_steles,
        ):
            for sp in lst:
                sp["tx"], sp["ty"] = _shift(sp["tx"], sp["ty"])

        for sp in self.boss_spawns.values():
            sp["tx"], sp["ty"] = _shift(sp["tx"], sp["ty"])

        for sp in self.relics.values():
            sp["tx"], sp["ty"] = _shift(sp["tx"], sp["ty"])

        for g in self.gates:
            gx, gy = _shift(g["x"] / T, g["y"] / T)
            g["x"] = gx * T
            g["y"] = gy * T
            g["rect"] = g["rect"].move(dx_px, dy_px)

        for p in self.pois:
            px_, py_ = _shift(p.x / T, p.y / T)
            p.x = px_ * T
            p.y = py_ * T

        self.map_w = new_w
        self.map_h = new_h
        self.offset_x = ox
        self.offset_y = oy
        self.map_v = CITADEL_MAP_V
        self._rebuild_colliders()


    def _build_citadel_expansion(self):
        """Build the 4 expanded Map 1 regions directly in shifted 172x170 coordinates."""
        if type(self) is not WorldMap or self.map_v < CITADEL_MAP_V:
            return
        T = TILE
        g = self.grid
        add = self._add_prop

        def set_wall(tx, ty):
            if 0 <= tx < self.map_w and 0 <= ty < self.map_h:
                if (tx, ty) not in self._wall_cells:
                    add("ruin_wall", tx + 0.5, ty + 1.0)
                    self._wall_cells.add((tx, ty))
                self._reserved.add((tx, ty))

        def clear_tile(tx, ty, kind=T_STONE):
            if 0 <= tx < self.map_w and 0 <= ty < self.map_h:
                g[ty][tx] = kind
                self._reserved.add((tx, ty))

        def safe_prop(kind, fx, fy, variant=None, light=None, min_d=1.25):
            tx, ty = int(fx), int(fy)
            if not (0 <= tx < self.map_w and 0 <= ty < self.map_h):
                return None
            if g[ty][tx] in BLOCK_TILES:
                return None
            if kind in _SOLID:
                for p in self.props:
                    if p.removed or not p.solid:
                        continue
                    if (p.x / T - fx) ** 2 + (p.y / T - fy) ** 2 < min_d * min_d:
                        return None
            return add(kind, fx, fy, variant=variant, light=light)

        # Keep existing critical locations untouched (bosses, relics, gates)
        # ------------------------------------------------------------------
        # REGION 1 (Vùng đỏ nhỏ): Upper River Shrine & Waystone Plaza
        # x = 24..46, y = 26..52 (left of upper Silverrun River)
        # ------------------------------------------------------------------
        self._fill(22, 26, 46, 52, T_GRASS_D)
        # Glowing crystal shallow moat surrounding the Shrine Plaza
        self._fill(25, 29, 44, 48, T_SHALLOW)
        for ty in range(29, 49):
            for tx in (25, 44):
                if _h("shrine-crys", tx, ty) % 3 == 0:
                    g[ty][tx] = T_CRYSTAL
        for tx in range(25, 45):
            for ty in (29, 48):
                if _h("shrine-crys2", tx, ty) % 3 == 0:
                    g[ty][tx] = T_CRYSTAL
        # Inner mossy-stone Waystone Plaza island (x=28..41, y=32..45)
        for ty in range(32, 46):
            for tx in range(28, 42):
                edge = tx in (28, 41) or ty in (32, 45)
                if edge:
                    g[ty][tx] = T_STONE_MOSS
                elif abs(tx - 34.5) <= 2.5 and abs(ty - 38.5) <= 2.5:
                    g[ty][tx] = T_STONE
                else:
                    g[ty][tx] = T_STONE_CRACK if _h("sp-in", tx, ty) % 5 == 0 else T_STONE
        self._reserve(27, 31, 42, 46)

        # 4 wide stone bridges (5 tiles wide) surrounding the Shrine Plaza
        # SW bridge connecting old Highland trail (x=19..22, y=55..63) -> plaza
        for ty in range(49, 57):
            for tx in range(19, 24):
                g[ty][tx] = T_STONE_MOSS if _h("sw-tr", tx, ty) % 4 == 0 else T_STONE
        self._stroke([(21.0, 52.0), (26.5, 50.0), (33.0, 49.5)], 2.2, T_STONE)
        self._reserve_poly([(21.0, 55.0), (21.0, 50.5), (27.0, 50.0), (33.0, 49.5)], 2.4)
        for ty in range(45, 51):
            for tx in range(31, 36):
                g[ty][tx] = T_STONE
        # North bridge -> Vùng xanh lá nhỏ (5 tiles wide: x=31..35, y=24..33)
        for ty in range(24, 33):
            for tx in range(31, 36):
                g[ty][tx] = T_STONE
        # East bridge across upper Silverrun River -> Vùng đỏ lớn (5 tiles wide: x=41..55, y=37..41)
        for ty in range(37, 42):
            for tx in range(41, 56):
                g[ty][tx] = T_STONE if tx % 2 == 0 else T_STONE_CRACK
        # West scenic terrace bridge (5 tiles wide: x=23..29, y=37..41)
        for ty in range(37, 42):
            for tx in range(23, 29):
                g[ty][tx] = T_STONE_MOSS if tx in (23, 24) else T_STONE
        self._reserve(22, 36, 56, 42)
        self._reserve(30, 24, 36, 51)

        # Outer cliff/wall edging on far west & north-west of Region 1
        for ty in range(26, 49):
            set_wall(21, ty)
        for tx in range(22, 31):
            set_wall(tx, 26)
        for tx in range(36, 45):
            set_wall(tx, 26)

        # Region 1 upper river continuation (separates Region 1 from Region 3)
        for ty in range(27, 54):
            for tx in range(46, 52):
                if 37 <= ty <= 41:
                    continue  # East stone bridge stays solid walkable stone!
                if tx in (46, 51):
                    g[ty][tx] = T_SHALLOW
                elif tx in (47, 50):
                    g[ty][tx] = T_WATER
                else:
                    g[ty][tx] = T_DEEP
            if not (37 <= ty <= 41):
                g[ty][45] = T_SAND
                g[ty][52] = T_SAND
                if ty % 2 == 0:
                    add("river_current", 48.5, ty + 0.5, variant=0)
                    add("river_current", 49.5, ty + 1.0, variant=0)
                if ty % 3 == 0:
                    add("river_current", 47.5, ty + 0.8, variant=1)
                    add("river_current", 50.5, ty + 0.4, variant=1)

        # Region 1 Shrine / Waystone / Campfire / Pillars / Warm & Cyan Lights
        self.waystones.append(dict(id="north_shrine", name="Silverrun Shrine Waystone", tx=34.5, ty=38.5, zone=Z_RIVER))
        self.shrines.append(dict(id="shrine_silverrun_upper", name="Shrine of Silverrun Falls", tx=31.5, ty=35.5, zone=Z_RIVER))
        self.campfires.append(dict(id="campfire_north_shrine", name="Shrine Bridge Hearth", tx=37.5, ty=35.5, zone=Z_RIVER))
        for kind, tx, ty in (
            ("waystone", 34.5, 38.5), ("shrine", 31.5, 35.5), ("campfire", 37.5, 35.5),
        ):
            self._add_inter_collider(kind, tx, ty)

        for fx, fy in ((29.5, 33.5), (39.5, 33.5), (29.5, 43.5), (39.5, 43.5)):
            safe_prop("pillar_intact", fx, fy)
        for fx, fy in ((30.5, 29.0), (36.5, 29.0), (30.5, 48.0), (36.5, 48.0), (43.5, 36.8), (43.5, 42.2), (51.5, 36.8), (51.5, 42.2)):
            safe_prop("lantern_post", fx, fy, light=LIGHT_LANTERN)
        for fx, fy in ((26.5, 36.5), (26.5, 42.5)):
            safe_prop("brazier", fx, fy, light=LIGHT_FIRE)
        for fx, fy in ((25.5, 31.5), (43.5, 31.5), (25.5, 46.5), (43.5, 46.5)):
            safe_prop("crystal_cluster", fx, fy, light=LIGHT_CYAN)
        safe_prop("obelisk", 24.5, 39.5)
        safe_prop("mossy_fountain", 34.5, 43.5)

        # Region 1 light guards (Map 1 enemies)
        self.enemy_spawns.extend([
            dict(id="r1_slime_1", kind="slime", tx=29.0, ty=39.5, zone=Z_RIVER, leash=180.0),
            dict(id="r1_slime_2", kind="slime", tx=40.0, ty=39.5, zone=Z_RIVER, leash=180.0),
            dict(id="r1_skel_1", kind="skeleton", tx=33.5, ty=47.0, zone=Z_RIVER, leash=180.0),
            dict(id="r1_skel_2", kind="skeleton", tx=47.5, ty=39.5, zone=Z_RIVER, leash=180.0),
            dict(id="r1_arch_1", kind="archer", tx=34.5, ty=30.0, zone=Z_RIVER, leash=190.0),
        ])
        self.pois.append(POI("north_shrine_plaza", "Silverrun Waystone Plaza", "ruin", 34.5 * T, 38.5 * T, Z_RIVER))

        # ------------------------------------------------------------------
        # REGION 2 (Vùng xanh lá nhỏ): Highland River Gorge & Ruined Outpost
        # x = 22..48, y = 2..26 (connects north from Region 1 to Highland border)
        # ------------------------------------------------------------------
        self._fill(22, 2, 48, 26, T_GRASS_D)
        for ty in range(3, 26, 2):
            for tx in range(23, 40, 2):
                if _h("hg-mix", tx, ty) % 100 < 35:
                    g[ty][tx] = T_GRASS
        # Northern continuation of Silverrun River aligned 1:1 with Highland (tx 42..47, ty 0..23)
        for ty in range(0, 24):
            for tx in range(42, 48):
                if 15 <= ty <= 19:
                    continue  # 5-tile stone bridge into Region 3
                if tx in (42, 47):
                    g[ty][tx] = T_SHALLOW
                elif tx in (43, 46):
                    g[ty][tx] = T_WATER
                else:
                    g[ty][tx] = T_DEEP
            if not (15 <= ty <= 19):
                g[ty][41] = T_SAND if (ty + 1) % 4 != 0 else T_DIRT
                g[ty][48] = T_SAND if ty % 4 != 0 else T_DIRT
                if ty % 2 == 0:
                    add("river_current", 44.5, ty + 0.5, variant=0)
                    add("river_current", 45.5, ty + 1.0, variant=0)
                if ty % 3 == 0:
                    add("river_current", 43.5, ty + 0.8, variant=1)
                    add("river_current", 46.5, ty + 0.4, variant=1)
        # Smooth 3-row diagonal bend (y=24..26): shifts +1 tile East per row from tx 42..47 -> 46..51
        for ty in range(24, 27):
            rx = 42 + (ty - 23)
            for tx in range(rx, rx + 6):
                if tx in (rx, rx + 5):
                    g[ty][tx] = T_SHALLOW
                elif tx in (rx + 1, rx + 4):
                    g[ty][tx] = T_WATER
                else:
                    g[ty][tx] = T_DEEP
            g[ty][rx - 1] = T_SAND if (ty + 1) % 4 != 0 else T_DIRT
            g[ty][rx + 6] = T_SAND if ty % 4 != 0 else T_DIRT
            if ty % 2 == 0:
                add("river_current", rx + 2.5, ty + 0.5, variant=0)
                add("river_current", rx + 3.5, ty + 1.0, variant=0)
            if ty % 3 == 0:
                add("river_current", rx + 1.5, ty + 0.8, variant=1)
                add("river_current", rx + 4.5, ty + 0.4, variant=1)
        # Q17: Light shoreline dressing (reeds, small rocks, bushes) along realigned Silverrun sand banks (y=20..35)
        for kind, fx, fy, var in (
            ("reeds", 41.4, 21.3, 0), ("rock", 48.6, 21.7, 1), ("bush", 41.2, 23.2, 0),
            ("reeds", 48.7, 23.6, 1), ("reeds", 42.3, 24.7, 2), ("bush", 49.6, 25.1, 1),
            ("rock", 43.3, 25.8, 0), ("reeds", 50.6, 26.4, 0),
            ("reeds", 45.3, 28.4, 1), ("rock", 52.6, 29.2, 2), ("bush", 45.2, 30.8, 0),
            ("reeds", 52.5, 31.6, 2), ("reeds", 45.4, 33.2, 0), ("rock", 52.7, 34.4, 1),
            ("bush", 45.3, 35.1, 1),
        ):
            tx_i, ty_i = int(fx), int(fy)
            if 0 <= ty_i < self.map_h and 0 <= tx_i < self.map_w and g[ty_i][tx_i] not in (T_DEEP, T_WATER, T_VOID):
                safe_prop(kind, fx, fy, variant=var)
        # Winding riverbank road with stone staircases climbing toward Highland border
        for ty in range(4, 27):
            for tx in range(31, 36):
                if ty in (6, 7, 11, 12, 17, 18, 22, 23):
                    g[ty][tx] = T_STONE
                else:
                    g[ty][tx] = T_STONE_CRACK if _h("hg-st", tx, ty) % 3 == 0 else T_ROAD
        # Highland South Boundary Gate Terrace (y=4..8, x=28..38)
        self._fill(28, 4, 38, 8, T_STONE_MOSS)
        self._fill(30, 5, 36, 7, T_STONE)
        # Ruined Guard Outpost clearing (x=25..39, y=10..19)
        self._fill(25, 10, 39, 19, T_DIRT)
        self._fill(27, 11, 36, 17, T_STONE_CRACK)
        # 5-tile stone bridge East -> Region 3 (x=36..54, y=15..19)
        for ty in range(15, 20):
            for tx in range(36, 55):
                g[ty][tx] = T_STONE if tx % 2 == 0 else T_STONE_MOSS
        self._reserve(30, 4, 36, 27)
        self._reserve(36, 14, 55, 20)

        # Seal outer walls of Region 2 (keep river tx 42..47 and north gate tx 31..35 open to Highland)
        for tx in range(21, 50):
            if 42 <= tx <= 47:
                continue  # River flows seamlessly north into Highland
            g[0][tx] = T_VOID
            g[1][tx] = T_VOID
            if not (31 <= tx <= 35):
                set_wall(tx, 2)
        for ty in range(2, 27):
            g[ty][20] = T_VOID
            set_wall(21, ty)
        for ty in range(2, 25):
            if not (15 <= ty <= 19):
                set_wall(49, ty)

        # Region 2 Outpost architecture & props
        safe_prop("ruined_tower", 26.5, 14.5)
        safe_prop("broken_wall_corner", 29.0, 10.5)
        safe_prop("collapsed_arch", 33.5, 10.0)
        safe_prop("abandoned_hut", 27.5, 19.0)
        safe_prop("rusty_gate", 33.5, 4.5)
        safe_prop("signpost", 36.2, 7.2)
        for fx, fy in ((30.5, 6.2), (36.5, 6.2), (30.5, 4.8), (36.5, 4.8), (30.5, 19.5), (36.5, 19.5), (41.0, 14.5), (48.0, 14.5)):
            safe_prop("lantern_post", fx, fy, light=LIGHT_LANTERN)
        for fx, fy in ((31.2, 13.5), (35.8, 13.5)):
            safe_prop("brazier", fx, fy, light=LIGHT_FIRE)
        for fx, fy in ((24.0, 21.5), (25.5, 8.0), (38.5, 9.0), (39.5, 23.0)):
            safe_prop("tree_pine", fx, fy)
        for fx, fy in ((28.5, 16.0), (38.2, 12.2)):
            safe_prop("bone_pile", fx, fy)
        safe_prop("rubble", 25.8, 17.2)

        self.chests.append(dict(id="chest_highland_outpost", tx=26.5, ty=11.5, zone=Z_WILDS,
                                loot=[("potion_hp", 2), ("iron", 2), ("ember", 1)]))
        self._add_inter_collider("chest", 26.5, 11.5)
        self.lore_steles.append(dict(
            id="stele_highland_pass",
            name="Highland Border Marker",
            tx=37.5, ty=7.2, zone=Z_WILDS,
            lines=[
                "Northern march of Silverrun: beyond these ruins lies the road to the Highland Keep.",
                "East over the stone bridge stands the Shattered Bastion and the Ashgrave Ramparts.",
            ],
        ))
        self._add_inter_collider("obelisk", 37.5, 7.2)
        self.enemy_spawns.extend([
            dict(id="r2_skel_1", kind="skeleton", tx=31.0, ty=14.5, zone=Z_WILDS, leash=200.0),
            dict(id="r2_skel_2", kind="skeleton", tx=36.0, ty=12.5, zone=Z_WILDS, leash=200.0),
            dict(id="r2_arch_1", kind="archer", tx=29.5, ty=17.0, zone=Z_WILDS, leash=200.0),
            dict(id="r2_arch_2", kind="archer", tx=37.5, ty=21.5, zone=Z_WILDS, leash=200.0),
            dict(id="r2_caster_1", kind="caster", tx=33.5, ty=7.5, zone=Z_WILDS, leash=190.0),
        ])
        self.pois.append(POI("highland_outpost", "Highland River Outpost", "ruin", 33.5 * T, 14.5 * T, Z_WILDS))

        # ------------------------------------------------------------------
        # REGION 3 (Vùng đỏ lớn): Shattered Citadel Bastion (3-tier fortress)
        # x = 52..116, y = 12..51 (1.5-2x+ larger than old square arena, non-square!)
        # ------------------------------------------------------------------
        # Tier 1: Lower Outer Ward (x=52..86, y=32..50)
        for ty in range(32, 51):
            for tx in range(52, 87):
                edge = tx in (52, 86) or ty in (32, 50)
                if edge:
                    g[ty][tx] = T_STONE_MOSS
                else:
                    g[ty][tx] = T_STONE_CRACK if _h("b1", tx, ty) % 5 == 0 else T_STONE
        # Irregular western/southern bastion apron
        self._ellipse(62.0, 40.0, 9.0, 7.5, T_STONE_CRACK, 52, 32, 74, 50)
        self._ellipse(62.0, 40.0, 6.2, 5.2, T_STONE, 54, 34, 71, 47)

        # Tier 2: Middle Cloister Terrace (x=60..104, y=20..35)
        for ty in range(20, 36):
            for tx in range(60, 105):
                edge = tx in (60, 104) or ty in (20, 35)
                if edge:
                    g[ty][tx] = T_STONE_MOSS
                elif (tx + ty) % 7 == 0:
                    g[ty][tx] = T_STONE_CRACK
                else:
                    g[ty][tx] = T_STONE
        # Wide 6-tile central staircase between Tier 1 & Tier 2 (x=72..77, y=30..36)
        self._fill(72, 30, 77, 36, T_STONE)

        # Tier 3: Upper Temple Nave (x=78..116, y=12..28)
        for ty in range(12, 29):
            for tx in range(78, 117):
                edge = tx in (78, 116) or ty in (12, 28)
                if edge:
                    g[ty][tx] = T_STONE_MOSS
                elif ty in (19, 20, 21) and 82 <= tx <= 112:
                    g[ty][tx] = T_STONE
                else:
                    g[ty][tx] = T_STONE_CRACK if _h("b3", tx, ty) % 6 == 0 else T_STONE
        # Grand east archway bridge -> Vùng xanh lá lớn (5 tiles wide: x=115..123, y=22..26)
        self._fill(115, 22, 124, 26, T_STONE)
        # Wide 5-tile stone bridge from Region 2 Outpost (x=52..62, y=15..19) into Tier 2
        self._fill(52, 15, 62, 20, T_STONE_MOSS)
        self._fill(52, 16, 62, 19, T_STONE)
        self._fill(60, 18, 65, 22, T_STONE)

        # CRITICAL RELIC PASSAGE: wide 5-tile south corridor down to Library of Thorns / relic_thorn (114.5, 56.5)
        # Connects Tier 2/3 (x=96..101, y=34..56) cleanly to Northern Thorn Sanctum
        for ty in range(34, 57):
            for tx in range(96, 102):
                g[ty][tx] = T_STONE if ty % 2 == 0 else T_STONE_MOSS
        self._fill(101, 54, 116, 58, T_STONE)  # Clear apron straight to relic_thorn (114.5, 56.5)
        self._reserve(95, 34, 117, 58)
        self._reserve(114, 21, 125, 27)
        self._reserve(51, 36, 58, 42)
        self._reserve(51, 14, 65, 22)

        # Multi-tier outer walls (seal south wall tx=52..86 including 72..77 so player cannot hit T_VOID)
        for tx in range(52, 87):
            set_wall(tx, 50)
        for tx in range(78, 117):
            set_wall(tx, 12)
        for ty in range(32, 51):
            if not (37 <= ty <= 41):
                set_wall(52, ty)
        for ty in range(20, 35):
            if not (15 <= ty <= 22):
                set_wall(60, ty)
        for ty in range(12, 29):
            if not (22 <= ty <= 26):
                set_wall(116, ty)
        # Partial internal ruined fortress parapets (non-square, wide flanking gaps >= 5 tiles)
        for tx in range(61, 70):
            set_wall(tx, 33)
        for tx in range(80, 90):
            set_wall(tx, 33)
        for tx in range(80, 92):
            set_wall(tx, 27)

        # Region 3 Fortress / Temple props, columns & warm guiding torches
        for fx, fy in ((66.0, 41.0), (66.0, 45.0), (80.0, 41.0), (80.0, 45.0),
                       (68.0, 24.0), (68.0, 28.0), (88.0, 16.0), (96.0, 16.0), (104.0, 16.0),
                       (88.0, 24.0), (96.0, 24.0), (104.0, 24.0)):
            safe_prop("pillar_intact", fx, fy)
        for fx, fy in ((56.0, 36.5), (56.0, 42.0), (71.5, 31.5), (78.5, 31.5),
                       (86.0, 20.5), (112.0, 21.5), (112.0, 27.0), (95.5, 42.0), (102.5, 42.0)):
            safe_prop("brazier", fx, fy, light=LIGHT_FIRE_BIG)
        for fx, fy in ((62.5, 35.5), (90.5, 14.5), (108.5, 14.5), (98.5, 49.5)):
            safe_prop("lantern_post", fx, fy, light=LIGHT_LANTERN)
        safe_prop("ruined_tower", 55.5, 33.5)
        safe_prop("ruined_tower", 82.5, 14.5)
        safe_prop("fallen_statue", 74.5, 42.5)
        safe_prop("statue", 92.5, 22.5)
        safe_prop("broken_colonnade", 64.5, 22.0)
        safe_prop("collapsed_arch", 110.5, 22.0)
        safe_prop("rubble", 58.5, 46.5)
        safe_prop("rubble", 82.0, 30.0)
        safe_prop("bone_pile", 101.0, 15.5)

        self.chests.append(dict(id="chest_bastion_nave", tx=94.5, ty=15.0, zone=Z_CLOISTER,
                                loot=[("elixir", 1), ("crystal", 2), ("iron", 2)]))
        self._add_inter_collider("chest", 94.5, 15.0)
        self.lore_steles.append(dict(
            id="stele_shattered_bastion",
            name="Bastion Inscription",
            tx=75.0, ty=26.5, zone=Z_CLOISTER,
            lines=[
                "Three tiers of the Shattered Bastion once guarded the road to the Ashgrave Ramparts.",
                "Follow the southern cloister road straight down to reclaim the Thornheart Relic.",
            ],
        ))
        self._add_inter_collider("obelisk", 75.0, 26.5)
        self.enemy_spawns.extend([
            dict(id="r3_slime_1", kind="slime", tx=59.5, ty=44.5, zone=Z_CLOISTER, leash=220.0),
            dict(id="r3_slime_2", kind="slime", tx=78.5, ty=46.0, zone=Z_CLOISTER, leash=220.0),
            dict(id="r3_skel_1", kind="skeleton", tx=63.5, ty=38.5, zone=Z_CLOISTER, leash=220.0),
            dict(id="r3_skel_2", kind="skeleton", tx=75.0, ty=37.0, zone=Z_CLOISTER, leash=220.0),
            dict(id="r3_skel_3", kind="skeleton", tx=91.5, ty=20.0, zone=Z_CLOISTER, leash=220.0),
            dict(id="r3_arch_1", kind="archer", tx=68.5, ty=26.0, zone=Z_CLOISTER, leash=220.0),
            dict(id="r3_arch_2", kind="archer", tx=102.0, ty=22.0, zone=Z_CLOISTER, leash=220.0),
            dict(id="r3_caster_1", kind="caster", tx=85.0, ty=23.5, zone=Z_CLOISTER, leash=220.0),
            dict(id="r3_caster_2", kind="caster", tx=108.0, ty=18.5, zone=Z_CLOISTER, leash=220.0),
            dict(id="r3_brute_1", kind="brute", tx=74.5, ty=22.5, zone=Z_CLOISTER, leash=210.0),
            dict(id="r3_brute_2", kind="brute", tx=99.0, ty=39.5, zone=Z_CLOISTER, leash=210.0),
        ])
        self.pois.append(POI("shattered_bastion", "Shattered Citadel Bastion", "ruin", 75.0 * T, 25.0 * T, Z_CLOISTER))

        # ------------------------------------------------------------------
        # REGION 4 (Vùng xanh lá lớn): Ashgrave Ramparts & Mossy Ruinwood
        # x = 120..168, y = 6..158 (optional DS1/DS3 graveyard + mossy shortcut forest + Mini-Boss)
        # ------------------------------------------------------------------
        # Base overgrown forest & mossy ground across East/NE wing
        self._fill(120, 6, 167, 157, T_GRASS_D)
        for ty in range(8, 156, 2):
            for tx in range(121, 166, 2):
                hv = _h("r4-mix", tx, ty) % 100
                if hv < 38:
                    g[ty][tx] = T_FOREST
                elif hv < 55:
                    g[ty][tx] = T_GRASS

        # 4a) North-East Ashgrave Cemetery & Fallen Ramparts (x=120..166, y=8..43)
        self._ellipse(144.0, 25.0, 21.0, 14.5, T_STONE_MOSS, 121, 8, 166, 42)
        self._ellipse(144.0, 25.0, 15.0, 9.5, T_STONE_CRACK, 125, 13, 162, 37)
        # Entry road from Region 3 East Archway (x=116..145, y=22..26)
        self._fill(116, 22, 145, 26, T_STONE)
        # Central cemetery avenue leading South directly into Mini-Boss Arena (x=141..147, y=25..50)
        self._fill(141, 25, 147, 50, T_STONE_CRACK)
        self._fill(142, 25, 146, 50, T_STONE)

        # 4b) Central Mini-Boss Arena — Abyssal Courtyard (centered at 144.0, 58.0; HUGE & CLEAN!)
        self._ellipse(144.0, 58.0, 14.5, 12.0, T_STONE_MOSS, 127, 44, 161, 72)
        self._ellipse(144.0, 58.0, 12.0, 10.0, T_STONE_CRACK, 129, 46, 159, 70)
        self._ellipse(144.0, 58.0, 9.5, 7.8, T_STONE, 132, 48, 156, 68)
        # Northern high-loot alcove right behind the Mini-Boss arena (tx=144, ty=44.5)
        self._ellipse(144.0, 44.5, 4.2, 3.2, T_STONE, 139, 41, 149, 49)
        self._reserve(130, 45, 158, 71)  # Zero scatter blockers inside the Mini-Boss arena!

        # 4c) Mid-West Shortcut (5 tiles wide: x=116..132, y=55..59) -> Library East Archive / relic_thorn
        self._fill(115, 55, 134, 60, T_STONE)
        self._reserve(114, 54, 135, 61)

        # 4d) South-East Mossy Stone Forest & Looping Shortcut Ring (x=120..166, y=71..155)
        # West forest trail going south from Arena -> East Forest/Alderbrook connector
        forest_main = [(144.0, 69.0), (144.0, 82.0), (138.0, 96.0), (136.0, 114.0), (134.0, 134.0), (126.0, 150.0), (112.0, 153.5)]
        self._stroke(forest_main, 2.4, T_STONE_MOSS)
        self._stroke(forest_main, 1.7, T_DIRT)
        self._reserve_poly(forest_main, 2.8)
        # East looping DS1/DS3 shortcut wrapping from south forest back up to the Cemetery!
        east_loop = [(138.0, 112.0), (152.0, 112.0), (159.0, 98.0), (160.0, 74.0), (159.0, 48.0), (157.0, 26.0)]
        self._stroke(east_loop, 2.2, T_STONE_MOSS)
        self._stroke(east_loop, 1.5, T_STONE_CRACK)
        self._reserve_poly(east_loop, 2.5)
        # Shallow mossy woodland pond (scenic, away from main paths & arena)
        self._ellipse(129.0, 92.0, 4.0, 3.2, T_SHALLOW)
        self._ellipse(129.0, 92.0, 2.0, 1.6, T_WATER)
        # South-west link apron into East Forest clearing near chest_east_forest (110.2, 153.5)
        self._fill(109, 151, 127, 156, T_DIRT)
        self._reserve(108, 150, 128, 157)

        # SE Highland Shortcut trail (5 tiles wide: tx 154..158, ty 6..25) connecting Region 4 to SE Highland
        for ty in range(6, 26):
            for tx in range(154, 159):
                g[ty][tx] = T_STONE if (ty % 2 == 0 or tx in (155, 156, 157)) else T_STONE_MOSS
        self._fill(153, 6, 159, 9, T_STONE)
        self._reserve(153, 6, 159, 26)
        safe_prop("rusty_gate", 156.5, 6.2)
        safe_prop("lantern_post", 153.5, 7.2, light=LIGHT_LANTERN)
        safe_prop("lantern_post", 159.5, 7.2, light=LIGHT_LANTERN)
        safe_prop("signpost", 159.2, 9.2)

        # Seal ENTIRE outer perimeter of Region 4 with natural cliffs (T_VOID) + stone rampart walls
        for tx in range(119, 170):
            g[4][tx] = T_VOID
            g[5][tx] = T_VOID
            if not (154 <= tx <= 158):
                set_wall(tx, 6)
            g[159][tx] = T_VOID
            g[158][tx] = T_VOID
            set_wall(tx, 157)
        for ty in range(6, 158):
            g[ty][169] = T_VOID
            g[ty][168] = T_VOID
            set_wall(167, ty)
        # Seal western boundary of Region 4 where it doesn't connect to existing/new areas
        for ty in range(6, 158):
            if 22 <= ty <= 26 or 55 <= ty <= 59 or 151 <= ty <= 155:
                continue  # Wide 5-tile connectors stay OPEN!
            if 60 <= ty <= 148:
                set_wall(119, ty)

        # Region 4 Props: Cemetery gravestones/obelisks/crypts, warm bonfires, cyan moss lanterns
        self.campfires.append(dict(id="campfire_ashgrave", name="Ashgrave Gate Campfire", tx=126.5, ty=25.5, zone=Z_DEEPWOOD))
        self.waystones.append(dict(id="ashgrave_arena", name="Abyssal Courtyard Waystone", tx=126.0, ty=58.0, zone=Z_COURTYARD))
        self.shrines.append(dict(id="shrine_ashgrave", name="Shrine of the Fallen Oath", tx=126.0, ty=61.5, zone=Z_COURTYARD))
        for kind, tx, ty in (
            ("campfire", 126.5, 25.5), ("waystone", 126.0, 58.0), ("shrine", 126.0, 61.5),
        ):
            self._add_inter_collider(kind, tx, ty)

        # Cemetery crypts, ruined towers, obelisk grave rows
        for fx, fy in ((133.0, 14.0), (155.0, 14.0), (160.0, 34.0)):
            safe_prop("crypt_ruin", fx, fy)
        for fx, fy in ((124.0, 11.0), (163.0, 11.0), (163.0, 68.0), (124.0, 74.0)):
            safe_prop("ruined_tower", fx, fy)
        for fx, fy in ((131.0, 19.0), (135.0, 19.0), (151.0, 19.0), (155.0, 19.0),
                       (131.0, 32.0), (136.0, 32.0), (151.0, 32.0), (156.0, 32.0)):
            safe_prop("obelisk", fx, fy)
        for fx, fy in ((138.0, 29.0), (149.0, 29.0), (133.5, 24.5), (153.5, 24.5),
                       (132.5, 50.0), (155.5, 50.0), (132.5, 66.0), (155.5, 66.0)):
            safe_prop("brazier", fx, fy, light=LIGHT_FIRE_BIG)
        for fx, fy in ((122.0, 21.5), (122.0, 27.0), (122.0, 54.5), (122.0, 60.0),
                       (158.0, 96.0), (136.0, 114.0), (126.0, 149.0), (144.0, 76.0)):
            safe_prop("lantern_post", fx, fy, light=LIGHT_MOSS_LANTERN if fy > 72 else LIGHT_LANTERN)
        for fx, fy in ((138.5, 44.5), (149.5, 44.5), (140.5, 36.0), (147.5, 36.0)):
            safe_prop("pillar_intact", fx, fy)
        safe_prop("fallen_statue", 136.5, 27.5)
        safe_prop("dry_well", 149.5, 23.0)
        safe_prop("mossy_fountain", 142.0, 88.0)
        for fx, fy in ((128.0, 20.0), (158.0, 22.0), (129.0, 36.0), (157.0, 38.0), (147.0, 102.0), (153.0, 126.0)):
            safe_prop("bone_pile", fx, fy)
        for fx, fy in ((134.0, 17.5), (152.0, 17.5), (130.5, 28.5), (155.5, 28.5)):
            safe_prop("tree_dead_ash", fx, fy)
        for fx, fy in ((125.0, 84.0), (133.0, 106.0), (148.0, 124.0), (155.0, 82.0), (162.0, 118.0)):
            safe_prop("giant_oak", fx, fy)
        for fx, fy in ((124.0, 128.0), (141.0, 138.0), (154.0, 144.0), (162.0, 136.0)):
            safe_prop("tree_willow", fx, fy)
        for fx, fy in ((139.0, 16.0), (149.0, 16.0), (133.0, 101.0), (149.0, 92.0)):
            safe_prop("rubble", fx, fy)
        for fx, fy in ((128.0, 96.0), (132.0, 90.0)):
            safe_prop("reeds", fx, fy)

        # Region 4 High-value Chests
        self.chests.append(dict(
            id="chest_east_cemetery_boss", tx=144.0, ty=44.5, zone=Z_COURTYARD,
            loot=[("elixir", 3), ("crystal", 3), ("ember", 3), ("iron", 4)],
        ))
        self.chests.append(dict(
            id="chest_mossy_forest_secret", tx=158.5, ty=96.5, zone=Z_FOREST,
            loot=[("elixir", 2), ("crystal", 2), ("ember", 2)],
        ))
        self.chests.append(dict(
            id="chest_ashgrave_crypt", tx=161.0, ty=16.0, zone=Z_DEEPWOOD,
            loot=[("potion_hp", 3), ("potion_mp", 2), ("crystal", 2), ("iron", 3)],
        ))
        for cid, cx, cy in (
            ("chest_east_cemetery_boss", 144.0, 44.5),
            ("chest_mossy_forest_secret", 158.5, 96.5),
            ("chest_ashgrave_crypt", 161.0, 16.0),
        ):
            self._add_inter_collider("chest", cx, cy)

        # Region 4 Mini-Boss + Enemies (reusing Map 1 enemy classes + Artorias mini-boss!)
        self.enemy_spawns.extend([
            # Mini-Boss centered in the wide circular Abyssal Courtyard!
            dict(
                id="citadel_east_miniboss",
                name="Artorias, Abyssal Sentinel",
                kind="artorias",
                tx=144.0, ty=58.0,
                zone=Z_COURTYARD,
                mini_boss=True,
                miniboss=True,
                elite=True,
                leash=380.0,
            ),
            # Cemetery patrol
            dict(id="r4_skel_1", kind="bog_skeleton", tx=136.0, ty=23.5, zone=Z_DEEPWOOD, leash=220.0),
            dict(id="r4_skel_2", kind="skeleton", tx=151.0, ty=25.5, zone=Z_DEEPWOOD, leash=220.0),
            dict(id="r4_arch_1", kind="archer", tx=144.0, ty=17.0, zone=Z_DEEPWOOD, leash=220.0),
            dict(id="r4_caster_1", kind="caster", tx=157.0, ty=20.0, zone=Z_DEEPWOOD, leash=220.0),
            dict(id="r4_brute_1", kind="brute", tx=144.0, ty=34.0, zone=Z_DEEPWOOD, leash=220.0),
            # Mossy forest & shortcut patrol
            dict(id="r4_fslime_1", kind="forest_slime", tx=144.0, ty=80.0, zone=Z_FOREST, leash=220.0),
            dict(id="r4_farch_1", kind="forest_archer", tx=138.0, ty=99.0, zone=Z_FOREST, leash=220.0),
            dict(id="r4_farch_2", kind="forest_archer", tx=158.0, ty=88.0, zone=Z_FOREST, leash=220.0),
            dict(id="r4_guard_1", kind="moss_guardian", tx=136.0, ty=120.0, zone=Z_FOREST, leash=220.0),
            dict(id="r4_mbrute_1", kind="mire_brute", tx=152.0, ty=112.0, zone=Z_FOREST, leash=220.0),
            dict(id="r4_elite_1", kind="east_elite", tx=131.0, ty=142.0, zone=Z_FOREST, elite=True, leash=210.0),
        ])
        self.lore_steles.append(dict(
            id="stele_ashgrave",
            name="Ashgrave Epitaph",
            tx=138.5, ty=23.0, zone=Z_DEEPWOOD,
            lines=[
                "Here sleep the rampart knights who held the eastern walls until the First Flame faded.",
                "South lies the Abyssal Courtyard and its sentinel; beyond it, mossy trails loop back to Alderbrook.",
            ],
        ))
        self._add_inter_collider("obelisk", 138.5, 23.0)
        self.pois.append(POI("ashgrave_ramparts", "Ashgrave Ramparts", "deepwood", 144.0 * T, 25.0 * T, Z_DEEPWOOD))
        self.pois.append(POI("abyssal_courtyard", "Abyssal Courtyard (Mini-Boss)", "ruin", 144.0 * T, 58.0 * T, Z_COURTYARD))
        self.pois.append(POI("mossy_ruinwood", "Mossy Ruinwood", "forest", 144.0 * T, 102.0 * T, Z_FOREST))

        # Keep new spawns/POIs reserved so nothing blocks them
        for sp in self.enemy_spawns:
            if sp["id"].startswith(("r1_", "r2_", "r3_", "r4_", "citadel_east_")):
                self._reserve(sp["tx"] - 1.0, sp["ty"] - 1.0, sp["tx"] + 1.0, sp["ty"] + 1.0)
        for poi in self.pois:
            if poi.id in ("north_shrine_plaza", "highland_outpost", "shattered_bastion",
                          "ashgrave_ramparts", "abyssal_courtyard", "mossy_ruinwood"):
                self._reserve(poi.x / T - 1.2, poi.y / T - 1.2, poi.x / T + 1.2, poi.y / T + 1.2)

    # ------------------------------------------------------------------ paint helpers
    def _fill(self, tx0, ty0, tx1, ty1, kind):
        for ty in range(max(0, ty0), min(self.map_h - 1, ty1) + 1):
            row = self.grid[ty]
            for tx in range(max(0, tx0), min(self.map_w - 1, tx1) + 1):
                row[tx] = kind

    def _ellipse(self, cx, cy, rx, ry, kind, x0=0, y0=0, x1=None, y1=None, only=None, only_zone=None):
        if x1 is None:
            x1 = self.map_w - 1
        if y1 is None:
            y1 = self.map_h - 1
        for ty in range(max(0, y0), min(self.map_h - 1, y1) + 1):
            for tx in range(max(0, x0), min(self.map_w - 1, x1) + 1):
                if ((tx + 0.5 - cx) / rx) ** 2 + ((ty + 0.5 - cy) / ry) ** 2 <= 1.0:
                    if only is not None and self.grid[ty][tx] not in only:
                        continue
                    self.grid[ty][tx] = kind

    def _stroke(self, points, radius, kind, only=None, tx0=0, ty0=0, tx1=None, ty1=None):
        if tx1 is None:
            tx1 = self.map_w - 1
        if ty1 is None:
            ty1 = self.map_h - 1
        rad = int(math.ceil(radius + 1.0))
        for i in range(len(points) - 1):
            ax, ay = points[i]
            bx, by = points[i + 1]
            seg = max(1, int(math.hypot(bx - ax, by - ay) / 0.2))
            for st in range(seg + 1):
                fx = ax + (bx - ax) * st / seg
                fy = ay + (by - ay) * st / seg
                cx, cy = int(math.floor(fx)), int(math.floor(fy))
                for ty in range(max(0, ty0, cy - rad), min(self.map_h - 1, ty1, cy + rad) + 1):
                    for tx in range(max(0, tx0, cx - rad), min(self.map_w - 1, tx1, cx + rad) + 1):
                        if math.hypot(tx + 0.5 - fx, ty + 0.5 - fy) <= radius:
                            if only is not None and self.grid[ty][tx] not in only:
                                continue
                            self.grid[ty][tx] = kind

    def _reserve(self, tx0, ty0, tx1, ty1):
        for ty in range(int(math.floor(ty0)), int(math.floor(ty1)) + 1):
            for tx in range(int(math.floor(tx0)), int(math.floor(tx1)) + 1):
                self._reserved.add((tx, ty))

    def _reserve_poly(self, points, radius=1.2):
        for i in range(len(points) - 1):
            ax, ay = points[i]
            bx, by = points[i + 1]
            seg = max(1, int(math.hypot(bx - ax, by - ay) / 0.4))
            for st in range(seg + 1):
                fx = ax + (bx - ax) * st / seg
                fy = ay + (by - ay) * st / seg
                self._reserve(fx - radius, fy - radius, fx + radius, fy + radius)

    def _stamp(self, tx, ty, kind, only=None):
        if 0 <= tx < self.map_w and 0 <= ty < self.map_h:
            if only is None or self.grid[ty][tx] in only:
                self.grid[ty][tx] = kind

    # ------------------------------------------------------------------ layout: ground
    def _design(self):
        g = self.grid
        # 1) base meadow across the playable interior; border ring stays T_VOID
        for ty in range(2, 88):
            for tx in range(2, 118):
                g[ty][tx] = T_GRASS
        # darker meadow drifts (deterministic)
        for ty in range(4, 86, 2):
            for tx in range(4, 116, 2):
                hv = _h("drift", tx // 2, ty // 2) % 100
                if hv < 9:
                    for oy in (0, 1):
                        for ox in (0, 1):
                            if g[ty + oy][tx + ox] == T_GRASS:
                                g[ty + oy][tx + ox] = T_GRASS_D

        # 2) river: 6 tiles wide (shallow edges), cliff above the falls (rows < 10)
        for ty in range(2, 88):
            for tx in range(46, 52):
                if ty < 10:
                    g[ty][tx] = T_VOID
                elif tx == 46 or tx == 51:
                    g[ty][tx] = T_SHALLOW
                elif tx == 47 or tx == 50:
                    g[ty][tx] = T_WATER
                else:
                    g[ty][tx] = T_DEEP
            if ty >= 10:
                g[ty][45] = T_SAND
                g[ty][52] = T_SAND

        # 3) village (8..34, 8..28)
        self._fill(8, 8, 34, 28, T_GRASS)
        for ty in range(9, 28, 2):
            for tx in range(9, 34, 2):
                if _h("vil-g", tx, ty) % 100 < 26:
                    g[ty][tx] = T_GRASS_D
                    if tx + 1 < 35 and _h("vil-g2", tx, ty) % 2:
                        g[ty][tx + 1] = T_GRASS_D
        # plaza
        for ty in range(15, 24):
            for tx in range(12, 31):
                border = tx in (12, 30) or ty in (15, 23)
                if border and _h("plaza-edge", tx, ty) % 100 < 58:
                    k = T_STONE_MOSS
                elif max(abs(tx - 20), abs(ty - 19)) == 3 and _h("plaza-ring", tx, ty) % 100 < 82:
                    k = T_STONE_CRACK
                elif max(abs(tx - 20), abs(ty - 19)) <= 1:
                    k = T_STONE
                else:
                    k = T_STONE_CRACK if _h("plaza-in", tx, ty) % 100 < 14 else T_STONE
                g[ty][tx] = k
        # roads (3-4 wide)
        for ty in range(8, 15):
            for tx in range(19, 22):
                g[ty][tx] = T_ROAD
        # Natural stone trail north from tile (20, 10) leading to Highland Crossing & Keep (Heroic or lower)
        for ty in range(3, 12):
            for tx in range(19, 23):
                hv = _h("hl-trail", tx, ty) % 100
                if tx == 22 and hv < 55:
                    continue
                if hv < 28:
                    g[ty][tx] = T_STONE_MOSS
                elif hv < 50:
                    g[ty][tx] = T_STONE_CRACK
                else:
                    g[ty][tx] = T_STONE
            if 4 <= ty <= 10:
                if _h("hl-edge-l", ty) % 3 == 0:
                    g[ty][18] = T_DIRT
                if _h("hl-edge-r", ty) % 3 == 0:
                    g[ty][22] = T_GRASS_D
        self._reserve(18, 2, 23, 12)
        for ty in range(24, 29):
            for tx in range(19, 22):
                g[ty][tx] = T_ROAD
        for ty in range(17, 20):
            for tx in range(8, 13):
                g[ty][tx] = T_ROAD
        for ty in range(21, 25):
            for tx in range(30, 46):
                g[ty][tx] = T_ROAD
        # courtyard/grove edge bunting: dirt shoulder around east road
        for ty in (20, 25):
            for tx in range(31, 44):
                if _h("road-e", tx, ty) % 100 < 55:
                    g[ty][tx] = T_DIRT

        # 4) bridge (wood) and west-bank landing
        for ty in range(21, 25):
            for tx in range(44, 54):
                g[ty][tx] = T_WOOD
        for ty in range(21, 25):
            for tx in range(54, 58):
                g[ty][tx] = T_DIRT
        g[21][58] = g[22][58] = g[23][58] = g[24][58] = T_STONE
        # landing apron for the secret connector (wild grass stays walkable)

        # 5) forest (5..44, 29..86) + winding path
        self._fill(5, 29, 44, 86, T_FOREST)
        for ty in range(29, 87, 2):
            for tx in range(5, 45, 2):
                hv = _h("forest-mix", tx, ty) % 100
                if hv < 21:
                    for oy in (0, 1):
                        for ox in (0, 1):
                            if 5 <= tx + ox <= 44 and 29 <= ty + oy <= 86:
                                g[ty + oy][tx + ox] = T_GRASS_D
        path_pts = [(20.0, 28.5), (20.0, 33.0), (16.0, 36.0), (13.0, 42.0), (15.0, 48.0), (21.0, 52.0),
                    (28.0, 55.0), (34.0, 58.0), (38.0, 63.0), (40.0, 69.0), (36.0, 74.0), (33.5, 78.4)]
        self._stroke(path_pts, 1.28, T_DIRT)
        self._reserve_poly(path_pts, 1.8)
        # grove waystone clearing & glade
        self._ellipse(29.6, 54.1, 2.7, 2.2, T_GRASS_D, 26, 51, 33, 57, only=(T_FOREST, T_GRASS_D, T_DIRT))
        self._ellipse(33.5, 79.3, 5.4, 4.0, T_GRASS_D, 27, 74, 40, 84, only=(T_FOREST, T_GRASS_D, T_DIRT))
        self._fill(32, 78, 35, 81, T_GRASS)  # soft grass bed for the shrine
        self._ellipse(33.5, 79.3, 4.6, 3.3, T_GRASS, 28, 75, 39, 83, only=(T_GRASS_D,))
        # Southern Training Camp (connected from Village south road at tx=20..27, ty=29..34)
        self._fill(20, 29, 27, 34, T_DIRT)
        self._fill(20, 34, 33, 46, T_SAND)
        self._fill(21, 35, 32, 45, T_DIRT)
        self._ellipse(26.5, 40.0, 4.5, 3.8, T_SAND, 21, 35, 32, 45)
        self._reserve(19, 29, 34, 47)
        self._reserve(28, 75, 40, 84)
        self._reserve(27, 52, 32, 56)
        # forest fringe at top of forest / south border
        for tx in range(5, 45):
            if g[29][tx] == T_FOREST and _h("fr-top", tx) % 3 == 0:
                g[29][tx] = T_GRASS_D
        for tx in range(5, 45):
            if _h("fr-bot", tx) % 2 == 0:
                g[86][tx] = T_GRASS_D

        # 6) EXPANDED secret cave (3-tier Hidden Grotto leading north toward Highland Keep)
        self._fill(52, 1, 74, 12, T_VOID)
        self._fill(56, 10, 58, 14, T_VOID)
        # Tier 2: Mid crystal basin
        self._ellipse(60.2, 7.5, 5.6, 4.1, T_CAVE, 53, 2, 67, 12)
        self._ellipse(60.2, 7.5, 2.8, 1.8, T_SHALLOW, 55, 4, 65, 11, only=(T_CAVE,))
        # Tier 2 -> Tier 3 vaulted stone bridge / passage
        self._fill(63, 4, 68, 7, T_CAVE)
        # Tier 3: Deep Inner Vault (northern alcove toward Highland Keep)
        self._ellipse(68.5, 4.8, 4.6, 3.6, T_CAVE, 63, 1, 73, 9)
        self._ellipse(68.5, 4.5, 2.4, 1.8, T_CRYSTAL, 65, 2, 72, 8, only=(T_CAVE,))
        # Underground entrance corridor (x56..57 y10..14)
        for ty in range(10, 15):
            for tx in (56, 57):
                g[ty][tx] = T_CAVE
        # Keep a walkable dry ledge around mid basin pool so A* flows effortlessly
        for ty in range(5, 10):
            for tx in (58, 59, 62, 63):
                if g[ty][tx] == T_SHALLOW:
                    g[ty][tx] = T_CAVE
        for (tx, ty) in ((56, 14), (57, 14)):
            if _h("cav-mouth", tx) % 2 == 0:
                g[ty][tx] = T_DIRT
        self._reserve(55, 13, 58, 15)
        self._reserve_poly([(56.5, 14.0), (56.8, 10.5), (59.5, 7.5), (64.5, 5.8), (68.5, 4.5)], 1.4)

        # 7) courtyard floor (59..83, 13..39) with central dais
        for ty in range(13, 40):
            for tx in range(59, 84):
                edge = tx in (59, 83) or ty in (13, 39)
                dx, dy = tx + 0.5 - 71.5, ty + 0.5 - 26.5
                rr = math.hypot(dx, dy)
                if rr <= 3.25:
                    k = T_STONE
                elif rr <= 4.35:
                    k = T_STONE_CRACK
                elif edge and _h("cy-edge", tx, ty) % 100 < 62:
                    k = T_STONE_MOSS
                else:
                    k = T_STONE
                g[ty][tx] = k
        for ty in range(21, 25):
            g[ty][58] = T_STONE
        for ty in range(22, 26):
            g[ty][84] = T_STONE
        for tx in range(68, 72):
            g[40][tx] = T_STONE
        self._reserve(59, 13, 83, 39)
        # courtyard interior reserved ring for structures stays free
        # 8) corridor A (85..92 x 22..25) and library (93..111 x 7..27)
        self._fill(85, 22, 92, 25, T_STONE)
        for ty in range(22, 26):
            if _h("corrA", ty) % 100 < 36:
                g[ty][85] = T_STONE_MOSS
        self._reserve(85, 22, 92, 25)
        # Main West Reading Hall (93..111, 7..27)
        for ty in range(7, 28):
            for tx in range(93, 112):
                edge = tx in (93, 111) or ty in (7, 27)
                if tx in (101, 102) or ty in (11, 12, 22, 23):
                    k = T_WOOD if tx in (101, 102) and 8 <= ty <= 26 else T_STONE
                elif edge and _h("lib-edge", tx, ty) % 100 < 44:
                    k = T_STONE_MOSS
                elif _h("lib-in", tx, ty) % 100 < 12:
                    k = T_STONE_CRACK
                else:
                    k = T_STONE
                g[ty][tx] = k
        # Collapsed Eastern Corridor (111..114, 15..20)
        for ty in range(15, 21):
            for tx in range(111, 115):
                g[ty][tx] = T_STONE_CRACK if _h("lib-corr", tx, ty) % 3 == 0 else T_STONE
        # East Archive Wing (112..118, 2..26) & Northern Thorn Sanctum (96..118, 2..6)
        for ty in range(2, 27):
            for tx in range(112, 119):
                edge = tx in (112, 118) or ty in (2, 26)
                if ty in (14, 15) or (114 <= tx <= 116 and 3 <= ty <= 25):
                    k = T_STONE
                elif edge and _h("lib-e", tx, ty) % 100 < 52:
                    k = T_STONE_MOSS
                elif _h("lib-ec", tx, ty) % 100 < 18:
                    k = T_STONE_CRACK
                else:
                    k = T_STONE
                g[ty][tx] = k
        for ty in range(2, 7):
            for tx in range(96, 119):
                edge = ty in (2, 6) or tx == 96
                if tx >= 111 and 3 <= ty <= 5:
                    k = T_STONE
                elif edge and _h("lib-n", tx, ty) % 100 < 45:
                    k = T_STONE_MOSS
                else:
                    k = T_STONE
                g[ty][tx] = k
        # Grand north doorway connecting main reading hall (x101..103, y6..8)
        for ty in range(6, 9):
            for tx in (101, 102, 103):
                g[ty][tx] = T_WOOD
        self._reserve_poly([(102.0, 22.0), (102.0, 12.0), (112.0, 17.5), (114.5, 17.5), (114.5, 4.5)], 1.4)
        for ty in range(7, 11):
            for tx in range(101, 103):
                g[ty][tx] = T_WOOD
        self._reserve(93, 7, 111, 27)
        # 9) corridor B (68..71 x 41..47)
        for ty in range(41, 48):
            for tx in range(68, 72):
                g[ty][tx] = T_STONE_CRACK if _h("corrB", tx, ty) % 100 < 48 else T_STONE_MOSS
        self._reserve(68, 41, 71, 48)

        # 10) cavern: void bbox x56..92 y48..86, carved ellipses
        self._fill(56, 48, 92, 86, T_VOID)
        self._ellipse(69.0, 55.0, 11.0, 8.7, T_CAVE, 56, 48, 92, 86)   # entry hall
        self._ellipse(70.0, 62.6, 6.2, 5.2, T_CAVE, 56, 48, 92, 86)    # passage
        self._ellipse(72.0, 71.0, 14.0, 11.0, T_CAVE, 56, 48, 92, 86)   # great cavern
        self._ellipse(82.0, 77.0, 5.2, 3.7, T_CAVE, 56, 48, 92, 86)     # chest alcove
        self._ellipse(83.0, 62.0, 5.2, 4.6, T_CAVE, 56, 48, 92, 86)     # antechamber approach
        self._ellipse(63.0, 73.0, 2.9, 2.3, T_WATER, 56, 48, 92, 86)    # underground pool
        self._ellipse(63.0, 73.0, 3.5, 2.9, T_SHALLOW, 56, 48, 92, 86, only=(T_CAVE,))
        # stone dressing
        for (cx_, cy_, rx_, ry_) in ((72.0, 71.0, 5.2, 4.0), (69.0, 55.0, 3.2, 2.4)):
            for ty in range(int(cy_ - ry_) - 1, int(cy_ + ry_) + 2):
                for tx in range(int(cx_ - rx_) - 1, int(cx_ + rx_) + 2):
                    if 0 <= tx < self.map_w and 0 <= ty < self.map_h and g[ty][tx] == T_CAVE:
                        rr = ((tx + 0.5 - cx_) / rx_) ** 2 + ((ty + 0.5 - cy_) / ry_) ** 2
                        if rr <= 1.0 and _h("cav-stone", tx, ty) % 100 < 62:
                            g[ty][tx] = T_STONE_CRACK
        # crystal veins: ring segments around great cavern + patches
        for ty in range(60, 83):
            for tx in range(58, 87):
                if g[ty][tx] in (T_CAVE, T_STONE_CRACK):
                    r = math.hypot((tx + 0.5 - 72.0) / 14.0, (ty + 0.5 - 71.0) / 11.0)
                    if 0.80 <= r <= 0.87 and _h("cav-vein", tx, ty) % 100 < 52:
                        g[ty][tx] = T_CRYSTAL
        for (tx, ty) in ((78, 77), (79, 77), (80, 78), (77, 68), (66, 66), (84, 63)):
            if g[ty][tx] == T_CAVE:
                g[ty][tx] = T_CRYSTAL
        # waystone / pool / chest apron stays clear
        self._reserve(58, 49, 70, 58)
        self._reserve(58, 69, 68, 77)
        self._reserve(77, 74, 87, 80)
        self._reserve_poly([(69.5, 47.6), (69.5, 55.0), (70.0, 62.6), (72.0, 68.0), (76.0, 73.0), (81.5, 76.6)], 2.0)
        self._reserve_poly([(80.0, 64.0), (83.0, 62.0), (84.5, 59.0)], 1.6)

        # 11) antechamber x84..95 y57..60, gate column x=95, arena void x96..118 y44..74
        self._fill(84, 42, 118, 76, T_VOID)   # solid rock moat sealing arena + antechamber
        self._fill(84, 57, 95, 60, T_STONE)   # antechamber
        for ty in range(57, 61):
            for tx in range(84, 96):
                if tx in (84, 95) or ty in (57, 60):
                    if _h("ante", tx, ty) % 100 < 40:
                        g[ty][tx] = T_STONE_MOSS
        self._fill(96, 44, 118, 74, T_VOID)
        self._ellipse(106.5, 59.0, 10.5, 15.0, T_STONE, 96, 45, 117, 73)
        self._ellipse(106.8, 59.2, 7.6, 10.6, T_STONE_CRACK, 96, 44, 117, 74, only=(T_STONE,))
        for ty in range(44, 75):
            for tx in range(96, 118):
                if g[ty][tx] == T_STONE or g[ty][tx] == T_STONE_CRACK:
                    rr = math.hypot(tx + 0.5 - 107.5, ty + 0.5 - 58.5)
                    if rr <= 3.1:
                        g[ty][tx] = T_STONE
                    elif 4.3 <= rr <= 4.85 and _h("dais-ring", tx, ty) % 100 < 86:
                        g[ty][tx] = T_CRYSTAL
        self._reserve(84, 57, 95, 60)
        self._reserve(99, 50, 115, 67)

        # 12) Southern expansion: Mossdeep Sepulcher (tx=10..50, ty=85..115) directly below Glade Campfire
        for ty in range(86, self.map_h - 2):
            for tx in range(2, 118):
                if g[ty][tx] == T_VOID:
                    g[ty][tx] = T_GRASS_D
        # Extend river cleanly south
        for ty in range(86, self.map_h - 2):
            for tx in range(46, 52):
                if tx == 46 or tx == 51:
                    g[ty][tx] = T_SHALLOW
                elif tx == 47 or tx == 50:
                    g[ty][tx] = T_WATER
                else:
                    g[ty][tx] = T_DEEP
            g[ty][45] = T_SAND
            g[ty][52] = T_SAND
        # Deep damp forest bed
        self._fill(8, 86, 44, self.map_h - 3, T_FOREST)
        for ty in range(86, self.map_h - 3, 2):
            for tx in range(8, 44, 2):
                if _h("deep-mix", tx, ty) % 100 < 30:
                    g[ty][tx] = T_GRASS_D
                    if tx + 1 < 44:
                        g[ty][tx + 1] = T_GRASS_D
        # Wide dirt trail leading straight south from Glade Campfire (31, 81)
        deep_path = [(31.0, 81.5), (31.0, 87.0), (31.0, 93.0), (31.0, 100.0)]
        self._stroke(deep_path, 1.85, T_DIRT)
        self._reserve_poly(deep_path, 2.2)
        # Side trail to west murky pool & hidden east alcove
        self._stroke([(31.0, 100.0), (24.0, 102.0), (21.0, 104.0)], 1.4, T_DIRT)
        self._stroke([(31.0, 100.0), (38.0, 103.5), (43.5, 104.5)], 1.25, T_DIRT)
        self._reserve_poly([(31.0, 100.0), (24.0, 102.0), (21.0, 104.0)], 1.6)
        self._reserve_poly([(31.0, 100.0), (38.0, 103.5), (43.5, 104.5)], 1.5)
        # Murky shallow marsh pond on the west side
        self._ellipse(16.5, 99.5, 5.0, 3.8, T_SHALLOW)
        self._ellipse(16.5, 99.5, 2.8, 2.0, T_WATER)
        # Ancient mossy stone grave courtyard centered at (31, 102)
        self._ellipse(31.0, 102.5, 8.2, 6.2, T_STONE_MOSS)
        self._ellipse(31.0, 102.5, 5.4, 4.0, T_STONE_CRACK)
        self._ellipse(31.0, 102.5, 2.8, 2.2, T_STONE)
        # Hidden rare-chest alcove behind trees/rocks on the east
        self._ellipse(42.5, 104.5, 3.0, 2.8, T_STONE_MOSS)
        self._reserve(27, 89, 35, 94)    # Waystone clearing
        self._reserve(21, 99, 39, 107)   # Grave courtyard
        self._reserve(40, 102, 45, 107)  # Hidden chest alcove

        # 13) East Forest branch -> small wooden bridge -> Alderbrook Outpost Town (tx=54..114, ty=88..113)
        # Ensure clean meadow/forest ground across the south-east quadrant
        self._fill(53, 87, 116, self.map_h - 3, T_GRASS)
        for ty in range(88, self.map_h - 3, 2):
            for tx in range(54, 115, 2):
                if _h("eb-g", tx, ty) % 100 < 24:
                    g[ty][tx] = T_GRASS_D
                    if tx + 1 < 115:
                        g[ty][tx + 1] = T_GRASS_D
        # Dense east-forest floor east of Alderbrook (tx=88..115)
        self._fill(88, 88, 115, self.map_h - 3, T_FOREST)
        for ty in range(88, self.map_h - 3, 2):
            for tx in range(88, 115, 2):
                if _h("ef-mix", tx, ty) % 100 < 26:
                    g[ty][tx] = T_GRASS_D
                    if tx + 1 < 115:
                        g[ty][tx + 1] = T_GRASS_D
        # Winding dirt trail branching east from Whispering Forest path (36, 74) down to the small bridge
        east_branch = [(36.0, 74.0), (40.5, 80.5), (42.8, 86.5), (43.8, 91.5)]
        self._stroke(east_branch, 1.5, T_DIRT)
        self._reserve_poly(east_branch, 2.0)
        # Also connect gently from Glade Campfire east edge (34, 81) so either approach works
        glade_link = [(34.0, 81.5), (39.5, 82.0), (42.8, 86.5)]
        self._stroke(glade_link, 1.25, T_DIRT)
        self._reserve_poly(glade_link, 1.7)
        # Small wooden bridge (4 tiles wide, tx=44..53, ty=90..93) across Silverrun River
        for ty in range(90, 94):
            for tx in range(44, 54):
                g[ty][tx] = T_WOOD
            for tx in range(54, 57):
                g[ty][tx] = T_DIRT
            for tx in range(57, 63):
                g[ty][tx] = T_ROAD
        # Smooth stone & mossy plaza of Alderbrook (tx=62..80, ty=92..103)
        for ty in range(92, 105):
            for tx in range(61, 83):
                border = tx in (62, 80) or ty in (92, 103)
                if border and _h("ab-edge", tx, ty) % 100 < 56:
                    k = T_STONE_MOSS
                elif max(abs(tx - 71), abs(ty - 97)) == 3 and _h("ab-ring", tx, ty) % 100 < 68:
                    k = T_STONE_CRACK
                else:
                    k = T_STONE
                g[ty][tx] = k
        # Town perimeter trails: hidden riverbank trail south, and wilds trail east toward East Forest chest
        self._stroke([(57.0, 94.0), (55.5, 100.0), (55.5, 106.5)], 1.2, T_DIRT)
        self._stroke([(80.5, 97.5), (89.0, 97.5), (96.0, 99.0), (103.0, 101.0), (110.5, 101.5)], 1.35, T_DIRT)
        self._ellipse(109.5, 101.5, 3.2, 2.8, T_STONE_MOSS)
        self._reserve(43, 88, 86, 108)     # Bridge + Alderbrook safe town space
        self._reserve(53, 103, 59, 109)    # Hidden riverbank chest pocket
        self._reserve(88, 94, 113, 106)    # East forest combat trail & elite clearing

        # 14) Anti-skip barrier sealing the south-east quadrant north edge (ty=85..87, tx=52..116)
        # Prevents walking north from Alderbrook / small bridge to skip Boss 1 (The Oathbroken).
        self._fill(52, 85, 116, 87, T_VOID)
        self._fill(44, 84, 52, 88, T_WATER)  # tie cleanly into Silverrun River with zero diagonal leak

# ----------------------------------------------------------------------------- colliders & props
    def _add_collider(self, rect, src=None):
        r = pygame.Rect(int(rect.x), int(rect.y), int(rect.w), int(rect.h))
        if r.w <= 0 or r.h <= 0:
            return None
        self.colliders.append(r)
        self._collider_src.append(src)
        idx = len(self.colliders) - 1
        for ty in range(max(0, r.top // TILE), min(self.map_h - 1, (r.bottom - 1) // TILE) + 1):
            for tx in range(max(0, r.left // TILE), min(self.map_w - 1, (r.right - 1) // TILE) + 1):
                self.collider_cells.setdefault((tx, ty), []).append(idx)
                self._reserved.add((tx, ty))
        return r

    def _prop_solid_rects(self, kind, x, y):
        """Compact base/trunk footprint rects for a prop anchored at bottom-centre (x, y)."""
        if kind in _HOUSE_HALF:
            hh = _HOUSE_HALF[kind]
            return [pygame.Rect(int(x - hh), int(y - 18), 2 * hh, 16)]
        if kind in _SOLID:
            return [pygame.Rect(int(x + dx), int(y + dy), ww, hh) for dx, dy, ww, hh in _SOLID[kind]]
        return []

    def _add_prop(self, kind, tx, ty, variant=None, light=None, scatter=False):
        x = float(tx) * TILE
        y = float(ty) * TILE
        if variant is None:
            if kind in ("waystone", "chest", "relic_pedestal", "gate_sealed"):
                variant = 0
            else:
                variant = _h("pv", kind, round(tx * 4), round(ty * 4)) % 3
        else:
            variant = int(variant)
        frames, fps = PROP_FRAMES.get(kind, (1, 1))
        defer = getattr(self, "_defer_bake", False)
        if defer:
            w, h = TILE, TILE
        else:
            art = prop_surface(kind, variant, 0)
            w, h = art.get_size()
        rect = pygame.Rect(int(x - w // 2), int(y - h), w, h)
        canopy = []
        if kind in CANOPY_KINDS and not defer:
            top = int(y - h)
            left = int(x - w // 2)
            for ox, oy, cw, ch in prop_canopy_offsets(kind, w, h):
                canopy.append(pygame.Rect(left + ox, top + oy, cw, ch))
        rects = self._prop_solid_rects(kind, x, y)
        idx = len(self.props)
        p = Prop(kind, variant, x, y, frames, fps, light, rect, bool(rects), canopy=canopy, scatter=scatter)
        if defer:
            self._pending_prop_sizes.append((p, kind, variant))
        self.props.append(p)
        self.prop_cells.setdefault((int(x // TILE), int((y - 1) // TILE)), []).append(idx)
        for r in rects:
            self._add_collider(r, ("prop", idx))
        return p

    def _add_inter_collider(self, kind, tx, ty):
        x, y = float(tx) * TILE, float(ty) * TILE
        spec = _INTER_SOLID.get(kind)
        if spec:
            dx, dy, ww, hh = spec
            self._inter_specs.append((kind, tx, ty))
            self._add_collider(pygame.Rect(int(x + dx), int(y + dy), ww, hh), ("inter", kind, tx, ty))

    _WALL_PROP_KINDS = frozenset({
        "ruin_wall", "broken_wall_corner", "collapsed_arch", "ruined_tower",
        "crypt_ruin", "broken_colonnade", "rusty_gate",
    })

    def _rebuild_colliders(self):
        """Re-create the collider spatial hash from live props + interactables (after pruning)."""
        self.colliders = []
        self.wall_colliders = []
        self.collider_cells = {}
        self._collider_src = []
        ruin_rects = []
        for idx, p in enumerate(self.props):
            if p.removed:
                continue
            is_wall = p.kind in self._WALL_PROP_KINDS
            if p.kind == "ruin_wall":
                for r in self._prop_solid_rects(p.kind, p.x, p.y):
                    rr = pygame.Rect(int(r.x), int(r.y), int(r.w), int(r.h))
                    if rr.w > 0 and rr.h > 0:
                        ruin_rects.append(rr)
                continue
            for r in self._prop_solid_rects(p.kind, p.x, p.y):
                added = self._add_collider(r, ("prop", idx))
                if added is not None and is_wall:
                    self.wall_colliders.append(added)
        if ruin_rects:
            # 1) Merge contiguous ruin_wall rects horizontally (priority)
            by_row = {}
            for r in ruin_rects:
                by_row.setdefault((r.top, r.height), []).append(r)
            horiz_merged = []
            for key, rects in by_row.items():
                rects.sort(key=lambda a: a.left)
                cur = rects[0].copy()
                for nxt in rects[1:]:
                    if nxt.left <= cur.right:
                        if nxt.right > cur.right:
                            cur.width = nxt.right - cur.left
                    else:
                        horiz_merged.append(cur)
                        cur = nxt.copy()
                horiz_merged.append(cur)
            # 2) Merge contiguous strips vertically
            by_col = {}
            for r in horiz_merged:
                by_col.setdefault((r.left, r.width), []).append(r)
            final_ruin = []
            for key, rects in by_col.items():
                rects.sort(key=lambda a: a.top)
                cur = rects[0].copy()
                for nxt in rects[1:]:
                    if nxt.top <= cur.bottom:
                        if nxt.bottom > cur.bottom:
                            cur.height = nxt.bottom - cur.top
                    else:
                        final_ruin.append(cur)
                        cur = nxt.copy()
                final_ruin.append(cur)
            for r in final_ruin:
                added = self._add_collider(r, ("ruin_wall_merged",))
                if added is not None:
                    self.wall_colliders.append(added)
        for kind, tx, ty in self._inter_specs:
            spec = _INTER_SOLID.get(kind)
            if not spec:
                continue
            dx, dy, ww, hh = spec
            x, y = float(tx) * TILE, float(ty) * TILE
            self._add_collider(pygame.Rect(int(x + dx), int(y + dy), ww, hh), ("inter", kind, tx, ty))

    # ------------------------------------------------------------------ layout: built structures
    def _structures(self):
        add = self._add_prop
        # ---------------- walls: courtyard, corridor A, library, corridor B, antechamber
        walls = set()
        for ty in range(12, 41):
            if ty not in (21, 22, 23, 24):
                walls.add((58, ty))
            if ty not in (22, 23, 24, 25):
                walls.add((84, ty))
        for tx in range(58, 85):
            walls.add((tx, 12))
            if tx not in (68, 69, 70, 71):
                walls.add((tx, 40))
        for tx in range(85, 93):
            walls.add((tx, 21))
            walls.add((tx, 26))
        for tx in range(92, 113):
            walls.add((tx, 6))
            walls.add((tx, 28))
        for ty in range(6, 29):
            if ty not in (22, 23, 24, 25):
                walls.add((92, ty))
            walls.add((112, ty))
        for ty in range(41, 48):
            walls.add((67, ty))
            walls.add((72, ty))
        for tx in range(86, 96):
            walls.add((tx, 56))
            walls.add((tx, 61))
        for (tx, ty) in sorted(walls):
            self.grid[ty][tx] = T_VOID
            add("ruin_wall", tx + 0.5, ty + 1.0)
        self._wall_cells = walls
        # torches mounted on walls
        torches = [(62, 12), (66, 12), (74, 12), (78, 12), (82, 12), (62, 40), (65, 40), (74, 40), (78, 40), (82, 40),
                   (58, 15), (58, 18), (58, 27), (58, 31), (58, 35), (58, 39), (84, 15), (84, 19), (84, 28), (84, 31), (84, 35), (84, 38),
                   (94, 6), (98, 6), (106, 6), (110, 6), (94, 28), (100, 28), (108, 28),
                   (92, 9), (92, 13), (92, 17), (112, 9), (112, 13), (112, 17), (112, 23),
                   (86, 21), (90, 21), (86, 26), (90, 26), (67, 43), (67, 46), (72, 43), (72, 46),
                   (88, 56), (92, 56), (90, 61), (95, 61)]
        for (tx, ty) in torches:
            if (tx, ty) in walls:
                add("torch_wall", tx + 0.5, ty + 1.0, light=LIGHT_FIRE)

        # ---------------- village (upgraded 5-style houses + cozy ambient lantern glow)
        add("house_a", 14.2, 14.7, light=LIGHT_LANTERN)
        add("house_b", 25.4, 14.7, light=LIGHT_LANTERN)
        add("house_c", 10.9, 20.7)
        add("house_e", 31.6, 26.4, light=LIGHT_LANTERN)
        add("house_d", 31.6, 15.2, light=LIGHT_LANTERN)
        add("house_a", 10.6, 26.8, light=LIGHT_LANTERN)
        add("shop_stall", 25.0, 16.6)
        add("shop_stall", 15.4, 24.4)
        add("forge", 25.0, 26.5)
        add("well", 13.5, 16.3)
        add("fountain_broken", 16.8, 21.4)
        add("signpost", 22.2, 27.6)
        for (tx, ty) in ((14.8, 15.3), (27.2, 15.3), (14.8, 22.7), (27.2, 22.7),
                         (18.2, 25.3), (22.8, 25.3), (18.2, 14.7), (22.8, 14.7),
                         (55.2, 20.2), (55.2, 25.7)):
            add("lantern_post", tx, ty, light=LIGHT_LANTERN)

        # ---------------- southern Training Camp (solid perimeter walls, single north Fog Gate tx=24..27, ty=34)
        add("signpost", 23.0, 32.2)
        for tx_w in range(20, 34):
            if not (24 <= tx_w <= 27):
                self.grid[34][tx_w] = T_VOID
                add("ruin_wall", tx_w + 0.5, 35.0)
            self.grid[46][tx_w] = T_VOID
            add("ruin_wall", tx_w + 0.5, 47.0)
        for ty_w in range(35, 46):
            self.grid[ty_w][20] = T_VOID
            add("ruin_wall", 20.5, ty_w + 1.0)
            self.grid[ty_w][33] = T_VOID
            add("ruin_wall", 33.5, ty_w + 1.0)
        # Gate lanterns & arena props
        for (lx, ly) in ((23.5, 34.4), (28.5, 34.4), (22.0, 44.8), (31.0, 44.8)):
            add("lantern_post", lx, ly, light=LIGHT_LANTERN)
        add("brazier", 22.0, 36.2, light=LIGHT_FIRE)
        add("brazier", 31.0, 36.2, light=LIGHT_FIRE)

        # ---------------- bridge rails (top & bottom edges)
        for i in range(10):
            add("bridge_rail", 44.5 + i, 674.0 / TILE)
            add("bridge_rail", 44.5 + i, 809.0 / TILE)

        # ---------------- small wooden bridge -> Alderbrook (ty=90..93)
        for i in range(10):
            add("bridge_rail", 44.5 + i, (90 * TILE + 2.0) / TILE)
            add("bridge_rail", 44.5 + i, (94 * TILE - 3.0) / TILE)
        for (tx, ty) in ((43.6, 89.8), (43.6, 94.3), (54.4, 89.8), (54.4, 94.3)):
            add("lantern_post", tx, ty, light=LIGHT_LANTERN)

        # ---------------- Alderbrook outpost town (warm, peaceful timber & mossy stone)
        add("house_d", 65.5, 91.4, light=LIGHT_LANTERN)
        add("house_e", 73.4, 91.4, light=LIGHT_LANTERN)
        add("house_c", 81.4, 92.4)
        add("house_a", 60.2, 102.6, light=LIGHT_LANTERN)
        add("house_b", 81.2, 102.8, light=LIGHT_LANTERN)
        add("house_a", 70.6, 103.0, light=LIGHT_LANTERN)
        add("shop_stall", 76.5, 96.4)
        add("shop_stall", 64.2, 96.4)
        add("well", 71.0, 97.6)
        add("signpost", 57.2, 90.8)
        for (bx, by) in ((58.2, 96.5), (61.5, 104.2), (83.6, 94.2), (83.2, 104.0), (69.5, 104.0)):
            add("bush", bx, by)
        # Warm town square lanterns
        for (tx, ty) in ((62.2, 92.8), (62.2, 102.6), (79.8, 92.8), (79.8, 102.6),
                         (67.2, 95.8), (74.8, 99.8), (59.0, 94.6), (83.2, 96.2)):
            add("lantern_post", tx, ty, light=LIGHT_LANTERN)
        # Wooden low border fencing framing Alderbrook south edge
        for fx in (63.5, 65.5, 67.5, 73.5, 75.5, 77.5):
            add("bridge_rail", fx, 104.2)

        # ---------------- courtyard dressing
        for (tx, ty) in ((60.6, 20.3), (60.6, 25.7), (67.3, 38.8), (72.7, 38.8)):
            add("statue", tx, ty)
        for (tx, ty) in ((61.6, 15.2), (81.4, 15.2), (81.4, 26.4), (81.4, 37.6)):
            add("pillar_intact", tx, ty)
        for (tx, ty) in ((64.2, 37.4), (61.6, 30.6)):
            add("pillar", tx, ty)
        for (tx, ty) in ((66.9, 23.9), (76.1, 23.9), (66.9, 29.1), (76.1, 29.1)):
            add("brazier", tx, ty, light=LIGHT_FIRE)
        for (tx, ty) in ((62.7, 31.6), (80.3, 38.5), (62.6, 38.2)):
            add("rubble", tx, ty)

        # ---------------- library of thorns
        for tx in (95.5, 97.5, 99.5, 103.5, 105.5, 107.5, 109.5):
            add("bookshelf", tx, 7.05)
        for tx in (95.5, 97.5, 99.5, 105.5, 107.5, 109.5):
            add("bookshelf", tx, 27.85)
        for ty in (9.6, 12.6, 15.6, 18.6, 26.3):
            add("bookshelf", 93.52, ty)
            add("bookshelf", 111.48, ty)
        for (tx, ty) in ((97.0, 18.4), (97.0, 21.6), (108.0, 15.4), (108.0, 21.4)):
            add("bookshelf", tx, ty)
        for (tx, ty) in ((99.6, 17.6), (103.8, 20.4), (95.9, 15.6), (109.4, 18.2), (105.4, 10.4)):
            add("lectern", tx, ty, light=LIGHT_CYAN)

        # ---------------- antechamber & arena
        add("brazier", 85.6, 57.6, light=LIGHT_FIRE)
        add("brazier", 85.6, 60.4, light=LIGHT_FIRE)
        for (tx, ty) in ((100.4, 50.8), (114.6, 50.8), (100.4, 67.2), (114.6, 67.2)):
            add("pillar_intact", tx, ty)
        for (tx, ty) in ((100.2, 59.0), (114.8, 59.0)):
            add("pillar", tx, ty)
        add("obelisk", 104.1, 58.7, variant=1)
        add("obelisk", 110.9, 58.7, variant=1)
        for (tx, ty) in ((103.2, 52.2), (111.8, 52.2), (103.2, 64.8), (111.8, 64.8)):
            add("brazier", tx, ty, light=LIGHT_FIRE_BIG)
        for (tx, ty) in ((102.0, 47.4), (111.0, 47.4), (102.4, 70.6), (111.2, 70.6)):
            add("crystal_cluster", tx, ty, light=LIGHT_CRYSTAL)
        add("crystal_big", 107.5, 45.9, light=LIGHT_CRYSTAL)
        for (tx, ty) in ((101.2, 59.6), (114.0, 66.2), (104.8, 71.4)):
            add("rubble", tx, ty)
        for (tx, ty) in ((66.0, 41.6), (72.0 - 3.5, 46.4)):
            add("rubble", tx, ty)

        # ---------------- cavern & secret grotto dressing
        for (tx, ty) in ((61.8, 51.6), (66.3, 52.2)):
            add("crystal_cluster", tx, ty, light=LIGHT_CRYSTAL_CYAN)
        add("crystal_big", 62.0, 78.8, light=LIGHT_CRYSTAL)
        add("crystal_big", 80.4, 67.8, light=LIGHT_CRYSTAL)
        add("crystal_big", 72.4, 81.0, light=LIGHT_CRYSTAL_CYAN)
        add("mushroom_giant", 67.4, 68.4, variant=0)
        add("mushroom_giant", 77.6, 65.6, variant=1)
        add("mushroom_giant", 62.4, 57.4, variant=0)
        add("mushroom_giant", 80.6, 74.8, variant=2)
        for (tx, ty) in ((60.2, 70.4), (65.6, 71.2), (59.8, 74.6), (63.4, 75.6)):
            add("reeds", tx, ty, variant=0)
        for (tx, ty) in ((60.2, 51.4), (65.2, 57.2), (66.9, 64.6)):
            add("rubble", tx, ty)
        for (tx, ty) in ((56.4, 5.2), (62.6, 6.4), (58.6, 3.6), (66.2, 3.2), (71.0, 3.4), (70.8, 6.8)):
            add("crystal_cluster", tx, ty, light=LIGHT_CRYSTAL)
        add("waterfall", 68.5, 2.2, light=LIGHT_CRYSTAL_CYAN)
        add("crystal_big", 63.6, 9.2, light=LIGHT_CRYSTAL)
        for (tx, ty) in ((55.4, 6.2), (56.8, 4.4), (62.8, 4.6), (57.2, 9.2)):
            add("stalagmite", tx, ty)
        add("mushroom_giant", 58.0, 8.6, variant=2)
        for (tx, ty) in ((56.0, 15.15), (57.6, 15.25), (54.9, 14.5)):
            add("bush", tx, ty, variant=2)

        # ---------------- glade & grove waystone clearing
        add("log", 35.6, 82.2, variant=0)
        add("log", 29.4, 77.2, variant=1)
        add("lantern_post", 31.9, 78.0, light=LIGHT_LANTERN)
        add("log", 27.4, 52.5, variant=2)
        add("lantern_post", 31.9, 52.9, light=LIGHT_LANTERN)

        # ---------------- Mossdeep Sepulcher (south of Glade Campfire)
        # Green-teal lanterns guiding down the wide trail & framing the grave courtyard
        for (lx, ly) in (
            (28.5, 85.2), (33.5, 85.2),
            (28.5, 91.5), (33.5, 91.5),
            (26.2, 98.8), (35.8, 98.8),
            (26.2, 106.0), (35.8, 106.0),
            (41.2, 102.0), (43.8, 107.0),
        ):
            add("lantern_post", lx, ly, light=LIGHT_MOSS_LANTERN)
        # Ruined arch marking the entrance to Mossdeep Sepulcher
        add("arch", 31.0, 88.0)
        # Ancient tombstones, mossy obelisks & fallen pillars
        for (px, py) in ((25.0, 100.5), (25.0, 104.5), (37.0, 100.5), (37.0, 104.5)):
            add("pillar", px, py, variant=1)
        # Decorative variant=0 obelisks removed so only interactive LoreSteles glow purple.
        # Reeds & mossy boulders bordering the murky pond & hiding the east alcove
        for (rx, ry) in ((19.5, 97.5), (20.8, 101.5), (14.5, 103.0), (13.0, 98.5)):
            add("reeds", rx, ry, variant=1)
        for (mx, my) in ((39.2, 101.8), (40.0, 106.4), (44.8, 102.2)):
            add("tree_willow", mx, my, variant=1)
        for (rkx, rky) in ((38.4, 101.4), (45.2, 105.8)):
            add("rock", rkx, rky, variant=1)

        # ---------------- Citadel trail guidance (deterministic roadside framing)
        self._add_citadel_guidance()

    def _add_citadel_guidance(self):
        """Line Citadel roads with natural ruin walls, broken pillars, fences & flanking trees
        without narrowing kiting corridors or blocking secret alcoves/gates."""
        add = self._add_prop
        rng = random.Random(20261227)
        placed = [(p.x / TILE, p.y / TILE) for p in self.props if p.solid and not p.removed]

        def clear_of_solid(fx, fy, min_d=1.35):
            tx, ty = int(fx), int(fy)
            if not (3 <= tx < self.map_w - 3 and 3 <= ty < self.map_h - 3):
                return False
            if self.grid[ty][tx] in BLOCK_TILES or self.grid[ty][tx] in (T_ROAD, T_WOOD):
                return False
            if (tx, ty) in self._reserved:
                return False
            md2 = min_d * min_d
            for sx, sy in placed:
                if (fx - sx) ** 2 + (fy - sy) ** 2 < md2:
                    return False
            return True

        def try_add(kind, fx, fy, variant=None, min_d=1.35):
            if clear_of_solid(fx, fy, min_d=min_d):
                v = rng.randrange(3) if variant is None else variant
                p_obj = add(kind, fx, fy, variant=v)
                if p_obj.solid:
                    placed.append((fx, fy))
                return True
            return False

        # A. Village -> East Bridge road (ty ~ 21..24, tx = 35..43):
        #    Tall trees/ruins on north edge, low fences/rocks/bushes on south edge for clear view.
        north_east_road = [
            ("tree_oak", 35.8, 19.3), ("pillar", 37.9, 19.8),
            ("ruin_wall", 40.2, 19.6), ("tree_pine", 42.1, 19.2),
        ]
        south_east_road = [
            ("bridge_rail", 35.6, 26.2), ("rock", 37.8, 26.6),
            ("bridge_rail", 39.8, 26.3), ("bush", 41.8, 26.5),
            ("pillar", 42.9, 26.1),
        ]
        for kind, fx, fy in north_east_road + south_east_road:
            jx = fx + rng.uniform(-0.18, 0.18)
            jy = fy + rng.uniform(-0.12, 0.12)
            try_add(kind, jx, jy, min_d=1.2)

        # B. East Bridge exit -> Courtyard gate (tx = 55..57, flanking the stone approach)
        for kind, fx, fy in (
            ("pillar", 55.6, 18.8), ("tree_dead", 56.6, 18.2),
            ("rubble", 55.8, 26.6), ("bridge_rail", 56.8, 26.8),
        ):
            try_add(kind, fx + rng.uniform(-0.12, 0.12), fy + rng.uniform(-0.1, 0.1), min_d=1.15)

        # C. Village -> South Glade & Mossdeep Sepulcher trail (tx ~ 29..34, ty = 50..76)
        #    Keep west/east trail shoulders framed while leaving Training Camp gate clear.
        for ty in (50.0, 56.0, 62.0, 68.0, 74.0):
            # West shoulder: rocks, logs, fences, dead/oak trees
            if ty in (56.0, 68.0):
                try_add("tree_oak", 26.8 + rng.uniform(-0.25, 0.25), ty, min_d=1.5)
            else:
                try_add(rng.choice(("rock", "log", "bridge_rail")), 27.6 + rng.uniform(-0.2, 0.2), ty, min_d=1.35)
            # East shoulder: alternating low fences, bushes, pillars & pine trees
            if ty in (50.0, 62.0, 74.0):
                try_add("tree_pine", 35.4 + rng.uniform(-0.25, 0.25), ty, min_d=1.5)
            else:
                try_add(rng.choice(("pillar", "rock", "bush")), 34.8 + rng.uniform(-0.2, 0.2), ty, min_d=1.35)

        # D. South Bridge -> Alderbrook outpost (tx = 55..59, ty ~ 88..96)
        for kind, fx, fy in (
            ("tree_oak", 55.8, 88.2), ("bridge_rail", 56.6, 89.0),
            ("bridge_rail", 56.6, 94.8), ("bush", 58.0, 95.4),
            ("rock", 55.6, 95.2),
        ):
            try_add(kind, fx + rng.uniform(-0.15, 0.15), fy + rng.uniform(-0.12, 0.12), min_d=1.2)

        # E. Visual wall capping the anti-skip cliff/void north of Alderbrook (tx=54..114, ty=88.1)
        for tx_b in range(54, 115, 3):
            b_kind = "ruin_wall" if (tx_b % 6 == 0) else rng.choice(("tree_oak", "tree_pine"))
            try_add(b_kind, float(tx_b) + rng.uniform(-0.2, 0.2), 88.3, variant=0, min_d=1.4)

        # F. Storytelling abandoned-architecture vignettes in empty off-path grass zones
        # Protect all NPCs, enemies, bosses, waystones, campfires, shrines, chests & player start (>= 2.2 tiles)
        crit_pts = [(self.player_start[0] / TILE, self.player_start[1] / TILE)]
        for sp in self.npc_spawns + self.enemy_spawns + list(self.boss_spawns.values()):
            crit_pts.append((sp["tx"], sp["ty"]))
        for lst in (self.waystones, self.campfires, self.shrines, self.chests):
            for sp in lst:
                crit_pts.append((sp["tx"], sp["ty"]))

        def safe_from_crit(fx, fy, pad=2.3):
            p2 = pad * pad
            for ax, ay in crit_pts:
                if (fx - ax) ** 2 + (fy - ay) ** 2 < p2:
                    return False
            return True

        vignettes = (
            # Whispering Forest west/south empty glades & south-east corner near small bridge
            ("ruined_tower", 9.5, 40.0, 0),
            ("abandoned_hut", 10.5, 58.0, 0),
            ("broken_wall_corner", 23.0, 66.0, 0),
            ("crypt_ruin", 14.5, 74.0, 0),
            ("fallen_statue", 39.5, 56.5, 0),
            ("collapsed_arch", 40.5, 84.5, 0),
            ("dry_well", 24.5, 76.5, 0),
            # Silverrun riverbank & Village -> Main Bridge approaches
            ("broken_colonnade", 38.5, 13.5, 0),
            ("mossy_fountain", 10.5, 22.0, 0),
            # Outer Courtyard / Cloister / Sanctuary edges
            ("rusty_gate", 59.5, 30.5, 0),
            ("ruined_tower", 85.0, 32.0, 0),
            # North & East Alderbrook buffer
            ("abandoned_hut", 92.5, 92.0, 0),
            ("collapsed_arch", 104.0, 91.5, 0),
            ("crypt_ruin", 98.0, 108.5, 0),
            ("fallen_statue", 86.0, 108.0, 0),
            ("broken_wall_corner", 111.5, 93.0, 0),
        )
        for v_kind, vx, vy, v_var in vignettes:
            if safe_from_crit(vx, vy, pad=2.6) and try_add(v_kind, vx, vy, variant=v_var, min_d=2.2):
                # Companion rubble, pillar, bush or dead tree around each vignette
                for ox, oy, sk in (
                    (-1.4, 0.8, "rubble"),
                    (1.5, 0.6, "bush"),
                    (-0.9, -1.2, "tree_dead"),
                    (1.2, -1.0, "rock"),
                ):
                    sx, sy = vx + ox, vy + oy
                    if safe_from_crit(sx, sy, pad=2.0):
                        try_add(sk, sx, sy, variant=0 if sk != "bush" else 0, min_d=1.2)

        # G. Very dense organic off-path forest fill (78-88% coverage, min_d 1.15-1.25 tiles)
        # Interspersed with giant ancient trees so trails actually matter and grass-skipping is blocked.
        fill_zones = (
            (5, 30, 26, 85, 0.86),     # Whispering Forest deep west/mid
            (25, 48, 43, 88, 0.88),    # Whispering Forest south-east corner by small bridge
            (6, 10, 14, 28, 0.78),     # West of Village
            (35, 10, 44, 19, 0.80),    # North of Village -> East Bridge road
            (35, 27, 43, 46, 0.82),    # South of East Bridge road along riverbank
            (56, 28, 84, 39, 0.76),    # Outer Courtyard / Cloister rim
            (84, 89, 114, 96, 0.84),   # East Alderbrook northern woods
            (84, 104, 114, 113, 0.84), # East Alderbrook southern woods
            (54, 104, 83, 114, 0.78),  # South Alderbrook woodland rim
        )
        tree_pool = (
            "tree_oak", "tree_oak", "tree_pine", "tree_pine",
            "tree_willow", "tree_dead", "giant_oak", "giant_willow", "giant_dead",
        )
        for x0, y0, x1, y1, prob in fill_zones:
            for ty_f in range(y0, y1):
                for tx_f in range(x0, x1):
                    if rng.random() > prob:
                        continue
                    fx = tx_f + rng.uniform(0.18, 0.82)
                    fy = ty_f + rng.uniform(0.18, 0.82)
                    if not safe_from_crit(fx, fy, pad=2.1):
                        continue
                    tk = self.grid[int(fy)][int(fx)] if (0 <= int(fy) < self.map_h and 0 <= int(fx) < self.map_w) else T_VOID
                    if tk not in (T_FOREST, T_GRASS, T_GRASS_D):
                        continue
                    k = rng.choice(tree_pool) if rng.random() < 0.84 else rng.choice(("rock", "bush", "ruin_wall"))
                    md = 1.25 if k.startswith("giant_") else 1.15
                    try_add(k, fx, fy, variant=rng.randrange(3), min_d=md)


    # ------------------------------------------------------------------ spawn & interactable data
    def _build_data(self):
        T = TILE
        self.npc_spawns = [
            dict(id="elder_mara", name="Elder Mara", kind="elder", role="elder", tx=19.1, ty=20.3, dir=DIR_RIGHT),
            dict(id="tomas", name="Tomas the Tinker", kind="villager_a", role="villager", tx=22.6, ty=20.6, dir=DIR_LEFT),
            dict(id="nessa", name="Nessa", kind="villager_b", role="villager", tx=22.8, ty=17.8, dir=DIR_RIGHT),
            dict(id="bran", name="Old Bran", kind="villager_c", role="villager", tx=14.9, ty=18.9, dir=DIR_RIGHT),
            dict(id="merchant_ilya", name="Ilya the Peddler", kind="merchant", role="merchant", tx=25.0, ty=18.3, dir=DIR_DOWN),
            dict(id="smith_dorn", name="Dorn the Smith", kind="blacksmith", role="blacksmith", tx=25.0, ty=27.7, dir=DIR_UP),
            dict(id="kael", name="Kael the Wandering Blade", kind="companion", role="companion", tx=89.8, ty=59.6, dir=DIR_LEFT),
            # Alderbrook (Eastern Outpost Town) NPCs — gentle safe-radius patrol AI
            dict(id="alder_elder", name="Warden Corin", kind="east_elder", role="east_elder", tx=69.2, ty=95.2, dir=DIR_DOWN, patrol_r=46.0),
            dict(id="alder_guard", name="Sentry Hal", kind="bridge_guard", role="bridge_guard", tx=57.0, ty=93.2, dir=DIR_LEFT, patrol_r=38.0),
            dict(id="alder_herbalist", name="Maren the Herbalist", kind="herbalist", role="herbalist", tx=76.5, ty=97.8, dir=DIR_DOWN, patrol_r=30.0),
            dict(id="alder_villager", name="Bram", kind="east_villager", role="east_villager", tx=64.6, ty=100.8, dir=DIR_RIGHT, patrol_r=54.0),
            dict(id="alder_baker", name="Oswin the Baker", kind="villager_a", role="east_villager", tx=72.6, ty=99.8, dir=DIR_LEFT, patrol_r=42.0),
            dict(id="alder_scout", name="Talia the Scout", kind="east_villager", role="east_villager", tx=82.2, ty=97.6, dir=DIR_LEFT, patrol_r=46.0),
            dict(id="alder_scholar", name="Scholar Ives", kind="east_elder", role="east_elder", tx=66.5, ty=93.8, dir=DIR_DOWN, patrol_r=36.0),
            # Additional lively Village Square NPCs (optimized patrol_r, zero new sprite assets)
            dict(id="vil_guard", name="Guard Ronan", kind="bridge_guard", role="bridge_guard", tx=30.0, ty=21.2, dir=DIR_RIGHT, patrol_r=44.0),
            dict(id="vil_hunter", name="Lyra the Scout", kind="east_villager", role="east_villager", tx=19.8, ty=26.2, dir=DIR_DOWN, patrol_r=42.0),
            dict(id="vil_innkeeper", name="Hilda the Keeper", kind="villager_b", role="patron", tx=29.2, ty=27.2, dir=DIR_LEFT, patrol_r=28.0),
            dict(id="vil_guard_n", name="Guard Cedric", kind="bridge_guard", role="guard_info", tx=29.0, ty=16.8, dir=DIR_DOWN, patrol_r=30.0),
            dict(id="vil_herbal", name="Pip the Herb-Boy", kind="villager_a", role="herbalist_info", tx=13.4, ty=21.8, dir=DIR_RIGHT, patrol_r=28.0),
            dict(id="vil_baker", name="Gretel", kind="villager_b", role="baker_info", tx=23.6, ty=16.4, dir=DIR_DOWN, patrol_r=24.0),
            dict(id="vil_elder_s", name="Old Willem", kind="villager_c", role="villager", tx=17.4, ty=27.8, dir=DIR_RIGHT, patrol_r=26.0),
            # Additional lively Alderbrook NPCs
            dict(id="alder_patron", name="Rowan", kind="villager_a", role="patron", tx=74.8, ty=93.8, dir=DIR_DOWN, patrol_r=32.0),
            dict(id="alder_guard_e", name="Sentry Torin", kind="bridge_guard", role="guard_info", tx=63.2, ty=93.6, dir=DIR_RIGHT, patrol_r=28.0),
            dict(id="alder_weaver", name="Elara", kind="villager_b", role="villager", tx=60.8, ty=99.2, dir=DIR_RIGHT, patrol_r=32.0),
            dict(id="alder_woodcut", name="Halrik", kind="villager_c", role="villager", tx=79.4, ty=99.4, dir=DIR_LEFT, patrol_r=34.0),
            dict(id="alder_apprentice", name="Jori", kind="east_villager", role="herbalist_info", tx=79.0, ty=95.0, dir=DIR_DOWN, patrol_r=26.0),
            # Training Camp Instructor NPC (South of Village Square)
            dict(id="trainer_garrick", name="Instructor Garrick", kind="bridge_guard", role="trainer", tx=22.8, ty=36.5, dir=DIR_DOWN, patrol_r=0.0),
        ]
        self.enemy_spawns = [
            # wilds & bridge road
            dict(id="w_slime_1", kind="slime", tx=38.6, ty=23.2, zone=Z_WILDS),
            dict(id="w_slime_2", kind="slime", tx=41.4, ty=27.4, zone=Z_WILDS),
            dict(id="w_slime_3", kind="slime", tx=56.2, ty=18.6, zone=Z_WILDS),
            dict(id="w_skel_1", kind="skeleton", tx=41.2, ty=17.6, zone=Z_WILDS),
            dict(id="w_skel_2", kind="skeleton", tx=55.6, ty=23.4, zone=Z_WILDS),
            dict(id="w_slime_4", kind="slime", tx=56.2, ty=31.5, zone=Z_WILDS),
            dict(id="w_slime_5", kind="slime", tx=62.0, ty=44.6, zone=Z_WILDS),
            # whispering forest
            dict(id="f_slime_1", kind="slime", tx=17.6, ty=36.6, zone=Z_FOREST),
            dict(id="f_slime_2", kind="slime", tx=14.6, ty=44.2, zone=Z_FOREST),
            dict(id="f_slime_3", kind="slime", tx=24.2, ty=52.6, zone=Z_FOREST),
            dict(id="f_slime_4", kind="slime", tx=37.4, ty=68.2, zone=Z_FOREST),
            dict(id="f_slime_5", kind="slime", tx=31.0, ty=60.6, zone=Z_FOREST),
            dict(id="f_slime_6", kind="slime", tx=39.2, ty=73.4, zone=Z_FOREST),
            dict(id="f_skel_1", kind="skeleton", tx=22.2, ty=37.2, zone=Z_FOREST),
            dict(id="f_skel_2", kind="skeleton", tx=21.4, ty=51.2, zone=Z_FOREST),
            dict(id="f_skel_3", kind="skeleton", tx=33.6, ty=57.4, zone=Z_FOREST),
            dict(id="f_skel_4", kind="skeleton", tx=39.2, ty=70.6, zone=Z_FOREST),
            dict(id="f_arch_1", kind="archer", tx=30.6, ty=56.8, zone=Z_FOREST),
            dict(id="f_arch_2", kind="archer", tx=36.2, ty=62.6, zone=Z_FOREST),
            dict(id="f_arch_3", kind="archer", tx=35.4, ty=73.6, zone=Z_FOREST),
            dict(id="f_caster_1", kind="caster", tx=25.6, ty=55.6, zone=Z_FOREST),
            dict(id="f_brute_1", kind="brute", tx=36.6, ty=65.6, zone=Z_FOREST),
            dict(id="w_arch_1", kind="archer", tx=43.4, ty=29.6, zone=Z_FOREST),
            # corridor A & cloister
            dict(id="c_skel_1", kind="skeleton", tx=88.4, ty=23.8, zone=Z_CLOISTER),
            dict(id="c_arch_1", kind="archer", tx=91.4, ty=24.6, zone=Z_CLOISTER),
            # sunken courtyard
            dict(id="r_slime_1", kind="slime", tx=64.6, ty=18.4, zone=Z_COURTYARD),
            dict(id="r_skel_1", kind="skeleton", tx=66.2, ty=32.6, zone=Z_COURTYARD),
            dict(id="r_caster_1", kind="caster", tx=77.6, ty=33.4, zone=Z_COURTYARD),
            dict(id="r_arch_1", kind="archer", tx=80.2, ty=20.4, zone=Z_COURTYARD),
            dict(id="r_skel_2", kind="skeleton", tx=75.4, ty=16.4, zone=Z_COURTYARD),
            dict(id="r_skel_3", kind="skeleton", tx=63.8, ty=33.6, zone=Z_COURTYARD),
            dict(id="r_brute_1", kind="brute", tx=76.4, ty=36.4, zone=Z_COURTYARD),
            dict(id="r_caster_2", kind="caster", tx=65.4, ty=24.6, zone=Z_COURTYARD),
            # library of thorns
            dict(id="l_skel_1", kind="skeleton", tx=98.6, ty=20.6, zone=Z_LIBRARY),
            dict(id="l_skel_2", kind="skeleton", tx=104.0, ty=24.4, zone=Z_LIBRARY),
            dict(id="l_skel_3", kind="skeleton", tx=99.6, ty=13.6, zone=Z_LIBRARY),
            dict(id="l_caster_1", kind="caster", tx=100.6, ty=12.6, zone=Z_LIBRARY),
            dict(id="l_caster_2", kind="caster", tx=108.2, ty=18.6, zone=Z_LIBRARY),
            dict(id="l_arch_1", kind="archer", tx=109.6, ty=23.2, zone=Z_LIBRARY),
            dict(id="l_slime_1", kind="slime", tx=95.6, ty=14.2, zone=Z_LIBRARY),
            dict(id="l_slime_2", kind="slime", tx=106.6, ty=24.6, zone=Z_LIBRARY),
            dict(id="l_slime_3", kind="slime", tx=103.6, ty=14.6, zone=Z_LIBRARY),
            dict(id="thorn_guardian", kind="caster", tx=114.5, ty=8.5, zone=Z_LIBRARY, elite=True),
            # corridor B
            dict(id="b_slime_1", kind="slime", tx=69.5, ty=44.4, zone=Z_CLOISTER),
            dict(id="b_slime_2", kind="slime", tx=70.4, ty=46.6, zone=Z_CLOISTER),
            # echo caverns
            dict(id="k_slime_1", kind="slime", tx=66.4, ty=50.6, zone=Z_CAVERN),
            dict(id="k_slime_2", kind="slime", tx=75.4, ty=56.2, zone=Z_CAVERN),
            dict(id="k_slime_3", kind="slime", tx=80.2, ty=72.4, zone=Z_CAVERN),
            dict(id="k_slime_4", kind="slime", tx=78.2, ty=77.8, zone=Z_CAVERN),
            dict(id="k_skel_1", kind="skeleton", tx=73.2, ty=52.6, zone=Z_CAVERN),
            dict(id="k_skel_2", kind="skeleton", tx=70.4, ty=62.8, zone=Z_CAVERN),
            dict(id="k_skel_3", kind="skeleton", tx=66.6, ty=67.6, zone=Z_CAVERN),
            dict(id="k_skel_4", kind="skeleton", tx=76.6, ty=73.2, zone=Z_CAVERN),
            dict(id="k_skel_5", kind="skeleton", tx=83.4, ty=65.2, zone=Z_CAVERN),
            dict(id="k_arch_1", kind="archer", tx=62.4, ty=56.4, zone=Z_CAVERN),
            dict(id="k_arch_2", kind="archer", tx=78.6, ty=68.6, zone=Z_CAVERN),
            dict(id="k_arch_3", kind="archer", tx=82.4, ty=61.4, zone=Z_CAVERN),
            dict(id="k_caster_1", kind="caster", tx=68.2, ty=51.4, zone=Z_CAVERN),
            dict(id="k_caster_2", kind="caster", tx=68.8, ty=75.2, zone=Z_CAVERN),
            dict(id="k_brute_1", kind="brute", tx=74.2, ty=66.2, zone=Z_CAVERN),
            dict(id="k_brute_2", kind="brute", tx=75.6, ty=79.4, zone=Z_CAVERN),
            dict(id="k_brute_3", kind="brute", tx=66.2, ty=80.2, zone=Z_CAVERN),
            # grand sanctuary arena
            dict(id="s_skel_1", kind="skeleton", tx=104.2, ty=62.6, zone=Z_SANCTUARY),
            dict(id="s_skel_2", kind="skeleton", tx=111.4, ty=61.8, zone=Z_SANCTUARY),
            dict(id="s_caster_1", kind="caster", tx=110.4, ty=53.4, zone=Z_SANCTUARY),
            dict(id="s_caster_2", kind="caster", tx=101.4, ty=61.4, zone=Z_SANCTUARY),
            dict(id="s_arch_1", kind="archer", tx=112.6, ty=58.6, zone=Z_SANCTUARY),
            dict(id="s_arch_2", kind="archer", tx=103.2, ty=49.6, zone=Z_SANCTUARY),
            dict(id="s_brute_1", kind="brute", tx=102.6, ty=55.6, zone=Z_SANCTUARY),
            dict(id="s_slime_1", kind="slime", tx=108.4, ty=65.4, zone=Z_SANCTUARY),
            dict(id="s_slime_2", kind="slime", tx=98.6, ty=58.4, zone=Z_SANCTUARY),
            # Mossdeep Sepulcher (deep-forest variants with leash so they never chase onto campfire)
            dict(id="d_slime_1", kind="mire_slime", tx=27.5, ty=95.5, zone=Z_DEEPWOOD, leash=210.0),
            dict(id="d_slime_2", kind="mire_slime", tx=34.5, ty=96.0, zone=Z_DEEPWOOD, leash=210.0),
            dict(id="d_skel_1", kind="bog_skeleton", tx=26.5, ty=102.5, zone=Z_DEEPWOOD, leash=220.0),
            dict(id="d_skel_2", kind="bog_skeleton", tx=35.0, ty=102.8, zone=Z_DEEPWOOD, leash=220.0),
            dict(id="d_arch_1", kind="marsh_archer", tx=31.0, ty=105.8, zone=Z_DEEPWOOD, leash=220.0),
            dict(id="d_elite_guard", kind="mire_brute", tx=40.8, ty=104.2, zone=Z_DEEPWOOD, elite=True, leash=190.0),
            # East Forest branch & woods beyond Alderbrook (leashed away from town)
            dict(id="ef_slime_1", kind="forest_slime", tx=41.2, ty=79.5, zone=Z_FOREST, leash=190.0),
            dict(id="ef_slime_2", kind="forest_slime", tx=92.5, ty=94.5, zone=Z_FOREST, leash=190.0),
            dict(id="ef_arch_1", kind="forest_archer", tx=96.0, ty=91.5, zone=Z_FOREST, leash=210.0),
            dict(id="ef_arch_2", kind="forest_archer", tx=99.0, ty=104.5, zone=Z_FOREST, leash=210.0),
            dict(id="ef_guard_1", kind="moss_guardian", tx=102.2, ty=97.2, zone=Z_FOREST, leash=210.0),
            dict(id="ef_elite_1", kind="east_elite", tx=107.2, ty=101.5, zone=Z_FOREST, elite=True, leash=200.0),
        ]
        self.boss_spawns = {
            "warden": dict(id="warden", kind="warden", name="The Oathbroken", tx=71.5, ty=23.5, zone=Z_COURTYARD, relic="ash"),
            "hollow_king": dict(id="hollow_king", kind="hollow_king", name="Vael, the Hollow King", tx=107.5, ty=56.0, zone=Z_SANCTUARY),
        }
        self.waystones = [
            dict(id="village", name="Village Waystone", tx=16.5, ty=16.0, zone=Z_VILLAGE),
            dict(id="grove", name="Grove Waystone", tx=29.5, ty=54.6, zone=Z_FOREST),
            dict(id="courtyard", name="Courtyard Waystone", tx=61.5, ty=36.8, zone=Z_COURTYARD),
            dict(id="cavern", name="Cavern Waystone", tx=64.0, ty=53.5, zone=Z_CAVERN),
            dict(id="sanctuary", name="Sanctuary Waystone", tx=87.5, ty=59.0, zone=Z_SANCTUARY),
            dict(id="sepulcher", name="Mossdeep Waystone", tx=31.0, ty=91.5, zone=Z_DEEPWOOD),
            dict(id="alderbrook", name="Alderbrook Waystone", tx=60.5, ty=94.0, zone=Z_EAST_TOWN),
        ]
        self.campfires = [
            dict(id="campfire_village", name="Village Campfire", tx=20.5, ty=19.0, zone=Z_VILLAGE),
            dict(id="campfire_glade", name="Glade Campfire", tx=31.0, ty=80.7, zone=Z_FOREST),
            dict(id="campfire_alderbrook", name="Alderbrook Campfire", tx=67.5, ty=98.6, zone=Z_EAST_TOWN),
            dict(id="campfire_cavern", name="Cavern Campfire", tx=62.5, ty=55.2, zone=Z_CAVERN),
            dict(id="campfire_sanctuary", name="Sanctuary Campfire", tx=90.5, ty=57.6, zone=Z_SANCTUARY),
        ]
        self.shrines = [
            dict(id="shrine_grove", name="Shrine of the Grove", tx=33.5, ty=79.2, zone=Z_FOREST),
            dict(id="shrine_sanctuary", name="Shrine of the Threshold", tx=92.0, ty=60.7, zone=Z_SANCTUARY),
        ]
        self.chests = [
            dict(id="chest_village", tx=10.4, ty=11.4, zone=Z_VILLAGE, loot=[("potion_hp", 1), ("iron", 1)]),
            dict(id="chest_grove", tx=36.8, ty=80.2, zone=Z_FOREST, loot=[("potion_stamina", 2), ("ember", 1)]),
            dict(id="chest_library", tx=96.0, ty=10.2, zone=Z_LIBRARY, loot=[("potion_mp", 2), ("crystal", 1)]),
            dict(id="chest_cavern", tx=81.5, ty=77.0, zone=Z_CAVERN, loot=[("potion_hp", 2), ("iron", 2), ("elixir", 1)]),
            dict(id="chest_sepulcher", tx=23.5, ty=103.5, zone=Z_DEEPWOOD, loot=[("potion_hp", 2), ("iron", 2), ("ember", 1)]),
            dict(id="chest_sepulcher_hidden", tx=43.2, ty=104.2, zone=Z_DEEPWOOD, loot=[("elixir", 2), ("crystal", 2), ("iron", 3)]),
            dict(id="chest_alderbrook_hidden", tx=55.5, ty=106.5, zone=Z_EAST_TOWN, loot=[("potion_hp", 2), ("ember", 1), ("iron", 2)]),
            dict(id="chest_east_forest", tx=110.2, ty=101.5, zone=Z_FOREST, loot=[("elixir", 1), ("crystal", 2), ("ember", 2)]),
        ]
        self.relics = {
            "ash": dict(id="relic_ash", name="Cinder of the First Flame", relic_key="ash", kind="pedestal", icon="relic_ash",
                        tx=71.5, ty=27.2, zone=Z_COURTYARD, guardian="warden", loot=[("ember", 2), ("elixir", 1)]),
            "thorn": dict(id="relic_thorn", name="Thornheart of the Old Grove", relic_key="thorn", kind="pedestal", icon="relic_thorn",
                          tx=114.5, ty=4.5, zone=Z_LIBRARY, guardian="thorn_guardian", loot=[("crystal", 2), ("potion_mp", 2)]),
            "tide": dict(id="relic_tide", name="Tideglass of the Hidden Falls", relic_key="tide", kind="chest", icon="relic_tide",
                         tx=68.5, ty=4.5, zone=Z_SECRET, guardian=None, loot=[("elixir", 1), ("crystal", 1)]),
        }
        self.gates = [
            dict(id="elder_gate", name="Upper Bridge Gate", x=54.5 * T, y=25.0 * T,
                 rect=pygame.Rect(54 * T, 21 * T, T, 4 * T), zone=Z_RIVER, req="elder_mara"),
            # Boss Fog Gates sealing all 3 doorways of Sunken Courtyard (The Oathbroken)
            dict(id="fog_courtyard_w", name="Courtyard Fog Gate", x=58.5 * T, y=25.0 * T,
                 rect=pygame.Rect(58 * T, 21 * T, T, 4 * T), zone=Z_COURTYARD, fog=True, boss="warden"),
            dict(id="fog_courtyard_e", name="Cloister Fog Gate", x=84.5 * T, y=26.0 * T,
                 rect=pygame.Rect(84 * T, 22 * T, T, 4 * T), zone=Z_COURTYARD, fog=True, boss="warden"),
            dict(id="fog_courtyard_s", name="Cavern Fog Gate", x=70.0 * T, y=41.0 * T,
                 rect=pygame.Rect(68 * T, 40 * T, 4 * T, T), zone=Z_COURTYARD, fog=True, boss="warden"),
            # Grand Sanctuary Fog Gate (Vael, the Hollow King)
            dict(id="sanctuary_gate", name="Sealed Sanctuary Gate", x=95.5 * T, y=61.0 * T,
                 rect=pygame.Rect(95 * T, 57 * T, T, 4 * T), zone=Z_SANCTUARY, fog=True, boss="hollow_king"),
            # Training Camp North Fog Gate (blocks exit while sparring with training dummy/mob)
            dict(id="training_fog_gate", name="Training Fog Gate", x=26.0 * T, y=34.5 * T,
                 rect=pygame.Rect(24 * T, 34 * T, 4 * T, T), zone=Z_VILLAGE, fog=True, training=True),
            # Seal Alderbrook small bridge until Boss 1 (The Oathbroken) is defeated
            dict(id="alderbrook_warden_seal", name="Oathbroken Bridge Seal", x=54.5 * T, y=92.0 * T,
                 rect=pygame.Rect(54 * T, 90 * T, T, 4 * T), zone=Z_RIVER, fog=True, boss="warden"),
        ]
        self.pois = [
            POI("village", "Village Square", "village", 20.5 * T, 19.0 * T, Z_VILLAGE),
            POI("bridge", "Arched River Bridge", "bridge", 49.0 * T, 22.5 * T, Z_RIVER),
            POI("forest", "Whispering Glade", "forest", 33.5 * T, 79.2 * T, Z_FOREST),
            POI("ruin", "Sunken Courtyard", "ruin", 71.5 * T, 26.5 * T, Z_COURTYARD),
            POI("secret", "Hidden Grotto", "secret", 59.8 * T, 7.0 * T, Z_SECRET),
            POI("sanctuary", "Grand Sanctuary", "sanctuary", 106.5 * T, 59.0 * T, Z_SANCTUARY),
            POI("sepulcher", "Mossdeep Sepulcher", "deepwood", 31.0 * T, 102.0 * T, Z_DEEPWOOD),
            POI("east_bridge", "Alderbrook Bridge", "bridge", 49.0 * T, 92.0 * T, Z_RIVER),
            POI("alderbrook", "Alderbrook", "village", 71.0 * T, 97.5 * T, Z_EAST_TOWN),
            POI("training_camp", "Training Camp", "village", 26.5 * T, 40.0 * T, Z_VILLAGE),
        ]
        self.lore_steles = [
            dict(
                id="stele_mossdeep",
                name="Mossdeep Stele",
                tx=31.0,
                ty=102.0,
                zone=Z_DEEPWOOD,
                lines=[
                    "Before the Hollowing, the Wardens of the First Flame raised these stones against the rot.",
                    "When Vael fell from grace and sealed the Grand Sanctuary, cyan lanterns lit the path to these tombs.",
                    "Beyond Vael's throne lies Mirewood, where the Mossbound Oathkeeper and Oakhollow Wyrm still stir.",
                ],
            ),
            dict(
                id="stele_alderbrook",
                name="Alderbrook Boundary Stone",
                tx=74.5,
                ty=102.2,
                zone=Z_EAST_TOWN,
                lines=[
                    "Alderbrook — last warm hearth on the eastern bank of Silverrun River.",
                    "Since the First Flame dimmed, amber lanterns guard the bridge while cyan lamps mark the tombs.",
                    "Seek the three relics — Ash, Thorn, and Tide — to break Vael's seal at the Grand Sanctuary.",
                ],
            ),
            dict(
                id="stele_east_bridge",
                name="Bridge Milestone",
                tx=43.2,
                ty=89.0,
                zone=Z_FOREST,
                lines=[
                    "East across the timber bridge: Alderbrook Outpost (safe hearth & supplies).",
                    "South along the mossy trail: Mossdeep Sepulcher.",
                ],
            ),
        ]
        # keep scattered trees/rocks off spawn feet, interactable approaches and POI markers
        self._reserve(self.player_start[0] / TILE - 1.0, self.player_start[1] / TILE - 1.0,
                      self.player_start[0] / TILE + 1.0, self.player_start[1] / TILE + 1.0)
        for s in self.enemy_spawns + self.npc_spawns + list(self.boss_spawns.values()):
            self._reserve(s["tx"] - 0.8, s["ty"] - 0.8, s["tx"] + 0.8, s["ty"] + 0.8)
        for p in self.pois:
            self._reserve(p.x / TILE - 0.8, p.y / TILE - 0.8, p.x / TILE + 0.8, p.y / TILE + 0.8)
        # static colliders for interactables
        for spec in getattr(self, "lore_steles", ()):
            self._add_inter_collider("obelisk", spec["tx"], spec["ty"])
        for lst, kind in ((self.waystones, "waystone"), (self.campfires, "campfire"), (self.shrines, "shrine"), (self.chests, "chest")):
            for spec in lst:
                self._add_inter_collider(kind, spec["tx"], spec["ty"])
        for key, spec in self.relics.items():
            self._add_inter_collider("relic_pedestal" if spec["kind"] == "pedestal" else "chest", spec["tx"], spec["ty"])


    # ------------------------------------------------------------------ zones / occupancy / minimap
    def _zone_of(self, tx, ty):
        gx, gy = tx, ty
        # Expanded Citadel (Map 1) regions in shifted coordinates
        if self.map_v >= CITADEL_MAP_V:
            if 120 <= gx <= 168 and 6 <= gy <= 158:
                if gy <= 43:
                    return Z_DEEPWOOD
                if gy <= 72:
                    return Z_COURTYARD
                return Z_FOREST
            if 52 <= gx <= 119 and 12 <= gy <= 51:
                return Z_CLOISTER
            if 22 <= gx <= 48 and 2 <= gy <= 26:
                return Z_WILDS
            if 24 <= gx <= 48 and 27 <= gy <= 52:
                return Z_RIVER
        tx = gx - self.offset_x
        ty = gy - self.offset_y
        if tx < 0 or ty < 0 or tx >= MAP_W or ty >= MAP_H:
            return Z_WILDS
        if (96 <= tx <= 117 and 44 <= ty <= 74) or (84 <= tx <= 95 and 56 <= ty <= 61):
            return Z_SANCTUARY
        if 56 <= tx <= 92 and 48 <= ty <= 86:
            return Z_CAVERN
        if 92 <= tx <= 112 and 6 <= ty <= 28:
            return Z_LIBRARY
        if 85 <= tx <= 92 and 21 <= ty <= 26:
            return Z_CLOISTER
        if 67 <= tx <= 72 and 41 <= ty <= 47:
            return Z_CLOISTER
        if 58 <= tx <= 84 and 12 <= ty <= 40:
            return Z_COURTYARD
        if 53 <= tx <= 66 and 2 <= ty <= 12 and self.grid[gy][gx] != T_VOID:
            return Z_SECRET
        if 56 <= tx <= 57 and 10 <= ty <= 14 and self.grid[gy][gx] != T_VOID:
            return Z_SECRET
        if 45 <= tx <= 52 and 10 <= ty <= MAP_H - 3 and self.grid[gy][gx] != T_VOID:
            return Z_RIVER
        if 53 <= tx <= 86 and 87 <= ty <= 112:
            return Z_EAST_TOWN
        if 8 <= tx <= 45 and 86 <= ty <= MAP_H - 3:
            return Z_DEEPWOOD
        if 5 <= tx <= 44 and 29 <= ty <= 86:
            return Z_FOREST
        if 8 <= tx <= 34 and 8 <= ty <= 28:
            return Z_VILLAGE
        return Z_WILDS

    def _rebuild_blocked(self):
        for ty in range(self.map_h):
            row = self.grid[ty]
            brow = self.blocked[ty]
            for tx in range(self.map_w):
                brow[tx] = 1 if row[tx] in BLOCK_TILES else 0
        for (tx, ty) in self.collider_cells:
            if 0 <= tx < self.map_w and 0 <= ty < self.map_h:
                self.blocked[ty][tx] = 1

    def _finish_grid(self):
        self._rebuild_blocked()
        self.walkable_floors = {
            (tx, ty)
            for ty in range(self.map_h)
            for tx in range(self.map_w)
            if not self.blocked[ty][tx]
        }
        for ty in range(self.map_h):
            for tx in range(self.map_w):
                self.zone_grid[ty][tx] = self._zone_of(tx, ty)
                col = MINI_RGB.get(self.grid[ty][tx], (16, 17, 28))
                if (tx, ty) in self._wall_cells:
                    col = MINI_WALL
                col = self._mini_over.get((tx, ty), col)
                self.mini_colors[ty][tx] = col
        for g in self.gates:
            r = g["rect"]
            for ty in range(r.top // TILE, (r.bottom - 1) // TILE + 1):
                for tx in range(r.left // TILE, (r.right - 1) // TILE + 1):
                    self.mini_colors[ty][tx] = MINI_GATE
        for p in self.pois:
            tx, ty = int(p.x // TILE), int(p.y // TILE)
            if 0 <= tx < self.map_w and 0 <= ty < self.map_h:
                self.mini_colors[ty][tx] = MINI_POI

    # ------------------------------------------------------------------ deterministic scatter dressing
    def _build_exclusion_masks(self):
        """Explicit placement exclusion masks: roads, bridges, doors/approaches, interactables, spawns."""
        roads, bridges, doors = set(), set(), set()
        for ty in range(self.map_h):
            row = self.grid[ty]
            for tx in range(self.map_w):
                k = row[tx]
                if k in (T_ROAD, T_DIRT, T_WOOD):
                    for oy in (-1, 0, 1):
                        for ox in (-1, 0, 1):
                            nx, ny = tx + ox, ty + oy
                            if 0 <= nx < self.map_w and 0 <= ny < self.map_h:
                                roads.add((nx, ny))
                if k == T_WOOD:
                    for oy in (-2, -1, 0, 1, 2):
                        for ox in (-1, 0, 1):
                            nx, ny = tx + ox, ty + oy
                            if 0 <= nx < self.map_w and 0 <= ny < self.map_h:
                                bridges.add((nx, ny))
        anchors = []
        for p in self.props:
            if p.kind in ("house", "house_a", "house_b", "house_c", "house_d", "house_e", "shop_stall", "forge", "well"):
                anchors.append((p.x, p.y, 2.2))
        for spec in self.waystones + self.campfires + self.shrines + self.chests:
            anchors.append((spec["tx"] * TILE, spec["ty"] * TILE, 2.0))
        for spec in self.relics.values():
            anchors.append((spec["tx"] * TILE, spec["ty"] * TILE, 2.0))
        for ax, ay, rad in anchors:
            cx, cy = ax / TILE, ay / TILE
            for ty in range(int(cy - rad - 1), int(cy + rad + 2)):
                for tx in range(int(cx - rad - 1), int(cx + rad + 2)):
                    if 0 <= tx < self.map_w and 0 <= ty < self.map_h:
                        if (tx + 0.5 - cx) ** 2 + (ty + 0.5 - cy) ** 2 <= (rad + 0.6) ** 2:
                            doors.add((tx, ty))
        self.exclusion = {"roads": roads, "bridges": bridges, "doors": doors}

    def _try_solid(self, tx, ty, px_, py_, res2, spacing=1.8):
        if (tx, ty) in res2:
            return False
        for oy in (-1, 0, 1):
            for ox in (-1, 0, 1):
                nx, ny = tx + ox, ty + oy
                if not (0 <= nx < self.map_w and 0 <= ny < self.map_h):
                    return False
                if self.grid[ny][nx] in BLOCK_TILES or self.grid[ny][nx] in (T_ROAD, T_DIRT, T_WOOD):
                    return False
                if (nx, ny) in self.collider_cells:
                    return False
        for (sx, sy, rad) in self._solid_placed:
            lim = max(rad, spacing)
            if (sx - px_) ** 2 + (sy - py_) ** 2 < lim * lim:
                return False
        self._solid_placed.append((px_, py_, float(spacing)))
        return True

    def _scatter(self):
        self._build_exclusion_masks()
        base_block = set(self._reserved) | self.exclusion["roads"] | self.exclusion["bridges"] | self.exclusion["doors"]
        res2 = set(base_block)
        for (tx, ty) in base_block:
            for oy in (-1, 0, 1):
                for ox in (-1, 0, 1):
                    res2.add((tx + ox, ty + oy))
        self._scatter_block = base_block
        add = self._add_prop
        for ty in range(2, 88):
            for tx in range(2, 118):
                kind = self.grid[ty][tx]
                z = self._zone_of(tx, ty)
                r = _rng("scatter", tx, ty)
                roll = r.random()
                px_ = tx + 0.5 + r.uniform(-0.28, 0.28)
                py_ = ty + 0.88 + r.uniform(-0.10, 0.10)
                free = (tx, ty) not in base_block
                if kind == T_SAND:
                    if tx in (45, 52) and roll < 0.22 and free:
                        add("reeds", px_, py_, variant=_h("rd", tx, ty) % 3, scatter=True)
                    continue
                if kind in (T_GRASS, T_GRASS_D, T_FOREST) and z in (Z_VILLAGE, Z_FOREST, Z_WILDS):
                    if z == Z_VILLAGE:
                        p_tree, p_bush, p_rock, p_fern, p_log = 0.085, 0.055, 0.028, 0.03, 0.012
                    elif z == Z_FOREST:
                        p_tree, p_bush, p_rock, p_fern, p_log = 0.185, 0.05, 0.034, 0.05, 0.016
                    else:
                        p_tree, p_bush, p_rock, p_fern, p_log = 0.10, 0.04, 0.032, 0.026, 0.010
                    a = p_tree
                    if roll < a:
                        tc = r.random()
                        if z == Z_FOREST:
                            tk = "tree_oak" if tc < 0.42 else ("tree_pine" if tc < 0.67 else ("tree_willow" if tc < 0.86 else "tree_dead"))
                        else:
                            tk = "tree_oak" if tc < 0.50 else ("tree_pine" if tc < 0.76 else ("tree_willow" if tc < 0.89 else "tree_dead"))
                        if self._try_solid(tx, ty, px_, py_, res2, spacing=2.0):
                            add(tk, px_, py_, scatter=True)
                    elif roll < a + p_bush:
                        if free:
                            add("bush", px_, py_, variant=_h("bv", tx, ty) % 3, scatter=True)
                    elif roll < a + p_bush + p_rock:
                        if self._try_solid(tx, ty, px_, py_, res2, spacing=1.6):
                            add("rock", px_, py_, variant=_h("rk", tx, ty) % 3, scatter=True)
                    elif roll < a + p_bush + p_rock + p_fern:
                        if free:
                            add("fern", px_, py_, variant=_h("fv", tx, ty) % 3, scatter=True)
                    elif roll < a + p_bush + p_rock + p_fern + p_log:
                        if self._try_solid(tx, ty, px_, py_, res2, spacing=1.8):
                            add("log", px_, py_, variant=_h("lv", tx, ty) % 3, scatter=True)
                    continue
                if kind in (T_CAVE, T_STONE_CRACK, T_CRYSTAL) and z in (Z_CAVERN, Z_SECRET):
                    if kind == T_CRYSTAL:
                        if roll < 0.10 and free:
                            add("crystal_small", px_, py_, variant=_h("cv", tx, ty) % 3, scatter=True)
                        continue
                    if z == Z_CAVERN:
                        p_stal, p_cl, p_small, p_rock, p_mush, p_big = 0.085, 0.024, 0.07, 0.03, 0.012, 0.012
                    else:
                        p_stal, p_cl, p_small, p_rock, p_mush, p_big = 0.07, 0.07, 0.11, 0.0, 0.035, 0.035
                    a = p_stal
                    if roll < a:
                        if self._try_solid(tx, ty, px_, py_, res2, spacing=1.7):
                            add("stalagmite", px_, py_, scatter=True)
                    elif roll < a + p_cl:
                        if self._try_solid(tx, ty, px_, py_, res2, spacing=1.8):
                            add("crystal_cluster", px_, py_, light=LIGHT_CRYSTAL if z == Z_SECRET else LIGHT_CRYSTAL_CYAN, scatter=True)
                    elif roll < a + p_cl + p_small:
                        if free:
                            add("crystal_small", px_, py_, variant=_h("cv", tx, ty) % 3, scatter=True)
                    elif roll < a + p_cl + p_small + p_rock:
                        if self._try_solid(tx, ty, px_, py_, res2, spacing=1.6):
                            add("rock", px_, py_, variant=_h("rk", tx, ty) % 3, scatter=True)
                    elif roll < a + p_cl + p_small + p_rock + p_mush:
                        if free:
                            add("mushroom_giant", px_, py_, variant=_h("mv", tx, ty) % 3, scatter=True)
                    elif roll < a + p_cl + p_small + p_rock + p_mush + p_big:
                        if self._try_solid(tx, ty, px_, py_, res2, spacing=1.9):
                            add("crystal_big", px_, py_, light=LIGHT_CRYSTAL, scatter=True)
                    continue

        # Q13: Whispering Forest (Z_FOREST) dense multi-layer pass (fixed seed, avoids paths/POIs/spawns/chests/walls/gates)
        rng_f = random.Random(20260313)
        forest_crit = [(self.player_start[0] / TILE, self.player_start[1] / TILE)]
        for sp in self.npc_spawns + self.enemy_spawns + list(self.boss_spawns.values()):
            forest_crit.append((sp["tx"], sp["ty"]))
        for lst in (self.waystones, self.campfires, self.shrines, self.chests):
            for sp in lst:
                forest_crit.append((sp["tx"], sp["ty"]))
        for poi in self.pois:
            forest_crit.append((poi.x / TILE, poi.y / TILE))
        for gate in self.gates:
            try:
                gx, gy = gate.rect.centerx / TILE, gate.rect.centery / TILE
                forest_crit.append((gx, gy))
            except Exception:
                pass
        crit_r2 = 2.4 * 2.4
        walls = self._wall_cells
        for ty in range(2, 88):
            row = self.grid[ty]
            for tx in range(2, 118):
                if row[tx] not in (T_GRASS, T_GRASS_D, T_FOREST):
                    continue
                if self._zone_of(tx, ty) != Z_FOREST:
                    continue
                if (tx, ty) in base_block or (tx, ty) in walls or (tx, ty) in self.prop_cells:
                    continue
                px_ = tx + 0.5 + rng_f.uniform(-0.26, 0.26)
                py_ = ty + 0.86 + rng_f.uniform(-0.10, 0.10)
                if any((px_ - cx) ** 2 + (py_ - cy) ** 2 < crit_r2 for cx, cy in forest_crit):
                    continue
                roll_f = rng_f.random()
                deep = (tx < 26 or ty > 54 or row[tx] == T_FOREST)
                if roll_f < (0.34 if deep else 0.22):
                    if deep and rng_f.random() < 0.36:
                        gk = rng_f.choice(("giant_oak", "giant_willow", "giant_dead"))
                        if self._try_solid(tx, ty, px_, py_, res2, spacing=1.85):
                            add(gk, px_, py_, variant=rng_f.randrange(3), scatter=True)
                    else:
                        tk = rng_f.choice(("tree_oak", "tree_oak", "tree_pine", "tree_willow", "tree_dead"))
                        if self._try_solid(tx, ty, px_, py_, res2, spacing=1.45):
                            add(tk, px_, py_, variant=rng_f.randrange(3), scatter=True)
                elif roll_f < (0.50 if deep else 0.36):
                    add("bush" if rng_f.random() < 0.52 else "fern", px_, py_, variant=rng_f.randrange(3), scatter=True)
                elif roll_f < (0.56 if deep else 0.41):
                    pk = "log" if rng_f.random() < 0.45 else "rock"
                    if self._try_solid(tx, ty, px_, py_, res2, spacing=1.45):
                        add(pk, px_, py_, variant=rng_f.randrange(3), scatter=True)

        # Q14: Empty T_GRASS / T_GRASS_D ground scatter (~8.5%, skip Courtyard/Sanctuary) + shoreline reeds
        for ty in range(2, 88):
            row = self.grid[ty]
            for tx in range(2, 118):
                kind = row[tx]
                if kind not in (T_GRASS, T_GRASS_D, T_SAND, T_FOREST):
                    continue
                z = self._zone_of(tx, ty)
                if z in (Z_COURTYARD, Z_SANCTUARY):
                    continue
                if (tx, ty) in base_block or (tx, ty) in walls or (tx, ty) in self.prop_cells:
                    continue
                r = _rng("q14_detail", tx, ty)
                px_ = tx + 0.5 + r.uniform(-0.24, 0.24)
                py_ = ty + 0.86 + r.uniform(-0.08, 0.08)
                adj_water = False
                for ox, oy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    nx, ny = tx + ox, ty + oy
                    if 0 <= nx < self.map_w and 0 <= ny < self.map_h and self.grid[ny][nx] in (T_WATER, T_SHALLOW):
                        adj_water = True
                        break
                if adj_water and r.random() < 0.24:
                    add("reeds", px_, py_, variant=_h("rd2", tx, ty) % 3, scatter=True)
                elif kind in (T_GRASS, T_GRASS_D) and r.random() < 0.085:
                    pick = r.random()
                    if pick < 0.46:
                        add("fern", px_, py_, variant=_h("fv2", tx, ty) % 3, scatter=True)
                    elif pick < 0.80:
                        add("bush", px_, py_, variant=_h("bv2", tx, ty) % 3, scatter=True)
                    elif self._try_solid(tx, ty, px_, py_, res2, spacing=1.5):
                        add("rock", px_, py_, variant=_h("rk2", tx, ty) % 3, scatter=True)

    # ------------------------------------------------------------------ reachability validation
    def _flood_reachable(self, start, extra_blocked=None):
        """BFS over non-blocked tiles; returns the set of reachable (tx, ty) cells."""
        if start is None:
            return set()
        seen = {start}
        q = deque([start])
        blocked = self.blocked
        extra = extra_blocked or ()
        while q:
            tx, ty = q.popleft()
            for ox, oy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                nx, ny = tx + ox, ty + oy
                if nx < 0 or ny < 0 or nx >= self.map_w or ny >= self.map_h:
                    continue
                if (nx, ny) in seen or (nx, ny) in extra or blocked[ny][nx]:
                    continue
                seen.add((nx, ny))
                q.append((nx, ny))
        return seen

    def _validate_reachability(self):
        """Flood-fill from the player start; prune scattered blockers if a POI is cut off."""
        s_tx, s_ty = int(self.player_start[0] // TILE), int(self.player_start[1] // TILE)
        start = self.nearest_walkable(s_tx, s_ty, 6)
        removed = 0
        for _ in range(4):
            reach = self._flood_reachable(start)
            bad = []
            for poi in self.pois:
                pt = self.nearest_walkable(int(poi.x // TILE), int(poi.y // TILE), 4)
                if pt is None or pt not in reach:
                    bad.append(poi)
            if not bad:
                break
            for poi in bad:
                ptx, pty = poi.x / TILE, poi.y / TILE
                for p in self.props:
                    if p.removed or not p.scatter:
                        continue
                    if abs(p.x / TILE - ptx) <= 5.0 and abs(p.y / TILE - pty) <= 5.0:
                        p.removed = True
                        removed += 1
            self._rebuild_colliders()
            self._rebuild_blocked()
        reach = self._flood_reachable(start)
        status = {}
        for poi in self.pois:
            pt = self.nearest_walkable(int(poi.x // TILE), int(poi.y // TILE), 4)
            status[poi.id] = bool(pt is not None and pt in reach)
        self.reachability = {"ok": all(status.values()), "pois": status, "removed": removed,
                             "reachable": len(reach), "start": start}

    # ------------------------------------------------------------------ chunk baking
    def _edge_for(self, tx, ty, kind):
        if kind in WATER_TILES:
            group = "water"
        elif kind in PATH_TILES:
            group = "path"
        elif kind in STONE_TILES:
            group = "stone"
        else:
            return None
        mask = 0
        for bit, dx, dy in ((1, 0, -1), (2, 1, 0), (4, 0, 1), (8, -1, 0)):
            nk = self.tile(tx + dx, ty + dy)
            if group == "water":
                out = nk not in WATER_TILES
            elif group == "path":
                out = nk not in PATH_TILES
            else:
                out = nk not in STONE_TILES
            if out:
                mask |= bit
        return edge_overlay(group, mask) if mask else None

    def _decal_for(self, tx, ty, kind):
        r = _rng("decal", tx, ty)
        roll = r.random()
        var = r.randrange(0, 8)
        if kind in (T_GRASS, T_GRASS_D):
            if roll < 0.10:
                return "tuft", var
            if roll < 0.135:
                return ("flower_white", "flower_gold", "flower_violet")[_h("fl", tx, ty) % 3], var
            if roll < 0.155:
                return "pebble", var
            if roll < 0.185:
                return "moss_patch", var
            if roll < 0.20:
                return "leaves", var
            return None
        if kind == T_FOREST:
            if roll < 0.11:
                return "tuft", var
            if roll < 0.18:
                return "leaves", var
            if roll < 0.215:
                return "moss_patch", var
            if roll < 0.235:
                return "mushroom", var
            if roll < 0.25:
                return "pebble", var
            return None
        if kind in (T_STONE, T_STONE_MOSS, T_STONE_CRACK):
            if roll < 0.05:
                return "moss_patch", var
            if roll < 0.085:
                return "crack", var
            if roll < 0.105:
                return "pebble", var
            if roll < 0.12:
                return "rune", var
            return None
        if kind == T_CAVE:
            if roll < 0.09:
                return "crystal_dust", var
            if roll < 0.15:
                return "bones", var
            if roll < 0.21:
                return "pebble", var
            if roll < 0.25:
                return "moss_patch", var
            if roll < 0.275:
                return "mushroom", var
            return None
        if kind == T_CRYSTAL:
            return ("crystal_dust", var) if roll < 0.22 else None
        if kind == T_SAND:
            if roll < 0.08:
                return "pebble", var
            if roll < 0.115:
                return "leaves", var
            return None
        if kind in (T_DIRT, T_ROAD, T_WOOD):
            if roll < 0.03:
                return "pebble", var
            if roll < 0.05:
                return "leaves", var
            return None
        if kind == T_SHALLOW:
            return ("lily", var) if roll < 0.03 else None
        return None

    def rebake_chunks(self):
        self.chunks.clear()
        self._bake_chunks()

    def prepare_bake_queue(self):
        ccols = (self.map_w + CHUNK_TILES - 1) // CHUNK_TILES
        crows = (self.map_h + CHUNK_TILES - 1) // CHUNK_TILES
        self._bake_queue = deque((cx, cy) for cy in range(crows) for cx in range(ccols))
        self._bake_total = len(self._bake_queue)

    def finalize_prop_sizes_batch(self, max_items=32, budget_ms=10.0):
        """Finalize deferred prop Surface sizes & canopy rects in a small main-thread batch."""
        pending = getattr(self, "_pending_prop_sizes", None)
        if not pending:
            return True
        import time as _time
        t0 = _time.perf_counter()
        count = 0
        while pending and count < max_items:
            p, kind, variant = pending.pop()
            try:
                art = prop_surface(kind, variant, 0)
                w, h = art.get_size()
            except Exception:
                w, h = TILE, TILE
            p.rect = pygame.Rect(int(p.x - w // 2), int(p.y - h), w, h)
            if kind in CANOPY_KINDS:
                top = int(p.y - h)
                left = int(p.x - w // 2)
                p.canopy = [
                    pygame.Rect(left + ox, top + oy, cw, ch)
                    for ox, oy, cw, ch in prop_canopy_offsets(kind, w, h)
                ]
            count += 1
            if (_time.perf_counter() - t0) * 1000.0 >= budget_ms:
                break
        if not pending:
            self._defer_bake = False
            self.canopy_props = [pr for pr in self.props if pr.canopy and not pr.removed]
            return True
        return False

    def _bake_one_chunk(self, cx, cy):
        cs = pygame.Surface((CHUNK_PX, CHUNK_PX))
        cs.fill(PAL["void"])
        for ly in range(CHUNK_TILES):
            ty = cy * CHUNK_TILES + ly
            if ty >= self.map_h:
                break
            for lx in range(CHUNK_TILES):
                tx = cx * CHUNK_TILES + lx
                if tx >= self.map_w:
                    break
                kind = self.grid[ty][tx]
                var = _h("tv", tx, ty, kind) & 3
                dx_, dy_ = lx * TILE, ly * TILE
                cs.blit(tile_surface(kind, var), (dx_, dy_))
                ov = self._edge_for(tx, ty, kind)
                if ov is not None:
                    cs.blit(ov, (dx_, dy_))
                dec = self._decal_for(tx, ty, kind)
                if dec is not None:
                    cs.blit(decal_surface(dec[0], dec[1]), (dx_, dy_))
        try:
            if pygame.display.get_surface() is not None:
                cs = cs.convert()
        except Exception:
            pass
        self.chunks[(cx, cy)] = cs

    def bake_chunk_batch(self, max_chunks=4, budget_ms=12.0):
        """Bake a small batch of chunk Surfaces on the main thread without stalling frames."""
        q = getattr(self, "_bake_queue", None)
        if not q:
            return True
        t0 = time.perf_counter()
        count = 0
        pop_fn = q.popleft if isinstance(q, deque) else (lambda: q.pop(0))
        while q and count < max_chunks:
            cx, cy = pop_fn()
            self._bake_one_chunk(cx, cy)
            count += 1
            if (time.perf_counter() - t0) * 1000.0 >= budget_ms:
                break
        return len(q) == 0

    def _bake_chunks(self):
        ccols = (self.map_w + CHUNK_TILES - 1) // CHUNK_TILES
        crows = (self.map_h + CHUNK_TILES - 1) // CHUNK_TILES
        for cy in range(crows):
            for cx in range(ccols):
                self._bake_one_chunk(cx, cy)


    # ------------------------------------------------------------------ queries
    def tile(self, tx, ty):
        tx, ty = int(tx), int(ty)
        if 0 <= tx < self.map_w and 0 <= ty < self.map_h:
            return self.grid[ty][tx]
        return T_VOID

    def tile_at_px(self, x, y):
        return self.tile(int(math.floor(x / TILE)), int(math.floor(y / TILE)))

    def walkable_tile(self, tx, ty):
        tx, ty = int(tx), int(ty)
        if 0 <= tx < self.map_w and 0 <= ty < self.map_h:
            return self.grid[ty][tx] not in BLOCK_TILES
        return False

    def zone_at(self, x, y):
        tx, ty = int(math.floor(x / TILE)), int(math.floor(y / TILE))
        if 0 <= tx < self.map_w and 0 <= ty < self.map_h:
            return self.zone_grid[ty][tx]
        return Z_WILDS

    def tile_blocked(self, tx, ty):
        tx, ty = int(tx), int(ty)
        if 0 <= tx < self.map_w and 0 <= ty < self.map_h:
            return bool(self.blocked[ty][tx])
        return True

    def prop_frame(self, prop, t):
        if prop.frames <= 1 or prop.fps <= 0:
            return 0
        return int(t * prop.fps) % prop.frames

    def nearest_walkable(self, tx, ty, radius=8):
        tx, ty = int(tx), int(ty)
        rad = max(0, int(radius))
        for d in range(rad + 1):
            best = None
            for oy in range(-d, d + 1):
                for ox in range(-d, d + 1):
                    if max(abs(ox), abs(oy)) != d:
                        continue
                    nx, ny = tx + ox, ty + oy
                    if 0 <= nx < self.map_w and 0 <= ny < self.map_h and not self.blocked[ny][nx]:
                        if d == 0:
                            return (nx, ny)
                        dd = ox * ox + oy * oy
                        if best is None or dd < best[0]:
                            best = (dd, nx, ny)
            if best is not None:
                return (best[1], best[2])
        return None

    # ------------------------------------------------------------------ collision
    def _gather(self, rect, extra=None):
        seen = set()
        out = []
        x0 = max(0, (rect.left - 32) // TILE)
        x1 = min(self.map_w - 1, (rect.right + 32) // TILE)
        y0 = max(0, (rect.top - 32) // TILE)
        y1 = min(self.map_h - 1, (rect.bottom + 32) // TILE)
        cells = self.collider_cells
        cols = self.colliders
        for ty in range(y0, y1 + 1):
            for tx in range(x0, x1 + 1):
                ids = cells.get((tx, ty))
                if ids:
                    for i in ids:
                        if i not in seen:
                            seen.add(i)
                            out.append(cols[i])
        if extra:
            for e in extra:
                if e is not None:
                    out.append(e)
        return out

    def colliders_near(self, rect):
        return self._gather(rect, None)

    def rect_collides(self, rect):
        r = pygame.Rect(int(rect.x), int(rect.y), int(rect.w), int(rect.h))
        if r.w <= 0 or r.h <= 0:
            return False
        tx0, tx1 = max(0, r.left // TILE), min(self.map_w - 1, (r.right - 1) // TILE)
        ty0, ty1 = max(0, r.top // TILE), min(self.map_h - 1, (r.bottom - 1) // TILE)
        for ty in range(ty0, ty1 + 1):
            row = self.grid[ty]
            for tx in range(tx0, tx1 + 1):
                if row[tx] in BLOCK_TILES:
                    return True
        for c in self._gather(r, None):
            if r.colliderect(c):
                return True
        return False

    def _axis_step(self, x, y, w, h, delta, horizontal, extra):
        if horizontal:
            x += delta
        else:
            y += delta
        for _ in range(5):
            probe = pygame.Rect(int(math.floor(x)), int(math.floor(y)), w, h)
            hit = False
            # terrain tiles (water / void)
            tx0, tx1 = max(0, probe.left // TILE), min(self.map_w - 1, (probe.right - 1) // TILE)
            ty0, ty1 = max(0, probe.top // TILE), min(self.map_h - 1, (probe.bottom - 1) // TILE)
            for ty in range(ty0, ty1 + 1):
                row = self.blocked[ty]
                for tx in range(tx0, tx1 + 1):
                    if not row[tx] or self.grid[ty][tx] not in BLOCK_TILES:
                        continue
                    tr = pygame.Rect(tx * TILE, ty * TILE, TILE, TILE)
                    if probe.colliderect(tr):
                        if horizontal:
                            x = (tr.left - w) if delta > 0 else tr.right
                        else:
                            y = (tr.top - h) if delta > 0 else tr.bottom
                        hit = True
                        break
                if hit:
                    break
            if hit:
                probe = pygame.Rect(int(math.floor(x)), int(math.floor(y)), w, h)
            else:
                for c in self._gather(probe, extra):
                    if probe.colliderect(c):
                        if horizontal:
                            x = (c.left - w) if delta > 0 else c.right
                        else:
                            y = (c.top - h) if delta > 0 else c.bottom
                        hit = True
                        probe = pygame.Rect(int(math.floor(x)), int(math.floor(y)), w, h)
                        break
            if not hit:
                break
        return x if horizontal else y

    def _axis(self, x, y, w, h, delta, horizontal, extra):
        if delta == 0:
            return x if horizontal else y
        sign = 1.0 if delta > 0 else -1.0
        remaining = abs(float(delta))
        # swept in short sub-steps so fast dashes / large frames never tunnel through thin colliders
        while remaining > 1e-6:
            step = min(remaining, 6.0)
            if horizontal:
                nx = self._axis_step(x, y, w, h, step * sign, True, extra)
                moved = abs(nx - x)
                x = nx
            else:
                ny = self._axis_step(x, y, w, h, step * sign, False, extra)
                moved = abs(ny - y)
                y = ny
            if moved < step - 1e-9:
                break
            remaining -= step
        return x if horizontal else y

    def move_rect(self, rect, dx, dy, extra=None):
        w, h = int(rect.w), int(rect.h)
        x, y = float(rect.x), float(rect.y)
        if dx:
            x = self._axis(x, y, w, h, float(dx), True, extra)
        if dy:
            y = self._axis(x, y, w, h, float(dy), False, extra)
        x = max(2 * TILE, min((self.map_w - 2) * TILE - w, x))
        y = max(2 * TILE, min((self.map_h - 2) * TILE - h, y))
        return (x, y)

    # ------------------------------------------------------------------ A* pathfinding
    def find_path(self, sx, sy, tx, ty, max_nodes=1600):
        sx, sy, tx, ty = int(sx), int(sy), int(tx), int(ty)
        if not (0 <= sx < self.map_w and 0 <= sy < self.map_h):
            return None
        if 0 <= tx < self.map_w and 0 <= ty < self.map_h and not self.blocked[ty][tx]:
            goal = (tx, ty)
        else:
            goal = self.nearest_walkable(max(0, min(self.map_w - 1, tx)), max(0, min(self.map_h - 1, ty)), 6)
            if goal is None:
                return None
        start = (sx, sy)
        if start == goal:
            return []
        blocked = self.blocked
        gx, gy = goal
        nbrs = ((1, 0, 1.0), (-1, 0, 1.0), (0, 1, 1.0), (0, -1, 1.0),
                (1, 1, 1.4142), (1, -1, 1.4142), (-1, 1, 1.4142), (-1, -1, 1.4142))

        def heur(x, y):
            dx, dy = abs(x - gx), abs(y - gy)
            return (dx + dy) + (1.4142 - 2.0) * (dx if dx < dy else dy)

        openh = [(heur(sx, sy), 0.0, sx, sy)]
        gscore = {start: 0.0}
        came = {}
        closed = set()
        expanded = 0
        while openh and expanded < max_nodes:
            _f, gc, cx, cy = heapq.heappop(openh)
            if (cx, cy) in closed:
                continue
            if (cx, cy) == goal:
                path = []
                cur = (cx, cy)
                while cur != start:
                    path.append(cur)
                    cur = came[cur]
                path.reverse()
                return path
            closed.add((cx, cy))
            expanded += 1
            for ox, oy, cost in nbrs:
                nx, ny = cx + ox, cy + oy
                if not (0 <= nx < self.map_w and 0 <= ny < self.map_h):
                    continue
                if blocked[ny][nx] or (nx, ny) in closed:
                    continue
                if ox and oy and (blocked[cy][nx] or blocked[ny][cx]):
                    continue
                ng = gc + cost
                if ng < gscore.get((nx, ny), 1e18):
                    gscore[(nx, ny)] = ng
                    came[(nx, ny)] = (cx, cy)
                    heapq.heappush(openh, (ng + heur(nx, ny), ng, nx, ny))
        return None

    # ------------------------------------------------------------------ rendering helpers
    def visible_props(self, cam_rect, sort=True):
        # Each prop index lives in exactly one cell of prop_cells, so no dedup set is needed.
        x0 = max(0, (cam_rect.left - 220) // TILE)
        x1 = min(self.map_w - 1, (cam_rect.right + 220) // TILE)
        y0 = max(0, (cam_rect.top - 200) // TILE)
        y1 = min(self.map_h - 1, (cam_rect.bottom + 24) // TILE)
        view = cam_rect.inflate(260, 260)
        out = []
        append = out.append
        cells_get = self.prop_cells.get
        props = self.props
        for ty in range(y0, y1 + 1):
            for tx in range(x0, x1 + 1):
                ids = cells_get((tx, ty))
                if not ids:
                    continue
                for i in ids:
                    p = props[i]
                    if not p.removed and p.rect.colliderect(view):
                        append(p)
        if sort:
            out.sort(key=_PROP_SORT_KEY)
        return out

    def update_canopy_fade(self, px, py, dt):
        """Smoothly fade tree canopies / ruin arches that hide the player (target ~45% alpha).

        Optimized via spatial lookup in `prop_cells` plus an active `_faded_canopy` set so
        denser forests (e.g. giant_* and tree_*) stay fast with identical natural fade alpha.
        """
        step = min(1.0, max(0.0, float(dt)) * 9.0)
        faded = getattr(self, "_faded_canopy", None)
        if faded is None:
            faded = set()
            self._faded_canopy = faded
        active_now = set()
        if px is not None:
            box = pygame.Rect(int(px) - 13, int(py) - 46, 26, 44)
            x0 = max(0, (int(px) - 180) // TILE)
            x1 = min(self.map_w - 1, (int(px) + 180) // TILE)
            y0 = max(0, (int(py) - 16) // TILE)
            y1 = min(self.map_h - 1, (int(py) + 220) // TILE)
            cells = self.prop_cells
            props = self.props
            seen = set()
            for ty in range(y0, y1 + 1):
                for tx in range(x0, x1 + 1):
                    ids = cells.get((tx, ty))
                    if not ids:
                        continue
                    for i in ids:
                        if i in seen:
                            continue
                        seen.add(i)
                        pr = props[i]
                        if pr.removed or not pr.canopy or py > pr.foot_y + 6.0:
                            continue
                        for cr in pr.canopy:
                            if cr.colliderect(box):
                                active_now.add(pr)
                                break
        to_update = faded | active_now
        next_faded = set()
        for pr in to_update:
            target = 1.0 if pr in active_now else 0.0
            pr.fade_target = target
            diff = target - pr.fade
            if abs(diff) <= 0.012 or step >= 1.0:
                pr.fade = target
            else:
                pr.fade += diff * step
            if pr.fade > 0.001 or target > 0.0:
                next_faded.add(pr)
        self._faded_canopy = next_faded
        return

    def pick_canopy_props(self, view):
        """Canopy props whose sprite rect touches the camera view (for volumetric sun shafts)."""
        x0 = max(0, (view.left - 220) // TILE)
        x1 = min(self.map_w - 1, (view.right + 220) // TILE)
        y0 = max(0, (view.top - 40) // TILE)
        y1 = min(self.map_h - 1, (view.bottom + 240) // TILE)
        cells = self.prop_cells
        props = self.props
        seen = set()
        out = []
        for ty in range(y0, y1 + 1):
            for tx in range(x0, x1 + 1):
                ids = cells.get((tx, ty))
                if not ids:
                    continue
                for i in ids:
                    if i in seen:
                        continue
                    seen.add(i)
                    pr = props[i]
                    if not pr.removed and pr.canopy and pr.rect.colliderect(view):
                        out.append(pr)
        return out

    def draw_ground(self, target, cam_x, cam_y):
        cam_x, cam_y = int(cam_x), int(cam_y)
        tw, th = target.get_size()
        cx0 = max(0, cam_x // CHUNK_PX)
        cx1 = min((self.map_w - 1) // CHUNK_TILES, (cam_x + tw) // CHUNK_PX)
        cy0 = max(0, cam_y // CHUNK_PX)
        cy1 = min((self.map_h - 1) // CHUNK_TILES, (cam_y + th) // CHUNK_PX)
        for cy in range(cy0, cy1 + 1):
            for cx in range(cx0, cx1 + 1):
                ch = self.chunks.get((cx, cy))
                if ch is None:
                    continue
                dx = cx * CHUNK_PX - cam_x
                dy = cy * CHUNK_PX - cam_y
                if dx >= tw or dy >= th or dx + CHUNK_PX <= 0 or dy + CHUNK_PX <= 0:
                    continue
                target.blit(ch, (dx, dy))


# ==== END OF WORLD_MAP ====





