"""Pure-Python game core for Memorias (Kivy Android port).

Zero rendering or third-party dependencies so it stays fast and lightweight
on 2 GB RAM Android devices and can be unit-tested cleanly off-device.

Regions: citadel, highland, mirewood
Fixed-timestep safe: GameCore.update(raw_dt) always clamps dt <= 0.05s.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
import math
import random
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

MAX_DT: float = 0.05
SAVE_SCHEMA_VERSION: int = 1
QUICK_SLOT_COUNT: int = 4
MAX_UPGRADE_LEVEL: int = 5
DEFAULT_INTERACT_RADIUS: float = 58.0
DEFAULT_LOOT_RADIUS: float = 42.0
DEFAULT_SLEEP_DISTANCE: float = 760.0  # Off-screen AI sleep threshold (world units)

REGIONS: Tuple[str, ...] = ("citadel", "highland", "mirewood")


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------


class PlayerClass(str, Enum):
    KNIGHT = "knight"
    MAGE = "mage"
    RANGER = "ranger"


class EquipmentSlot(str, Enum):
    WEAPON = "weapon"
    ARMOR = "armor"
    ACCESSORY = "accessory"


class ItemCategory(str, Enum):
    CONSUMABLE = "consumable"
    WEAPON = "weapon"
    ARMOR = "armor"
    ACCESSORY = "accessory"
    MATERIAL = "material"
    RELIC = "relic"
    KEY = "key"


class AIState(str, Enum):
    SLEEP = "sleep"
    PATROL = "patrol"
    CHASE = "chase"
    WINDUP = "windup"
    ATTACK = "attack"
    RECOVER = "recover"
    STAGGERED = "staggered"
    DEAD = "dead"


class InteractableType(str, Enum):
    CAMPFIRE = "campfire"
    WAYSTONE = "waystone"
    SHRINE = "shrine"
    CHEST = "chest"
    RELIC_PEDESTAL = "relic_pedestal"
    GATE = "gate"
    PORTAL = "portal"


class NPCRole(str, Enum):
    DIALOGUE = "dialogue"
    SHOP = "shop"
    BLACKSMITH = "blacksmith"


class GamePhase(str, Enum):
    PLAYING = "playing"
    DIALOGUE = "dialogue"
    SHOP = "shop"
    BLACKSMITH = "blacksmith"
    WAYSTONE = "waystone"
    LEVEL_UP_BOON = "level_up_boon"
    DEAD = "dead"


# ---------------------------------------------------------------------------
# Math / Geometry helpers
# ---------------------------------------------------------------------------


def clamp(value: float, lo: float, hi: float) -> float:
    if value < lo:
        return lo
    if value > hi:
        return hi
    return value


def dist_sq(ax: float, ay: float, bx: float, by: float) -> float:
    dx = bx - ax
    dy = by - ay
    return dx * dx + dy * dy


def normalize(dx: float, dy: float) -> Tuple[float, float]:
    length = math.hypot(dx, dy)
    if length <= 1e-6:
        return 1.0, 0.0
    return dx / length, dy / length


# ---------------------------------------------------------------------------
# Lightweight event bus (consumed by Kivy renderer / audio / HUD)
# ---------------------------------------------------------------------------


@dataclass(slots=True)
class GameEvent:
    kind: str
    payload: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {"kind": self.kind, "payload": self.payload}


# ---------------------------------------------------------------------------
# Static Definitions (Classes, Boons, Items, Skills)
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class SkillDef:
    id: str
    name: str
    slot: str  # "Q" or "E"
    mp_cost: float
    stamina_cost: float
    cooldown: float
    power_mult: float
    range_units: float
    description: str


@dataclass(frozen=True, slots=True)
class ClassDef:
    cls: PlayerClass
    name: str
    base_hp: float
    base_stamina: float
    base_mp: float
    base_atk: float
    base_def: float
    base_crit: float
    move_speed: float
    hp_per_lvl: float
    stamina_per_lvl: float
    mp_per_lvl: float
    atk_per_lvl: float
    def_per_lvl: float
    attack_range: float
    attack_is_ranged: bool
    attack_stamina_cost: float
    attack_cooldown: float
    skill_q: SkillDef
    skill_e: SkillDef
    starter_weapon: str
    starter_armor: str
    starter_quick_slots: Tuple[Optional[str], Optional[str], Optional[str], Optional[str]]


CLASS_DEFS: Dict[PlayerClass, ClassDef] = {
    PlayerClass.KNIGHT: ClassDef(
        cls=PlayerClass.KNIGHT,
        name="Knight",
        base_hp=140.0,
        base_stamina=110.0,
        base_mp=45.0,
        base_atk=18.0,
        base_def=10.0,
        base_crit=0.10,
        move_speed=175.0,
        hp_per_lvl=20.0,
        stamina_per_lvl=8.0,
        mp_per_lvl=5.0,
        atk_per_lvl=3.5,
        def_per_lvl=2.0,
        attack_range=64.0,
        attack_is_ranged=False,
        attack_stamina_cost=12.0,
        attack_cooldown=0.34,
        skill_q=SkillDef(
            id="shield_charge",
            name="Shield Charge",
            slot="Q",
            mp_cost=10.0,
            stamina_cost=18.0,
            cooldown=5.0,
            power_mult=1.65,
            range_units=120.0,
            description="Lunge forward with your shield, dealing damage and staggering foes.",
        ),
        skill_e=SkillDef(
            id="sunbreaker_cleave",
            name="Sunbreaker Cleave",
            slot="E",
            mp_cost=20.0,
            stamina_cost=22.0,
            cooldown=8.0,
            power_mult=2.40,
            range_units=92.0,
            description="Heavy radial slash that knocks back enemies and grants brief guard.",
        ),
        starter_weapon="iron_blade",
        starter_armor="squire_mail",
        starter_quick_slots=("crimson_flask", "stamina_tonic", "throwing_ember", None),
    ),
    PlayerClass.MAGE: ClassDef(
        cls=PlayerClass.MAGE,
        name="Mage",
        base_hp=95.0,
        base_stamina=90.0,
        base_mp=120.0,
        base_atk=22.0,
        base_def=5.0,
        base_crit=0.14,
        move_speed=182.0,
        hp_per_lvl=12.0,
        stamina_per_lvl=6.0,
        mp_per_lvl=16.0,
        atk_per_lvl=4.2,
        def_per_lvl=1.0,
        attack_range=260.0,
        attack_is_ranged=True,
        attack_stamina_cost=6.0,
        attack_cooldown=0.38,
        skill_q=SkillDef(
            id="frost_nova",
            name="Frost Nova",
            slot="Q",
            mp_cost=24.0,
            stamina_cost=8.0,
            cooldown=6.0,
            power_mult=1.80,
            range_units=105.0,
            description="Detonate a freezing ring around you that slows nearby enemies.",
        ),
        skill_e=SkillDef(
            id="arcane_lance",
            name="Arcane Lance",
            slot="E",
            mp_cost=34.0,
            stamina_cost=10.0,
            cooldown=7.5,
            power_mult=2.85,
            range_units=360.0,
            description="Fire a piercing bolt of concentrated arcane energy.",
        ),
        starter_weapon="apprentice_staff",
        starter_armor="linen_robe",
        starter_quick_slots=("crimson_flask", "ether_vial", "stamina_tonic", None),
    ),
    PlayerClass.RANGER: ClassDef(
        cls=PlayerClass.RANGER,
        name="Ranger",
        base_hp=112.0,
        base_stamina=125.0,
        base_mp=70.0,
        base_atk=20.0,
        base_def=7.0,
        base_crit=0.22,
        move_speed=205.0,
        hp_per_lvl=15.0,
        stamina_per_lvl=10.0,
        mp_per_lvl=8.0,
        atk_per_lvl=3.8,
        def_per_lvl=1.4,
        attack_range=280.0,
        attack_is_ranged=True,
        attack_stamina_cost=8.0,
        attack_cooldown=0.29,
        skill_q=SkillDef(
            id="arrow_volley",
            name="Volley",
            slot="Q",
            mp_cost=14.0,
            stamina_cost=16.0,
            cooldown=5.0,
            power_mult=0.95,
            range_units=300.0,
            description="Loose a three-arrow spread that shreds clustered foes.",
        ),
        skill_e=SkillDef(
            id="shadow_snare",
            name="Shadow Snare",
            slot="E",
            mp_cost=22.0,
            stamina_cost=18.0,
            cooldown=7.0,
            power_mult=2.10,
            range_units=260.0,
            description="Fire a binding bolt and backstep; slowed foes take bonus crit.",
        ),
        starter_weapon="yew_bow",
        starter_armor="ranger_cloak",
        starter_quick_slots=("crimson_flask", "stamina_tonic", "ether_vial", "throwing_ember"),
    ),
}


@dataclass(frozen=True, slots=True)
class BoonDef:
    id: str
    name: str
    description: str
    hp_bonus: float = 0.0
    stamina_bonus: float = 0.0
    mp_bonus: float = 0.0
    atk_bonus: float = 0.0
    def_bonus: float = 0.0
    crit_bonus: float = 0.0
    speed_bonus: float = 0.0
    lifesteal_bonus: float = 0.0
    parry_window_bonus: float = 0.0


BOON_DEFS: Dict[str, BoonDef] = {
    "iron_vanguard": BoonDef(
        id="iron_vanguard",
        name="Iron Vanguard",
        description="+30 Max HP and +3 Defense.",
        hp_bonus=30.0,
        def_bonus=3.0,
    ),
    "arcane_surge": BoonDef(
        id="arcane_surge",
        name="Arcane Surge",
        description="+25 Max MP and +4 Attack.",
        mp_bonus=25.0,
        atk_bonus=4.0,
    ),
    "windstrider": BoonDef(
        id="windstrider",
        name="Windstrider",
        description="+20 Max Stamina and +18 Move Speed.",
        stamina_bonus=20.0,
        speed_bonus=18.0,
    ),
    "crimson_siphon": BoonDef(
        id="crimson_siphon",
        name="Crimson Siphon",
        description="Restore 6% of melee/skill damage dealt as HP.",
        lifesteal_bonus=0.06,
    ),
    "keen_edge": BoonDef(
        id="keen_edge",
        name="Keen Edge",
        description="+5 Attack and +8% Critical Chance.",
        atk_bonus=5.0,
        crit_bonus=0.08,
    ),
    "swift_parry": BoonDef(
        id="swift_parry",
        name="Swift Parry",
        description="+0.08s Parry Window and +2 Defense.",
        parry_window_bonus=0.08,
        def_bonus=2.0,
    ),
}


@dataclass(frozen=True, slots=True)
class ItemDef:
    id: str
    name: str
    category: ItemCategory
    description: str
    value: int
    slot: Optional[EquipmentSlot] = None
    atk_bonus: float = 0.0
    def_bonus: float = 0.0
    hp_bonus: float = 0.0
    mp_bonus: float = 0.0
    stamina_bonus: float = 0.0
    crit_bonus: float = 0.0
    heal_hp: float = 0.0
    restore_mp: float = 0.0
    restore_stamina: float = 0.0
    bomb_damage: float = 0.0
    max_stack: int = 99
    upgradeable: bool = False
    upgrade_material: str = "iron_shard"


ITEM_DEFS: Dict[str, ItemDef] = {
    # Consumables
    "crimson_flask": ItemDef(
        id="crimson_flask",
        name="Crimson Flask",
        category=ItemCategory.CONSUMABLE,
        description="Restores 65 HP.",
        value=25,
        heal_hp=65.0,
        max_stack=10,
    ),
    "ether_vial": ItemDef(
        id="ether_vial",
        name="Ether Vial",
        category=ItemCategory.CONSUMABLE,
        description="Restores 50 MP.",
        value=30,
        restore_mp=50.0,
        max_stack=10,
    ),
    "stamina_tonic": ItemDef(
        id="stamina_tonic",
        name="Stamina Tonic",
        category=ItemCategory.CONSUMABLE,
        description="Restores 70 Stamina.",
        value=20,
        restore_stamina=70.0,
        max_stack=10,
    ),
    "throwing_ember": ItemDef(
        id="throwing_ember",
        name="Throwing Ember",
        category=ItemCategory.CONSUMABLE,
        description="Hurls a fire flask dealing 55 AoE damage.",
        value=35,
        bomb_damage=55.0,
        max_stack=8,
    ),
    "panacea_herb": ItemDef(
        id="panacea_herb",
        name="Panacea Herb",
        category=ItemCategory.CONSUMABLE,
        description="Restores 90 HP, 40 MP, and 50 Stamina.",
        value=65,
        heal_hp=90.0,
        restore_mp=40.0,
        restore_stamina=50.0,
        max_stack=5,
    ),
    # Materials
    "iron_shard": ItemDef(
        id="iron_shard",
        name="Iron Shard",
        category=ItemCategory.MATERIAL,
        description="Forging material used by Dorn to upgrade gear.",
        value=20,
    ),
    "sunsteel_ingot": ItemDef(
        id="sunsteel_ingot",
        name="Sunsteel Ingot",
        category=ItemCategory.MATERIAL,
        description="Refined alloy prized for high-tier upgrades.",
        value=55,
    ),
    # Weapons
    "iron_blade": ItemDef(
        id="iron_blade",
        name="Iron Blade",
        category=ItemCategory.WEAPON,
        slot=EquipmentSlot.WEAPON,
        description="Balanced knight sword.",
        value=60,
        atk_bonus=8.0,
        max_stack=1,
        upgradeable=True,
    ),
    "citadel_greatsword": ItemDef(
        id="citadel_greatsword",
        name="Citadel Greatsword",
        category=ItemCategory.WEAPON,
        slot=EquipmentSlot.WEAPON,
        description="Heavy ceremonial blade with high raw power.",
        value=180,
        atk_bonus=17.0,
        crit_bonus=0.05,
        max_stack=1,
        upgradeable=True,
    ),
    "apprentice_staff": ItemDef(
        id="apprentice_staff",
        name="Apprentice Staff",
        category=ItemCategory.WEAPON,
        slot=EquipmentSlot.WEAPON,
        description="Ash staff tipped with a dull focus gem.",
        value=60,
        atk_bonus=7.0,
        mp_bonus=18.0,
        max_stack=1,
        upgradeable=True,
    ),
    "starfall_rod": ItemDef(
        id="starfall_rod",
        name="Starfall Rod",
        category=ItemCategory.WEAPON,
        slot=EquipmentSlot.WEAPON,
        description="Resonant staff forged from highland crystal.",
        value=190,
        atk_bonus=16.0,
        mp_bonus=36.0,
        crit_bonus=0.06,
        max_stack=1,
        upgradeable=True,
    ),
    "yew_bow": ItemDef(
        id="yew_bow",
        name="Yew Bow",
        category=ItemCategory.WEAPON,
        slot=EquipmentSlot.WEAPON,
        description="Supple hunting bow suited for rapid shots.",
        value=60,
        atk_bonus=7.5,
        crit_bonus=0.06,
        max_stack=1,
        upgradeable=True,
    ),
    "mirewood_longbow": ItemDef(
        id="mirewood_longbow",
        name="Mirewood Longbow",
        category=ItemCategory.WEAPON,
        slot=EquipmentSlot.WEAPON,
        description="Darkwood recurve with lethal precision.",
        value=185,
        atk_bonus=15.5,
        crit_bonus=0.14,
        max_stack=1,
        upgradeable=True,
    ),
    # Armor
    "squire_mail": ItemDef(
        id="squire_mail",
        name="Squire Mail",
        category=ItemCategory.ARMOR,
        slot=EquipmentSlot.ARMOR,
        description="Standard chain hauberk.",
        value=55,
        def_bonus=5.0,
        hp_bonus=18.0,
        max_stack=1,
        upgradeable=True,
    ),
    "linen_robe": ItemDef(
        id="linen_robe",
        name="Linen Robe",
        category=ItemCategory.ARMOR,
        slot=EquipmentSlot.ARMOR,
        description="Lightweight woven mage robe.",
        value=55,
        def_bonus=2.5,
        mp_bonus=16.0,
        max_stack=1,
        upgradeable=True,
    ),
    "ranger_cloak": ItemDef(
        id="ranger_cloak",
        name="Ranger Cloak",
        category=ItemCategory.ARMOR,
        slot=EquipmentSlot.ARMOR,
        description="Weather-worn leather mantle.",
        value=55,
        def_bonus=3.5,
        stamina_bonus=16.0,
        max_stack=1,
        upgradeable=True,
    ),
    "wardens_cuirass": ItemDef(
        id="wardens_cuirass",
        name="Warden's Cuirass",
        category=ItemCategory.ARMOR,
        slot=EquipmentSlot.ARMOR,
        description="Tempered plate worn by Citadel gatekeepers.",
        value=175,
        def_bonus=11.0,
        hp_bonus=42.0,
        max_stack=1,
        upgradeable=True,
    ),
    # Accessories
    "amber_signet": ItemDef(
        id="amber_signet",
        name="Amber Signet",
        category=ItemCategory.ACCESSORY,
        slot=EquipmentSlot.ACCESSORY,
        description="Warm band that bolsters vitality and crit.",
        value=110,
        hp_bonus=22.0,
        crit_bonus=0.05,
        max_stack=1,
        upgradeable=True,
    ),
    "wayfarer_charm": ItemDef(
        id="wayfarer_charm",
        name="Wayfarer Charm",
        category=ItemCategory.ACCESSORY,
        slot=EquipmentSlot.ACCESSORY,
        description="Grants extra stamina and mana reserves.",
        value=120,
        stamina_bonus=20.0,
        mp_bonus=20.0,
        max_stack=1,
        upgradeable=True,
    ),
    # Keys & Relics
    "citadel_key": ItemDef(
        id="citadel_key",
        name="Citadel Gate Key",
        category=ItemCategory.KEY,
        description="Unlocks the sealed gate to the Highland pass.",
        value=0,
        max_stack=1,
    ),
    "relic_citadel_crest": ItemDef(
        id="relic_citadel_crest",
        name="Citadel Crest",
        category=ItemCategory.RELIC,
        description="Ancient crest echoing with the Warden's vow.",
        value=0,
        max_stack=1,
    ),
    "relic_highland_sigil": ItemDef(
        id="relic_highland_sigil",
        name="Highland Sigil",
        category=ItemCategory.RELIC,
        description="Storm-etched sigil recovered from the peaks.",
        value=0,
        max_stack=1,
    ),
    "relic_mirewood_heart": ItemDef(
        id="relic_mirewood_heart",
        name="Mirewood Heart",
        category=ItemCategory.RELIC,
        description="Luminous root pulsing beneath the deep bog.",
        value=0,
        max_stack=1,
    ),
}


# ---------------------------------------------------------------------------
# Inventory & Equipment (JSON-serializable)
# ---------------------------------------------------------------------------


@dataclass
class Inventory:
    items: Dict[str, int] = field(default_factory=dict)
    equipped: Dict[str, Optional[str]] = field(
        default_factory=lambda: {
            EquipmentSlot.WEAPON.value: None,
            EquipmentSlot.ARMOR.value: None,
            EquipmentSlot.ACCESSORY.value: None,
        }
    )
    upgrade_levels: Dict[str, int] = field(default_factory=dict)
    quick_slots: List[Optional[str]] = field(
        default_factory=lambda: [None] * QUICK_SLOT_COUNT
    )

    def add(self, item_id: str, qty: int = 1) -> int:
        if qty <= 0 or item_id not in ITEM_DEFS:
            return 0
        defn = ITEM_DEFS[item_id]
        current = self.items.get(item_id, 0)
        new_val = min(defn.max_stack, current + qty)
        added = new_val - current
        if new_val > 0:
            self.items[item_id] = new_val
        return added

    def remove(self, item_id: str, qty: int = 1) -> bool:
        if qty <= 0:
            return False
        current = self.items.get(item_id, 0)
        if current < qty:
            return False
        remaining = current - qty
        if remaining <= 0:
            self.items.pop(item_id, None)
            # Clear quick slots if depleted
            for i, qid in enumerate(self.quick_slots):
                if qid == item_id:
                    self.quick_slots[i] = None
        else:
            self.items[item_id] = remaining
        return True

    def count(self, item_id: str) -> int:
        return self.items.get(item_id, 0)

    def has(self, item_id: str, qty: int = 1) -> bool:
        return self.items.get(item_id, 0) >= qty

    def get_upgrade_level(self, item_id: str) -> int:
        return self.upgrade_levels.get(item_id, 0)

    def equip(self, item_id: str) -> bool:
        defn = ITEM_DEFS.get(item_id)
        if not defn or defn.slot is None or not self.has(item_id):
            return False
        self.equipped[defn.slot.value] = item_id
        return True

    def unequip(self, slot: EquipmentSlot | str) -> bool:
        key = slot.value if isinstance(slot, EquipmentSlot) else str(slot)
        if key not in self.equipped or self.equipped[key] is None:
            return False
        self.equipped[key] = None
        return True

    def assign_quick_slot(self, index: int, item_id: Optional[str]) -> bool:
        if not (0 <= index < QUICK_SLOT_COUNT):
            return False
        if item_id is not None:
            defn = ITEM_DEFS.get(item_id)
            if not defn or defn.category != ItemCategory.CONSUMABLE:
                return False
        self.quick_slots[index] = item_id
        return True

    def equipment_stat_bonuses(self) -> Dict[str, float]:
        totals = {
            "atk": 0.0,
            "def": 0.0,
            "hp": 0.0,
            "mp": 0.0,
            "stamina": 0.0,
            "crit": 0.0,
        }
        for item_id in self.equipped.values():
            if not item_id:
                continue
            defn = ITEM_DEFS.get(item_id)
            if not defn:
                continue
            lvl = self.get_upgrade_level(item_id)
            scale = 1.0 + 0.18 * lvl
            totals["atk"] += defn.atk_bonus * scale
            totals["def"] += defn.def_bonus * scale
            totals["hp"] += defn.hp_bonus * scale
            totals["mp"] += defn.mp_bonus * scale
            totals["stamina"] += defn.stamina_bonus * scale
            totals["crit"] += defn.crit_bonus + (0.01 * lvl if defn.crit_bonus > 0 else 0.0)
        return totals

    def to_dict(self) -> Dict[str, Any]:
        return {
            "items": dict(self.items),
            "equipped": dict(self.equipped),
            "upgrade_levels": dict(self.upgrade_levels),
            "quick_slots": list(self.quick_slots[:QUICK_SLOT_COUNT]),
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Inventory":
        inv = cls()
        raw_items = data.get("items", {})
        if isinstance(raw_items, dict):
            for k, v in raw_items.items():
                if k in ITEM_DEFS and isinstance(v, (int, float)) and v > 0:
                    inv.items[str(k)] = int(v)
        raw_eq = data.get("equipped", {})
        if isinstance(raw_eq, dict):
            for slot in EquipmentSlot:
                val = raw_eq.get(slot.value)
                inv.equipped[slot.value] = str(val) if val in ITEM_DEFS else None
        raw_upg = data.get("upgrade_levels", {})
        if isinstance(raw_upg, dict):
            for k, v in raw_upg.items():
                if k in ITEM_DEFS and isinstance(v, (int, float)):
                    inv.upgrade_levels[str(k)] = int(clamp(v, 0, MAX_UPGRADE_LEVEL))
        raw_qs = data.get("quick_slots", [])
        slots: List[Optional[str]] = [None] * QUICK_SLOT_COUNT
        if isinstance(raw_qs, list):
            for i in range(min(QUICK_SLOT_COUNT, len(raw_qs))):
                val = raw_qs[i]
                slots[i] = str(val) if val in ITEM_DEFS else None
        inv.quick_slots = slots
        return inv


# ---------------------------------------------------------------------------
# Runtime Entities (with __slots__ for low RAM footprint)
# ---------------------------------------------------------------------------


@dataclass(slots=True)
class Player:
    player_class: PlayerClass = PlayerClass.KNIGHT
    region: str = "citadel"
    x: float = 0.0
    y: float = 0.0
    facing_x: float = 1.0
    facing_y: float = 0.0
    radius: float = 16.0

    level: int = 1
    xp: int = 0
    xp_to_next: int = 100
    gold: int = 80
    boons: List[str] = field(default_factory=list)
    pending_boon_choices: List[str] = field(default_factory=list)

    hp: float = 140.0
    max_hp: float = 140.0
    stamina: float = 110.0
    max_stamina: float = 110.0
    mp: float = 45.0
    max_mp: float = 45.0
    atk: float = 18.0
    defense: float = 10.0
    crit_chance: float = 0.10
    move_speed: float = 175.0
    lifesteal: float = 0.0
    parry_window: float = 0.22

    # Combat & motion states
    dash_timer: float = 0.0
    dash_cooldown: float = 0.0
    dash_vx: float = 0.0
    dash_vy: float = 0.0
    invuln_timer: float = 0.0

    attack_cooldown: float = 0.0
    combo_step: int = 0
    combo_reset_timer: float = 0.0

    charging: bool = False
    charge_time: float = 0.0
    max_charge_time: float = 1.15

    blocking: bool = False
    parry_timer: float = 0.0
    guard_bonus_timer: float = 0.0

    skill_q_cd: float = 0.0
    skill_e_cd: float = 0.0
    stamina_regen_delay: float = 0.0

    inventory: Inventory = field(default_factory=Inventory)
    respawn_region: str = "citadel"
    respawn_x: float = 0.0
    respawn_y: float = 0.0

    def recalculate_stats(self, keep_ratio: bool = True) -> None:
        cdef = CLASS_DEFS[self.player_class]
        lvl_idx = max(0, self.level - 1)
        eq = self.inventory.equipment_stat_bonuses()

        b_hp = b_sta = b_mp = b_atk = b_def = b_crit = b_spd = b_ls = b_pw = 0.0
        for boon_id in self.boons:
            bd = BOON_DEFS.get(boon_id)
            if not bd:
                continue
            b_hp += bd.hp_bonus
            b_sta += bd.stamina_bonus
            b_mp += bd.mp_bonus
            b_atk += bd.atk_bonus
            b_def += bd.def_bonus
            b_crit += bd.crit_bonus
            b_spd += bd.speed_bonus
            b_ls += bd.lifesteal_bonus
            b_pw += bd.parry_window_bonus

        hp_ratio = (self.hp / self.max_hp) if (keep_ratio and self.max_hp > 0) else 1.0
        sta_ratio = (self.stamina / self.max_stamina) if (keep_ratio and self.max_stamina > 0) else 1.0
        mp_ratio = (self.mp / self.max_mp) if (keep_ratio and self.max_mp > 0) else 1.0

        self.max_hp = round(cdef.base_hp + lvl_idx * cdef.hp_per_lvl + eq["hp"] + b_hp, 1)
        self.max_stamina = round(
            cdef.base_stamina + lvl_idx * cdef.stamina_per_lvl + eq["stamina"] + b_sta, 1
        )
        self.max_mp = round(cdef.base_mp + lvl_idx * cdef.mp_per_lvl + eq["mp"] + b_mp, 1)
        self.atk = round(cdef.base_atk + lvl_idx * cdef.atk_per_lvl + eq["atk"] + b_atk, 1)
        self.defense = round(cdef.base_def + lvl_idx * cdef.def_per_lvl + eq["def"] + b_def, 1)
        self.crit_chance = clamp(cdef.base_crit + eq["crit"] + b_crit, 0.0, 0.75)
        self.move_speed = cdef.move_speed + b_spd
        self.lifesteal = clamp(b_ls, 0.0, 0.35)
        self.parry_window = 0.22 + b_pw

        if keep_ratio:
            self.hp = clamp(self.max_hp * hp_ratio, 0.0, self.max_hp)
            self.stamina = clamp(self.max_stamina * sta_ratio, 0.0, self.max_stamina)
            self.mp = clamp(self.max_mp * mp_ratio, 0.0, self.max_mp)
        else:
            self.hp = self.max_hp
            self.stamina = self.max_stamina
            self.mp = self.max_mp

    def to_dict(self) -> Dict[str, Any]:
        return {
            "player_class": self.player_class.value,
            "region": self.region,
            "x": round(self.x, 2),
            "y": round(self.y, 2),
            "level": self.level,
            "xp": self.xp,
            "xp_to_next": self.xp_to_next,
            "gold": self.gold,
            "boons": list(self.boons),
            "pending_boon_choices": list(self.pending_boon_choices),
            "hp": round(self.hp, 2),
            "stamina": round(self.stamina, 2),
            "mp": round(self.mp, 2),
            "respawn_region": self.respawn_region,
            "respawn_x": round(self.respawn_x, 2),
            "respawn_y": round(self.respawn_y, 2),
            "inventory": self.inventory.to_dict(),
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Player":
        raw_cls = str(data.get("player_class", PlayerClass.KNIGHT.value))
        try:
            pcls = PlayerClass(raw_cls)
        except ValueError:
            pcls = PlayerClass.KNIGHT
        region = str(data.get("region", "citadel"))
        if region not in REGIONS:
            region = "citadel"
        p = cls(
            player_class=pcls,
            region=region,
            x=float(data.get("x", 0.0)),
            y=float(data.get("y", 0.0)),
            level=max(1, int(data.get("level", 1))),
            xp=max(0, int(data.get("xp", 0))),
            xp_to_next=max(50, int(data.get("xp_to_next", 100))),
            gold=max(0, int(data.get("gold", 0))),
            boons=[str(b) for b in data.get("boons", []) if str(b) in BOON_DEFS],
            pending_boon_choices=[
                str(b) for b in data.get("pending_boon_choices", []) if str(b) in BOON_DEFS
            ],
            respawn_region=str(data.get("respawn_region", region)),
            respawn_x=float(data.get("respawn_x", data.get("x", 0.0))),
            respawn_y=float(data.get("respawn_y", data.get("y", 0.0))),
            inventory=Inventory.from_dict(data.get("inventory", {})),
        )
        p.recalculate_stats(keep_ratio=False)
        p.hp = clamp(float(data.get("hp", p.max_hp)), 1.0, p.max_hp)
        p.stamina = clamp(float(data.get("stamina", p.max_stamina)), 0.0, p.max_stamina)
        p.mp = clamp(float(data.get("mp", p.max_mp)), 0.0, p.max_mp)
        return p


@dataclass(slots=True)
class Projectile:
    owner: str  # "player" or "enemy"
    x: float
    y: float
    vx: float
    vy: float
    radius: float
    damage: float
    ttl: float
    piercing: bool = False
    slow_duration: float = 0.0
    is_crit: bool = False
    source_id: str = ""
    hit_ids: Set[str] = field(default_factory=set)


@dataclass(slots=True)
class LootDrop:
    id: str
    region: str
    x: float
    y: float
    item_id: Optional[str] = None
    qty: int = 1
    gold: int = 0
    ttl: float = 60.0


@dataclass(slots=True)
class Enemy:
    id: str
    name: str
    region: str
    x: float
    y: float
    home_x: float
    home_y: float
    patrol_points: List[Tuple[float, float]] = field(default_factory=list)
    patrol_index: int = 0

    is_boss: bool = False
    boss_phase: int = 1
    arena_bounds: Optional[Tuple[float, float, float, float]] = None  # min_x, min_y, max_x, max_y
    arena_gate_ids: List[str] = field(default_factory=list)
    arena_locked: bool = False

    max_hp: float = 60.0
    hp: float = -1.0

    def __post_init__(self) -> None:
        if self.hp < 0.0:
            self.hp = self.max_hp
    atk: float = 12.0
    defense: float = 2.0
    move_speed: float = 95.0
    radius: float = 16.0

    aggro_radius: float = 220.0
    leash_radius: float = 420.0
    attack_range: float = 42.0
    windup_duration: float = 0.45
    attack_cooldown: float = 1.25
    xp_reward: int = 35
    gold_reward: int = 18
    # List of (item_id, drop_chance_0_to_1, qty)
    loot_table: List[Tuple[str, float, int]] = field(default_factory=list)

    state: AIState = AIState.PATROL
    aggroed: bool = False
    state_timer: float = 0.0
    cooldown_timer: float = 0.0
    slow_timer: float = 0.0
    facing_x: float = 1.0
    facing_y: float = 0.0
    has_dealt_hit: bool = False

    def reset_for_respawn(self) -> None:
        self.x = self.home_x
        self.y = self.home_y
        self.hp = self.max_hp
        self.state = AIState.PATROL
        self.aggroed = False
        self.state_timer = 0.0
        self.cooldown_timer = 0.0
        self.slow_timer = 0.0
        self.has_dealt_hit = False
        self.boss_phase = 1
        self.arena_locked = False


@dataclass(slots=True)
class Interactable:
    id: str
    name: str
    kind: InteractableType
    region: str
    x: float
    y: float
    radius: float = DEFAULT_INTERACT_RADIUS
    activated: bool = False
    locked: bool = False
    required_item: Optional[str] = None
    target_region: Optional[str] = None
    target_x: float = 0.0
    target_y: float = 0.0
    reward_gold: int = 0
    reward_items: Dict[str, int] = field(default_factory=dict)
    relic_id: Optional[str] = None
    shrine_bonus: Dict[str, float] = field(default_factory=dict)


@dataclass(slots=True)
class NPC:
    id: str
    name: str
    role: NPCRole
    region: str
    x: float
    y: float
    radius: float = DEFAULT_INTERACT_RADIUS
    dialogue_lines: List[str] = field(default_factory=list)
    dialogue_index: int = 0
    shop_items: List[str] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Default World Factory (Citadel / Highland / Mirewood)
# ---------------------------------------------------------------------------


def build_default_world() -> Tuple[List[Enemy], List[Interactable], List[NPC]]:
    enemies: List[Enemy] = [
        # Citadel
        Enemy(
            id="cit_guard_1",
            name="Hollow Sentinel",
            region="citadel",
            x=260.0,
            y=40.0,
            home_x=260.0,
            home_y=40.0,
            patrol_points=[(220.0, 40.0), (320.0, 40.0)],
            max_hp=65.0,
            atk=11.0,
            defense=3.0,
            xp_reward=40,
            gold_reward=22,
            loot_table=[("iron_shard", 0.55, 1), ("crimson_flask", 0.25, 1)],
        ),
        Enemy(
            id="cit_guard_2",
            name="Ash Halberdier",
            region="citadel",
            x=440.0,
            y=-120.0,
            home_x=440.0,
            home_y=-120.0,
            patrol_points=[(400.0, -140.0), (500.0, -100.0)],
            max_hp=85.0,
            atk=14.0,
            defense=4.0,
            xp_reward=55,
            gold_reward=28,
            loot_table=[("iron_shard", 0.65, 2), ("amber_signet", 0.12, 1)],
        ),
        Enemy(
            id="boss_citadel_warden",
            name="Warden Vael",
            region="citadel",
            x=780.0,
            y=0.0,
            home_x=780.0,
            home_y=0.0,
            is_boss=True,
            arena_bounds=(620.0, -180.0, 960.0, 180.0),
            arena_gate_ids=["gate_citadel_boss"],
            max_hp=420.0,
            atk=24.0,
            defense=6.0,
            move_speed=108.0,
            radius=24.0,
            aggro_radius=240.0,
            attack_range=64.0,
            windup_duration=0.55,
            attack_cooldown=1.15,
            xp_reward=240,
            gold_reward=160,
            loot_table=[
                ("citadel_key", 1.0, 1),
                ("sunsteel_ingot", 1.0, 2),
                ("wardens_cuirass", 1.0, 1),
            ],
        ),
        # Highland
        Enemy(
            id="high_stalker_1",
            name="Crag Wolf",
            region="highland",
            x=220.0,
            y=80.0,
            home_x=220.0,
            home_y=80.0,
            patrol_points=[(180.0, 60.0), (290.0, 110.0)],
            max_hp=95.0,
            atk=16.0,
            defense=3.0,
            move_speed=125.0,
            xp_reward=68,
            gold_reward=32,
            loot_table=[("iron_shard", 0.6, 2), ("stamina_tonic", 0.35, 1)],
        ),
        Enemy(
            id="high_knight_1",
            name="Storm Lancer",
            region="highland",
            x=520.0,
            y=-40.0,
            home_x=520.0,
            home_y=-40.0,
            patrol_points=[(480.0, -40.0), (580.0, -40.0)],
            max_hp=125.0,
            atk=20.0,
            defense=5.5,
            xp_reward=85,
            gold_reward=42,
            loot_table=[("sunsteel_ingot", 0.35, 1), ("iron_shard", 0.7, 2)],
        ),
        Enemy(
            id="boss_highland_sovereign",
            name="Gale Sovereign",
            region="highland",
            x=820.0,
            y=0.0,
            home_x=820.0,
            home_y=0.0,
            is_boss=True,
            arena_bounds=(660.0, -200.0, 1000.0, 200.0),
            arena_gate_ids=["gate_highland_boss"],
            max_hp=560.0,
            atk=30.0,
            defense=7.5,
            move_speed=122.0,
            radius=24.0,
            aggro_radius=250.0,
            attack_range=70.0,
            windup_duration=0.48,
            attack_cooldown=1.05,
            xp_reward=340,
            gold_reward=220,
            loot_table=[("sunsteel_ingot", 1.0, 3), ("starfall_rod", 0.5, 1)],
        ),
        # Mirewood
        Enemy(
            id="mire_spitter_1",
            name="Bog Wraith",
            region="mirewood",
            x=240.0,
            y=-60.0,
            home_x=240.0,
            home_y=-60.0,
            patrol_points=[(200.0, -60.0), (300.0, -20.0)],
            max_hp=110.0,
            atk=18.0,
            defense=4.0,
            move_speed=100.0,
            xp_reward=76,
            gold_reward=38,
            loot_table=[("ether_vial", 0.4, 1), ("iron_shard", 0.65, 2)],
        ),
        Enemy(
            id="boss_mirewood_elder",
            name="Rotroot Elder",
            region="mirewood",
            x=820.0,
            y=0.0,
            home_x=820.0,
            home_y=0.0,
            is_boss=True,
            arena_bounds=(660.0, -200.0, 1000.0, 200.0),
            arena_gate_ids=["gate_mirewood_boss"],
            max_hp=640.0,
            atk=32.0,
            defense=9.0,
            move_speed=94.0,
            radius=28.0,
            aggro_radius=240.0,
            attack_range=76.0,
            windup_duration=0.60,
            attack_cooldown=1.20,
            xp_reward=420,
            gold_reward=260,
            loot_table=[("sunsteel_ingot", 1.0, 3), ("mirewood_longbow", 0.6, 1)],
        ),
    ]

    interactables: List[Interactable] = [
        # Citadel
        Interactable(
            id="camp_citadel",
            name="Citadel Campfire",
            kind=InteractableType.CAMPFIRE,
            region="citadel",
            x=0.0,
            y=0.0,
            activated=True,
        ),
        Interactable(
            id="way_citadel",
            name="Citadel Waystone",
            kind=InteractableType.WAYSTONE,
            region="citadel",
            x=-110.0,
            y=60.0,
            activated=True,
        ),
        Interactable(
            id="shrine_citadel",
            name="Shrine of Resolve",
            kind=InteractableType.SHRINE,
            region="citadel",
            x=150.0,
            y=-140.0,
            shrine_bonus={"hp": 25.0, "def": 1.0},
        ),
        Interactable(
            id="chest_citadel_1",
            name="Courtyard Chest",
            kind=InteractableType.CHEST,
            region="citadel",
            x=360.0,
            y=150.0,
            reward_gold=65,
            reward_items={"iron_shard": 3, "crimson_flask": 2},
        ),
        Interactable(
            id="gate_citadel_boss",
            name="Warden's Gate",
            kind=InteractableType.GATE,
            region="citadel",
            x=620.0,
            y=0.0,
            locked=False,
        ),
        Interactable(
            id="relic_pedestal_citadel",
            name="Citadel Relic Pedestal",
            kind=InteractableType.RELIC_PEDESTAL,
            region="citadel",
            x=920.0,
            y=0.0,
            relic_id="relic_citadel_crest",
        ),
        Interactable(
            id="portal_citadel_to_highland",
            name="Highland Pass Portal",
            kind=InteractableType.PORTAL,
            region="citadel",
            x=0.0,
            y=230.0,
            locked=True,
            required_item="citadel_key",
            target_region="highland",
            target_x=0.0,
            target_y=0.0,
        ),
        Interactable(
            id="portal_citadel_to_mirewood",
            name="Mirewood Gate Portal",
            kind=InteractableType.PORTAL,
            region="citadel",
            x=0.0,
            y=-230.0,
            locked=False,
            target_region="mirewood",
            target_x=0.0,
            target_y=0.0,
        ),
        # Highland
        Interactable(
            id="camp_highland",
            name="Highland Ridge Campfire",
            kind=InteractableType.CAMPFIRE,
            region="highland",
            x=0.0,
            y=0.0,
        ),
        Interactable(
            id="way_highland",
            name="Highland Waystone",
            kind=InteractableType.WAYSTONE,
            region="highland",
            x=-90.0,
            y=50.0,
        ),
        Interactable(
            id="chest_highland_1",
            name="Stormwatch Chest",
            kind=InteractableType.CHEST,
            region="highland",
            x=380.0,
            y=140.0,
            reward_gold=110,
            reward_items={"sunsteel_ingot": 2, "panacea_herb": 1},
        ),
        Interactable(
            id="gate_highland_boss",
            name="Sovereign's Gate",
            kind=InteractableType.GATE,
            region="highland",
            x=660.0,
            y=0.0,
            locked=False,
        ),
        Interactable(
            id="relic_pedestal_highland",
            name="Highland Relic Pedestal",
            kind=InteractableType.RELIC_PEDESTAL,
            region="highland",
            x=960.0,
            y=0.0,
            relic_id="relic_highland_sigil",
        ),
        Interactable(
            id="portal_highland_to_citadel",
            name="Return to Citadel",
            kind=InteractableType.PORTAL,
            region="highland",
            x=0.0,
            y=-210.0,
            target_region="citadel",
            target_x=0.0,
            target_y=180.0,
        ),
        # Mirewood
        Interactable(
            id="camp_mirewood",
            name="Mirewood Hollow Campfire",
            kind=InteractableType.CAMPFIRE,
            region="mirewood",
            x=0.0,
            y=0.0,
        ),
        Interactable(
            id="way_mirewood",
            name="Mirewood Waystone",
            kind=InteractableType.WAYSTONE,
            region="mirewood",
            x=-90.0,
            y=-50.0,
        ),
        Interactable(
            id="shrine_mirewood",
            name="Shrine of Whispers",
            kind=InteractableType.SHRINE,
            region="mirewood",
            x=180.0,
            y=130.0,
            shrine_bonus={"mp": 25.0, "atk": 3.0},
        ),
        Interactable(
            id="gate_mirewood_boss",
            name="Elder's Gate",
            kind=InteractableType.GATE,
            region="mirewood",
            x=660.0,
            y=0.0,
            locked=False,
        ),
        Interactable(
            id="relic_pedestal_mirewood",
            name="Mirewood Relic Pedestal",
            kind=InteractableType.RELIC_PEDESTAL,
            region="mirewood",
            x=960.0,
            y=0.0,
            relic_id="relic_mirewood_heart",
        ),
        Interactable(
            id="portal_mirewood_to_citadel",
            name="Return to Citadel",
            kind=InteractableType.PORTAL,
            region="mirewood",
            x=0.0,
            y=210.0,
            target_region="citadel",
            target_x=0.0,
            target_y=-180.0,
        ),
    ]

    npcs: List[NPC] = [
        NPC(
            id="npc_ilya",
            name="Ilya",
            role=NPCRole.SHOP,
            region="citadel",
            x=-130.0,
            y=-80.0,
            dialogue_lines=[
                "Cold ash on the wind today. Need flasks for the road?",
                "Bring back a relic and I'll keep the lamp burning for you.",
            ],
            shop_items=[
                "crimson_flask",
                "ether_vial",
                "stamina_tonic",
                "throwing_ember",
                "panacea_herb",
                "iron_shard",
                "amber_signet",
                "wayfarer_charm",
                "citadel_greatsword",
            ],
        ),
        NPC(
            id="npc_dorn",
            name="Dorn",
            role=NPCRole.BLACKSMITH,
            region="citadel",
            x=130.0,
            y=80.0,
            dialogue_lines=[
                "Bring me iron shards and gold, and I'll put a proper edge on that.",
                "A dull blade won't pierce Warden Vael's plate.",
            ],
        ),
        NPC(
            id="npc_scout_ren",
            name="Scout Ren",
            role=NPCRole.DIALOGUE,
            region="highland",
            x=-40.0,
            y=130.0,
            dialogue_lines=[
                "The Gale Sovereign claims the eastern ridge. Watch its windup before parrying.",
                "Light the waystone here so you can travel back to Citadel anytime.",
            ],
        ),
    ]

    return enemies, interactables, npcs


# ---------------------------------------------------------------------------
# GameCore Controller
# ---------------------------------------------------------------------------


class GameCore:
    """Headless simulation engine for Memorias."""

    def __init__(
        self,
        player_class: PlayerClass | str = PlayerClass.KNIGHT,
        rng_seed: Optional[int] = None,
        sleep_distance: float = DEFAULT_SLEEP_DISTANCE,
    ) -> None:
        self.rng = random.Random(rng_seed)
        self.sleep_distance = float(sleep_distance)
        self.phase: GamePhase = GamePhase.PLAYING
        self.elapsed_time: float = 0.0
        self.events: List[GameEvent] = []
        self._loot_counter: int = 0

        self.active_npc_id: Optional[str] = None
        self.active_dialogue_text: str = ""
        self.active_boss_id: Optional[str] = None

        # Persistent world progression flags
        self.defeated_enemies: Set[str] = set()
        self.defeated_bosses: Set[str] = set()
        self.unlocked_waystones: Set[str] = {"way_citadel"}
        self.opened_chests: Set[str] = set()
        self.activated_shrines: Set[str] = set()
        self.collected_relics: Set[str] = set()
        self.unlocked_gates: Set[str] = set()

        self.enemies: List[Enemy] = []
        self.interactables: List[Interactable] = []
        self.npcs: List[NPC] = []
        self.projectiles: List[Projectile] = []
        self.loot_drops: List[LootDrop] = []

        self.player: Player = Player()
        self.new_game(player_class)

    # ------------------------------------------------------------------
    # Lifecycle & Events
    # ------------------------------------------------------------------

    def emit(self, event_kind: str, **payload: Any) -> None:
        self.events.append(GameEvent(kind=event_kind, payload=payload))

    def pop_events(self) -> List[GameEvent]:
        if not self.events:
            return []
        out = self.events
        self.events = []
        return out

    def new_game(self, player_class: PlayerClass | str = PlayerClass.KNIGHT) -> None:
        if isinstance(player_class, str):
            player_class = PlayerClass(player_class.lower())
        cdef = CLASS_DEFS[player_class]

        inv = Inventory()
        inv.add(cdef.starter_weapon, 1)
        inv.add(cdef.starter_armor, 1)
        inv.equip(cdef.starter_weapon)
        inv.equip(cdef.starter_armor)
        inv.add("crimson_flask", 4)
        inv.add("stamina_tonic", 2)
        inv.add("ether_vial", 2)
        inv.add("throwing_ember", 2)
        inv.add("iron_shard", 3)
        for i, qid in enumerate(cdef.starter_quick_slots):
            inv.assign_quick_slot(i, qid)

        self.player = Player(
            player_class=player_class,
            region="citadel",
            x=0.0,
            y=0.0,
            respawn_region="citadel",
            respawn_x=0.0,
            respawn_y=0.0,
            gold=90,
            inventory=inv,
        )
        self.player.recalculate_stats(keep_ratio=False)

        self.defeated_enemies.clear()
        self.defeated_bosses.clear()
        self.unlocked_waystones = {"way_citadel"}
        self.opened_chests.clear()
        self.activated_shrines.clear()
        self.collected_relics.clear()
        self.unlocked_gates.clear()
        self.projectiles.clear()
        self.loot_drops.clear()
        self.events.clear()
        self.phase = GamePhase.PLAYING
        self.active_npc_id = None
        self.active_dialogue_text = ""
        self.active_boss_id = None
        self.elapsed_time = 0.0

        self.enemies, self.interactables, self.npcs = build_default_world()
        self.emit("new_game", player_class=player_class.value, region=self.player.region)

    # ------------------------------------------------------------------
    # Active-region helpers
    # ------------------------------------------------------------------

    def get_active_enemies(self) -> List[Enemy]:
        reg = self.player.region
        return [e for e in self.enemies if e.region == reg and e.state != AIState.DEAD]

    def get_active_interactables(self) -> List[Interactable]:
        reg = self.player.region
        return [it for it in self.interactables if it.region == reg]

    def get_active_npcs(self) -> List[NPC]:
        reg = self.player.region
        return [n for n in self.npcs if n.region == reg]

    def get_enemy(self, enemy_id: str) -> Optional[Enemy]:
        for e in self.enemies:
            if e.id == enemy_id:
                return e
        return None

    def get_interactable(self, inter_id: str) -> Optional[Interactable]:
        for it in self.interactables:
            if it.id == inter_id:
                return it
        return None

    def get_npc(self, npc_id: str) -> Optional[NPC]:
        for n in self.npcs:
            if n.id == npc_id:
                return n
        return None

    # ------------------------------------------------------------------
    # Main fixed-timestep-safe update loop
    # ------------------------------------------------------------------

    def update(self, raw_dt: float, move_x: float = 0.0, move_y: float = 0.0) -> None:
        dt = max(0.0, min(float(raw_dt), MAX_DT))
        if dt <= 0.0:
            return
        self.elapsed_time += dt

        # Pause combat simulation inside menus/dialogue/death
        if self.phase != GamePhase.PLAYING:
            return

        self._update_player(dt, move_x, move_y)
        self._update_projectiles(dt)
        self._update_enemies(dt)
        self._update_loot(dt)

    def _update_player(self, dt: float, move_x: float, move_y: float) -> None:
        p = self.player

        # Decrement timers
        if p.dash_cooldown > 0.0:
            p.dash_cooldown = max(0.0, p.dash_cooldown - dt)
        if p.invuln_timer > 0.0:
            p.invuln_timer = max(0.0, p.invuln_timer - dt)
        if p.attack_cooldown > 0.0:
            p.attack_cooldown = max(0.0, p.attack_cooldown - dt)
        if p.combo_reset_timer > 0.0:
            p.combo_reset_timer = max(0.0, p.combo_reset_timer - dt)
            if p.combo_reset_timer == 0.0:
                p.combo_step = 0
        if p.parry_timer > 0.0:
            p.parry_timer = max(0.0, p.parry_timer - dt)
        if p.guard_bonus_timer > 0.0:
            p.guard_bonus_timer = max(0.0, p.guard_bonus_timer - dt)
        if p.skill_q_cd > 0.0:
            p.skill_q_cd = max(0.0, p.skill_q_cd - dt)
        if p.skill_e_cd > 0.0:
            p.skill_e_cd = max(0.0, p.skill_e_cd - dt)
        if p.stamina_regen_delay > 0.0:
            p.stamina_regen_delay = max(0.0, p.stamina_regen_delay - dt)

        # Charging heavy attack
        if p.charging:
            p.charge_time = min(p.max_charge_time, p.charge_time + dt)

        # Movement
        if p.dash_timer > 0.0:
            p.dash_timer = max(0.0, p.dash_timer - dt)
            p.x += p.dash_vx * dt
            p.y += p.dash_vy * dt
        elif abs(move_x) > 1e-3 or abs(move_y) > 1e-3:
            nx, ny = normalize(move_x, move_y)
            p.facing_x, p.facing_y = nx, ny
            speed = p.move_speed
            if p.blocking:
                speed *= 0.45
            elif p.charging:
                speed *= 0.50
            p.x += nx * speed * dt
            p.y += ny * speed * dt

        # Clamp player inside active boss arena when locked
        if self.active_boss_id:
            boss = self.get_enemy(self.active_boss_id)
            if boss and boss.arena_locked and boss.arena_bounds:
                min_x, min_y, max_x, max_y = boss.arena_bounds
                p.x = clamp(p.x, min_x + p.radius, max_x - p.radius)
                p.y = clamp(p.y, min_y + p.radius, max_y - p.radius)

        # Regenerate Stamina & MP
        if p.stamina_regen_delay <= 0.0 and not p.blocking:
            p.stamina = min(p.max_stamina, p.stamina + 28.0 * dt)
        p.mp = min(p.max_mp, p.mp + 4.5 * dt)

    # ------------------------------------------------------------------
    # Player Combat Actions
    # ------------------------------------------------------------------

    def start_dash(self, dir_x: Optional[float] = None, dir_y: Optional[float] = None) -> bool:
        p = self.player
        if self.phase != GamePhase.PLAYING:
            return False
        if p.dash_cooldown > 0.0 or p.dash_timer > 0.0 or p.stamina < 20.0:
            return False
        dx = p.facing_x if dir_x is None else dir_x
        dy = p.facing_y if dir_y is None else dir_y
        nx, ny = normalize(dx, dy)
        p.facing_x, p.facing_y = nx, ny
        dash_speed = p.move_speed * 2.8
        p.dash_vx = nx * dash_speed
        p.dash_vy = ny * dash_speed
        p.dash_timer = 0.20
        p.dash_cooldown = 0.55
        p.invuln_timer = max(p.invuln_timer, 0.26)  # i-frames
        p.blocking = False
        p.charging = False
        p.stamina -= 20.0
        p.stamina_regen_delay = 0.45
        self.emit("player_dash", x=p.x, y=p.y, dx=nx, dy=ny)
        return True

    def basic_attack(self) -> bool:
        p = self.player
        cdef = CLASS_DEFS[p.player_class]
        if self.phase != GamePhase.PLAYING:
            return False
        if p.attack_cooldown > 0.0 or p.stamina < cdef.attack_stamina_cost:
            return False

        p.stamina -= cdef.attack_stamina_cost
        p.stamina_regen_delay = 0.35
        p.attack_cooldown = cdef.attack_cooldown
        p.blocking = False

        p.combo_step = (p.combo_step % 3) + 1
        p.combo_reset_timer = 0.90
        mult = 1.0 if p.combo_step < 3 else 1.35

        if cdef.attack_is_ranged:
            dmg, is_crit = self._roll_player_damage(mult)
            speed = 460.0
            self.projectiles.append(
                Projectile(
                    owner="player",
                    x=p.x + p.facing_x * 20.0,
                    y=p.y + p.facing_y * 20.0,
                    vx=p.facing_x * speed,
                    vy=p.facing_y * speed,
                    radius=8.0,
                    damage=dmg,
                    ttl=cdef.attack_range / speed + 0.1,
                    is_crit=is_crit,
                    source_id="basic_ranged",
                )
            )
            self.emit("player_attack", kind="ranged", combo=p.combo_step, x=p.x, y=p.y)
        else:
            hits = self._melee_hit_check(
                p.x + p.facing_x * (cdef.attack_range * 0.45),
                p.y + p.facing_y * (cdef.attack_range * 0.45),
                cdef.attack_range * 0.72,
                mult,
                knockback=24.0 if p.combo_step < 3 else 42.0,
            )
            self.emit("player_attack", kind="melee", combo=p.combo_step, hits=hits, x=p.x, y=p.y)
        return True

    def begin_charge_attack(self) -> bool:
        p = self.player
        if self.phase != GamePhase.PLAYING or p.attack_cooldown > 0.0:
            return False
        if not p.charging:
            p.charging = True
            p.charge_time = 0.0
            p.blocking = False
            self.emit("player_charge_start", x=p.x, y=p.y)
        return True

    def release_charge_attack(self) -> bool:
        p = self.player
        cdef = CLASS_DEFS[p.player_class]
        if not p.charging:
            return False
        ratio = clamp(p.charge_time / p.max_charge_time, 0.0, 1.0)
        p.charging = False
        p.charge_time = 0.0

        stamina_cost = 22.0
        if p.stamina < stamina_cost:
            stamina_cost = p.stamina
        p.stamina = max(0.0, p.stamina - stamina_cost)
        p.stamina_regen_delay = 0.55
        p.attack_cooldown = cdef.attack_cooldown * 1.4

        mult = 1.4 + 1.35 * ratio
        if cdef.attack_is_ranged:
            dmg, is_crit = self._roll_player_damage(mult)
            speed = 520.0
            self.projectiles.append(
                Projectile(
                    owner="player",
                    x=p.x + p.facing_x * 22.0,
                    y=p.y + p.facing_y * 22.0,
                    vx=p.facing_x * speed,
                    vy=p.facing_y * speed,
                    radius=12.0 + 4.0 * ratio,
                    damage=dmg,
                    ttl=0.85,
                    piercing=ratio >= 0.5,
                    is_crit=is_crit,
                    source_id="charged_ranged",
                )
            )
            hits = 0
        else:
            hits = self._melee_hit_check(
                p.x + p.facing_x * (cdef.attack_range * 0.5),
                p.y + p.facing_y * (cdef.attack_range * 0.5),
                cdef.attack_range * (0.9 + 0.35 * ratio),
                mult,
                knockback=50.0 + 35.0 * ratio,
                stagger=0.45 + 0.45 * ratio,
            )
        self.emit("player_heavy_attack", charge_ratio=round(ratio, 2), hits=hits, x=p.x, y=p.y)
        return True

    def begin_parry(self) -> bool:
        p = self.player
        if self.phase != GamePhase.PLAYING:
            return False
        if not p.blocking:
            p.blocking = True
            p.parry_timer = p.parry_window
            p.charging = False
            self.emit("player_parry_start", window=p.parry_window)
        return True

    def end_parry(self) -> None:
        self.player.blocking = False
        self.player.parry_timer = 0.0

    def use_skill_q(self) -> bool:
        p = self.player
        skill = CLASS_DEFS[p.player_class].skill_q
        if self.phase != GamePhase.PLAYING or p.skill_q_cd > 0.0:
            return False
        if p.mp < skill.mp_cost or p.stamina < skill.stamina_cost:
            return False

        p.mp -= skill.mp_cost
        p.stamina -= skill.stamina_cost
        p.stamina_regen_delay = 0.45
        p.skill_q_cd = skill.cooldown

        if p.player_class == PlayerClass.KNIGHT:
            # Shield Charge
            p.dash_vx = p.facing_x * 460.0
            p.dash_vy = p.facing_y * 460.0
            p.dash_timer = 0.22
            p.invuln_timer = max(p.invuln_timer, 0.25)
            self._melee_hit_check(
                p.x + p.facing_x * 52.0,
                p.y + p.facing_y * 52.0,
                76.0,
                skill.power_mult,
                knockback=56.0,
                stagger=0.85,
            )
        elif p.player_class == PlayerClass.MAGE:
            # Frost Nova
            self._melee_hit_check(
                p.x, p.y, skill.range_units, skill.power_mult, knockback=36.0, slow=3.0
            )
        else:
            # Ranger Volley (3 arrows)
            base_angle = math.atan2(p.facing_y, p.facing_x)
            for offset in (-0.22, 0.0, 0.22):
                ang = base_angle + offset
                dmg, is_crit = self._roll_player_damage(skill.power_mult)
                self.projectiles.append(
                    Projectile(
                        owner="player",
                        x=p.x + math.cos(ang) * 18.0,
                        y=p.y + math.sin(ang) * 18.0,
                        vx=math.cos(ang) * 480.0,
                        vy=math.sin(ang) * 480.0,
                        radius=8.0,
                        damage=dmg,
                        ttl=0.68,
                        is_crit=is_crit,
                        source_id=skill.id,
                    )
                )

        self.emit("player_skill", slot="Q", skill_id=skill.id, x=p.x, y=p.y)
        return True

    def use_skill_e(self) -> bool:
        p = self.player
        skill = CLASS_DEFS[p.player_class].skill_e
        if self.phase != GamePhase.PLAYING or p.skill_e_cd > 0.0:
            return False
        if p.mp < skill.mp_cost or p.stamina < skill.stamina_cost:
            return False

        p.mp -= skill.mp_cost
        p.stamina -= skill.stamina_cost
        p.stamina_regen_delay = 0.50
        p.skill_e_cd = skill.cooldown

        if p.player_class == PlayerClass.KNIGHT:
            # Sunbreaker Cleave
            p.guard_bonus_timer = 2.0
            self._melee_hit_check(
                p.x, p.y, skill.range_units, skill.power_mult, knockback=68.0, stagger=0.65
            )
        elif p.player_class == PlayerClass.MAGE:
            # Arcane Lance (piercing)
            dmg, is_crit = self._roll_player_damage(skill.power_mult)
            self.projectiles.append(
                Projectile(
                    owner="player",
                    x=p.x + p.facing_x * 20.0,
                    y=p.y + p.facing_y * 20.0,
                    vx=p.facing_x * 620.0,
                    vy=p.facing_y * 620.0,
                    radius=11.0,
                    damage=dmg,
                    ttl=0.72,
                    piercing=True,
                    is_crit=is_crit,
                    source_id=skill.id,
                )
            )
        else:
            # Shadow Snare + brief backstep
            dmg, is_crit = self._roll_player_damage(skill.power_mult)
            self.projectiles.append(
                Projectile(
                    owner="player",
                    x=p.x + p.facing_x * 18.0,
                    y=p.y + p.facing_y * 18.0,
                    vx=p.facing_x * 520.0,
                    vy=p.facing_y * 520.0,
                    radius=10.0,
                    damage=dmg,
                    ttl=0.60,
                    slow_duration=3.5,
                    is_crit=is_crit,
                    source_id=skill.id,
                )
            )
            p.dash_vx = -p.facing_x * 320.0
            p.dash_vy = -p.facing_y * 320.0
            p.dash_timer = 0.16
            p.invuln_timer = max(p.invuln_timer, 0.20)

        self.emit("player_skill", slot="E", skill_id=skill.id, x=p.x, y=p.y)
        return True

    def use_quick_slot(self, index: int) -> bool:
        p = self.player
        if self.phase != GamePhase.PLAYING or not (0 <= index < QUICK_SLOT_COUNT):
            return False
        item_id = p.inventory.quick_slots[index]
        if not item_id or not p.inventory.has(item_id):
            return False
        defn = ITEM_DEFS.get(item_id)
        if not defn or defn.category != ItemCategory.CONSUMABLE:
            return False

        p.inventory.remove(item_id, 1)
        if defn.heal_hp > 0:
            p.hp = min(p.max_hp, p.hp + defn.heal_hp)
        if defn.restore_mp > 0:
            p.mp = min(p.max_mp, p.mp + defn.restore_mp)
        if defn.restore_stamina > 0:
            p.stamina = min(p.max_stamina, p.stamina + defn.restore_stamina)
        if defn.bomb_damage > 0:
            self.projectiles.append(
                Projectile(
                    owner="player",
                    x=p.x + p.facing_x * 16.0,
                    y=p.y + p.facing_y * 16.0,
                    vx=p.facing_x * 310.0,
                    vy=p.facing_y * 310.0,
                    radius=22.0,
                    damage=defn.bomb_damage,
                    ttl=0.65,
                    piercing=False,
                    source_id=item_id,
                )
            )
        self.emit("quick_slot_used", slot=index, item_id=item_id)
        return True

    # ------------------------------------------------------------------
    # Damage / Combat helpers
    # ------------------------------------------------------------------

    def _roll_player_damage(self, mult: float) -> Tuple[float, bool]:
        p = self.player
        is_crit = self.rng.random() < p.crit_chance
        raw = p.atk * mult * (1.65 if is_crit else 1.0)
        return round(raw, 1), is_crit

    def _melee_hit_check(
        self,
        cx: float,
        cy: float,
        radius: float,
        mult: float,
        knockback: float = 0.0,
        stagger: float = 0.0,
        slow: float = 0.0,
    ) -> int:
        hits = 0
        for enemy in self.get_active_enemies():
            hit_r = radius + enemy.radius
            if dist_sq(cx, cy, enemy.x, enemy.y) <= hit_r * hit_r:
                dmg, is_crit = self._roll_player_damage(mult)
                self._damage_enemy(enemy, dmg, is_crit, knockback, stagger, slow)
                hits += 1
        return hits

    def _damage_enemy(
        self,
        enemy: Enemy,
        raw_damage: float,
        is_crit: bool = False,
        knockback: float = 0.0,
        stagger: float = 0.0,
        slow: float = 0.0,
    ) -> None:
        if enemy.state == AIState.DEAD:
            return
        mitigated = max(1.0, raw_damage - enemy.defense * 0.5)
        enemy.hp = max(0.0, enemy.hp - mitigated)
        enemy.aggroed = True
        if enemy.state == AIState.SLEEP:
            enemy.state = AIState.CHASE

        if self.player.lifesteal > 0.0:
            self.player.hp = min(
                self.player.max_hp, self.player.hp + mitigated * self.player.lifesteal
            )

        if knockback > 0.0 and not enemy.is_boss:
            nx, ny = normalize(enemy.x - self.player.x, enemy.y - self.player.y)
            enemy.x += nx * knockback
            enemy.y += ny * knockback

        if slow > 0.0:
            enemy.slow_timer = max(enemy.slow_timer, slow)

        if stagger > 0.0 and (not enemy.is_boss or stagger >= 0.7):
            enemy.state = AIState.STAGGERED
            enemy.state_timer = stagger

        self.emit(
            "enemy_damaged",
            enemy_id=enemy.id,
            damage=round(mitigated, 1),
            crit=is_crit,
            hp=round(enemy.hp, 1),
            max_hp=enemy.max_hp,
            x=enemy.x,
            y=enemy.y,
        )

        # Boss phase 2 transition at <= 50% HP
        if enemy.is_boss and enemy.boss_phase == 1 and 0.0 < enemy.hp <= enemy.max_hp * 0.5:
            enemy.boss_phase = 2
            enemy.attack_cooldown *= 0.80
            enemy.move_speed *= 1.15
            self.emit("boss_phase_shift", boss_id=enemy.id, phase=2, name=enemy.name)

        if enemy.hp <= 0.0:
            self._handle_enemy_defeat(enemy)

    def _handle_enemy_defeat(self, enemy: Enemy) -> None:
        enemy.state = AIState.DEAD
        enemy.aggroed = False
        enemy.arena_locked = False
        if enemy.is_boss:
            self.defeated_bosses.add(enemy.id)
            if self.active_boss_id == enemy.id:
                self.active_boss_id = None
            for gid in enemy.arena_gate_ids:
                gate = self.get_interactable(gid)
                if gate:
                    gate.locked = False
            self.emit("boss_defeated", boss_id=enemy.id, name=enemy.name)
        else:
            self.defeated_enemies.add(enemy.id)

        self._grant_xp(enemy.xp_reward)
        self.player.gold += enemy.gold_reward

        # Spawn loot drops
        for item_id, chance, qty in enemy.loot_table:
            if self.rng.random() <= chance:
                self._loot_counter += 1
                self.loot_drops.append(
                    LootDrop(
                        id=f"loot_{self._loot_counter}",
                        region=enemy.region,
                        x=enemy.x + self.rng.uniform(-18.0, 18.0),
                        y=enemy.y + self.rng.uniform(-18.0, 18.0),
                        item_id=item_id,
                        qty=qty,
                    )
                )

        self.emit(
            "enemy_defeated",
            enemy_id=enemy.id,
            is_boss=enemy.is_boss,
            xp=enemy.xp_reward,
            gold=enemy.gold_reward,
            x=enemy.x,
            y=enemy.y,
        )

    def damage_player(self, raw_damage: float, attacker: Optional[Enemy] = None) -> str:
        p = self.player
        if self.phase != GamePhase.PLAYING or p.invuln_timer > 0.0:
            return "dodged"

        # Timed parry check
        if p.blocking and p.parry_timer > 0.0:
            p.parry_timer = 0.0
            p.stamina = min(p.max_stamina, p.stamina + 20.0)
            p.mp = min(p.max_mp, p.mp + 10.0)
            if attacker is not None:
                attacker.state = AIState.STAGGERED
                attacker.state_timer = 1.0 if not attacker.is_boss else 0.7
            self.emit("player_parry_success", attacker_id=attacker.id if attacker else None)
            return "parried"

        dmg = raw_damage
        if p.blocking:
            dmg *= 0.35
            p.stamina = max(0.0, p.stamina - 14.0)
            p.stamina_regen_delay = 0.55
            if p.stamina <= 0.0:
                p.blocking = False
        if p.guard_bonus_timer > 0.0:
            dmg *= 0.65

        mitigated = max(1.0, dmg - p.defense * 0.55)
        p.hp = max(0.0, p.hp - mitigated)
        p.invuln_timer = 0.35
        self.emit("player_damaged", damage=round(mitigated, 1), hp=round(p.hp, 1), max_hp=p.max_hp)

        if p.hp <= 0.0:
            self.phase = GamePhase.DEAD
            self.emit("player_defeated", region=p.region)
            return "dead"
        return "blocked" if p.blocking else "hit"

    def respawn_player(self) -> None:
        p = self.player
        p.region = p.respawn_region
        p.x = p.respawn_x
        p.y = p.respawn_y
        p.hp = p.max_hp
        p.stamina = p.max_stamina
        p.mp = p.max_mp
        p.blocking = False
        p.charging = False
        p.invuln_timer = 0.8
        self.active_boss_id = None
        self.projectiles.clear()
        self._respawn_regular_enemies()
        self.phase = GamePhase.PLAYING
        self.emit("player_respawned", region=p.region, x=p.x, y=p.y)

    # ------------------------------------------------------------------
    # Progression & Level-Up Boons
    # ------------------------------------------------------------------

    def _grant_xp(self, amount: int) -> None:
        p = self.player
        p.xp += max(0, amount)
        while p.xp >= p.xp_to_next:
            p.xp -= p.xp_to_next
            p.level += 1
            p.xp_to_next = int(round(p.xp_to_next * 1.32))
            p.recalculate_stats(keep_ratio=False)
            self._offer_boon_choices()
            self.emit("player_level_up", level=p.level)

    def _offer_boon_choices(self) -> None:
        pool = [bid for bid in BOON_DEFS.keys() if bid not in self.player.boons]
        if not pool:
            pool = list(BOON_DEFS.keys())
        self.rng.shuffle(pool)
        self.player.pending_boon_choices = pool[:3]
        self.phase = GamePhase.LEVEL_UP_BOON
        self.emit("boon_choices_ready", choices=list(self.player.pending_boon_choices))

    def apply_boon(self, boon_id: str) -> bool:
        if boon_id not in BOON_DEFS:
            return False
        if self.player.pending_boon_choices and boon_id not in self.player.pending_boon_choices:
            return False
        self.player.boons.append(boon_id)
        self.player.pending_boon_choices.clear()
        self.player.recalculate_stats(keep_ratio=True)
        if self.phase == GamePhase.LEVEL_UP_BOON:
            self.phase = GamePhase.PLAYING
        self.emit("boon_applied", boon_id=boon_id)
        return True

    # ------------------------------------------------------------------
    # Projectiles, Enemies (with off-screen AI sleep), Boss Arena & Loot
    # ------------------------------------------------------------------

    def _update_projectiles(self, dt: float) -> None:
        alive: List[Projectile] = []
        active_enemies = self.get_active_enemies()
        p = self.player

        for proj in self.projectiles:
            proj.ttl -= dt
            if proj.ttl <= 0.0:
                continue
            proj.x += proj.vx * dt
            proj.y += proj.vy * dt

            consumed = False
            if proj.owner == "player":
                for enemy in active_enemies:
                    if enemy.id in proj.hit_ids:
                        continue
                    r = proj.radius + enemy.radius
                    if dist_sq(proj.x, proj.y, enemy.x, enemy.y) <= r * r:
                        proj.hit_ids.add(enemy.id)
                        self._damage_enemy(
                            enemy, proj.damage, is_crit=proj.is_crit, slow=proj.slow_duration
                        )
                        if not proj.piercing:
                            consumed = True
                            break
            else:
                r = proj.radius + p.radius
                if dist_sq(proj.x, proj.y, p.x, p.y) <= r * r:
                    self.damage_player(proj.damage)
                    consumed = True

            if not consumed:
                alive.append(proj)

        self.projectiles = alive

    def _update_enemies(self, dt: float) -> None:
        p = self.player
        sleep_sq = self.sleep_distance * self.sleep_distance

        for enemy in self.get_active_enemies():
            d_sq = dist_sq(enemy.x, enemy.y, p.x, p.y)

            # Off-screen AI sleep: skip distant non-boss, non-aggro enemies
            if not enemy.is_boss and not enemy.aggroed and d_sq > sleep_sq:
                enemy.state = AIState.SLEEP
                continue
            if enemy.state == AIState.SLEEP:
                enemy.state = AIState.PATROL

            if enemy.cooldown_timer > 0.0:
                enemy.cooldown_timer = max(0.0, enemy.cooldown_timer - dt)
            if enemy.slow_timer > 0.0:
                enemy.slow_timer = max(0.0, enemy.slow_timer - dt)

            speed = enemy.move_speed * (0.55 if enemy.slow_timer > 0.0 else 1.0)
            dist = math.sqrt(d_sq)

            # Staggered
            if enemy.state == AIState.STAGGERED:
                enemy.state_timer -= dt
                if enemy.state_timer <= 0.0:
                    enemy.state = AIState.CHASE if enemy.aggroed else AIState.PATROL
                continue

            # Boss arena lock when player enters range
            if enemy.is_boss and not enemy.arena_locked and dist <= enemy.aggro_radius:
                enemy.arena_locked = True
                enemy.aggroed = True
                self.active_boss_id = enemy.id
                for gid in enemy.arena_gate_ids:
                    gate = self.get_interactable(gid)
                    if gate:
                        gate.locked = True
                self.emit("boss_arena_locked", boss_id=enemy.id, name=enemy.name)

            # State machine
            if enemy.state == AIState.PATROL:
                if dist <= enemy.aggro_radius:
                    enemy.aggroed = True
                    enemy.state = AIState.CHASE
                elif enemy.patrol_points:
                    tx, ty = enemy.patrol_points[enemy.patrol_index % len(enemy.patrol_points)]
                    pd = math.hypot(tx - enemy.x, ty - enemy.y)
                    if pd <= 8.0:
                        enemy.patrol_index = (enemy.patrol_index + 1) % len(enemy.patrol_points)
                    else:
                        nx, ny = normalize(tx - enemy.x, ty - enemy.y)
                        enemy.facing_x, enemy.facing_y = nx, ny
                        enemy.x += nx * speed * 0.55 * dt
                        enemy.y += ny * speed * 0.55 * dt

            elif enemy.state == AIState.CHASE:
                # Leash non-boss enemies back home
                if (
                    not enemy.is_boss
                    and dist_sq(enemy.x, enemy.y, enemy.home_x, enemy.home_y)
                    > enemy.leash_radius * enemy.leash_radius
                ):
                    enemy.aggroed = False
                    enemy.state = AIState.PATROL
                    continue

                if dist <= enemy.attack_range and enemy.cooldown_timer <= 0.0:
                    enemy.state = AIState.WINDUP
                    enemy.state_timer = enemy.windup_duration
                    enemy.has_dealt_hit = False
                    self.emit("enemy_windup", enemy_id=enemy.id, duration=enemy.windup_duration)
                elif dist > enemy.radius + p.radius:
                    nx, ny = normalize(p.x - enemy.x, p.y - enemy.y)
                    enemy.facing_x, enemy.facing_y = nx, ny
                    enemy.x += nx * speed * dt
                    enemy.y += ny * speed * dt

            elif enemy.state == AIState.WINDUP:
                enemy.state_timer -= dt
                if enemy.state_timer <= 0.0:
                    enemy.state = AIState.ATTACK
                    enemy.state_timer = 0.22

            elif enemy.state == AIState.ATTACK:
                if not enemy.has_dealt_hit:
                    enemy.has_dealt_hit = True
                    if dist <= enemy.attack_range + p.radius + 8.0:
                        self.damage_player(enemy.atk, attacker=enemy)
                    if enemy.is_boss and enemy.boss_phase >= 2:
                        # Phase 2 radial shockwave projectiles
                        for i in range(6):
                            ang = (math.tau / 6.0) * i
                            self.projectiles.append(
                                Projectile(
                                    owner="enemy",
                                    x=enemy.x,
                                    y=enemy.y,
                                    vx=math.cos(ang) * 210.0,
                                    vy=math.sin(ang) * 210.0,
                                    radius=9.0,
                                    damage=enemy.atk * 0.72,
                                    ttl=1.1,
                                    source_id=enemy.id,
                                )
                            )
                enemy.state_timer -= dt
                if enemy.state_timer <= 0.0:
                    enemy.state = AIState.RECOVER
                    enemy.state_timer = 0.28
                    enemy.cooldown_timer = enemy.attack_cooldown

            elif enemy.state == AIState.RECOVER:
                enemy.state_timer -= dt
                if enemy.state_timer <= 0.0:
                    enemy.state = AIState.CHASE

    def _update_loot(self, dt: float) -> None:
        p = self.player
        r_sq = DEFAULT_LOOT_RADIUS * DEFAULT_LOOT_RADIUS
        kept: List[LootDrop] = []
        for drop in self.loot_drops:
            if drop.region != p.region:
                kept.append(drop)
                continue
            drop.ttl -= dt
            if drop.ttl <= 0.0:
                continue
            if dist_sq(p.x, p.y, drop.x, drop.y) <= r_sq:
                if drop.gold > 0:
                    p.gold += drop.gold
                if drop.item_id:
                    p.inventory.add(drop.item_id, drop.qty)
                self.emit("loot_collected", item_id=drop.item_id, qty=drop.qty, gold=drop.gold)
            else:
                kept.append(drop)
        self.loot_drops = kept

    def _respawn_regular_enemies(self) -> None:
        self.defeated_enemies.clear()
        for enemy in self.enemies:
            if enemy.is_boss and enemy.id in self.defeated_bosses:
                enemy.state = AIState.DEAD
                continue
            enemy.reset_for_respawn()

    # ------------------------------------------------------------------
    # Interactables (Campfires, Waystones, Shrines, Chests, Relics, Gates, Portals)
    # ------------------------------------------------------------------

    def try_interact(self) -> bool:
        if self.phase != GamePhase.PLAYING:
            return False
        p = self.player

        # Check NPCs first
        nearest_npc: Optional[NPC] = None
        best_d2 = float("inf")
        for npc in self.get_active_npcs():
            d2 = dist_sq(p.x, p.y, npc.x, npc.y)
            if d2 <= npc.radius * npc.radius and d2 < best_d2:
                best_d2 = d2
                nearest_npc = npc
        if nearest_npc is not None:
            return self.interact_npc(nearest_npc.id)

        # Check world interactables
        nearest_it: Optional[Interactable] = None
        best_d2 = float("inf")
        for it in self.get_active_interactables():
            d2 = dist_sq(p.x, p.y, it.x, it.y)
            if d2 <= it.radius * it.radius and d2 < best_d2:
                best_d2 = d2
                nearest_it = it
        if nearest_it is None:
            return False
        return self.interact_with(nearest_it.id)

    def interact_with(self, inter_id: str) -> bool:
        it = self.get_interactable(inter_id)
        if not it or it.region != self.player.region:
            return False
        p = self.player

        if it.kind == InteractableType.CAMPFIRE:
            it.activated = True
            p.hp = p.max_hp
            p.stamina = p.max_stamina
            p.mp = p.max_mp
            p.respawn_region = it.region
            p.respawn_x = it.x
            p.respawn_y = it.y
            # Refill flasks up to minimum of 4
            if p.inventory.count("crimson_flask") < 4:
                p.inventory.add("crimson_flask", 4 - p.inventory.count("crimson_flask"))
            self._respawn_regular_enemies()
            self.emit("campfire_rest", id=it.id, region=it.region)
            self.emit("save_requested", reason="campfire")
            return True

        if it.kind == InteractableType.WAYSTONE:
            first_time = it.id not in self.unlocked_waystones
            self.unlocked_waystones.add(it.id)
            it.activated = True
            self.phase = GamePhase.WAYSTONE
            self.emit(
                "waystone_opened",
                id=it.id,
                newly_unlocked=first_time,
                unlocked=sorted(self.unlocked_waystones),
            )
            return True

        if it.kind == InteractableType.SHRINE:
            if it.id in self.activated_shrines:
                return False
            self.activated_shrines.add(it.id)
            it.activated = True
            p.hp = p.max_hp
            p.mp = p.max_mp
            for stat, val in it.shrine_bonus.items():
                if stat == "hp":
                    p.max_hp += val
                    p.hp = p.max_hp
                elif stat == "mp":
                    p.max_mp += val
                    p.mp = p.max_mp
                elif stat == "atk":
                    p.atk += val
                elif stat == "def":
                    p.defense += val
            self.emit("shrine_activated", id=it.id, bonus=dict(it.shrine_bonus))
            return True

        if it.kind == InteractableType.CHEST:
            if it.id in self.opened_chests:
                return False
            self.opened_chests.add(it.id)
            it.activated = True
            p.gold += it.reward_gold
            for item_id, qty in it.reward_items.items():
                p.inventory.add(item_id, qty)
            self.emit("chest_opened", id=it.id, gold=it.reward_gold, items=dict(it.reward_items))
            return True

        if it.kind == InteractableType.RELIC_PEDESTAL:
            if not it.relic_id or it.relic_id in self.collected_relics:
                return False
            self.collected_relics.add(it.relic_id)
            it.activated = True
            p.inventory.add(it.relic_id, 1)
            self.emit("relic_collected", id=it.id, relic_id=it.relic_id)
            return True

        if it.kind == InteractableType.GATE:
            if it.locked:
                if it.required_item and p.inventory.has(it.required_item):
                    it.locked = False
                    self.unlocked_gates.add(it.id)
                    self.emit("gate_unlocked", id=it.id)
                    return True
                self.emit("gate_locked", id=it.id, required_item=it.required_item)
                return False
            self.emit("gate_open", id=it.id)
            return True

        if it.kind == InteractableType.PORTAL:
            if it.locked:
                if it.required_item and p.inventory.has(it.required_item):
                    it.locked = False
                    self.unlocked_gates.add(it.id)
                else:
                    self.emit("portal_locked", id=it.id, required_item=it.required_item)
                    return False
            if it.target_region in REGIONS:
                old_region = p.region
                p.region = it.target_region
                p.x = it.target_x
                p.y = it.target_y
                self.projectiles.clear()
                self.active_boss_id = None
                self.emit(
                    "region_changed",
                    from_region=old_region,
                    to_region=p.region,
                    x=p.x,
                    y=p.y,
                )
                return True

        return False

    def fast_travel(self, waystone_id: str) -> bool:
        if waystone_id not in self.unlocked_waystones:
            return False
        ws = self.get_interactable(waystone_id)
        if not ws or ws.kind != InteractableType.WAYSTONE:
            return False
        old_region = self.player.region
        self.player.region = ws.region
        self.player.x = ws.x
        self.player.y = ws.y
        self.projectiles.clear()
        self.active_boss_id = None
        self.phase = GamePhase.PLAYING
        self.emit(
            "fast_traveled",
            waystone_id=waystone_id,
            from_region=old_region,
            to_region=ws.region,
        )
        return True

    # ------------------------------------------------------------------
    # NPCs, Ilya's Shop, Dorn's Blacksmith
    # ------------------------------------------------------------------

    def interact_npc(self, npc_id: str) -> bool:
        npc = self.get_npc(npc_id)
        if not npc or npc.region != self.player.region:
            return False
        self.active_npc_id = npc.id
        if npc.dialogue_lines:
            self.active_dialogue_text = npc.dialogue_lines[npc.dialogue_index % len(npc.dialogue_lines)]
            npc.dialogue_index = (npc.dialogue_index + 1) % len(npc.dialogue_lines)
        else:
            self.active_dialogue_text = ""

        if npc.role == NPCRole.SHOP:
            self.phase = GamePhase.SHOP
            self.emit("shop_opened", npc_id=npc.id, name=npc.name, items=list(npc.shop_items))
        elif npc.role == NPCRole.BLACKSMITH:
            self.phase = GamePhase.BLACKSMITH
            self.emit("blacksmith_opened", npc_id=npc.id, name=npc.name)
        else:
            self.phase = GamePhase.DIALOGUE
            self.emit("dialogue_opened", npc_id=npc.id, name=npc.name, text=self.active_dialogue_text)
        return True

    def close_modal(self) -> None:
        if self.phase in (
            GamePhase.DIALOGUE,
            GamePhase.SHOP,
            GamePhase.BLACKSMITH,
            GamePhase.WAYSTONE,
        ):
            self.phase = GamePhase.PLAYING
            self.active_npc_id = None
            self.active_dialogue_text = ""
            self.emit("modal_closed")

    def buy_item(self, item_id: str, qty: int = 1) -> bool:
        if qty <= 0 or item_id not in ITEM_DEFS:
            return False
        npc = self.get_npc(self.active_npc_id or "")
        if npc is not None and npc.role == NPCRole.SHOP and item_id not in npc.shop_items:
            return False
        defn = ITEM_DEFS[item_id]
        cost = defn.value * qty
        if defn.value <= 0 or self.player.gold < cost:
            return False
        added = self.player.inventory.add(item_id, qty)
        if added <= 0:
            return False
        self.player.gold -= defn.value * added
        self.emit("shop_bought", item_id=item_id, qty=added, cost=defn.value * added)
        return True

    def sell_item(self, item_id: str, qty: int = 1) -> bool:
        if qty <= 0 or item_id not in ITEM_DEFS:
            return False
        defn = ITEM_DEFS[item_id]
        if defn.category in (ItemCategory.KEY, ItemCategory.RELIC) or defn.value <= 0:
            return False
        if not self.player.inventory.remove(item_id, qty):
            return False
        refund = max(1, (defn.value // 2) * qty)
        self.player.gold += refund
        # Unequip if no longer owned
        for slot, eq_id in list(self.player.inventory.equipped.items()):
            if eq_id == item_id and not self.player.inventory.has(item_id):
                self.player.inventory.equipped[slot] = None
                self.player.recalculate_stats(keep_ratio=True)
        self.emit("shop_sold", item_id=item_id, qty=qty, refund=refund)
        return True

    def get_upgrade_cost(self, item_id: str) -> Optional[Dict[str, Any]]:
        defn = ITEM_DEFS.get(item_id)
        if not defn or not defn.upgradeable or not self.player.inventory.has(item_id):
            return None
        current_lvl = self.player.inventory.get_upgrade_level(item_id)
        if current_lvl >= MAX_UPGRADE_LEVEL:
            return None
        next_lvl = current_lvl + 1
        gold_cost = 45 * next_lvl
        mat_id = "sunsteel_ingot" if next_lvl >= 4 else defn.upgrade_material
        mat_qty = 1 if next_lvl in (1, 4) else 2
        return {
            "item_id": item_id,
            "current_level": current_lvl,
            "next_level": next_lvl,
            "gold": gold_cost,
            "material_id": mat_id,
            "material_qty": mat_qty,
        }

    def upgrade_equipment(self, item_id: str) -> bool:
        cost = self.get_upgrade_cost(item_id)
        if not cost:
            return False
        if self.player.gold < cost["gold"]:
            return False
        if not self.player.inventory.has(cost["material_id"], cost["material_qty"]):
            return False

        self.player.gold -= cost["gold"]
        self.player.inventory.remove(cost["material_id"], cost["material_qty"])
        self.player.inventory.upgrade_levels[item_id] = cost["next_level"]
        self.player.recalculate_stats(keep_ratio=True)
        self.emit(
            "equipment_upgraded",
            item_id=item_id,
            new_level=cost["next_level"],
            gold_spent=cost["gold"],
        )
        return True

    # ------------------------------------------------------------------
    # JSON Serialization for storage.py
    # ------------------------------------------------------------------

    def to_save_dict(self) -> Dict[str, Any]:
        return {
            "schema_version": SAVE_SCHEMA_VERSION,
            "elapsed_time": round(self.elapsed_time, 2),
            "player": self.player.to_dict(),
            "world": {
                "defeated_enemies": sorted(self.defeated_enemies),
                "defeated_bosses": sorted(self.defeated_bosses),
                "unlocked_waystones": sorted(self.unlocked_waystones),
                "opened_chests": sorted(self.opened_chests),
                "activated_shrines": sorted(self.activated_shrines),
                "collected_relics": sorted(self.collected_relics),
                "unlocked_gates": sorted(self.unlocked_gates),
            },
        }

    @classmethod
    def from_save_dict(
        cls,
        data: Dict[str, Any],
        rng_seed: Optional[int] = None,
        sleep_distance: float = DEFAULT_SLEEP_DISTANCE,
    ) -> "GameCore":
        core = cls(rng_seed=rng_seed, sleep_distance=sleep_distance)
        core.elapsed_time = max(0.0, float(data.get("elapsed_time", 0.0)))
        core.player = Player.from_dict(data.get("player", {}))

        world = data.get("world", {})
        core.defeated_enemies = set(str(x) for x in world.get("defeated_enemies", []))
        core.defeated_bosses = set(str(x) for x in world.get("defeated_bosses", []))
        core.unlocked_waystones = set(str(x) for x in world.get("unlocked_waystones", ["way_citadel"]))
        core.opened_chests = set(str(x) for x in world.get("opened_chests", []))
        core.activated_shrines = set(str(x) for x in world.get("activated_shrines", []))
        core.collected_relics = set(str(x) for x in world.get("collected_relics", []))
        core.unlocked_gates = set(str(x) for x in world.get("unlocked_gates", []))

        core.enemies, core.interactables, core.npcs = build_default_world()
        for e in core.enemies:
            if e.id in core.defeated_enemies or e.id in core.defeated_bosses:
                e.state = AIState.DEAD
        for it in core.interactables:
            if it.id in core.unlocked_waystones:
                it.activated = True
            if it.id in core.opened_chests:
                it.activated = True
            if it.id in core.activated_shrines:
                it.activated = True
            if it.relic_id and it.relic_id in core.collected_relics:
                it.activated = True
            if it.id in core.unlocked_gates:
                it.locked = False

        core.phase = (
            GamePhase.LEVEL_UP_BOON if core.player.pending_boon_choices else GamePhase.PLAYING
        )
        return core