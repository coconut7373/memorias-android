```python
"""Memorias (Kivy OpenGL ES 2 port) — fully wired Android entry point (v1.0.0).

Directly matches the verified APIs in coconut7373/memorias-android:
- map_loader:   ZONE_IDS, load_zone_map, build_pause_map_widget
- content_data: CLASSES, BOSSES, NPC_DIALOGUES, QUESTS, MANIAC_SCALING
- companion_ai: CompanionAI(x, y, mode).update(dt, player, enemies)
- boss_hud:     BossBarWidget, TelegraphRenderer
- audio_kivy:   play_sfx, play_zone_music, set_sfx_enabled, set_music_enabled, stop_all
- adaptive_gfx: AdaptiveGraphicsController

Crash-safe Android rules preserved:
- Zero `import pygame` in runtime APK.
- No top-level `kivy.core.window.Window` import.
- All OpenGL ES 2 texture/FBO creation deferred until AFTER build() via on_start().
- Readable on-screen `Memorias Startup Error:` + crash_log.txt fallback.
"""
from __future__ import annotations

import math
import os
import time
import traceback
from typing import Any, Dict, List, Optional, Tuple

from kivy.app import App
from kivy.clock import Clock
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.label import Label
from kivy.utils import platform

ZONE_IDS: Tuple[str, ...] = ("citadel", "highland", "mirewood", "maniac")

# Maps original integer tile IDs (0..15 from sprites.py / export_orig_maps.py)
# to AssetManager / WorldRenderer texture keys.
TILE_ID_TO_KEY: Dict[str, str] = {
    "0": "tile_water",      # T_DEEP
    "1": "tile_water",      # T_WATER
    "2": "tile_water",      # T_SHALLOW
    "3": "tile_grass",      # T_GRASS
    "4": "tile_grass_alt",  # T_GRASS_D
    "5": "tile_grass_alt",  # T_FOREST
    "6": "tile_dirt",       # T_DIRT
    "7": "tile_path",       # T_ROAD
    "8": "tile_stone",      # T_STONE
    "9": "tile_stone",      # T_STONE_MOSS
    "10": "tile_stone",     # T_STONE_CRACK
    "11": "tile_wood_floor",  # T_WOOD
    "12": "tile_sand",      # T_SAND
    "13": "tile_wall",      # T_CAVE
    "14": "tile_stone",     # T_CRYSTAL
    "15": "tile_wall",      # T_VOID
    # String pass-through names
    "deep": "tile_water",
    "water": "tile_water",
    "shallow": "tile_water",
    "grass": "tile_grass",
    "grass_alt": "tile_grass_alt",
    "grass_d": "tile_grass_alt",
    "forest": "tile_grass_alt",
    "dirt": "tile_dirt",
    "path": "tile_path",
    "road": "tile_path",
    "stone": "tile_stone",
    "stone_moss": "tile_stone",
    "stone_crack": "tile_stone",
    "wood": "tile_wood_floor",
    "wood_floor": "tile_wood_floor",
    "sand": "tile_sand",
    "wall": "tile_wall",
    "cave": "tile_wall",
    "crystal": "tile_stone",
    "void": "tile_wall",
}

_FALLBACK_QUESTS: Dict[str, str] = {
    "citadel": "Quest: Speak with the Elder & defeat the Warden",
    "highland": "Quest: Defeat the Highland Sovereign",
    "mirewood": "Quest: Defeat the Mirewood Elder",
    "maniac": "Quest: Survive Maniac Mode",
}

_MAP_NAME_TO_RENDER_THEME: Dict[str, str] = {
    "citadel": "citadel",
    "highland": "highland",
    "mirewood": "mirewood",
    "maniac": "citadel",
}


def _safe_import(name: str) -> Any:
    try:
        return __import__(name)
    except Exception:
        return None


def _build_fallback_tiles(zone_id: str, w: int = 48, h: int = 36) -> List[List[str]]:
    if zone_id == "highland":
        base_a, base_b, path_t, wall_t = "tile_grass", "tile_sand", "tile_path", "tile_wall"
    elif zone_id == "mirewood":
        base_a, base_b, path_t, wall_t = "tile_dirt", "tile_grass_alt", "tile_water", "tile_wall"
    elif zone_id == "maniac":
        base_a, base_b, path_t, wall_t = "tile_stone", "tile_dirt", "tile_sand", "tile_wall"
    else:
        base_a, base_b, path_t, wall_t = "tile_stone", "tile_grass_alt", "tile_path", "tile_wall"

    cx, cy = w // 2, h // 2
    tiles: List[List[str]] = []
    for y in range(h):
        row: List[str] = []
        for x in range(w):
            if x == 0 or y == 0 or x == w - 1 or y == h - 1:
                row.append(wall_t)
            elif abs(x - cx) <= 1 or abs(y - cy) <= 1:
                row.append(path_t)
            elif (x * 7 + y * 13) % 5 == 0:
                row.append(base_b)
            else:
                row.append(base_a)
        tiles.append(row)
    return tiles


def _convert_tiles_for_renderer(raw_tiles: List[List[Any]]) -> List[List[str]]:
    converted: List[List[str]] = []
    for row in raw_tiles:
        out_row: List[str] = []
        for cell in row:
            key = str(cell).strip().lower()
            out_row.append(TILE_ID_TO_KEY.get(key, "tile_stone"))
        converted.append(out_row)
    return converted


class _RenderProxy:
    __slots__ = ("x", "y", "w", "h", "texture", "color", "flip_x", "cast_shadow", "z_bias")

    def __init__(
        self,
        x: float = 0.0,
        y: float = 0.0,
        w: float = 28.0,
        h: float = 28.0,
        texture: Any = None,
        color: Any = None,
        flip_x: bool = False,
        cast_shadow: bool = True,
        z_bias: float = 0.0,
    ) -> None:
        self.x = x
        self.y = y
        self.w = w
        self.h = h
        self.texture = texture
        self.color = color
        self.flip_x = flip_x
        self.cast_shadow = cast_shadow
        self.z_bias = z_bias


class MemoriasGameController:
    """Hosts all core and Session 1-9 modules using their verified signatures."""

    def __init__(self, app: "MemoriasApp", host: FloatLayout) -> None:
        from assets import AssetManager
        from game_core import GameCore, PlayerClass
        from storage import StorageManager
        from ui_kivy import UICallbacks, UIManager
        from world_renderer import WorldRenderer

        self._PlayerClass = PlayerClass
        self._GameCore = GameCore
        self.app = app
        self.host = host

        # Optional Session 1-9 modules (verified real module APIs).
        self._map_loader = _safe_import("map_loader")
        self._content_data = _safe_import("content_data")
        self._companion_mod = _safe_import("companion_ai")
        self._boss_hud_mod = _safe_import("boss_hud")
        self._audio = _safe_import("audio_kivy")
        self._adaptive_mod = _safe_import("adaptive_gfx")

        self.storage = StorageManager()
        self.settings: Dict[str, Any] = self.storage.load_settings()
        self._ensure_default_settings()

        self.assets = AssetManager()
        self.assets.load_all()

        self.tile_size = 32
        self.map_w = 48
        self.map_h = 36
        self.map_origin_x = (self.map_w * self.tile_size) * 0.5
        self.map_origin_y = (self.map_h * self.tile_size) * 0.5
        self._zone_data: Optional[Dict[str, Any]] = None

        self.tile_textures = {
            k: self.assets.get(k)
            for k in (
                "tile_grass",
                "tile_grass_alt",
                "tile_dirt",
                "tile_stone",
                "tile_wall",
                "tile_water",
                "tile_sand",
                "tile_wood_floor",
                "tile_path",
            )
            if self.assets.has(k)
        }

        self.core = GameCore()
        self.current_zone = "citadel"
        self.difficulty_id = "normal"
        self.in_play = False
        self.paused = False

        self.move_x = 0.0
        self.move_y = 0.0
        self.sprinting = False

        self._fps_smooth = 60.0
        self._last_update_ms = 0.0
        self._last_draw_ms = 0.0
        self._last_ui_ms = 0.0
        self._loop_event = None
        self._last_boss_id: Optional[str] = None
        self._telegraph_cd = 0.0

        self._player_proxy = _RenderProxy(w=32.0, h=32.0, texture=self.assets.get("player_idle_0"))
        self._companion_proxy = _RenderProxy(
            w=24.0,
            h=24.0,
            texture=self.assets.get("npc_elder") if self.assets.has("npc_elder") else None,
            color=(0.62, 0.90, 1.0, 1.0),
        )
        self._quest_marker_tex = (
            self.assets.get("prop_chest_closed") if self.assets.has("prop_chest_closed") else None
        )

        # Initialize real Session 5 / 6 / 8 / 9 objects.
        self.companion_ai = self._init_companion_ai()
        self.boss_bar = self._init_boss_bar()
        self.telegraph = self._init_telegraph()
        self.adaptive_gfx = self._init_adaptive_gfx()
        self._apply_audio_settings()

        self.renderer = WorldRenderer(
            tile_size=self.tile_size,
            base_view_height=360.0,
            y_down=True,
            max_bakes_per_frame=2,
            max_cached_chunks=48,
        )
        host.clear_widgets()
        host.add_widget(self.renderer)

        callbacks = UICallbacks(
            on_move=self._on_move,
            on_action=self._on_action,
            on_quick_slot=self._on_quick_slot,
            on_start_new_game=self._on_start_new_game,
            on_continue=self._on_continue,
            on_pause_toggle=self._on_pause_toggle,
            on_save_slot=self._on_save_slot,
            on_load_slot=self._on_load_slot,
            on_delete_slot=self._on_delete_slot,
            on_settings_change=self._on_settings_change,
            on_dialogue_close=self._on_dialogue_close,
            on_boon_pick=self._on_boon_pick,
            on_item_action=self._on_item_action,
            on_shop_buy=self._on_shop_buy,
            on_shop_sell=self._on_shop_sell,
            on_blacksmith_upgrade=self._on_blacksmith_upgrade,
            on_waystone_travel=self._on_waystone_travel,
            on_return_main_menu=self._on_return_main_menu,
            on_retry=self._on_retry,
            on_quit=self._on_quit,
        )
        self.ui = UIManager(callbacks=callbacks)
        host.add_widget(self.ui)

        # Attach boss telegraph layer right over the world, and boss HP bar onto play layer.
        if self.telegraph is not None:
            try:
                host.add_widget(self.telegraph)
                host.remove_widget(self.ui)
                host.add_widget(self.ui)
            except Exception:
                traceback.print_exc()
        if self.boss_bar is not None:
            try:
                self.ui.play_layer.add_widget(self.boss_bar)
            except Exception:
                traceback.print_exc()

        self._full_map_overlay: Optional[BoxLayout] = None
        self._quest_label: Optional[Label] = None
        self._skill_hint_label: Optional[Label] = None
        self._dialogue_index = 0
        self._dialogue_speaker = ""
        self._dialogue_lines: List[str] = []

        self._wire_hero_select_maniac()
        self._wire_pause_full_map()
        self._wire_dialogue_skip()
        self._wire_quest_tracker()
        self._wire_settings_controls()

        self._load_zone_map("citadel")
        self.ui.show_main_menu()
        self._play_zone_music("citadel")
        self._restart_loop()

    # ------------------------------------------------------------------
    # Settings & module init (exact real APIs)
    # ------------------------------------------------------------------

    def _ensure_default_settings(self) -> None:
        self.settings.setdefault("aim_assist", True)
        self.settings.setdefault("sfx_on", bool(self.settings.get("sound_on", True)))
        self.settings.setdefault("music_on", True)
        gfx = str(self.settings.get("graphics", self.settings.get("preset", "auto"))).lower()
        if gfx not in ("auto", "high", "medium", "low"):
            gfx = "auto"
        self.settings["graphics"] = gfx
        self.settings["preset"] = gfx if gfx in ("low", "medium", "high") else "medium"

    def _init_companion_ai(self) -> Any:
        if self._companion_mod is None:
            return None
        try:
            cls = getattr(self._companion_mod, "CompanionAI", None)
            if callable(cls):
                return cls(x=0.0, y=0.0, mode=self.difficulty_id)
        except Exception:
            traceback.print_exc()
        return None

    def _init_boss_bar(self) -> Any:
        if self._boss_hud_mod is None:
            return None
        try:
            cls = getattr(self._boss_hud_mod, "BossBarWidget", None)
            if callable(cls):
                bar = cls(auto_tick=False)
                bar.pos_hint = {"center_x": 0.5, "top": 0.98}
                return bar
        except Exception:
            traceback.print_exc()
        return None

    def _init_telegraph(self) -> Any:
        if self._boss_hud_mod is None:
            return None
        try:
            cls = getattr(self._boss_hud_mod, "TelegraphRenderer", None)
            if callable(cls):
                return cls()
        except Exception:
            traceback.print_exc()
        return None

    def _init_adaptive_gfx(self) -> Any:
        if self._adaptive_mod is None:
            return None
        try:
            cls = getattr(self._adaptive_mod, "AdaptiveGraphicsController", None)
            if callable(cls):
                return cls(override=self.settings.get("graphics", "auto"))
        except Exception:
            traceback.print_exc()
        return None

    def _apply_audio_settings(self) -> None:
        if self._audio is None:
            return
        sfx_on = bool(self.settings.get("sfx_on", True))
        music_on = bool(self.settings.get("music_on", True))
        try:
            if hasattr(self._audio, "set_sfx_enabled"):
                self._audio.set_sfx_enabled(sfx_on)
            if hasattr(self._audio, "set_music_enabled"):
                self._audio.set_music_enabled(music_on)
        except Exception:
            pass

    def _play_sfx(self, name: str) -> None:
        if self._audio is None or not self.settings.get("sfx_on", True):
            return
        try:
            if hasattr(self._audio, "play_sfx"):
                self._audio.play_sfx(name)
        except Exception:
            pass

    def _play_zone_music(self, zone_id: str) -> None:
        if self._audio is None or not self.settings.get("music_on", True):
            return
        try:
            if hasattr(self._audio, "play_zone_music"):
                self._audio.play_zone_music(zone_id)
        except Exception:
            pass

    # ------------------------------------------------------------------
    # Minimal UI wiring onto existing ui_kivy widgets
    # ------------------------------------------------------------------

    def _wire_hero_select_maniac(self) -> None:
        try:
            hs = self.ui.hero_select
            panel = hs.children[0] if hs.children else hs
            btn = Button(
                text="PLAY MANIAC MODE",
                size_hint_y=None,
                height=38,
                background_color=(0.74, 0.14, 0.18, 1.0),
                color=(1.0, 0.96, 0.92, 1.0),
                bold=True,
            )

            def _launch(*_args: Any) -> None:
                hero = getattr(hs, "_selected_hero", "knight")
                self._on_start_new_game(hero, "maniac")

            btn.bind(on_release=_launch)
            panel.add_widget(btn)
        except Exception:
            traceback.print_exc()

    def _wire_pause_full_map(self) -> None:
        try:
            pause_modal = self.ui.modals.get("pause")
            if pause_modal is None:
                return
            btn = Button(
                text="FULL MAP (4 ZONES)",
                size_hint_y=None,
                height=42,
                background_color=(0.18, 0.28, 0.44, 1.0),
                color=(0.95, 0.97, 1.0, 1.0),
                bold=True,
            )
            btn.bind(on_release=lambda *_: self._toggle_full_map_overlay())
            pause_modal.body.add_widget(btn)
        except Exception:
            traceback.print_exc()

    def _toggle_full_map_overlay(self) -> None:
        if self._full_map_overlay is not None:
            if self._full_map_overlay.parent is not None:
                self._full_map_overlay.parent.remove_widget(self._full_map_overlay)
            self._full_map_overlay = None
            return

        overlay = BoxLayout(
            orientation="vertical",
            spacing=8,
            padding=14,
            size_hint=(0.82, 0.80),
            pos_hint={"center_x": 0.5, "center_y": 0.5},
        )
        overlay.add_widget(
            Label(
                text=f"WORLD MAP  —  Current: {self.current_zone.upper()}",
                font_size="15sp",
                bold=True,
                size_hint_y=None,
                height=28,
            )
        )

        # Render authentic Pause-menu map widget from map_loader.py if available.
        if self._map_loader is not None and self._zone_data is not None:
            try:
                fn = getattr(self._map_loader, "build_pause_map_widget", None)
                if callable(fn):
                    p = self.core.player
                    px = self.map_origin_x + float(p.x)
                    py = self.map_origin_y + float(p.y)
                    waystones = self._zone_data.get("waystones") or ()
                    mw = fn(self._zone_data, (px, py), waystones, size_hint=(1, 1))
                    overlay.add_widget(mw)
            except Exception:
                traceback.print_exc()

        # Quick zone jump row for all 4 zones.
        btn_row = BoxLayout(orientation="horizontal", spacing=6, size_hint_y=None, height=38)
        for zid in self._get_all_zone_ids():
            is_cur = zid == self.current_zone
            b = Button(
                text=f"{zid.upper()}*" if is_cur else zid.upper(),
                font_size="11sp",
                background_color=(0.24, 0.52, 0.34, 1.0) if is_cur else (0.16, 0.19, 0.26, 1.0),
            )
            b.bind(on_release=lambda *_, z=zid: self._jump_to_zone_from_map(z))
            btn_row.add_widget(b)
        overlay.add_widget(btn_row)

        close_btn = Button(text="CLOSE MAP", size_hint_y=None, height=34, background_color=(0.45, 0.18, 0.18, 1.0))
        close_btn.bind(on_release=lambda *_: self._toggle_full_map_overlay())
        overlay.add_widget(close_btn)

        self._full_map_overlay = overlay
        self.ui.add_widget(overlay)

    def _jump_to_zone_from_map(self, zone_id: str) -> None:
        try:
            self.core.player.region = zone_id
            self._load_zone_map(zone_id)
            self._play_zone_music(zone_id)
            self._update_quest_tracker()
        except Exception:
            traceback.print_exc()
        self._toggle_full_map_overlay()
        self.ui.close_modal()

    def _wire_dialogue_skip(self) -> None:
        try:
            dlg = self.ui.modals.get("dialogue")
            if dlg is None:
                return
            btn_skip = Button(
                text="SKIP",
                size_hint_y=None,
                height=32,
                background_color=(0.38, 0.26, 0.16, 1.0),
                color=(1.0, 0.94, 0.80, 1.0),
                bold=True,
            )

            def _skip(*_args: Any) -> None:
                self._dialogue_lines = []
                self.ui.close_modal()
                self._on_dialogue_close()

            btn_skip.bind(on_release=_skip)
            dlg.body.add_widget(btn_skip)
        except Exception:
            traceback.print_exc()

    def _wire_quest_tracker(self) -> None:
        try:
            lbl = Label(
                text=_FALLBACK_QUESTS.get("citadel", "Quest: Explore"),
                font_size="10.5sp",
                bold=True,
                color=(1.0, 0.88, 0.52, 1.0),
                halign="left",
                valign="middle",
                size_hint=(None, None),
                size=(320, 22),
                pos=(12, 8),
            )
            lbl.bind(size=lambda w, s: setattr(w, "text_size", s))
            self._quest_label = lbl
            self.ui.hud.add_widget(lbl)

            # Skill readout pill (since ui_kivy TouchControls has no _btn_q/_btn_e a
