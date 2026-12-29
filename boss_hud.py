"""boss_hud.py — Boss HP bar widget and ground attack telegraph renderer."""
from __future__ import annotations

import math
from typing import Dict, List, Optional

from kivy.clock import Clock
from kivy.graphics import (
    Color,
    Ellipse,
    Line,
    Mesh,
    PopMatrix,
    PushMatrix,
    Rectangle,
    Rotate,
    RoundedRectangle,
)
from kivy.metrics import dp
from kivy.properties import BooleanProperty, NumericProperty, StringProperty
from kivy.uix.label import Label
from kivy.uix.widget import Widget

__all__ = ["BossBarWidget", "TelegraphRenderer"]


def _clamp01(value: float) -> float:
    return 0.0 if value < 0.0 else 1.0 if value > 1.0 else value


class BossBarWidget(Widget):
    """Large top-screen boss HP bar with name, phase badge, and smooth fill."""

    boss_name = StringProperty("")
    phase = NumericProperty(1)
    phase_label = StringProperty("PHASE 1")
    hp = NumericProperty(0.0)
    max_hp = NumericProperty(100.0)
    display_ratio = NumericProperty(0.0)
    ghost_ratio = NumericProperty(0.0)
    active = BooleanProperty(False)

    def __init__(self, auto_tick: bool = True, **kwargs) -> None:
        super().__init__(**kwargs)
        self._auto_tick = auto_tick
        self._tick_ev = None
        self._target_ratio = 0.0
        self.opacity = 0.0
        self.disabled = True
        self.size_hint = (1, None)
        self.height = dp(64)

        self._name_lbl = Label(
            text="",
            bold=True,
            font_size="16sp",
            halign="left",
            valign="middle",
            color=(0.98, 0.94, 0.92, 1.0),
        )
        self._phase_lbl = Label(
            text="",
            bold=True,
            font_size="13sp",
            halign="right",
            valign="middle",
            color=(1.0, 0.72, 0.35, 1.0),
        )
        self._hp_lbl = Label(
            text="",
            font_size="12sp",
            halign="center",
            valign="middle",
            color=(1.0, 0.97, 0.96, 0.95),
        )
        for lbl in (self._name_lbl, self._phase_lbl, self._hp_lbl):
            self.add_widget(lbl)

        self.bind(pos=self._redraw, size=self._redraw)
        self.bind(
            boss_name=self._sync_labels,
            phase_label=self._sync_labels,
            hp=self._sync_labels,
            max_hp=self._sync_labels,
            display_ratio=self._redraw,
            ghost_ratio=self._redraw,
            active=self._on_active,
        )
        self._redraw()

    def show_boss(
        self,
        name: str,
        max_hp: float,
        hp: Optional[float] = None,
        phase: int = 1,
        phase_text: Optional[str] = None,
    ) -> None:
        """Activate and display the boss bar."""
        self.boss_name = name
        self.max_hp = max(1.0, float(max_hp))
        self.hp = self.max_hp if hp is None else max(0.0, min(self.max_hp, float(hp)))
        self.phase = int(phase)
        self.phase_label = phase_text if phase_text is not None else f"PHASE {self.phase}"
        self._target_ratio = _clamp01(self.hp / self.max_hp)
        self.display_ratio = self._target_ratio
        self.ghost_ratio = self._target_ratio
        self.active = True
        self._sync_labels()
        self._redraw()

    def set_hp(
        self,
        hp: float,
        max_hp: Optional[float] = None,
        phase: Optional[int] = None,
        phase_text: Optional[str] = None,
    ) -> None:
        """Update boss HP and optional max HP or phase with smooth bar easing."""
        if max_hp is not None:
            self.max_hp = max(1.0, float(max_hp))
        self.hp = max(0.0, min(self.max_hp, float(hp)))
        if phase is not None:
            self.phase = int(phase)
            self.phase_label = phase_text if phase_text is not None else f"PHASE {self.phase}"
        elif phase_text is not None:
            self.phase_label = phase_text
        self._target_ratio = _clamp01(self.hp / self.max_hp)
        if not self.active and self.hp > 0.0:
            self.active = True

    def hide_boss(self) -> None:
        """Hide the boss bar and stop internal animation ticking."""
        self.active = False

    def update(self, dt: float) -> None:
        """Smoothly ease displayed and trailing damage ratios toward target."""
        if not self.active:
            return
        step_fast = min(1.0, dt * 8.0)
        step_slow = min(1.0, dt * 2.2)
        self.display_ratio += (self._target_ratio - self.display_ratio) * step_fast
        if self.ghost_ratio > self.display_ratio:
            self.ghost_ratio += (self.display_ratio - self.ghost_ratio) * step_slow
        else:
            self.ghost_ratio = self.display_ratio

    def _on_active(self, _inst, is_active: bool) -> None:
        self.opacity = 1.0 if is_active else 0.0
        self.disabled = not is_active
        if is_active and self._auto_tick and self._tick_ev is None:
            self._tick_ev = Clock.schedule_interval(self.update, 1.0 / 60.0)
        elif not is_active and self._tick_ev is not None:
            self._tick_ev.cancel()
            self._tick_ev = None

    def _sync_labels(self, *_args) -> None:
        self._name_lbl.text = self.boss_name.upper()
        self._phase_lbl.text = self.phase_label
        self._hp_lbl.text = f"{int(round(self.hp))} / {int(round(self.max_hp))}"

    def _redraw(self, *_args) -> None:
        pad_x = max(dp(18), self.width * 0.12)
        bar_w = max(dp(80), self.width - pad_x * 2.0)
        bar_h = dp(20)
        bar_x = self.x + (self.width - bar_w) * 0.5
        bar_y = self.y + dp(10)
        hdr_y = bar_y + bar_h + dp(4)
        hdr_h = dp(24)

        self._name_lbl.pos = (bar_x + dp(2), hdr_y)
        self._name_lbl.size = (bar_w * 0.65, hdr_h)
        self._name_lbl.text_size = self._name_lbl.size
        self._phase_lbl.pos = (bar_x + bar_w * 0.65, hdr_y)
        self._phase_lbl.size = (bar_w * 0.35 - dp(2), hdr_h)
        self._phase_lbl.text_size = self._phase_lbl.size
        self._hp_lbl.pos = (bar_x, bar_y)
        self._hp_lbl.size = (bar_w, bar_h)
        self._hp_lbl.text_size = self._hp_lbl.size

        self.canvas.before.clear()
        with self.canvas.before:
            Color(0.06, 0.04, 0.05, 0.80)
            RoundedRectangle(pos=(bar_x - dp(6), bar_y - dp(6)), size=(bar_w + dp(12), bar_h + dp(12)), radius=[dp(6)])
            Color(0.18, 0.09, 0.10, 0.92)
            RoundedRectangle(pos=(bar_x, bar_y), size=(bar_w, bar_h), radius=[dp(4)])
            if self.ghost_ratio > 0.0:
                Color(0.96, 0.72, 0.28, 0.65)
                RoundedRectangle(pos=(bar_x, bar_y), size=(bar_w * _clamp01(self.ghost_ratio), bar_h), radius=[dp(4)])
            if self.display_ratio > 0.0:
                Color(0.86, 0.14, 0.18, 0.96)
                RoundedRectangle(pos=(bar_x, bar_y), size=(bar_w * _clamp01(self.display_ratio), bar_h), radius=[dp(4)])
            Color(0.95, 0.78, 0.72, 0.55)
            Line(rounded_rectangle=(bar_x, bar_y, bar_w, bar_h, dp(4)), width=1.2)


