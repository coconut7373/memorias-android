"""Lightweight JSON map loader and Pause-menu Kivy map widget for Memorias."""
from __future__ import annotations

import json
import os
from typing import Any, Dict, List, Optional, Sequence, Tuple

ZONE_IDS: Tuple[str, ...] = ("citadel", "highland", "mirewood", "maniac")
_DEFAULT_MAPS_DIR = os.path.join("assets", "maps")
_MAP_CACHE: Dict[Tuple[str, str], Optional[Dict[str, Any]]] = {}

_TILE_COLORS: Dict[str, Tuple[float, float, float, float]] = {
    "stone": (0.28, 0.30, 0.34, 1.0),
    "grass_alt": (0.22, 0.40, 0.22, 1.0),
    "grass": (0.18, 0.36, 0.20, 1.0),
    "dirt": (0.34, 0.26, 0.19, 1.0),
    "sand": (0.58, 0.50, 0.34, 1.0),
    "path": (0.48, 0.42, 0.32, 1.0),
    "road": (0.48, 0.42, 0.32, 1.0),
    "water": (0.14, 0.32, 0.52, 1.0),
    "wall": (0.12, 0.13, 0.17, 1.0),
    "void": (0.06, 0.07, 0.10, 1.0),
    "floor": (0.26, 0.28, 0.33, 1.0),
}
_DEFAULT_TILE = (0.22, 0.24, 0.29, 1.0)
_BG = (0.07, 0.08, 0.11, 1.0)
_BORDER = (0.28, 0.33, 0.42, 1.0)
_PLAYER = (0.94, 0.76, 0.36, 1.0)
_WS_ON = (0.36, 0.86, 0.96, 1.0)
_WS_OFF = (0.50, 0.54, 0.62, 0.9)
_POI = (0.85, 0.65, 0.26, 0.85)


def clear_map_cache() -> None:
    """Drop all cached zone maps."""
    _MAP_CACHE.clear()


def _resolve_map_path(zone_id: str, base_dir: str) -> Optional[str]:
    fname = f"{zone_id}.json"
    here = os.path.dirname(os.path.abspath(__file__))
    for path in (os.path.join(base_dir, fname), os.path.join(here, base_dir, fname)):
        if os.path.isfile(path):
            return path
    return None


def _normalize_tiles(raw_tiles: Any) -> List[List[str]]:
    if not isinstance(raw_tiles, list):
        return []
    out: List[List[str]] = []
    for row in raw_tiles:
        if isinstance(row, list):
            out.append([str(c) for c in row])
        elif isinstance(row, str):
            out.append(list(row))
    return out


def _normalize_zone(zone_id: str, raw: Dict[str, Any]) -> Dict[str, Any]:
    tiles = _normalize_tiles(raw.get("tiles"))
    height = int(raw.get("height") or len(tiles) or 0)
    width = int(raw.get("width") or (len(tiles[0]) if tiles else 0))
    tile_size = max(1, int(raw.get("tile_size") or 32))
    ps = raw.get("player_start")
    start_xy = (float(ps[0]), float(ps[1])) if isinstance(ps, (list, tuple)) and len(ps) >= 2 else None
    return {
        "zone_id": str(raw.get("zone_id") or zone_id),
        "name": str(raw.get("name") or zone_id.replace("_", " ").title()),
        "width": max(0, width),
        "height": max(0, height),
        "tile_size": tile_size,
        "tiles": tiles,
        "player_start": start_xy,
        "waystones": list(raw.get("waystones") or ()),
        "pois": list(raw.get("pois") or ()),
    }


def load_zone_map(
    zone_id: str,
    base_dir: str = _DEFAULT_MAPS_DIR,
    use_cache: bool = True,
) -> Optional[Dict[str, Any]]:
    """Read and cache ``assets/maps/<zone_id>.json``; return ``None`` if missing."""
    key_id = str(zone_id or "").strip().lower()
    if key_id not in ZONE_IDS:
        return None
    cache_key = (os.path.normpath(base_dir), key_id)
    if use_cache and cache_key in _MAP_CACHE:
        return _MAP_CACHE[cache_key]
    path = _resolve_map_path(key_id, base_dir)
    if path is None:
        _MAP_CACHE[cache_key] = None
        return None
    try:
        with open(path, "r", encoding="utf-8") as fh:
            raw = json.load(fh)
    except (OSError, ValueError, TypeError):
        _MAP_CACHE[cache_key] = None
        return None
    if not isinstance(raw, dict):
        _MAP_CACHE[cache_key] = None
        return None
    data = _normalize_zone(key_id, raw)
    _MAP_CACHE[cache_key] = data
    return data


def _extract_xy(entry: Any) -> Optional[Tuple[float, float]]:
    if isinstance(entry, dict):
        if "x" in entry and "y" in entry:
            return float(entry["x"]), float(entry["y"])
        pos = entry.get("pos")
        return (float(pos[0]), float(pos[1])) if isinstance(pos, (list, tuple)) and len(pos) >= 2 else None
    if isinstance(entry, (list, tuple)) and len(entry) >= 2:
        return float(entry[0]), float(entry[1])
    if hasattr(entry, "x") and hasattr(entry, "y"):
        return float(getattr(entry, "x")), float(getattr(entry, "y"))
    return None


