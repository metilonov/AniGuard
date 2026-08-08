from __future__ import annotations

import hashlib
import random
from dataclasses import asdict, dataclass
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.integrations.game_systems import mission_state_service
from app.naruto_game.models import NinjaProfile

from .world import get_world_state

CUSTOMERS = ["Совет деревни", "медицинский корпус", "торговая гильдия", "АНБУ", "старейшина клана", "пограничный отряд"]
GOALS = ["сопроводить караван", "найти пропавшего шиноби", "захватить свиток", "разведать лагерь", "защитить мост", "доставить лекарство", "обезвредить диверсанта"]
PLACES = ["лесная граница", "каменное ущелье", "туманный берег", "ветряной перевал", "старый храм", "нейтральный город"]
OBSTACLES = ["ложные следы", "засада", "гендзюцу", "непогода", "предатель внутри отряда", "перекрытый маршрут", "дефицит припасов"]
TWISTS = ["цель оказывается невиновной", "заказчик скрывает часть правды", "появляется второй отряд", "враг предлагает сделку", "на кону жизнь мирных жителей", "обнаруживается древний свиток"]
CHOICES = ["выполнить приказ", "спасти людей", "попытаться договориться", "отступить и собрать сведения", "разделить отряд"]


@dataclass(slots=True)
class ProceduralMission:
    key: str
    rank: str
    customer: str
    goal: str
    place: str
    obstacle: str
    twist: str
    choice: str
    reward_ryo: int
    energy_cost: int
    state: str = "accepted"


class ProceduralMissionService:
    async def generate(self, session: AsyncSession, profile: NinjaProfile, *, salt: str = "") -> ProceduralMission:
        world = await get_world_state(session)
        seed_raw = f"{profile.user_id}:{profile.level}:{profile.missions_completed}:{world.tick}:{salt}"
        seed = int(hashlib.sha256(seed_raw.encode()).hexdigest()[:16], 16)
        rng = random.Random(seed)
        rank = "D" if profile.level < 6 else "C" if profile.level < 15 else "B" if profile.level < 30 else "A" if profile.level < 55 else "S"
        scale = {"D": 1, "C": 2, "B": 4, "A": 7, "S": 11}[rank]
        event_hint = ""
        if world.active_events:
            event = rng.choice(world.active_events)
            event_hint = str(event.get("title") or event.get("kind") or "")
        obstacle = rng.choice(OBSTACLES)
        if event_hint:
            obstacle = f"{obstacle}; влияние события «{event_hint}»"
        place = rng.choice(PLACES)
        territories = list((world.territories or {}).items())
        if territories and rng.random() < 0.65:
            territory_key, territory = rng.choice(territories)
            if isinstance(territory, dict):
                owner = str(territory.get("owner") or "neutral")
                danger = int(territory.get("danger", 20))
                resource = str(territory.get("resource") or "неизвестно")
                place = f"{place} / {territory_key}"
                obstacle += f"; контроль: {owner}, опасность {danger}, ресурс {resource}"
        key = hashlib.sha1(seed_raw.encode()).hexdigest()[:10]
        return ProceduralMission(
            key=key,
            rank=rank,
            customer=rng.choice(CUSTOMERS),
            goal=rng.choice(GOALS),
            place=place,
            obstacle=obstacle,
            twist=rng.choice(TWISTS),
            choice=rng.choice(CHOICES),
            reward_ryo=150 * scale + rng.randint(20, 90) * scale,
            energy_cost=min(35, 5 + scale * 2),
        )

    @staticmethod
    def flow(initial: str = "accepted") -> Any:
        return mission_state_service.create(initial)

    @staticmethod
    def as_dict(mission: ProceduralMission) -> dict[str, Any]:
        return asdict(mission)


procedural_mission_service = ProceduralMissionService()
