"""Lightweight, framework-agnostic Companion AI module.

Zero Kivy/Pygame dependencies. Designed for Normal and Maniac game modes
and serializable via ``to_dict()`` / ``from_dict()`` for ``storage.py``.
"""

from __future__ import annotations

import math
from typing import Any, Callable, Iterable

TELEPORT_DISTANCE = 280.0

MODE_PRESETS: dict[str, dict[str, float]] = {
    "normal": {
        "move_speed": 175.0,
        "aggro_range": 220.0,
        "attack_range": 48.0,
        "attack_damage": 12.0,
        "attack_cooldown": 0.85,
        "follow_distance": 52.0,
        "teleport_distance": TELEPORT_DISTANCE,
    },
    "maniac": {
        "move_speed": 225.0,
        "aggro_range": 265.0,
        "attack_range": 54.0,
        "attack_damage": 16.0,
        "attack_cooldown": 0.60,
        "follow_distance": 46.0,
        "teleport_distance": TELEPORT_DISTANCE,
    },
}


def _get(obj: Any, key: str, default: Any = None) -> Any:
    if isinstance(obj, dict):
        return obj.get(key, default)
    return getattr(obj, key, default)


def _is_living_enemy(enemy: Any) -> bool:
    if enemy is None:
        return False
    alive = _get(enemy, "alive", None)
    if alive is not None:
        return bool(alive)
    hp = _get(enemy, "hp", None)
    if hp is not None:
        return float(hp) > 0.0
    return True


def _pos(entity: Any) -> tuple[float, float]:
    return float(_get(entity, "x", 0.0)), float(_get(entity, "y", 0.0))


