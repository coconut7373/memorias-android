"""Headless multi-frame animation exporter for Memorias (GitHub Actions runner).

Exports compact walk/attack multi-frame PNGs (2 walk + 1 attack frame per key
actor) from tools/orig_src/sprites.py and key Highland sprites from
tools/orig_src/highland_sprites.py into assets/sprites/anim/, and writes
assets/anim_manifest.json mapping actor kind -> list of frame paths.

Usage:
    SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy python tools/export_orig_anim.py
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
OUT_ANIM = os.path.join(ROOT, "assets", "sprites", "anim")
MANIFEST_PATH = os.path.join(ROOT, "assets", "anim_manifest.json")

os.makedirs(OUT_ANIM, exist_ok=True)

if ORIG not in sys.path:
    sys.path.insert(0, ORIG)

KEY_ACTORS = (
    "knight",
    "mage",
    "ranger",
    "companion",
    "skeleton",
    "archer",
    "caster",
    "brute",
    "slime",
    "warden",
    "hollow_king",
    "champion_gundyr",
    "artorias",
    "mire_slime",
    "bog_skeleton",
    "marsh_archer",
    "marsh_caster",
    "mire_brute",
    "mossbound_oathkeeper",
    "oakhollow_wyrm",
    "bridge_guard",
    "forest_archer",
    "moss_guardian",
    "forest_slime",
    "east_elite",
)


def _save_frame(pygame, surf, fname: str) -> str | None:
    if surf is None:
        return None
    out_path = os.path.join(OUT_ANIM, fname)
    pygame.image.save(surf, out_path)
    return f"assets/sprites/anim/{fname}"


def main() -> int:
    try:
        import pygame
    except Exception as exc:
        print(f"[export-anim] pygame not installed on runner ({exc}); skipping export.")
        return 0

    pygame.init()
    try:
        pygame.display.set_mode((1, 1))
    except Exception:
        pass

    manifest: dict[str, list[str]] = {}
    total_frames = 0

    # 1. Core sprites.py actors: 2 walk frames + 1 attack frame
    try:
        import sprites as sp
    except Exception:
        sp = None
        print("[export-anim] Could not import tools/orig_src/sprites.py:")
        traceback.print_exc()

    if sp is not None:
        actor_kinds = set(getattr(sp, "ACTOR_KINDS", ()))
        dir_down = getattr(sp, "DIR_DOWN", 0)
        for kind in KEY_ACTORS:
            if actor_kinds and kind not in actor_kinds:
                continue
            try:
                frames: list[str] = []
                frame_specs = (
                    ("walk_0", dir_down, 0, True, 0),
                    ("walk_1", dir_down, 2, True, 0),
                    ("attack_0", dir_down, 1, False, 1),
                )
                for label, d, f, moving, action in frame_specs:
                    try:
                        surf = sp.actor_surface(kind, dir=d, frame=f, moving=moving, action=action)
                        rel = _save_frame(pygame, surf, f"{kind}_{label}.png")
                        if rel:
                            frames.append(rel)
                    except Exception as exc:
                        print(f"[export-anim] skip {kind} {label}: {exc}")
                if frames:
                    manifest[kind] = frames
                    total_frames += len(frames)
            except Exception as exc:
                print(f"[export-anim] skip actor {kind}: {exc}")

    # 2. Key Highland sprites from highland_sprites.py
    try:
        import highland_sprites as hs
    except Exception:
        hs = None
        print("[export-anim] Could not import tools/orig_src/highland_sprites.py:")
        traceback.print_exc()

    if hs is not None:
        dir_down = getattr(hs, "DIR_DOWN", 0)
        highland_specs = {
            "spear_knight_blue": (
                ("walk_0", lambda: hs.spear_knight_surf(faction="blue", direction=dir_down, state="walk", frame=0, mounted=True)),
                ("walk_1", lambda: hs.spear_knight_surf(faction="blue", direction=dir_down, state="walk", frame=2, mounted=True)),
                ("attack_0", lambda: hs.spear_knight_surf(faction="blue", direction=dir_down, state="attack", frame=1, mounted=True)),
            ),
            "spear_knight_red": (
                ("walk_0", lambda: hs.spear_knight_surf(faction="red", direction=dir_down, state="walk", frame=0, mounted=True)),
                ("walk_1", lambda: hs.spear_knight_surf(faction="red", direction=dir_down, state="walk", frame=2, mounted=True)),
                ("attack_0", lambda: hs.spear_knight_surf(faction="red", direction=dir_down, state="attack", frame=1, mounted=True)),
            ),
            "gothic_soldier": (
                ("walk_0", lambda: hs.gothic_soldier_surf(direction=dir_down, state="walk", frame=0, role="fortress_guard")),
                ("walk_1", lambda: hs.gothic_soldier_surf(direction=dir_down, state="walk", frame=2, role="fortress_guard")),
                ("attack_0", lambda: hs.gothic_soldier_surf(direction=dir_down, state="idle", frame=0, role="commander")),
            ),
            "nolan_body": (
                ("walk_0", lambda: hs.nolan_body_surf(pose="idle", phase=1, anim_q=0)),
                ("walk_1", lambda: hs.nolan_body_surf(pose="mounted_gallop", phase=1, anim_q=2)),
                ("attack_0", lambda: hs.nolan_body_surf(pose="telegraph", phase=1, anim_q=1)),
            ),
            "nolan_horse": (
                ("walk_0", lambda: hs.nolan_horse_surf(state="gallop", anim_q=0, phase=1)),
                ("walk_1", lambda: hs.nolan_horse_surf(state="gallop", anim_q=3, phase=1)),
                ("attack_0", lambda: hs.nolan_horse_surf(state="charge", anim_q=1, phase=1)),
            ),
        }
        for kind, specs in highland_specs.items():
            try:
                frames = []
                for label, fn in specs:
                    try:
                        surf = fn()
                        rel = _save_frame(pygame, surf, f"{kind}_{label}.png")
                        if rel:
                            frames.append(rel)
                    except Exception as exc:
                        print(f"[export-anim] skip {kind} {label}: {exc}")
                if frames:
                    manifest[kind] = frames
                    total_frames += len(frames)
            except Exception as exc:
                print(f"[export-anim] skip highland actor {kind}: {exc}")

    os.makedirs(os.path.dirname(MANIFEST_PATH), exist_ok=True)
    with open(MANIFEST_PATH, "w", encoding="utf-8") as fh:
        json.dump(manifest, fh, indent=2)

    print(f"[export-anim] Done: {len(manifest)} actors, {total_frames} frames.")
    try:
        pygame.quit()
    except Exception:
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
