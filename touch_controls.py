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
    """Lightweight multi-touch controls for Memorias on Android.

    Each button is pre-rendered once into a tiny cached surface (idle & active)
    instead of clearing and alpha-blending a full-screen SRCALPHA overlay every frame.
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
        self._btn_idle = {}
        self._btn_active = {}
        self._joy_base = None
        self._knob_idle = None
        self._knob_sprint = None
        self._build_layout(self.w, self.h)

    def _make_btn_surf(self, r, label, fill_rgba, border_rgba, font):
        size = r * 2 + 6
        s = pygame.Surface((size, size), pygame.SRCALPHA)
        c = size // 2
        pygame.draw.circle(s, fill_rgba, (c, c), r)
        pygame.draw.circle(s, border_rgba, (c, c), r, 2)
        txt = font.render(label, True, (255, 255, 255))
        s.blit(txt, txt.get_rect(center=(c, c)))
        try:
            return s.convert_alpha()
        except Exception:
            return s

    def _build_layout(self, w, h):
        self.w = int(max(320, w))
        self.h = int(max(240, h))
        s = min(self.w, self.h)
        aspect = self.w / float(self.h)

        safe_x = int(self.w * (0.04 if aspect >= 1.9 else 0.025))
        safe_y = int(self.h * 0.03)
        usable_w = self.w - safe_x * 2

        self.joy_radius = max(36, min(int(s * 0.165), int(usable_w * 0.11)))
        self.joy_origin = (safe_x + int(self.joy_radius * 1.35), int(self.h * 0.70))

        rx = self.w - safe_x
        self.buttons = {
            "attack":   (rx - int(s * 0.15), int(self.h * 0.76), max(28, int(s * 0.115)), "DANH", "main"),
            "dash":     (rx - int(s * 0.28), int(self.h * 0.56), max(20, int(s * 0.082)), "DASH", "teal"),
            "parry":    (rx - int(s * 0.42), int(self.h * 0.76), max(20, int(s * 0.078)), "DO",   "dark"),
            "skill_q":  (rx - int(s * 0.34), int(self.h * 0.34), max(18, int(s * 0.070)), "Q",    "amber"),
            "skill_e":  (rx - int(s * 0.14), int(self.h * 0.34), max(18, int(s * 0.070)), "E",    "amber"),
            "interact": (rx - int(s * 0.50), int(self.h * 0.50), max(17, int(s * 0.066)), "F",    "dark"),
            "pause":    (safe_x + int(s * 0.08), safe_y + int(s * 0.085), max(15, int(s * 0.055)), "II", "dark"),
            "bag":      (rx - int(s * 0.08), safe_y + int(s * 0.085), max(15, int(s * 0.055)), "I",  "dark"),
            "toggle":   (rx - int(s * 0.22), safe_y + int(s * 0.085), max(14, int(s * 0.050)), "HUD", "dark"),
            "slot1":    (int(self.w * 0.34), int(self.h * 0.89), max(15, int(s * 0.056)), "1", "amber"),
            "slot2":    (int(self.w * 0.42), int(self.h * 0.89), max(15, int(s * 0.056)), "2", "amber"),
            "slot3":    (int(self.w * 0.50), int(self.h * 0.89), max(15, int(s * 0.056)), "3", "amber"),
            "slot4":    (int(self.w * 0.58), int(self.h * 0.89), max(15, int(s * 0.056)), "4", "amber"),
        }

        font = pygame.font.Font(None, max(16, int(s * 0.044)))
        self._btn_idle = {}
        self._btn_active = {}
        for name, (_, _, r, label, style) in self.buttons.items():
            if style == "main":
                c_idle = (15, 118, 110, 128)
                c_act = (20, 150, 138, 195)
            elif style == "teal":
                c_idle = (15, 118, 110, 96)
                c_act = (20, 150, 138, 185)
            elif style == "amber":
                c_idle = (180, 83, 9, 96)
                c_act = (217, 119, 6, 185)
            else:
                c_idle = (30, 41, 59, 96)
                c_act = (51, 65, 85, 185)
            if name == "toggle":
                c_idle = (30, 41, 59, 96)
                c_act = (15, 118, 110, 145)
            self._btn_idle[name] = self._make_btn_surf(r, label, c_idle, (220, 230, 240, 140), font)
            self._btn_active[name] = self._make_btn_surf(r, label, c_act, (255, 255, 255, 200), font)

        jr = self.joy_radius
        j_size = jr * 2 + 6
        jb = pygame.Surface((j_size, j_size), pygame.SRCALPHA)
        jc = j_size // 2
        pygame.draw.circle(jb, (15, 118, 110, 48), (jc, jc), jr)
        pygame.draw.circle(jb, (94, 234, 212, 135), (jc, jc), jr, 2)
        try:
            self._joy_base = jb.convert_alpha()
        except Exception:
            self._joy_base = jb

        kr = max(10, int(jr * 0.36))
        self._knob_idle = self._make_circle_surf(kr, (255, 255, 255, 140))
        self._knob_sprint = self._make_circle_surf(kr, (94, 234, 212, 190))

    def _make_circle_surf(self, r, color):
        s = pygame.Surface((r * 2 + 4, r * 2 + 4), pygame.SRCALPHA)
        pygame.draw.circle(s, color, (r + 2, r + 2), r)
        try:
            return s.convert_alpha()
        except Exception:
            return s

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
                    if name in ACTION_KEYS:
                        pressed_keys.append(ACTION_KEYS[name])
                    return pressed_keys

            if px < self.w * 0.36 and self.joy_finger is None:
                self.joy_finger = ev.finger_id
                self._update_joy(px, py)
        elif et == pygame.FINGERMOTION and self.visible and ev.finger_id == self.joy_finger:
            px, py = self._to_px(ev)
            self._update_joy(px, py)
        elif et == pygame.FINGERUP:
            if ev.finger_id == self.joy_finger:
                self.joy_finger = None
                self.move_x = 0.0
                self.move_y = 0.0
                self.sprint = False
            elif ev.finger_id in self.btn_fingers:
                name = self.btn_fingers.pop(ev.finger_id)
                self.held.discard(name)
                self._sync_mouse_flags()
        return pressed_keys

    def draw(self, surf):
        sw, sh = surf.get_size()
        if sw != self.w or sh != self.h:
            self.resize(sw, sh)

        tbx, tby, _, _, _ = self.buttons["toggle"]
        tsurf = self._btn_active["toggle"] if self.visible else self._btn_idle["toggle"]
        surf.blit(tsurf, (tbx - tsurf.get_width() // 2, tby - tsurf.get_height() // 2))

        if not self.visible:
            return

        ox, oy = self.joy_origin
        jb = self._joy_base
        surf.blit(jb, (ox - jb.get_width() // 2, oy - jb.get_height() // 2))
        kx = int(ox + self.move_x * self.joy_radius)
        ky = int(oy + self.move_y * self.joy_radius)
        knob = self._knob_sprint if self.sprint else self._knob_idle
        surf.blit(knob, (kx - knob.get_width() // 2, ky - knob.get_height() // 2))

        held = self.held
        for name, (bx, by, _, _, _) in self.buttons.items():
            if name == "toggle":
                continue
            bs = self._btn_active[name] if name in held else self._btn_idle[name]
            surf.blit(bs, (bx - bs.get_width() // 2, by - bs.get_height() // 2))