class CompanionAI:
    """Autonomous companion that follows the player and attacks nearby enemies."""

    def __init__(
        self,
        x: float = 0.0,
        y: float = 0.0,
        mode: str = "normal",
        *,
        enabled: bool = True,
        move_speed: float | None = None,
        aggro_range: float | None = None,
        attack_range: float | None = None,
        attack_damage: float | None = None,
        attack_cooldown: float | None = None,
        follow_distance: float | None = None,
        teleport_distance: float = TELEPORT_DISTANCE,
        cooldown_timer: float = 0.0,
        facing_x: float = 1.0,
        facing_y: float = 0.0,
        state: str = "idle",
        target_id: str | int | None = None,
    ) -> None:
        self.x = float(x)
        self.y = float(y)
        self.vx = 0.0
        self.vy = 0.0
        self.facing_x = float(facing_x)
        self.facing_y = float(facing_y)
        self.enabled = bool(enabled)
        self.cooldown_timer = max(0.0, float(cooldown_timer))
        self.state = str(state)
        self.target_id = target_id
        self.mode = self._normalize_mode(mode)

        preset = MODE_PRESETS[self.mode]
        self.move_speed = float(preset["move_speed"] if move_speed is None else move_speed)
        self.aggro_range = float(preset["aggro_range"] if aggro_range is None else aggro_range)
        self.attack_range = float(preset["attack_range"] if attack_range is None else attack_range)
        self.attack_damage = float(preset["attack_damage"] if attack_damage is None else attack_damage)
        self.attack_cooldown = float(
            preset["attack_cooldown"] if attack_cooldown is None else attack_cooldown
        )
        self.follow_distance = float(
            preset["follow_distance"] if follow_distance is None else follow_distance
        )
        self.teleport_distance = float(teleport_distance)

    @staticmethod
    def _normalize_mode(mode: str) -> str:
        norm = str(mode).strip().lower()
        return norm if norm in MODE_PRESETS else "normal"

    def set_mode(self, mode: str) -> None:
        """Apply Normal or Maniac tuning presets."""
        self.mode = self._normalize_mode(mode)
        preset = MODE_PRESETS[self.mode]
        self.move_speed = preset["move_speed"]
        self.aggro_range = preset["aggro_range"]
        self.attack_range = preset["attack_range"]
        self.attack_damage = preset["attack_damage"]
        self.attack_cooldown = preset["attack_cooldown"]
        self.follow_distance = preset["follow_distance"]
        self.teleport_distance = preset["teleport_distance"]

    def _move_toward(self, tx: float, ty: float, dt: float, stop_dist: float) -> float:
        dx = tx - self.x
        dy = ty - self.y
        dist = math.hypot(dx, dy)
        if dist <= stop_dist or dist == 0.0:
            self.vx = 0.0
            self.vy = 0.0
            return dist
        nx, ny = dx / dist, dy / dist
        step = min(self.move_speed * dt, dist - stop_dist)
        self.x += nx * step
        self.y += ny * step
        self.vx = nx * self.move_speed
        self.vy = ny * self.move_speed
        self.facing_x, self.facing_y = nx, ny
        return dist

    def _teleport_to_player(self, px: float, py: float) -> None:
        angle = math.atan2(self.y - py, self.x - px) if (self.x != px or self.y != py) else 0.0
        offset = max(24.0, self.follow_distance * 0.75)
        self.x = px + math.cos(angle) * offset
        self.y = py + math.sin(angle) * offset
        self.vx = 0.0
        self.vy = 0.0
        self.target_id = None
        self.state = "teleport"

    def _find_nearest_enemy(self, enemies: Iterable[Any]) -> tuple[Any | None, float]:
        best_enemy: Any | None = None
        best_dist = float("inf")
        for enemy in enemies:
            if not _is_living_enemy(enemy):
                continue
            ex, ey = _pos(enemy)
            dist = math.hypot(ex - self.x, ey - self.y)
            if dist <= self.aggro_range and dist < best_dist:
                best_dist = dist
                best_enemy = enemy
        return best_enemy, best_dist

    def update(
        self,
        dt: float,
        player: Any,
        enemies: Iterable[Any] = (),
        *,
        paused: bool = False,
        modal_open: bool = False,
        on_attack: Callable[[Any, float], None] | None = None,
    ) -> dict[str, Any]:
        """Advance companion AI by ``dt`` seconds and return an action summary."""
        if not self.enabled or paused or modal_open or dt <= 0.0:
            self.vx = 0.0
            self.vy = 0.0
            if paused or modal_open:
                self.state = "paused"
            return {"state": self.state, "teleported": False, "attack": None}

        dt = min(float(dt), 0.1)
        if self.cooldown_timer > 0.0:
            self.cooldown_timer = max(0.0, self.cooldown_timer - dt)

        px, py = _pos(player)
        player_dist = math.hypot(px - self.x, py - self.y)

        if player_dist > self.teleport_distance:
            self._teleport_to_player(px, py)
            return {"state": self.state, "teleported": True, "attack": None}

        target, target_dist = self._find_nearest_enemy(enemies)
        if target is not None:
            self.target_id = _get(target, "id", None)
            ex, ey = _pos(target)
            if target_dist <= self.attack_range:
                self.vx = 0.0
                self.vy = 0.0
                if target_dist > 0.0:
                    self.facing_x = (ex - self.x) / target_dist
                    self.facing_y = (ey - self.y) / target_dist
                self.state = "attack"
                if self.cooldown_timer <= 0.0:
                    self.cooldown_timer = self.attack_cooldown
                    if on_attack is not None:
                        on_attack(target, self.attack_damage)
                    attack_event = {
                        "target": target,
                        "target_id": self.target_id,
                        "damage": self.attack_damage,
                    }
                    return {"state": self.state, "teleported": False, "attack": attack_event}
                return {"state": self.state, "teleported": False, "attack": None}

            self.state = "chase"
            self._move_toward(ex, ey, dt, self.attack_range * 0.85)
            return {"state": self.state, "teleported": False, "attack": None}

        self.target_id = None
        if player_dist > self.follow_distance:
            self.state = "follow"
            self._move_toward(px, py, dt, self.follow_distance)
        else:
            self.vx = 0.0
            self.vy = 0.0
            self.state = "idle"
        return {"state": self.state, "teleported": False, "attack": None}

    def to_dict(self) -> dict[str, Any]:
        """Serialize companion state for ``storage.py``."""
        return {
            "x": self.x,
            "y": self.y,
            "mode": self.mode,
            "enabled": self.enabled,
            "move_speed": self.move_speed,
            "aggro_range": self.aggro_range,
            "attack_range": self.attack_range,
            "attack_damage": self.attack_damage,
            "attack_cooldown": self.attack_cooldown,
            "follow_distance": self.follow_distance,
            "teleport_distance": self.teleport_distance,
            "cooldown_timer": self.cooldown_timer,
            "facing_x": self.facing_x,
            "facing_y": self.facing_y,
            "state": self.state,
            "target_id": self.target_id,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> CompanionAI:
        """Restore a ``CompanionAI`` instance from serialized data."""
        mode = cls._normalize_mode(data.get("mode", "normal"))
        preset = MODE_PRESETS[mode]
        return cls(
            x=float(data.get("x", 0.0)),
            y=float(data.get("y", 0.0)),
            mode=mode,
            enabled=bool(data.get("enabled", True)),
            move_speed=float(data.get("move_speed", preset["move_speed"])),
            aggro_range=float(data.get("aggro_range", preset["aggro_range"])),
            attack_range=float(data.get("attack_range", preset["attack_range"])),
            attack_damage=float(data.get("attack_damage", preset["attack_damage"])),
            attack_cooldown=float(data.get("attack_cooldown", preset["attack_cooldown"])),
            follow_distance=float(data.get("follow_distance", preset["follow_distance"])),
            teleport_distance=float(data.get("teleport_distance", TELEPORT_DISTANCE)),
            cooldown_timer=float(data.get("cooldown_timer", 0.0)),
            facing_x=float(data.get("facing_x", 1.0)),
            facing_y=float(data.get("facing_y", 0.0)),
            state=str(data.get("state", "idle")),
            target_id=data.get("target_id"),
        )
