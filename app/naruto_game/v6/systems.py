from __future__ import annotations

import random
from datetime import timedelta
from typing import Any

from app.naruto_game.models import NinjaProfile
from .models import BijuuStateV60, LegendaryRelicV60, ShinobiStateV60, WorldStateV60, utcnow
from .progression import append_biography


BOSS_PATTERNS: dict[str, tuple[str, ...]] = {
    "мечник тумана": ("водяной клон", "скрытая атака в тумане", "тяжёлый удар мечом"),
    "член акацуки": ("проверка защиты", "техника захвата", "мощная техника стихии"),
    "призыв орочимару": ("яд", "рывок", "сброс кожи"),
}

TOWER_BLESSINGS = (
    "Усиленный контроль чакры",
    "Восстановление после победы",
    "Печать защиты",
    "Быстрые ручные печати",
    "Повышенная точность сенсора",
)

POISONS = {
    "яд сасори": {"параметр": "здоровье", "сила": 12, "противоядие": "антидот песчаных медиков"},
    "туман кири": {"параметр": "точность", "сила": 8, "противоядие": "очищающий настой"},
    "змеиный яд": {"параметр": "скорость", "сила": 10, "противоядие": "сыворотка Рьючи"},
}

BARRIER_TYPES = {
    "сигнальная": {"сила": 40, "назначение": "обнаружение проникновения"},
    "защитная": {"сила": 65, "назначение": "защита строений"},
    "подавляющая": {"сила": 80, "назначение": "подавление чакры"},
    "запечатывающая": {"сила": 95, "назначение": "сдерживание сильной чакры"},
}

EPOCHS = (
    "Эпоха скрытых деревень",
    "Эпоха растущего напряжения",
    "Эпоха пограничных войн",
    "Эпоха великой войны шиноби",
    "Эпоха восстановления",
    "Эпоха нового союза",
)


def enemy_tactic(*, archetype: str, player_history: dict[str, int], player_chakra_ratio: float) -> dict[str, str]:
    """Простой адаптивный интеллект противника для боёв шиноби."""
    if int(player_history.get("замена", 0)) >= 3:
        return {"действие": "ловушка", "причина": "противник заметил частое использование техники замены"}
    if int(player_history.get("защита", 0)) >= 3:
        return {"действие": "гендзюцу", "причина": "противник пытается обойти привычную защиту"}
    if player_chakra_ratio < 0.22:
        return {"действие": "давление", "причина": "противник заметил истощение чакры"}
    pattern = random.choice(BOSS_PATTERNS.get(archetype, ("разведка", "обычная атака", "ниндзюцу")))
    return {"действие": pattern, "причина": "тактика выбрана по текущей обстановке"}


def tower_floor(floor: int, *, seed: int | None = None) -> dict[str, Any]:
    rnd = random.Random(seed if seed is not None else floor)
    floor = max(1, int(floor))
    rank = "D" if floor < 10 else "C" if floor < 20 else "B" if floor < 35 else "A" if floor < 50 else "S"
    return {
        "этаж": floor,
        "ранг врагов": rank,
        "множитель силы": round(1.0 + floor * 0.045, 2),
        "благословение после победы": rnd.choice(TOWER_BLESSINGS),
        "особое условие": rnd.choice(("туман", "ограниченная чакра", "ловушки", "двое противников", "без предметов")),
    }


def world_boss_phase(*, hp: int, max_hp: int, boss_name: str) -> dict[str, Any]:
    ratio = max(0.0, min(1.0, hp / max(1, max_hp)))
    phase = 1 if ratio > 0.66 else 2 if ratio > 0.33 else 3
    mechanics = {
        1: "босс проверяет строй отряда и использует широкие атаки",
        2: "босс раскрывает скрытую технику и вызывает подкрепление",
        3: "босс переходит в последнюю форму и атакует без сдерживания",
    }
    return {"босс": boss_name, "фаза": phase, "описание": mechanics[phase], "здоровье": int(ratio * 100)}


