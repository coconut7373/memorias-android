"""Memorias - Map 2: Mirewood (native WorldMap subclass).

Reuses 100% of the original Memorias UI, HUD, minimap, combat, Parry, Dash, Skills,
Inventory, Shop, Blacksmith, Lighting (Off/Basic/Soft), particles, and Save/Load.
Only accessible via the Mirewood Portal behind Vael's throne (tx=107.5, ty=51.0)
after defeating Vael, the Hollow King.
"""
import math
import random
import pygame

from sprites import (
    TILE, MAP_W, MAP_H,
    DIR_DOWN, DIR_LEFT, DIR_RIGHT, DIR_UP,
    T_DEEP, T_WATER, T_SHALLOW, T_GRASS, T_GRASS_D, T_FOREST,
    T_DIRT, T_ROAD, T_STONE, T_STONE_MOSS, T_STONE_CRACK,
    T_WOOD, T_SAND, T_CAVE, T_CRYSTAL,
)
from world_map import (
    WorldMap, POI,
    Z_VILLAGE, Z_FOREST, Z_RIVER, Z_COURTYARD, Z_CLOISTER,
    Z_LIBRARY, Z_CAVERN, Z_SECRET, Z_SANCTUARY, Z_WILDS,
)

# Position behind Vael's throne in Map 1 Grand Sanctuary
PORTAL_CITADEL_TILE = (107.5, 51.0)
PORTAL_MIRE_RETURN_TILE = (16.5, 44.0)

# Soft teal/amber palette lights (gentle, never harsh white glare)
LIGHT_MIRE_LANTERN = (152, (124, 224, 186))
LIGHT_MIRE_TORCH = (168, (238, 178, 108))
LIGHT_MIRE_CRYSTAL = (138, (112, 214, 198))


