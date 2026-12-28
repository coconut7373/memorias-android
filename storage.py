"""Lightweight, Kivy-friendly JSON persistence layer for Memorias (Android/Desktop).

Features:
- Always uses ``App.get_running_app().user_data_dir`` on Android, falling back
  to the directory containing this script on desktop.
- Atomic writes (``.tmp`` + ``fsync`` + ``os.replace``) for ``settings.json``
  and ``savegame.json`` to prevent partial/corrupted files on mobile kills.
- Multiple save slots with safe schema migration and corruption recovery.
- Graphics preset definitions tuned for 2GB RAM Android devices.
"""

from __future__ import annotations

import copy
import json
import logging
import os
import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

try:
    from kivy.app import App
    from kivy.utils import platform as _kivy_platform
except Exception:  # pragma: no cover - allows importing/testing without Kivy
    App = None  # type: ignore[assignment]
    _kivy_platform = "unknown"

logger = logging.getLogger("memorias.storage")

SETTINGS_FILENAME = "settings.json"
SAVEGAME_FILENAME = "savegame.json"

SETTINGS_SCHEMA_VERSION = 1
SAVEGAME_SCHEMA_VERSION = 1

DEFAULT_MAX_SLOTS = 3
DEFAULT_ACTIVE_SLOT = "slot_1"

VALID_PRESETS = ("low", "medium", "high")
VALID_TARGET_FPS = (30, 60)

GRAPHICS_PRESETS: Dict[str, Dict[str, Any]] = {
    "low": {
        "preset": "low",
        "target_fps": 30,
        "show_fps": False,
        "particles": False,
        "shadows": False,
        "screen_shake": False,
    },
    "medium": {
        "preset": "medium",
        "target_fps": 60,
        "show_fps": False,
        "particles": True,
        "shadows": False,
        "screen_shake": True,
    },
    "high": {
        "preset": "high",
        "target_fps": 60,
        "show_fps": False,
        "particles": True,
        "shadows": True,
        "screen_shake": True,
    },
}

DEFAULT_SETTINGS: Dict[str, Any] = {
    "schema_version": SETTINGS_SCHEMA_VERSION,
    "preset": "medium",
    "target_fps": 60,
    "show_fps": False,
    "particles": True,
    "shadows": False,
    "screen_shake": True,
    "sound_on": True,
}


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _to_bool(value: Any, default: bool) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    if isinstance(value, str):
        lowered = value.strip().lower()
        if lowered in ("1", "true", "yes", "on"):
            return True
        if lowered in ("0", "false", "no", "off"):
            return False
    return default


def _to_int(
    value: Any,
    default: int,
    min_value: Optional[int] = None,
    max_value: Optional[int] = None,
) -> int:
    try:
        if isinstance(value, bool):
            return default
        result = int(value)
    except (TypeError, ValueError):
        return default
    if min_value is not None and result < min_value:
        return min_value
    if max_value is not None and result > max_value:
        return max_value
    return result


def _to_float(
    value: Any,
    default: float,
    min_value: Optional[float] = None,
    max_value: Optional[float] = None,
) -> float:
    try:
        if isinstance(value, bool):
            return default
        result = float(value)
    except (TypeError, ValueError):
        return default
    if min_value is not None and result < min_value:
        return min_value
    if max_value is not None and result > max_value:
        return max_value
    return result


def _normalize_slot_id(slot_id: Any, max_slots: int = DEFAULT_MAX_SLOTS) -> str:
    if isinstance(slot_id, int):
        idx = max(1, min(max_slots, slot_id))
        return f"slot_{idx}"
    if isinstance(slot_id, str):
        cleaned = slot_id.strip().lower()
        if cleaned.isdigit():
            idx = max(1, min(max_slots, int(cleaned)))
            return f"slot_{idx}"
        if cleaned.startswith("slot_") and cleaned[5:].isdigit():
            idx = max(1, min(max_slots, int(cleaned[5:])))
            return f"slot_{idx}"
    return DEFAULT_ACTIVE_SLOT


