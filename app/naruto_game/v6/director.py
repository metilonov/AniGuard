from __future__ import annotations

import random
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from .models import WorldChronicleV60
from .world import REGIONS, ensure_world, shinobi_world_v60

CHAIN_EVENTS = {
    "дождь": ("разлив реки", "Разлив реки повредил торговый путь. Караванам требуется охрана."),
    "гроза": ("сбой сенсорной сети", "Гроза перегрузила часть сенсорной сети. Разведчики получают повышенный приоритет."),
    "песчаная буря": ("исчезновение каравана", "Караван пропал в песчаной буре. Суна объявила поисковую экспедицию."),
    "туман": ("активность мечников", "В тумане замечена группа опасных мечников. Пограничные патрули усилены."),
}


class WorldDirectorV60:
    async def advance(self, session: AsyncSession, *, force_event: bool = False) -> dict[str, Any]:
        world = await shinobi_world_v60.tick(session, force_event=force_event)
        events = list(world.active_events or [])
        generated: list[dict[str, Any]] = []

        # Цепочки последствий: погода -> логистика -> задания -> хроника.
        for region, weather in dict(world.weather_by_region or {}).items():
            chain = CHAIN_EVENTS.get(weather)
            if not chain or random.random() > 0.14:
                continue
            title, text = chain
            row = {
                "название": title,
                "описание": text,
                "регион": region,
                "опасность": int(REGIONS.get(region, {}).get("danger", 2)) + 1,
                "осталось_дней": random.randint(1, 3),
                "источник": f"погода: {weather}",
                "игроки_могут_предотвратить": True,
            }
            events.append(row)
            generated.append(row)
            session.add(WorldChronicleV60(category="цепочка мира", title=title.capitalize(), text=text, region=region, data=row))

        # Игнорируемые угрозы усиливаются, а не исчезают без последствий.
        hidden = list(world.hidden_threats or [])
        for threat in hidden:
            threat["прогресс"] = min(100, int(threat.get("прогресс", 0)) + random.randint(2, 8))
            if threat["прогресс"] >= 100 and not threat.get("раскрыта"):
                threat["раскрыта"] = True
                event = {
                    "название": threat.get("название", "скрытая угроза"),
                    "описание": threat.get("последствие", "Скрытая угроза переросла в открытый кризис."),
                    "регион": threat.get("регион", "ame"),
                    "опасность": 9,
                    "осталось_дней": 5,
                    "игроки_могут_предотвратить": False,
                }
                events.append(event)
                generated.append(event)
        if not hidden and random.random() < 0.16:
            hidden.append({
                "название": "подготовка запретного ритуала",
                "регион": random.choice(tuple(REGIONS)),
                "прогресс": random.randint(5, 20),
                "раскрыта": False,
                "последствие": "Неизвестная организация завершила запретный ритуал. В мире появилась аномальная чакра.",
            })

        world.hidden_threats = hidden[-10:]
        world.active_events = events[-16:]
        await session.flush()
        return {"world": world, "generated": generated}


world_director_v60 = WorldDirectorV60()
