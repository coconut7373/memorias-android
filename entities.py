"""Memorias - actors, enemies, NPCs, interactables and pooled VFX."""
import math
import random
from collections import deque

import pygame

from sprites import (
    SCREEN_W, SCREEN_H, TILE, MAP_W, MAP_H, FPS,
    DIR_DOWN, DIR_LEFT, DIR_RIGHT, DIR_UP, DIR_VEC,
    CLS_KNIGHT, CLS_MAGE, CLS_RANGER, CLASS_NAMES, CLASS_IDS,
    PAL, C, surface, text_surf, icon, soft_glow, shadow_surf, vfx_arc, ring_surf,
    proj_surface, actor_surface, prop_surface, PROP_FRAMES,
    draw_champion_gundyr, draw_artorias,
    T_DEEP, T_WATER, T_VOID,
)
from world_map import BLOCK_TILES, ZONE_DARK, Z_VILLAGE, Z_COURTYARD, Z_SANCTUARY, Z_EAST_TOWN

# ----------------------------------------------------------------------------- constants
HITBOX_W = 20
HITBOX_H = 12
ST_IDLE, ST_PATROL, ST_ALERT, ST_CHASE, ST_ATTACK, ST_RECOVER, ST_STUN = range(7)

ENEMY_NAMES = {
    "mire_slime": "Mire Slime",
    "bog_skeleton": "Bog Skeleton",
    "marsh_archer": "Marsh Archer",
    "marsh_caster": "Marsh Caster",
    "mire_brute": "Mire Hulk",
    "mossbound_oathkeeper": "Mossbound Oathkeeper",
    "oakhollow_wyrm": "Oakhollow Wyrm",
    "slime": "Gloom Slime", "skeleton": "Rusted Skeleton", "archer": "Bone Archer",
    "caster": "Thorn Adept", "brute": "Ogre Brute", "warden": "The Oathbroken",
    "hollow_king": "Vael, the Hollow King",
    "champion_gundyr": "Champion Gundyr",
    "artorias": "Artorias",
    "nolan_highland": "Houseless Knight Nolan",
    "forest_slime": "Forest Slime",
    "forest_archer": "Deepwood Archer",
    "moss_guardian": "Moss Guardian",
    "east_elite": "Briar Sentinel",
}

# Consumable effects (engine.ITEMS mirrors these values so shops/descriptions agree).
ITEM_USE = {
    "potion_hp": ("hp", 55), "potion_mp": ("mp", 45), "potion_stamina": ("stamina", 55),
    "elixir": ("elixir", 0),
}

# Heavy attack balance tables (cost, atk_cd, action_t, regen_delay, exhaust_delay, dmg_bonus)
HEAVY_CONFIG = {
    CLS_KNIGHT: dict(cost=28.0, atk_cd=0.34, action_t=0.42, regen_delay=0.45, exhaust_delay=0.90, dmg_mul=1.00, move_mul=0.55),
    CLS_MAGE:   dict(cost=26.0, atk_cd=0.32, action_t=0.40, regen_delay=0.36, exhaust_delay=0.78, dmg_mul=1.00, move_mul=0.58),
    CLS_RANGER: dict(cost=27.0, atk_cd=0.32, action_t=0.40, regen_delay=0.38, exhaust_delay=0.80, dmg_mul=1.00, move_mul=0.58),
}
HEAVY_MANIAC_CFG = dict(cost=30.0, atk_cd=0.35, action_t=0.43, regen_delay=0.50, exhaust_delay=0.98, dmg_mul=1.035, move_mul=0.54)

# Class base sheets - engine.CLASS_DATA is built from this plus presentation strings.
CLASS_BASE = {
    CLS_KNIGHT: dict(
        hp=135, mp=50, stamina=100, speed=166, atk_base=15, attack_mult=1.0, defense=9,
        crit=0.06, crit_mult=1.6, atk_interval=0.44, mp_regen=4.0, stamina_regen=26.0,
        heavy_mult=2.75, parry_window=0.26, armor_relic=1,
        skills=("skill_cleave", "skill_aegis"), skill_names=("Cleave", "Aegis Ward"),
        skill_cost=(18, 24), skill_cd=(4.5, 10.0),
        skill_desc=("Sweeping arc that carves every foe in front of you and staggers them.",
                    "Raise a golden ward: 4s of heavy damage reduction and a burst of healing."),
        blurb="Shield-bearing veteran. Wide cleaves, a forgiving parry and the stoutest hide.",
    ),
    CLS_MAGE: dict(
        hp=88, mp=120, stamina=85, speed=158, atk_base=19, attack_mult=0.95, defense=3,
        crit=0.08, crit_mult=1.7, atk_interval=0.46, mp_regen=9.0, stamina_regen=20.0,
        heavy_mult=2.40, parry_window=0.22, armor_relic=0,
        skills=("skill_nova", "skill_meteor"), skill_names=("Arcane Nova", "Meteor"),
        skill_cost=(26, 34), skill_cd=(6.0, 9.0),
        skill_desc=("Detonate a ring of arcane force around you, stunning nearby enemies.",
                    "Call down a burning meteor that explodes on impact."),
        blurb="Glass-cannon scholar. Ranged arcane bolts, a stunning nova and a falling meteor.",
    ),
    CLS_RANGER: dict(
        hp=100, mp=65, stamina=120, speed=182, atk_base=17, attack_mult=1.0, defense=5,
        crit=0.16, crit_mult=1.8, atk_interval=0.33, mp_regen=5.0, stamina_regen=30.0,
        heavy_mult=2.58, parry_window=0.22, armor_relic=0,
        skills=("skill_volley", "skill_pierce"), skill_names=("Thorn Volley", "Piercing Shot"),
        skill_cost=(18, 22), skill_cd=(3.2, 6.0),
        skill_desc=("Loose a tight fan of five arrows that burst with thorn wind on hit.",
                    "One heavy arrow that pierces through every enemy in a line."),
        blurb="Swift huntress. Rapid bow shots, a fan of arrows and a piercing longshot.",
    ),
}

_ITEM_ICONS = {
    "potion_hp": "potion_hp", "potion_mp": "potion_mp", "potion_stamina": "potion_stamina",
    "elixir": "elixir", "iron": "mat_iron", "ember": "mat_ember", "crystal": "mat_crystal",
}

_PROJ_DEFAULT_COL = {
    "arrow": (190, 230, 250), "pierce": (120, 220, 255), "enemy_arrow": (255, 140, 110),
    "arcane": (120, 150, 255), "meteor": (255, 150, 70), "orb": (170, 110, 230),
    "boss_orb": (255, 96, 90), "shock": (255, 190, 90), "boss_shock": (255, 110, 90),
    "shard": (120, 230, 250),
}
_PROJ_KNOCK = {"arrow": 70.0, "pierce": 190.0, "enemy_arrow": 60.0, "arcane": 90.0, "meteor": 220.0,
               "orb": 70.0, "boss_orb": 110.0, "shock": 120.0, "boss_shock": 150.0, "shard": 50.0}
_PROJ_DEFLECT = {"arrow": True, "pierce": True, "enemy_arrow": True, "arcane": True, "meteor": True,
                 "orb": True, "boss_orb": True, "shock": False, "boss_shock": False, "shard": True}


def _dir_from(dx, dy):
    if abs(dx) >= abs(dy):
        return DIR_RIGHT if dx >= 0 else DIR_LEFT
    return DIR_DOWN if dy >= 0 else DIR_UP


def _ang_diff(a, b):
    d = (a - b + math.pi) % (math.tau) - math.pi
    return d


_ROT_SLASH = {}
_ROT_PROJ = {}
_GHOST = {}


def _rot_slash(radius, color, width, span, angle):
    step = int(round((angle % math.tau) / (math.pi / 24.0))) % 48
    key = (radius, color, width, span, step)
    s = _ROT_SLASH.get(key)
    if s is None:
        s = pygame.transform.rotate(vfx_arc(radius, color, width, span), -math.degrees(step * (math.pi / 24.0)))
        _ROT_SLASH[key] = s
    return s


def _rot_proj(kind, angle):
    step = int(round((angle % math.tau) / (math.pi / 16.0))) % 32
    key = (kind, step)
    s = _ROT_PROJ.get(key)
    if s is None:
        s = pygame.transform.rotate(proj_surface(kind), -math.degrees(step * (math.pi / 16.0)))
        _ROT_PROJ[key] = s
    return s


def _ghost_surf(cls, facing, frame, moving, action, level):
    key = (cls, facing, frame, moving, action, level)
    s = _GHOST.get(key)
    if s is None:
        s = actor_surface(cls, facing, frame, moving, action).copy()
        s.fill((110, 205, 255), special_flags=pygame.BLEND_RGBA_MULT)
        s.set_alpha(28 + 44 * level)
        _GHOST[key] = s
    return s


# ----------------------------------------------------------------------------- object pool
class Pool:
    def __init__(self, factory, cap):
        self.cap = int(cap)
        self.items = [factory() for _ in range(self.cap)]

    def __iter__(self):
        return iter(self.items)

    def spawn(self):
        for it in self.items:
            if not it.active:
                it.active = True
                return it
        return None

    def update(self, dt, game):
        for it in self.items:
            if it.active:
                it.update(dt, game)


