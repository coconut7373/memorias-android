"""
world_renderer.py — OpenGL ES 2 chunk-cached world renderer for Memorias (Kivy).

Features:
- True aspect-ratio fill (no black bars on 20:9 displays like 1080x2400) with
  consistent world zoom scale.
- 16x16 tile chunk caching baked once to offscreen FBO textures (single quad
  per visible chunk), with LRU eviction and per-frame bake throttling.
- Strict world-space frustum culling for chunks, props, and dynamic entities.
- Pooled, reused Canvas instructions for Y-sorted dynamic entities (player,
  enemies, NPCs, interactables, chests, portals) — zero per-frame widget churn.
- Built-in Citadel, Highland, and Mirewood zone themes.
- Lightweight draw-time measurement hook (ms) for FPS/profiler HUDs.
"""

from __future__ import annotations

import time
from collections import OrderedDict
from dataclasses import dataclass
from typing import Any, Callable, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

from kivy.graphics import (
    ClearBuffers,
    ClearColor,
    Color,
    InstructionGroup,
    PopMatrix,
    PushMatrix,
    Rectangle,
    Scale,
    Translate,
)
from kivy.graphics.fbo import Fbo
from kivy.graphics.texture import Texture
from kivy.uix.widget import Widget

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

CHUNK_SIZE: int = 16  # Tiles per chunk axis (16x16)
DEFAULT_TILE_SIZE: int = 32  # World pixels per tile

# Texture UV conventions in Kivy OpenGL ES 2:
# - Image-loaded PNG textures are top-down in memory (V flipped).
# - FBO-rendered textures are bottom-up in OpenGL (standard V).
TEX_COORDS_NORMAL: Tuple[float, ...] = (0.0, 1.0, 1.0, 1.0, 1.0, 0.0, 0.0, 0.0)
TEX_COORDS_FLIP_X: Tuple[float, ...] = (1.0, 1.0, 0.0, 1.0, 0.0, 0.0, 1.0, 0.0)
TEX_COORDS_FBO: Tuple[float, ...] = (0.0, 0.0, 1.0, 0.0, 1.0, 1.0, 0.0, 1.0)

RGBA = Tuple[float, float, float, float]


# ---------------------------------------------------------------------------
# Zone themes (Citadel, Highland, Mirewood)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ZoneTheme:
    zone_id: str
    bg_rgba: RGBA
    ambient_rgba: RGBA
    fog_rgba: RGBA
    tile_colors: Mapping[Any, RGBA]
    default_tile_rgba: RGBA


