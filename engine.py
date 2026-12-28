"""Memorias - engine: Game loop, camera, audio synthesis, world simulation, saves."""
import base64
import json
import math
import os
import random
import sys
import time

import pygame

from sprites import (
    SCREEN_W, SCREEN_H, TILE, FPS, PAL, CLASS_IDS, CLASS_NAMES,
    DIR_DOWN, DIR_LEFT, DIR_RIGHT, DIR_UP,
    actor_surface, prop_surface, icon, text_surf, soft_glow, shadow_surf, ring_surf, vfx_arc,
    prop_foot_anchor, set_texture_options,
)
from mirewood import MirewoodWorld, PORTAL_CITADEL_TILE, PORTAL_MIRE_RETURN_TILE
from highland_world import (HighlandWorld, HighlandInteriorWorld, PORTAL_CITADEL_HIGHLAND_TILE, PORTAL_HIGHLAND_RETURN_TILE, PORTAL_CITADEL_SE_SHORTCUT_TILE, PORTAL_HIGHLAND_SE_SHORTCUT_TILE, WATERFALL_POOL_CENTER_TILE, INTERIOR_DOORS, NOTICE_BOARD_TILE, CHIMNEY_TILES)
from world_map import (
    Z_EAST_TOWN,
    WorldMap, MAP_W, MAP_H, ZONE_NAMES, ZONE_DARK, BLOCK_TILES, WATER_TILES,
    CITADEL_OFFSET_X, CITADEL_OFFSET_Y, CITADEL_MAP_V, world_map_size,
    T_DEEP, T_WATER, T_SHALLOW,
    Z_VILLAGE, Z_FOREST, Z_RIVER, Z_COURTYARD, Z_CLOISTER, Z_LIBRARY, Z_CAVERN, Z_SECRET, Z_SANCTUARY, Z_WILDS, Z_DEEPWOOD,
)
from entities import (
    Player, make_enemy, NPC, Companion, Waystone, Campfire, Shrine, Chest, RelicPedestal, Gate, LoreStele,
    Pool, Particle, DamageNumber, SlashArc, RingFX, AfterImage, Projectile, Drop,
    drop_is_blocked, find_safe_drop_pos, pick_open_drop_velocity,
    CLASS_BASE, ENEMY_NAMES, ST_ATTACK, ST_CHASE, ST_ALERT,
)

# ----------------------------------------------------------------------------- save / progression constants
_IS_ANDROID = "ANDROID_ARGUMENT" in os.environ or "ANDROID_PRIVATE" in os.environ


def _app_dir():
    """Return writable data dir on Android, executable dir (frozen) or script dir."""
    android_private = os.environ.get("ANDROID_PRIVATE")
    if android_private and os.path.isdir(android_private):
        return android_private
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


def resource_path(rel_path):
    """Resolve bundled resource path for both PyInstaller (_MEIPASS) and dev runs."""
    base_dir = getattr(sys, "_MEIPASS", _app_dir())
    return os.path.join(base_dir, rel_path)


APP_DIR = _app_dir()
SAVE_PATH = os.path.join(APP_DIR, "savegame.json")


def build_restart_command(resume_save=False, main_script=None):
    """Build a reliable relaunch command for both PyInstaller (.exe) and Python (.py)."""
    if getattr(sys, "frozen", False):
        cmd = [os.path.abspath(sys.executable)]
    else:
        script = main_script if main_script else os.path.join(APP_DIR, "main.py")
        cmd = [os.path.abspath(sys.executable), os.path.abspath(script)]
    cmd.append("--restarted")
    if resume_save:
        cmd.append("--resume-save")
    return cmd


def launch_restart_process(resume_save=False, delay=0.15):
    """Spawn a clean replacement process after SDL/mixer shutdown and exit safely."""
    if _IS_ANDROID:
        return False
    import subprocess
    import time as _time
    try:
        _time.sleep(max(0.0, float(delay)))
    except Exception:
        pass
    cmd = build_restart_command(resume_save=resume_save)
    kwargs = {"cwd": APP_DIR, "close_fds": True}
    if sys.platform == "win32":
        # Detach without opening a console window on Windows
        creationflags = 0
        creationflags |= getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x00000200)
        creationflags |= getattr(subprocess, "DETACHED_PROCESS", 0x00000008)
        creationflags |= getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
        kwargs["creationflags"] = creationflags
    else:
        kwargs["start_new_session"] = True
    try:
        subprocess.Popen(cmd, **kwargs)
        return True
    except Exception:
        try:
            subprocess.Popen(cmd, cwd=APP_DIR)
            return True
        except Exception:
            return False
SAVES_DIR = os.path.join(APP_DIR, "saves")
SAVE_SLOT_COUNT = 10
SAVE_SCHEMA_VERSION = 2
THUMB_SIZE = (288, 162)
MAP_DISPLAY_NAMES = {"citadel": "The Citadel", "mirewood": "Mirewood", "maniac": "Ashen Trial", "highland": "Highland Crossing"}
FOG_MAP_IDS = ("citadel", "mirewood", "maniac", "highland")
FOG_REVEAL_RADIUS = 14

# Single global enemy damage multiplier (2.0 = double damage on all non-training enemies, no double-scaling)
ENEMY_DMG_GLOBAL_MULT = 2.0

DIFF_ORDER = ("story", "normal", "heroic", "maniac")
DIFF_NAMES = {"story": "Story", "normal": "Normal", "heroic": "Heroic", "maniac": "Maniac"}
DIFF_DESC = {
    "story": "A gentler pilgrimage (x2 enemy dmg active). Foes fall faster.",
    "normal": "The intended journey through the ruined citadel (x2 enemy dmg).",
    "heroic": "Brutal foes, sharper senses (x2 enemy dmg). Veteran delvers only.",
    "maniac": "MANIAC: Blunt sword only, no Q/E skills, dedicated trial map, lethal x2+ foes.",
}
DIFFICULTY = {
    "story": {"enemy_hp": 0.70, "enemy_dmg": round(0.60 * ENEMY_DMG_GLOBAL_MULT, 2), "enemy_speed": 0.90, "aggro": 0.85, "xp": 1.15, "gold": 1.15},
    "normal": {"enemy_hp": 1.00, "enemy_dmg": round(1.00 * ENEMY_DMG_GLOBAL_MULT, 2), "enemy_speed": 1.00, "aggro": 1.00, "xp": 1.00, "gold": 1.00},
    "heroic": {"enemy_hp": 1.45, "enemy_dmg": round(1.40 * ENEMY_DMG_GLOBAL_MULT, 2), "enemy_speed": 1.12, "aggro": 1.20, "xp": 1.10, "gold": 1.25},
    "maniac": {"enemy_hp": 1.35, "enemy_dmg": round(1.40 * ENEMY_DMG_GLOBAL_MULT, 2), "enemy_speed": 1.12, "aggro": 1.20, "xp": 1.15, "gold": 1.25},
}

ITEMS = {
    "potion_hp": {"name": "Health Potion", "desc": "Restores 55 health.", "price": 28, "icon": "potion_hp",
                  "kind": "consumable", "value": 55, "max": 9},
    "potion_mp": {"name": "Mana Potion", "desc": "Restores 45 mana.", "price": 30, "icon": "potion_mp",
                  "kind": "consumable", "value": 45, "max": 9},
    "potion_stamina": {"name": "Stamina Draught", "desc": "Restores 55 stamina.", "price": 20, "icon": "potion_stamina",
                       "kind": "consumable", "value": 55, "max": 9},
    "elixir": {"name": "Golden Elixir", "desc": "Fully restores health, mana and stamina; grants a moment of invulnerability.",
               "price": 95, "icon": "elixir", "kind": "consumable", "value": 0, "max": 5},
    "iron": {"name": "Iron Ingot", "desc": "Raw iron for Dorn's forge. Also fetches a fair price.", "price": 18,
             "icon": "mat_iron", "kind": "material", "value": 0, "max": 99},
    "ember": {"name": "Ember Shard", "desc": "A warm shard from the courtyard braziers. Smithing material.", "price": 30,
              "icon": "mat_ember", "kind": "material", "value": 0, "max": 99},
    "crystal": {"name": "Crystal Shard", "desc": "Resonant crystal from the Echo Caverns. Smithing material.", "price": 42,
                "icon": "mat_crystal", "kind": "material", "value": 0, "max": 99},
}

PERKS = {
    "vitality": {"name": "Vitality", "desc": "+24 maximum health.", "icon": "perk_vitality"},
    "mana": {"name": "Deep Mana", "desc": "+16 maximum mana.", "icon": "perk_mana"},
    "vigor": {"name": "Vigor", "desc": "+14 maximum stamina.", "icon": "perk_vigor"},
    "might": {"name": "Might", "desc": "+12% attack damage.", "icon": "perk_might"},
    "crit": {"name": "Keen Eye", "desc": "+6% critical strike chance. Three ranks make criticals cause bleeding.", "icon": "perk_crit"},
    "regen": {"name": "Regeneration", "desc": "Regenerate 0.8 health per second.", "icon": "perk_regen"},
    "dash": {"name": "Fleet Step", "desc": "Dash recharges 13% faster and grants longer invulnerability. Three ranks charge your dash with lightning.", "icon": "perk_dash"},
    "vamp": {"name": "Bloodthirst", "desc": "Heal for 3% of the damage you deal.", "icon": "perk_vamp"},
    "swift": {"name": "Alacrity", "desc": "+9% attack speed and +5% movement speed.", "icon": "perk_swift"},
    "heavy": {"name": "Heavy Hand", "desc": "+22% charged heavy attack damage.", "icon": "perk_heavy"},
    "guard": {"name": "Iron Guard", "desc": "+5 defense and a more forgiving parry window.", "icon": "perk_guard"},
    "scholar": {"name": "Scholar", "desc": "+15% experience, +6% gold and +1.5 mana regeneration.", "icon": "perk_scholar"},
}

# CLASS_DATA: presentation + balance sheet per playable class (base numbers from entities.CLASS_BASE).
CLASS_DATA = {}
for _i, _cid in enumerate(CLASS_IDS):
    _base = dict(CLASS_BASE[_i])
    _base.update({"index": _i, "id": _cid, "name": CLASS_NAMES[_i],
                  "color": ((236, 200, 120), (130, 170, 255), (140, 220, 150))[_i]})
    CLASS_DATA[_cid] = _base

SFX_NAMES = (
    "ui_move", "ui_select", "ui_back", "ui_deny", "open",
    "slash", "heavy", "bow", "cast", "meteor", "volley", "pierce", "nova", "skill", "aegis",
    "dash", "parry", "block", "hurt", "enemy_hit", "enemy_slash", "enemy_bow", "enemy_cast", "enemy_die",
    "alert", "slam", "explosion", "boss_roar", "boss_shock", "boss_die", "blink", "player_die",
    "pickup", "gold", "quaff", "buy", "smith", "equip", "save", "travel",
    "campfire", "shrine", "chest", "relic", "gate", "level_up", "victory", "deny",
    "crit_hit", "skill_ready",
)
AMBIENT_NAMES = ("wind", "water", "fire")
SHOP_STOCK = ("potion_hp", "potion_mp", "potion_stamina", "elixir", "iron")
MAIN_MENU_ITEMS = ("main_start", "main_load", "settings_open", "main_quit")
MENU_BG_STATES = ("title", "hero_select", "load_menu")
PAUSE_ITEMS = ("pause_resume", "pause_save", "pause_load", "pause_settings", "pause_title", "pause_quit")
MAX_LEVEL = 30

# ----------------------------------------------------------------------------- live settings (settings.json)
SETTINGS_PATH = os.path.join(APP_DIR, "settings.json")
SETTINGS_VERSION = 1
PRESET_ORDER = ("low", "medium", "high", "ultra", "custom")
PRESET_NAMES = {"low": "Low", "medium": "Medium", "high": "High", "ultra": "Ultra Max", "custom": "Custom"}
LIGHTING_ORDER = ("off", "basic", "soft")
LIGHTING_NAMES = {"off": "Off", "basic": "Basic", "soft": "Soft"}
PARTICLE_STEPS = (0.25, 0.5, 1.0, 1.5)
PARTICLE_NAMES = {0.25: "25%", 0.5: "50%", 1.0: "100%", 1.5: "150%"}
TEXTURE_ORDER = ("low", "medium", "high")
TEXTURE_NAMES = {"low": "Low", "medium": "Medium", "high": "High"}
RESOLUTION_ORDER = ("854x480", "native", "1280x720", "1366x768", "1600x900", "1920x1080", "2560x1440", "3840x2160")
RESOLUTION_NAMES = {
    "854x480": "854x480 (480p)", "native": "Native", "1280x720": "1280x720 (HD)", "1366x768": "1366x768",
    "1600x900": "1600x900", "1920x1080": "1920x1080 (FHD)",
    "2560x1440": "2560x1440 (2K)", "3840x2160": "3840x2160 (4K)",
}
DISPLAY_MODE_ORDER = ("windowed", "borderless", "fullscreen")
DISPLAY_MODE_NAMES = {"windowed": "Windowed", "borderless": "Borderless", "fullscreen": "Fullscreen"}
SCALE_FILTER_ORDER = ("crisp", "smooth")
SCALE_FILTER_NAMES = {"crisp": "Crisp Pixel", "smooth": "Smooth"}
UI_SCALE_ORDER = (0.9, 1.0, 1.15, 1.25)
TEXT_SCALE_ORDER = ("small", "standard", "large")
TEXT_SCALE_NAMES = {"small": "Small", "standard": "Standard", "large": "Large"}
TEXT_SCALE_MULT = {"small": 0.85, "standard": 1.0, "large": 1.25}
CURSOR_COLOR_ORDER = ("ivory", "gold", "cyan")
CURSOR_COLOR_NAMES = {"ivory": "Ivory", "gold": "Pale Gold", "cyan": "Teal Cyan"}
CURSOR_SIZE_ORDER = ("small", "standard", "large")
CURSOR_SIZE_NAMES = {"small": "Small", "standard": "Standard", "large": "Large"}
LANG_ORDER = ("en", "vi")
LANG_NAMES = {"en": "English", "vi": "Tieng Viet"}

GFX_DEFAULTS = {
    "lighting": "soft", "lighting_intensity": 1.0, "volumetric": True, "cloud_shadows": True,
    "water_reflections": True, "bloom": True, "zone_fog": True, "particle_density": 1.0,
    "screen_shake": 1.0, "screen_shake_on": True, "camera_lookahead": True, "vsync": True, "fps_counter": False,
    "texture_quality": "high", "ground_details": True,
    "resolution": "1280x720", "display_mode": "borderless", "scale_filter": "crisp",
    "ui_scale": 1.0, "damage_numbers": True, "ui_text_scale": "standard",
    "cursor_reticle": True, "cursor_color": "ivory", "cursor_size": "standard",
    "aim_guide": True, "language": "en",
}
AUDIO_DEFAULTS = {"master": 0.80, "sfx": 0.85, "ambient": 0.60, "muted": False}
GFX_TOGGLES = (
    "volumetric", "cloud_shadows", "water_reflections", "bloom", "zone_fog",
    "vsync", "fps_counter", "ground_details", "screen_shake_on", "camera_lookahead", "damage_numbers",
    "cursor_reticle", "aim_guide",
)
AUDIO_KEYS = ("master", "sfx", "ambient")
SETTINGS_SLIDERS = ("gfx_lighting_intensity", "gfx_screen_shake", "audio_master", "audio_sfx", "audio_ambient")
# Presets drive the visual quality keys only.  vsync / fps_counter are display prefs and
# audio is an independent section, so selecting a preset never touches them.
PRESETS = {
    "low": {"lighting": "off", "zone_fog": False, "volumetric": False, "cloud_shadows": False,
            "water_reflections": False, "bloom": False, "particle_density": 0.25,
            "screen_shake": 0.0, "screen_shake_on": False, "damage_numbers": False,
            "texture_quality": "low", "ground_details": False},
    "medium": {"lighting": "soft", "volumetric": False, "cloud_shadows": True, "water_reflections": False,
               "bloom": True, "particle_density": 1.0, "screen_shake": 0.8,
               "texture_quality": "medium", "ground_details": False},
    "high": {"lighting": "soft", "volumetric": True, "cloud_shadows": True, "water_reflections": True,
             "bloom": True, "particle_density": 1.0, "screen_shake": 1.0,
             "texture_quality": "high", "ground_details": True},
    "ultra": {"lighting": "soft", "volumetric": True, "cloud_shadows": True, "water_reflections": True,
              "bloom": True, "particle_density": 1.5, "screen_shake": 1.0,
              "texture_quality": "high", "ground_details": True},
}


def _as_bool(value, default):
    if isinstance(value, bool):
        return value
    if isinstance(value, int) and value in (0, 1):
        return bool(value)
    return default


def _clamp01(value, default):
    if isinstance(value, bool):
        return default
    try:
        f = float(value)
    except Exception:
        return default
    if f != f:
        return default
    if f <= 0.0:
        return 0.0
    if f >= 1.0:
        return 1.0
    return f


def _valid_particle(value, default):
    if isinstance(value, bool):
        return default
    try:
        f = float(value)
    except Exception:
        return default
    if f != f:
        return default
    best = default
    best_d = 1e9
    for step in PARTICLE_STEPS:
        d = abs(step - f)
        if d < best_d:
            best_d = d
            best = step
    return best if best_d <= 0.08 else default


class Settings:
    """Live graphics + audio options persisted independently to settings.json.

    Every key is validated on load with a safe default fallback; corrupt / partial files
    repair themselves key-by-key and a missing file simply yields defaults.
    """

    def __init__(self, path=None):
        self.path = SETTINGS_PATH if path is None else path
        self.preset = "high"
        self.gfx = dict(GFX_DEFAULTS)
        self.audio = dict(AUDIO_DEFAULTS)
        self.loaded = False
        self.last_error = None
        self.load()

    # ---------------------------------------------------------------- persistence
    def to_dict(self):
        return {"version": SETTINGS_VERSION, "preset": self.preset,
                "graphics": dict(self.gfx), "audio": dict(self.audio)}

    def load(self):
        self.preset = "high"
        self.gfx = dict(GFX_DEFAULTS)
        self.audio = dict(AUDIO_DEFAULTS)
        self.loaded = False
        self.last_error = None
        path = self.path
        if not path:
            return False
        try:
            if not os.path.isfile(path):
                return False
            with open(path, "r", encoding="utf-8") as fh:
                raw = json.load(fh)
            if not isinstance(raw, dict):
                raise ValueError("settings root is not an object")
        except Exception as exc:
            self.last_error = str(exc)
            return False
        g_raw = raw.get("graphics") if isinstance(raw.get("graphics"), dict) else {}
        a_raw = raw.get("audio") if isinstance(raw.get("audio"), dict) else {}
        # A valid saved preset supplies the base values for keys missing from the file, so a
        # partial file like {"preset": "low"} restores low rather than silently reverting to defaults.
        preset = raw.get("preset")
        if not isinstance(preset, str) or preset not in PRESET_NAMES:
            preset = "custom"
        spec = PRESETS.get(preset)
        g = dict(GFX_DEFAULTS)
        if spec is not None:
            g.update(spec)
        a = dict(AUDIO_DEFAULTS)
        for k in GFX_TOGGLES:
            if k in g_raw:
                g[k] = _as_bool(g_raw[k], GFX_DEFAULTS[k])
        if g_raw.get("texture_quality") in TEXTURE_ORDER:
            g["texture_quality"] = g_raw["texture_quality"]
        if g_raw.get("resolution") in RESOLUTION_ORDER:
            g["resolution"] = g_raw["resolution"]
        if g_raw.get("display_mode") in DISPLAY_MODE_ORDER:
            g["display_mode"] = g_raw["display_mode"]
        if g_raw.get("scale_filter") in SCALE_FILTER_ORDER:
            g["scale_filter"] = g_raw["scale_filter"]
        if g_raw.get("ui_text_scale") in TEXT_SCALE_ORDER:
            g["ui_text_scale"] = g_raw["ui_text_scale"]
        if g_raw.get("cursor_color") in CURSOR_COLOR_ORDER:
            g["cursor_color"] = g_raw["cursor_color"]
        if g_raw.get("cursor_size") in CURSOR_SIZE_ORDER:
            g["cursor_size"] = g_raw["cursor_size"]
        if g_raw.get("language") in LANG_ORDER:
            g["language"] = g_raw["language"]
        if "ui_scale" in g_raw:
            try:
                us = float(g_raw["ui_scale"])
                if us in UI_SCALE_ORDER:
                    g["ui_scale"] = us
            except Exception:
                pass
        if g_raw.get("lighting") in LIGHTING_ORDER:
            g["lighting"] = g_raw["lighting"]
        if "particle_density" in g_raw:
            g["particle_density"] = _valid_particle(g_raw["particle_density"], GFX_DEFAULTS["particle_density"])
        if "screen_shake" in g_raw:
            g["screen_shake"] = _clamp01(g_raw["screen_shake"], GFX_DEFAULTS["screen_shake"])
        for k in AUDIO_KEYS:
            if k in a_raw:
                a[k] = _clamp01(a_raw[k], AUDIO_DEFAULTS[k])
        if "muted" in a_raw:
            a["muted"] = _as_bool(a_raw["muted"], AUDIO_DEFAULTS["muted"])
        self.gfx = g
        self.audio = a
        if spec is not None and any(g[k] != spec[k] for k in spec):
            preset = "custom"
        self.preset = preset
        self.loaded = True
        return True

    def save(self):
        path = self.path
        if not path:
            return False
        tmp = path + ".tmp"
        try:
            folder = os.path.dirname(path)
            if folder and not os.path.isdir(folder):
                os.makedirs(folder, exist_ok=True)
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump(self.to_dict(), fh, indent=2, sort_keys=True)
            os.replace(tmp, path)
            self.last_error = None
            return True
        except Exception as exc:
            self.last_error = str(exc)
            try:
                if os.path.isfile(tmp):
                    os.remove(tmp)
            except Exception:
                pass
            return False

    # ---------------------------------------------------------------- mutations
    def apply_preset(self, name):
        spec = PRESETS.get(name)
        if spec is None:
            return False
        for k, v in spec.items():
            self.gfx[k] = v
        self.preset = name
        return True

    def set_gfx(self, key, value):
        """Set one graphics option; any individual tweak marks the preset Custom."""
        if key not in self.gfx:
            return False
        if key in GFX_TOGGLES:
            value = _as_bool(value, self.gfx[key])
        elif key == "lighting":
            if value not in LIGHTING_ORDER:
                return False
        elif key == "particle_density":
            value = _valid_particle(value, self.gfx[key])
        elif key == "lighting_intensity":
            try:
                fv = float(value)
            except Exception:
                fv = self.gfx[key]
            value = max(0.5, min(1.5, round(fv * 100.0) / 100.0))
        elif key == "screen_shake":
            value = _clamp01(value, self.gfx[key])
        elif key == "texture_quality":
            if value not in TEXTURE_ORDER:
                return False
        elif key == "resolution":
            if value not in RESOLUTION_ORDER:
                return False
        elif key == "display_mode":
            if value not in DISPLAY_MODE_ORDER:
                return False
        elif key == "scale_filter":
            if value not in SCALE_FILTER_ORDER:
                return False
        elif key == "ui_text_scale":
            if value not in TEXT_SCALE_ORDER:
                return False
        elif key == "cursor_color":
            if value not in CURSOR_COLOR_ORDER:
                return False
        elif key == "cursor_size":
            if value not in CURSOR_SIZE_ORDER:
                return False
        elif key == "language":
            if value not in LANG_ORDER:
                return False
        elif key == "ui_scale":
            try:
                fv = float(value)
                if fv not in UI_SCALE_ORDER:
                    return False
                value = fv
            except Exception:
                return False
        else:
            return False
        changed = (value != self.gfx[key])
        self.gfx[key] = value
        self.preset = "custom"
        return changed

    def toggle_gfx(self, key):
        if key not in GFX_TOGGLES:
            return False
        return self.set_gfx(key, not bool(self.gfx.get(key, False)))

    def set_audio(self, key, value):
        if key == "muted":
            value = bool(value)
        elif key in AUDIO_KEYS:
            value = _clamp01(value, self.audio[key])
        else:
            return False
        changed = (value != self.audio[key])
        self.audio[key] = value
        return changed

    def reset(self):
        self.preset = "high"
        self.gfx = dict(GFX_DEFAULTS)
        self.audio = dict(AUDIO_DEFAULTS)

    def particle_scale(self):
        return float(self.gfx.get("particle_density", 1.0) or 0.0)


def frost_surface(screen):
    """Return a blurred, darkened copy of screen for overlay backdrops."""
    try:
        w, h = screen.get_size()
        sw, sh = max(1, w // 8), max(1, h // 8)
        small = pygame.transform.smoothscale(screen, (sw, sh))
        out = pygame.transform.smoothscale(small, (w, h))
        shade = pygame.Surface((w, h), pygame.SRCALPHA)
        shade.fill((6, 8, 18, 138))
        out.blit(shade, (0, 0))
        return out
    except Exception:
        try:
            return screen.copy()
        except Exception:
            return screen


# ----------------------------------------------------------------------------- camera
class Camera:
    # Mouse look-ahead tuning (independent of screen_shake)
    LOOKAHEAD_DEADZONE = 48.0    # px around player/screen center with zero offset
    LOOKAHEAD_MAX_X = 136.0      # wide horizontal offset for Ranger/Mage sightlines
    LOOKAHEAD_MAX_Y = 122.0      # vertical offset matched to 16:9 viewport
    LOOKAHEAD_SCALE_R = 260.0    # distance past deadzone that reaches full look-ahead
    FOLLOW_RATE = 14.0           # snappy exponential follow rate (no ~1s drag)
    BOSS_FOLLOW_RATE = 8.5       # smooth dramatic lerp entering/leaving boss arenas
    LOOKAHEAD_RATE = 16.0        # near-instant response when flicking the mouse
    LOOKAHEAD_EASE_RATE = 10.0   # smooth ease-back when menus open or look-ahead off

    def __init__(self, x=0.0, y=0.0, view_w=SCREEN_W, view_h=SCREEN_H):
        self.x = float(x)
        self.y = float(y)
        self.view_w = int(view_w)
        self.view_h = int(view_h)
        self.world = None
        self._shake = 0.0
        self._sx = 0.0
        self._sy = 0.0
        self._t = 0.0
        self.shake_scale = 1.0         # set from Settings.gfx["screen_shake"]
        self.lookahead_enabled = True  # set from Settings.gfx["camera_lookahead"]
        self.look_x = 0.0
        self.look_y = 0.0
        self._boss_blend = 0.0         # 0..1 smooth blend state for boss arena focus

    def set_viewport(self, vw, vh):
        self.view_w = max(1, int(vw))
        self.view_h = max(1, int(vh))
        self.x, self.y = self._clamp(self.x, self.y)

    def reset_lookahead(self):
        self.look_x = 0.0
        self.look_y = 0.0

    def stop_shake(self):
        self._shake = 0.0
        self._sx = 0.0
        self._sy = 0.0

    def shake(self, amount):
        scale = max(0.0, min(1.0, float(getattr(self, "shake_scale", 1.0))))
        if scale <= 0.0:
            self.stop_shake()
            return
        amt = float(amount) * scale
        if amt <= 0.0:
            return
        self._shake = min(24.0, max(self._shake, amt))

    def update_shake(self, dt):
        scale = max(0.0, min(1.0, float(getattr(self, "shake_scale", 1.0))))
        if scale <= 0.0:
            self.stop_shake()
            return
        self._t += dt
        if self._shake > 0.05:
            self._shake = max(0.0, self._shake - dt * (18.0 + self._shake * 2.2))
            self._sx = math.sin(self._t * 71.0) * self._shake * 0.55
            self._sy = math.cos(self._t * 59.0) * self._shake * 0.5
        else:
            self.stop_shake()

    def ox(self):
        return int(round(self.x + self._sx))

    def oy(self):
        return int(round(self.y + self._sy))

    def view(self):
        return pygame.Rect(self.ox(), self.oy(), self.view_w, self.view_h)

    def to_world(self, pos):
        return (pos[0] + self.ox(), pos[1] + self.oy())

    def to_screen(self, x, y):
        return (int(x - self.ox()), int(y - self.oy()))

    def _clamp(self, tx, ty):
        mw, mh = world_map_size(getattr(self, "world", None))
        max_x = max(0.0, float(mw * TILE - self.view_w))
        max_y = max(0.0, float(mh * TILE - self.view_h))
        tx = max(0.0, min(max_x, tx))
        ty = max(0.0, min(max_y, ty))
        return tx, ty

    def _compute_lookahead_target(self, base_x, base_y, player_x, player_y, mouse_pos, active):
        if not active or not self.lookahead_enabled or mouse_pos is None:
            return 0.0, 0.0
        # Anchor mouse offset relative to the un-looked-ahead player screen position
        # so camera motion never feeds back into the mouse vector (zero oscillation).
        anchor_x = player_x - base_x
        anchor_y = player_y - base_y
        # Clamp anchor into viewport so edge-of-map clamping feels natural
        anchor_x = max(0.0, min(float(self.view_w), anchor_x))
        anchor_y = max(0.0, min(float(self.view_h), anchor_y))
        dx = float(mouse_pos[0]) - anchor_x
        dy = float(mouse_pos[1]) - anchor_y
        dist = math.hypot(dx, dy)
        if dist <= self.LOOKAHEAD_DEADZONE:
            return 0.0, 0.0
        nx = dx / dist
        ny = dy / dist
        t = min(1.0, (dist - self.LOOKAHEAD_DEADZONE) / self.LOOKAHEAD_SCALE_R)
        # Smooth ease-out curve for crisp, controllable aiming at all angles
        strength = t * (2.0 - t)
        return nx * self.LOOKAHEAD_MAX_X * strength, ny * self.LOOKAHEAD_MAX_Y * strength

    def _boss_arena_target(self, player_x, player_y, boss_focus):
        boss_x, boss_y, arena_rect = boss_focus
        vw = float(self.view_w)
        vh = float(self.view_h)
        # 50/50 symmetric blend between Player and Boss (great for fast duels)
        bx = (player_x + boss_x) * 0.5
        by = (player_y + boss_y) * 0.5
        # Keep player safely inside screen (never pushed near viewport edge)
        safe_x = max(80.0, vw * 0.5 - 140.0)
        safe_y = max(72.0, vh * 0.5 - 120.0)
        bx = max(player_x - safe_x, min(player_x + safe_x, bx))
        by = max(player_y - safe_y, min(player_y + safe_y, by))
        tx = bx - vw * 0.5
        ty = by - vh * 0.5
        if arena_rect is not None:
            # If the arena fits on an axis, lock that axis cleanly to arena center.
            if arena_rect.w <= vw:
                tx = arena_rect.centerx - vw * 0.5
            else:
                min_x = float(arena_rect.left)
                max_x = float(arena_rect.right) - vw
                tx = max(min_x, min(max_x, tx))
            if arena_rect.h <= vh:
                ty = arena_rect.centery - vh * 0.5
            else:
                min_y = float(arena_rect.top)
                max_y = float(arena_rect.bottom) - vh
                ty = max(min_y, min(max_y, ty))
        return self._clamp(tx, ty)

    def ease_lookahead_back(self, dt):
        if dt <= 0.0:
            self.look_x = 0.0
            self.look_y = 0.0
            return
        k = 1.0 - math.exp(-dt * self.LOOKAHEAD_EASE_RATE)
        self.look_x *= (1.0 - k)
        self.look_y *= (1.0 - k)
        if abs(self.look_x) < 0.25:
            self.look_x = 0.0
        if abs(self.look_y) < 0.25:
            self.look_y = 0.0

    def update(self, target_x, target_y, world, dt, snap=False,
               mouse_pos=None, lookahead_active=False, boss_focus=None):
        base_tx, base_ty = self._clamp(target_x - self.view_w * 0.5, target_y - self.view_h * 0.5)

        if snap or dt <= 0.0:
            if boss_focus is not None:
                tx, ty = self._boss_arena_target(target_x, target_y, boss_focus)
                self.look_x = 0.0
                self.look_y = 0.0
                self._boss_blend = 1.0
            else:
                ltx, lty = self._compute_lookahead_target(
                    base_tx, base_ty, target_x, target_y, mouse_pos, lookahead_active
                )
                self.look_x, self.look_y = ltx, lty
                tx, ty = self._clamp(base_tx + self.look_x, base_ty + self.look_y)
                self._boss_blend = 0.0
            self.x, self.y = tx, ty
            self.update_shake(dt)
            return

        # Smooth boss-arena blend tracking
        want_boss = 1.0 if boss_focus is not None else 0.0
        bk = 1.0 - math.exp(-dt * self.BOSS_FOLLOW_RATE)
        self._boss_blend += (want_boss - self._boss_blend) * bk
        if abs(self._boss_blend - want_boss) < 0.005:
            self._boss_blend = want_boss

        # Mouse look-ahead: suppressed during boss lock & menus, eases smoothly back
        if boss_focus is None and lookahead_active and self.lookahead_enabled:
            ltx, lty = self._compute_lookahead_target(
                base_tx, base_ty, target_x, target_y, mouse_pos, True
            )
            lk = 1.0 - math.exp(-dt * self.LOOKAHEAD_RATE)
            self.look_x += (ltx - self.look_x) * lk
            self.look_y += (lty - self.look_y) * lk
        else:
            self.ease_lookahead_back(dt)

        if boss_focus is not None:
            tx, ty = self._boss_arena_target(target_x, target_y, boss_focus)
            # Softly incorporate a tiny residual look-ahead while transitioning
            rate = self.BOSS_FOLLOW_RATE
        else:
            tx, ty = self._clamp(base_tx + self.look_x, base_ty + self.look_y)
            rate = self.BOSS_FOLLOW_RATE if self._boss_blend > 0.02 else self.FOLLOW_RATE

        k = 1.0 - math.exp(-dt * rate)
        self.x += (tx - self.x) * k
        self.y += (ty - self.y) * k
        self.x, self.y = self._clamp(self.x, self.y)
        self.update_shake(dt)


# ----------------------------------------------------------------------------- procedural audio (44.1 kHz stereo synth)
_AUDIO_RATE = 22050 if _IS_ANDROID else 44100
_AUDIO_BUFFER = 2048 if _IS_ANDROID else 512
_AUDIO_CHANNELS = 16
_AUDIO_RESERVED = 3          # channels 0-2 are ambient beds; 3-15 are SFX
_SYNTH_CACHE = {}            # rate -> {"sounds": {name: bytes}, "amb": {name: bytes}, "variants": {name: [bytes]}}
_AUDIO_TIME = None


def _audio_now():
    global _AUDIO_TIME
    if _AUDIO_TIME is None:
        import time as _time
        _AUDIO_TIME = _time.monotonic
    return _AUDIO_TIME()


# per-sound anti-stack cooldown (seconds) for identical cues
_SFX_COOLDOWN = {
    "ui_move": 0.06, "ui_select": 0.07, "ui_back": 0.07, "ui_deny": 0.09, "open": 0.08,
    "slash": 0.11, "heavy": 0.14, "bow": 0.08, "dash": 0.14, "block": 0.08, "parry": 0.09,
    "hurt": 0.10, "enemy_hit": 0.085, "crit_hit": 0.095, "enemy_slash": 0.10, "enemy_bow": 0.09, "enemy_die": 0.09,
    "pickup": 0.06, "gold": 0.07, "equip": 0.08, "alert": 0.10,
}
_SFX_VARIANTS = ("slash", "heavy", "dash", "enemy_slash", "enemy_hit", "crit_hit", "hurt", "block", "pickup", "gold", "ui_move")

# Dedicated mixer channel groups (16 channels total: 0-2 ambient, 3-15 SFX)
_CH_PLAYER = (3, 4, 5)     # Player action: slash, heavy, dash, parry, block, skills
_CH_IMPACT = (6, 7, 8)     # Combat impacts: enemy_hit, crit_hit, hurt, slam, explosion
_CH_ENEMY = (9, 10, 11, 12)  # Enemy cues: enemy_slash, enemy_bow, enemy_cast, enemy_die, alert, boss_*
_CH_UI = (13, 14, 15)      # UI / loot / world cues

_PLAYER_CUES = frozenset(("slash", "heavy", "dash", "bow", "cast", "meteor", "volley", "pierce", "nova", "skill", "aegis", "parry", "block", "blink"))
_IMPACT_CUES = frozenset(("enemy_hit", "crit_hit", "hurt", "slam", "explosion"))
_ENEMY_CUES = frozenset(("enemy_slash", "enemy_bow", "enemy_cast", "enemy_die", "alert", "boss_roar", "boss_shock", "boss_die"))

def _sfx_group(name):
    if name in _PLAYER_CUES:
        return "player"
    if name in _IMPACT_CUES:
        return "impact"
    if name in _ENEMY_CUES:
        return "enemy"
    return "ui"


def _synth_encode(mono, pan=0.0, haas=0, peak=30000.0):
    """Interleave one mono float list into 16-bit signed stereo with equal-power panning."""
    from array import array
    n = len(mono)
    buf = array("h", [0]) * (2 * n)
    ang = (max(-1.0, min(1.0, pan)) + 1.0) * 0.25 * math.pi
    lg = math.cos(ang) * 1.41421356
    rg = math.sin(ang) * 1.41421356
    if haas > 0:
        h = min(int(haas), max(0, n - 1))
        for i in range(n):
            v = mono[i]
            w = mono[i - h] if i >= h else mono[n + i - h]
            a = int(v * lg * peak)
            b = int((v * 0.72 + w * 0.38) * rg * peak)
            if a > 32767:
                a = 32767
            elif a < -32768:
                a = -32768
            if b > 32767:
                b = 32767
            elif b < -32768:
                b = -32768
            buf[2 * i] = a
            buf[2 * i + 1] = b
    else:
        for i in range(n):
            v = mono[i]
            a = int(v * lg * peak)
            b = int(v * rg * peak)
            if a > 32767:
                a = 32767
            elif a < -32768:
                a = -32768
            if b > 32767:
                b = 32767
            elif b < -32768:
                b = -32768
            buf[2 * i] = a
            buf[2 * i + 1] = b
    return buf.tobytes()


def _synth_bank(rate=44100):
    """Synthesize every SFX and ambient loop as 16-bit stereo linear PCM bytes (cached per rate).

    Fast additive buffer engine: every layer writes straight into a mono float
    buffer using incremental oscillators and 2-term sine recurrences (no
    per-sample closures), then a shared edge-envelope + tanh soft-clip
    normalises the cue.  Cues are 100% procedural at 44.1 kHz.
    """
    pi = math.pi
    two = math.tau
    sin = math.sin
    cos = math.cos
    exp = math.exp
    tanh = math.tanh
    sqrt = math.sqrt
    inv_rate = 1.0 / rate
    inv_two_pi = 1.0 / two
    edge_in = max(1, int(0.0030 * rate))    # >= 3 ms floor prevents start clicks
    edge_out = max(1, int(0.0180 * rate))   # >= 18 ms fade-out prevents tail pops

    def L(fn, *a, **k):
        return (fn, a, k)

    # ---------------------------------------------------------------- additive partial (recurrence sine)
    def _part(buf, i0, m, w, amp, dk):
        """Add a decaying sine partial (angular step w) using s[n+1] = 2cos(w)s[n] - s[n-1]."""
        if m <= 0 or amp == 0.0 or w <= 0.0 or w >= pi * 0.98:
            return
        n = len(buf)
        end = i0 + m
        if end > n:
            end = n
        s_prev = -sin(w)
        s_cur = 0.0
        c2 = 2.0 * cos(w)
        a = amp
        for j in range(i0, end):
            buf[j] += a * s_cur
            sn = c2 * s_cur - s_prev
            s_prev = s_cur
            s_cur = sn
            a *= dk

    # ---------------------------------------------------------------- layers (all accept pitch p)
    def m_tone(buf, f0, f1=None, g=0.6, kind="sine", dur=None, start=0.0, curve=1.0, vib=0.0, vib_rate=26.0,
               duty=0.5, decay=0.0, atk=0.005, rel=0.03, p=1.0, mod_rate=0.0, mod_depth=0.0):
        """Pitched oscillator layer: sweep f0->f1, optional vibrato / waveform / tremolo."""
        if f1 is None:
            f1 = f0
        n = len(buf)
        i0 = int(start * rate)
        if i0 >= n:
            return
        m = int(dur * rate) if dur is not None else n - i0
        if i0 + m > n:
            m = n - i0
        if m <= 1:
            return
        f0 *= p
        f1 *= p
        na = min(m, max(1, int(atk * rate)))
        nr = min(m, max(1, int(rel * rate)))
        dk = exp(-decay * inv_rate) if decay > 0.0 else 1.0
        inv_r = inv_rate * two
        vr = two * vib_rate * inv_rate
        inv_m = 1.0 / (m - 1)
        df = f1 - f0
        ph = 0.0
        vph = 0.0
        env = 1.0
        if kind == "sine":
            for j in range(m):
                x = j * inv_m
                ph += (f0 + df * (x if curve == 1.0 else x ** curve)) * inv_r
                if vib:
                    vph += vr
                    v = sin(ph + vib * sin(vph))
                else:
                    v = sin(ph)
                if mod_rate:
                    v *= 1.0 - mod_depth * 0.5 + mod_depth * 0.5 * sin(j * inv_r * mod_rate)
                e = j / na if j < na else 1.0
                if j >= m - nr:
                    e *= ((m - j) / nr) ** 1.3
                buf[i0 + j] += v * e * env * g
                env *= dk
        elif kind == "saw":
            for j in range(m):
                x = j * inv_m
                ph += (f0 + df * (x if curve == 1.0 else x ** curve)) * inv_r
                if vib:
                    vph += vr
                    ph2 = ph + vib * sin(vph)
                else:
                    ph2 = ph
                c = ph2 * inv_two_pi
                c -= int(c)
                v = 2.0 * c - 1.0
                e = j / na if j < na else 1.0
                if j >= m - nr:
                    e *= ((m - j) / nr) ** 1.3
                buf[i0 + j] += v * e * env * g
                env *= dk
        elif kind == "tri":
            for j in range(m):
                x = j * inv_m
                ph += (f0 + df * (x if curve == 1.0 else x ** curve)) * inv_r
                if vib:
                    vph += vr
                    ph2 = ph + vib * sin(vph)
                else:
                    ph2 = ph
                c = ph2 * inv_two_pi
                c -= int(c)
                v = 4.0 * abs(c - 0.5) - 1.0
                e = j / na if j < na else 1.0
                if j >= m - nr:
                    e *= ((m - j) / nr) ** 1.3
                buf[i0 + j] += v * e * env * g
                env *= dk
        else:  # square
            for j in range(m):
                x = j * inv_m
                ph += (f0 + df * (x if curve == 1.0 else x ** curve)) * inv_r
                if vib:
                    vph += vr
                    ph2 = ph + vib * sin(vph)
                else:
                    ph2 = ph
                c = ph2 * inv_two_pi
                c -= int(c)
                v = 1.0 if c < duty else -1.0
                e = j / na if j < na else 1.0
                if j >= m - nr:
                    e *= ((m - j) / nr) ** 1.3
                buf[i0 + j] += v * e * env * g
                env *= dk

    def m_noise(buf, g=0.5, lp=0.0, seed=1, decay=0.0, atk=0.004, rel=0.04, start=0.0, dur=None, p=1.0,
                am_rate=0.0, am_depth=0.0, am_phase=0.0):
        """White / one-pole low-passed noise bed with optional tremolo and decay."""
        n = len(buf)
        i0 = int(start * rate)
        if i0 >= n:
            return
        m = int(dur * rate) if dur is not None else n - i0
        if i0 + m > n:
            m = n - i0
        if m <= 1:
            return
        na = min(m, max(1, int(atk * rate)))
        nr = min(m, max(1, int(rel * rate)))
        dk = exp(-decay * inv_rate) if decay > 0.0 else 1.0
        a = lp
        if a <= 0.0 or a >= 1.0:
            a = 1.0
            comp = 1.0
        else:
            comp = sqrt((2.0 - a) / a)
        rnd = random.Random(seed)
        rand = rnd.random
        st = 0.0
        env = 1.0
        wl = two * am_rate * inv_rate if am_rate else 0.0
        base_am = 1.0 - am_depth * 0.5
        half_am = am_depth * 0.5
        for j in range(m):
            v = rand() * 2.0 - 1.0
            st += (v - st) * a
            out = st * comp
            if wl:
                out *= base_am + half_am * sin(j * wl + am_phase)
            e = j / na if j < na else 1.0
            if j >= m - nr:
                e *= ((m - j) / nr) ** 1.3
            buf[i0 + j] += out * e * env * g
            env *= dk

    def m_band(buf, g=0.6, f0=1200.0, f1=400.0, q=0.6, seed=2, curve=1.0, decay=0.0, atk=0.003, rel=0.03,
               start=0.0, dur=None, p=1.0, am_rate=0.0, am_depth=0.0, am_phase=0.0):
        """Band-pass filtered noise sweep (Chamberlin state-variable filter)."""
        n = len(buf)
        i0 = int(start * rate)
        if i0 >= n:
            return
        m = int(dur * rate) if dur is not None else n - i0
        if i0 + m > n:
            m = n - i0
        if m <= 1:
            return
        na = min(m, max(1, int(atk * rate)))
        nr = min(m, max(1, int(rel * rate)))
        dk = exp(-decay * inv_rate) if decay > 0.0 else 1.0
        cap = rate * 0.18
        fa = min(cap, max(40.0, f0 * p))
        fb = min(cap, max(40.0, f1 * p))
        w0 = 2.0 * sin(pi * fa * inv_rate)
        w1 = 2.0 * sin(pi * fb * inv_rate)
        dw = w1 - w0
        # output already sits near unity for white-noise input; trim slightly so layered cues stay balanced
        comp = 0.8
        rnd = random.Random(seed)
        rand = rnd.random
        low = 0.0
        band = 0.0
        env = 1.0
        inv_m = 1.0 / (m - 1)
        wl = two * am_rate * inv_rate if am_rate else 0.0
        base_am = 1.0 - am_depth * 0.5
        half_am = am_depth * 0.5
        for j in range(m):
            x = j * inv_m
            f = w0 + dw * (x if curve == 1.0 else x ** curve)
            v = rand() * 2.0 - 1.0
            low += f * band
            band += f * (v - low - q * band)
            out = band * comp
            if wl:
                out *= base_am + half_am * sin(j * wl + am_phase)
            e = j / na if j < na else 1.0
            if j >= m - nr:
                e *= ((m - j) / nr) ** 1.3
            buf[i0 + j] += out * e * env * g
            env *= dk

    def m_crack(buf, g=0.5, seed=3, lp=0.6, decay=0.0, start=0.0, dur=None, p=1.0):
        """Sharp transient crack: white noise minus a one-pole low-pass state (high-passed snap)."""
        n = len(buf)
        i0 = int(start * rate)
        if i0 >= n:
            return
        m = int(dur * rate) if dur is not None else n - i0
        if i0 + m > n:
            m = n - i0
        if m <= 1:
            return
        dk = exp(-decay * inv_rate) if decay > 0.0 else 1.0
        rnd = random.Random(seed)
        rand = rnd.random
        st = 0.0
        env = 1.0
        for j in range(m):
            v = rand() * 2.0 - 1.0
            st += (v - st) * lp
            buf[i0 + j] += (v - st) * env * g
            env *= dk

    def m_punch(buf, f0=160.0, f1=50.0, k=40.0, decay=9.0, g=1.0, p=1.0):
        """Low sine punch: instantaneous pitch drops f0 -> f1 exponentially, body decays."""
        n = len(buf)
        f0 *= p
        f1 *= p
        kd = exp(-k * inv_rate)
        dk = exp(-decay * inv_rate)
        w = two * inv_rate
        ph = 0.0
        e = 1.0
        a = 1.0
        for j in range(n):
            ph += (f1 + (f0 - f1) * e) * w
            buf[j] += sin(ph) * a * g
            e *= kd
            a *= dk

    def m_crackle(buf, g=0.6, seed=60, density=0.00085, p=1.0):
        """Campfire pops: sparse random impulses through a high-pass, exponential decay."""
        n = len(buf)
        rnd = random.Random(seed)
        rand = rnd.random
        amp = 0.0
        st = 0.0
        for j in range(n):
            if rand() < density:
                amp = 0.4 + rand() * 0.6
            amp *= 0.9986
            v = rand() * 2.0 - 1.0
            st += (v - st) * 0.55
            buf[j] += (v - st) * amp * g

    def m_bell(buf, g=0.7, f=880.0, decay=8.0, start=0.0, p=1.0, ratio=2.76, bright=0.36, body=0.34):
        """Metallic bell via inharmonic partials (fundamental, octave, inharmonic partial)."""
        n = len(buf)
        i0 = int(start * rate)
        if i0 >= n:
            return
        m = n - i0
        fq = f * p
        w = two * fq * inv_rate
        _part(buf, i0, m, w, g, exp(-decay * inv_rate))
        _part(buf, i0, m, w * 2.0, g * bright, exp(-decay * 1.45 * inv_rate))
        _part(buf, i0, m, w * ratio, g * body, exp(-decay * 2.1 * inv_rate))
        _part(buf, i0, m, w * ratio * 2.0, g * body * 0.35, exp(-decay * 2.8 * inv_rate))

    def m_chime(buf, freqs, g=0.8, each=0.05, decay=12.0, bright=0.42, start=0.0, p=1.0):
        """Arpeggiated harmonic chime: each note rings with root + octave + fifth-ish partial."""
        n = len(buf)
        base = int(start * rate)
        dk1 = exp(-decay * inv_rate)
        dk2 = exp(-decay * 0.7 * inv_rate)
        dk3 = exp(-decay * 1.5 * inv_rate)
        for idx, fr in enumerate(freqs):
            i0 = base + int(idx * each * rate)
            if i0 >= n:
                break
            m = n - i0
            w = two * fr * p * inv_rate
            _part(buf, i0, m, w, g, dk1)
            if bright:
                _part(buf, i0, m, w * 2.0, g * bright, dk2)
            _part(buf, i0, m, w * 3.01, g * 0.18, dk3)

    def m_am(buf, g=1.0, rate_=1.0, depth=0.5, phase=0.0, p=1.0):
        """In-place amplitude modulation of the layers already accumulated in buf."""
        n = len(buf)
        w = two * rate_ * inv_rate
        base_am = 1.0 - depth * 0.5
        half = depth * 0.5
        for j in range(n):
            buf[j] *= g * (base_am + half * sin(j * w + phase))

    def _edge(buf, attack, release, curve, vol):
        n = len(buf)
        ni = min(n, max(int(attack * rate), edge_in))
        no = min(n, max(int(release * rate), edge_out))
        for j in range(ni):
            buf[j] *= vol * (j / ni)
        for j in range(ni, n):
            buf[j] *= vol
        for k in range(no):
            idx = n - no + k
            buf[idx] *= ((no - k) / no) ** curve

    def _softclip(buf, drive):
        peak = 0.0
        for v in buf:
            av = -v if v < 0.0 else v
            if av > peak:
                peak = av
        if peak > 1e-9:
            k = drive / peak
            norm = 0.94 / tanh(drive)
            for j, v in enumerate(buf):
                buf[j] = tanh(v * k) * norm

    def render(dur, layers, attack=0.008, release=0.05, curve=1.4, vol=0.5, pitch=1.0, drive=1.2):
        n = max(16, int(dur * rate))
        buf = [0.0] * n
        for fn, a, k in layers:
            if pitch != 1.0:
                fn(buf, *a, **dict(k, p=pitch))
            else:
                fn(buf, *a, **k)
        _edge(buf, attack, release, curve, vol)
        _softclip(buf, drive)
        return buf

    def render_loop(dur, layers, vol=0.9, xf=0.35, drive=1.0):
        """Seamless loop: equal-power crossfade between the tail (n..n+xf) and the head."""
        n = int(dur * rate)
        nx = min(n // 2, int(xf * rate))
        sig = [0.0] * (n + nx)
        for fn, a, k in layers:
            fn(sig, *a, **k)
        out = [0.0] * n
        for i in range(nx):
            ang = i / nx * (pi * 0.5)
            out[i] = (sig[n + i] * cos(ang) + sig[i] * sin(ang)) * vol
        for i in range(nx, n):
            out[i] = sig[i] * vol
        _softclip(out, drive)
        return out

    # ---------------------------------------------------------------- SFX table
    # columns: duration, layers, attack, release, release curve, volume, pan
    T, N, B, K, P, C, E, CL = m_tone, m_noise, m_band, m_crack, m_punch, m_chime, m_bell, m_crackle
    sfx = {
        "ui_move": (0.07, [L(T, 560, 780, g=0.8), L(T, 1120, 1560, kind="tri", g=0.25)], 0.005, 0.03, 1.3, 0.34, 0.0),
        "ui_select": (0.18, [L(C, (784.0, 1175.0), each=0.045, decay=15.0, g=0.9), L(T, 392, 784, g=0.3)], 0.004, 0.08, 1.4, 0.40, 0.0),
        "ui_back": (0.14, [L(T, 620, 300, g=0.85), L(T, 310, 150, kind="tri", g=0.45)], 0.005, 0.07, 1.4, 0.36, 0.0),
        "ui_deny": (0.2, [L(T, 185, 128, kind="sq", duty=0.35, g=0.7), L(T, 150, 120, kind="sq", duty=0.4, g=0.5, decay=10.0), L(N, lp=0.2, seed=2, g=0.2)], 0.006, 0.08, 1.4, 0.30, 0.0),
        "deny": (0.22, [L(T, 170, 118, kind="sq", duty=0.3, g=0.75), L(P, 150, 70, k=40.0, g=0.6), L(N, lp=0.2, seed=2, g=0.25)], 0.006, 0.09, 1.5, 0.34, 0.0),
        "open": (0.22, [L(B, f0=320.0, f1=1500.0, q=0.55, seed=51, g=0.85), L(T, 330, 660, kind="tri", g=0.45), L(E, f=660.0, decay=10.0, g=0.35)], 0.008, 0.1, 1.3, 0.34, 0.0),
        # Soulsborne weighty low-mid sword sweep (1800->260Hz) with crisp steel edge & clean body
        "slash": (0.20, [L(B, f0=1800.0, f1=260.0, q=0.58, curve=0.72, seed=4, g=1.08), L(B, f0=980.0, f1=210.0, q=0.72, curve=0.85, seed=6, g=0.62), L(P, 175, 62, k=44.0, g=0.58), L(T, 420, 145, kind="tri", curve=0.78, g=0.22), L(K, seed=7, lp=0.64, g=0.36)], 0.003, 0.095, 1.75, 0.54, -0.03),
        "heavy": (0.42, [L(B, f0=1280.0, f1=135.0, q=0.46, curve=0.70, seed=3, g=1.08), L(P, 130, 36, k=26.0, g=1.10), L(K, seed=8, lp=0.58, g=0.48), L(T, 220, 68, kind="tri", curve=0.78, g=0.36), L(N, lp=0.05, seed=71, g=0.44)], 0.0035, 0.18, 1.75, 0.64, 0.0),
        "bow": (0.18, [L(B, f0=780.0, f1=3100.0, q=0.35, seed=5, g=0.98), L(T, 420, 165, kind="tri", g=0.88), L(T, 840, 320, kind="tri", g=0.36), L(K, seed=9, lp=0.88, g=0.65), L(P, 260, 110, k=55.0, g=0.35)], 0.0015, 0.08, 1.55, 0.52, 0.04),
        "cast": (0.34, [L(T, 320, 980, vib=0.6, g=0.82), L(T, 480, 1470, vib=0.55, g=0.62), L(T, 640, 1960, kind="tri", g=0.45), L(P, 160, 82, k=30.0, g=0.48), L(B, f0=800.0, f1=3200.0, q=0.48, seed=10, g=0.42)], 0.006, 0.14, 1.6, 0.52, 0.0),
        "meteor": (0.62, [L(P, 118, 32, k=20.0, g=1.18), L(B, f0=2100.0, f1=160.0, q=0.35, seed=11, g=1.08), L(T, 155, 42, kind="saw", curve=0.75, vib=0.6, g=0.82), L(N, lp=0.055, seed=12, g=0.92), L(K, seed=72, lp=0.7, g=0.72)], 0.003, 0.24, 1.7, 0.68, 0.0),
        "volley": (0.34, [L(T, 620, 480, kind="tri", vib=1.2, vib_rate=24.0, g=0.86), L(B, f0=1900.0, f1=680.0, q=0.65, seed=13, g=0.72), L(T, 200, 82, kind="saw", g=0.45), L(P, 210, 88, k=40.0, g=0.52), L(K, seed=73, lp=0.82, g=0.62)], 0.002, 0.13, 1.6, 0.56, 0.0),
        "pierce": (0.28, [L(B, f0=3800.0, f1=720.0, q=0.48, curve=0.58, seed=15, g=1.06), L(T, 1750, 240, kind="saw", curve=0.52, g=0.72), L(P, 240, 74, k=42.0, g=0.62), L(K, seed=16, lp=0.88, g=0.78)], 0.0015, 0.11, 1.65, 0.58, 0.0),
        "nova": (0.48, [L(P, 145, 44, k=22.0, g=1.02), L(T, 210, 1280, vib=0.5, g=0.68), L(T, 315, 1920, vib=0.45, g=0.48), L(T, 420, 2560, kind="tri", g=0.38), L(B, f0=600.0, f1=4200.0, q=0.42, seed=14, g=0.66), L(K, seed=74, lp=0.78, g=0.58)], 0.002, 0.22, 1.65, 0.62, 0.0),
        "skill": (0.3, [L(T, 420, 980, kind="tri", g=0.7), L(T, 630, 1470, kind="tri", start=0.02, g=0.42), L(T, 210, 490, g=0.7), L(B, f0=800.0, f1=2400.0, q=0.6, seed=17, g=0.25)], 0.007, 0.14, 1.4, 0.44, 0.0),
        "aegis": (0.55, [L(T, 392, g=0.8, atk=0.05), L(T, 587, g=0.55), L(T, 784, g=0.4), L(E, f=1175.0, ratio=2.0, bright=0.2, body=0.14, decay=5.0, start=0.05, g=0.3)], 0.06, 0.3, 1.4, 0.42, 0.0),
        # Dark Souls Quickstep (0.16s): subtle boot push-off transient + smooth cloth/wind rush (no sine chirp)
        "dash": (0.16, [L(P, 155, 58, k=58.0, decay=26.0, g=0.52), L(B, f0=420.0, f1=1950.0, q=0.52, curve=0.65, seed=19, g=1.02), L(B, f0=1400.0, f1=360.0, q=0.62, start=0.032, dur=0.12, seed=81, g=0.68), L(N, lp=0.22, seed=18, decay=11.0, g=0.34)], 0.0035, 0.09, 1.7, 0.46, 0.0),
        "parry": (0.36, [L(E, f=1860.0, decay=7.0, g=1.02), L(E, f=2790.0, ratio=2.01, bright=0.25, body=0.34, decay=9.0, start=0.005, g=0.58), L(B, f0=5600.0, f1=3000.0, q=0.32, seed=21, g=0.66), L(P, 320, 95, k=48.0, g=0.72), L(K, seed=75, lp=0.92, g=0.78)], 0.0012, 0.18, 1.65, 0.62, 0.0),
        "block": (0.16, [L(T, 175, 118, kind="sq", duty=0.3, g=0.7), L(B, f0=1300.0, f1=420.0, q=0.7, seed=23, g=0.8), L(P, 190, 85, k=55.0, g=0.7)], 0.004, 0.08, 1.4, 0.42, 0.0),
        "hurt": (0.28, [L(P, 230, 62, k=30.0, g=1.0), L(K, seed=20, lp=0.5, g=0.7), L(B, f0=1500.0, f1=280.0, q=0.5, seed=22, g=0.55), L(T, 330, 90, kind="saw", curve=0.8, g=0.45)], 0.004, 0.13, 1.4, 0.52, 0.0),
        # Refined crowd-safe hit: warm low body + controlled crisp transient (no harsh square wave buzz)
        "enemy_hit": (0.16, [L(P, 165, 52, k=48.0, g=0.96), L(B, f0=1150.0, f1=320.0, q=0.75, seed=23, g=0.58), L(K, seed=76, lp=0.55, decay=28.0, g=0.42), L(N, lp=0.11, seed=79, decay=16.0, g=0.30)], 0.003, 0.085, 1.75, 0.50, 0.0),
        "crit_hit": (0.24, [L(P, 175, 48, k=38.0, g=1.02), L(E, f=1760.0, decay=12.0, g=0.44), L(B, f0=1950.0, f1=420.0, q=0.62, seed=78, g=0.56), L(K, seed=82, lp=0.65, decay=24.0, g=0.46)], 0.003, 0.125, 1.78, 0.54, 0.0),
        "skill_ready": (0.16, [L(E, f=1318.0, decay=15.0, g=0.55), L(E, f=1976.0, ratio=2.0, decay=18.0, start=0.032, g=0.36)], 0.003, 0.08, 1.3, 0.28, 0.0),
        "enemy_slash": (0.16, [L(B, f0=1700.0, f1=420.0, q=0.55, seed=25, g=0.95), L(T, 720, 250, kind="saw", g=0.4)], 0.004, 0.09, 1.5, 0.40, 0.05),
        "enemy_bow": (0.16, [L(T, 270, 120, kind="tri", g=0.85), L(B, f0=1300.0, f1=520.0, q=0.5, seed=27, g=0.65)], 0.003, 0.08, 1.4, 0.38, -0.05),
        "enemy_cast": (0.34, [L(T, 180, 540, vib=0.6, g=0.8), L(T, 270, 810, kind="tri", g=0.42), L(B, f0=420.0, f1=1300.0, q=0.6, seed=28, g=0.4)], 0.012, 0.14, 1.5, 0.38, 0.0),
        "enemy_die": (0.4, [L(T, 270, 50, kind="saw", curve=0.8, g=0.8), L(B, f0=1000.0, f1=180.0, q=0.45, seed=29, g=0.85), L(N, lp=0.12, seed=30, g=0.55)], 0.005, 0.2, 1.4, 0.48, 0.0),
        "alert": (0.17, [L(T, 680, kind="sq", duty=0.5, dur=0.05, rel=0.015, g=0.55), L(T, 680, kind="sq", duty=0.5, dur=0.06, start=0.07, rel=0.02, g=0.5), L(T, 640, 920, kind="tri", g=0.5), L(B, f0=1600.0, f1=2600.0, q=0.5, seed=31, g=0.3)], 0.004, 0.08, 1.3, 0.30, 0.0),
        "slam": (0.50, [L(P, 108, 28, k=20.0, g=1.22), L(N, lp=0.065, seed=32, g=1.0), L(B, f0=520.0, f1=72.0, q=0.4, seed=33, g=0.68), L(K, seed=34, lp=0.62, g=0.72)], 0.0015, 0.24, 1.7, 0.72, 0.0),
        "explosion": (0.62, [L(N, lp=0.055, seed=36, g=1.12), L(P, 88, 26, k=18.0, g=1.15), L(B, f0=1600.0, f1=120.0, q=0.38, seed=37, g=0.74), L(K, seed=38, lp=0.68, g=0.78)], 0.0015, 0.30, 1.72, 0.74, 0.0),
        "boss_roar": (0.9, [L(T, 125, 65, kind="saw", curve=0.8, vib=1.2, vib_rate=22.0, g=0.75), L(T, 62, 40, kind="sq", duty=0.4, vib=1.0, vib_rate=18.0, g=0.55), L(B, f0=520.0, f1=240.0, q=0.22, curve=0.8, seed=39, g=0.65), L(N, lp=0.08, seed=40, g=0.4)], 0.03, 0.4, 1.4, 0.56, 0.0),
        "boss_shock": (0.48, [L(B, f0=2500.0, f1=260.0, q=0.42, seed=41, g=0.95), L(T, 520, 108, kind="saw", curve=0.75, vib=0.85, g=0.72), L(P, 160, 42, k=22.0, g=0.98), L(K, seed=77, lp=0.65, g=0.65)], 0.002, 0.22, 1.65, 0.62, 0.0),
        "boss_die": (1.2, [L(T, 210, 35, kind="saw", curve=0.7, vib=1.4, vib_rate=18.0, g=0.7), L(N, lp=0.05, seed=42, g=0.7), L(B, f0=900.0, f1=120.0, q=0.4, seed=43, g=0.55), L(P, 85, 28, k=16.0, g=0.7)], 0.012, 0.5, 1.4, 0.60, 0.0),
        "blink": (0.19, [L(T, 880, 1700, vib=0.7, g=0.75), L(E, f=1760.0, ratio=2.0, bright=0.2, body=0.16, decay=14.0, g=0.5), L(B, f0=1800.0, f1=4200.0, q=0.5, seed=44, g=0.5)], 0.005, 0.1, 1.4, 0.36, 0.0),
        "player_die": (0.85, [L(T, 310, 60, kind="saw", curve=0.8, vib=0.6, g=0.75), L(B, f0=900.0, f1=160.0, q=0.45, seed=45, g=0.6), L(T, 155, 40, g=0.55)], 0.008, 0.4, 1.4, 0.52, 0.0),
        "pickup": (0.16, [L(C, (784.0, 1175.0), each=0.04, decay=16.0, g=0.9), L(T, 660, 990, g=0.25)], 0.004, 0.09, 1.5, 0.38, 0.0),
        "gold": (0.2, [L(C, (1320.0, 1760.0, 2640.0), each=0.032, decay=20.0, g=1.0), L(E, f=2637.0, ratio=3.1, bright=0.2, body=0.2, decay=18.0, g=0.25), L(B, f0=5200.0, f1=3600.0, q=0.4, seed=46, g=0.25)], 0.003, 0.09, 1.5, 0.34, 0.0),
        "quaff": (0.27, [L(T, 300, 720, vib=0.8, g=0.8), L(B, f0=600.0, f1=1700.0, q=0.7, seed=47, g=0.55), L(T, 420, 420, dur=0.2, start=0.02, vib=1.4, vib_rate=14.0, g=0.3)], 0.02, 0.12, 1.4, 0.36, 0.0),
        "buy": (0.22, [L(C, (880.0, 1320.0, 1760.0), each=0.045, decay=15.0, g=0.85), L(B, f0=4200.0, f1=2600.0, q=0.45, seed=48, g=0.4)], 0.004, 0.1, 1.4, 0.38, 0.0),
        "smith": (0.28, [L(E, f=1280.0, ratio=2.4, decay=13.0, g=0.9), L(B, f0=2800.0, f1=700.0, q=0.4, seed=49, g=0.75), L(P, 640, 380, k=55.0, g=0.55), L(K, seed=50, lp=0.7, g=0.35)], 0.003, 0.15, 1.5, 0.46, 0.0),
        "equip": (0.19, [L(T, 220, 440, kind="tri", g=0.8), L(B, f0=2000.0, f1=900.0, q=0.5, seed=52, g=0.65), L(N, lp=0.55, seed=54, g=0.35)], 0.005, 0.1, 1.4, 0.38, 0.0),
        "save": (0.36, [L(C, (523.0, 784.0, 1047.0), each=0.035, decay=7.0, g=0.85), L(T, 523, g=0.35, atk=0.02), L(T, 784, g=0.25, atk=0.02)], 0.02, 0.2, 1.4, 0.36, 0.0),
        "travel": (0.5, [L(T, 400, 1250, vib=0.7, g=0.75), L(T, 800, 2500, kind="tri", g=0.35), L(B, f0=700.0, f1=3600.0, q=0.45, seed=56, g=0.6), L(E, f=1250.0, ratio=2.0, bright=0.2, body=0.16, decay=6.0, start=0.04, g=0.55)], 0.02, 0.24, 1.4, 0.42, 0.0),
        "campfire": (0.55, [L(N, lp=0.07, seed=58, g=0.9), L(CL, seed=60, g=0.8), L(B, f0=900.0, f1=380.0, q=0.6, seed=59, g=0.4), L(T, 220, kind="tri", vib=1.5, vib_rate=7.0, g=0.2)], 0.05, 0.3, 1.4, 0.38, 0.0),
        "shrine": (0.65, [L(E, f=523.0, ratio=2.0, decay=4.5, g=0.7), L(E, f=659.0, ratio=2.0, decay=5.0, g=0.6), L(E, f=784.0, ratio=2.0, decay=5.5, g=0.5), L(B, f0=1200.0, f1=2400.0, q=0.6, seed=61, g=0.2)], 0.06, 0.35, 1.4, 0.40, 0.0),
        "chest": (0.34, [L(T, 200, 430, kind="tri", g=0.8), L(B, f0=600.0, f1=1100.0, q=0.7, seed=62, g=0.4), L(C, (700.0, 1050.0), each=0.06, decay=11.0, g=0.8)], 0.008, 0.15, 1.4, 0.42, 0.0),
        "relic": (0.68, [L(C, (659.0, 988.0, 1318.0, 1976.0), each=0.065, decay=7.0, g=0.85), L(E, f=1976.0, ratio=2.0, bright=0.2, body=0.18, decay=6.0, start=0.05, g=0.65), L(T, 329, 1318, kind="tri", g=0.35)], 0.02, 0.3, 1.4, 0.42, 0.0),
        "gate": (0.95, [L(N, lp=0.04, seed=63, g=0.95), L(T, 72, 46, kind="saw", curve=0.8, vib=0.9, vib_rate=14.0, g=0.75), L(T, 150, 90, kind="sq", duty=0.4, g=0.3), L(B, f0=520.0, f1=130.0, q=0.4, seed=64, g=0.45)], 0.02, 0.4, 1.4, 0.48, 0.0),
        "level_up": (0.6, [L(C, (523.0, 659.0, 784.0), each=0.085, decay=5.5, g=0.9), L(C, (1047.0, 1318.0, 1568.0), each=0.085, decay=8.0, start=0.04, g=0.55), L(T, 523, 1047, kind="tri", g=0.3)], 0.006, 0.22, 1.4, 0.42, 0.0),
        "victory": (1.5, [L(C, (523.0, 659.0, 784.0, 1047.0, 1318.0), each=0.2, decay=3.0, g=0.85), L(C, (262.0, 330.0, 392.0, 523.0, 659.0), each=0.2, decay=3.5, g=0.45), L(C, (1047.0, 1318.0, 1568.0, 2093.0, 2637.0), each=0.2, decay=6.0, g=0.32), L(T, 131, 523, kind="tri", g=0.25)], 0.012, 0.5, 1.4, 0.44, 0.0),
    }

    sounds = {}
    for name, (dur, layers, atk, rel, curve, vol, pan) in sfx.items():
        try:
            sounds[name] = _synth_encode(render(dur, layers, atk, rel, curve, vol), pan=pan)
        except Exception:
            pass
    variants = {}
    for name in _SFX_VARIANTS:
        spec = sfx.get(name)
        if spec is None:
            continue
        dur, layers, atk, rel, curve, vol, pan = spec
        try:
            variants[name] = [
                _synth_encode(render(dur, layers, atk, rel, curve, vol, pitch=0.960), pan=pan - 0.03),
                _synth_encode(render(dur, layers, atk, rel, curve, vol, pitch=0.985), pan=pan - 0.01),
                _synth_encode(render(dur, layers, atk, rel, curve, vol, pitch=1.018), pan=pan + 0.01),
                _synth_encode(render(dur, layers, atk, rel, curve, vol, pitch=1.040), pan=pan + 0.03),
            ]
        except Exception:
            variants[name] = []

    # ---------------------------------------------------------------- seamless ambient beds
    amb = {}
    try:
        amb["wind"] = _synth_encode(render_loop(2.4, [
            L(N, g=0.85, lp=0.02, seed=101),
            L(B, g=0.62, f0=460.0, f1=760.0, q=0.28, curve=0.7, seed=103, am_rate=0.42, am_depth=0.55),
            L(N, g=0.55, lp=0.012, seed=105, am_rate=0.31, am_depth=0.6, am_phase=1.1),
        ], 0.9, 0.4, 1.0), pan=0.0, haas=int(rate * 0.0023))
        amb["water"] = _synth_encode(render_loop(2.2, [
            L(B, g=0.95, f0=1300.0, f1=2300.0, q=0.55, curve=0.8, seed=107, am_rate=0.9, am_depth=0.4),
            L(N, g=0.55, lp=0.3, seed=109),
            L(B, g=0.38, f0=3200.0, f1=1900.0, q=0.8, seed=111, am_rate=1.35, am_depth=0.45, am_phase=0.7),
        ], 0.9, 0.4, 1.0), pan=0.0, haas=int(rate * 0.0019))
        amb["fire"] = _synth_encode(render_loop(2.0, [
            L(N, g=0.8, lp=0.03, seed=113),
            L(B, g=0.5, f0=900.0, f1=480.0, q=0.65, seed=115, am_rate=2.27, am_depth=0.55),
            L(N, g=0.55, lp=0.05, seed=117, am_rate=1.36, am_depth=0.5, am_phase=0.4),
            L(CL, g=0.55, seed=119, density=0.00085),
        ], 0.9, 0.35, 1.0), pan=0.0, haas=int(rate * 0.0013))
    except Exception:
        pass
    return {"sounds": sounds, "amb": amb, "variants": variants}


class Audio:
    """16-channel procedural mixer: Master/SFX/Ambient buses, mute, cooldowns, seamless loops."""
    AMBIENT_SLOTS = ("wind", "water", "fire")

    def __init__(self, defer_build=False):
        self._defer_build = bool(defer_build)
        self._sound_queue = None
        self.ok = False
        self.rate = _AUDIO_RATE
        self.channels = 2
        self.sounds = {}
        self.amb = {}
        self.variants = {}
        self.amb_channels = {}
        self.amb_vol = {"wind": 0.0, "water": 0.0, "fire": 0.0}
        self.vol = {"master": 0.80, "sfx": 0.85, "ambient": 0.70}
        self.muted = False
        self._duck = 0.0
        self._duck_cues = frozenset(("heavy", "meteor", "nova", "volley", "pierce", "slam", "explosion", "boss_shock", "boss_die", "parry", "crit_hit"))
        self._last = {}
        self._last_var = {}
        self._ch_meta = {}   # ch_idx -> {"name": str, "group": str, "t": float}
        self._active = []
        self._rr = 0
        self._rnd = random.Random(90210)
        try:
            if not pygame.mixer.get_init():
                try:
                    pygame.mixer.pre_init(_AUDIO_RATE, -16, 2, _AUDIO_BUFFER)
                except Exception:
                    pass
                pygame.mixer.init(frequency=_AUDIO_RATE, size=-16, channels=2, buffer=_AUDIO_BUFFER)
            init = pygame.mixer.get_init()
            if not init:
                return
            self.rate = int(init[0]) or _AUDIO_RATE
            self.channels = int(init[2]) if len(init) > 2 and init[2] else 2
            try:
                pygame.mixer.set_num_channels(_AUDIO_CHANNELS)
                pygame.mixer.set_reserved(_AUDIO_RESERVED)
            except Exception:
                try:
                    pygame.mixer.set_num_channels(_AUDIO_CHANNELS)
                except Exception:
                    pass
            self.ok = True
            if not self._defer_build:
                self._build()
        except Exception:
            self.ok = False
            self.sounds = {}
            self.amb = {}
            self.variants = {}
            self.amb_channels = {}
            self._active = []

    # ---------------------------------------------------------------- synthesis / setup
    def _build(self):
        bank = _SYNTH_CACHE.get(self.rate)
        if bank is None:
            bank = _synth_bank(self.rate)
            _SYNTH_CACHE[self.rate] = bank
        try:
            for name, data in bank["sounds"].items():
                self.sounds[name] = pygame.mixer.Sound(buffer=data)
            for name, data in bank["amb"].items():
                self.amb[name] = pygame.mixer.Sound(buffer=data)
            for name, lst in bank["variants"].items():
                self.variants[name] = [pygame.mixer.Sound(buffer=d) for d in lst]
        except Exception:
            pass

    def prepare_sound_queue(self, bank):
        """Stage CPU-synthesized PCM buffers to be converted to pygame.mixer.Sound on main thread."""
        if not bank:
            self._sound_queue = []
            return
        _SYNTH_CACHE[self.rate] = bank
        q = []
        for name, data in bank.get("sounds", {}).items():
            q.append(("sound", name, data))
        for name, data in bank.get("amb", {}).items():
            q.append(("amb", name, data))
        for name, lst in bank.get("variants", {}).items():
            q.append(("variant", name, lst))
        self._sound_queue = q

    def build_sounds_batch(self, max_items=6, budget_ms=10.0):
        """Build pygame.mixer.Sound objects in a small main-thread batch without stalling frames."""
        q = self._sound_queue
        if not q or not self.ok:
            return True
        t0 = time.perf_counter()
        count = 0
        while q and count < max_items:
            kind, name, data = q.pop(0)
            try:
                if kind == "sound":
                    self.sounds[name] = pygame.mixer.Sound(buffer=data)
                elif kind == "amb":
                    self.amb[name] = pygame.mixer.Sound(buffer=data)
                elif kind == "variant":
                    self.variants[name] = [pygame.mixer.Sound(buffer=d) for d in data]
            except Exception:
                pass
            count += 1
            if (time.perf_counter() - t0) * 1000.0 >= budget_ms:
                break
        return len(q) == 0

    def _sfx_gain(self):
        if self.muted:
            return 0.0
        # Safe headroom (0.86) + soft-knee scaling when 3+ SFX channels play simultaneously
        base = max(0.0, min(1.0, self.vol["master"] * self.vol["sfx"] * 0.86))
        busy_n = len(self._active)
        if busy_n >= 3:
            base *= 1.0 / math.sqrt(1.0 + 0.20 * (busy_n - 2))
        return base

    def _amb_gain(self):
        if self.muted:
            return 0.0
        duck_mult = 1.0 - 0.42 * max(0.0, min(1.0, getattr(self, "_duck", 0.0)))
        return max(0.0, min(1.0, self.vol["master"] * self.vol["ambient"] * 1.20 * duck_mult))

    def trigger_duck(self, amount=1.0):
        self._duck = max(getattr(self, "_duck", 0.0), max(0.0, min(1.0, float(amount))))

    def update_duck(self, dt):
        if getattr(self, "_duck", 0.0) > 0.0:
            self._duck = max(0.0, self._duck - float(dt) * 3.0)
            ag = self._amb_gain()
            for name, ch in list(self.amb_channels.items()):
                if ch is not None:
                    self._set_ch(ch, self.amb_vol.get(name, 0.0) * ag, 0.0)

    def _channel(self, idx):
        try:
            return pygame.mixer.Channel(int(idx))
        except Exception:
            return None

    def _set_ch(self, ch, base, pan=0.0):
        """Stereo channel volume with equal-power pan; falls back to mono on old/stub mixers."""
        if ch is None:
            return
        v = max(0.0, min(1.0, float(base)))
        ang = (max(-1.0, min(1.0, float(pan))) + 1.0) * 0.25 * math.pi
        lv = min(1.0, v * math.cos(ang) * 1.41421356)
        rv = min(1.0, v * math.sin(ang) * 1.41421356)
        try:
            ch.set_volume(lv, rv)
        except Exception:
            try:
                ch.set_volume(max(lv, rv))
            except Exception:
                pass

    def _prune(self):
        keep = []
        for rec in self._active:
            ch = rec[0]
            try:
                busy = ch is not None and ch.get_busy()
            except Exception:
                busy = False
            if busy:
                keep.append(rec)
        self._active = keep

    # ---------------------------------------------------------------- live bus controls
    def set_volumes(self, master=None, sfx=None, ambient=None, muted=None):
        if master is not None:
            self.vol["master"] = max(0.0, min(1.0, float(master)))
        if sfx is not None:
            self.vol["sfx"] = max(0.0, min(1.0, float(sfx)))
        if ambient is not None:
            self.vol["ambient"] = max(0.0, min(1.0, float(ambient)))
        if muted is not None:
            self.muted = bool(muted)
        self._refresh_channels()

    def toggle_mute(self):
        self.muted = not self.muted
        self._refresh_channels()
        return self.muted

    def _refresh_channels(self):
        if not self.ok:
            return
        self._prune()
        sg = self._sfx_gain()
        ag = self._amb_gain()
        for rec in self._active:
            self._set_ch(rec[0], rec[1] * sg, rec[2])
        for name, ch in list(self.amb_channels.items()):
            if ch is None:
                continue
            self._set_ch(ch, self.amb_vol.get(name, 0.0) * ag, 0.0)

    # ---------------------------------------------------------------- playback
    def play(self, name, vol=1.0, pan=0.0):
        if not self.ok or self.muted:
            return False
        if self._sfx_gain() <= 0.0:
            return False
        now = _audio_now()
        cd = _SFX_COOLDOWN.get(name, 0.065)
        last = self._last.get(name)
        if last is not None and now - last < cd:
            return False
        snd = self.sounds.get(name)
        if snd is None:
            return False
        self._last[name] = now
        if name in getattr(self, "_duck_cues", ()):
            self.trigger_duck(0.85 if name in ("meteor", "nova", "explosion", "boss_die", "slam") else 0.55)
        try:
            if not pygame.mixer.get_init():
                return False
            vlist = self.variants.get(name)
            if vlist:
                prev_vi = self._last_var.get(name, -1)
                choices = [i for i in range(len(vlist)) if i != prev_vi]
                vi = choices[self._rnd.randrange(len(choices))] if choices else 0
                self._last_var[name] = vi
                snd = vlist[vi]
            grp = _sfx_group(name)
            # Tighter jitter and centered stereo for player action cues
            pan_jit = 0.05 if grp == "player" else 0.12
            vol_jit = 0.035 if grp == "player" else 0.055
            base = max(0.0, min(1.0, float(vol))) * (1.0 + self._rnd.uniform(-vol_jit, vol_jit))
            pan2 = max(-1.0, min(1.0, pan + self._rnd.uniform(-pan_jit, pan_jit)))
            # Choke previous active dash quickly (10ms) to avoid double whoosh overlap
            if name == "dash":
                for idx in _CH_PLAYER:
                    meta = self._ch_meta.get(idx)
                    if meta and meta.get("name") == "dash":
                        prev_c = self._channel(idx)
                        if prev_c is not None:
                            try:
                                prev_c.fadeout(10)
                            except Exception:
                                try:
                                    prev_c.stop()
                                except Exception:
                                    pass
            group_map = {
                "player": _CH_PLAYER,
                "impact": _CH_IMPACT,
                "enemy": _CH_ENEMY,
                "ui": _CH_UI,
            }
            # Steal order never touches player action channels unless the incoming cue itself is player
            if grp == "player":
                pool_order = (_CH_PLAYER, _CH_UI, _CH_ENEMY)
            elif grp == "impact":
                pool_order = (_CH_IMPACT, _CH_UI, _CH_ENEMY)
            elif grp == "enemy":
                pool_order = (_CH_ENEMY, _CH_UI)
            else:
                pool_order = (_CH_UI,)
            self._prune()
            ch = None
            ch_idx = None
            # 1) free channel in preferred group
            for idx in group_map[grp]:
                c = self._channel(idx)
                if c is None:
                    continue
                try:
                    if not c.get_busy():
                        ch = c
                        ch_idx = idx
                        break
                except Exception:
                    ch = c
                    ch_idx = idx
                    break
            # 2) steal oldest channel from allowed priority pools (never cut Player for lower cues)
            if ch is None:
                best_t = float("inf")
                for pool in pool_order:
                    for idx in pool:
                        c = self._channel(idx)
                        if c is None:
                            continue
                        t_old = self._ch_meta.get(idx, {}).get("t", 0.0)
                        if t_old < best_t:
                            best_t = t_old
                            ch = c
                            ch_idx = idx
                    if ch is not None:
                        break
                if ch is not None:
                    try:
                        ch.fadeout(8)
                    except Exception:
                        pass
            if ch is not None:
                self._set_ch(ch, base * self._sfx_gain(), pan2)
                try:
                    ch.play(snd)
                except Exception:
                    return False
                if ch_idx is not None:
                    self._ch_meta[ch_idx] = {"name": name, "group": grp, "t": now}
                self._active.append([ch, base, pan2])
            else:
                snd.play()
            return True
        except Exception:
            return False

    # ---------------------------------------------------------------- ambient beds
    def start_ambient(self):
        if not self.ok or not self.amb:
            return
        if self._amb_gain() <= 0.001:
            self.stop()
            return
        self.stop()
        try:
            if not pygame.mixer.get_init():
                return
            ag = self._amb_gain()
            for i, name in enumerate(self.AMBIENT_SLOTS):
                snd = self.amb.get(name)
                if snd is None:
                    continue
                ch = self._channel(i)
                if ch is not None:
                    self._set_ch(ch, 0.0, 0.0)
                    try:
                        ch.play(snd, loops=-1)
                        self.amb_channels[name] = ch
                    except Exception:
                        pass
                else:
                    try:
                        ch2 = snd.play(loops=-1)
                        if ch2 is not None:
                            self.amb_channels[name] = ch2
                    except Exception:
                        pass
                self.amb_vol[name] = 0.0
            self._amb_gain_cache = ag
        except Exception:
            self.amb_channels = {}

    def update_ambient(self, zone, dt, water_dist, fire_dist):
        if not self.ok or self._amb_gain() <= 0.001:
            return
        if zone in (Z_WILDS, Z_FOREST, Z_RIVER):
            wt = 0.85
        elif zone in (Z_VILLAGE, Z_COURTYARD):
            wt = 0.5
        else:
            wt = 0.3
        targets = {
            "wind": wt,
            "water": max(0.0, min(1.0, 1.0 - water_dist / 540.0)),
            "fire": max(0.0, min(1.0, 1.0 - fire_dist / 380.0)),
        }
        # exponential smoothing, recomputed every frame (no zipper noise / seams)
        k = min(1.0, max(0.0, dt) * 2.4)
        ag = self._amb_gain()
        for name, ch in list(self.amb_channels.items()):
            if ch is None:
                continue
            cur = self.amb_vol.get(name, 0.0)
            cur += (targets.get(name, 0.0) - cur) * k
            if cur < 0.0005:
                cur = 0.0
            self.amb_vol[name] = cur
            self._set_ch(ch, cur * ag, 0.0)

    def stop(self):
        self._active = []
        for i in range(_AUDIO_CHANNELS):
            ch = self._channel(i)
            if ch is not None:
                try:
                    ch.stop()
                except Exception:
                    pass
        for ch in list(self.amb_channels.values()):
            if ch is not None:
                try:
                    ch.stop()
                except Exception:
                    pass
        self.amb_channels = {}
        self.amb_vol = {"wind": 0.0, "water": 0.0, "fire": 0.0}
        if self.ok:
            try:
                pygame.mixer.stop()
            except Exception:
                pass


_FLASH_CACHE = {}
_TAG_CACHE = {}


def _flash_surface(surf, key, color, add=False):
    k = (key, tuple(color[:3]), bool(add))
    s = _FLASH_CACHE.get(k)
    if s is None:
        try:
            s = surf.copy()
            if add:
                s.fill(tuple(color[:3]), special_flags=pygame.BLEND_RGB_ADD)
            else:
                s.fill(tuple(color[:3]), special_flags=pygame.BLEND_RGB_MULT)
        except Exception:
            s = surf
        if len(_FLASH_CACHE) > 360:
            _FLASH_CACHE.clear()
        _FLASH_CACHE[k] = s
    return s


def _cached_tag(text, color=(255, 226, 140), size=18, bold=True):
    k = (text, tuple(color), int(size), bool(bold))
    s = _TAG_CACHE.get(k)
    if s is None:
        s = text_surf(text, size, color, bold=bold)
        if len(_TAG_CACHE) > 120:
            _TAG_CACHE.clear()
        _TAG_CACHE[k] = s
    return s


# ----------------------------------------------------------------------------- lighting caches & helpers (Upgrade 4)
_ADD_GLOW_CACHE = {}
_CARVE_GRAD_CACHE = {}
_RING_GLOW_CACHE = {}
_SHAFT_CACHE = {}
_LIGHT_MODE_NAMES = {"off": "Off", "basic": "Basic", "soft": "Soft", "ray": "Ray-Traced"}
_LIGHT_TAGS = ("amber", "cyan", "crimson", "gold", "neutral")


def _l_opt_alpha(s):
    if s is None:
        return None
    try:
        if pygame.display.get_surface() is not None:
            return s.convert_alpha()
    except Exception:
        pass
    return s


def _l_opt_opaque(s):
    if s is None:
        return None
    try:
        if pygame.display.get_surface() is not None:
            return s.convert()
    except Exception:
        pass
    return s


def _lhash(*key):
    """Small deterministic FNV-style integer hash (stable across runs)."""
    h = 2166136261
    for v in key:
        h ^= (int(v) & 0xffffffff)
        h = (h * 16777619) & 0xffffffff
    return h


def _uid_phase(uid):
    h = 2166136261
    for ch in str(uid):
        h = ((h ^ ord(ch)) * 16777619) & 0xffffffff
    return h & 0xffff


def _light_tag(col):
    try:
        r, g, b = int(col[0]), int(col[1]), int(col[2])
    except Exception:
        return "neutral"
    if r >= g + 34 and r >= b + 34:
        return "crimson" if (b >= 66 and g <= 128) else "amber"
    if b >= r + 22 and g >= r - 24:
        return "cyan"
    if r >= 200 and g >= 170 and b <= 190:
        return "gold"
    return "neutral"


def _add_glow_surf(radius, color, gain=1.0):
    """Cached additive glow: RGB pre-multiplied by radial falloff, alpha 255 (use BLEND_RGB_ADD)."""
    r = max(4, min(190, int(radius)))
    col = (int(color[0]) & ~7, int(color[1]) & ~7, int(color[2]) & ~7)
    gq = int(round(max(0.0, min(2.5, float(gain))) * 20))
    key = (r, col, gq)
    s = _ADD_GLOW_CACHE.get(key)
    if s is None:
        if len(_ADD_GLOW_CACHE) > 260:
            _ADD_GLOW_CACHE.clear()
        try:
            s = pygame.Surface((r * 2, r * 2), pygame.SRCALPHA)
        except Exception:
            return None
        steps = max(5, min(26, r // 2))
        gg = gq / 20.0
        for i in range(steps, 0, -1):
            t = i / float(steps)
            f = (1.0 - t) ** 1.9
            c = (min(255, int(col[0] * gg * f)), min(255, int(col[1] * gg * f)),
                 min(255, int(col[2] * gg * f)), 255)
            try:
                pygame.draw.circle(s, c, (r, r), max(1, int(r * t)))
            except Exception:
                pass
        s = _l_opt_alpha(s)
        _ADD_GLOW_CACHE[key] = s
    return s


def _ring_glow_surf(radius, color, gain=0.35):
    """Cached additive ground-bounce ring (GI halo on the floor around a light)."""
    r = max(4, min(120, int(radius)))
    col = (int(color[0]) & ~7, int(color[1]) & ~7, int(color[2]) & ~7)
    gq = int(round(max(0.0, min(2.0, float(gain))) * 20))
    key = (r, col, gq)
    s = _RING_GLOW_CACHE.get(key)
    if s is None:
        if len(_RING_GLOW_CACHE) > 200:
            _RING_GLOW_CACHE.clear()
        try:
            s = pygame.Surface((r * 2, r * 2), pygame.SRCALPHA)
        except Exception:
            return None
        steps = max(5, min(18, r // 2))
        gg = gq / 20.0
        for i in range(steps, 0, -1):
            t = i / float(steps)
            if t < 0.35:
                continue
            u = 1.0 - abs(t - 0.70) / 0.32
            if u <= 0.0:
                continue
            f = u * u
            c = (min(255, int(col[0] * gg * f)), min(255, int(col[1] * gg * f)),
                 min(255, int(col[2] * gg * f)), 255)
            try:
                pygame.draw.circle(s, c, (r, r), max(1, int(r * t)))
            except Exception:
                pass
        s = _l_opt_alpha(s)
        _RING_GLOW_CACHE[key] = s
    return s


def _carve_grad_surf(radius):
    """Cached white radial alpha gradient used to carve darkness inside a visibility polygon."""
    r = max(4, min(190, int(radius)))
    s = _CARVE_GRAD_CACHE.get(r)
    if s is None:
        if len(_CARVE_GRAD_CACHE) > 200:
            _CARVE_GRAD_CACHE.clear()
        try:
            s = pygame.Surface((r * 2, r * 2), pygame.SRCALPHA)
        except Exception:
            return None
        steps = max(5, min(22, r // 3))
        for i in range(steps, 0, -1):
            t = i / float(steps)
            a = int(232 * (1.0 - t) ** 1.45)
            if a <= 0:
                continue
            try:
                pygame.draw.circle(s, (255, 255, 255, a), (r, r), max(1, int(r * t)))
            except Exception:
                pass
        s = _l_opt_alpha(s)
        _CARVE_GRAD_CACHE[r] = s
    return s


def _shaft_surf(tone):
    """Cached diagonal volumetric sun-shaft texture (warm daylight or cool arch light)."""
    s = _SHAFT_CACHE.get(tone)
    if s is None:
        if tone == "cool":
            base, hi = (168, 210, 255), (214, 236, 255)
        else:
            base, hi = (255, 226, 162), (255, 242, 208)
        w, h = 150, 250
        try:
            s = pygame.Surface((w, h), pygame.SRCALPHA)
        except Exception:
            return None
        bands = 6
        for b in range(bands):
            x_top = 78 + b * 9
            x_bot = 2 + b * 10
            top_w = 5 + (b % 3) * 2
            bot_w = 12 + (b % 2) * 5
            col = hi if b % 2 == 0 else base
            pts = [(x_top, 0), (x_top + top_w, 0), (x_bot + bot_w, h), (x_bot, h)]
            core = [(x_top + top_w * 0.3, 0), (x_top + top_w * 0.7, 0),
                    (x_bot + bot_w * 0.7, h), (x_bot + bot_w * 0.3, h)]
            try:
                pygame.draw.polygon(s, col + (19,), pts)
                pygame.draw.polygon(s, hi + (12,), core)
            except Exception:
                pass
        s = _l_opt_alpha(s)
        _SHAFT_CACHE[tone] = s
    return s


class Lighting:
    """Dual-layer raytraced-style 2.5D lighting, GI, bloom, sun shafts, cloud shadows and water FX.

    Layers per frame:
      * dark low-res lightmap  (quarter-res for Ray-Traced, half-res for Basic/Soft) blitted smoothed
      * additive low-res colour lightmap (masked ray-cast cones + wide unmasked halos + GI rims/rings)
      * screen-res cached additive bloom passes
      * cached diagonal sun-shaft sprites + procedural dust motes
      * cached drifting cloud-shadow sheet
      * procedural water reflections / specular glints
    All Surfaces are lazily cached; the hot loop allocates no Surfaces.
    """

    def __init__(self, game):
        self.game = game
        self.stats = {"mode": "soft", "lights": 0, "rays": 0, "dynamic_rays": 0, "cached": 0,
                      "gi_edges": 0, "bloom": 0}
        self.shaft_stats = {"beams": 0, "motes": 0}
        self.water_stats = {"tiles": 0, "glints": 0, "streaks": 0}
        self._occ_key = None
        self._occ_rects = []
        self._occ_sig = -1
        self._poly_static = {}
        self._poly_dyn = {}
        self._layers = {}
        self._big = {"dark": None, "glow": None}
        self._scratch = {}
        self._cloud = None
        self._light_phase = {}
        self._dyn_budget_used = 0
        self._vis_props = None
        self._frame_lights = []
        self._shaft_seen = {}
        self.cloud_offset = 0
        self.ray_light_cap = 10

    # ---------------------------------------------------------------- cached layers
    def _view_size(self):
        g = getattr(self, "game", None)
        if g is not None:
            scr = getattr(g, "screen", None)
            if scr is not None:
                try:
                    w, h = scr.get_size()
                    if w > 0 and h > 0:
                        return (int(w), int(h))
                except Exception:
                    pass
            return (int(getattr(g, "view_w", SCREEN_W)), int(getattr(g, "view_h", SCREEN_H)))
        return (SCREEN_W, SCREEN_H)

    def reset_caches(self):
        self._poly_static = {}
        self._poly_dyn = {}
        self._occ_key = None
        self._occ_rects = []
        self._occ_sig = -1
        self._layers = {}
        self._big = {}
        self._cloud = None

    def _layer(self, scale):
        vw, vh = self._view_size()
        w = max(1, int(vw * scale))
        h = max(1, int(vh * scale))
        lr = self._layers.get(scale)
        if lr is None or lr.get("w") != w or lr.get("h") != h:
            try:
                lr = {"w": w, "h": h,
                      "dark": _l_opt_alpha(pygame.Surface((w, h), pygame.SRCALPHA)),
                      "glow": _l_opt_alpha(pygame.Surface((w, h), pygame.SRCALPHA))}
            except Exception:
                return None
            self._layers[scale] = lr
        return lr

    def _big_layer(self, name):
        vw, vh = self._view_size()
        s = self._big.get(name)
        if s is None or s.get_size() != (vw, vh):
            try:
                s = _l_opt_alpha(pygame.Surface((vw, vh), pygame.SRCALPHA))
            except Exception:
                return None
            self._big[name] = s
        return s

    def _scratch_surf(self, rr):
        key = int(rr)
        s = self._scratch.get(key)
        if s is None:
            if len(self._scratch) > 80:
                self._scratch.clear()
            try:
                s = _l_opt_alpha(pygame.Surface((key * 2 + 2, key * 2 + 2), pygame.SRCALPHA))
            except Exception:
                return None
            self._scratch[key] = s
        return s

    def _phase(self, uid):
        ph = self._light_phase.get(uid)
        if ph is None:
            ph = _uid_phase(uid)
            if len(self._light_phase) > 400:
                self._light_phase.clear()
            self._light_phase[uid] = ph
        return ph

    def _flicker(self, li, t):
        uid = li[5]
        if uid == "player" or not li[6] and li[4] not in ("amber", "crimson"):
            return 1.0
        ph = self._phase(uid)
        return 1.0 + 0.065 * math.sin(t * 8.3 + ph * 0.013) + 0.03 * math.sin(t * 13.7 + ph * 0.031)

    # ---------------------------------------------------------------- occluders & ray visibility
    def _occluders(self, view):
        world = self.game.world
        sig = len(world.colliders)
        key = (view.left // 64, view.top // 64, view.right // 64, view.bottom // 64, sig)
        if key == self._occ_key:
            return self._occ_rects
        cells = world.collider_cells
        cols = world.colliders
        tx0 = max(0, (view.left - 110) // TILE)
        _mw, _mh = world_map_size(world)
        tx1 = min(_mw - 1, (view.right + 110) // TILE)
        ty0 = max(0, (view.top - 110) // TILE)
        ty1 = min(_mh - 1, (view.bottom + 110) // TILE)
        seen = set()
        rects = []
        for ty in range(ty0, ty1 + 1):
            for tx in range(tx0, tx1 + 1):
                ids = cells.get((tx, ty))
                if not ids:
                    continue
                for i in ids:
                    if i in seen:
                        continue
                    seen.add(i)
                    r = cols[i]
                    rects.append((r.left, r.top, r.right, r.bottom, r.centerx, r.centery))
                    if len(rects) >= 300:
                        break
                if len(rects) >= 300:
                    break
            if len(rects) >= 300:
                break
        self._occ_key = key
        self._occ_rects = rects
        self._occ_sig = sig
        return rects

    def _visibility(self, lx, ly, rad, nrays, occ):
        """Cast nrays rays from (lx, ly) against nearby occluder AABBs; returns relative hit points."""
        near = []
        for r in occ:
            if r[0] > lx + rad or r[2] < lx - rad or r[1] > ly + rad or r[3] < ly - rad:
                continue
            if r[0] - 1 <= lx <= r[2] + 1 and r[1] - 1 <= ly <= r[3] + 1:
                continue       # light embedded in geometry: do not self-shadow
            near.append(r)
        pts = []
        step = math.tau / nrays
        sin = math.sin
        cos = math.cos
        for i in range(nrays):
            a = i * step
            dx = cos(a)
            dy = sin(a)
            tmin = float(rad)
            for (l, tp, rr, b, rcx, rcy) in near:
                if dx > 1e-9:
                    t1 = (l - lx) / dx
                    t2 = (rr - lx) / dx
                elif dx < -1e-9:
                    t1 = (rr - lx) / dx
                    t2 = (l - lx) / dx
                else:
                    if lx < l or lx > rr:
                        continue
                    t1 = -1e18
                    t2 = 1e18
                if dy > 1e-9:
                    u1 = (tp - ly) / dy
                    u2 = (b - ly) / dy
                elif dy < -1e-9:
                    u1 = (b - ly) / dy
                    u2 = (tp - ly) / dy
                else:
                    if ly < tp or ly > b:
                        continue
                    u1 = -1e18
                    u2 = 1e18
                lo = t1 if t1 > u1 else u1
                hi = t2 if t2 < u2 else u2
                if lo <= hi and lo > 0.5 and lo < tmin:
                    tmin = lo
            if tmin < rad:
                tmin = max(0.0, tmin - 0.75)
            pts.append((dx * tmin, dy * tmin))
        return tuple(pts), near

    def _ray_count(self, rad):
        if rad >= 210.0:
            return 96
        if rad >= 150.0:
            return 72
        return 48

    def _poly_for(self, li, occ, t, st):
        """Return (points, near, rad, nrays, recomputed). Static lights cached; dynamic throttled."""
        lx, ly, rad, col, tag, uid, dyn, gain = li
        nrays = self._ray_count(rad)
        if dyn:
            rec = self._poly_dyn.get(uid)
            need = False
            if rec is None:
                need = True
            else:
                age = t - rec[0]
                if age < 0.0:
                    age = 0.0
                if age >= 0.10 and (abs(rec[1] - lx) > 14.0 or abs(rec[2] - ly) > 14.0):
                    need = self._dyn_budget_used < 3
            if need:
                pts, near = self._visibility(lx, ly, rad, nrays, occ)
                rec = (t, lx, ly, rad, nrays, pts, near, True)
                if len(self._poly_dyn) > 80:
                    self._poly_dyn.clear()
                self._poly_dyn[uid] = rec
                self._dyn_budget_used += 1
                st["dynamic_rays"] += nrays
                st["rays"] += nrays
                return pts, near, rad, nrays, True
            if rec is None:
                return (), (), rad, nrays, False
            return rec[5], rec[6], rec[3], rec[4], False
        rec = self._poly_static.get(uid)
        if rec is None or rec[0] != self._occ_sig or rec[1] != rad:
            pts, near = self._visibility(lx, ly, rad, nrays, occ)
            rec = (self._occ_sig, rad, nrays, pts, near)
            self._poly_static[uid] = rec
            st["rays"] += nrays
            return pts, near, rad, nrays, True
        st["cached"] += 1
        return rec[3], rec[4], rec[1], rec[2], False

    # ---------------------------------------------------------------- light gathering
    def _collect_lights(self, view):
        g = self.game
        st = g.state
        p = g.player
        if p is not None and st not in MENU_BG_STATES:
            fx, fy = p.x, p.y - 16.0
        else:
            fx, fy = view.centerx, view.centery
        out = []
        if p is not None and st not in MENU_BG_STATES:
            out.append((p.x, p.y - 18.0, 240.0, (255, 214, 150), "amber", "player", True, 0.95))
        props = g._frame_props if (g._frame_props is not None and g._frame_view == view) else g.world.visible_props(view)
        for pr in props:
            li = pr.light
            if not li or pr.removed:
                continue
            rad = float(li[0]) * 1.5
            col = tuple(li[1][:3])
            tag = _light_tag(col)
            out.append((pr.x, pr.y - 24.0, rad, col, tag, ("p", pr.kind, int(pr.x), int(pr.y)), False, 1.0))
        for i, cf in enumerate(g.campfires):
            out.append((cf.x, cf.y - 12.0, 270.0, (255, 164, 82), "amber", ("cf", i), False, 1.1))
        for i, ws in enumerate(g.waystones):
            if getattr(ws, "unlocked", False):
                out.append((ws.x, ws.y - 22.0, 208.0, (120, 200, 255), "cyan", ("ws", i), False, 1.0))
        for i, rp in enumerate(g.relic_pedestals):
            if getattr(rp, "active", False):
                out.append((rp.x, rp.y - 26.0, 208.0, (255, 216, 140), "gold", ("rp", i), False, 1.0))
        for i, sh in enumerate(g.shrines):
            if getattr(sh, "used", False) or getattr(sh, "glow_t", 0.0) > 0.0:
                out.append((sh.x, sh.y - 30.0, 190.0, (255, 222, 150), "gold", ("sh", i), False, 0.9))
        for e in g.enemies:
            if e.alive and getattr(e, "is_boss", False):
                out.append((e.x, e.y - 26.0, 278.0, (255, 108, 100), "crimson",
                            ("boss", getattr(e, "id", id(e))), True, 1.15))
        for prj in g.projectiles:
            if prj.active:
                col = tuple(prj.color[:3])
                out.append((prj.x, prj.y, 76.0, col, _light_tag(col), ("prj", id(prj)), True, 0.7))
        v = view.inflate(240, 180)
        vis = []
        for li in out:
            rad = li[2]
            if li[0] + rad < v.left or li[0] - rad > v.right or li[1] + rad < v.top or li[1] - rad > v.bottom:
                continue
            vis.append(li)
        vis.sort(key=lambda li: (li[0] - fx) ** 2 + (li[1] - fy) ** 2)
        return vis[:self.ray_light_cap]

    # ---------------------------------------------------------------- main entry
    def draw(self, cx, cy, view):
        g = self.game
        gfx = g.settings.gfx
        mode = gfx.get("lighting", "soft")
        if mode not in LIGHTING_ORDER:
            mode = "soft"
        t = g.time if g.state not in MENU_BG_STATES else g._title_t
        self.stats = {"mode": mode, "lights": 0, "rays": 0, "dynamic_rays": 0, "cached": 0,
                      "gi_edges": 0, "bloom": 0}
        self.shaft_stats["beams"] = 0
        self.shaft_stats["motes"] = 0
        self.water_stats["tiles"] = 0
        self.water_stats["glints"] = 0
        self.water_stats["streaks"] = 0
        self._dyn_budget_used = 0
        if mode == "off" and not gfx.get("water_reflections", False) and not gfx.get("bloom", False):
            self._frame_lights = []
            return
        self._frame_lights = self._collect_lights(view)
        bloom_on = bool(gfx.get("bloom", True) and self._frame_lights)
        if mode != "off":
            self._render_soft(g, mode, self._frame_lights, view, cx, cy, t, self.stats, bloom_on=bloom_on)
        if gfx.get("cloud_shadows", True):
            self._draw_clouds(g, cx, cy, t)
        if gfx.get("water_reflections", True):
            self._draw_water(g, self._frame_lights, view, cx, cy, t)
        if bloom_on and mode != "soft":
            self._draw_bloom(g, self._frame_lights, view, cx, cy, t, self.stats)
        if gfx.get("volumetric", True) and mode == "soft":
            self._draw_volumetric(g, view, cx, cy, t)

    # ---------------------------------------------------------------- Basic / Soft lighting
    def _ambient_tint(self, g, mode):
        zone = g.zone if g.state not in MENU_BG_STATES else Z_CAVERN
        if zone == Z_SANCTUARY:
            return (12, 7, 18), (168 if mode == "soft" else 156)
        if zone == Z_SECRET:
            return (5, 8, 22), (160 if mode == "soft" else 150)
        if zone == Z_CAVERN:
            return (7, 9, 22), (176 if mode == "soft" else 164)
        if mode == "soft":
            return (12, 16, 36), 62
        return (10, 12, 26), 44

    def _render_soft(self, g, mode, lights, view, cx, cy, t, st, bloom_on=False):
        col, alpha = self._ambient_tint(g, mode)
        if alpha <= 0:
            return
        scale = 0.5
        lr = self._layer(scale)
        if lr is None:
            return
        dark = lr["dark"]
        lw, lh = lr["w"], lr["h"]
        dark.fill(col + (alpha,))
        scr = g.screen
        l_int = max(0.5, min(1.5, float(g.settings.gfx.get("lighting_intensity", 1.0))))
        soft = (mode == "soft")
        glow = lr["glow"] if soft else None
        if soft:
            glow.fill((0, 0, 0, 0))
        for li in lights:
            lx, ly, rad, lcol, tag, uid, dyn, gain = li
            fl = self._flicker(li, t)
            rr = max(8, int(round(rad * fl * scale / 4.0)) * 4)
            sx = int(round((lx - cx) * scale))
            sy = int(round((ly - cy) * scale))
            if sx + rr < 0 or sy + rr < 0 or sx - rr > lw or sy - rr > lh:
                continue
            st["lights"] += 1
            grad = _carve_grad_surf(rr)
            if grad is not None:
                dx = sx - rr
                dy = sy - rr
                try:
                    dark.blit(grad, (dx, dy), special_flags=pygame.BLEND_RGBA_SUB)
                    dark.blit(grad, (dx, dy), special_flags=pygame.BLEND_RGBA_SUB)
                except Exception:
                    pass
            if soft and glow is not None:
                eff = min(0.65, gain * l_int)
                hr = max(6, int(rr * 0.88))
                pool = _add_glow_surf(hr, lcol, 0.18 * eff * fl)
                if pool is not None:
                    try:
                        glow.blit(pool, (int(sx - hr), int(sy - hr)), special_flags=pygame.BLEND_RGB_ADD)
                    except Exception:
                        pass
                hr2 = max(6, int(rr * 1.40))
                halo = _add_glow_surf(hr2, lcol, 0.08 * eff)
                if halo is not None:
                    try:
                        glow.blit(halo, (int(sx - hr2), int(sy - hr2)), special_flags=pygame.BLEND_RGB_ADD)
                    except Exception:
                        pass
        vw, vh = self._view_size()
        bigd = self._big_layer("dark")
        if bigd is not None:
            try:
                pygame.transform.smoothscale(dark, (vw, vh), bigd)
                scr.blit(bigd, (0, 0))
            except Exception:
                pass
        if soft and glow is not None:
            if bloom_on:
                for li in lights[:8]:
                    lx, ly, rad, lcol, tag, uid, dyn, gain = li
                    bx = int(round((lx - cx) * scale))
                    by = int(round((ly - cy) * scale))
                    if bx < -90 or by < -90 or bx > lw + 90 or by > lh + 90:
                        continue
                    fl = self._flicker(li, t)
                    eff = min(0.85, gain * l_int)
                    for rr, gg in (
                        (int(max(10, min(70, rad * 0.56 * fl * scale))), 0.072 * eff),
                        (int(max(7, min(44, rad * 0.30 * fl * scale))), 0.102 * eff),
                        (int(max(4, min(20, rad * 0.12 * fl * scale))), 0.138 * eff),
                    ):
                        surf = _add_glow_surf(rr, lcol, gg)
                        if surf is not None:
                            try:
                                glow.blit(surf, (bx - rr, by - rr), special_flags=pygame.BLEND_RGB_ADD)
                            except Exception:
                                pass
                    st["bloom"] += 1
            bigg = self._big_layer("glow")
            if bigg is not None:
                try:
                    pygame.transform.smoothscale(glow, (vw, vh), bigg)
                    scr.blit(bigg, (0, 0), special_flags=pygame.BLEND_RGB_ADD)
                except Exception:
                    pass

    # ---------------------------------------------------------------- Ray-traced lighting (quarter-res)
    def _render_ray(self, g, lights, view, cx, cy, t, st):
        scale = 0.25
        lr = self._layer(scale)
        if lr is None:
            return
        dark = lr["dark"]
        glow = lr["glow"]
        lw, lh = lr["w"], lr["h"]
        zone = g.zone if g.state not in MENU_BG_STATES else Z_CAVERN
        l_int = max(0.5, min(1.5, float(g.settings.gfx.get("lighting_intensity", 1.0))))
        if zone == Z_SANCTUARY:
            base_col, base_a = (12, 6, 18), 204
        elif zone == Z_SECRET:
            base_col, base_a = (4, 7, 20), 198
        elif zone == Z_CAVERN:
            base_col, base_a = (6, 8, 20), 212
        else:
            base_col, base_a = (8, 11, 28), 112       # crisp Dark Souls contrast outdoors
        dark.fill(base_col + (base_a,))
        glow.fill((0, 0, 0, 0))
        occ = self._occluders(view)
        self._occ_sig = len(g.world.colliders)
        scr = g.screen
        for li in lights:
            lx, ly, rad, col, tag, uid, dyn, gain = li
            fl = self._flicker(li, t)
            irad = rad * fl
            sxr = (lx - cx) * scale
            syr = (ly - cy) * scale
            sr = irad * scale
            if sxr + sr < 0 or syr + sr < 0 or sxr - sr > lw or syr - sr > lh:
                continue
            st["lights"] += 1
            pts, near, prad, nrays, recomputed = self._poly_for(li, occ, t, st)
            if not pts:
                continue
            rr = max(6, int(round(sr / 3.0)) * 3)
            rscale = rr / float(max(1.0, rad))
            m = rr + 1
            sc = self._scratch_surf(rr)
            if sc is None:
                continue
            poly = [(m + dx * rscale, m + dy * rscale) for (dx, dy) in pts]
            dxp = int(round(sxr - rr))
            dyp = int(round(syr - rr))
            # 1) carve soft darkness inside the visibility cone
            sc.fill((0, 0, 0, 0))
            try:
                pygame.draw.polygon(sc, (255, 255, 255, 255), poly)
            except Exception:
                pass
            grad = _carve_grad_surf(rr)
            if grad is not None:
                try:
                    sc.blit(grad, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
                except Exception:
                    pass
            try:
                dark.blit(sc, (dxp, dyp), special_flags=pygame.BLEND_RGBA_SUB)
                if gain >= 0.8:
                    dark.blit(sc, (dxp, dyp), special_flags=pygame.BLEND_RGBA_SUB)
            except Exception:
                pass
            # 2) masked colour cone added to the low-res additive lightmap
            sc.fill((0, 0, 0, 0))
            try:
                pygame.draw.polygon(sc, (255, 255, 255, 255), poly)
            except Exception:
                pass
            eff = min(0.85, gain * l_int)
            cg = _add_glow_surf(rr, col, 0.36 * eff * fl)
            if cg is not None:
                try:
                    sc.blit(cg, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
                    glow.blit(sc, (dxp, dyp), special_flags=pygame.BLEND_RGB_ADD)
                except Exception:
                    pass
            # 3) wide low-frequency atmospheric halo (unmasked scattering around corners)
            hr = max(6, int(round(rr * 1.65 / 3.0)) * 3)
            halo = _add_glow_surf(hr, col, 0.09 * eff)
            if halo is not None:
                try:
                    glow.blit(halo, (int(round(sxr - hr)), int(round(syr - hr))), special_flags=pygame.BLEND_RGB_ADD)
                except Exception:
                    pass
            # 4) subtle ground-bounce GI ring (~25% intensity)
            gr = max(5, int(round(rr * 0.92 / 3.0)) * 3)
            ring = _ring_glow_surf(gr, col, 0.12 * eff)
            if ring is not None:
                try:
                    glow.blit(ring, (int(round(sxr - gr)), int(round(syr - gr + 2))),
                              special_flags=pygame.BLEND_RGB_ADD)
                except Exception:
                    pass
            # 5) GI rim tinting on nearby occluder edges that face this light
            if near:
                tint = (max(0, int(col[0] * 0.24)), max(0, int(col[1] * 0.24)), max(0, int(col[2] * 0.24)), 255)
                lim = rad * 0.80
                gi = 0
                for (l, tp, rr2, b, rcx, rcy) in near:
                    if abs(rcx - lx) > lim or abs(rcy - ly) > lim:
                        continue
                    x0 = (l - view.left) * scale
                    x1 = (rr2 - view.left) * scale
                    y0 = (tp - view.top) * scale
                    y1 = (b - view.top) * scale
                    if x1 < -2 or y1 < -2 or x0 > lw + 2 or y0 > lh + 2:
                        continue
                    try:
                        if lx < l:
                            pygame.draw.line(glow, tint, (x0, y0), (x0, y1), 1)
                        elif lx > rr2:
                            pygame.draw.line(glow, tint, (x1, y0), (x1, y1), 1)
                        elif ly < tp:
                            pygame.draw.line(glow, tint, (x0, y0), (x1, y0), 1)
                        else:
                            pygame.draw.line(glow, tint, (x0, y1), (x1, y1), 1)
                    except Exception:
                        pass
                    gi += 1
                    st["gi_edges"] += 1
                    if gi >= 10:
                        break
        vw, vh = self._view_size()
        bigd = self._big_layer("dark")
        if bigd is not None:
            try:
                pygame.transform.smoothscale(dark, (vw, vh), bigd)
                scr.blit(bigd, (0, 0))
            except Exception:
                pass
        bigg = self._big_layer("glow")
        if bigg is not None:
            try:
                glow.fill((195, 185, 175, 255), special_flags=pygame.BLEND_RGBA_MIN)
                pygame.transform.smoothscale(glow, (vw, vh), bigg)
                scr.blit(bigg, (0, 0), special_flags=pygame.BLEND_RGB_ADD)
            except Exception:
                pass

    # ---------------------------------------------------------------- bloom
    def _draw_bloom(self, g, lights, view, cx, cy, t, st):
        scr = g.screen
        vw, vh = self._view_size()
        l_int = max(0.5, min(1.5, float(g.settings.gfx.get("lighting_intensity", 1.0))))
        for li in lights[:8]:
            lx, ly, rad, col, tag, uid, dyn, gain = li
            bx = lx - cx
            by = ly - cy
            if bx < -160 or by < -160 or bx > vw + 160 or by > vh + 160:
                continue
            fl = self._flicker(li, t)
            eff = min(0.85, gain * l_int)
            passes = (
                (int(max(20, min(140, rad * 0.56 * fl))), 0.072 * eff),
                (int(max(14, min(88, rad * 0.30 * fl))), 0.102 * eff),
                (int(max(8, min(38, rad * 0.12 * fl))), 0.138 * eff),
            )
            for rr, gg in passes:
                surf = _add_glow_surf(rr, col, gg)
                if surf is None:
                    continue
                try:
                    scr.blit(surf, (int(bx - rr), int(by - rr)), special_flags=pygame.BLEND_RGB_ADD)
                except Exception:
                    pass
            st["bloom"] += 1

    # ---------------------------------------------------------------- drifting cloud shadows
    def _build_clouds(self):
        vw, vh = self._view_size()
        cw, ch = max(1, vw // 2), max(1, vh // 2)
        try:
            small = pygame.Surface((cw, ch), pygame.SRCALPHA)
        except Exception:
            return None
        rng = random.Random(7719)
        blobs = []
        for _ in range(15):
            bw = rng.randint(85, 170)
            bh = rng.randint(23, 46)
            bx = rng.randint(0, max(0, cw - 1))
            by = rng.randint(min(35, max(0, ch - 1)), max(min(35, max(0, ch - 1)), ch - 55))
            blobs.append((bx, by, bw, bh))
        for (bx, by, bw, bh) in blobs:
            for ox in (-cw, 0, cw):
                for i in range(6, 0, -1):
                    t = i / 6.0
                    a = int(74 * (1.0 - t) ** 1.35)
                    if a <= 0:
                        continue
                    w = max(2, int(bw * t))
                    h = max(2, int(bh * t))
                    try:
                        pygame.draw.ellipse(small, (8, 12, 26, a),
                                            pygame.Rect(int(bx + ox + (bw - w) * 0.5), int(by + (bh - h) * 0.5), w, h))
                    except Exception:
                        pass
        try:
            layer = pygame.transform.smoothscale(small, (vw, vh))
        except Exception:
            layer = small
        return _l_opt_alpha(layer)

    def _draw_clouds(self, g, cx, cy, t):
        zone = g.zone if g.state not in MENU_BG_STATES else Z_CAVERN
        if zone in (Z_CAVERN, Z_SECRET, Z_SANCTUARY):
            return
        vw, vh = self._view_size()
        if self._cloud is None or self._cloud.get_size() != (vw, vh):
            self._cloud = self._build_clouds()
        layer = self._cloud
        if layer is None:
            return
        off = int((t * 16.0 + cx * 0.18) % max(1, vw))
        oy = int(22.0 + math.sin(t * 0.09) * 22.0 + (cy * 0.08) % 24)
        self.cloud_offset = off
        try:
            layer.set_alpha(68)
        except Exception:
            pass
        scr = g.screen
        try:
            for yy in (oy, oy - vh):
                scr.blit(layer, (-off, yy))
                if off > 0:
                    scr.blit(layer, (vw - off, yy))
        except Exception:
            pass

    # ---------------------------------------------------------------- volumetric sun shafts + dust motes
    def _draw_volumetric(self, g, view, cx, cy, t):
        st = self.shaft_stats
        st["beams"] = 0
        st["motes"] = 0
        props = g._frame_props if (g._frame_props is not None and g._frame_view == view) else g.world.visible_props(view)
        vv = view.inflate(150, 260)
        cands = []
        for pr in props:
            if pr.canopy and not pr.removed and pr.rect.colliderect(vv):
                cands.append(pr)
        if not cands:
            return
        vcx, vcy = view.centerx, view.centery
        cands.sort(key=lambda pr: (pr.rect.centerx - vcx) ** 2 + (pr.rect.centery - vcy) ** 2)
        cands = cands[:14]
        scr = g.screen
        for pr in cands:
            tone = "cool" if pr.kind == "arch" else "warm"
            surf = _shaft_surf(tone)
            if surf is None:
                continue
            sw, sh = surf.get_size()
            h = _lhash(int(pr.x), int(pr.y), 33)
            ph = (h & 0xffff) * 0.013
            pulse = 0.62 + 0.28 * math.sin(t * 0.75 + ph) + 0.10 * math.sin(t * 2.3 + ph * 1.9)
            if pulse <= 0.08:
                continue
            l_int = max(0.5, min(1.5, float(g.settings.gfx.get("lighting_intensity", 1.0))))
            alpha = int(max(0, min(145, 255.0 * pulse * 0.36 * l_int)))
            fx = pr.x - cx
            fy = pr.y - cy
            sway = math.sin(t * 0.25 + ph) * 2.2
            rh = pr.rect.bottom - pr.rect.top
            top = fy - sh - (rh - 30) * 0.35
            bx = int(fx - sw * 0.52 + sway)
            by = int(top)
            try:
                surf.set_alpha(alpha)
                scr.blit(surf, (bx, by))
            except Exception:
                pass
            st["beams"] += 1
            n_motes = 4 if pr.kind != "arch" else 3
            for k in range(n_motes):
                mh = _lhash(h, k, 7)
                speed = 0.055 + (mh & 15) * 0.004
                u = (((mh >> 5) & 255) / 255.0 + t * speed) % 1.0
                mx = bx + sw * (0.60 - 0.42 * u) + math.sin(t * 0.35 + k * 1.9 + ph) * 4.5
                my = by + sh * (0.12 + 0.76 * u) + math.cos(t * 0.3 + k + ph) * 2.2
                vw_v, vh_v = self._view_size()
                if mx < -4 or my < -4 or mx > vw_v + 4 or my > vh_v + 4:
                    continue
                twk = 0.55 + 0.45 * math.sin(t * 3.1 + k * 2.2 + ph)
                a = pulse * twk
                if tone == "warm":
                    col = (int(255 * a), int(226 * a), int(168 * a))
                else:
                    col = (int(206 * a), int(232 * a), int(255 * a))
                r = 2 if (mh & 3) == 0 else 1
                try:
                    pygame.draw.circle(scr, col, (int(mx), int(my)), r)
                except Exception:
                    pass
                st["motes"] += 1

    # ---------------------------------------------------------------- water reflections + specular glints
    def _draw_water(self, g, lights, view, cx, cy, t):
        st = self.water_stats
        st["tiles"] = 0
        st["glints"] = 0
        st["streaks"] = 0
        wchunks = getattr(g, "_water_chunks", None)
        if not wchunks:
            return
        _mw, _mh = world_map_size(getattr(g, "world", None))
        tx0 = max(0, view.left // TILE - 1)
        tx1 = min(_mw - 1, view.right // TILE + 1)
        ty0 = max(0, view.top // TILE - 1)
        ty1 = min(_mh - 1, view.bottom // TILE + 1)
        tiles = []
        for cyc in range(ty0 // 10, ty1 // 10 + 1):
            for cxc in range(tx0 // 10, tx1 // 10 + 1):
                lst = wchunks.get((cxc, cyc))
                if lst:
                    tiles.extend(lst)
        if not tiles:
            return
        scr = g.screen
        vw, vh = self._view_size()
        glint_cols = ((150, 206, 228), (196, 236, 246), (236, 250, 252))
        for tx, ty, kind in tiles:
            st["tiles"] += 1
            px = tx * TILE - cx
            py = ty * TILE - cy
            if px < -34 or py < -34 or px > vw + 2 or py > vh + 2:
                continue
            h = _lhash(tx, ty, 91)
            tw = math.sin(t * (1.7 + (h & 7) * 0.23) + (h & 0xff) * 0.07)
            if tw > 0.30 and kind in (T_DEEP, T_WATER, T_SHALLOW):
                gx = px + 4 + ((h >> 8) % 22)
                gy = py + 5 + ((h >> 13) % 20) + int(math.sin(t * 1.3 + tx) * 1.5)
                wlen = 3 + ((h >> 17) % 5)
                inten = 0.42 + 0.58 * (tw - 0.30) / 0.70
                c = glint_cols[(h >> 21) % 3]
                col = (int(c[0] * inten), int(c[1] * inten), int(c[2] * inten))
                try:
                    pygame.draw.line(scr, col, (gx, gy), (gx + wlen, gy), 1)
                except Exception:
                    pass
                st["glints"] += 1
            if 47 <= tx <= 50 and 10 <= ty <= 15:
                hh = _lhash(tx, ty, 57)
                for k in range(2):
                    f = (t * (1.9 + k * 0.4) + (hh & 15) * 0.09 + k * 0.5) % 1.0
                    fy = py + int(f * 32) - 4
                    fx = px + 4 + ((hh >> (k * 5)) % 22)
                    ln = 6 + ((hh >> (k + 3)) % 6)
                    col = (170 + k * 30, 218 + k * 16, 232 + k * 10)
                    try:
                        pygame.draw.line(scr, col, (fx, fy), (fx + int(math.sin(t * 5.0 + k) * 2), fy + ln), 1)
                    except Exception:
                        pass
                    st["glints"] += 1
        for li in lights:
            lx, ly, rad, col, tag, uid, dyn, gain = li
            reach = rad * 1.25 + 90.0
            _mw, _mh = world_map_size(getattr(g, "world", None))
            ctx0 = max(0, int((lx - reach) // TILE) // 10)
            ctx1 = min((_mw - 1) // 10, int((lx + reach) // TILE) // 10)
            cty0 = max(0, int((ly - reach) // TILE) // 10)
            cty1 = min((_mh - 1) // 10, int((ly + reach) // TILE) // 10)
            best = None
            bd = reach * reach
            for cyc in range(cty0, cty1 + 1):
                for cxc in range(ctx0, ctx1 + 1):
                    lst = wchunks.get((cxc, cyc))
                    if not lst:
                        continue
                    for tx, ty, kind in lst:
                        wx = tx * TILE + 16.0
                        wy = ty * TILE + 16.0
                        dx = wx - lx
                        dy = wy - ly
                        d2 = dx * dx + dy * dy
                        if d2 < bd:
                            rx = wx - cx
                            ry = wy - cy
                            if rx < -24 or ry < -24 or rx > vw + 24 or ry > vh + 48:
                                continue
                            bd = d2
                            best = (tx, ty, rx, ry)
            if best is None:
                continue
            tx, ty, rx, ry = best
            ph = self._phase(uid) * 0.011
            if ry > vh - 8:
                ry = vh - 8
            base_ry = ry + 6.0
            n_seg = 5 + (self._phase(uid) % 3)
            for k in range(n_seg):
                base_y = base_ry + k * 7.0 + 2.0
                if base_y > vh + 10:
                    break
                wob = math.sin(t * 3.4 + ph + k * 1.31) * (2.5 + k * 0.6)
                fall = 1.0 - k / float(n_seg + 1)
                dim = (0.30 + 0.75 * fall) * gain
                wd = (10.0 + k * 3.0) * (0.7 + 0.3 * math.sin(t * 2.1 + k + ph))
                c = (int(min(255, (col[0] * 0.62 + 44) * dim)),
                     int(min(255, (col[1] * 0.62 + 42) * dim)),
                     int(min(255, (col[2] * 0.55 + 40) * dim)))
                try:
                    pygame.draw.line(scr, c, (int(rx + wob - wd), int(base_y)), (int(rx + wob + wd), int(base_y)),
                                     2 if k < 2 else 1)
                except Exception:
                    pass
            cap = (min(255, int(col[0] * 0.9 + 20)), min(255, int(col[1] * 0.9 + 20)),
                   min(255, int(col[2] * 0.9 + 20)))
            try:
                pygame.draw.line(scr, cap, (int(rx - 5), int(ry - 8)), (int(rx + 5), int(ry - 8)), 2)
            except Exception:
                pass
            st["streaks"] += 1


def _enable_windows_dpi_awareness():
    """Safely enable Windows DPI awareness before creating/switching display modes."""
    if sys.platform != "win32":
        return
    try:
        os.environ.setdefault("SDL_WINDOWS_DPI_AWARENESS", "permonitorv2")
    except Exception:
        pass
    try:
        import ctypes
        if getattr(ctypes, "windll", None) is None:
            return
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
            return
        except Exception:
            pass
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
            return
        except Exception:
            pass
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass
    except Exception:
        pass


# ----------------------------------------------------------------------------- game
class Game:
    def __init__(self, deferred_boot=False, display_surface=None):
        self._boot_ready = not bool(deferred_boot)
        self._boot_error = None
        self.settings = Settings(SETTINGS_PATH)
        self.view_w = SCREEN_W
        self.view_h = SCREEN_H
        self.screen = pygame.Surface((SCREEN_W, SCREEN_H))
        self._display = display_surface
        self._view_rect = pygame.Rect(0, 0, SCREEN_W, SCREEN_H)
        self._view_scale = 1.0
        self._scale_buf = None
        self._scale_buf_key = None
        self._render_buf = None
        self._render_buf_key = None
        self._desktop_size = self._detect_desktop_size()
        self._applied_resolution = self.settings.gfx.get("resolution", "1280x720")
        self._applied_display_mode = self.settings.gfx.get("display_mode", "borderless")
        self._applied_vsync = bool(self.settings.gfx.get("vsync", True))
        self._vsync_applied = self._applied_vsync
        self._applied_size = (SCREEN_W, SCREEN_H)
        self._applied_render_size = (SCREEN_W, SCREEN_H)
        self._res_clamped = False
        self._pre_fs_mode = "borderless"
        self._pending_display_notice = None
        self._cursor_visible = None
        set_texture_options(self.settings.gfx.get("texture_quality", "high"),
                            self.settings.gfx.get("ground_details", True))
        self.camera = Camera(0.0, 0.0, self.view_w, self.view_h)
        if self._display is not None and deferred_boot:
            # Reuse the already-created boot window immediately (no flicker or extra set_mode stall)
            try:
                dw, dh = self._display.get_size()
                actual = (int(dw), int(dh))
            except Exception:
                actual = (SCREEN_W, SCREEN_H)
            vw, vh = self._compute_viewport_size(actual)
            self._sync_viewport_surface(vw, vh)
            self._update_viewport(actual[0], actual[1])
            self._applied_size = actual
            self._applied_render_size = self._parse_resolution(self._applied_resolution, clamp=True)
        else:
            self._apply_display_mode()
        self.camera.set_viewport(self.view_w, self.view_h)
        try:
            pygame.display.set_caption("Memorias")
        except Exception:
            pass
        self.touch = None
        if _IS_ANDROID:
            try:
                from touch_controls import TouchControls
                dw, dh = self._display.get_size() if self._display is not None else (SCREEN_W, SCREEN_H)
                self.touch = TouchControls(dw, dh)
            except Exception:
                self.touch = None
        self.clock = pygame.time.Clock()
        if deferred_boot:
            self.world = None
            self.audio = Audio(defer_build=True)
        else:
            self.world = WorldMap()
            if hasattr(self, 'camera') and self.camera is not None:
                self.camera.world = self.world
            self.audio = Audio()
        self._sync_camera_shake()
        self._sync_audio_settings()
        # live settings drawer state (Upgrade 3)
        self.settings_open = False
        self.settings_tab = "graphics"
        self.settings_drag = None
        self.settings_notice_t = 0.0
        self.ui_anim = {}
        self.ui_cooldown = 0.0
        self.ui_gold_fx = []
        self.loading = None
        self._loading_screen = None
        self._hud_click_consumed = False
        self._smith_confirm = None
        # Upgrade 4 lighting + canopy-fade caches
        self.lighting = Lighting(self)
        self._faded_props = {}
        self._frame_props = None
        self._frame_view = None
        self._cloud = None
        # pooled effects
        self.particles = None
        self.texts = None
        self.slashes = None
        self.rings = None
        self.afterimages = None
        self.projectiles = None
        self.drops = None
        self.pickups = None
        self.items = None
        self._reset_pools()
        # run state
        self.player = None
        self.enemies = []
        self.npcs = []
        self.companions = []
        self.waystones = []
        self.campfires = []
        self.shrines = []
        self.lore_steles = []
        self.chests = []
        self.relic_pedestals = []
        self.gates = []
        self.relics = set()
        self.waystones_unlocked = {"village"}
        self.defeated = set()
        self.opened = set()
        self.discovered = set()
        self.kills = 0
        self.flags = {}
        # meta / loop state
        self.state = "title"
        self.time = 0.0
        self.dt = 0.0
        self.fps = 60.0
        self.frame_ms = 16.0
        self.diff_sel = 1
        self.class_sel = 0
        self.diff = "normal"
        self.difficulty = DIFFICULTY["normal"]
        self.just = set()
        self.mouse_just = set()
        self.debug = False
        self.dev_god = False
        self.dev_noclip = False
        self.dev_fast = False
        self.dev_ohko = False
        self.dev_hitboxes = False
        self.dev_nofog = False
        self.ui_hot = {}
        self._ui = None
        self.dialogue = None
        self._dialogue_on_close = None
        self._dialogue_return = "play"
        self.perk_choices = []
        self._pending_perks = 0
        self.toasts = []
        self.main_menu_index = 0
        self.menu_index = 0
        self.menu_hover = ""
        self.frost_bg = None
        self.boss = None
        self.ending_t = 0.0
        self.culled_count = 0
        self.active_count = 0
        self.prompt_text = None
        self.prompt_obj = None
        self._amb_t = 0.0
        self._water_dist = 9999.0
        self._fire_dist = 9999.0
        self._water_points = []
        self._water_chunks = {}
        if self.world is not None:
            _mw, _mh = world_map_size(self.world)
            for ty in range(_mh):
                for tx in range(_mw):
                    wk = self.world.tile(tx, ty)
                    if wk in WATER_TILES:
                        self._water_points.append((tx * TILE + TILE * 0.5, ty * TILE + TILE * 0.5))
                        self._water_chunks.setdefault((tx // 10, ty // 10), []).append((tx, ty, wk))
        self.death_t = 0.0
        self.zone = Z_VILLAGE
        self.zone_name = ZONE_NAMES.get(Z_VILLAGE, "")
        self.zone_banner_t = 0.0
        self.map_id = "citadel"
        self.training_active = False
        self.training_enemy = None
        self._citadel_world = self.world
        self.mirewood_world = None
        self.highland_world = None
        self._hl_portal_pos = (PORTAL_CITADEL_HIGHLAND_TILE[0] * TILE, PORTAL_CITADEL_HIGHLAND_TILE[1] * TILE)
        self._hl_return_pos = (PORTAL_HIGHLAND_RETURN_TILE[0] * TILE, PORTAL_HIGHLAND_RETURN_TILE[1] * TILE)
        self._hl_shortcut_pos = (PORTAL_CITADEL_SE_SHORTCUT_TILE[0] * TILE, PORTAL_CITADEL_SE_SHORTCUT_TILE[1] * TILE)
        self._hl_se_return_pos = (PORTAL_HIGHLAND_SE_SHORTCUT_TILE[0] * TILE, PORTAL_HIGHLAND_SE_SHORTCUT_TILE[1] * TILE)
        self._hl_citadel_return = (33.5 * TILE, 8.8 * TILE)
        self._hl_citadel_se_return = (156.5 * TILE, 11.8 * TILE)
        self._hl_hint_shown = False
        self._hl_fade = 0.0
        self._portal_cd = 0.0
        self._hl_banner_hold = False
        self._skirmish_bonus_given = False
        self.player_aggro_faction = None
        self._aggro_switch_fac = None
        self._aggro_switch_hits = 0
        self._hl_auto_tp_cd = 0.0
        self.visited_zones = set()
        self._reset_fog_maps()
        self._citadel_return = (PORTAL_CITADEL_TILE[0] * TILE, (PORTAL_CITADEL_TILE[1] + 2.0) * TILE)
        self._mire_portal_pos = (PORTAL_CITADEL_TILE[0] * TILE, PORTAL_CITADEL_TILE[1] * TILE)
        self._mire_return_pos = (PORTAL_MIRE_RETURN_TILE[0] * TILE, PORTAL_MIRE_RETURN_TILE[1] * TILE)
        self._inv_sel = None
        self._hitstop = 0.0
        self._slow_t = 0.0
        self._slow_scale = 1.0
        self._title_t = 0.0
        self._quit = False
        self._light_layer = None
        self.has_save = False
        self.save_meta = None
        self.active_slot = 1
        self.save_slots_meta = [None] * SAVE_SLOT_COUNT
        self._thumb_cache = {}
        self._last_play_frame = None
        self.slots_mode = "load"
        self.slots_return_state = "title"
        self.slots_selected = 0
        self.slots_scroll = 0
        self.slots_confirm = None
        self.audio_err = None
        self._fire_points = []
        if self.world is not None:
            for p in self.world.props:
                li = p.light
                if li and li[1][0] > 190 and li[1][2] < 150:
                    self._fire_points.append((p.x, p.y - 20.0))
            for cf in self.world.campfires:
                self._fire_points.append((cf["tx"] * TILE, cf["ty"] * TILE - 14.0))
            self._enter_title()
        if getattr(self, "_pending_display_notice", None):
            msg, col, dur = self._pending_display_notice
            self._pending_display_notice = None
            try:
                self.notify(msg, col, dur)
            except Exception:
                pass

    # ---------------------------------------------------------------- live settings (Upgrade 3)
    def _is_safe_test_mode(self):
        if os.environ.get("MEMORIAS_SAFE_TEST") in ("1", "true", "yes"):
            return True
        drv = str(os.environ.get("SDL_VIDEODRIVER", "")).lower()
        return drv in ("dummy", "offscreen")

    def _detect_desktop_size(self):
        # Prefer pygame-ce / SDL2 get_desktop_sizes() so fullscreen switches never corrupt it
        try:
            fn = getattr(pygame.display, "get_desktop_sizes", None)
            if callable(fn):
                sizes = fn()
                if sizes and len(sizes) > 0:
                    dw, dh = int(sizes[0][0]), int(sizes[0][1])
                    if dw >= 640 and dh >= 360:
                        return (dw, dh)
        except Exception:
            pass
        try:
            info = pygame.display.Info()
            if info.current_w >= 640 and info.current_h >= 360:
                return (int(info.current_w), int(info.current_h))
        except Exception:
            pass
        return (SCREEN_W, SCREEN_H)

    def _get_desktop_size(self):
        cached = getattr(self, "_desktop_size", None)
        if cached and cached[0] >= 640 and cached[1] >= 360:
            return cached
        sz = self._detect_desktop_size()
        self._desktop_size = sz
        return sz

    def _clamp_to_desktop(self, w, h):
        dw, dh = self._get_desktop_size()
        if self._is_safe_test_mode():
            return (w, h), False
        if w <= dw and h <= dh:
            return (w, h), False
        sc = min(dw / float(max(1, w)), dh / float(max(1, h)))
        cw = max(640, min(dw, int(round(w * sc))))
        ch = max(360, min(dh, int(round(h * sc))))
        return (cw, ch), True

    def _parse_resolution(self, res_str, clamp=True):
        self._res_clamped = False
        if res_str == "native":
            return self._get_desktop_size()
        try:
            w, h = str(res_str).lower().split("x")
            w, h = int(w), int(h)
            if 640 <= w <= 7680 and 360 <= h <= 4320:
                if clamp:
                    clamped, was_clamped = self._clamp_to_desktop(w, h)
                    self._res_clamped = was_clamped
                    return clamped
                return (w, h)
        except Exception:
            pass
        return (SCREEN_W, SCREEN_H)

    def _compute_viewport_size(self, applied_size):
        """Lock logical canvas to 1280x720 so UI, HUD, menus, lighting and camera stay centered at all resolutions."""
        return (SCREEN_W, SCREEN_H)

    def _sync_viewport_surface(self, vw, vh):
        vw = max(640, int(vw))
        vh = max(360, int(vh))
        cur_w, cur_h = self.screen.get_size() if self.screen is not None else (0, 0)
        if cur_w != vw or cur_h != vh:
            self.screen = _l_opt_opaque(pygame.Surface((vw, vh)))
            self._scale_buf = None
            self._scale_buf_key = None
            self._render_buf = None
            self._render_buf_key = None
            self._zone_veil_big = None
            self._mire_mist = None
        self.view_w = vw
        self.view_h = vh
        if getattr(self, "camera", None) is not None and hasattr(self.camera, "set_viewport"):
            self.camera.set_viewport(vw, vh)

    def _update_viewport(self, win_w, win_h):
        win_w = max(1, int(win_w))
        win_h = max(1, int(win_h))
        cvw = max(1, int(getattr(self, "view_w", SCREEN_W)))
        cvh = max(1, int(getattr(self, "view_h", SCREEN_H)))
        if _IS_ANDROID:
            # Full-screen stretch on Android: avoids black-bar fill cost and uses full 20:9 screen.
            self._view_scale = min(win_w / float(cvw), win_h / float(cvh))
            self._view_rect = pygame.Rect(0, 0, win_w, win_h)
            return
        sc = min(win_w / float(cvw), win_h / float(cvh))
        vw = max(1, int(round(cvw * sc)))
        vh = max(1, int(round(cvh * sc)))
        dx = (win_w - vw) // 2
        dy = (win_h - vh) // 2
        self._view_scale = sc if sc > 0 else 1.0
        self._view_rect = pygame.Rect(dx, dy, vw, vh)

    def _window_to_display(self, pos):
        """Convert SDL window coords to active display surface coords when DPI differs."""
        px, py = float(pos[0]), float(pos[1])
        disp = getattr(self, "_display", None)
        if disp is None or disp is self.screen:
            return (px, py)
        try:
            dw, dh = disp.get_size()
            get_ws = getattr(pygame.display, "get_window_size", None)
            if callable(get_ws):
                ww, wh = get_ws()
                if ww > 0 and wh > 0 and dw > 0 and dh > 0 and (ww != dw or wh != dh):
                    px *= dw / float(ww)
                    py *= dh / float(wh)
        except Exception:
            pass
        return (px, py)

    def is_in_viewport(self, pos):
        """Return True if window-space (x, y) lies inside the rendered game viewport."""
        px, py = self._window_to_display(pos)
        vr = self._view_rect
        return (vr.x <= px < vr.x + vr.w) and (vr.y <= py < vr.y + vr.h)

    def map_mouse(self, pos, clamp=True):
        """Map window-space mouse (x, y) into active viewport canvas coords."""
        px, py = self._window_to_display(pos)
        vr = self._view_rect
        sc = self._view_scale or 1.0
        cvw = max(1, int(getattr(self, "view_w", SCREEN_W)))
        cvh = max(1, int(getattr(self, "view_h", SCREEN_H)))
        if vr.w > 0 and vr.h > 0:
            vx = (px - vr.x) * (cvw / float(vr.w))
            vy = (py - vr.y) * (cvh / float(vr.h))
        else:
            vx = (px - vr.x) / sc
            vy = (py - vr.y) / sc
        if clamp:
            vx = max(0.0, min(float(cvw - 1), vx))
            vy = max(0.0, min(float(cvh - 1), vy))
        return (int(round(vx)), int(round(vy)))

    def display_pending(self):
        """Return (is_pending, list_of_changed_labels) comparing draft settings vs applied."""
        g = self.settings.gfx
        changed = []
        if g.get("resolution", "1280x720") != getattr(self, "_applied_resolution", "1280x720"):
            changed.append("Resolution")
        if g.get("display_mode", "borderless") != getattr(self, "_applied_display_mode", "borderless"):
            changed.append("Display Mode")
        if bool(g.get("vsync", True)) != bool(getattr(self, "_applied_vsync", True)):
            changed.append("VSync")
        return (len(changed) > 0, changed)

    def _present_display(self):
        disp = self._display
        if disp is None or disp is self.screen:
            return
        try:
            dw, dh = disp.get_size()
            if dw <= 0 or dh <= 0:
                return
            self._update_viewport(dw, dh)
            vr = self._view_rect
            sw, sh = self.screen.get_size()
            flt = self.settings.gfx.get("scale_filter", "crisp")
            if vr.x != 0 or vr.y != 0 or vr.w != dw or vr.h != dh:
                disp.fill((0, 0, 0))
            src = self.screen
            src_w, src_h = src.get_size()
            if vr.w == src_w and vr.h == src_h:
                disp.blit(src, (vr.x, vr.y))
            else:
                # Single-pass scale directly into display (when full-screen) or cached dst buffer.
                # Eliminates the previous double-scale (1280x720 -> rbuf -> dst -> disp).
                if vr.x == 0 and vr.y == 0 and vr.w == dw and vr.h == dh:
                    try:
                        if flt == "smooth":
                            pygame.transform.smoothscale(src, (vr.w, vr.h), disp)
                        else:
                            pygame.transform.scale(src, (vr.w, vr.h), disp)
                        return
                    except Exception:
                        pass
                bkey = (vr.w, vr.h, src_w, src_h)
                if self._scale_buf is None or self._scale_buf_key != bkey:
                    try:
                        self._scale_buf = _l_opt_opaque(pygame.Surface((vr.w, vr.h)))
                    except Exception:
                        self._scale_buf = None
                    self._scale_buf_key = bkey
                dst = self._scale_buf
                if dst is not None:
                    try:
                        if flt == "smooth":
                            pygame.transform.smoothscale(src, (vr.w, vr.h), dst)
                        else:
                            pygame.transform.scale(src, (vr.w, vr.h), dst)
                        disp.blit(dst, (vr.x, vr.y))
                        return
                    except Exception:
                        pass
                # Fallback if backend does not support 3-arg dst surface
                if flt == "smooth":
                    scaled = pygame.transform.smoothscale(src, (vr.w, vr.h))
                else:
                    scaled = pygame.transform.scale(src, (vr.w, vr.h))
                disp.blit(scaled, (vr.x, vr.y))
        except Exception:
            pass

    def _emit_display_notice(self, msg, col=(250, 206, 118), dur=3.0):
        if hasattr(self, "toasts") and hasattr(self, "notify"):
            try:
                self.notify(msg, col, dur)
                return
            except Exception:
                pass
        self._pending_display_notice = (msg, col, dur)

    def toggle_fullscreen(self):
        """Quickly toggle Fullscreen (F11 / Alt+Enter) and keep Settings + settings.json in sync."""
        cur_mode = self.settings.gfx.get("display_mode", "borderless")
        applied_mode = getattr(self, "_applied_display_mode", cur_mode)
        if applied_mode == "fullscreen":
            target = getattr(self, "_pre_fs_mode", "borderless")
            if target == "fullscreen":
                target = "borderless"
        else:
            self._pre_fs_mode = applied_mode if applied_mode in ("windowed", "borderless") else "borderless"
            target = "fullscreen"
        self.settings.set_gfx("display_mode", target)
        self._apply_display_mode()
        self.settings.save()
        self.sfx("ui_select")
        final_mode = getattr(self, "_applied_display_mode", target)
        if final_mode == target:
            label = DISPLAY_MODE_NAMES.get(final_mode, final_mode.title())
            self.notify("Display Mode: %s" % label, (140, 232, 198), 2.0)
        return final_mode

    def _apply_display_mode(self):
        _enable_windows_dpi_awareness()
        vsync = bool(self.settings.gfx.get("vsync", True))
        res_str = self.settings.gfx.get("resolution", "1280x720")
        mode = self.settings.gfx.get("display_mode", "borderless")
        if mode not in DISPLAY_MODE_ORDER:
            mode = "borderless"
        # Refresh desktop size unless we are currently in exclusive fullscreen
        if getattr(self, "_applied_display_mode", "") != "fullscreen":
            detected = self._detect_desktop_size()
            if detected and detected[0] >= 640 and detected[1] >= 360:
                self._desktop_size = detected
        desktop = self._get_desktop_size()
        # Honor chosen resolution in ALL modes as internal render resolution (clamped to desktop if larger).
        render_size = self._parse_resolution(res_str, clamp=True)
        if mode == "fullscreen":
            flags = getattr(pygame, "FULLSCREEN", 0)
            size = desktop
            # Prefer exact hardware mode for Exclusive Fullscreen when driver supports it
            if res_str != "native":
                try:
                    list_modes = getattr(pygame.display, "list_modes", None)
                    supported = list_modes(0, flags) if callable(list_modes) else []
                    if supported == -1 or (isinstance(supported, (list, tuple)) and tuple(render_size) in supported):
                        size = render_size
                except Exception:
                    size = desktop
        elif mode == "borderless":
            size = desktop
            flags = getattr(pygame, "NOFRAME", 0)
        else:
            size = render_size
            flags = getattr(pygame, "RESIZABLE", 0)
        requested_mode = mode
        fell_back = False
        disp = None
        try:
            disp = pygame.display.set_mode(size, flags, vsync=1 if vsync else 0)
        except Exception:
            try:
                disp = pygame.display.set_mode(size, flags)
            except Exception:
                # If exclusive fullscreen rejected the target mode, retry with desktop size before falling back
                if requested_mode == "fullscreen" and size != desktop:
                    try:
                        disp = pygame.display.set_mode(desktop, flags, vsync=1 if vsync else 0)
                    except Exception:
                        try:
                            disp = pygame.display.set_mode(desktop, flags)
                        except Exception:
                            disp = None
                if disp is None:
                    # Fallback to safe Windowed 1280x720 if driver rejects requested mode/size
                    fb_flags = getattr(pygame, "RESIZABLE", 0)
                    fell_back = True
                    mode = "windowed"
                    self.settings.set_gfx("display_mode", "windowed")
                    self._res_clamped = False
                    try:
                        disp = pygame.display.set_mode((SCREEN_W, SCREEN_H), fb_flags)
                    except Exception:
                        try:
                            disp = pygame.display.set_mode((SCREEN_W, SCREEN_H))
                        except Exception:
                            disp = None
        if disp is not None:
            self._display = disp
            try:
                dw, dh = disp.get_size()
                actual = (int(dw), int(dh))
            except Exception:
                actual = (SCREEN_W, SCREEN_H) if fell_back else size
        else:
            self._display = self.screen
            actual = (SCREEN_W, SCREEN_H) if fell_back else size
        vw, vh = self._compute_viewport_size(actual)
        self._sync_viewport_surface(vw, vh)
        if disp is None:
            self._display = self.screen
        self._update_viewport(actual[0], actual[1])
        self._scale_buf = None
        self._scale_buf_key = None
        self._render_buf = None
        self._render_buf_key = None
        self._cursor_visible = None
        if getattr(self, "lighting", None) is not None:
            try:
                self.lighting.reset_caches()
            except Exception:
                pass
        self._applied_resolution = res_str
        self._applied_display_mode = mode
        self._applied_vsync = vsync
        self._vsync_applied = vsync
        self._applied_size = actual
        self._applied_render_size = (SCREEN_W, SCREEN_H) if fell_back else render_size
        # Keep camera viewport locked & snapped to player/title so switching modes never drifts
        if getattr(self, "camera", None) is not None:
            self.camera.set_viewport(self.view_w, self.view_h)
            if getattr(self, "player", None) is not None and getattr(self, "state", "title") not in MENU_BG_STATES:
                self.camera.update(self.player.x, self.player.y, getattr(self, "world", None), 0.0, snap=True)
            elif getattr(self, "state", "title") in MENU_BG_STATES and hasattr(self, "_title_cam") and getattr(self, "world", None) is not None:
                try:
                    self._title_cam()
                except Exception:
                    pass
        if mode in ("windowed", "borderless"):
            self._pre_fs_mode = mode
        if fell_back:
            req_name = DISPLAY_MODE_NAMES.get(requested_mode, requested_mode.title())
            self._emit_display_notice(
                "%s unavailable - fallback to Windowed %dx%d." % (req_name, actual[0], actual[1]),
                (250, 198, 108), 3.4,
            )

    def _sync_audio_settings(self):
        au = self.settings.audio
        try:
            self.audio.set_volumes(master=float(au.get("master", 0.8)), sfx=float(au.get("sfx", 0.85)),
                                   ambient=float(au.get("ambient", 0.7)), muted=bool(au.get("muted", False)))
        except Exception:
            pass

    def _sync_camera_shake(self):
        try:
            sh_on = bool(self.settings.gfx.get("screen_shake_on", True))
            sh_val = max(0.0, min(1.0, float(self.settings.gfx.get("screen_shake", 1.0))))
            self.camera.shake_scale = sh_val if sh_on else 0.0
            if not sh_on or sh_val <= 0.0:
                self.camera.stop_shake()
        except Exception:
            self.camera.shake_scale = 0.0
            if hasattr(self.camera, "stop_shake"):
                self.camera.stop_shake()
        try:
            self.camera.lookahead_enabled = bool(self.settings.gfx.get("camera_lookahead", True))
        except Exception:
            self.camera.lookahead_enabled = True

    def _text_scale_mult(self):
        try:
            key = self.settings.gfx.get("ui_text_scale", "standard")
            return float(TEXT_SCALE_MULT.get(key, 1.0))
        except Exception:
            return 1.0

    def _trigger_test_shake(self, amount=10.0):
        self._sync_camera_shake()
        if getattr(self.camera, "shake_scale", 0.0) > 0.0:
            self.camera.shake(amount)

    def _settings_changed(self, save=True):
        self._sync_audio_settings()
        self._sync_camera_shake()
        tex_changed = set_texture_options(self.settings.gfx.get("texture_quality", "high"),
                                          self.settings.gfx.get("ground_details", True))
        if tex_changed:
            if getattr(self, "world", None) is not None:
                self.world.rebake_chunks()
            if getattr(self, "mirewood_world", None) is not None:
                self.mirewood_world.rebake_chunks()
            if getattr(self, "highland_world", None) is not None:
                self.highland_world.rebake_chunks()
            if hasattr(self, "notify") and getattr(self, "state", "title") in ("play", "pause", "title"):
                tq = str(self.settings.gfx.get("texture_quality", "high")).capitalize()
                gd = "On" if self.settings.gfx.get("ground_details", True) else "Off"
                self.notify("Texture Quality: %s (Details: %s)" % (tq, gd), (190, 232, 224))
        if save:
            self.settings.save()

    def open_settings(self):
        if getattr(self, "settings_open", False):
            return False
        if self.state not in ("title", "play", "pause"):
            return False
        self.settings_open = True
        self.settings_drag = None
        self.menu_hover = ""
        self.ui_hot = {}
        self.sfx("open")
        return True

    def close_settings(self):
        if not getattr(self, "settings_open", False):
            return False
        self.settings_open = False
        self.settings_drag = None
        self.ui_hot = {}
        self.menu_hover = ""
        self.settings.save()
        self.sfx("ui_back")
        return True

    def toggle_mute(self):
        new = not bool(self.settings.audio.get("muted", False))
        self.settings.audio["muted"] = new
        self._settings_changed(save=True)
        if not new:
            self.audio.play("ui_select", 0.7)
        if self.state == "play" and not self.settings_open:
            self.notify("Audio muted." if new else "Audio restored.",
                        (190, 200, 220) if new else (150, 230, 190))
        return new

    def _settings_slider_value(self, key, pos):
        r = self.ui_hot.get(key)
        if r is None or r.w <= 0:
            return None
        fx = (float(pos[0]) - r.x) / float(r.w)
        fx = 0.0 if fx < 0.0 else (1.0 if fx > 1.0 else fx)
        if key == "gfx_lighting_intensity":
            return max(0.5, min(1.5, round((0.5 + fx) * 20.0) / 20.0))
        if key == "gfx_screen_shake":
            return round(fx * 50.0) / 50.0
        return round(fx * 100.0) / 100.0

    def _settings_drag_to(self, pos, save=True):
        key = self.settings_drag
        if key not in SETTINGS_SLIDERS:
            return False
        v = self._settings_slider_value(key, pos)
        if v is None:
            return False
        if key == "gfx_lighting_intensity":
            changed = self.settings.set_gfx("lighting_intensity", v)
        elif key == "gfx_screen_shake":
            changed = self.settings.set_gfx("screen_shake", v)
        elif key == "audio_master":
            changed = self.settings.set_audio("master", v)
        elif key == "audio_sfx":
            changed = self.settings.set_audio("sfx", v)
        else:
            changed = self.settings.set_audio("ambient", v)
        if changed:
            self._settings_changed(save=save)
        return changed

    def _settings_mouse_down(self, pos, button=1):
        hot = self._click_hot(pos)
        if hot is None:
            return False
        if hot in SETTINGS_SLIDERS:
            if hot == "gfx_screen_shake" and not bool(self.settings.gfx.get("screen_shake_on", True)):
                self.sfx("ui_deny")
                return True
            self.settings_drag = hot
            self._settings_drag_to(pos, save=True)
        else:
            self.on_hot(hot)
        return True

    def _settings_hot(self, key):
        if key == "settings_close":
            self.close_settings()
            return
        if key in ("settings_tab_display", "settings_tab_graphics", "settings_tab_audio", "settings_tab_gameplay"):
            tab = key[len("settings_tab_"):]
            if self.settings_tab != tab:
                self.settings_tab = tab
                self.sfx("ui_move")
            return
        if key == "settings_tab_toggle":
            order = ("display", "graphics", "audio", "gameplay")
            i = order.index(self.settings_tab) if self.settings_tab in order else 0
            self.settings_tab = order[(i + 1) % len(order)]
            self.sfx("ui_move")
            return
        if key == "display_apply":
            old_res = getattr(self, "_applied_resolution", self.settings.gfx.get("resolution", "1280x720"))
            old_mode = getattr(self, "_applied_display_mode", self.settings.gfx.get("display_mode", "borderless"))
            old_vs = bool(getattr(self, "_applied_vsync", self.settings.gfx.get("vsync", True)))
            new_res = self.settings.gfx.get("resolution", "1280x720")
            new_mode = self.settings.gfx.get("display_mode", "borderless")
            new_vs = bool(self.settings.gfx.get("vsync", True))
            is_pending, _ = self.display_pending()
            print("[DISPLAY APPLY & RESTART] %s -> %s, mode: %s -> %s, vsync: %s -> %s (pending=%s)" % (
                old_res, new_res, old_mode, new_mode, old_vs, new_vs, is_pending))
            # Persist settings atomically first
            self.settings.save()
            resume_save = False
            if getattr(self, "state", "title") in ("play", "pause", "dialogue", "inventory", "shop", "blacksmith", "travel", "levelup"):
                try:
                    self.save_game()
                    resume_save = True
                except Exception:
                    resume_save = False
            self.sfx("ui_select")
            self.notify("Đang lưu & khởi động lại game...", (250, 214, 128), 1.5)
            self._restart_requested = True
            self._restart_resume_save = resume_save
            self._quit = True
            return
        if key == "display_revert":
            is_pending, _ = self.display_pending()
            if not is_pending:
                return
            ap_res = getattr(self, "_applied_resolution", "1280x720")
            ap_mode = getattr(self, "_applied_display_mode", "borderless")
            ap_vs = bool(getattr(self, "_applied_vsync", True))
            self.settings.set_gfx("resolution", ap_res)
            self.settings.set_gfx("display_mode", ap_mode)
            self.settings.set_gfx("vsync", ap_vs)
            self.settings.save()
            self.sfx("ui_move")
            mlab = DISPLAY_MODE_NAMES.get(ap_mode, ap_mode.title())
            print("[DISPLAY REVERT] reverted to %s, mode: %s, vsync: %s" % (ap_res, ap_mode, ap_vs))
            self.notify("Đã huỷ thay đổi: %s · %s" % (ap_res, mlab), (200, 214, 236), 2.0)
            return
        if key == "gfx_resolution":
            cur = self.settings.gfx.get("resolution", "1280x720")
            i = RESOLUTION_ORDER.index(cur) if cur in RESOLUTION_ORDER else 1
            nxt = RESOLUTION_ORDER[(i + 1) % len(RESOLUTION_ORDER)]
            self.settings.set_gfx("resolution", nxt)
            self._settings_changed(save=True)
            self.sfx("ui_move")
            return
        if key == "gfx_display_mode":
            cur = self.settings.gfx.get("display_mode", "borderless")
            i = DISPLAY_MODE_ORDER.index(cur) if cur in DISPLAY_MODE_ORDER else 0
            nxt = DISPLAY_MODE_ORDER[(i + 1) % len(DISPLAY_MODE_ORDER)]
            self.settings.set_gfx("display_mode", nxt)
            self._settings_changed(save=True)
            self.sfx("ui_move")
            return
        if key == "gfx_scale_filter":
            cur = self.settings.gfx.get("scale_filter", "crisp")
            i = SCALE_FILTER_ORDER.index(cur) if cur in SCALE_FILTER_ORDER else 0
            nxt = SCALE_FILTER_ORDER[(i + 1) % len(SCALE_FILTER_ORDER)]
            self.settings.set_gfx("scale_filter", nxt)
            self._settings_changed(save=True)
            self.sfx("ui_move")
            return
        if key == "gfx_ui_scale":
            cur = float(self.settings.gfx.get("ui_scale", 1.0))
            i = UI_SCALE_ORDER.index(cur) if cur in UI_SCALE_ORDER else 1
            nxt = UI_SCALE_ORDER[(i + 1) % len(UI_SCALE_ORDER)]
            self.settings.set_gfx("ui_scale", nxt)
            self._settings_changed(save=True)
            self.sfx("ui_move")
            return
        if key == "gfx_ui_text_scale":
            cur = self.settings.gfx.get("ui_text_scale", "standard")
            i = TEXT_SCALE_ORDER.index(cur) if cur in TEXT_SCALE_ORDER else 1
            nxt = TEXT_SCALE_ORDER[(i + 1) % len(TEXT_SCALE_ORDER)]
            self.settings.set_gfx("ui_text_scale", nxt)
            self._settings_changed(save=True)
            self.sfx("ui_move")
            return
        if key == "gfx_texture_quality":
            cur = self.settings.gfx.get("texture_quality", "high")
            i = TEXTURE_ORDER.index(cur) if cur in TEXTURE_ORDER else 2
            nxt = TEXTURE_ORDER[(i + 1) % len(TEXTURE_ORDER)]
            self.settings.set_gfx("texture_quality", nxt)
            # Auto-sync Ground Details with texture tier (user can still override individually)
            self.settings.gfx["ground_details"] = (nxt == "high")
            self._settings_changed(save=True)
            self.sfx("ui_move")
            return
        if key == "gfx_cursor_color":
            cur = self.settings.gfx.get("cursor_color", "ivory")
            i = CURSOR_COLOR_ORDER.index(cur) if cur in CURSOR_COLOR_ORDER else 0
            self.settings.set_gfx("cursor_color", CURSOR_COLOR_ORDER[(i + 1) % len(CURSOR_COLOR_ORDER)])
            self._settings_changed(save=True)
            self.sfx("ui_move")
            return
        if key == "gfx_cursor_size":
            cur = self.settings.gfx.get("cursor_size", "standard")
            i = CURSOR_SIZE_ORDER.index(cur) if cur in CURSOR_SIZE_ORDER else 1
            self.settings.set_gfx("cursor_size", CURSOR_SIZE_ORDER[(i + 1) % len(CURSOR_SIZE_ORDER)])
            self._settings_changed(save=True)
            self.sfx("ui_move")
            return
        if key == "gfx_language":
            cur = self.settings.gfx.get("language", "en")
            i = LANG_ORDER.index(cur) if cur in LANG_ORDER else 0
            nxt = LANG_ORDER[(i + 1) % len(LANG_ORDER)]
            self.settings.set_gfx("language", nxt)
            self._settings_changed(save=True)
            self.sfx("ui_move")
            self.notify("Language: %s" % LANG_NAMES[nxt], (210, 232, 255))
            return
        if key == "settings_reset":
            self.settings.reset()
            self._settings_changed(save=True)
            self.sfx("ui_select")
            return
        if key.startswith("preset_"):
            name = key[len("preset_"):]
            if self.settings.apply_preset(name):
                self._settings_changed(save=True)
                self.sfx("ui_select")
            else:
                self.sfx("ui_deny")
            return
        if key == "audio_mute":
            self.settings.set_audio("muted", not bool(self.settings.audio.get("muted", False)))
            self._settings_changed(save=True)
            self.sfx("ui_select")
            return
        if key == "gfx_lighting":
            cur = self.settings.gfx.get("lighting", "soft")
            i = LIGHTING_ORDER.index(cur) if cur in LIGHTING_ORDER else 2
            nxt = LIGHTING_ORDER[(i + 1) % len(LIGHTING_ORDER)]
            self.settings.set_gfx("lighting", nxt)
            self._settings_changed(save=True)
            self.sfx("ui_move")
            return
        if key == "gfx_particle_density":
            cur = self.settings.gfx.get("particle_density", 1.0)
            try:
                i = PARTICLE_STEPS.index(cur)
            except ValueError:
                i = 2
            nxt = PARTICLE_STEPS[(i + 1) % len(PARTICLE_STEPS)]
            self.settings.set_gfx("particle_density", nxt)
            self._settings_changed(save=True)
            self.sfx("ui_move")
            return
        if key == "gfx_screen_shake":
            if not bool(self.settings.gfx.get("screen_shake_on", True)):
                self.sfx("ui_deny")
                return
            steps = (0.0, 0.25, 0.5, 0.75, 1.0)
            cur = float(self.settings.gfx.get("screen_shake", 1.0))
            nxt = steps[0]
            for v in steps:
                if v > cur + 0.06:
                    nxt = v
                    break
            self.settings.set_gfx("screen_shake", nxt)
            self._settings_changed(save=True)
            self._trigger_test_shake(10.0)
            self.sfx("ui_move")
            return
        if key.startswith("gfx_"):
            k = key[4:]
            if k in GFX_TOGGLES:
                if self.settings.toggle_gfx(k):
                    self._settings_changed(save=True)
                    self.sfx("ui_move")
                else:
                    self.sfx("ui_deny")
            return

    # ---------------------------------------------------------------- setup / pools
    def _reset_pools(self):
        self.particles = Pool(Particle, 420)
        self.texts = Pool(DamageNumber, 90)
        self.slashes = Pool(SlashArc, 44)
        self.rings = Pool(RingFX, 64)
        self.afterimages = Pool(AfterImage, 48)
        self.projectiles = Pool(Projectile, 150)
        self.drops = Pool(Drop, 130)
        self.pickups = self.drops
        self.items = self.drops

    def _enter_title(self):
        self._title_t = 0.0
        self.state = "title"
        self.main_menu_index = 0
        self.menu_index = 0
        self.menu_hover = ""
        self.ui_hot = {}
        self.settings_open = False
        self.settings_drag = None
        self.slots_confirm = None
        self.slots_scroll = 0
        if hasattr(self, "ui_anim"):
            self.ui_anim.clear()
        if hasattr(self, "ui_gold_fx"):
            self.ui_gold_fx.clear()
        self._smith_confirm = None
        self.ui_cooldown = 0.0
        self.world.update_canopy_fade(None, None, 1.0)
        self.dialogue = None
        self._dialogue_on_close = None
        self.perk_choices = []
        self._pending_perks = 0
        self.frost_bg = None
        self.prompt_text = None
        self.prompt_obj = None
        self._inv_sel = None
        self.training_active = False
        self.training_enemy = None
        self.toasts = []
        self.player = None
        self.enemies = []
        self.npcs = []
        self.companions = []
        self.boss = None
        self.diff_sel = DIFF_ORDER.index(self.diff) if self.diff in DIFF_ORDER else 1
        self.audio.stop()
        self._refresh_save_meta()
        self._title_cam()

    def _title_cam(self):
        vw = float(getattr(self.camera, "view_w", self.view_w))
        vh = float(getattr(self.camera, "view_h", self.view_h))
        cx = self.world.player_start[0] - vw * 0.5 + math.sin(self._title_t * 0.1) * 170.0
        cy = self.world.player_start[1] - vh * 0.5 + 34.0 + math.sin(self._title_t * 0.063 + 1.0) * 46.0
        self.camera.x, self.camera.y = self.camera._clamp(cx, cy)
        if not (self.settings_open and self.camera.shake_scale > 0.0 and self.camera._shake > 0.0):
            self.camera.stop_shake()

    def _reset_run(self, cls, diff_key, flags=None, relics=None, defeated=None, wson=None, discovered=None):
        self.diff = diff_key
        self.difficulty = DIFFICULTY[diff_key]
        self.class_sel = int(cls) % 3
        self.diff_sel = DIFF_ORDER.index(diff_key)
        self.flags = dict(flags) if flags else {}
        self.relics = set(relics) if relics else set()
        self.defeated = set(defeated) if defeated else set()
        self.discovered = set(discovered) if discovered else set()
        self.waystones_unlocked = set(wson) if wson else {"village"}
        self.kills = 0
        self.opened = set()
        self.toasts = []
        self.dialogue = None
        self._dialogue_on_close = None
        self.perk_choices = []
        self._pending_perks = 0
        self.boss = None
        self.ending_t = 0.0
        self.death_t = 0.0
        self.prompt_text = None
        self._inv_sel = None
        self._hitstop = 0.0
        self._slow_t = 0.0
        self._slow_scale = 1.0
        self._reset_pools()
        px, py = self.world.player_start
        self.player = Player(self, self.class_sel, px, py)
        self._spawn_entities()
        self._sync_world_from_state()
        self.zone = self.world.zone_at(px, py - 6.0)
        self.zone_name = ZONE_NAMES.get(self.zone, "")
        self.zone_banner_t = 2.6
        self._reset_fog_maps()
        self._update_fog_of_war(force=True)
        self.camera.update(px, py, self.world, 0.0, snap=True)
        self.ui_hot = {}
        self.frost_bg = None
        self.menu_index = 0
        self.menu_hover = ""

    def _spawn_entities(self):
        self.enemies = []
        for spec in self.world.enemy_spawns:
            if spec["id"] in self.defeated:
                continue
            self.enemies.append(make_enemy(spec, self.difficulty, self))
        for key, spec in self.world.boss_spawns.items():
            if spec["id"] in self.defeated:
                continue
            self.enemies.append(make_enemy(spec, self.difficulty, self))
        self.npcs = []
        self.companions = []
        for spec in self.world.npc_spawns:
            if spec.get("role") == "companion":
                self.companions.append(Companion(spec))
            else:
                self.npcs.append(NPC(spec))
        self.waystones = [Waystone(s) for s in self.world.waystones]
        self.campfires = [Campfire(s) for s in self.world.campfires]
        self.shrines = [Shrine(s) for s in self.world.shrines]
        self.chests = [Chest(s) for s in self.world.chests]
        self.relic_pedestals = [RelicPedestal(s) for s in self.world.relics.values()]
        self.lore_steles = [LoreStele(s) for s in getattr(self.world, 'lore_steles', ())]
        self.gates = [Gate(s) for s in self.world.gates]

    def _sync_world_from_state(self):
        for ws in self.waystones:
            ws.unlocked = ws.id in self.waystones_unlocked
            ws.variant = 1 if ws.unlocked else 0
        for sh in self.shrines:
            if self.flags.get("shrine_" + sh.id):
                sh.used = True
                sh.used_t = 2.0
                sh.variant = 1
        for ch in self.chests:
            if self.flags.get("chest_" + ch.id):
                ch.opened = True
                ch.variant = 1
        for rp in self.relic_pedestals:
            if rp.relic_key in self.relics or self.flags.get("relic_" + rp.relic_key):
                self.flags["relic_" + rp.relic_key] = True
                rp.taken = True
                rp.active = False
                rp.variant = 1 if rp.kind == "chest" else 0
        if len(self.relics) >= 3:
            self.flags["gate_open"] = True
        gate_open = bool(self.flags.get("gate_open"))
        for g in self.gates:
            if getattr(g, "training", False):
                g.opened = not bool(getattr(self, "training_active", False))
                g.locked = bool(getattr(self, "training_active", False))
            else:
                g.opened = gate_open
        if self.flags.get("companion_joined"):
            for c in self.companions:
                c.joined = True

    def _get_loading_screen(self):
        ls = getattr(self, "_loading_screen", None)
        if ls is not None:
            return ls
        try:
            import ui as _ui
            ls = _ui.LoadingScreen()
            self._loading_screen = ls
        except Exception:
            ls = None
        return ls

    def cancel_loading(self):
        self.loading = None
        ls = getattr(self, "_loading_screen", None)
        if ls is not None:
            ls.cancel()

    def _boot_cpu_worker(self, progress_q, audio_rate):
        """CPU-only background loader (daemon thread). Never creates pygame.Surface/Sound."""
        try:
            progress_q.put(("progress", (0.10, "settings")))
            settings_data = None
            try:
                if os.path.exists(SETTINGS_PATH):
                    with open(SETTINGS_PATH, "r", encoding="utf-8") as fh:
                        settings_data = json.load(fh)
            except Exception:
                settings_data = None

            progress_q.put(("progress", (0.20, "world")))
            world = WorldMap(defer_bake=True)

            progress_q.put(("progress", (0.50, "index")))
            water_points = []
            water_chunks = {}
            _mw, _mh = world_map_size(world)
            for ty in range(_mh):
                for tx in range(_mw):
                    wk = world.tile(tx, ty)
                    if wk in WATER_TILES:
                        water_points.append((tx * TILE + TILE * 0.5, ty * TILE + TILE * 0.5))
                        water_chunks.setdefault((tx // 10, ty // 10), []).append((tx, ty, wk))

            fire_points = []
            for p in world.props:
                li = p.light
                if li and li[1][0] > 190 and li[1][2] < 150:
                    fire_points.append((p.x, p.y - 20.0))
            for cf in world.campfires:
                fire_points.append((cf["tx"] * TILE, cf["ty"] * TILE - 14.0))

            progress_q.put(("progress", (0.62, "audio")))
            bank = None
            try:
                bank = _SYNTH_CACHE.get(audio_rate)
                if bank is None:
                    bank = _synth_bank(audio_rate)
            except Exception:
                bank = None

            progress_q.put(("done", {
                "settings_data": settings_data,
                "world": world,
                "water_points": water_points,
                "water_chunks": water_chunks,
                "fire_points": fire_points,
                "audio_bank": bank,
            }))
        except Exception as exc:
            progress_q.put(("error", exc))

    def run_boot_loader(self, loading_screen=None, min_duration=1.0, fps=60):
        """Run threaded CPU loading + main-thread batched Surface/Sound creation smoothly.

        Always pumps pygame events every frame (16-33ms) so Windows never shows a busy
        cursor or 'Not Responding', and cross-fades cleanly into the Main Menu on finish.
        """
        import queue
        import threading
        import traceback as _tb

        ls = loading_screen if loading_screen is not None else self._get_loading_screen()
        self._loading_screen = ls
        vi = self._is_vi() if hasattr(self, "_is_vi") else False
        title = "MEMORIAS"
        subtitle = "Tiếng vọng của Vua Rỗng" if vi else "Echoes of the Hollow King"
        disp = self._display if self._display is not None else self.screen
        if ls is not None:
            ls.start(title=title, subtitle=subtitle, dur=min_duration, kind="boot", vi=vi, indeterminate=True)
            ls.set_progress(0.05, "boot")
            try:
                pygame.event.pump()
            except Exception:
                pass
            ls.draw(disp, vi=vi)
            try:
                pygame.display.flip()
            except Exception:
                pass

        audio_rate = getattr(self.audio, "rate", _AUDIO_RATE)
        use_thread = not _IS_ANDROID
        progress_q = queue.Queue() if use_thread else None
        worker = None
        android_step = 0
        if use_thread:
            worker = threading.Thread(target=self._boot_cpu_worker, args=(progress_q, audio_rate), daemon=True)
            worker.start()
        else:
            # Main-thread step-by-step boot on Android avoids SDL2/Pygame thread deadlocks
            self._android_audio_lazy_started = False
            self._android_audio_lazy_done = False

        cpu_done = False
        cpu_payload = None
        props_done = False
        chunks_done = False
        sounds_done = False
        finalized = False
        target_fps = max(30, min(60, int(fps)))
        clk = self.clock if self.clock is not None else pygame.time.Clock()

        while True:
            raw_dt = clk.tick(target_fps) / 1000.0
            dt = max(0.001, min(raw_dt, 0.033))
            try:
                pygame.event.pump()
            except Exception:
                pass
            for ev in pygame.event.get():
                if ev.type == pygame.QUIT:
                    self._quit = True
                    if ls is not None:
                        ls.cancel()
                    return False
                if ls is not None and ls.is_active:
                    ls.handle_event(ev)

            # Step-by-step main-thread loading on Android (no background thread)
            if not use_thread and not cpu_done:
                if android_step == 0:
                    if ls is not None:
                        ls.set_progress(0.18, "world")
                    android_step = 1
                elif android_step == 1:
                    try:
                        _w_obj = WorldMap(defer_bake=True)
                    except Exception as exc:
                        self._boot_error = exc
                        _w_obj = None
                    cpu_payload = {"world": _w_obj, "water_points": [], "water_chunks": {}, "fire_points": [], "audio_bank": None}
                    if ls is not None:
                        ls.set_progress(0.50, "index")
                    android_step = 2
                elif android_step == 2:
                    _w_obj = cpu_payload.get("world") if cpu_payload else None
                    if _w_obj is not None:
                        _water_pts = []
                        _water_ch = {}
                        _mw, _mh = world_map_size(_w_obj)
                        for _ty in range(_mh):
                            for _tx in range(_mw):
                                _wk = _w_obj.tile(_tx, _ty)
                                if _wk in WATER_TILES:
                                    _water_pts.append((_tx * TILE + TILE * 0.5, _ty * TILE + TILE * 0.5))
                                    _water_ch.setdefault((_tx // 10, _ty // 10), []).append((_tx, _ty, _wk))
                        _fire_pts = []
                        for _pr in _w_obj.props:
                            _li = _pr.light
                            if _li and _li[1][0] > 190 and _li[1][2] < 150:
                                _fire_pts.append((_pr.x, _pr.y - 20.0))
                        for _cf in _w_obj.campfires:
                            _fire_pts.append((_cf["tx"] * TILE, _cf["ty"] * TILE - 14.0))
                        cpu_payload["water_points"] = _water_pts
                        cpu_payload["water_chunks"] = _water_ch
                        cpu_payload["fire_points"] = _fire_pts
                    if ls is not None:
                        ls.set_progress(0.65, "props")
                    cpu_done = True
                    # Lazy-load audio after entering menu on Android so boot is fast & never hangs
                    sounds_done = True
            elif use_thread:
                # Drain non-blocking queue messages from worker thread (PC)
                while True:
                    try:
                        msg_kind, msg_val = progress_q.get_nowait()
                    except queue.Empty:
                        break
                    if msg_kind == "progress":
                        if ls is not None and isinstance(msg_val, tuple) and len(msg_val) >= 1:
                            ls.set_progress(msg_val[0], msg_val[1] if len(msg_val) > 1 else "")
                    elif msg_kind == "done":
                        cpu_payload = msg_val
                        cpu_done = True
                    elif msg_kind == "error":
                        self._boot_error = msg_val
                        try:
                            print("Memorias boot worker error:")
                            _tb.print_exception(type(msg_val), msg_val, msg_val.__traceback__)
                        except Exception:
                            pass
                        cpu_done = True
                        cpu_payload = None

            # Main-thread micro-batches (<= 16ms combined budget per frame)
            if cpu_done and not finalized:
                if cpu_payload is not None and self.world is None:
                    self.world = cpu_payload.get("world")
                    self._citadel_world = self.world
                    if self.camera is not None:
                        self.camera.world = self.world
                    self._water_points = cpu_payload.get("water_points", [])
                    self._water_chunks = cpu_payload.get("water_chunks", {})
                    self._fire_points = cpu_payload.get("fire_points", [])
                    if self.audio is not None:
                        self.audio.prepare_sound_queue(cpu_payload.get("audio_bank"))
                elif self.world is None:
                    # Fallback on worker failure so game never hangs indefinitely
                    try:
                        self.world = WorldMap(defer_bake=True)
                        self._citadel_world = self.world
                        if self.camera is not None:
                            self.camera.world = self.world
                    except Exception:
                        pass
                    props_done = True
                    chunks_done = True
                    sounds_done = True

                # Step 1: finalize prop Surface sizes on main thread
                if not props_done and self.world is not None:
                    _p_items = 64 if _IS_ANDROID else 28
                    _p_budget = 28.0 if _IS_ANDROID else 8.0
                    props_done = self.world.finalize_prop_sizes_batch(max_items=_p_items, budget_ms=_p_budget)
                    if ls is not None:
                        ls.set_progress(0.70, "props")
                # Step 2: bake world chunks on main thread
                elif not chunks_done and self.world is not None:
                    _c_items = 6 if _IS_ANDROID else 3
                    _c_budget = 30.0 if _IS_ANDROID else 10.0
                    chunks_done = self.world.bake_chunk_batch(max_chunks=_c_items, budget_ms=_c_budget)
                    if ls is not None:
                        total = max(1, getattr(self.world, "_bake_total", 1))
                        rem = len(getattr(self.world, "_bake_queue", ()))
                        frac = 1.0 - (rem / float(total))
                        ls.set_progress(0.72 + 0.20 * frac, "chunks")
                # Step 3: create pygame.mixer.Sound objects on main thread
                elif not sounds_done and self.audio is not None:
                    sounds_done = self.audio.build_sounds_batch(max_items=6, budget_ms=8.0)
                    if ls is not None:
                        ls.set_progress(0.95, "sounds")
                else:
                    # All main-thread batches complete -> enter Main Menu behind LoadingScreen!
                    if self.world is not None:
                        self._enter_title()
                    self._boot_ready = True
                    finalized = True
                    if ls is not None:
                        ls.finish()
                    else:
                        break

            # Update & draw LoadingScreen (and cross-fade over live Main Menu during fade-out)
            if ls is not None:
                ls.update(dt)
                if not ls.is_active:
                    break
                if finalized and getattr(ls, "_fade_out_t", 0.0) > 0.0 and self.world is not None:
                    self._title_t += dt
                    self._title_cam()
                    saved_loading = self.loading
                    self.loading = None
                    self.draw()
                    self.loading = saved_loading
                    ls.draw(self._display if self._display is not None else self.screen, vi=vi)
                else:
                    disp = self._display if self._display is not None else self.screen
                    ls.draw(disp, vi=vi)
                try:
                    pygame.display.flip()
                except Exception:
                    pass
            elif finalized:
                break

        if worker is not None:
            worker.join(timeout=0.3)
        self.loading = None
        return bool(self._boot_ready)

    def start_loading(self, title, subtitle="", dur=1.1, kind="default"):
        vi = self._is_vi() if hasattr(self, "_is_vi") else False
        eff_dur = max(0.85, min(1.2, float(dur) if dur is not None else 1.0))
        self.loading = {
            "title": str(title),
            "subtitle": str(subtitle),
            "t": 0.0,
            "dur": eff_dur,
            "kind": str(kind),
        }
        ls = self._get_loading_screen()
        if ls is not None:
            ls.start(title=title, subtitle=subtitle, dur=eff_dur, kind=kind, vi=vi)

    def _adjacent_zones(self, zone):
        mid = getattr(self, "map_id", "citadel")
        if mid == "mirewood":
            adj = {
                Z_VILLAGE: {Z_VILLAGE, Z_FOREST},
                Z_FOREST: {Z_FOREST, Z_VILLAGE, Z_COURTYARD, Z_SECRET, Z_SANCTUARY},
                Z_COURTYARD: {Z_COURTYARD, Z_FOREST, Z_SANCTUARY},
                Z_SECRET: {Z_SECRET, Z_FOREST},
                Z_SANCTUARY: {Z_SANCTUARY, Z_FOREST, Z_COURTYARD},
            }
        elif mid == "maniac":
            adj = {
                Z_VILLAGE: {Z_VILLAGE, Z_FOREST, Z_WILDS},
                Z_FOREST: {Z_FOREST, Z_VILLAGE, Z_CLOISTER, Z_WILDS},
                Z_CLOISTER: {Z_CLOISTER, Z_FOREST, Z_SANCTUARY, Z_WILDS},
                Z_SANCTUARY: {Z_SANCTUARY, Z_CLOISTER},
                Z_WILDS: {Z_WILDS, Z_VILLAGE, Z_FOREST, Z_CLOISTER},
            }
        else:
            adj = {
                Z_VILLAGE: {Z_VILLAGE, Z_FOREST, Z_RIVER, Z_WILDS},
                Z_FOREST: {Z_FOREST, Z_VILLAGE, Z_RIVER, Z_DEEPWOOD, Z_EAST_TOWN},
                Z_RIVER: {Z_RIVER, Z_VILLAGE, Z_FOREST, Z_WILDS, Z_COURTYARD, Z_CAVERN, Z_EAST_TOWN},
                Z_WILDS: {Z_WILDS, Z_VILLAGE, Z_RIVER, Z_COURTYARD, Z_SECRET},
                Z_COURTYARD: {Z_COURTYARD, Z_WILDS, Z_RIVER, Z_CLOISTER, Z_CAVERN, Z_SECRET},
                Z_CLOISTER: {Z_CLOISTER, Z_COURTYARD, Z_LIBRARY, Z_CAVERN},
                Z_LIBRARY: {Z_LIBRARY, Z_CLOISTER},
                Z_CAVERN: {Z_CAVERN, Z_RIVER, Z_COURTYARD, Z_CLOISTER, Z_SANCTUARY},
                Z_SECRET: {Z_SECRET, Z_WILDS, Z_COURTYARD},
                Z_SANCTUARY: {Z_SANCTUARY, Z_CAVERN},
                Z_DEEPWOOD: {Z_DEEPWOOD, Z_FOREST, Z_EAST_TOWN},
                Z_EAST_TOWN: {Z_EAST_TOWN, Z_FOREST, Z_DEEPWOOD, Z_RIVER},
            }
        return adj.get(zone, {zone})

    def respawn_zone_enemies(self, center_zone=None, x=None, y=None):
        if self.world is None:
            return 0
        if center_zone is None:
            if x is not None and y is not None:
                center_zone = self.world.zone_at(x, y)
            elif self.player is not None:
                center_zone = self.world.zone_at(self.player.x, self.player.y)
            else:
                center_zone = getattr(self, "zone", Z_VILLAGE)
        zones = self._adjacent_zones(center_zone)
        boss_ids = {spec.get("id") for spec in getattr(self.world, "boss_spawns", {}).values()}
        existing_by_id = {}
        for idx, e in enumerate(self.enemies):
            eid = getattr(e, "id", None)
            if eid is not None:
                existing_by_id[eid] = idx
        reset_count = 0
        for spec in getattr(self.world, "enemy_spawns", ()):
            if spec.get("zone") not in zones:
                continue
            eid = spec.get("id")
            if not eid or eid in boss_ids:
                continue
            # Keep defeated elites / mini-bosses / bosses dead
            if spec.get("elite") or spec.get("miniboss") or spec.get("boss"):
                continue
            self.defeated.discard(eid)
            fresh = make_enemy(spec, self.difficulty, self)
            if eid in existing_by_id:
                self.enemies[existing_by_id[eid]] = fresh
            else:
                self.enemies.append(fresh)
                existing_by_id[eid] = len(self.enemies) - 1
            reset_count += 1
        return reset_count

    def new_game(self, cls, difficulty):
        if isinstance(difficulty, str):
            diff_key = difficulty if difficulty in DIFFICULTY else "normal"
        else:
            diff_key = DIFF_ORDER[int(difficulty) % len(DIFF_ORDER)]
        self.training_active = False
        self.training_enemy = None
        if diff_key == "maniac":
            # Maniac Mode: dedicated realm, forced Knight silhouette with locked Blunt Sword, zero Q/E skills
            from maniac_world import ManiacWorld
            self.world = ManiacWorld()
            if hasattr(self, 'camera') and self.camera is not None:
                self.camera.world = self.world
            self.map_id = "maniac"
            self._reset_run(0, diff_key, wson={"ws_maniac_start"})
            if hasattr(self, "_rebuild_water_cache"):
                self._rebuild_water_cache()
            p = self.player
            p.attack_power = round(p.attack_power * 0.75, 1)
            p.weapon_name = "Blunt Sword"
            p.add_item("potion_hp", 2)
            p.add_item("potion_stamina", 1)
            self.time = 0.0
            self._title_t = 0.0
            self.settings_open = False
            self.settings_drag = None
            self.state = "play"
            self.audio.start_ambient()
            vi = self._is_vi()
            self.start_loading(
                "Bắt đầu Thử Thách Maniac" if vi else "Entering Maniac Trial",
                "Ashen Altar" if not vi else "Tế Đàn Tro Tàn",
                dur=1.25,
                kind="journey",
            )
            self.open_dialogue("Ash Herald", [
                "Welcome to the Maniac Trial. You carry only a Blunt Sword — no class switches, no Q/E skills.",
                "Every foe strikes with lethal x2+ force. Master timed RMB parries and Space dashes to slay Champion Gundyr, the Unbroken Judge.",
            ], portrait="east_elder")
            return True
        self.world = WorldMap()
        if hasattr(self, 'camera') and self.camera is not None:
            self.camera.world = self.world
        self.map_id = "citadel"
        self._reset_run(int(cls) % 3, diff_key)
        if hasattr(self, "_rebuild_water_cache"):
            self._rebuild_water_cache()
        self.time = 0.0
        self._title_t = 0.0
        p = self.player
        p.add_item("potion_hp", 2)
        p.add_item("potion_mp", 1)
        p.add_item("potion_stamina", 1)
        self.settings_open = False
        self.settings_drag = None
        self.state = "play"
        self.audio.start_ambient()
        vi = self._is_vi()
        self.start_loading(
            "Bắt đầu Hành Trình Mới" if vi else "Beginning a New Journey",
            ZONE_NAMES.get(self.zone, "Village Square"),
            dur=1.25,
            kind="journey",
        )
        self.open_dialogue("Elder Mara", [
            "Ari, wake up! The village waystone flared the moment you crossed the bridge. The Hollow King stirs in the Grand Sanctuary, and the citadel has begun to remember its dead.",
            "Three relics bind his gate: the Cinder in the Sunken Courtyard, the Thornheart in the Library of Thorns, and the Tideglass in the hidden grotto beneath the waterfall.",
            "If you want to practice controls safely, head south to Instructor Garrick's Training Camp. Beware — monsters now deal x2 damage!",
        ], portrait="elder")
        return True


    # ---------------------------------------------------------------- feedback
    def sfx(self, name, x=None, y=None, vol=1.0):
        v = float(vol)
        if x is not None and y is not None and self.player is not None:
            d = math.hypot(x - self.player.x, y - self.player.y)
            v *= max(0.12, 1.0 - d / 1100.0)
        self.audio.play(name, v)

    def notify(self, text, color=None):
        self.toasts.append({"text": str(text), "color": tuple(color) if color else (240, 240, 232), "t": 0.0, "life": 3.8})
        if len(self.toasts) > 5:
            del self.toasts[0:len(self.toasts) - 5]

    def _update_toasts(self, dt):
        if not self.toasts:
            return
        keep = []
        for t in self.toasts:
            t["t"] += dt
            if t["t"] < t["life"]:
                keep.append(t)
        self.toasts = keep

    def shake(self, amount):
        self.camera.shake(amount)

    def hitstop(self, t):
        self._hitstop = max(self._hitstop, float(t))

    def slowmo(self, t, scale=0.35):
        self._slow_t = max(self._slow_t, float(t))
        self._slow_scale = max(0.05, min(1.0, float(scale)))

    # ---------------------------------------------------------------- dialogue
    def open_dialogue(self, speaker, lines, portrait=None, on_close=None, portrait_meta=None):
        if self.state != "dialogue":
            self._dialogue_return = self.state if self.state in ("play", "dead", "victory") else "play"
        self.dialogue = {
            "speaker": str(speaker),
            "portrait": portrait,
            "portrait_meta": dict(portrait_meta) if isinstance(portrait_meta, dict) else None,
            "lines": [str(x) for x in lines],
            "i": 0,
        }
        self._dialogue_on_close = on_close
        self.state = "dialogue"
        self.ui_hot = {}
        self.menu_index = 0
        name = str(speaker)
        for n in list(self.npcs) + list(self.companions):
            n.dialogue_open = (n.name == name)
        self.sfx("open")

    def advance_dialogue(self):
        d = self.dialogue
        if d is None:
            if self.state == "dialogue":
                self.state = "play"
            return
        d["i"] += 1
        if d["i"] >= len(d["lines"]):
            self.close_dialogue()
        else:
            self.sfx("ui_move")

    def close_dialogue(self):
        cb = self._dialogue_on_close
        self.dialogue = None
        self._dialogue_on_close = None
        for n in list(self.npcs) + list(self.companions):
            n.dialogue_open = False
        if self.state == "dialogue":
            self.state = self._dialogue_return if self._dialogue_return in ("play", "dead", "victory") else "play"
        self.ui_hot = {}
        self.menu_index = 0
        if cb is not None:
            try:
                cb()
            except Exception:
                pass

    # ---------------------------------------------------------------- overlays
    def _capture_play_frame(self):
        try:
            if self.screen is not None:
                self._last_play_frame = self.screen.copy()
        except Exception:
            pass

    def _prepare_overlay(self):
        if self.state == "play":
            self._capture_play_frame()
        self.frost_bg = frost_surface(self.screen)
        self.ui_hot = {}
        self.menu_index = 0
        self.menu_hover = ""

    def open_save_slots(self, mode="load", return_state=None):
        mode = "save" if mode == "save" else "load"
        ret = return_state or self.state
        if self.state == "play":
            self._prepare_overlay()
        else:
            self.ui_hot = {}
            self.menu_hover = ""
        self.slots_mode = mode
        self.slots_return_state = ret
        self.slots_confirm = None
        self.slots_scroll = 0
        self.slots_selected = max(0, min(SAVE_SLOT_COUNT - 1, int(getattr(self, "active_slot", 1)) - 1))
        self._refresh_save_meta()
        self.state = "load_menu" if (mode == "load" and ret in ("title", "main_menu")) else "saves"
        self.sfx("open")

    def close_save_slots(self):
        if self.state not in ("saves", "load_menu"):
            return
        ret = getattr(self, "slots_return_state", "title") or "title"
        self.slots_confirm = None
        self.ui_hot = {}
        self.menu_hover = ""
        if ret == "play":
            self.state = "play"
            self.frost_bg = None
        elif ret == "pause":
            self.state = "pause"
        else:
            self.state = "title"
            self.frost_bg = None
        self.sfx("ui_back")

    def open_pause(self):
        if self.state != "play":
            return
        self._prepare_overlay()
        self.state = "pause"
        self.sfx("open")

    def open_inventory(self):
        if self.state != "play":
            return
        self._prepare_overlay()
        self.state = "inventory"
        self._inv_sel = None
        self.sfx("open")

    def unlock_elder_gate(self):
        """Open the Upper Bridge Gate after speaking with Elder Mara."""
        if self.flags.get("elder_gate_open"):
            return
        self.flags["elder_gate_open"] = True
        for g in getattr(self, "gates", ()):
            if getattr(g, "req", None) == "elder_mara" and not g.opened:
                g.open(self)
        self.sfx("gate")
        self.notify("Upper Bridge Gate unlocked! Cross east to the Sunken Courtyard.", (255, 224, 148))

    def trigger_ui_anim(self, key, kind="ok", dur=0.26):
        """Start a short UI feedback animation (scale pop / gold glow / red shake)."""
        self.ui_anim[key] = [kind, dur, dur]

    def open_shop(self):
        if self.state != "play":
            return
        self._prepare_overlay()
        self.state = "shop"
        self.ui_cooldown = 0.22
        self.ui_anim.clear()
        self.ui_gold_fx.clear()
        self.sfx("open")

    def open_blacksmith(self):
        if self.state != "play":
            return
        self._prepare_overlay()
        self.state = "blacksmith"
        self.ui_cooldown = 0.22
        self.ui_anim.clear()
        self._smith_confirm = None
        self.sfx("open")

    def open_travel(self, ws=None):
        if self.state != "play":
            return
        self._prepare_overlay()
        self.state = "travel"
        self.travel_from = ws
        self.sfx("open")

    def close_overlay(self):
        if self.state in ("pause", "inventory", "shop", "blacksmith", "travel"):
            self.state = "play"
            self.ui_hot = {}
            self.frost_bg = None
            self.ui_anim.clear()
            self.ui_gold_fx.clear()
            self._smith_confirm = None
            self.ui_cooldown = 0.0
            self.menu_index = 0
            self._inv_sel = None
            self.sfx("ui_back")

    def to_title(self):
        self._enter_title()

    def _interact_candidates(self):
        return self.npcs + self.companions + self.waystones + self.campfires + self.shrines + self.chests + self.relic_pedestals + getattr(self, 'lore_steles', [])

    def _find_prompt(self):
        p = self.player
        if p is None or not p.alive:
            return None, None
        best = None
        btxt = None
        bd = 1e18
        for obj in self._interact_candidates():
            try:
                txt = obj.prompt(self)
            except Exception:
                txt = None
            if not txt:
                continue
            d = math.hypot(p.x - obj.x, p.y - obj.y)
            if d < bd:
                bd = d
                best = obj
                btxt = txt
        if self.map_id == "citadel":
            mx, my = self._mire_portal_pos
            dp = math.hypot(p.x - mx, p.y - my)
            if dp <= 92.0 and dp < bd:
                if "hollow_king" in self.defeated:
                    return None, "[E] Enter Mirewood (Map 2)"
                return None, "[Locked] Defeat Vael, the Hollow King"
        elif self.map_id == "mirewood":
            mx, my = self._mire_return_pos
            dp = math.hypot(p.x - mx, p.y - my)
            if dp <= 92.0 and dp < bd:
                return None, "[F] Return to Grand Sanctuary"
        elif self.map_id == "maniac":
            mx, my = self._mire_return_pos
            dp = math.hypot(p.x - mx, p.y - my)
            if dp <= 92.0 and dp < bd:
                if "hollow_king" in self.defeated:
                    return None, "[F] Enter First Map (Citadel)"
                return None, "[Locked] Defeat the Hollow King"
        for e in self.enemies:
            if getattr(e, "is_boss", False) and getattr(e, "sealed", False) and getattr(e, "requires_interact", False):
                d = math.hypot(p.x - e.x, p.y - e.y)
                if d <= 115.0 and d < bd:
                    bd = d
                    best = e
                    btxt = f"[E] Awaken {getattr(e, 'boss_title', 'Boss')}"
        return best, btxt

    def _rebuild_water_cache(self):
        self._water_points = []
        self._water_chunks = {}
        _mw, _mh = world_map_size(self.world)
        for ty in range(_mh):
            for tx in range(_mw):
                wk = self.world.tile(tx, ty)
                if wk in WATER_TILES:
                    self._water_points.append((tx * TILE + TILE * 0.5, ty * TILE + TILE * 0.5))
                    self._water_chunks.setdefault((tx // 10, ty // 10), []).append((tx, ty, wk))

    # ---------------------------------------------------------------- fog of war
    def _fog_map_size(self, map_id=None):
        mid = map_id if map_id in FOG_MAP_IDS else getattr(self, "map_id", "citadel")
        if mid == "citadel":
            cit = getattr(self, "_citadel_world", None)
            if cit is not None:
                return world_map_size(cit)
            if getattr(self, "map_id", "citadel") == "citadel" and getattr(self, "world", None) is not None:
                return world_map_size(self.world)
            from world_map import CITADEL_MAP_W, CITADEL_MAP_H
            return CITADEL_MAP_W, CITADEL_MAP_H
        if mid == getattr(self, "map_id", None) and getattr(self, "world", None) is not None:
            return world_map_size(self.world)
        return MAP_W, MAP_H

    def _new_fog_grid(self, map_id=None):
        mw, mh = self._fog_map_size(map_id)
        return [bytearray(mw) for _ in range(mh)]

    def _pad_or_resize_fog(self, old_grid, map_id, mw, mh):
        new_g = [bytearray(mw) for _ in range(mh)]
        if not (isinstance(old_grid, list) and old_grid):
            return new_g, 0
        old_h = len(old_grid)
        first_row = old_grid[0]
        if not isinstance(first_row, (bytearray, list)):
            return new_g, 0
        old_w = len(first_row)
        ox = CITADEL_OFFSET_X if (map_id == "citadel" and old_w == MAP_W and old_h == MAP_H and mw >= MAP_W + CITADEL_OFFSET_X) else 0
        oy = CITADEL_OFFSET_Y if (map_id == "citadel" and old_w == MAP_W and old_h == MAP_H and mh >= MAP_H + CITADEL_OFFSET_Y) else 0
        cnt = 0
        for ty in range(min(old_h, mh - oy)):
            srow = old_grid[ty]
            if not isinstance(srow, (bytearray, list)):
                continue
            drow = new_g[ty + oy]
            for tx in range(min(len(srow), mw - ox)):
                if srow[tx]:
                    drow[tx + ox] = 1
                    cnt += 1
        return new_g, cnt

    def _ensure_fog_maps(self):
        if not hasattr(self, "fog_maps") or not isinstance(self.fog_maps, dict):
            self.fog_maps = {}
        if not hasattr(self, "_fog_explored_counts") or not isinstance(self._fog_explored_counts, dict):
            self._fog_explored_counts = {}
        for mid in FOG_MAP_IDS:
            mw, mh = self._fog_map_size(mid)
            g = self.fog_maps.get(mid)
            valid = (
                isinstance(g, list)
                and len(g) == mh
                and (mh == 0 or all(isinstance(row, (bytearray, list)) and len(row) == mw for row in g))
            )
            if not valid:
                g, cnt = self._pad_or_resize_fog(g, mid, mw, mh)
                self.fog_maps[mid] = g
                self._fog_explored_counts[mid] = cnt
                self._fog_dirty = True
                self._fog_version = getattr(self, "_fog_version", 0) + 1
            elif mid not in self._fog_explored_counts:
                self._fog_explored_counts[mid] = sum(sum(1 for v in row if v) for row in g)
        cur = self.map_id if self.map_id in FOG_MAP_IDS else "citadel"
        if cur not in self.fog_maps:
            self.fog_maps[cur] = self._new_fog_grid(cur)
            self._fog_explored_counts[cur] = 0
        self._fog_grid = self.fog_maps[cur]
        if not hasattr(self, "_fog_version"):
            self._fog_version = 1
        if not hasattr(self, "_fog_dirty"):
            self._fog_dirty = True
        if not hasattr(self, "_fog_last_tile"):
            self._fog_last_tile = None

    def _reset_fog_maps(self):
        self.fog_maps = {mid: self._new_fog_grid(mid) for mid in FOG_MAP_IDS}
        self._fog_explored_counts = {mid: 0 for mid in FOG_MAP_IDS}
        self._fog_last_tile = None
        self._fog_dirty = True
        self._fog_version = getattr(self, "_fog_version", 0) + 1
        self._zone_veil_key = None
        cur = self.map_id if getattr(self, "map_id", None) in FOG_MAP_IDS else "citadel"
        self._fog_grid = self.fog_maps[cur]

    def _reveal_fog_around(self, px_world, py_world, radius=FOG_REVEAL_RADIUS, force=False):
        self._ensure_fog_maps()
        mid = self.map_id if self.map_id in FOG_MAP_IDS else "citadel"
        mw, mh = self._fog_map_size(mid)
        px = px_world / float(TILE)
        py = py_world / float(TILE)
        ipx, ipy = int(px), int(py)
        last_key = (mid, ipx, ipy)
        if not force and last_key == self._fog_last_tile:
            return False
        self._fog_last_tile = last_key
        rev_r = int(radius)
        rev_r2 = rev_r * rev_r
        fg = self.fog_maps[mid]
        zg = getattr(self.world, "zone_grid", None)
        cur_z = getattr(self, "zone", 0)
        ry0 = max(0, ipy - rev_r)
        ry1 = min(mh - 1, ipy + rev_r)
        rx0 = max(0, ipx - rev_r)
        rx1 = min(mw - 1, ipx + rev_r)
        newly = 0
        for ty in range(ry0, ry1 + 1):
            dy2 = (ty - py) ** 2
            frow = fg[ty]
            zrow = zg[ty] if (zg is not None and 0 <= ty < len(zg)) else None
            for tx in range(rx0, rx1 + 1):
                if frow[tx]:
                    continue
                if zrow is not None and tx < len(zrow) and zrow[tx] == Z_SECRET and cur_z != Z_SECRET:
                    continue
                if (tx - px) ** 2 + dy2 <= rev_r2:
                    frow[tx] = 1
                    newly += 1
        if newly > 0:
            self._fog_explored_counts[mid] = self._fog_explored_counts.get(mid, 0) + newly
            self._fog_version += 1
            self._fog_dirty = True
            self._zone_veil_key = None
            return True
        return False

    def _update_fog_of_war(self, force=False):
        self._ensure_fog_maps()
        p = getattr(self, "player", None)
        if p is None:
            return False
        return self._reveal_fog_around(p.x, p.y, FOG_REVEAL_RADIUS, force=force)

    def fog_is_explored(self, x_world, y_world):
        if getattr(self, "dev_nofog", False):
            return True
        self._ensure_fog_maps()
        mw, mh = self._fog_map_size(self.map_id)
        tx = int(x_world // TILE)
        ty = int(y_world // TILE)
        if tx < 0 or ty < 0 or tx >= mw or ty >= mh:
            return False
        if ty >= len(self._fog_grid) or tx >= len(self._fog_grid[ty]):
            return False
        return bool(self._fog_grid[ty][tx])

    def fog_explored_percent(self, map_id=None):
        self._ensure_fog_maps()
        mid = map_id if map_id in FOG_MAP_IDS else (self.map_id if self.map_id in FOG_MAP_IDS else "citadel")
        mw, mh = self._fog_map_size(mid)
        total = max(1, mw * mh)
        return (100.0 * float(self._fog_explored_counts.get(mid, 0))) / float(total)

    def _encode_fog_grid(self, grid):
        mh = len(grid)
        mw = len(grid[0]) if mh else 0
        total = mw * mh
        packed = bytearray((total + 7) // 8)
        idx = 0
        for ty in range(mh):
            row = grid[ty]
            for tx in range(mw):
                if row[tx]:
                    packed[idx >> 3] |= (1 << (7 - (idx & 7)))
                idx += 1
        return base64.b64encode(bytes(packed)).decode("ascii")

    def _decode_fog_grid(self, b64_str, map_id=None):
        if not isinstance(b64_str, str) or not b64_str:
            return None, 0
        try:
            raw = base64.b64decode(b64_str.encode("ascii"), validate=True)
            mid = map_id if map_id in FOG_MAP_IDS else getattr(self, "map_id", "citadel")
            mw, mh = self._fog_map_size(mid)
            total = mw * mh
            expected = (total + 7) // 8
            if len(raw) == expected:
                grid = self._new_fog_grid(mid)
                idx = 0
                count = 0
                for ty in range(mh):
                    row = grid[ty]
                    for tx in range(mw):
                        if raw[idx >> 3] & (1 << (7 - (idx & 7))):
                            row[tx] = 1
                            count += 1
                        idx += 1
                return grid, count
            # Legacy 120x118 fog save migration for expanded Citadel map
            legacy_expected = (MAP_W * MAP_H + 7) // 8
            if mid == "citadel" and len(raw) == legacy_expected and mw >= MAP_W and mh >= MAP_H:
                grid = self._new_fog_grid(mid)
                ox = CITADEL_OFFSET_X if mw >= MAP_W + CITADEL_OFFSET_X else 0
                oy = CITADEL_OFFSET_Y if mh >= MAP_H + CITADEL_OFFSET_Y else 0
                idx = 0
                count = 0
                for ty in range(MAP_H):
                    dy = ty + oy
                    if dy >= mh:
                        idx += MAP_W
                        continue
                    row = grid[dy]
                    for tx in range(MAP_W):
                        dx = tx + ox
                        if dx < mw and (raw[idx >> 3] & (1 << (7 - (idx & 7)))):
                            row[dx] = 1
                            count += 1
                        idx += 1
                return grid, count
            return None, 0
        except Exception:
            return None, 0

    def _switch_world(self, new_world, map_id, spawn_xy, toast_msg, toast_col):
        p = self.player
        if p is None:
            return
        self.world = new_world
        if hasattr(self, 'camera') and self.camera is not None:
            self.camera.world = self.world
        self.map_id = map_id
        self.training_active = False
        self._spawn_entities()
        self._sync_world_from_state()
        self._rebuild_water_cache()
        self._ensure_fog_maps()
        self._fog_last_tile = None
        self._fog_dirty = True
        self._fog_version += 1
        self._zone_veil_key = None
        self._reset_pools()
        self.boss = None
        if hasattr(self, "lighting") and self.lighting is not None and hasattr(self.lighting, "reset_caches"):
            self.lighting.reset_caches()
        sx, sy = spawn_xy
        nt = self.world.nearest_walkable(sx / TILE, sy / TILE, radius=10)
        if nt is not None:
            p.x = (nt[0] + 0.5) * TILE
            p.y = (nt[1] + 0.5) * TILE
        else:
            p.x, p.y = sx, sy
        self.zone = self.world.zone_at(p.x, p.y)
        self.zone_name = ZONE_NAMES.get(self.zone, "")
        self.zone_banner_t = 2.2
        self._update_fog_of_war(force=True)
        self.camera.update(p.x, p.y, self.world, 1.0, snap=True)
        vi = self._is_vi()
        map_label = MAP_DISPLAY_NAMES.get(map_id, map_id.title())
        self.start_loading(
            ("Đang tiến vào %s" if vi else "Entering %s") % map_label,
            self.zone_name or map_label,
            dur=1.25,
            kind="map",
        )
        self.notify(toast_msg, toast_col)
        self.sfx("waystone", p.x, p.y, 0.85)

    def enter_mirewood(self):
        p = self.player
        if p is None:
            return
        if "hollow_king" not in self.defeated:
            self.notify("The Mirewood seal stays locked until Vael, the Hollow King falls.", (220, 175, 255))
            return
        self._citadel_return = (p.x, p.y)
        if self.mirewood_world is None:
            self.mirewood_world = MirewoodWorld()
        spawn = (self._mire_return_pos[0] + 64.0, self._mire_return_pos[1])
        self._switch_world(
            self.mirewood_world,
            "mirewood",
            spawn,
            "Entered Mirewood (Map 2) — same controls & UI. Portal behind you returns.",
            (140, 255, 195),
        )

    def exit_mirewood(self):
        p = self.player
        if p is None:
            return
        self._switch_world(
            self._citadel_world,
            "citadel",
            self._citadel_return,
            "Returned to Grand Sanctuary.",
            (235, 220, 175),
        )

    def enter_highland(self, via="north"):
        p = self.player
        if p is None:
            return
        if getattr(self, "diff", None) == "maniac":
            self.notify("Highland Crossing is sealed in Maniac mode.", (255, 160, 140))
            return
        min_lv = 5
        cur_lv = int(getattr(p, "level", 1))
        if cur_lv < min_lv and not self.flags.get("highland_unlocked", False):
            self._portal_cd = 0.6
            self._hl_auto_tp_cd = 1.5
            self.sfx("ui_deny")
            self.notify(f"Highland Crossing requires Level {min_lv} (you are Lv.{cur_lv}).", (255, 196, 128))
            return
        self._hl_citadel_return = (33.5 * TILE, 8.8 * TILE)
        self._hl_citadel_se_return = (156.5 * TILE, 11.8 * TILE)
        if self.highland_world is None:
            self.highland_world = HighlandWorld()
        self._hl_fade = 0.0
        self._portal_cd = 0.6
        self._hl_auto_tp_cd = 0.6
        self._skirmish_bonus_given = False
        if self.flags.get("fortress_gate_open", False):
            for pr in getattr(self.highland_world, "props", ()):
                if getattr(pr, "kind", "") == "fortress_gate":
                    pr.removed = True
        spawn = (107.5 * TILE, 110.0 * TILE) if via == "shortcut" else (16.5 * TILE, 99.5 * TILE)
        self._switch_world(
            self.highland_world,
            "highland",
            spawn,
            "Entered Highland Fortress.",
            (160, 212, 255),
        )
        self.zone = self.world.zone_at(spawn[0], spawn[1] - 6.0)
        self.zone_name = "HIGHLAND FORTRESS"
        self.zone_banner_t = 2.8
        self._hl_banner_hold = True
        vi = self._is_vi() if hasattr(self, "_is_vi") else False
        self.start_loading(
            "HIGHLAND FORTRESS",
            "Pháo đài Highland & Bãi chiến trường" if vi else "Highland Crossing & Fortress Keep",
            dur=1.25,
            kind="highland",
        )

    def enter_highland_interior(self, kind):
        p = self.player
        if p is None:
            return
        door = INTERIOR_DOORS.get(kind)
        if not door:
            return
        self._hl_interior_return = (door["exit_tile"][0] * TILE, door["exit_tile"][1] * TILE)
        self._hl_fade = 0.0
        self._portal_cd = 0.6
        self._hl_auto_tp_cd = 0.6
        iw = HighlandInteriorWorld(kind)
        names = {
            "church": "Highland Cathedral",
            "barracks": "Garrison Barracks",
            "inn": "Silver Boar Inn",
        }
        self._switch_world(
            iw,
            "highland_interior",
            iw.player_start,
            f"Entered {names.get(kind, kind)}. Walk south to the exit mat or press F to leave.",
            (226, 212, 178),
        )

    def exit_highland_interior(self):
        p = self.player
        if p is None:
            return
        self._hl_fade = 0.0
        self._portal_cd = 0.6
        self._hl_auto_tp_cd = 0.6
        if getattr(self, "highland_world", None) is None:
            self.highland_world = HighlandWorld()
        if self.flags.get("fortress_gate_open", False):
            for pr in getattr(self.highland_world, "props", ()):
                if getattr(pr, "kind", "") == "fortress_gate":
                    pr.removed = True
        ret_pos = getattr(self, "_hl_interior_return", (88.0 * TILE, 64.5 * TILE))
        self._switch_world(
            self.highland_world,
            "highland",
            ret_pos,
            "Returned to Highland Keep.",
            (226, 218, 192),
        )

    def exit_highland(self, via="north"):
        p = self.player
        if p is None:
            return
        self._hl_fade = 0.0
        self._portal_cd = 0.6
        self._hl_auto_tp_cd = 0.6
        self._hl_banner_hold = False
        self.player_aggro_faction = None
        self._aggro_switch_fac = None
        self._aggro_switch_hits = 0
        if getattr(self, "_citadel_world", None) is None:
            self._citadel_world = WorldMap()
        if via == "shortcut":
            ret_pos = getattr(self, "_hl_citadel_se_return", (156.5 * TILE, 11.8 * TILE))
        else:
            ret_pos = getattr(self, "_hl_citadel_return", (33.5 * TILE, 8.8 * TILE))
        self._switch_world(
            self._citadel_world,
            "citadel",
            ret_pos,
            "Returned to The Citadel.",
            (235, 220, 175),
        )
        vi = self._is_vi() if hasattr(self, "_is_vi") else False
        self.start_loading(
            "THE CITADEL",
            "Biên giới Silverrun" if vi else "Silverrun Frontier",
            dur=1.15,
            kind="citadel",
        )

    def _check_highland_skirmish_winner(self, losing_faction):
        if getattr(self, "_skirmish_bonus_given", False):
            return
        alive_losing = [
            e for e in self.enemies
            if getattr(e, "alive", False) and getattr(e, "kind", "") == "spear_knight" and getattr(e, "faction", None) == losing_faction
        ]
        if len(alive_losing) == 0:
            self._skirmish_bonus_given = True
            win_name = "Red" if losing_faction == "blue" else "Blue"
            self.notify(f"{win_name} Spear Knights claimed the battlefield!", (255, 222, 130))

    def exit_maniac_to_citadel(self):
        p = self.player
        if p is None:
            return
        if "hollow_king" not in self.defeated:
            self.sfx("ui_deny")
            self.notify("Defeat Champion Gundyr first!", (255, 160, 140))
            return
        cit = WorldMap()
        self._citadel_world = cit
        self.waystones_unlocked.add("village")
        self._switch_world(
            cit,
            "citadel",
            cit.player_start,
            "Entered the Citadel (First Map)!",
            (140, 240, 175),
        )

    def handle_interact(self):
        if self.state != "play":
            return False
        p = self.player
        if p is not None:
            if self.map_id == "citadel" and getattr(self, "diff", None) != "maniac":
                if math.hypot(p.x - self._hl_portal_pos[0], p.y - self._hl_portal_pos[1]) <= 96.0:
                    self.enter_highland(via="north")
                    return True
                if math.hypot(p.x - self._hl_shortcut_pos[0], p.y - self._hl_shortcut_pos[1]) <= 96.0:
                    self.enter_highland(via="shortcut")
                    return True
            if self.map_id == "highland":
                if math.hypot(p.x - self._hl_return_pos[0], p.y - self._hl_return_pos[1]) <= 96.0:
                    self.exit_highland(via="north")
                    return True
                if math.hypot(p.x - self._hl_se_return_pos[0], p.y - self._hl_se_return_pos[1]) <= 96.0:
                    self.exit_highland(via="shortcut")
                    return True
            if self.map_id == "highland":
                gx, gy = 64.5 * TILE, 58.5 * TILE
                if math.hypot(p.x - gx, p.y - gy) <= 98.0 and not self.flags.get("fortress_gate_open", False):
                    if self.flags.get("fortress_keypass", False) or self.flags.get("relic_abysswalker", False):
                        self.flags["fortress_gate_open"] = True
                        for g in getattr(self, "gates", ()):
                            if getattr(g, "id", "") == "fortress_gate" and not getattr(g, "opened", False):
                                g.open(self)
                        for pr in getattr(self.world, "props", ()):
                            if getattr(pr, "kind", "") == "fortress_gate":
                                pr.removed = True
                        self.sfx("boss_die", gx, gy, 0.7)
                        self.shake(6.0)
                        self.notify("Fortress Keypass accepted! The Highland Keep Gate slides open.", (255, 228, 138))
                    else:
                        self.sfx("ui_deny")
                        self.shake(2.5)
                        self.notify("Locked! Defeat Houseless Knight Nolan outside the gate to obtain the Fortress Keypass.", (240, 208, 142))
                    return True
                # Notice Board lore/mission interaction
                nbx, nby = NOTICE_BOARD_TILE[0] * TILE, NOTICE_BOARD_TILE[1] * TILE
                if math.hypot(p.x - nbx, p.y - nby) <= 78.0:
                    self.open_dialogue("Highland Keep Notice Board", [
                        "ORDER OF THE KEEP: Fifteen Blue Spear Knights hold the west field against fifteen Red riders.",
                        "THE GATEKEEPER: Houseless Knight Nolan once dueled Artorias during the Pre-Kingdom wars — both were left gravely wounded when the war ended. Defeat Artorias first, and Nolan will honor his rival and grant you passage.",
                        "BOUNTY: Defeat Houseless Knight Nolan outside the West Gate to prove your strength and claim the Fortress Keypass.",
                        "SANCTUARY: The Grand Waterfall pool mends HP & MP. Brother Halden at the Cathedral cures all ailments.",
                        "RUMOR: Old chests remain hidden in the narrow alley behind the Cathedral and the south-east lane.",
                    ], portrait="notice_board")
                    return True
                # Enterable building doors (Church, Barracks, Inn)
                for _ik, _info in INTERIOR_DOORS.items():
                    _dx, _dy = _info["tile"][0] * TILE, _info["tile"][1] * TILE
                    if math.hypot(p.x - _dx, p.y - _dy) <= 68.0:
                        self.enter_highland_interior(_ik)
                        return True
            if self.map_id == "highland_interior":
                _ex, _ey = getattr(self.world, "exit_tile", (20.5, 21.8))
                if math.hypot(p.x - _ex * TILE, p.y - _ey * TILE) <= 84.0:
                    self.exit_highland_interior()
                    return True
            if self.map_id == "citadel" and math.hypot(p.x - self._mire_portal_pos[0], p.y - self._mire_portal_pos[1]) <= 92.0:
                self.enter_mirewood()
                return True
            if self.map_id == "mirewood" and math.hypot(p.x - self._mire_return_pos[0], p.y - self._mire_return_pos[1]) <= 92.0:
                self.exit_mirewood()
                return True
            if self.map_id == "maniac" and math.hypot(p.x - self._mire_return_pos[0], p.y - self._mire_return_pos[1]) <= 92.0:
                self.exit_maniac_to_citadel()
                return True
        obj, txt = self._find_prompt()
        if obj is None:
            return False
        self.prompt_text = None
        if getattr(obj, "is_boss", False) and getattr(obj, "sealed", False) and hasattr(obj, "awaken"):
            obj.awaken(self)
        else:
            obj.interact(self)
        return True

    # ---------------------------------------------------------------- input dispatch
    def _click_hot(self, pos):
        for key, rect in reversed(list(self.ui_hot.items())):
            try:
                if rect.collidepoint(pos):
                    return key
            except Exception:
                pass
        return None

    def _key_to_hot(self, k):
        st = self.state
        if getattr(self, "settings_open", False):
            if k == pygame.K_ESCAPE:
                return "settings_close"
            if k == pygame.K_TAB:
                return "settings_tab_toggle"
            if k == pygame.K_r:
                return "settings_reset"
            if k in (pygame.K_RETURN, pygame.K_KP_ENTER):
                if getattr(self, "settings_tab", "") == "display":
                    return "display_apply"
                try:
                    if self.display_pending()[0]:
                        return "display_apply"
                except Exception:
                    pass
            return None
        if st == "title":
            if k in (pygame.K_w, pygame.K_UP):
                return "main_up"
            if k in (pygame.K_s, pygame.K_DOWN):
                return "main_down"
            if k in (pygame.K_RETURN, pygame.K_SPACE, pygame.K_KP_ENTER):
                return "main_ok"
            if k in (pygame.K_o, pygame.K_F2):
                return "settings_open"
            if k == pygame.K_ESCAPE:
                return "main_quit"
        elif st == "hero_select":
            if k in (pygame.K_d, pygame.K_RIGHT):
                return "class_next"
            if k in (pygame.K_a, pygame.K_LEFT):
                return "class_prev"
            if k in (pygame.K_w, pygame.K_UP):
                return "diff_prev"
            if k in (pygame.K_s, pygame.K_DOWN):
                return "diff_next"
            if k in (pygame.K_RETURN, pygame.K_SPACE, pygame.K_KP_ENTER):
                return "hero_play"
            if k == pygame.K_ESCAPE:
                return "hero_back"
        elif st == "dialogue":
            if k in (pygame.K_RETURN, pygame.K_SPACE, pygame.K_KP_ENTER):
                return "dialogue_next"
            if k == pygame.K_ESCAPE:
                return "dialogue_skip"
        elif st == "levelup":
            if k in (pygame.K_1, pygame.K_KP1):
                return "perk0"
            if k in (pygame.K_2, pygame.K_KP2):
                return "perk1"
            if k in (pygame.K_3, pygame.K_KP3):
                return "perk2"
        elif st in ("saves", "load_menu"):
            if getattr(self, "slots_confirm", None) is not None:
                if k == pygame.K_ESCAPE:
                    return "slots_confirm_no"
                if k in (pygame.K_RETURN, pygame.K_SPACE, pygame.K_KP_ENTER):
                    return "slots_confirm_yes"
                return None
            if k == pygame.K_ESCAPE:
                return "slots_back"
            if k in (pygame.K_w, pygame.K_UP):
                return "slots_up"
            if k in (pygame.K_s, pygame.K_DOWN):
                return "slots_down"
            if k in (pygame.K_a, pygame.K_LEFT):
                return "slots_left"
            if k in (pygame.K_d, pygame.K_RIGHT):
                return "slots_right"
            if k in (pygame.K_RETURN, pygame.K_SPACE, pygame.K_KP_ENTER):
                return "slots_primary"
            if k in (pygame.K_DELETE, pygame.K_BACKSPACE):
                return "slots_delete"
        elif st == "pause":
            if k == pygame.K_ESCAPE:
                return "pause_resume"
            if k in (pygame.K_o, pygame.K_F2):
                return "settings_open"
            if k in (pygame.K_w, pygame.K_UP):
                return "menu_up"
            if k in (pygame.K_s, pygame.K_DOWN):
                return "menu_down"
            if k in (pygame.K_RETURN, pygame.K_SPACE, pygame.K_KP_ENTER):
                return "menu_ok"
        elif st == "inventory":
            if k in (pygame.K_i, pygame.K_TAB, pygame.K_ESCAPE):
                return "inv_close"
        elif st == "shop":
            if k == pygame.K_ESCAPE:
                return "shop_leave"
            if pygame.K_1 <= k <= pygame.K_5:
                return "shop%d" % (k - pygame.K_1)
        elif st == "blacksmith":
            if k == pygame.K_ESCAPE:
                return "smith_leave"
            if k == pygame.K_1:
                return "smith_weapon"
            if k == pygame.K_2:
                return "smith_armor"
        elif st == "travel":
            if k == pygame.K_ESCAPE:
                return "travel_leave"
            if pygame.K_1 <= k <= pygame.K_9:
                return "travel_slot%d" % (k - pygame.K_1)
        elif st == "dead":
            if k in (pygame.K_RETURN, pygame.K_SPACE, pygame.K_KP_ENTER):
                return "death_load"
            if k == pygame.K_ESCAPE:
                return "death_title"
        elif st == "victory":
            if k in (pygame.K_RETURN, pygame.K_SPACE, pygame.K_KP_ENTER, pygame.K_ESCAPE):
                return "victory_continue"
        elif st == "play":
            if k == pygame.K_ESCAPE:
                return "pause_open"
            if k in (pygame.K_i, pygame.K_TAB):
                return "inv_open"
            if k == pygame.K_f:
                return "interact"
            if k in (pygame.K_o, pygame.K_F2):
                return "settings_open"
        return None

    def _handle_events(self):
        self.just = set()
        self.mouse_just = set()
        for ev in pygame.event.get():
            et = ev.type
            if getattr(self, "touch", None) is not None and self.state == "play":
                for vk in self.touch.handle_event(ev):
                    self.just.add(vk)
                    hot = self._key_to_hot(vk)
                    if hot:
                        self.on_hot(hot)
            if et == pygame.QUIT:
                self._quit = True
            elif et == pygame.KEYDOWN:
                k = ev.key
                if k == pygame.K_F3 and (ev.mod & pygame.KMOD_SHIFT):
                    self.debug = not self.debug
                    self.notify("DEV MODE: ON" if self.debug else "DEV MODE: OFF", (150, 220, 255))
                    continue
                if k == pygame.K_F11 or (k in (pygame.K_RETURN, pygame.K_KP_ENTER) and (ev.mod & pygame.KMOD_ALT)):
                    self.toggle_fullscreen()
                    continue
                if k == pygame.K_m:
                    self.toggle_mute()
                    continue
                if self.loading is not None:
                    ls = self._get_loading_screen()
                    if ls is not None:
                        ls.handle_event(ev)
                    continue
                if self.settings_open:
                    self.just.add(k)
                    hot = self._key_to_hot(k)
                    if hot:
                        self.on_hot(hot)
                    continue
                if k == pygame.K_F5 and self.state == "play":
                    self.quick_save()
                    continue
                if k == pygame.K_F9 and self.state == "play":
                    self.quick_load()
                    continue
                self.just.add(k)
                hot = self._key_to_hot(k)
                if hot:
                    self.on_hot(hot)
            elif et in (
                getattr(pygame, "VIDEORESIZE", -1),
                getattr(pygame, "WINDOWRESIZED", -2),
                getattr(pygame, "WINDOWSIZECHANGED", -3),
            ):
                try:
                    rw = getattr(ev, "w", None)
                    rh = getattr(ev, "h", None)
                    if rw is None or rh is None:
                        rw = getattr(ev, "x", None)
                        rh = getattr(ev, "y", None)
                    if (not rw or not rh) and self._display is not None:
                        rw, rh = self._display.get_size()
                    if rw and rh:
                        self._update_viewport(rw, rh)
                        self._applied_size = (int(rw), int(rh))
                        self._scale_buf = None
                        self._scale_buf_key = None
                        self._render_buf = None
                        self._render_buf_key = None
                except Exception:
                    pass
            elif et == getattr(pygame, "WINDOWFOCUSGAINED", -4):
                self._cursor_visible = None
            elif et == pygame.MOUSEBUTTONDOWN:
                if not self.is_in_viewport(ev.pos):
                    continue
                if self.loading is not None:
                    ls = self._get_loading_screen()
                    if ls is not None:
                        ls.handle_event(ev)
                    continue
                mpos = self.map_mouse(ev.pos)
                if self.settings_open:
                    self._settings_mouse_down(mpos, getattr(ev, "button", 1))
                elif self.state == "play":
                    self._hud_click_consumed = False
                    if getattr(ev, "button", 1) == 1:
                        hot = self._click_hot(mpos)
                        if hot:
                            self._hud_click_consumed = True
                            self.on_hot(hot)
                        else:
                            self.mouse_just.add(ev.button)
                    else:
                        self.mouse_just.add(ev.button)
                else:
                    hot = self._click_hot(mpos)
                    if hot:
                        self.on_hot(hot)
            elif et == pygame.MOUSEMOTION:
                if self.settings_open and self.settings_drag is not None:
                    mpos = self.map_mouse(ev.pos)
                    self._settings_drag_to(mpos, save=False)
                    self.menu_hover = self._click_hot(mpos) or ""
                elif not self.is_in_viewport(ev.pos):
                    self.menu_hover = ""
                else:
                    mpos = self.map_mouse(ev.pos)
                    hov = self._click_hot(mpos) or ""
                    self.menu_hover = hov
                    if self.state == "title" and not self.settings_open and hov in MAIN_MENU_ITEMS:
                        self.main_menu_index = MAIN_MENU_ITEMS.index(hov)
            elif et == pygame.MOUSEBUTTONUP:
                mpos = self.map_mouse(ev.pos)
                if self.settings_open and self.settings_drag is not None:
                    drag_key = self.settings_drag
                    self._settings_drag_to(mpos, save=False)
                    self.settings_drag = None
                    self.settings.save()
                    if drag_key == "gfx_screen_shake":
                        self._trigger_test_shake(10.0)
            elif et == pygame.MOUSEWHEEL:
                if self.settings_open and self.menu_hover in SETTINGS_SLIDERS:
                    self._settings_wheel(self.menu_hover, getattr(ev, "y", 0) or 0)
                elif self.state in ("saves", "load_menu"):
                    dy = getattr(ev, "y", 0) or 0
                    if dy:
                        self.slots_scroll = max(0, min(2, int(getattr(self, "slots_scroll", 0)) - (1 if dy > 0 else -1)))

    def _settings_wheel(self, key, dy):
        if not dy:
            return
        step = 0.05 * (1 if dy > 0 else -1)
        if key == "gfx_screen_shake":
            if not bool(self.settings.gfx.get("screen_shake_on", True)):
                return
            cur = float(self.settings.gfx.get("screen_shake", 1.0))
            changed = self.settings.set_gfx("screen_shake", max(0.0, min(1.0, round((cur + step) * 50.0) / 50.0)))
            if changed:
                self._settings_changed(save=True)
                self._trigger_test_shake(9.0)
            return
        if key == "gfx_lighting_intensity":
            cur = float(self.settings.gfx.get("lighting_intensity", 1.0))
            changed = self.settings.set_gfx("lighting_intensity", max(0.5, min(1.5, round((cur + step) * 20.0) / 20.0)))
            if changed:
                self._settings_changed(save=True)
            return
        ak = key[6:]
        cur = float(self.settings.audio.get(ak, 0.5))
        changed = self.settings.set_audio(ak, max(0.0, min(1.0, round((cur + step) * 100.0) / 100.0)))
        if changed:
            self._settings_changed(save=True)


    def _dev_tp(self, tx, ty, label):
        p = self.player
        if p is None:
            return
        p.x, p.y = float(tx) * TILE, float(ty) * TILE
        self.camera.update(p.x, p.y, self.world, 0.0, snap=True)
        self.notify(f"DEV TP → {label}", (150, 220, 255))

    def _on_dev_hot(self, key):
        p = self.player
        if key == "dev_close":
            self.debug = False
        elif key == "dev_god":
            self.dev_god = not self.dev_god
            self.notify("God Mode: " + ("ON" if self.dev_god else "OFF"), (140, 240, 175))
        elif key == "dev_heal" and p is not None:
            p.hp, p.mp, p.stamina, p.alive = p.max_hp, p.max_mp, p.max_stamina, True
            self.notify("DEV: Full HP/MP/Stamina", (140, 240, 175))
        elif key == "dev_noclip":
            self.dev_noclip = not self.dev_noclip
            self.notify("Noclip: " + ("ON" if self.dev_noclip else "OFF"), (253, 230, 138))
        elif key == "dev_fast":
            self.dev_fast = not self.dev_fast
            self.notify("Speed 2x: " + ("ON" if self.dev_fast else "OFF"), (253, 230, 138))
        elif key == "dev_ohko":
            self.dev_ohko = not self.dev_ohko
            self.notify("1-Hit Kill: " + ("ON" if self.dev_ohko else "OFF"), (248, 130, 130))
        elif key == "dev_hitboxes":
            self.dev_hitboxes = not self.dev_hitboxes
            self.notify("Hitboxes: " + ("ON" if self.dev_hitboxes else "OFF"), (150, 220, 255))
        elif key == "dev_nofog":
            self.dev_nofog = not self.dev_nofog
            self.notify("Fog of War: " + ("OFF" if self.dev_nofog else "ON"), (200, 220, 255))
        elif key == "dev_unlock_ws":
            for ws in self.waystones:
                ws.unlocked = True
                ws.variant = 1
                self.waystones_unlocked.add(ws.id)
            self.notify(f"Unlocked {len(self.waystones)} Waystones!", (140, 240, 175))
        elif key == "dev_tp_village":
            self._dev_tp(20.5, 21.6, "Village Square") if self.map_id != "maniac" else self._dev_tp(19.0, 55.5, "Ashen Altar")
        elif key == "dev_tp_train":
            if self.map_id == "citadel":
                self._dev_tp(26.0, 38.5, "Training Camp")
            else:
                self.notify("Training Camp only exists in Citadel map.", (255, 190, 120))
        elif key == "dev_tp_alder":
            if self.map_id == "citadel":
                self._dev_tp(71.0, 96.5, "Alderbrook")
            else:
                self.notify("Alderbrook only exists in Citadel map.", (255, 190, 120))
        elif key == "dev_tp_boss":
            for e in self.enemies:
                if getattr(e, "is_boss", False) and getattr(e, "alive", False):
                    self._dev_tp(e.x / TILE - 2.5, e.y / TILE, getattr(e, "boss_title", "Boss"))
                    return
            self.notify("No living boss found on this map.", (255, 190, 120))

    def on_hot(self, key):
        if key and key.startswith("dev_"):
            self._on_dev_hot(key)
            return
        st = self.state
        if key in ("settings_open", "pause_settings"):
            if st in ("title", "play", "pause") or key == "pause_settings":
                self.open_settings()
            return
        if key.startswith(("settings_", "preset_", "gfx_", "audio_", "display_")):
            if getattr(self, "settings_open", False) or key.startswith(("preset_", "gfx_", "audio_", "display_")):
                if key != "settings_open":
                    self._settings_hot(key)
            return
        if st == "title":
            if key == "main_up":
                self.main_menu_index = (int(getattr(self, "main_menu_index", 0)) - 1) % len(MAIN_MENU_ITEMS)
                self.menu_hover = ""
                self.sfx("ui_move")
            elif key == "main_down":
                self.main_menu_index = (int(getattr(self, "main_menu_index", 0)) + 1) % len(MAIN_MENU_ITEMS)
                self.menu_hover = ""
                self.sfx("ui_move")
            elif key == "main_ok":
                idx = int(getattr(self, "main_menu_index", 0)) % len(MAIN_MENU_ITEMS)
                self.on_hot(MAIN_MENU_ITEMS[idx])
            elif key in ("main_start", "begin"):
                self.sfx("ui_select")
                self.ui_hot = {}
                self.menu_hover = ""
                self.state = "hero_select"
            elif key in ("main_load", "continue"):
                self.sfx("ui_select")
                self.open_save_slots(mode="load", return_state="title")
            elif key in ("main_quit", "quit"):
                self.sfx("ui_back")
                self._quit = True
            return
        if st == "hero_select":
            if key == "class_prev":
                self.class_sel = (self.class_sel - 1) % 3
                self.sfx("ui_move")
            elif key == "class_next":
                self.class_sel = (self.class_sel + 1) % 3
                self.sfx("ui_move")
            elif key.startswith("class") and key[5:].isdigit():
                self.class_sel = int(key[5:]) % 3
                self.sfx("ui_move")
            elif key == "diff_prev":
                self.diff_sel = (self.diff_sel - 1) % len(DIFF_ORDER)
                self.sfx("ui_move")
            elif key == "diff_next":
                self.diff_sel = (self.diff_sel + 1) % len(DIFF_ORDER)
                self.sfx("ui_move")
            elif key.startswith("diff") and key[4:].isdigit():
                self.diff_sel = int(key[4:]) % len(DIFF_ORDER)
                self.sfx("ui_move")
            elif key in ("hero_play", "begin"):
                self.sfx("ui_select")
                self.new_game(self.class_sel, DIFF_ORDER[self.diff_sel])
            elif key == "hero_back":
                self.sfx("ui_back")
                self.ui_hot = {}
                self.menu_hover = ""
                self.state = "title"
            return
        if st == "play":
            if key == "pause_open":
                self.open_pause()
            elif key == "inv_open":
                self.open_inventory()
            elif key == "interact":
                self.handle_interact()
            return
        if st == "dialogue":
            if key == "dialogue_next":
                self.advance_dialogue()
            elif key == "dialogue_skip":
                self.close_dialogue()
            return
        if st == "levelup":
            if key.startswith("perk") and key[4:].isdigit():
                self.choose_perk(int(key[4:]))
            return
        if st == "pause":
            if key == "menu_up":
                self.menu_index = (self.menu_index - 1) % len(PAUSE_ITEMS)
                self.sfx("ui_move")
            elif key == "menu_down":
                self.menu_index = (self.menu_index + 1) % len(PAUSE_ITEMS)
                self.sfx("ui_move")
            elif key == "menu_ok":
                self.on_hot(PAUSE_ITEMS[self.menu_index % len(PAUSE_ITEMS)])
            elif key == "pause_resume":
                self.cancel_loading()
                self.close_overlay()
            elif key == "pause_save":
                self.open_save_slots(mode="save", return_state="pause")
            elif key == "pause_load":
                self.open_save_slots(mode="load", return_state="pause")
            elif key == "pause_title":
                self.to_title()
            elif key == "pause_quit":
                self._quit = True
            return
        if st in ("saves", "load_menu"):
            self._on_slots_hot(key)
            return
        if st == "inventory":
            if key == "inv_close":
                self.close_overlay()
            elif key.startswith("inv_item_"):
                self._inv_item_click(key[len("inv_item_"):])
            elif key.startswith("inv_quick") and key[len("inv_quick"):].isdigit():
                self._inv_quick_click(int(key[len("inv_quick"):]))
            return
        if st == "shop":
            if key == "shop_leave":
                self.close_overlay()
            elif key.startswith("shop") and key[4:].isdigit():
                self.buy_stock(int(key[4:]))
            return
        if st == "blacksmith":
            if key == "smith_leave":
                self.close_overlay()
            elif key == "smith_weapon":
                self.upgrade_weapon()
            elif key == "smith_armor":
                self.upgrade_armor()
            return
        if st == "travel":
            if key == "travel_leave":
                self.close_overlay()
            elif key.startswith("travel_slot") and key[len("travel_slot"):].isdigit():
                lst = self._travel_destinations()
                i = int(key[len("travel_slot"):])
                if 0 <= i < len(lst):
                    self.travel_to(lst[i])
            elif key.startswith("travel_"):
                wid = key[len("travel_"):]
                for ws in self.waystones:
                    if ws.id == wid and ws.unlocked:
                        self.travel_to(ws)
                        break
            return
        if st == "dead":
            if key == "death_load":
                if not (self.has_save and self.load_game()):
                    self.to_title()
                else:
                    vi = self._is_vi() if hasattr(self, "_is_vi") else False
                    self.start_loading(
                        "Hồi sinh tại Lửa trại" if vi else "Returning to the Bonfire",
                        self.zone_name or "",
                        dur=1.15,
                        kind="campfire",
                    )
            elif key == "death_title":
                self.to_title()
            return
        if st == "victory":
            if key == "victory_continue":
                self.state = "play"
                self.ui_hot = {}
                self.frost_bg = None
                self.notify("The citadel is quiet at last. Wander as you please.", (255, 226, 150))
            return

    # ---------------------------------------------------------------- perks / inventory / shop / smith
    def choose_perk(self, idx):
        if self.state != "levelup" or idx < 0 or idx >= len(self.perk_choices):
            return False
        if self.ui_cooldown > 0.0:
            return False
        self.ui_cooldown = 0.25
        self.trigger_ui_anim("perk%d" % idx, "gold", 0.28)
        key = self.perk_choices[idx]
        self.player.apply_perk(key, self)
        self._pending_perks = max(0, self._pending_perks - 1)
        self.sfx("ui_select")
        self.notify("Boon gained: %s — %s" % (PERKS[key]["name"], PERKS[key]["desc"]), (190, 235, 255))
        self.add_ring(self.player.x, self.player.y - 14.0, 70, (150, 220, 255), 0.5, 5)
        self.burst(self.player.x, self.player.y - 22.0, 18, (150, 220, 255), speed=150.0, life=0.5, glow=True)
        if self._pending_perks > 0:
            self.perk_choices = random.sample(list(PERKS.keys()), 3)
            self._prepare_overlay()
            self.menu_index = 0
        else:
            self.perk_choices = []
            self.state = "play"
            self.ui_hot = {}
            self.frost_bg = None
        return True

    def _open_levelup(self):
        if self.player is None or self._pending_perks <= 0:
            return
        self.perk_choices = random.sample(list(PERKS.keys()), 3)
        self._prepare_overlay()
        self.state = "levelup"
        self.ui_cooldown = 0.25
        self.ui_anim.clear()
        self.sfx("level_up", self.player.x, self.player.y)

    def use_item(self, key):
        p = self.player
        info = ITEMS.get(key)
        if p is None or info is None or info.get("kind") != "consumable":
            self.sfx("ui_deny")
            return False
        if p.inventory.get(key, 0) <= 0:
            self.sfx("ui_deny")
            return False
        for i, k in enumerate(p.quick):
            if k == key:
                return p.use_slot(i, self)
        saved = p.quick[3]
        p.quick[3] = key
        ok = p.use_slot(3, self)
        p.quick[3] = saved
        return ok

    def _inv_item_click(self, key):
        p = self.player
        info = ITEMS.get(key)
        if p is None or info is None or p.inventory.get(key, 0) <= 0:
            self.sfx("ui_deny")
            return
        self._inv_sel = key
        if info["kind"] == "consumable":
            self.use_item(key)
        else:
            self.sfx("ui_select")
            self.notify("%s selected. Click a quick slot to bind a consumable." % info["name"], (200, 220, 240))

    def _inv_quick_click(self, idx):
        p = self.player
        key = self._inv_sel
        idx = int(idx) % 4
        if p is None or not key or ITEMS.get(key, {}).get("kind") != "consumable":
            self.sfx("ui_deny")
            return
        p.quick[idx] = key
        self.sfx("ui_select")
        self.notify("Quick slot %d bound to %s." % (idx + 1, ITEMS[key]["name"]), (200, 230, 255))

    def buy_stock(self, idx):
        p = self.player
        if p is None or idx < 0 or idx >= len(SHOP_STOCK):
            return False
        if self.ui_cooldown > 0.0:
            return False
        key = SHOP_STOCK[idx]
        info = ITEMS[key]
        if p.gold < info["price"]:
            self.ui_cooldown = 0.22
            self.trigger_ui_anim("shop%d" % idx, "err", 0.26)
            self.sfx("ui_deny")
            self.notify("Not enough gold for %s." % info["name"], (255, 150, 120))
            return False
        if p.inventory.get(key, 0) >= info["max"]:
            self.ui_cooldown = 0.22
            self.trigger_ui_anim("shop%d" % idx, "err", 0.26)
            self.sfx("ui_deny")
            self.notify("You cannot carry any more %s." % info["name"], (255, 150, 120))
            return False
        self.ui_cooldown = 0.24
        p.gold -= info["price"]
        p.add_item(key, 1)
        self.trigger_ui_anim("shop%d" % idx, "ok", 0.28)
        self.ui_gold_fx.append(["-%d gold" % info["price"], 0.65, 0.65, idx])
        self.sfx("buy")
        self.notify("Bought %s for %d gold." % (info["name"], info["price"]), (255, 226, 150))
        return True

    def _smith_cost(self, kind):
        p = self.player
        if p is None:
            return None
        lvl = p.weapon_lvl if kind == "weapon" else p.armor_lvl
        if lvl >= 10:
            return None
        if kind == "weapon":
            return {"gold": 55 + 50 * lvl, "iron": 1 + lvl, "ember": lvl // 2, "crystal": max(0, lvl - 2)}
        return {"gold": 50 + 45 * lvl, "iron": 1 + lvl, "ember": max(0, lvl - 2), "crystal": lvl // 2}

    def smith_cost(self, kind):
        return self._smith_cost(kind)

    def _can_afford_smith(self, cost):
        p = self.player
        if p is None or cost is None:
            return False
        if p.gold < cost["gold"]:
            return False
        for mat in ("iron", "ember", "crystal"):
            if p.inventory.get(mat, 0) < cost[mat]:
                return False
        return True

    def can_upgrade(self, kind):
        return self._can_afford_smith(self._smith_cost(kind))

    def _upgrade(self, kind):
        p = self.player
        cost = self._smith_cost(kind)
        akey = "smith_" + kind
        if p is None or self.ui_cooldown > 0.0:
            return False
        if cost is None:
            self.ui_cooldown = 0.22
            self.trigger_ui_anim(akey, "err", 0.26)
            self.sfx("ui_deny")
            self.notify("Already at masterwork rank.", (255, 200, 130))
            return False
        if not self._can_afford_smith(cost):
            self.ui_cooldown = 0.22
            self.trigger_ui_anim(akey, "err", 0.26)
            self.sfx("ui_deny")
            self.notify("Not enough gold or materials for that upgrade.", (255, 150, 120))
            return False
        # Extra click-confirm for expensive upgrades or rare materials
        is_expensive = (cost["gold"] >= 150 or cost["crystal"] > 0)
        if is_expensive and self._smith_confirm != kind:
            self._smith_confirm = kind
            self.ui_cooldown = 0.20
            self.trigger_ui_anim(akey, "gold", 0.24)
            self.sfx("ui_select")
            self.notify("Click again to confirm %s upgrade (%dg)." % (kind.title(), cost["gold"]), (255, 224, 150))
            return False
        self._smith_confirm = None
        self.ui_cooldown = 0.28
        p.gold -= cost["gold"]
        for mat in ("iron", "ember", "crystal"):
            if cost[mat]:
                p.add_item(mat, -cost[mat])
        if kind == "weapon":
            p.weapon_lvl += 1
            lvl = p.weapon_lvl
        else:
            p.armor_lvl += 1
            lvl = p.armor_lvl
        p.recalc()
        p.heal(p.max_hp * 0.2)
        p.restore_mp(p.max_mp * 0.2)
        self.trigger_ui_anim(akey, "gold", 0.30)
        self.sfx("smith")
        self.notify("%s upgraded to +%d." % ("Weapon" if kind == "weapon" else "Armor", lvl), (255, 200, 130))
        return True

    def upgrade_weapon(self):
        if getattr(self, "diff", None) == "maniac":
            self.notify("Maniac: Blunt Sword cannot be upgraded.", (240, 120, 120))
            self.sfx("deny")
            return False
        return self._upgrade("weapon")

    def upgrade_armor(self):
        return self._upgrade("armor")

    # ---------------------------------------------------------------- waystone travel
    def _travel_destinations(self):
        return [ws for ws in self.waystones if ws.unlocked]

    def travel_to(self, ws):
        p = self.player
        if p is None or ws is None or not ws.unlocked:
            return False
        tx, ty = ws.tx, ws.ty
        spot = None
        for (ox, oy) in ((0.0, 1.6), (1.5, 0.9), (-1.5, 0.9), (0.0, -1.7), (1.8, 1.9), (-1.8, 1.9), (2.2, 0.2), (-2.2, 0.2)):
            cx, cy = (tx + ox) * TILE, (ty + oy) * TILE
            rect = pygame.Rect(int(cx - 10), int(cy - 12), 20, 12)
            if self.world.tile_at_px(cx, cy - 6.0) in BLOCK_TILES or self.world.rect_collides(rect):
                continue
            if any(g.rect.colliderect(rect) for g in self.gates if not g.opened):
                continue
            spot = (cx, cy)
            break
        if spot is None:
            nw = self.world.nearest_walkable(int(tx), int(ty), 6)
            if nw is None:
                return False
            spot = ((nw[0] + 0.5) * TILE, (nw[1] + 0.5) * TILE + 6.0)
        px, py = p.x, p.y
        self.add_ring(px, py - 12.0, 54, (140, 220, 255), 0.45, 5)
        self.burst(px, py - 18.0, 22, (140, 220, 255), speed=150.0, life=0.5, glow=True)
        p.x, p.y = spot
        p.iframes = max(p.iframes, 0.6)
        self.camera.update(p.x, p.y, self.world, 0.0, snap=True)
        self.add_ring(p.x, p.y - 12.0, 62, (140, 220, 255), 0.5, 5)
        self.burst(p.x, p.y - 18.0, 26, (160, 230, 255), speed=160.0, life=0.55, glow=True)
        self.sfx("travel", p.x, p.y)
        reset_n = self.respawn_zone_enemies(center_zone=ws.zone)
        self.state = "play"
        self.ui_hot = {}
        self.frost_bg = None
        vi = self._is_vi()
        sub = (
            ("%s · %d quái khu vực hồi sinh" % (ZONE_NAMES.get(ws.zone, ""), reset_n)) if vi
            else ("%s · %d nearby foes stirred" % (ZONE_NAMES.get(ws.zone, ""), reset_n))
        )
        self.start_loading(
            ("Đang dịch chuyển tới %s" if vi else "Traveling to %s") % ws.name,
            sub,
            dur=1.15,
            kind="waystone",
        )
        self.notify("The waystone carries you to %s." % ws.name, (140, 220, 255))
        return True

    def _is_vi(self):
        try:
            return self.settings.gfx.get("language", "en") == "vi"
        except Exception:
            return False

    def _on_slots_hot(self, key):
        confirm = getattr(self, "slots_confirm", None)
        if key == "slots_confirm_no":
            self.slots_confirm = None
            self.sfx("ui_back")
            return
        if key == "slots_confirm_yes":
            if confirm is None:
                return
            action, slot = confirm
            self.slots_confirm = None
            if action == "delete":
                if self.delete_save(slot):
                    self.sfx("ui_back")
                    msg = ("Đã xoá Slot %02d." if self._is_vi() else "Deleted Slot %02d.") % slot
                    self.notify(msg, (248, 170, 150))
                else:
                    self.sfx("ui_deny")
            elif action == "overwrite":
                if self.save_game(slot=slot):
                    self.sfx("save")
                    msg = ("Đã lưu vào Slot %02d." if self._is_vi() else "Saved to Slot %02d.") % slot
                    self.notify(msg, (150, 230, 180))
                else:
                    self.sfx("ui_deny")
                    msg = ("Không thể lưu game." if self._is_vi() else "Could not save the game.")
                    self.notify(msg, (255, 150, 120))
            return
        if confirm is not None:
            return
        if key == "slots_back":
            self.close_save_slots()
            return
        if key == "slots_up":
            self.slots_selected = (self.slots_selected - 2) % SAVE_SLOT_COUNT
            self.sfx("ui_move")
            return
        if key == "slots_down":
            self.slots_selected = (self.slots_selected + 2) % SAVE_SLOT_COUNT
            self.sfx("ui_move")
            return
        if key == "slots_left":
            self.slots_selected = (self.slots_selected - 1) % SAVE_SLOT_COUNT
            self.sfx("ui_move")
            return
        if key == "slots_right":
            self.slots_selected = (self.slots_selected + 1) % SAVE_SLOT_COUNT
            self.sfx("ui_move")
            return
        if key.startswith("save_slot_") and key[10:].isdigit():
            idx = int(key[10:]) - 1
            if 0 <= idx < SAVE_SLOT_COUNT:
                if self.slots_selected == idx:
                    self._trigger_slot_primary(idx + 1)
                else:
                    self.slots_selected = idx
                    self.sfx("ui_move")
            return
        if key == "slots_primary":
            self._trigger_slot_primary(self.slots_selected + 1)
            return
        if key == "slots_delete":
            slot = self.slots_selected + 1
            meta = self.save_slots_meta[slot - 1] if 0 <= slot - 1 < len(self.save_slots_meta) else None
            if meta is None:
                self.sfx("ui_deny")
                return
            if meta.get("legacy") and not os.path.isfile(self._slot_json_path(slot)):
                self.sfx("ui_deny")
                msg = ("File savegame.json cũ được giữ nguyên để tương thích." if self._is_vi()
                       else "Legacy savegame.json is protected and cannot be deleted here.")
                self.notify(msg, (255, 204, 140))
                return
            self.slots_confirm = ("delete", slot)
            self.sfx("ui_select")

    def _trigger_slot_primary(self, slot):
        mode = getattr(self, "slots_mode", "load")
        meta = self.save_slots_meta[slot - 1] if 0 <= slot - 1 < len(self.save_slots_meta) else None
        if mode == "save":
            if meta is not None:
                self.slots_confirm = ("overwrite", slot)
                self.sfx("ui_select")
                return
            if self.save_game(slot=slot):
                self.sfx("save")
                msg = ("Đã lưu vào Slot %02d." if self._is_vi() else "Saved to Slot %02d.") % slot
                self.notify(msg, (150, 230, 180))
            else:
                self.sfx("ui_deny")
                msg = ("Không thể lưu game." if self._is_vi() else "Could not save the game.")
                self.notify(msg, (255, 150, 120))
        else:
            if meta is None:
                self.sfx("ui_deny")
                return
            if self.load_game(slot=slot):
                self.sfx("ui_select")
            else:
                self.sfx("ui_deny")
                msg = ("Slot %02d bị lỗi hoặc không đọc được." if self._is_vi()
                       else "Slot %02d is corrupted or unreadable.") % slot
                self.notify(msg, (255, 150, 120))

    def quick_save(self, silent=False):
        slot = max(1, min(SAVE_SLOT_COUNT, int(getattr(self, "active_slot", 1))))
        ok = self.save_game(slot=slot)
        if ok:
            self.sfx("save")
            if not silent:
                msg = ("Đã lưu nhanh vào Slot %02d." if self._is_vi() else "Quick saved to Slot %02d.") % slot
                self.notify(msg, (150, 230, 180))
        else:
            self.sfx("ui_deny")
            msg = ("Không thể lưu game." if self._is_vi() else "Could not save the game.")
            self.notify(msg, (255, 150, 120))
        return ok

    def quick_load(self):
        slot = max(1, min(SAVE_SLOT_COUNT, int(getattr(self, "active_slot", 1))))
        ok = self.load_game(slot=slot)
        if not ok:
            self.sfx("ui_deny")
            msg = ("Không tìm thấy bản lưu hợp lệ." if self._is_vi() else "No valid save found.")
            self.notify(msg, (255, 150, 120))
        return ok

    # ---------------------------------------------------------------- save / load (10 slots + thumbnails, schema v2)
    def _slot_json_path(self, slot):
        return os.path.join(SAVES_DIR, "slot_%02d.json" % int(slot))

    def _slot_thumb_path(self, slot):
        return os.path.join(SAVES_DIR, "slot_%02d.png" % int(slot))

    def _slot_read_path(self, slot):
        slot = int(slot)
        p = self._slot_json_path(slot)
        if os.path.isfile(p):
            return p, False
        if slot == 1 and os.path.isfile(SAVE_PATH):
            return SAVE_PATH, True
        return p, False

    def _atomic_write_json(self, path, data):
        tmp = path + ".tmp"
        folder = os.path.dirname(path)
        if folder and not os.path.isdir(folder):
            os.makedirs(folder, exist_ok=True)
        try:
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(data, f, separators=(",", ":"))
                f.flush()
                try:
                    os.fsync(f.fileno())
                except Exception:
                    pass
            os.replace(tmp, path)
            return True
        except Exception:
            try:
                if os.path.isfile(tmp):
                    os.remove(tmp)
            except Exception:
                pass
            return False

    def _save_slot_thumbnail(self, slot, src_surface=None):
        slot = int(slot)
        src = src_surface
        if src is None:
            if self.state == "play" and self.screen is not None:
                src = self.screen
            elif getattr(self, "_last_play_frame", None) is not None:
                src = self._last_play_frame
            elif self.screen is not None:
                src = self.screen
        if src is None:
            return False
        tpath = self._slot_thumb_path(slot)
        tmp = tpath + ".tmp.png"
        try:
            os.makedirs(SAVES_DIR, exist_ok=True)
            try:
                thumb = pygame.transform.smoothscale(src, THUMB_SIZE)
            except Exception:
                thumb = pygame.transform.scale(src, THUMB_SIZE)
            pygame.image.save(thumb, tmp)
            os.replace(tmp, tpath)
            try:
                self._thumb_cache[slot] = thumb.convert()
            except Exception:
                self._thumb_cache[slot] = thumb
            return True
        except Exception:
            try:
                if os.path.isfile(tmp):
                    os.remove(tmp)
            except Exception:
                pass
            return False

    def get_slot_thumbnail(self, slot):
        slot = int(slot)
        if slot in self._thumb_cache:
            return self._thumb_cache[slot]
        tpath = self._slot_thumb_path(slot)
        if not os.path.isfile(tpath):
            self._thumb_cache[slot] = None
            return None
        try:
            surf = pygame.image.load(tpath)
            try:
                surf = surf.convert()
            except Exception:
                pass
            self._thumb_cache[slot] = surf
            return surf
        except Exception:
            self._thumb_cache[slot] = None
            return None

    def _read_slot_meta(self, slot):
        path, is_legacy = self._slot_read_path(slot)
        if not os.path.isfile(path):
            return None
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if not isinstance(data, dict) or data.get("v") not in (1, SAVE_SCHEMA_VERSION):
                return None
            pl = data.get("player")
            if not isinstance(pl, dict):
                return None
            cls_i = int(data.get("cls", 0)) % 3
            diff = str(data.get("diff", "normal"))
            if diff not in DIFF_NAMES:
                diff = "normal"
            map_id = str(data.get("map_id", "citadel"))
            if map_id not in FOG_MAP_IDS:
                map_id = "citadel"
            zone = data.get("zone")
            zone_name = str(data.get("zone_name", "") or "")
            if not zone_name and isinstance(zone, int):
                zone_name = ZONE_NAMES.get(zone, "")
            saved_at = str(data.get("saved_at", "") or "")
            if not saved_at:
                try:
                    import time as _t
                    saved_at = _t.strftime("%Y-%m-%d %H:%M", _t.localtime(os.path.getmtime(path)))
                except Exception:
                    saved_at = ""
            try:
                mtime = os.path.getmtime(path)
            except Exception:
                mtime = 0.0
            return {
                "slot": int(slot),
                "cls": cls_i,
                "cls_name": CLASS_NAMES[cls_i],
                "diff": diff,
                "level": max(1, int(pl.get("level", 1))),
                "relics": len(data.get("relics", [])) if isinstance(data.get("relics"), list) else 0,
                "playtime": max(0.0, float(data.get("playtime", 0.0))),
                "map_id": map_id,
                "zone_name": zone_name,
                "saved_at": saved_at,
                "mtime": mtime,
                "v": int(data.get("v", 1)),
                "legacy": bool(is_legacy),
                "has_thumb": os.path.isfile(self._slot_thumb_path(slot)),
            }
        except Exception:
            return None

    def _refresh_save_meta(self):
        slots = []
        latest = None
        for s in range(1, SAVE_SLOT_COUNT + 1):
            meta = self._read_slot_meta(s)
            slots.append(meta)
            if meta is not None:
                if latest is None or meta.get("mtime", 0.0) >= latest.get("mtime", 0.0):
                    latest = meta
        self.save_slots_meta = slots
        self.has_save = latest is not None
        self.save_meta = latest

    def _pick_default_load_slot(self):
        cur = max(1, min(SAVE_SLOT_COUNT, int(getattr(self, "active_slot", 1))))
        if self._read_slot_meta(cur) is not None:
            return cur
        if self.save_meta is not None:
            return int(self.save_meta.get("slot", 1))
        self._refresh_save_meta()
        if self.save_meta is not None:
            return int(self.save_meta.get("slot", 1))
        return cur

    def _read_save(self, slot=None):
        if slot is None:
            slot = self._pick_default_load_slot()
        path, _is_legacy = self._slot_read_path(slot)
        try:
            if not os.path.isfile(path):
                return None
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if not isinstance(data, dict) or data.get("v") not in (1, SAVE_SCHEMA_VERSION):
                return None
            if not isinstance(data.get("player"), dict):
                return None
            data.setdefault("map_id", "citadel")
            data.setdefault("flags", {})
            data.setdefault("relics", [])
            data.setdefault("defeated", [])
            data.setdefault("waystones", ["village"])
            data.setdefault("discovered", [])
            data.setdefault("visited_zones", [])
            data.setdefault("fog_maps", {})
            data.setdefault("zone", 0)
            data.setdefault("zone_name", "")
            data.setdefault("saved_at", "")
            return data
        except Exception:
            return None

    def save_game(self, slot=None, thumb_surface=None):
        p = self.player
        if p is None:
            return False
        if slot is None:
            slot = max(1, min(SAVE_SLOT_COUNT, int(getattr(self, "active_slot", 1))))
        else:
            slot = max(1, min(SAVE_SLOT_COUNT, int(slot)))
        try:
            import time as _t
            saved_at = _t.strftime("%Y-%m-%d %H:%M:%S")
            data = {
                "v": SAVE_SCHEMA_VERSION,
                "slot": slot,
                "saved_at": saved_at,
                "diff": self.diff,
                "cls": int(p.cls) % 3,
                "playtime": round(float(self.time), 2),
                "kills": int(self.kills),
                "flags": {str(k): (bool(v) if isinstance(v, bool) else v) for k, v in self.flags.items()},
                "relics": sorted(self.relics),
                "defeated": sorted(self.defeated),
                "waystones": sorted(self.waystones_unlocked),
                "discovered": sorted(self.discovered),
                "visited_zones": sorted(self.visited_zones),
                "map_id": self.map_id,
                "map_v": CITADEL_MAP_V,
                "zone": int(getattr(self, "zone", 0)),
                "zone_name": str(getattr(self, "zone_name", "") or ZONE_NAMES.get(getattr(self, "zone", 0), "")),
                "fog_maps": {mid: self._encode_fog_grid(self.fog_maps[mid]) for mid in FOG_MAP_IDS if mid in getattr(self, "fog_maps", {})},
                "player": {
                    "x": round(float(p.x), 2), "y": round(float(p.y), 2),
                    "level": int(p.level), "xp": round(float(p.xp), 3), "xp_next": int(p.xp_next),
                    "gold": int(p.gold), "hp": round(float(p.hp), 2), "mp": round(float(p.mp), 2),
                    "stamina": round(float(p.stamina), 2),
                    "weapon_lvl": int(p.weapon_lvl), "armor_lvl": int(p.armor_lvl),
                    "inventory": {str(k): int(v) for k, v in p.inventory.items() if int(v) > 0},
                    "quick": list(p.quick)[:4],
                    "perks": {str(k): int(v) for k, v in p.perks.items() if int(v) > 0},
                    "relic_power": round(float(p.relic_power), 5),
                    "relic_guard": int(p.relic_guard),
                    "relic_hp": int(p.relic_hp),
                },
            }
            if not self._atomic_write_json(self._slot_json_path(slot), data):
                return False
            self._save_slot_thumbnail(slot, src_surface=thumb_surface)
            self.active_slot = slot
            self._refresh_save_meta()
            return True
        except Exception:
            return False

    def delete_save(self, slot):
        slot = max(1, min(SAVE_SLOT_COUNT, int(slot)))
        removed = False
        for path in (self._slot_json_path(slot), self._slot_thumb_path(slot)):
            try:
                if os.path.isfile(path):
                    os.remove(path)
                    removed = True
            except Exception:
                pass
        self._thumb_cache.pop(slot, None)
        self._refresh_save_meta()
        return removed

    def load_game(self, slot=None):
        if slot is None:
            slot = self._pick_default_load_slot()
        else:
            slot = max(1, min(SAVE_SLOT_COUNT, int(slot)))
        data = self._read_save(slot=slot)
        if data is None:
            self._refresh_save_meta()
            return False
        try:
            pl = data["player"]
            cls_i = int(data.get("cls", 0)) % 3
            diff = data.get("diff", "normal")
            if diff not in DIFFICULTY:
                diff = "normal"
            flags = data.get("flags", {})
            if not isinstance(flags, dict):
                flags = {}
            flags = {str(k): v for k, v in flags.items()}
            relics = [str(x) for x in data.get("relics", []) if str(x) in ("ash", "thorn", "tide")]
            defeated = [str(x) for x in data.get("defeated", [])]
            # Legacy savegame compatibility: map old artorias_gate -> nolan_gate
            if "artorias_gate" in defeated and "nolan_gate" not in defeated:
                defeated.append("nolan_gate")
            if flags.get("artorias_gate_defeated") and not flags.get("nolan_gate_defeated"):
                flags["nolan_gate_defeated"] = True
            wson = [str(x) for x in data.get("waystones", [])]
            if "village" not in wson:
                wson.append("village")
            discovered = [str(x) for x in data.get("discovered", [])]
            saved_map_id = str(data.get("map_id", "citadel"))
            if saved_map_id not in FOG_MAP_IDS:
                saved_map_id = "citadel"
            if saved_map_id == "mirewood":
                if getattr(self, "_citadel_world", None) is None:
                    self._citadel_world = WorldMap()
                if self.mirewood_world is None:
                    self.mirewood_world = MirewoodWorld()
                self.world = self.mirewood_world
                if hasattr(self, 'camera') and self.camera is not None:
                    self.camera.world = self.world
            elif saved_map_id == "highland":
                if self.highland_world is None:
                    self.highland_world = HighlandWorld()
                if flags.get("fortress_gate_open", False):
                    for pr in getattr(self.highland_world, "props", ()):
                        if getattr(pr, "kind", "") == "fortress_gate":
                            pr.removed = True
                self.world = self.highland_world
                if hasattr(self, 'camera') and self.camera is not None:
                    self.camera.world = self.world
            elif saved_map_id == "maniac":
                from maniac_world import ManiacWorld
                self.world = ManiacWorld()
                if hasattr(self, 'camera') and self.camera is not None:
                    self.camera.world = self.world
            if hasattr(self, 'camera') and self.camera is not None:
                self.camera.world = self.world
            else:
                if getattr(self, "_citadel_world", None) is None:
                    self._citadel_world = WorldMap()
                self.world = self._citadel_world
                if hasattr(self, 'camera') and self.camera is not None:
                    self.camera.world = self.world
            self.map_id = saved_map_id
            self._reset_run(cls_i, diff, flags=flags, relics=relics, defeated=defeated,
                            wson=wson, discovered=discovered)
            if hasattr(self, "_rebuild_water_cache"):
                self._rebuild_water_cache()
            p = self.player
            p.level = max(1, min(MAX_LEVEL, int(pl.get("level", 1))))
            p.xp = max(0.0, float(pl.get("xp", 0.0)))
            p.xp_next = max(10, int(pl.get("xp_next", 42)))
            p.gold = max(0, int(pl.get("gold", 0)))
            p.weapon_lvl = max(0, min(10, int(pl.get("weapon_lvl", 0))))
            p.armor_lvl = max(0, min(10, int(pl.get("armor_lvl", 0))))
            p.relic_power = max(0.0, float(pl.get("relic_power", 0.0)))
            p.relic_guard = max(0, int(pl.get("relic_guard", 0)))
            p.relic_hp = max(0, int(pl.get("relic_hp", 0)))
            inv = pl.get("inventory", {})
            p.inventory = {}
            if isinstance(inv, dict):
                for k, v in inv.items():
                    if k in ITEMS and int(v) > 0:
                        p.inventory[str(k)] = min(99, int(v))
            quick = pl.get("quick", [])
            q = ["potion_hp", "potion_mp", "potion_stamina", "elixir"]
            if isinstance(quick, list):
                for i in range(min(4, len(quick))):
                    k = quick[i]
                    if k in ITEMS and ITEMS[k]["kind"] == "consumable":
                        q[i] = k
            p.quick = q
            perks = pl.get("perks", {})
            p.perks = {}
            if isinstance(perks, dict):
                for k, v in perks.items():
                    if k in PERKS and int(v) > 0:
                        p.perks[str(k)] = min(99, int(v))
            p.recalc()
            p.hp = max(1.0, min(float(p.max_hp), float(pl.get("hp", p.max_hp))))
            p.mp = max(0.0, min(float(p.max_mp), float(pl.get("mp", p.max_mp))))
            p.stamina = max(0.0, min(float(p.max_stamina), float(pl.get("stamina", p.max_stamina))))
            px, py = float(pl.get("x", self.world.player_start[0])), float(pl.get("y", self.world.player_start[1]))
            saved_map_v = int(data.get("map_v", 1))
            if saved_map_id == "citadel" and saved_map_v < CITADEL_MAP_V:
                px += CITADEL_OFFSET_X * TILE
                py += CITADEL_OFFSET_Y * TILE
            rect = pygame.Rect(int(px - 10), int(py - 12), 20, 12)
            if (self.world.tile_at_px(px, py - 6.0) in BLOCK_TILES or self.world.rect_collides(rect)
                    or any(g.rect.colliderect(rect) for g in self.gates if not g.opened)):
                px, py = self.world.player_start
            p.x, p.y = px, py
            self.kills = max(0, int(data.get("kills", 0)))
            self.time = max(0.0, float(data.get("playtime", 0.0)))
            self.zone = self.world.zone_at(p.x, p.y - 6.0)
            self.zone_name = ZONE_NAMES.get(self.zone, "")
            self.visited_zones = set(data.get("visited_zones", [self.zone]))
            self.visited_zones.add(self.zone)
            self.zone_banner_t = 2.2
            raw_fog = data.get("fog_maps")
            self._reset_fog_maps()
            if isinstance(raw_fog, dict):
                for mid in FOG_MAP_IDS:
                    if mid in raw_fog:
                        dec_grid, dec_cnt = self._decode_fog_grid(raw_fog.get(mid), map_id=mid)
                        if dec_grid is not None:
                            self.fog_maps[mid] = dec_grid
                            self._fog_explored_counts[mid] = dec_cnt
            self._ensure_fog_maps()
            self._fog_last_tile = None
            self._fog_dirty = True
            self._fog_version += 1
            self._update_fog_of_war(force=True)
            self.camera.update(p.x, p.y, self.world, 0.0, snap=True)
            self.active_slot = slot
            self.slots_confirm = None
            self.state = "play"
            self.ui_hot = {}
            self.frost_bg = None
            self.dialogue = None
            self.death_t = 0.0
            self.audio.start_ambient()
            vi = self._is_vi()
            map_label = MAP_DISPLAY_NAMES.get(self.map_id, self.map_id.title())
            self.start_loading(
                ("Đang tải bản lưu (Slot %02d)" if vi else "Loading Journey (Slot %02d)") % slot,
                "%s · %s" % (map_label, self.zone_name or ""),
                dur=1.2,
                kind="load",
            )
            return True
        except Exception:
            return False


    # ---------------------------------------------------------------- VFX / world helpers
    def solid_extras(self):
        locked_bosses = {
            getattr(e, "id", None)
            for e in getattr(self, "enemies", ())
            if getattr(e, "alive", False) and getattr(e, "is_boss", False) and getattr(e, "arena_lock", False)
        }
        out = []
        for g in self.gates:
            if g.training and getattr(self, "training_active", False):
                g.locked = True
                g.opened = False
                out.append(g.rect)
                continue
            if g.fog and g.boss_id and g.boss_id in locked_bosses:
                g.locked = True
                out.append(g.rect)
                continue
            if g.is_solid():
                out.append(g.rect)
        return out

    def start_training(self):
        if self.training_active:
            return
        self.training_active = True
        for g in self.gates:
            if getattr(g, "training", False):
                g.locked = True
                g.opened = False
                self.sfx("gate", g.x, g.y)
        off_y = getattr(self.world, "offset_y", 0)
        mob = make_enemy(dict(id="training_slime", kind="slime", tx=27.0, ty=41.5 + off_y, zone=Z_VILLAGE, is_training=True), self.difficulty, self)
        self.enemies.append(mob)
        self.training_enemy = mob
        # Nudge player safely south of fog gate if standing on doorway threshold
        if self.player is not None and self.player.y < (35.6 + off_y) * TILE:
            self.player.y = (35.8 + off_y) * TILE
        self.notify("Training started! Fog Gate sealed. Defeat the Slime or talk to Garrick.", (255, 220, 140))

    def end_training(self, completed=False):
        if not self.training_active:
            return
        self.training_active = False
        self.enemies = [e for e in self.enemies if not getattr(e, "is_training", False)]
        self.training_enemy = None
        for g in self.gates:
            if getattr(g, "training", False):
                g.locked = False
                g.opened = True
                self.sfx("gate", g.x, g.y)
        if completed and not self.flags.get("training_done"):
            self.flags["training_done"] = True
            if self.player is not None:
                self.player.add_item("potion_hp", 1)
                self.player.gold += 25
            self.notify("Training complete! +1 Health Potion, +25g. Fog Gate opened!", (140, 240, 165))
        else:
            self.notify("Training Fog Gate opened.", (200, 225, 255))

    def spawn_text(self, x, y, text, color=(255, 255, 255), size=18, crit=False):
        it = self.texts.spawn()
        if it is not None:
            it.init(x, y, text, color, size, crit)
        return it

    def add_ring(self, x, y, radius, color, life=0.35, width=4):
        it = self.rings.spawn()
        if it is not None:
            it.init(x, y, radius, color, life, width)
        return it

    def add_slash(self, x, y, angle, radius, color, life=0.16, follow=None, span=140, width=None):
        it = self.slashes.spawn()
        if it is not None:
            it.init(x, y, angle, radius, color, life, follow, span, width)
        return it

    def add_afterimage(self, actor):
        it = self.afterimages.spawn()
        if it is not None:
            it.init(actor)
        return it

    def burst(self, x, y, count, color, speed=120.0, life=0.4, size=3.0, grav=0.0, glow=False,
              drag=0.9, kind="spark"):
        if _IS_ANDROID and getattr(self.settings, "preset", "low") == "low":
            return
        col = tuple(color[:3])
        base_n = int(count)
        try:
            dens = max(0.0, float(self.settings.gfx.get("particle_density", 1.0)))
        except Exception:
            dens = 1.0
        fps_cur = float(getattr(self, "fps", 60.0) or 60.0)
        if 1.0 < fps_cur < 45.0:
            dens *= 0.6
        max_active = max(40, int(280 * max(0.25, dens)))
        cur_active = 0
        for _pt in self.particles.items:
            if _pt.active:
                cur_active += 1
        if cur_active >= max_active:
            return 0
        n = min(max_active - cur_active, int(round(base_n * dens)))
        if base_n > 0 and dens > 0.0 and n < 1:
            n = 1
        for _ in range(n):
            it = self.particles.spawn()
            if it is None:
                break
            a = random.random() * math.tau
            sp = float(speed) * random.uniform(0.3, 1.0)
            it.init(x, y, math.cos(a) * sp, math.sin(a) * sp,
                    float(life) * random.uniform(0.6, 1.15), col,
                    float(size) * random.uniform(0.65, 1.3), grav, drag, glow, kind)
        return n

    def spawn_projectile(self, kind, x, y, vx, vy, damage, owner, **kw):
        it = self.projectiles.spawn()
        if it is None:
            return None
        it.init(kind, x, y, vx, vy, damage, owner, **kw)
        return it

    def spawn_drop(self, x, y, kind, value, vx=0.0, vy=0.0):
        it = self.drops.spawn()
        if it is None and kind in ("item", "heal"):
            # Never lose a relic, potion, or item if pool is saturated by gold coins
            oldest = None
            for cand in self.drops.items:
                if cand.active and cand.kind == "gold":
                    if oldest is None or cand.age > oldest.age:
                        oldest = cand
            if oldest is not None:
                it = oldest
        if it is None:
            return None
        p = getattr(self, "player", None)
        px = p.x if p is not None else None
        py = p.y if p is not None else None
        world = getattr(self, "world", None)
        extra = self.solid_extras() if hasattr(self, "solid_extras") else None
        sx, sy = find_safe_drop_pos(world, x, y, extra=extra, max_radius=3, prefer_x=px, prefer_y=py)
        # Lightly separate overlapping drops spawned at the same moment (O(N) only on spawn)
        sep_x, sep_y = 0.0, 0.0
        for other in self.drops.items:
            if not other.active or other is it:
                continue
            dx = sx - other.x
            dy = sy - other.y
            d2 = dx * dx + dy * dy
            if d2 < 169.0:  # within 13 px
                if d2 < 0.25:
                    ang = random.random() * math.tau
                    dx, dy = math.cos(ang), math.sin(ang)
                    d = 1.0
                else:
                    d = math.sqrt(d2)
                push = (13.0 - d) * 0.65
                sep_x += (dx / d) * push
                sep_y += (dy / d) * push
        if sep_x or sep_y:
            cand_x = sx + max(-10.0, min(10.0, sep_x))
            cand_y = sy + max(-10.0, min(10.0, sep_y))
            if world is None or not drop_is_blocked(world, cand_x, cand_y, extra):
                sx, sy = cand_x, cand_y
            vx = float(vx) + max(-32.0, min(32.0, sep_x * 2.8))
            vy = float(vy) + max(-32.0, min(32.0, sep_y * 2.8))
        vx, vy = pick_open_drop_velocity(world, sx, sy, vx, vy, extra=extra, prefer_x=px, prefer_y=py)
        it.active = True
        it.init(sx, sy, kind, value, vx, vy)
        return it

    def get_nearest_enemy(self, x, y, max_dist=1e9, exclude=None):
        best = None
        bd = float(max_dist)
        for e in self.enemies:
            if not e.alive:
                continue
            if exclude is not None:
                if e is exclude or (isinstance(exclude, str) and (e.id == exclude or e.kind == exclude)):
                    continue
                if not isinstance(exclude, str):
                    try:
                        if e in exclude or e.id in exclude:
                            continue
                    except TypeError:
                        pass
            d = math.hypot(e.x - x, e.y - y)
            if d < bd:
                bd = d
                best = e
        return best

    # ---------------------------------------------------------------- combat resolution
    def _roll_crit(self, crit_chance=None):
        p = self.player
        chance = p.crit if (crit_chance is None and p is not None) else float(crit_chance or 0.0)
        return random.random() < chance

    def _apply_to_enemy(self, e, amount, kb=(0.0, 0.0), crit_allowed=True, source="melee",
                        stun=0.0, fixed_crit=None, crit_chance=None, heavy=False):
        p = self.player
        if not e.alive:
            return 0
        if getattr(self, "dev_ohko", False):
            amount = max(amount, float(getattr(e, "max_hp", 100.0)) * 10.0)
        if crit_allowed:
            if fixed_crit is None:
                crit = self._roll_crit(crit_chance)
                if crit:
                    amount = amount * (p.crit_mult if p is not None else 1.5)
            else:
                crit = bool(fixed_crit)
                if crit and p is not None:
                    amount = amount * p.crit_mult
        else:
            crit = False
        if e.invuln_t <= 0.0:
            if hasattr(e, "apply_poise_stun"):
                e.apply_poise_stun(stun, self, heavy=heavy, source=source)
            elif stun > 0.0:
                e.stun_t = max(e.stun_t, float(stun))
        was_alive = e.alive
        dealt = e.take_damage(amount, self, crit=crit, kb=kb, source=source)
        if dealt > 0:
            if crit:
                self.sfx("crit_hit", 0.78)
                self.hitstop(0.048)
                self.camera.shake(4.0)
            if was_alive and not e.alive:
                self.hitstop(0.072 if getattr(e, "is_boss", False) else 0.045)
                self.camera.shake(6.5 if getattr(e, "is_boss", False) else 3.2)
            if p is not None:
                if p.lifesteal > 0.0:
                    p.heal(dealt * p.lifesteal)
                p.on_hit_landed(self, 1)
        return dealt

    def hit_enemies_arc(self, x, y, angle, radius, span_deg, dmg, knockback=120.0, heavy=False,
                        stun=0.0, source="melee", crit_chance=None):
        half = math.radians(span_deg) * 0.5
        hits = 0
        for e in self.enemies:
            if not e.alive:
                continue
            dx, dy = e.x - x, e.y - 8.0 - y
            d = math.hypot(dx, dy)
            if d > radius + e.radius:
                continue
            if d > e.radius + 12.0:
                diff = (math.atan2(dy, dx) - angle + math.pi) % math.tau - math.pi
                if abs(diff) > half:
                    continue
            # face direction should not push the target through the attacker
            nx, ny = (dx / d, dy / d) if d > 0.5 else (math.cos(angle), math.sin(angle))
            kb = (nx * knockback, ny * knockback * 0.8)
            dealt = self._apply_to_enemy(e, dmg, kb=kb, source=source, stun=stun, crit_chance=crit_chance, heavy=heavy)
            if dealt > 0:
                hits += 1
                if heavy and e.alive and not (hasattr(e, "_uses_poise") and e._uses_poise()) and e.stun_t < 0.35:
                    e.stun_t = max(e.stun_t, 0.28)
        if hits > 0:
            self.hitstop(0.045 if heavy else 0.025)
            self.camera.shake(5.2 if heavy else 2.2)
        return hits

    def hit_enemies_circle(self, x, y, radius, dmg, knockback=160.0, stun=0.0, source="aoe",
                           crit_chance=None):
        hits = 0
        for e in self.enemies:
            if not e.alive:
                continue
            dx, dy = e.x - x, e.y - 8.0 - y
            d = math.hypot(dx, dy)
            if d > radius + e.radius:
                continue
            nx, ny = (dx / d, dy / d) if d > 0.5 else (0.0, -1.0)
            kb = (nx * knockback, ny * knockback * 0.8)
            dealt = self._apply_to_enemy(e, dmg, kb=kb, source=source, stun=stun, crit_chance=crit_chance)
            if dealt > 0:
                hits += 1
        if hits > 0:
            self.hitstop(0.042)
            self.camera.shake(3.8)
        return hits

    def damage_player(self, amount, sx=None, sy=None, kind="hit"):
        p = self.player
        if p is None or not p.alive or getattr(self, "dev_god", False):
            return 0.0
        hp_before = p.hp
        parry_before = p.parry_t
        amt = p.take_damage(amount, self, sx=sx, sy=sy, kind=kind)
        if amt > 0.0:
            if self.training_active and p.hp <= 0.0:
                p.hp = 1.0
                p.alive = True
            heavy_hit = (amt >= p.max_hp * 0.25)
            self.camera.shake(min(14.0, (5.5 if heavy_hit else 3.0) + amt * 0.25))
            self.hitstop(0.03)
            txt_col = (255, 48, 48) if heavy_hit else (255, 110, 100)
            self.spawn_text(p.x, p.y - 46.0, "-%d" % int(round(amt)), txt_col, 24 if heavy_hit else 20, True)
            self.burst(p.x, p.y - 16.0, 10 if heavy_hit else 8, (220, 70, 70), speed=140.0, life=0.35, grav=160.0)
        elif parry_before > 0.0:
            # perfect parry already triggered inside Player.take_damage
            self.spawn_text(p.x, p.y - 52.0, "PARRY!", (255, 226, 140), 20, True)
        return amt

    def collect_drop(self, drop):
        p = self.player
        if p is None:
            return
        if drop.kind == "gold":
            g = max(1, int(round(drop.value * p.gold_mult)))
            p.gold += g
            self.spawn_text(drop.x, drop.y - 26.0, "+%dg" % g, (255, 226, 140), 15)
            self.sfx("gold", drop.x, drop.y, 0.8)
        elif drop.kind == "heal":
            got = int(p.heal(drop.value))
            self.spawn_text(drop.x, drop.y - 26.0, "+%d" % got, (140, 240, 150), 16)
            self.sfx("pickup", drop.x, drop.y, 0.8)
        elif drop.kind == "item":
            key = str(drop.value)
            p.add_item(key, 1)
            info = ITEMS.get(key)
            name = info["name"] if info else key
            self.notify("Found: %s" % name, (255, 226, 150))
            self.spawn_text(drop.x, drop.y - 28.0, name, (255, 226, 150), 15)
            self.sfx("pickup", drop.x, drop.y)
        return


    # ---------------------------------------------------------------- progression callbacks
    def collect_relic(self, relic):
        p = self.player
        if p is None:
            return
        key = str(getattr(relic, "relic_key", "ash"))
        if key not in self.relics:
            self.relics.add(key)
        self.flags["relic_" + key] = True
        dp, dg, dh = {"ash": (0.10, 1, 0), "thorn": (0.06, 0, 30), "tide": (0.08, 1, 10)}.get(key, (0.06, 0, 10))
        p.relic_power += dp
        p.relic_guard += dg
        p.relic_hp += dh
        p.recalc()
        p.hp, p.mp, p.stamina = float(p.max_hp), float(p.max_mp), float(p.max_stamina)
        rname = getattr(relic, "name", "Relic")
        self.add_ring(relic.x, relic.y - 26.0, 92, (255, 226, 150), 0.7, 6)
        self.add_ring(relic.x, relic.y - 26.0, 54, (255, 244, 214), 0.5, 4)
        self.burst(relic.x, relic.y - 30.0, 34, (255, 220, 130), speed=210.0, life=0.7, glow=True)
        self.sfx("relic", relic.x, relic.y, 1.0)
        self.shake(7.0)
        self.spawn_text(p.x, p.y - 48.0, "RELIC CLAIMED", (255, 226, 150), 20, True)
        gained = []
        if dp > 0:
            gained.append("+%d%% power" % int(round(dp * 100)))
        if dg > 0:
            gained.append("+%d defense" % dg)
        if dh > 0:
            gained.append("+%d health" % dh)
        self.notify("%s secured! %s. (%d/3 relics)" % (rname, ", ".join(gained), len(self.relics)), (255, 226, 150))
        for i, pair in enumerate(getattr(relic, "loot", []) or []):
            mat, n = pair[0], int(pair[1]) if len(pair) > 1 else 1
            for j in range(max(1, n)):
                a = random.random() * math.tau
                s = random.uniform(55.0, 105.0)
                self.spawn_drop(relic.x, relic.y - 12.0, "item", mat, math.cos(a) * s, math.sin(a) * s * 0.6)
        if len(self.relics) >= 3:
            self.flags["gate_open"] = True
            for g in self.gates:
                g.open(self)
        else:
            for rp in self.relic_pedestals:
                if not rp.taken and not rp.active:
                    self.notify("A guardian still binds %s." % rp.name, (200, 210, 235))

    def on_enemy_killed(self, enemy, source="melee"):
        if getattr(enemy, "is_training", False):
            self.end_training(completed=True)
            return
        eid = getattr(enemy, "id", None)
        if eid is not None:
            if eid in self.defeated:
                return
            self.defeated.add(eid)
        self.kills += 1
        p = self.player
        xp = float(getattr(enemy, "xp", 10)) * self.difficulty.get("xp", 1.0)
        if enemy.is_boss:
            xp *= 2.0
        if p is not None and p.alive and xp > 0.0:
            p.gain_xp(xp, self)
        gmin = int(getattr(enemy, "gold_min", 1))
        gmax = max(gmin, int(getattr(enemy, "gold_max", gmin)))
        total = max(1, int(round(random.randint(gmin, gmax) * self.difficulty.get("gold", 1.0))))
        if enemy.is_boss:
            total = max(total, 160)
        elif enemy.elite:
            total = int(total * 1.6)
        chunks = 1 if enemy.is_boss else random.randint(1, 3)
        each = max(1, total // chunks)
        for _ in range(chunks):
            a = random.random() * math.tau
            s = random.uniform(40.0, 105.0)
            self.spawn_drop(enemy.x, enemy.y - 8.0, "gold", each, math.cos(a) * s, math.sin(a) * s * 0.6)
        if enemy.is_boss or enemy.elite or random.random() < 0.07:
            s = random.uniform(36.0, 78.0)
            self.spawn_drop(enemy.x, enemy.y - 8.0, "heal", 48 if enemy.is_boss else 24, s * 0.5, -s * 0.5)
        self.add_ring(enemy.x, enemy.y - 8.0, int(enemy.radius * 2.4) + 22, (255, 236, 200), 0.35, 4)
        self.burst(enemy.x, enemy.y - 16.0, 42 if enemy.is_boss else 14, (255, 190, 130), speed=170.0, life=0.55, grav=160.0)
        if enemy.is_boss:
            if self.boss is enemy:
                self.boss = None
            self.sfx("boss_die", enemy.x, enemy.y, 1.0)
            self.shake(14.0)
            self.slowmo(0.9, 0.35)
            self.add_ring(enemy.x, enemy.y - 16.0, 160, (255, 236, 190), 0.8, 8)
            if enemy.kind == "champion_gundyr":
                self.flags["relic_ashen_judge"] = True
                self.notify("Champion Gundyr has fallen! Claimed relic: Ashen Judge's Signet.", (255, 196, 128))
                self._on_victory()
            elif enemy.kind == "nolan_highland":
                self.flags["nolan_gate_defeated"] = True
                self.flags["artorias_gate_defeated"] = True  # legacy save compatibility
                self.flags["fortress_keypass"] = True
                self.notify("Houseless Knight Nolan defeated! Claimed Fortress Keypass — the Keep Gate can now be opened!", (248, 214, 148))
                self.spawn_drop(enemy.x, enemy.y, "gold", 120)
            elif enemy.kind == "artorias":
                if getattr(enemy, "mini_boss", False):
                    self.flags["artorias_gate_defeated"] = True
                    self.flags["nolan_gate_defeated"] = True
                    self.flags["fortress_keypass"] = True
                    self.notify("Artorias defeated! Claimed Fortress Keypass — the Keep Gate can now be opened!", (230, 192, 255))
                    self.spawn_drop(enemy.x, enemy.y, "gold", 120)
                else:
                    self.flags["relic_abysswalker"] = True
                    self.flags["fortress_keypass"] = True
                    self.notify("Artorias, the Abysswalker, has fallen! Claimed Covenant of the Abyss & Fortress Keypass.", (206, 156, 255))
            elif enemy.kind == "hollow_king":
                self._on_victory()
            else:
                self.notify("%s has fallen. A relic stirs nearby." % enemy.name, (255, 226, 150))
        else:
            self.sfx("enemy_die", enemy.x, enemy.y, 1.0 if enemy.elite else 0.8)
            self.shake(6.0 if enemy.elite else 2.2)
            if enemy.elite:
                self.notify("Elite slain: %s" % enemy.name, (255, 210, 130))

    def on_level_up(self):
        self._pending_perks += 1
        if self.state == "play":
            self._open_levelup()
        elif self.player is not None:
            self.sfx("level_up", self.player.x, self.player.y, 0.8)
            self.add_ring(self.player.x, self.player.y - 12.0, 64, (150, 220, 255), 0.5, 5)

    def on_player_death(self):
        self.state = "dead"
        self.death_t = 0.0
        self.ui_hot = {}
        self.frost_bg = None
        self.slowmo(1.0, 0.3)
        self.shake(10.0)
        for e in self.enemies:
            if getattr(e, "is_boss", False) and hasattr(e, "reset_boss"):
                e.reset_boss(self)
        self.audio.play("player_die", 1.0)

    def _on_victory(self):
        self.state = "victory"
        self.ending_t = 0.0
        self.ui_hot = {}
        self.frost_bg = None
        self.dialogue = None
        self.flags["victory"] = True
        self.slowmo(1.4, 0.35)
        self.audio.play("victory", 1.0)


    # ---------------------------------------------------------------- simulation
    def _prune_enemies(self):
        if any(not e.alive for e in self.enemies):
            self.enemies = [e for e in self.enemies if e.alive]

    def _update_fx(self, dt):
        self.particles.update(dt, self)
        self.texts.update(dt, self)
        self.slashes.update(dt, self)
        self.rings.update(dt, self)
        self.afterimages.update(dt, self)

    def _update_drops(self, dt):
        self.drops.update(dt, self)

    def _update_projectiles(self, dt):
        p = self.player
        for proj in self.projectiles:
            if not proj.active:
                continue
            prev_x, prev_y = proj.x, proj.y
            proj.update(dt, self)
            if not proj.active:
                continue
            p0 = (int(prev_x), int(prev_y))
            p1 = (int(proj.x), int(proj.y))
            rad = int(proj.radius)
            if proj.owner == "player":
                for e in self.enemies:
                    if not e.alive or e.id in proj.hit_ids:
                        continue
                    hb = e.hitbox()
                    hb.x -= rad
                    hb.y -= rad
                    hb.w += rad * 2
                    hb.h += rad * 2
                    seg = hb.clipline(p0, p1)
                    if not seg and not hb.collidepoint(p1):
                        continue
                    if p is None:
                        continue
                    if seg and proj.pierce <= 0 and proj.aoe <= 0.0:
                        proj.x, proj.y = float(seg[0][0]), float(seg[0][1])
                    spd = math.hypot(proj.vx, proj.vy) or 1.0
                    kb = (proj.vx / spd * proj.knockback, proj.vy / spd * proj.knockback * 0.8)
                    dealt = self._apply_to_enemy(e, proj.damage, kb=kb, source=proj.kind, stun=proj.stun,
                                                 heavy=getattr(proj, "is_heavy", False))
                    if dealt > 0 and getattr(proj, "is_heavy", False):
                        self.hitstop(0.045)
                        self.camera.shake(4.4)
                    proj.register_hit(e.id, self)
                    if not proj.active:
                        break
            elif proj.owner == "enemy":
                if p is None or not p.alive:
                    continue
                hb = p.hitbox()
                hb.x -= rad
                hb.y -= rad
                hb.w += rad * 2
                hb.h += rad * 2
                if not hb.clipline(p0, p1) and not hb.collidepoint(p1):
                    continue
                was_parry = p.parry_t > 0.0 and proj.deflectable
                was_inv = p.iframes > 0.0
                amt = self.damage_player(proj.damage, proj.x, proj.y, kind=proj.kind)
                if was_parry and proj.deflectable:
                    proj.deflect(self)
                elif was_inv and amt <= 0.0:
                    continue  # dodged through with dash / invulnerability frames
                else:
                    proj.register_hit("player", self)

    def _boss_arena_rect(self, boss):
        """Return verified pixel Rect bounds for a boss arena across Citadel, Mirewood, and Maniac."""
        cache = getattr(self, "_boss_arena_cache", None)
        if cache is None:
            cache = {}
            self._boss_arena_cache = cache
        bid = getattr(boss, "id", "") or getattr(boss, "kind", "")
        mid = getattr(self, "map_id", "citadel")
        key = (mid, bid, getattr(boss, "arena_zone", None))
        if key in cache:
            return cache[key]
        rect = None
        if mid == "citadel":
            ox, oy = CITADEL_OFFSET_X, CITADEL_OFFSET_Y
            if bid == "warden":
                rect = pygame.Rect((58 + ox) * TILE, (12 + oy) * TILE, 27 * TILE, 29 * TILE)
            elif bid == "hollow_king":
                rect = pygame.Rect((96 + ox) * TILE, (44 + oy) * TILE, 22 * TILE, 31 * TILE)
        elif mid == "mirewood":
            if bid == "mire_warden" or getattr(boss, "arena_zone", None) == Z_COURTYARD:
                rect = pygame.Rect(56 * TILE, 12 * TILE, 27 * TILE, 23 * TILE)
            elif bid == "mire_wyrm" or getattr(boss, "arena_zone", None) == Z_SANCTUARY:
                rect = pygame.Rect(88 * TILE, 30 * TILE, 27 * TILE, 31 * TILE)
        elif mid == "maniac":
            if bid == "hollow_king" or getattr(boss, "arena_zone", None) == Z_SANCTUARY:
                rect = pygame.Rect(88 * TILE, 38 * TILE, 32 * TILE, 37 * TILE)
        # Fallback: compute bounding box from world.zone_grid
        if rect is None and getattr(self, "world", None) is not None:
            z = getattr(boss, "arena_zone", None)
            zg = getattr(self.world, "zone_grid", None)
            if z is not None and zg:
                xs, ys = [], []
                for ty, row in enumerate(zg):
                    for tx, val in enumerate(row):
                        if val == z:
                            xs.append(tx)
                            ys.append(ty)
                if xs:
                    rect = pygame.Rect(min(xs) * TILE, min(ys) * TILE,
                                       (max(xs) - min(xs) + 1) * TILE,
                                       (max(ys) - min(ys) + 1) * TILE)
        cache[key] = rect
        return rect

    def _get_active_boss_focus(self):
        """Return (boss_x, boss_y, arena_rect) immediately when player enters a boss arena/fog gate
        or when a boss is aggroed/locked, across Citadel, Mirewood, and Maniac."""
        p = self.player
        if p is None or not p.alive or self.world is None:
            return None
        pz = self.world.zone_at(p.x, p.y - 6.0)
        best = None
        for e in self.enemies:
            if not getattr(e, "alive", False) or not getattr(e, "is_boss", False):
                continue
            engaged = bool(getattr(e, "aggro", False) or getattr(e, "arena_lock", False))
            arena_rect = self._boss_arena_rect(e)
            in_arena = False
            if arena_rect is not None and arena_rect.collidepoint(int(p.x), int(p.y)):
                in_arena = True
            elif getattr(e, "arena_zone", None) == pz and getattr(e, "kind", "") not in ("hollow_king", "champion_gundyr", "artorias", "nolan_highland"):
                in_arena = True
            if engaged or in_arena:
                # Prefer engaged boss, then final boss
                score = (2 if engaged else 1, 1 if getattr(e, "kind", "") in ("hollow_king", "champion_gundyr", "artorias", "nolan_highland") else 0)
                if best is None or score > best[0]:
                    best = (score, e, arena_rect)
        if best is None:
            return None
        _, b, rect = best
        return (b.x, b.y - 16.0, rect)

    def _update_boss_track(self):
        best = None
        for e in self.enemies:
            if e.alive and e.is_boss and e.aggro:
                if best is None or (e.kind in ("hollow_king", "champion_gundyr", "artorias", "nolan_highland") and best.kind not in ("hollow_king", "champion_gundyr", "artorias", "nolan_highland")):
                    best = e
        self.boss = best

    def _update_ambient(self, dt):
        p = self.player
        if p is None:
            return
        self._amb_t -= dt
        if self._amb_t <= 0.0:
            self._amb_t = 0.3
            wd = 1e12
            for wx, wy in self._water_points:
                dx = wx - p.x
                dy = wy - p.y
                d = dx * dx + dy * dy
                if d < wd:
                    wd = d
            self._water_dist = math.sqrt(wd)
            fd = 1e12
            for fx, fy in self._fire_points:
                dx = fx - p.x
                dy = fy - p.y
                d = dx * dx + dy * dy
                if d < fd:
                    fd = d
            self._fire_dist = math.sqrt(fd)
        duck = 0.40 if (self.state == "pause" or self.settings_open) else 1.0
        self.audio.update_ambient(self.zone, dt, self._water_dist, self._fire_dist)
        if duck < 1.0:
            try:
                for ch in self.audio._amb_ch.values():
                    if ch is not None:
                        ch.set_volume(ch.get_volume() * duck)
            except Exception:
                pass

    def _update_play(self, dt):
        p = self.player
        if p is None:
            return
        if self.settings_open:
            # Keep the world alive (light flicker, water, FX, camera shake) while frozen so the
            # drawer can compare presets live without the player walking or taking damage.
            # Look-ahead is automatically disabled so moving the mouse over menu buttons never wobbles the view.
            p.sprinting = False
            self.time += dt
            self._update_fx(dt)
            boss_focus = self._get_active_boss_focus()
            self.camera.update(p.x, p.y - 16.0, self.world, dt,
                               mouse_pos=None, lookahead_active=False, boss_focus=boss_focus)
            self._update_ambient(dt)
            return
        sim = dt
        if hasattr(self, "audio") and self.audio is not None:
            self.audio.update_duck(dt)
        if self._hitstop > 0.0:
            self._hitstop = max(0.0, self._hitstop - dt)
            sim = dt * 0.05
        elif self._slow_t > 0.0:
            self._slow_t = max(0.0, self._slow_t - dt)
            sim = dt * self._slow_scale
        self.time += dt
        if p.alive:
            p.update(sim, self)
            self._update_fog_of_war()
            # Immediately enforce locked Boss & Training fog gates so player can never slip out
            for g in self.gates:
                if not getattr(self, "dev_noclip", False) and getattr(g, "fog", False) and (g.locked or (g.training and self.training_active)):
                    hb = p.hitbox()
                    if hb.colliderect(g.rect):
                        if g.rect.w > g.rect.h:
                            # Horizontal gate (e.g. Training north gate or Courtyard south gate): keep player firmly on arena side
                            p.y = (g.rect.bottom + HITBOX_H + 6) if g.training else (g.rect.top - 6)
                        else:
                            # Vertical gate (e.g. Sanctuary east boss, Courtyard W/E, Maniac boss fog)
                            if g.id == "fog_courtyard_e":
                                p.x = g.rect.left - HITBOX_W * 0.5 - 6
                            else:
                                p.x = g.rect.right + HITBOX_W * 0.5 + 6
        if self.state == "play":
            self._astar_budget = 2
            _p = self.player
            _apx = _p.x if _p is not None else 0.0
            _apy = _p.y if _p is not None else 0.0
            _sleep_dx = int(getattr(self, "view_w", SCREEN_W) * 0.85)
            _sleep_dy = int(getattr(self, "view_h", SCREEN_H) * 0.85)
            for e in self.enemies:
                if e.alive:
                    if _IS_ANDROID and not getattr(e, "is_boss", False) and not getattr(e, "aggro", False):
                        if abs(e.x - _apx) > _sleep_dx or abs(e.y - _apy) > _sleep_dy:
                            continue
                    e.update(sim, self)
                if self.state != "play":
                    break
        self._prune_enemies()
        if self.state == "play":
            for n in self.npcs:
                n.update(sim, self)
            for c in self.companions:
                c.update(sim, self)
            for group in (self.waystones, self.campfires, self.shrines, self.chests,
                          self.relic_pedestals, self.gates):
                for obj in group:
                    obj.update(sim, self)
        self._update_projectiles(sim)
        self._update_drops(sim)
        self._update_fx(sim)
        self._update_boss_track()
        if p.alive:
            boss_focus = self._get_active_boss_focus()
            raw_mpos = pygame.mouse.get_pos()
            mpos = self.map_mouse(raw_mpos) if hasattr(self, "map_mouse") else raw_mpos
            in_vp = self.is_in_viewport(raw_mpos) if hasattr(self, "is_in_viewport") else True
            la_active = (self.state == "play" and not self.settings_open and in_vp)
            self.camera.update(p.x, p.y - 16.0, self.world, dt,
                               mouse_pos=mpos, lookahead_active=la_active, boss_focus=boss_focus)
            z = self.world.zone_at(p.x, p.y - 6.0)
            self.visited_zones.add(self.zone)
            if z != self.zone:
                self.zone = z
                self.visited_zones.add(z)
                if not getattr(self, "_hl_banner_hold", False):
                    self.zone_name = ZONE_NAMES.get(z, "")
                    self.zone_banner_t = 2.2
            elif self.zone_banner_t > 0.0 and self.loading is None:
                self.zone_banner_t = max(0.0, self.zone_banner_t - dt)
                if self.zone_banner_t <= 0.0:
                    self._hl_banner_hold = False
            for poi in self.world.pois:
                if poi.id in self.discovered:
                    continue
                if math.hypot(poi.x - p.x, poi.y - p.y) <= 170.0:
                    self.discovered.add(poi.id)
                    self.notify("Discovered: %s" % poi.name, (250, 220, 130))
                    self.sfx("ui_select", vol=0.5)
            if self.state == "play":
                obj, txt = self._find_prompt()
                self.prompt_text = txt
                self.prompt_obj = obj
            else:
                self.prompt_text = None
                self.prompt_obj = None
        else:
            self.camera.update(p.x, p.y, self.world, dt)
            self.prompt_text = None
            self.prompt_obj = None
        self._update_ambient(dt)

    def _update_canopy(self, dt):
        p = self.player
        if p is None or self.state in ("title", "hero_select", "load_menu", "victory") or not p.alive:
            self.world.update_canopy_fade(None, None, dt)
        else:
            self.world.update_canopy_fade(p.x, p.y, dt)

    def _tick_lazy_audio(self):
        if not _IS_ANDROID or getattr(self, "_android_audio_lazy_done", True):
            return
        if self.audio is None or not getattr(self.audio, "ok", False):
            self._android_audio_lazy_done = True
            return
        if not getattr(self, "_android_audio_lazy_started", False):
            self._android_audio_lazy_started = True
            try:
                rate = getattr(self.audio, "rate", _AUDIO_RATE)
                bank = _SYNTH_CACHE.get(rate)
                if bank is None:
                    bank = _synth_bank(rate)
                self.audio.prepare_sound_queue(bank)
            except Exception:
                self._android_audio_lazy_done = True
            return
        try:
            self._android_audio_lazy_done = self.audio.build_sounds_batch(max_items=2, budget_ms=4.0)
        except Exception:
            self._android_audio_lazy_done = True

    def update(self, dt):
        if _IS_ANDROID and getattr(self, "_boot_ready", False) and not getattr(self, "_android_audio_lazy_done", True):
            self._tick_lazy_audio()
        # Always advance UI animations & anti-misclick cooldown with real dt
        if self.ui_cooldown > 0.0:
            self.ui_cooldown = max(0.0, self.ui_cooldown - dt)
        if self.ui_anim:
            done = []
            for k, v in self.ui_anim.items():
                v[1] -= dt
                if v[1] <= 0.0:
                    done.append(k)
            for k in done:
                self.ui_anim.pop(k, None)
        if self.ui_gold_fx:
            self.ui_gold_fx = [[txt, t - dt, dur, idx] for txt, t, dur, idx in self.ui_gold_fx if t - dt > 0.0]
        # Track first visit to Alderbrook
        if self._hl_fade > 0.0:
            self._hl_fade = 0.0
        if self.loading is None:
            if getattr(self, "_portal_cd", 0.0) > 0.0:
                self._portal_cd = max(0.0, self._portal_cd - dt)
            if self._hl_auto_tp_cd > 0.0:
                self._hl_auto_tp_cd = max(0.0, self._hl_auto_tp_cd - dt)
        if self.loading is None and self.state == "play" and self.player is not None and getattr(self, "diff", None) != "maniac":
            _p = self.player
            _cd_ok = (getattr(self, "_portal_cd", 0.0) <= 0.0 and self._hl_auto_tp_cd <= 0.0)
            if self.map_id == "citadel":
                if (not self._hl_hint_shown) and 30.5 * TILE <= _p.x <= 36.5 * TILE and 6.5 * TILE <= _p.y <= 10.5 * TILE:
                    self._hl_hint_shown = True
                    self.notify("Stone gate north leads to Highland Fortress.", (175, 218, 255))
                if _cd_ok and 31.2 * TILE <= _p.x <= 35.8 * TILE and _p.y <= 5.5 * TILE:
                    self.enter_highland(via="north")
                elif _cd_ok and 154.5 * TILE <= _p.x <= 158.5 * TILE and _p.y <= 8.0 * TILE:
                    self.enter_highland(via="shortcut")
            elif self.map_id == "highland":
                if _cd_ok and 14.8 * TILE <= _p.x <= 18.2 * TILE and _p.y >= 104.2 * TILE:
                    self.exit_highland(via="north")
                elif _cd_ok and 109.5 * TILE <= _p.x <= 113.5 * TILE and _p.y >= 111.2 * TILE:
                    self.exit_highland(via="shortcut")
                # Gentle HP/MP healing aura around the Grand Waterfall pool
                wx, wy = WATERFALL_POOL_CENTER_TILE[0] * TILE, WATERFALL_POOL_CENTER_TILE[1] * TILE
                if math.hypot(_p.x - wx, _p.y - wy) <= 185.0:
                    if _p.hp < _p.max_hp:
                        _p.hp = min(_p.max_hp, _p.hp + 9.0 * dt)
                    if hasattr(_p, "mp") and hasattr(_p, "max_mp") and _p.mp < _p.max_mp:
                        _p.mp = min(_p.max_mp, _p.mp + 12.0 * dt)
                # Animated fireflies around Grand Waterfall pool & chimney smoke (Q14)
                _hl_fx_t = getattr(self, "_hl_fx_t", 0.0) - dt
                if _hl_fx_t <= 0.0:
                    _hl_fx_t = 0.28
                    if math.hypot(_p.x - wx, _p.y - wy) <= 520.0:
                        _fx = wx + random.uniform(-125.0, 125.0)
                        _fy = wy + random.uniform(-65.0, 85.0)
                        self.burst(_fx, _fy, 1, (198, 240, 255), speed=16.0, life=1.4, size=2.4, grav=-8.0, glow=True, drag=0.96, kind="spark")
                    for _ctx, _cty in CHIMNEY_TILES:
                        _cx, _cy = _ctx * TILE, _cty * TILE
                        if math.hypot(_p.x - _cx, _p.y - _cy) <= 520.0 and random.random() < 0.45:
                            self.burst(_cx, _cy, 1, (182, 186, 198), speed=12.0, life=1.5, size=3.8, grav=-24.0, glow=False, drag=0.97, kind="smoke")
                self._hl_fx_t = _hl_fx_t
            elif self.map_id == "highland_interior":
                _ex, _ey = getattr(self.world, "exit_tile", (20.5, 21.8))
                if getattr(self, "_hl_auto_tp_cd", 0.0) <= 0.0 and _p.y >= (_ey - 0.1) * TILE and abs(_p.x - _ex * TILE) <= 44.0:
                    self.exit_highland_interior()
        if self.state == "play" and self.player is not None and not isinstance(self.world, MirewoodWorld):
            if self.world.zone_at(self.player.x, self.player.y) == Z_EAST_TOWN:
                self.flags["visited_alderbrook"] = True
        self.dt = dt
        self._update_toasts(dt)
        self._update_canopy(dt)
        if self.loading is not None:
            ls = self._get_loading_screen()
            if ls is not None:
                if not ls.is_active:
                    vi = self._is_vi() if hasattr(self, "_is_vi") else False
                    ls.start(
                        title=self.loading.get("title", ""),
                        subtitle=self.loading.get("subtitle", ""),
                        dur=self.loading.get("dur", 1.1),
                        kind=self.loading.get("kind", "default"),
                        vi=vi,
                    )
                ls.update(dt)
                self.loading["t"] = ls.elapsed
                if not ls.is_active:
                    self.loading = None
            else:
                self.loading["t"] += dt
                if self.loading["t"] >= self.loading["dur"]:
                    self.loading = None
            if self.loading is not None:
                if self.player is not None and self.world is not None:
                    self.camera.update(self.player.x, self.player.y - 16.0, self.world, dt,
                                       mouse_pos=None, lookahead_active=False,
                                       boss_focus=self._get_active_boss_focus())
                return
        st = self.state
        if self.settings_open and self.settings_drag is None:
            self._settings_changed(save=False)   # keep audio buses / shake live even if edited elsewhere
        if st in MENU_BG_STATES or (st == "saves" and getattr(self, "slots_return_state", "title") == "title"):
            self._title_t += dt
            self._title_cam()
            if self.settings_open:
                self.camera.update_shake(dt)
            return
        if st in ("dialogue", "levelup", "pause", "saves", "inventory", "shop", "blacksmith", "travel"):
            if self.player is not None and self.world is not None:
                self.camera.update(self.player.x, self.player.y - 16.0, self.world, dt,
                                   mouse_pos=None, lookahead_active=False,
                                   boss_focus=self._get_active_boss_focus())
            elif self.settings_open:
                self.camera.update_shake(dt)
            return
        if st == "dead":
            self.death_t += dt
            self._update_fx(dt)
            self._update_drops(dt)
            self.camera.update(self.player.x, self.player.y, self.world, dt)
            if self.audio.ok:
                self.audio.update_ambient(self.zone, dt, 9999.0, 9999.0)
            return
        if st == "victory":
            self.ending_t += dt
            self._update_fx(dt)
            self._update_drops(dt)
            if self.ending_t < 6.0 and random.random() < dt * 14.0:
                a = random.random() * math.tau
                r = random.uniform(40.0, 320.0)
                self.burst(self.player.x + math.cos(a) * r, self.player.y - 40.0 + math.sin(a) * r * 0.5,
                           2, (255, 226, 150), speed=70.0, life=0.9, glow=True)
            self.camera.update(self.player.x, self.player.y, self.world, dt)
            return
        if st == "play":
            self._update_play(dt)


    # ---------------------------------------------------------------- rendering: actors & props
    def _screen_blit_actor(self, surf, x, y, cx, cy, sw=26, sh=9, shadow=True):
        scr = self.screen
        if shadow and not (_IS_ANDROID and getattr(self.settings, "preset", "low") == "low"):
            ss = shadow_surf(sw, sh)
            scr.blit(ss, (int(x - cx - ss.get_width() // 2), int(y - cy - sh // 2 - 1)))
        w, h = surf.get_size()
        scr.blit(surf, (int(x - cx - w // 2), int(y - cy - h)))

    def _actor_frame(self, actor):
        return int(actor.anim_t * 9.0) % 4 if actor.moving else 0

    def _draw_player(self, p, cx, cy):
        surf = actor_surface(CLASS_IDS[p.cls % 3], p.facing, self._actor_frame(p), p.moving, p.action)
        if p.skill_timers[1] > 0.0:
            rs = ring_surf(24, (255, 220, 140), 3)
            self.screen.blit(rs, (int(p.x - cx - rs.get_width() // 2), int(p.y - cy - 12 - rs.get_height() // 2)))
        if p.hurt_t > 0.24:
            surf = _flash_surface(surf, ("hurt", CLASS_IDS[p.cls % 3], p.facing, p.action), (255, 96, 86), False)
        elif p.flash > 0.0:
            surf = _flash_surface(surf, ("white", CLASS_IDS[p.cls % 3], p.facing, self._actor_frame(p), p.moving, p.action), (255, 244, 226), True)
        self._screen_blit_actor(surf, p.x, p.y, cx, cy, 28, 10)
        if p.blocking or p.parry_t > 0.0:
            if p.parry_t > 0.0:
                g = soft_glow(26, (255, 232, 160))
            else:
                g = soft_glow(22, (170, 200, 240))
            fx = p.x + math.cos(p.aim_angle) * 18.0
            fy = p.y - 15.0 + math.sin(p.aim_angle) * 18.0
            self.screen.blit(g, (int(fx - cx - 26), int(fy - cy - 26)))
        if p.charging and p.charge > 0.08:
            is_maniac = (getattr(self, "diff", None) == "maniac")
            r = int(16 + min(1.0, p.charge / 0.8) * (22 if is_maniac else 18))
            col = (255, 96, 72) if is_maniac else ((255, 230, 150) if p.charge >= 0.4 else (210, 220, 235))
            rs = ring_surf(r, col, 3 if is_maniac else 2)
            self.screen.blit(rs, (int(p.x - cx - rs.get_width() // 2), int(p.y - cy - 12 - rs.get_height() // 2)))
            if is_maniac:
                pulse = 0.5 + 0.5 * math.sin(self.time * 18.0)
                r2 = int(r + 8 + pulse * 6)
                rs2 = ring_surf(r2, (255, 192, 92), 2)
                self.screen.blit(rs2, (int(p.x - cx - rs2.get_width() // 2), int(p.y - cy - 12 - rs2.get_height() // 2)))

    def _draw_enemy(self, e, cx, cy):
        scr = self.screen
        ex, ey = e.x - cx, e.y - cy
        if hasattr(e, "draw_custom"):
            e.draw_custom(scr, cx, cy, self)
            return
        if getattr(e, "is_boss", False) and getattr(e, "sealed", False):
            rad = int(getattr(e, "radius", 24) + 20)
            pulse = 0.65 + 0.35 * math.sin(self.time * 3.0)
            col = (int(180 * pulse), int(125 * pulse), int(255 * pulse)) if getattr(e, "requires_interact", False) else (int(235 * pulse), int(145 * pulse), int(95 * pulse))
            try:
                pygame.draw.ellipse(scr, col, pygame.Rect(int(ex - rad), int(ey - rad * 0.45), rad * 2, int(rad * 0.9)), 2)
                for k in range(6):
                    a = self.time * 0.8 + k * (math.tau / 6.0)
                    rx = int(ex + math.cos(a) * rad * 0.92)
                    ry = int(ey + math.sin(a) * rad * 0.42)
                    pygame.draw.circle(scr, col, (rx, ry), 3)
            except Exception:
                pass
        if e.elite or e.is_boss:
            gr = int(e.radius * 2.6) + (10 if e.is_boss else 0)
            g = soft_glow(gr, (255, 150, 90) if e.elite else (200, 90, 130))
            scr.blit(g, (int(ex - gr), int(ey - 14 - gr)))
        frame = self._actor_frame(e)
        surf = actor_surface(e.kind, e.facing, frame, e.moving, e.action)
        if e.flash > 0.0:
            surf = _flash_surface(surf, ("white", e.kind, e.facing, frame, e.moving, e.action), (255, 240, 220), True)
        sw = max(18, int(e.radius * 2.3))
        self._screen_blit_actor(surf, e.x, e.y, cx, cy, sw, max(7, int(e.radius * 0.72)))
        if e.invuln_t > 0.0:
            g = soft_glow(int(e.radius * 2.2) + 10, (170, 200, 255))
            scr.blit(g, (int(ex - g.get_width() // 2), int(ey - 18 - g.get_height() // 2)))
        if not e.is_boss and (e.aggro or e.hp < e.max_hp) and e.hp > 0.0:
            w = 36 if not e.elite else 48
            h = 4 if not e.elite else 5
            bx = int(ex - w // 2)
            by = int(ey - surf.get_height() - 12)
            frac = max(0.0, min(1.0, e.hp / max(1.0, e.max_hp)))
            pygame.draw.rect(scr, (16, 14, 22), pygame.Rect(bx - 1, by - 1, w + 2, h + 2))
            col = (236, 96, 82) if not e.elite else (255, 176, 84)
            if e.invuln_t > 0.0:
                col = (170, 200, 255)
            pygame.draw.rect(scr, col, pygame.Rect(bx, by, max(1, int(w * frac)), h))
            if e.stun_t > 0.0:
                pygame.draw.rect(scr, (255, 226, 140), pygame.Rect(bx, by - 4, max(1, int(w * min(1.0, e.stun_t))), 2))
        if e.stun_t > 0.0 and not e.is_boss:
            txt = _cached_tag("stunned")
            scr.blit(txt, (int(ex - txt.get_width() // 2), int(ey - surf.get_height() - 28)))

    def _draw_npc(self, n, cx, cy):
        frame = int(n.anim_t * 9.0) % 4 if n.moving else int(self.time * 2.2) % 4
        action = 1 if getattr(n, "gesture_t", 0.0) > 0.0 else 0
        if getattr(n, "kind", "") == "gothic_soldier":
            try:
                from highland_sprites import gothic_soldier_surf
                role = getattr(n, "role", "fortress_guard")
                if role == "sparring":
                    st = "spar"
                    frame = int(self.time * 4.5 + (n.x * 0.05)) % 4
                else:
                    st = "walk" if n.moving else "idle"
                var = 1 if getattr(n, "id", "").endswith(("_s", "1b", "2b")) else 0
                surf = gothic_soldier_surf(n.facing, st, frame, var, role)
            except Exception:
                surf = actor_surface("villager_a", n.facing, frame % 4, n.moving, action)
        else:
            surf = actor_surface(n.kind, n.facing, frame, n.moving, action)
        self._screen_blit_actor(surf, n.x, n.y, cx, cy, 26, 9)
        if isinstance(n, Companion) and not n.joined and len(self.relics) >= 3:
            bob = int(math.sin(self.time * 4.0) * 3.0)
            tag = _cached_tag("!", (255, 226, 140), 24, True)
            self.screen.blit(tag, (int(n.x - cx - tag.get_width() // 2), int(n.y - cy - surf.get_height() - 30 + bob)))
        elif n.role == "elder" and not self.flags.get("met_elder"):
            bob = int(math.sin(self.time * 3.0) * 2.0)
            tag = _cached_tag("...", (200, 225, 255), 16, True)
            self.screen.blit(tag, (int(n.x - cx - tag.get_width() // 2), int(n.y - cy - surf.get_height() - 24 + bob)))

    def _draw_interactable(self, o, cx, cy):
        scr = self.screen
        ox, oy = o.x - cx, o.y - cy
        if isinstance(o, Gate):
            if o.opened:
                return
            if getattr(o, "fog", False):
                rx, ry = int(o.rect.x - cx), int(o.rect.y - cy)
                rw, rh = int(o.rect.w), int(o.rect.h)
                pulse = 0.5 + 0.5 * math.sin(self.time * (5.2 if getattr(o, "locked", False) else 2.8))
                mist_col = (206, 224, 240) if getattr(o, "boss_id", "") == "warden" else (218, 178, 224)
                fg_cache = getattr(self, "_fog_gate_cache", None)
                if fg_cache is None:
                    fg_cache = {}
                    self._fog_gate_cache = fg_cache
                fkey = (max(1, rw), max(1, rh), mist_col)
                fog_s = fg_cache.get(fkey)
                if fog_s is None:
                    fog_s = _l_opt_opaque(pygame.Surface((fkey[0], fkey[1])))
                    if fog_s is not None:
                        fog_s.fill(mist_col)
                    if len(fg_cache) > 24:
                        fg_cache.clear()
                    fg_cache[fkey] = fog_s
                if fog_s is not None:
                    alpha_base = 175 if getattr(o, "locked", False) else 128
                    fog_s.set_alpha(int(alpha_base + 38 * pulse))
                    scr.blit(fog_s, (rx, ry))
                # Shimmering horizontal/vertical wisps
                for k in range(3):
                    off = int(((self.time * 28.0 + k * 23.0) % max(8, rh if rw < rh else rw)))
                    if rw < rh:
                        pygame.draw.line(scr, (238, 246, 255), (rx + 4, ry + off), (rx + rw - 4, ry + off), 2)
                    else:
                        pygame.draw.line(scr, (238, 246, 255), (rx + off, ry + 4), (rx + off, ry + rh - 4), 2)
                pygame.draw.rect(scr, (232, 242, 252) if getattr(o, "locked", False) else (150, 176, 198), (rx, ry, rw, rh), 2)
                if getattr(o, "boss_id", "") != "hollow_king" or getattr(o, "_relic_open", False):
                    return
            shx = int(math.sin(getattr(o, "shake_t", 0.0) * 42.0) * 4.0) if getattr(o, "shake_t", 0.0) > 0.0 else 0
            surf = prop_surface("gate_sealed", 0, 0)
            g = soft_glow(70, (255, 120, 90))
            scr.blit(g, (int(ox - 70 + shx), int(oy - 64 - 70)))
            scr.blit(surf, (int(ox - surf.get_width() // 2), int(oy - surf.get_height())))
            return
        try:
            fr = o.frame()
        except Exception:
            fr = 0
        surf = prop_surface(o.kind, o.variant, fr)
        if isinstance(o, Campfire):
            r = 64 + int(math.sin(self.time * 9.0 + o.x) * 6.0)
            g = soft_glow(r, (255, 150, 70))
            scr.blit(g, (int(ox - r), int(oy - 14 - r)))
        elif isinstance(o, Waystone):
            if o.unlocked:
                g = soft_glow(52, (120, 200, 255))
                scr.blit(g, (int(ox - 52), int(oy - 38 - 52)))
            if o.glow_t > 0.0:
                g = soft_glow(64, (160, 230, 255))
                scr.blit(g, (int(ox - 64), int(oy - 38 - 64)))
        elif isinstance(o, Shrine):
            if o.used or o.glow_t > 0.0:
                g = soft_glow(56, (255, 220, 140))
                scr.blit(g, (int(ox - 56), int(oy - 34 - 56)))
        elif isinstance(o, RelicPedestal):
            if o.active:
                r = 58 + int(math.sin(self.time * 3.0) * 5.0)
                g = soft_glow(r, (255, 220, 140))
                scr.blit(g, (int(ox - r), int(oy - 32 - r)))
        elif isinstance(o, Chest):
            if not o.opened:
                g = soft_glow(34, (255, 220, 130))
                scr.blit(g, (int(ox - 34), int(oy - 14 - 34)))
            elif o.glow_t > 0.0:
                g = soft_glow(48, (255, 226, 160))
                scr.blit(g, (int(ox - 48), int(oy - 16 - 48)))
        scr.blit(surf, (int(ox - surf.get_width() // 2), int(oy - surf.get_height())))
        if isinstance(o, RelicPedestal) and o.active:
            bob = int(math.sin(self.time * 3.4) * 4.0)
            ic = icon(o.icon, 26)
            scr.blit(ic, (int(ox - 13), int(oy - surf.get_height() - 26 + bob)))

    def _draw_prop(self, pr, cx, cy, t):
        frames = pr.frames
        if frames > 1 and pr.fps > 0 and not (_IS_ANDROID and getattr(self.settings, "preset", "low") == "low"):
            fr = int(t * pr.fps + (pr.x * 0.013 + pr.y * 0.017)) % frames
        else:
            fr = 0
        surf = prop_surface(pr.kind, pr.variant, fr)
        if surf is None:
            return
        w, h = surf.get_size()
        ax, ay = prop_foot_anchor(pr.kind, w, h)
        px = int(pr.x - cx - ax)
        py = int(pr.y - cy - ay)
        fade = getattr(pr, "fade", 0.0) or 0.0
        if fade > 0.02:
            # Canopy / arch fade: smoothly toward ~45% alpha (255 -> 115), quantised so the
            # faded-surface cache stays tiny and no surface is copied in the hot path.
            alpha = 255 - int(max(0.0, min(1.0, fade)) * 140.0)
            step = int(round(alpha / 16.0)) * 16
            if step < 248:
                key = (pr.kind, pr.variant, fr, step)
                fs = self._faded_props.get(key)
                if fs is None:
                    try:
                        fs = surf.copy()
                        fs.set_alpha(step)
                    except Exception:
                        fs = surf
                    if len(self._faded_props) > 500:
                        self._faded_props.clear()
                    self._faded_props[key] = fs
                surf = fs
        self.screen.blit(surf, (px, py))

    def _draw_world(self, cx, cy, view, props=None):
        scr = self.screen
        t = self.time if self.state not in MENU_BG_STATES else self._title_t
        if props is None:
            props = self.world.visible_props(view, sort=False)
        # Every drawable is sorted strictly by its bottom-centre ground anchor (foot_y).
        draw_list = []
        for pr in props:
            draw_list.append((float(pr.foot_y), 0, pr.x, pr))
        vw = int(getattr(self, "view_w", SCREEN_W))
        vh = int(getattr(self, "view_h", SCREEN_H))
        _cm = 96 if _IS_ANDROID else 240
        _cm_npc = 96 if _IS_ANDROID else 180
        if self.state not in MENU_BG_STATES:
            for group in (self.waystones, self.campfires, self.shrines, self.chests, self.relic_pedestals, self.gates, getattr(self, 'lore_steles', ())):
                for o in group:
                    if cx - _cm <= o.x <= cx + vw + _cm and cy - _cm <= o.y <= cy + vh + _cm:
                        draw_list.append((float(o.y), 1, o.x, o))
            for n in self.npcs:
                if cx - _cm_npc <= n.x <= cx + vw + _cm_npc and cy - _cm_npc <= n.y <= cy + vh + _cm_npc:
                    draw_list.append((float(n.y), 2, n.x, n))
            for c in self.companions:
                if cx - _cm_npc <= c.x <= cx + vw + _cm_npc and cy - _cm_npc <= c.y <= cy + vh + _cm_npc:
                    draw_list.append((float(c.y), 3, c.x, c))
            fog_active = bool(self.settings.gfx.get("zone_fog", True)) and not getattr(self, "dev_nofog", False) and self.state not in MENU_BG_STATES
            for e in self.enemies:
                if not (cx - _cm <= e.x <= cx + vw + _cm and cy - _cm <= e.y <= cy + vh + _cm):
                    continue
                if fog_active:
                    ez = self.world.zone_at(e.x, e.y)
                    # Only hide enemies strictly inside unvisited Z_SECRET; enemies in adjacent
                    # open zones inside the viewport / look-ahead must render immediately (no pop-in).
                    if ez == Z_SECRET and self.zone != Z_SECRET and ez not in self.visited_zones:
                        continue
                draw_list.append((float(e.y), 4, e.x, e))
            p = self.player
            if p is not None:
                draw_list.append((float(p.y), 5, p.x, p))
            for d in self.drops:
                if d.active and cx - 140 <= d.x <= cx + vw + 140 and cy - 140 <= d.y <= cy + vh + 140:
                    draw_list.append((float(d.y), 6, d.x, d))
        if self.state not in MENU_BG_STATES:
            if getattr(self, "diff", None) != "maniac" and self.map_id in ("citadel", "highland"):
                _portals = (
                    (self._hl_portal_pos, self._hl_shortcut_pos)
                    if self.map_id == "citadel"
                    else (self._hl_return_pos, self._hl_se_return_pos)
                )
                for _hx, _hy in _portals:
                    _hsx, _hsy = int(_hx - cx), int(_hy - cy)
                    if -96 < _hsx < SCREEN_W + 96 and -96 < _hsy < SCREEN_H + 96:
                        _pulse = 0.65 + 0.35 * math.sin(self.time * 3.6)
                        _pr = int(26 + 5 * _pulse)
                        _rkey = _pr
                        _ring_cache = getattr(self, "_portal_ring_cache", None)
                        if _ring_cache is None:
                            _ring_cache = {}
                            self._portal_ring_cache = _ring_cache
                        _ring = _ring_cache.get(_rkey)
                        if _ring is None:
                            _ring = _l_opt_alpha(pygame.Surface((_pr * 2 + 12, _pr * 2 + 12), pygame.SRCALPHA))
                            pygame.draw.ellipse(_ring, (72, 168, 255, 100), (4, 8, _pr * 2 + 4, _pr + 12), 4)
                            pygame.draw.ellipse(_ring, (238, 212, 128, 82), (10, 12, _pr * 2 - 8, _pr + 4), 2)
                            _ring_cache[_rkey] = _ring
                        self.screen.blit(_ring, (_hsx - _pr - 6, _hsy - _pr // 2 - 8))
            px_m, py_m = self._mire_portal_pos if self.map_id == "citadel" else self._mire_return_pos
            if cx - 120 <= px_m <= cx + vw + 120 and cy - 120 <= py_m <= cy + vh + 120:
                draw_list.append((float(py_m), 99, px_m, ("mire_portal", px_m, py_m)))
        draw_list.sort(key=lambda it: (it[0], it[1], it[2]))
        for y, typ, x, obj in draw_list:
            if typ == 0:
                self._draw_prop(obj, cx, cy, t)
            elif typ == 1:
                self._draw_interactable(obj, cx, cy)
            elif typ == 2 or typ == 3:
                self._draw_npc(obj, cx, cy)
            elif typ == 4:
                self._draw_enemy(obj, cx, cy)
            elif typ == 5:
                self._draw_player(obj, cx, cy)
            elif typ == 99:
                px_s = int(obj[1] - cx)
                py_s = int(obj[2] - cy)
                unlocked = (self.map_id == "mirewood") or ("hollow_king" in self.defeated)
                pulse = 0.65 + 0.35 * math.sin(self.time * 3.2)
                # Stone archway frame
                pygame.draw.ellipse(scr, (34, 38, 48), (px_s - 28, py_s - 68, 56, 68))
                pygame.draw.ellipse(scr, (72, 78, 92), (px_s - 28, py_s - 68, 56, 68), 3)
                if unlocked:
                    outer = (int(55 * pulse), int(190 * pulse), int(155 * pulse))
                    inner = (int(120 * pulse), int(250 * pulse), int(215 * pulse))
                    core = (225, 255, 240)
                else:
                    outer = (int(78 * pulse), int(58 * pulse), int(102 * pulse))
                    inner = (int(115 * pulse), int(84 * pulse), int(148 * pulse))
                    core = (155, 130, 180)
                pygame.draw.ellipse(scr, outer, (px_s - 21, py_s - 60, 42, 54))
                pygame.draw.ellipse(scr, inner, (px_s - 14, py_s - 52, 28, 40), 2)
                pygame.draw.ellipse(scr, core, (px_s - 7, py_s - 40, 14, 18))
                # Base rune ring on ground
                pygame.draw.ellipse(scr, inner, (px_s - 24, py_s - 6, 48, 14), 2)
            else:
                obj.draw(scr, cx, cy)
        if self.debug or not _IS_ANDROID:
            self.culled_count = sum(1 for e in self.enemies if not (cx - _cm <= e.x <= cx + vw + _cm and cy - _cm <= e.y <= cy + vh + _cm))
        self.active_count = len(draw_list)
        _low_and = _IS_ANDROID and getattr(self.settings, "preset", "low") == "low"
        _skip_fx = bool(getattr(self, "_skip_secondary_fx", False))
        _fx_m = 96 if _IS_ANDROID else 160
        vl, vt = cx - _fx_m, cy - _fx_m
        vr_x, vb_y = cx + vw + _fx_m, cy + vh + _fx_m
        if not _low_and and not _skip_fx:
            for ai in self.afterimages:
                if ai.active and vl <= ai.x <= vr_x and vt <= ai.y <= vb_y:
                    ai.draw(scr, cx, cy)
        fog_fx = bool(self.settings.gfx.get("zone_fog", True)) and not getattr(self, "dev_nofog", False) and self.state not in MENU_BG_STATES
        cur_z = self.zone
        w_za = self.world.zone_at
        for pr in self.projectiles:
            if pr.active and vl <= pr.x <= vr_x and vt <= pr.y <= vb_y and (not fog_fx or w_za(pr.x, pr.y) != Z_SECRET or cur_z == Z_SECRET):
                pr.draw(scr, cx, cy)
        if not _skip_fx:
            for rg in self.rings:
                if rg.active and vl - 64 <= rg.x <= vr_x + 64 and vt - 64 <= rg.y <= vb_y + 64 and (not fog_fx or w_za(rg.x, rg.y) != Z_SECRET or cur_z == Z_SECRET):
                    rg.draw(scr, cx, cy)
            for sl in self.slashes:
                if sl.active and vl <= sl.x <= vr_x and vt <= sl.y <= vb_y and (not fog_fx or w_za(sl.x, sl.y) != Z_SECRET or cur_z == Z_SECRET):
                    sl.draw(scr, cx, cy)
        if not _low_and and not _skip_fx:
            for pt in self.particles:
                if pt.active and vl <= pt.x <= vr_x and vt <= pt.y <= vb_y and (not fog_fx or w_za(pt.x, pt.y) != Z_SECRET or cur_z == Z_SECRET):
                    pt.draw(scr, cx, cy)
        if self.settings.gfx.get("damage_numbers", True):
            tscale = self._text_scale_mult()
            for tx in self.texts:
                if tx.active and vl <= tx.x <= vr_x and vt <= tx.y <= vb_y and (not fog_fx or w_za(tx.x, tx.y) != Z_SECRET or cur_z == Z_SECRET):
                    tx.draw(scr, cx, cy, scale=tscale)


    # ---------------------------------------------------------------- rendering: lighting & frame
    def _draw_darkness(self, cx, cy):
        """Upgrade 4 lighting pipeline: lightmaps, raytraced cones, GI, bloom, shafts, clouds, water."""
        view = self._frame_view if self._frame_view is not None else self.camera.view()
        self.lighting.draw(cx, cy, view)

    def _draw_zone_veil(self, cx, cy, view):
        """Smooth feathered radial Fog-of-War: reveals everything behind Ari permanently
        and veils unexplored terrain+water uniformly so there are never jarring
        'player -> dark strip -> bright water' slices."""
        w = self.world
        p = self.player
        if p is None:
            return
        vw = int(getattr(self, "view_w", SCREEN_W))
        vh = int(getattr(self, "view_h", SCREEN_H))
        self._ensure_fog_maps()
        if getattr(self, "_zone_veil_surf", None) is None:
            self._zone_veil_surf = _l_opt_alpha(pygame.Surface((42, 24), pygame.SRCALPHA))
            self._zone_culled = 0
            self._zone_veil_key = None
        if getattr(self, "_zone_veil_big", None) is None or self._zone_veil_big.get_size() != (vw, vh):
            self._zone_veil_big = _l_opt_alpha(pygame.Surface((vw, vh), pygame.SRCALPHA))
            self._zone_veil_key = None

        # Reveal tiles around Ari via centralized Fog of War manager
        self._update_fog_of_war()
        px = p.x / TILE
        py = p.y / TILE
        cam = getattr(self, "camera", None)
        lx = (getattr(cam, "look_x", 0.0) / TILE) if cam is not None else 0.0
        ly = (getattr(cam, "look_y", 0.0) / TILE) if cam is not None else 0.0
        # Shift soft sight veil forward along mouse look-ahead so fog never darkens the aimed area
        vx_f = px + lx * 0.9
        vy_f = py + ly * 0.9
        ipx, ipy = int(vx_f), int(vy_f)
        rev_r = FOG_REVEAL_RADIUS + (2.0 if (abs(lx) > 0.6 or abs(ly) > 0.6 or getattr(p, "sprinting", False)) else 0.0)
        fg = self._fog_grid
        zg = w.zone_grid
        cur = self.zone

        # Render smooth uniform fog over UNEXPLORED tiles (cached per tile/viewport key)
        _mw, _mh = world_map_size(self.world)
        tx0 = max(0, view.left // TILE)
        ty0 = max(0, view.top // TILE)
        tx1 = min(_mw - 1, view.right // TILE + 1)
        ty1 = min(_mh - 1, view.bottom // TILE + 1)
        vkey = (ipx, ipy, int(rev_r), tx0, ty0, tx1, ty1, cur, self.map_id, vw, vh)
        if vkey != getattr(self, "_zone_veil_key", None):
            surf = self._zone_veil_surf
            mw, mh = surf.get_width(), surf.get_height()
            surf.fill((0, 0, 0, 0))
            span_x = max(1, tx1 - tx0)
            span_y = max(1, ty1 - ty0)
            unseen = 0
            for ty in range(ty0, ty1 + 1):
                frow = fg[ty]
                zrow = zg[ty]
                my = min(mh - 1, int((ty - ty0) * mh / float(span_y + 1)))
                for tx in range(tx0, tx1 + 1):
                    if frow[tx]:
                        continue
                    z = zrow[tx]
                    if z == Z_SECRET and cur != Z_SECRET:
                        a = 248
                    else:
                        d = min(math.hypot(tx - px, ty - py), math.hypot(tx - vx_f, ty - vy_f))
                        if d < rev_r + 3.5:
                            t = max(0.0, min(1.0, (d - (rev_r - 1.5)) / 5.0))
                            a = int(218 * t * t)
                        else:
                            a = 218
                    if a > 0:
                        unseen += 1
                        mx = min(mw - 1, int((tx - tx0) * mw / float(span_x + 1)))
                        surf.set_at((mx, my), (8, 10, 18, a))
            self._zone_culled = 1 if unseen > 0 else 0
            if unseen > 0:
                try:
                    pygame.transform.smoothscale(surf, (vw, vh), self._zone_veil_big)
                except Exception:
                    pass
            self._zone_veil_key = vkey
        if self._zone_culled:
            try:
                self.screen.blit(self._zone_veil_big, (0, 0))
            except Exception:
                pass

    def _ui_call(self, name):
        ui = self._ui
        if ui is None:
            try:
                import ui as ui_mod
            except Exception:
                self._ui = False
                return None
            self._ui = ui_mod
            ui = ui_mod
        if ui is False:
            return None
        fn = getattr(ui, name, None)
        if fn is None:
            return None
        return fn(self)

    def _draw_mire_atmosphere(self, scr, cx, cy):
        """Gentle drifting low swamp mist & calm teal fireflies/spores for Mirewood."""
        if _IS_ANDROID and getattr(self.settings, "preset", "low") == "low":
            return
        t = getattr(self, "time", 0.0)
        vw, vh = scr.get_size()
        mist = getattr(self, "_mire_mist", None)
        if mist is None or mist.get_size() != (vw, 96):
            mist = _l_opt_alpha(pygame.Surface((vw, 96), pygame.SRCALPHA))
            self._mire_mist = mist
        mist.fill((0, 0, 0, 0))
        for i in range(4):
            mx = int((t * (10 + i * 3) + i * 310 - cx * 0.25) % (vw + 260)) - 130
            my = 20 + i * 16
            pygame.draw.ellipse(mist, (124, 178, 158, 16), (mx, my, 240, 42))
        scr.blit(mist, (0, vh - 140))
        for i in range(14):
            fx = int(((i * 173 + math.sin(t * 0.6 + i) * 34) - cx * 0.6) % max(1, vw))
            fy = int(((i * 127 + math.cos(t * 0.8 + i * 1.3) * 28) - cy * 0.6) % max(1, vh))
            pulse = 0.45 + 0.55 * math.sin(t * 2.2 + i * 1.7)
            r = 2 if pulse > 0.7 else 1
            col = (int(96 + 48 * pulse), int(208 + 38 * pulse), int(172 + 28 * pulse))
            pygame.draw.circle(scr, col, (fx, fy), r)

    def _blit_frost(self):
        if self.frost_bg is not None:
            self.screen.blit(self.frost_bg, (0, 0))

    def draw(self):
        import time as _tprof
        _t0 = _tprof.perf_counter()
        scr = self.screen
        st = self.state
        self._menu_bg_baked = False
        _use_static_menu = _IS_ANDROID and (st in MENU_BG_STATES or (st == "saves" and getattr(self, "slots_return_state", "title") == "title"))
        if _use_static_menu:
            _cache = getattr(self, "_android_menu_bg", None)
            _ckey = (getattr(self, "map_id", ""), scr.get_size())
            if _cache is None or getattr(self, "_android_menu_bg_key", None) != _ckey:
                cam = self.camera
                cx, cy = cam.ox(), cam.oy()
                view = pygame.Rect(cx, cy, int(getattr(self, "view_w", SCREEN_W)), int(getattr(self, "view_h", SCREEN_H)))
                scr.fill((8, 10, 18))
                self.world.draw_ground(scr, cx, cy)
                props = self.world.visible_props(view, sort=False)
                self._frame_props = props
                self._frame_view = view
                self._draw_world(cx, cy, view, props=props)
                self._draw_darkness(cx, cy)
                self._frame_props = None
                self._frame_view = None
                # Bake dark veil + subtle logo glow right into the single static menu background surface
                self._ui_call("bake_menu_backdrop")
                try:
                    self._android_menu_bg = _l_opt_opaque(scr.copy())
                except Exception:
                    self._android_menu_bg = scr.copy()
                self._android_menu_bg_key = _ckey
                _cache = self._android_menu_bg
            else:
                scr.blit(_cache, (0, 0))
            self._menu_bg_baked = True
            self._prof_draw_ms = (_tprof.perf_counter() - _t0) * 1000.0
            _t_ui = _tprof.perf_counter()
            self.ui_hot = {}
        else:
            cam = self.camera
            cx, cy = cam.ox(), cam.oy()
            view = pygame.Rect(cx, cy, int(getattr(self, "view_w", SCREEN_W)), int(getattr(self, "view_h", SCREEN_H)))
            if not _IS_ANDROID:
                scr.fill((8, 10, 18))
            self.world.draw_ground(scr, cx, cy)
            props = self.world.visible_props(view, sort=False)
            self._frame_props = props
            self._frame_view = view
            self._draw_world(cx, cy, view, props=props)
            if isinstance(self.world, MirewoodWorld):
                self._draw_mire_atmosphere(scr, cx, cy)
                for e in getattr(self, "enemies", ()):
                    if getattr(e, "alive", False) and getattr(e, "is_boss", False) and getattr(e, "arena_lock", False):
                        bx = int(getattr(e, "spawn_x", e.x) - cx)
                        by = int(getattr(e, "spawn_y", e.y) - cy)
                        pulse = 0.5 + 0.5 * math.sin(self.time * 3.6)
                        pygame.draw.circle(scr, (92, 214, 186), (bx, by), 250, 4)
                        pygame.draw.circle(scr, (180, 246, 228), (bx, by), int(248 + 3 * pulse), 2)
            self._draw_darkness(cx, cy)
            if self.state not in MENU_BG_STATES and self.settings.gfx.get("zone_fog", True) and not self.debug:
                self._draw_zone_veil(cx, cy, view)
            self._frame_props = None
            self._frame_view = None
            self._prof_draw_ms = (_tprof.perf_counter() - _t0) * 1000.0
            self._skip_secondary_fx = _IS_ANDROID and self._prof_draw_ms > 25.0
            _t_ui = _tprof.perf_counter()
            self.ui_hot = {}
        if st == "title":
            self._ui_call("draw_main_menu")
        elif st == "hero_select":
            self._ui_call("draw_hero_select")
        elif st == "load_menu":
            self._ui_call("draw_load_menu")
        elif st == "play":
            self._ui_call("draw_play_hud")
        elif st == "dialogue":
            self._ui_call("draw_play_hud")
            self._ui_call("draw_dialogue")
        elif st == "levelup":
            self._blit_frost()
            self._ui_call("draw_levelup")
        elif st == "pause":
            self._blit_frost()
            self._ui_call("draw_pause")
        elif st == "saves":
            if getattr(self, "slots_return_state", "title") != "title":
                self._blit_frost()
            self._ui_call("draw_save_slots")
        elif st == "inventory":
            self._blit_frost()
            self._ui_call("draw_inventory")
        elif st == "shop":
            self._blit_frost()
            self._ui_call("draw_shop")
        elif st == "blacksmith":
            self._blit_frost()
            self._ui_call("draw_blacksmith")
        elif st == "travel":
            self._blit_frost()
            self._ui_call("draw_travel")
        elif st == "dead":
            self._ui_call("draw_death")
        elif st == "victory":
            self._ui_call("draw_victory")
        if self.settings_open:
            self.ui_hot = {}
            self._ui_call("draw_settings")
        if self.debug:
            self._ui_call("draw_debug")
        if st not in ("title", "hero_select", "victory", "dead") or self.settings_open:
            self._ui_call("draw_toasts")
        show_reticle = (
            self.state == "play"
            and not self.settings_open
            and bool(self.settings.gfx.get("cursor_reticle", True))
        )
        want_visible = not show_reticle
        if getattr(self, "_cursor_visible", None) != want_visible:
            try:
                pygame.mouse.set_visible(want_visible)
                self._cursor_visible = want_visible
            except Exception:
                pass
        if show_reticle and self.loading is None:
            self._ui_call("draw_reticle")
        if self.loading is not None:
            self._ui_call("draw_loading")
        import time as _tprof_end
        self._prof_ui_ms = (_tprof_end.perf_counter() - _t_ui) * 1000.0
        _t_flip = _tprof_end.perf_counter()
        self._present_display()
        self._prof_present_ms = (_tprof_end.perf_counter() - _t_flip) * 1000.0

    def run(self):
        import time as _tprof_run
        if self.state not in MENU_BG_STATES:
            self.audio.start_ambient()
        try:
            while not self._quit:
                cap = 0 if getattr(self, "_applied_vsync", False) else FPS
                raw = self.clock.tick(cap) / 1000.0
                dt = min(raw, 0.05)
                self.frame_ms = raw * 1000.0
                try:
                    self.fps = self.clock.get_fps() or (1.0 / raw if raw > 0.0 else 60.0)
                except Exception:
                    self.fps = 1.0 / raw if raw > 0.0 else 60.0
                self._handle_events()
                if self._quit:
                    break
                _tu = _tprof_run.perf_counter()
                self.update(dt)
                self._prof_upd_ms = (_tprof_run.perf_counter() - _tu) * 1000.0
                self.draw()
                if getattr(self, "touch", None) is not None and self.state == "play" and self._display is not None:
                    self.touch.draw(self._display)
                _tf = _tprof_run.perf_counter()
                pygame.display.flip()
                self._prof_flip_ms = (_tprof_run.perf_counter() - _tf) * 1000.0 + float(getattr(self, "_prof_present_ms", 0.0) or 0.0)
        finally:
            self.audio.stop()
            try:
                pygame.quit()
            except Exception:
                pass


# ==== END OF ENGINE ====