def _is_unlocked(entry: Any) -> bool:
    return bool(entry.get("unlocked", False)) if isinstance(entry, dict) else bool(getattr(entry, "unlocked", False))


def _to_tile_xy(x: float, y: float, map_w: int, map_h: int, tile_size: int) -> Tuple[float, float]:
    if x > map_w or y > map_h:
        x, y = x / float(tile_size), y / float(tile_size)
    return max(0.0, min(float(map_w), x)), max(0.0, min(float(map_h), y))


def _tile_color(tile: str) -> Tuple[float, float, float, float]:
    low = tile.lower()
    if low.startswith("tile_"):
        low = low[5:]
    if low in _TILE_COLORS:
        return _TILE_COLORS[low]
    for key, rgba in _TILE_COLORS.items():
        if key in low:
            return rgba
    return _DEFAULT_TILE


def build_pause_map_widget(
    zone_data: Optional[Dict[str, Any]],
    player_pos: Any,
    waystones: Optional[Sequence[Any]] = None,
    size_hint: Tuple[Optional[float], Optional[float]] = (1, 1),
) -> Any:
    """Build a Kivy ``Widget`` rendering the zone overview for the Pause menu."""
    from kivy.graphics import Color, Ellipse, Line, Rectangle
    from kivy.uix.widget import Widget

    class _PauseMapWidget(Widget):
        def __init__(self) -> None:
            super().__init__(size_hint=size_hint)
            self._zone = zone_data
            self._player_pos = player_pos
            self._waystones: List[Any] = list(waystones or ())
            self.bind(pos=self._redraw, size=self._redraw)
            self._redraw()

        def update_markers(
            self,
            player_pos: Any = None,
            waystones: Optional[Sequence[Any]] = None,
        ) -> None:
            if player_pos is not None:
                self._player_pos = player_pos
            if waystones is not None:
                self._waystones = list(waystones)
            self._redraw()

        def _redraw(self, *_: Any) -> None:
            self.canvas.clear()
            wx, wy, ww, wh = float(self.x), float(self.y), float(self.width), float(self.height)
            if ww <= 2.0 or wh <= 2.0:
                return
            with self.canvas:
                Color(*_BG)
                Rectangle(pos=(wx, wy), size=(ww, wh))
                Color(*_BORDER)
                Line(rectangle=(wx + 0.5, wy + 0.5, ww - 1.0, wh - 1.0), width=1.2)
                zone = self._zone
                if not zone:
                    return
                tiles = zone.get("tiles") or ()
                map_h = int(zone.get("height") or len(tiles))
                map_w = int(zone.get("width") or (len(tiles[0]) if tiles else 0))
                tile_size = int(zone.get("tile_size") or 32)
                if map_w <= 0 or map_h <= 0:
                    return
                pad = 6.0
                scale = min(max(1.0, ww - 2.0 * pad) / map_w, max(1.0, wh - 2.0 * pad) / map_h)
                ox, oy = wx + (ww - map_w * scale) * 0.5, wy + (wh - map_h * scale) * 0.5
                for ty, row in enumerate(tiles):
                    py = oy + (map_h - 1 - ty) * scale
                    for tx, cell in enumerate(row):
                        Color(*_tile_color(str(cell)))
                        Rectangle(pos=(ox + tx * scale, py), size=(scale + 0.35, scale + 0.35))
                for poi in zone.get("pois") or ():
                    xy = _extract_xy(poi)
                    if xy is not None:
                        tx, ty = _to_tile_xy(xy[0], xy[1], map_w, map_h, tile_size)
                        r = max(2.2, scale * 0.45)
                        Color(*_POI)
                        Ellipse(pos=(ox + tx * scale - r, oy + (map_h - ty) * scale - r), size=(r * 2, r * 2))
                for ws in self._waystones or zone.get("waystones") or ():
                    xy = _extract_xy(ws)
                    if xy is not None:
                        tx, ty = _to_tile_xy(xy[0], xy[1], map_w, map_h, tile_size)
                        r = max(3.5, scale * 0.65)
                        cx, cy = ox + tx * scale, oy + (map_h - ty) * scale
                        Color(*(_WS_ON if _is_unlocked(ws) else _WS_OFF))
                        Ellipse(pos=(cx - r, cy - r), size=(r * 2, r * 2))
                        Color(0.05, 0.06, 0.09, 1.0)
                        Line(circle=(cx, cy, r), width=1.0)
                pxy = _extract_xy(self._player_pos) or zone.get("player_start")
                if pxy is not None:
                    tx, ty = _to_tile_xy(pxy[0], pxy[1], map_w, map_h, tile_size)
                    r = max(4.2, scale * 0.85)
                    cx, cy = ox + tx * scale, oy + (map_h - ty) * scale
                    Color(*_PLAYER)
                    Ellipse(pos=(cx - r, cy - r), size=(r * 2, r * 2))
                    Color(1.0, 1.0, 1.0, 0.95)
                    Line(circle=(cx, cy, r), width=1.25)

    return _PauseMapWidget()