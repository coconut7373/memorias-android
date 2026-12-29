"""Memorias - Maniac Mode Realm (native WorldMap subclass).

Dedicated map initialized when starting a new run in Maniac difficulty:
- Blunt sword only (locked weapon, no class switch, no Q/E skills)
- Stark ruined citadel layout with deadwood, ash paths, elite packs & boss arena
- Reuses 100% of Memorias's native lighting, camera, minimap, A*, props & save/load.
"""
import math
import random
import pygame

from sprites import (
    TILE, MAP_W, MAP_H,
    DIR_DOWN, DIR_LEFT, DIR_RIGHT, DIR_UP,
    T_GRASS, T_GRASS_D, T_DIRT, T_ROAD,
    T_STONE, T_STONE_MOSS, T_STONE_CRACK, T_VOID,
    PROP_FRAMES, prop_surface,
)
from world_map import (
    WorldMap, POI,
    Z_VILLAGE, Z_FOREST, Z_COURTYARD, Z_CLOISTER,
    Z_SANCTUARY, Z_WILDS,
)

LIGHT_MANIAC_EMBER = (165, (238, 112, 92))
LIGHT_MANIAC_COLD = (145, (124, 152, 224))

# Fixed seed so the Maniac wasteland layout is always curated and deterministic
MANIAC_SCATTER_SEED = 20261226
MANIAC_DEAD_TREES_TARGET = 360  # ultra-dense oppressive ash forest (300-400 dead trees)
MANIAC_DECOR_PROPS = (
    "bone_pile", "skull", "ribcage", "bone_shard",
    "stump_dead", "dead_branch", "ash_tuft",
)


