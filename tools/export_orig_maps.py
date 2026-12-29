"""Headless full-map exporter for Memorias (runs on GitHub Actions Ubuntu runner).

Imports the 4 original PC world modules from tools/orig_src/ and exports their
full-size tile grids and placement metadata to:
    assets/maps/{citadel,highland,mirewood,maniac}.json

Usage:
    SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy python tools/export_orig_maps.py
"""
from __future__ import annotations

import json
import os
import sys
import traceback
from typing import Any

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ORIG = os.path.join(ROOT, "tools", "orig_src")
OUT_MAPS = os.path.join(ROOT, "assets", "maps")

os.makedirs(OUT_MAPS, exist_ok=True)

if ORIG not in sys.path:
    sys.path.insert(0, ORIG)


def _json_safe(obj: Any) -> Any:
    """Recursively convert pygame/Python objects into JSON-serializable values."""
    if obj is None or isinstance(obj, (bool, int, float, str)):
        return obj
    if isinstance(obj, dict):
        return {str(k): _json_safe(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple, set, frozenset)):
        return [_json_safe(v) for v in obj]
    if all(hasattr(obj, a) for a in ("x", "y", "w", "h")) and not hasattr(obj, "kind"):
        return {
            "x": int(obj.x),
            "y": int(obj.y),
            "w": int(obj.w),
            "h": int(obj.h),
        }
    if hasattr(obj, "__slots__"):
        return {s: _json_safe(getattr(obj, s)) for s in obj.__slots__ if hasattr(obj, s)}
    if hasattr(obj, "__dict__"):
        return {k: _json_safe(v) for k, v in obj.__dict__.items() if not k.startswith("_")}
    return str(obj)


def _serialize_props(world: Any) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for p in getattr(world, "props", ()) or ():
        if getattr(p, "removed", False):
            continue
        out.append(
            {
                "kind": str(getattr(p, "kind", "")),
                "variant": int(getattr(p, "variant", 0)),
                "x": round(float(getattr(p, "x", 0.0)), 2),
                "y": round(float(getattr(p, "y", 0.0)), 2),
                "solid": bool(getattr(p, "solid", False)),
                "scatter": bool(getattr(p, "scatter", False)),
            }
        )
    return out


def _serialize_portals(world: Any) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for g in getattr(world, "gates", ()) or ():
        entry = _json_safe(g)
        if isinstance(entry, dict):
            entry.setdefault("type", "gate")
        out.append(entry)
    exit_tile = getattr(world, "exit_tile", None)
    if exit_tile is not None:
        out.append({"type": "exit", "tx": exit_tile[0], "ty": exit_tile[1]})
    return out


def _serialize_world(zone_id: str, world: Any) -> dict[str, Any]:
    width = int(getattr(world, "map_w"))
    height = int(getattr(world, "map_h"))
    grid = getattr(world, "grid")
    tiles = [[max(0, min(15, int(t))) for t in row] for row in grid]

    return {
        "zone_id": zone_id,
        "width": width,
        "height": height,
        "tiles": tiles,
        "props": _serialize_props(world),
        "portals": _serialize_portals(world),
        "spawns": {
            "player_start": _json_safe(getattr(world, "player_start", (0.0, 0.0))),
            "npcs": _json_safe(getattr(world, "npc_spawns", [])),
            "enemies": _json_safe(getattr(world, "enemy_spawns", [])),
            "bosses": _json_safe(getattr(world, "boss_spawns", {})),
        },
        "chests": _json_safe(getattr(world, "chests", [])),
        "waystones": _json_safe(getattr(world, "waystones", [])),
    }


def main() -> int:
    try:
        import pygame
    except Exception as exc:
        print(f"[export-maps] pygame not installed on runner ({exc}); skipping export.")
        return 0

    pygame.init()
    try:
        pygame.display.set_mode((1, 1))
    except Exception:
        pass

    zones = (
        ("citadel", "world_map", "WorldMap"),
        ("highland", "highland_world", "HighlandWorld"),
        ("mirewood", "mirewood", "MirewoodWorld"),
        ("maniac", "maniac_world", "ManiacWorld"),
    )

    exported = 0
    for zone_id, module_name, class_name in zones:
        try:
            mod = __import__(module_name)
            cls = getattr(mod, class_name)
            world = cls(defer_bake=True)
            data = _serialize_world(zone_id, world)
            out_path = os.path.join(OUT_MAPS, f"{zone_id}.json")
            with open(out_path, "w", encoding="utf-8") as fh:
                json.dump(data, fh, separators=(",", ":"))
            print(
                f"[export-maps] {zone_id}: {data['width']}x{data['height']} "
                f"({len(data['props'])} props, {len(data['portals'])} portals, "
                f"{len(data['chests'])} chests, {len(data['waystones'])} waystones) -> {out_path}"
            )
            exported += 1
        except Exception as exc:
            print(f"[export-maps] failed {zone_id} ({module_name}.{class_name}): {exc}")
            traceback.print_exc()

    print(f"[export-maps] Done: {exported} maps exported.")
    try:
        pygame.quit()
    except Exception:
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
