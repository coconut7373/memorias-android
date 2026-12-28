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
    """Multi-touch on-screen controls for Memorias on Android."""

    def __init__(self, w, h):
        self.w = int(w)
        self.h = int(h)
        s = min(self.w, self.h)

        self.joy_origin = (int(self.w * 0.16), int(self.h * 0.70))
        self.joy_radius = max(48, int(s * 0.17))
        self.joy_finger = None
        self.move_x = 0.0
        self.move_y = 0.0
        self.sprint = False

        self.held = set()
        self.btn_fingers = {}
        self.attack_held = False
        self.parry_held = False

        self.buttons = {
            "attack":   (int(self.w * 0.89), int(self.h * 0.78), max(34, int(s * 0.115)), "DANH", "main"),
            "dash":     (int(self.w * 0.81), int(self.h * 0.56), max(24, int(s * 0.082)), "DASH", "teal"),
            "parry":    (int(self.w * 0.71), int(self.h * 0.76), max(24, int(s * 0.078)), "DO",   "dark"),
            "skill_q":  (int(self.w * 0.77), int(self.h * 0.34), max(22, int(s * 0.070)), "Q",    "amber"),
            "skill_e":  (int(self.w * 0.88), int(self.h * 0.34), max(22, int(s * 0.070)), "E",    "amber"),
            "interact": (int(self.w * 0.67), int(self.h * 0.50), max(21, int(s * 0.066)), "F",    "dark"),
            "pause":    (int(self.w * 0.08), int(self.h * 0.11), max(18, int(s * 0.055)), "II",   "dark"),
            "bag":      (int(self.w * 0.92), int(self.h * 0.11), max(18, int(s * 0.055)), "I",    "dark"),
            "slot1":    (int(self.w * 0.33), int(self.h * 0.88), max(18, int(s * 0.058)), "1",    "amber"),
            "slot2":    (int(self.w * 0.415), int(self.h * 0.88), max(18, int(s * 0.058)), "2",   "amber"),
            "slot3":    (int(self.w * 0.50), int(self.h * 0.88), max(18, int(s * 0.058)), "3",    "amber"),
            "slot4":    (int(self.w * 0.585), int(self.h * 0.88), max(18, int(s * 0.058)), "4",   "amber"),
        }

        self.font = pygame.font.Font(None, max(18, int(s * 0.048)))
        self._overlay = pygame.Surface((self.w, self.h), pygame.SRCALPHA)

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
            for name, (bx, by, r, _, _) in self.buttons.items():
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
        elif et == pygame.FINGERMOTION and ev.finger_id == self.joy_finger:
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
        ov = self._overlay
        ov.fill((0, 0, 0, 0))
        ox, oy = self.joy_origin

        pygame.draw.circle(ov, (15, 118, 110, 62), (ox, oy), self.joy_radius)
        pygame.draw.circle(ov, (94, 234, 212, 165), (ox, oy), self.joy_radius, 2)
        kx = int(ox + self.move_x * self.joy_radius)
        ky = int(oy + self.move_y * self.joy_radius)
        knob_col = (94, 234, 212, 195) if self.sprint else (255, 255, 255, 150)
        pygame.draw.circle(ov, knob_col, (kx, ky), int(self.joy_radius * 0.36))

        for name, (bx, by, r, label, style) in self.buttons.items():
            active = name in self.held
            alpha = 200 if active else 108
            if style == "main":
                col = (15, 118, 110, alpha + 25 if active else 155)
            elif style == "teal":
                col = (15, 118, 110, alpha)
            elif style == "amber":
                col = (180, 83, 9, alpha)
            else:
                col = (30, 41, 59, alpha)
            pygame.draw.circle(ov, col, (bx, by), r)
            pygame.draw.circle(ov, (255, 255, 255, 180), (bx, by), r, 2)
            txt = self.font.render(label, True, (255, 255, 255))
            ov.blit(txt, txt.get_rect(center=(bx, by)))

        surf.blit(ov, (0, 0))
