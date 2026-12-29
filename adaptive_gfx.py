"""Adaptive FPS graphics quality controller (pure Python stdlib)."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from enum import Enum
import math


class QualityLevel(Enum):
    LOW = 0
    MEDIUM = 1
    HIGH = 2


@dataclass(frozen=True)
class QualityPreset:
    level: QualityLevel
    lighting: bool
    fog: bool
    heavy_fog: bool
    particles: bool
    particle_scale: float


PRESETS: dict[QualityLevel, QualityPreset] = {
    QualityLevel.HIGH: QualityPreset(QualityLevel.HIGH, True, True, True, True, 1.0),
    QualityLevel.MEDIUM: QualityPreset(QualityLevel.MEDIUM, True, True, False, True, 0.6),
    QualityLevel.LOW: QualityPreset(QualityLevel.LOW, False, False, False, False, 0.0),
}

OVERRIDE_MODES: dict[str, QualityLevel | None] = {
    "auto": None,
    "high": QualityLevel.HIGH,
    "medium": QualityLevel.MEDIUM,
    "low": QualityLevel.LOW,
}


class AdaptiveGraphicsController:
    """Tracks rolling-average FPS and adjusts graphics quality with hysteresis."""

    def __init__(
        self,
        *,
        initial_level: QualityLevel = QualityLevel.HIGH,
        window_size: int = 60,
        min_samples: int = 20,
        down_fps: float = 45.0,
        up_fps: float = 55.0,
        cooldown_s: float = 2.5,
        max_dt: float = 0.5,
        override: str = "auto",
    ) -> None:
        if window_size < 1:
            raise ValueError("window_size must be >= 1")
        if down_fps >= up_fps:
            raise ValueError("down_fps must be < up_fps for hysteresis")

        self._dts: deque[float] = deque(maxlen=window_size)
        self._min_samples = max(1, min(min_samples, window_size))
        self._down_fps = float(down_fps)
        self._up_fps = float(up_fps)
        self._cooldown_s = max(0.0, float(cooldown_s))
        self._max_dt = max(0.001, float(max_dt))
        self._cooldown_remaining = 0.0
        self._level = initial_level
        self._override: QualityLevel | None = None
        self.set_override(override)

    @property
    def level(self) -> QualityLevel:
        return self._override if self._override is not None else self._level

    @property
    def preset(self) -> QualityPreset:
        return PRESETS[self.level]

    @property
    def override(self) -> str:
        return "auto" if self._override is None else self._override.name.lower()

    @property
    def avg_fps(self) -> float:
        total = sum(self._dts)
        return len(self._dts) / total if total > 0.0 else 0.0

    def set_override(self, mode: str) -> QualityLevel:
        """Set manual override for Settings: 'auto', 'high', 'medium', or 'low'."""
        key = mode.strip().lower()
        if key not in OVERRIDE_MODES:
            raise ValueError(f"Unknown override {mode!r}; expected one of: {', '.join(OVERRIDE_MODES)}")
        self._override = OVERRIDE_MODES[key]
        if self._override is not None:
            self._level = self._override
        self._cooldown_remaining = self._cooldown_s
        return self.level

    def reset(self, level: QualityLevel | None = None) -> None:
        """Clear FPS history and cooldown timer."""
        self._dts.clear()
        self._cooldown_remaining = 0.0
        if level is not None and self._override is None:
            self._level = level

    def update(self, dt: float) -> QualityLevel:
        """Record frame delta time (seconds) and return the active quality level."""
        if not math.isfinite(dt) or dt <= 0.0:
            return self.level

        clamped_dt = min(dt, self._max_dt)
        self._dts.append(clamped_dt)

        if self._cooldown_remaining > 0.0:
            self._cooldown_remaining = max(0.0, self._cooldown_remaining - clamped_dt)

        if self._override is not None or len(self._dts) < self._min_samples or self._cooldown_remaining > 0.0:
            return self.level

        fps = self.avg_fps
        if fps < self._down_fps and self._level.value > QualityLevel.LOW.value:
            self._level = QualityLevel(self._level.value - 1)
            self._cooldown_remaining = self._cooldown_s
        elif fps > self._up_fps and self._level.value < QualityLevel.HIGH.value:
            self._level = QualityLevel(self._level.value + 1)
            self._cooldown_remaining = self._cooldown_s
        return self.level
