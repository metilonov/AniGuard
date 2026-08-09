from __future__ import annotations

import math
import random
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.naruto_game.models import NinjaProfile
from .localization import element
from .models import CustomTechniqueV60, ServerFirstV60, ShinobiStateV60, WorldChronicleV60

STYLE_KEYS = {
    "сбалансированный": "balanced",
    "натиск": "assault",
    "защита": "guard",
    "скорость": "speed",
    "гендзюцу": "genjutsu",
    "поддержка": "support",
    "сенсор": "sensor",
    "скрытность": "stealth",
}

DESTINY_LABELS = {
    "герой": "Герой деревни",
    "защитник": "Щит деревни",
    "исследователь": "Исследователь тайн чакры",
    "преступник": "Тень Книги Бинго",
    "наставник": "Легендарный наставник",
    "политик": "Голос совета Каге",
}

TITLE_RULES = (
    ("герой", 80, "Герой скрытой деревни"),
    ("защитник", 90, "Несокрушимый щит"),
    ("исследователь", 90, "Хранитель забытых свитков"),
    ("преступник", 90, "Тень Книги Бинго"),
    ("наставник", 80, "Учитель нового поколения"),
)

SUMMON_PATHS = {
    "toads": {"name": "Жабы горы Мьёбоку", "place": "mount_myoboku", "focus": "природная энергия"},
    "snakes": {"name": "Змеи пещеры Рьючи", "place": "ryuchi_cave", "focus": "яд и скрытность"},
    "slugs": {"name": "Слизни леса Шиккоцу", "place": "shikkotsu_forest", "focus": "медицинское ниндзюцу"},
    "ninken": {"name": "Нинкены", "place": "konoha", "focus": "поиск и выслеживание"},
    "hawks": {"name": "Ястребы", "place": "konoha", "focus": "разведка"},
}


def choose_combat_style(state: ShinobiStateV60, name: str) -> str:
    key = STYLE_KEYS.get(name.casefold().strip())
    if key is None:
        raise ValueError("Доступные стили: сбалансированный, натиск, защита, скорость, гендзюцу, поддержка, сенсор, скрытность.")
    state.combat_style = key
    return key


def technique_budget(*, level: int, chakra_cost: int, cooldown: int, drawback: str) -> int:
    budget = 90 + max(0, level) * 5 + chakra_cost * 2 + cooldown * 28
    if drawback and drawback.casefold() not in {"нет", "none", "-"}:
        budget += 90
    return min(1800, budget)


async def create_custom_technique(
    session: AsyncSession,
    profile: NinjaProfile,
    *,
    name: str,
    technique_element: str | None,
    kind: str,
    range_type: str,
    chakra_cost: int,
    power: int,
    accuracy: float,
    cooldown: int,
    drawback: str = "нет",
    effects: list[str] | None = None,
) -> CustomTechniqueV60:
    if profile.level < 35:
        raise ValueError("Создавать собственные техники можно с 35 уровня.")
    if len(name.strip()) < 3 or len(name) > 90:
        raise ValueError("Название техники должно содержать от 3 до 90 символов.")
    if chakra_cost < 10 or chakra_cost > max(80, profile.max_chakra):
        raise ValueError("Стоимость чакры выходит за допустимый диапазон.")
    if cooldown < 0 or cooldown > 8:
        raise ValueError("Перезарядка должна быть от 0 до 8 ходов.")
    accuracy = max(0.5, min(0.99, float(accuracy)))
    budget = technique_budget(level=profile.level, chakra_cost=chakra_cost, cooldown=cooldown, drawback=drawback)
    effect_cost = len(effects or []) * 60
    allowed_power = max(40, int((budget - effect_cost) * accuracy))
    if power > allowed_power:
        raise ValueError(f"Техника слишком сильна для текущих параметров. Максимальная сила: {allowed_power}.")
    row = CustomTechniqueV60(
        creator_id=profile.user_id,
        name=name.strip(),
        element=technique_element,
        kind=kind[:32],
        range_type=range_type[:32],
        chakra_cost=chakra_cost,
        power=power,
        accuracy=accuracy,
        cooldown=cooldown,
        drawback=drawback[:128],
        effects=list(effects or [])[:5],
    )
    session.add(row)
    await session.flush()
    return row


def destiny_event(state: ShinobiStateV60, *, category: str, value: int = 1) -> str:
    scores = dict(state.destiny_score or {})
    scores[category] = int(scores.get(category, 0)) + int(value)
    state.destiny_score = scores
    if scores:
        winner = max(scores, key=scores.get)
        if scores[winner] >= 12:
            state.destiny_path = DESTINY_LABELS.get(winner, winner)
    return state.destiny_path


def append_biography(state: ShinobiStateV60, text: str, *, category: str = "путь") -> None:
    from .models import utcnow
    history = list(state.biography or [])
    history.append({"дата": utcnow().isoformat(), "категория": category, "событие": text[:300]})
    state.biography = history[-200:]