ZONE_THEMES: Dict[str, ZoneTheme] = {
    "citadel": ZoneTheme(
        zone_id="citadel",
        bg_rgba=(0.08, 0.09, 0.13, 1.0),
        ambient_rgba=(0.98, 0.96, 1.00, 1.0),
        fog_rgba=(0.12, 0.14, 0.22, 0.08),
        default_tile_rgba=(0.30, 0.31, 0.36, 1.0),
        tile_colors={
            0: (0.24, 0.25, 0.30, 1.0),  # Void / deep stone
            1: (0.42, 0.43, 0.48, 1.0),  # Cobble / flagstone
            2: (0.56, 0.54, 0.50, 1.0),  # Marble / courtyard path
            3: (0.18, 0.19, 0.24, 1.0),  # Wall / battlement
            4: (0.14, 0.26, 0.42, 1.0),  # Fountain / moat water
            5: (0.64, 0.52, 0.30, 1.0),  # Trim / carpet / brass
            "floor": (0.42, 0.43, 0.48, 1.0),
            "road": (0.56, 0.54, 0.50, 1.0),
            "wall": (0.18, 0.19, 0.24, 1.0),
            "water": (0.14, 0.26, 0.42, 1.0),
            "carpet": (0.55, 0.18, 0.22, 1.0),
        },
    ),
    "highland": ZoneTheme(
        zone_id="highland",
        bg_rgba=(0.10, 0.16, 0.14, 1.0),
        ambient_rgba=(1.00, 0.98, 0.92, 1.0),
        fog_rgba=(0.76, 0.86, 0.90, 0.06),
        default_tile_rgba=(0.28, 0.44, 0.25, 1.0),
        tile_colors={
            0: (0.18, 0.30, 0.18, 1.0),  # Deep turf
            1: (0.29, 0.47, 0.24, 1.0),  # Grass
            2: (0.54, 0.46, 0.34, 1.0),  # Dirt trail
            3: (0.38, 0.39, 0.37, 1.0),  # Cliff / rock
            4: (0.16, 0.39, 0.54, 1.0),  # Stream / lake
            5: (0.42, 0.56, 0.28, 1.0),  # Meadow highlight
            "grass": (0.29, 0.47, 0.24, 1.0),
            "road": (0.54, 0.46, 0.34, 1.0),
            "wall": (0.38, 0.39, 0.37, 1.0),
            "water": (0.16, 0.39, 0.54, 1.0),
            "bridge": (0.46, 0.34, 0.22, 1.0),
        },
    ),
    "mirewood": ZoneTheme(
        zone_id="mirewood",
        bg_rgba=(0.05, 0.08, 0.07, 1.0),
        ambient_rgba=(0.82, 0.92, 0.86, 1.0),
        fog_rgba=(0.14, 0.24, 0.18, 0.16),
        default_tile_rgba=(0.17, 0.24, 0.18, 1.0),
        tile_colors={
            0: (0.09, 0.13, 0.10, 1.0),  # Deep bog shadow
            1: (0.18, 0.25, 0.18, 1.0),  # Mossy ground
            2: (0.28, 0.24, 0.18, 1.0),  # Mud path
            3: (0.12, 0.17, 0.13, 1.0),  # Brambles / deadwood
            4: (0.11, 0.22, 0.20, 1.0),  # Murky water
            5: (0.26, 0.34, 0.22, 1.0),  # Lichen / fern patch
            "moss": (0.18, 0.25, 0.18, 1.0),
            "road": (0.28, 0.24, 0.18, 1.0),
            "wall": (0.12, 0.17, 0.13, 1.0),
            "water": (0.11, 0.22, 0.20, 1.0),
            "bridge": (0.32, 0.25, 0.17, 1.0),
        },
    ),
}

ENTITY_FALLBACK_COLORS: Dict[str, RGBA] = {
    "player": (0.95, 0.86, 0.35, 1.0),
    "enemy": (0.86, 0.28, 0.28, 1.0),
    "npc": (0.34, 0.72, 0.92, 1.0),
    "interactable": (0.72, 0.56, 0.92, 1.0),
    "chest": (0.88, 0.62, 0.18, 1.0),
    "portal": (0.28, 0.94, 0.82, 1.0),
    "prop": (0.32, 0.42, 0.30, 1.0),
}


def get_zone_theme(zone_id: str) -> ZoneTheme:
    key = (zone_id or "citadel").strip().lower()
    return ZONE_THEMES.get(key, ZONE_THEMES["citadel"])


# ---------------------------------------------------------------------------
# Profiler stats
# ---------------------------------------------------------------------------

class RenderStats:
    """Zero-dict-allocation stats container read by the FPS/profiler HUD."""

    __slots__ = (
        "zone",
        "frame_ms",
        "avg_frame_ms",
        "cull_ms",
        "bake_ms",
        "sort_ms",
        "submit_ms",
        "chunks_visible",
        "chunks_drawn",
        "chunks_baked",
        "chunks_cached",
        "entities_total",
        "entities_visible",
        "entities_culled",
        "pool_active",
        "pool_capacity",
        "zoom",
    )

    def __init__(self) -> None:
        self.zone: str = "citadel"
        self.frame_ms: float = 0.0
        self.avg_frame_ms: float = 0.0
        self.cull_ms: float = 0.0
        self.bake_ms: float = 0.0
        self.sort_ms: float = 0.0
        self.submit_ms: float = 0.0
        self.chunks_visible: int = 0
        self.chunks_drawn: int = 0
        self.chunks_baked: int = 0
        self.chunks_cached: int = 0
        self.entities_total: int = 0
        self.entities_visible: int = 0
        self.entities_culled: int = 0
        self.pool_active: int = 0
        self.pool_capacity: int = 0
        self.zoom: float = 1.0

    def to_hud_text(self) -> str:
        return (
            f"{self.zone.title()} | {self.avg_frame_ms:.2f}ms "
            f"(c:{self.cull_ms:.2f} b:{self.bake_ms:.2f} "
            f"s:{self.sort_ms:.2f} g:{self.submit_ms:.2f}) | "
            f"chk {self.chunks_drawn}/{self.chunks_cached} | "
            f"ent {self.entities_visible}/{self.entities_total}"
        )


