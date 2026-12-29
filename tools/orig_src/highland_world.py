"""Memorias — Highland Crossing & Fortress Keep (native WorldMap subclass).

Accessible ONLY in Story, Normal, and Heroic difficulties (never Maniac)
via the stone trail leading north from Citadel tile (20, 10).

Layout (120x118 native grid, TILE=32):
- West (tx 4..39): Open Area Battlefield with 15 Blue vs 15 Red Spear Knights,
  3x dense dead horses, scattered blue/red helmets, broken spears, armor debris
  and animated war banners (100% preserved).
- Center Bridge (tx 38..49, ty 55..61): Long fortified stone bridge over deep moat.
- East Island (tx 47..114, ty 11..107):
    * West Courtyard outside the gate (tx 49..62): Mini-Boss Houseless Knight Nolan arena
      + Campfire. Defeat Nolan to claim the Fortress Keypass.
    * Thick Impassable Fortress Walls (tx 63..112, ty 14..104) with watchtowers
      and locked West Gate (fortress_gate).
    * Dense Medieval Fortress Interior (tx 66..109, ty 17..101):
        - Grand Keep Hall (North, behind the waterfall)
        - Central Waterfall Plaza with concentric stone rings, knight statue,
          notice board, stone well, 6 colorful shop stalls w/ woven carpets,
          planters, benches, lanterns & fluttering pennants
        - NW Gothic Cathedral Courtyard with low stone walls, stone arch,
          hedges, flowers, knight memorial & hidden alley chest
        - SW Training Camp & Stone Barracks with fenced sparring yard,
          weapon racks, targets, dummies, tents & 2 sparring soldier pairs
        - SE Blacksmith Forge & Ore/Timber Warehouse with armor stand,
          coal/ore pile, iron sign & warm lighting
        - North & South Parallel Townhouse Quarters + Fortress Inn
          with cobblestone alleys & hidden alley chest
"""
import math
import random
import pygame

from sprites import (
    TILE, MAP_W, MAP_H, CHUNK_TILES, CHUNK_PX,
    DIR_DOWN, DIR_LEFT, DIR_RIGHT, DIR_UP,
    T_DEEP, T_WATER, T_SHALLOW, T_GRASS, T_GRASS_D, T_FOREST,
    T_DIRT, T_ROAD, T_STONE, T_STONE_MOSS, T_STONE_CRACK,
    T_WOOD, T_SAND, T_VOID,
)
from world_map import (
    WorldMap, POI,
    Z_VILLAGE, Z_FOREST, Z_RIVER, Z_COURTYARD, Z_CLOISTER,
    Z_SANCTUARY, Z_WILDS,
)

# Entrance / return anchors
PORTAL_CITADEL_HIGHLAND_TILE = (33.5, 5.2)
PORTAL_HIGHLAND_RETURN_TILE = (16.5, 103.5)
PORTAL_CITADEL_SE_SHORTCUT_TILE = (156.5, 8.2)
PORTAL_HIGHLAND_SE_SHORTCUT_TILE = (111.5, 110.5)

# Key landmarks (tile coordinates)
BATTLEFIELD_CENTER_TILE = (22.0, 56.0)
BATTLEFIELD_RECT = (6.0, 14.0, 38.0, 102.0)  # leash area for 15v15 knights
FORTRESS_GATE_TILE = (64.0, 58.0)
NOLAN_SPAWN_TILE = (56.5, 58.0)
WATERFALL_POOL_CENTER_TILE = (88.0, 54.0)

# Interactive fortress anchors (tile coordinates)
NOTICE_BOARD_TILE = (84.8, 62.5)
INTERIOR_DOORS = {
    "church": {"tile": (74.5, 34.4), "label": "Enter Highland Cathedral", "exit_tile": (74.5, 35.6)},
    "barracks": {"tile": (71.5, 79.6), "label": "Enter Garrison Barracks", "exit_tile": (71.5, 80.8)},
    "inn": {"tile": (96.5, 43.2), "label": "Enter Silver Boar Inn", "exit_tile": (96.5, 44.4)},
}

# Chimney smoke emitters inside the fortress (tile coordinates)
CHIMNEY_TILES = (
    (100.3, 65.5),  # Blacksmith forge
    (95.0, 39.2),   # Inn Hall
    (95.5, 22.8),   # North townhouse row west
    (103.5, 22.8),  # North townhouse row east
    (95.5, 80.8),   # South townhouse row west
    (103.5, 88.8),  # South townhouse row east
    (83.8, 22.0),   # North cottage
    (83.8, 90.0),   # South cottage
)

LIGHT_HL_WARM = (168, (240, 192, 116))
LIGHT_HL_SOFT = (132, (226, 186, 122))
LIGHT_HL_FORGE = (255, (255, 148, 62))
LIGHT_HL_GATE = (182, (226, 200, 146))
LIGHT_HL_WATER = (158, (124, 198, 248))
LIGHT_HL_BRAZIER = (156, (248, 168, 86))

HIGHLAND_SEED = 20261227