class TelegraphRenderer(Widget):
    """Crisp semi-transparent red ground warning shapes before boss attacks."""

    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        self._telegraphs: List[Dict] = []
        self._next_id = 1
        self.bind(pos=lambda *_: self.redraw(), size=lambda *_: self.redraw())

    def _push(self, kind: str, duration: float, elapsed: float, tag: Optional[str], **data) -> str:
        tid = f"tg_{self._next_id}"
        self._next_id += 1
        self._telegraphs.append(
            {"id": tid, "kind": kind, "duration": max(0.05, float(duration)), "elapsed": max(0.0, float(elapsed)), "tag": tag, **data}
        )
        self.redraw()
        return tid

    def add_circle(self, cx: float, cy: float, radius: float, duration: float = 1.0, elapsed: float = 0.0, tag: Optional[str] = None) -> str:
        return self._push("circle", duration, elapsed, tag, cx=cx, cy=cy, radius=max(1.0, radius))

    def add_rect(
        self, cx: float, cy: float, width: float, height: float, angle: float = 0.0, duration: float = 1.0, elapsed: float = 0.0, tag: Optional[str] = None
    ) -> str:
        return self._push("rect", duration, elapsed, tag, cx=cx, cy=cy, width=max(1.0, width), height=max(1.0, height), angle=angle)

    def add_cone(
        self, ox: float, oy: float, radius: float, direction_deg: float, spread_deg: float, duration: float = 1.0, elapsed: float = 0.0, tag: Optional[str] = None
    ) -> str:
        return self._push("cone", duration, elapsed, tag, ox=ox, oy=oy, radius=max(1.0, radius), direction_deg=direction_deg, spread_deg=max(1.0, spread_deg))

    def remove(self, telegraph_id: str) -> None:
        self._telegraphs = [t for t in self._telegraphs if t["id"] != telegraph_id]
        self.redraw()

    def clear(self, tag: Optional[str] = None) -> None:
        self._telegraphs = [] if tag is None else [t for t in self._telegraphs if t["tag"] != tag]
        self.redraw()

    def update(self, dt: float) -> None:
        if not self._telegraphs:
            return
        alive: List[Dict] = []
        for t in self._telegraphs:
            t["elapsed"] += dt
            if t["elapsed"] < t["duration"]:
                alive.append(t)
        self._telegraphs = alive
        self.redraw()

    def redraw(self) -> None:
        self.canvas.clear()
        with self.canvas:
            for t in self._telegraphs:
                p = _clamp01(t["elapsed"] / t["duration"])
                pulse = 0.22 + 0.24 * p
                kind = t["kind"]
                if kind == "circle":
                    self._draw_circle(t["cx"], t["cy"], t["radius"], p, pulse)
                elif kind == "rect":
                    self._draw_rect(t["cx"], t["cy"], t["width"], t["height"], t["angle"], p, pulse)
                elif kind == "cone":
                    self._draw_cone(t["ox"], t["oy"], t["radius"], t["direction_deg"], t["spread_deg"], p, pulse)

    @staticmethod
    def _draw_circle(cx: float, cy: float, r: float, p: float, alpha: float) -> None:
        Color(0.95, 0.10, 0.12, alpha)
        Ellipse(pos=(cx - r, cy - r), size=(r * 2.0, r * 2.0))
        Color(1.0, 0.18, 0.18, 0.40)
        ir = r * p
        Ellipse(pos=(cx - ir, cy - ir), size=(ir * 2.0, ir * 2.0))
        Color(1.0, 0.25, 0.22, 0.92)
        Line(circle=(cx, cy, r), width=1.6)

    @staticmethod
    def _draw_rect(cx: float, cy: float, w: float, h: float, angle: float, p: float, alpha: float) -> None:
        hw, hh = w * 0.5, h * 0.5
        PushMatrix()
        Rotate(origin=(cx, cy), angle=angle)
        Color(0.95, 0.10, 0.12, alpha)
        Rectangle(pos=(cx - hw, cy - hh), size=(w, h))
        Color(1.0, 0.18, 0.18, 0.40)
        Rectangle(pos=(cx - hw, cy - hh), size=(w * p, h))
        Color(1.0, 0.25, 0.22, 0.92)
        Line(rectangle=(cx - hw, cy - hh, w, h), width=1.6)
        PopMatrix()

    @staticmethod
    def _draw_cone(ox: float, oy: float, r: float, dir_deg: float, spread_deg: float, p: float, alpha: float, segs: int = 24) -> None:
        half = spread_deg * 0.5
        start_rad = math.radians(dir_deg - half)
        step_rad = math.radians(spread_deg) / segs

        def _fan(rad_len: float) -> List[float]:
            verts = [ox, oy, 0.5, 0.5]
            for i in range(segs + 1):
                a = start_rad + step_rad * i
                verts.extend((ox + math.cos(a) * rad_len, oy + math.sin(a) * rad_len, 0.5, 0.5))
            return verts

        indices = list(range(segs + 2))
        Color(0.95, 0.10, 0.12, alpha)
        Mesh(vertices=_fan(r), indices=indices, mode="triangle_fan")
        Color(1.0, 0.18, 0.18, 0.40)
        Mesh(vertices=_fan(r * p), indices=indices, mode="triangle_fan")
        Color(1.0, 0.25, 0.22, 0.92)
        arc_pts = [ox, oy]
        for i in range(segs + 1):
            a = start_rad + step_rad * i
            arc_pts.extend((ox + math.cos(a) * r, oy + math.sin(a) * r))
        Line(points=arc_pts, close=True, width=1.6)