class MirewoodWorld(WorldMap):
    """Distinct 120x118 swamp, mossy boardwalk & ancient sanctuary realm
    built natively on top of Memorias's WorldMap engine."""

    def _zone_of(self, tx, ty):
        # West: Arrival Refuge (Z_VILLAGE)
        # North: Fungal Canopy (Z_FOREST)
        # Center: Mirror Marsh & Boardwalks (Z_RIVER)
        # East-North: Mossy Reliquary (Z_COURTYARD)
        # South: Sunken Grotto (Z_SECRET)
        # Far East: Wyrm's Hollow Sanctuary (Z_SANCTUARY)
        if 8 <= tx <= 28 and 32 <= ty <= 56:
            return Z_VILLAGE
        if 40 <= tx <= 64 and 66 <= ty <= 82:
            return Z_SECRET
        if 88 <= tx <= 114 and 30 <= ty <= 60:
            return Z_SANCTUARY
        if 56 <= tx <= 82 and 12 <= ty <= 34:
            return Z_COURTYARD
        if 34 <= tx <= 74 and 34 <= ty <= 58:
            return Z_RIVER
        if 12 <= tx <= 54 and 10 <= ty <= 32:
            return Z_FOREST
        return Z_WILDS

    def _design(self):
        # Fill base with cool moss-green swamp grass & layered dark foliage patches
        self._fill(0, 0, MAP_W - 1, MAP_H - 1, T_GRASS_D)
        rng = random.Random(4207)
        for _ in range(135):
            cx = rng.randint(5, MAP_W - 6)
            cy = rng.randint(5, MAP_H - 6)
            rx = rng.randint(3, 10)
            ry = rng.randint(3, 7)
            self._ellipse(cx, cy, rx, ry, rng.choice((T_FOREST, T_GRASS, T_GRASS_D, T_FOREST)))

        # Central Mirror Marsh water basin (winding dark river & branching pools)
        self._ellipse(54, 46, 19, 11, T_SHALLOW, only=(T_GRASS_D, T_GRASS, T_FOREST))
        self._ellipse(54, 46, 16, 9, T_WATER)
        self._ellipse(54, 46, 11, 6, T_DEEP)
        # Branching bog pools adding visual depth & breaking up large flat areas
        self._ellipse(40, 26, 8, 5, T_SHALLOW, only=(T_GRASS_D, T_GRASS, T_FOREST))
        self._ellipse(40, 26, 6, 4, T_WATER)
        self._ellipse(74, 62, 10, 6, T_SHALLOW, only=(T_GRASS_D, T_GRASS, T_FOREST))
        self._ellipse(74, 62, 7, 4, T_WATER)
        self._ellipse(24, 68, 8, 5, T_SHALLOW)
        self._ellipse(62, 34, 6, 3, T_SHALLOW, only=(T_GRASS_D, T_GRASS))
        self._ellipse(42, 58, 7, 4, T_SHALLOW, only=(T_GRASS_D, T_GRASS))

        # Wet mud / sand shoreline rim for clear water-to-land elevation lip
        for ty in range(3, MAP_H - 3):
            for tx in range(3, MAP_W - 3):
                if self.grid[ty][tx] in (T_GRASS_D, T_GRASS, T_FOREST):
                    for ox, oy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                        if self.grid[ty + oy][tx + ox] in (T_SHALLOW, T_WATER):
                            if rng.random() < 0.62:
                                self.grid[ty][tx] = T_DIRT
                            break

        # Borders of deep water / void swamp
        self._fill(0, 0, MAP_W - 1, 2, T_DEEP)
        self._fill(0, MAP_H - 3, MAP_W - 1, MAP_H - 1, T_DEEP)
        self._fill(0, 0, 2, MAP_H - 1, T_DEEP)
        self._fill(MAP_W - 3, 0, MAP_W - 1, MAP_H - 1, T_DEEP)

        # West: Grand Arrival Refuge dais (stone terrace + mossy rim)
        self._ellipse(18, 44, 9, 9, T_STONE_MOSS)
        self._ellipse(18, 44, 6, 6, T_STONE_CRACK)
        self._ellipse(18, 44, 4, 4, T_STONE)

        # Winding wooden boardwalks & dirt trails linking every landmark
        self._stroke([(18, 44), (30, 44), (44, 46), (54, 46), (68, 46), (82, 46), (92, 46)], 1.75, T_WOOD)
        self._stroke([(30, 44), (32, 24), (46, 22), (62, 22), (69, 22)], 1.65, T_DIRT)
        self._stroke([(69, 22), (76, 34), (82, 46)], 1.55, T_DIRT)
        self._stroke([(54, 46), (52, 62), (52, 72)], 1.45, T_WOOD)
        self._stroke([(26, 44), (34, 62), (52, 72)], 1.25, T_DIRT)

        # North-East: Mossy Reliquary Courtyard (cracked stone motif & mossy border)
        self._fill(57, 13, 81, 31, T_STONE_MOSS)
        self._fill(60, 16, 78, 28, T_STONE_CRACK)
        self._ellipse(69, 22, 6.5, 4.5, T_STONE)
        self._ellipse(69, 22, 2.2, 1.8, T_STONE_MOSS)

        # South: Hidden Sunken Grotto (crystal accents)
        self._ellipse(52, 74, 10, 6, T_CAVE)
        self._ellipse(52, 74, 5, 3, T_CRYSTAL)

        # Far East: Wyrm's Hollow Boss Sanctuary — Artorias, Abysswalker (stone dais + rune ring)
        self._ellipse(101, 45, 11.5, 11.5, T_STONE_MOSS)
        self._ellipse(101, 45, 8.5, 8.5, T_STONE_CRACK)
        self._ellipse(101, 45, 4.5, 4.5, T_STONE)
        self._ellipse(101, 45, 2.8, 2.8, T_CRYSTAL)

        # Reserve main corridors so scattered props never block paths
        self._reserve(13, 39, 25, 49)
        self._reserve(24, 42, 92, 49)
        self._reserve(63, 17, 75, 27)
        self._reserve(48, 70, 56, 78)
        self._reserve(94, 38, 108, 52)
        self._reserve_poly([(30, 44), (32, 24), (46, 22), (62, 22), (69, 22)], 1.6)
        self._reserve_poly([(54, 46), (52, 62), (52, 72)], 1.5)

    def _structures(self):
        add = self._add_prop

        # Grand Mirewood Arrival Gate (brazier torches + arch + flanking lanterns)
        add("arch", 25.0, 44.5)
        add("brazier", 14.5, 41.5, light=LIGHT_MIRE_TORCH)
        add("brazier", 14.5, 47.5, light=LIGHT_MIRE_TORCH)
        add("statue", 13.5, 44.5, variant=1)

        # Guiding lantern posts (using valid PROP_NAME "lantern_post")
        for (lx, ly) in [
            (20, 41), (20, 47), (28, 42), (38, 43.8), (48, 43.8), (60, 43.8), (72, 43.8),
            (84, 43), (84, 49), (60, 16), (78, 16), (60, 28), (78, 28),
            (94, 39), (94, 51), (108, 39), (108, 51), (48, 71), (56, 71),
        ]:
            add("lantern_post", lx, ly, light=LIGHT_MIRE_LANTERN)

        # Boardwalk pilings / bridge rails along Mirror Marsh causeway
        for bx in (40, 44, 48, 52, 56, 60, 64, 68):
            add("bridge_rail", bx, 43.9, variant=1)
            add("bridge_rail", bx, 48.1, variant=1)

        # Ruined arches & storytelling stone markers at intersections
        for (ax, ay) in [(30, 44), (86, 46), (69, 14)]:
            add("arch", ax, ay)
        for (px, py) in [
            (62, 19), (76, 19), (62, 25), (76, 25),
            # Wyrm's Hollow avenue leading the eye to the boss arena
            (88, 42.5), (88, 48.5), (92, 41.5), (92, 49.5),
            (96, 40), (106, 40), (96, 50), (106, 50),
        ]:
            add("pillar", px, py, variant=1)
        # Decorative variant=0 obelisks removed so they are not mistaken for interactive LoreSteles.
        for (rx, ry) in [(64, 21), (74, 24), (94, 42), (98, 48)]:
            add("rubble", rx, ry, variant=1)

        # Crystal clusters in the Sunken Grotto & Wyrm's Hollow
        for (cx, cy) in [(49, 75), (55, 75), (99, 43), (103, 43), (101, 49)]:
            add("crystal_cluster", cx, cy, light=LIGHT_MIRE_CRYSTAL)
        add("crystal_big", 52, 76.5, light=LIGHT_MIRE_CRYSTAL)

        # Natural biome clusters: reeds, gnarled logs, ferns, glowing mushrooms
        for (rx, ry) in [
            (37, 41), (42, 39), (46, 52), (59, 53), (64, 51), (71, 58),
            (36, 28), (44, 29), (20, 66), (27, 71),
        ]:
            add("reeds", rx, ry, variant=(int(rx) + int(ry)) & 3)
        for (mx, my) in [
            (28, 22), (35, 18), (45, 25), (51, 20), (49, 71), (55, 70),
        ]:
            add("mushroom_giant", mx, my, variant=int(mx) & 1)
        for (fx, fy) in [(26, 32), (38, 32), (58, 32), (79, 36), (34, 58)]:
            add("fern", fx, fy, variant=int(fx) & 3)
        for (gx, gy) in [(24, 34), (48, 28), (74, 38), (38, 62)]:
            add("log", gx, gy, variant=int(gx) & 2)

        # Tall canopy clusters (smooth canopy fade when Ari walks behind them)
        for (tx, ty, kind, v) in [
            (15, 36, "tree_willow", 0), (22, 36, "tree_willow", 1),
            (14, 52, "tree_willow", 2), (24, 52, "tree_oak", 1),
            (26, 18, "tree_willow", 0), (36, 14, "tree_oak", 2),
            (46, 14, "tree_willow", 1), (54, 18, "tree_dead", 0),
            (72, 36, "tree_willow", 2), (82, 36, "tree_oak", 0),
            (86, 54, "tree_willow", 1), (92, 56, "tree_dead", 1),
        ]:
            add(kind, tx, ty, variant=v)

        # Curated Mirewood trail framing (ancient trunks, mossy boulders, thick bushes & ferns)
        self._add_mirewood_guidance()

    def _add_mirewood_guidance(self):
        """Frame Mirewood dirt trails & causeway approaches with ancient trees, mossy boulders
        and thick undergrowth without obstructing boardwalks, secret grotto, or boss arenas."""
        add = self._add_prop
        rng = random.Random(20261228)
        placed = [(p.x / TILE, p.y / TILE) for p in self.props if p.solid and not p.removed]
        critical = [(self.player_start[0] / TILE, self.player_start[1] / TILE)]
        for s in self.npc_spawns + self.enemy_spawns + list(self.boss_spawns.values()):
            critical.append((s["tx"], s["ty"]))
        for lst in (self.waystones, self.campfires, self.shrines, self.chests):
            for spec in lst:
                critical.append((spec["tx"], spec["ty"]))

        def ok(fx, fy, solid=True, min_d=1.35):
            tx, ty = int(fx), int(fy)
            if not (4 <= tx < MAP_W - 4 and 4 <= ty < MAP_H - 4):
                return False
            if self.grid[ty][tx] in (T_DEEP, T_WATER, T_WOOD, T_CRYSTAL):
                return False
            if (tx, ty) in self._reserved:
                return False
            for ax, ay in critical:
                if (fx - ax) ** 2 + (fy - ay) ** 2 < (2.4 if solid else 1.5) ** 2:
                    return False
            if solid:
                md2 = min_d * min_d
                for sx, sy in placed:
                    if (fx - sx) ** 2 + (fy - sy) ** 2 < md2:
                        return False
            return True

        def try_add(kind, fx, fy, variant=None, min_d=1.35):
            is_solid = kind not in ("bush", "fern", "reeds")
            if ok(fx, fy, solid=is_solid, min_d=min_d):
                v = rng.randrange(3) if variant is None else variant
                p_obj = add(kind, fx, fy, variant=v)
                if p_obj.solid:
                    placed.append((fx, fy))
                return True
            return False

        # 1. Arrival Refuge -> Northern Fungal Canopy trail ((30,44)->(32,24)->(46,22))
        for (fx, fy, kind) in (
            (28.0, 39.0, "tree_willow"), (34.2, 39.5, "bush"),
            (28.2, 34.0, "rock"), (34.4, 34.2, "fern"),
            (28.5, 29.5, "tree_oak"), (35.0, 29.5, "rock"),
            (37.5, 19.2, "tree_willow"), (41.5, 18.8, "log"),
            (46.5, 18.4, "tree_oak"), (51.5, 18.8, "rock"),
            (38.0, 25.0, "bush"), (44.0, 25.4, "fern"),
        ):
            try_add(kind, fx + rng.uniform(-0.2, 0.2), fy + rng.uniform(-0.2, 0.2), min_d=1.45)

        # 2. West & East Mirror Marsh approaches (low props on south edges for clean view)
        for (fx, fy, kind) in (
            (27.5, 41.0, "tree_willow"), (33.5, 41.0, "bush"),
            (36.0, 41.2, "rock"), (33.5, 48.2, "fern"),
            (36.5, 48.4, "bush"), (74.5, 41.0, "tree_oak"),
            (79.0, 41.0, "rock"), (74.5, 49.4, "bush"),
            (79.0, 49.6, "fern"), (81.5, 50.0, "log"),
        ):
            try_add(kind, fx + rng.uniform(-0.18, 0.18), fy + rng.uniform(-0.18, 0.18), min_d=1.35)

        # 3. Southern Sunken Grotto approach ((26,44)->(34,62)->(52,72))
        for (fx, fy, kind) in (
            (25.2, 51.0, "rock"), (30.5, 52.0, "fern"),
            (27.8, 56.5, "bush"), (33.2, 57.5, "log"),
            (31.5, 64.5, "tree_willow"), (39.5, 64.2, "bush"),
            (43.5, 68.5, "fern"), (46.5, 72.5, "rock"),
        ):
            try_add(kind, fx + rng.uniform(-0.2, 0.2), fy + rng.uniform(-0.2, 0.2), min_d=1.35)

        # Storytelling abandoned mossy swamp architecture vignettes (variant=1 -> Mirewood stone)
        for v_kind, vx, vy in (
            ("abandoned_hut", 18.0, 26.0),
            ("mossy_fountain", 42.0, 13.0),
            ("collapsed_arch", 84.0, 22.0),
            ("crypt_ruin", 28.0, 74.0),
            ("fallen_statue", 78.0, 72.0),
            ("broken_wall_corner", 96.0, 26.0),
            ("dry_well", 14.0, 62.0),
        ):
            if try_add(v_kind, vx, vy, variant=1, min_d=2.2):
                for ox, oy, sk in ((-1.4, 0.8, "rubble"), (1.5, 0.6, "fern"), (-1.0, -1.1, "tree_willow")):
                    try_add(sk, vx + ox, vy + oy, variant=1, min_d=1.2)

        # Dense swamp forest fill (78-84% coverage, min_d 1.15-1.25) with giant ancient trees
        swamp_pool = (
            "tree_willow", "tree_willow", "tree_oak", "tree_dead",
            "giant_willow", "giant_dead", "mushroom_giant", "rock", "bush",
        )
        for ty_f in range(6, MAP_H - 6):
            for tx_f in range(6, MAP_W - 6):
                if rng.random() > 0.80:
                    continue
                fx = tx_f + rng.uniform(0.18, 0.82)
                fy = ty_f + rng.uniform(0.18, 0.82)
                if 91 <= fx <= 112 and 36 <= fy <= 56:
                    continue  # keep Wyrm's Hollow boss arena clean
                if 46 <= fx <= 58 and 68 <= fy <= 80:
                    continue  # keep Sunken Grotto secret entrance clean
                if 57 <= fx <= 81 and 13 <= fy <= 31:
                    continue  # keep Mossy Reliquary courtyard clean
                k = rng.choice(swamp_pool)
                md = 1.25 if k.startswith("giant_") else 1.15
                try_add(k, fx, fy, variant=1, min_d=md)

    def _build_data(self):
        T = TILE
        self.player_start = (18.5 * T, 44.5 * T)
        self.npc_spawns = [
            dict(id="mire_sage", name="Vesper the Marsh Sage", kind="elder", role="elder", tx=16.0, ty=41.5, dir=DIR_RIGHT),
            dict(id="mire_smith", name="Dorn (Outpost)", kind="blacksmith", role="blacksmith", tx=22.0, ty=41.8, dir=DIR_DOWN),
            dict(id="mire_shop", name="Ilya (Outpost)", kind="merchant", role="merchant", tx=22.0, ty=47.2, dir=DIR_UP),
        ]
        # Mirewood enemy variants matching Map 1 artstyle with mossy/teal palettes
        self.enemy_spawns = [
            # Fungal Canopy (North)
            dict(id="m_slime_1", kind="mire_slime", tx=26.0, ty=26.0, zone=Z_FOREST),
            dict(id="m_slime_2", kind="mire_slime", tx=34.0, ty=20.0, zone=Z_FOREST),
            dict(id="m_skel_1", kind="bog_skeleton", tx=42.0, ty=22.0, zone=Z_FOREST),
            dict(id="m_arch_1", kind="marsh_archer", tx=48.0, ty=20.0, zone=Z_FOREST),
            dict(id="m_caster_1", kind="marsh_caster", tx=52.0, ty=25.0, zone=Z_FOREST),
            # Mirror Marsh (Center)
            dict(id="m_slime_3", kind="mire_slime", tx=44.0, ty=46.0, zone=Z_RIVER),
            dict(id="m_skel_2", kind="bog_skeleton", tx=62.0, ty=46.0, zone=Z_RIVER),
            dict(id="m_arch_2", kind="marsh_archer", tx=72.0, ty=42.0, zone=Z_RIVER),
            dict(id="m_brute_1", kind="mire_brute", tx=76.0, ty=48.0, zone=Z_RIVER),
            # Mossy Reliquary (NE)
            dict(id="m_skel_3", kind="bog_skeleton", tx=64.0, ty=22.0, zone=Z_COURTYARD),
            dict(id="m_caster_2", kind="marsh_caster", tx=72.0, ty=19.0, zone=Z_COURTYARD),
            dict(id="m_brute_2", kind="mire_brute", tx=74.0, ty=25.0, zone=Z_COURTYARD),
            # Sunken Grotto (South)
            dict(id="m_slime_4", kind="mire_slime", tx=48.0, ty=73.0, zone=Z_SECRET),
            dict(id="m_caster_3", kind="marsh_caster", tx=56.0, ty=74.0, zone=Z_SECRET),
            # Wyrm's Hollow guards
            dict(id="m_skel_4", kind="bog_skeleton", tx=94.0, ty=44.0, zone=Z_SANCTUARY),
            dict(id="m_arch_3", kind="marsh_archer", tx=98.0, ty=38.0, zone=Z_SANCTUARY),
            dict(id="m_caster_4", kind="marsh_caster", tx=98.0, ty=52.0, zone=Z_SANCTUARY),
        ]
        self.boss_spawns = {
            "warden": dict(id="mire_warden", kind="mossbound_oathkeeper", name="Mossbound Oathkeeper", tx=69.0, ty=22.0, zone=Z_COURTYARD),
            "hollow_king": dict(id="mire_wyrm", kind="artorias", name="Artorias", tx=102.0, ty=45.0, zone=Z_SANCTUARY),
        }
        self.waystones = [
            dict(id="mire_entry", name="Mirewood Gate", tx=16.5, ty=44.0, zone=Z_VILLAGE),
            dict(id="mire_sanctum", name="Wyrm's Threshold", tx=87.5, ty=45.5, zone=Z_SANCTUARY),
        ]
        self.campfires = [
            dict(id="mire_camp", name="Mirewood Hearth", tx=19.5, ty=44.5, zone=Z_VILLAGE),
            dict(id="mire_camp_threshold", name="Threshold Hearth", tx=89.5, ty=47.2, zone=Z_SANCTUARY),
        ]
        self.shrines = [
            dict(id="mire_shrine", name="Shrine of the Bog", tx=84.5, ty=47.5, zone=Z_SANCTUARY),
        ]
        self.chests = [
            dict(id="mire_chest_secret", tx=52.0, ty=74.0, zone=Z_SECRET,
                 loot=[("elixir", 1), ("iron", 4), ("potion_hp", 2)]),
            dict(id="mire_chest_court", tx=76.5, ty=16.5, zone=Z_COURTYARD,
                 loot=[("iron", 3), ("potion_mp", 2)]),
        ]
        self.relics = {}
        self.lore_steles = []
        self.gates = []
        self.pois = [
            POI("mire_refuge", "Mirewood Refuge", "village", 18.5 * T, 44.0 * T, Z_VILLAGE),
            POI("mire_marsh", "Mirror Marsh", "river", 54.0 * T, 46.0 * T, Z_RIVER),
            POI("mire_reliquary", "Mossy Reliquary", "courtyard", 69.0 * T, 22.0 * T, Z_COURTYARD),
            POI("mire_grotto", "Sunken Grotto", "secret", 52.0 * T, 74.0 * T, Z_SECRET),
            POI("mire_sanctuary", "Wyrm's Hollow", "sanctuary", 101.0 * T, 45.0 * T, Z_SANCTUARY),
        ]

        # Keep scattered props clear of spawn feet, interactables, and POIs
        self._reserve(self.player_start[0] / TILE - 1.2, self.player_start[1] / TILE - 1.2,
                      self.player_start[0] / TILE + 1.2, self.player_start[1] / TILE + 1.2)
        for s in self.enemy_spawns + self.npc_spawns + list(self.boss_spawns.values()):
            self._reserve(s["tx"] - 0.9, s["ty"] - 0.9, s["tx"] + 0.9, s["ty"] + 0.9)
        for p in self.pois:
            self._reserve(p.x / TILE - 0.9, p.y / TILE - 0.9, p.x / TILE + 0.9, p.y / TILE + 0.9)
        for lst, kind in ((self.waystones, "waystone"), (self.campfires, "campfire"),
                          (self.shrines, "shrine"), (self.chests, "chest")):
            for spec in lst:
                self._reserve(spec["tx"] - 1.2, spec["ty"] - 1.2, spec["tx"] + 1.2, spec["ty"] + 1.2)