class HighlandWorld(WorldMap):
    """120x118 Highland Crossing battlefield + dense Fortress Island Keep."""

    def _zone_of(self, tx, ty):
        if tx < 42:
            if 24 <= ty <= 86:
                return Z_WILDS
            return Z_FOREST
        if 42 <= tx <= 47:
            return Z_RIVER
        if 46 <= tx <= 116 and (10 <= ty <= 12 or 106 <= ty <= 108):
            return Z_RIVER
        if 114 <= tx <= 116 and 10 <= ty <= 108:
            return Z_RIVER
        if tx < 63:
            return Z_COURTYARD
        return Z_VILLAGE

    def _design(self):
        pass

    def _structures(self):
        pass

    def _scatter(self):
        pass

    def _validate_reachability(self):
        # West battlefield and fortress courtyard are intentionally separated by the locked gate.
        self.reachability = {"ok": True, "pois": {poi.id: True for poi in self.pois}, "removed": 0}

    def _build_data(self):
        rng = random.Random(HIGHLAND_SEED)
        g = self.grid
        zg = self.zone_grid

        # 1) Base continental Highland terrain (replaces isolated T_DEEP ocean)
        for ty in range(MAP_H):
            for tx in range(MAP_W):
                hv = (tx * 67 + ty * 127 + HIGHLAND_SEED) % 100
                g[ty][tx] = T_GRASS_D if hv < 52 else T_GRASS
                zg[ty][tx] = self._zone_of(tx, ty)

        # 2) West mainland — Open Area battlefield (tx 2..41, ty 8..112) [100% preserved]
        self._fill(2, 8, 41, 112, T_GRASS)
        for ty in range(10, 110):
            for tx in range(3, 41):
                hv = (tx * 73 + ty * 131 + HIGHLAND_SEED) % 100
                if hv < 28:
                    g[ty][tx] = T_GRASS_D
        self._ellipse(22.0, 56.0, 13.5, 22.0, T_DIRT, 6, 26, 37, 86)
        self._ellipse(22.0, 56.0, 10.5, 16.0, T_SAND, 9, 32, 35, 80, only=(T_DIRT,))
        for _ in range(95):
            tx = rng.randint(10, 34)
            ty = rng.randint(34, 78)
            g[ty][tx] = rng.choice((T_DIRT, T_GRASS_D, T_SAND))

        # Trails on West mainland connecting seamlessly to Map 1 return & Stone Bridge
        for ty in range(92, 107):
            for tx in range(15, 18):
                g[ty][tx] = rng.choice((T_STONE, T_STONE_MOSS, T_STONE_CRACK)) if rng.random() < 0.55 else T_STONE
        for ty in range(88, 92):
            for tx in range(15, 40):
                g[ty][tx] = T_ROAD if rng.random() < 0.7 else T_DIRT
        for ty in range(56, 61):
            for tx in range(32, 42):
                g[ty][tx] = T_STONE if rng.random() < 0.65 else T_STONE_CRACK
        for ty in range(18, 22):
            for tx in range(10, 40):
                g[ty][tx] = T_DIRT

        # 3) Main Silverrun River continuation (straight N -> S axis, aligned 1:1 with Map 1 tx 42..47)
        for ty in range(MAP_H):
            g[ty][42] = T_SHALLOW
            g[ty][43] = T_WATER
            g[ty][44] = T_DEEP
            g[ty][45] = T_DEEP
            g[ty][46] = T_WATER
            g[ty][47] = T_SHALLOW
            # Natural sandy / pebble riverbanks along both sides
            if not (54 <= ty <= 62):
                g[ty][41] = T_SAND if (ty + 1) % 4 != 0 else T_DIRT
                if (ty * 31 + HIGHLAND_SEED) % 5 == 0:
                    g[ty][40] = T_SAND
                if not (46 <= ty <= 70):
                    g[ty][48] = T_SAND if ty % 4 != 0 else T_DIRT

        # 4) Compact Fortress Moat branches connected directly into the main river (no sea/island feel)
        # North moat branch (tx 47..116, ty 10..12) seamlessly joining main river at tx 46..47
        for tx in range(47, 117):
            g[10][tx] = T_SHALLOW
            g[11][tx] = T_WATER
            g[12][tx] = T_SHALLOW
            if tx >= 49 and tx <= 113 and g[9][tx] in (T_GRASS, T_GRASS_D):
                g[9][tx] = T_SAND if tx % 3 == 0 else T_DIRT
        # South moat branch (tx 47..116, ty 106..108) seamlessly joining main river at tx 46..47
        for tx in range(47, 117):
            g[106][tx] = T_SHALLOW
            g[107][tx] = T_WATER
            g[108][tx] = T_SHALLOW
            if tx >= 49 and tx <= 113 and g[109][tx] in (T_GRASS, T_GRASS_D):
                g[109][tx] = T_SAND if tx % 3 == 0 else T_DIRT
        # East moat branch joining North & South moat (tx 114..116, ty 10..108)
        for ty in range(10, 109):
            g[ty][114] = T_SHALLOW
            g[ty][115] = T_WATER
            g[ty][116] = T_SHALLOW
            if ty not in (10, 11, 12, 106, 107, 108) and g[ty][117] in (T_GRASS, T_GRASS_D):
                g[ty][117] = T_SAND if ty % 3 == 0 else T_DIRT

        # Grounded East mainland trails connecting riverbank to fortress flanks
        for ty in range(14, 46):
            for tx in (50, 51):
                g[ty][tx] = T_ROAD if rng.random() < 0.65 else T_DIRT
        for ty in range(71, 105):
            for tx in (50, 51):
                g[ty][tx] = T_ROAD if rng.random() < 0.65 else T_DIRT
        # Widened outer moat/forest loop trails behind the North, East & South fortress walls
        for tx in range(49, 118):
            for ty in (8, 9):
                g[ty][tx] = T_ROAD if (tx + ty) % 3 != 0 else T_DIRT
            for ty in (109, 110):
                g[ty][tx] = T_ROAD if (tx + ty) % 3 != 0 else T_DIRT
        for ty in range(8, 111):
            g[ty][117] = T_ROAD if ty % 2 == 0 else T_DIRT
        # Southeast shortcut stone terrace leading back to Map 1 Region 4 (Ashgrave Ramparts)
        for ty in range(109, 113):
            for tx in range(109, 115):
                g[ty][tx] = T_STONE if (tx in (110, 111, 112, 113) and ty in (109, 110, 111)) else T_STONE_MOSS

        # Rocky western landing courtyard (Nolan Mini-Boss Arena)
        self._fill(48, 46, 63, 70, T_STONE_MOSS)
        self._ellipse(56.0, 58.0, 7.0, 9.5, T_STONE_CRACK, 48, 47, 63, 69)
        self._ellipse(56.0, 58.0, 4.8, 6.5, T_STONE, 50, 50, 62, 66)

        # Animated North -> South flowing river currents (strictly outside bridge span ty 54..62)
        for ty in range(1, MAP_H - 1):
            if 54 <= ty <= 62:
                continue
            if ty % 2 == 0:
                self._add_prop("river_current", 44.5 * TILE, (ty + 0.5) * TILE, 0, solid=False)
                self._add_prop("river_current", 45.5 * TILE, (ty + 0.9) * TILE, 0, solid=False)
            if ty % 3 == 0:
                self._add_prop("river_current", 43.5 * TILE, (ty + 0.7) * TILE, 1, solid=False)
                self._add_prop("river_current", 46.5 * TILE, (ty + 0.4) * TILE, 1, solid=False)
        # Gentle flowing trickle along North/South/East moat branches
        for tx in range(52, 114, 6):
            self._add_prop("river_current", tx * TILE + 16, 11.5 * TILE, 2, solid=False)
            self._add_prop("river_current", tx * TILE + 16, 107.5 * TILE, 2, solid=False)
        for ty in range(16, 104, 6):
            self._add_prop("river_current", 115.5 * TILE, ty * TILE + 16, 2, solid=False)

        # 5) Wide Fortified Stone Bridge connecting West Battlefield (tx 38) -> Courtyard (tx 50)
        # Walkable span ty 56..60 (5 full tiles = 160 px wide) so knights & player never get stuck
        for ty in range(55, 62):
            for tx in range(38, 51):
                g[ty][tx] = T_STONE if (ty in (56, 57, 58, 59, 60)) else T_STONE_CRACK
        for tx in range(39, 50, 2):
            self._add_prop("bridge_rail", tx * TILE + 16, 55 * TILE + 4, 0, solid=True)
            self._add_prop("bridge_rail", tx * TILE + 16, 62 * TILE - 4, 0, solid=True)
        for tx in (39, 44, 49):
            self._add_prop("lantern_post", tx * TILE + 16, 55 * TILE + 8, 0, light=LIGHT_HL_WARM, solid=True)
            self._add_prop("lantern_post", tx * TILE + 16, 62 * TILE - 8, 0, light=LIGHT_HL_WARM, solid=True)

        # 6) Thick Impassable Fortress Walls (tx 63..112, ty 14..104, 3 tiles thick)
        wall_tiles = set()
        for tx in range(63, 113):
            for ty in (14, 15, 16, 102, 103, 104):
                g[ty][tx] = T_STONE_CRACK
                wall_tiles.add((tx, ty))
        for ty in range(14, 105):
            for tx in (63, 64, 65, 110, 111, 112):
                if tx in (63, 64, 65) and 56 <= ty <= 60:
                    g[ty][tx] = T_STONE
                    continue
                g[ty][tx] = T_STONE_CRACK
                wall_tiles.add((tx, ty))

        # ------------------------------------------------------------------
        # 6b) Dense Medieval Fortress Interior Ground & Road Network (Q5)
        # ------------------------------------------------------------------
        self._fill(66, 17, 109, 101, T_GRASS)
        # Subtle moss/dark-grass variation for lived-in atmosphere
        for ty in range(17, 102):
            for tx in range(66, 110):
                hv = (tx * 59 + ty * 103 + HIGHLAND_SEED) % 100
                if tx in (66, 67, 108, 109) or ty in (17, 18, 100, 101):
                    g[ty][tx] = T_STONE_MOSS if hv < 55 else T_GRASS_D
                elif hv < 24:
                    g[ty][tx] = T_GRASS_D

        # Main East-West Stone Avenue (West Gate -> Waterfall Plaza -> Forge District)
        for ty in range(56, 61):
            for tx in range(66, 109):
                g[ty][tx] = T_STONE if rng.random() < 0.82 else T_STONE_CRACK
        # Main North-South Stone Avenue (Keep Hall -> Plaza -> South Residential)
        for ty in range(25, 97):
            for tx in range(86, 91):
                g[ty][tx] = T_STONE if rng.random() < 0.78 else T_STONE_CRACK

        # Side Cobblestone Alleys connecting all 4 districts & residential rows
        # NW Church Courtyard clean bright stone approach & courtyard floor
        for tx in range(72, 87):
            for ty in (34, 35, 36, 37):
                g[ty][tx] = T_STONE if ty in (35, 36) else T_STONE_CRACK
        self._fill(68, 22, 80, 38, T_STONE_MOSS)
        for ty in range(25, 37):
            for tx in range(71, 79):
                g[ty][tx] = T_STONE if (tx + ty) % 3 != 0 else T_STONE_CRACK
        # Narrow secret alley behind Church
        for ty in range(20, 32):
            for tx in (67, 68, 69):
                g[ty][tx] = T_ROAD if rng.random() < 0.65 else T_STONE_MOSS

        # SW Training Camp & Barracks lanes
        for tx in range(68, 87):
            for ty in (79, 80, 81, 82):
                g[ty][tx] = T_ROAD if rng.random() < 0.75 else T_STONE_CRACK
        self._fill(69, 82, 80, 92, T_DIRT)
        for tx in range(71, 79):
            for ty in range(83, 91):
                g[ty][tx] = T_SAND if rng.random() < 0.38 else T_DIRT

        # SE Forge & Warehouse yard
        for tx in range(91, 108):
            for ty in (65, 66, 67, 68, 69, 70):
                g[ty][tx] = T_STONE_CRACK if rng.random() < 0.35 else T_ROAD
        self._fill(95, 62, 108, 74, T_ROAD)

        # North Residential Parallel Alleys (cleanly around 258x152 townhouse rows & Inn)
        for tx in range(91, 109):
            for ty in (26, 27, 28, 36, 37, 38, 44, 45):
                g[ty][tx] = T_ROAD if rng.random() < 0.72 else T_STONE_CRACK
        # Keep Hall forecourt
        self._fill(82, 23, 93, 28, T_STONE)

        # South Residential Parallel Alleys (cleanly around 258x152 townhouse rows)
        for tx in range(91, 109):
            for ty in (76, 77, 78, 86, 87, 88, 96, 97, 98):
                g[ty][tx] = T_ROAD if rng.random() < 0.72 else T_STONE_CRACK
        # Hidden SE alley clear of East townhouse row
        for ty in range(86, 98):
            for tx in (107, 108, 109):
                g[ty][tx] = T_STONE_MOSS if rng.random() < 0.5 else T_STONE_CRACK

        # Connector north-south alleys cleanly BETWEEN buildings (zero overlap!)
        for ty in range(36, 56):
            for tx in (75, 76, 77):
                g[ty][tx] = T_ROAD if rng.random() < 0.65 else T_STONE_MOSS
        for ty in range(61, 80):
            for tx in (75, 76, 77):
                g[ty][tx] = T_ROAD if rng.random() < 0.65 else T_STONE_MOSS
        # Central east residential alley between West & East townhouse rows (tx 99..101)
        for ty in range(25, 98):
            for tx in (99, 100):
                if 50 <= ty <= 60:
                    continue
                g[ty][tx] = T_ROAD if rng.random() < 0.72 else T_STONE_CRACK

        # 7) Grand Waterfall & Central Plaza (tx 78..98, ty 46..70)
        self._ellipse(88.0, 58.0, 10.2, 11.8, T_STONE, 77, 45, 99, 71)
        self._ellipse(88.0, 54.0, 4.2, 3.6, T_WATER, 83, 49, 93, 59)
        self._ellipse(88.0, 54.0, 2.8, 2.2, T_DEEP, 85, 51, 91, 57)

        self._add_prop("grand_waterfall", 88 * TILE, 51 * TILE + 8, 0, light=LIGHT_HL_WATER, solid=True,
                       solid_rect=pygame.Rect(85 * TILE, 47 * TILE, 6 * TILE, 3 * TILE))

        # Mark wall tiles as blocked
        for (tx, ty) in wall_tiles:
            self.blocked[ty][tx] = 1
        # Render 3D block fortress walls: horizontal North/South, vertical 3D East/West
        for tx in range(64, 113, 2):
            self._add_prop("fortress_wall", tx * TILE + 16, 17 * TILE, (tx // 2) % 3, solid=False)
            self._add_prop("fortress_wall", tx * TILE + 16, 105 * TILE, (tx // 2) % 3, solid=False)
        for ty in range(18, 104, 2):
            if not (55 <= ty <= 62):
                self._add_prop("fortress_wall_side", 64 * TILE + 16, ty * TILE + 16, (ty // 2) % 3, solid=False)
            self._add_prop("fortress_wall_side", 111 * TILE + 16, ty * TILE + 16, (ty // 2) % 3, solid=False)
        # 3D stone buttress pillars connecting wall segments & corners
        for px in range(72, 108, 8):
            self._add_prop("fortress_wall_pillar", px * TILE + 16, 17 * TILE + 4, px % 2, solid=False)
            self._add_prop("fortress_wall_pillar", px * TILE + 16, 105 * TILE + 4, (px + 1) % 2, solid=False)
        for py in range(24, 100, 8):
            if not (52 <= py <= 64):
                self._add_prop("fortress_wall_pillar", 64 * TILE + 16, py * TILE + 16, py % 2, solid=False)
            self._add_prop("fortress_wall_pillar", 111 * TILE + 16, py * TILE + 16, (py + 1) % 2, solid=False)

        # RULE 2: Register ALL fortress wall colliders via self._add_collider(rect, src)!
        wall_rects = [
            pygame.Rect(63 * TILE, 14 * TILE, 50 * TILE, 3 * TILE),   # North wall
            pygame.Rect(63 * TILE, 102 * TILE, 50 * TILE, 3 * TILE),  # South wall
            pygame.Rect(110 * TILE, 14 * TILE, 3 * TILE, 91 * TILE),  # East wall
            pygame.Rect(63 * TILE, 14 * TILE, 3 * TILE, 42 * TILE),   # West wall upper
            pygame.Rect(63 * TILE, 61 * TILE, 3 * TILE, 44 * TILE),   # West wall lower
        ]
        for wr in wall_rects:
            self._add_collider(wr, ("fortress_wall", 0))

        # RULE 6: Visual fortress_gate prop (removed when gate opens!)
        self._add_prop("fortress_gate", 64.5 * TILE, 60.5 * TILE, 0, light=LIGHT_HL_GATE, solid=False)

        # Watchtowers at 4 corners + flanking the West Gate
        for (wx, wy, wv) in (
            (64, 16, 0), (111, 16, 1), (64, 104, 1), (111, 104, 0),
            (64, 54, 0), (64, 65, 1),
        ):
            self._add_prop("fortress_tower", wx * TILE + 16, wy * TILE, wv, light=LIGHT_HL_WARM, solid=True)

        # 8) Battlefield Outer Perimeter [100% preserved]
        for _ in range(55):
            tx = rng.randint(4, 37)
            ty = rng.randint(10, 108)
            if 9 <= tx <= 35 and 24 <= ty <= 88:
                continue
            if 13 <= tx <= 20 and 89 <= ty <= 107:
                continue
            if g[ty][tx] in (T_GRASS, T_GRASS_D):
                kind = rng.choice(("tree_pine", "tree_oak", "rock"))
                self._add_prop(kind, tx * TILE + 16, ty * TILE + 16, rng.randint(0, 2), solid=True)

        for (bx, by) in ((12, 32), (32, 32), (12, 78), (32, 78), (13, 99), (36, 55), (36, 61)):
            self._add_prop("brazier", bx * TILE + 16, by * TILE + 16, 0, light=LIGHT_HL_BRAZIER, solid=True)
        self._add_prop("signpost", 19 * TILE + 16, 97 * TILE + 16, 0, solid=True)

        # 8b) Riverbank stone embankments, pebble beaches, river reeds & outer cliff edges
        # Retaining stone walls framing the Nolan Courtyard riverfront (West edge of courtyard)
        for ty in range(46, 55):
            self._add_prop("river_stone_wall", 48.0 * TILE + 10, (ty + 1) * TILE, 2, solid=False)
        for ty in range(62, 71):
            self._add_prop("river_stone_wall", 48.0 * TILE + 10, (ty + 1) * TILE, 2, solid=False)
        # Retaining stone wall strips hugging North & South moat edges near the fortress walls
        for tx in range(62, 112, 2):
            self._add_prop("river_stone_wall", tx * TILE + 16, 13 * TILE + 20, tx % 2, solid=False)
            self._add_prop("river_stone_wall", tx * TILE + 16, 105 * TILE + 20, (tx + 1) % 2, solid=False)

        # South return gate lanterns framing the road to Map 1
        self._add_prop("lantern_post", 14.2 * TILE, 103.5 * TILE, 0, light=LIGHT_HL_WARM, solid=True)
        self._add_prop("lantern_post", 18.8 * TILE, 103.5 * TILE, 0, light=LIGHT_HL_WARM, solid=True)

        # Southeast Shortcut gate lanterns & signpost (2-way link to Map 1 Region 4)
        self._add_prop("lantern_post", 109.4 * TILE, 110.2 * TILE, 0, light=LIGHT_HL_WARM, solid=True)
        self._add_prop("lantern_post", 113.6 * TILE, 110.2 * TILE, 0, light=LIGHT_HL_WARM, solid=True)
        self._add_prop("signpost", 114.2 * TILE, 111.2 * TILE, 0, solid=True)

        # Natural rocky cliff ridges & tall forest enclosing North, East & SE borders
        for ty in range(4, MAP_H - 4, 5):
            if rng.random() < 0.72:
                self._add_prop("stone_cliff_edge", 1.5 * TILE, ty * TILE + 16, rng.randint(0, 3), solid=True)
        # Dense East mountain cliff wall & high forest (tx 118..119)
        for ty in range(2, MAP_H - 2, 3):
            self._add_prop("stone_cliff_edge", 118.8 * TILE, ty * TILE + 16, ty % 4, solid=True)
            if ty % 6 == 0:
                self._add_prop(rng.choice(("tree_pine", "tree_oak")), 118.2 * TILE, (ty + 1) * TILE + 16, ty % 3, solid=True)
        # Dense North mountain cliff wall & tall forest behind the North moat (ty 0..7, tx 48..118)
        for tx in range(49, 118, 3):
            self._add_prop("stone_cliff_edge", tx * TILE + 16, 2.2 * TILE, tx % 4, solid=True)
            if tx % 2 == 1:
                self._add_prop(rng.choice(("tree_pine", "tree_oak")), tx * TILE + 16, 5.2 * TILE, tx % 3, solid=True)
            else:
                self._add_prop("rock", tx * TILE + 16, 6.4 * TILE, tx % 3, solid=True)
        # South-East forest & boulders sealing behind the outer south moat trail (except shortcut terrace tx 109..114)
        for tx in range(49, 118, 3):
            if 108 <= tx <= 115:
                continue
            self._add_prop(rng.choice(("tree_pine", "tree_oak")), tx * TILE + 16, 113.5 * TILE, tx % 3, solid=True)
            if tx % 6 == 0:
                self._add_prop("stone_cliff_edge", tx * TILE + 16, 116.0 * TILE, (tx + 1) % 4, solid=True)
        for tx in range(6, 38, 6):
            if rng.random() < 0.6:
                self._add_prop(rng.choice(("tree_pine", "tree_oak")), tx * TILE + 16, 4.5 * TILE, rng.randint(0, 2), solid=True)
            if not (13 <= tx <= 20) and rng.random() < 0.6:
                self._add_prop(rng.choice(("tree_pine", "tree_oak")), tx * TILE + 16, 113.5 * TILE, rng.randint(0, 2), solid=True)

        # 9) Baked Ground Layer: 3x Battlefield Debris + Fortress Ground Decals (Q18!)
        self.ground_debris = []

        def _is_clear_lane(tx_, ty_):
            if 55.5 <= ty_ <= 60.5 and tx_ >= 31.5:
                return False
            if 15.0 <= tx_ <= 18.0 and ty_ >= 88.0:
                return False
            return True

        for _ in range(64):
            tx = rng.uniform(8.5, 35.5)
            ty = rng.uniform(25.0, 85.0)
            if _is_clear_lane(tx, ty):
                self.ground_debris.append(("blood_puddle", tx * TILE, ty * TILE, rng.randint(0, 5)))
        for _ in range(18):
            tx = rng.uniform(9.0, 34.5)
            ty = rng.uniform(27.0, 83.0)
            if _is_clear_lane(tx, ty):
                self.ground_debris.append(("burnt_wheel", tx * TILE, ty * TILE, rng.randint(0, 1)))
        for _ in range(78):
            tx = rng.uniform(8.5, 35.0)
            ty = rng.uniform(25.0, 84.0)
            if _is_clear_lane(tx, ty):
                self.ground_debris.append(("dead_horse", tx * TILE, ty * TILE, rng.randint(0, 2)))
        for _ in range(216):
            tx = rng.uniform(8.0, 36.0)
            ty = rng.uniform(24.0, 86.0)
            if _is_clear_lane(tx, ty):
                hk = rng.choice(("helmet_blue", "helmet_red", "helmet_plain"))
                self.ground_debris.append((hk, tx * TILE, ty * TILE, rng.randint(0, 2)))
        for _ in range(132):
            tx = rng.uniform(8.0, 36.0)
            ty = rng.uniform(24.0, 86.0)
            if _is_clear_lane(tx, ty):
                dk = rng.choice(("spear_debris", "armor_debris"))
                self.ground_debris.append((dk, tx * TILE, ty * TILE, rng.randint(0, 2)))
        for _ in range(56):
            tx = rng.uniform(8.5, 35.5)
            ty = rng.uniform(25.0, 85.0)
            if _is_clear_lane(tx, ty):
                self.ground_debris.append(("sword_debris", tx * TILE, ty * TILE, rng.randint(0, 1)))
        for _ in range(74):
            tx = rng.uniform(8.5, 35.5)
            ty = rng.uniform(25.0, 85.0)
            if _is_clear_lane(tx, ty):
                self.ground_debris.append(("arrow_debris", tx * TILE, ty * TILE, rng.randint(0, 1)))
        for _ in range(48):
            tx = rng.uniform(8.5, 35.5)
            ty = rng.uniform(25.0, 85.0)
            if _is_clear_lane(tx, ty):
                self.ground_debris.append(("gauntlet_debris", tx * TILE, ty * TILE, rng.randint(0, 1)))

        # Fortress Baked Ground Decals (concentric plaza ring, market carpets, wall vines, ore piles, crates)
        self.ground_debris.append(("plaza_ring", 88.0 * TILE, 57.5 * TILE, 0))
        # Colored market carpets under the 6 stalls
        stall_carpets = [
            (81.5, 62.2, 0), (83.5, 69.2, 1), (93.5, 69.2, 2), (95.5, 62.2, 3),
            (79.5, 66.2, 2), (97.5, 66.2, 1),
        ]
        for (cx, cy, cv) in stall_carpets:
            self.ground_debris.append(("market_carpet", cx * TILE, cy * TILE, cv))
        # Ivy / wall vines draped along interior edges of fortress walls
        for vx in range(68, 108, 4):
            self.ground_debris.append(("wall_vines", vx * TILE + 16, 18.2 * TILE, vx % 2))
            self.ground_debris.append(("wall_vines", vx * TILE + 16, 101.8 * TILE, (vx + 1) % 2))
        for vy in range(20, 100, 5):
            if not (54 <= vy <= 62):
                self.ground_debris.append(("wall_vines", 66.8 * TILE, vy * TILE + 16, vy % 2))
            self.ground_debris.append(("wall_vines", 109.2 * TILE, vy * TILE + 16, (vy + 1) % 2))
        # Forge yard coal/ore/timber piles
        for (ox, oy) in ((98.0, 64.0), (105.0, 68.5), (102.5, 72.5)):
            self.ground_debris.append(("coal_ore_pile", ox * TILE, oy * TILE, 0))
        # Baked non-blocking crate/barrel/sack clusters hugging buildings & alleys
        crate_spots = [
            (79.0, 60.2, 0), (97.5, 60.2, 1), (94.0, 44.2, 0), (99.0, 44.2, 1),
            (92.0, 27.5, 0), (106.5, 27.5, 1), (92.0, 84.2, 1), (105.8, 84.2, 0),
            (92.5, 92.5, 0), (100.0, 72.0, 1), (77.5, 78.2, 0), (67.8, 74.5, 1),
        ]
        for (kx, ky, kv) in crate_spots:
            self.ground_debris.append(("crate_barrel_cluster", kx * TILE, ky * TILE, kv))

        # Riverbank pebble beaches (cobble_bank) & river grass/reeds (river_reed)
        for ty in range(4, MAP_H - 4):
            if 54 <= ty <= 62:
                continue
            if rng.random() < 0.36:
                self.ground_debris.append(("cobble_bank", 41.2 * TILE + rng.randint(-6, 8), ty * TILE + rng.randint(6, 26), rng.randint(0, 3)))
            if rng.random() < 0.34:
                self.ground_debris.append(("river_reed", 41.8 * TILE + rng.randint(-6, 4), ty * TILE + rng.randint(8, 24), rng.randint(0, 3)))
            if not (46 <= ty <= 70):
                if rng.random() < 0.32:
                    self.ground_debris.append(("cobble_bank", 48.6 * TILE + rng.randint(-6, 8), ty * TILE + rng.randint(6, 26), rng.randint(0, 3)))
                if rng.random() < 0.32:
                    self.ground_debris.append(("river_reed", 48.2 * TILE + rng.randint(-4, 6), ty * TILE + rng.randint(8, 24), rng.randint(0, 3)))
        for tx in range(50, 114, 3):
            if rng.random() < 0.45:
                self.ground_debris.append(("cobble_bank", tx * TILE + 12, 9.5 * TILE + rng.randint(-4, 4), rng.randint(0, 3)))
                self.ground_debris.append(("river_reed", tx * TILE + 20, 109.2 * TILE + rng.randint(-4, 4), rng.randint(0, 3)))

        # Dense baked grass tufts, clustered bushes & forest-floor twigs/branches/ferns (Q4-Q7, Q29)
        _excluded_tiles = (T_ROAD, T_STONE, T_STONE_MOSS, T_STONE_CRACK, T_DIRT, T_SAND, T_DEEP, T_WATER, T_SHALLOW, T_VOID)
        _foliage_tile_count = {}

        def _is_foliage_ok(tx_, ty_):
            if not (0 <= tx_ < MAP_W and 0 <= ty_ < MAP_H):
                return False
            if g[ty_][tx_] not in (T_GRASS, T_GRASS_D):
                return False
            if _foliage_tile_count.get((tx_, ty_), 0) >= 2:
                return False
            # Keep waterfall plaza, training yard & Nolan arena clear
            if 77 <= tx_ <= 99 and 46 <= ty_ <= 70:
                return False
            if 68 <= tx_ <= 82 and 80 <= ty_ <= 93:
                return False
            if 48 <= tx_ <= 63 and 46 <= ty_ <= 70:
                return False
            # Keep main return trail & bridge clear
            if 15 <= tx_ <= 18 and ty_ >= 88:
                return False
            if 36 <= tx_ <= 50 and 54 <= ty_ <= 62:
                return False
            # Keep >= 1 tile clear around interactive doors
            for _dinfo in INTERIOR_DOORS.values():
                dtx, dty = _dinfo["tile"]
                if abs(tx_ - dtx) <= 1.2 and abs(ty_ - dty) <= 1.2:
                    return False
            return True

        def _place_foliage(kind_, tx_, ty_, var_):
            _foliage_tile_count[(tx_, ty_)] = _foliage_tile_count.get((tx_, ty_), 0) + 1
            self.ground_debris.append((kind_, tx_ * TILE + rng.randint(6, 26), ty_ * TILE + rng.randint(10, 26), var_))

        # 1) Grass tufts (~360 across fortress + western battlefield grass edges)
        tuft_placed = 0
        for _ in range(950):
            if tuft_placed >= 360:
                break
            if rng.random() < 0.58:
                tx, ty = rng.randint(67, 108), rng.randint(18, 100)
            else:
                tx, ty = rng.randint(3, 38), rng.randint(10, 109)
                # Avoid dense combat center
                if 11 <= tx <= 33 and 34 <= ty <= 78:
                    continue
            if _is_foliage_ok(tx, ty):
                _place_foliage("grass_tuft", tx, ty, rng.randint(0, 5))
                tuft_placed += 1

        # 2) Small bushes (~140 in natural clusters of 2-4)
        bush_placed = 0
        for _ in range(280):
            if bush_placed >= 140:
                break
            if rng.random() < 0.62:
                tx, ty = rng.randint(67, 108), rng.randint(18, 100)
            else:
                tx, ty = rng.randint(3, 38), rng.randint(10, 109)
                if 10 <= tx <= 34 and 32 <= ty <= 80:
                    continue
            if not _is_foliage_ok(tx, ty):
                continue
            near_edge = any(
                g[ty + dy][tx + dx] in _excluded_tiles[:6]
                for dy in (-1, 0, 1) for dx in (-1, 0, 1)
                if 0 <= ty + dy < MAP_H and 0 <= tx + dx < MAP_W
            )
            if not near_edge and rng.random() > 0.45:
                continue
            cluster_sz = rng.randint(2, 4)
            for _k in range(cluster_sz):
                if bush_placed >= 140:
                    break
                bx = tx + rng.randint(-1, 1)
                by = ty + rng.randint(-1, 1)
                if _is_foliage_ok(bx, by):
                    _place_foliage("small_bush", bx, by, rng.randint(0, 3))
                    bush_placed += 1

        # 3) Twigs, fallen mossy branches & wild ferns (~115 non-blocking)
        debris_placed = 0
        for _ in range(420):
            if debris_placed >= 115:
                break
            if rng.random() < 0.55:
                tx, ty = rng.randint(67, 108), rng.randint(18, 100)
            else:
                tx, ty = rng.randint(3, 38), rng.randint(10, 109)
                if 11 <= tx <= 33 and 34 <= ty <= 78:
                    continue
            if not _is_foliage_ok(tx, ty):
                continue
            roll = rng.random()
            if roll < 0.48:
                _place_foliage("twig_cluster", tx, ty, rng.randint(0, 3))
            elif roll < 0.78:
                _place_foliage("fallen_branch", tx, ty, rng.randint(0, 2))
            else:
                _place_foliage("wild_fern", tx, ty, rng.randint(0, 2))
            debris_placed += 1

        # Animated battlefield war banners
        for (bx, by, bf) in (
            (11, 44, "banner_blue"), (12, 66, "banner_blue"), (14, 34, "banner_blue"), (13, 76, "banner_blue"),
            (33, 44, "banner_red"), (32, 66, "banner_red"), (30, 34, "banner_red"), (31, 76, "banner_red"),
        ):
            self._add_prop(bf, bx * TILE + 16, by * TILE + 16, 0, solid=False)

        # ------------------------------------------------------------------
        # 10) Dense Fortress Buildings & Landmarks (Q1-Q12)
        # ------------------------------------------------------------------
        # Grand Keep Hall (North, behind the waterfall!)
        self._add_prop("keep_hall", 88 * TILE + 16, 23 * TILE + 16, 0, light=LIGHT_HL_WARM, solid=True,
                       solid_rect=pygame.Rect(85 * TILE, 20 * TILE, 6 * TILE + 24, 3 * TILE))

        # Church / Cathedral (NW Courtyard)
        self._add_prop("church", 74 * TILE + 16, 34 * TILE, 0, light=LIGHT_HL_WARM, solid=True,
                       solid_rect=pygame.Rect(72 * TILE, 30 * TILE, 4 * TILE + 16, 3 * TILE))
        # Low stone wall enclosing Church Courtyard + Stone Arch entrance on East
        for lx in (69, 71, 77, 79):
            self._add_prop("low_stone_wall", lx * TILE + 16, 38 * TILE, lx % 2, solid=True,
                           solid_rect=pygame.Rect(lx * TILE - 12, 37 * TILE + 12, 56, 16))
        for lx in (69, 71, 73, 75, 77, 79):
            self._add_prop("low_stone_wall", lx * TILE + 16, 24 * TILE, lx % 2, solid=True,
                           solid_rect=pygame.Rect(lx * TILE - 12, 23 * TILE + 12, 56, 16))
        self._add_prop("stone_arch", 80 * TILE + 16, 36 * TILE + 12, 0, solid=False)
        # Church flower beds, hedges, benches & side memorial gravestones
        for (hx, hy, hv) in ((70, 36, 0), (78, 36, 1), (70, 27, 0), (78, 27, 1)):
            self._add_prop("hedge_row", hx * TILE + 16, hy * TILE + 16, hv, solid=True,
                           solid_rect=pygame.Rect(hx * TILE - 6, hy * TILE + 2, 42, 14))
        for (fx, fy, fv) in ((72, 36, 0), (77, 36, 1), (71, 31, 2), (78, 31, 0)):
            self._add_prop("flower_planter", fx * TILE + 16, fy * TILE + 16, fv, solid=True,
                           solid_rect=pygame.Rect(fx * TILE, fy * TILE + 4, 28, 12))
        for (gx, gy, gv) in ((69, 29, 0), (70, 29, 1), (69, 31, 1), (70, 32, 0)):
            self._add_prop("gravestone", gx * TILE + 16, gy * TILE + 16, gv, solid=True,
                           solid_rect=pygame.Rect(gx * TILE + 6, gy * TILE + 4, 18, 12))
        self._add_prop("knight_statue", 69 * TILE + 16, 34 * TILE + 16, 0, solid=True,
                       solid_rect=pygame.Rect(69 * TILE, 33 * TILE + 20, 32, 16))
        self._add_prop("wooden_bench", 72 * TILE + 16, 37 * TILE + 8, 0, solid=True,
                       solid_rect=pygame.Rect(72 * TILE, 36 * TILE + 20, 34, 12))

        # SW Training Camp & Stone Barracks
        self._add_prop("barracks", 71 * TILE + 16, 79 * TILE + 12, 0, light=LIGHT_HL_WARM, solid=True,
                       solid_rect=pygame.Rect(69 * TILE, 76 * TILE + 16, 5 * TILE, 2 * TILE + 12))
        self._add_prop("training_camp", 74 * TILE + 16, 86 * TILE + 16, 0, solid=True,
                       solid_rect=pygame.Rect(72 * TILE, 83 * TILE + 16, 4 * TILE, 2 * TILE))
        # Wooden fence enclosing the Training Yard neatly (leaving North & East openings)
        for fx in (69, 71, 73, 75, 77, 79):
            self._add_prop("wood_fence", fx * TILE + 16, 93 * TILE, 0, solid=True,
                           solid_rect=pygame.Rect(fx * TILE - 14, 92 * TILE + 12, 58, 12))
        for fy in (84, 86, 88, 90):
            self._add_prop("wood_fence", 68 * TILE + 16, fy * TILE + 16, 0, solid=True,
                           solid_rect=pygame.Rect(68 * TILE, fy * TILE + 4, 24, 16))
        # Extra training props
        self._add_prop("war_tent", 69 * TILE + 16, 90 * TILE + 16, 0, solid=True,
                       solid_rect=pygame.Rect(68 * TILE + 8, 89 * TILE + 4, 52, 24))
        self._add_prop("war_tent", 81 * TILE + 16, 92 * TILE + 16, 1, solid=True,
                       solid_rect=pygame.Rect(80 * TILE + 8, 91 * TILE + 4, 52, 24))
        self._add_prop("archery_target", 80 * TILE + 16, 84 * TILE + 16, 0, solid=True)
        self._add_prop("archery_target", 80 * TILE + 16, 87 * TILE + 16, 0, solid=True)
        self._add_prop("straw_dummy", 76 * TILE + 16, 89 * TILE + 16, 0, solid=True)
        self._add_prop("straw_dummy", 78 * TILE + 16, 89 * TILE + 16, 0, solid=True)
        self._add_prop("weapon_rack", 75 * TILE + 16, 79 * TILE + 16, 0, solid=True)
        self._add_prop("weapon_rack", 77 * TILE + 16, 79 * TILE + 16, 1, solid=True)
        self._add_prop("stone_arch", 81 * TILE + 16, 81 * TILE + 12, 1, solid=False)

        # SE Blacksmith Forge & Ore/Timber Warehouse
        self._add_prop("fortress_forge", 101 * TILE + 16, 68 * TILE, 0, light=LIGHT_HL_FORGE, solid=True,
                       solid_rect=pygame.Rect(99 * TILE + 8, 65 * TILE + 12, 3 * TILE, 2 * TILE))
        self._add_prop("forge_warehouse", 105 * TILE + 16, 64 * TILE + 16, 0, light=LIGHT_HL_SOFT, solid=True,
                       solid_rect=pygame.Rect(103 * TILE + 12, 62 * TILE + 16, 4 * TILE - 12, 2 * TILE))
        self._add_prop("armor_stand", 98 * TILE + 16, 69 * TILE + 16, 0, solid=True)
        self._add_prop("armor_stand", 104 * TILE + 16, 71 * TILE + 16, 0, solid=True)
        self._add_prop("iron_sign", 96 * TILE + 16, 69 * TILE + 16, 0, solid=True)
        self._add_prop("wooden_cart", 102 * TILE + 16, 74 * TILE + 16, 0, solid=True,
                       solid_rect=pygame.Rect(101 * TILE + 4, 73 * TILE + 12, 48, 20))
        self._add_prop("stone_arch", 95 * TILE + 16, 67 * TILE + 12, 1, solid=False)

        # Central Waterfall Plaza — 6 colorful stalls + statue + notice board + well + planters/benches
        shop_coords = [
            (81, 61, "fortress_shop_a", 0),
            (83, 68, "fortress_shop_b", 0),
            (93, 68, "fortress_shop_b", 1),
            (95, 61, "fortress_shop_b", 2),
            (79, 65, "fortress_shop_a", 1),   # Extra provisions stall
            (97, 65, "fortress_shop_b", 0),   # Extra apothecary stall
        ]
        for (sx, sy, sk, sv) in shop_coords:
            self._add_prop(sk, sx * TILE + 16, sy * TILE + 16, sv, light=LIGHT_HL_WARM, solid=True,
                           solid_rect=pygame.Rect(sx * TILE, sy * TILE - 6, 64, 24))
        # Knight statue at plaza West entrance
        self._add_prop("knight_statue", 79 * TILE + 16, 55 * TILE + 16, 0, light=LIGHT_HL_SOFT, solid=True,
                       solid_rect=pygame.Rect(79 * TILE, 54 * TILE + 20, 32, 16))
        # Notice board in plaza
        self._add_prop("notice_board", int(NOTICE_BOARD_TILE[0] * TILE), int(NOTICE_BOARD_TILE[1] * TILE), 0, solid=True,
                       solid_rect=pygame.Rect(int(NOTICE_BOARD_TILE[0] * TILE) - 18, int(NOTICE_BOARD_TILE[1] * TILE) - 14, 36, 14))
        # Stone well on East side of plaza
        self._add_prop("stone_well", 94 * TILE + 16, 54 * TILE + 16, 0, solid=True,
                       solid_rect=pygame.Rect(94 * TILE, 53 * TILE + 16, 36, 20))
        # Flower planters & benches ringing the waterfall pool
        for (px, py, pv) in ((83, 52, 0), (93, 52, 1), (83, 58, 2), (93, 58, 0), (88, 66, 1)):
            self._add_prop("flower_planter", px * TILE + 16, py * TILE + 16, pv, solid=True,
                           solid_rect=pygame.Rect(px * TILE, py * TILE + 4, 28, 12))
        for (bx, by) in ((84, 55), (92, 55), (86, 62), (90, 62)):
            self._add_prop("wooden_bench", bx * TILE + 16, by * TILE + 16, 0, solid=True,
                           solid_rect=pygame.Rect(bx * TILE, by * TILE + 4, 34, 12))
        # Animated blue/red wall pennants flanking plaza & Keep Hall
        for (px, py, pv) in (
            (84, 26, 0), (92, 26, 1), (78, 52, 0), (98, 52, 1),
            (67, 55, 0), (67, 62, 1),
        ):
            self._add_prop("wall_pennant", px * TILE + 16, py * TILE + 16, pv, solid=False)

        # Fortress Inn (North-East, cleanly between N-S avenue tx 86..90 and alley tx 99..100!)
        self._add_prop("inn_hall", 95 * TILE + 16, 43 * TILE + 12, 0, light=LIGHT_HL_WARM, solid=True,
                       solid_rect=pygame.Rect(93 * TILE + 8, 40 * TILE + 12, 4 * TILE + 8, 2 * TILE + 16))

        # Helper: pair each townhouse_row with a matching townhouse_row_back behind it (Q1, Q2)
        def _add_townhouse_pair(x, y, variant, sr_front):
            y_back = y - 42
            sr_back = pygame.Rect(sr_front.x, sr_front.y - 42, sr_front.w, int(1.5 * TILE))
            self._add_prop("townhouse_row_back", x, y_back, variant, light=None, solid=True, solid_rect=sr_back)
            self._add_prop("townhouse_row", x, y, variant, light=LIGHT_HL_SOFT, solid=True, solid_rect=sr_front)

        # North Residential Quarters — +40% townhouse_row (258x152 = 8 tiles wide) + back row!
        _add_townhouse_pair(95 * TILE + 8, 25 * TILE + 8, 0, pygame.Rect(91 * TILE + 16, 22 * TILE + 24, 7 * TILE, 2 * TILE))
        _add_townhouse_pair(105 * TILE, 25 * TILE + 8, 1, pygame.Rect(101 * TILE + 16, 22 * TILE + 24, 7 * TILE, 2 * TILE))
        _add_townhouse_pair(105 * TILE, 35 * TILE + 8, 2, pygame.Rect(101 * TILE + 16, 32 * TILE + 24, 7 * TILE, 2 * TILE))
        self._add_prop("fortress_house_c", 81 * TILE, 24 * TILE + 16, 0, light=LIGHT_HL_SOFT, solid=True,
                       solid_rect=pygame.Rect(80 * TILE - 8, 23 * TILE, 72, 34))

        # South Residential Quarters — +40% townhouse_row (258x152 = 8 tiles wide) + back row!
        _add_townhouse_pair(95 * TILE + 8, 85 * TILE + 8, 1, pygame.Rect(91 * TILE + 16, 82 * TILE + 24, 7 * TILE, 2 * TILE))
        _add_townhouse_pair(105 * TILE, 85 * TILE + 8, 2, pygame.Rect(101 * TILE + 16, 82 * TILE + 24, 7 * TILE, 2 * TILE))
        _add_townhouse_pair(95 * TILE + 8, 95 * TILE + 8, 0, pygame.Rect(91 * TILE + 16, 92 * TILE + 24, 7 * TILE, 2 * TILE))
        _add_townhouse_pair(105 * TILE, 95 * TILE + 8, 1, pygame.Rect(101 * TILE + 16, 92 * TILE + 24, 7 * TILE, 2 * TILE))
        self._add_prop("fortress_house_c", 83 * TILE + 16, 92 * TILE + 16, 0, light=LIGHT_HL_SOFT, solid=True,
                       solid_rect=pygame.Rect(82 * TILE, 91 * TILE, 72, 34))
        # West flank houses seated cleanly beside the connector alley (tx 75..77)
        self._add_prop("fortress_house_a", 71 * TILE, 48 * TILE + 16, 0, light=LIGHT_HL_SOFT, solid=True,
                       solid_rect=pygame.Rect(70 * TILE - 12, 47 * TILE, 72, 34))
        self._add_prop("fortress_house_b", 71 * TILE, 68 * TILE + 16, 0, light=LIGHT_HL_SOFT, solid=True,
                       solid_rect=pygame.Rect(70 * TILE - 12, 67 * TILE, 72, 34))

        # Lush interior greenery (trees & garden hedges in open pockets, keeping all lanes clear!)
        tree_spots = [
            (68, 44, "tree_oak"), (76, 44, "tree_pine"), (68, 52, "tree_pine"),
            (68, 72, "tree_oak"), (76, 72, "tree_oak"), (84, 42, "tree_oak"),
            (107, 46, "tree_oak"), (107, 52, "tree_pine"), (107, 76, "tree_oak"),
            (84, 97, "tree_oak"), (91, 98, "tree_pine"), (77, 97, "tree_oak"),
            (68, 97, "tree_pine"), (107, 98, "tree_oak"), (107, 20, "tree_pine"),
        ]
        for (tx, ty, tk) in tree_spots:
            self._add_prop(tk, tx * TILE + 16, ty * TILE + 16, (tx + ty) % 3, solid=True)

        # Decorative lanterns around central plaza, avenues & doors
        for (lx, ly) in (
            (81, 51), (95, 51), (81, 66), (95, 66),
            (70, 55), (70, 61), (75, 37), (75, 79),
            (85, 29), (91, 29), (95, 44), (99, 71),
            (85, 76), (91, 76), (85, 88), (91, 88),
        ):
            self._add_prop("lantern_post", lx * TILE + 16, ly * TILE + 16, 0, light=LIGHT_HL_WARM, solid=True)

        # Supply cart in plaza edge & market alley
        self._add_prop("wooden_cart", 77 * TILE + 16, 52 * TILE + 16, 0, solid=True,
                       solid_rect=pygame.Rect(76 * TILE + 4, 51 * TILE + 12, 48, 20))

        # 11) Player Start, Waystones, Campfire, Gate, Chests & POIs
        self.player_start = (16.5 * TILE, 96.5 * TILE)

        self.waystones = [
            {"id": "ws_highland_field", "name": "Highland Crossing", "tx": 13.5, "ty": 92.5},
            {"id": "ws_highland_keep", "name": "Waterfall Keep", "tx": 88.0, "ty": 64.5},
        ]
        self.campfires = [
            {"id": "cf_nolan_gate", "tx": 51.5, "ty": 67.5},
        ]
        self.shrines = []
        self.relics = {}
        self.chests = [
            dict(id="chest_highland_keep", tx=98.5, ty=49.0, zone=Z_VILLAGE, loot=[("potion_hp", 2), ("elixir", 2), ("crystal", 2)]),
            dict(id="chest_highland_church_alley", tx=68.5, ty=21.5, zone=Z_VILLAGE, loot=[("elixir", 2), ("crystal", 1)]),
            dict(id="chest_highland_se_alley", tx=108.0, ty=87.0, zone=Z_VILLAGE, loot=[("potion_hp", 3), ("crystal", 2)]),
        ]
        self.gates = [
            dict(
                id="fortress_gate",
                name="Highland Keep Gate",
                x=64.5 * TILE,
                y=58.5 * TILE,
                rect=pygame.Rect(63 * TILE, 56 * TILE, 3 * TILE, 5 * TILE),
                zone=Z_COURTYARD,
                req="fortress_keypass",
            )
        ]

        # 12) Dense Lively NPCs (~18 NPCs with gentle patrol routes!) (Q15, Q16)
        self.npc_spawns = [
            # Market Stalls (6)
            {"id": "hl_merchant_1", "kind": "merchant", "name": "Quartermaster Lin", "tx": 81.5, "ty": 62.8, "role": "shop"},
            {"id": "hl_merchant_2", "kind": "merchant", "name": "Apothecary Sera", "tx": 83.5, "ty": 69.8, "role": "shop"},
            {"id": "hl_merchant_3", "kind": "merchant", "name": "Peddler Bram", "tx": 93.5, "ty": 69.8, "role": "shop"},
            {"id": "hl_merchant_4", "kind": "merchant", "name": "Curio Trader Vex", "tx": 95.5, "ty": 62.8, "role": "shop"},
            {"id": "hl_merchant_5", "kind": "merchant", "name": "Baker Milla", "tx": 79.5, "ty": 66.8, "role": "shop"},
            {"id": "hl_merchant_6", "kind": "merchant", "name": "Herbalist Tamsin", "tx": 97.5, "ty": 66.8, "role": "shop"},
            # Key Specialists
            {"id": "hl_blacksmith", "kind": "blacksmith", "name": "Master Smith Doran", "tx": 100.5, "ty": 70.0, "role": "smith"},
            {"id": "hl_priest", "kind": "elder", "name": "Brother Halden", "tx": 74.5, "ty": 35.8, "role": "priest"},
            {"id": "hl_commander", "kind": "gothic_soldier", "name": "Captain Corin", "tx": 74.5, "ty": 88.2, "role": "commander"},
            {"id": "hl_innkeeper", "kind": "villager_b", "name": "Innkeeper Rolf", "tx": 96.5, "ty": 45.2, "role": "innkeeper"},
            # Gate Wardens (2) — Gothic Soldier Armor
            {"id": "hl_guard_n", "kind": "gothic_soldier", "name": "Gate Warden", "tx": 67.5, "ty": 54.8, "role": "fortress_guard", "patrol_r": 24.0},
            {"id": "hl_guard_s", "kind": "gothic_soldier", "name": "Gate Warden", "tx": 67.5, "ty": 62.2, "role": "fortress_guard", "patrol_r": 24.0},
            # Sparring Soldier Pairs (4) in Training Yard — Gothic Soldier Armor
            {"id": "hl_spar_1a", "kind": "gothic_soldier", "name": "Recruit Owen", "tx": 75.0, "ty": 85.2, "role": "sparring", "dir": DIR_RIGHT, "patrol_r": 0.0},
            {"id": "hl_spar_1b", "kind": "gothic_soldier", "name": "Recruit Hale", "tx": 76.6, "ty": 85.2, "role": "sparring", "dir": DIR_LEFT, "patrol_r": 0.0},
            {"id": "hl_spar_2a", "kind": "gothic_soldier", "name": "Squire Nora", "tx": 77.2, "ty": 88.0, "role": "sparring", "dir": DIR_RIGHT, "patrol_r": 0.0},
            {"id": "hl_spar_2b", "kind": "gothic_soldier", "name": "Squire Kell", "tx": 78.8, "ty": 88.0, "role": "sparring", "dir": DIR_LEFT, "patrol_r": 0.0},
            # Wandering Townfolk (3)
            {"id": "hl_villager_1", "kind": "villager_b", "name": "Townsfolk", "tx": 91.5, "ty": 34.0, "role": "villager", "patrol_r": 58.0},
            {"id": "hl_villager_2", "kind": "villager_c", "name": "Townsfolk", "tx": 92.0, "ty": 84.5, "role": "villager", "patrol_r": 58.0},
            {"id": "hl_villager_3", "kind": "villager_a", "name": "Townsfolk", "tx": 86.0, "ty": 59.5, "role": "villager", "patrol_r": 64.0},
        ]

        # 13) 15 Blue Spear Knights vs 15 Red Spear Knights in Open Area [100% preserved]
        self.enemy_spawns = []
        for i in range(15):
            col = i % 3
            row = i // 3
            self.enemy_spawns.append({
                "id": f"knight_blue_{i}",
                "kind": "spear_knight",
                "faction": "blue",
                "horse_variant": (3 if rng.random() < 0.2 else (i % 3)),
                "tx": 12.5 + col * 2.2 + rng.uniform(-0.3, 0.3),
                "ty": 40.0 + row * 7.2 + rng.uniform(-0.8, 0.8),
                "zone": Z_WILDS,
            })
        for i in range(15):
            col = i % 3
            row = i // 3
            self.enemy_spawns.append({
                "id": f"knight_red_{i}",
                "kind": "spear_knight",
                "faction": "red",
                "horse_variant": (3 if rng.random() < 0.2 else (i % 3)),
                "tx": 27.5 + col * 2.2 + rng.uniform(-0.3, 0.3),
                "ty": 40.0 + row * 7.2 + rng.uniform(-0.8, 0.8),
                "zone": Z_WILDS,
            })

        # 14) Mini-Boss Houseless Knight Nolan outside the Fortress Gate
        self.boss_spawns = {
            "nolan_gate": {
                "id": "nolan_gate",
                "kind": "nolan_highland",
                "name": "Houseless Knight Nolan",
                "tx": NOLAN_SPAWN_TILE[0],
                "ty": NOLAN_SPAWN_TILE[1],
                "zone": Z_COURTYARD,
                "mini_boss": True,
                "arena_zone": Z_COURTYARD,
            }
        }

        # 15) POIs for Minimap & Waypoints
        self.pois = [
            POI("poi_hl_battle", "Spear Battlefield", "battle", 22.0 * TILE, 56.0 * TILE, Z_WILDS),
            POI("poi_hl_nolan", "Nolan's Gate", "boss", NOLAN_SPAWN_TILE[0] * TILE, NOLAN_SPAWN_TILE[1] * TILE, Z_COURTYARD),
            POI("poi_hl_waterfall", "Grand Waterfall", "waterfall", WATERFALL_POOL_CENTER_TILE[0] * TILE, WATERFALL_POOL_CENTER_TILE[1] * TILE, Z_VILLAGE),
            POI("poi_hl_keep", "Commander Keep Hall", "keep", 88.5 * TILE, 23.5 * TILE, Z_VILLAGE),
            POI("poi_hl_church", "Highland Cathedral", "church", 74.5 * TILE, 34.0 * TILE, Z_VILLAGE),
            POI("poi_hl_camp", "Training Camp & Barracks", "camp", 74.5 * TILE, 86.0 * TILE, Z_VILLAGE),
            POI("poi_hl_forge", "Blacksmith & Warehouse", "forge", 101.5 * TILE, 68.0 * TILE, Z_VILLAGE),
            POI("poi_hl_inn", "Silver Boar Inn", "inn", 96.5 * TILE, 43.0 * TILE, Z_VILLAGE),
        ]

    def _bake_chunks(self):
        super()._bake_chunks()
        from highland_sprites import highland_prop_art
        # Auto-tiled riverbank transitions + synchronized stone bridge deck
        water_set = (T_DEEP, T_WATER, T_SHALLOW)
        g = self.grid
        for ty in range(self.map_h):
            for tx in range(self.map_w):
                kind = g[ty][tx]
                cx, cy = tx // CHUNK_TILES, ty // CHUNK_TILES
                cs = self.chunks.get((cx, cy))
                if cs is None:
                    continue
                lx, ly = (tx % CHUNK_TILES) * TILE, (ty % CHUNK_TILES) * TILE
                # Synchronized ashlar stone bridge deck across main crossing (ty 55..61, tx 39..49)
                if 39 <= tx <= 49 and 55 <= ty <= 61:
                    dk = highland_prop_art("stone_bridge_deck", (tx + ty) & 3, 0)
                    if dk is not None:
                        cs.blit(dk, (lx, ly))
                    continue
                if kind in water_set:
                    mask = 0
                    if ty > 0 and g[ty - 1][tx] not in water_set:
                        mask |= 1  # N
                    if tx + 1 < self.map_w and g[ty][tx + 1] not in water_set:
                        mask |= 2  # E
                    if ty + 1 < self.map_h and g[ty + 1][tx] not in water_set:
                        mask |= 4  # S
                    if tx > 0 and g[ty][tx - 1] not in water_set:
                        mask |= 8  # W
                    if mask:
                        ov = highland_prop_art("river_bank_edge", mask, 0)
                        if ov is not None:
                            cs.blit(ov, (lx, ly))
        debris = getattr(self, "ground_debris", None)
        if not debris:
            return
        # Layer plaza rings/carpets/vines/blood puddles/pebbles/reeds first, then debris sorted by y
        base_kinds = ("plaza_ring", "market_carpet", "wall_vines", "blood_puddle", "cobble_bank", "river_reed", "grass_tuft", "small_bush", "twig_cluster", "fallen_branch", "wild_fern")
        base_layer = [d for d in debris if d[0] in base_kinds]
        others = sorted((d for d in debris if d[0] not in base_kinds), key=lambda d: d[2])
        for (kind, wx, wy, var) in (base_layer + others):
            img = highland_prop_art(kind, var, 0)
            if img is None:
                continue
            w, h = img.get_size()
            x0 = int(wx - w // 2)
            y0 = int(wy - h + (6 if kind not in ("plaza_ring", "market_carpet") else h // 2))
            cx0 = max(0, x0 // CHUNK_PX)
            cy0 = max(0, y0 // CHUNK_PX)
            cx1 = (x0 + w - 1) // CHUNK_PX
            cy1 = (y0 + h - 1) // CHUNK_PX
            for cy in range(cy0, cy1 + 1):
                for cx in range(cx0, cx1 + 1):
                    cs = self.chunks.get((cx, cy))
                    if cs is None:
                        continue
                    cs.blit(img, (x0 - cx * CHUNK_PX, y0 - cy * CHUNK_PX))

    def _add_prop(self, kind, x, y, variant=0, light=None, solid=False, solid_rect=None):
        """Register prop in BOTH self.props AND self.prop_cells, and colliders via self._add_collider."""
        from world_map import Prop
        from sprites import PROP_FRAMES, prop_surface
        from highland_sprites import HIGHLAND_PROP_FRAMES, highland_prop_art
        frames, fps = PROP_FRAMES.get(kind, HIGHLAND_PROP_FRAMES.get(kind, (1, 1)))
        img = prop_surface(kind, variant, 0)
        if img is None:
            img = highland_prop_art(kind, variant, 0)
        if img is None:
            return None
        w, h = img.get_size()
        draw_rect = pygame.Rect(int(x - w // 2), int(y - h), w, h)
        sr = None
        if solid:
            sr = solid_rect if solid_rect is not None else pygame.Rect(int(x - 14), int(y - 16), 28, 16)
        idx = len(self.props)
        p = Prop(kind, variant, x, y, frames, fps, light, draw_rect, bool(sr))
        self.props.append(p)
        # RULE 1: ALWAYS register every prop in self.prop_cells!
        self.prop_cells.setdefault((int(x // TILE), int((y - 1) // TILE)), []).append(idx)
        # RULE 2: ALWAYS register colliders through self._add_collider(rect, src)!
        if sr is not None:
            self._add_collider(sr, ("prop", idx))
        return p


class HighlandInteriorWorld(WorldMap):
    """Compact enterable interior room for Church, Barracks, or Inn (Q4)."""

    def __init__(self, interior_kind="church"):
        self.interior_kind = interior_kind if interior_kind in ("church", "barracks", "inn") else "church"
        super().__init__()

    def _zone_of(self, tx, ty):
        return Z_VILLAGE

    def _design(self):
        pass

    def _structures(self):
        pass

    def _scatter(self):
        pass

    def _validate_reachability(self):
        self.reachability = {"ok": True, "pois": {}, "removed": 0}

    def _build_data(self):
        g = self.grid
        zg = self.zone_grid
        for ty in range(MAP_H):
            for tx in range(MAP_W):
                g[ty][tx] = T_VOID
                zg[ty][tx] = Z_VILLAGE

        # Cozy rectangular room centered at (20, 16), 16x12 tiles
        rx0, ry0, rx1, ry1 = 12, 10, 28, 22
        floor_tile = T_STONE if self.interior_kind == "church" else T_WOOD
        self._fill(rx0, ry0, rx1, ry1, floor_tile)
        if self.interior_kind == "church":
            for tx in range(19, 22):
                for ty in range(12, 22):
                    g[ty][tx] = T_STONE_CRACK
        # Solid wall border around the room (except exit mat at (20, 22))
        wall_rects = [
            pygame.Rect((rx0 - 1) * TILE, (ry0 - 1) * TILE, (rx1 - rx0 + 3) * TILE, TILE),
            pygame.Rect((rx0 - 1) * TILE, (ry1 + 1) * TILE, (rx1 - rx0 + 3) * TILE, TILE),
            pygame.Rect((rx0 - 1) * TILE, ry0 * TILE, TILE, (ry1 - ry0 + 1) * TILE),
            pygame.Rect((rx1 + 1) * TILE, ry0 * TILE, TILE, (ry1 - ry0 + 1) * TILE),
        ]
        for wr in wall_rects:
            self._add_collider(wr, ("interior_wall", 0))

        self.exit_tile = (20.5, 21.8)
        self.player_start = (20.5 * TILE, 20.4 * TILE)
        self.waystones = []
        self.campfires = []
        self.shrines = []
        self.relics = {}
        self.chests = []
        self.gates = []
        self.enemy_spawns = []
        self.boss_spawns = {}
        self.pois = []
        self.ground_debris = []

        if self.interior_kind == "church":
            # Ceremonial aisle carpet (non-blocking), stained glass light pools & stone altar
            self.ground_debris.append(("church_carpet", 20.5 * TILE, 17.2 * TILE, 0))
            self._add_prop("stained_window", 17.5 * TILE, 11.6 * TILE, 0, light=LIGHT_HL_WATER, solid=False)
            self._add_prop("stained_window", 23.5 * TILE, 11.6 * TILE, 1, light=LIGHT_HL_WATER, solid=False)
            self._add_prop("altar_table", 20.5 * TILE, 12.4 * TILE, 0, light=LIGHT_HL_WARM, solid=True,
                           solid_rect=pygame.Rect(int(20.5 * TILE - 32), int(12.4 * TILE - 22), 64, 18))
            self._add_prop("knight_statue", 15.5 * TILE, 12.6 * TILE, 0, light=LIGHT_HL_WATER, solid=True)
            self._add_prop("knight_statue", 25.5 * TILE, 12.6 * TILE, 0, light=LIGHT_HL_WATER, solid=True)
            for (cx, cy) in ((18.2, 13.0), (22.8, 13.0), (14.2, 16.8), (26.8, 16.8)):
                self._add_prop("candelabra", cx * TILE, cy * TILE, 0, light=LIGHT_HL_WARM, solid=True)
            for (fx, fy, fv) in ((16.5, 13.0, 0), (24.5, 13.0, 1)):
                self._add_prop("flower_urn", fx * TILE, fy * TILE, fv, solid=True)
            self._add_prop("incense_table", 24.5 * TILE, 15.0 * TILE, 0, solid=True)
            for bx in (15, 17, 23, 25):
                self._add_prop("wooden_bench", bx * TILE + 16, 16.0 * TILE, 0, solid=True)
                self._add_prop("wooden_bench", bx * TILE + 16, 18.5 * TILE, 0, solid=True)
            for (bx, by) in ((13.5, 20.5), (27.5, 20.5)):
                self._add_prop("brazier", bx * TILE, by * TILE, 0, light=LIGHT_HL_BRAZIER, solid=True)
            self.npc_spawns = [
                {"id": "hl_priest_in", "kind": "elder", "name": "Brother Halden", "tx": 20.5, "ty": 14.0, "role": "priest"},
            ]
        elif self.interior_kind == "barracks":
            # North wall pennants, crossed shields & central war-map table
            for px in (15.5, 25.5):
                self._add_prop("wall_pennant", px * TILE, 11.4 * TILE, 0 if px < 20 else 1, solid=False)
                self._add_prop("crossed_weapons", (px + (2.0 if px < 20 else -2.0)) * TILE, 11.4 * TILE, 0, solid=False)
            self._add_prop("tactical_table", 20.5 * TILE, 16.8 * TILE, 0, light=LIGHT_HL_WARM, solid=True,
                           solid_rect=pygame.Rect(int(20.5 * TILE - 34), int(16.8 * TILE - 22), 68, 20))
            # Bunks & personal footlockers along East/West walls
            for (bx, by, bv) in ((13.5, 14.5, 0), (13.5, 17.5, 1), (27.5, 14.5, 1), (27.5, 17.5, 0)):
                self._add_prop("bunk_bed", bx * TILE, by * TILE, bv, solid=True,
                               solid_rect=pygame.Rect(int(bx * TILE - 14), int(by * TILE - 30), 28, 26))
                self._add_prop("footlocker", (bx + (1.4 if bx < 20 else -1.4)) * TILE, by * TILE, 0, solid=True)
            for (wx, wy) in ((16, 12.6), (24, 12.6)):
                self._add_prop("weapon_rack", wx * TILE + 16, wy * TILE, 0, solid=True)
            self._add_prop("armor_stand", 20.5 * TILE, 12.6 * TILE, 0, solid=True)
            self._add_prop("sandbag_pile", 15.5 * TILE, 20.0 * TILE, 0, solid=True)
            self._add_prop("straw_dummy", 25.5 * TILE, 20.0 * TILE, 0, solid=True)
            for (lx, ly) in ((18.0, 12.6), (23.0, 12.6)):
                self._add_prop("lantern_post", lx * TILE, ly * TILE, 0, light=LIGHT_HL_WARM, solid=True)
            self.npc_spawns = [
                {"id": "hl_commander_in", "kind": "gothic_soldier", "name": "Captain Corin", "tx": 20.5, "ty": 14.4, "role": "commander"},
            ]
        else:  # inn
            # Warm woven rugs (non-blocking), animated hearth fireplace, wooden bar counter & tavern tables
            self.ground_debris.append(("inn_rug", 20.5 * TILE, 17.2 * TILE, 0))
            self.ground_debris.append(("inn_rug", 15.8 * TILE, 16.8 * TILE, 1))
            self.ground_debris.append(("inn_rug", 25.2 * TILE, 16.8 * TILE, 1))
            self._add_prop("hearth_fireplace", 15.0 * TILE, 12.2 * TILE, 0, light=LIGHT_HL_FORGE, solid=True,
                           solid_rect=pygame.Rect(int(15.0 * TILE - 26), int(12.2 * TILE - 20), 52, 18))
            self._add_prop("bar_counter", 20.5 * TILE, 13.0 * TILE, 0, light=LIGHT_HL_WARM, solid=True,
                           solid_rect=pygame.Rect(int(20.5 * TILE - 54), int(13.0 * TILE - 18), 108, 16))
            self._add_prop("wine_barrel_rack", 26.8 * TILE, 12.6 * TILE, 0, solid=True)
            self._add_prop("bookshelf_mini", 13.5 * TILE, 19.8 * TILE, 0, solid=True)
            self._add_prop("tavern_table", 15.8 * TILE, 16.8 * TILE, 0, light=LIGHT_HL_SOFT, solid=True,
                           solid_rect=pygame.Rect(int(15.8 * TILE - 28), int(16.8 * TILE - 16), 56, 14))
            self._add_prop("tavern_table", 25.2 * TILE, 16.8 * TILE, 0, light=LIGHT_HL_SOFT, solid=True,
                           solid_rect=pygame.Rect(int(25.2 * TILE - 28), int(16.8 * TILE - 16), 56, 14))
            for (bx, by) in ((15.8, 18.0), (25.2, 18.0)):
                self._add_prop("wooden_bench", bx * TILE, by * TILE, 0, solid=True)
            for (lx, ly) in ((17.5, 11.8), (23.5, 11.8)):
                self._add_prop("lantern_post", lx * TILE, ly * TILE, 0, light=LIGHT_HL_WARM, solid=True)
            self.npc_spawns = [
                {"id": "hl_innkeeper_in", "kind": "villager_b", "name": "Innkeeper Rolf", "tx": 20.5, "ty": 14.3, "role": "innkeeper"},
            ]

    def _bake_chunks(self):
        super()._bake_chunks()
        debris = getattr(self, "ground_debris", None)
        if not debris:
            return
        from highland_sprites import highland_prop_art
        for (kind, wx, wy, var) in debris:
            img = highland_prop_art(kind, var, 0)
            if img is None:
                continue
            w, h = img.get_size()
            x0 = int(wx - w // 2)
            y0 = int(wy - h // 2)
            cx0 = max(0, x0 // CHUNK_PX)
            cy0 = max(0, y0 // CHUNK_PX)
            cx1 = (x0 + w - 1) // CHUNK_PX
            cy1 = (y0 + h - 1) // CHUNK_PX
            for cy in range(cy0, cy1 + 1):
                for cx in range(cx0, cx1 + 1):
                    cs = self.chunks.get((cx, cy))
                    if cs is not None:
                        cs.blit(img, (x0 - cx * CHUNK_PX, y0 - cy * CHUNK_PX))

    def _add_prop(self, kind, x, y, variant=0, light=None, solid=False, solid_rect=None):
        from world_map import Prop
        from sprites import PROP_FRAMES, prop_surface
        from highland_sprites import HIGHLAND_PROP_FRAMES, highland_prop_art
        frames, fps = PROP_FRAMES.get(kind, HIGHLAND_PROP_FRAMES.get(kind, (1, 1)))
        img = prop_surface(kind, variant, 0)
        if img is None:
            img = highland_prop_art(kind, variant, 0)
        if img is None:
            return None
        w, h = img.get_size()
        draw_rect = pygame.Rect(int(x - w // 2), int(y - h), w, h)
        sr = None
        if solid:
            sr = solid_rect if solid_rect is not None else pygame.Rect(int(x - 14), int(y - 16), 28, 16)
        idx = len(self.props)
        p = Prop(kind, variant, x, y, frames, fps, light, draw_rect, bool(sr))
        self.props.append(p)
        self.prop_cells.setdefault((int(x // TILE), int((y - 1) // TILE)), []).append(idx)
        if sr is not None:
            self._add_collider(sr, ("prop", idx))
        return p
