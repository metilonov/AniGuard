from __future__ import annotations

import random
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.naruto_game.models import NinjaProfile
from .models import ShinobiSquadV60, ShinobiStateV60, WorldChronicleV60, utcnow

CLAN_ROLES_RU = (
    "👑 Клан-лидер",
    "⚔️ Джонин-командир",
    "🕵 АНБУ-разведчик",
    "💰 Хранитель свитков и казны",
    "🥷 Элитный шиноби",
    "🎓 Генин",
)

BOND_LEVELS = (
    (0, "Незнакомцы"),
    (10, "Знакомые"),
    (25, "Товарищи"),
    (45, "Союзники"),
    (70, "Близкие союзники"),
    (90, "Легендарная связь"),
)


def bond_label(value: int) -> str:
    label = BOND_LEVELS[0][1]
    for threshold, name in BOND_LEVELS:
        if value >= threshold:
            label = name
    return label


def update_relationship(profile: NinjaProfile, target_id: int, delta: int) -> dict[str, Any]:
    relations = dict(profile.relations or {})
    key = str(target_id)
    current = int(relations.get(key, 0))
    new_value = max(-100, min(100, current + delta))
    relations[key] = new_value
    profile.relations = relations
    return {"value": new_value, "label": bond_label(max(0, new_value)) if new_value >= 0 else "Вражда"}


async def create_squad(session: AsyncSession, profile: NinjaProfile, name: str) -> ShinobiSquadV60:
    existing = await session.scalar(select(ShinobiSquadV60).where(ShinobiSquadV60.name == name.strip()))
    if existing:
        raise ValueError("Команда с таким названием уже существует.")
    squad = ShinobiSquadV60(name=name.strip()[:64], leader_id=profile.user_id, members=[profile.user_id], village=profile.village, bond_level=1)
    session.add(squad)
    await session.flush()
    return squad


def add_squad_member(squad: ShinobiSquadV60, user_id: int) -> None:
    members = list(squad.members or [])
    if user_id in members:
        return
    if len(members) >= 4:
        raise ValueError("В постоянной команде может быть не больше четырёх шиноби.")
    members.append(user_id)
    squad.members = members


def teamwork_progress(squad: ShinobiSquadV60, amount: int) -> dict[str, Any]:
    squad.teamwork_xp += max(0, amount)
    old = squad.bond_level
    squad.bond_level = min(100, 1 + squad.teamwork_xp // 50)
    unlocked = None
    if squad.bond_level >= 25 and old < 25:
        unlocked = "Комбинированная техника I"
    elif squad.bond_level >= 50 and old < 50:
        unlocked = "Комбинированная техника II"
    elif squad.bond_level >= 80 and old < 80:
        unlocked = "Связка легендарной команды"
    if unlocked:
        combos = list(squad.combo_techniques or [])
        if unlocked not in combos:
            combos.append(unlocked)
        squad.combo_techniques = combos
    return {"bond": squad.bond_level, "unlocked": unlocked}


def assign_rival(state: ShinobiStateV60, rival_user_id: int) -> None:
    if rival_user_id == state.user_id:
        raise ValueError("Нельзя назначить самого себя соперником.")
    state.rival_user_id = rival_user_id


def set_disguise(state: ShinobiStateV60, *, alias: str, village_name: str, cover_story: str, skill: int) -> dict[str, Any]:
    quality = max(1, min(100, int(skill)))
    state.disguise = {
        "псевдоним": alias[:64],
        "деревня": village_name[:64],
        "легенда": cover_story[:300],
        "качество": quality,
        "раскрыта": False,
    }
    return state.disguise


def investigate_disguise(state: ShinobiStateV60, *, investigator_sensor: int) -> bool:
    disguise = dict(state.disguise or {})
    if not disguise or disguise.get("раскрыта"):
        return True
    quality = int(disguise.get("качество", 1))
    chance = max(0.08, min(0.92, 0.22 + (investigator_sensor - quality) / 100.0))
    revealed = random.random() < chance
    if revealed:
        disguise["раскрыта"] = True
        state.disguise = disguise
    return revealed


def capture_player(state: ShinobiStateV60, *, captor_village: str, reason: str) -> None:
    state.prisoner_state = {
        "в плену": True,
        "деревня": captor_village,
        "причина": reason[:200],
        "с": utcnow().isoformat(),
    }


def release_player(state: ShinobiStateV60, *, reason: str) -> None:
    state.prisoner_state = {"в плену": False, "освобождён": utcnow().isoformat(), "причина": reason[:200]}


def rescue_intervention(relationship: int, *, ally_hp_ratio: float) -> dict[str, Any]:
    if relationship < 70 or ally_hp_ratio > 0.25:
        return {"intervened": False}
    chance = min(0.8, 0.18 + relationship / 160.0)
    if random.random() <= chance:
        return {"intervened": True, "text": "Сильная связь сработала: союзник вмешался и принял часть смертельного удара."}
    return {"intervened": False}


async def chronicle_social_event(session: AsyncSession, *, title: str, text: str, actors: list[int]) -> None:
    session.add(WorldChronicleV60(category="отношения", title=title[:160], text=text[:1200], actors=actors[:10]))