class ManiacWorld(WorldMap):
    """Stark 120x118 ruined trial realm designed specifically for Maniac mode."""

    def _zone_of(self, tx, ty):
        if tx < 34 and 38 <= ty <= 72:
            return Z_VILLAGE
        if 34 <= tx < 62 and 28 <= ty <= 82:
            return Z_COURTYARD
        if 62 <= tx < 88 and 36 <= ty <= 78:
            return Z_CLOISTER
        if tx >= 88 and 38 <= ty <= 74:
            return Z_SANCTUARY
        if ty < 34:
            return Z_FOREST
        return Z_WILDS

    def _prop_solid_rects(self, kind, x, y):
        # Compact solid hitboxes for deadwood & debris trail blockers.
        # Bone props, skulls, ribcages, fallen branches & ash tufts remain non-solid.
        if kind == "giant_dead":
            return [pygame.Rect(int(x - 16), int(y - 14), 32, 14)]
        if kind == "tree_dead_ash":
            return [pygame.Rect(int(x - 8), int(y - 10), 16, 10)]
        if kind == "stump_dead":
            return [pygame.Rect(int(x - 6), int(y - 8), 12, 8)]
        if kind == "rubble":
            return [pygame.Rect(int(x - 11), int(y - 10), 22, 10)]
        if kind in MANIAC_DECOR_PROPS:
            return []
        return super()._prop_solid_rects(kind, x, y)

    def _design(self):
        # Dark stone/ash wilderness canvas
        self._fill(0, 0, MAP_W - 1, MAP_H - 1, T_GRASS_D)
        # Border abyss
        self._fill(0, 0, MAP_W - 1, 3, T_VOID)
        self._fill(0, MAP_H - 4, MAP_W - 1, MAP_H - 1, T_VOID)
        self._fill(0, 0, 3, MAP_H - 1, T_VOID)
        self._fill(MAP_W - 4, 0, MAP_W - 1, MAP_H - 1, T_VOID)

        # Ruined Starting Altar (West)
        self._fill(10, 44, 28, 66, T_DIRT)
        self._ellipse(19.0, 55.0, 8.0, 7.0, T_STONE_CRACK, 10, 44, 28, 66)
        self._ellipse(19.0, 55.0, 4.5, 4.0, T_STONE, 10, 44, 28, 66)
        self._reserve(10, 44, 28, 66)

        # Connecting Gauntlet Road Eastward
        self._fill(27, 52, 42, 58, T_ROAD)
        self._fill(40, 36, 62, 74, T_STONE_MOSS)
        self._ellipse(51.0, 55.0, 9.0, 12.0, T_STONE_CRACK, 40, 36, 62, 74)
        self._reserve(40, 36, 62, 74)

        # North & South Skill-Reward Branches
        self._fill(48, 22, 54, 37, T_DIRT)
        self._ellipse(51.0, 20.0, 6.0, 5.0, T_STONE, 44, 14, 58, 26)
        self._reserve(44, 14, 58, 26)

        self._fill(48, 73, 54, 88, T_DIRT)
        self._ellipse(51.0, 90.0, 6.0, 5.0, T_STONE, 44, 84, 58, 96)
        self._reserve(44, 84, 58, 96)

        # Cloister Corridor & Elite Yard
        self._fill(61, 52, 92, 58, T_ROAD)
        self._fill(68, 42, 84, 68, T_STONE_CRACK)
        self._reserve(68, 42, 84, 68)

        # Flanking fissure cracks/chasms sealing grass shortcuts off main trails & outer wastelands
        for (fx, fy, rx, ry) in (
            (33.5, 45.5, 3.4, 1.8), (34.0, 64.5, 3.6, 1.9),
            (64.5, 45.0, 2.8, 1.7), (64.5, 65.0, 2.8, 1.7),
            (87.5, 43.5, 3.0, 1.8), (87.5, 66.5, 3.0, 1.8),
            # Outer wasteland fissures forbidding wide flank bypasses around Courtyard & Cloister
            (28.0, 32.0, 5.5, 2.4), (29.0, 78.0, 5.5, 2.4),
            (74.0, 26.0, 6.0, 2.6), (75.0, 84.0, 6.0, 2.6),
            (92.0, 24.0, 5.0, 2.5), (92.0, 86.0, 5.0, 2.5),
        ):
            self._ellipse(fx, fy, rx, ry, T_VOID, 5, 5, MAP_W - 6, MAP_H - 6)

        # Final Maniac Boss Sanctuary (Far East)
        self._fill(92, 42, 113, 68, T_VOID)
        self._fill(94, 44, 111, 66, T_STONE)
        self._fill(91, 53, 94, 57, T_STONE_CRACK)  # doorway
        self._ellipse(102.5, 55.0, 5.5, 5.5, T_STONE_CRACK, 94, 44, 111, 66)
        self._reserve(94, 44, 111, 66)

        self.player_start = (19.0 * TILE, 55.5 * TILE)

    def _structures(self):
        # _add_prop expects TILE units (it multiplies by TILE internally)
        def add(kind, tx, ty, variant=0, light=None):
            self._add_prop(kind, tx, ty, variant=variant, light=light)

        # Ruined starting shrine lighting & bleak ash deadwood framing
        add("lantern_post", 15.5, 52.0, light=LIGHT_MANIAC_EMBER)
        add("lantern_post", 22.5, 52.0, light=LIGHT_MANIAC_EMBER)
        add("lantern_post", 15.5, 58.0, light=LIGHT_MANIAC_COLD)
        add("lantern_post", 22.5, 58.0, light=LIGHT_MANIAC_COLD)
        for i, (dx, dy) in enumerate(((12.0, 46.5), (26.0, 46.5), (12.0, 63.5), (26.0, 63.5))):
            add("tree_dead_ash", dx, dy, variant=i % 4)
        for (px, py) in ((43.5, 42.0), (58.5, 42.0), (43.5, 68.0), (58.5, 68.0)):
            add("pillar_intact", px, py)
        for (lx, ly) in ((46.0, 51.5), (56.0, 51.5), (72.0, 49.0), (80.0, 49.0),
                         (96.0, 46.5), (109.0, 46.5), (96.0, 63.5), (109.0, 63.5)):
            add("brazier", lx, ly, light=LIGHT_MANIAC_EMBER)
        add("signpost", 26.5, 53.0)
        add("statue", 51.0, 17.5)
        add("statue", 51.0, 92.5)
        add("pillar_intact", 93.2, 52.2)
        add("pillar_intact", 93.2, 58.4)
        # Subtle flickering guiding braziers approaching Elite Yard & Boss Sanctuary
        for (bx, by) in ((63.5, 51.2), (63.5, 58.8), (86.0, 51.2), (86.0, 58.8)):
            add("brazier", bx, by, light=LIGHT_MANIAC_EMBER)

        # Storytelling abandoned-architecture vignettes (variant=2 -> ashen cracked Maniac stone)
        for v_kind, vx, vy in (
            ("ruined_tower", 16.0, 36.0),
            ("collapsed_arch", 36.0, 34.0),
            ("crypt_ruin", 36.0, 76.0),
            ("rusty_gate", 44.0, 26.0),
            ("broken_wall_corner", 58.0, 28.0),
            ("fallen_statue", 58.5, 82.0),
            ("broken_colonnade", 72.0, 36.0),
            ("ruined_tower", 78.0, 74.0),
            ("abandoned_hut", 20.0, 74.0),
            ("dry_well", 14.0, 78.0),
        ):
            add(v_kind, vx, vy, variant=2)
            # Companion rubble/bone/deadwood cluster
            add("rubble", vx - 1.5, vy + 0.9, variant=2)
            add("bone_pile", vx + 1.4, vy + 0.8, variant=2, light=None)

        # Towering ancient giant dead trees framing the outer wasteland borders & road edges
        for g_tx, g_ty in (
            (9.0, 36.0), (14.0, 30.0), (22.0, 24.0), (32.0, 22.0), (40.0, 18.0),
            (62.0, 22.0), (74.0, 18.0), (86.0, 22.0), (100.0, 26.0), (108.0, 34.0),
            (9.0, 72.0), (16.0, 82.0), (26.0, 88.0), (38.0, 92.0), (62.0, 92.0),
            (78.0, 92.0), (96.0, 88.0), (108.0, 76.0),
            (28.0, 46.5), (38.0, 46.5), (30.0, 64.5), (68.0, 40.5), (82.0, 40.5),
            (68.0, 70.5), (82.0, 70.5),
        ):
            add("giant_dead", g_tx, g_ty, variant=2)
        self._rebuild_colliders()

    def _is_grass_tile(self, tx, ty):
        return (5 <= tx < MAP_W - 5 and 5 <= ty < MAP_H - 5
                and self.grid[ty][tx] in (T_GRASS_D, T_GRASS))

    def _near_non_grass(self, tx, ty, radius=1):
        for dy in range(-radius, radius + 1):
            for dx in range(-radius, radius + 1):
                nx, ny = tx + dx, ty + dy
                if 0 <= nx < MAP_W and 0 <= ny < MAP_H:
                    if self.grid[ny][nx] not in (T_GRASS_D, T_GRASS):
                        return True
        return False

    def _near_actor_or_landmark(self, fx, fy, actors, pad=2.0):
        p2 = pad * pad
        for ax, ay in actors:
            dx, dy = fx - ax, fy - ay
            if dx * dx + dy * dy < p2:
                return True
        return False

    def _in_border_band(self, tx, ty):
        return tx < 16 or tx >= MAP_W - 16 or ty < 16 or ty >= MAP_H - 16

    def _in_combat_fringe(self, tx, ty):
        # Fringes bordering the main courtyard, north/south branches, cloister elite yard, and boss gate
        near_yard = (34 <= tx <= 68 and 30 <= ty <= 80) and self._near_non_grass(tx, ty, radius=5)
        near_elite = (60 <= tx <= 93 and 36 <= ty <= 74) and self._near_non_grass(tx, ty, radius=6)
        near_boss = (84 <= tx <= 98 and 38 <= ty <= 72)
        near_branches = (41 <= tx <= 61 and (10 <= ty <= 35 or 75 <= ty <= 102)) and self._near_non_grass(tx, ty, radius=4)
        return near_yard or near_elite or near_boss or near_branches

    def _in_elite_or_boss_trail(self, tx, ty):
        # Denser bone storytelling along paths approaching elite pack & boss sanctuary doorway
        elite_approach = (58 <= tx <= 92 and 39 <= ty <= 71)
        boss_approach = (83 <= tx <= 94 and 42 <= ty <= 68)
        return elite_approach or boss_approach

    def _prewarm_maniac_cache(self):
        """Prewarm cache strictly for (kind, variant) pairs actually placed on the map."""
        seen = set()
        for p in self.props:
            if p.removed:
                continue
            key = (p.kind, p.variant)
            if key in seen:
                continue
            seen.add(key)
            prop_surface(p.kind, p.variant, 0)

    def _build_trail_barriers(self, rng, critical, solid_pts, decor_pts):
        """Frame the main Maniac trails with natural deadwood walls & shortcut blockers.
        Tall dead trees favor north/outer edges; lower logs, rocks, stumps & fences line south edges."""
        def near_crit(fx, fy, pad=2.1):
            p2 = pad * pad
            for ax, ay in critical:
                if (fx - ax) ** 2 + (fy - ay) ** 2 < p2:
                    return True
            return False

        def place_edge(kind, fx, fy, variant=None, solid=True, min_d=1.15):
            tx, ty = int(fx), int(fy)
            if not (5 <= tx < MAP_W - 5 and 5 <= ty < MAP_H - 5):
                return False
            if self.grid[ty][tx] in (T_ROAD, T_VOID):
                return False
            if (tx, ty) in self._reserved:
                return False
            if near_crit(fx, fy, pad=2.2 if solid else 1.5):
                return False
            if solid:
                md2 = min_d * min_d
                for sx, sy in solid_pts:
                    if (fx - sx) ** 2 + (fy - sy) ** 2 < md2:
                        return False
                v = rng.randrange(4) if variant is None else variant
                p_obj = self._add_prop(kind, fx, fy, variant=v, scatter=True)
                if p_obj.solid:
                    solid_pts.append((fx, fy))
                return True
            else:
                v = rng.randrange(4) if variant is None else variant
                self._add_prop(kind, fx, fy, variant=v, scatter=True)
                decor_pts.append((fx, fy))
                return True

        # ---- A. West Gauntlet Road (road ty=52..58, tx=28..39) ----
        for tx in (29.2, 31.2, 33.4, 35.6, 37.8, 39.2):
            jx = rng.uniform(-0.22, 0.22)
            jy = rng.uniform(-0.18, 0.18)
            # North edge (top): tall dead trees interwoven with ruin wall/rock
            n_kind = rng.choice(("tree_dead_ash", "tree_dead_ash", "tree_dead", "ruin_wall", "rock"))
            place_edge(n_kind, tx + jx, 51.0 + jy, min_d=1.25)
            # Companion low ash/branch/stump near base
            if rng.random() < 0.72:
                place_edge(rng.choice(("stump_dead", "dead_branch", "ash_tuft")),
                           tx + rng.uniform(-0.6, 0.6), 51.6 + rng.uniform(-0.15, 0.15),
                           solid=False, min_d=0.6)
            # South edge (bottom): lower obstacles for clean visibility & kiting
            s_kind = rng.choice(("log", "rock", "rubble", "bridge_rail", "stump_dead", "bush"))
            s_var = 2 if s_kind == "bush" else None
            place_edge(s_kind, tx + rng.uniform(-0.24, 0.24), 59.5 + rng.uniform(-0.15, 0.2),
                       variant=s_var, min_d=1.2)
            if rng.random() < 0.55:
                place_edge(rng.choice(("ash_tuft", "dead_branch")),
                           tx + rng.uniform(-0.5, 0.5), 60.2 + rng.uniform(-0.1, 0.2),
                           solid=False, min_d=0.6)

        # ---- B. Flanking shortcut blockers north & south of West Gauntlet Road ----
        for (fx, fy, kind) in (
            (30.5, 48.0, "tree_dead_ash"), (33.5, 48.2, "ruin_wall"), (36.5, 48.0, "tree_dead"),
            (31.2, 62.2, "rock"), (34.2, 62.0, "log"), (37.2, 62.4, "tree_dead_ash"),
            (32.0, 61.5, "bush"), (35.5, 49.0, "bush"),
        ):
            v = 2 if kind == "bush" else None
            place_edge(kind, fx + rng.uniform(-0.25, 0.25), fy + rng.uniform(-0.2, 0.2), variant=v, min_d=1.25)

        # ---- C. North & South Reward Branches (tx=48..54) ----
        for ty in (27.5, 30.2, 32.8, 34.8):
            place_edge(rng.choice(("tree_dead_ash", "rock", "ruin_wall", "stump_dead")),
                       47.0 + rng.uniform(-0.2, 0.15), ty + rng.uniform(-0.2, 0.2), min_d=1.25)
            place_edge(rng.choice(("tree_dead_ash", "log", "bridge_rail", "rock")),
                       55.2 + rng.uniform(-0.15, 0.2), ty + rng.uniform(-0.2, 0.2), min_d=1.25)
        for ty in (76.0, 78.6, 81.2, 83.8):
            place_edge(rng.choice(("tree_dead_ash", "rock", "stump_dead", "bridge_rail")),
                       47.0 + rng.uniform(-0.2, 0.15), ty + rng.uniform(-0.2, 0.2), min_d=1.25)
            place_edge(rng.choice(("tree_dead", "rock", "rubble", "bush")),
                       55.2 + rng.uniform(-0.15, 0.2), ty + rng.uniform(-0.2, 0.2),
                       variant=2 if rng.random() < 0.5 else None, min_d=1.25)

        # ---- D. Cloister East Corridor (tx=62..67 and tx=84..91, road ty=52..58) ----
        for tx in (63.2, 65.2, 67.0, 84.8, 86.8, 88.8, 90.6):
            # North edge: taller dead trees & broken walls
            place_edge(rng.choice(("tree_dead_ash", "tree_dead", "ruin_wall", "rock")),
                       tx + rng.uniform(-0.2, 0.2), 51.0 + rng.uniform(-0.18, 0.15), min_d=1.2)
            # South edge: lower debris, logs, fences & stumps
            place_edge(rng.choice(("log", "rock", "rubble", "bridge_rail", "stump_dead")),
                       tx + rng.uniform(-0.2, 0.2), 59.5 + rng.uniform(-0.15, 0.2), min_d=1.2)
            if rng.random() < 0.6:
                place_edge(rng.choice(("ash_tuft", "dead_branch", "bone_shard")),
                           tx + rng.uniform(-0.4, 0.4), 51.7 if rng.random() < 0.5 else 59.9,
                           solid=False, min_d=0.6)

        # ---- E. Flanking grass shortcut blockers around Cloister / Boss approach ----
        for (fx, fy, kind) in (
            (63.8, 48.2, "tree_dead_ash"), (66.4, 48.5, "ruin_wall"),
            (63.8, 62.2, "rock"), (66.4, 62.0, "tree_dead_ash"),
            (85.8, 47.8, "tree_dead_ash"), (89.2, 47.6, "ruin_wall"),
            (85.8, 62.4, "tree_dead"), (89.2, 62.6, "rock"),
        ):
            place_edge(kind, fx + rng.uniform(-0.25, 0.25), fy + rng.uniform(-0.2, 0.2), min_d=1.25)

    def _scatter(self):
        rng = random.Random(MANIAC_SCATTER_SEED)
        excl_roads = self.exclusion.get("roads", set())
        excl_bridges = self.exclusion.get("bridges", set())
        excl_doors = self.exclusion.get("doors", set())

        # Collect all critical coordinates (player, NPC, enemies, boss, interactables, fog gate)
        critical = [(self.player_start[0] / TILE, self.player_start[1] / TILE)]
        for s in self.npc_spawns + self.enemy_spawns + list(self.boss_spawns.values()):
            critical.append((s["tx"], s["ty"]))
        for lst in (self.waystones, self.campfires, self.chests, self.lore_steles):
            for spec in lst:
                critical.append((spec["tx"], spec["ty"]))
        for p in self.pois:
            critical.append((p.x / TILE, p.y / TILE))
        # Explicitly guard boss doorway approach
        for dy in range(51, 60):
            critical.append((92.5, float(dy)))

        # Track solid prop centers for minimum kiting/navigation spacing
        solid_pts = [(p.x / TILE, p.y / TILE) for p in self.props if p.solid and not p.removed]
        decor_pts = []

        def can_place(fx, fy, solid=False, min_tree_dist=1.85, min_decor_dist=0.95):
            tx, ty = int(fx), int(fy)
            if not self._is_grass_tile(tx, ty):
                return False
            if (tx, ty) in self._reserved or (tx, ty) in excl_roads or (tx, ty) in excl_bridges or (tx, ty) in excl_doors:
                return False
            if self._near_actor_or_landmark(fx, fy, critical, pad=3.0 if solid else 2.2):
                return False
            if solid:
                # Keep at least a 1-tile open corridor buffer off every road/dirt/stone edge
                if self._near_non_grass(tx, ty, radius=1):
                    return False
                md2 = min_tree_dist * min_tree_dist
                for sx, sy in solid_pts:
                    if (fx - sx) ** 2 + (fy - sy) ** 2 < md2:
                        return False
            else:
                # Avoid stacking decor straight onto tree trunks
                for sx, sy in solid_pts:
                    if (fx - sx) ** 2 + (fy - sy) ** 2 < 0.65 ** 2:
                        return False
                dd2 = min_decor_dist * min_decor_dist
                for dx, dy in decor_pts:
                    if (fx - dx) ** 2 + (fy - dy) ** 2 < dd2:
                        return False
            return True

        def add_tree(fx, fy):
            v = rng.randrange(4)
            self._add_prop("tree_dead_ash", fx, fy, variant=v, scatter=True)
            solid_pts.append((fx, fy))

        def add_decor(kind, fx, fy, variant=None):
            v = rng.randrange(4) if variant is None else variant % 4
            self._add_prop(kind, fx, fy, variant=v, scatter=True)
            decor_pts.append((fx, fy))

        def place_companion_details(fx, fy, count=1):
            for _ in range(count):
                ang = rng.uniform(0.0, math.tau)
                rad = rng.uniform(0.75, 1.55)
                cx, cy = fx + math.cos(ang) * rad, fy + math.sin(ang) * rad
                if can_place(cx, cy, solid=False, min_decor_dist=0.72):
                    ck = rng.choices(
                        ("ash_tuft", "bone_shard", "dead_branch"),
                        weights=(0.55, 0.30, 0.15),
                        k=1,
                    )[0]
                    add_decor(ck, cx, cy)

        # ---- 0. Curated trail-framing deadwood, debris & shortcut blockers ----
        self._build_trail_barriers(rng, critical, solid_pts, decor_pts)

        # ---- 1. Clustered dead trees (2-4 trees per grove) ----
        # Prioritize border bands & combat fringes first for a claustrophobic dead forest
        tree_count = sum(1 for p in self.props if p.kind in ("tree_dead", "tree_dead_ash", "giant_dead") and not p.removed)
        target_trees = MANIAC_DEAD_TREES_TARGET

        # Build prioritized cluster center candidates
        border_centers = []
        fringe_centers = []
        open_centers = []
        for ty in range(8, MAP_H - 8, 9):
            for tx in range(8, MAP_W - 8, 10):
                jx = tx + rng.uniform(-2.0, 2.0)
                jy = ty + rng.uniform(-2.0, 2.0)
                itx, ity = int(jx), int(jy)
                if not self._is_grass_tile(itx, ity) or (itx, ity) in self._reserved:
                    continue
                if self._in_combat_fringe(itx, ity):
                    fringe_centers.append((jx, jy))
                elif self._in_border_band(itx, ity):
                    border_centers.append((jx, jy))
                else:
                    open_centers.append((jx, jy))

        rng.shuffle(fringe_centers)
        rng.shuffle(border_centers)
        rng.shuffle(open_centers)

        # Interleave heavily in favor of combat fringes and map borders
        cluster_anchors = []
        fi = bi = oi = 0
        while tree_count < target_trees and (fi < len(fringe_centers) or bi < len(border_centers) or oi < len(open_centers)):
            for pool, idx_name in ((fringe_centers, "f"), (border_centers, "b"), (open_centers, "o")):
                pass
            if fi < len(fringe_centers):
                cluster_anchors.append((fringe_centers[fi], 3, 4))
                fi += 1
            if bi < len(border_centers):
                cluster_anchors.append((border_centers[bi], 2, 4))
                bi += 1
            if fi < len(fringe_centers):
                cluster_anchors.append((fringe_centers[fi], 2, 4))
                fi += 1
            if oi < len(open_centers):
                cluster_anchors.append((open_centers[oi], 2, 3))
                oi += 1

        for (ax, ay), c_min, c_max in cluster_anchors:
            if tree_count >= target_trees:
                break
            if not can_place(ax, ay, solid=True, min_tree_dist=2.4):
                continue
            cluster_size = rng.randint(c_min, c_max)
            placed_in_cluster = []
            # Anchor tree
            add_tree(ax, ay)
            placed_in_cluster.append((ax, ay))
            tree_count += 1
            # Satellite trees forming a natural 2-4 dead-tree clump
            for _ in range(cluster_size * 5):
                if len(placed_in_cluster) >= cluster_size or tree_count >= target_trees:
                    break
                ang = rng.uniform(0.0, math.tau)
                rad = rng.uniform(1.9, 3.6)
                nx, ny = ax + math.cos(ang) * rad, ay + math.sin(ang) * rad
                if can_place(nx, ny, solid=True, min_tree_dist=1.9):
                    add_tree(nx, ny)
                    placed_in_cluster.append((nx, ny))
                    tree_count += 1
            # Grounding details around the dead tree cluster
            for tx_, ty_ in placed_in_cluster[:2]:
                if rng.random() < 0.72:
                    ang = rng.uniform(0.0, math.tau)
                    rad = rng.uniform(1.0, 1.8)
                    dx, dy = tx_ + math.cos(ang) * rad, ty_ + math.sin(ang) * rad
                    if can_place(dx, dy, solid=False, min_decor_dist=0.85):
                        dk = rng.choices(("stump_dead", "dead_branch", "ash_tuft"), weights=(0.35, 0.35, 0.30), k=1)[0]
                        add_decor(dk, dx, dy)

        # ---- 2. Scattered rocks (kept sparse, non-blocking off paths) ----
        for ty in range(9, MAP_H - 9, 10):
            for tx in range(9, MAP_W - 9, 12):
                fx = tx + rng.uniform(0.2, 0.9)
                fy = ty + rng.uniform(0.2, 0.9)
                if rng.random() < 0.28 and can_place(fx, fy, solid=True, min_tree_dist=2.2):
                    self._add_prop("rock", fx, fy, variant=rng.randrange(3), scatter=True)
                    solid_pts.append((fx, fy))

        # ---- 3. Bone fields & wasteland storytelling details (non-solid) ----
        # First pass: dense atmospheric bones near elite yard & boss sanctuary entrance trails
        for ty in range(38, 72, 3):
            for tx in range(56, 95, 3):
                if not self._in_elite_or_boss_trail(tx, ty):
                    continue
                fx = tx + rng.uniform(0.15, 0.9)
                fy = ty + rng.uniform(0.15, 0.9)
                if not can_place(fx, fy, solid=False, min_decor_dist=1.0):
                    continue
                # Higher weight for skulls, ribcages & bone piles along the grim approach
                roll = rng.random()
                if roll < 0.42:
                    kind = rng.choices(
                        ("bone_pile", "skull", "ribcage", "bone_shard"),
                        weights=(0.28, 0.22, 0.22, 0.28),
                        k=1,
                    )[0]
                    add_decor(kind, fx, fy)
                    if kind in ("bone_pile", "ribcage"):
                        place_companion_details(fx, fy, count=2)
                elif roll < 0.58:
                    kind = rng.choices(("ash_tuft", "stump_dead", "dead_branch"), weights=(0.50, 0.22, 0.28), k=1)[0]
                    add_decor(kind, fx, fy)

        # Second pass: natural sparse wasteland scatter across all remaining grass tiles
        for ty in range(7, MAP_H - 7, 5):
            for tx in range(7, MAP_W - 7, 6):
                fx = tx + rng.uniform(0.1, 0.9)
                fy = ty + rng.uniform(0.1, 0.9)
                if not can_place(fx, fy, solid=False, min_decor_dist=1.25):
                    continue
                is_fringe = self._in_combat_fringe(tx, ty)
                chance = 0.48 if is_fringe else 0.28
                if rng.random() > chance:
                    continue
                kind = rng.choices(
                    ("bone_pile", "skull", "ribcage", "bone_shard", "stump_dead", "dead_branch", "ash_tuft"),
                    weights=(0.14, 0.12, 0.11, 0.22, 0.11, 0.12, 0.18),
                    k=1,
                )[0]
                add_decor(kind, fx, fy)
                if kind in ("bone_pile", "ribcage") and rng.random() < 0.8:
                    place_companion_details(fx, fy, count=rng.randint(1, 2))

        self._rebuild_colliders()
        self._prewarm_maniac_cache()

    def _build_data(self):
        T = TILE
        self.player_start = (19.0 * T, 55.5 * T)
        self.npc_spawns = [
            dict(id="maniac_herald", name="Ash Herald", kind="east_elder", role="maniac_herald",
                 tx=16.5, ty=53.5, dir=DIR_RIGHT, patrol_r=0.0),
        ]
        self.enemy_spawns = [
            # Gauntlet pack 1
            dict(id="m_skel_1", kind="skeleton", tx=36.0, ty=54.0, zone=Z_COURTYARD),
            dict(id="m_skel_2", kind="skeleton", tx=45.0, ty=51.0, zone=Z_COURTYARD),
            dict(id="m_arch_1", kind="archer", tx=52.0, ty=58.0, zone=Z_COURTYARD),
            dict(id="m_brute_1", kind="brute", tx=56.0, ty=53.0, zone=Z_COURTYARD),
            # North & South optional reward packs
            dict(id="m_slime_n", kind="slime", tx=51.0, ty=24.0, zone=Z_FOREST),
            dict(id="m_skel_n", kind="skeleton", tx=52.5, ty=20.0, zone=Z_FOREST),
            dict(id="m_cast_s", kind="caster", tx=51.0, ty=88.0, zone=Z_WILDS),
            # Cloister elite pack
            dict(id="m_skel_3", kind="skeleton", tx=72.0, ty=50.0, zone=Z_CLOISTER),
            dict(id="m_brute_2", kind="brute", tx=77.0, ty=59.0, zone=Z_CLOISTER),
            dict(id="m_arch_2", kind="archer", tx=81.0, ty=52.0, zone=Z_CLOISTER),
        ]
        # Must be a dict keyed by boss key (matching engine.py::_spawn_entities & WorldMap)
        self.boss_spawns = {
            "hollow_king": dict(id="hollow_king", kind="champion_gundyr", name="Champion Gundyr", tx=104.5, ty=55.0, zone=Z_SANCTUARY),
        }
        self.waystones = [
            dict(id="ws_maniac_start", name="Ashen Altar", tx=19.0, ty=51.0, zone=Z_VILLAGE, unlocked=True),
            dict(id="ws_maniac_mid", name="Trial Cloister", tx=74.0, ty=46.0, zone=Z_CLOISTER, unlocked=False),
        ]
        self.campfires = [
            dict(id="cf_maniac_start", name="Trial Ember", tx=21.5, ty=55.0, zone=Z_VILLAGE),
            dict(id="cf_maniac_preboss", name="Sanctuary Ember", tx=86.5, ty=55.0, zone=Z_CLOISTER),
        ]
        self.shrines = []
        self.chests = [
            dict(id="mc_north", name="Trial Reliquary", tx=51.0, ty=19.0, zone=Z_FOREST,
                 loot=[("potion_hp", 2), ("elixir", 1)]),
            dict(id="mc_south", name="Ashen Cache", tx=51.0, ty=91.0, zone=Z_WILDS,
                 loot=[("potion_hp", 2), ("potion_stamina", 2)]),
        ]
        self.relics = {}
        self.gates = [
            dict(id="maniac_boss_fog", name="Sanctuary Fog Gate", x=93.5 * T, y=55.0 * T,
                 rect=pygame.Rect(93 * T, 53 * T, T, 5 * T), zone=Z_SANCTUARY,
                 fog=True, boss="hollow_king", always_unlocked_entry=True),
        ]
        self.pois = [
            POI("maniac_altar", "Ashen Altar", "village", 19.0 * T, 55.0 * T, Z_VILLAGE),
            POI("maniac_yard", "Trial Yard", "ruin", 51.0 * T, 55.0 * T, Z_COURTYARD),
            POI("maniac_north", "Northern Shrine", "forest", 51.0 * T, 20.0 * T, Z_FOREST),
            POI("maniac_south", "Southern Cache", "secret", 51.0 * T, 90.0 * T, Z_WILDS),
            POI("maniac_cloister", "Trial Cloister", "ruin", 76.0 * T, 55.0 * T, Z_CLOISTER),
            POI("maniac_sanctuary", "Maniac Sanctuary", "sanctuary", 102.5 * T, 55.0 * T, Z_SANCTUARY),
        ]
        self.lore_steles = [
            dict(id="maniac_stele", name="Oath of the Blunt Blade", tx=22.5, ty=53.5, zone=Z_VILLAGE,
                 lines=[
                     "One rusted blunt blade. No Q/E skills. Every foe strikes with double-lethal force.",
                     "Parry with RMB, dash with Space, and endure until Champion Gundyr, the Unbroken Judge, falls.",
                     "Fallen sentinel of the ashen sanctum, he tests every challenger for the Ashen Judge's Signet.",
                 ]),
        ]
        # Reserve spawn/entity tiles so _scatter never places rocks/trees on actors
        self._reserve(self.player_start[0] / TILE - 1.2, self.player_start[1] / TILE - 1.2,
                      self.player_start[0] / TILE + 1.2, self.player_start[1] / TILE + 1.2)
        for s in self.enemy_spawns + self.npc_spawns + list(self.boss_spawns.values()):
            self._reserve(s["tx"] - 0.9, s["ty"] - 0.9, s["tx"] + 0.9, s["ty"] + 0.9)
        for p in self.pois:
            self._reserve(p.x / TILE - 0.9, p.y / TILE - 0.9, p.x / TILE + 0.9, p.y / TILE + 0.9)
        for lst in (self.waystones, self.campfires, self.chests):
            for spec in lst:
                self._reserve(spec["tx"] - 1.2, spec["ty"] - 1.2, spec["tx"] + 1.2, spec["ty"] + 1.2)
