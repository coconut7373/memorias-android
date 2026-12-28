"""Final Kivy entry point for Memorias (Android / Desktop).

Wires together:
- storage.py       : atomic JSON persistence (settings + multi-slot saves)
- assets.py        : dual-mode procedural/atlas OpenGL ES 2 textures
- world_renderer.py: native-aspect batched world renderer
- game_core.py     : pure-Python fixed-dt game simulation
- ui_kivy.py       : flat multi-touch UI, menus, HUD, and modals

Run loop uses Kivy's Clock.schedule_interval (no blocking while loops).
Android lifecycle hooks (on_pause / on_resume / on_stop) auto-save safely.
Audio wrapper (SoundManager) uses SoundLoader and safely no-ops on error.
"""

from __future__ import annotations

import logging
import os
import sys
import time
from typing import Any, Callable, Dict, List, Optional, Tuple

# Ensure repo root is on sys.path on all platforms / Android bootstraps.
_BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if _BASE_DIR not in sys.path:
    sys.path.insert(0, _BASE_DIR)

# Configure Kivy graphics BEFORE importing Window/App/UI modules.
from kivy.config import Config

Config.set("graphics", "fullscreen", "auto")
Config.set("graphics", "resizable", "0")
Config.set("graphics", "multisamples", "0")
Config.set("graphics", "maxfps", "60")
Config.set("kivy", "exit_on_escape", "0")

from kivy.app import App
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.uix.floatlayout import FloatLayout
from kivy.utils import platform as kivy_platform

try:
    from kivy.core.audio import SoundLoader
except Exception:  # pragma: no cover - safe fallback on headless/broken audio
    SoundLoader = None  # type: ignore[assignment]

# Local game modules (Steps 2-5).
import storage
import assets
import world_renderer
import game_core
import ui_kivy

logger = logging.getLogger("memorias.main")
if not logger.handlers:
    logging.basicConfig(
        level=logging.INFO,
        format="[%(levelname)s] %(name)s: %(message)s",
    )

# Default timing & tuning constants.
MAX_FRAME_DT = 0.05
PROF_INTERVAL_SEC = 0.25
MINIMAP_INTERVAL_SEC = 0.50  # 2 Hz minimap refresh
AUTOSAVE_INTERVAL_SEC = 60.0  # Periodic background safety save while playing
SFX_DIR = os.path.join(_BASE_DIR, "assets", "audio")

# Mapping from game event names to optional audio clip basenames in assets/audio/.
SFX_FILES: Dict[str, Tuple[str, float]] = {
    "attack": ("attack", 0.08),
    "hit": ("hit", 0.06),
    "crit": ("crit", 0.08),
    "parry": ("parry", 0.12),
    "dash": ("dash", 0.10),
    "skill_q": ("skill_q", 0.15),
    "skill_e": ("skill_e", 0.15),
    "hurt": ("hurt", 0.15),
    "loot": ("loot", 0.08),
    "level_up": ("level_up", 0.30),
    "heal": ("heal", 0.20),
    "shop_buy": ("coin", 0.10),
    "upgrade": ("anvil", 0.15),
    "ui_click": ("ui_click", 0.05),
    "waystone": ("waystone", 0.30),
    "portal": ("portal", 0.30),
    "death": ("death", 0.50),
    "victory": ("victory", 0.50),
}