def default_slot_data(slot_id: str = DEFAULT_ACTIVE_SLOT) -> Dict[str, Any]:
    """Return a fresh default save-slot dictionary."""
    return {
        "slot_id": _normalize_slot_id(slot_id),
        "updated_at": _utc_now_iso(),
        "play_time_sec": 0.0,
        "player_name": "Traveler",
        "chapter": 1,
        "level": 1,
        "hp": 100,
        "max_hp": 100,
        "mp": 50,
        "max_mp": 50,
        "xp": 0,
        "gold": 0,
        "position": {
            "map_id": "village_start",
            "x": 0.0,
            "y": 0.0,
        },
        "inventory": {},
        "flags": {},
        "memories_found": [],
        "custom": {},
    }


def default_savegame_data(max_slots: int = DEFAULT_MAX_SLOTS) -> Dict[str, Any]:
    """Return a fresh multi-slot savegame container."""
    return {
        "schema_version": SAVEGAME_SCHEMA_VERSION,
        "active_slot": DEFAULT_ACTIVE_SLOT,
        "slots": {f"slot_{i}": None for i in range(1, max_slots + 1)},
    }


def get_data_dir(override_dir: Optional[str] = None) -> str:
    """Resolve the persistent storage directory.

    - On Android: always uses ``App.get_running_app().user_data_dir``.
    - On desktop: falls back to the directory containing ``storage.py``.
    - ``override_dir`` is provided for explicit custom paths or unit tests.
    """
    if override_dir:
        base_dir = os.path.abspath(override_dir)
    elif _kivy_platform == "android":
        app = App.get_running_app() if App is not None else None
        user_data_dir = getattr(app, "user_data_dir", None) if app is not None else None
        if user_data_dir:
            base_dir = user_data_dir
        else:
            # Rare fallback if queried before App.build() starts on Android.
            base_dir = os.environ.get("ANDROID_PRIVATE") or os.path.dirname(
                os.path.abspath(__file__)
            )
    else:
        base_dir = os.path.dirname(os.path.abspath(__file__))

    os.makedirs(base_dir, exist_ok=True)
    return base_dir


def atomic_write_json(path: str, payload: Dict[str, Any]) -> bool:
    """Atomically write ``payload`` as UTF-8 JSON using ``.tmp`` + ``os.replace``."""
    parent = os.path.dirname(os.path.abspath(path))
    tmp_path = f"{path}.tmp"
    try:
        os.makedirs(parent, exist_ok=True)
        with open(tmp_path, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, ensure_ascii=False, indent=2, sort_keys=True)
            fh.flush()
            try:
                os.fsync(fh.fileno())
            except OSError:
                # Some virtual filesystems may not support fsync.
                pass
        os.replace(tmp_path, path)
        return True
    except Exception as exc:
        logger.warning("Failed atomic write to %s: %s", path, exc)
        try:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)
        except OSError:
            pass
        return False


def _quarantine_corrupt_file(path: str) -> None:
    """Preserve a corrupted file with a timestamp suffix for debugging."""
    stamp = int(time.time())
    backup_path = f"{path}.corrupt.{stamp}"
    try:
        if os.path.exists(path):
            os.replace(path, backup_path)
            logger.warning("Quarantined corrupted file %s -> %s", path, backup_path)
    except OSError as exc:
        logger.warning("Could not quarantine corrupted file %s: %s", path, exc)


def safe_read_json(path: str) -> Tuple[Optional[Dict[str, Any]], bool]:
    """Read a JSON object from ``path``.

    Returns ``(data, ok)``:
    - ``(None, True)`` if the file does not exist yet.
    - ``(dict, True)`` if valid JSON object was loaded.
    - ``(None, False)`` if the file is unreadable/corrupted (and quarantined).
    """
    if not os.path.exists(path):
        return None, True
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        if not isinstance(data, dict):
            raise ValueError(f"Expected JSON object, got {type(data).__name__}")
        return data, True
    except Exception as exc:
        logger.warning("Corrupted or unreadable JSON at %s: %s", path, exc)
        _quarantine_corrupt_file(path)
        return None, False


