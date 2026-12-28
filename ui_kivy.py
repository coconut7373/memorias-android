"""Lightweight Kivy UI, menus, HUD, modals, and multi-touch controls for Memorias Android.

Designed for 60 FPS on 20:9 rounded/notched displays (1080x2400 / 2400x1080):
- Flat Kivy widgets & cached canvas instructions (no blur shaders, no heavy full-screen alpha stacks).
- True multi-touch TouchControls with strict per-touch.uid ownership so movement and actions never conflict.
- Aspect-ratio safe-area insets with optional runtime cutout overrides from Android/JNI.
- 2 Hz minimap refresh and 4 Hz FPS + U/D/UI ms telemetry badge refresh to keep UI overhead minimal.
- Complete screens/modals: Main Menu, Hero Select, Play HUD, Pause, Save Slots, Settings,
  Dialogue, Level-Up Boons, Inventory, Shop, Blacksmith, Waystone Fast Travel, Death/Victory.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple
import math
import time

from kivy.clock import Clock
from kivy.core.window import Window
from kivy.graphics import Color, Ellipse, Line, Rectangle, RoundedRectangle
from kivy.graphics.texture import Texture
from kivy.metrics import dp, sp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.label import Label
from kivy.uix.scrollview import ScrollView
from kivy.uix.widget import Widget


# ---------------------------------------------------------------------------
# Flat Palette (opaque / high-opacity surfaces, zero blur, strong contrast)
# ---------------------------------------------------------------------------

class Palette:
    BG_DARK = (0.07, 0.08, 0.11, 1.0)
    PANEL = (0.11, 0.13, 0.17, 0.96)
    PANEL_ALT = (0.15, 0.17, 0.22, 0.98)
    PANEL_CARD = (0.13, 0.15, 0.20, 1.0)
    BORDER = (0.28, 0.33, 0.42, 1.0)
    BORDER_ACTIVE = (0.86, 0.68, 0.30, 1.0)

    TEXT = (0.94, 0.95, 0.97, 1.0)
    TEXT_MUTED = (0.64, 0.69, 0.77, 1.0)
    TEXT_DARK = (0.08, 0.09, 0.11, 1.0)

    ACCENT = (0.85, 0.65, 0.26, 1.0)       # warm gold
    ACCENT_HOVER = (0.94, 0.76, 0.36, 1.0)
    PRIMARY = (0.22, 0.48, 0.72, 1.0)      # steel blue
    DANGER = (0.78, 0.25, 0.24, 1.0)       # crimson
    SUCCESS = (0.24, 0.62, 0.40, 1.0)      # emerald

    HP = (0.82, 0.22, 0.22, 1.0)
    STAMINA = (0.25, 0.72, 0.42, 1.0)
    XP = (0.35, 0.60, 0.92, 1.0)
    BOSS_HP = (0.68, 0.16, 0.28, 1.0)
    BAR_BG = (0.05, 0.06, 0.08, 0.92)

    TOUCH_FILL = (0.12, 0.14, 0.19, 0.42)
    TOUCH_FILL_ACTIVE = (0.85, 0.65, 0.26, 0.55)
    TOUCH_RING = (0.82, 0.85, 0.90, 0.50)
    TOUCH_RING_SPRINT = (0.96, 0.74, 0.26, 0.88)

    RARITY = {
        "common": (0.72, 0.75, 0.80, 1.0),
        "uncommon": (0.30, 0.72, 0.45, 1.0),
        "rare": (0.30, 0.58, 0.92, 1.0),
        "epic": (0.68, 0.40, 0.90, 1.0),
        "legendary": (0.94, 0.70, 0.24, 1.0),
    }


HEROES: Tuple[Dict[str, str], ...] = (
    {
        "id": "knight",
        "name": "Knight",
        "role": "Vanguard • Shield & Blade",
        "stats": "HP +++   ATK ++   SPD +",
        "perk": "Wider parry window & heavy poise.",
    },
    {
        "id": "mage",
        "name": "Mage",
        "role": "Arcanist • Staff & Sigils",
        "stats": "HP +     ATK +++  SPD ++",
        "perk": "Chain-bolt Q & arcane ward E.",
    },
    {
        "id": "ranger",
        "name": "Ranger",
        "role": "Scout • Bow & Daggers",
        "stats": "HP ++    ATK ++   SPD +++",
        "perk": "Low-cost dash & crit volley.",
    },
)

DIFFICULTIES: Tuple[Dict[str, str], ...] = (
    {"id": "story", "name": "Story", "desc": "Forgiving combat, focus on lore."},
    {"id": "normal", "name": "Normal", "desc": "Balanced challenge as intended."},
    {"id": "heroic", "name": "Heroic", "desc": "Deadly foes, richer rewards."},
)


# ---------------------------------------------------------------------------
# Safe-area insets for 20:9 rounded/notched screens (1080x2400 / 2400x1080)
# ---------------------------------------------------------------------------

@dataclass
class SafeAreaInsets:
    left: float = 0.0
    top: float = 0.0
    right: float = 0.0
    bottom: float = 0.0


def compute_safe_insets(width: float, height: float) -> SafeAreaInsets:
    """Estimate safe margins for 20:9 / tall / notched displays."""
    if width <= 0 or height <= 0:
        return SafeAreaInsets(dp(12), dp(12), dp(12), dp(12))

    long_side = max(width, height)
    short_side = min(width, height)
    aspect = long_side / short_side
    is_landscape = width >= height

    if is_landscape:
        # 20:9 ~= 2.22; reserve notch/camera cutout & rounded corners on sides.
        horiz = max(dp(16), width * 0.048) if aspect >= 2.0 else max(dp(14), width * 0.025)
        top = max(dp(10), height * 0.022)
        bottom = max(dp(16), height * 0.036)  # gesture bar clearance
        return SafeAreaInsets(left=horiz, top=top, right=horiz, bottom=bottom)

    # Portrait (e.g., 1080x2400)
    horiz = max(dp(14), width * 0.032)
    top = max(dp(24), height * 0.042) if aspect >= 2.0 else max(dp(16), height * 0.028)
    bottom = max(dp(20), height * 0.030)
    return SafeAreaInsets(left=horiz, top=top, right=horiz, bottom=bottom)


# ---------------------------------------------------------------------------
# Callback bundle
# ---------------------------------------------------------------------------

@dataclass
class UICallbacks:
    on_move: Optional[Callable[[float, float, bool], None]] = None          # (dx, dy, sprinting)
    on_action: Optional[Callable[[str, bool], None]] = None                 # (action_name, pressed)
    on_quick_slot: Optional[Callable[[int], None]] = None                   # (slot_index 0..3)
    on_start_new_game: Optional[Callable[[str, str], None]] = None          # (hero_id, difficulty_id)
    on_continue: Optional[Callable[[], None]] = None
    on_pause_toggle: Optional[Callable[[bool], None]] = None                # (paused)
    on_save_slot: Optional[Callable[[int], None]] = None
    on_load_slot: Optional[Callable[[int], None]] = None
    on_delete_slot: Optional[Callable[[int], None]] = None
    on_settings_change: Optional[Callable[[Dict[str, Any]], None]] = None
    on_dialogue_choice: Optional[Callable[[int], None]] = None
    on_dialogue_close: Optional[Callable[[], None]] = None
    on_boon_pick: Optional[Callable[[str], None]] = None
    on_item_action: Optional[Callable[[str, str], None]] = None             # ("use"|"equip"|"drop", item_id)
    on_shop_buy: Optional[Callable[[str], None]] = None
    on_shop_sell: Optional[Callable[[str], None]] = None
    on_blacksmith_upgrade: Optional[Callable[[str], None]] = None
    on_waystone_travel: Optional[Callable[[str], None]] = None
    on_return_main_menu: Optional[Callable[[], None]] = None
    on_retry: Optional[Callable[[], None]] = None
    on_quit: Optional[Callable[[], None]] = None


# ---------------------------------------------------------------------------
# Low-level lightweight canvas helpers
# ---------------------------------------------------------------------------

def _make_cached_backdrop_texture(
    width: int = 256,
    height: int = 144,
    top_rgb: Tuple[int, int, int] = (20, 26, 40),
    bottom_rgb: Tuple[int, int, int] = (10, 11, 16),
    glow_rgb: Tuple[int, int, int] = (140, 102, 42),
) -> Texture:
    """Create a tiny cached gradient+subtle vignette texture (uploaded once)."""
    buf = bytearray(width * height * 3)
    cx = width * 0.5
    cy = height * 0.58
    inv_rx = 1.0 / max(1.0, width * 0.62)
    inv_ry = 1.0 / max(1.0, height * 0.65)
    idx = 0
    for y in range(height):
        t = y / max(1, height - 1)
        # Bottom-to-top in Kivy texture coordinates
        base_r = bottom_rgb[0] + (top_rgb[0] - bottom_rgb[0]) * t
        base_g = bottom_rgb[1] + (top_rgb[1] - bottom_rgb[1]) * t
        base_b = bottom_rgb[2] + (top_rgb[2] - bottom_rgb[2]) * t
        dy = (y - cy) * inv_ry
        dy2 = dy * dy
        for x in range(width):
            dx = (x - cx) * inv_rx
            d2 = dx * dx + dy2
            glow = max(0.0, 1.0 - d2)
            glow = glow * glow * 0.28
            r = int(min(255, base_r + glow_rgb[0] * glow))
            g = int(min(255, base_g + glow_rgb[1] * glow))
            b = int(min(255, base_b + glow_rgb[2] * glow))
            buf[idx] = r
            buf[idx + 1] = g
            buf[idx + 2] = b
            idx += 3

    tex = Texture.create(size=(width, height), colorfmt="rgb")
    tex.blit_buffer(bytes(buf), colorfmt="rgb", bufferfmt="ubyte")
    tex.wrap = "clamp_to_edge"
    tex.mag_filter = "linear"
    tex.min_filter = "linear"
    return tex


class FlatPanel(BoxLayout):
    """BoxLayout with a solid/high-opacity flat rounded rectangle and 1px border."""

    def __init__(
        self,
        bg_color: Tuple[float, float, float, float] = Palette.PANEL,
        border_color: Tuple[float, float, float, float] = Palette.BORDER,
        radius: float = 8.0,
        border_width: float = 1.1,
        **kwargs: Any,
    ) -> None:
        super().__init__(**kwargs)
        self._radius = dp(radius)
        self._border_w = dp(border_width)
        with self.canvas.before:
            self._bg_col = Color(*bg_color)
            self._bg_rect = RoundedRectangle(pos=self.pos, size=self.size, radius=[self._radius])
            self._bd_col = Color(*border_color)
            self._bd_line = RoundedRectangle(pos=self.pos, size=self.size, radius=[self._radius])
            # Draw border cleanly as Line so we don't need double fills
        # Replace second filled RoundedRectangle with crisp Line
        self.canvas.before.remove(self._bd_line)
        with self.canvas.before:
            self._bd_col = Color(*border_color)
            self._bd_line = Line(
                rounded_rectangle=(self.x, self.y, self.width, self.height, self._radius),
                width=self._border_w,
            )
        self.bind(pos=self._sync, size=self._sync)

    def set_colors(
        self,
        bg_color: Optional[Tuple[float, float, float, float]] = None,
        border_color: Optional[Tuple[float, float, float, float]] = None,
    ) -> None:
        if bg_color is not None:
            self._bg_col.rgba = bg_color
        if border_color is not None:
            self._bd_col.rgba = border_color

    def _sync(self, *_args: Any) -> None:
        self._bg_rect.pos = self.pos
        self._bg_rect.size = self.size
        self._bd_line.rounded_rectangle = (self.x, self.y, self.width, self.height, self._radius)


class FlatButton(Button):
    """Lightweight flat button using canvas.before (zero image assets required)."""

    def __init__(
        self,
        bg_color: Tuple[float, float, float, float] = Palette.PANEL_ALT,
        bg_down: Optional[Tuple[float, float, float, float]] = None,
        border_color: Tuple[float, float, float, float] = Palette.BORDER,
        text_color: Tuple[float, float, float, float] = Palette.TEXT,
        radius: float = 6.0,
        **kwargs: Any,
    ) -> None:
        kwargs.setdefault("background_normal", "")
        kwargs.setdefault("background_down", "")
        kwargs.setdefault("background_color", (0, 0, 0, 0))
        kwargs.setdefault("color", text_color)
        kwargs.setdefault("font_size", sp(14))
        kwargs.setdefault("bold", True)
        super().__init__(**kwargs)
        self._bg_normal = bg_color
        self._bg_down = bg_down or (
            min(1.0, bg_color[0] + 0.10),
            min(1.0, bg_color[1] + 0.10),
            min(1.0, bg_color[2] + 0.10),
            bg_color[3],
        )
        self._border_normal = border_color
        self._radius = dp(radius)
        with self.canvas.before:
            self._col = Color(*self._bg_normal)
            self._rect = RoundedRectangle(pos=self.pos, size=self.size, radius=[self._radius])
            self._bd_col = Color(*self._border_normal)
            self._bd = Line(
                rounded_rectangle=(self.x, self.y, self.width, self.height, self._radius),
                width=dp(1.0),
            )
        self.bind(pos=self._sync, size=self._sync, state=self._sync_state, disabled=self._sync_state)

    def set_style(
        self,
        bg_color: Tuple[float, float, float, float],
        border_color: Tuple[float, float, float, float] = Palette.BORDER,
        text_color: Optional[Tuple[float, float, float, float]] = None,
    ) -> None:
        self._bg_normal = bg_color
        self._bg_down = (
            min(1.0, bg_color[0] + 0.10),
            min(1.0, bg_color[1] + 0.10),
            min(1.0, bg_color[2] + 0.10),
            bg_color[3],
        )
        self._border_normal = border_color
        if text_color is not None:
            self.color = text_color
        self._sync_state()

    def _sync_state(self, *_args: Any) -> None:
        if self.disabled:
            self._col.rgba = (0.14, 0.15, 0.18, 0.65)
            self._bd_col.rgba = (0.24, 0.26, 0.30, 0.6)
        elif self.state == "down":
            self._col.rgba = self._bg_down
            self._bd_col.rgba = Palette.ACCENT
        else:
            self._col.rgba = self._bg_normal
            self._bd_col.rgba = self._border_normal

    def _sync(self, *_args: Any) -> None:
        self._rect.pos = self.pos
        self._rect.size = self.size
        self._bd.rounded_rectangle = (self.x, self.y, self.width, self.height, self._radius)


class FlatBar(Widget):
    """Lightweight horizontal stat bar; skips canvas updates when delta < 0.002."""

    def __init__(
        self,
        fill_color: Tuple[float, float, float, float],
        bg_color: Tuple[float, float, float, float] = Palette.BAR_BG,
        label_text: str = "",
        **kwargs: Any,
    ) -> None:
        super().__init__(**kwargs)
        self._ratio = 1.0
        self._drawn_ratio = -1.0
        with self.canvas:
            Color(*bg_color)
            self._bg = RoundedRectangle(pos=self.pos, size=self.size, radius=[dp(3)])
            self._fill_col = Color(*fill_color)
            self._fill = RoundedRectangle(pos=self.pos, size=self.size, radius=[dp(3)])
            Color(*Palette.BORDER)
            self._border = Line(rounded_rectangle=(self.x, self.y, self.width, self.height, dp(3)), width=1.0)
        self._label = Label(
            text=label_text,
            font_size=sp(10.5),
            bold=True,
            color=Palette.TEXT,
            halign="center",
            valign="middle",
        )
        self.add_widget(self._label)
        self.bind(pos=self._sync_all, size=self._sync_all)

    def set_value(self, current: float, maximum: float, text: Optional[str] = None) -> None:
        ratio = 0.0 if maximum <= 0 else max(0.0, min(1.0, current / maximum))
        if abs(ratio - self._drawn_ratio) >= 0.002:
            self._ratio = ratio
            self._drawn_ratio = ratio
            self._fill.size = (self.width * self._ratio, self.height)
        if text is not None and self._label.text != text:
            self._label.text = text

    def _sync_all(self, *_args: Any) -> None:
        self._bg.pos = self.pos
        self._bg.size = self.size
        self._fill.pos = self.pos
        self._fill.size = (self.width * self._ratio, self.height)
        self._border.rounded_rectangle = (self.x, self.y, self.width, self.height, dp(3))
        self._label.pos = self.pos
        self._label.size = self.size
        self._label.text_size = self.size


# ---------------------------------------------------------------------------
# Compact Minimap (updated strictly at 2 Hz)
# ---------------------------------------------------------------------------

class MinimapWidget(Widget):
    """Lightweight flat minimap refreshed at 2 Hz (every 0.5s)."""

    REFRESH_INTERVAL = 0.5

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self._accum = 0.0
        self._world_w = 100.0
        self._world_h = 100.0
        self._player_xy = (50.0, 50.0)
        self._player_angle = 0.0
        self._markers: List[Tuple[float, float, str]] = []  # (x, y, kind)
        self._dirty = True
        self._marker_colors = {
            "enemy": (0.90, 0.28, 0.28, 1.0),
            "boss": (1.00, 0.22, 0.50, 1.0),
            "npc": (0.35, 0.78, 0.95, 1.0),
            "waystone": (0.92, 0.76, 0.30, 1.0),
            "loot": (0.42, 0.88, 0.52, 1.0),
        }
        self.bind(pos=self._mark_dirty, size=self._mark_dirty)

    def _mark_dirty(self, *_args: Any) -> None:
        self._dirty = True

    def set_world_state(
        self,
        player_xy: Tuple[float, float],
        world_size: Tuple[float, float],
        markers: Optional[Sequence[Tuple[float, float, str]]] = None,
        player_angle: float = 0.0,
    ) -> None:
        self._player_xy = player_xy
        self._world_w = max(1.0, world_size[0])
        self._world_h = max(1.0, world_size[1])
        self._player_angle = player_angle
        if markers is not None:
            self._markers = list(markers)
        self._dirty = True

    def tick(self, dt: float) -> None:
        self._accum += dt
        if self._accum >= self.REFRESH_INTERVAL and self._dirty:
            self._accum = 0.0
            self._dirty = False
            self._redraw()

    def force_refresh(self) -> None:
        self._accum = 0.0
        self._dirty = False
        self._redraw()

    def _redraw(self) -> None:
        self.canvas.clear()
        x0, y0 = self.x, self.y
        w, h = self.width, self.height
        if w <= 4 or h <= 4:
            return
        with self.canvas:
            Color(0.06, 0.08, 0.11, 0.88)
            RoundedRectangle(pos=(x0, y0), size=(w, h), radius=[dp(6)])
            # Subtle grid crosshair
            Color(0.22, 0.27, 0.34, 0.45)
            Line(points=[x0 + w * 0.5, y0 + dp(4), x0 + w * 0.5, y0 + h - dp(4)], width=1.0)
            Line(points=[x0 + dp(4), y0 + h * 0.5, x0 + w - dp(4), y0 + h * 0.5], width=1.0)
            # Markers
            pad = dp(6)
            iw = max(1.0, w - pad * 2)
            ih = max(1.0, h - pad * 2)
            for mx, my, kind in self._markers:
                nx = max(0.0, min(1.0, mx / self._world_w))
                ny = max(0.0, min(1.0, my / self._world_h))
                col = self._marker_colors.get(kind, Palette.TEXT_MUTED)
                r = dp(3.5) if kind == "boss" else dp(2.4)
                Color(*col)
                Ellipse(pos=(x0 + pad + nx * iw - r, y0 + pad + ny * ih - r), size=(r * 2, r * 2))
            # Player dot + heading tick
            px = max(0.0, min(1.0, self._player_xy[0] / self._world_w))
            py = max(0.0, min(1.0, self._player_xy[1] / self._world_h))
            cx = x0 + pad + px * iw
            cy = y0 + pad + py * ih
            pr = dp(3.6)
            Color(*Palette.ACCENT)
            Ellipse(pos=(cx - pr, cy - pr), size=(pr * 2, pr * 2))
            hx = cx + math.cos(self._player_angle) * dp(7)
            hy = cy + math.sin(self._player_angle) * dp(7)
            Line(points=[cx, cy, hx, hy], width=dp(1.4))
            # Border
            Color(*Palette.BORDER)
            Line(rounded_rectangle=(x0, y0, w, h, dp(6)), width=dp(1.0))


# ---------------------------------------------------------------------------
# True Multi-Touch Controls Overlay
# ---------------------------------------------------------------------------

class _CircleTouchButton(Widget):
    """Canvas-drawn round action button supporting uid tracking and cooldown sweep."""

    def __init__(
        self,
        action: str,
        label: str,
        diameter_dp: float,
        fill_color: Tuple[float, float, float, float] = Palette.TOUCH_FILL,
        active_color: Tuple[float, float, float, float] = Palette.TOUCH_FILL_ACTIVE,
        **kwargs: Any,
    ) -> None:
        super().__init__(size_hint=(None, None), size=(dp(diameter_dp), dp(diameter_dp)), **kwargs)
        self.action = action
        self.pressed = False
        self.cooldown_ratio = 0.0
        self.badge_text = ""
        self._fill_idle = fill_color
        self._fill_active = active_color

        with self.canvas:
            self._fill_col = Color(*fill_color)
            self._bg = Ellipse(pos=self.pos, size=self.size)
            self._cd_col = Color(0.02, 0.03, 0.05, 0.0)
            self._cd_arc = Ellipse(pos=self.pos, size=self.size, angle_start=0, angle_end=0)
            self._ring_col = Color(*Palette.TOUCH_RING)
            self._ring = Line(circle=(self.center_x, self.center_y, self.width * 0.5), width=dp(1.4))

        self._lbl = Label(
            text=label,
            font_size=sp(11.5 if len(label) <= 5 else 9.8),
            bold=True,
            color=Palette.TEXT,
            halign="center",
            valign="middle",
        )
        self._badge = Label(
            text="",
            font_size=sp(9.5),
            bold=True,
            color=Palette.ACCENT_HOVER,
            halign="right",
            valign="top",
        )
        self.add_widget(self._lbl)
        self.add_widget(self._badge)
        self.bind(pos=self._sync, size=self._sync)

    def contains_point(self, x: float, y: float, hit_slop: float = 1.15) -> bool:
        r = (self.width * 0.5) * hit_slop
        dx = x - self.center_x
        dy = y - self.center_y
        return (dx * dx + dy * dy) <= (r * r)

    def set_pressed(self, value: bool) -> None:
        if self.pressed == value:
            return
        self.pressed = value
        self._fill_col.rgba = self._fill_active if value else self._fill_idle
        self._ring_col.rgba = Palette.ACCENT_HOVER if value else Palette.TOUCH_RING

    def set_cooldown(self, ratio: float) -> None:
        ratio = max(0.0, min(1.0, ratio))
        if abs(ratio - self.cooldown_ratio) < 0.02:
            return
        self.cooldown_ratio = ratio
        if ratio <= 0.001:
            self._cd_col.a = 0.0
            self._cd_arc.angle_end = 0
        else:
            self._cd_col.a = 0.62
            self._cd_arc.angle_start = 0
            self._cd_arc.angle_end = ratio * 360.0

    def set_badge(self, text: str) -> None:
        if self._badge.text != text:
            self._badge.text = text

    def set_label(self, text: str) -> None:
        if self._lbl.text != text:
            self._lbl.text = text

    def _sync(self, *_args: Any) -> None:
        self._bg.pos = self.pos
        self._bg.size = self.size
        self._cd_arc.pos = self.pos
        self._cd_arc.size = self.size
        self._ring.circle = (self.center_x, self.center_y, self.width * 0.5)
        self._lbl.pos = self.pos
        self._lbl.size = self.size
        self._lbl.text_size = self.size
        self._badge.pos = (self.x, self.y + dp(2))
        self._badge.size = (self.width - dp(4), self.height - dp(4))
        self._badge.text_size = self._badge.size


class _RectTouchButton(Widget):
    """Lightweight flat pill/square button with uid-safe touch hit test."""

    def __init__(
        self,
        action: str,
        label: str,
        width_dp: float,
        height_dp: float,
        fill_color: Tuple[float, float, float, float] = Palette.TOUCH_FILL,
        **kwargs: Any,
    ) -> None:
        super().__init__(size_hint=(None, None), size=(dp(width_dp), dp(height_dp)), **kwargs)
        self.action = action
        self.pressed = False
        self.cooldown_ratio = 0.0
        self._fill_idle = fill_color

        with self.canvas:
            self._fill_col = Color(*fill_color)
            self._bg = RoundedRectangle(pos=self.pos, size=self.size, radius=[dp(7)])
            self._cd_col = Color(0.02, 0.03, 0.05, 0.0)
            self._cd_rect = RoundedRectangle(pos=self.pos, size=(self.width, 0), radius=[dp(7)])
            self._ring_col = Color(*Palette.TOUCH_RING)
            self._ring = Line(rounded_rectangle=(self.x, self.y, self.width, self.height, dp(7)), width=dp(1.1))

        self._lbl = Label(text=label, font_size=sp(10.5), bold=True, color=Palette.TEXT, halign="center", valign="middle")
        self._count = Label(text="", font_size=sp(9.5), bold=True, color=Palette.ACCENT_HOVER, halign="right", valign="bottom")
        self.add_widget(self._lbl)
        self.add_widget(self._count)
        self.bind(pos=self._sync, size=self._sync)

    def contains_point(self, x: float, y: float) -> bool:
        slop = dp(4)
        return (self.x - slop <= x <= self.right + slop) and (self.y - slop <= y <= self.top + slop)

    def set_pressed(self, value: bool) -> None:
        if self.pressed == value:
            return
        self.pressed = value
        self._fill_col.rgba = Palette.TOUCH_FILL_ACTIVE if value else self._fill_idle
        self._ring_col.rgba = Palette.ACCENT_HOVER if value else Palette.TOUCH_RING

    def set_count(self, count: Optional[int]) -> None:
        txt = "" if count is None else str(count)
        if self._count.text != txt:
            self._count.text = txt

    def set_cooldown(self, ratio: float) -> None:
        ratio = max(0.0, min(1.0, ratio))
        if abs(ratio - self.cooldown_ratio) < 0.02:
            return
        self.cooldown_ratio = ratio
        self._cd_col.a = 0.0 if ratio <= 0.001 else 0.62
        self._cd_rect.size = (self.width, self.height * ratio)

    def set_label(self, text: str) -> None:
        if self._lbl.text != text:
            self._lbl.text = text

    def _sync(self, *_args: Any) -> None:
        self._bg.pos = self.pos
        self._bg.size = self.size
        self._cd_rect.pos = self.pos
        self._cd_rect.size = (self.width, self.height * self.cooldown_ratio)
        self._ring.rounded_rectangle = (self.x, self.y, self.width, self.height, dp(7))
        self._lbl.pos = self.pos
        self._lbl.size = self.size
        self._lbl.text_size = self.size
        self._count.pos = (self.x, self.y + dp(2))
        self._count.size = (self.width - dp(4), self.height - dp(2))
        self._count.text_size = self._count.size


class TouchControls(Widget):
    """True multi-touch overlay with strict per-touch.uid ownership.

    - Left virtual joystick: drag = move, outer ring (mag >= sprint_threshold) = sprint.
    - Right combat cluster: Attack, Dash, Parry, Q, E, F (Interact).
    - Quick slots (1..4) along lower center-right.
    - Utility buttons: Pause, Bag, HUD Toggle.
    """

    def __init__(
        self,
        callbacks: UICallbacks,
        on_hud_toggle: Optional[Callable[[], None]] = None,
        on_bag_toggle: Optional[Callable[[], None]] = None,
        on_pause_press: Optional[Callable[[], None]] = None,
        **kwargs: Any,
    ) -> None:
        super().__init__(**kwargs)
        self.callbacks = callbacks
        self._on_hud_toggle = on_hud_toggle
        self._on_bag_toggle = on_bag_toggle
        self._on_pause_press = on_pause_press

        self.insets = compute_safe_insets(Window.width, Window.height)
        self._controls_visible = True

        # Joystick state
        self.joy_radius = dp(58)
        self.knob_radius = dp(24)
        self.deadzone = 0.12
        self.sprint_threshold = 0.82
        self._joy_uid: Optional[int] = None
        self._joy_center = (dp(120), dp(110))
        self._joy_knob = self._joy_center
        self.move_vec: Tuple[float, float] = (0.0, 0.0)
        self.sprinting: bool = False

        # Draw joystick base + sprint ring + knob
        with self.canvas:
            self._joy_bg_col = Color(*Palette.TOUCH_FILL)
            self._joy_bg = Ellipse(size=(self.joy_radius * 2, self.joy_radius * 2))
            self._joy_sprint_col = Color(*Palette.TOUCH_RING)
            self._joy_sprint_ring = Line(width=dp(1.4))
            self._joy_knob_col = Color(0.90, 0.92, 0.96, 0.58)
            self._joy_knob_el = Ellipse(size=(self.knob_radius * 2, self.knob_radius * 2))

        self._sprint_lbl = Label(
            text="SPRINT",
            font_size=sp(8.5),
            bold=True,
            color=(0.96, 0.78, 0.30, 0.0),
            size_hint=(None, None),
            size=(dp(60), dp(16)),
        )
        self.add_widget(self._sprint_lbl)

        # Right combat cluster
        self.btn_attack = _CircleTouchButton("attack", "ATK", 72, (0.58, 0.18, 0.18, 0.55), (0.86, 0.28, 0.24, 0.78))
        self.btn_dash = _CircleTouchButton("dash", "DASH", 52, (0.16, 0.36, 0.52, 0.52))
        self.btn_parry = _CircleTouchButton("parry", "PARRY", 52, (0.34, 0.28, 0.54, 0.52))
        self.btn_q = _CircleTouchButton("skill_q", "Q", 48, (0.18, 0.42, 0.38, 0.52))
        self.btn_e = _CircleTouchButton("skill_e", "E", 48, (0.48, 0.34, 0.16, 0.52))
        self.btn_f = _CircleTouchButton("interact", "F", 46, (0.46, 0.40, 0.18, 0.55))

        self.combat_buttons: List[_CircleTouchButton] = [
            self.btn_attack,
            self.btn_dash,
            self.btn_parry,
            self.btn_q,
            self.btn_e,
            self.btn_f,
        ]
        for btn in self.combat_buttons:
            self.add_widget(btn)

        # 4 quick slots
        self.quick_slots: List[_RectTouchButton] = [
            _RectTouchButton(f"quick_{i}", f"{i + 1}", 44, 42) for i in range(4)
        ]
        for qs in self.quick_slots:
            self.add_widget(qs)

        # Utility buttons (top-right inside safe area)
        self.btn_pause = _RectTouchButton("pause", "II", 42, 34)
        self.btn_bag = _RectTouchButton("bag", "BAG", 48, 34)
        self.btn_hud = _RectTouchButton("hud_toggle", "HUD", 48, 34)
        self.util_buttons: List[_RectTouchButton] = [self.btn_pause, self.btn_bag, self.btn_hud]
        for ub in self.util_buttons:
            self.add_widget(ub)

        # uid -> widget mapping so simultaneous touches never conflict
        self._uid_map: Dict[int, Widget] = {}

        self.bind(pos=self._layout_controls, size=self._layout_controls)
        self._layout_controls()

    def apply_insets(self, insets: SafeAreaInsets) -> None:
        self.insets = insets
        self._layout_controls()

    def set_controls_visible(self, visible: bool) -> None:
        """Toggle combat/joystick/quick slots while keeping HUD toggle reachable."""
        self._controls_visible = visible
        alpha = 1.0 if visible else 0.0
        for w in (*self.combat_buttons, *self.quick_slots, self.btn_bag, self.btn_pause):
            w.opacity = alpha
            w.disabled = not visible
        self._joy_bg_col.a = Palette.TOUCH_FILL[3] if visible else 0.0
        self._joy_sprint_col.a = Palette.TOUCH_RING[3] if visible else 0.0
        self._joy_knob_col.a = 0.58 if visible else 0.0
        if not visible:
            self.reset_all_inputs()
        self.btn_hud.set_label("HUD" if visible else "SHOW")

    def set_cooldown(self, action: str, ratio: float) -> None:
        for b in self.combat_buttons:
            if b.action == action:
                b.set_cooldown(ratio)
                return
        for qs in self.quick_slots:
            if qs.action == action:
                qs.set_cooldown(ratio)
                return

    def set_quick_slot_info(self, index: int, label: str, count: Optional[int] = None) -> None:
        if 0 <= index < len(self.quick_slots):
            self.quick_slots[index].set_label(label)
            self.quick_slots[index].set_count(count)

    def reset_all_inputs(self) -> None:
        if self._joy_uid is not None:
            self._joy_uid = None
            self.move_vec = (0.0, 0.0)
            self.sprinting = False
            self._joy_knob = self._joy_center
            self._sync_joystick_canvas()
            if self.callbacks.on_move:
                self.callbacks.on_move(0.0, 0.0, False)
        for uid, widget in list(self._uid_map.items()):
            if hasattr(widget, "set_pressed"):
                widget.set_pressed(False)
            if isinstance(widget, _CircleTouchButton) and self.callbacks.on_action:
                self.callbacks.on_action(widget.action, False)
        self._uid_map.clear()

    def _layout_controls(self, *_args: Any) -> None:
        ins = self.insets
        w, h = self.width, self.height
        if w <= 0 or h <= 0:
            return

        # Left joystick anchored in bottom-left safe corner
        jx = self.x + ins.left + self.joy_radius + dp(18)
        jy = self.y + ins.bottom + self.joy_radius + dp(16)
        self._joy_center = (jx, jy)
        if self._joy_uid is None:
            self._joy_knob = self._joy_center
        self._sync_joystick_canvas()
        self._sprint_lbl.center_x = jx
        self._sprint_lbl.y = jy + self.joy_radius + dp(4)

        # Right combat cluster arranged ergonomically around right thumb arc
        rx = self.right - ins.right - dp(12)
        by = self.y + ins.bottom + dp(12)

        self.btn_attack.pos = (rx - self.btn_attack.width, by + dp(12))
        self.btn_dash.pos = (self.btn_attack.x - dp(62), by + dp(4))
        self.btn_parry.pos = (self.btn_attack.x - dp(54), by + dp(68))
        self.btn_q.pos = (self.btn_attack.x + dp(12), by + dp(94))
        self.btn_e.pos = (self.btn_attack.x - dp(54), by + dp(128))
        self.btn_f.pos = (self.btn_dash.x - dp(56), by + dp(56))

        # 4 quick slots centered slightly left of combat cluster at bottom
        slot_gap = dp(6)
        total_sw = sum(s.width for s in self.quick_slots) + slot_gap * 3
        sx = max(jx + self.joy_radius + dp(24), self.center_x - total_sw * 0.5)
        sy = self.y + ins.bottom + dp(6)
        # Prevent overlap with dash button on narrow screens
        max_right = self.btn_dash.x - dp(14)
        if sx + total_sw > max_right:
            sx = max(self.x + ins.left + self.joy_radius * 2 + dp(28), max_right - total_sw)
        cx = sx
        for qs in self.quick_slots:
            qs.pos = (cx, sy)
            cx += qs.width + slot_gap

        # Utility buttons at top-right safe corner
        ux = self.right - ins.right - dp(8)
        uy = self.top - ins.top - dp(38)
        self.btn_pause.pos = (ux - self.btn_pause.width, uy)
        self.btn_bag.pos = (self.btn_pause.x - dp(6) - self.btn_bag.width, uy)
        self.btn_hud.pos = (self.btn_bag.x - dp(6) - self.btn_hud.width, uy)

    def _sync_joystick_canvas(self) -> None:
        cx, cy = self._joy_center
        kx, ky = self._joy_knob
        self._joy_bg.pos = (cx - self.joy_radius, cy - self.joy_radius)
        self._joy_sprint_ring.circle = (cx, cy, self.joy_radius)
        self._joy_knob_el.pos = (kx - self.knob_radius, ky - self.knob_radius)
        if self.sprinting:
            self._joy_sprint_col.rgba = Palette.TOUCH_RING_SPRINT
            self._sprint_lbl.color = (0.98, 0.80, 0.30, 1.0)
        else:
            self._joy_sprint_col.rgba = (
                Palette.TOUCH_RING[0],
                Palette.TOUCH_RING[1],
                Palette.TOUCH_RING[2],
                Palette.TOUCH_RING[3] if self._controls_visible else 0.0,
            )
            self._sprint_lbl.color = (0.98, 0.80, 0.30, 0.0)

    def _update_joystick_from_touch(self, tx: float, ty: float) -> None:
        cx, cy = self._joy_center
        dx = tx - cx
        dy = ty - cy
        dist = math.hypot(dx, dy)
        if dist > self.joy_radius and dist > 0.0:
            nx = dx / dist
            ny = dy / dist
            clamped_dist = self.joy_radius
        elif dist > 0.0:
            nx = dx / dist
            ny = dy / dist
            clamped_dist = dist
        else:
            nx, ny, clamped_dist = 0.0, 0.0, 0.0

        self._joy_knob = (cx + nx * clamped_dist, cy + ny * clamped_dist)
        mag = clamped_dist / max(1.0, self.joy_radius)
        if mag < self.deadzone:
            vx, vy, sprinting = 0.0, 0.0, False
        else:
            scaled = (mag - self.deadzone) / (1.0 - self.deadzone)
            scaled = min(1.0, scaled)
            vx, vy = nx * scaled, ny * scaled
            sprinting = mag >= self.sprint_threshold

        self.move_vec = (vx, vy)
        self.sprinting = sprinting
        self._sync_joystick_canvas()
        if self.callbacks.on_move:
            self.callbacks.on_move(vx, vy, sprinting)

    def _in_joystick_zone(self, tx: float, ty: float) -> bool:
        # Left 42% of screen and lower 72% height so left thumb grabs reliably.
        return tx <= (self.x + self.width * 0.42) and ty <= (self.y + self.height * 0.72)

    def on_touch_down(self, touch) -> bool:
        if self.disabled or self.opacity <= 0.01:
            return False

        # HUD toggle always reachable even when controls hidden
        if self.btn_hud.contains_point(touch.x, touch.y):
            self._uid_map[touch.uid] = self.btn_hud
            self.btn_hud.set_pressed(True)
            return True

        if not self._controls_visible:
            return False

        # Utility buttons
        for ub in (self.btn_pause, self.btn_bag):
            if ub.contains_point(touch.x, touch.y):
                self._uid_map[touch.uid] = ub
                ub.set_pressed(True)
                return True

        # Combat buttons (highest priority on right side)
        for cb in self.combat_buttons:
            if cb.contains_point(touch.x, touch.y):
                self._uid_map[touch.uid] = cb
                cb.set_pressed(True)
                if self.callbacks.on_action:
                    self.callbacks.on_action(cb.action, True)
                return True

        # Quick slots
        for qs in self.quick_slots:
            if qs.contains_point(touch.x, touch.y):
                self._uid_map[touch.uid] = qs
                qs.set_pressed(True)
                return True

        # Virtual joystick (only if no finger currently owns it)
        if self._joy_uid is None and self._in_joystick_zone(touch.x, touch.y):
            self._joy_uid = touch.uid
            self._update_joystick_from_touch(touch.x, touch.y)
            return True

        return False

    def on_touch_move(self, touch) -> bool:
        if touch.uid == self._joy_uid:
            self._update_joystick_from_touch(touch.x, touch.y)
            return True
        if touch.uid in self._uid_map:
            return True
        return False

    def on_touch_up(self, touch) -> bool:
        if touch.uid == self._joy_uid:
            self._joy_uid = None
            self.move_vec = (0.0, 0.0)
            self.sprinting = False
            self._joy_knob = self._joy_center
            self._sync_joystick_canvas()
            if self.callbacks.on_move:
                self.callbacks.on_move(0.0, 0.0, False)
            return True

        widget = self._uid_map.pop(touch.uid, None)
        if widget is None:
            return False

        if hasattr(widget, "set_pressed"):
            widget.set_pressed(False)

        if isinstance(widget, _CircleTouchButton):
            if self.callbacks.on_action:
                self.callbacks.on_action(widget.action, False)
        elif widget is self.btn_hud:
            if self._on_hud_toggle:
                self._on_hud_toggle()
        elif widget is self.btn_bag:
            if self._on_bag_toggle:
                self._on_bag_toggle()
        elif widget is self.btn_pause:
            if self._on_pause_press:
                self._on_pause_press()
        elif widget in self.quick_slots:
            idx = self.quick_slots.index(widget)
            if self.callbacks.on_quick_slot:
                self.callbacks.on_quick_slot(idx)
        return True


# ---------------------------------------------------------------------------
# 1. Main Menu (cached backdrop for instant 60 FPS)
# ---------------------------------------------------------------------------

class MainMenuScreen(FloatLayout):
    def __init__(
        self,
        on_start: Callable[[], None],
        on_continue: Callable[[], None],
        on_settings: Callable[[], None],
        on_quit: Callable[[], None],
        **kwargs: Any,
    ) -> None:
        super().__init__(**kwargs)
        self._backdrop_tex = _make_cached_backdrop_texture()
        with self.canvas.before:
            Color(1, 1, 1, 1)
            self._bg_rect = Rectangle(pos=self.pos, size=self.size, texture=self._backdrop_tex)
        self.bind(pos=self._sync_bg, size=self._sync_bg)

        card = FlatPanel(
            orientation="vertical",
            spacing=dp(12),
            padding=(dp(28), dp(24)),
            size_hint=(None, None),
            size=(dp(340), dp(370)),
            pos_hint={"center_x": 0.5, "center_y": 0.5},
        )
        title = Label(
            text="MEMORIAS",
            font_size=sp(30),
            bold=True,
            color=Palette.ACCENT_HOVER,
            size_hint_y=None,
            height=dp(44),
        )
        subtitle = Label(
            text="Chronicles of the Shattered Veil",
            font_size=sp(12.5),
            color=Palette.TEXT_MUTED,
            size_hint_y=None,
            height=dp(22),
        )
        btn_start = FlatButton(
            text="START",
            bg_color=Palette.ACCENT,
            border_color=Palette.ACCENT_HOVER,
            text_color=Palette.TEXT_DARK,
            size_hint_y=None,
            height=dp(46),
        )
        btn_continue = FlatButton(text="CONTINUE / LOAD", size_hint_y=None, height=dp(44))
        btn_settings = FlatButton(text="SETTINGS", size_hint_y=None, height=dp(44))
        btn_quit = FlatButton(text="QUIT", bg_color=(0.30, 0.14, 0.15, 1.0), size_hint_y=None, height=dp(42))

        btn_start.bind(on_release=lambda *_: on_start())
        btn_continue.bind(on_release=lambda *_: on_continue())
        btn_settings.bind(on_release=lambda *_: on_settings())
        btn_quit.bind(on_release=lambda *_: on_quit())

        card.add_widget(title)
        card.add_widget(subtitle)
        card.add_widget(Widget(size_hint_y=None, height=dp(8)))
        card.add_widget(btn_start)
        card.add_widget(btn_continue)
        card.add_widget(btn_settings)
        card.add_widget(btn_quit)
        self.add_widget(card)

    def _sync_bg(self, *_args: Any) -> None:
        self._bg_rect.pos = self.pos
        self._bg_rect.size = self.size


# ---------------------------------------------------------------------------
# 2. Hero Select (Knight / Mage / Ranger + Story / Normal / Heroic)
# ---------------------------------------------------------------------------

class HeroSelectScreen(FloatLayout):
    def __init__(
        self,
        on_confirm: Callable[[str, str], None],
        on_back: Callable[[], None],
        **kwargs: Any,
    ) -> None:
        super().__init__(**kwargs)
        self._selected_hero = "knight"
        self._selected_diff = "normal"
        self._hero_btns: Dict[str, FlatButton] = {}
        self._diff_btns: Dict[str, FlatButton] = {}

        with self.canvas.before:
            Color(*Palette.BG_DARK)
            self._bg = Rectangle(pos=self.pos, size=self.size)
        self.bind(pos=self._sync_bg, size=self._sync_bg)

        panel = FlatPanel(
            orientation="vertical",
            spacing=dp(10),
            padding=(dp(20), dp(16)),
            size_hint=(0.88, 0.86),
            pos_hint={"center_x": 0.5, "center_y": 0.5},
        )
        panel.add_widget(
            Label(
                text="CHOOSE YOUR HERO",
                font_size=sp(20),
                bold=True,
                color=Palette.ACCENT_HOVER,
                size_hint_y=None,
                height=dp(30),
            )
        )

        # Hero row
        hero_row = BoxLayout(orientation="horizontal", spacing=dp(10), size_hint_y=0.46)
        for hero in HEROES:
            card = FlatPanel(orientation="vertical", spacing=dp(4), padding=dp(10), bg_color=Palette.PANEL_CARD)
            card.add_widget(
                Label(text=hero["name"], font_size=sp(17), bold=True, color=Palette.TEXT, size_hint_y=None, height=dp(26))
            )
            card.add_widget(
                Label(text=hero["role"], font_size=sp(11), color=Palette.ACCENT, size_hint_y=None, height=dp(20))
            )
            card.add_widget(
                Label(text=hero["stats"], font_size=sp(10.5), color=Palette.TEXT_MUTED, size_hint_y=None, height=dp(20))
            )
            perk = Label(text=hero["perk"], font_size=sp(10.5), color=Palette.TEXT, halign="center", valign="middle")
            perk.bind(size=lambda w, s: setattr(w, "text_size", s))
            card.add_widget(perk)

            btn = FlatButton(text="SELECT", size_hint_y=None, height=dp(34))
            btn.bind(on_release=lambda *_, hid=hero["id"]: self._select_hero(hid))
            self._hero_btns[hero["id"]] = btn
            card.add_widget(btn)
            hero_row.add_widget(card)
        panel.add_widget(hero_row)

        # Difficulty row
        panel.add_widget(
            Label(
                text="DIFFICULTY",
                font_size=sp(13),
                bold=True,
                color=Palette.TEXT_MUTED,
                size_hint_y=None,
                height=dp(20),
            )
        )
        diff_row = BoxLayout(orientation="horizontal", spacing=dp(10), size_hint_y=None, height=dp(58))
        for diff in DIFFICULTIES:
            btn = FlatButton(
                text=f"{diff['name']}\n[size=10sp]{diff['desc']}[/size]",
                markup=True,
                halign="center",
                valign="middle",
            )
            btn.bind(size=lambda w, s: setattr(w, "text_size", (s[0] - dp(8), s[1])))
            btn.bind(on_release=lambda *_, did=diff["id"]: self._select_diff(did))
            self._diff_btns[diff["id"]] = btn
            diff_row.add_widget(btn)
        panel.add_widget(diff_row)

        # Bottom actions
        actions = BoxLayout(orientation="horizontal", spacing=dp(12), size_hint_y=None, height=dp(42))
        btn_back = FlatButton(text="BACK", size_hint_x=0.32)
        btn_go = FlatButton(
            text="BEGIN JOURNEY",
            bg_color=Palette.ACCENT,
            border_color=Palette.ACCENT_HOVER,
            text_color=Palette.TEXT_DARK,
        )
        btn_back.bind(on_release=lambda *_: on_back())
        btn_go.bind(on_release=lambda *_: on_confirm(self._selected_hero, self._selected_diff))
        actions.add_widget(btn_back)
        actions.add_widget(btn_go)
        panel.add_widget(actions)

        self.add_widget(panel)
        self._refresh_selection()

    def _select_hero(self, hero_id: str) -> None:
        self._selected_hero = hero_id
        self._refresh_selection()

    def _select_diff(self, diff_id: str) -> None:
        self._selected_diff = diff_id
        self._refresh_selection()

    def _refresh_selection(self) -> None:
        for hid, btn in self._hero_btns.items():
            if hid == self._selected_hero:
                btn.text = "SELECTED"
                btn.set_style(Palette.ACCENT, Palette.ACCENT_HOVER, Palette.TEXT_DARK)
            else:
                btn.text = "SELECT"
                btn.set_style(Palette.PANEL_ALT, Palette.BORDER, Palette.TEXT)
        for did, btn in self._diff_btns.items():
            if did == self._selected_diff:
                btn.set_style(Palette.PRIMARY, Palette.ACCENT_HOVER, Palette.TEXT)
            else:
                btn.set_style(Palette.PANEL_ALT, Palette.BORDER, Palette.TEXT_MUTED)

    def _sync_bg(self, *_args: Any) -> None:
        self._bg.pos = self.pos
        self._bg.size = self.size


# ---------------------------------------------------------------------------
# 3. Play HUD (HP/Stamina/XP, 2 Hz minimap, boss bar, live FPS + U/D/UI ms)
# ---------------------------------------------------------------------------

class PlayHUD(FloatLayout):
    """Lightweight in-game HUD respecting 20:9 safe margins."""

    PERF_REFRESH_INTERVAL = 0.25  # 4 Hz text updates

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self.insets = compute_safe_insets(Window.width, Window.height)
        self._perf_accum = 0.0
        self._hud_visible = True

        # Top-left status bars
        self.status_panel = FlatPanel(
            orientation="vertical",
            spacing=dp(3),
            padding=(dp(8), dp(6)),
            bg_color=(0.08, 0.09, 0.12, 0.86),
            size_hint=(None, None),
            size=(dp(208), dp(74)),
        )
        top_row = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(16))
        self.lbl_hero = Label(text="LV 1  KNIGHT", font_size=sp(10.5), bold=True, color=Palette.ACCENT_HOVER, halign="left")
        self.lbl_gold = Label(text="0 G", font_size=sp(10.5), bold=True, color=Palette.ACCENT, halign="right")
        self.lbl_hero.bind(size=lambda w, s: setattr(w, "text_size", s))
        self.lbl_gold.bind(size=lambda w, s: setattr(w, "text_size", s))
        top_row.add_widget(self.lbl_hero)
        top_row.add_widget(self.lbl_gold)

        self.hp_bar = FlatBar(Palette.HP, label_text="HP 100 / 100", size_hint_y=None, height=dp(15))
        self.stamina_bar = FlatBar(Palette.STAMINA, label_text="ST 100", size_hint_y=None, height=dp(11))
        self.xp_bar = FlatBar(Palette.XP, label_text="XP 0 / 100", size_hint_y=None, height=dp(10))

        self.status_panel.add_widget(top_row)
        self.status_panel.add_widget(self.hp_bar)
        self.status_panel.add_widget(self.stamina_bar)
        self.status_panel.add_widget(self.xp_bar)
        self.add_widget(self.status_panel)

        # Compact minimap (below top-right utility buttons)
        self.minimap = MinimapWidget(size_hint=(None, None), size=(dp(102), dp(82)))
        self.add_widget(self.minimap)

        # Live FPS + U/D/UI ms badge
        self.perf_badge = Label(
            text="60 FPS  U:0.0 D:0.0 UI:0.0 ms",
            font_size=sp(9.5),
            bold=True,
            color=Palette.TEXT_MUTED,
            halign="left",
            valign="middle",
            size_hint=(None, None),
            size=(dp(210), dp(18)),
        )
        self.perf_badge.bind(size=lambda w, s: setattr(w, "text_size", s))
        self.add_widget(self.perf_badge)

        # Boss bar (top center, hidden unless active)
        self.boss_panel = FlatPanel(
            orientation="vertical",
            spacing=dp(2),
            padding=(dp(8), dp(5)),
            bg_color=(0.10, 0.06, 0.08, 0.90),
            border_color=Palette.BOSS_HP,
            size_hint=(None, None),
            size=(dp(300), dp(42)),
        )
        self.lbl_boss = Label(text="", font_size=sp(11.5), bold=True, color=Palette.TEXT, size_hint_y=None, height=dp(15))
        self.boss_bar = FlatBar(Palette.BOSS_HP, size_hint_y=None, height=dp(14))
        self.boss_panel.add_widget(self.lbl_boss)
        self.boss_panel.add_widget(self.boss_bar)
        self.boss_panel.opacity = 0.0
        self.add_widget(self.boss_panel)

        # Context interact prompt
        self.interact_pill = FlatPanel(
            orientation="horizontal",
            padding=(dp(10), dp(4)),
            bg_color=(0.10, 0.12, 0.16, 0.92),
            border_color=Palette.ACCENT,
            size_hint=(None, None),
            size=(dp(180), dp(28)),
        )
        self.lbl_interact = Label(text="[F] Interact", font_size=sp(11), bold=True, color=Palette.ACCENT_HOVER)
        self.interact_pill.add_widget(self.lbl_interact)
        self.interact_pill.opacity = 0.0
        self.add_widget(self.interact_pill)

        self.bind(pos=self._layout_hud, size=self._layout_hud)
        self._layout_hud()

    def apply_insets(self, insets: SafeAreaInsets) -> None:
        self.insets = insets
        self._layout_hud()

    def set_hud_visible(self, visible: bool) -> None:
        self._hud_visible = visible
        alpha = 1.0 if visible else 0.0
        self.status_panel.opacity = alpha
        self.minimap.opacity = alpha
        self.perf_badge.opacity = alpha
        if not visible:
            self.boss_panel.opacity = 0.0
            self.interact_pill.opacity = 0.0

    def _layout_hud(self, *_args: Any) -> None:
        ins = self.insets
        self.status_panel.pos = (self.x + ins.left + dp(8), self.top - ins.top - dp(8) - self.status_panel.height)
        self.perf_badge.pos = (self.status_panel.x + dp(2), self.status_panel.y - dp(20))
        self.minimap.pos = (
            self.right - ins.right - dp(8) - self.minimap.width,
            self.top - ins.top - dp(44) - self.minimap.height,
        )
        boss_w = min(dp(340), max(dp(200), self.width * 0.36))
        self.boss_panel.width = boss_w
        self.boss_panel.center_x = self.center_x
        self.boss_panel.top = self.top - ins.top - dp(8)
        self.interact_pill.center_x = self.center_x
        self.interact_pill.y = self.y + ins.bottom + dp(62)

    def update_stats(
        self,
        hp: float,
        max_hp: float,
        stamina: float,
        max_stamina: float,
        xp: float,
        max_xp: float,
        level: int,
        hero_name: str,
        gold: int,
    ) -> None:
        self.hp_bar.set_value(hp, max_hp, f"HP {int(hp)}/{int(max_hp)}")
        self.stamina_bar.set_value(stamina, max_stamina, f"ST {int(stamina)}/{int(max_stamina)}")
        self.xp_bar.set_value(xp, max_xp, f"XP {int(xp)}/{int(max_xp)}")
        self.lbl_hero.text = f"LV {level}  {hero_name.upper()}"
        self.lbl_gold.text = f"{gold} G"

    def set_boss(self, name: Optional[str], hp: float = 0.0, max_hp: float = 1.0) -> None:
        if not name or not self._hud_visible:
            self.boss_panel.opacity = 0.0
            return
        self.boss_panel.opacity = 1.0
        self.lbl_boss.text = name
        self.boss_bar.set_value(hp, max_hp, f"{int(hp)}/{int(max_hp)}")

    def set_interact_prompt(self, text: Optional[str]) -> None:
        if not text or not self._hud_visible:
            self.interact_pill.opacity = 0.0
            return
        self.lbl_interact.text = text
        self.interact_pill.width = max(dp(120), len(text) * dp(7.6) + dp(24))
        self.interact_pill.center_x = self.center_x
        self.interact_pill.opacity = 1.0

    def update_perf(self, dt: float, fps: float, update_ms: float, draw_ms: float, ui_ms: float) -> None:
        self.minimap.tick(dt)
        self._perf_accum += dt
        if self._perf_accum >= self.PERF_REFRESH_INTERVAL:
            self._perf_accum = 0.0
            self.perf_badge.text = f"{fps:4.0f} FPS  U:{update_ms:.1f} D:{draw_ms:.1f} UI:{ui_ms:.1f} ms"


# ---------------------------------------------------------------------------
# Modal Base (lightweight centered card, no heavy full-screen blur/shader)
# ---------------------------------------------------------------------------

class BaseModal(FloatLayout):
    """Centered flat modal dialog with minimal dim backing."""

    def __init__(
        self,
        title: str,
        width_ratio: float = 0.68,
        height_ratio: float = 0.78,
        on_close: Optional[Callable[[], None]] = None,
        **kwargs: Any,
    ) -> None:
        super().__init__(**kwargs)
        self._on_close = on_close
        with self.canvas.before:
            Color(0.02, 0.03, 0.05, 0.56)
            self._dim = Rectangle(pos=self.pos, size=self.size)
        self.bind(pos=self._sync_dim, size=self._sync_dim)

        self.card = FlatPanel(
            orientation="vertical",
            spacing=dp(8),
            padding=(dp(16), dp(14)),
            size_hint=(width_ratio, height_ratio),
            pos_hint={"center_x": 0.5, "center_y": 0.5},
        )
        header = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(32))
        self.title_lbl = Label(
            text=title,
            font_size=sp(17),
            bold=True,
            color=Palette.ACCENT_HOVER,
            halign="left",
            valign="middle",
        )
        self.title_lbl.bind(size=lambda w, s: setattr(w, "text_size", s))
        header.add_widget(self.title_lbl)
        if on_close is not None:
            close_btn = FlatButton(text="X", size_hint=(None, None), size=(dp(34), dp(30)), bg_color=(0.30, 0.14, 0.15, 1.0))
            close_btn.bind(on_release=lambda *_: on_close())
            header.add_widget(close_btn)
        self.card.add_widget(header)

        self.body = BoxLayout(orientation="vertical", spacing=dp(8))
        self.card.add_widget(self.body)
        self.add_widget(self.card)

    def on_touch_down(self, touch) -> bool:
        if self.opacity <= 0.01 or self.disabled:
            return False
        super().on_touch_down(touch)
        # Absorb touches while modal is open so game world doesn't react
        return True

    def _sync_dim(self, *_args: Any) -> None:
        self._dim.pos = self.pos
        self._dim.size = self.size


# ---------------------------------------------------------------------------
# 4. Pause, Save Slots, Settings
# ---------------------------------------------------------------------------

class PauseModal(BaseModal):
    def __init__(
        self,
        on_resume: Callable[[], None],
        on_saves: Callable[[], None],
        on_settings: Callable[[], None],
        on_main_menu: Callable[[], None],
        on_quit: Callable[[], None],
        **kwargs: Any,
    ) -> None:
        super().__init__("PAUSED", width_ratio=0.44, height_ratio=0.72, on_close=on_resume, **kwargs)
        for text, cb, bg in (
            ("RESUME", on_resume, Palette.ACCENT),
            ("SAVE / LOAD", on_saves, Palette.PANEL_ALT),
            ("SETTINGS", on_settings, Palette.PANEL_ALT),
            ("MAIN MENU", on_main_menu, Palette.PANEL_ALT),
            ("QUIT", on_quit, (0.32, 0.14, 0.15, 1.0)),
        ):
            btn = FlatButton(
                text=text,
                bg_color=bg,
                text_color=Palette.TEXT_DARK if bg == Palette.ACCENT else Palette.TEXT,
                size_hint_y=None,
                height=dp(42),
            )
            btn.bind(on_release=lambda *_, fn=cb: fn())
            self.body.add_widget(btn)


class SaveSlotsModal(BaseModal):
    def __init__(
        self,
        on_save: Callable[[int], None],
        on_load: Callable[[int], None],
        on_delete: Callable[[int], None],
        on_close: Callable[[], None],
        **kwargs: Any,
    ) -> None:
        super().__init__("SAVE SLOTS", width_ratio=0.72, height_ratio=0.78, on_close=on_close, **kwargs)
        self._on_save = on_save
        self._on_load = on_load
        self._on_delete = on_delete
        self._scroll = ScrollView()
        self._list = BoxLayout(orientation="vertical", spacing=dp(8), size_hint_y=None)
        self._list.bind(minimum_height=self._list.setter("height"))
        self._scroll.add_widget(self._list)
        self.body.add_widget(self._scroll)

    def populate(self, slots: Sequence[Optional[Dict[str, Any]]], allow_save: bool = True) -> None:
        self._list.clear_widgets()
        for idx, data in enumerate(slots):
            row = FlatPanel(
                orientation="horizontal",
                spacing=dp(8),
                padding=(dp(12), dp(8)),
                bg_color=Palette.PANEL_CARD,
                size_hint_y=None,
                height=dp(58),
            )
            if data:
                info_txt = f"Slot {idx + 1}  •  {data.get('hero', 'Hero')} Lv.{data.get('level', 1)}\n{data.get('zone', 'Unknown')}  —  {data.get('time', '00:00')}"
                col = Palette.TEXT
            else:
                info_txt = f"Slot {idx + 1}  •  Empty"
                col = Palette.TEXT_MUTED
            lbl = Label(text=info_txt, font_size=sp(12), color=col, halign="left", valign="middle")
            lbl.bind(size=lambda w, s: setattr(w, "text_size", s))
            row.add_widget(lbl)

            if allow_save:
                b_save = FlatButton(text="SAVE", size_hint=(None, None), size=(dp(68), dp(36)), bg_color=Palette.PRIMARY)
                b_save.bind(on_release=lambda *_, i=idx: self._on_save(i))
                row.add_widget(b_save)
            b_load = FlatButton(
                text="LOAD",
                size_hint=(None, None),
                size=(dp(68), dp(36)),
                bg_color=Palette.SUCCESS,
                disabled=(data is None),
            )
            b_load.bind(on_release=lambda *_, i=idx: self._on_load(i))
            row.add_widget(b_load)
            if data is not None:
                b_del = FlatButton(text="DEL", size_hint=(None, None), size=(dp(56), dp(36)), bg_color=Palette.DANGER)
                b_del.bind(on_release=lambda *_, i=idx: self._on_delete(i))
                row.add_widget(b_del)

            self._list.add_widget(row)


class SettingsModal(BaseModal):
    def __init__(
        self,
        initial: Optional[Dict[str, Any]],
        on_change: Callable[[Dict[str, Any]], None],
        on_close: Callable[[], None],
        **kwargs: Any,
    ) -> None:
        super().__init__("SETTINGS", width_ratio=0.66, height_ratio=0.80, on_close=on_close, **kwargs)
        self._on_change = on_change
        self.values: Dict[str, Any] = {
            "graphics": "medium",
            "fps_cap": 60,
            "shadows": True,
            "particles": True,
            "sound": True,
        }
        if initial:
            self.values.update(initial)

        # Graphics preset
        self._preset_btns: Dict[str, FlatButton] = {}
        row_g = BoxLayout(orientation="horizontal", spacing=dp(8), size_hint_y=None, height=dp(40))
        row_g.add_widget(self._row_label("Graphics Preset"))
        for preset in ("low", "medium", "high"):
            b = FlatButton(text=preset.upper(), size_hint_x=0.22)
            b.bind(on_release=lambda *_, p=preset: self._set("graphics", p))
            self._preset_btns[preset] = b
            row_g.add_widget(b)
        self.body.add_widget(row_g)

        # FPS cap
        self._fps_btns: Dict[int, FlatButton] = {}
        row_f = BoxLayout(orientation="horizontal", spacing=dp(8), size_hint_y=None, height=dp(40))
        row_f.add_widget(self._row_label("FPS Cap"))
        for cap in (30, 60):
            b = FlatButton(text=f"{cap} FPS", size_hint_x=0.33)
            b.bind(on_release=lambda *_, c=cap: self._set("fps_cap", c))
            self._fps_btns[cap] = b
            row_f.add_widget(b)
        self.body.add_widget(row_f)

        # Boolean toggles
        self._toggle_btns: Dict[str, FlatButton] = {}
        for key, label in (("shadows", "Shadows"), ("particles", "Particles"), ("sound", "Sound")):
            row = BoxLayout(orientation="horizontal", spacing=dp(8), size_hint_y=None, height=dp(40))
            row.add_widget(self._row_label(label))
            b = FlatButton(text="ON", size_hint_x=0.33)
            b.bind(on_release=lambda *_, k=key: self._set(k, not self.values[k]))
            self._toggle_btns[key] = b
            row.add_widget(b)
            self.body.add_widget(row)

        self._refresh()

    def _row_label(self, text: str) -> Label:
        lbl = Label(text=text, font_size=sp(13), color=Palette.TEXT, halign="left", valign="middle")
        lbl.bind(size=lambda w, s: setattr(w, "text_size", s))
        return lbl

    def _set(self, key: str, value: Any) -> None:
        self.values[key] = value
        self._refresh()
        self._on_change(dict(self.values))

    def _refresh(self) -> None:
        for p, b in self._preset_btns.items():
            active = self.values["graphics"] == p
            b.set_style(Palette.ACCENT if active else Palette.PANEL_ALT, Palette.ACCENT_HOVER if active else Palette.BORDER, Palette.TEXT_DARK if active else Palette.TEXT)
        for c, b in self._fps_btns.items():
            active = self.values["fps_cap"] == c
            b.set_style(Palette.PRIMARY if active else Palette.PANEL_ALT, Palette.ACCENT_HOVER if active else Palette.BORDER, Palette.TEXT)
        for k, b in self._toggle_btns.items():
            on = bool(self.values[k])
            b.text = "ON" if on else "OFF"
            b.set_style(Palette.SUCCESS if on else (0.30, 0.16, 0.16, 1.0), Palette.BORDER, Palette.TEXT)


# ---------------------------------------------------------------------------
# 5. Gameplay Modals: Dialogue, Level-Up Boons, Inventory, Shop, Blacksmith,
#    Waystone Fast Travel, Death/Victory
# ---------------------------------------------------------------------------

class DialogueModal(BaseModal):
    def __init__(
        self,
        on_choice: Callable[[int], None],
        on_close: Callable[[], None],
        **kwargs: Any,
    ) -> None:
        super().__init__("DIALOGUE", width_ratio=0.78, height_ratio=0.52, on_close=on_close, **kwargs)
        self.card.pos_hint = {"center_x": 0.5, "y": 0.06}
        self._on_choice = on_choice
        self._on_close_cb = on_close

        self.lbl_text = Label(text="", font_size=sp(13.5), color=Palette.TEXT, halign="left", valign="top")
        self.lbl_text.bind(size=lambda w, s: setattr(w, "text_size", s))
        self.body.add_widget(self.lbl_text)

        self._choices_box = BoxLayout(orientation="vertical", spacing=dp(6), size_hint_y=None)
        self._choices_box.bind(minimum_height=self._choices_box.setter("height"))
        self.body.add_widget(self._choices_box)

    def show_dialogue(self, speaker: str, text: str, choices: Sequence[str] = ()) -> None:
        self.title_lbl.text = speaker.upper()
        self.lbl_text.text = text
        self._choices_box.clear_widgets()
        if choices:
            for idx, ch in enumerate(choices):
                btn = FlatButton(text=ch, size_hint_y=None, height=dp(36), halign="left")
                btn.bind(on_release=lambda *_, i=idx: self._on_choice(i))
                self._choices_box.add_widget(btn)
        else:
            btn = FlatButton(
                text="CONTINUE",
                size_hint_y=None,
                height=dp(36),
                bg_color=Palette.ACCENT,
                text_color=Palette.TEXT_DARK,
            )
            btn.bind(on_release=lambda *_: self._on_close_cb())
            self._choices_box.add_widget(btn)


class LevelUpBoonsModal(BaseModal):
    def __init__(self, on_pick: Callable[[str], None], **kwargs: Any) -> None:
        super().__init__("LEVEL UP — CHOOSE A BOON", width_ratio=0.84, height_ratio=0.72, on_close=None, **kwargs)
        self._on_pick = on_pick
        self._row = BoxLayout(orientation="horizontal", spacing=dp(10))
        self.body.add_widget(self._row)

    def populate(self, boons: Sequence[Dict[str, Any]]) -> None:
        self._row.clear_widgets()
        for boon in boons[:3]:
            rarity = str(boon.get("rarity", "common")).lower()
            rcol = Palette.RARITY.get(rarity, Palette.BORDER)
            card = FlatPanel(orientation="vertical", spacing=dp(6), padding=dp(12), bg_color=Palette.PANEL_CARD, border_color=rcol, border_width=1.6)
            card.add_widget(Label(text=rarity.upper(), font_size=sp(10), bold=True, color=rcol, size_hint_y=None, height=dp(16)))
            card.add_widget(Label(text=str(boon.get("title", "Boon")), font_size=sp(15.5), bold=True, color=Palette.TEXT, size_hint_y=None, height=dp(26)))
            desc = Label(text=str(boon.get("desc", "")), font_size=sp(12), color=Palette.TEXT_MUTED, halign="center", valign="middle")
            desc.bind(size=lambda w, s: setattr(w, "text_size", s))
            card.add_widget(desc)
            btn = FlatButton(text="CLAIM", bg_color=rcol, text_color=Palette.TEXT_DARK, size_hint_y=None, height=dp(38))
            btn.bind(on_release=lambda *_, bid=str(boon.get("id", "")): self._on_pick(bid))
            card.add_widget(btn)
            self._row.add_widget(card)


class InventoryModal(BaseModal):
    def __init__(
        self,
        on_item_action: Callable[[str, str], None],
        on_close: Callable[[], None],
        **kwargs: Any,
    ) -> None:
        super().__init__("INVENTORY", width_ratio=0.82, height_ratio=0.82, on_close=on_close, **kwargs)
        self._on_item_action = on_item_action
        self._selected_item: Optional[Dict[str, Any]] = None

        self.lbl_equipped = Label(text="Weapon: —   |   Armor: —   |   Relic: —", font_size=sp(11.5), color=Palette.ACCENT, size_hint_y=None, height=dp(22))
        self.body.add_widget(self.lbl_equipped)

        split = BoxLayout(orientation="horizontal", spacing=dp(10))
        scroll = ScrollView(size_hint_x=0.60)
        self._grid = GridLayout(cols=2, spacing=dp(6), size_hint_y=None)
        self._grid.bind(minimum_height=self._grid.setter("height"))
        scroll.add_widget(self._grid)
        split.add_widget(scroll)

        detail = FlatPanel(orientation="vertical", spacing=dp(6), padding=dp(10), bg_color=Palette.PANEL_CARD, size_hint_x=0.40)
        self.lbl_det_name = Label(text="Select an item", font_size=sp(14.5), bold=True, color=Palette.TEXT, size_hint_y=None, height=dp(24))
        self.lbl_det_desc = Label(text="", font_size=sp(11.5), color=Palette.TEXT_MUTED, halign="left", valign="top")
        self.lbl_det_desc.bind(size=lambda w, s: setattr(w, "text_size", s))
        self.btn_use = FlatButton(text="USE / EQUIP", bg_color=Palette.ACCENT, text_color=Palette.TEXT_DARK, size_hint_y=None, height=dp(36), disabled=True)
        self.btn_drop = FlatButton(text="DROP", bg_color=Palette.DANGER, size_hint_y=None, height=dp(34), disabled=True)
        self.btn_use.bind(on_release=self._emit_primary)
        self.btn_drop.bind(on_release=self._emit_drop)
        detail.add_widget(self.lbl_det_name)
        detail.add_widget(self.lbl_det_desc)
        detail.add_widget(self.btn_use)
        detail.add_widget(self.btn_drop)
        split.add_widget(detail)

        self.body.add_widget(split)

    def populate(self, items: Sequence[Dict[str, Any]], equipped: Optional[Dict[str, str]] = None) -> None:
        eq = equipped or {}
        self.lbl_equipped.text = f"Weapon: {eq.get('weapon', '—')}   |   Armor: {eq.get('armor', '—')}   |   Relic: {eq.get('relic', '—')}"
        self._grid.clear_widgets()
        self._selected_item = None
        self.lbl_det_name.text = "Select an item"
        self.lbl_det_desc.text = ""
        self.btn_use.disabled = True
        self.btn_drop.disabled = True

        for item in items:
            rarity = str(item.get("rarity", "common")).lower()
            rcol = Palette.RARITY.get(rarity, Palette.BORDER)
            qty = item.get("qty", 1)
            suffix = f" x{qty}" if qty > 1 else ""
            b = FlatButton(
                text=f"{item.get('name', 'Item')}{suffix}",
                bg_color=Palette.PANEL_ALT,
                border_color=rcol,
                size_hint_y=None,
                height=dp(44),
            )
            b.bind(on_release=lambda *_, it=item: self._select(it))
            self._grid.add_widget(b)

    def _select(self, item: Dict[str, Any]) -> None:
        self._selected_item = item
        self.lbl_det_name.text = str(item.get("name", "Item"))
        self.lbl_det_desc.text = str(item.get("desc", ""))
        kind = str(item.get("kind", "consumable"))
        self.btn_use.text = "EQUIP" if kind in ("weapon", "armor", "relic") else "USE"
        self.btn_use.disabled = False
        self.btn_drop.disabled = False

    def _emit_primary(self, *_args: Any) -> None:
        if self._selected_item:
            kind = str(self._selected_item.get("kind", "consumable"))
            action = "equip" if kind in ("weapon", "armor", "relic") else "use"
            self._on_item_action(action, str(self._selected_item.get("id", "")))

    def _emit_drop(self, *_args: Any) -> None:
        if self._selected_item:
            self._on_item_action("drop", str(self._selected_item.get("id", "")))


class ShopModal(BaseModal):
    def __init__(
        self,
        on_buy: Callable[[str], None],
        on_sell: Callable[[str], None],
        on_close: Callable[[], None],
        **kwargs: Any,
    ) -> None:
        super().__init__("MERCHANT SHOP", width_ratio=0.76, height_ratio=0.80, on_close=on_close, **kwargs)
        self._on_buy = on_buy
        self._on_sell = on_sell
        self._mode = "buy"
        self._buy_items: List[Dict[str, Any]] = []
        self._sell_items: List[Dict[str, Any]] = []

        top = BoxLayout(orientation="horizontal", spacing=dp(8), size_hint_y=None, height=dp(36))
        self.btn_tab_buy = FlatButton(text="BUY", size_hint_x=0.25)
        self.btn_tab_sell = FlatButton(text="SELL", size_hint_x=0.25)
        self.lbl_gold = Label(text="Gold: 0 G", font_size=sp(13), bold=True, color=Palette.ACCENT_HOVER, halign="right")
        self.lbl_gold.bind(size=lambda w, s: setattr(w, "text_size", s))
        self.btn_tab_buy.bind(on_release=lambda *_: self._switch("buy"))
        self.btn_tab_sell.bind(on_release=lambda *_: self._switch("sell"))
        top.add_widget(self.btn_tab_buy)
        top.add_widget(self.btn_tab_sell)
        top.add_widget(self.lbl_gold)
        self.body.add_widget(top)

        scroll = ScrollView()
        self._list = BoxLayout(orientation="vertical", spacing=dp(6), size_hint_y=None)
        self._list.bind(minimum_height=self._list.setter("height"))
        scroll.add_widget(self._list)
        self.body.add_widget(scroll)

    def populate(self, gold: int, buy_items: Sequence[Dict[str, Any]], sell_items: Sequence[Dict[str, Any]]) -> None:
        self._gold = gold
        self._buy_items = list(buy_items)
        self._sell_items = list(sell_items)
        self.lbl_gold.text = f"Gold: {gold} G"
        self._switch(self._mode)

    def _switch(self, mode: str) -> None:
        self._mode = mode
        self.btn_tab_buy.set_style(Palette.ACCENT if mode == "buy" else Palette.PANEL_ALT, Palette.BORDER, Palette.TEXT_DARK if mode == "buy" else Palette.TEXT)
        self.btn_tab_sell.set_style(Palette.ACCENT if mode == "sell" else Palette.PANEL_ALT, Palette.BORDER, Palette.TEXT_DARK if mode == "sell" else Palette.TEXT)
        self._list.clear_widgets()
        src = self._buy_items if mode == "buy" else self._sell_items
        for item in src:
            price = int(item.get("price", 0))
            row = FlatPanel(orientation="horizontal", spacing=dp(8), padding=(dp(10), dp(6)), bg_color=Palette.PANEL_CARD, size_hint_y=None, height=dp(48))
            lbl = Label(text=f"{item.get('name', 'Item')}  —  {item.get('desc', '')}", font_size=sp(12), color=Palette.TEXT, halign="left", valign="middle")
            lbl.bind(size=lambda w, s: setattr(w, "text_size", s))
            row.add_widget(lbl)
            btn = FlatButton(
                text=f"{'BUY' if mode == 'buy' else 'SELL'} ({price}G)",
                size_hint=(None, None),
                size=(dp(108), dp(34)),
                bg_color=Palette.PRIMARY if mode == "buy" else Palette.SUCCESS,
                disabled=(mode == "buy" and price > getattr(self, "_gold", 0)),
            )
            iid = str(item.get("id", ""))
            btn.bind(on_release=lambda *_, i=iid, m=mode: self._on_buy(i) if m == "buy" else self._on_sell(i))
            row.add_widget(btn)
            self._list.add_widget(row)


class BlacksmithModal(BaseModal):
    def __init__(
        self,
        on_upgrade: Callable[[str], None],
        on_close: Callable[[], None],
        **kwargs: Any,
    ) -> None:
        super().__init__("BLACKSMITH FORGE", width_ratio=0.74, height_ratio=0.78, on_close=on_close, **kwargs)
        self._on_upgrade = on_upgrade
        self.lbl_gold = Label(text="Gold: 0 G", font_size=sp(13), bold=True, color=Palette.ACCENT_HOVER, halign="right", size_hint_y=None, height=dp(22))
        self.lbl_gold.bind(size=lambda w, s: setattr(w, "text_size", s))
        self.body.add_widget(self.lbl_gold)

        scroll = ScrollView()
        self._list = BoxLayout(orientation="vertical", spacing=dp(6), size_hint_y=None)
        self._list.bind(minimum_height=self._list.setter("height"))
        scroll.add_widget(self._list)
        self.body.add_widget(scroll)

    def populate(self, gold: int, gear: Sequence[Dict[str, Any]]) -> None:
        self.lbl_gold.text = f"Gold: {gold} G"
        self._list.clear_widgets()
        for item in gear:
            lvl = int(item.get("level", 1))
            cost = int(item.get("cost", 50))
            row = FlatPanel(orientation="horizontal", spacing=dp(8), padding=(dp(10), dp(6)), bg_color=Palette.PANEL_CARD, size_hint_y=None, height=dp(54))
            lbl = Label(
                text=f"{item.get('name', 'Gear')} +{lvl}  ->  +{lvl + 1}\n{item.get('preview', '')}",
                font_size=sp(11.8),
                color=Palette.TEXT,
                halign="left",
                valign="middle",
            )
            lbl.bind(size=lambda w, s: setattr(w, "text_size", s))
            row.add_widget(lbl)
            btn = FlatButton(
                text=f"FORGE ({cost}G)",
                size_hint=(None, None),
                size=(dp(116), dp(36)),
                bg_color=Palette.ACCENT,
                text_color=Palette.TEXT_DARK,
                disabled=(gold < cost),
            )
            btn.bind(on_release=lambda *_, i=str(item.get("id", "")): self._on_upgrade(i))
            row.add_widget(btn)
            self._list.add_widget(row)


class WaystoneModal(BaseModal):
    def __init__(
        self,
        on_travel: Callable[[str], None],
        on_close: Callable[[], None],
        **kwargs: Any,
    ) -> None:
        super().__init__("WAYSTONE FAST TRAVEL", width_ratio=0.70, height_ratio=0.76, on_close=on_close, **kwargs)
        self._on_travel = on_travel
        scroll = ScrollView()
        self._list = BoxLayout(orientation="vertical", spacing=dp(6), size_hint_y=None)
        self._list.bind(minimum_height=self._list.setter("height"))
        scroll.add_widget(self._list)
        self.body.add_widget(scroll)

    def populate(self, stones: Sequence[Dict[str, Any]]) -> None:
        self._list.clear_widgets()
        for ws in stones:
            unlocked = bool(ws.get("unlocked", False))
            row = FlatPanel(orientation="horizontal", spacing=dp(8), padding=(dp(12), dp(8)), bg_color=Palette.PANEL_CARD, size_hint_y=None, height=dp(52))
            lbl = Label(
                text=f"{ws.get('name', 'Waystone')}  •  {ws.get('region', '')}",
                font_size=sp(12.5),
                color=Palette.TEXT if unlocked else Palette.TEXT_MUTED,
                halign="left",
                valign="middle",
            )
            lbl.bind(size=lambda w, s: setattr(w, "text_size", s))
            row.add_widget(lbl)
            btn = FlatButton(
                text="TRAVEL" if unlocked else "LOCKED",
                size_hint=(None, None),
                size=(dp(94), dp(34)),
                bg_color=Palette.PRIMARY,
                disabled=not unlocked,
            )
            btn.bind(on_release=lambda *_, wid=str(ws.get("id", "")): self._on_travel(wid))
            row.add_widget(btn)
            self._list.add_widget(row)


class EndScreenModal(BaseModal):
    """Unified Death / Victory screen."""

    def __init__(
        self,
        on_retry: Callable[[], None],
        on_load_last: Callable[[], None],
        on_main_menu: Callable[[], None],
        **kwargs: Any,
    ) -> None:
        super().__init__("OUTCOME", width_ratio=0.58, height_ratio=0.66, on_close=None, **kwargs)
        self.lbl_sub = Label(text="", font_size=sp(13), color=Palette.TEXT_MUTED, size_hint_y=None, height=dp(24))
        self.lbl_stats = Label(text="", font_size=sp(13), color=Palette.TEXT, halign="center", valign="middle")
        self.lbl_stats.bind(size=lambda w, s: setattr(w, "text_size", s))
        self.body.add_widget(self.lbl_sub)
        self.body.add_widget(self.lbl_stats)

        btn_row = BoxLayout(orientation="horizontal", spacing=dp(10), size_hint_y=None, height=dp(42))
        b_retry = FlatButton(text="RETRY", bg_color=Palette.ACCENT, text_color=Palette.TEXT_DARK)
        b_load = FlatButton(text="LOAD SAVE", bg_color=Palette.PRIMARY)
        b_menu = FlatButton(text="MAIN MENU")
        b_retry.bind(on_release=lambda *_: on_retry())
        b_load.bind(on_release=lambda *_: on_load_last())
        b_menu.bind(on_release=lambda *_: on_main_menu())
        btn_row.add_widget(b_retry)
        btn_row.add_widget(b_load)
        btn_row.add_widget(b_menu)
        self.body.add_widget(btn_row)

    def configure(self, victory: bool, stats: Optional[Dict[str, Any]] = None) -> None:
        self.title_lbl.text = "VICTORY" if victory else "YOU DIED"
        self.title_lbl.color = Palette.ACCENT_HOVER if victory else Palette.DANGER
        self.lbl_sub.text = "The Veil is restored." if victory else "Your echo fades into ash..."
        st = stats or {}
        self.lbl_stats.text = (
            f"Level: {st.get('level', 1)}    •    Time: {st.get('time', '00:00')}\n"
            f"Foes Slain: {st.get('slain', 0)}    •    Gold: {st.get('gold', 0)} G"
        )


# ---------------------------------------------------------------------------
# Root UI Manager
# ---------------------------------------------------------------------------

class UIManager(FloatLayout):
    """Central lightweight UI layer hosting screens, HUD, touch controls, and modals."""

    def __init__(self, callbacks: Optional[UICallbacks] = None, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self.callbacks = callbacks or UICallbacks()
        self._insets_override: Optional[SafeAreaInsets] = None
        self._hud_visible = True
        self._active_modal: Optional[Widget] = None

        # Screens
        self.main_menu = MainMenuScreen(
            on_start=self.show_hero_select,
            on_continue=self._handle_continue,
            on_settings=lambda: self.open_modal("settings"),
            on_quit=self._handle_quit,
        )
        self.hero_select = HeroSelectScreen(
            on_confirm=self._handle_start_game,
            on_back=self.show_main_menu,
        )

        # Play layer (HUD + TouchControls)
        self.play_layer = FloatLayout()
        self.hud = PlayHUD()
        self.touch_controls = TouchControls(
            callbacks=self.callbacks,
            on_hud_toggle=self.toggle_hud,
            on_bag_toggle=lambda: self.open_modal("inventory"),
            on_pause_press=lambda: self.open_modal("pause"),
        )
        self.play_layer.add_widget(self.hud)
        self.play_layer.add_widget(self.touch_controls)

        # Modals
        self.modals: Dict[str, BaseModal] = {
            "pause": PauseModal(
                on_resume=self.close_modal,
                on_saves=lambda: self.open_modal("saves"),
                on_settings=lambda: self.open_modal("settings"),
                on_main_menu=self._handle_return_menu,
                on_quit=self._handle_quit,
            ),
            "saves": SaveSlotsModal(
                on_save=lambda i: self.callbacks.on_save_slot and self.callbacks.on_save_slot(i),
                on_load=lambda i: self.callbacks.on_load_slot and self.callbacks.on_load_slot(i),
                on_delete=lambda i: self.callbacks.on_delete_slot and self.callbacks.on_delete_slot(i),
                on_close=self.close_modal,
            ),
            "settings": SettingsModal(
                initial=None,
                on_change=lambda cfg: self.callbacks.on_settings_change and self.callbacks.on_settings_change(cfg),
                on_close=self.close_modal,
            ),
            "dialogue": DialogueModal(
                on_choice=lambda i: self.callbacks.on_dialogue_choice and self.callbacks.on_dialogue_choice(i),
                on_close=self._handle_dialogue_close,
            ),
            "boons": LevelUpBoonsModal(
                on_pick=self._handle_boon_pick,
            ),
            "inventory": InventoryModal(
                on_item_action=lambda act, iid: self.callbacks.on_item_action and self.callbacks.on_item_action(act, iid),
                on_close=self.close_modal,
            ),
            "shop": ShopModal(
                on_buy=lambda iid: self.callbacks.on_shop_buy and self.callbacks.on_shop_buy(iid),
                on_sell=lambda iid: self.callbacks.on_shop_sell and self.callbacks.on_shop_sell(iid),
                on_close=self.close_modal,
            ),
            "blacksmith": BlacksmithModal(
                on_upgrade=lambda iid: self.callbacks.on_blacksmith_upgrade and self.callbacks.on_blacksmith_upgrade(iid),
                on_close=self.close_modal,
            ),
            "waystone": WaystoneModal(
                on_travel=self._handle_waystone_travel,
                on_close=self.close_modal,
            ),
            "end": EndScreenModal(
                on_retry=self._handle_retry,
                on_load_last=lambda: self.open_modal("saves"),
                on_main_menu=self._handle_return_menu,
            ),
        }

        self.bind(size=self._on_resize)
        self.show_main_menu()

    # -- Safe area -----------------------------------------------------------

    def set_safe_insets(self, left: float, top: float, right: float, bottom: float) -> None:
        """Override safe-area insets directly from Android DisplayCutout / JNI."""
        self._insets_override = SafeAreaInsets(left, top, right, bottom)
        self._apply_insets()

    def _apply_insets(self) -> None:
        insets = self._insets_override or compute_safe_insets(self.width, self.height)
        self.hud.apply_insets(insets)
        self.touch_controls.apply_insets(insets)

    def _on_resize(self, *_args: Any) -> None:
        self._apply_insets()

    # -- Screen navigation ---------------------------------------------------

    def _clear_top_layers(self) -> None:
        self.close_modal()
        for w in (self.main_menu, self.hero_select, self.play_layer):
            if w.parent is self:
                self.remove_widget(w)

    def show_main_menu(self) -> None:
        self.touch_controls.reset_all_inputs()
        self._clear_top_layers()
        self.add_widget(self.main_menu)

    def show_hero_select(self) -> None:
        self._clear_top_layers()
        self.add_widget(self.hero_select)

    def show_play(self) -> None:
        self._clear_top_layers()
        self.add_widget(self.play_layer)
        self._apply_insets()

    def toggle_hud(self) -> None:
        self._hud_visible = not self._hud_visible
        self.hud.set_hud_visible(self._hud_visible)
        self.touch_controls.set_controls_visible(self._hud_visible)

    # -- Modal management ----------------------------------------------------

    def open_modal(self, name: str) -> Optional[BaseModal]:
        modal = self.modals.get(name)
        if modal is None:
            return None
        self.touch_controls.reset_all_inputs()
        if self._active_modal is not None and self._active_modal.parent is self:
            self.remove_widget(self._active_modal)
        self._active_modal = modal
        self.add_widget(modal)
        if name == "pause" and self.callbacks.on_pause_toggle:
            self.callbacks.on_pause_toggle(True)
        return modal

    def close_modal(self) -> None:
        was_pause = self._active_modal is self.modals["pause"]
        if self._active_modal is not None and self._active_modal.parent is self:
            self.remove_widget(self._active_modal)
        self._active_modal = None
        if was_pause and self.callbacks.on_pause_toggle:
            self.callbacks.on_pause_toggle(False)

    # -- Frame tick (fast, allocation-free) ----------------------------------

    def tick(self, dt: float, fps: float, update_ms: float, draw_ms: float, ui_ms: float) -> None:
        if self.play_layer.parent is self:
            self.hud.update_perf(dt, fps, update_ms, draw_ms, ui_ms)

    # -- Internal callback bridges -------------------------------------------

    def _handle_continue(self) -> None:
        if self.callbacks.on_continue:
            self.callbacks.on_continue()
        else:
            self.open_modal("saves")

    def _handle_start_game(self, hero_id: str, difficulty_id: str) -> None:
        self.show_play()
        if self.callbacks.on_start_new_game:
            self.callbacks.on_start_new_game(hero_id, difficulty_id)

    def _handle_dialogue_close(self) -> None:
        self.close_modal()
        if self.callbacks.on_dialogue_close:
            self.callbacks.on_dialogue_close()

    def _handle_boon_pick(self, boon_id: str) -> None:
        self.close_modal()
        if self.callbacks.on_boon_pick:
            self.callbacks.on_boon_pick(boon_id)

    def _handle_waystone_travel(self, waystone_id: str) -> None:
        self.close_modal()
        if self.callbacks.on_waystone_travel:
            self.callbacks.on_waystone_travel(waystone_id)

    def _handle_return_menu(self) -> None:
        self.show_main_menu()
        if self.callbacks.on_return_main_menu:
            self.callbacks.on_return_main_menu()

    def _handle_retry(self) -> None:
        self.close_modal()
        if self.callbacks.on_retry:
            self.callbacks.on_retry()

    def _handle_quit(self) -> None:
        if self.callbacks.on_quit:
            self.callbacks.on_quit()
        else:
            from kivy.app import App
            app = App.get_running_app()
            if app:
                app.stop()


# ---------------------------------------------------------------------------
# Standalone Preview Runner (`python ui_kivy.py`)
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    from kivy.app import App

    class _MemoriasUIPreview(App):
        def build(self) -> UIManager:
            # Preview in 20:9 landscape aspect scaled for desktop testing
            Window.size = (1200, 540)
            Window.clearcolor = Palette.BG_DARK

            cbs = UICallbacks(
                on_move=lambda dx, dy, sp: None,
                on_action=lambda act, down: print(f"[action] {act} down={down}"),
                on_quick_slot=lambda i: print(f"[quick] slot={i}"),
                on_start_new_game=lambda h, d: print(f"[start] hero={h} diff={d}"),
                on_settings_change=lambda cfg: print(f"[settings] {cfg}"),
            )
            self.ui = UIManager(callbacks=cbs)
            self.ui.hud.update_stats(82, 100, 64, 100, 45, 120, 3, "Knight", 240)
            self.ui.hud.set_boss("Ashen Warden", 620, 900)
            self.ui.hud.set_interact_prompt("[F] Talk to Elder")
            self.ui.hud.minimap.set_world_state(
                player_xy=(50, 50),
                world_size=(100, 100),
                markers=[(28, 66, "enemy"), (72, 62, "npc"), (80, 22, "waystone"), (52, 82, "boss")],
                player_angle=0.6,
            )
            self.ui.hud.minimap.force_refresh()
            self.ui.touch_controls.set_quick_slot_info(0, "HP", 3)
            self.ui.touch_controls.set_quick_slot_info(1, "MP", 2)
            self.ui.touch_controls.set_quick_slot_info(2, "OIL", 1)
            self.ui.touch_controls.set_quick_slot_info(3, "KEY", 1)
            self.ui.modals["saves"].populate(
                [
                    {"hero": "Knight", "level": 5, "zone": "Sunken Gate", "time": "01:42"},
                    {"hero": "Mage", "level": 2, "zone": "Ember Hamlet", "time": "00:34"},
                    None,
                ]
            )
            Clock.schedule_interval(self._tick, 1.0 / 60.0)
            return self.ui

        def _tick(self, dt: float) -> None:
            t0 = time.perf_counter()
            fps = Clock.get_fps()
            ui_ms = (time.perf_counter() - t0) * 1000.0
            self.ui.tick(dt, fps, 1.2, 3.4, ui_ms)

    _MemoriasUIPreview().run()