"""Memorias (Kivy OpenGL ES 2 port) — main entry point.

Wires together:
  - storage.py        (StorageManager: atomic JSON settings & save slots)
  - assets.py         (AssetManager: procedural GPU textures / optional atlas)
  - world_renderer.py (WorldRenderer: chunked OpenGL ES 2 GPU tile/entity renderer)
  - game_core.py      (GameCore: pure Python gameplay, AI, combat, boss, NPCs)
  - ui_kivy.py        (UIManager: Main Menu, Hero Select, HUD, TouchControls, Modals)

Zero Pygame imports — built strictly for Android Kivy APK builds via Buildozer.
"""
from __future__ import annotations

import os
import time
import traceback
from typing import Any, Dict, List, Optional

from kivy.app import App
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.label import Label
from kivy.utils import platform

from assets import AssetManager
from game_core import GameCore, GamePhase, PlayerClass
from storage import StorageManager
from ui_kivy import UICallbacks, UIManager
from world_renderer import WorldRenderer


def _build_zone_tiles(zone_id: str, w: int = 48, h: int = 36) -> List[List[str]]:
    """Generate a lightweight playable tile grid for the active zone."""
    tiles: List[List[str]] = []
    if zone_id == "highland":
        base_a, base_b, path_t, wall_t = "tile_grass", "tile_sand", "tile_path", "tile_wall"
    elif zone_id == "mirewood":
        base_a, base_b, path_t, wall_t = "tile_dirt", "tile_grass_alt", "tile_water", "tile_wall"
    else:
        base_a, base_b, path_t, wall_t = "tile_stone", "tile_grass_alt", "tile_path", "tile_wall"

    cx, cy = w // 2, h // 2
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


class _RenderProxy:
    """Lightweight adapter mapping game_core entities to WorldRenderer attributes."""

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