# ---------------------------------------------------------------------------
# Pooled Canvas quad slot
# ---------------------------------------------------------------------------

class _QuadSlot:
    """Reusable (Color, Rectangle) group attached/detached from a Canvas layer."""

    __slots__ = ("group", "color", "rect", "attached")

    def __init__(self) -> None:
        self.group = InstructionGroup()
        self.color = Color(1.0, 1.0, 1.0, 1.0)
        self.rect = Rectangle(pos=(0.0, 0.0), size=(0.0, 0.0))
        self.group.add(self.color)
        self.group.add(self.rect)
        self.attached: bool = False


class _QuadPool:
    """Fixed-growth instruction pool that never allocates per frame."""

    __slots__ = ("layer", "slots", "active_count")

    def __init__(self, layer: InstructionGroup, initial_capacity: int = 64) -> None:
        self.layer = layer
        self.slots: List[_QuadSlot] = [_QuadSlot() for _ in range(initial_capacity)]
        self.active_count: int = 0

    def ensure_capacity(self, needed: int) -> None:
        if needed <= len(self.slots):
            return
        grow_to = max(needed, len(self.slots) * 2)
        for _ in range(grow_to - len(self.slots)):
            self.slots.append(_QuadSlot())

    def set_slot(
        self,
        index: int,
        x: float,
        y: float,
        w: float,
        h: float,
        rgba: RGBA,
        texture: Optional[Texture],
        tex_coords: Tuple[float, ...],
    ) -> None:
        slot = self.slots[index]
        c = slot.color
        if c.rgba != rgba:
            c.rgba = rgba
        r = slot.rect
        r.pos = (x, y)
        r.size = (w, h)
        if r.texture is not texture:
            r.texture = texture
        if r.tex_coords != tex_coords:
            r.tex_coords = tex_coords

    def sync_active(self, new_count: int) -> None:
        """Attach newly needed slots and detach unused slots so culled quads never hit GPU."""
        prev = self.active_count
        if new_count > prev:
            for i in range(prev, new_count):
                slot = self.slots[i]
                if not slot.attached:
                    self.layer.add(slot.group)
                    slot.attached = True
        elif new_count < prev:
            for i in range(new_count, prev):
                slot = self.slots[i]
                if slot.attached:
                    self.layer.remove(slot.group)
                    slot.attached = False
        self.active_count = new_count

    def clear_all(self) -> None:
        self.sync_active(0)


# ---------------------------------------------------------------------------
# Renderable entity record (reused list; avoids dict churn)
# ---------------------------------------------------------------------------

class _DrawItem:
    __slots__ = (
        "sort_y",
        "z_bias",
        "x",
        "y",
        "w",
        "h",
        "rgba",
        "texture",
        "tex_coords",
        "has_shadow",
        "shadow_w",
        "shadow_h",
    )

    def __init__(self) -> None:
        self.sort_y: float = 0.0
        self.z_bias: float = 0.0
        self.x: float = 0.0
        self.y: float = 0.0
        self.w: float = 0.0
        self.h: float = 0.0
        self.rgba: RGBA = (1.0, 1.0, 1.0, 1.0)
        self.texture: Optional[Texture] = None
        self.tex_coords: Tuple[float, ...] = TEX_COORDS_NORMAL
        self.has_shadow: bool = False
        self.shadow_w: float = 0.0
        self.shadow_h: float = 0.0


# ---------------------------------------------------------------------------
# Baked 16x16 tile chunk
# ---------------------------------------------------------------------------