def _migrate_settings(raw: Dict[str, Any]) -> Dict[str, Any]:
    """Normalize and migrate settings JSON into the current schema."""
    migrated = copy.deepcopy(DEFAULT_SETTINGS)

    # Legacy alias support for early prototypes.
    preset_raw = raw.get("preset", raw.get("quality", migrated["preset"]))
    preset = str(preset_raw).strip().lower()
    if preset not in VALID_PRESETS:
        preset = DEFAULT_SETTINGS["preset"]
    migrated["preset"] = preset

    # Seed defaults from the chosen preset before applying explicit overrides.
    preset_defaults = GRAPHICS_PRESETS[preset]
    for key, val in preset_defaults.items():
        migrated[key] = val

    fps_raw = raw.get("target_fps", raw.get("fps", migrated["target_fps"]))
    fps = _to_int(fps_raw, migrated["target_fps"])
    migrated["target_fps"] = 60 if fps >= 45 else 30

    migrated["show_fps"] = _to_bool(raw.get("show_fps"), migrated["show_fps"])
    migrated["particles"] = _to_bool(raw.get("particles"), migrated["particles"])
    migrated["shadows"] = _to_bool(raw.get("shadows"), migrated["shadows"])
    migrated["screen_shake"] = _to_bool(
        raw.get("screen_shake", raw.get("shake")), migrated["screen_shake"]
    )
    migrated["sound_on"] = _to_bool(
        raw.get("sound_on", raw.get("sound", raw.get("sfx"))), migrated["sound_on"]
    )
    migrated["schema_version"] = SETTINGS_SCHEMA_VERSION
    return migrated


def _migrate_slot(raw: Dict[str, Any], slot_id: str) -> Dict[str, Any]:
    """Normalize and migrate a single save-slot dictionary."""
    base = default_slot_data(slot_id)

    updated_at = raw.get("updated_at")
    if isinstance(updated_at, str) and updated_at.strip():
        base["updated_at"] = updated_at.strip()

    base["play_time_sec"] = _to_float(raw.get("play_time_sec"), 0.0, min_value=0.0)

    player_name = raw.get("player_name")
    if isinstance(player_name, str) and player_name.strip():
        base["player_name"] = player_name.strip()[:24]

    base["chapter"] = _to_int(raw.get("chapter"), 1, min_value=1)
    base["level"] = _to_int(raw.get("level"), 1, min_value=1, max_value=999)

    max_hp = _to_int(raw.get("max_hp"), 100, min_value=1, max_value=99999)
    hp = _to_int(raw.get("hp"), max_hp, min_value=0, max_value=max_hp)
    base["max_hp"] = max_hp
    base["hp"] = hp

    max_mp = _to_int(raw.get("max_mp"), 50, min_value=0, max_value=99999)
    mp = _to_int(raw.get("mp"), max_mp, min_value=0, max_value=max_mp)
    base["max_mp"] = max_mp
    base["mp"] = mp

    base["xp"] = _to_int(raw.get("xp"), 0, min_value=0)
    base["gold"] = _to_int(raw.get("gold"), 0, min_value=0)

    raw_pos = raw.get("position")
    if isinstance(raw_pos, dict):
        map_id = raw_pos.get("map_id", "village_start")
        base["position"] = {
            "map_id": str(map_id) if map_id else "village_start",
            "x": _to_float(raw_pos.get("x"), 0.0),
            "y": _to_float(raw_pos.get("y"), 0.0),
        }

    raw_inv = raw.get("inventory")
    if isinstance(raw_inv, dict):
        inv: Dict[str, int] = {}
        for item_id, count in raw_inv.items():
            qty = _to_int(count, 0, min_value=0)
            if isinstance(item_id, str) and qty > 0:
                inv[item_id] = qty
        base["inventory"] = inv

    raw_flags = raw.get("flags")
    if isinstance(raw_flags, dict):
        flags: Dict[str, Any] = {}
        for flag_key, flag_val in raw_flags.items():
            if isinstance(flag_key, str) and isinstance(flag_val, (bool, int, float, str)):
                flags[flag_key] = flag_val
        base["flags"] = flags

    raw_memories = raw.get("memories_found")
    if isinstance(raw_memories, list):
        seen = set()
        memories: List[str] = []
        for mem in raw_memories:
            if isinstance(mem, str) and mem not in seen:
                seen.add(mem)
                memories.append(mem)
        base["memories_found"] = memories

    raw_custom = raw.get("custom")
    if isinstance(raw_custom, dict):
        base["custom"] = copy.deepcopy(raw_custom)

    return base


