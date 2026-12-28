import math
import pygame

ACTION_KEYS = {
    "dash": pygame.K_SPACE,
    "skill_q": pygame.K_q,
    "skill_e": pygame.K_e,
    "interact": pygame.K_f,
    "bag": pygame.K_i,
    "pause": pygame.K_ESCAPE,
    "slot1": pygame.K_1,
    "slot2": pygame.K_2,
    "slot3": pygame.K_3,
    "slot4": pygame.K_4,
}


class TouchControls:
    """Multi-touch on-screen controls for Memorias on Android.

    Supports aspect-ratio safe margins (16:9, 19:9, 20:9, 21:9), cached label
    surfaces for smooth rendering, and a built-in HUD visibility toggle button.
    """

    def __init__(self, w, h):
        self.w = int(max(320, w))
        self.h = int(max(240, h))
        self.visible = True

        self.joy_finger = None
        self.move_x = 0.0
        self.move_y = 0.0
        self.sprint = False

        self.held = set()
        self.btn_fingers = {}
        self.attack_held = False
        self.parry_held = False

        self.buttons = {}
        self._label_cache = {}
        self._overlay = None
        self._dirty = True
        self._build_layout(self.w, self.h)

    def _build_layout(self, w, h):
        self.w = int(max(320, w))
        self.h = int(max(240, h))
        s = min(self.w, self.h)
        aspect = self.w / float(self.h)

        # Safe horizontal padding for wide notched/rounded displays (19:9, 20:9, 21:9)
        safe_x = int(self.w * (0.045 if aspect >= 1.9 else 0.025))
        safe_y = int(self.h * 0.03)
        usable_w = self.w - safe_x * 2

        self.joy_radius = max(46, min(int(s * 0.165), int(usable_w * 0.11)))
        self.joy_origin = (safe_x + int(self.joy_radius * 1.35), int(self.h * 0.70))

        rx = self.w - safe_x
        self.buttons = {
            "attack":   (rx - int(s * 0.15), int(self.h * 0.76), max(34, int(s * 0.115)), "DANH", "main"),
            "dash":     (rx - int(s * 0.28), int(self.h * 0.56), max(24, int(s * 0.082)), "DASH", "teal"),
            "parry":    (rx - int(s * 0.42), int(self.h * 0.76), max(24, int(s * 0.078)), "DO",   "dark"),
            "skill_q":  (rx - int(s * 0.34), int(self.h * 0.34), max(22, int(s * 0.070)), "Q",    "amber"),
            "skill_e":  (rx - int(s * 0.14), int(self.h * 0.34), max(22, int(s * 0.070)), "E",    "amber"),
            "interact": (rx - int(s * 0.50), int(self.h * 0.50), max(21, int(s * 0.066)), "F",    "dark"),
            "pause":    (safe_x + int(s * 0.08), safe_y + int(s * 0.085), max(18, int(s * 0.055)), "II", "dark"),
            "bag":      (rx - int(s * 0.08), safe_y + int(s * 0.085), max(18, int(s * 0.055)), "I",  "dark"),
            "toggle":   (rx - int(s * 0.22), safe_y + int(s * 0.085), max(17, int(s * 0.050)), "HUD", "dark"),
            "slot1":    (int(self.w * 0.34), int(self.h * 0.89), max(18, int(s * 0.056)), "1", "amber"),
            "slot2":    (int(self.w * 0.42), int(self.h * 0.89), max(18, int(s * 0.056)), "2", "amber"),
            "slot3":    (int(self.w * 0.50), int(self.h * 0.89), max(18, int(s * 0.056)), "3", "amber"),
            "slot4":    (int(self.w * 0.58), int(self.h * 0.89), max(18, int(s * 0.056)), "4", "amber"),
        }

        self.font = pygame.font.Font(None, max(18, int(s * 0.044)))
        self._label_cache = {
            name: self.font.render(label, True, (255, 255, 255))
            for name, (_, _, _, label, _) in self.buttons.items()
        }
        self._overlay = pygame.Surface((self.w, self.h), pygame.SRCALPHA)
        self._dirty = True

    def resize(self, w, h):
        w, h = int(max(320, w)), int(max(240, h))
        if w != self.w or h != self.h:
            self.joy_finger = None
            self.move_x = 0.0
            self.move_y = 0.0
            self.sprint = False
            self.held.clear()
            self.btn_fingers.clear()
            self._sync_mouse_flags()
            self._build_layout(w, h)

    def _to_px(self, ev):
        return int(ev.x * self.w), int(ev.y * self.h)

    def _sync_mouse_flags(self):
        self.attack_held = "attack" in self.held
        self.parry_held = "parry" in self.held

    def _update_joy(self, px, py):
        ox, oy = self.joy_origin
        dx = px - ox
        dy = py - oy
        dist = math.hypot(dx, dy)
        if dist < 10:
            self.move_x = 0.0
            self.move_y = 0.0
            self.sprint = False
            return
        clamped = min(dist, self.joy_radius)
        self.move_x = (dx / dist) * (clamped / self.joy_radius)
        self.move_y = (dy / dist) * (clamped / self.joy_radius)
        self.sprint = dist >= self.joy_radius * 0.82

    def handle_event(self, ev):
        pressed_keys = []
        et = ev.type
        if et == pygame.FINGERDOWN:
            px, py = self._to_px(ev)
            # Always check HUD toggle button first
            tbx, tby, tr, _, _ = self.buttons["toggle"]
            if math.hypot(px - tbx, py - tby) <= tr * 1.35:
                self.visible = not self.visible
                if not self.visible:
                    self.joy_finger = None
                    self.move_x = 0.0
                    self.move_y = 0.0
                    self.sprint = False
                    self.held.clear()
                    self.btn_fingers.clear()
                    self._sync_mouse_flags()
                self._dirty = True
                return pressed_keys

            if not self.visible:
                return pressed_keys

            for name, (bx, by, r, _, _) in self.buttons.items():
                if name == "toggle":
                    continue
                if math.hypot(px - bx, py - by) <= r * 1.28:
                    self.btn_fingers[ev.finger_id] = name
                    self.held.add(name)
                    self._sync_mouse_flags()
                    self._dirty = True
                    if name in ACTION_KEYS:
                        pressed_keys.append(ACTION_KEYS[name])
                    return pressed_keys

            if px < self.w * 0.36 and self.joy_finger is None:
                self.joy_finger = ev.finger_id
                self._update_joy(px, py)
                self._dirty = True
        elif et == pygame.FINGERMOTION and self.visible and ev.finger_id == self.joy_finger:
            px, py = self._to_px(ev)
            self._update_joy(px, py)
            self._dirty = True
        elif et == pygame.FINGERUP:
            if ev.finger_id == self.joy_finger:
                self.joy_finger = None
                self.move_x = 0.0
                self.move_y = 0.0
                self.sprint = False
                self._dirty = True
            elif ev.finger_id in self.btn_fingers:
                name = self.btn_fingers.pop(ev.finger_id)
                self.held.discard(name)
                self._sync_mouse_flags()
                self._dirty = True
        return pressed_keys

    def draw(self, surf):
        sw, sh = surf.get_size()
        if sw != self.w or sh != self.h:
            self.resize(sw, sh)

        ov = self._overlay
        if not self._dirty:
            surf.blit(ov, (0, 0))
            return
        self._dirty = False
        ov.fill((0, 0, 0, 0))

        # Always draw compact toggle button so user can bring controls back anytime
        tbx, tby, tr, _, _ = self.buttons["toggle"]
        tcol = (15, 118, 110, 145) if self.visible else (30, 41, 59, 95)
        pygame.draw.circle(ov, tcol, (tbx, tby), tr)
        pygame.draw.circle(ov, (255, 255, 255, 175 if self.visible else 120), (tbx, tby), tr, 2)
        ttxt = self._label_cache["toggle"]
        ov.blit(ttxt, ttxt.get_rect(center=(tbx, tby)))

        if not self.visible:
            surf.blit(ov, (0, 0))
            return

        ox, oy = self.joy_origin
        pygame.draw.circle(ov, (15, 118, 110, 58), (ox, oy), self.joy_radius)
        pygame.draw.circle(ov, (94, 234, 212, 160), (ox, oy), self.joy_radius, 2)
        kx = int(ox + self.move_x * self.joy_radius)
        ky = int(oy + self.move_y * self.joy_radius)
        knob_col = (94, 234, 212, 195) if self.sprint else (255, 255, 255, 150)
        pygame.draw.circle(ov, knob_col, (kx, ky), int(self.joy_radius * 0.36))

        for name, (bx, by, r, _, style) in self.buttons.items():
            if name == "toggle":
                continue
            active = name in self.held
            alpha = 200 if active else 104
            if style == "main":
                col = (15, 118, 110, min(255, alpha + 25) if active else 150)
            elif style == "teal":
                col = (15, 118, 110, alpha)
            elif style == "amber":
                col = (180, 83, 9, alpha)
            else:
                col = (30, 41, 59, alpha)
            pygame.draw.circle(ov, col, (bx, by), r)
            pygame.draw.circle(ov, (255, 255, 255, 175), (bx, by), r, 2)
            txt = self._label_cache[name]
            ov.blit(txt, txt.get_rect(center=(bx, by)))

        surf.blit(ov, (0, 0))
