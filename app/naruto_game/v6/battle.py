from __future__ import annotations

import random
from dataclasses import dataclass, field
from typing import Any

from app.naruto_game.content import ELEMENT_ADVANTAGE
from app.naruto_game.models import NinjaProfile
from .models import ShinobiStateV60

COMBAT_STYLES: dict[str, dict[str, float | str]] = {
    "balanced": {"name": "Сбалансированный", "damage": 1.0, "defense": 1.0, "speed": 1.0},
    "assault": {"name": "Натиск", "damage": 1.14, "defense": 0.9, "speed": 1.02},
    "guard": {"name": "Железная защита", "damage": 0.9, "defense": 1.18, "speed": 0.92},
    "speed": {"name": "Молниеносный", "damage": 0.96, "defense": 0.94, "speed": 1.2},
    "genjutsu": {"name": "Иллюзионист", "damage": 0.9, "defense": 1.0, "speed": 1.05},
    "support": {"name": "Поддержка", "damage": 0.82, "defense": 1.08, "speed": 1.0},
    "sensor": {"name": "Сенсор", "damage": 0.95, "defense": 1.03, "speed": 1.08},
    "stealth": {"name": "Скрытный", "damage": 1.05, "defense": 0.96, "speed": 1.12},
}

HAND_SEALS = ("Крыса", "Бык", "Тигр", "Заяц", "Дракон", "Змея", "Лошадь", "Овца", "Обезьяна", "Птица", "Собака", "Кабан")

ELEMENT_COMBOS = {
    frozenset({"wind", "fire"}): ("Огненный шторм", 1.28, "ожог"),
    frozenset({"water", "lightning"}): ("Электрическое поле", 1.22, "паралич"),
    frozenset({"earth", "water"}): ("Топкая ловушка", 1.08, "замедление"),
    frozenset({"wind", "water"}): ("Режущий поток", 1.18, "кровотечение"),
    frozenset({"earth", "fire"}): ("Раскалённая земля", 1.20, "ожог"),
}

INJURY_TABLE = (
    ("лёгкий ушиб", 1, "скорость", -2),
    ("глубокий порез", 2, "здоровье", -8),
    ("ожог чакроканалов", 3, "чакра", -12),
    ("растяжение", 2, "тайдзюцу", -5),
    ("сотрясение", 3, "точность", -7),
    ("повреждение чакроканалов", 4, "контроль чакры", -10),
)

FORBIDDEN_COSTS = {
    "врата": {"health_ratio": 0.16, "injury": "перегрузка мышц"},
    "изанаги": {"health_ratio": 0.08, "injury": "потеря зрения"},
    "запретная печать": {"health_ratio": 0.12, "injury": "ожог печати"},
}


@dataclass(slots=True)
class BattleModifier:
    damage_multiplier: float = 1.0
    defense_multiplier: float = 1.0
    speed_multiplier: float = 1.0
    accuracy_multiplier: float = 1.0
    crit_bonus: float = 0.0
    notes: list[str] = field(default_factory=list)


@dataclass(slots=True)
class TurnResult:
    damage: int
    chakra_cost: int
    hit: bool
    critical: bool
    status: str | None
    notes: list[str]
    injury: dict[str, Any] | None = None


def elemental_multiplier(attacker_element: str | None, defender_element: str | None) -> tuple[float, str | None]:
    if not attacker_element or not defender_element:
        return 1.0, None
    a, d = attacker_element.casefold(), defender_element.casefold()
    if ELEMENT_ADVANTAGE.get(a) == d:
        return 1.20, "стихийное преимущество"
    if ELEMENT_ADVANTAGE.get(d) == a:
        return 0.85, "стихийная слабость"
    return 1.0, None


def style_modifier(style_key: str) -> BattleModifier:
    style = COMBAT_STYLES.get(style_key, COMBAT_STYLES["balanced"])
    return BattleModifier(
        damage_multiplier=float(style["damage"]),
        defense_multiplier=float(style["defense"]),
        speed_multiplier=float(style["speed"]),
        notes=[f"Стиль: {style['name']}"],
    )