# ----------------------------------------------------------------------------- pooled VFX
class Particle:
    def __init__(self):
        self.active = False
        self.kind = "spark"
        self.x = self.y = 0.0
        self.prev_x = self.prev_y = 0.0
        self.vx = self.vy = 0.0
        self.life = self.max_life = 0.5
        self.size = 3.0
        self.color = (255, 255, 255)
        self.grav = 0.0
        self.drag = 0.9
        self.glow = False

    def init(self, x, y, vx, vy, life, color, size=3, grav=0.0, drag=0.9, glow=False, kind="spark"):
        self.kind = kind
        self.x, self.y, self.vx, self.vy = float(x), float(y), float(vx), float(vy)
        self.life = self.max_life = max(0.02, float(life))
        self.size = float(size)
        self.color = tuple(color[:3])
        self.grav = float(grav)
        self.drag = float(drag)
        self.glow = bool(glow)

    def update(self, dt, game):
        self.life -= dt
        if self.life <= 0.0:
            self.active = False
            return
        self.vy += self.grav * dt
        f = self.drag ** (dt * 60.0)
        self.vx *= f
        self.vy *= f
        self.x += self.vx * dt
        self.y += self.vy * dt

    def draw(self, target, cam_x, cam_y):
        r = self.life / self.max_life
        sx, sy = int(self.x - cam_x), int(self.y - cam_y)
        if sx < -40 or sy < -40 or sx > SCREEN_W + 40 or sy > SCREEN_H + 40:
            return
        if self.glow:
            gr = max(2, int(self.size * 2.4))
            g = soft_glow(gr, self.color)
            target.blit(g, (sx - gr, sy - gr))
        else:
            sz = max(1, int(self.size * (0.45 + 0.55 * r)))
            target.fill(self.color, pygame.Rect(sx - sz // 2, sy - sz // 2, sz, sz))


class DamageNumber:
    def __init__(self):
        self.active = False
        self.kind = "text"
        self.x = self.y = 0.0
        self.vy = -46.0
        self.text = ""
        self.color = (255, 255, 255)
        self.size = 18
        self.crit = False
        self.life = self.max_life = 0.8

    def init(self, x, y, text, color=(255, 255, 255), size=18, crit=False):
        self.x, self.y = float(x), float(y)
        self.vy = -64.0 if crit else -46.0
        self.text = str(text)
        self.color = tuple(color[:3])
        self.size = int(size)
        self.crit = bool(crit)
        self.life = self.max_life = 0.95 if crit else 0.75

    def update(self, dt, game):
        self.life -= dt
        if self.life <= 0.0:
            self.active = False
            return
        self.y += self.vy * dt
        self.vy *= 0.94 ** (dt * 60.0)

    def draw(self, target, cam_x, cam_y, scale=1.0):
        sz = max(8, int(round(self.size * float(scale))))
        surf = text_surf(self.text, sz, self.color, bold=self.crit, shadow=True)
        w, h = surf.get_size()
        sx, sy = int(self.x - cam_x - w // 2), int(self.y - cam_y - h // 2)
        if -w < sx < SCREEN_W and -h < sy < SCREEN_H:
            target.blit(surf, (sx, sy))


class SlashArc:
    def __init__(self):
        self.active = False
        self.kind = "slash"
        self.x = self.y = 0.0
        self.angle = 0.0
        self.radius = 60
        self.color = (200, 230, 255)
        self.width = 6
        self.span = 140
        self.life = self.max_life = 0.16
        self.follow = None

    def init(self, x, y, angle, radius, color, life=0.16, follow=None, span=140, width=None):
        self.x, self.y = float(x), float(y)
        self.angle = float(angle)
        self.radius = max(8, int(radius))
        self.color = tuple(color[:3])
        self.width = int(width if width is not None else max(4, min(14, radius // 9 + 3)))
        self.span = int(span)
        self.life = self.max_life = max(0.03, float(life))
        self.follow = follow
        self.kind = "slash"

    def update(self, dt, game):
        self.life -= dt
        if self.life <= 0.0:
            self.active = False
            return
        if self.follow is not None and getattr(self.follow, "alive", False):
            self.x = self.follow.x
            self.y = self.follow.y - 15.0

    def draw(self, target, cam_x, cam_y):
        r = self.life / self.max_life
        rad = int(self.radius * (0.88 + 0.14 * (1.0 - r)))
        w = max(2, int(self.width * (0.55 + 0.45 * r)))
        surge = _rot_slash(rad, self.color, w, self.span, self.angle)
        sw, sh = surge.get_size()
        target.blit(surge, (int(self.x - cam_x - sw // 2), int(self.y - cam_y - sh // 2)))


class RingFX:
    def __init__(self):
        self.active = False
        self.kind = "ring"
        self.x = self.y = 0.0
        self.radius = 60
        self.color = (255, 255, 255)
        self.life = self.max_life = 0.35
        self.width = 4

    def init(self, x, y, radius, color, life=0.35, width=4):
        self.x, self.y = float(x), float(y)
        self.radius = max(6, int(radius))
        self.color = tuple(color[:3])
        self.life = self.max_life = max(0.05, float(life))
        self.width = max(1, int(width))
        self.kind = "ring"

    def update(self, dt, game):
        self.life -= dt
        if self.life <= 0.0:
            self.active = False

    def draw(self, target, cam_x, cam_y):
        t = 1.0 - self.life / self.max_life
        rad = max(4, int(self.radius * (0.22 + 0.78 * (1.0 - (1.0 - t) ** 2))))
        w = max(1, int(self.width * (1.0 - 0.55 * t)))
        surf = ring_surf(rad, self.color, w)
        sw, sh = surf.get_size()
        sx, sy = int(self.x - cam_x - sw // 2), int(self.y - cam_y - sh // 2)
        if sx > SCREEN_W or sy > SCREEN_H or sx + sw < 0 or sy + sh < 0:
            return
        target.blit(surf, (sx, sy))


class AfterImage:
    def __init__(self):
        self.active = False
        self.kind = "afterimage"
        self.x = self.y = 0.0
        self.cls = "knight"
        self.facing = DIR_DOWN
        self.frame = 0
        self.moving = True
        self.action = 0
        self.life = self.max_life = 0.24

    def init(self, actor):
        self.x, self.y = actor.x, actor.y
        c = getattr(actor, "cls", "knight")
        if not isinstance(c, str):
            c = CLASS_IDS[int(c) % len(CLASS_IDS)]
        self.cls = c
        self.facing = actor.facing
        self.frame = int(actor.anim_t * 9.0) % 4 if actor.moving else 0
        self.moving = bool(actor.moving)
        self.action = int(getattr(actor, "action", 0))
        self.life = self.max_life = 0.24
        self.kind = "afterimage"

    def update(self, dt, game):
        self.life -= dt
        if self.life <= 0.0:
            self.active = False

    def draw(self, target, cam_x, cam_y):
        r = self.life / self.max_life
        lvl = 0 if r > 0.62 else (1 if r > 0.3 else 2)
        surf = _ghost_surf(self.cls, self.facing, self.frame, self.moving, self.action, lvl)
        w, h = surf.get_size()
        target.blit(surf, (int(self.x - cam_x - w // 2), int(self.y - cam_y - h)))


class Projectile:
    def __init__(self):
        self.active = False
        self.kind = "arrow"
        self.x = self.y = 0.0
        self.vx = self.vy = 0.0
        self.radius = 5.0
        self.damage = 10.0
        self.owner = "player"
        self.color = (255, 255, 255)
        self.life = self.max_life = 1.6
        self.pierce = 0
        self.sprite = None
        self.homing = 0.0
        self.angle = 0.0
        self.hit_ids = []
        self.deflectable = True
        self.knockback = 80.0
        self.aoe = 0.0
        self.burn = False
        self.stun = 0.0
        self.trail_t = 0.0
        self.from_boss = False
        self.is_heavy = False
        self.hit_aoe_radius = 0.0
        self.hit_aoe_dmg = 0.0
        self.volley_id = None

    def init(self, kind, x, y, vx, vy, damage, owner, radius=5, life=1.6, pierce=0, color=None,
             homing=0.0, knockback=None, aoe=0.0, burn=False, stun=0.0, is_heavy=False,
             hit_aoe_radius=0.0, hit_aoe_dmg=0.0, volley_id=None):
        self.kind = kind
        self.x, self.y = float(x), float(y)
        self.prev_x, self.prev_y = float(x), float(y)
        self.vx, self.vy = float(vx), float(vy)
        self.radius = float(radius)
        self.damage = float(damage)
        self.owner = owner
        self.color = tuple(color[:3]) if color else _PROJ_DEFAULT_COL.get(kind, (255, 255, 255))
        self.life = self.max_life = float(life)
        self.pierce = int(pierce)
        self.sprite = proj_surface(kind)
        self.homing = float(homing)
        self.angle = math.atan2(self.vy, self.vx) if (self.vx or self.vy) else 0.0
        self.hit_ids = []
        self.deflectable = bool(_PROJ_DEFLECT.get(kind, True))
        self.knockback = float(knockback if knockback is not None else _PROJ_KNOCK.get(kind, 80.0))
        self.aoe = float(aoe)
        self.burn = bool(burn)
        self.stun = float(stun)
        self.trail_t = 0.0
        self.from_boss = False
        self.is_heavy = bool(is_heavy)
        self.hit_aoe_radius = float(hit_aoe_radius)
        self.hit_aoe_dmg = float(hit_aoe_dmg)
        self.volley_id = volley_id

    def explode(self, game):
        if self.aoe <= 0.0 or self.owner != "player":
            return
        r = self.aoe
        game.add_ring(self.x, self.y, r, self.color, 0.4, 7)
        game.add_ring(self.x, self.y, int(r * 0.6), (255, 236, 180), 0.28, 4)
        game.burst(self.x, self.y, 26, self.color, speed=280.0, life=0.5, size=4, glow=True)
        game.burst(self.x, self.y, 12, (255, 220, 150), speed=170.0, life=0.6, size=3, grav=220.0)
        game.shake(8.0)
        game.hitstop(0.05)
        game.sfx("explosion", self.x, self.y)
        game.hit_enemies_circle(self.x, self.y, r, self.damage, knockback=self.knockback,
                                source="meteor", stun=self.stun)
        if self.burn:
            for e in game.enemies:
                if e.alive and math.hypot(e.x - self.x, e.y - self.y) <= r + 6:
                    e.bleed_t = max(e.bleed_t, 3.5)
                    e.bleed_tick = min(e.bleed_tick, 0.5)

    def update(self, dt, game):
        self.life -= dt
        if self.life <= 0.0:
            if self.aoe > 0.0:
                self.explode(game)
            elif self.owner == "player" and self.kind in ("meteor",):
                game.burst(self.x, self.y, 6, self.color, speed=80.0, life=0.3)
            self.active = False
            return
        if self.homing > 0.0:
            if self.owner == "enemy":
                p = game.player
                targets = [(p.x, p.y)] if (p is not None and p.alive) else []
            else:
                e = game.get_nearest_enemy(self.x, self.y, 340.0)
                targets = [(e.x, e.y - 14.0)] if e is not None else []
            if targets:
                spd = math.hypot(self.vx, self.vy) or 1.0
                want = math.atan2(targets[0][1] - self.y, targets[0][0] - self.x)
                d = _ang_diff(want, self.angle)
                turn = self.homing * 2.6 * dt
                self.angle += max(-turn, min(turn, d))
                self.vx = math.cos(self.angle) * spd
                self.vy = math.sin(self.angle) * spd
        self.prev_x, self.prev_y = self.x, self.y
        nx = self.x + self.vx * dt
        ny = self.y + self.vy * dt
        tx, ty = int(math.floor(nx / TILE)), int(math.floor(ny / TILE))
        hit_gate = False
        prect = pygame.Rect(int(nx - 3), int(ny - 3), 6, 6)
        defeated = getattr(game, "defeated", set())
        training_on = bool(getattr(game, "training_active", False))
        for g in getattr(game, "gates", ()):
            if getattr(g, "fog", False):
                if getattr(g, "training", False):
                    gate_active = training_on or bool(getattr(g, "locked", False))
                elif getattr(g, "boss_id", None):
                    gate_active = (not getattr(g, "opened", False)) and (
                        (g.boss_id not in defeated) or bool(getattr(g, "locked", False))
                    )
                else:
                    gate_active = (not getattr(g, "opened", True)) or bool(getattr(g, "locked", False))
            else:
                gate_active = not getattr(g, "opened", True)
            if gate_active:
                grect = g.rect.inflate(4, 4)
                if grect.colliderect(prect) or grect.clipline((self.x, self.y), (nx, ny)):
                    hit_gate = True
                    break
        if not hit_gate:
            # Block projectiles crossing awakened circular boss fog rings (both directions)
            for e in getattr(game, "enemies", ()):
                if getattr(e, "alive", False) and getattr(e, "is_boss", False) and getattr(e, "arena_lock", False):
                    if getattr(e, "kind", "") in ("mossbound_oathkeeper", "oakhollow_wyrm") or getattr(e, "id", "") == "nolan_gate":
                        bx, by = getattr(e, "spawn_x", e.x), getattr(e, "spawn_y", e.y)
                        d_old = math.hypot(self.x - bx, self.y - by)
                        d_new = math.hypot(nx - bx, ny - by)
                        if (d_old > 250.0 and d_new <= 250.0) or (d_old < 250.0 and d_new >= 250.0):
                            hit_gate = True
                            break
        if game.world.tile(tx, ty) in BLOCK_TILES or hit_gate:
            if self.aoe > 0.0:
                self.explode(game)
            else:
                col = (196, 224, 238) if hit_gate else self.color
                game.burst(self.x, self.y, 6 if hit_gate else 4, col, speed=70.0, life=0.28, size=2, glow=hit_gate)
            self.active = False
            return
        self.x, self.y = nx, ny
        if self.vx or self.vy:
            self.angle = math.atan2(self.vy, self.vx)
        if self.kind in ("arcane", "orb", "boss_orb", "meteor", "shard", "pierce") or self.hit_aoe_radius > 0.0:
            self.trail_t -= dt
            if self.trail_t <= 0.0:
                self.trail_t = 0.035
                game.burst(self.x, self.y, 1, self.color, speed=18.0, life=0.28, size=2.4, glow=True)

    def _trigger_hit_aoe(self, primary_hit_id, game):
        r = self.hit_aoe_radius
        if r <= 0.0 or self.owner != "player":
            return
        # Deduplicate AoE per volley so 5 arrows hitting a boss/cluster never stack 25x AoE
        vid = self.volley_id
        seen = None
        if vid is not None:
            hit_map = getattr(game, "_volley_aoe_targets", None)
            if hit_map is None:
                hit_map = {}
                game._volley_aoe_targets = hit_map
            if len(hit_map) > 32:
                oldest_keys = sorted(hit_map.keys())[:-16]
                for k in oldest_keys:
                    hit_map.pop(k, None)
            seen = hit_map.setdefault(vid, set())
            if primary_hit_id not in seen:
                seen.add(primary_hit_id)
        # Visual wind / light burst on every enemy impact
        game.add_ring(self.x, self.y, r, self.color, 0.24, 3)
        game.add_ring(self.x, self.y, int(r * 0.58), (226, 255, 210), 0.16, 2)
        game.burst(self.x, self.y, 10, self.color, speed=175.0, life=0.28, size=2.6, glow=True)
        aoe_dmg = self.hit_aoe_dmg if self.hit_aoe_dmg > 0.0 else (self.damage * 0.50)
        aoe_kb = max(55.0, self.knockback * 0.7)
        for e in game.enemies:
            if not e.alive or e.id == primary_hit_id:
                continue
            if seen is not None and e.id in seen:
                continue
            dx, dy = e.x - self.x, e.y - 8.0 - self.y
            d = math.hypot(dx, dy)
            if d > r + e.radius:
                continue
            if seen is not None:
                seen.add(e.id)
            nx, ny = (dx / d, dy / d) if d > 0.5 else (0.0, -1.0)
            kb = (nx * aoe_kb, ny * aoe_kb * 0.8)
            game._apply_to_enemy(e, aoe_dmg, kb=kb, source="volley_aoe", stun=0.08)

    def register_hit(self, hit_id, game):
        self.hit_ids.append(hit_id)
        if self.aoe > 0.0:
            self.explode(game)
            self.active = False
            return
        if self.hit_aoe_radius > 0.0 and hit_id != "player":
            self._trigger_hit_aoe(hit_id, game)
            game.burst(self.x, self.y, 4, (226, 255, 210), speed=105.0, life=0.22, size=2.0)
            self.active = False
            return
        if self.pierce <= 0:
            game.burst(self.x, self.y, 5, self.color, speed=110.0, life=0.25, size=2)
            self.active = False
        else:
            self.pierce -= 1
            self.damage *= 0.92

    def deflect(self, game):
        self.owner = "player"
        self.deflectable = False
        self.hit_ids = []
        self.damage *= 1.6
        self.knockback = max(self.knockback, 140.0)
        self.color = (255, 226, 140)
        spd = math.hypot(self.vx, self.vy) + 140.0
        e = game.get_nearest_enemy(self.x, self.y, 520.0)
        ang = math.atan2(e.y - 14.0 - self.y, e.x - self.x) if e is not None else math.atan2(-self.vy, -self.vx)
        self.angle = ang
        self.vx, self.vy = math.cos(ang) * spd, math.sin(ang) * spd
        self.life = max(self.life, min(self.max_life, 1.4))

    def draw(self, target, cam_x, cam_y):
        surf = _rot_proj(self.kind, self.angle)
        sw, sh = surf.get_size()
        sx, sy = int(self.x - cam_x - sw // 2), int(self.y - cam_y - sh // 2)
        if sx > SCREEN_W or sy > SCREEN_H or sx + sw < 0 or sy + sh < 0:
            return
        target.blit(surf, (sx, sy))


def _drop_rect_at(x, y, w=10, h=10):
    """Return compact feet-anchored hitbox Rect for a Drop."""
    return pygame.Rect(int(math.floor(x - w * 0.5)), int(math.floor(y - h)), w, h)


def drop_is_blocked(world, x, y, extra=None, w=10, h=10):
    """Check whether a Drop hitbox at (x, y) overlaps solid tiles, props, or closed gates."""
    if world is None:
        return False
    mw = int(getattr(world, "map_w", MAP_W))
    mh = int(getattr(world, "map_h", MAP_H))
    r = _drop_rect_at(x, y, w, h)
    if r.left < 0 or r.top < 0 or r.right > mw * TILE or r.bottom > mh * TILE:
        return True
    tx0 = max(0, r.left // TILE)
    tx1 = min(mw - 1, (r.right - 1) // TILE)
    ty0 = max(0, r.top // TILE)
    ty1 = min(mh - 1, (r.bottom - 1) // TILE)
    grid = getattr(world, "grid", None)
    if grid is not None:
        for ty in range(ty0, ty1 + 1):
            row = grid[ty]
            for tx in range(tx0, tx1 + 1):
                if row[tx] in BLOCK_TILES:
                    return True
    if hasattr(world, "_gather"):
        for c in world._gather(r, extra):
            if r.colliderect(c):
                return True
        return False
    return bool(world.rect_collides(r))


def _drop_has_los(world, x0, y0, x1, y1, extra=None):
    """Lightweight line-of-sight check so drops do not magnetise straight through thick walls."""
    if world is None:
        return True
    dx, dy = x1 - x0, y1 - y0
    dist = math.hypot(dx, dy)
    if dist <= 28.0:
        return True
    steps = max(2, int(dist // 12.0))
    for i in range(1, steps):
        t = i / float(steps)
        sx = x0 + dx * t
        sy = y0 + dy * t
        if drop_is_blocked(world, sx, sy, extra, w=6, h=6):
            return False
    return True


def find_safe_drop_pos(world, x, y, extra=None, max_radius=3, prefer_x=None, prefer_y=None, w=10, h=10):
    """Failsafe BFS push-out (1..max_radius tiles) to place a Drop on the nearest walkable floor."""
    mw = int(getattr(world, "map_w", MAP_W)) if world is not None else MAP_W
    mh = int(getattr(world, "map_h", MAP_H)) if world is not None else MAP_H
    min_x, max_x = w * 0.5 + 2.0, mw * TILE - w * 0.5 - 2.0
    min_y, max_y = h + 2.0, mh * TILE - 2.0
    cx = max(min_x, min(max_x, float(x)))
    cy = max(min_y, min(max_y, float(y)))
    if world is None or not drop_is_blocked(world, cx, cy, extra, w, h):
        return (cx, cy)

    tx0 = max(0, min(mw - 1, int(math.floor(cx / TILE))))
    ty0 = max(0, min(mh - 1, int(math.floor(cy / TILE))))

    visited = {(tx0, ty0)}
    q = deque([(tx0, ty0, 0)])
    candidates = []
    nbrs = (
        (1, 0), (-1, 0), (0, 1), (0, -1),
        (1, 1), (1, -1), (-1, 1), (-1, -1),
    )
    sub_offsets = (
        (0.5, 0.5),
        (0.25, 0.5), (0.75, 0.5), (0.5, 0.25), (0.5, 0.75),
    )
    has_prefer = prefer_x is not None and prefer_y is not None

    while q:
        tx, ty, depth = q.popleft()
        if depth > 0:
            for ox, oy in sub_offsets:
                px = (tx + ox) * TILE
                py = (ty + oy) * TILE
                if not drop_is_blocked(world, px, py, extra, w, h):
                    d_origin = math.hypot(px - cx, py - cy)
                    score = d_origin
                    if has_prefer:
                        score += 0.12 * math.hypot(px - prefer_x, py - prefer_y)
                    candidates.append((score, px, py))
                    break
        if depth < max_radius:
            for dx, dy in nbrs:
                nx, ny = tx + dx, ty + dy
                if 0 <= nx < mw and 0 <= ny < mh and (nx, ny) not in visited:
                    visited.add((nx, ny))
                    q.append((nx, ny, depth + 1))

    if candidates:
        candidates.sort(key=lambda it: it[0])
        return (candidates[0][1], candidates[0][2])

    # Fallback wider search so critical items (relic/potion) are never lost
    if hasattr(world, "nearest_walkable"):
        nw = world.nearest_walkable(tx0, ty0, radius=6)
        if nw is not None:
            px = (nw[0] + 0.5) * TILE
            py = (nw[1] + 0.5) * TILE
            if not drop_is_blocked(world, px, py, extra, w, h):
                return (px, py)
            return (max(min_x, min(max_x, px)), max(min_y, min(max_y, py)))

    return (cx, cy)


def pick_open_drop_velocity(world, x, y, vx, vy, extra=None, prefer_x=None, prefer_y=None):
    """Nudge initial drop velocity away from an immediate wall/water edge toward open floor."""
    if world is None:
        return (float(vx), float(vy))
    spd = math.hypot(vx, vy)
    if spd < 1e-3:
        return (float(vx), float(vy))
    nx, ny = x + (vx / spd) * 10.0, y + (vy / spd) * 10.0
    if not drop_is_blocked(world, nx, ny, extra):
        return (float(vx), float(vy))

    # Try reflecting axes first
    candidates = [(-vx, vy), (vx, -vy), (-vx, -vy)]
    if prefer_x is not None and prefer_y is not None:
        px, py = prefer_x - x, prefer_y - y
        pd = math.hypot(px, py)
        if pd > 1e-3:
            candidates.insert(0, ((px / pd) * spd, (py / pd) * spd))
    for cvx, cvy in candidates:
        cd = math.hypot(cvx, cvy)
        if cd > 1e-3 and not drop_is_blocked(world, x + (cvx / cd) * 10.0, y + (cvy / cd) * 10.0, extra):
            return (float(cvx), float(cvy))
    return (float(vx), float(vy))


class Drop:
    HIT_W = 10
    HIT_H = 10

    def __init__(self):
        self.active = False
        self.kind = "gold"
        self.x = self.y = 0.0
        self.z = 0.0
        self.vx = self.vy = self.vz = 0.0
        self.value = 0
        self.life = 60.0
        self.age = 0.0
        self.radius = 5.0
        self.spr = None
        self.sleeping = False
        self.bounce_count = 0
        self.clink_cd = 0.0
        self.restitution = 0.52
        self.z_restitution = 0.44
        self.grounded_friction = 7.2

    def rect(self):
        return _drop_rect_at(self.x, self.y, self.HIT_W, self.HIT_H)

    def init(self, x, y, kind, value, vx=0.0, vy=0.0):
        self.kind = kind
        self.x, self.y = float(x), float(y)
        self.z = 10.0
        self.vx, self.vy = float(vx), float(vy)
        self.vz = 135.0 + random.random() * 65.0
        self.value = value
        self.life = 60.0 if kind == "item" else 45.0
        self.age = 0.0
        self.sleeping = False
        self.bounce_count = 0
        self.clink_cd = 0.0
        if kind == "gold":
            self.restitution = 0.56
            self.z_restitution = 0.46
            self.grounded_friction = 6.8
            self.spr = icon("gold", 20)
        elif kind == "heal":
            self.restitution = 0.50
            self.z_restitution = 0.42
            self.grounded_friction = 7.6
            self.spr = icon("potion_hp", 20)
        else:
            self.restitution = 0.47
            self.z_restitution = 0.40
            self.grounded_friction = 8.0
            self.spr = icon(_ITEM_ICONS.get(value, "chest"), 22)

    def _play_clink(self, game, vol=0.14):
        if self.clink_cd > 0.0 or not hasattr(game, "sfx"):
            return
        now = float(getattr(game, "time", 0.0))
        last_global = float(getattr(game, "_last_drop_clink_t", -10.0))
        if now - last_global < 0.09:
            return
        self.clink_cd = 0.14
        try:
            game._last_drop_clink_t = now
            game.sfx("gold", self.x, self.y, vol)
        except Exception:
            pass

    def _corner_nudge(self, p, hit_x, hit_y):
        """Gently bias bounced drop toward open space / player around L-corners."""
        if p is None:
            return
        to_px = p.x - self.x
        to_py = p.y - self.y
        if hit_x and abs(self.vy) < 28.0 and abs(to_py) > 6.0:
            self.vy += math.copysign(24.0, to_py)
        if hit_y and abs(self.vx) < 28.0 and abs(to_px) > 6.0:
            self.vx += math.copysign(24.0, to_px)

    def update(self, dt, game):
        self.life -= dt
        self.age += dt
        if self.life <= 0.0:
            self.active = False
            return
        if self.clink_cd > 0.0:
            self.clink_cd = max(0.0, self.clink_cd - dt)

        dt_step = min(max(float(dt), 0.0), 0.05)
        p = getattr(game, "player", None)
        world = getattr(game, "world", None)
        extra = None

        if not self.sleeping and world is not None:
            extra = game.solid_extras() if hasattr(game, "solid_extras") else None
            # Failsafe push-out if a drop somehow ended up inside a wall or closed gate
            if drop_is_blocked(world, self.x, self.y, extra, self.HIT_W, self.HIT_H):
                px = p.x if p is not None else None
                py = p.y if p is not None else None
                self.x, self.y = find_safe_drop_pos(
                    world, self.x, self.y, extra=extra, max_radius=3,
                    prefer_x=px, prefer_y=py, w=self.HIT_W, h=self.HIT_H
                )

            # Sub-stepped horizontal motion using shared world.move_rect (prevents tunneling)
            dx = self.vx * dt_step
            dy = self.vy * dt_step
            move_dist = math.hypot(dx, dy)
            if move_dist > 1e-4:
                steps = max(1, min(8, int(math.ceil(move_dist / 4.0))))
                sdx = dx / steps
                sdy = dy / steps
                hit_x = False
                hit_y = False
                hw = self.HIT_W * 0.5
                hh = float(self.HIT_H)
                cur_x = self.x - hw
                cur_y = self.y - hh

                for _ in range(steps):
                    if abs(sdx) > 1e-5:
                        r = pygame.Rect(int(math.floor(cur_x)), int(math.floor(cur_y)), self.HIT_W, self.HIT_H)
                        nx, _ = world.move_rect(r, sdx, 0.0, extra)
                        moved_x = nx - r.x
                        if abs(moved_x - sdx) > 0.15:
                            if not hit_x:
                                self.vx = -self.vx * self.restitution
                                self.vy *= 0.88
                                sdx = -sdx * self.restitution
                                hit_x = True
                            cur_x = float(nx)
                        else:
                            cur_x += sdx
                    if abs(sdy) > 1e-5:
                        r = pygame.Rect(int(math.floor(cur_x)), int(math.floor(cur_y)), self.HIT_W, self.HIT_H)
                        _, ny = world.move_rect(r, 0.0, sdy, extra)
                        moved_y = ny - r.y
                        if abs(moved_y - sdy) > 0.15:
                            if not hit_y:
                                self.vy = -self.vy * self.restitution
                                self.vx *= 0.88
                                sdy = -sdy * self.restitution
                                hit_y = True
                            cur_y = float(ny)
                        else:
                            cur_y += sdy

                _mw = int(getattr(game.world, "map_w", MAP_W))
                _mh = int(getattr(game.world, "map_h", MAP_H))
                min_x, max_x = hw, _mw * TILE - hw
                min_y, max_y = hh, _mh * TILE
                self.x = max(min_x, min(max_x, cur_x + hw))
                self.y = max(min_y, min(max_y, cur_y + hh))

                if hit_x or hit_y:
                    self._corner_nudge(p, hit_x, hit_y)
                    if self.kind == "gold" and move_dist > 0.35:
                        self._play_clink(game, 0.13)

            # Vertical z bounce with gravity
            if self.z > 0.0 or self.vz != 0.0:
                self.vz -= 680.0 * dt_step
                self.z += self.vz * dt_step
                if self.z <= 0.0:
                    self.z = 0.0
                    if self.vz < -75.0:
                        self.vz = -self.vz * self.z_restitution
                        self.vx *= 0.72
                        self.vy *= 0.72
                        self.bounce_count += 1
                        if self.kind == "gold" and self.bounce_count <= 2:
                            self._play_clink(game, 0.11 if self.bounce_count == 1 else 0.07)
                    else:
                        self.vz = 0.0

            # Smooth floor friction when resting/rolling on ground
            if self.z <= 0.0:
                damp = max(0.0, 1.0 - self.grounded_friction * dt_step)
                self.vx *= damp
                self.vy *= damp
                if self.vz == 0.0 and abs(self.vx) < 8.0 and abs(self.vy) < 8.0:
                    self.vx = 0.0
                    self.vy = 0.0
                    self.z = 0.0
                    self.sleeping = True

        # Player magnet & pickup (skip expensive LOS checks when far away)
        if p is not None and p.alive and self.age > 0.35 and self.z < 14.0:
            dx, dy = p.x - self.x, p.y - self.y
            mag = (self.kind == "gold" and 130.0) or (self.kind == "heal" and 96.0) or 42.0
            dist = math.hypot(dx, dy)
            if dist < mag and dist > 0.5:
                if extra is None and world is not None:
                    extra = game.solid_extras() if hasattr(game, "solid_extras") else None
                if _drop_has_los(world, self.x, self.y, p.x, p.y, extra):
                    spd = 260.0 + (mag - dist) * 4.0
                    step = min(dist, spd * dt_step)
                    mdx = dx / dist * step
                    mdy = dy / dist * step
                    if world is not None:
                        hw = self.HIT_W * 0.5
                        hh = float(self.HIT_H)
                        r = pygame.Rect(int(math.floor(self.x - hw)), int(math.floor(self.y - hh)), self.HIT_W, self.HIT_H)
                        nx, ny = world.move_rect(r, mdx, mdy, extra)
                        self.x = nx + hw
                        self.y = ny + hh
                    else:
                        self.x += mdx
                        self.y += mdy
                    dist = math.hypot(p.x - self.x, p.y - self.y)
            if dist < 22.0:
                game.collect_drop(self)
                self.active = False

    def draw(self, target, cam_x, cam_y):
        sx, sy = int(self.x - cam_x), int(self.y - cam_y)
        if sx < -40 or sy < -60 or sx > SCREEN_W + 40 or sy > SCREEN_H + 40:
            return
        # Shadow shrinks slightly as drop bounces higher off the ground
        sh_scale = max(0.55, 1.0 - self.z / 76.0)
        sh_w = max(8, int(round(18 * sh_scale)))
        sh_h = max(4, int(round(7 * sh_scale)))
        sh = shadow_surf(sh_w, sh_h)
        target.blit(sh, (sx - sh_w // 2, sy - sh_h // 2 - 1))

        bob = int(math.sin(self.age * 6.0) * 2.0) if self.z <= 0.0 else 0
        vy_draw = sy - 22 - int(self.z) + bob
        # High-contrast subtle glow so drops stand out clearly on grass and pale Maniac bone floors
        if self.kind == "item":
            g = soft_glow(16, (255, 220, 130) if self.age % 0.9 < 0.45 else (140, 210, 255))
            target.blit(g, (sx - 16, vy_draw - 4))
        elif self.kind == "gold":
            g = soft_glow(12, (255, 214, 96))
            target.blit(g, (sx - 12, vy_draw))
        elif self.kind == "heal":
            g = soft_glow(12, (255, 120, 130))
            target.blit(g, (sx - 12, vy_draw))

        if self.spr is None:
            return
        target.blit(self.spr, (sx - 10, vy_draw))


# ----------------------------------------------------------------------------- player
class Player:
    def __init__(self, game, cls, x, y):
        self.cls = int(cls) % 3
        self.cls_name = CLASS_NAMES[self.cls]
        self.x, self.y = float(x), float(y)
        self.facing = DIR_DOWN
        self.moving = False
        self.anim_t = 0.0
        self.action = 0
        self.action_t = 0.0
        self.level = 1
        self.xp = 0
        self.xp_next = 42
        self.gold = 0
        self.weapon_lvl = 0
        self.armor_lvl = 0
        self.inventory = {}
        self.quick = ["potion_hp", "potion_mp", "potion_stamina", "elixir"]
        self.perks = {}
        self.relic_power = 0.0
        self.relic_guard = 0
        self.relic_hp = 0
        self.skill_cd = [0.0, 0.0]
        self.skill_timers = [0.0, 0.0]
        self.skill_timers[1] = 0.0
        self.dash_timer = 0.0
        self.parry_t = 0.0
        self.iframes = 0.0
        self.charge = 0.0
        self.charging = False
        self.alive = True
        self.flash = 0.0
        self.hurt_t = 0.0
        self.last_hit = 9.0
        self.combo = 0
        self.atk_cd = 0.0
        self.aim_angle = 0.0
        self.blocking = False
        self.dash_t = 0.0
        self.dash_dx = 0.0
        self.dash_dy = 1.0
        self._holding = False
        self._after_t = 0.0
        self._dash_zap_t = 0.0
        self._parry_flash = 0.0
        self.sprinting = False
        self.sprint_exhausted = False
        self._sprint_regen_delay = 0.0
        self._sprint_dust_t = 0.0
        self._heavy_paid = False
        self._heavy_recover_t = 0.0
        self._heavy_roar_done = False
        base = CLASS_BASE[self.cls]
        self.skill_cost = list(base["skill_cost"])
        self.skill_cd_max = list(base["skill_cd"])
        self.skill_names = base["skill_names"]
        self.skill_icons = base["skills"]
        self.recalc()
        self.hp = float(self.max_hp)
        self.mp = float(self.max_mp)
        self.stamina = float(self.max_stamina)

    # -------------------------------------------------------------- derived stats
    def recalc(self):
        base = CLASS_BASE[self.cls]
        p = self.perks
        lvl = self.level - 1
        vit = p.get("vitality", 0)
        mana = p.get("mana", 0)
        vigor = p.get("vigor", 0)
        might = p.get("might", 0)
        critp = p.get("crit", 0)
        regen = p.get("regen", 0)
        dash = p.get("dash", 0)
        vamp = p.get("vamp", 0)
        swift = p.get("swift", 0)
        heavy = p.get("heavy", 0)
        guard = p.get("guard", 0)
        scholar = p.get("scholar", 0)
        self.max_hp = int(base["hp"] + 20 * lvl + 24 * vit + self.relic_hp)
        self.max_mp = int(base["mp"] + 8 * lvl + 16 * mana)
        self.max_stamina = int(base["stamina"] + 6 * lvl + 14 * vigor)
        self.defense = int(base["defense"] + 2 * self.armor_lvl + 5 * guard + self.relic_guard)
        self.attack_mult = base["attack_mult"] * (1.0 + 0.12 * might)
        self.crit = min(0.80, base["crit"] + 0.06 * critp)
        self.crit_mult = base["crit_mult"]
        # Soulslike slower pacing (-22% uniformly across all classes & difficulties), capped perk boost
        self.speed = min(base["speed"] * 0.90, base["speed"] * 0.78 * (1.0 + 0.04 * swift))
        self.atk_speed = 1.0 + 0.09 * swift
        self.atk_interval = base["atk_interval"]
        self.mp_regen = base["mp_regen"] + 1.5 * scholar
        self.stamina_regen = base["stamina_regen"]
        self.lifesteal = 0.03 * vamp
        self.heavy_mult = base["heavy_mult"] + 0.22 * heavy
        self.parry_window = base["parry_window"] + 0.025 * guard
        self.xp_mult = 1.0 + 0.15 * scholar
        self.gold_mult = 1.0 + 0.06 * scholar
        self.hp_regen = 0.8 * regen
        self.dash_cd_mult = max(0.45, 1.0 - 0.13 * dash)
        self.dash_iframe_bonus = 0.025 * dash
        self.bleed_crit = critp >= 3
        self.dash_lightning = dash >= 3
        self.atk_stat = base["atk_base"] + 2.2 * lvl
        self.attack_power = self.atk_stat * self.attack_mult * (1.0 + 0.12 * self.weapon_lvl) * (1.0 + self.relic_power)
        self.hp = min(self.hp, self.max_hp) if hasattr(self, "hp") else self.max_hp
        self.mp = min(self.mp, self.max_mp) if hasattr(self, "mp") else self.max_mp
        self.stamina = min(self.stamina, self.max_stamina) if hasattr(self, "stamina") else self.max_stamina

    def hitbox(self):
        return pygame.Rect(int(self.x - HITBOX_W // 2), int(self.y - HITBOX_H), HITBOX_W, HITBOX_H)

    def heal(self, n):
        before = self.hp
        self.hp = min(self.max_hp, self.hp + max(0.0, float(n)))
        return self.hp - before

    def restore_mp(self, n):
        before = self.mp
        self.mp = min(self.max_mp, self.mp + max(0.0, float(n)))
        return self.mp - before

    def restore_stamina(self, n):
        before = self.stamina
        self.stamina = min(self.max_stamina, self.stamina + max(0.0, float(n)))
        if self.sprint_exhausted and self.stamina >= self.max_stamina * 0.18:
            self.sprint_exhausted = False
        return self.stamina - before

    def add_item(self, key, n=1):
        self.inventory[key] = self.inventory.get(key, 0) + int(n)
        if self.inventory[key] <= 0:
            self.inventory.pop(key, None)

    def gain_xp(self, n, game=None):
        if n <= 0:
            return
        self.xp += float(n) * self.xp_mult
        leveled = False
        while self.xp >= self.xp_next:
            self.xp -= self.xp_next
            self.level += 1
            self.xp_next = int(self.xp_next * 1.25 + 12)
            leveled = True
        if leveled:
            self.recalc()
            self.hp, self.mp, self.stamina = float(self.max_hp), float(self.max_mp), float(self.max_stamina)
            if game is not None:
                game.on_level_up()

    def apply_perk(self, key, game=None):
        self.perks[key] = self.perks.get(key, 0) + 1
        self.recalc()
        self.heal(self.max_hp * 0.12)
        self.restore_mp(self.max_mp * 0.12)
        self.restore_stamina(self.max_stamina * 0.2)


    # -------------------------------------------------------------- per-frame update
    def update(self, dt, game):
        if not self.alive:
            return
        self.flash = max(0.0, self.flash - dt)
        self.hurt_t = max(0.0, self.hurt_t - dt)
        self.iframes = max(0.0, self.iframes - dt)
        self.parry_t = max(0.0, self.parry_t - dt)
        self.dash_timer = max(0.0, self.dash_timer - dt)
        self.action_t = max(0.0, self.action_t - dt)
        self.atk_cd = max(0.0, self.atk_cd - dt)
        self._parry_flash = max(0.0, self._parry_flash - dt)
        self.last_hit += dt
        if self.last_hit > 2.4:
            self.combo = 0
        self.action = 1 if self.action_t > 0.0 else 0
        for i in range(2):
            self.skill_cd[i] = max(0.0, self.skill_cd[i] - dt)
            self.skill_timers[i] = max(0.0, self.skill_timers[i] - dt)
        if self._sprint_regen_delay > 0.0:
            self._sprint_regen_delay = max(0.0, self._sprint_regen_delay - dt)
        if self._heavy_recover_t > 0.0:
            self._heavy_recover_t = max(0.0, self._heavy_recover_t - dt)
        self.mp = min(self.max_mp, self.mp + self.mp_regen * dt)
        if self.hp_regen > 0.0 and self.hp < self.max_hp:
            self.hp = min(self.max_hp, self.hp + self.hp_regen * dt)
        if getattr(game, "state", "play") != "play" or getattr(game, "settings_open", False):
            self.sprinting = False
            return
        keys = pygame.key.get_pressed()
        mx = (1 if (keys[pygame.K_d] or keys[pygame.K_RIGHT]) else 0) - (1 if (keys[pygame.K_a] or keys[pygame.K_LEFT]) else 0)
        my = (1 if (keys[pygame.K_s] or keys[pygame.K_DOWN]) else 0) - (1 if (keys[pygame.K_w] or keys[pygame.K_UP]) else 0)
        shift_held = bool(keys[pygame.K_LSHIFT] or keys[pygame.K_RSHIFT])
        mouse = pygame.mouse.get_pressed()
        tc = getattr(game, "touch", None)
        if tc is not None:
            if abs(tc.move_x) > 0.12:
                mx = tc.move_x
            if abs(tc.move_y) > 0.12:
                my = tc.move_y
            if tc.sprint:
                shift_held = True
            mouse = (
                bool(mouse[0] or tc.attack_held),
                bool(mouse[1]),
                bool(mouse[2] or tc.parry_held),
            )
            if abs(tc.move_x) + abs(tc.move_y) > 0.2:
                self.aim_angle = math.atan2(tc.move_y, tc.move_x)
                self.facing = _dir_from(math.cos(self.aim_angle), math.sin(self.aim_angle))
        just = game.just
        mjust = game.mouse_just
        raw_mpos = pygame.mouse.get_pos()
        mpos = game.map_mouse(raw_mpos) if hasattr(game, "map_mouse") else raw_mpos
        wx, wy = game.camera.to_world(mpos)
        adx, ady = wx - self.x, wy - (self.y - 16.0)
        if abs(adx) + abs(ady) > 0.5:
            self.aim_angle = math.atan2(ady, adx)
        self.facing = _dir_from(math.cos(self.aim_angle), math.sin(self.aim_angle))
        # --- timed parry / held block
        if 3 in mjust:
            self.parry_t = self.parry_window
            self._parry_flash = 0.18
            game.sfx("block", self.x, self.y, 0.7)
        self.blocking = bool(mouse[2]) and self.stamina > 1.0 and self.alive
        # --- dash (allowed directly from sprinting)
        was_sprinting = self.sprinting
        if pygame.K_SPACE in just and self.dash_timer <= 0.0 and self.dash_t <= 0.0 and self.stamina >= 20.0:
            self.sprinting = False
            self._start_dash(game, mx, my)
        # --- sprint state (L/R Shift)
        atk_busy = self.atk_cd > 0.08 or self._holding or self.charging
        parry_or_block = self.blocking or self.parry_t > 0.0
        can_sprint = (
            self.dash_t <= 0.0
            and shift_held
            and bool(mx or my)
            and not atk_busy
            and not parry_or_block
            and not self.sprint_exhausted
            and self.stamina > 0.0
        )
        if self.dash_t > 0.0:
            self.sprinting = False
            self.dash_t -= dt
            self._dash_move(game, dt)
        else:
            self.sprinting = can_sprint
            if was_sprinting and not self.sprinting:
                self._sprint_regen_delay = max(self._sprint_regen_delay, 0.40)
            if mx or my:
                ln = math.hypot(mx, my)
                hcfg = self._heavy_cfg(game)
                if self.charging or self._heavy_recover_t > 0.0:
                    atk_mul = hcfg["move_mul"]
                else:
                    atk_mul = 0.68 if (self.atk_cd > 0.08 or self._holding) else 1.0
                blk_mul = 0.55 if (self.blocking and self.parry_t <= 0.0) else 1.0
                spr_mul = 1.28 if self.sprinting else 1.0
                spd = self.speed * min(atk_mul, blk_mul) * spr_mul
                self._move(game, mx / ln * spd * dt, my / ln * spd * dt)
                self.moving = True
                if self.sprinting:
                    self.stamina -= 20.0 * dt
                    if self.stamina <= 0.0:
                        self.stamina = 0.0
                        self.sprinting = False
                        self.sprint_exhausted = True
                        self._sprint_regen_delay = 0.40
                    else:
                        self._sprint_dust_t -= dt
                        if self._sprint_dust_t <= 0.0:
                            self._sprint_dust_t = 0.11
                            game.burst(self.x, self.y - 2.0, 2, (196, 186, 166),
                                       speed=34.0, life=0.28, size=2.4, drag=0.86, kind="sq")
                else:
                    self._sprint_dust_t = 0.0
            else:
                self.moving = False
                self._sprint_dust_t = 0.0
            if self.sprinting:
                self.anim_t += dt * 9.2
            else:
                self.anim_t += dt * (6.4 if self.moving else 1.8)
        # --- stamina regen (paused while sprinting or during short post-sprint delay)
        if not self.sprinting and self._sprint_regen_delay <= 0.0:
            self.stamina = min(self.max_stamina, self.stamina + self.stamina_regen * dt)
            if self.sprint_exhausted and self.stamina >= self.max_stamina * 0.18:
                self.sprint_exhausted = False
        # --- attacks: LMB tap = basic, hold >= 0.4s and release = charged heavy
        if 1 in mjust and not getattr(game, "_hud_click_consumed", False):
            self._holding = True
            self.charge = 0.0
            self.charging = False
            self._heavy_paid = False
            self._heavy_roar_done = False
            if self.atk_cd <= 0.0:
                self._basic_attack(game)
        if self._holding:
            if mouse[0]:
                self.charge += dt
                if self.charge >= 0.4 and not self.charging:
                    hcfg = self._heavy_cfg(game)
                    cost = hcfg["cost"]
                    if self.stamina < cost:
                        game.sfx("deny")
                        self._holding = False
                        self.charging = False
                        self.charge = 0.0
                        self._heavy_paid = False
                        self._heavy_roar_done = False
                    else:
                        self.stamina -= cost
                        self._heavy_paid = True
                        if self.stamina <= 0.0:
                            self.stamina = 0.0
                            self.sprint_exhausted = True
                            self._sprint_regen_delay = max(self._sprint_regen_delay, hcfg["exhaust_delay"])
                        else:
                            self._sprint_regen_delay = max(self._sprint_regen_delay, hcfg["regen_delay"])
                        self.charging = True
                        if getattr(game, "diff", None) == "maniac" and not self._heavy_roar_done:
                            self._heavy_roar_done = True
                            game.add_ring(self.x, self.y - 10.0, 44, (240, 88, 72), 0.28, 4)
                            game.burst(self.x, self.y - 12.0, 10, (255, 118, 76), speed=95.0, life=0.30, size=3.0, glow=True)
                            game.shake(2.8)
                            game.sfx("heavy", self.x, self.y, 0.65)
            else:
                if self.charging:
                    self._heavy_attack(game, already_paid=self._heavy_paid)
                self._holding = False
                self.charging = False
                self.charge = 0.0
                self._heavy_paid = False
                self._heavy_roar_done = False
        # --- skills and quick slots
        if pygame.K_q in just:
            self._use_skill(0, game)
        if pygame.K_e in just:
            self._use_skill(1, game)
        for idx, kc in enumerate((pygame.K_1, pygame.K_2, pygame.K_3, pygame.K_4)):
            if kc in just:
                self.use_slot(idx, game)

    def _move(self, game, dx, dy):
        if dx == 0.0 and dy == 0.0:
            return
        if getattr(game, "dev_fast", False):
            dx *= 2.0
            dy *= 2.0
        if getattr(game, "dev_noclip", False):
            _mw = int(getattr(game.world, "map_w", MAP_W))
            _mh = int(getattr(game.world, "map_h", MAP_H))
            self.x = max(2 * TILE, min((_mw - 2) * TILE, self.x + dx))
            self.y = max(2 * TILE, min((_mh - 2) * TILE, self.y + dy))
            return
        nx, ny = game.world.move_rect(self.hitbox(), dx, dy, extra=game.solid_extras())
        self.x = nx + HITBOX_W * 0.5
        self.y = ny + HITBOX_H

    def _start_dash(self, game, mx, my):
        if mx or my:
            ln = math.hypot(mx, my)
            self.dash_dx, self.dash_dy = mx / ln, my / ln
        else:
            self.dash_dx, self.dash_dy = math.cos(self.aim_angle), math.sin(self.aim_angle)
        self.dash_t = 0.16
        self.dash_timer = 0.55 * self.dash_cd_mult
        self.stamina -= 20.0
        self.iframes = max(self.iframes, 0.26 + self.dash_iframe_bonus)
        self._after_t = 0.0
        self._dash_zap_t = 0.0
        game.sfx("dash", self.x, self.y)
        game.add_afterimage(self)

    def _dash_move(self, game, dt):
        step = self.speed * 2.35 * dt
        self._move(game, self.dash_dx * step, self.dash_dy * step)
        self.moving = True
        self.anim_t += dt * 11.2
        self._after_t -= dt
        if self._after_t <= 0.0:
            self._after_t = 0.035
            game.add_afterimage(self)
        if self.dash_lightning:
            self._dash_zap_t -= dt
            if self._dash_zap_t <= 0.0:
                self._dash_zap_t = 0.07
                n = game.hit_enemies_circle(self.x, self.y - 6.0, 36.0, 6.0 + self.attack_power * 0.5,
                                            knockback=40.0, source="dash")
                if n > 0:
                    game.burst(self.x, self.y - 12.0, 10, PAL["cyan"], speed=150.0, life=0.25, glow=True)

    def _basic_attack(self, game):
        ang = self.aim_angle
        ca, sa = math.cos(ang), math.sin(ang)
        self.atk_cd = self.atk_interval / max(0.3, self.atk_speed)
        self.action_t = 0.2
        dmg = self.attack_power * (1.0 + min(self.combo, 8) * 0.03)
        if self.cls == CLS_KNIGHT:
            game.add_slash(self.x + ca * 22.0, self.y - 15.0 + sa * 22.0, ang, 62, (236, 240, 248), 0.16, follow=self)
            game.sfx("slash", self.x, self.y)
            game.hit_enemies_arc(self.x, self.y - 6.0, ang, 74.0, 120, dmg, knockback=95.0, source="melee")
        elif self.cls == CLS_MAGE:
            game.spawn_projectile("arcane", self.x + ca * 18.0, self.y - 16.0 + sa * 18.0, ca * 520.0, sa * 520.0,
                                  dmg * 0.95, "player", radius=6.0, life=1.1)
            game.burst(self.x + ca * 18.0, self.y - 15.0 + sa * 18.0, 4, PAL["cyan"], speed=70.0, life=0.22, glow=True)
            game.sfx("cast", self.x, self.y)
        else:
            game.spawn_projectile("arrow", self.x + ca * 18.0, self.y - 16.0 + sa * 18.0, ca * 690.0, sa * 690.0,
                                  dmg * 0.9, "player", radius=5.0, life=0.9)
            game.sfx("bow", self.x, self.y)

    def _heavy_cfg(self, game):
        if getattr(game, "diff", None) == "maniac":
            return HEAVY_MANIAC_CFG
        return HEAVY_CONFIG.get(self.cls, HEAVY_CONFIG[CLS_KNIGHT])

    def _heavy_attack(self, game, already_paid=False):
        cfg = self._heavy_cfg(game)
        is_maniac = (getattr(game, "diff", None) == "maniac")
        cost = cfg["cost"]
        if not already_paid:
            if self.stamina < cost:
                game.sfx("deny")
                return
            self.stamina -= cost
        if self.stamina <= 0.0:
            self.stamina = 0.0
            self.sprint_exhausted = True
            self._sprint_regen_delay = max(self._sprint_regen_delay, cfg["exhaust_delay"])
        else:
            self._sprint_regen_delay = max(self._sprint_regen_delay, cfg["regen_delay"])
        ang = self.aim_angle
        ca, sa = math.cos(ang), math.sin(ang)
        atk_spd = max(0.3, self.atk_speed)
        self.atk_cd = max(self.atk_cd, cfg["atk_cd"] / atk_spd)
        self.action_t = cfg["action_t"]
        self._heavy_recover_t = cfg["action_t"]
        dmg = self.attack_power * self.heavy_mult * cfg["dmg_mul"]
        ox, oy = self.x + ca * 20.0, self.y - 15.0 + sa * 20.0
        if self.cls == CLS_KNIGHT:
            slash_col = (255, 132, 92) if is_maniac else PAL["amber_l"]
            ring_col = (232, 68, 56) if is_maniac else PAL["amber"]
            game.add_slash(ox, oy, ang, 94, slash_col, 0.20, follow=self, span=172, width=13)
            game.add_ring(self.x, self.y - 8.0, 62 if is_maniac else 58, ring_col, 0.24, 5 if is_maniac else 4)
            hits = game.hit_enemies_arc(self.x, self.y - 6.0, ang, 102.0, 172, dmg,
                                        knockback=320.0, heavy=True, stun=0.34 if is_maniac else 0.30, source="heavy")
            if hits > 0:
                game.hitstop(0.045)
            game.shake(6.8 if is_maniac else 5.6)
        elif self.cls == CLS_MAGE:
            p = game.spawn_projectile("arcane", ox, oy, ca * 485.0, sa * 485.0, dmg, "player",
                                      radius=10.5, life=1.15, pierce=3, stun=0.26, is_heavy=True)
            if p is not None:
                p.knockback = 230.0
            game.add_ring(ox, oy, 38, (242, 96, 80) if is_maniac else PAL["cyan"], 0.20, 4)
            game.shake(4.4 if is_maniac else 3.2)
        else:
            p = game.spawn_projectile("pierce", ox, oy, ca * 880.0, sa * 880.0, dmg * 1.05, "player",
                                      radius=7.5, life=1.0, pierce=5, stun=0.24, is_heavy=True)
            if p is not None:
                p.knockback = 210.0
            game.add_slash(ox, oy, ang, 40, (255, 128, 92) if is_maniac else PAL["cyan"], 0.14, span=62, width=7)
            game.shake(4.2 if is_maniac else 3.0)
        if is_maniac:
            game.add_ring(self.x, self.y - 10.0, 74, (255, 96, 72), 0.30, 3)
            game.burst(ox, oy, 14, (255, 126, 78), speed=150.0, life=0.32, size=3.2, glow=True)
        game.sfx("heavy", self.x, self.y)


    def _use_skill(self, idx, game):
        if getattr(game, "diff", None) == "maniac":
            game.notify("Maniac: Skills are sealed.", (240, 120, 120))
            game.sfx("deny")
            return False
        if self.skill_cd[idx] > 0.0:
            return False
        cost = self.skill_cost[idx]
        if self.mp < cost:
            game.notify("Not enough mana.")
            game.sfx("deny")
            return False
        self.mp -= cost
        self.skill_cd[idx] = self.skill_cd_max[idx]
        ang = self.aim_angle
        ca, sa = math.cos(ang), math.sin(ang)
        self.action_t = 0.3
        if self.cls == CLS_KNIGHT:
            if idx == 0:  # Cleave
                game.add_slash(self.x + ca * 24.0, self.y - 15.0 + sa * 24.0, ang, 96, PAL["amber_l"], 0.26,
                               follow=self, span=170, width=12)
                n = game.hit_enemies_arc(self.x, self.y - 6.0, ang, 108.0, 170, self.attack_power * 1.75,
                                         knockback=260.0, heavy=True, source="skill")
                game.add_ring(self.x, self.y - 8.0, 70, PAL["amber"], 0.3, 4)
                game.shake(6.0)
                game.sfx("skill", self.x, self.y)
                if n > 0:
                    game.hitstop(0.04)
            else:  # Aegis Ward
                self.skill_timers[1] = 4.0
                self.heal(self.max_hp * 0.16)
                self.iframes = max(self.iframes, 0.35)
                game.add_ring(self.x, self.y - 10.0, 46, PAL["gold_l"], 0.5, 5)
                game.add_ring(self.x, self.y - 10.0, 66, PAL["gold"], 0.36, 3)
                game.burst(self.x, self.y - 16.0, 18, PAL["gold_l"], speed=140.0, life=0.45, glow=True)
                game.sfx("aegis", self.x, self.y)
                game.notify("Aegis Ward raised.")
        elif self.cls == CLS_MAGE:
            if idx == 0:  # Arcane Nova
                radius = 122.0
                game.add_ring(self.x, self.y - 8.0, radius, PAL["cyan"], 0.42, 7)
                game.add_ring(self.x, self.y - 8.0, radius * 0.62, PAL["arcane_l"], 0.3, 4)
                n = game.hit_enemies_circle(self.x, self.y - 6.0, radius, self.attack_power * 1.55,
                                            knockback=280.0, stun=0.9, source="skill")
                game.burst(self.x, self.y - 14.0, 28, PAL["cyan"], speed=280.0, life=0.45, size=3, glow=True)
                game.shake(7.0)
                game.sfx("nova", self.x, self.y)
                if n > 0:
                    game.hitstop(0.04)
            else:  # Meteor
                p = game.spawn_projectile("meteor", self.x + ca * 22.0, self.y - 16.0 + sa * 22.0, ca * 450.0,
                                          sa * 450.0, self.attack_power * 2.15, "player", radius=13.0, life=0.62,
                                          color=(255, 160, 80))
                if p is not None:
                    p.aoe = 92.0
                    p.knockback = 230.0
                    p.burn = True
                    p.stun = 0.5
                game.sfx("meteor", self.x, self.y)
        else:
            if idx == 0:  # Thorn Volley
                vid = getattr(game, "_next_volley_id", 0) + 1
                game._next_volley_id = vid
                base_dmg = self.attack_power
                for i in range(5):
                    a = ang + math.radians((i - 2) * 11.0)
                    game.spawn_projectile("arrow", self.x + math.cos(a) * 18.0, self.y - 16.0 + math.sin(a) * 18.0,
                                          math.cos(a) * 700.0, math.sin(a) * 700.0, base_dmg,
                                          "player", radius=6.0, life=0.85, color=PAL["leaf_l"],
                                          hit_aoe_radius=56.0, hit_aoe_dmg=base_dmg * 0.50, volley_id=vid)
                game.add_slash(self.x + ca * 20.0, self.y - 15.0 + sa * 20.0, ang, 44, PAL["leaf_l"], 0.16, span=92)
                game.sfx("volley", self.x, self.y)
            else:  # Piercing Shot
                p = game.spawn_projectile("pierce", self.x + ca * 22.0, self.y - 16.0 + sa * 22.0, ca * 940.0,
                                          sa * 940.0, self.attack_power * 2.35, "player", radius=8.0, life=1.0, pierce=6)
                if p is not None:
                    p.knockback = 210.0
                game.add_slash(self.x + ca * 26.0, self.y - 15.0 + sa * 26.0, ang, 46, PAL["cyan"], 0.18, span=50, width=7)
                game.sfx("pierce", self.x, self.y)
        return True

    def use_slot(self, idx, game):
        if idx < 0 or idx >= len(self.quick):
            return False
        key = self.quick[idx]
        if not key:
            return False
        if self.inventory.get(key, 0) <= 0:
            game.notify("%s: none left." % key.replace("_", " ").title())
            game.sfx("deny")
            return False
        eff = ITEM_USE.get(key)
        if eff is None:
            game.notify("That cannot be used here.")
            game.sfx("deny")
            return False
        kind, val = eff
        if kind == "hp" and self.hp >= self.max_hp - 0.5:
            game.notify("Already at full health.")
            game.sfx("deny")
            return False
        if kind == "mp" and self.mp >= self.max_mp - 0.5:
            game.notify("Already at full mana.")
            game.sfx("deny")
            return False
        if kind == "stamina" and self.stamina >= self.max_stamina - 0.5:
            game.notify("Already at full stamina.")
            game.sfx("deny")
            return False
        self.add_item(key, -1)
        col = {"hp": PAL["crimson"], "mp": PAL["arcane_l"], "stamina": PAL["amber_l"], "elixir": PAL["gold_l"]}[kind]
        if kind == "hp":
            got = int(self.heal(val))
            game.spawn_text(self.x, self.y - 42.0, "+%d" % got, (140, 240, 150), 18)
        elif kind == "mp":
            got = int(self.restore_mp(val))
            game.spawn_text(self.x, self.y - 42.0, "+%d MP" % got, (140, 190, 255), 18)
        elif kind == "stamina":
            got = int(self.restore_stamina(val))
            game.spawn_text(self.x, self.y - 42.0, "+%d SP" % got, (255, 210, 130), 18)
        else:
            self.hp, self.mp, self.stamina = float(self.max_hp), float(self.max_mp), float(self.max_stamina)
            self.iframes = max(self.iframes, 0.6)
            game.add_ring(self.x, self.y - 12.0, 48, PAL["gold_l"], 0.4, 5)
            game.spawn_text(self.x, self.y - 46.0, "ELIXIR!", PAL["gold_l"], 20, crit=True)
        game.sfx("quaff", self.x, self.y)
        game.burst(self.x, self.y - 16.0, 12, col, speed=90.0, life=0.4, glow=True)
        return True

    def on_hit_landed(self, game, count=1):
        if count <= 0:
            return
        self.combo = min(20, self.combo + count)
        self.last_hit = 0.0

    def take_damage(self, amount, game, sx=None, sy=None, kind="hit"):
        if not self.alive:
            return 0.0
        if self.iframes > 0.0:
            return 0.0
        # --- perfect timed parry
        if self.parry_t > 0.0:
            self.parry_t = 0.0
            self.stamina = min(self.max_stamina, self.stamina + 14.0)
            self.restore_mp(8.0)
            self.iframes = max(self.iframes, 0.22)
            game.sfx("parry", self.x, self.y)
            game.add_ring(self.x, self.y - 14.0, 40, PAL["gold_l"], 0.3, 5)
            game.burst(self.x, self.y - 14.0, 14, PAL["gold_l"], speed=180.0, life=0.35, glow=True)
            game.shake(4.0)
            game.hitstop(0.06)
            if sx is not None and sy is not None:
                for e in getattr(game, "enemies", ()):
                    if e.alive and math.hypot(e.x - sx, e.y - sy) < 48.0:
                        dx, dy = e.x - self.x, e.y - self.y
                        d = math.hypot(dx, dy) or 1.0
                        e.stun_t = max(e.stun_t, 1.4)
                        e.take_damage(self.attack_power * 0.9, game, crit=False, kb=(dx / d * 260.0, dy / d * 260.0),
                                      source="parry")
                        break
            return 0.0
        # --- mitigation: Aegis Ward > raised block > armor
        mult = 1.0
        guard = self.skill_timers[1] > 0.0
        if guard:
            mult *= 0.38
        elif self.blocking and self.stamina > 0.0:
            mult *= 0.4
            self.stamina = max(0.0, self.stamina - 14.0)
        amt = float(amount) * mult
        amt *= 1.0 - (self.defense / (self.defense + 70.0))
        amt = max(1.0, float(int(round(amt))))
        self.hp -= amt
        self.flash = 0.2
        self.hurt_t = 0.34
        self.last_hit = 0.0
        if self.hp <= 0.0:
            self.hp = 0.0
            self.alive = False
            self._holding = False
            self.charging = False
            self._heavy_paid = False
            self._heavy_roar_done = False
            self._heavy_recover_t = 0.0
            self.dash_t = 0.0
            self.blocking = False
            self.sprinting = False
            self.sprint_exhausted = False
            game.sfx("player_die", self.x, self.y)
            game.on_player_death()
        else:
            game.sfx("hurt", self.x, self.y)
        return amt


# ----------------------------------------------------------------------------- enemies
class Enemy:
    kind = "skeleton"

    def __init__(self, spec, difficulty):
        self.id = spec.get("id", "enemy_%d" % random.randrange(100000))
        self.kind = spec.get("kind", "skeleton")
        self.spec_kind = self.kind
        self.name = ENEMY_NAMES.get(self.kind, self.kind.title())
        self.tx = float(spec.get("tx", 0.0))
        self.ty = float(spec.get("ty", 0.0))
        self.x, self.y = self.tx * TILE, self.ty * TILE
        self.home_x, self.home_y = self.x, self.y
        self.zone = spec.get("zone", 0)
        self.elite = bool(spec.get("elite", False))
        self.is_boss = False
        self.boss_title = ""
        self.boss_subtitle = ""
        self.radius = 12.0
        self.max_hp = 40.0
        self.speed = 70.0
        self.damage = 8.0
        self.aggro_range = 280.0
        self.xp = 12
        self.gold_min = 1
        self.gold_max = 4
        self.relic_guard = None
        self._setup()
        diff = difficulty if isinstance(difficulty, dict) else {}
        hp_mul = float(diff.get("enemy_hp", 1.0))
        dmg_mul = float(diff.get("enemy_dmg", 1.0))
        spd_mul = float(diff.get("enemy_speed", 1.0))
        agg_mul = float(diff.get("aggro", 1.0))
        if self.elite:
            hp_mul *= 2.4
            dmg_mul *= 1.4
            self.xp = int(self.xp * 2)
            self.radius += 3.0
            self.name = "Thorn Guardian" if self.id == "thorn_guardian" else ("Elite " + self.name)
        self.max_hp = float(int(round(self.max_hp * hp_mul)))
        self.hp = self.max_hp
        self.is_training = bool(spec.get("is_training", False))
        if self.is_training:
            # Excluded from global x2 enemy DMG: safe sparring dummy for new players
            self.damage = 2.0
            self.max_hp = 55.0
            self.hp = self.max_hp
            self.speed = 46.0
            self.xp = 0
            self.gold_min = 0
            self.gold_max = 0
        else:
            self.damage = self.damage * dmg_mul
        self.speed *= spd_mul
        self.aggro_range *= agg_mul
        self.facing = DIR_DOWN
        self.state = ST_IDLE
        self.state_t = 0.0
        self.alive = True
        self.flash = 0.0
        self.phase = 1
        self.bleed_t = 0.0
        self.bleed_tick = 0.5
        self.stun_t = 0.0
        # Hidden Poise / Anti-Stun-Lock system (active for bosses & thorn_guardian)
        self.poise_max = 0.0
        self.poise = 0.0
        self.poise_regen = 0.0
        self.poise_delay_t = 0.0
        self.stagger_immunity_dur = 0.0
        self.stagger_immunity_t = 0.0
        self._init_poise()
        self.moving = False
        self.anim_t = random.random() * 4.0
        self.action = 0
        self.knock_x = 0.0
        self.knock_y = 0.0
        self.atk_cd_t = random.uniform(0.2, 0.7)
        self.hit_done = False
        self.aggro = False
        self._atk_dx, self._atk_dy = 1.0, 0.0
        self.idle_t = random.uniform(0.6, 2.6)
        self.patrol_t = 0.0
        self.patrol_x, self.patrol_y = self.home_x, self.home_y
        self.path = None
        self.path_i = 0
        self.repath_t = 0.0
        self.invuln_t = 0.0
        self.mode = ""
        self.special_t = 0.0
        self.enraged = False

    def _setup(self):
        pass

    # -------------------------------------------------------------- helpers
    def _feet_rect(self):
        return pygame.Rect(int(self.x - 9), int(self.y - 10), 18, 10)

    def hitbox(self):
        r = max(6.0, self.radius * 0.85)
        return pygame.Rect(int(self.x - r), int(self.y - r * 1.5), int(r * 2), int(r * 1.5))

    def _move(self, game, dx, dy):
        if dx == 0.0 and dy == 0.0:
            return
        nx, ny = game.world.move_rect(self._feet_rect(), dx, dy, extra=game.solid_extras())
        self.x = nx + 9.0
        self.y = ny + 10.0

    def _set_state(self, st):
        if self.state != st:
            self.state = st
            self.state_t = 0.0
            self.hit_done = False
            if st != ST_ATTACK:
                self.action = 0

    def _los(self, game, ax, ay, bx, by):
        d = math.hypot(bx - ax, by - ay)
        steps = max(1, int(d / 20.0))
        for i in range(1, steps):
            t = i / steps
            if game.world.tile_at_px(ax + (bx - ax) * t, ay + (by - ay) * t) in BLOCK_TILES:
                return False
        return True

    def _idle(self, dt, game):
        self.idle_t -= dt
        if self.idle_t <= 0.0:
            self.idle_t = random.uniform(1.8, 4.2)
            if random.random() < 0.6:
                ang = random.uniform(0.0, math.tau)
                self.patrol_x = self.home_x + math.cos(ang) * random.uniform(18.0, 58.0)
                self.patrol_y = self.home_y + math.sin(ang) * random.uniform(12.0, 38.0)
                self.patrol_t = 1.5
            else:
                self.patrol_t = 0.0
        if self.patrol_t > 0.0:
            self.patrol_t -= dt
            dx, dy = self.patrol_x - self.x, self.patrol_y - self.y
            d = math.hypot(dx, dy)
            if d > 6.0:
                self.facing = _dir_from(dx, dy)
                self._move(game, dx / d * self.speed * 0.3 * dt, dy / d * self.speed * 0.3 * dt)
                self.moving = True
                return
        self.moving = False

    def _chase(self, dt, game, speed, stop_dist=18.0):
        p = game.player
        dx, dy = p.x - self.x, p.y - self.y
        dist = math.hypot(dx, dy)
        if dist <= stop_dist:
            return
        self.repath_t -= dt
        if dist < 520.0 and (self.path is None or self.repath_t <= 0.0):
            if getattr(game, "_astar_budget", 2) > 0:
                game._astar_budget = getattr(game, "_astar_budget", 2) - 1
                self.repath_t = (0.75 + random.random() * 0.35) if dist > 240.0 else (0.50 + random.random() * 0.25)
                goal = game.world.nearest_walkable(int(p.x // TILE), int(p.y // TILE), 4)
                self.path = None
                if goal is not None:
                    res = game.world.find_path(int(self.x // TILE), int(self.y // TILE), goal[0], goal[1], 420)
                    if res is not None:
                        self.path = res
                        self.path_i = 0
            else:
                self.repath_t = 0.12
        if self.path:
            while self.path_i < len(self.path):
                wx, wy = self.path[self.path_i]
                if math.hypot((wx + 0.5) * TILE - self.x, (wy + 0.5) * TILE - self.y) < 15.0:
                    self.path_i += 1
                else:
                    break
            if self.path_i < len(self.path):
                wx, wy = self.path[self.path_i]
                dx, dy = (wx + 0.5) * TILE - self.x, (wy + 0.5) * TILE - self.y
        d = math.hypot(dx, dy)
        if d > 1.0:
            self.facing = _dir_from(dx, dy)
            self._move(game, dx / d * speed * dt, dy / d * speed * dt)
            self.moving = True

    def _strike(self, game):
        pass


    # -------------------------------------------------------------- Poise / Hyper-Armor
    def _uses_poise(self):
        return bool(getattr(self, "is_boss", False) or self.id == "thorn_guardian")

    def _init_poise(self):
        if not self._uses_poise():
            self.poise_max = 0.0
            self.poise = 0.0
            self.poise_regen = 0.0
            self.stagger_immunity_dur = 0.0
            self.stagger_immunity_t = 0.0
            self.poise_delay_t = 0.0
            return
        tier_table = {
            "warden": (100.0, 16.0, 3.5),
            "mossbound_oathkeeper": (100.0, 16.0, 3.5),
            "hollow_king": (120.0, 18.0, 4.0),
            "oakhollow_wyrm": (120.0, 18.0, 4.0),
            "artorias": (125.0, 18.0, 4.0),
            "nolan_highland": (135.0, 20.0, 4.5),
            "champion_gundyr": (145.0, 22.0, 4.5),
        }
        if self.id == "thorn_guardian":
            pmax, pregen, imm = (80.0, 14.0, 3.0)
        else:
            pmax, pregen, imm = tier_table.get(self.kind, (100.0, 16.0, 3.5))
        self.poise_max = float(pmax)
        self.poise = float(pmax)
        self.poise_regen = float(pregen)
        self.stagger_immunity_dur = float(imm)
        self.stagger_immunity_t = 0.0
        self.poise_delay_t = 0.0

    def has_hyper_armor(self):
        """True when boss cannot be stunned/interrupted (post-stagger immunity or heavy/red attack)."""
        if not self._uses_poise():
            return False
        if self.stagger_immunity_t > 0.0:
            return True
        if self.state == ST_ATTACK:
            k = getattr(self, "attack_kind", "")
            heavy_kinds = {
                "charge", "slam", "blink_slam", "shock", "spiral",
                "champion_charge", "leap_slam", "overhead_slam", "halberd_thrust", "shoulder_kick",
                "abyss_lunge", "flip_slam", "spin_slash", "abyss_buff",
                "horse_charge", "horse_rear_kick", "horse_roar", "ash_lunge", "last_will_buff",
            }
            if k in heavy_kinds:
                wind = float(getattr(self, "attack_wind", 0.5))
                extra = float(getattr(self, "attack_extra", 0.0))
                if self.state_t < wind + extra + 0.15:
                    return True
            if getattr(self, "_telegraph_frac", 0.0) > 0.0:
                return True
            if getattr(self, "_vis_state", "") in ("telegraph", "attack", "leap", "flip", "kick", "buff"):
                return True
        return False

    def apply_poise_stun(self, stun, game, heavy=False, source="melee"):
        """Apply stun directly to regular enemies, or route through Poise/Hyper-Armor for bosses."""
        if not self.alive or self.invuln_t > 0.0:
            return False
        if not self._uses_poise():
            if stun > 0.0:
                self.stun_t = max(self.stun_t, float(stun))
                return True
            return False
        # Compute poise damage: Heavy Attack deals drastically more poise damage than light attacks
        if heavy or source == "heavy":
            poise_dmg = 48.0
        elif source in ("skill", "aoe", "whirl", "nova", "volley", "slam"):
            poise_dmg = max(20.0, float(stun) * 45.0)
        else:
            poise_dmg = 10.0 if stun <= 0.0 else max(10.0, min(16.0, float(stun) * 28.0))

        # Immunity or heavy/red attack hyper-armor blocks stun/interrupt (damage still applies separately)
        if self.has_hyper_armor():
            return False

        self.poise_delay_t = 2.0
        self.poise = max(0.0, self.poise - poise_dmg)
        if self.poise <= 0.0:
            self.poise = self.poise_max
            self.poise_delay_t = 0.0
            self.stagger_immunity_t = self.stagger_immunity_dur
            self.stun_t = max(self.stun_t, max(float(stun), 0.85))
            if game is not None:
                game.spawn_text(self.x, self.y - 62.0, "STAGGER!", (255, 224, 120), 22, True)
                game.add_ring(self.x, self.y - 12.0, 56, (255, 220, 118), 0.32, 4)
                game.sfx("heavy", self.x, self.y, 0.9)
            return True
        return False

    # -------------------------------------------------------------- FSM update
    def update(self, dt, game):
        if not self.alive:
            return
        self.flash = max(0.0, self.flash - dt)
        self.invuln_t = max(0.0, self.invuln_t - dt)
        if self.stagger_immunity_t > 0.0:
            self.stagger_immunity_t = max(0.0, self.stagger_immunity_t - dt)
        if self.poise_max > 0.0:
            if self.poise_delay_t > 0.0:
                self.poise_delay_t = max(0.0, self.poise_delay_t - dt)
            elif self.stun_t <= 0.0 and self.poise < self.poise_max:
                self.poise = min(self.poise_max, self.poise + self.poise_regen * dt)
        self.state_t += dt
        self.anim_t += dt * (8.0 if self.moving else 3.0)
        if self.bleed_t > 0.0:
            self.bleed_t -= dt
            self.bleed_tick -= dt
            if self.bleed_tick <= 0.0:
                self.bleed_tick = 0.5
                self.take_damage(max(1.0, self.max_hp * 0.012), game, source="bleed")
                if not self.alive:
                    return
        if abs(self.knock_x) + abs(self.knock_y) > 3.0:
            self._move(game, self.knock_x * dt, self.knock_y * dt)
            f = max(0.0, 1.0 - 10.0 * dt)
            self.knock_x *= f
            self.knock_y *= f
        else:
            self.knock_x = self.knock_y = 0.0
        if self.stun_t > 0.0:
            self.stun_t -= dt
            if self.state != ST_STUN:
                self._set_state(ST_STUN)
            self.moving = False
            self.action = 0
            if self.stun_t <= 0.0:
                self._set_state(ST_RECOVER)
                self.atk_cd_t = max(self.atk_cd_t, 0.25)
            return
        if self.state == ST_STUN:
            self._set_state(ST_CHASE)
        self.moving = False
        p = game.player
        if p is None or not p.alive:
            self._idle(dt, game)
            return
        # Safe-town leash: regular enemies never chase Ari into Alderbrook or Village Square
        if not getattr(self, "is_boss", False) and self.aggro:
            pz = game.world.zone_at(game.player.x, game.player.y)
            mz = game.world.zone_at(self.x, self.y)
            if pz in (Z_EAST_TOWN, Z_VILLAGE) or mz in (Z_EAST_TOWN, Z_VILLAGE):
                self.aggro = False
                self.path = None
                self._set_state(ST_IDLE)
        if not getattr(self, "is_boss", False) and not self.aggro:
            if abs(p.x - self.x) > 1300.0 or abs(p.y - self.y) > 1050.0:
                return
        self._ai(dt, game)

    def _ai(self, dt, game):
        self._ai_melee(dt, game, self.speed, 38.0, 0.4, 0.25, 1.0)

    def _ai_melee(self, dt, game, speed, reach, windup, recover, cooldown, lunge=0.0, alert_time=0.3):
        p = game.player
        dx, dy = p.x - self.x, p.y - self.y
        dist = math.hypot(dx, dy)
        if not self.aggro:
            if dist <= self.aggro_range and (dist <= 110.0 or self._los(game, self.x, self.y - 12.0, p.x, p.y - 12.0)):
                self.aggro = True
                self.path = None
                if self.is_boss or dist < 230.0:
                    game.sfx("alert", self.x, self.y, 0.5)
            else:
                self._idle(dt, game)
                return
        self.action = 0
        if self.state == ST_ATTACK:
            self.action = 1
            if lunge > 0.0 and self.state_t <= windup + 0.04:
                self._move(game, self._atk_dx * lunge * dt, self._atk_dy * lunge * dt)
                self.moving = True
            if self.state_t >= windup and not self.hit_done:
                self.hit_done = True
                handled = self._strike(game)
                if not handled and math.hypot(p.x - self.x, p.y - self.y) <= reach + 20.0:
                    game.damage_player(self.damage * self._dmg_scale(), self.x, self.y, kind="melee")
            if self.state_t >= windup + recover:
                self.atk_cd_t = cooldown * self._cd_scale()
                self.action = 0
                self._set_state(ST_RECOVER)
            return
        if self.state == ST_RECOVER:
            if self.state_t >= 0.24:
                self._set_state(ST_CHASE)
            return
        if self.state in (ST_IDLE, ST_PATROL):
            self.facing = _dir_from(dx, dy)
            self._set_state(ST_ALERT)
            return
        if self.state == ST_ALERT:
            self.facing = _dir_from(dx, dy)
            if self.state_t >= alert_time:
                self._set_state(ST_CHASE)
            return
        if not self.is_boss and dist > self.aggro_range * 2.0 + 160.0:
            self.aggro = False
            self.path = None
            self._set_state(ST_IDLE)
            return
        self.facing = _dir_from(dx, dy)
        self.atk_cd_t = max(0.0, self.atk_cd_t - dt)
        if dist <= reach and self.atk_cd_t <= 0.0:
            self._set_state(ST_ATTACK)
            d = dist or 1.0
            self._atk_dx, self._atk_dy = dx / d, dy / d
            self.action = 1
            self.hit_done = False
            return
        self._chase(dt, game, speed * self._speed_scale(), stop_dist=max(10.0, reach * 0.7))

    def _dmg_scale(self):
        return 1.0

    def _speed_scale(self):
        return 1.0

    def _cd_scale(self):
        return 1.0

    # -------------------------------------------------------------- damage & death
    def _on_damaged(self, game, source):
        if self.state in (ST_IDLE, ST_PATROL):
            self.aggro = True
            self.path = None
            self._set_state(ST_ALERT)

    def take_damage(self, amount, game, crit=False, kb=(0, 0), source="melee"):
        if not self.alive:
            return 0
        if getattr(self, "is_boss", False) and not getattr(self, "arena_lock", False):
            _p = getattr(game, "player", None)
            if _p is not None:
                _dist = math.hypot(_p.x - self.x, _p.y - self.y)
                _agg = float(getattr(self, "aggro_range", 260.0))
                _ring_boss = getattr(self, "kind", "") in ("mossbound_oathkeeper", "oakhollow_wyrm") or getattr(self, "id", "") == "nolan_gate"
                _outside_ring = _ring_boss and math.hypot(_p.x - getattr(self, "spawn_x", self.x), _p.y - getattr(self, "spawn_y", self.y)) > 250.0
                if _dist > _agg or _outside_ring:
                    if getattr(self, "sealed", False) or _outside_ring or _dist > _agg:
                        game.spawn_text(self.x, self.y - 48.0, "Sealed", (196, 224, 238), 15)
                        return 0
        if self.invuln_t > 0.0:
            game.spawn_text(self.x, self.y - 48.0, "WARDED", (170, 205, 255), 16)
            return 0
        dmg = max(1, int(round(float(amount))))
        self.hp -= dmg
        self.flash = 0.16
        self.aggro = True
        if kb and (kb[0] or kb[1]):
            kx, ky = kb
            if self.has_hyper_armor():
                kx = 0.0
                ky = 0.0
            elif self.is_boss:
                kx *= 0.15
                ky *= 0.15
            elif self.kind == "brute":
                kx *= 0.45
                ky *= 0.45
            self.knock_x += kx
            self.knock_y += ky
        col = (255, 232, 140) if crit else (255, 255, 255)
        game.spawn_text(self.x + random.uniform(-6.0, 6.0), self.y - 46.0, str(dmg), col, 24 if crit else 18, crit)
        bcol = (255, 190, 110) if crit else (240, 232, 210)
        game.burst(self.x, self.y - 20.0, 12 if crit else 6, bcol, speed=170.0 if crit else 110.0, life=0.35, size=3)
        game.sfx("enemy_hit", self.x, self.y, 1.0 if crit else 0.7)
        player = getattr(game, "player", None)
        if crit and player is not None and getattr(player, "bleed_crit", False):
            self.bleed_t = max(self.bleed_t, 3.5)
            self.bleed_tick = min(self.bleed_tick, 0.5)
        if self.hp <= 0.0:
            self.hp = 0.0
            self._die(game, source)
        else:
            self._on_damaged(game, source)
        return dmg

    def _die(self, game, source="melee"):
        if not self.alive:
            return
        self.alive = False
        self.hp = 0.0
        self.action = 0
        self.moving = False
        self.state = ST_STUN
        game.on_enemy_killed(self, source)


class Slime(Enemy):
    def _setup(self):
        self.max_hp = 36.0
        self.speed = 54.0
        self.damage = 7.0
        self.aggro_range = 225.0
        self.xp = 8
        self.gold_min = 1
        self.gold_max = 4
        self.radius = 11.0
        self.hop_t = random.random() * 0.7
        self.hop_goo_t = 0.0

    def _ai(self, dt, game):
        self.hop_t -= dt
        if self.hop_t <= 0.0:
            self.hop_t = 0.85
        if self.state != ST_ATTACK and self.hop_t < 0.34 and self.moving and random.random() < dt * 9.0:
            game.burst(self.x, self.y - 2.0, 1, (120, 190, 130), speed=14.0, life=0.4, size=2.4)
        self._ai_melee(dt, game, self.speed, 27.0, 0.34, 0.22, 0.55, lunge=150.0)

    def _speed_scale(self):
        return 1.75 if self.hop_t < 0.34 else 0.22

    def _strike(self, game):
        game.add_ring(self.x, self.y - 8.0, 24, (150, 220, 150), 0.22, 3)
        game.burst(self.x, self.y - 10.0, 6, (150, 220, 150), speed=90.0, life=0.3, grav=180.0)
        return False


class Skeleton(Enemy):
    def _setup(self):
        self.max_hp = 58.0
        self.speed = 70.0
        self.damage = 10.0
        self.aggro_range = 285.0
        self.xp = 14
        self.gold_min = 2
        self.gold_max = 6
        self.radius = 12.0

    def _ai(self, dt, game):
        self._ai_melee(dt, game, self.speed, 40.0, 0.36, 0.26, 0.95, lunge=140.0)

    def _strike(self, game):
        ang = math.atan2(self._atk_dy, self._atk_dx)
        game.add_slash(self.x + self._atk_dx * 16.0, self.y - 14.0 + self._atk_dy * 16.0, ang, 34,
                       (226, 222, 210), 0.14, span=100)
        game.sfx("enemy_slash", self.x, self.y, 0.7)
        return False


class Archer(Enemy):
    def _setup(self):
        self.max_hp = 44.0
        self.speed = 65.0
        self.damage = 11.0
        self.aggro_range = 380.0
        self.xp = 16
        self.gold_min = 2
        self.gold_max = 7
        self.radius = 11.0
        self.keep_min = 150.0
        self.keep_max = 250.0
        self.windup = 0.46
        self.recover = 0.22
        self.strafe_dir = random.choice((-1.0, 1.0))

    def _ai(self, dt, game):
        p = game.player
        dx, dy = p.x - self.x, p.y - self.y
        dist = math.hypot(dx, dy) or 1.0
        if not self.aggro:
            if dist <= self.aggro_range and self._los(game, self.x, self.y - 12.0, p.x, p.y - 12.0):
                self.aggro = True
                self.path = None
            else:
                self._idle(dt, game)
                return
        if dist > self.aggro_range * 2.1 + 200.0:
            self.aggro = False
            self.path = None
            self._set_state(ST_IDLE)
            return
        if self.state == ST_ATTACK:
            self.action = 1
            self.facing = _dir_from(dx, dy)
            if self.state_t >= self.windup and not self.hit_done:
                self.hit_done = True
                self._strike(game)
            if self.state_t >= self.windup + self.recover:
                self.atk_cd_t = 1.45 * self._cd_scale()
                self.action = 0
                self._set_state(ST_CHASE)
            return
        self.action = 0
        self.facing = _dir_from(dx, dy)
        self.atk_cd_t = max(0.0, self.atk_cd_t - dt)
        los = self._los(game, self.x, self.y - 12.0, p.x, p.y - 12.0)
        if los and dist <= self.keep_max and self.atk_cd_t <= 0.0 and self.state == ST_CHASE:
            self._set_state(ST_ATTACK)
            self.action = 1
            self.hit_done = False
            return
        if self.state in (ST_IDLE, ST_PATROL, ST_ALERT):
            self._set_state(ST_CHASE)
        if dist < self.keep_min:
            self.strafe_dir = 1.0 if random.random() < 0.5 else -1.0
            self._move(game, -dx / dist * self.speed * 0.95 * dt + (-dy / dist) * self.strafe_dir * self.speed * 0.45 * dt,
                       -dy / dist * self.speed * 0.95 * dt + (dx / dist) * self.strafe_dir * self.speed * 0.45 * dt)
            self.moving = True
        elif dist > self.keep_max or not los:
            self._chase(dt, game, self.speed * self._speed_scale(), stop_dist=self.keep_max * 0.8)
        else:
            self._move(game, (-dy / dist) * self.strafe_dir * self.speed * 0.3 * dt,
                       (dx / dist) * self.strafe_dir * self.speed * 0.3 * dt)
            self.moving = True

    def _strike(self, game):
        p = game.player
        dx, dy = p.x - self.x, p.y - (self.y - 14.0)
        d = math.hypot(dx, dy) or 1.0
        spd = 390.0
        game.spawn_projectile("enemy_arrow", self.x + dx / d * 12.0, self.y - 16.0 + dy / d * 12.0,
                              dx / d * spd, dy / d * spd, self.damage * self._dmg_scale(), "enemy",
                              radius=5.0, life=2.2)
        game.sfx("enemy_bow", self.x, self.y, 0.8)


class Caster(Enemy):
    def _setup(self):
        self.max_hp = 48.0
        self.speed = 58.0
        self.damage = 13.0
        self.aggro_range = 390.0
        self.xp = 20
        self.gold_min = 3
        self.gold_max = 8
        self.radius = 11.0
        self.keep_min = 170.0
        self.keep_max = 290.0
        self.windup = 0.58
        self.recover = 0.3
        self.volley = 0

    def _ai(self, dt, game):
        p = game.player
        dx, dy = p.x - self.x, p.y - self.y
        dist = math.hypot(dx, dy) or 1.0
        if not self.aggro:
            if dist <= self.aggro_range and self._los(game, self.x, self.y - 12.0, p.x, p.y - 12.0):
                self.aggro = True
                self.path = None
            else:
                self._idle(dt, game)
                return
        if dist > self.aggro_range * 2.1 + 200.0:
            self.aggro = False
            self.path = None
            self._set_state(ST_IDLE)
            return
        if self.state == ST_ATTACK:
            self.action = 1
            self.facing = _dir_from(dx, dy)
            if self.state_t >= self.windup and not self.hit_done:
                self.hit_done = True
                self._strike(game)
            if self.state_t >= self.windup + self.recover:
                self.atk_cd_t = 1.9 * self._cd_scale()
                self.action = 0
                self._set_state(ST_CHASE)
            return
        self.action = 0
        self.facing = _dir_from(dx, dy)
        self.atk_cd_t = max(0.0, self.atk_cd_t - dt)
        los = self._los(game, self.x, self.y - 12.0, p.x, p.y - 12.0)
        if los and dist <= self.keep_max + 40.0 and self.atk_cd_t <= 0.0 and self.state == ST_CHASE:
            self._set_state(ST_ATTACK)
            self.action = 1
            self.hit_done = False
            self.volley += 1
            return
        if self.state in (ST_IDLE, ST_PATROL, ST_ALERT):
            self._set_state(ST_CHASE)
        if dist < self.keep_min:
            self._move(game, -dx / dist * self.speed * dt, -dy / dist * self.speed * dt)
            self.moving = True
        elif dist > self.keep_max or not los:
            self._chase(dt, game, self.speed * self._speed_scale(), stop_dist=self.keep_max * 0.85)

    def _strike(self, game):
        ang = math.atan2(game.player.y - 14.0 - (self.y - 16.0), game.player.x - self.x)
        ox, oy = self.x + math.cos(ang) * 14.0, self.y - 16.0 + math.sin(ang) * 14.0
        game.add_ring(ox, oy, 16, (176, 116, 236), 0.26, 3)
        count = 3 if self.elite else 1
        for i in range(count):
            a = ang + (i - (count - 1) * 0.5) * 0.3
            p = game.spawn_projectile("orb", ox, oy, math.cos(a) * 235.0, math.sin(a) * 235.0,
                                      self.damage * self._dmg_scale(), "enemy", radius=7.0, life=3.0, homing=0.5)
            if p is not None:
                p.knockback = 60.0
        game.burst(ox, oy, 8, (176, 116, 236), speed=90.0, life=0.35, glow=True)
        game.sfx("enemy_cast", self.x, self.y, 0.8)


class Brute(Enemy):
    def _setup(self):
        self.max_hp = 128.0
        self.speed = 50.0
        self.damage = 19.0
        self.aggro_range = 300.0
        self.xp = 34
        self.gold_min = 4
        self.gold_max = 9
        self.radius = 17.0

    def _ai(self, dt, game):
        p = game.player
        dx, dy = p.x - self.x, p.y - self.y
        dist = math.hypot(dx, dy) or 1.0
        if not self.aggro:
            if dist <= self.aggro_range and (dist <= 120.0 or self._los(game, self.x, self.y - 12.0, p.x, p.y - 12.0)):
                self.aggro = True
                self.path = None
                self._set_state(ST_ALERT)
            else:
                self._idle(dt, game)
                return
        self.action = 0
        if self.state == ST_ATTACK:
            self.action = 1
            self.facing = _dir_from(dx, dy)
            if self.state_t < 0.5:
                self._atk_dx, self._atk_dy = dx / dist, dy / dist
            if self.state_t >= 0.7 and not self.hit_done:
                self.hit_done = True
                self._strike(game)
            if self.state_t >= 0.7 + 0.45:
                self.atk_cd_t = 1.2 * self._cd_scale()
                self.action = 0
                self._set_state(ST_CHASE)
            return
        if self.state == ST_RECOVER:
            if self.state_t >= 0.2:
                self._set_state(ST_CHASE)
            return
        if self.state in (ST_IDLE, ST_PATROL):
            self.facing = _dir_from(dx, dy)
            self._set_state(ST_ALERT)
            return
        if self.state == ST_ALERT:
            self.facing = _dir_from(dx, dy)
            if self.state_t >= 0.35:
                self._set_state(ST_CHASE)
            return
        if dist > self.aggro_range * 2.0 + 160.0:
            self.aggro = False
            self.path = None
            self._set_state(ST_IDLE)
            return
        self.facing = _dir_from(dx, dy)
        self.atk_cd_t = max(0.0, self.atk_cd_t - dt)
        if dist <= 64.0 and self.atk_cd_t <= 0.0:
            self._set_state(ST_ATTACK)
            self.action = 1
            self.hit_done = False
            self._atk_dx, self._atk_dy = dx / dist, dy / dist
            game.sfx("alert", self.x, self.y, 0.6)
            return
        self._chase(dt, game, self.speed * self._speed_scale(), stop_dist=46.0)

    def _strike(self, game):
        game.add_ring(self.x, self.y - 4.0, 64, (255, 170, 110), 0.3, 6)
        game.burst(self.x, self.y - 18.0, 14, (214, 186, 156), speed=190.0, life=0.4, size=3, grav=260.0)
        game.shake(5.0)
        game.sfx("slam", self.x, self.y, 0.9)
        if math.hypot(game.player.x - self.x, game.player.y - self.y) <= 72.0:
            game.damage_player(self.damage * self._dmg_scale(), self.x, self.y, kind="slam")
        return True


class Warden(Enemy):
    def _setup(self):
        self.max_hp = 560.0
        self.speed = 71.0      # +9.2% chase speed
        self.damage = 23.0     # +15% base dmg
        self.aggro_range = 260.0
        self.sealed = True
        self.requires_interact = False
        self.arena_zone = Z_COURTYARD
        self.arena_lock = False
        self.xp = 220
        self.gold_min = 60
        self.gold_max = 90
        self.radius = 20.0
        self.is_boss = True
        self.boss_title = "The Oathbroken"
        self.relic_guard = "ash"
        self.attack_kind = "sweep"
        self.attack_wind = 0.5
        self.attack_cd = 0.6
        self.attack_rec = 0.4
        self.attack_extra = 0.0
        self.charge_hit = False
        self.pattern = random.randrange(3)
        self.enraged = False
        self.cast_left = 0
        self.cast_t = 0.0
        self.cast_ang = 0.0
        self.cast_step = 10

    def awaken(self, game):
        if self.aggro:
            return
        self.sealed = False
        self.aggro = True
        self.arena_lock = True
        self.path = None
        self._set_state(ST_ALERT)
        self._boss_alert(game)
        game.notify(f"{self.boss_title} awakens!", self._boss_color())

    def reset_boss(self, game):
        self.x = getattr(self, "spawn_x", self.x)
        self.y = getattr(self, "spawn_y", self.y)
        self.hp = self.max_hp
        self.aggro = False
        self.sealed = True
        self.arena_lock = False
        self.enraged = False
        if hasattr(self, "phase"):
            self.phase = 1
        self._init_poise()
        self.moving = False
        self.path = None
        self._set_state(ST_IDLE)

    def _boss_alert(self, game):
        game.sfx("boss_roar", self.x, self.y, 0.95)
        game.shake(8.0)
        game.add_ring(self.x, self.y - 12.0, 110, self._boss_color(), 0.55, 7)

    def _boss_color(self):
        return (255, 170, 120)

    def _boss_tick(self, dt, game):
        if not self.enraged and self.hp <= self.max_hp * 0.35:
            self.enraged = True
            self.aggro = True
            self.path = None
            game.notify("The Oathbroken is enraged!", (255, 150, 110))
            game.sfx("boss_roar", self.x, self.y, 1.0)
            game.shake(8.0)
            game.add_ring(self.x, self.y - 14.0, 110, self._boss_color(), 0.5, 8)
            game.burst(self.x, self.y - 20.0, 30, self._boss_color(), speed=240.0, life=0.6, glow=True)

    def _pick_attack(self, dist):
        if dist <= 80.0:
            return "sweep"
        if dist <= 122.0 and self.pattern % 2 == 0:
            self.pattern += 1
            return "slam"
        kinds = ("charge", "shock", "charge", "slam")
        k = kinds[self.pattern % len(kinds)]
        self.pattern += 1
        return k

    def _attack_times(self, kind):
        if kind == "sweep":
            return 0.42, 0.49, 0.37, 0.0
        if kind == "slam":
            return 0.74, 0.58, 0.45, 0.0
        if kind == "shock":
            return 0.58, 0.80, 0.40, 0.0
        return 0.40, 0.67, 0.45, 0.38

    def _begin_attack(self, game, kind, dx, dy, dist):
        pass

    def _attack_done(self, game, kind, dx, dy, dist):
        pass

    def _ai(self, dt, game):
        p = game.player
        dx, dy = p.x - self.x, p.y - self.y
        dist = math.hypot(dx, dy) or 1.0
        if not self.aggro:
            in_arena = (game.world.zone_at(p.x, p.y) == self.arena_zone)
            if self.requires_interact:
                # Final Boss only wakes via pressing E at the altar (or direct strike inside arena)
                self.moving = False
                return
            if in_arena and dist <= self.aggro_range:
                self.awaken(game)
            else:
                self.moving = False
                return
        else:
            # If player leaves the boss zone completely, reset cleanly
            if game.world.zone_at(p.x, p.y) != self.arena_zone and dist > 480.0:
                self.reset_boss(game)
                return
        self._boss_tick(dt, game)
        self.action = 0
        if self.invuln_t > 0.0:
            self.moving = False
            return
        if self.state == ST_ALERT:
            self.facing = _dir_from(dx, dy)
            if self.state_t >= 0.7:
                self._set_state(ST_CHASE)
            return
        if self.state == ST_ATTACK:
            self.action = 1
            self._attack_update(dt, game, dx, dy, dist)
            return
        if self.state == ST_RECOVER:
            if self.state_t >= self.attack_rec:
                self._set_state(ST_CHASE)
            return
        self.facing = _dir_from(dx, dy)
        self.atk_cd_t = max(0.0, self.atk_cd_t - dt)
        if self.atk_cd_t <= 0.0 and dist <= 560.0:
            kind = self._pick_attack(dist)
            self.attack_kind = kind
            self.attack_wind, self.attack_cd, self.attack_rec, self.attack_extra = self._attack_times(kind)
            self._set_state(ST_ATTACK)
            self.hit_done = False
            self.charge_hit = False
            self.action = 1
            self._atk_dx, self._atk_dy = dx / dist, dy / dist
            self._begin_attack(game, kind, dx, dy, dist)
            return
        if dist > 70.0:
            self._chase(dt, game, self.speed * self._speed_scale(), stop_dist=64.0)

    def _attack_update(self, dt, game, dx, dy, dist):
        k = self.attack_kind
        st = self.state_t
        if k == "charge":
            if st >= self.attack_wind:
                if st < self.attack_wind + 0.42:
                    self._move(game, self._atk_dx * self.speed * 5.4 * dt, self._atk_dy * self.speed * 5.4 * dt)
                    self.moving = True
                    if not self.charge_hit and dist < 40.0 + self.radius:
                        self.charge_hit = True
                        game.damage_player(self.damage * self._dmg_scale(), self.x, self.y, kind="charge")
                    game.burst(self.x, self.y - 16.0, 1, self._boss_color(), speed=30.0, life=0.32, glow=True)
                if st >= self.attack_wind + 0.42 and not self.hit_done:
                    self.hit_done = True
                    self._attack_done(game, k, dx, dy, dist)
        else:
            if st < self.attack_wind:
                self.facing = _dir_from(dx, dy)
                if dist > 1.0:
                    self._atk_dx, self._atk_dy = dx / dist, dy / dist
            self._attack_done(game, k, dx, dy, dist)
            if st >= self.attack_wind and not self.hit_done:
                self.hit_done = True
                self._do_strike(game, k, dx, dy, dist)
        if st >= self.attack_wind + self.attack_extra + self.attack_rec:
            self.atk_cd_t = self.attack_cd * self._cd_scale()
            self.action = 0
            self._set_state(ST_CHASE)

    def _hit_player_arc(self, game, half_angle, reach, kind):
        p = game.player
        dx, dy = p.x - self.x, p.y - self.y
        dist = math.hypot(dx, dy) or 1.0
        if dist > reach:
            return False
        ang = math.atan2(dy, dx)
        aim = math.atan2(self._atk_dy, self._atk_dx)
        if abs(_ang_diff(ang, aim)) <= half_angle:
            game.damage_player(self.damage * self._dmg_scale(), self.x, self.y, kind=kind)
            return True
        return False

    def _do_strike(self, game, k, dx, dy, dist):
        col = self._boss_color()
        if k == "sweep":
            ang = math.atan2(self._atk_dy, self._atk_dx)
            game.add_slash(self.x + self._atk_dx * 26.0, self.y - 16.0 + self._atk_dy * 26.0, ang, 86, col,
                           0.22, follow=self, span=150, width=11)
            game.sfx("enemy_slash", self.x, self.y, 1.0)
            game.shake(4.0)
            self._hit_player_arc(game, 1.35, 94.0, "melee")
        elif k == "slam":
            game.add_ring(self.x, self.y - 4.0, 90, col, 0.36, 7)
            game.burst(self.x, self.y - 18.0, 24, col, speed=230.0, life=0.45, size=3, grav=220.0)
            game.shake(9.0)
            game.sfx("slam", self.x, self.y, 1.0)
            if math.hypot(game.player.x - self.x, game.player.y - self.y) <= 96.0:
                game.damage_player(self.damage * self._dmg_scale(), self.x, self.y, kind="slam")
        elif k == "shock":
            n = 16 if self.enraged else 12
            for i in range(n):
                a = math.tau * i / n + random.random() * 0.08
                game.spawn_projectile("boss_shock", self.x + math.cos(a) * 20.0, self.y - 16.0 + math.sin(a) * 20.0,
                                      math.cos(a) * (235.0 if self.enraged else 205.0),
                                      math.sin(a) * (235.0 if self.enraged else 205.0),
                                      self.damage * 0.75 * self._dmg_scale(), "enemy", radius=8.0, life=2.6)
            game.add_ring(self.x, self.y - 10.0, 54, col, 0.34, 5)
            game.shake(5.0)
            game.sfx("boss_shock", self.x, self.y, 0.9)

    def _speed_scale(self):
        return 1.16 if self.enraged else 1.0

    def _cd_scale(self):
        return 0.74 if self.enraged else 1.0

    def _dmg_scale(self):
        return 1.15 if self.enraged else 1.0


class HollowKing(Warden):
    def _setup(self):
        super()._setup()
        self.max_hp = 1150.0
        self.speed = 74.0      # +8.8% chase speed
        self.damage = 27.6     # +15% base dmg
        self.aggro_range = 200.0
        self.sealed = True
        self.requires_interact = True
        self.arena_zone = Z_SANCTUARY
        self.xp = 600
        self.gold_min = 150
        self.gold_max = 220
        self.radius = 25.0
        self.boss_title = "Vael, the Hollow King"
        self.relic_guard = None
        self.phase = 1

    def _boss_color(self):
        return (255, 120, 130) if self.phase < 2 else (204, 140, 255)

    def _boss_tick(self, dt, game):
        if self.phase == 1 and self.hp <= self.max_hp * 0.5 and self.hp > 0.0:
            self.phase = 2
            self.enraged = True
            self.aggro = True
            self.path = None
            self.invuln_t = 0.95
            self.cast_left = 0
            self._set_state(ST_RECOVER)
            self.attack_rec = 0.35
            self.action = 0
            game.notify("Vael: \"Then let the crown shatter with us both!\"", (230, 160, 255))
            game.sfx("boss_roar", self.x, self.y, 1.0)
            game.shake(12.0)
            game.hitstop(0.12)
            game.slowmo(0.6, 0.45)
            game.add_ring(self.x, self.y - 16.0, 180, self._boss_color(), 0.6, 9)
            game.add_ring(self.x, self.y - 16.0, 110, (255, 235, 245), 0.45, 5)
            game.burst(self.x, self.y - 22.0, 40, self._boss_color(), speed=300.0, life=0.7, size=3, glow=True)
        if self.enraged and self.phase >= 2 and random.random() < dt * 14.0:
            a = random.random() * math.tau
            r = self.radius * 0.7
            game.burst(self.x + math.cos(a) * r, self.y - 18.0 + math.sin(a) * r * 0.5, 1, self._boss_color(),
                       speed=26.0, life=0.5, size=3, glow=True)

    def _pick_attack(self, dist):
        i = self.pattern
        self.pattern += 1
        if self.phase >= 2:
            if dist <= 95.0 and i % 4 == 0:
                return "sweep"
            if i % 5 == 2:
                return "blink_slam"
            pool = ("orb_fan", "shock", "spiral", "orb_fan", "spiral", "slam")
            return pool[i % len(pool)]
        if dist <= 85.0:
            return "sweep" if i % 3 != 1 else "slam"
        if dist <= 130.0:
            return "slam" if i % 2 == 0 else "sweep"
        pool = ("orb_fan", "shock", "orb_fan", "slam")
        return pool[i % len(pool)]

    def _attack_times(self, kind):
        if kind == "sweep":
            return 0.41, 0.45, 0.36, 0.0
        if kind == "slam":
            return 0.72, 0.53, 0.45, 0.0
        if kind == "shock":
            return 0.56, 0.76, 0.40, 0.0
        if kind == "orb_fan":
            return 0.51, 0.62, 0.29, 0.0
        if kind == "spiral":
            return 0.41, 0.85, 0.40, 0.45
        return 0.46, 0.67, 0.40, 0.0

    def _begin_attack(self, game, kind, dx, dy, dist):
        self.cast_left = 0
        if kind == "spiral":
            self.cast_left = 3
            self.cast_t = 0.42
            self.cast_step = 12 if self.phase >= 2 else 10
            self.cast_ang = random.random() * math.tau
        elif kind == "blink_slam":
            self._blink_near(game)

    def _blink_near(self, game):
        p = game.player
        base = math.atan2(self.y - p.y, self.x - p.x)
        for off in (0.0, 0.9, -0.9, 1.8, -1.8, 2.6, -2.6, math.pi):
            a = base + off
            tx = p.x + math.cos(a) * 74.0
            ty = p.y + math.sin(a) * 74.0
            rect = pygame.Rect(int(tx - 9), int(ty - 10), 18, 10)
            if game.world.rect_collides(rect) or game.world.tile_at_px(tx, ty) in BLOCK_TILES:
                continue
            game.burst(self.x, self.y - 16.0, 18, (190, 130, 255), speed=180.0, life=0.4, glow=True)
            game.add_ring(self.x, self.y - 12.0, 46, (190, 130, 255), 0.3, 4)
            self.x, self.y = tx, ty
            ax, ay = p.x - tx, p.y - ty
            d = math.hypot(ax, ay) or 1.0
            self._atk_dx, self._atk_dy = ax / d, ay / d
            game.sfx("blink", self.x, self.y, 0.8)
            game.add_ring(self.x, self.y - 12.0, 40, (190, 130, 255), 0.3, 4)
            return

    def _attack_done(self, game, kind, dx, dy, dist):
        if kind != "spiral":
            return
        st = self.state_t
        while self.cast_left > 0 and st >= self.cast_t:
            self.cast_left -= 1
            self.cast_t += 0.2
            n = self.cast_step
            for i in range(n):
                a = self.cast_ang + math.tau * i / n
                game.spawn_projectile("boss_orb", self.x + math.cos(a) * 20.0, self.y - 18.0 + math.sin(a) * 20.0,
                                      math.cos(a) * 175.0, math.sin(a) * 175.0, self.damage * 0.7 * self._dmg_scale(),
                                      "enemy", radius=8.0, life=3.4)
            self.cast_ang += 0.26
            game.sfx("boss_shock", self.x, self.y, 0.6)
            game.add_ring(self.x, self.y - 18.0, 42, self._boss_color(), 0.22, 4)

    def _do_strike(self, game, k, dx, dy, dist):
        col = self._boss_color()
        g = 1.0 if self.phase < 2 else 1.15
        if k == "sweep":
            ang = math.atan2(self._atk_dy, self._atk_dx)
            game.add_slash(self.x + self._atk_dx * 28.0, self.y - 18.0 + self._atk_dy * 28.0, ang, 96, col, 0.24,
                           follow=self, span=160, width=13)
            game.sfx("enemy_slash", self.x, self.y, 1.0)
            game.shake(5.0)
            self._hit_player_arc(game, 1.45, 106.0, "melee")
        elif k in ("slam", "blink_slam"):
            rad = 100.0 if k == "blink_slam" else 112.0
            game.add_ring(self.x, self.y - 4.0, rad, col, 0.38, 8)
            game.add_ring(self.x, self.y - 4.0, int(rad * 0.6), (255, 232, 240), 0.26, 4)
            game.burst(self.x, self.y - 20.0, 28, col, speed=240.0, life=0.5, size=3, grav=220.0)
            game.shake(10.0)
            game.sfx("slam", self.x, self.y, 1.0)
            if math.hypot(game.player.x - self.x, game.player.y - self.y) <= rad + 8.0:
                game.damage_player(self.damage * self._dmg_scale(), self.x, self.y, kind="slam")
            n = 8 if self.phase >= 2 else 5
            for i in range(n):
                a = random.random() * math.tau
                game.spawn_projectile("shard", self.x + math.cos(a) * 18.0, self.y - 14.0 + math.sin(a) * 18.0,
                                      math.cos(a) * 210.0, math.sin(a) * 210.0, self.damage * 0.55 * self._dmg_scale(),
                                      "enemy", radius=6.0, life=1.8)
        elif k == "shock":
            n = 18 if self.phase >= 2 else 14
            spd = 218.0 if self.phase >= 2 else 192.0
            for i in range(n):
                a = math.tau * i / n + random.random() * 0.06
                game.spawn_projectile("boss_shock", self.x + math.cos(a) * 22.0, self.y - 16.0 + math.sin(a) * 22.0,
                                      math.cos(a) * spd, math.sin(a) * spd, self.damage * 0.72 * self._dmg_scale(),
                                      "enemy", radius=8.0, life=2.8)
            game.add_ring(self.x, self.y - 10.0, 60, col, 0.34, 5)
            game.shake(6.0)
            game.sfx("boss_shock", self.x, self.y, 0.9)
        elif k == "orb_fan":
            ang = math.atan2(dy, dx)
            n = 7 if self.phase >= 2 else 5
            for i in range(n):
                a = ang + (i - (n - 1) * 0.5) * 0.2
                p = game.spawn_projectile("boss_orb", self.x + math.cos(a) * 16.0, self.y - 18.0 + math.sin(a) * 16.0,
                                          math.cos(a) * 255.0, math.sin(a) * 255.0, self.damage * 0.8 * g,
                                          "enemy", radius=8.0, life=3.2, homing=0.24)
                if p is not None:
                    p.knockback = 90.0
            game.burst(self.x, self.y - 18.0, 12, col, speed=120.0, life=0.35, glow=True)
            game.sfx("enemy_cast", self.x, self.y, 1.0)

    def _speed_scale(self):
        return 1.22 if self.phase >= 2 else 1.0

    def _cd_scale(self):
        return 0.72 if self.phase >= 2 else 1.0

    def _dmg_scale(self):
        return 1.18 if self.phase >= 2 else 1.0




class ChampionGundyr(Warden):
    """Maniac Mode Final Boss — Champion Gundyr, The Unbroken Judge."""

    def _setup(self):
        super()._setup()
        self.max_hp = 1200.0
        self.speed = 78.0
        self.damage = 28.0
        self.aggro_range = 210.0
        self.sealed = True
        self.requires_interact = True
        self.arena_zone = Z_SANCTUARY
        self.xp = 680
        self.gold_min = 180
        self.gold_max = 260
        self.radius = 26.0
        self.boss_title = "Champion Gundyr"
        self.boss_subtitle = "The Unbroken Judge"
        self.relic_guard = None
        self.phase = 1
        self._combo_left = 0
        self._z_height = 0.0
        self._weapon_angle = -0.45
        self._vis_state = "idle"
        self._vis_tilt = 0.0
        self._telegraph_frac = 0.0
        self._telegraph_kind = ""
        self._leap_start = (self.x, self.y)
        self._leap_target = (self.x, self.y)
        self._charge_hit = False
        self._death_t = 0.0
        self._pose_u = 0.0
        self._grab_stage = 0
        self._grab_caught = False
        self._halberd_stage = 0

    def reset_boss(self, game=None):
        super().reset_boss(game)
        self.phase = 1
        self._combo_left = 0
        self._z_height = 0.0
        self._weapon_angle = -0.45
        self._vis_state = "idle"
        self._vis_tilt = 0.0
        self._telegraph_frac = 0.0
        self._telegraph_kind = ""
        self._pose_u = 0.0
        self._grab_stage = 0
        self._grab_caught = False
        self._halberd_stage = 0

    def _boss_color(self):
        return (240, 148, 72) if self.phase < 2 else (255, 86, 36)

    def _phase_speed(self):
        return 1.22 if self.phase >= 2 else 1.0

    def _boss_tick(self, dt, game):
        if self.phase == 1 and self.hp <= self.max_hp * 0.5 and self.hp > 0.0:
            self.phase = 2
            self.enraged = True
            self.aggro = True
            self.path = None
            self.invuln_t = 0.85
            self._combo_left = 0
            self._set_state(ST_RECOVER)
            self.attack_rec = 0.35
            self.action = 0
            game.notify('Champion Gundyr: "Rise, Ashen One... let the Judge test your steel!"', (255, 130, 68))
            game.sfx("boss_roar", self.x, self.y, 1.0)
            game.shake(12.0)
            game.hitstop(0.11)
            game.slowmo(0.55, 0.4)
            game.add_ring(self.x, self.y - 16.0, 185, (255, 96, 36), 0.6, 9)
            game.add_ring(self.x, self.y - 16.0, 110, (255, 224, 150), 0.42, 5)
            game.burst(self.x, self.y - 24.0, 42, (255, 108, 42), speed=290.0, life=0.68, size=3, glow=True)
        # Warm ember motes in Phase 2
        if self.phase >= 2 and random.random() < dt * 16.0:
            a = random.random() * math.tau
            r = self.radius * 0.8
            game.burst(self.x + math.cos(a) * r, self.y - 22.0 + math.sin(a) * r * 0.5, 1,
                       (255, 104, 38), speed=28.0, life=0.45, size=2, glow=True)

    def _is_player_behind(self, game):
        p = game.player
        if p is None:
            return False
        dx, dy = p.x - self.x, p.y - self.y
        if math.hypot(dx, dy) > 84.0:
            return False
        if self.facing == DIR_RIGHT:
            return dx < -10.0
        if self.facing == DIR_LEFT:
            return dx > 10.0
        if self.facing == DIR_DOWN:
            return dy < -10.0
        return dy > 10.0

    def _pick_attack_with_game(self, dist, game):
        i = self.pattern
        self.pattern += 1
        # Close-range / rear counters: Shoulder Bash & Roundhouse Kick
        if self._is_player_behind(game) and i % 2 == 0:
            return "roundhouse_kick"
        if dist <= 62.0 and i % 3 == 1:
            return "shoulder_bash" if self.phase < 2 or i % 2 == 0 else "roundhouse_kick"
        if dist <= 112.0:
            pool = ("halberd_cleave", "grab_impale_throw", "overhead_slam", "shoulder_bash")
            return pool[i % len(pool)]
        if dist <= 195.0:
            pool = ("halberd_cleave", "grab_impale_throw", "leap_slam", "champion_charge")
            return pool[i % len(pool)]
        pool = ("champion_charge", "leap_slam", "champion_charge", "overhead_slam")
        return pool[i % len(pool)]

    def _pick_attack(self, dist):
        i = self.pattern
        self.pattern += 1
        if dist <= 62.0:
            return "shoulder_bash" if i % 2 == 0 else "roundhouse_kick"
        if dist <= 112.0:
            return "halberd_cleave" if i % 2 == 0 else "overhead_slam"
        return "champion_charge" if i % 2 == 0 else "leap_slam"

    def _attack_times(self, kind):
        sp = self._phase_speed()
        if kind == "halberd_cleave":
            return 0.42 / sp, 0.52 / sp, 0.46, 0.96 / sp
        if kind == "grab_impale_throw":
            return 0.46 / sp, 0.68 / sp, 0.58, 1.56 / sp
        if kind == "overhead_slam":
            return 0.62 / sp, 0.58 / sp, 0.40, 0.14
        if kind == "shoulder_bash":
            return 0.28 / sp, 0.42 / sp, 0.32, 0.18
        if kind == "roundhouse_kick":
            return 0.24 / sp, 0.44 / sp, 0.36, 0.16
        if kind == "champion_charge":
            return 0.48 / sp, 0.66 / sp, 0.42, 0.48
        if kind == "leap_slam":
            return 0.34 / sp, 0.72 / sp, 0.46, 0.52
        return 0.46 / sp, 0.56 / sp, 0.36, 0.14

    def _ai(self, dt, game):
        p = game.player
        dx, dy = p.x - self.x, p.y - self.y
        dist = math.hypot(dx, dy) or 1.0
        if not self.aggro:
            in_arena = (game.world.zone_at(p.x, p.y) == self.arena_zone)
            if self.requires_interact:
                self.moving = False
                self._vis_state = "idle"
                return
            if in_arena and dist <= self.aggro_range:
                self.awaken(game)
            else:
                self.moving = False
                self._vis_state = "idle"
                return
        elif game.world.zone_at(p.x, p.y) != self.arena_zone and dist > 480.0:
            self.reset_boss(game)
            return

        self._boss_tick(dt, game)
        self.action = 0
        self._telegraph_frac = 0.0
        self._telegraph_kind = ""
        self._vis_tilt = 0.0
        if self.invuln_t > 0.0:
            self.moving = False
            self._vis_state = "telegraph"
            return
        if self.state == ST_ALERT:
            self.facing = _dir_from(dx, dy)
            self._vis_state = "idle"
            if self.state_t >= 0.6:
                self._set_state(ST_CHASE)
            return
        if self.state == ST_ATTACK:
            self.action = 1
            self._attack_update(dt, game, dx, dy, dist)
            return
        if self.state == ST_RECOVER:
            self._vis_state = "idle"
            self._z_height = 0.0
            self._weapon_angle = -0.35 if self.facing != DIR_LEFT else 3.49
            if self.state_t >= self.attack_rec:
                self._set_state(ST_CHASE)
            return

        self.facing = _dir_from(dx, dy)
        self.atk_cd_t = max(0.0, self.atk_cd_t - dt)
        if self.atk_cd_t <= 0.0 and dist <= 560.0:
            kind = self._pick_attack_with_game(dist, game)
            self._start_attack(game, kind, dx, dy, dist, chain_left=(1 if self.phase >= 2 and kind in ("halberd_cleave", "shoulder_bash", "champion_charge") else 0))
            return
        if dist > 68.0:
            self._chase(dt, game, self.speed * self._speed_scale(), stop_dist=60.0)
            self._vis_state = "run" if self.phase >= 2 else "walk"
            self._weapon_angle = (-0.55 if self.facing != DIR_LEFT else 3.69) + math.sin(self.anim_t * 1.4) * 0.12
        else:
            self._vis_state = "idle"

    def _start_attack(self, game, kind, dx, dy, dist, chain_left=0):
        self.attack_kind = kind
        self.attack_wind, self.attack_cd, self.attack_rec, self.attack_extra = self._attack_times(kind)
        self._set_state(ST_ATTACK)
        self.hit_done = False
        self._charge_hit = False
        self._pose_u = 0.0
        self._grab_stage = 0
        self._grab_caught = False
        self._halberd_stage = 0
        self._combo_left = chain_left
        self.action = 1
        d = max(1.0, dist)
        self._atk_dx, self._atk_dy = dx / d, dy / d
        self.facing = _dir_from(dx, dy)
        self._leap_start = (self.x, self.y)
        self._leap_target = (game.player.x, game.player.y)
        if kind == "leap_slam":
            game.sfx("alert", self.x, self.y, 0.7)
        elif kind == "champion_charge":
            game.sfx("boss_roar", self.x, self.y, 0.45)

    def _attack_update(self, dt, game, dx, dy, dist):
        k = self.attack_kind
        st = self.state_t
        total_dur = max(0.08, self.attack_wind + self.attack_extra + self.attack_rec)
        self._pose_u = max(0.0, min(1.0, st / total_dur))
        col = self._boss_color()
        base_ang = math.atan2(self._atk_dy, self._atk_dx)
        fr = (self._atk_dx >= 0.0)

        if st < self.attack_wind:
            # Telegraph windup phase
            self._telegraph_frac = max(0.05, min(1.0, st / max(0.05, self.attack_wind)))
            self._telegraph_kind = k
            self._vis_state = "telegraph"
            if dist > 1.0 and k != "roundhouse_kick":
                self._atk_dx, self._atk_dy = dx / dist, dy / dist
                self.facing = _dir_from(dx, dy)
            if k == "halberd_cleave":
                self._weapon_angle = base_ang - (1.9 if fr else -1.9) * self._telegraph_frac
                self._vis_tilt = -8.0 * self._telegraph_frac
            elif k == "overhead_slam":
                self._weapon_angle = -math.pi * 0.5 - (0.35 if fr else -0.35)
                self._vis_tilt = -6.0 * self._telegraph_frac
            elif k == "shoulder_bash":
                self._vis_tilt = -12.0 * self._telegraph_frac
            elif k == "roundhouse_kick":
                self._vis_tilt = 10.0 * self._telegraph_frac
            elif k == "champion_charge":
                self._weapon_angle = base_ang + (0.05 if fr else -0.05)
                self._vis_tilt = 10.0 * self._telegraph_frac
            elif k == "grab_impale_throw":
                self._weapon_angle = base_ang
                self._vis_tilt = -10.0 * self._telegraph_frac
            elif k == "leap_slam":
                self._weapon_angle = -math.pi * 0.55
                self._leap_target = (game.player.x, game.player.y)
            return

        # Active attack phase
        act_t = st - self.attack_wind
        if k == "halberd_cleave":
            self._vis_state = "attack"
            u = self._pose_u
            # DS3 3-hit Halberd Combo: 1) Diagonal Slash -> 2) Thrust Lunge -> 3) Reverse Pull-Back
            if self._halberd_stage == 0 and u >= 0.24:
                self._halberd_stage = 1
                self._move(game, self._atk_dx * 26.0, self._atk_dy * 26.0)
                game.add_slash(self.x + self._atk_dx * 32.0, self.y - 22.0 + self._atk_dy * 24.0, base_ang,
                               112, col, 0.22, follow=self, span=165, width=14 if self.phase < 2 else 17)
                game.sfx("enemy_slash", self.x, self.y, 1.0)
                game.shake(6.5 if self.phase < 2 else 8.5)
                self._hit_player_arc(game, 1.48, 118.0, "melee")
            elif self._halberd_stage == 1 and u >= 0.49:
                self._halberd_stage = 2
                self._move(game, self._atk_dx * 42.0, self._atk_dy * 42.0)
                game.add_slash(self.x + self._atk_dx * 54.0, self.y - 24.0 + self._atk_dy * 28.0, base_ang,
                               128, (255, 196, 128) if self.phase >= 2 else col, 0.18, follow=self, span=62, width=13)
                game.sfx("enemy_slash", self.x, self.y, 1.0)
                game.shake(7.5)
                self._hit_player_arc(game, 0.65, 134.0, "melee")
            elif self._halberd_stage == 2 and u >= 0.68:
                self._halberd_stage = 3
                game.add_slash(self.x - self._atk_dx * 16.0, self.y - 22.0, base_ang + math.pi,
                               118, col, 0.22, follow=self, span=185, width=14 if self.phase < 2 else 16)
                game.sfx("enemy_slash", self.x, self.y, 0.95)
                game.shake(6.5)
                self._hit_player_arc(game, 2.2, 122.0, "melee")
        elif k == "grab_impale_throw":
            self._vis_state = "attack"
            u = self._pose_u
            p = game.player
            if u < 0.26:
                self._move(game, self._atk_dx * self.speed * 4.8 * dt, self._atk_dy * self.speed * 4.8 * dt)
                self.moving = True
            if self._grab_stage == 0 and u >= 0.25:
                self._grab_stage = 1
                self.hit_done = True
                game.sfx("enemy_slash", self.x, self.y, 1.0)
                if p is not None and math.hypot(p.x - (self.x + self._atk_dx * 48.0), p.y - (self.y + self._atk_dy * 32.0)) <= 64.0:
                    self._grab_caught = True
                    game.damage_player(self.damage * 0.72 * self._dmg_scale(), self.x, self.y, kind="melee")
                    game.hitstop(0.11)
                    game.shake(11.0)
                    game.sfx("slam", p.x, p.y, 0.95)
                    game.burst(p.x, p.y - 24.0, 22, (220, 42, 36), speed=210.0, life=0.42, size=3, glow=True)
                    if hasattr(p, "stun_t"):
                        p.stun_t = max(getattr(p, "stun_t", 0.0), 0.95)
            # Keep skewered player locked to halberd tip during Lift & Hold
            if self._grab_caught and p is not None and 0.25 <= u < 0.66:
                lift = math.sin(max(0.0, min(1.0, (u - 0.28) / 0.32)) * math.pi * 0.5) * 62.0
                p.x = self.x + self._atk_dx * (56.0 - lift * 0.45)
                p.y = self.y + self._atk_dy * 24.0 - lift * 0.65
                if hasattr(p, "stun_t"):
                    p.stun_t = max(getattr(p, "stun_t", 0.0), 0.45)
            # Beat 4: Violent Throw -> Bounce & STUN!
            if self._grab_stage == 1 and u >= 0.66:
                self._grab_stage = 2
                if self._grab_caught and p is not None:
                    self._grab_caught = False
                    tx = p.x + self._atk_dx * 128.0
                    ty = p.y + self._atk_dy * 76.0
                    p.x, p.y = tx, ty
                    game.damage_player(self.damage * 0.92 * self._dmg_scale(), self.x, self.y, kind="slam")
                    if hasattr(p, "stun_t"):
                        p.stun_t = max(getattr(p, "stun_t", 0.0), 1.65)
                    game.add_ring(tx, ty - 6.0, 82, col, 0.36, 7)
                    game.burst(tx, ty - 10.0, 26, (220, 185, 145), speed=240.0, life=0.45, size=3, grav=220.0)
                    game.shake(12.5)
                    game.sfx("slam", tx, ty, 1.0)

        elif k == "overhead_slam":
            self._vis_state = "attack"
            self._weapon_angle = base_ang + 0.15
            self._vis_tilt = 12.0
            if not self.hit_done:
                self.hit_done = True
                ix = self.x + self._atk_dx * 62.0
                iy = self.y + self._atk_dy * 46.0
                game.add_ring(ix, iy - 6.0, 74, col, 0.34, 7)
                game.add_ring(ix, iy - 6.0, 44, (255, 232, 180), 0.24, 4)
                game.burst(ix, iy - 10.0, 26, col, speed=230.0, life=0.46, size=3, grav=220.0)
                game.sfx("slam", ix, iy, 1.0)
                game.shake(10.0)
                if math.hypot(game.player.x - ix, game.player.y - iy) <= 78.0:
                    game.damage_player(self.damage * 1.18 * self._dmg_scale(), self.x, self.y, kind="slam")

        elif k == "shoulder_bash":
            self._vis_state = "attack"
            self._vis_tilt = 16.0
            if act_t < self.attack_extra:
                self._move(game, self._atk_dx * self.speed * 4.4 * dt, self._atk_dy * self.speed * 4.4 * dt)
                self.moving = True
                if not self._charge_hit and dist < 44.0 + self.radius:
                    self._charge_hit = True
                    game.damage_player(self.damage * 0.85 * self._dmg_scale(), self.x, self.y, kind="charge")
                    game.burst(self.x + self._atk_dx * 24.0, self.y - 26.0, 14, col, speed=180.0, life=0.3, glow=True)
                    game.shake(7.0)
                    game.sfx("slam", self.x, self.y, 0.75)

        elif k == "roundhouse_kick":
            self._vis_state = "kick"
            self._vis_tilt = -8.0
            if not self.hit_done:
                self.hit_done = True
                kick_ang = math.atan2(game.player.y - self.y, game.player.x - self.x)
                game.add_slash(self.x, self.y - 14.0, kick_ang, 74, (238, 200, 148), 0.18, follow=self, span=190, width=10)
                game.burst(self.x, self.y - 6.0, 14, (196, 178, 152), speed=170.0, life=0.32, grav=140.0)
                game.sfx("enemy_slash", self.x, self.y, 0.85)
                game.shake(5.5)
                if math.hypot(game.player.x - self.x, game.player.y - self.y) <= 84.0:
                    game.damage_player(self.damage * 0.9 * self._dmg_scale(), self.x, self.y, kind="melee")

        elif k == "champion_charge":
            self._vis_state = "run"
            self._weapon_angle = base_ang
            self._vis_tilt = 15.0
            if act_t < self.attack_extra:
                self._move(game, self._atk_dx * self.speed * 5.8 * dt, self._atk_dy * self.speed * 5.8 * dt)
                self.moving = True
                # Dust & sparks along charge path
                if random.random() < dt * 32.0:
                    game.burst(self.x, self.y - 4.0, 2, (212, 168, 118), speed=90.0, life=0.35, size=2)
                    game.burst(self.x + self._atk_dx * 34.0, self.y - 24.0, 1, col, speed=150.0, life=0.25, size=2, glow=True)
                if not self._charge_hit and dist < 50.0 + self.radius:
                    self._charge_hit = True
                    game.damage_player(self.damage * 1.15 * self._dmg_scale(), self.x, self.y, kind="charge")
                    game.shake(9.0)
                    game.sfx("slam", self.x, self.y, 0.9)
            elif not self.hit_done:
                self.hit_done = True
                game.add_slash(self.x + self._atk_dx * 36.0, self.y - 24.0, base_ang, 94, col, 0.2, follow=self, span=90, width=12)

        elif k == "leap_slam":
            if act_t < self.attack_extra:
                u = act_t / max(0.08, self.attack_extra)
                self._vis_state = "leap"
                self._z_height = math.sin(u * math.pi) * 116.0
                self._weapon_angle = -math.pi * 0.6 + u * 2.2
                # Smooth bounded leap toward target
                tx = self._leap_start[0] + (self._leap_target[0] - self._leap_start[0]) * u
                ty = self._leap_start[1] + (self._leap_target[1] - self._leap_start[1]) * u
                self._move(game, (tx - self.x) * min(1.0, dt * 14.0), (ty - self.y) * min(1.0, dt * 14.0))
            else:
                self._z_height = 0.0
                self._vis_state = "attack"
                self._weapon_angle = base_ang + 0.2
                if not self.hit_done:
                    self.hit_done = True
                    rad = 118.0 if self.phase >= 2 else 102.0
                    game.add_ring(self.x, self.y - 4.0, rad, col, 0.42, 9)
                    game.add_ring(self.x, self.y - 4.0, int(rad * 0.58), (255, 232, 180), 0.28, 5)
                    game.burst(self.x, self.y - 16.0, 32, col, speed=260.0, life=0.52, size=3, grav=240.0)
                    game.shake(13.0)
                    game.sfx("slam", self.x, self.y, 1.0)
                    if math.hypot(game.player.x - self.x, game.player.y - self.y) <= rad + 6.0:
                        game.damage_player(self.damage * 1.25 * self._dmg_scale(), self.x, self.y, kind="slam")

        # End of attack / Phase 2 combo chain check
        if st >= self.attack_wind + self.attack_extra + self.attack_rec:
            self._z_height = 0.0
            if self._combo_left > 0 and dist <= 155.0:
                nxt = "overhead_slam" if k in ("halberd_cleave", "champion_charge") else "halberd_cleave"
                self._start_attack(game, nxt, dx, dy, dist, chain_left=self._combo_left - 1)
                return
            self.atk_cd_t = self.attack_cd * self._cd_scale()
            self.action = 0
            self._vis_state = "idle"
            self._set_state(ST_CHASE)

    def draw_custom(self, scr, cx, cy, game):
        ex, ey = self.x - cx, self.y - cy
        # Sealed arena ring before fight begins
        if self.sealed:
            rad = int(self.radius + 24)
            pulse = 0.65 + 0.35 * math.sin(game.time * 3.0)
            col = (int(235 * pulse), int(112 * pulse), int(64 * pulse))
            try:
                pygame.draw.ellipse(scr, col, pygame.Rect(int(ex - rad), int(ey - rad * 0.45), rad * 2, int(rad * 0.9)), 2)
            except Exception:
                pass
        # Ground telegraph corridor / impact preview
        if self._telegraph_frac > 0.0 and self.alive:
            ang = math.atan2(self._atk_dy, self._atk_dx)
            tcol = (255, 118, 48) if self.phase < 2 else (255, 68, 28)
            if self._telegraph_kind == "champion_charge":
                lx = ex + math.cos(ang) * 260.0
                ly = ey + math.sin(ang) * 260.0
                try:
                    pygame.draw.line(scr, tcol, (int(ex), int(ey - 4)), (int(lx), int(ly - 4)), max(2, int(10 * (1.0 - 0.35 * self._telegraph_frac))))
                except Exception:
                    pass
            elif self._telegraph_kind == "leap_slam":
                ltx, lty = self._leap_target[0] - cx, self._leap_target[1] - cy
                rad = int(96 * self._telegraph_frac + 14)
                try:
                    pygame.draw.circle(scr, tcol, (int(ltx), int(lty)), rad, 2)
                except Exception:
                    pass
            elif self._telegraph_kind == "overhead_slam":
                ix = ex + self._atk_dx * 62.0
                iy = ey + self._atk_dy * 46.0
                try:
                    pygame.draw.circle(scr, tcol, (int(ix), int(iy)), int(68 * self._telegraph_frac + 8), 2)
                except Exception:
                    pass
        state = "stagger" if self.stun_t > 0.0 else self._vis_state
        death_frac = min(1.0, self._death_t / 1.2) if not self.alive else 0.0
        if not self.alive:
            state = "death"
        facing_right = (self.facing != DIR_LEFT)
        draw_champion_gundyr(
            scr, ex, ey,
            phase=self.phase,
            state=state,
            facing_right=facing_right,
            anim_t=self.anim_t + game.time * 0.25,
            weapon_angle=self._weapon_angle,
            z_height=self._z_height,
            telegraph=self._telegraph_frac,
            flash=(self.flash > 0.0),
            tilt=self._vis_tilt,
            death_frac=death_frac,
            scale=1.0,
            attack_kind=self.attack_kind,
            pose_u=self._pose_u,
        )

    def _speed_scale(self):
        return 1.22 if self.phase >= 2 else 1.0

    def _cd_scale(self):
        return 0.78 if self.phase >= 2 else 1.0

    def _dmg_scale(self):
        return 1.18 if self.phase >= 2 else 1.0


class Artorias(Warden):
    """Mirewood Sanctuary Boss — Artorias, Abysswalker."""

    def _setup(self):
        super()._setup()
        self.max_hp = 980.0
        self.speed = 86.0
        self.damage = 25.0
        self.aggro_range = 240.0
        self.sealed = False
        self.requires_interact = False
        self.arena_zone = Z_SANCTUARY
        self.xp = 640
        self.gold_min = 170
        self.gold_max = 240
        self.radius = 24.0
        self.boss_title = "Artorias"
        self.boss_subtitle = "Abysswalker"
        self.relic_guard = None
        self.phase = 1
        self.buff_level = 0
        self._buff_thresholds = [0.60, 0.30]
        self._buff_dmg_taken = 0.0
        self._buff_active = False
        self._flip_left = 0
        self._z_height = 0.0
        self._flip_angle = 0.0
        self._weapon_angle = -0.55
        self._vis_state = "idle"
        self._vis_tilt = 0.0
        self._telegraph_frac = 0.0
        self._telegraph_kind = ""
        self._leap_start = (self.x, self.y)
        self._leap_target = (self.x, self.y)
        self._charge_hit = False
        self._death_t = 0.0
        self._pose_u = 0.0
        self._combo_hit2 = False

    def reset_boss(self, game=None):
        super().reset_boss(game)
        self.phase = 1
        self.buff_level = 0
        self._buff_thresholds = [0.60, 0.30]
        self._buff_dmg_taken = 0.0
        self._buff_active = False
        self._flip_left = 0
        self._z_height = 0.0
        self._flip_angle = 0.0
        self._weapon_angle = -0.55
        self._vis_state = "idle"
        self._vis_tilt = 0.0
        self._telegraph_frac = 0.0
        self._telegraph_kind = ""
        self._pose_u = 0.0
        self._combo_hit2 = False

    def _boss_color(self):
        return (148, 86, 224) if self.buff_level == 0 else (196, 86, 255)

    def take_damage(self, amount, game, crit=False, kb=(0, 0), source="melee"):
        res = super().take_damage(amount, game, crit=crit, kb=kb, source=source)
        # Track damage during Abyssal Buff channel — enough burst interrupts & staggers!
        if self._buff_active and self.alive:
            self._buff_dmg_taken += float(amount)
            if self._buff_dmg_taken >= self.max_hp * 0.12:
                self._buff_active = False
                self._buff_dmg_taken = 0.0
                self.stun_t = 1.6
                if self.poise_max > 0.0:
                    self.poise = self.poise_max
                    self.stagger_immunity_t = self.stagger_immunity_dur
                    self.poise_delay_t = 0.0
                self.action = 0
                self._vis_state = "stagger"
                self._set_state(ST_STUN)
                game.notify("Artorias' Abyssal channel is shattered!", (220, 180, 255))
                game.sfx("slam", self.x, self.y, 1.0)
                game.shake(11.0)
                game.hitstop(0.10)
                game.add_ring(self.x, self.y - 18.0, 130, (235, 220, 255), 0.4, 6)
                game.burst(self.x, self.y - 24.0, 32, (168, 92, 255), speed=260.0, life=0.55, size=3, glow=True)
        return res

    def _boss_tick(self, dt, game):
        # Trigger Abyssal Buff at ~60% and ~30% HP
        if self._buff_thresholds and not self._buff_active and self.stun_t <= 0.0 and self.hp > 0.0:
            if self.hp <= self.max_hp * self._buff_thresholds[0]:
                self._buff_thresholds.pop(0)
                self._start_abyss_buff(game)
                return
        # Ambient Abyssal purple-black smoke wisps around Artorias
        rate = 10.0 if self.buff_level == 0 else 22.0
        if random.random() < dt * rate:
            a = random.random() * math.tau
            r = self.radius * 0.9
            col = (44, 18, 72) if random.random() < 0.45 else self._boss_color()
            game.burst(self.x + math.cos(a) * r, self.y - 20.0 + math.sin(a) * r * 0.5, 1,
                       col, speed=26.0, life=0.5, size=3, glow=(col != (44, 18, 72)))

    def _start_abyss_buff(self, game):
        # Leap slightly backward to channel 2.0s Abyssal Buff
        p = game.player
        if p is not None:
            bx, by = self.x - p.x, self.y - p.y
            bd = math.hypot(bx, by) or 1.0
            self._move(game, bx / bd * 64.0, by / bd * 64.0)
        self._buff_active = True
        self._buff_dmg_taken = 0.0
        self.attack_kind = "abyss_buff"
        self.attack_wind = 2.0
        self.attack_extra = 0.25
        self.attack_rec = 0.30
        self.attack_cd = 0.45
        self._set_state(ST_ATTACK)
        self.hit_done = False
        self._vis_state = "buff"
        self._z_height = 0.0
        self._flip_angle = 0.0
        game.notify("Artorias gathers the Abyss! Strike hard to break his focus!", (206, 138, 255))
        game.sfx("boss_roar", self.x, self.y, 1.0)
        game.shake(7.0)
        game.add_ring(self.x, self.y - 16.0, 96, (132, 56, 214), 0.55, 6)

    def _pick_attack(self, dist):
        i = self.pattern
        self.pattern += 1
        if dist <= 105.0:
            pool = ("onehand_combo", "spinning_cleave", "flip_slam", "sludge_throw")
            return pool[i % len(pool)]
        if dist <= 220.0:
            pool = ("flip_slam", "onehand_combo", "abyss_lunge", "spinning_cleave")
            return pool[i % len(pool)]
        pool = ("abyss_lunge", "flip_slam", "abyss_lunge", "sludge_throw")
        return pool[i % len(pool)]

    def _attack_times(self, kind):
        sp = 1.15 if self.buff_level >= 1 else 1.0
        if kind == "flip_slam":
            return 0.24 / sp, 0.54 / sp, 0.30, 0.46 / sp
        if kind == "abyss_lunge":
            return 0.42 / sp, 0.58 / sp, 0.36, 0.34
        if kind == "onehand_combo":
            return 0.34 / sp, 0.50 / sp, 0.38, 0.72 / sp
        if kind == "spinning_cleave":
            return 0.38 / sp, 0.52 / sp, 0.34, 0.22
        if kind == "sludge_throw":
            return 0.34 / sp, 0.50 / sp, 0.32, 0.14
        return 0.40 / sp, 0.54 / sp, 0.34, 0.20

    def _ai(self, dt, game):
        p = game.player
        dx, dy = p.x - self.x, p.y - self.y
        dist = math.hypot(dx, dy) or 1.0
        if not self.aggro:
            in_arena = (game.world.zone_at(p.x, p.y) == self.arena_zone)
            if in_arena and dist <= self.aggro_range:
                self.awaken(game)
            else:
                self.moving = False
                self._vis_state = "idle"
                return
        elif game.world.zone_at(p.x, p.y) != self.arena_zone and dist > 480.0:
            self.reset_boss(game)
            return

        self._boss_tick(dt, game)
        self.action = 0
        self._telegraph_frac = 0.0
        self._telegraph_kind = ""
        self._vis_tilt = 0.0
        if self.state == ST_ALERT:
            self.facing = _dir_from(dx, dy)
            self._vis_state = "idle"
            if self.state_t >= 0.55:
                self._set_state(ST_CHASE)
            return
        if self.state == ST_ATTACK:
            self.action = 1
            self._attack_update(dt, game, dx, dy, dist)
            return
        if self.state == ST_RECOVER:
            self._vis_state = "idle"
            self._z_height = 0.0
            self._flip_angle = 0.0
            if self.state_t >= self.attack_rec:
                self._set_state(ST_CHASE)
            return

        self.facing = _dir_from(dx, dy)
        self.atk_cd_t = max(0.0, self.atk_cd_t - dt)
        if self.atk_cd_t <= 0.0 and dist <= 560.0:
            kind = self._pick_attack(dist)
            flips = (2 if self.buff_level >= 1 else 1) if kind == "flip_slam" else 0
            self._start_attack(game, kind, dx, dy, dist, flip_left=flips)
            return
        if dist > 72.0:
            self._chase(dt, game, self.speed * self._speed_scale(), stop_dist=64.0)
            self._vis_state = "run" if self.buff_level >= 1 else "walk"
            self._weapon_angle = (-0.65 if self.facing != DIR_LEFT else 3.79) + math.sin(self.anim_t * 1.6) * 0.14
        else:
            self._vis_state = "idle"

    def _start_attack(self, game, kind, dx, dy, dist, flip_left=0):
        self.attack_kind = kind
        self.attack_wind, self.attack_cd, self.attack_rec, self.attack_extra = self._attack_times(kind)
        self._set_state(ST_ATTACK)
        self.hit_done = False
        self._charge_hit = False
        self._flip_left = flip_left
        self._pose_u = 0.0
        self._combo_hit2 = False
        self.action = 1
        d = max(1.0, dist)
        self._atk_dx, self._atk_dy = dx / d, dy / d
        self.facing = _dir_from(dx, dy)
        self._leap_start = (self.x, self.y)
        self._leap_target = (game.player.x, game.player.y)
        self._flip_angle = 0.0

    def _attack_update(self, dt, game, dx, dy, dist):
        k = self.attack_kind
        st = self.state_t
        total_dur = max(0.08, self.attack_wind + self.attack_extra + self.attack_rec)
        self._pose_u = max(0.0, min(1.0, st / total_dur))
        col = self._boss_color()
        base_ang = math.atan2(self._atk_dy, self._atk_dx)
        fr = (self._atk_dx >= 0.0)

        # Special interruptible 2.0s Abyssal Buff channel
        if k == "abyss_buff":
            self._vis_state = "buff"
            self._weapon_angle = -math.pi * 0.5
            if st < self.attack_wind:
                # Pulsing dark smoke ring & heavy tremor during charge
                if random.random() < dt * 28.0:
                    a = random.random() * math.tau
                    r = 68.0 * (1.0 - 0.5 * (st / self.attack_wind))
                    game.burst(self.x + math.cos(a) * r, self.y - 16.0 + math.sin(a) * r * 0.5, 1,
                               (156, 72, 240) if random.random() < 0.6 else (32, 12, 54),
                               speed=60.0, life=0.35, size=3, glow=True)
                game.shake(2.0 + 3.0 * (st / self.attack_wind))
                return
            if not self.hit_done:
                self.hit_done = True
                self._buff_active = False
                self.buff_level += 1
                self.phase = 2
                game.notify("Artorias is consumed by the Abyss!", (212, 112, 255))
                game.sfx("boss_roar", self.x, self.y, 1.0)
                game.sfx("boss_shock", self.x, self.y, 1.0)
                game.shake(13.0)
                game.hitstop(0.10)
                game.add_ring(self.x, self.y - 16.0, 175, (186, 78, 255), 0.55, 9)
                game.add_ring(self.x, self.y - 16.0, 108, (24, 8, 44), 0.45, 7)
                game.burst(self.x, self.y - 22.0, 44, (176, 86, 255), speed=310.0, life=0.7, size=3, glow=True)
            if st >= self.attack_wind + self.attack_extra + self.attack_rec:
                self.atk_cd_t = 0.45
                self._vis_state = "idle"
                self._set_state(ST_CHASE)
            return

        if st < self.attack_wind:
            self._telegraph_frac = max(0.05, min(1.0, st / max(0.05, self.attack_wind)))
            self._telegraph_kind = k
            self._vis_state = "telegraph"
            if dist > 1.0:
                self._atk_dx, self._atk_dy = dx / dist, dy / dist
                self.facing = _dir_from(dx, dy)
            if k == "flip_slam":
                self._leap_target = (game.player.x, game.player.y)
                self._weapon_angle = -math.pi * 0.65
            elif k == "abyss_lunge":
                self._weapon_angle = base_ang
                self._vis_tilt = 12.0 * self._telegraph_frac
            elif k == "spinning_cleave":
                self._weapon_angle = base_ang - (2.1 if fr else -2.1)
            elif k == "sludge_throw":
                self._weapon_angle = -0.35 if fr else 3.49
            return

        act_t = st - self.attack_wind
        if k == "flip_slam":
            if act_t < self.attack_extra:
                u = act_t / max(0.08, self.attack_extra)
                self._vis_state = "flip"
                self._z_height = math.sin(u * math.pi) * 108.0
                self._flip_angle = -360.0 * u
                tx = self._leap_start[0] + (self._leap_target[0] - self._leap_start[0]) * u
                ty = self._leap_start[1] + (self._leap_target[1] - self._leap_start[1]) * u
                self._move(game, (tx - self.x) * min(1.0, dt * 15.0), (ty - self.y) * min(1.0, dt * 15.0))
                if random.random() < dt * 24.0:
                    game.burst(self.x, self.y - self._z_height - 18.0, 1, col, speed=60.0, life=0.28, size=2, glow=True)
            else:
                self._z_height = 0.0
                self._flip_angle = 0.0
                self._vis_state = "attack"
                self._weapon_angle = base_ang + 0.15
                if not self.hit_done:
                    self.hit_done = True
                    rad = 84.0 if self.buff_level == 0 else 98.0
                    game.add_ring(self.x, self.y - 4.0, rad, col, 0.36, 7)
                    game.add_ring(self.x, self.y - 4.0, int(rad * 0.55), (28, 10, 48), 0.28, 5)
                    game.burst(self.x, self.y - 12.0, 24, col, speed=230.0, life=0.45, size=3, grav=180.0, glow=True)
                    game.shake(9.5)
                    game.sfx("slam", self.x, self.y, 0.95)
                    if math.hypot(game.player.x - self.x, game.player.y - self.y) <= rad + 4.0:
                        game.damage_player(self.damage * 1.15 * self._dmg_scale(), self.x, self.y, kind="slam")

        elif k == "abyss_lunge":
            self._vis_state = "run"
            self._weapon_angle = base_ang
            self._vis_tilt = 16.0
            if act_t < self.attack_extra:
                self._move(game, self._atk_dx * self.speed * 6.2 * dt, self._atk_dy * self.speed * 6.2 * dt)
                self.moving = True
                if random.random() < dt * 30.0:
                    game.burst(self.x, self.y - 22.0, 1, col, speed=80.0, life=0.25, size=3, glow=True)
                if not self._charge_hit and dist < 48.0 + self.radius:
                    self._charge_hit = True
                    game.damage_player(self.damage * 1.1 * self._dmg_scale(), self.x, self.y, kind="charge")
                    game.add_slash(self.x + self._atk_dx * 28.0, self.y - 22.0, base_ang, 92, col, 0.2, follow=self, span=72, width=11)
                    game.shake(8.0)
                    game.sfx("enemy_slash", self.x, self.y, 1.0)
            elif not self.hit_done:
                self.hit_done = True
                game.add_slash(self.x + self._atk_dx * 34.0, self.y - 22.0, base_ang, 96, col, 0.18, follow=self, span=80, width=12)

        elif k == "onehand_combo":
            self._vis_state = "attack"
            u = self._pose_u
            if not self.hit_done and u >= 0.30:
                self.hit_done = True
                self._move(game, self._atk_dx * 28.0, self._atk_dy * 28.0)
                game.add_slash(self.x + self._atk_dx * 32.0, self.y - 24.0, base_ang, 108, col, 0.22, follow=self, span=175, width=14)
                game.sfx("enemy_slash", self.x, self.y, 1.0)
                game.shake(6.5)
                self._hit_player_arc(game, 1.55, 112.0, "melee")
            elif not self._combo_hit2 and u >= 0.56:
                self._combo_hit2 = True
                self._move(game, self._atk_dx * 32.0, self._atk_dy * 32.0)
                game.add_slash(self.x + self._atk_dx * 28.0, self.y - 36.0, base_ang - 0.5, 104, col, 0.22, follow=self, span=140, width=13)
                game.sfx("enemy_slash", self.x, self.y, 1.0)
                game.shake(7.5)
                self._hit_player_arc(game, 1.25, 114.0, "melee")

        elif k == "spinning_cleave":
            self._vis_state = "attack"
            prog = min(1.0, act_t / max(0.08, self.attack_extra))
            self._weapon_angle = base_ang + prog * math.tau * (1.0 if fr else -1.0)
            if not self.hit_done:
                self.hit_done = True
                game.add_slash(self.x, self.y - 22.0, base_ang, 104, col, 0.28, follow=self, span=260, width=15)
                game.add_ring(self.x, self.y - 14.0, 96, (44, 18, 72), 0.28, 5)
                game.sfx("enemy_slash", self.x, self.y, 1.0)
                game.shake(7.0)
                if math.hypot(game.player.x - self.x, game.player.y - self.y) <= 108.0:
                    game.damage_player(self.damage * 1.05 * self._dmg_scale(), self.x, self.y, kind="melee")

        elif k == "sludge_throw":
            self._vis_state = "attack"
            self._weapon_angle = base_ang + 0.35
            if not self.hit_done:
                self.hit_done = True
                n = 5 if self.buff_level >= 1 else 3
                for i in range(n):
                    a = base_ang + (i - (n - 1) * 0.5) * 0.22
                    game.spawn_projectile("boss_orb",
                                          self.x + math.cos(a) * 20.0, self.y - 22.0 + math.sin(a) * 16.0,
                                          math.cos(a) * 235.0, math.sin(a) * 235.0,
                                          self.damage * 0.72 * self._dmg_scale(),
                                          "enemy", radius=7.0, life=1.45)
                game.burst(self.x + self._atk_dx * 16.0, self.y - 20.0, 14, (44, 18, 72), speed=160.0, life=0.35)
                game.sfx("enemy_cast", self.x, self.y, 0.9)

        if st >= self.attack_wind + self.attack_extra + self.attack_rec:
            self._z_height = 0.0
            self._flip_angle = 0.0
            # Consecutive Somersault Flip Slam combo (1-3 hits!)
            if k == "flip_slam" and self._flip_left > 0 and dist <= 260.0:
                self._start_attack(game, "flip_slam", dx, dy, dist, flip_left=self._flip_left - 1)
                return
            self.atk_cd_t = self.attack_cd * self._cd_scale()
            self.action = 0
            self._vis_state = "idle"
            self._set_state(ST_CHASE)

    def draw_custom(self, scr, cx, cy, game):
        ex, ey = self.x - cx, self.y - cy
        if self._telegraph_frac > 0.0 and self.alive:
            ang = math.atan2(self._atk_dy, self._atk_dx)
            tcol = (182, 92, 255)
            if self._telegraph_kind == "abyss_lunge":
                lx = ex + math.cos(ang) * 240.0
                ly = ey + math.sin(ang) * 240.0
                try:
                    pygame.draw.line(scr, tcol, (int(ex), int(ey - 4)), (int(lx), int(ly - 4)), max(2, int(8 * (1.0 - 0.35 * self._telegraph_frac))))
                except Exception:
                    pass
            elif self._telegraph_kind == "flip_slam":
                ltx, lty = self._leap_target[0] - cx, self._leap_target[1] - cy
                try:
                    pygame.draw.circle(scr, tcol, (int(ltx), int(lty)), int(74 * self._telegraph_frac + 10), 2)
                except Exception:
                    pass
        state = "stagger" if self.stun_t > 0.0 else self._vis_state
        death_frac = min(1.0, self._death_t / 1.2) if not self.alive else 0.0
        if not self.alive:
            state = "death"
        draw_artorias(
            scr, ex, ey,
            buff_level=self.buff_level,
            state=state,
            facing_right=(self.facing != DIR_LEFT),
            anim_t=self.anim_t + game.time * 0.28,
            weapon_angle=self._weapon_angle,
            z_height=self._z_height,
            flip_angle=self._flip_angle,
            telegraph=self._telegraph_frac,
            flash=(self.flash > 0.0),
            tilt=self._vis_tilt,
            death_frac=death_frac,
            scale=1.0,
            attack_kind=self.attack_kind,
            pose_u=self._pose_u,
        )

    def _speed_scale(self):
        return 1.18 if self.buff_level >= 1 else 1.0

    def _cd_scale(self):
        return 0.78 if self.buff_level >= 1 else 1.0

    def _dmg_scale(self):
        return 1.0 + min(0.44, self.buff_level * 0.22)



class NolanHighland(Artorias):
    """Highland Fortress Gate Boss — Houseless Knight Nolan & Gothic Warhorse.

    Replaces Artorias ONLY at Highland Courtyard (Mirewood Artorias untouched).
    """

    def _setup(self):
        super()._setup()
        self.kind = "nolan_highland"
        self.name = "Houseless Knight Nolan"
        self.boss_title = "Houseless Knight Nolan"
        self.boss_subtitle = "Gatekeeper of the Last Wall"
        self.max_hp = 1150.0
        self.hp = self.max_hp
        self.horse_max_hp = round(self.max_hp * 0.30, 1)  # 345.0 HP
        self.horse_hp = self.horse_max_hp
        self.horse_alive = True
        self.mounted = True
        self.speed = 88.0
        self.damage = 24.0
        self.aggro_range = 280.0
        self.arena_zone = Z_COURTYARD
        self.xp = 520
        self.gold_min = 120
        self.gold_max = 180
        self.radius = 24.0
        self.mini_boss = True
        self.phase = 1
        self.buff_level = 0
        self.enraged_p1 = False
        self._buff_thresholds = [0.55]
        self._stagger_30_done = False
        self.roar_buff_t = 0.0
        self._horse_state = "idle"
        self._entrance_t = 0.0
        self._entrance_start = (self.x, self.y)
        self._entrance_dest = (self.x, self.y)
        self._kneel_t = 0.0
        self._dismount_baked = False
        self._roar_cd = 0.0
        self._rear_kick_cd = 0.0
        self.neutral = True
        self.provoke_hits = 0
        self.peaceful_done = False
        self._peaceful_triggered = False
        self._depart_t = 0.0

    def reset_boss(self, game=None):
        super().reset_boss(game)
        self.phase = 1
        self.buff_level = 0
        self.enraged_p1 = False
        self.boss_subtitle = "Gatekeeper of the Last Wall"
        self._buff_thresholds = [0.55]
        self._stagger_30_done = False
        self.roar_buff_t = 0.0
        self.horse_hp = self.horse_max_hp
        self.horse_alive = True
        self.mounted = True
        self._horse_state = "idle"
        self._entrance_t = 0.0
        self._kneel_t = 0.0
        self._dismount_baked = False
        self._roar_cd = 0.0
        self._rear_kick_cd = 0.0
        self.neutral = True
        self.provoke_hits = 0
        self._depart_t = 0.0

    def _artorias_defeated(self, game):
        if game is None:
            return False
        defeated = getattr(game, "defeated", set())
        flags = getattr(game, "flags", {})
        return (
            "artorias" in defeated
            or "mire_wyrm" in defeated
            or bool(flags.get("artorias_defeated", False))
            or bool(flags.get("artorias_gate_defeated", False))
        )

    def _trigger_peaceful_farewell(self, game):
        if self._peaceful_triggered or game is None:
            return
        self._peaceful_triggered = True
        self.neutral = True
        self.aggro = False
        self.moving = False
        self._vis_state = "idle"
        self._horse_state = "idle"
        def _on_close():
            self.peaceful_done = True
            self._depart_t = 1.6
            game.flags["nolan_gate_defeated"] = True
            game.flags["artorias_gate_defeated"] = True
            game.flags["nolan_spared_peaceful"] = True
            if hasattr(game, "defeated") and "nolan_gate" not in game.defeated:
                game.defeated.add("nolan_gate")
            if hasattr(game, "notify"):
                game.notify("Nolan granted you the Fortress Keypass and departed peacefully.", (248, 224, 152))
            if hasattr(game, "sfx"):
                game.sfx("relic", self.x, self.y, 0.85)
        lines = [
            "...Hold. Your blade carries the scent of the Abyss — and the broken echo of an old rival.",
            "So Artorias has fallen by your hand? In the days of the Pre-Kingdom, he and I fought a brutal duel across the ash fields. When the war finally ceased, both of us walked away gravely wounded.",
            "If you possessed the strength to lay him to rest, then this gate has no right to bar your path.",
            "Take the Fortress Keypass, traveler. My oath to the Last Wall is fulfilled — ride forward in peace.",
        ]
        if hasattr(game, "open_dialogue"):
            game.open_dialogue(self.boss_title, lines, portrait="nolan_highland", on_close=_on_close)
        else:
            _on_close()

    def _boss_color(self):
        if self.phase >= 2 or self.buff_level >= 1:
            return (248, 152, 68)   # Hot ember orange ("Last Will")
        if self.enraged_p1:
            return (228, 174, 96)   # Warm bronze-ash enrage
        return (196, 212, 226)      # Cold ash-white / steel slate

    def _speed_scale(self):
        s = 1.18 if self.phase >= 2 else (1.12 if self.enraged_p1 else 1.0)
        if self.roar_buff_t > 0.0:
            s *= 1.18
        return s

    def _cd_scale(self):
        c = 0.78 if self.phase >= 2 else (0.75 if self.enraged_p1 else 1.0)
        return c

    def _dmg_scale(self):
        d = 1.22 if self.phase >= 2 else (1.15 if self.enraged_p1 else 1.0)
        if self.roar_buff_t > 0.0:
            d *= 1.20
        return d

    def _bake_dead_warhorse(self, game):
        if self._dismount_baked or game is None:
            return
        self._dismount_baked = True
        world = getattr(game, "world", None)
        if world is None or not hasattr(world, "ground_debris") or not hasattr(world, "chunks"):
            return
        if not isinstance(world.chunks, dict):
            return
        try:
            from highland_sprites import highland_prop_art
            from sprites import CHUNK_PX
            if CHUNK_PX and CHUNK_PX > 0:
                world.ground_debris.append(("nolan_dead_horse", self.x, self.y, 0))
                img = highland_prop_art("nolan_dead_horse", 0, 0)
                if img is not None:
                    w, h = img.get_size()
                    x0 = int(self.x - w // 2)
                    y0 = int(self.y - h + 10)
                    cx0 = max(0, x0 // CHUNK_PX)
                    cy0 = max(0, y0 // CHUNK_PX)
                    cx1 = max(cx0, (x0 + w - 1) // CHUNK_PX)
                    cy1 = max(cy0, (y0 + h - 1) // CHUNK_PX)
                    for cy in range(cy0, cy1 + 1):
                        for cx in range(cx0, cx1 + 1):
                            cs = world.chunks.get((cx, cy))
                            if cs is not None and hasattr(cs, "blit"):
                                cs.blit(img, (x0 - cx * CHUNK_PX, y0 - cy * CHUNK_PX))
        except Exception:
            pass

    def _kill_horse(self, game):
        if not self.horse_alive:
            return
        self.horse_alive = False
        self.horse_hp = 0.0
        self.mounted = False
        self._horse_state = "idle"
        self._bake_dead_warhorse(game)
        self._kneel_t = 0.40
        self._vis_state = "kneel"
        self.action = 0
        self.atk_cd_t = 0.45
        if self.phase < 2:
            self.enraged_p1 = True
            self.boss_subtitle = "Enraged — Unhorsed"
        if game is not None:
            game.notify('"...Rest now, old friend. I will finish this alone."', (236, 214, 172))
            game.sfx("boss_roar", self.x, self.y, 0.9)
            game.shake(10.0)
            game.add_ring(self.x, self.y - 8.0, 118, (206, 194, 174), 0.45, 5)
            game.burst(self.x, self.y - 16.0, 28, (148, 138, 126), speed=175.0, life=0.65, size=3, glow=False)
            game.burst(self.x, self.y - 12.0, 14, (226, 186, 118), speed=120.0, life=0.45, size=2, glow=True)

    def take_damage(self, amount, game, crit=False, kb=(0, 0), source="melee"):
        amt = float(amount)
        if getattr(self, "peaceful_done", False) or getattr(self, "_peaceful_triggered", False):
            return False
        if not getattr(self, "arena_lock", False) and game is not None:
            _p = getattr(game, "player", None)
            if _p is not None and math.hypot(_p.x - self.x, _p.y - self.y) > float(getattr(self, "aggro_range", 280.0)):
                game.spawn_text(self.x, self.y - 48.0, "Sealed", (196, 224, 238), 15)
                return 0
        # 2-hit forgiveness system while Nolan is neutral (horse never charges under 3 hits!)
        if getattr(self, "neutral", False) and self.alive:
            self.provoke_hits = int(getattr(self, "provoke_hits", 0)) + 1
            self.moving = False
            self._vis_state = "idle"
            self._horse_state = "idle"
            if self.provoke_hits == 1:
                if game is not None and hasattr(game, "notify"):
                    game.notify('Nolan: "Steady your blade, traveler. I forgive one stray swing." (1/3)', (240, 218, 162))
                return False
            if self.provoke_hits == 2:
                if game is not None and hasattr(game, "notify"):
                    game.notify('Nolan: "Two mistakes I pardon. Strike once more, and my warhorse answers." (2/3)', (252, 186, 108))
                return False
            # 3rd hit: end forgiveness and start the real boss fight!
            self.neutral = False
            if game is not None:
                self.awaken(game)
        elif not self.aggro and self.alive and game is not None:
            self.awaken(game)
        # While mounted, damage hits the warhorse directly and chips Nolan
        if self.mounted and self.horse_alive and self.alive:
            self.horse_hp = max(0.0, self.horse_hp - amt)
            res = Warden.take_damage(self, amt * 0.60, game, crit=crit, kb=kb, source=source)
            if self.horse_hp <= 0.0 and self.alive:
                self._kill_horse(game)
        else:
            res = Warden.take_damage(self, amt, game, crit=crit, kb=kb, source=source)

        # Interrupt Last Will channel if burst hard enough
        if self._buff_active and self.alive:
            self._buff_dmg_taken += amt
            if self._buff_dmg_taken >= self.max_hp * 0.12:
                self._buff_active = False
                self._buff_dmg_taken = 0.0
                self.stun_t = 1.6
                if self.poise_max > 0.0:
                    self.poise = self.poise_max
                    self.stagger_immunity_t = self.stagger_immunity_dur
                    self.poise_delay_t = 0.0
                self.action = 0
                self._vis_state = "stagger"
                self._set_state(ST_STUN)
                game.notify("Nolan's stance is shattered!", (248, 206, 138))
                game.sfx("slam", self.x, self.y, 1.0)
                game.shake(10.0)
                game.hitstop(0.10)
                game.add_ring(self.x, self.y - 18.0, 124, (242, 224, 188), 0.4, 6)
                game.burst(self.x, self.y - 24.0, 28, (248, 162, 74), speed=240.0, life=0.55, size=3, glow=True)

        # One-time stagger beat below 30% HP
        if self.alive and not self._stagger_30_done and self.hp <= self.max_hp * 0.30 and not self._buff_active:
            self._stagger_30_done = True
            self.stun_t = 0.9
            self._vis_state = "stagger"
            game.burst(self.x, self.y - 16.0, 18, (186, 174, 158), speed=160.0, life=0.45, size=3, glow=False)
            game.sfx("slam", self.x, self.y, 0.7)
        return res

    def awaken(self, game):
        super().awaken(game)
        if self.mounted and self.horse_alive and self._entrance_t <= 0.0:
            self._entrance_t = 0.85
            self._entrance_dest = (self.x, self.y)
            self._entrance_start = (self.x + 170.0, self.y - 12.0)
            self.x, self.y = self._entrance_start
            self._horse_state = "gallop"
            self.facing = DIR_LEFT
            if game is not None:
                game.notify("Houseless Knight Nolan rides forth to guard the Last Wall!", (236, 214, 168))

    def _boss_tick(self, dt, game):
        if self.roar_buff_t > 0.0:
            self.roar_buff_t = max(0.0, self.roar_buff_t - dt)
        self._roar_cd = max(0.0, self._roar_cd - dt)
        self._rear_kick_cd = max(0.0, self._rear_kick_cd - dt)

        # Phase 2 ("Last Will") trigger at 55% HP
        if self._buff_thresholds and not self._buff_active and self.stun_t <= 0.0 and self.hp > 0.0 and self._kneel_t <= 0.0:
            if self.hp <= self.max_hp * self._buff_thresholds[0]:
                self._buff_thresholds.pop(0)
                self._start_last_will_buff(game)
                return

        # Ambient ash sparks / wind dust (NO purple Abyss!)
        rate = 9.0 if self.phase < 2 else 20.0
        if random.random() < dt * rate:
            a = random.random() * math.tau
            r = self.radius * (1.1 if self.mounted else 0.9)
            if self.phase >= 2:
                col = (248, 148, 56) if random.random() < 0.6 else (112, 98, 86)
                glow = (col[0] > 200)
            else:
                col = (182, 186, 194) if random.random() < 0.6 else (124, 114, 102)
                glow = False
            game.burst(self.x + math.cos(a) * r, self.y - 20.0 + math.sin(a) * r * 0.5, 1,
                       col, speed=28.0, life=0.45, size=2, glow=glow)

    def _start_last_will_buff(self, game):
        p = game.player
        if p is not None:
            bx, by = self.x - p.x, self.y - p.y
            bd = math.hypot(bx, by) or 1.0
            self._move(game, bx / bd * 56.0, by / bd * 56.0)
        self._buff_active = True
        self._buff_dmg_taken = 0.0
        self.attack_kind = "last_will_buff"
        self.attack_wind = 1.8
        self.attack_extra = 0.25
        self.attack_rec = 0.30
        self.attack_cd = 0.45
        self._set_state(ST_ATTACK)
        self.hit_done = False
        self._vis_state = "buff"
        self._z_height = 0.0
        self._flip_angle = 0.0
        game.notify("Nolan kindles his Last Will! Break his stance!", (250, 178, 92))
        game.sfx("boss_roar", self.x, self.y, 1.0)
        game.shake(7.0)
        game.add_ring(self.x, self.y - 16.0, 96, (242, 152, 62), 0.55, 6)

    def _pick_attack(self, dist, dx=0.0, dy=0.0):
        # Mounted horse moves
        if self.mounted and self.horse_alive:
            facing_dir = 1.0 if self.facing != DIR_LEFT else -1.0
            player_behind = (dx * facing_dir < -18.0) and dist <= 135.0
            if player_behind and self._rear_kick_cd <= 0.0:
                return "horse_rear_kick"
            if self._roar_cd <= 0.0 and self.roar_buff_t <= 0.0 and dist <= 260.0:
                return "horse_roar"
            i = self.pattern
            self.pattern += 1
            if dist <= 115.0:
                pool = ("spinning_cleave", "horse_charge", "spinning_cleave", "ash_lunge")
            elif dist <= 240.0:
                pool = ("horse_charge", "ash_lunge", "spinning_cleave", "horse_charge")
            else:
                pool = ("horse_charge", "ash_lunge", "horse_charge")
            return pool[i % len(pool)]

        # Unhorsed foot combat
        i = self.pattern
        self.pattern += 1
        if dist <= 110.0:
            pool = ("spinning_cleave", "flip_slam", "spinning_cleave", "ash_lunge")
        elif dist <= 230.0:
            pool = ("flip_slam", "ash_lunge", "spinning_cleave", "flip_slam")
        else:
            pool = ("ash_lunge", "flip_slam", "ash_lunge")
        return pool[i % len(pool)]

    def _attack_times(self, kind):
        sp = 1.15 if self.phase >= 2 else (1.10 if self.enraged_p1 else 1.0)
        if kind == "horse_charge":
            return 0.48 / sp, 0.72 / sp, 0.34, 0.42
        if kind == "horse_roar":
            return 0.45, 0.85, 0.32, 0.45
        if kind == "horse_rear_kick":
            return 0.38, 0.60, 0.30, 0.22
        if kind == "flip_slam":
            return 0.28 / sp, 0.54 / sp, 0.32, 0.48 / sp
        if kind == "ash_lunge":
            return 0.42 / sp, 0.58 / sp, 0.36, 0.36
        if kind == "spinning_cleave":
            return 0.38 / sp, 0.52 / sp, 0.34, 0.22
        return super()._attack_times(kind)

    def _ai(self, dt, game):
        p = game.player
        dx, dy = p.x - self.x, p.y - self.y
        dist = math.hypot(dx, dy) or 1.0
        # Graceful departure fade after peaceful Artorias-rivalry resolution
        if getattr(self, "peaceful_done", False):
            self.moving = False
            self._vis_state = "idle"
            self._horse_state = "idle"
            self._depart_t = max(0.0, getattr(self, "_depart_t", 0.0) - dt)
            if self._depart_t <= 0.0:
                self.alive = False
            return
        # Neutral stance: hard-lock both Nolan and his warhorse until provoked (3 hits) or challenged
        if getattr(self, "neutral", False) and not self.aggro:
            self.moving = False
            self._vis_state = "idle"
            self._horse_state = "idle"
            self.facing = _dir_from(dx, dy)
            if self._artorias_defeated(game) and dist <= 135.0 and not getattr(self, "_peaceful_triggered", False):
                self._trigger_peaceful_farewell(game)
            return
        if not self.aggro:
            in_arena = (game.world.zone_at(p.x, p.y) == self.arena_zone)
            if in_arena and dist <= self.aggro_range and not getattr(self, "neutral", False):
                self.awaken(game)
            else:
                self.moving = False
                self._vis_state = "idle"
                self._horse_state = "idle"
                return
        elif game.world.zone_at(p.x, p.y) != self.arena_zone and dist > 520.0:
            self.reset_boss(game)
            return

        # Entrance gallop animation
        if self._entrance_t > 0.0:
            self._entrance_t = max(0.0, self._entrance_t - dt)
            u = 1.0 - (self._entrance_t / 0.85)
            self.x = self._entrance_start[0] + (self._entrance_dest[0] - self._entrance_start[0]) * u
            self.y = self._entrance_start[1] + (self._entrance_dest[1] - self._entrance_start[1]) * u
            self._horse_state = "gallop"
            self._vis_state = "mounted"
            if random.random() < dt * 28.0:
                game.burst(self.x, self.y - 4.0, 2, (162, 148, 128), speed=90.0, life=0.45, size=3, glow=False)
            if self._entrance_t <= 0.0:
                self._horse_state = "idle"
                game.shake(6.5)
                game.sfx("slam", self.x, self.y, 0.7)
                game.burst(self.x, self.y - 4.0, 18, (168, 152, 128), speed=160.0, life=0.55, size=3, glow=False)
            return

        # 0.4s kneeling reaction touching fallen horse
        if self._kneel_t > 0.0:
            self._kneel_t = max(0.0, self._kneel_t - dt)
            self._vis_state = "kneel"
            self.moving = False
            if self._kneel_t <= 0.0:
                self._vis_state = "idle"
                self._set_state(ST_CHASE)
            return

        self._boss_tick(dt, game)
        self.action = 0
        self._telegraph_frac = 0.0
        self._telegraph_kind = ""
        self._vis_tilt = 0.0
        if self.state == ST_ALERT:
            self.facing = _dir_from(dx, dy)
            self._vis_state = "idle"
            self._horse_state = "idle"
            if self.state_t >= 0.45:
                self._set_state(ST_CHASE)
            return
        if self.state == ST_ATTACK:
            self.action = 1
            self._attack_update(dt, game, dx, dy, dist)
            return
        if self.state == ST_RECOVER:
            self._vis_state = "idle"
            self._horse_state = "idle"
            self._z_height = 0.0
            self._flip_angle = 0.0
            if self.state_t >= self.attack_rec:
                self._set_state(ST_CHASE)
            return

        self.facing = _dir_from(dx, dy)
        self.atk_cd_t = max(0.0, self.atk_cd_t - dt)
        if self.atk_cd_t <= 0.0 and dist <= 560.0:
            kind = self._pick_attack(dist, dx, dy)
            flips = (1 if self.phase >= 2 else 0) if (kind == "flip_slam" and not self.mounted) else 0
            self._start_attack(game, kind, dx, dy, dist, flip_left=flips)
            return
        if dist > (86.0 if self.mounted else 72.0):
            self._chase(dt, game, self.speed * self._speed_scale(), stop_dist=70.0 if self.mounted else 64.0)
            self._horse_state = "gallop" if self.mounted else "idle"
            self._vis_state = "run" if (self.phase >= 2 or self.enraged_p1) else "walk"
            self._weapon_angle = (-0.65 if self.facing != DIR_LEFT else 3.79) + math.sin(self.anim_t * 1.6) * 0.14
        else:
            self._horse_state = "idle"
            self._vis_state = "idle"

    def _attack_update(self, dt, game, dx, dy, dist):
        k = self.attack_kind
        st = self.state_t
        col = self._boss_color()
        base_ang = math.atan2(self._atk_dy, self._atk_dx)
        fr = (self._atk_dx >= 0.0)

        # Phase 2 "Last Will" channel (replaces Abyssal purple buff)
        if k == "last_will_buff":
            self._vis_state = "buff"
            self._horse_state = "roar" if self.mounted else "idle"
            self._weapon_angle = -math.pi * 0.5
            if st < self.attack_wind:
                if random.random() < dt * 26.0:
                    a = random.random() * math.tau
                    r = 68.0 * (1.0 - 0.5 * (st / self.attack_wind))
                    game.burst(self.x + math.cos(a) * r, self.y - 16.0 + math.sin(a) * r * 0.5, 1,
                               (248, 152, 62) if random.random() < 0.65 else (118, 102, 88),
                               speed=60.0, life=0.35, size=3, glow=True)
                game.shake(2.0 + 3.0 * (st / self.attack_wind))
                return
            if not self.hit_done:
                self.hit_done = True
                self._buff_active = False
                self.buff_level = 1
                self.phase = 2
                # Clear Enraged Phase 1 so bonuses don't stack excessively
                self.enraged_p1 = False
                self.boss_subtitle = "Last Will"
                game.notify("Nolan's Last Will blazes!", (252, 186, 98))
                game.sfx("boss_roar", self.x, self.y, 1.0)
                game.sfx("boss_shock", self.x, self.y, 1.0)
                game.shake(12.0)
                game.hitstop(0.10)
                game.add_ring(self.x, self.y - 16.0, 170, (248, 152, 62), 0.55, 8)
                game.add_ring(self.x, self.y - 16.0, 104, (132, 114, 96), 0.45, 6)
                game.burst(self.x, self.y - 22.0, 40, (248, 158, 68), speed=290.0, life=0.65, size=3, glow=True)
            if st >= self.attack_wind + self.attack_extra + self.attack_rec:
                self.atk_cd_t = 0.45
                self._vis_state = "idle"
                self._horse_state = "idle"
                self._set_state(ST_CHASE)
            return

        # Warhorse Charge
        if k == "horse_charge":
            if st < self.attack_wind:
                self._telegraph_frac = max(0.05, min(1.0, st / max(0.05, self.attack_wind)))
                self._telegraph_kind = "horse_charge"
                self._vis_state = "telegraph"
                self._horse_state = "charge"
                if dist > 1.0:
                    self._atk_dx, self._atk_dy = dx / dist, dy / dist
                    self.facing = _dir_from(dx, dy)
                self._weapon_angle = base_ang
                return
            act_t = st - self.attack_wind
            self._horse_state = "charge"
            self._vis_state = "attack"
            if act_t < self.attack_extra:
                self._move(game, self._atk_dx * self.speed * 6.8 * self._speed_scale() * dt,
                           self._atk_dy * self.speed * 6.8 * self._speed_scale() * dt)
                self.moving = True
                if random.random() < dt * 32.0:
                    game.burst(self.x, self.y - 6.0, 1, (168, 154, 134), speed=90.0, life=0.35, size=3, glow=False)
                if not self._charge_hit and dist < 56.0 + self.radius:
                    self._charge_hit = True
                    game.damage_player(self.damage * 1.15 * self._dmg_scale(), self.x, self.y, kind="charge")
                    game.add_slash(self.x + self._atk_dx * 30.0, self.y - 26.0, base_ang, 96, col, 0.2, follow=self, span=72, width=11)
                    game.shake(8.5)
                    game.sfx("enemy_slash", self.x, self.y, 1.0)
            if st >= self.attack_wind + self.attack_extra + self.attack_rec:
                self.atk_cd_t = self.attack_cd * self._cd_scale()
                self._vis_state = "idle"
                self._horse_state = "idle"
                self._set_state(ST_CHASE)
            return

        # Warhorse War Roar (+20% DMG, +18% speed for 7.0s)
        if k == "horse_roar":
            self._horse_state = "roar"
            self._vis_state = "buff"
            if st >= self.attack_wind and not self.hit_done:
                self.hit_done = True
                self.roar_buff_t = 7.0
                self._roar_cd = 14.0
                game.notify("Nolan's warhorse lets out a thunderous roar!", (242, 206, 118))
                game.sfx("boss_roar", self.x, self.y, 1.0)
                game.shake(7.5)
                game.add_ring(self.x, self.y - 8.0, 155, (238, 198, 104), 0.5, 6)
                game.burst(self.x, self.y - 12.0, 22, (238, 198, 104), speed=180.0, life=0.5, size=3, glow=True)
                if dist <= 135.0:
                    game.damage_player(self.damage * 0.45 * self._dmg_scale(), self.x, self.y, kind="shockwave")
            if st >= self.attack_wind + self.attack_extra + self.attack_rec:
                self.atk_cd_t = self.attack_cd * self._cd_scale()
                self._vis_state = "idle"
                self._horse_state = "idle"
                self._set_state(ST_CHASE)
            return

        # Warhorse Rear Kick (0.7x DMG, heavy knockback ~220 px/s, stunlock ~0.52s)
        if k == "horse_rear_kick":
            if st < self.attack_wind:
                self._telegraph_frac = max(0.05, min(1.0, st / max(0.05, self.attack_wind)))
                self._telegraph_kind = "horse_rear_kick"
                self._horse_state = "kick_telegraph"
                self._vis_state = "telegraph"
                return
            self._horse_state = "kick"
            self._vis_state = "attack"
            if not self.hit_done:
                self.hit_done = True
                self._rear_kick_cd = 4.0
                back_dir = -1.0 if self.facing != DIR_LEFT else 1.0
                kx = self.x + back_dir * 42.0
                ky = self.y
                game.sfx("slam", kx, ky, 0.9)
                game.shake(8.0)
                game.burst(kx, ky - 10.0, 16, (168, 152, 130), speed=170.0, life=0.4, size=3, glow=False)
                game.add_ring(kx, ky - 6.0, 62, (226, 206, 168), 0.3, 4)
                p = game.player
                if p is not None and math.hypot(p.x - kx, p.y - ky) <= 78.0:
                    game.damage_player(self.damage * 0.70 * self._dmg_scale(), self.x, self.y, kind="kick")
                    # Heavy knockback (~220 px/s) & short stunlock (0.52s)
                    kdx, kdy = p.x - self.x, p.y - self.y
                    kd = math.hypot(kdx, kdy) or 1.0
                    if hasattr(p, "kvx") and hasattr(p, "kvy"):
                        p.kvx += (kdx / kd) * 220.0
                        p.kvy += (kdy / kd) * 220.0
                    if hasattr(p, "stun_t"):
                        p.stun_t = max(getattr(p, "stun_t", 0.0), 0.52)
            if st >= self.attack_wind + self.attack_extra + self.attack_rec:
                self.atk_cd_t = self.attack_cd * self._cd_scale()
                self._vis_state = "idle"
                self._horse_state = "idle"
                self._set_state(ST_CHASE)
            return

        # Nolan Sword Attacks (Ash/Stone/Ember VFX — NO purple!)
        if st < self.attack_wind:
            self._telegraph_frac = max(0.05, min(1.0, st / max(0.05, self.attack_wind)))
            self._telegraph_kind = k
            self._vis_state = "telegraph"
            if dist > 1.0:
                self._atk_dx, self._atk_dy = dx / dist, dy / dist
                self.facing = _dir_from(dx, dy)
            if k == "flip_slam":
                self._leap_target = (game.player.x, game.player.y)
                self._weapon_angle = -math.pi * 0.72
            elif k == "ash_lunge":
                self._weapon_angle = base_ang
                self._vis_tilt = 12.0 * self._telegraph_frac
            elif k == "spinning_cleave":
                self._weapon_angle = base_ang - (2.2 if fr else -2.2)
            return

        act_t = st - self.attack_wind
        if k == "flip_slam":
            if act_t < self.attack_extra:
                u = act_t / max(0.08, self.attack_extra)
                self._vis_state = "flip"
                self._z_height = math.sin(u * math.pi) * 104.0
                self._flip_angle = -360.0 * u
                tx = self._leap_start[0] + (self._leap_target[0] - self._leap_start[0]) * u
                ty = self._leap_start[1] + (self._leap_target[1] - self._leap_start[1]) * u
                self._move(game, (tx - self.x) * min(1.0, dt * 15.0), (ty - self.y) * min(1.0, dt * 15.0))
                if random.random() < dt * 22.0:
                    game.burst(self.x, self.y - self._z_height - 18.0, 1, col, speed=60.0, life=0.28, size=2, glow=(self.phase >= 2))
            else:
                self._z_height = 0.0
                self._flip_angle = 0.0
                self._vis_state = "attack"
                self._weapon_angle = base_ang + 0.20
                if not self.hit_done:
                    self.hit_done = True
                    rad = 86.0 if self.phase < 2 else 100.0
                    game.add_ring(self.x, self.y - 4.0, rad, col, 0.36, 7)
                    game.add_ring(self.x, self.y - 4.0, int(rad * 0.55), (124, 114, 102), 0.28, 5)
                    game.burst(self.x, self.y - 12.0, 26, (156, 146, 132), speed=220.0, life=0.48, size=3, grav=180.0, glow=False)
                    if self.phase >= 2:
                        game.burst(self.x, self.y - 14.0, 14, (248, 152, 68), speed=200.0, life=0.4, size=2, glow=True)
                    game.shake(9.5)
                    game.sfx("slam", self.x, self.y, 0.95)
                    if math.hypot(game.player.x - self.x, game.player.y - self.y) <= rad + 4.0:
                        game.damage_player(self.damage * 1.18 * self._dmg_scale(), self.x, self.y, kind="slam")

        elif k == "ash_lunge":
            self._vis_state = "run"
            self._horse_state = "charge" if self.mounted else "idle"
            self._weapon_angle = base_ang
            self._vis_tilt = 15.0
            if act_t < self.attack_extra:
                self._move(game, self._atk_dx * self.speed * 6.0 * self._speed_scale() * dt,
                           self._atk_dy * self.speed * 6.0 * self._speed_scale() * dt)
                self.moving = True
                if random.random() < dt * 28.0:
                    game.burst(self.x, self.y - 18.0, 1, col, speed=75.0, life=0.25, size=2, glow=(self.phase >= 2))
                if not self._charge_hit and dist < 48.0 + self.radius:
                    self._charge_hit = True
                    game.damage_player(self.damage * 1.12 * self._dmg_scale(), self.x, self.y, kind="charge")
                    game.add_slash(self.x + self._atk_dx * 28.0, self.y - 22.0, base_ang, 92, col, 0.2, follow=self, span=72, width=11)
                    game.shake(8.0)
                    game.sfx("enemy_slash", self.x, self.y, 1.0)
            elif not self.hit_done:
                self.hit_done = True
                game.add_slash(self.x + self._atk_dx * 34.0, self.y - 22.0, base_ang, 96, col, 0.18, follow=self, span=80, width=12)

        elif k == "spinning_cleave":
            self._vis_state = "attack"
            prog = min(1.0, act_t / max(0.08, self.attack_extra))
            self._weapon_angle = base_ang + prog * math.tau * (1.0 if fr else -1.0)
            if not self.hit_done:
                self.hit_done = True
                game.add_slash(self.x, self.y - 22.0, base_ang, 106, col, 0.28, follow=self, span=260, width=15)
                game.add_ring(self.x, self.y - 14.0, 96, (148, 138, 126), 0.28, 5)
                game.sfx("enemy_slash", self.x, self.y, 1.0)
                game.shake(7.0)
                if math.hypot(game.player.x - self.x, game.player.y - self.y) <= 110.0:
                    game.damage_player(self.damage * 1.08 * self._dmg_scale(), self.x, self.y, kind="melee")

        if st >= self.attack_wind + self.attack_extra + self.attack_rec:
            self._z_height = 0.0
            self._flip_angle = 0.0
            if k == "flip_slam" and self._flip_left > 0 and dist <= 260.0 and not self.mounted:
                self._start_attack(game, "flip_slam", dx, dy, dist, flip_left=self._flip_left - 1)
                return
            self.atk_cd_t = self.attack_cd * self._cd_scale()
            self.action = 0
            self._vis_state = "idle"
            self._horse_state = "idle"
            self._set_state(ST_CHASE)

    def draw_custom(self, scr, cx, cy, game):
        ex, ey = self.x - cx, self.y - cy
        if self._telegraph_frac > 0.0 and self.alive:
            ang = math.atan2(self._atk_dy, self._atk_dx)
            tcol = (248, 158, 72) if self.phase >= 2 else (228, 206, 152)
            if self._telegraph_kind in ("ash_lunge", "horse_charge"):
                lx = ex + math.cos(ang) * 240.0
                ly = ey + math.sin(ang) * 240.0
                try:
                    pygame.draw.line(scr, tcol, (int(ex), int(ey - 4)), (int(lx), int(ly - 4)),
                                     max(2, int(8 * (1.0 - 0.35 * self._telegraph_frac))))
                except Exception:
                    pass
            elif self._telegraph_kind == "flip_slam":
                ltx, lty = self._leap_target[0] - cx, self._leap_target[1] - cy
                try:
                    pygame.draw.circle(scr, tcol, (int(ltx), int(lty)), int(74 * self._telegraph_frac + 10), 2)
                except Exception:
                    pass
            elif self._telegraph_kind == "horse_rear_kick":
                back_dir = -1.0 if self.facing != DIR_LEFT else 1.0
                try:
                    pygame.draw.circle(scr, (242, 168, 86), (int(ex + back_dir * 42), int(ey - 4)),
                                       int(44 * self._telegraph_frac + 12), 2)
                except Exception:
                    pass
        state = "stagger" if self.stun_t > 0.0 else self._vis_state
        death_frac = min(1.0, self._death_t / 1.2) if not self.alive else 0.0
        if not self.alive:
            state = "death"
        from highland_sprites import draw_nolan
        draw_nolan(
            scr, ex, ey,
            buff_level=self.buff_level,
            phase=self.phase,
            enraged=self.enraged_p1,
            mounted=(self.mounted and self.horse_alive and self.alive),
            horse_state=self._horse_state,
            state=state,
            facing_right=(self.facing != DIR_LEFT),
            anim_t=self.anim_t + game.time * 0.28,
            weapon_angle=self._weapon_angle,
            z_height=self._z_height,
            flip_angle=self._flip_angle,
            telegraph=self._telegraph_frac,
            flash=(self.flash > 0.0),
            tilt=self._vis_tilt,
            death_frac=death_frac,
            scale=1.0,
            roar_buff_t=self.roar_buff_t,
        )


# ---------------------------------------------------------------------------
# Highland Crossing — Optimized 15v15 Spear Knight Faction AI
# ---------------------------------------------------------------------------
_SK_NPC_CLASH_COOLDOWN = 0.0
_SK_PATH_BUDGET_TIME = -1.0
_SK_PATH_BUDGET_LEFT = 3


ARTORIAS_HP = 980.0


class SpearKnight(Enemy):
    """Gothic Mounted Spear Knight (Blue vs Red faction).

    Features:
    - Bulky Gothic plate armor; Blue vs Red distinguished by flowing helmet
      plume AND colored horse saddle/caparison blanket.
    - Two-phase combat matching Artorias HP (980 = 380 horse + 600 knight).
    - Mounted charge rush with hoof dust particles & clash spark VFX.
    - Strict faction aggro: global cap of 2 knights locked to 1 faction;
      switching factions requires 2 consecutive intentional hits on the other.
    - Drops & XP are awarded ONLY on player kills.
    """

    def _setup(self):
        super()._setup()
        self.faction = "blue"
        self.horse_variant = 0
        self.mounted = True
        self.horse_max_hp = 380.0
        self.horse_hp = self.horse_max_hp
        self.max_hp = ARTORIAS_HP - self.horse_max_hp  # 600.0
        self.hp = self.max_hp
        self.speed = 118.0
        self.foot_speed = 78.0
        self.damage = 18.0  # ~72% of Artorias (25.0)
        self.aggro_range = 340.0
        self.xp = 150
        self.gold_min = 35
        self.gold_max = 65
        self.radius = 18.0
        self.poise = 1.0
        self.aggro_player = False
        self.aggro_timer = 0.0
        self.spear_state = "idle"
        self.spear_timer = 0.0
        self.attack_cd = 0.0
        self.charge_cd = random.uniform(1.5, 4.0)
        self.target_enemy = None
        self.target_scan_t = 0.0
        self.hit_by_player = False
        self.last_hit_source = "melee"
        self.corpse_timer = 0.0
        self.home_x = self.x
        self.home_y = self.y
        self.leash_min_x = 6.0 * TILE
        self.leash_max_x = 38.5 * TILE
        self.leash_min_y = 14.0 * TILE
        self.leash_max_y = 102.0 * TILE
        self._anim_t = random.random() * 4.0
        self._anim_f = 0
        self._dust_t = 0.0
        self._lod_acc = 0.0
        self._dead_reported = False
        self._dismounted_horse = None
        self.hit_flash = 0.0
        self.dir = DIR_RIGHT
        self.name = "Spear Knight"
        self.mini_boss = False

    def _dismount(self, game=None):
        """Horse falls down; knight continues fighting on foot."""
        self.mounted = False
        self.horse_hp = 0.0
        self.speed = self.foot_speed
        self.radius = 12.0
        self.spear_state = "dismount"
        self.spear_timer = 0.36
        self.hit_flash = 0.22
        self._dismounted_horse = (self.x, self.y, self.horse_variant % 3)
        # Bake fallen horse into highland world chunk safely (explicit checks, no silent except)
        if game is not None:
            world = getattr(game, "world", None)
            if world is not None and hasattr(world, "ground_debris") and hasattr(world, "chunks") and isinstance(world.chunks, dict):
                from highland_sprites import highland_prop_art
                from sprites import CHUNK_PX
                if CHUNK_PX and CHUNK_PX > 0:
                    hv = 0 if self.faction == "blue" else (1 if self.faction == "red" else 2)
                    world.ground_debris.append(("dead_horse", self.x, self.y, hv))
                    img = highland_prop_art("dead_horse", hv, 0)
                    if img is not None:
                        w, h = img.get_size()
                        x0 = int(self.x - w // 2)
                        y0 = int(self.y - h + 6)
                        cx0 = max(0, x0 // CHUNK_PX)
                        cy0 = max(0, y0 // CHUNK_PX)
                        cx1 = max(cx0, (x0 + w - 1) // CHUNK_PX)
                        cy1 = max(cy0, (y0 + h - 1) // CHUNK_PX)
                        for cy in range(cy0, cy1 + 1):
                            for cx in range(cx0, cx1 + 1):
                                cs = world.chunks.get((cx, cy))
                                if cs is not None and hasattr(cs, "blit"):
                                    cs.blit(img, (x0 - cx * CHUNK_PX, y0 - cy * CHUNK_PX))
            if hasattr(game, "burst"):
                game.burst(self.x, self.y - 10, 10, (168, 146, 118), speed=120.0, life=0.5, grav=90.0)
                game.burst(self.x, self.y - 12, 6, (168, 42, 46), speed=110.0, life=0.45, grav=140.0)
            if hasattr(game, "sfx"):
                game.sfx("enemy_die", self.x, self.y, 0.55)
            if hasattr(game, "spawn_text") and self.hit_by_player:
                game.spawn_text(self.x, self.y - 54, "DISMOUNTED!", (255, 212, 132), 14, True)

    def take_damage(self, amount, game=None, crit=False, kb=(0.0, 0.0), source="melee"):
        """Matches Enemy.take_damage(amount, game, crit=False, kb=(0,0), source='melee')."""
        if not self.alive:
            return 0.0
        dmg = max(0.0, float(amount))
        by_player = (source not in ("npc", "bleed"))
        is_ranged = (source in ("arrow", "pierce", "bow"))
        self.hit_flash = 0.14

        # Apply knockback safely: cap magnitude, check world collision, clamp to leash
        if isinstance(kb, (tuple, list)) and len(kb) == 2:
            kx, ky = float(kb[0]), float(kb[1])
            eff = 0.35 if self.mounted else 0.75
            step_x = max(-18.0, min(18.0, kx * 0.045 * eff))
            step_y = max(-18.0, min(18.0, ky * 0.045 * eff))
            if abs(step_x) > 0.01 or abs(step_y) > 0.01:
                nx = max(self.leash_min_x, min(self.leash_max_x, self.x + step_x))
                ny = max(self.leash_min_y, min(self.leash_max_y, self.y + step_y))
                world = getattr(game, "world", None) if game is not None else None
                if world is None or not (hasattr(world, "rect_collides") and world.rect_collides(pygame.Rect(int(nx - self.radius * 0.5), int(ny - self.radius * 0.5), int(self.radius), int(self.radius)))):
                    self.x, self.y = nx, ny

        # Strict global aggro rule: max 2 knights across ENTIRE battlefield, locked to 1 faction
        if by_player:
            self.hit_by_player = True
            self.last_hit_source = str(source)
            agg_dur = 7.0 if is_ranged else 9.5
            if game is not None:
                locked_fac = getattr(game, "player_aggro_faction", None)
                active_aggro = [
                    e for e in getattr(game, "enemies", ())
                    if getattr(e, "alive", False)
                    and getattr(e, "kind", "") == "spear_knight"
                    and getattr(e, "aggro_player", False)
                ]
                if not active_aggro:
                    locked_fac = None
                    game.player_aggro_faction = None
                    game._aggro_switch_fac = None
                    game._aggro_switch_hits = 0

                allow_aggro = False
                if locked_fac is None or locked_fac == self.faction:
                    game.player_aggro_faction = self.faction
                    game._aggro_switch_fac = None
                    game._aggro_switch_hits = 0
                    allow_aggro = True
                else:
                    # Currently locked on faction A, hit landed on faction B:
                    # require 2 consecutive intentional player hits on B to switch aggro
                    if getattr(game, "_aggro_switch_fac", None) == self.faction:
                        game._aggro_switch_hits = getattr(game, "_aggro_switch_hits", 0) + 1
                    else:
                        game._aggro_switch_fac = self.faction
                        game._aggro_switch_hits = 1
                    if game._aggro_switch_hits >= 2:
                        # Clear old faction aggro & switch lock to this faction
                        for old_e in active_aggro:
                            old_e.aggro_player = False
                            old_e.aggro_timer = 0.0
                        active_aggro = []
                        game.player_aggro_faction = self.faction
                        game._aggro_switch_fac = None
                        game._aggro_switch_hits = 0
                        allow_aggro = True

                if allow_aggro:
                    # Refresh if already aggroed, or claim slot if global count < 2
                    if self.aggro_player:
                        self.aggro_timer = agg_dur
                    elif len(active_aggro) < 2:
                        self.aggro_player = True
                        self.aggro_timer = agg_dur
                        active_aggro.append(self)
                    # Optionally pull 1 nearest same-faction ally up to global cap of 2
                    if len(active_aggro) < 2:
                        allies = [
                            e for e in getattr(game, "enemies", ())
                            if e is not self and getattr(e, "alive", False)
                            and getattr(e, "kind", "") == "spear_knight"
                            and getattr(e, "faction", None) == self.faction
                            and not getattr(e, "aggro_player", False)
                        ]
                        allies.sort(key=lambda a: (a.x - self.x) ** 2 + (a.y - self.y) ** 2)
                        for ally in allies[:max(0, 2 - len(active_aggro))]:
                            if math.hypot(ally.x - self.x, ally.y - self.y) <= 280.0:
                                ally.aggro_player = True
                                ally.aggro_timer = agg_dur
                if hasattr(game, "spawn_text"):
                    col = (255, 215, 110) if crit else (245, 240, 232)
                    game.spawn_text(self.x, self.y - (52 if self.mounted else 38),
                                    "%d" % int(max(1, round(dmg))), col, 20 if crit else 16, crit=crit)
                if hasattr(game, "sfx"):
                    game.sfx("hit", self.x, self.y, 0.72)

        # Two-phase HP: Horse absorbs damage first while mounted!
        if self.mounted:
            self.horse_hp -= dmg
            if self.horse_hp <= 0.0:
                overflow = -self.horse_hp
                self._dismount(game)
                # Apply gentle overflow capped at 40% of knight HP so dismount is always seen
                self.hp -= min(self.max_hp * 0.4, overflow)
        else:
            self.hp -= dmg

        if self.hp <= 0.0:
            self.hp = 0.0
            self.alive = False
            self.spear_state = "dead"
            self.corpse_timer = 9.0
            if game is not None:
                if self.hit_by_player and by_player:
                    if hasattr(game, "on_enemy_killed"):
                        game.on_enemy_killed(self, source=self.last_hit_source)
                    # Extra item drop chance ONLY on player kills
                    if hasattr(game, "spawn_drop"):
                        r_drop = random.random()
                        if r_drop < 0.08:
                            game.spawn_drop(self.x, self.y, "item", "elixir")
                        elif r_drop < 0.32:
                            game.spawn_drop(self.x, self.y, "item", "potion_hp")
                # Clear global aggro lock if no living knights are still aggroed
                if not any(
                    getattr(e, "alive", False) and getattr(e, "kind", "") == "spear_knight" and getattr(e, "aggro_player", False)
                    for e in getattr(game, "enemies", ())
                ):
                    game.player_aggro_faction = None
                    game._aggro_switch_fac = None
                    game._aggro_switch_hits = 0
                if not self._dead_reported:
                    self._dead_reported = True
                    if hasattr(game, "_check_highland_skirmish_winner"):
                        game._check_highland_skirmish_winner(self.faction)
        return dmg

    def update(self, dt, game):
        if not self.alive:
            self.corpse_timer = max(0.0, self.corpse_timer - dt)
            return
        p = getattr(game, "player", None)
        if p is None:
            return
        dp = math.hypot(p.x - self.x, p.y - self.y)
        # LOD optimization: pause heavy AI when player is far outside battlefield
        if dp > 740.0 and not self.aggro_player:
            self._lod_acc += dt
            if self._lod_acc < 0.35:
                return
            dt = self._lod_acc
            self._lod_acc = 0.0

        self._anim_t += dt
        anim_rate = 8.5 if self.spear_state == "charge" else (7.0 if self.mounted else 6.0)
        self._anim_f = int(self._anim_t * anim_rate) % (6 if self.mounted and self.spear_state in ("walk", "charge") else 4)
        if self.hit_flash > 0.0:
            self.hit_flash = max(0.0, self.hit_flash - dt)
        if self.attack_cd > 0.0:
            self.attack_cd = max(0.0, self.attack_cd - dt)
        if self.charge_cd > 0.0:
            self.charge_cd = max(0.0, self.charge_cd - dt)

        # Leash check if chasing player too far toward the bridge / keep
        if self.aggro_player:
            self.aggro_timer -= dt
            out_of_field = (
                self.x < self.leash_min_x or self.x > self.leash_max_x + 80.0
                or self.y < self.leash_min_y or self.y > self.leash_max_y
            )
            if dp > 450.0 or out_of_field or self.aggro_timer <= 0.0:
                self.aggro_player = False
                self.aggro_timer = 0.0
                self.target_enemy = None
                if not any(
                    getattr(e, "alive", False) and getattr(e, "kind", "") == "spear_knight" and getattr(e, "aggro_player", False)
                    for e in getattr(game, "enemies", ())
                ):
                    game.player_aggro_faction = None
                    game._aggro_switch_fac = None
                    game._aggro_switch_hits = 0

        # Acquire target (player if aggro, else nearest opposing faction knight)
        tgt = None
        tgt_is_player = False
        if self.aggro_player and dp < 450.0:
            tgt = p
            tgt_is_player = True
        else:
            self.target_scan_t -= dt
            if self.target_enemy is None or not getattr(self.target_enemy, "alive", False) or self.target_scan_t <= 0.0:
                self.target_scan_t = 0.32
                best = None
                best_d2 = 560.0 * 560.0
                for other in getattr(game, "enemies", ()):
                    if other is self or not getattr(other, "alive", False):
                        continue
                    if getattr(other, "kind", "") != "spear_knight":
                        continue
                    if getattr(other, "faction", None) == self.faction:
                        continue
                    d2 = (other.x - self.x) ** 2 + (other.y - self.y) ** 2
                    if d2 < best_d2:
                        best_d2 = d2
                        best = other
                self.target_enemy = best
            tgt = self.target_enemy

        # Combat state machine
        if self.spear_state in ("windup", "attack", "guard", "hit", "dismount"):
            self.spear_timer -= dt
            if self.spear_state == "windup" and self.spear_timer <= 0.0:
                self.spear_state = "attack"
                self.spear_timer = 0.18
                if tgt is not None:
                    dx, dy = tgt.x - self.x, tgt.y - self.y
                    dist = max(0.01, math.hypot(dx, dy))
                    if dist > 26.0:
                        self.x += (dx / dist) * (18.0 if self.mounted else 13.0)
                        self.y += (dy / dist) * (18.0 if self.mounted else 13.0)
                    hit_range = 64.0 if self.mounted else 54.0
                    if dist <= hit_range:
                        if tgt_is_player:
                            if hasattr(game, "damage_player"):
                                game.damage_player(self.damage, self.x, self.y)
                        else:
                            global _SK_NPC_CLASH_COOLDOWN
                            tgt.take_damage(self.damage * 0.65, game=game, source="npc")
                            if dp < 520.0 and getattr(game, "time", 0.0) > _SK_NPC_CLASH_COOLDOWN:
                                _SK_NPC_CLASH_COOLDOWN = game.time + 0.16
                                if hasattr(game, "sfx"):
                                    game.sfx("parry", self.x, self.y, 0.22)
                                if hasattr(game, "burst"):
                                    mx = (self.x + tgt.x) * 0.5
                                    my = (self.y + tgt.y) * 0.5 - (24 if self.mounted else 16)
                                    game.burst(mx, my, 4, (245, 232, 186), 88.0)
                                    if hasattr(game, "add_ring"):
                                        game.add_ring(mx, my, 18, (255, 238, 198), 0.16, 2)
            elif self.spear_state in ("attack", "guard", "hit", "dismount") and self.spear_timer <= 0.0:
                self.spear_state = "idle"
                self.attack_cd = 0.85 if tgt_is_player else random.uniform(0.95, 1.55)
            return

        # Charge rush handling when mounted
        if self.spear_state == "charge":
            self.spear_timer -= dt
            self._dust_t -= dt
            if self._dust_t <= 0.0 and dp < 580.0 and hasattr(game, "burst"):
                self._dust_t = 0.08
                game.burst(self.x, self.y - 2, 2, (196, 180, 152), speed=45.0, life=0.28, size=3.5, kind="dust")
            if tgt is not None:
                dx, dy = tgt.x - self.x, tgt.y - self.y
                dist = max(0.01, math.hypot(dx, dy))
                self.dir = DIR_RIGHT if abs(dx) >= abs(dy) and dx >= 0 else (
                    DIR_LEFT if abs(dx) >= abs(dy) else (DIR_DOWN if dy >= 0 else DIR_UP)
                )
                spd = self.speed * 1.58
                self.x += (dx / dist) * spd * dt
                self.y += (dy / dist) * spd * dt
                if dist <= 58.0:
                    # Heavy cavalry lance impact!
                    self.spear_state = "attack"
                    self.spear_timer = 0.22
                    self.charge_cd = random.uniform(4.2, 6.8)
                    if tgt_is_player:
                        if hasattr(game, "damage_player"):
                            game.damage_player(self.damage * 1.25, self.x, self.y)
                    else:
                        tgt.take_damage(self.damage * 0.95, game=game, crit=True, source="npc")
                        if dp < 540.0:
                            if hasattr(game, "sfx"):
                                game.sfx("parry", self.x, self.y, 0.32)
                            if hasattr(game, "burst"):
                                mx = (self.x + tgt.x) * 0.5
                                my = (self.y + tgt.y) * 0.5 - 24
                                game.burst(mx, my, 7, (255, 224, 156), 125.0)
                                if hasattr(game, "add_ring"):
                                    game.add_ring(mx, my, 28, (255, 232, 180), 0.22, 3)
            if self.spear_timer <= 0.0 or tgt is None or not self.mounted:
                self.spear_state = "idle"
                self.charge_cd = random.uniform(3.8, 6.2)
            # Clamp inside leash area
            max_x = self.leash_max_x + (110.0 if self.aggro_player else 0.0)
            self.x = max(self.leash_min_x, min(max_x, self.x))
            self.y = max(self.leash_min_y, min(self.leash_max_y, self.y))
            return

        # Direct steering + soft separation toward target
        mv_x, mv_y = 0.0, 0.0
        if tgt is not None and (tgt_is_player or dp < 560.0):
            dx, dy = tgt.x - self.x, tgt.y - self.y
            dist = max(0.01, math.hypot(dx, dy))
            self.dir = DIR_RIGHT if abs(dx) >= abs(dy) and dx >= 0 else (
                DIR_LEFT if abs(dx) >= abs(dy) else (DIR_DOWN if dy >= 0 else DIR_UP)
            )
            # Trigger cavalry charge when mounted at mid range
            if self.mounted and self.charge_cd <= 0.0 and 100.0 <= dist <= 240.0 and self.attack_cd <= 0.0:
                self.spear_state = "charge"
                self.spear_timer = 1.05
                self._dust_t = 0.0
                return
            atk_dist = 56.0 if self.mounted else 48.0
            stop_dist = 44.0 if self.mounted else 36.0
            if dist <= atk_dist and self.attack_cd <= 0.0:
                self.spear_state = "windup"
                self.spear_timer = 0.24
                return
            elif dist > stop_dist:
                mv_x = (dx / dist) * self.speed
                mv_y = (dy / dist) * self.speed
                self.spear_state = "walk"
                # Light hoof dust while galloping
                if self.mounted and dp < 520.0:
                    self._dust_t -= dt
                    if self._dust_t <= 0.0 and hasattr(game, "burst"):
                        self._dust_t = 0.24
                        game.burst(self.x, self.y - 2, 1, (186, 172, 146), speed=28.0, life=0.22, size=2.5, kind="dust")
            else:
                self.spear_state = "idle"
        else:
            dx, dy = self.home_x - self.x, self.home_y - self.y
            dist = math.hypot(dx, dy)
            if dist > 28.0:
                spd = self.speed * 1.15
                mv_x = (dx / dist) * spd
                mv_y = (dy / dist) * spd
                self.spear_state = "walk"
            else:
                self.spear_state = "idle"

        # Soft separation against nearby knights so they never stack into one blob
        sep_r = 38.0 if self.mounted else 28.0
        sep_r2 = sep_r * sep_r
        sep_x, sep_y = 0.0, 0.0
        for other in getattr(game, "enemies", ()):
            if other is self or not getattr(other, "alive", False) or getattr(other, "kind", "") != "spear_knight":
                continue
            ox, oy = self.x - other.x, self.y - other.y
            d2 = ox * ox + oy * oy
            if 0.01 < d2 < sep_r2:
                d = math.sqrt(d2)
                push = (sep_r - d) / sep_r
                sep_x += (ox / d) * push * 76.0
                sep_y += (oy / d) * push * 76.0

        nx = self.x + (mv_x + sep_x) * dt
        ny = self.y + (mv_y + sep_y) * dt
        max_x = self.leash_max_x + (110.0 if self.aggro_player else 0.0)
        self.x = max(self.leash_min_x, min(max_x, nx))
        self.y = max(self.leash_min_y, min(self.leash_max_y, ny))

    def draw_custom(self, scr, cx, cy, game=None):
        """Called by Game._draw_enemy() in engine.py — renders Gothic mounted/dismounted knight!"""
        self.draw(scr, cx, cy)

    def draw(self, target, cam_x, cam_y):
        if not self.alive and self.corpse_timer <= 0.0:
            return
        from sprites import spear_knight_surf
        sx = int(self.x - cam_x)
        sy = int(self.y - cam_y)
        if sx < -110 or sy < -110 or sx > SCREEN_W + 110 or sy > SCREEN_H + 110:
            return
        self.facing = self.dir
        self.aggro = self.aggro_player
        st = "dead" if not self.alive else ("hit" if self.hit_flash > 0.04 else self.spear_state)
        horse_low = bool(self.mounted and self.horse_hp < self.horse_max_hp * 0.30)
        surf = spear_knight_surf(
            self.faction, self.dir, st, self._anim_f,
            aggro=self.aggro_player, mounted=self.mounted, horse_variant=self.horse_variant,
            horse_low=horse_low,
        )
        target.blit(surf, (sx - surf.get_width() // 2, sy - surf.get_height() + 8))
        # Subtle HP bar only when aggroed by the player (shows Horse HP in gold/white while mounted, Knight HP when dismounted)
        if self.alive and self.aggro_player and (self.horse_hp < self.horse_max_hp or self.hp < self.max_hp):
            bw = 32 if self.mounted else 26
            by_off = 68 if self.mounted else 52
            pygame.draw.rect(target, (18, 20, 26), (sx - bw // 2, sy - by_off, bw, 4))
            if self.mounted:
                frac = max(0.0, min(1.0, self.horse_hp / max(1.0, self.horse_max_hp)))
                col = (232, 194, 98)
            else:
                frac = max(0.0, min(1.0, self.hp / max(1.0, self.max_hp)))
                col = (68, 152, 248) if self.faction == "blue" else (238, 68, 68)
            pygame.draw.rect(target, col, (sx - bw // 2, sy - by_off, int(bw * frac), 4))

_ENEMY_CLASSES = {
    "slime": Slime, "skeleton": Skeleton, "archer": Archer, "caster": Caster, "brute": Brute,
    "warden": Warden, "hollow_king": HollowKing, "champion_gundyr": ChampionGundyr, "artorias": Artorias, "nolan_highland": NolanHighland,
    "mire_slime": Slime, "bog_skeleton": Skeleton, "marsh_archer": Archer,
    "marsh_caster": Caster, "mire_brute": Brute,
    "mossbound_oathkeeper": Warden, "oakhollow_wyrm": HollowKing,
    "forest_slime": Slime, "forest_archer": Archer,
    "moss_guardian": Brute, "east_elite": Brute, "spear_knight": SpearKnight,
}


def make_enemy(spec, difficulty, game=None):
    kind = spec.get("kind", "skeleton")
    if difficulty is None and game is not None:
        difficulty = getattr(game, "difficulty", None)
    cls = _ENEMY_CLASSES.get(kind, Skeleton)
    e = cls(spec, difficulty)
    if "faction" in spec:
        e.faction = spec["faction"]
        e.name = ("Blue " if e.faction == "blue" else "Red ") + "Spear Knight"
    if "horse_variant" in spec:
        e.horse_variant = int(spec["horse_variant"])
    if spec.get("mini_boss") and kind == "artorias":
        e.mini_boss = True
        e.max_hp = round(e.max_hp * 0.62, 1)
        e.hp = e.max_hp
        e.damage = round(e.damage * 0.72, 1)
        e.boss_subtitle = "Gatekeeper"
        e.name = spec.get("name", "Artorias, Gatekeeper")
        e.xp = 420
    return e


# ----------------------------------------------------------------------------- NPCs
class NPC:
    def __init__(self, spec, sprite_kind=None):
        self.id = spec.get("id", "npc")
        self.name = spec.get("name", "Traveler")
        self.role = spec.get("role", "villager")
        self.kind = sprite_kind or spec.get("kind", "villager_a")
        self.x = float(spec.get("tx", 0.0)) * TILE
        self.y = float(spec.get("ty", 0.0)) * TILE
        self.home_x, self.home_y = self.x, self.y
        self.facing = int(spec.get("dir", DIR_DOWN)) & 3
        self.anim_t = random.random() * 3.0
        self.moving = False
        self.dialogue_open = False
        self.interact_radius = 66.0
        self.idle_t = random.uniform(1.0, 4.0)
        self.gesture_t = 0.0
        self.target = None
        self.solid = False
        self.walk_radius = float(spec.get("patrol_r", 44.0 if self.role in ("villager", "east_elder", "bridge_guard", "herbalist", "east_villager") else 0.0))
        self._tx, self._ty = self.x, self.y
        self._walk_t = 0.0

    def update(self, dt, game):
        self.anim_t += dt * (7.0 if self.moving else 2.2)
        self.gesture_t = max(0.0, self.gesture_t - dt)
        p = getattr(game, "player", None)
        dist_p = math.hypot(p.x - self.x, p.y - self.y) if p is not None else 9999.0
        if dist_p > 950.0 and not self.dialogue_open:
            self.moving = False
            return
        near = p is not None and dist_p <= 92.0
        if self.dialogue_open and p is not None:
            self.moving = False
            self.facing = _dir_from(p.x - self.x, p.y - self.y)
            return
        if self.role == "sparring":
            self.moving = False
            if near and p is not None:
                self.facing = _dir_from(p.x - self.x, p.y - self.y)
            else:
                self.gesture_t = 0.25 if int(self.anim_t * 1.4) % 3 == 0 else 0.0
                if int(self.anim_t * 0.9) % 4 == 0:
                    self.anim_t += dt * 4.0
            return
        if self.walk_radius <= 0.0 or self.role in ("merchant", "blacksmith", "elder", "companion", "priest", "innkeeper"):
            self.moving = False
            if near:
                self.facing = _dir_from(p.x - self.x, p.y - self.y)
            return
        if near:
            self.moving = False
            self.facing = _dir_from(p.x - self.x, p.y - self.y)
            self.idle_t = max(self.idle_t, 1.2)
            self._walk_t = 0.0
            return
        if self._walk_t > 0.0:
            self._walk_t -= dt
            dx, dy = self._tx - self.x, self._ty - self.y
            d = math.hypot(dx, dy)
            if d > 3.0:
                step = min(d, 30.0 * dt)
                nx = self.x + dx / d * step
                ny = self.y + dy / d * step
                probe = pygame.Rect(int(nx - 8), int(ny - 8), 16, 12)
                blocked_npc = False
                for other in getattr(game, "npcs", ()):
                    if other is not self and math.hypot(other.x - nx, other.y - ny) < 22.0:
                        blocked_npc = True
                        break
                if (not blocked_npc
                        and game.world.tile_at_px(nx, ny) not in BLOCK_TILES
                        and not game.world.rect_collides(probe)):
                    self.x, self.y = nx, ny
                    self.facing = _dir_from(dx, dy)
                    self.moving = True
                else:
                    self._walk_t = 0.0
                    self.moving = False
                    self.idle_t = random.uniform(1.5, 3.0)
            else:
                self._walk_t = 0.0
                self.moving = False
                self.idle_t = random.uniform(1.5, 4.0)
            return
        self.moving = False
        self.idle_t -= dt
        if self.idle_t <= 0.0:
            self.idle_t = random.uniform(1.5, 4.0)
            a = random.random() * math.tau
            r = random.uniform(12.0, self.walk_radius)
            tx, ty = self.home_x + math.cos(a) * r, self.home_y + math.sin(a) * r * 0.7
            probe = pygame.Rect(int(tx - 7), int(ty - 7), 14, 14)
            if game.world.tile_at_px(tx, ty) not in BLOCK_TILES and not game.world.rect_collides(probe):
                self._tx, self._ty = tx, ty
                self._walk_t = 1.5
            else:
                self.facing = random.randrange(4)

    def prompt(self, game):
        if self.dialogue_open:
            return None
        p = getattr(game, "player", None)
        if p is None or not p.alive:
            return None
        if math.hypot(p.x - self.x, p.y - self.y) > self.interact_radius:
            return None
        if self.role in ("merchant", "herbalist"):
            return "Trade with %s" % self.name
        if self.role == "blacksmith":
            return "Forge with %s" % self.name
        if self.role == "trainer":
            return "Train with %s" % self.name
        if self.role == "priest":
            return "Receive Blessing (%s)" % self.name
        if self.role == "innkeeper":
            return "Rest & Talk (%s)" % self.name
        return "Talk to %s" % self.name

    def _dialogue(self, game):
        flags = getattr(game, "flags", {})
        if self.role == "trainer":
            if getattr(game, "training_active", False):
                def _stop_train():
                    game.end_training(completed=False)
                return [
                    "Still practicing? LMB strikes (hold ≥0.4s for Heavy), RMB parries (hold to block), Space dashes with i-frames, Q/E uses skills, 1-4 uses potions.",
                    "I'll lift the Fog Gate so you can step back out to the Village Square.",
                ], _stop_train
            def _start_train():
                game.start_training()
            return [
                "Welcome to the Southern Training Camp! Here's every control before facing the x2-lethal foes outside:",
                "• Move: WASD / Arrows  |  Aim: Mouse  |  Interact: F  |  Inventory: I / Tab  |  Pause: Esc",
                "• Combat: LMB basic attack (hold ≥0.4s → Heavy)  |  RMB timed Parry (hold = Block)  |  Space Dash (i-frames)",
                "• Skills & Items: Q / E signature skills  |  1-4 quick potions  |  I'll seal the Fog Gate and summon a safe sparring Slime now!",
            ], _start_train
        _extra_lines = {
            "patron": [
                "Nothing beats a warm mug beneath the thatched roof! Mind the road east — monsters hit twice as hard lately.",
                "If you're rusty on parrying or dashing, head south past the square to Instructor Garrick's Training Camp.",
            ],
            "guard_info": [
                "Keep your shield sharp. Every beast beyond the walls deals double damage now — timed RMB parries save lives.",
                "Garrick runs safe sparring drills in the Training Camp just south of the square.",
            ],
            "herbalist_info": [
                "Dried garlic, mosswort, and green salves — you'll need potions when foes hit twice as hard!",
                "Check the cottage with the mossy roof whenever you pass through town.",
            ],
            "baker_info": [
                "Fresh loaves from the stone oven! Good luck out there — the woods aren't gentle anymore.",
            ],
            "maniac_herald": [
                "Welcome to the Maniac Trial. One rusted blunt blade. No Q/E skills. Every enemy strikes with ruthless x2+ force.",
                "Parry with RMB, dash with Space, and endure until the Hollow King falls.",
            ],
            "commander": [
                "Hold the line, traveler. Fifteen Blue lances clash against fifteen Red beyond the bridge — let them exhaust each other.",
                "Our barracks and training yard stay open if you need to catch your breath before marching north to the Keep Hall.",
            ],
            "fortress_guard": [
                "Highland Keep stands firm behind these three-tile stone walls. No abyss-touched fiend slips past my watch.",
                "Follow the east-west stone avenue straight to the Waterfall Plaza — its pool mends both wounds and mana.",
            ],
            "sparring": [
                "Huff! Keep your guard up and watch the footwork — timed parries break a knight's charge clean!",
                "Captain Corin says whoever beats Houseless Knight Nolan outside the gate earns a seat in the Keep Hall.",
            ],
        }
        if self.role in _extra_lines:
            return _extra_lines[self.role], None
        n_relics = len(getattr(game, "relics", ()))
        met = ("met_" + self.id) in flags
        vael_dead = "hollow_king" in getattr(game, "defeated", set())
        warden_dead = "warden" in getattr(game, "defeated", set())
        visited_east = bool(flags.get("visited_alderbrook", False))
        gate_open = bool(flags.get("gate_open", False))

        if self.role == "elder":
            def _on_elder_close():
                game.flags["met_" + self.id] = True
                if not game.flags.get("elder_gate_open"):
                    if hasattr(game, "unlock_elder_gate"):
                        game.unlock_elder_gate()
                    else:
                        game.flags["elder_gate_open"] = True
            if vael_dead:
                lines = [
                    "The crown lies broken, Ari. Yet a colder quiet rises from behind Vael's throne — the Mirewood portal stirs.",
                    "If you step into Mirewood, watch for the Mossbound Oathkeeper and Artorias, the Abysswalker. The Abyss already claims those woods.",
                    "You have already carried our First Flame further than any since the Hollowing.",
                ]
            elif n_relics >= 3 or gate_open:
                lines = [
                    "All three relics... the Grand Sanctuary seal is broken, east of the Echo Caverns.",
                    "Kael waits in the antechamber. Bring him with you, Ari — Vael was his captain before the First Flame dimmed.",
                    "Rest at campfires and shrines before the final climb. Come back to us when it is done.",
                ]
            elif not met:
                lines = [
                    "Ari! You returned to us. I have lifted the seal on the Upper Bridge Gate so you may cross Silverrun River.",
                    "Three relics bind Vael's Grand Sanctuary: Ash (the Cinder in the Sunken Courtyard), Thorn (the Library of Thorns), and Tide (the Hidden Grotto).",
                    "If you need warm shelter or herbs before the ruins, take the south forest trail across the small timber bridge to Alderbrook.",
                ]
            else:
                lines = [
                    "Relics gathered: %d of 3. The Upper Bridge Gate stands open for you." % n_relics,
                    "The Cinder waits past the bridge with The Oathbroken; Thornheart lies in the Library of Thorns; Tideglass sleeps in the Hidden Grotto.",
                    "South of the Whispering Forest you will also find Alderbrook — a quiet frontier town with supplies and news.",
                ]
            return lines, _on_elder_close

        if self.role == "east_elder":
            if vael_dead:
                lines = [
                    "Word reached our bridge at dawn — Vael, the Hollow King, has fallen by your hand.",
                    "Yet Mirewood wakes behind his shattered throne. Artorias, the Abysswalker, keeps a silent vigil in the rotting hollow.",
                    "Rest by Alderbrook's hearth whenever the road grows cold, Ari.",
                ]
            elif warden_dead:
                lines = [
                    "So The Oathbroken sleeps at last, and the Cinder burns again. You walk the true path of the First Flame.",
                    "Seek Thorn and Tide next to break the Grand Sanctuary seal. Beyond the tombs south of here lies Mossdeep Sepulcher.",
                    "Its cyan lanterns tell the truth of Vael's fall — and of Mirewood, where the old roots remember everything.",
                ]
            else:
                lines = [
                    "Welcome to Alderbrook, traveler. Amber lanterns guard our timber bridge; beyond the woods to the east, the forest grows sharp and wild.",
                    "Elder Mara up north holds the key to the upper bridge, where The Oathbroken guards the Cinder of the First Flame.",
                    "If you walk south through Mossdeep Sepulcher, heed the stele beneath the cyan lamps. It remembers how Vael lost his crown.",
                ]
            return lines, (lambda: (game.flags.__setitem__("met_" + self.id, True), game.flags.__setitem__("visited_alderbrook", True)))

        if self.role == "bridge_guard":
            if vael_dead:
                lines = [
                    "The river feels calmer since Vael fell. Still, I keep my spear ready for whatever drifts out of the east woods.",
                    "Mirewood is no place for a dull blade — check in with Maren before you cross back.",
                ]
            elif warden_dead:
                lines = [
                    "Heard you felled The Oathbroken. That iron gate won't hold the likes of you for long.",
                    "Keep to the lantern light on the east trail. Moss Guardians and Deepwood Archers guard the hidden chest out there.",
                ]
            else:
                lines = [
                    "Bridge holds steady, traveler. No beast crosses Alderbrook's lanterns on my watch.",
                    "Stay inside the stone square if you're catching your breath. The wilds past our eastern fence aren't friendly.",
                ]
            return lines, (lambda: game.flags.__setitem__("met_" + self.id, True))

        if self.role == "east_villager":
            if vael_dead:
                lines = [
                    "People are lighting extra lanterns tonight. After Vael fell, even the frogs in Silverrun quieted down.",
                    "If you head back behind the sanctuary throne, they say a road to Mirewood opened up. Sounds dreadful.",
                ]
            elif n_relics >= 1:
                lines = [
                    "You're carrying %d of the three relics already? Elder Mara wasn't joking about you." % n_relics,
                    "South-west across the river is Mossdeep Sepulcher. Follow the cyan lamps if you ever dare.",
                ]
            else:
                lines = [
                    "Quiet down here compared to the upper ruins. Just timber, mossy stone, and the sound of Silverrun River.",
                    "If you're searching for supplies, check behind the south bank below our bridge — I saw an old chest half-hidden in the reeds.",
                ]
            return lines, (lambda: game.flags.__setitem__("met_" + self.id, True))

        if self.id == "alder_baker":
            return [
                "Fresh hearth-bread's out at dawn! Nothing warms a pilgrim faster than flour, fire, and quiet company.",
                "If you're heading into the east woods, stock up with Maren first. Those Moss Guardians don't share.",
            ], (lambda: game.flags.__setitem__("met_" + self.id, True))
        if self.id == "alder_scout":
            return [
                "Just got back from the eastern ridge. The Briar Sentinel is still patrolling the stone clearing near the hidden chest.",
                "Stay light on your feet — Deepwood Archers aim fast through the branches.",
            ], (lambda: game.flags.__setitem__("met_" + self.id, True))
        if self.id == "alder_scholar":
            return [
                "I'm cataloguing every boundary stone along Silverrun River. Notice the lantern rule: amber for the living, cyan for the dead.",
                "When all three relics — Ash, Thorn, and Tide — meet at the Grand Sanctuary, the fog sealing Vael will finally yield.",
            ], (lambda: game.flags.__setitem__("met_" + self.id, True))
        if self.id == "vil_guard":
            if not flags.get("elder_gate_open"):
                return [
                    "Hold up, Ari. Elder Mara has sealed the Upper Bridge Gate until you speak with her in the square.",
                    "Once she lifts the seal, watch the fog gates at the Sunken Courtyard — arrows won't pierce the mist from outside!",
                ], (lambda: game.flags.__setitem__("met_" + self.id, True))
            return [
                "Gate's open. Step clean through the fog when you're ready to face The Oathbroken — no cheesing from the bridge!",
                "Keep your parry ready and stay inside the courtyard walls.",
            ], (lambda: game.flags.__setitem__("met_" + self.id, True))
        if self.id == "vil_hunter":
            return [
                "Follow the forest trail south-east and cross the timber bridge to reach Alderbrook. Good folk, warm hearth, extra stalls.",
                "South of the glade lies Mossdeep Sepulcher — tread carefully beneath the cyan lamps.",
            ], (lambda: game.flags.__setitem__("met_" + self.id, True))

        if self.id == "tomas":
            lines = [
                "Hold the left button to wind up a heavy blow, then let go. It empties a little stamina, but it staggers anything smaller than an ogre.",
                "Tap right-click just as a blade falls and you will parry it clean. Hold it down and you simply block — steadier, but it drains stamina.",
                "And remember Space. You cannot be touched while dashing, so save it for the hit you know is coming.",
            ]
        elif self.id == "nessa":
            lines = [
                "My grandmother swore she saw blue light under the waterfall, past the old bridge. Nobody who went looking for the pool ever came back dry.",
                "If you find a waystone, lay your hand on it. Once woken it will carry you back whenever you rest enough to call it.",
            ]
        elif self.id == "bran":
            lines = [
                "The Warden in the courtyard was a knight once, same as you. Now he guards the Cinder and remembers no oaths but that one.",
                "The crystals in the caverns hum when the Hollow King stirs. Keep near brazier light, lad — the dark down there bites deeper than any blade.",
            ]
        else:
            lines = ["Fine weather for it, if you ask me. Mind the roads past the bridge."]
        return lines, (lambda: game.flags.__setitem__("met_" + self.id, True))

    def interact(self, game):
        if self.role in ("merchant", "herbalist"):
            game.open_shop()
            return
        if self.role == "blacksmith":
            game.open_blacksmith()
            return
        if self.role == "priest":
            p = getattr(game, "player", None)
            if p is not None:
                self.facing = _dir_from(p.x - self.x, p.y - self.y)
                p.hp = p.max_hp
                if hasattr(p, "mp") and hasattr(p, "max_mp"):
                    p.mp = p.max_mp
                # Clear common negative status effects safely
                for attr in ("poison_t", "burn_t", "bleed_t", "slow_t", "stun_t", "vuln_t", "curse_t"):
                    if hasattr(p, attr):
                        setattr(p, attr, 0.0)
                if hasattr(game, "spawn_text"):
                    game.spawn_text(p.x, p.y - 44, "Full Restore!", (148, 255, 198), 20, False)
                if hasattr(game, "burst"):
                    game.burst(p.x, p.y - 20, 22, (255, 232, 148), speed=120.0, life=0.55, glow=True)
                if hasattr(game, "notify"):
                    game.notify("Brother Halden restored your HP, MP, and purged all ailments.", (168, 255, 212))
            self.gesture_t = 1.0
            game.open_dialogue(self.name, [
                "May the waters of Highland Keep wash away your weariness and shadow.",
                "Your health, mana, and spirit are fully restored. Go with courage, traveler.",
            ], portrait=self.kind, portrait_meta={"role": self.role, "variant": 1 if str(getattr(self, "id", "")).endswith(("_s", "1b", "2b")) else 0})
            return
        if self.role == "innkeeper":
            p = getattr(game, "player", None)
            if p is not None:
                self.facing = _dir_from(p.x - self.x, p.y - self.y)
                p.hp = p.max_hp
                if hasattr(p, "mp") and hasattr(p, "max_mp"):
                    p.mp = p.max_mp
                if hasattr(game, "spawn_text"):
                    game.spawn_text(p.x, p.y - 44, "Rested!", (255, 226, 140), 18, False)
                if hasattr(game, "notify"):
                    game.notify("Warm hearth & ale at the Silver Boar Inn restored HP and MP.", (255, 222, 148))
            self.gesture_t = 1.0
            game.open_dialogue(self.name, [
                "Welcome to the Silver Boar Inn! Best hearth and spiced stew east of the moat.",
                "Take a breather by the fire — you're back at full strength whenever you're ready.",
            ], portrait=self.kind, portrait_meta={"role": self.role, "variant": 1 if str(getattr(self, "id", "")).endswith(("_s", "1b", "2b")) else 0})
            return
        p = getattr(game, "player", None)
        if p is not None:
            self.facing = _dir_from(p.x - self.x, p.y - self.y)
        self.gesture_t = 1.0
        lines, on_close = self._dialogue(game)
        game.open_dialogue(self.name, lines, portrait=self.kind, on_close=on_close, portrait_meta={"role": self.role, "variant": 1 if str(getattr(self, "id", "")).endswith(("_s", "1b", "2b")) else 0})


class Companion(NPC):
    def __init__(self, spec, sprite_kind=None):
        super().__init__(spec, sprite_kind or "companion")
        self.role = "companion"
        self.joined = False
        self.interact_radius = 68.0
        self.walk_radius = 0.0
        self.shoot_cd = 0.5
        self.lost_t = 0.0
        self.after_t = 0.0
        self.alive = True

    def _relics_done(self, game):
        return len(getattr(game, "relics", ())) >= 3

    def prompt(self, game):
        if self.joined or self.dialogue_open:
            return None
        p = getattr(game, "player", None)
        if p is None or not p.alive:
            return None
        if math.hypot(p.x - self.x, p.y - self.y) > self.interact_radius:
            return None
        return "Recruit Kael" if self._relics_done(game) else "Speak with Kael"

    def interact(self, game):
        if self.joined:
            return
        p = getattr(game, "player", None)
        if p is not None:
            self.facing = _dir_from(p.x - self.x, p.y - self.y)
        self.gesture_t = 1.0
        if self._relics_done(game):
            lines = [
                "So the relics chose a living bearer after all. I am Kael, last blade of the citadel guard — I swore to finish Vael when the crown hollowed him.",
                "The sanctuary gate is open. My bow and my oath are yours, Ari. Lead on.",
            ]
            game.open_dialogue(self.name, lines, portrait=self.kind, on_close=lambda: self._join(game))
        else:
            lines = [
                "Three relics unseal the sanctuary gate: the Cinder, the Thornheart and the Tideglass. The gate will not yield to anything less.",
                "Bring all three to me, and I will walk beside you into the Grand Sanctuary. Until then I keep my vigil here.",
            ]
            game.open_dialogue(self.name, lines, portrait=self.kind,
                               on_close=lambda: game.flags.__setitem__("met_" + self.id, True))

    def _join(self, game):
        if self.joined:
            return
        self.joined = True
        game.flags["companion_joined"] = True
        p = getattr(game, "player", None)
        if p is not None:
            p.heal(p.max_hp * 0.25)
            p.restore_mp(p.max_mp * 0.25)
        game.notify("Kael joined your cause!", (140, 220, 255))
        game.sfx("level_up", self.x, self.y, 0.7)
        game.add_ring(self.x, self.y - 12.0, 54, (140, 220, 255), 0.45, 4)
        game.burst(self.x, self.y - 18.0, 20, (140, 220, 255), speed=150.0, life=0.5, glow=True)

    def _comp_move(self, game, dx, dy):
        rect = pygame.Rect(int(self.x - 7), int(self.y - 9), 14, 9)
        nx, ny = game.world.move_rect(rect, dx, dy, extra=game.solid_extras())
        self.x = nx + 7.0
        self.y = ny + 9.0

    def _warp_near(self, game, p):
        for off in ((30.0, 16.0), (-30.0, 16.0), (0.0, 26.0), (44.0, -8.0), (-44.0, -8.0)):
            tx, ty = p.x + off[0], p.y + off[1]
            probe = pygame.Rect(int(tx - 7), int(ty - 9), 14, 9)
            if game.world.tile_at_px(tx, ty) not in BLOCK_TILES and not game.world.rect_collides(probe):
                self.x, self.y = tx, ty
                self.lost_t = 0.0
                return True
        return False

    def update(self, dt, game):
        if not self.joined:
            self.gesture_t = max(0.0, self.gesture_t - dt)
            if game.flags.get("companion_joined"):
                self.joined = True
            else:
                super().update(dt, game)
                return
        self.anim_t += dt * (8.5 if self.moving else 2.2)
        self.gesture_t = max(0.0, self.gesture_t - dt)
        self.shoot_cd = max(0.0, self.shoot_cd - dt)
        self.dialogue_open = False
        p = getattr(game, "player", None)
        if p is None or not p.alive:
            self.moving = False
            return
        dx, dy = p.x - self.x, p.y - self.y
        dist = math.hypot(dx, dy)
        if dist > 760.0:
            self._warp_near(game, p)
            dist = math.hypot(p.x - self.x, p.y - self.y)
        e = game.get_nearest_enemy(self.x, self.y, 335.0)
        self.target = e
        if e is not None:
            ex, ey = e.x - self.x, e.y - (self.y - 15.0)
            ed = math.hypot(ex, ey) or 1.0
            self.facing = _dir_from(ex, ey)
            if dist > 104.0:
                if dist > 1.0:
                    self._comp_move(game, dx / dist * 198.0 * dt, dy / dist * 198.0 * dt)
                self.moving = True
            else:
                self.moving = False
            if self.shoot_cd <= 0.0 and ed < 335.0 and not self._line_blocked(game, ex, ey, ed):
                self.shoot_cd = 0.74
                self.gesture_t = 0.22
                dmg = 9.0 + p.level * 2.2 + p.attack_power * 0.26
                game.spawn_projectile("arrow", self.x + ex / ed * 14.0, self.y - 15.0 + ey / ed * 14.0,
                                      ex / ed * 570.0, ey / ed * 570.0, dmg, "player", radius=5.0, life=0.85)
                game.sfx("bow", self.x, self.y, 0.5)
            self.lost_t = 0.0
        else:
            if dist > 58.0:
                self._comp_move(game, dx / dist * 204.0 * dt, dy / dist * 204.0 * dt)
                self.moving = True
            else:
                self.moving = False
            if dist > 300.0:
                self.lost_t += dt
                if self.lost_t > 1.4:
                    self._warp_near(game, p)
            else:
                self.lost_t = 0.0

    def _line_blocked(self, game, ex, ey, ed):
        steps = max(1, int(ed / 32.0))
        for i in range(1, steps):
            t = i / steps
            tx = int((self.x + ex * t) // TILE)
            ty = int((self.y - 15.0 + ey * t) // TILE)
            if game.world.tile_blocked(tx, ty):
                return True
        return False


# ----------------------------------------------------------------------------- interactables
class Interactable:
    kind = "waystone"
    solid = True
    prompt_radius = 64.0

    def _init_spec(self, spec):
        self.id = spec.get("id", self.kind)
        self.name = spec.get("name", str(self.id).replace("_", " ").title())
        self.tx = float(spec.get("tx", 0.0))
        self.ty = float(spec.get("ty", 0.0))
        self.x, self.y = self.tx * TILE, self.ty * TILE
        self.zone = spec.get("zone", 0)
        self.variant = 0
        self.anim_t = random.random() * 2.0
        self.glow_t = 0.0
        self.spec = spec

    def _near(self, game, radius=None):
        p = getattr(game, "player", None)
        if p is None or not p.alive:
            return False
        r = self.prompt_radius if radius is None else radius
        return math.hypot(p.x - self.x, p.y - (self.y - 6.0)) <= r

    def frame(self):
        info = PROP_FRAMES.get(self.kind)
        if not info or info[1] <= 0:
            return 0
        return int(self.anim_t * info[1]) % max(1, info[0])

    def update(self, dt, game):
        self.anim_t += dt
        self.glow_t = max(0.0, self.glow_t - dt)

    def prompt(self, game):
        return None

    def interact(self, game):
        pass


class Waystone(Interactable):
    kind = "waystone"
    prompt_radius = 66.0

    def __init__(self, spec):
        self._init_spec(spec)
        self.unlocked = bool(spec.get("unlocked", False))
        self.variant = 1 if self.unlocked else 0

    def update(self, dt, game):
        self.anim_t += dt
        if not self.unlocked and self.id in game.waystones_unlocked:
            self.unlocked = True
        self.variant = 1 if self.unlocked else 0

    def prompt(self, game):
        if not self._near(game):
            return None
        if self.unlocked:
            return "Travel from %s" % self.name
        return "Attune %s" % self.name

    def attune(self, game):
        first = self.id not in game.waystones_unlocked
        self.unlocked = True
        self.variant = 1
        game.waystones_unlocked.add(self.id)
        if first:
            self.glow_t = 0.7
            game.notify("%s awakened." % self.name, (140, 220, 255))
            game.sfx("travel", self.x, self.y)
            game.add_ring(self.x, self.y - 14.0, 62, (120, 220, 255), 0.5, 5)
            game.burst(self.x, self.y - 26.0, 24, (140, 220, 255), speed=150.0, life=0.6, glow=True)
        return first

    def interact(self, game):
        first = self.attune(game)
        if first:
            game.save_game()
        game.open_travel(self)


class Campfire(Interactable):
    kind = "campfire"
    prompt_radius = 70.0

    def __init__(self, spec):
        self._init_spec(spec)
        self.lit = True
        self.rests = 0

    def prompt(self, game):
        if not self._near(game):
            return None
        return "Rest at %s (heal & save)" % self.name

    def interact(self, game):
        p = game.player
        if p is None or not p.alive:
            return
        p.hp, p.mp, p.stamina = float(p.max_hp), float(p.max_mp), float(p.max_stamina)
        self.rests += 1
        self.glow_t = 0.6
        game.sfx("campfire", self.x, self.y)
        game.add_ring(self.x, self.y - 8.0, 58, (255, 180, 90), 0.5, 5)
        game.burst(self.x, self.y - 16.0, 22, (255, 180, 90), speed=120.0, life=0.7, size=3, glow=True)
        game.spawn_text(p.x, p.y - 46.0, "RESTED", (255, 214, 150), 18)
        reset_n = game.respawn_zone_enemies(center_zone=self.zone) if hasattr(game, "respawn_zone_enemies") else 0
        game.save_game()
        if hasattr(game, "start_loading"):
            vi = game._is_vi() if hasattr(game, "_is_vi") else False
            title = ("Đang nghỉ tại %s" if vi else "Resting at %s") % self.name
            sub = (
                ("Đã hồi phục · %d quái khu vực hồi sinh" % reset_n) if vi
                else ("Restored & saved · %d nearby foes stirred" % reset_n)
            )
            game.start_loading(title, sub, dur=1.2, kind="campfire")
        game.notify("Rested at %s. Fully restored; progress saved." % self.name, (255, 214, 150))


class Shrine(Interactable):
    kind = "shrine"
    prompt_radius = 72.0

    def __init__(self, spec):
        self._init_spec(spec)
        self.used_t = 99.0
        self.used = False

    def update(self, dt, game):
        self.anim_t += dt
        self.used_t = min(99.0, self.used_t + dt)
        self.glow_t = max(0.0, self.glow_t - dt)
        if not self.used and game.flags.get("shrine_" + self.id):
            self.used = True
        self.variant = 1 if self.used else 0

    def prompt(self, game):
        if not self._near(game):
            return None
        if self.used:
            return "Pray at %s (rest & save)" % self.name
        return "Pray at %s (blessing)" % self.name

    def interact(self, game):
        p = game.player
        if p is None or not p.alive:
            return
        first = not self.used
        self.used = True
        self.used_t = 0.0
        self.variant = 1
        self.glow_t = 0.7
        game.flags["shrine_" + self.id] = True
        if first:
            p.relic_power += 0.08
            p.relic_guard += 1
            p.recalc()
            game.notify("Blessing of %s: +8%% power, +1 defense. Progress saved." % self.name, (255, 226, 150))
            game.add_ring(self.x, self.y - 16.0, 86, (255, 226, 150), 0.6, 6)
            game.burst(self.x, self.y - 26.0, 28, (255, 226, 150), speed=160.0, life=0.7, glow=True)
            game.sfx("relic", self.x, self.y)
        else:
            game.notify("Restored at %s. Progress saved." % self.name, (255, 226, 150))
            game.sfx("shrine", self.x, self.y, 0.8)
        p.hp, p.mp, p.stamina = float(p.max_hp), float(p.max_mp), float(p.max_stamina)
        game.spawn_text(p.x, p.y - 46.0, "BLESSED" if first else "RESTED", (255, 226, 150), 18)
        game.save_game()


class Chest(Interactable):
    kind = "chest"
    prompt_radius = 58.0

    def __init__(self, spec):
        self._init_spec(spec)
        self.opened = False
        self.loot = list(spec.get("loot", []))
        self.gold = int(spec.get("gold", random.randint(20, 38)))

    def update(self, dt, game):
        self.anim_t += dt
        self.glow_t = max(0.0, self.glow_t - dt)
        if not self.opened and game.flags.get("chest_" + self.id):
            self.opened = True
        self.variant = 1 if self.opened else 0

    def prompt(self, game):
        if self.opened or not self._near(game):
            return None
        return "Open chest"

    def interact(self, game):
        if self.opened:
            return
        self.opened = True
        self.variant = 1
        self.glow_t = 0.6
        game.flags["chest_" + self.id] = True
        game.sfx("chest", self.x, self.y)
        game.burst(self.x, self.y - 14.0, 22, (255, 220, 130), speed=160.0, life=0.6, grav=180.0, glow=True)
        game.add_ring(self.x, self.y - 10.0, 46, (255, 220, 130), 0.4, 4)
        p = getattr(game, "player", None)
        base_a = math.atan2(p.y - self.y, p.x - self.x) if p is not None else math.pi * 0.5
        world = getattr(game, "world", None)
        extra = game.solid_extras() if hasattr(game, "solid_extras") else None

        def _chest_vec(spd_lo, spd_hi):
            for _try in range(6):
                a = base_a + random.uniform(-0.85, 0.85)
                s = random.uniform(spd_lo, spd_hi)
                tx = self.x + math.cos(a) * 14.0
                ty = self.y + math.sin(a) * 10.0
                if world is None or not drop_is_blocked(world, tx, ty, extra):
                    return (a, s)
            return (base_a, random.uniform(spd_lo, spd_hi))

        chunks = max(1, min(6, self.gold // 5))
        each = max(1, self.gold // chunks)
        for _ in range(chunks):
            a, s = _chest_vec(55.0, 105.0)
            game.spawn_drop(self.x + math.cos(a) * 8.0, self.y + math.sin(a) * 6.0, "gold", each, math.cos(a) * s, math.sin(a) * s * 0.72)
        for key, n in self.loot:
            for _ in range(int(n)):
                a, s = _chest_vec(62.0, 112.0)
                game.spawn_drop(self.x + math.cos(a) * 8.0, self.y + math.sin(a) * 6.0, "item", key, math.cos(a) * s, math.sin(a) * s * 0.72)
        game.notify("Chest opened.", (255, 220, 130))


class RelicPedestal(Interactable):
    prompt_radius = 66.0

    def __init__(self, spec):
        self.kind = "relic_pedestal" if spec.get("kind") == "pedestal" else "chest"
        self._init_spec(spec)
        self.relic_key = spec.get("relic_key", str(self.id).replace("relic_", ""))
        self.guardian = spec.get("guardian")
        self.icon = spec.get("icon", "relic_" + self.relic_key)
        self.loot = list(spec.get("loot", []))
        self.taken = False
        self.active = False
        self._was_active = False
        self.variant = 1 if self.kind == "relic_pedestal" else 0

    def update(self, dt, game):
        self.anim_t += dt
        self.glow_t = max(0.0, self.glow_t - dt)
        if not self.taken and game.flags.get("relic_" + self.relic_key):
            self.taken = True
        g = self.guardian
        self.active = (not self.taken) and (not g or g in game.defeated)
        if self.active and not self._was_active:
            game.add_ring(self.x, self.y - 22.0, 58, (255, 226, 150), 0.55, 5)
            game.burst(self.x, self.y - 30.0, 22, (255, 226, 150), speed=130.0, life=0.7, glow=True)
            game.sfx("relic", self.x, self.y, 0.8)
            game.notify("%s is unsealed." % self.name, (255, 226, 150))
        self._was_active = self.active
        if self.kind == "relic_pedestal":
            self.variant = 1 if not self.taken else 0
        else:
            self.variant = 1 if self.taken else 0

    def prompt(self, game):
        if self.taken or not self.active or not self._near(game):
            return None
        return "Take %s" % self.name

    def interact(self, game):
        if self.taken or not self.active:
            return
        self.taken = True
        self.active = False
        self.glow_t = 0.8
        self.variant = 1 if self.kind == "chest" else 0
        game.flags["relic_" + self.relic_key] = True
        game.collect_relic(self)


class Gate(Interactable):
    kind = "gate_sealed"
    solid = False

    def __init__(self, spec):
        self.id = spec.get("id", "gate")
        self.name = spec.get("name", "Sealed Gate")
        self.x = float(spec.get("x", 0.0))
        self.y = float(spec.get("y", 0.0))
        r = spec.get("rect")
        if r is not None:
            self.rect = pygame.Rect(int(r.x), int(r.y), int(r.w), int(r.h))
        else:
            self.rect = pygame.Rect(int(self.x - 16), int(self.y - 64), 32, 128)
        self.zone = spec.get("zone", 0)
        self.req = spec.get("req", None)
        self.fog = bool(spec.get("fog", False))
        self.boss_id = spec.get("boss", None)
        self.training = bool(spec.get("training", False))
        self.always_unlocked_entry = bool(spec.get("always_unlocked_entry", False))
        self.locked = False
        self._relic_open = False
        self.opened = False
        self.variant = 0
        self.anim_t = 0.0
        self.glow_t = 0.0
        self.shake_t = 0.0
        self.open_anim = 0.0
        self.prompt_radius = 86.0 if self.req == "elder_mara" else 0.0

    def update(self, dt, game):
        self.anim_t += dt
        if self.shake_t > 0.0:
            self.shake_t = max(0.0, self.shake_t - dt)
        if self.open_anim > 0.0:
            self.open_anim = max(0.0, self.open_anim - dt * 1.4)
        if self.training:
            want_lock = bool(getattr(game, "training_active", False))
            self.locked = want_lock
            self.opened = not want_lock
            return
        if self.fog and self.boss_id:
            if self.boss_id in getattr(game, "defeated", set()):
                if not self.opened:
                    self.opened = True
                    self.locked = False
                    self.open_anim = 1.0
                return
            boss_locked = False
            for e in getattr(game, "enemies", ()):
                if getattr(e, "id", None) == self.boss_id and getattr(e, "alive", False) and getattr(e, "arena_lock", False):
                    boss_locked = True
                    break
            self.locked = boss_locked
            if self.boss_id == "hollow_king":
                self._relic_open = True if self.always_unlocked_entry else bool(game.flags.get("gate_open", False))
            else:
                self.opened = False
            return
        flag_key = "elder_gate_open" if self.req == "elder_mara" else "gate_open"
        if not self.opened and game.flags.get(flag_key):
            self.opened = True

    def frame(self):
        return 0

    def is_solid(self):
        if self.training:
            return bool(self.locked)
        if self.opened:
            return False
        if self.fog and self.boss_id:
            if self.boss_id == "hollow_king" and not getattr(self, "_relic_open", True):
                return True
            return bool(self.locked)
        return True

    def prompt(self, game):
        if self.opened or self.req != "elder_mara":
            return None
        p = getattr(game, "player", None)
        if p is None or not p.alive:
            return None
        cx, cy = self.rect.centerx, self.rect.centery
        if math.hypot(p.x - cx, p.y - cy) <= 92.0:
            return "Speak to Elder Mara in the Village first"
        return None

    def interact(self, game):
        if self.opened or self.req != "elder_mara":
            return
        self.shake_t = 0.32
        game.sfx("ui_back", self.x, self.y, 0.7)
        game.notify("Speak to Elder Mara in the Village first.", (255, 206, 132))

    def open(self, game):
        if self.opened:
            return
        if self.fog and self.boss_id == "hollow_king":
            self._relic_open = True
            game.flags["gate_open"] = True
            self.glow_t = 1.0
            self.open_anim = 1.0
        else:
            self.opened = True
            flag_key = "elder_gate_open" if self.req == "elder_mara" else "gate_open"
            game.flags[flag_key] = True
            self.glow_t = 1.0
            self.open_anim = 1.0
        game.sfx("gate", self.x, self.y)
        game.shake(10.0)
        game.add_ring(self.x, self.y - 64.0, 124, (255, 220, 150), 0.7, 8)
        game.add_ring(self.x, self.y - 64.0, 70, (255, 240, 210), 0.5, 4)
        game.burst(self.x, self.y - 64.0, 44, (255, 220, 150), speed=260.0, life=0.8, grav=120.0, glow=True)
        game.notify("%s grinds open." % self.name, (255, 220, 150))


# ==== END OF ENTITIES ====









class LoreStele(Interactable):
    """Ancient readable stone stele sharing lore across Map 1 & Mirewood."""
    kind = "obelisk"
    prompt_radius = 74.0

    def __init__(self, spec):
        self._init_spec(spec)
        self.name = spec.get("name", "Ancient Stele")
        self.lines = list(spec.get("lines", ("The carved runes are worn by moss and rain.",)))
        self.used = False

    def prompt(self, game):
        return "[F] Read %s" % self.name if self._near(game) else None

    def interact(self, game):
        game.sfx("ui_open", self.x, self.y)
        game.open_dialogue(self.name, list(self.lines), portrait="gravestone")
