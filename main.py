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

            # Skill readout pill (since ui_kivy TouchControls has no _btn_q/_btn_e attrs).
            slbl = Label(
                text="Q: --  |  E: --",
                font_size="10sp",
                color=(0.76, 0.90, 1.0, 0.95),
                halign="left",
                valign="middle",
                size_hint=(None, None),
                size=(280, 18),
                pos=(12, 30),
            )
            slbl.bind(size=lambda w, s: setattr(w, "text_size", s))
            self._skill_hint_label = slbl
            self.ui.hud.add_widget(slbl)
        except Exception:
            traceback.print_exc()

    def _wire_settings_controls(self) -> None:
        try:
            sm = self.ui.modals.get("settings")
            if sm is None:
                return
            sm.values.update(self.settings)

            row_aim = BoxLayout(orientation="horizontal", spacing=6, size_hint_y=None, height=34)
            row_aim.add_widget(Label(text="Aim Assist", font_size="12sp", halign="left"))
            btn_aim = Button(text="ON" if self.settings.get("aim_assist", True) else "OFF", size_hint_x=0.35)

            def _toggle_aim(*_args: Any) -> None:
                val = not bool(self.settings.get("aim_assist", True))
                btn_aim.text = "ON" if val else "OFF"
                self._on_settings_change({"aim_assist": val})

            btn_aim.bind(on_release=_toggle_aim)
            row_aim.add_widget(btn_aim)
            sm.body.add_widget(row_aim)

            row_aud = BoxLayout(orientation="horizontal", spacing=6, size_hint_y=None, height=34)
            btn_sfx = Button(text=f"SFX: {'ON' if self.settings.get('sfx_on', True) else 'OFF'}")
            btn_mus = Button(text=f"MUSIC: {'ON' if self.settings.get('music_on', True) else 'OFF'}")

            def _toggle_sfx(*_args: Any) -> None:
                val = not bool(self.settings.get("sfx_on", True))
                btn_sfx.text = f"SFX: {'ON' if val else 'OFF'}"
                self._on_settings_change({"sfx_on": val, "sound_on": val})

            def _toggle_mus(*_args: Any) -> None:
                val = not bool(self.settings.get("music_on", True))
                btn_mus.text = f"MUSIC: {'ON' if val else 'OFF'}"
                self._on_settings_change({"music_on": val})

            btn_sfx.bind(on_release=_toggle_sfx)
            btn_mus.bind(on_release=_toggle_mus)
            row_aud.add_widget(btn_sfx)
            row_aud.add_widget(btn_mus)
            sm.body.add_widget(row_aud)

            row_gfx = BoxLayout(orientation="horizontal", spacing=4, size_hint_y=None, height=34)
            row_gfx.add_widget(Label(text="Graphics", font_size="12sp", size_hint_x=0.28))
            gfx_btns: Dict[str, Button] = {}

            def _set_gfx(mode: str) -> None:
                for m, b in gfx_btns.items():
                    b.background_color = (0.85, 0.65, 0.22, 1.0) if m == mode else (0.18, 0.20, 0.26, 1.0)
                self._on_settings_change(
                    {
                        "graphics": mode,
                        "preset": mode if mode in ("low", "medium", "high") else "medium",
                    }
                )

            cur_gfx = str(self.settings.get("graphics", "auto")).lower()
            for mode, label in (("auto", "AUTO"), ("high", "HIGH"), ("medium", "MED"), ("low", "LOW")):
                b = Button(
                    text=label,
                    font_size="10.5sp",
                    background_color=(0.85, 0.65, 0.22, 1.0) if cur_gfx == mode else (0.18, 0.20, 0.26, 1.0),
                )
                b.bind(on_release=lambda *_, m=mode: _set_gfx(m))
                gfx_btns[mode] = b
                row_gfx.add_widget(b)
            sm.body.add_widget(row_gfx)
        except Exception:
            traceback.print_exc()

    # ------------------------------------------------------------------
    # content_data helpers (real dict schema: CLASSES, BOSSES, NPC_DIALOGUES, QUESTS, MANIAC_SCALING)
    # ------------------------------------------------------------------

    def _get_all_zone_ids(self) -> Tuple[str, ...]:
        if self._map_loader is not None:
            zones = getattr(self._map_loader, "ZONE_IDS", None)
            if zones:
                return tuple(str(z) for z in zones)
        return ZONE_IDS

    def _apply_hero_class_data(self, hero_id: str) -> None:
        hero_key = str(hero_id).lower()
        q_name, e_name = "Skill Q", "Skill E"
        if self._content_data is not None:
            classes = getattr(self._content_data, "CLASSES", None)
            if isinstance(classes, dict) and hero_key in classes:
                cinfo = classes[hero_key]
                skills = cinfo.get("skills") or {}
                if isinstance(skills.get("Q"), dict):
                    q_name = str(skills["Q"].get("name", q_name))
                if isinstance(skills.get("E"), dict):
                    e_name = str(skills["E"].get("name", e_name))
                # Apply base scaling for Maniac mode directly from MANIAC_SCALING.
                if self.difficulty_id == "maniac":
                    try:
                        scaling = getattr(self._content_data, "MANIAC_SCALING", {}).get("maniac", {})
                        dmg_m = float(scaling.get("damage_mult", 1.45))
                        hp_m = float(scaling.get("hp_mult", 1.75))
                        for en in self.core.get_active_enemies():
                            if not getattr(en, "_maniac_scaled", False):
                                en.max_hp = float(getattr(en, "max_hp", 100.0)) * hp_m
                                en.hp = en.max_hp
                                if hasattr(en, "damage"):
                                    en.damage = float(getattr(en, "damage", 10.0)) * dmg_m
                                setattr(en, "_maniac_scaled", True)
                    except Exception:
                        pass
        if self._skill_hint_label is not None:
            mode_tag = " [MANIAC]" if self.difficulty_id == "maniac" else ""
            self._skill_hint_label.text = f"Q: {q_name}  |  E: {e_name}{mode_tag}"

    def _update_quest_tracker(self) -> None:
        if self._quest_label is None:
            return
        text = _FALLBACK_QUESTS.get(self.current_zone, "Quest: Explore Memorias")
        if self._content_data is not None:
            quests = getattr(self._content_data, "QUESTS", None)
            if isinstance(quests, list):
                defeated = set(getattr(self.core, "defeated_bosses", ()))
                picked = None
                for q in quests:
                    if not isinstance(q, dict):
                        continue
                    if q.get("zone") == self.current_zone:
                        if q.get("target_id") not in defeated:
                            picked = q
                            break
                if picked is None and quests:
                    picked = quests[0]
                if isinstance(picked, dict):
                    text = f"{picked.get('title', 'Quest')}: {picked.get('objective', '')}"
        self._quest_label.text = text

    def _open_npc_dialogue(self, npc_key: str) -> None:
        if self._content_data is None:
            return
        dialogues = getattr(self._content_data, "NPC_DIALOGUES", None)
        if not isinstance(dialogues, dict):
            return
        entry = dialogues.get(npc_key.lower())
        if not isinstance(entry, dict):
            return
        speaker = str(entry.get("speaker", npc_key.title()))
        lines = [str(x) for x in (entry.get("lines") or []) if x]
        if not lines:
            return
        self._dialogue_speaker = speaker
        self._dialogue_lines = lines
        self._dialogue_index = 0
        dlg = self.ui.modals.get("dialogue")
        if dlg is not None:
            dlg.show_dialogue(speaker, lines[0])
            self.ui.open_modal("dialogue")

    # ------------------------------------------------------------------
    # Map loading & core loop
    # ------------------------------------------------------------------

    def _target_fps(self) -> int:
        try:
            fps = int(self.settings.get("target_fps", 60))
            return 30 if fps <= 30 else 60
        except Exception:
            return 60

    def _restart_loop(self) -> None:
        if self._loop_event is not None:
            self._loop_event.cancel()
        self._loop_event = Clock.schedule_interval(self._tick, 1.0 / float(self._target_fps()))

    def _load_zone_map(self, zone_id: str) -> None:
        self.current_zone = zone_id
        self._zone_data = None
        tiles: Optional[List[List[str]]] = None

        if self._map_loader is not None:
            try:
                fn = getattr(self._map_loader, "load_zone_map", None)
                if callable(fn):
                    data = fn(zone_id)
                    if isinstance(data, dict) and data.get("tiles"):
                        self._zone_data = data
                        tiles = _convert_tiles_for_renderer(data["tiles"])
            except Exception:
                traceback.print_exc()

        if not tiles:
            tiles = _build_fallback_tiles(zone_id, 48, 36)

        self.map_h = len(tiles)
        self.map_w = len(tiles[0]) if tiles else 48
        self.map_origin_x = (self.map_w * self.tile_size) * 0.5
        self.map_origin_y = (self.map_h * self.tile_size) * 0.5

        if self.telegraph is not None:
            try:
                self.telegraph.clear()
            except Exception:
                pass

        render_theme = _MAP_NAME_TO_RENDER_THEME.get(zone_id, "citadel")
        self.renderer.set_zone(
            zone_id=render_theme,
            tiles=tiles,
            tile_textures=self.tile_textures,
            prebake_around=None,
        )
        self._update_quest_tracker()

    # ------------------------------------------------------------------
    # Input & gameplay callbacks
    # ------------------------------------------------------------------

    def _aim_assist_vector(self) -> Tuple[float, float]:
        if not self.settings.get("aim_assist", True):
            return self.move_x, self.move_y
        try:
            p = self.core.player
            best_d2 = 185.0 * 185.0
            best_vec: Optional[Tuple[float, float]] = None
            for en in self.core.get_active_enemies():
                dx = float(getattr(en, "x", 0.0)) - float(p.x)
                dy = float(getattr(en, "y", 0.0)) - float(p.y)
                d2 = dx * dx + dy * dy
                if 1.0 < d2 < best_d2:
                    best_d2 = d2
                    dist = math.sqrt(d2)
                    best_vec = (dx / dist, dy / dist)
            if best_vec is not None:
                return best_vec
        except Exception:
            pass
        return self.move_x, self.move_y

    def _on_move(self, dx: float, dy: float, sprinting: bool) -> None:
        self.move_x = float(dx)
        self.move_y = float(-dy)
        self.sprinting = bool(sprinting)

    def _on_action(self, action: str, pressed: bool) -> None:
        if not self.in_play or self.paused:
            return
        try:
            if action == "attack" and pressed:
                ax, ay = self._aim_assist_vector()
                if self.settings.get("aim_assist", True) and (ax or ay):
                    setattr(self.core.player, "facing_x", ax)
                    setattr(self.core.player, "facing_y", ay)
                self.core.basic_attack()
                self._play_sfx("slash")
            elif action == "dash" and pressed:
                self.core.start_dash(self.move_x, self.move_y)
                self._play_sfx("dash")
            elif action == "parry":
                if pressed:
                    self.core.begin_parry()
                    self._play_sfx("parry")
                else:
                    self.core.end_parry()
            elif action == "skill_q" and pressed:
                ax, ay = self._aim_assist_vector()
                if self.settings.get("aim_assist", True) and (ax or ay):
                    setattr(self.core.player, "facing_x", ax)
                    setattr(self.core.player, "facing_y", ay)
                self.core.use_skill_q()
                self._play_sfx("hit")
            elif action == "skill_e" and pressed:
                self.core.use_skill_e()
                self._play_sfx("hit")
            elif action == "interact" and pressed:
                self.core.try_interact()
                self._play_sfx("ui_click")
                # Check if player interacted with a known NPC in content_data.
                if getattr(self.core, "active_dialogue_text", ""):
                    dlg = self.ui.modals.get("dialogue")
                    if dlg is not None:
                        dlg.show_dialogue("NPC", str(self.core.active_dialogue_text)[:220])
                        self.ui.open_modal("dialogue")
        except Exception:
            traceback.print_exc()

    def _on_quick_slot(self, index: int) -> None:
        if self.in_play and not self.paused:
            try:
                self.core.use_quick_slot(index)
                self._play_sfx("ui_click")
            except Exception:
                traceback.print_exc()

    def _on_start_new_game(self, hero_id: str, difficulty_id: str) -> None:
        try:
            cls = self._PlayerClass(str(hero_id).lower())
        except Exception:
            cls = self._PlayerClass.KNIGHT
        self.difficulty_id = str(difficulty_id).lower() or "normal"
        self.core.new_game(cls)
        if self.difficulty_id == "maniac":
            self.core.player.region = "maniac"
        if self.companion_ai is not None:
            try:
                self.companion_ai.set_mode(self.difficulty_id)
                self.companion_ai.x = float(self.core.player.x) - 32.0
                self.companion_ai.y = float(self.core.player.y) + 12.0
            except Exception:
                pass
        self.in_play = True
        self.paused = False
        self.move_x = 0.0
        self.move_y = 0.0
        self._load_zone_map(self.core.player.region or "citadel")
        self._apply_hero_class_data(cls.value)
        self.ui.show_play()
        self._play_zone_music(self.current_zone)

    def _on_continue(self) -> None:
        try:
            slot_id = self.storage.get_active_slot()
            slot = self.storage.load_slot(slot_id)
            if slot and isinstance(slot.get("core"), dict):
                self._restore_from_slot(slot)
                return
        except Exception:
            traceback.print_exc()
        self.ui.open_modal("saves")

    def _restore_from_slot(self, slot: Dict[str, Any]) -> None:
        self.core = self._GameCore.from_save_dict(slot["core"])
        self.difficulty_id = str(slot.get("difficulty", "normal"))
        if self._companion_mod is not None and isinstance(slot.get("companion"), dict):
            try:
                cls = getattr(self._companion_mod, "CompanionAI", None)
                if callable(cls):
                    self.companion_ai = cls.from_dict(slot["companion"])
            except Exception:
                pass
        self.in_play = True
        self.paused = False
        self._load_zone_map(self.core.player.region or "citadel")
        self._apply_hero_class_data(self.core.player.player_class.value)
        self.ui.close_modal()
        self.ui.show_play()
        self._play_zone_music(self.current_zone)

    def _on_pause_toggle(self, paused: bool) -> None:
        self.paused = bool(paused)
        if not self.paused and self._full_map_overlay is not None:
            self._toggle_full_map_overlay()

    def _on_save_slot(self, slot_id: int) -> None:
        try:
            payload: Dict[str, Any] = {
                "core": self.core.to_save_dict(),
                "region": self.core.player.region,
                "level": self.core.player.level,
                "hero": self.core.player.player_class.value,
                "difficulty": self.difficulty_id,
            }
            if self.companion_ai is not None and hasattr(self.companion_ai, "to_dict"):
                payload["companion"] = self.companion_ai.to_dict()
            self.storage.save_slot(payload, slot_id=slot_id, set_active=True)
        except Exception:
            traceback.print_exc()

    def _on_load_slot(self, slot_id: int) -> None:
        try:
            slot = self.storage.load_slot(slot_id)
            if slot and isinstance(slot.get("core"), dict):
                self._restore_from_slot(slot)
        except Exception:
            traceback.print_exc()

    def _on_delete_slot(self, slot_id: int) -> None:
        try:
            self.storage.delete_slot(slot_id)
        except Exception:
            traceback.print_exc()

    def _on_settings_change(self, new_settings: Dict[str, Any]) -> None:
        try:
            self.settings.update(new_settings)
            self._ensure_default_settings()
            self.storage.save_settings(self.settings)
            self._apply_audio_settings()
            if self.adaptive_gfx is not None:
                self.adaptive_gfx.set_override(self.settings.get("graphics", "auto"))
            self._restart_loop()
        except Exception:
            traceback.print_exc()

    def _on_dialogue_close(self) -> None:
        try:
            self.core.close_modal()
        except Exception:
            pass

    def _on_boon_pick(self, boon_id: str) -> None:
        try:
            self.core.apply_boon(boon_id)
            self._play_sfx("level_up")
        except Exception:
            traceback.print_exc()

    def _on_item_action(self, action: str, item_id: str) -> None:
        try:
            inv = self.core.player.inventory
            if action == "equip":
                inv.equip(item_id)
            elif action == "drop":
                inv.remove(item_id, 1)
            elif action == "use":
                for i, qid in enumerate(inv.quick_slots):
                    if qid == item_id:
                        self.core.use_quick_slot(i)
                        break
        except Exception:
            traceback.print_exc()

    def _on_shop_buy(self, item_id: str) -> None:
        try:
            self.core.buy_item(item_id, 1)
            self._play_sfx("ui_click")
        except Exception:
            traceback.print_exc()

    def _on_shop_sell(self, item_id: str) -> None:
        try:
            self.core.sell_item(item_id, 1)
            self._play_sfx("ui_click")
        except Exception:
            traceback.print_exc()

    def _on_blacksmith_upgrade(self, item_id: str) -> None:
        try:
            self.core.upgrade_equipment(item_id)
            self._play_sfx("level_up")
        except Exception:
            traceback.print_exc()

    def _on_waystone_travel(self, waystone_id: str) -> None:
        try:
            self.core.fast_travel(waystone_id)
            if self.core.player.region != self.current_zone:
                self._load_zone_map(self.core.player.region)
                self._play_zone_music(self.current_zone)
            self.ui.close_modal()
        except Exception:
            traceback.print_exc()

    def _on_return_main_menu(self) -> None:
        self.in_play = False
        self.paused = False
        self.ui.close_modal()
        if self.boss_bar is not None:
            try:
                self.boss_bar.hide_boss()
            except Exception:
                pass
        if self.telegraph is not None:
            try:
                self.telegraph.clear()
            except Exception:
                pass
        if self._audio is not None:
            try:
                self._audio.stop_all()
            except Exception:
                pass
        self.ui.show_main_menu()

    def _on_retry(self) -> None:
        try:
            self.core.respawn_player()
            self.ui.close_modal()
        except Exception:
            traceback.print_exc()

    def _on_quit(self) -> None:
        if self._audio is not None:
            try:
                self._audio.stop_all()
            except Exception:
                pass
        self.app.stop()

    def auto_save(self) -> None:
        if self.in_play:
            self._on_save_slot(self.storage.get_active_slot())

    # ------------------------------------------------------------------
    # Rendering & tick
    # ------------------------------------------------------------------

    def _to_proxies(self, items: List[Any], tex_key: str, size: float = 28.0) -> List[_RenderProxy]:
        tex = self.assets.get(tex_key)
        ox, oy = self.map_origin_x, self.map_origin_y
        cast_sh = bool(self.settings.get("shadows", False))
        return [
            _RenderProxy(
                x=ox + float(getattr(it, "x", 0.0)),
                y=oy + float(getattr(it, "y", 0.0)),
                w=size,
                h=size,
                texture=tex,
                cast_shadow=cast_sh,
            )
            for it in items
        ]

    def _build_npc_proxies(self, npcs: List[Any]) -> List[_RenderProxy]:
        proxies = self._to_proxies(npcs, "npc_elder", 28.0)
        ox, oy = self.map_origin_x, self.map_origin_y
        for npc in npcs:
            has_q = bool(getattr(npc, "dialogue_lines", None)) or bool(getattr(npc, "has_quest", False))
            if has_q and self._quest_marker_tex is not None:
                proxies.append(
                    _RenderProxy(
                        x=ox + float(getattr(npc, "x", 0.0)),
                        y=oy + float(getattr(npc, "y", 0.0)) - 22.0,
                        w=12.0,
                        h=16.0,
                        texture=self._quest_marker_tex,
                        color=(1.0, 0.86, 0.22, 1.0),
                        cast_shadow=False,
                        z_bias=2.0,
                    )
                )
        return proxies

    def _tick(self, dt: float) -> None:
        dt = min(max(dt, 0.001), 0.05)
        self._fps_smooth = self._fps_smooth * 0.9 + (1.0 / dt) * 0.1

        # Real AdaptiveGraphicsController API: update(dt), .preset
        if self.adaptive_gfx is not None:
            try:
                self.adaptive_gfx.update(dt)
                preset = self.adaptive_gfx.preset
                self.settings["shadows"] = bool(preset.lighting)
                self.settings["fog"] = bool(preset.fog)
                self.settings["particles"] = bool(preset.particles)
            except Exception:
                pass

        t0 = time.perf_counter()
        if self.in_play and not self.paused:
            try:
                self.core.update(dt, self.move_x, self.move_y)
                # Real CompanionAI API: update(dt, player, enemies)
                if self.companion_ai is not None:
                    self.companion_ai.update(dt, self.core.player, self.core.get_active_enemies())
                if self.core.player.region and self.core.player.region != self.current_zone:
                    self._load_zone_map(self.core.player.region)
                    self._play_zone_music(self.current_zone)
            except Exception:
                traceback.print_exc()
        self._last_update_ms = (time.perf_counter() - t0) * 1000.0

        t1 = time.perf_counter()
        if self.in_play:
            try:
                p = self.core.player
                px = self.map_origin_x + float(p.x)
                py = self.map_origin_y + float(p.y)
                self._player_proxy.x = px
                self._player_proxy.y = py
                self._player_proxy.cast_shadow = bool(self.settings.get("shadows", False))

                enemies = self._to_proxies(self.core.get_active_enemies(), "enemy_slime_0", 28.0)
                npcs = self._build_npc_proxies(self.core.get_active_npcs())
                if self.companion_ai is not None:
                    self._companion_proxy.x = self.map_origin_x + float(getattr(self.companion_ai, "x", p.x - 32.0))
                    self._companion_proxy.y = self.map_origin_y + float(getattr(self.companion_ai, "y", p.y + 12.0))
                    npcs.append(self._companion_proxy)
                inters = self._to_proxies(self.core.get_active_interactables(), "prop_chest_closed", 26.0)

                self.renderer.render(
                    cam_x=px,
                    cam_y=py,
                    player=self._player_proxy,
                    enemies=enemies,
                    npcs=npcs,
                    interactables=inters,
                    chests=(),
                    portals=(),
                    props=(),
                )
                if self.telegraph is not None:
                    self.telegraph.update(dt)
            except Exception:
                traceback.print_exc()
        self._last_draw_ms = (time.perf_counter() - t1) * 1000.0

        t2 = time.perf_counter()
        try:
            if self.in_play:
                p = self.core.player
                self.ui.hud.update_stats(
                    hp=float(p.hp),
                    max_hp=float(max(1.0, p.max_hp)),
                    stamina=float(p.stamina),
                    max_stamina=float(max(1.0, p.max_stamina)),
                    xp=float(p.xp),
                    max_xp=float(max(1.0, p.xp_to_next)),
                    level=int(p.level),
                    hero_name=p.player_class.value,
                    gold=int(p.gold),
                )
                self._sync_boss_hud(dt)
            self.ui.tick(
                dt=dt,
                fps=self._fps_smooth,
                update_ms=self._last_update_ms,
                draw_ms=self._last_draw_ms,
                ui_ms=self._last_ui_ms,
            )
        except Exception:
            traceback.print_exc()
        self._last_ui_ms = (time.perf_counter() - t2) * 1000.0

    def _sync_boss_hud(self, dt: float) -> None:
        boss_id = getattr(self.core, "active_boss_id", None)
        boss = self.core.get_enemy(boss_id) if boss_id else None

        if boss is not None:
            b_name = str(getattr(boss, "name", "Boss"))
            b_hp = float(getattr(boss, "hp", 0.0))
            b_max = float(max(1.0, getattr(boss, "max_hp", 1.0)))
            ratio = b_hp / b_max
            phase = 1 if ratio > 0.66 else (2 if ratio > 0.33 else 3)

            if self.boss_bar is not None:
                try:
                    if self._last_boss_id != boss_id:
                        self.boss_bar.show_boss(b_name, b_max, hp=b_hp, phase=phase, phase_text=f"Phase {phase}")
                        self._play_sfx("boss_roar")
                    else:
                        self.boss_bar.set_hp(b_hp, max_hp=b_max, phase=phase, phase_text=f"Phase {phase}")
                    self.boss_bar.update(dt)
                    self.ui.hud.set_boss(None)
                except Exception:
                    self.ui.hud.set_boss(name=b_name, hp=b_hp, max_hp=b_max)
            else:
                self.ui.hud.set_boss(name=b_name, hp=b_hp, max_hp=b_max)

            # Periodic red ground telegraph ring centered on active boss arena position.
            if self.telegraph is not None and not self.paused:
                self._telegraph_cd -= dt
                if self._telegraph_cd <= 0.0:
                    self._telegraph_cd = 2.6 if self.difficulty_id == "maniac" else 3.4
                    try:
                        p = self.core.player
                        cx = self.width_center() + (float(getattr(boss, "x", 0.0)) - float(p.x)) * 2.0
                        cy = self.height_center() - (float(getattr(boss, "y", 0.0)) - float(p.y)) * 2.0
                        self.telegraph.add_circle(cx, cy, radius=72.0, duration=0.95, tag="boss")
                    except Exception:
                        pass
            self._last_boss_id = boss_id
        else:
            if self._last_boss_id is not None:
                self._last_boss_id = None
                if self.boss_bar is not None:
                    try:
                        self.boss_bar.hide_boss()
                    except Exception:
                        pass
                if self.telegraph is not None:
                    try:
                        self.telegraph.clear("boss")
                    except Exception:
                        pass
                self._update_quest_tracker()
            self.ui.hud.set_boss(None)

    def width_center(self) -> float:
        return float(self.host.width) * 0.5 if self.host.width else 540.0

    def height_center(self) -> float:
        return float(self.host.height) * 0.5 if self.host.height else 270.0