class MemoriasRoot(FloatLayout):
    """Root widget hosting the GPU WorldRenderer beneath the lightweight UIManager."""

    def __init__(self, app: "MemoriasApp", **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self.app = app
        self.storage = StorageManager()
        self.settings: Dict[str, Any] = self.storage.load_settings()

        self.assets = AssetManager()
        self.assets.load_all()

        self.tile_size = 32
        self.map_w = 48
        self.map_h = 36
        self.map_origin_x = (self.map_w * self.tile_size) * 0.5
        self.map_origin_y = (self.map_h * self.tile_size) * 0.5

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
        self.in_play = False
        self.paused = False

        # Input state from TouchControls
        self.move_x = 0.0
        self.move_y = 0.0
        self.sprinting = False

        # Profiler state
        self._fps_smooth = 60.0
        self._last_update_ms = 0.0
        self._last_draw_ms = 0.0
        self._last_ui_ms = 0.0
        self._loop_event = None
        self._player_proxy = _RenderProxy(w=32.0, h=32.0, texture=self.assets.get("player_idle_0"))

        # WorldRenderer layer (OpenGL ES 2)
        self.renderer = WorldRenderer(
            tile_size=self.tile_size,
            base_view_height=360.0,
            y_down=True,
            max_bakes_per_frame=3,
            max_cached_chunks=48,
        )
        self.add_widget(self.renderer)
        self._load_zone_map("citadel")

        # UI layer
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
        self.add_widget(self.ui)
        self.ui.show_main_menu()

        self._restart_loop()

    # ------------------------------------------------------------------ loop
    def _target_fps(self) -> int:
        try:
            fps = int(self.settings.get("target_fps", 60))
            return 30 if fps <= 30 else 60
        except Exception:
            return 60

    def _restart_loop(self) -> None:
        if self._loop_event is not None:
            self._loop_event.cancel()
        interval = 1.0 / float(self._target_fps())
        self._loop_event = Clock.schedule_interval(self._tick, interval)

    def _load_zone_map(self, zone_id: str) -> None:
        self.current_zone = zone_id
        tiles = _build_zone_tiles(zone_id, self.map_w, self.map_h)
        self.renderer.set_zone(
            zone_id=zone_id,
            tiles=tiles,
            tile_textures=self.tile_textures,
            prebake_around=(self.map_origin_x, self.map_origin_y),
        )

    # ------------------------------------------------------------------ input callbacks
    def _on_move(self, dx: float, dy: float, sprinting: bool) -> None:
        self.move_x = float(dx)
        self.move_y = float(-dy)  # Kivy joystick Y-up -> world Y-down
        self.sprinting = bool(sprinting)

    def _on_action(self, action: str, pressed: bool) -> None:
        if not self.in_play or self.paused:
            return
        try:
            if action == "attack" and pressed:
                self.core.basic_attack()
            elif action == "dash" and pressed:
                self.core.start_dash(self.move_x, self.move_y)
            elif action == "parry":
                if pressed:
                    self.core.begin_parry()
                else:
                    self.core.end_parry()
            elif action == "skill_q" and pressed:
                self.core.use_skill_q()
            elif action == "skill_e" and pressed:
                self.core.use_skill_e()
            elif action == "interact" and pressed:
                self.core.try_interact()
        except Exception:
            traceback.print_exc()

    def _on_quick_slot(self, index: int) -> None:
        if self.in_play and not self.paused:
            try:
                self.core.use_quick_slot(index)
            except Exception:
                traceback.print_exc()

    # ------------------------------------------------------------------ flow callbacks
    def _on_start_new_game(self, hero_id: str, difficulty_id: str) -> None:
        try:
            cls = PlayerClass(str(hero_id).lower())
        except Exception:
            cls = PlayerClass.KNIGHT
        self.core.new_game(cls)
        self.in_play = True
        self.paused = False
        self.move_x = 0.0
        self.move_y = 0.0
        self._load_zone_map(self.core.player.region or "citadel")
        self.ui.show_play()

    def _on_continue(self) -> None:
        try:
            slot_id = self.storage.get_active_slot()
            slot = self.storage.load_slot(slot_id)
            if slot and isinstance(slot.get("core"), dict):
                self.core = GameCore.from_save_dict(slot["core"])
                self.in_play = True
                self.paused = False
                self._load_zone_map(self.core.player.region or "citadel")
                self.ui.show_play()
                return
        except Exception:
            traceback.print_exc()
        self.ui.open_modal("saves")

    def _on_pause_toggle(self, paused: bool) -> None:
        self.paused = bool(paused)

    def _on_save_slot(self, slot_id: int) -> None:
        try:
            payload = {
                "core": self.core.to_save_dict(),
                "region": self.core.player.region,
                "level": self.core.player.level,
                "hero": self.core.player.player_class.value,
            }
            self.storage.save_slot(payload, slot_id=slot_id, set_active=True)
        except Exception:
            traceback.print_exc()

    def _on_load_slot(self, slot_id: int) -> None:
        try:
            slot = self.storage.load_slot(slot_id)
            if slot and isinstance(slot.get("core"), dict):
                self.core = GameCore.from_save_dict(slot["core"])
                self.in_play = True
                self.paused = False
                self._load_zone_map(self.core.player.region or "citadel")
                self.ui.close_modal()
                self.ui.show_play()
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
            self.storage.save_settings(self.settings)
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
        except Exception:
            traceback.print_exc()

    def _on_shop_sell(self, item_id: str) -> None:
        try:
            self.core.sell_item(item_id, 1)
        except Exception:
            traceback.print_exc()

    def _on_blacksmith_upgrade(self, item_id: str) -> None:
        try:
            self.core.upgrade_equipment(item_id)
        except Exception:
            traceback.print_exc()

    def _on_waystone_travel(self, waystone_id: str) -> None:
        try:
            self.core.fast_travel(waystone_id)
            if self.core.player.region != self.current_zone:
                self._load_zone_map(self.core.player.region)
            self.ui.close_modal()
        except Exception:
            traceback.print_exc()

    def _on_return_main_menu(self) -> None:
        self.in_play = False
        self.paused = False
        self.ui.close_modal()
        self.ui.show_main_menu()

    def _on_retry(self) -> None:
        try:
            self.core.respawn_player()
            self.ui.close_modal()
        except Exception:
            traceback.print_exc()

    def _on_quit(self) -> None:
        self.app.stop()

    def auto_save(self) -> None:
        if self.in_play:
            self._on_save_slot(self.storage.get_active_slot())

    # ------------------------------------------------------------------ main tick
    def _to_proxies(self, items: List[Any], tex_key: str, size: float = 28.0) -> List[_RenderProxy]:
        tex = self.assets.get(tex_key)
        ox, oy = self.map_origin_x, self.map_origin_y
        out: List[_RenderProxy] = []
        for it in items:
            out.append(
                _RenderProxy(
                    x=ox + float(getattr(it, "x", 0.0)),
                    y=oy + float(getattr(it, "y", 0.0)),
                    w=size,
                    h=size,
                    texture=tex,
                    cast_shadow=bool(self.settings.get("shadows", False)),
                )
            )
        return out

    def _tick(self, dt: float) -> None:
        dt = min(max(dt, 0.001), 0.05)
        self._fps_smooth = self._fps_smooth * 0.9 + (1.0 / dt) * 0.1

        t0 = time.perf_counter()
        if self.in_play and not self.paused:
            try:
                self.core.update(dt, self.move_x, self.move_y)
                if self.core.player.region and self.core.player.region != self.current_zone:
                    self._load_zone_map(self.core.player.region)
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
                npcs = self._to_proxies(self.core.get_active_npcs(), "npc_elder", 28.0)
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


class MemoriasApp(App):
    title = "Memorias"

    def build(self) -> FloatLayout:
        if platform == "android":
            Window.fullscreen = "auto"
        try:
            self._root = MemoriasRoot(app=self)
            return self._root
        except Exception:
            tb = traceback.format_exc()
            print(tb)
            try:
                os.makedirs(self.user_data_dir, exist_ok=True)
                with open(os.path.join(self.user_data_dir, "crash_log.txt"), "w", encoding="utf-8") as fh:
                    fh.write(tb)
            except Exception:
                pass
            # Show readable crash message instead of instantly closing
            box = FloatLayout()
            box.add_widget(
                Label(
                    text=f"Memorias Startup Error:\n{tb[-1200:]}",
                    font_size="12sp",
                    halign="left",
                    valign="top",
                    text_size=(Window.width * 0.9, Window.height * 0.9),
                )
            )
            return box

    def on_pause(self) -> bool:
        try:
            if hasattr(self, "_root") and hasattr(self._root, "auto_save"):
                self._root.auto_save()
        except Exception:
            pass
        return True

    def on_resume(self) -> None:
        pass


if __name__ == "__main__":
    MemoriasApp().run()