def build_hand_seal_sequence(rank: str, mastery: int) -> list[str]:
    base = {"E": 1, "D": 2, "C": 3, "B": 4, "A": 5, "S": 7, "SS": 9}.get(str(rank).upper(), 4)
    reduction = min(3, max(0, mastery // 30))
    length = max(1, base - reduction)
    return random.sample(HAND_SEALS, k=min(length, len(HAND_SEALS)))


def seal_success(profile: NinjaProfile, state: ShinobiStateV60, *, difficulty: int, mistakes: int = 0) -> tuple[bool, float]:
    control = int(profile.chakra_control) + int(state.seal_mastery) * 2
    chance = 0.62 + (control - difficulty * 8) / 120.0 - mistakes * 0.12
    chance = max(0.15, min(0.99, chance))
    return random.random() <= chance, chance


def stealth_check(profile: NinjaProfile, state: ShinobiStateV60, *, enemy_sensor: int, weather_stealth: float = 1.0) -> tuple[bool, int]:
    stealth = profile.speed + state.stealth_level * 8 + profile.chakra_control // 2
    stealth = int(stealth * weather_stealth)
    opposition = enemy_sensor * 10 + random.randint(0, 35)
    return stealth + random.randint(0, 40) > opposition, stealth


def combine_elements(first: str | None, second: str | None) -> dict[str, Any] | None:
    if not first or not second or first == second:
        return None
    row = ELEMENT_COMBOS.get(frozenset({first.casefold(), second.casefold()}))
    if not row:
        return None
    return {"name": row[0], "multiplier": row[1], "status": row[2]}


def calculate_turn(
    profile: NinjaProfile,
    state: ShinobiStateV60,
    *,
    base_power: int,
    chakra_cost: int,
    technique_accuracy: float,
    attacker_element: str | None = None,
    defender_element: str | None = None,
    enemy_defense: int = 10,
    weather_damage: float = 1.0,
    weather_accuracy: float = 1.0,
    combo_multiplier: float = 1.0,
    status: str | None = None,
) -> TurnResult:
    style = style_modifier(state.combat_style)
    notes = list(style.notes)
    element_mult, element_note = elemental_multiplier(attacker_element, defender_element)
    if element_note:
        notes.append(element_note)

    accuracy = technique_accuracy * weather_accuracy * (0.88 + profile.accuracy / 100.0)
    hit = random.random() <= max(0.2, min(0.99, accuracy))
    if not hit:
        return TurnResult(0, chakra_cost, False, False, None, notes + ["Техника не достигла цели."])

    raw = base_power + profile.ninjutsu * 1.45 + profile.taijutsu * 0.55
    raw *= style.damage_multiplier * element_mult * weather_damage * combo_multiplier
    mitigated = raw * (100 / max(100, 100 + enemy_defense * 1.7))
    critical = random.random() < min(0.35, max(0.02, profile.crit_chance + style.crit_bonus))
    if critical:
        mitigated *= 1.5
        notes.append("Критический удар.")
    variance = random.uniform(0.95, 1.05)
    damage = max(1, int(mitigated * variance))
    return TurnResult(damage, chakra_cost, True, critical, status, notes)


def maybe_injury(*, incoming_damage: int, max_hp: int, forbidden: bool = False) -> dict[str, Any] | None:
    ratio = incoming_damage / max(1, max_hp)
    chance = min(0.72, ratio * 1.25 + (0.22 if forbidden else 0.0))
    if ratio < 0.12 and not forbidden:
        return None
    if random.random() > chance:
        return None
    name, severity, stat, penalty = random.choice(INJURY_TABLE)
    return {"тип": name, "тяжесть": severity, "параметр": stat, "штраф": penalty}


def apply_forbidden_cost(profile: NinjaProfile, technique_name: str) -> dict[str, Any]:
    key = technique_name.casefold()
    config = next((value for name, value in FORBIDDEN_COSTS.items() if name in key), {"health_ratio": 0.10, "injury": "истощение чакроканалов"})
    health_cost = max(1, int(profile.max_hp * float(config["health_ratio"])))
    profile.hp = max(1, profile.hp - health_cost)
    injury = {"тип": str(config["injury"]), "тяжесть": 4, "источник": technique_name}
    profile.injuries = list(profile.injuries or []) + [injury]
    return {"health_cost": health_cost, "injury": injury}


def medical_treatment(profile: NinjaProfile, *, medical_skill: int) -> dict[str, Any]:
    injuries = list(profile.injuries or [])
    if not injuries:
        return {"treated": False, "text": "Серьёзных ранений нет."}
    injuries.sort(key=lambda item: int(item.get("тяжесть", 1)), reverse=True)
    target = injuries[0]
    severity = int(target.get("тяжесть", 1))
    chance = max(0.3, min(0.97, 0.55 + medical_skill / 100.0 - severity * 0.05))
    if random.random() <= chance:
        injuries.remove(target)
        profile.injuries = injuries
        heal = max(10, profile.max_hp // 10)
        profile.hp = min(profile.max_hp, profile.hp + heal)
        return {"treated": True, "text": f"Вылечено ранение «{target.get('тип', 'травма')}». Восстановлено {heal} здоровья."}
    return {"treated": False, "text": f"Лечение ранения «{target.get('тип', 'травма')}» не удалось."}