class _TileChunk:
    """16x16 tile chunk rendered once into a GPU FBO texture."""

    __slots__ = ("cx", "cy", "fbo", "texture", "dirty")

    def __init__(self, cx: int, cy: int, chunk_px: int) -> None:
        self.cx = cx
        self.cy = cy
        self.fbo = Fbo(
            size=(chunk_px, chunk_px),
            with_depthbuffer=False,
            with_stencilbuffer=False,
        )
        tex = self.fbo.texture
        tex.mag_filter = "nearest"
        tex.min_filter = "nearest"
        self.texture: Texture = tex
        self.dirty: bool = True

    def bake(
        self,
        tiles: Sequence[Sequence[Any]],
        map_w: int,
        map_h: int,
        tile_size: int,
        theme: ZoneTheme,
        tile_textures: Optional[Mapping[Any, Texture]],
        y_down: bool,
    ) -> None:
        start_tx = self.cx * CHUNK_SIZE
        start_ty = self.cy * CHUNK_SIZE
        end_tx = min(start_tx + CHUNK_SIZE, map_w)
        end_ty = min(start_ty + CHUNK_SIZE, map_h)

        self.fbo.clear()
        with self.fbo:
            ClearColor(0.0, 0.0, 0.0, 0.0)
            ClearBuffers()

            ambient = theme.ambient_rgba
            for ty in range(start_ty, end_ty):
                row = tiles[ty]
                local_ty = ty - start_ty
                # Keep chunk FBO visually right-side up in Kivy's Y-up world space
                py = (
                    (CHUNK_SIZE - 1 - local_ty) * tile_size
                    if y_down
                    else local_ty * tile_size
                )
                for tx in range(start_tx, end_tx):
                    tile_id = row[tx]
                    if tile_id is None:
                        continue
                    px = (tx - start_tx) * tile_size
                    tex = tile_textures.get(tile_id) if tile_textures else None
                    if tex is not None:
                        Color(*ambient)
                        Rectangle(
                            texture=tex,
                            pos=(px, py),
                            size=(tile_size, tile_size),
                            tex_coords=TEX_COORDS_NORMAL,
                        )
                    else:
                        base = theme.tile_colors.get(tile_id, theme.default_tile_rgba)
                        # Subtle checkerboard micro-contrast for untextured fallback tiles
                        shade = 1.0 if ((tx + ty) & 1) == 0 else 0.94
                        Color(
                            base[0] * ambient[0] * shade,
                            base[1] * ambient[1] * shade,
                            base[2] * ambient[2] * shade,
                            base[3],
                        )
                        Rectangle(pos=(px, py), size=(tile_size, tile_size))

        self.fbo.draw()
        self.dirty = False


# ---------------------------------------------------------------------------
# Main WorldRenderer widget
# ---------------------------------------------------------------------------