def _migrate_savegame(raw: Dict[str, Any], max_slots: int = DEFAULT_MAX_SLOTS) -> Dict[str, Any]:
    """Normalize and migrate savegame JSON into the multi-slot schema."""
    migrated = default_savegame_data(max_slots=max_slots)

    raw_slots = raw.get("slots")
    if isinstance(raw_slots, dict):
        for raw_key, slot_val in raw_slots.items():
            slot_id = _normalize_slot_id(raw_key, max_slots=max_slots)
            if isinstance(slot_val, dict):
                migrated["slots"][slot_id] = _migrate_slot(slot_val, slot_id)
    elif any(k in raw for k in ("level", "hp", "position", "inventory", "memories_found")):
        # Migrate legacy single-slot flat save into slot_1.
        migrated["slots"][DEFAULT_ACTIVE_SLOT] = _migrate_slot(raw, DEFAULT_ACTIVE_SLOT)

    migrated["active_slot"] = _normalize_slot_id(
        raw.get("active_slot", DEFAULT_ACTIVE_SLOT), max_slots=max_slots
    )
    migrated["schema_version"] = SAVEGAME_SCHEMA_VERSION
    return migrated


class StorageManager:
    """Manages ``settings.json`` and multi-slot ``savegame.json``."""

    def __init__(
        self,
        base_dir: Optional[str] = None,
        max_slots: int = DEFAULT_MAX_SLOTS,
    ) -> None:
        self._override_dir = base_dir
        self.max_slots = max(1, int(max_slots))

    @property
    def data_dir(self) -> str:
        return get_data_dir(self._override_dir)

    @property
    def settings_path(self) -> str:
        return os.path.join(self.data_dir, SETTINGS_FILENAME)

    @property
    def savegame_path(self) -> str:
        return os.path.join(self.data_dir, SAVEGAME_FILENAME)

    # ------------------------------------------------------------------
    # Settings API
    # ------------------------------------------------------------------

    def load_settings(self) -> Dict[str, Any]:
        """Load, validate, and migrate settings; writes defaults on missing/corrupt."""
        raw, ok = safe_read_json(self.settings_path)
        if raw is None:
            settings = copy.deepcopy(DEFAULT_SETTINGS)
            self.save_settings(settings)
            return settings

        settings = _migrate_settings(raw)
        if not ok or raw != settings:
            self.save_settings(settings)
        return settings

    def save_settings(self, settings: Dict[str, Any]) -> bool:
        """Validate and atomically persist ``settings.json``."""
        normalized = _migrate_settings(settings)
        return atomic_write_json(self.settings_path, normalized)

    def apply_preset(self, preset_name: str, current: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Apply a named graphics preset (``low``, ``medium``, ``high``) and save."""
        name = str(preset_name).strip().lower()
        if name not in GRAPHICS_PRESETS:
            name = DEFAULT_SETTINGS["preset"]
        settings = copy.deepcopy(current if current is not None else self.load_settings())
        settings.update(GRAPHICS_PRESETS[name])
        settings["schema_version"] = SETTINGS_SCHEMA_VERSION
        self.save_settings(settings)
        return settings

    def update_setting(self, key: str, value: Any) -> Dict[str, Any]:
        """Update a single setting key and atomically persist."""
        settings = self.load_settings()
        if key == "preset":
            return self.apply_preset(str(value), current=settings)
        settings[key] = value
        # Re-normalize without resetting user overrides from the preset.
        if key == "target_fps":
            settings["target_fps"] = 60 if _to_int(value, 60) >= 45 else 30
        elif key in ("show_fps", "particles", "shadows", "screen_shake", "sound_on"):
            settings[key] = _to_bool(value, DEFAULT_SETTINGS[key])
        settings = _migrate_settings(settings)
        self.save_settings(settings)
        return settings

    # ------------------------------------------------------------------
    # Savegame API (multiple slots)
    # ------------------------------------------------------------------

    def load_savegame(self) -> Dict[str, Any]:
        """Load, validate, and migrate ``savegame.json``."""
        raw, ok = safe_read_json(self.savegame_path)
        if raw is None:
            data = default_savegame_data(max_slots=self.max_slots)
            self.save_savegame(data)
            return data

        data = _migrate_savegame(raw, max_slots=self.max_slots)
        if not ok or raw != data:
            self.save_savegame(data)
        return data

    def save_savegame(self, data: Dict[str, Any]) -> bool:
        """Validate and atomically persist ``savegame.json``."""
        normalized = _migrate_savegame(data, max_slots=self.max_slots)
        return atomic_write_json(self.savegame_path, normalized)

    def get_active_slot(self) -> str:
        return self.load_savegame()["active_slot"]

    def set_active_slot(self, slot_id: Any) -> bool:
        data = self.load_savegame()
        data["active_slot"] = _normalize_slot_id(slot_id, max_slots=self.max_slots)
        return self.save_savegame(data)

    def load_slot(self, slot_id: Optional[Any] = None) -> Optional[Dict[str, Any]]:
        """Load a specific save slot (or the active slot if omitted)."""
        data = self.load_savegame()
        sid = _normalize_slot_id(
            data["active_slot"] if slot_id is None else slot_id,
            max_slots=self.max_slots,
        )
        slot = data["slots"].get(sid)
        return copy.deepcopy(slot) if isinstance(slot, dict) else None

    def save_slot(
        self,
        slot_data: Dict[str, Any],
        slot_id: Optional[Any] = None,
        set_active: bool = True,
    ) -> bool:
        """Save ``slot_data`` into ``slot_id`` atomically."""
        data = self.load_savegame()
        sid = _normalize_slot_id(
            data["active_slot"] if slot_id is None else slot_id,
            max_slots=self.max_slots,
        )
        normalized_slot = _migrate_slot(slot_data, sid)
        normalized_slot["updated_at"] = _utc_now_iso()
        data["slots"][sid] = normalized_slot
        if set_active:
            data["active_slot"] = sid
        return self.save_savegame(data)

    def delete_slot(self, slot_id: Any) -> bool:
        """Clear a save slot without deleting other slots."""
        data = self.load_savegame()
        sid = _normalize_slot_id(slot_id, max_slots=self.max_slots)
        data["slots"][sid] = None
        return self.save_savegame(data)

    def list_slots(self) -> List[Dict[str, Any]]:
        """Return lightweight metadata summaries for all save slots."""
        data = self.load_savegame()
        active = data["active_slot"]
        summaries: List[Dict[str, Any]] = []
        for idx in range(1, self.max_slots + 1):
            sid = f"slot_{idx}"
            slot = data["slots"].get(sid)
            if isinstance(slot, dict):
                summaries.append(
                    {
                        "slot_id": sid,
                        "occupied": True,
                        "is_active": sid == active,
                        "player_name": slot["player_name"],
                        "chapter": slot["chapter"],
                        "level": slot["level"],
                        "map_id": slot["position"]["map_id"],
                        "play_time_sec": slot["play_time_sec"],
                        "memories_count": len(slot["memories_found"]),
                        "updated_at": slot["updated_at"],
                    }
                )
            else:
                summaries.append(
                    {
                        "slot_id": sid,
                        "occupied": False,
                        "is_active": sid == active,
                    }
                )
        return summaries


# Module-level default instance and convenience functions.
_default_storage = StorageManager()


def load_settings() -> Dict[str, Any]:
    return _default_storage.load_settings()


def save_settings(settings: Dict[str, Any]) -> bool:
    return _default_storage.save_settings(settings)


def apply_preset(preset_name: str, current: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    return _default_storage.apply_preset(preset_name, current=current)


def update_setting(key: str, value: Any) -> Dict[str, Any]:
    return _default_storage.update_setting(key, value)


def load_savegame() -> Dict[str, Any]:
    return _default_storage.load_savegame()


def save_savegame(data: Dict[str, Any]) -> bool:
    return _default_storage.save_savegame(data)


def load_slot(slot_id: Optional[Any] = None) -> Optional[Dict[str, Any]]:
    return _default_storage.load_slot(slot_id)


def save_slot(
    slot_data: Dict[str, Any],
    slot_id: Optional[Any] = None,
    set_active: bool = True,
) -> bool:
    return _default_storage.save_slot(slot_data, slot_id=slot_id, set_active=set_active)


def delete_slot(slot_id: Any) -> bool:
    return _default_storage.delete_slot(slot_id)


def list_slots() -> List[Dict[str, Any]]:
    return _default_storage.list_slots()