def create_nukenin_contract(*, target_id: int, target_name: str, wanted_rank: str, reward: int, issuer: str) -> dict[str, Any]:
    return {
        "цель": target_id,
        "имя": target_name,
        "ранг розыска": wanted_rank,
        "награда": max(0, reward),
        "заказчик": issuer,
        "этап": "розыск",
        "улики": [],
    }


def double_agent_cover(state: ShinobiStateV60, *, real_village: str, cover_village: str, cover_name: str, skill: int) -> dict[str, Any]:
    state.disguise = {
        "настоящее происхождение": real_village,
        "легенда": cover_village,
        "имя прикрытия": cover_name[:64],
        "качество легенды": max(1, min(100, skill)),
        "подозрение": 0,
    }
    return state.disguise


def investigate_cover(state: ShinobiStateV60, *, sensor_power: int, evidence: int = 0) -> dict[str, Any]:
    cover = dict(state.disguise or {})
    if not cover:
        return {"раскрыт": False, "текст": "Признаков маскировки не найдено."}
    suspicion = int(cover.get("подозрение", 0)) + max(0, sensor_power // 5 + evidence * 8 - int(cover.get("качество легенды", 50)) // 8)
    cover["подозрение"] = min(100, suspicion)
    state.disguise = cover
    return {"раскрыт": suspicion >= 100, "подозрение": min(100, suspicion)}


def secret_scroll(*, sender_id: int, recipient_id: int, text: str, seal_strength: int = 0) -> dict[str, Any]:
    return {
        "отправитель": sender_id,
        "получатель": recipient_id,
        "содержание": text[:600],
        "сила печати": max(0, min(100, seal_strength)),
        "перехвачен": False,
        "прочитан": False,
    }


def intercept_scroll(scroll: dict[str, Any], *, intelligence: int) -> bool:
    chance = max(0.05, min(0.9, 0.35 + intelligence / 150 - int(scroll.get("сила печати", 0)) / 150))
    caught = random.random() < chance
    if caught:
        scroll["перехвачен"] = True
    return caught


def invest_research(world: WorldStateV60, village_key: str, project: str, amount: int) -> dict[str, Any]:
    projects = dict(world.village_projects or {})
    village_projects = dict(projects.get(village_key) or {})
    row = dict(village_projects.get(project) or {"уровень": 0, "вклад": 0})
    row["вклад"] = int(row.get("вклад", 0)) + max(0, amount)
    while row["вклад"] >= (row["уровень"] + 1) * 1000 and row["уровень"] < 10:
        row["уровень"] += 1
    village_projects[project] = row
    projects[village_key] = village_projects
    world.village_projects = projects
    return row


def build_infrastructure(world: WorldStateV60, village_key: str, building: str, *, contribution: int) -> dict[str, Any]:
    reconstruction = dict(world.reconstruction or {})
    village = dict(reconstruction.get(village_key) or {})
    row = dict(village.get(building) or {"состояние": 100, "уровень": 1, "вклад": 0})
    row["вклад"] += max(0, contribution)
    if row["вклад"] >= row["уровень"] * 1500:
        row["уровень"] = min(10, row["уровень"] + 1)
        row["вклад"] = 0
        row["состояние"] = 100
    village[building] = row
    reconstruction[village_key] = village
    world.reconstruction = reconstruction
    return row


def damage_infrastructure(world: WorldStateV60, village_key: str, building: str, damage: int) -> int:
    reconstruction = dict(world.reconstruction or {})
    village = dict(reconstruction.get(village_key) or {})
    row = dict(village.get(building) or {"состояние": 100, "уровень": 1, "вклад": 0})
    row["состояние"] = max(0, int(row.get("состояние", 100)) - max(0, damage))
    village[building] = row
    reconstruction[village_key] = village
    world.reconstruction = reconstruction
    return row["состояние"]


def supply_front(world: WorldStateV60, village_key: str, amount: int) -> int:
    supply = dict(world.village_supply or {})
    supply[village_key] = max(0, min(200, int(supply.get(village_key, 100)) + int(amount)))
    world.village_supply = supply
    return supply[village_key]


def player_contract(*, creator_id: int, title: str, reward: int, requirements: str, escrow_available: int) -> dict[str, Any]:
    if reward <= 0 or reward > escrow_available:
        raise ValueError("Награда должна быть положительной и полностью обеспечена рё создателя.")
    return {
        "создатель": creator_id,
        "название": title[:100],
        "награда": reward,
        "условия": requirements[:400],
        "состояние": "открыт",
        "исполнитель": None,
        "рё в хранилище": reward,
    }


def apply_poison(state: ShinobiStateV60, poison_key: str) -> dict[str, Any]:
    data = dict(POISONS.get(poison_key.casefold()) or {"параметр": "здоровье", "сила": 6, "противоядие": "универсальный антидот"})
    row = {"название": poison_key, **data, "ходов": 3}
    state.poison_state = [*(state.poison_state or []), row][-5:]
    return row


def use_antidote(state: ShinobiStateV60, antidote: str) -> bool:
    poisons = list(state.poison_state or [])
    for row in list(poisons):
        if str(row.get("противоядие", "")).casefold() == antidote.casefold():
            poisons.remove(row)
            state.poison_state = poisons
            return True
    return False


def create_barrier(state: ShinobiStateV60, barrier_type: str, *, mastery: int) -> dict[str, Any]:
    base = BARRIER_TYPES.get(barrier_type.casefold())
    if not base:
        raise ValueError("Доступны сигнальная, защитная, подавляющая и запечатывающая печати.")
    return {
        "тип": barrier_type.casefold(),
        "сила": min(150, int(base["сила"]) + mastery // 2),
        "назначение": base["назначение"],
        "создатель": state.user_id,
    }


def bind_cursed_artifact(state: ShinobiStateV60, *, name: str, bonus: str, curse: str) -> dict[str, Any]:
    row = {"название": name[:96], "бонус": bonus[:160], "проклятие": curse[:160], "стадия": 1}
    state.curse_state = [*(state.curse_state or []), row][-4:]
    append_biography(state, f"Шиноби связал себя с проклятым артефактом «{name}».", category="артефакт")
    return row


def awakening_from_event(state: ShinobiStateV60, *, event: str, bond: int, danger: int) -> dict[str, Any] | None:
    score = bond * 0.55 + danger * 0.45
    if score < 72:
        return None
    trait = random.choice(("всплеск чакры", "новая ступень додзюцу", "усиление воли огня", "прорыв контроля чакры"))
    traits = list(state.hidden_traits or [])
    if trait not in traits:
        traits.append(trait)
        state.hidden_traits = traits
    append_biography(state, f"Во время события «{event}» пробудилась сила: {trait}.", category="пробуждение")
    return {"пробуждение": trait, "событие": event}


def rescue_ally(*, bond: int, rescuer_hp: int, lethal_damage: int) -> dict[str, Any]:
    if bond < 60:
        return {"сработало": False, "текст": "Связь союзников пока недостаточно сильна для вмешательства."}
    absorbed = min(max(1, rescuer_hp - 1), max(1, int(lethal_damage * min(0.85, 0.45 + bond / 250))))
    return {"сработало": True, "принятый урон": absorbed, "текст": "Союзник вмешался и принял часть смертельного удара."}


def veteran_legacy(state: ShinobiStateV60, *, successor_id: int, relic_name: str | None = None) -> dict[str, Any]:
    legacy = {"наследник": successor_id, "реликвия": relic_name, "создано": utcnow().isoformat()}
    home = dict(state.home_state or {})
    home["наследие"] = legacy
    state.home_state = home
    append_biography(state, "Назначен наследник пути шиноби.", category="наследие")
    return legacy


def archaeology(state: ShinobiStateV60, *, region: str, skill: int) -> dict[str, Any]:
    chance = max(0.12, min(0.88, 0.20 + skill / 130))
    if random.random() > chance:
        return {"найдено": False, "текст": "Экспедиция нашла только следы старых стоянок шиноби."}
    find = random.choice(("обломок древней печати", "забытый свиток клана", "часть легендарного оружия", "карта тайного убежища"))
    append_biography(state, f"В области {region} найдено: {find}.", category="археология")
    return {"найдено": True, "находка": find, "регион": region}


def fog_of_war(*, relation: str, scout_level: int) -> dict[str, bool]:
    relation = relation.casefold()
    return {
        "владелец территории": relation in {"своя", "союзная"} or scout_level >= 20,
        "снабжение": relation == "своя" or scout_level >= 40,
        "гарнизон": relation == "своя" or scout_level >= 60,
        "тайные объекты": scout_level >= 85,
    }


def sensor_detection(world: WorldStateV60, village_key: str, *, intruder_stealth: int, chakra_power: int) -> dict[str, Any]:
    level = int((world.sensory_networks or {}).get(village_key, 0))
    detection = level * 18 + chakra_power // 8 + random.randint(0, 25) - intruder_stealth
    return {"обнаружен": detection >= 20, "сила сигнала": max(0, detection), "уровень сети": level}


def infiltration(*, stealth: int, barrier_power: int, patrol_power: int, cover_quality: int = 0) -> dict[str, Any]:
    attack = stealth + cover_quality // 2 + random.randint(0, 35)
    defense = barrier_power + patrol_power + random.randint(0, 30)
    success = attack > defense
    return {"успех": success, "перевес": attack - defense, "этап": "внутри деревни" if success else "обнаружен на границе"}


def realtime_defense(*, defenders: int, response_minutes: int, sensor_level: int, fortification: int) -> dict[str, Any]:
    response_bonus = max(0, 35 - response_minutes)
    power = defenders * 12 + sensor_level * 15 + fortification * 18 + response_bonus
    return {"сила обороны": power, "готовность": min(100, power // 3), "быстрый отклик": response_minutes <= 10}


def transfer_relic(relic: LegendaryRelicV60, *, new_owner_id: int, reason: str) -> None:
    history = list(relic.history or [])
    history.append({"от": relic.owner_user_id, "к": new_owner_id, "причина": reason[:160], "дата": utcnow().isoformat()})
    relic.owner_user_id = new_owner_id
    relic.owner_clan_id = None
    relic.history = history[-100:]


def merchant_reputation(state: ShinobiStateV60, *, merchant_key: str, delta: int) -> int:
    reps = dict(state.faction_reputation or {})
    key = f"торговец:{merchant_key}"
    reps[key] = max(-100, min(100, int(reps.get(key, 0)) + int(delta)))
    state.faction_reputation = reps
    return reps[key]


def advance_epoch(world: WorldStateV60, *, tension: float, reconstruction: int) -> str:
    if reconstruction >= 70:
        target = "Эпоха восстановления"
    elif tension >= 85:
        target = "Эпоха великой войны шиноби"
    elif tension >= 60:
        target = "Эпоха пограничных войн"
    elif tension >= 35:
        target = "Эпоха растущего напряжения"
    else:
        target = "Эпоха скрытых деревень"
    world.epoch = target
    return target


def ensure_nine_bijuu_rows() -> list[dict[str, str]]:
    return [
        {"ключ": "shukaku", "имя": "Шукаку", "хвостов": "1"},
        {"ключ": "matatabi", "имя": "Мататаби", "хвостов": "2"},
        {"ключ": "isobu", "имя": "Исобу", "хвостов": "3"},
        {"ключ": "son_goku", "имя": "Сон Гоку", "хвостов": "4"},
        {"ключ": "kokuo", "имя": "Кокуо", "хвостов": "5"},
        {"ключ": "saiken", "имя": "Сайкен", "хвостов": "6"},
        {"ключ": "chomei", "имя": "Чомей", "хвостов": "7"},
        {"ключ": "gyuki", "имя": "Гьюки", "хвостов": "8"},
        {"ключ": "kurama", "имя": "Курама", "хвостов": "9"},
    ]