class WorldRenderer(Widget):
    """
    OpenGL ES 2 world renderer for Memorias.

    Coordinate model:
    - Set `y_down=True` (default) when your game logic uses Pygame-style Y-down
      world coordinates (y=0 at top edge of the map, increasing downward).
      Entities are Y-sorted ascending so higher Y draws in front.
    - Set `y_down=False` if your ported logic uses Y-up world coordinates
      (y=0 at bottom edge, increasing upward). Entities are Y-sorted descending
      so lower Y draws in front.
    """

    def __init__(
        self,
        tile_size: int = DEFAULT_TILE_SIZE,
        base_view_height: float = 360.0,
        min_zoom: float = 1.0,
        max_zoom: float = 4.0,
        cull_margin: float = 32.0,
        y_down: bool = True,
        max_bakes_per_frame: int = 3,
        max_cached_chunks: int = 64,
        on_stats: Optional[Callable[[RenderStats], None]] = None,
        **kwargs: Any,
    ) -> None:
        super().__init__(**kwargs)

        self.tile_size: int = tile_size
        self.base_view_height: float = base_view_height
        self.min_zoom: float = min_zoom
        self.max_zoom: float = max_zoom
        self.cull_margin: float = cull_margin
        self.y_down: bool = y_down
        self.max_bakes_per_frame: int = max_bakes_per_frame
        self.max_cached_chunks: int = max_cached_chunks
        self.on_stats = on_stats

        # Zone & map state
        self._theme: ZoneTheme = ZONE_THEMES["citadel"]
        self._tiles: Sequence[Sequence[Any]] = ()
        self._tile_textures: Optional[Mapping[Any, Texture]] = None
        self._map_w_tiles: int = 0
        self._map_h_tiles: int = 0
        self._map_w_px: float = 0.0
        self._map_h_px: float = 0.0
        self._chunks_x: int = 0
        self._chunks_y: int = 0

        # Camera state (world space center + computed zoom)
        self.cam_x: float = 0.0
        self.cam_y: float = 0.0
        self.zoom: float = 1.0
        self.user_zoom_mul: float = 1.0

        # LRU cache of baked 16x16 FBO chunks keyed by (cx, cy)
        self._chunk_cache: "OrderedDict[Tuple[int, int], _TileChunk]" = OrderedDict()

        # Reusable draw-item scratch buffer (avoids per-frame allocation)
        self._item_pool: List[_DrawItem] = [_DrawItem() for _ in range(128)]
        self._visible_items: List[_DrawItem] = []

        # Profiler stats
        self.stats = RenderStats()

        # Build persistent Canvas instruction hierarchy (no per-frame rebuild)
        self._bg_color = Color(*self._theme.bg_rgba)
        self._bg_rect = Rectangle(pos=self.pos, size=self.size)

        self._cam_center_tr = Translate(0.0, 0.0, 0.0)
        self._cam_scale = Scale(1.0, 1.0, 1.0)
        self._cam_world_tr = Translate(0.0, 0.0, 0.0)

        self._chunk_layer = InstructionGroup()
        self._shadow_layer = InstructionGroup()
        self._entity_layer = InstructionGroup()

        self._chunk_pool = _QuadPool(self._chunk_layer, initial_capacity=32)
        self._shadow_pool = _QuadPool(self._shadow_layer, initial_capacity=64)
        self._entity_pool = _QuadPool(self._entity_layer, initial_capacity=128)

        self._fog_color = Color(*self._theme.fog_rgba)
        self._fog_rect = Rectangle(pos=self.pos, size=self.size)

        with self.canvas:
            self.canvas.add(self._bg_color)
            self.canvas.add(self._bg_rect)
            PushMatrix()
            self.canvas.add(self._cam_center_tr)
            self.canvas.add(self._cam_scale)
            self.canvas.add(self._cam_world_tr)
            self.canvas.add(self._chunk_layer)
            self.canvas.add(self._shadow_layer)
            self.canvas.add(self._entity_layer)
            PopMatrix()
            self.canvas.add(self._fog_color)
            self.canvas.add(self._fog_rect)

        self.bind(pos=self._on_geometry_change, size=self._on_geometry_change)
        self._on_geometry_change()

    # ------------------------------------------------------------------
    # Viewport / true aspect-ratio camera math
    # ------------------------------------------------------------------

    def _on_geometry_change(self, *_args: Any) -> None:
        w, h = float(self.width), float(self.height)
        self._bg_rect.pos = (self.x, self.y)
        self._bg_rect.size = (w, h)
        self._fog_rect.pos = (self.x, self.y)
        self._fog_rect.size = (w, h)

        # Keep world zoom scale consistent across aspect ratios:
        # On 20:9 landscape (2400x1080) or portrait (1080x2400), anchor zoom to
        # the shorter display dimension so the player sees the same physical
        # world scale with zero black bars — the longer axis simply shows more
        # world instead of letterboxing.
        ref_dim = max(1.0, min(w, h))
        computed = (ref_dim / max(1.0, self.base_view_height)) * self.user_zoom_mul
        self.zoom = max(self.min_zoom, min(self.max_zoom, computed))

        self._cam_center_tr.x = self.x + w * 0.5
        self._cam_center_tr.y = self.y + h * 0.5
        self._cam_scale.x = self.zoom
        self._cam_scale.y = self.zoom

    def set_user_zoom(self, multiplier: float) -> None:
        self.user_zoom_mul = max(0.5, min(3.0, multiplier))
        self._on_geometry_change()

    def screen_to_world(self, sx: float, sy: float) -> Tuple[float, float]:
        """Convert Kivy widget touch coordinates to world coordinates."""
        wx = self.cam_x + (sx - (self.x + self.width * 0.5)) / self.zoom
        gl_dy = (sy - (self.y + self.height * 0.5)) / self.zoom
        if self.y_down:
            wy = self.cam_y - gl_dy
        else:
            wy = self.cam_y + gl_dy
        return wx, wy

    def _world_to_gl_y(self, world_y: float) -> float:
        return (self._map_h_px - world_y) if self.y_down else world_y

    # ------------------------------------------------------------------
    # Zone & map loading / chunk cache management
    # ------------------------------------------------------------------

    def set_zone(
        self,
        zone_id: str,
        tiles: Optional[Sequence[Sequence[Any]]] = None,
        tile_textures: Optional[Mapping[Any, Texture]] = None,
        prebake_around: Optional[Tuple[float, float]] = None,
    ) -> None:
        """Switch active zone theme (Citadel, Highland, Mirewood) and reset chunk cache."""
        self._theme = get_zone_theme(zone_id)
        self._bg_color.rgba = self._theme.bg_rgba
        self._fog_color.rgba = self._theme.fog_rgba
        self.stats.zone = self._theme.zone_id

        if tiles is not None:
            self._tiles = tiles
            self._map_h_tiles = len(tiles)
            self._map_w_tiles = len(tiles[0]) if self._map_h_tiles > 0 else 0
            self._map_w_px = float(self._map_w_tiles * self.tile_size)
            self._map_h_px = float(self._map_h_tiles * self.tile_size)
            self._chunks_x = (self._map_w_tiles + CHUNK_SIZE - 1) // CHUNK_SIZE
            self._chunks_y = (self._map_h_tiles + CHUNK_SIZE - 1) // CHUNK_SIZE

        if tile_textures is not None:
            self._tile_textures = tile_textures

        self.clear_chunk_cache()

        if prebake_around is not None and self._tiles:
            self.cam_x, self.cam_y = prebake_around
            self._clamp_camera()
            self._update_chunks(force_bake_all_visible=True)

    def invalidate_chunk(self, cx: int, cy: int) -> None:
        chunk = self._chunk_cache.get((cx, cy))
        if chunk is not None:
            chunk.dirty = True

    def invalidate_tile(self, tx: int, ty: int) -> None:
        self.invalidate_chunk(tx // CHUNK_SIZE, ty // CHUNK_SIZE)

    def clear_chunk_cache(self) -> None:
        self._chunk_pool.clear_all()
        self._chunk_cache.clear()

    def _get_or_create_chunk(self, cx: int, cy: int) -> _TileChunk:
        key = (cx, cy)
        chunk = self._chunk_cache.get(key)
        if chunk is not None:
            self._chunk_cache.move_to_end(key)
            return chunk

        chunk_px = CHUNK_SIZE * self.tile_size
        chunk = _TileChunk(cx, cy, chunk_px)
        self._chunk_cache[key] = chunk

        # Evict least-recently-used chunk when over cache budget
        while len(self._chunk_cache) > self.max_cached_chunks:
            self._chunk_cache.popitem(last=False)

        return chunk

    # ------------------------------------------------------------------
    # Camera clamping & frustum bounds
    # ------------------------------------------------------------------

    def _clamp_camera(self) -> None:
        half_w = (self.width * 0.5) / self.zoom
        half_h = (self.height * 0.5) / self.zoom

        if self._map_w_px <= half_w * 2.0:
            self.cam_x = self._map_w_px * 0.5
        else:
            self.cam_x = max(half_w, min(self._map_w_px - half_w, self.cam_x))

        if self._map_h_px <= half_h * 2.0:
            self.cam_y = self._map_h_px * 0.5
        else:
            self.cam_y = max(half_h, min(self._map_h_px - half_h, self.cam_y))

    def _view_frustum(self) -> Tuple[float, float, float, float]:
        """Return world-space (left, top/min_y, right, bottom/max_y) with margin."""
        half_w = (self.width * 0.5) / self.zoom + self.cull_margin
        half_h = (self.height * 0.5) / self.zoom + self.cull_margin
        return (
            self.cam_x - half_w,
            self.cam_y - half_h,
            self.cam_x + half_w,
            self.cam_y + half_h,
        )

    # ------------------------------------------------------------------
    # Chunk pass (strict frustum culling + single quad per chunk)
    # ------------------------------------------------------------------

    def _update_chunks(self, force_bake_all_visible: bool = False) -> Tuple[int, int, int]:
        if not self._tiles or self._chunks_x <= 0 or self._chunks_y <= 0:
            self._chunk_pool.sync_active(0)
            return 0, 0, 0

        left, min_y, right, max_y = self._view_frustum()
        chunk_px = float(CHUNK_SIZE * self.tile_size)

        cx_min = max(0, int(left // chunk_px))
        cx_max = min(self._chunks_x - 1, int(right // chunk_px))
        cy_min = max(0, int(min_y // chunk_px))
        cy_max = min(self._chunks_y - 1, int(max_y // chunk_px))

        visible_count = max(0, (cx_max - cx_min + 1) * (cy_max - cy_min + 1))
        self._chunk_pool.ensure_capacity(visible_count)

        drawn = 0
        baked = 0
        bake_budget = visible_count if force_bake_all_visible else self.max_bakes_per_frame
        white: RGBA = (1.0, 1.0, 1.0, 1.0)

        for cy in range(cy_min, cy_max + 1):
            chunk_gl_y = (
                self._map_h_px - (cy + 1) * chunk_px
                if self.y_down
                else cy * chunk_px
            )
            for cx in range(cx_min, cx_max + 1):
                chunk = self._get_or_create_chunk(cx, cy)
                if chunk.dirty and baked < bake_budget:
                    chunk.bake(
                        tiles=self._tiles,
                        map_w=self._map_w_tiles,
                        map_h=self._map_h_tiles,
                        tile_size=self.tile_size,
                        theme=self._theme,
                        tile_textures=self._tile_textures,
                        y_down=self.y_down,
                    )
                    baked += 1

                if not chunk.dirty:
                    self._chunk_pool.set_slot(
                        drawn,
                        cx * chunk_px,
                        chunk_gl_y,
                        chunk_px,
                        chunk_px,
                        white,
                        chunk.texture,
                        TEX_COORDS_FBO,
                    )
                    drawn += 1

        self._chunk_pool.sync_active(drawn)
        return visible_count, drawn, baked

    # ------------------------------------------------------------------
    # Entity collection, frustum culling, Y-sorting & pooled GPU submit
    # ------------------------------------------------------------------

    def _acquire_item(self, idx: int) -> _DrawItem:
        if idx >= len(self._item_pool):
            grow = max(idx + 1, len(self._item_pool) * 2)
            for _ in range(grow - len(self._item_pool)):
                self._item_pool.append(_DrawItem())
        return self._item_pool[idx]

    def _collect_group(
        self,
        entities: Optional[Iterable[Any]],
        kind: str,
        left: float,
        min_y: float,
        right: float,
        max_y: float,
        total_so_far: int,
        visible_list: List[_DrawItem],
        ambient: RGBA,
    ) -> int:
        if not entities:
            return total_so_far

        fallback_rgba = ENTITY_FALLBACK_COLORS.get(kind, (1.0, 1.0, 1.0, 1.0))
        default_shadow = kind in ("player", "enemy", "npc", "chest")

        for ent in entities:
            total_so_far += 1
            if not getattr(ent, "visible", True):
                continue

            ex = float(getattr(ent, "x", 0.0))
            ey = float(getattr(ent, "y", 0.0))
            ew = float(getattr(ent, "width", getattr(ent, "w", self.tile_size)))
            eh = float(getattr(ent, "height", getattr(ent, "h", self.tile_size)))

            # Anchor assumption: (ex, ey) is bottom-center foot position in world space
            box_l = ex - ew * 0.5
            box_r = ex + ew * 0.5
            if self.y_down:
                box_min_y = ey - eh
                box_max_y = ey
            else:
                box_min_y = ey
                box_max_y = ey + eh

            # Strict frustum culling
            if box_r < left or box_l > right or box_max_y < min_y or box_min_y > max_y:
                continue

            item = self._acquire_item(len(visible_list))
            item.sort_y = ey if self.y_down else -ey
            item.z_bias = float(getattr(ent, "z_bias", 0.0))
            item.x = box_l
            item.y = (self._map_h_px - ey) if self.y_down else ey
            item.w = ew
            item.h = eh

            tex: Optional[Texture] = getattr(ent, "texture", None)
            tint = getattr(ent, "color", None)
            if tint is not None:
                item.rgba = (
                    tint[0] * ambient[0],
                    tint[1] * ambient[1],
                    tint[2] * ambient[2],
                    tint[3] if len(tint) > 3 else 1.0,
                )
            elif tex is not None:
                item.rgba = ambient
            else:
                item.rgba = (
                    fallback_rgba[0] * ambient[0],
                    fallback_rgba[1] * ambient[1],
                    fallback_rgba[2] * ambient[2],
                    fallback_rgba[3],
                )

            item.texture = tex
            item.tex_coords = (
                TEX_COORDS_FLIP_X
                if getattr(ent, "flip_x", False)
                else TEX_COORDS_NORMAL
            )
            item.has_shadow = bool(getattr(ent, "cast_shadow", default_shadow))
            item.shadow_w = ew * 0.72
            item.shadow_h = max(4.0, ew * 0.24)
            visible_list.append(item)

        return total_so_far

    # ------------------------------------------------------------------
    # Public per-frame render entry point
    # ------------------------------------------------------------------

    def render(
        self,
        cam_x: float,
        cam_y: float,
        player: Any = None,
        enemies: Optional[Iterable[Any]] = None,
        npcs: Optional[Iterable[Any]] = None,
        interactables: Optional[Iterable[Any]] = None,
        chests: Optional[Iterable[Any]] = None,
        portals: Optional[Iterable[Any]] = None,
        props: Optional[Iterable[Any]] = None,
    ) -> RenderStats:
        """Cull, Y-sort, and update pooled GPU Canvas instructions for this frame."""
        t0 = time.perf_counter()

        self.cam_x = cam_x
        self.cam_y = cam_y
        self._clamp_camera()

        # Apply camera transform (zero GL re-allocation)
        self._cam_world_tr.x = -self.cam_x
        self._cam_world_tr.y = -self._world_to_gl_y(self.cam_y)

        # 1. Chunk pass (cull + bake within budget)
        t_bake_start = time.perf_counter()
        chk_vis, chk_drawn, chk_baked = self._update_chunks()
        t_bake_end = time.perf_counter()

        # 2. Frustum cull dynamic entities & props
        t_cull_start = t_bake_end
        left, min_y, right, max_y = self._view_frustum()
        visible = self._visible_items
        visible.clear()
        ambient = self._theme.ambient_rgba

        total_ent = 0
        if player is not None:
            total_ent = self._collect_group(
                (player,), "player", left, min_y, right, max_y, total_ent, visible, ambient
            )
        total_ent = self._collect_group(
            props, "prop", left, min_y, right, max_y, total_ent, visible, ambient
        )
        total_ent = self._collect_group(
            enemies, "enemy", left, min_y, right, max_y, total_ent, visible, ambient
        )
        total_ent = self._collect_group(
            npcs, "npc", left, min_y, right, max_y, total_ent, visible, ambient
        )
        total_ent = self._collect_group(
            interactables, "interactable", left, min_y, right, max_y, total_ent, visible, ambient
        )
        total_ent = self._collect_group(
            chests, "chest", left, min_y, right, max_y, total_ent, visible, ambient
        )
        total_ent = self._collect_group(
            portals, "portal", left, min_y, right, max_y, total_ent, visible, ambient
        )
        t_cull_end = time.perf_counter()

        # 3. Y-sort ONLY visible dynamic entities
        visible.sort(key=lambda it: (it.sort_y, it.z_bias))
        t_sort_end = time.perf_counter()

        # 4. Submit via pooled Canvas quads (shadows + entities)
        n_vis = len(visible)
        self._entity_pool.ensure_capacity(n_vis)
        self._shadow_pool.ensure_capacity(n_vis)

        shadow_rgba: RGBA = (0.0, 0.0, 0.0, 0.28)
        shadow_idx = 0
        for i in range(n_vis):
            it = visible[i]
            if it.has_shadow:
                self._shadow_pool.set_slot(
                    shadow_idx,
                    it.x + (it.w - it.shadow_w) * 0.5,
                    it.y - it.shadow_h * 0.5,
                    it.shadow_w,
                    it.shadow_h,
                    shadow_rgba,
                    None,
                    TEX_COORDS_NORMAL,
                )
                shadow_idx += 1

            self._entity_pool.set_slot(
                i,
                it.x,
                it.y,
                it.w,
                it.h,
                it.rgba,
                it.texture,
                it.tex_coords,
            )

        self._shadow_pool.sync_active(shadow_idx)
        self._entity_pool.sync_active(n_vis)
        t_end = time.perf_counter()

        # 5. Record profiler stats (EMA smoothed for readable HUD)
        frame_ms = (t_end - t0) * 1000.0
        s = self.stats
        s.frame_ms = frame_ms
        s.avg_frame_ms = frame_ms if s.avg_frame_ms == 0.0 else (s.avg_frame_ms * 0.9 + frame_ms * 0.1)
        s.bake_ms = (t_bake_end - t_bake_start) * 1000.0
        s.cull_ms = (t_cull_end - t_cull_start) * 1000.0
        s.sort_ms = (t_sort_end - t_cull_end) * 1000.0
        s.submit_ms = (t_end - t_sort_end) * 1000.0
        s.chunks_visible = chk_vis
        s.chunks_drawn = chk_drawn
        s.chunks_baked = chk_baked
        s.chunks_cached = len(self._chunk_cache)
        s.entities_total = total_ent
        s.entities_visible = n_vis
        s.entities_culled = total_ent - n_vis
        s.pool_active = n_vis
        s.pool_capacity = len(self._entity_pool.slots)
        s.zoom = self.zoom

        if self.on_stats is not None:
            self.on_stats(s)
        return s