class MemoriasApp(App):
    title = "Memorias"

    def build(self) -> FloatLayout:
        if platform == "android":
            try:
                from kivy.core.window import Window
                Window.fullscreen = "auto"
            except Exception:
                pass
        self._host = FloatLayout()
        self._host.add_widget(Label(text="Loading Memorias...", font_size="18sp"))
        self._controller = None
        return self._host

    def on_start(self) -> None:
        Clock.schedule_once(self._boot_game, 0.15)

    def _boot_game(self, _dt: float) -> None:
        try:
            self._controller = MemoriasGameController(app=self, host=self._host)
        except Exception:
            tb = traceback.format_exc()
            print(tb)
            try:
                os.makedirs(self.user_data_dir, exist_ok=True)
                with open(os.path.join(self.user_data_dir, "crash_log.txt"), "w", encoding="utf-8") as fh:
                    fh.write(tb)
            except Exception:
                pass
            self._host.clear_widgets()
            self._host.add_widget(
                Label(
                    text=f"Memorias Startup Error:\n{tb[-1200:]}",
                    font_size="11sp",
                    halign="left",
                    valign="top",
                    text_size=(max(200, self._host.width * 0.92), max(200, self._host.height * 0.92)),
                )
            )

    def on_pause(self) -> bool:
        try:
            if self._controller is not None:
                self._controller.auto_save()
        except Exception:
            pass
        return True

    def on_resume(self) -> None:
        pass


if __name__ == "__main__":
    MemoriasApp().run()