class SoundManager:
    """Lightweight SoundLoader SFX wrapper that safely no-ops on audio failure.

    Older Android 8-10 devices occasionally fail OpenSL ES / SDL2 mixer init
    or drop audio buffers after backgrounding. Every operation is guarded so
    audio issues can never crash or stall the game loop.
    """

    def __init__(self, audio_dir: str = SFX_DIR, enabled: bool = True) -> None:
        self.audio_dir = audio_dir
        self.enabled = bool(enabled)
        self._disabled_permanently = False
        self._sounds: Dict[str, Any] = {}
        self._last_played: Dict[str, float] = {}
        self._min_intervals: Dict[str, float] = {}
        self._consecutive_errors = 0
        self._max_errors = 5

    def set_enabled(self, enabled: bool) -> None:
        self.enabled = bool(enabled)
        if not self.enabled:
            self.stop_all()

    def preload(self) -> int:
        """Load any present .ogg/.wav clips from assets/audio/.

        Missing files are silently skipped so the game runs cleanly with zero
        bundled audio files.
        """
        if self._disabled_permanently or SoundLoader is None:
            return 0
        if not os.path.isdir(self.audio_dir):
            return 0

        loaded = 0
        for key, (basename, min_interval) in SFX_FILES.items():
            self._min_intervals[key] = min_interval
            if key in self._sounds:
                continue
            path = self._find_audio_file(basename)
            if not path:
                continue
            try:
                sound = SoundLoader.load(path)
                if sound is not None:
                    self._sounds[key] = sound
                    loaded += 1
            except Exception as exc:
                self._record_error("load", key, exc)
                if self._disabled_permanently:
                    break
        return loaded

    def _find_audio_file(self, basename: str) -> Optional[str]:
        for ext in (".ogg", ".wav", ".mp3"):
            candidate = os.path.join(self.audio_dir, basename + ext)
            if os.path.isfile(candidate):
                return candidate
        return None

    def play(self, key: str, volume: float = 0.85) -> None:
        """Play a cached SFX clip safely; no-op if disabled or unavailable."""
        if not self.enabled or self._disabled_permanently:
            return
        sound = self._sounds.get(key)
        if sound is None:
            return

        now = time.monotonic()
        min_gap = self._min_intervals.get(key, 0.06)
        if now - self._last_played.get(key, 0.0) < min_gap:
            return
        self._last_played[key] = now

        try:
            sound.volume = max(0.0, min(1.0, float(volume)))
            if getattr(sound, "state", "") == "play":
                sound.stop()
            sound.play()
            self._consecutive_errors = 0
        except Exception as exc:
            self._record_error("play", key, exc)

    def stop_all(self) -> None:
        for sound in self._sounds.values():
            try:
                if getattr(sound, "state", "") == "play":
                    sound.stop()
            except Exception:
                pass

    def unload_all(self) -> None:
        self.stop_all()
        for sound in self._sounds.values():
            try:
                unload = getattr(sound, "unload", None)
                if callable(unload):
                    unload()
            except Exception:
                pass
        self._sounds.clear()

    def _record_error(self, op: str, key: str, exc: Exception) -> None:
        self._consecutive_errors += 1
        logger.warning("Audio %s failed for '%s': %s", op, key, exc)
        if self._consecutive_errors >= self._max_errors:
            self._disabled_permanently = True
            logger.warning("Disabling SFX after repeated audio errors on this device.")


def _safe_call(obj: Any, method_names: Tuple[str, ...], *args: Any, **kwargs: Any) -> Any:
    """Invoke the first callable method matching one of ``method_names``."""
    if obj is None:
        return None
    for name in method_names:
        fn = getattr(obj, name, None)
        if callable(fn):
            return fn(*args, **kwargs)
    return None


def _build_storage_manager() -> Any:
    if hasattr(storage, "StorageManager"):
        return storage.StorageManager()
    return storage


def _build_asset_manager() -> Any:
    if hasattr(assets, "AssetManager"):
        mgr = assets.AssetManager()
    else:
        mgr = assets
    _safe_call(mgr, ("load_all", "load", "init_textures"))
    return mgr


def _build_game_core() -> Any:
    for cls_name in ("GameCore", "GameEngine", "GameWorld"):
        cls = getattr(game_core, cls_name, None)
        if cls is not None:
            return cls()
    raise RuntimeError("game_core.py must expose GameCore")


def _build_world_renderer(asset_mgr: Any) -> Any:
    for cls_name in ("WorldRenderer", "Renderer"):
        cls = getattr(world_renderer, cls_name, None)
        if cls is not None:
            try:
                return cls(asset_manager=asset_mgr)
            except TypeError:
                try:
                    return cls(asset_mgr)
                except TypeError:
                    return cls()
    return None


def _load_settings(store: Any) -> Dict[str, Any]:
    data = _safe_call(store, ("load_settings", "get_settings"))
    if isinstance(data, dict):
        return dict(data)
    if hasattr(storage, "DEFAULT_SETTINGS"):
        return dict(storage.DEFAULT_SETTINGS)
    return {
        "preset": "medium",
        "target_fps": 60,
        "show_fps": True,
        "particles": True,
        "shadows": False,
        "screen_shake": True,
        "sound_on": True,
    }


def _save_settings(store: Any, settings: Dict[str, Any]) -> bool:
    result = _safe_call(store, ("save_settings", "set_settings"), settings)
    return True if result is None else bool(result)


