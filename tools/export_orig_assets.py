"""Headless asset exporter for Memorias (runs on GitHub Actions Ubuntu runner).

Exports authentic procedural sprites from tools/orig_src/sprites.py into PNG
files inside assets/sprites/ so the Android Kivy APK can load native GPU
textures with ZERO Pygame dependency at runtime.

Usage:
    SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy python tools/export_orig_assets.py
"""
from __future__ import annotations

import json
import os
import sys
import traceback

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ORIG = os.path.join(ROOT, "tools", "orig_src")
OUT_SPRITES = os.path.join(ROOT, "assets", "sprites")
OUT_AUDIO = os.path.join(ROOT, "assets", "audio")

os.makedirs(OUT_SPRITES, exist_ok=True)
os.makedirs(OUT_AUDIO, exist_ok=True)

if ORIG not in sys.path:
    sys.path.insert(0, ORIG)


def main() -> int:
    try:
        import pygame
    except Exception as exc:
        print(f"[export] pygame not installed on runner ({exc}); skipping export.")
        return 0

    pygame.init()
    try:
        pygame.display.set_mode((1, 1))
    except Exception:
        pass

    manifest = {"sprites": [], "tiles": [], "props": [], "audio": []}

    try:
        import sprites as sp
    except Exception:
        print("[export] Could not import tools/orig_src/sprites.py:")
        traceback.print_exc()
        return 0

    # 1. Export all original actors (player classes, NPCs, enemies, bosses)
    actor_kinds = getattr(sp, "ACTOR_KINDS", ())
    for kind in actor_kinds:
        try:
            surf = sp.actor_surface(kind, dir=0, frame=0, moving=False, action=0)
            if surf is not None:
                fname = f"actor_{kind}.png"
                pygame.image.save(surf, os.path.join(OUT_SPRITES, fname))
                manifest["sprites"].append(fname)
        except Exception as exc:
            print(f"[export] skip actor {kind}: {exc}")

    # 2. Map key sprites directly to AssetManager Mode-B override names
    aliases = {
        "player_idle_0.png": ("knight", 0),
        "player_idle_1.png": ("knight", 1),
        "enemy_slime_0.png": ("slime", 0),
        "enemy_shadow.png": ("brute", 0),
        "npc_elder.png": ("elder", 0),
        "npc_merchant.png": ("merchant", 0),
    }
    for out_name, (kind, frame) in aliases.items():
        try:
            surf = sp.actor_surface(kind, dir=0, frame=frame, moving=False, action=0)
            if surf is not None:
                pygame.image.save(surf, os.path.join(OUT_SPRITES, out_name))
        except Exception as exc:
            print(f"[export] skip alias {out_name}: {exc}")

    # 3. Export key props
    key_props = (
        "tree_oak",
        "tree_pine",
        "tree_willow",
        "rock",
        "campfire",
        "waystone",
        "shrine",
        "chest",
        "forge",
        "shop_stall",
        "lantern_post",
        "obelisk",
        "relic_pedestal",
        "gate_sealed",
    )
    for pk in key_props:
        try:
            surf = sp.prop_surface(pk, variant=0, frame=0)
            if surf is not None:
                fname = f"prop_{pk}.png"
                pygame.image.save(surf, os.path.join(OUT_SPRITES, fname))
                manifest["props"].append(fname)
        except Exception as exc:
            print(f"[export] skip prop {pk}: {exc}")

    # 4. Export key tiles using integer IDs from sprites.py
    tile_map = {
        "grass": getattr(sp, "T_GRASS", 3),
        "dirt": getattr(sp, "T_DIRT", 6),
        "stone": getattr(sp, "T_STONE", 8),
        "wall": getattr(sp, "T_CAVE", 13),
        "water": getattr(sp, "T_WATER", 1),
        "sand": getattr(sp, "T_SAND", 12),
        "path": getattr(sp, "T_ROAD", 7),
        "deep": getattr(sp, "T_DEEP", 0),
        "shallow": getattr(sp, "T_SHALLOW", 2),
        "grass_d": getattr(sp, "T_GRASS_D", 4),
        "forest": getattr(sp, "T_FOREST", 5),
        "stone_moss": getattr(sp, "T_STONE_MOSS", 9),
        "stone_crack": getattr(sp, "T_STONE_CRACK", 10),
        "wood": getattr(sp, "T_WOOD", 11),
        "crystal": getattr(sp, "T_CRYSTAL", 14),
        "void": getattr(sp, "T_VOID", 15),
    }
    for tk, tid in tile_map.items():
        try:
            surf = sp.tile_surface(tid, 0)
            if surf is not None:
                fname = f"tile_{tk}.png"
                pygame.image.save(surf, os.path.join(OUT_SPRITES, fname))
                manifest["tiles"].append(fname)
        except Exception as exc:
            print(f"[export] skip tile {tk}: {exc}")

    manifest_path = os.path.join(ROOT, "assets", "manifest.json")
    with open(manifest_path, "w", encoding="utf-8") as fh:
        json.dump(manifest, fh, indent=2)

    print(
        f"[export] Done: {len(manifest['sprites'])} actors, "
        f"{len(manifest['props'])} props, {len(manifest['tiles'])} tiles."
    )
    try:
        pygame.quit()
    except Exception:
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