def unlock_titles(profile: NinjaProfile, state: ShinobiStateV60) -> list[str]:
    existing = list(profile.titles or [])
    added: list[str] = []
    scores = dict(state.destiny_score or {})
    for key, threshold, title in TITLE_RULES:
        if int(scores.get(key, 0)) >= threshold and title not in existing:
            existing.append(title)
            added.append(title)
    if profile.pvp_wins >= 100 and "Сотня побед" not in existing:
        existing.append("Сотня побед")
        added.append("Сотня побед")
    if profile.missions_completed >= 300 and "Легенда миссий" not in existing:
        existing.append("Легенда миссий")
        added.append("Легенда миссий")
    profile.titles = existing
    return added


def summon_contract(state: ShinobiStateV60, summon_key: str, *, location: str) -> dict[str, Any]:
    data = SUMMON_PATHS.get(summon_key)
    if not data:
        raise ValueError("Неизвестный путь призыва.")
    if location != data["place"]:
        raise ValueError(f"Для заключения договора нужно прибыть в область: {data['name']}.")
    state.summon_key = summon_key
    state.summon_trust = max(10, state.summon_trust)
    return data


def train_summon(state: ShinobiStateV60, *, amount: int = 1) -> int:
    if not state.summon_key:
        raise ValueError("Сначала заключите контракт призыва.")
    state.summon_trust = min(100, state.summon_trust + max(1, amount))
    return state.summon_trust


def sage_training(profile: NinjaProfile, state: ShinobiStateV60) -> dict[str, Any]:
    if state.summon_key not in {"toads", "snakes", "slugs"}:
        raise ValueError("Для обучения режиму мудреца нужен контракт с одним из великих мест призыва.")
    if profile.level < 45:
        raise ValueError("Обучение режиму мудреца доступно с 45 уровня.")
    control = profile.chakra_control + state.summon_trust // 3
    gain = max(1, min(8, control // 15 + random.randint(0, 2)))
    state.sage_progress = min(100, state.sage_progress + gain)
    danger = state.sage_progress < 60 and random.random() > min(0.9, control / 100)
    if danger:
        profile.energy = max(0, profile.energy - 8)
        return {"progress": state.sage_progress, "warning": "Природная энергия вышла из равновесия. Потеряно 8 энергии."}
    return {"progress": state.sage_progress, "warning": None}


def reveal_hidden_trait(profile: NinjaProfile, state: ShinobiStateV60) -> str | None:
    if state.hidden_traits:
        return None
    if profile.level < 30 or profile.missions_completed < 35:
        return None
    roll = random.random()
    trait = None
    if roll < 0.025:
        trait = "отголосок чакры Сенджу"
    elif roll < 0.06:
        trait = "усиленная жизненная сила Узумаки"
    elif roll < 0.095:
        trait = "повышенная чувствительность к природной энергии"
    elif roll < 0.16:
        trait = "редкая совместимость с фуиндзюцу"
    if trait:
        state.hidden_traits = [trait]
        append_biography(state, f"Раскрыта скрытая наследственная особенность: {trait}.", category="родословная")
    return trait


async def claim_server_first(session: AsyncSession, *, key: str, title: str, user_id: int, data: dict[str, Any] | None = None) -> bool:
    existing = await session.scalar(select(ServerFirstV60).where(ServerFirstV60.achievement_key == key))
    if existing is not None:
        return False
    row = ServerFirstV60(achievement_key=key, title=title, user_id=user_id, data=data or {})
    session.add(row)
    session.add(WorldChronicleV60(category="первая легенда", title=title, text=f"На сервере впервые получено достижение «{title}».", actors=[user_id], data=data or {}))
    return True


def codex_discover(state: ShinobiStateV60, key: str, *, name: str, facts: list[str]) -> dict[str, Any]:
    codex = dict(state.codex or {})
    current = dict(codex.get(key) or {"название": name, "встреч": 0, "факты": []})
    current["встреч"] = int(current.get("встреч", 0)) + 1
    known = list(current.get("факты", []))
    reveal_count = min(len(facts), max(1, int(math.sqrt(current["встреч"]))))
    for fact in facts[:reveal_count]:
        if fact not in known:
            known.append(fact)
    current["факты"] = known
    codex[key] = current
    state.codex = codex
    return current


def describe_custom_technique(row: CustomTechniqueV60) -> str:
    return (
        f"📜 <b>{row.name}</b>\n"
        f"Стихия: {element(row.element)}\n"
        f"Тип: {row.kind}\n"
        f"Дальность: {row.range_type}\n"
        f"Сила: {row.power}\n"
        f"Чакра: {row.chakra_cost}\n"
        f"Точность: {int(row.accuracy * 100)}%\n"
        f"Перезарядка: {row.cooldown} ход.\n"
        f"Цена применения: {row.drawback}"
    )