class MemoriasRoot(FloatLayout):
    """Top-level Kivy widget coordinating rendering, game loop, input, and UI."""

    def __init__(self, app: "MemoriasApp", **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self.app = app

        # Core subsystems.
        self.store = _build_storage_manager()
        self.settings: Dict[str, Any] = _load_settings(self.store)
        self.active_slot: str = str(
            getattr(self.store, "active_slot", "slot_1") or "slot_1"
        )

        self.assets = _build_asset_manager()
        self.sound = SoundManager(
            audio_dir=SFX_DIR,
            enabled=bool(self.settings.get("sound_on", True)),
        )
        self.sound.preload()

        self.game = _build_game_core()
        self.renderer = _build_world_renderer(self.assets)

        # Mount renderer widget behind UI if it is a Kivy Widget.
        from kivy.uix.widget import Widget

        if isinstance(self.renderer, Widget):
            self.renderer.size_hint = (1, 1)
            self.add_widget(self.renderer)

        # UI layer (multi-touch controls + screens + modals).
        self.ui = self._build_ui()
        if isinstance(self.ui, Widget):
            self.ui.size_hint = (1, 1)
            self.add_widget(self.ui)

        # Loop / state flags.
        self.mode: str = "menu"  # "menu" | "playing" | "paused" | "modal" | "dead" | "victory"
        self._loop_event: Any = None
        self._target_fps: int = 60 if int(self.settings.get("target_fps", 60)) >= 45 else 30
        self._paused_by_os: bool = False
        self._last_tick_time: float = time.perf_counter()

        # Input state (merged from TouchControls + optional desktop keyboard).
        self._move_x: float = 0.0
        self._move_y: float = 0.0
        self._sprinting: bool = False
        self._keys_down: set[int] = set()
        self._key_move_x: float = 0.0
        self._key_move_y: float = 0.0

        # Profiling & throttled HUD updates.
        self._prof_timer: float = 0.0
        self._prof_frames: int = 0
        self._acc_update_ms: float = 0.0
        self._acc_draw_ms: float = 0.0
        self._acc_ui_ms: float = 0.0
        self._minimap_timer: float = 0.0
        self._autosave_timer: float = 0.0

        # Bind window events.
        Window.bind(size=self._on_window_resize)
        if kivy_platform not in ("android", "ios"):
            Window.bind(on_key_down=self._on_key_down, on_key_up=self._on_key_up)

        # Apply initial settings and viewport.
        self.apply_settings(self.settings, save=False)
        self._on_window_resize(Window, Window.size)
        self._sync_save_slots_to_ui()

        # Start non-blocking loop.
        self.start_loop()

    # ------------------------------------------------------------------
    # UI Construction & Callback Wiring
    # ------------------------------------------------------------------
    def _build_ui(self) -> Any:
        callbacks_cls = getattr(ui_kivy, "UICallbacks", None)
        ui_cls = getattr(ui_kivy, "UIManager", None)
        if ui_cls is None:
            raise RuntimeError("ui_kivy.py must expose UIManager")

        callback_map: Dict[str, Callable[..., Any]] = {
            # Menu & navigation
            "on_start_new": self.start_new_game,
            "on_new_game": self.start_new_game,
            "on_continue": self.continue_game,
            "on_load_slot": self.load_slot,
            "on_save_slot": self.save_slot,
            "on_delete_slot": self.delete_slot,
            "on_quit": self.quit_game,
            "on_pause": self.toggle_pause,
            "on_resume": self.resume_game,
            "on_return_menu": self.return_to_menu,
            # Settings
            "on_apply_settings": self.apply_settings,
            "on_settings_changed": self.apply_settings,
            # Touch controls
            "on_move": self.on_touch_move,
            "on_attack": lambda pressed=True: self.on_action("attack", pressed),
            "on_heavy_attack": lambda pressed=True: self.on_action("heavy_attack", pressed),
            "on_dash": lambda pressed=True: self.on_action("dash", pressed),
            "on_parry": lambda pressed=True: self.on_action("parry", pressed),
            "on_skill_q": lambda pressed=True: self.on_action("skill_q", pressed),
            "on_skill_e": lambda pressed=True: self.on_action("skill_e", pressed),
            "on_interact": lambda pressed=True: self.on_action("interact", pressed),
            "on_quick_slot": self.on_quick_slot,
            # Modals & progression
            "on_select_boon": self.on_select_boon,
            "on_buy_item": self.on_buy_item,
            "on_upgrade_gear": self.on_upgrade_gear,
            "on_equip_item": self.on_equip_item,
            "on_use_item": self.on_use_item,
            "on_fast_travel": self.on_fast_travel,
            "on_close_modal": self.on_close_modal,
            "on_respawn": self.on_respawn,
        }

        if callbacks_cls is not None:
            filtered = {}
            valid_fields = getattr(callbacks_cls, "__dataclass_fields__", None)
            if isinstance(valid_fields, dict):
                for key, fn in callback_map.items():
                    if key in valid_fields:
                        filtered[key] = fn
                callbacks_obj = callbacks_cls(**filtered)
            else:
                try:
                    callbacks_obj = callbacks_cls(**callback_map)
                except TypeError:
                    callbacks_obj = callbacks_cls()
                    for key, fn in callback_map.items():
                        if hasattr(callbacks_obj, key):
                            setattr(callbacks_obj, key, fn)
            return ui_cls(callbacks=callbacks_obj)

        return ui_cls()

    # ------------------------------------------------------------------
    # Loop Scheduling (no blocking while loops)
    # ------------------------------------------------------------------
    def start_loop(self) -> None:
        self.stop_loop()
        self._last_tick_time = time.perf_counter()
        interval = 0.0 if self._target_fps >= 60 else (1.0 / 30.0)
        self._loop_event = Clock.schedule_interval(self._update, interval)

    def stop_loop(self) -> None:
        if self._loop_event is not None:
            try:
                self._loop_event.cancel()
            except Exception:
                pass
            self._loop_event = None

    def _on_window_resize(self, _window: Any, size: Tuple[float, float]) -> None:
        w, h = int(size[0]), int(size[1])
        if w <= 0 or h <= 0:
            return
        _safe_call(self.renderer, ("on_resize", "update_viewport", "resize"), w, h)
        _safe_call(self.ui, ("on_resize", "update_layout"), w, h)

    # ------------------------------------------------------------------
    # Settings & Audio
    # ------------------------------------------------------------------
    def apply_settings(self, new_settings: Dict[str, Any], save: bool = True) -> None:
        if isinstance(new_settings, dict):
            self.settings.update(new_settings)

        fps_raw = int(self.settings.get("target_fps", 60))
        new_fps = 60 if fps_raw >= 45 else 30
        fps_changed = new_fps != self._target_fps
        self._target_fps = new_fps

        try:
            Config.set("graphics", "maxfps", str(self._target_fps))
        except Exception:
            pass

        self.sound.set_enabled(bool(self.settings.get("sound_on", True)))
        _safe_call(self.renderer, ("apply_settings", "set_graphics_settings"), self.settings)
        _safe_call(self.ui, ("apply_settings", "set_settings"), self.settings)

        if fps_changed and self._loop_event is not None and not self._paused_by_os:
            self.start_loop()

        if save:
            _save_settings(self.store, self.settings)

    # ------------------------------------------------------------------
    # Save / Load Helpers
    # ------------------------------------------------------------------
    def _serialize_game_state(self) -> Dict[str, Any]:
        payload = _safe_call(self.game, ("to_save_dict", "serialize", "get_save_data"))
        if isinstance(payload, dict):
            return payload
        return {}

    def _restore_game_state(self, data: Dict[str, Any]) -> bool:
        if not isinstance(data, dict) or not data:
            return False
        res = _safe_call(self.game, ("from_save_dict", "load_save_data", "deserialize"), data)
        return True if res is None else bool(res)

    def _sync_save_slots_to_ui(self) -> None:
        summaries = _safe_call(self.store, ("list_slots", "get_slot_summaries"))
        if summaries is not None:
            _safe_call(self.ui, ("set_save_slots", "update_save_slots"), summaries)

    def save_slot(self, slot_id: Optional[str] = None, silent: bool = False) -> bool:
        target = slot_id or self.active_slot
        self.active_slot = str(target)
        payload = self._serialize_game_state()
        if not payload:
            return False
        ok = False
        try:
            res = _safe_call(self.store, ("save_slot", "save_game"), target, payload)
            ok = True if res is None else bool(res)
        except Exception as exc:
            logger.warning("Failed to save slot '%s': %s", target, exc)
            ok = False

        if ok:
            self._sync_save_slots_to_ui()
            if not silent:
                _safe_call(self.ui, ("show_toast", "notify"), f"Saved ({target})")
        return ok

    def load_slot(self, slot_id: str) -> bool:
        data = _safe_call(self.store, ("load_slot", "load_game"), slot_id)
        if not isinstance(data, dict):
            _safe_call(self.ui, ("show_toast", "notify"), "Empty save slot")
            return False
        self.active_slot = str(slot_id)
        if self._restore_game_state(data):
            self.mode = "playing"
            self._autosave_timer = 0.0
            _safe_call(self.ui, ("show_screen", "set_screen"), "play")
            self.sound.play("ui_click")
            return True
        _safe_call(self.ui, ("show_toast", "notify"), "Could not load save")
        return False

    def delete_slot(self, slot_id: str) -> None:
        _safe_call(self.store, ("delete_slot",), slot_id)
        self._sync_save_slots_to_ui()
        self.sound.play("ui_click")

    def auto_save(self) -> None:
        """Persist current run and settings safely (called on pause/stop/timer)."""
        try:
            _save_settings(self.store, self.settings)
        except Exception as exc:
            logger.warning("Settings auto-save failed: %s", exc)
        if self.mode in ("playing", "paused", "modal"):
            self.save_slot(self.active_slot, silent=True)

    # ------------------------------------------------------------------
    # Game Flow Callbacks
    # ------------------------------------------------------------------
    def start_new_game(self, hero_class: str = "knight", difficulty: str = "normal") -> None:
        self.sound.play("ui_click")
        res = _safe_call(self.game, ("new_game", "start_new_game", "reset"), hero_class, difficulty)
        if res is None and not hasattr(self.game, "new_game"):
            _safe_call(self.game, ("start",), hero_class=hero_class, difficulty=difficulty)
        self.mode = "playing"
        self._move_x = 0.0
        self._move_y = 0.0
        self._autosave_timer = 0.0
        _safe_call(self.ui, ("show_screen", "set_screen"), "play")
        self.save_slot(self.active_slot, silent=True)

    def continue_game(self) -> None:
        self.sound.play("ui_click")
        if not self.load_slot(self.active_slot):
            _safe_call(self.ui, ("show_screen", "set_screen"), "hero_select")

    def toggle_pause(self) -> None:
        if self.mode == "playing":
            self.mode = "paused"
            self._move_x = 0.0
            self._move_y = 0.0
            _safe_call(self.ui, ("show_screen", "set_screen"), "pause")
            self.sound.play("ui_click")
        elif self.mode == "paused":
            self.resume_game()

    def resume_game(self) -> None:
        if self.mode in ("paused", "modal"):
            self.mode = "playing"
            self._last_tick_time = time.perf_counter()
            _safe_call(self.ui, ("show_screen", "set_screen"), "play")
            self.sound.play("ui_click")

    def return_to_menu(self) -> None:
        self.auto_save()
        self.mode = "menu"
        self._move_x = 0.0
        self._move_y = 0.0
        self._sync_save_slots_to_ui()
        _safe_call(self.ui, ("show_screen", "set_screen"), "menu")
        self.sound.play("ui_click")

    def quit_game(self) -> None:
        self.auto_save()
        self.app.stop()

    def on_respawn(self) -> None:
        _safe_call(self.game, ("respawn_at_campfire", "respawn"))
        self.mode = "playing"
        _safe_call(self.ui, ("show_screen", "set_screen"), "play")
        self.sound.play("heal")

    # ------------------------------------------------------------------
    # Input Handlers (Multi-Touch + Optional Desktop Keyboard)
    # ------------------------------------------------------------------
    def on_touch_move(self, dx: float, dy: float, sprint: bool = False) -> None:
        self._move_x = max(-1.0, min(1.0, float(dx)))
        self._move_y = max(-1.0, min(1.0, float(dy)))
        self._sprinting = bool(sprint)

    def on_action(self, action: str, pressed: bool = True) -> None:
        if self.mode != "playing" or not pressed:
            return
        _safe_call(self.game, ("trigger_action", "handle_action", "do_action"), action)
        if action in ("attack", "heavy_attack"):
            self.sound.play("attack")
        elif action == "dash":
            self.sound.play("dash")
        elif action == "parry":
            self.sound.play("parry")
        elif action == "skill_q":
            self.sound.play("skill_q")
        elif action == "skill_e":
            self.sound.play("skill_e")

    def on_quick_slot(self, index: int) -> None:
        if self.mode != "playing":
            return
        used = _safe_call(self.game, ("use_quick_slot",), int(index))
        if used:
            self.sound.play("heal")

    def on_select_boon(self, boon_id: str) -> None:
        _safe_call(self.game, ("choose_boon", "select_boon"), boon_id)
        self.resume_game()

    def on_buy_item(self, item_id: str) -> None:
        ok = _safe_call(self.game, ("buy_item",), item_id)
        if ok:
            self.sound.play("shop_buy")

    def on_upgrade_gear(self, slot_name: str) -> None:
        ok = _safe_call(self.game, ("upgrade_gear", "upgrade_item"), slot_name)
        if ok:
            self.sound.play("upgrade")

    def on_equip_item(self, item_id: str) -> None:
        _safe_call(self.game, ("equip_item",), item_id)
        self.sound.play("ui_click")

    def on_use_item(self, item_id: str) -> None:
        _safe_call(self.game, ("use_item",), item_id)
        self.sound.play("heal")

    def on_fast_travel(self, waystone_id: str) -> None:
        _safe_call(self.game, ("fast_travel", "travel_to_waystone"), waystone_id)
        self.sound.play("waystone")
        self.resume_game()

    def on_close_modal(self) -> None:
        self.resume_game()

    def _on_key_down(
        self, _window: Any, key: int, _scancode: int, _codepoint: str, _modifiers: List[str]
    ) -> bool:
        self._keys_down.add(key)
        self._recompute_key_move()
        if key == 27:  # Escape
            self.toggle_pause()
            return True
        if key in (32, 106):  # Space / J
            self.on_action("attack", True)
        elif key == 107:  # K
            self.on_action("parry", True)
        elif key in (304, 303):  # Shift
            self.on_action("dash", True)
        elif key == 113:  # Q
            self.on_action("skill_q", True)
        elif key == 101:  # E
            self.on_action("skill_e", True)
        elif key == 102:  # F
            self.on_action("interact", True)
        return False

    def _on_key_up(self, _window: Any, key: int, _scancode: int) -> bool:
        self._keys_down.discard(key)
        self._recompute_key_move()
        return False

    def _recompute_key_move(self) -> None:
        mx = 0.0
        my = 0.0
        if 97 in self._keys_down or 276 in self._keys_down:  # A / Left
            mx -= 1.0
        if 100 in self._keys_down or 275 in self._keys_down:  # D / Right
            mx += 1.0
        if 115 in self._keys_down or 274 in self._keys_down:  # S / Down
            my -= 1.0
        if 119 in self._keys_down or 273 in self._keys_down:  # W / Up
            my += 1.0
        self._key_move_x = mx
        self._key_move_y = my

    # ------------------------------------------------------------------
    # Event Processing from GameCore
    # ------------------------------------------------------------------
    def _process_game_events(self) -> None:
        events = _safe_call(self.game, ("drain_events", "pop_events"))
        if not events:
            return
        for evt in events:
            etype = getattr(evt, "kind", None) or getattr(evt, "type", None) or ""
            if etype in ("hit", "enemy_hit", "crit", "hurt", "loot", "level_up", "portal", "heal"):
                self.sound.play("hit" if etype == "enemy_hit" else str(etype))
            elif etype == "save_request":
                self.save_slot(self.active_slot, silent=False)
            elif etype == "level_up_modal":
                self.mode = "modal"
                _safe_call(self.ui, ("open_modal", "show_modal"), "boons", evt)
            elif etype in ("dialogue", "shop", "blacksmith", "waystone"):
                self.mode = "modal"
                _safe_call(self.ui, ("open_modal", "show_modal"), etype, evt)
            elif etype == "player_dead":
                self.mode = "dead"
                self.sound.play("death")
                _safe_call(self.ui, ("show_screen", "set_screen"), "death")
            elif etype == "victory":
                self.mode = "victory"
                self.sound.play("victory")
                self.auto_save()
                _safe_call(self.ui, ("show_screen", "set_screen"), "victory")

    # ------------------------------------------------------------------
    # Main Non-Blocking Frame Tick
    # ------------------------------------------------------------------
    def _update(self, raw_dt: float) -> None:
        if self._paused_by_os:
            return

        now = time.perf_counter()
        measured_dt = max(0.0, now - self._last_tick_time)
        self._last_tick_time = now
        dt = min(raw_dt if raw_dt > 0.0 else measured_dt, MAX_FRAME_DT)

        # 1) Simulation Update
        t0 = time.perf_counter()
        if self.mode == "playing":
            mx = self._move_x if abs(self._move_x) > 0.01 else self._key_move_x
            my = self._move_y if abs(self._move_y) > 0.01 else self._key_move_y
            _safe_call(self.game, ("update",), dt, mx, my)
            self._process_game_events()

            self._autosave_timer += dt
            if self._autosave_timer >= AUTOSAVE_INTERVAL_SEC:
                self._autosave_timer = 0.0
                self.save_slot(self.active_slot, silent=True)
        t1 = time.perf_counter()

        # 2) World Draw
        if self.renderer is not None and self.mode != "menu":
            _safe_call(self.renderer, ("render", "draw", "update"), self.game, dt)
        t2 = time.perf_counter()

        # 3) Throttled UI / HUD & Minimap
        if self.mode == "playing":
            _safe_call(self.ui, ("update_hud",), self.game)
            self._minimap_timer += dt
            if self._minimap_timer >= MINIMAP_INTERVAL_SEC:
                self._minimap_timer = 0.0
                _safe_call(self.ui, ("update_minimap",), self.game)
        t3 = time.perf_counter()

        # 4) Profiler readout (updated at 4 Hz to avoid string churn every frame)
        self._acc_update_ms += (t1 - t0) * 1000.0
        self._acc_draw_ms += (t2 - t1) * 1000.0
        self._acc_ui_ms += (t3 - t2) * 1000.0
        self._prof_frames += 1
        self._prof_timer += measured_dt if measured_dt > 0.0 else dt

        if self._prof_timer >= PROF_INTERVAL_SEC and self._prof_frames > 0:
            fps = self._prof_frames / self._prof_timer
            inv_n = 1.0 / self._prof_frames
            u_ms = self._acc_update_ms * inv_n
            d_ms = self._acc_draw_ms * inv_n
            ui_ms = self._acc_ui_ms * inv_n
            _safe_call(self.ui, ("update_perf_badge", "set_fps"), fps, u_ms, d_ms, ui_ms)
            self._prof_timer = 0.0
            self._prof_frames = 0
            self._acc_update_ms = 0.0
            self._acc_draw_ms = 0.0
            self._acc_ui_ms = 0.0

    # ------------------------------------------------------------------
    # Android / OS Lifecycle Hooks
    # ------------------------------------------------------------------
    def handle_pause(self) -> None:
        self._paused_by_os = True
        self.stop_loop()
        self._move_x = 0.0
        self._move_y = 0.0
        self._keys_down.clear()
        self._key_move_x = 0.0
        self._key_move_y = 0.0
        self.sound.stop_all()
        self.auto_save()

    def handle_resume(self) -> None:
        self._paused_by_os = False
        self._last_tick_time = time.perf_counter()
        self._on_window_resize(Window, Window.size)
        self.sound.set_enabled(bool(self.settings.get("sound_on", True)))
        self.start_loop()

    def handle_stop(self) -> None:
        self.stop_loop()
        self.auto_save()
        self.sound.unload_all()


class MemoriasApp(App):
    """Kivy App subclass with safe Android lifecycle handling."""

    title = "Memorias"

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self.root_widget: Optional[MemoriasRoot] = None

    def build(self) -> MemoriasRoot:
        self.root_widget = MemoriasRoot(app=self)
        return self.root_widget

    def on_pause(self) -> bool:
        """Keep the app alive on Android when switching apps and auto-save."""
        if self.root_widget is not None:
            try:
                self.root_widget.handle_pause()
            except Exception as exc:
                logger.warning("Error during on_pause: %s", exc)
        return True

    def on_resume(self) -> None:
        """Resume loop cleanly without a delta-time spike."""
        if self.root_widget is not None:
            try:
                self.root_widget.handle_resume()
            except Exception as exc:
                logger.warning("Error during on_resume: %s", exc)

    def on_stop(self) -> None:
        """Perform final auto-save and release audio resources on exit."""
        if self.root_widget is not None:
            try:
                self.root_widget.handle_stop()
            except Exception as exc:
                logger.warning("Error during on_stop: %s", exc)


if __name__ == "__main__":
    MemoriasApp().run()