from __future__ import annotations

import random
from datetime import timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.naruto_game.models import NinjaProfile
from .localization import village
from .models import ExpeditionV60, ShinobiStateV60, WorldChronicleV60, WorldStateV60, utcnow

REGIONS: dict[str, dict[str, Any]] = {
    "konoha": {"name": "Коноха", "country": "Страна Огня", "danger": 1, "resources": ["лечебные травы", "дерево", "бумага для печатей"]},
    "suna": {"name": "Сунагакуре", "country": "Страна Ветра", "danger": 2, "resources": ["редкие минералы", "ядовитые железы", "песчаные кристаллы"]},
    "kiri": {"name": "Киригакуре", "country": "Страна Воды", "danger": 3, "resources": ["лекарственные водоросли", "рыба", "сталь семи мечников"]},
    "kumo": {"name": "Кумогакуре", "country": "Страна Молнии", "danger": 3, "resources": ["проводящие металлы", "грозовые кристаллы", "руда"]},
    "iwa": {"name": "Ивагакуре", "country": "Страна Земли", "danger": 3, "resources": ["чакрокамень", "металл", "взрывная глина"]},
    "ame": {"name": "Амегакуре", "country": "Страна Дождя", "danger": 5, "resources": ["редкие свитки", "чёрный металл"]},
    "valley_end": {"name": "Долина Завершения", "country": "Страна Огня", "danger": 5, "resources": ["древние печати", "следы легендарной чакры"]},
    "forest_death": {"name": "Лес Смерти", "country": "Страна Огня", "danger": 4, "resources": ["ядовитые растения", "редкие травы", "контрактные звери"]},
    "orochimaru_lab": {"name": "Заброшенная лаборатория Орочимару", "country": "неизвестно", "danger": 8, "resources": ["образцы клеток", "запретные свитки", "проклятые артефакты"]},
    "akatsuki_hideout": {"name": "Убежище Акацуки", "country": "неизвестно", "danger": 9, "resources": ["кольца Акацуки", "секретные донесения", "редкие печати"]},
    "uchiha_temple": {"name": "Храм Учиха", "country": "Страна Огня", "danger": 7, "resources": ["каменные таблички", "записи додзюцу"]},
    "mount_myoboku": {"name": "Гора Мьёбоку", "country": "скрытая область", "danger": 6, "resources": ["природная энергия", "масло мудрецов"]},
    "ryuchi_cave": {"name": "Пещера Рьючи", "country": "скрытая область", "danger": 7, "resources": ["змеиный яд", "природная энергия"]},
    "shikkotsu_forest": {"name": "Лес Шиккоцу", "country": "скрытая область", "danger": 6, "resources": ["лечебная слизь", "природная энергия"]},
}

ROUTES: dict[str, tuple[str, ...]] = {
    "konoha": ("suna", "ame", "valley_end", "forest_death"),
    "suna": ("konoha", "iwa", "ame"),
    "kiri": ("kumo", "ame"),
    "kumo": ("kiri", "iwa", "ame"),
    "iwa": ("kumo", "suna", "ame"),
    "ame": ("konoha", "suna", "kiri", "kumo", "iwa", "akatsuki_hideout"),
    "valley_end": ("konoha", "uchiha_temple"),
    "forest_death": ("konoha", "orochimaru_lab"),
    "orochimaru_lab": ("forest_death", "ryuchi_cave"),
    "akatsuki_hideout": ("ame",),
    "uchiha_temple": ("valley_end",),
    "mount_myoboku": ("konoha",),
    "ryuchi_cave": ("orochimaru_lab",),
    "shikkotsu_forest": ("konoha",),
}

WEATHER = {
    "ясно": {"fire": 1.05, "wind": 1.02},
    "дождь": {"water": 1.15, "fire": 0.88, "stealth": 1.08},
    "гроза": {"lightning": 1.18, "water": 1.05, "accuracy": 0.95},
    "туман": {"accuracy": 0.85, "stealth": 1.20, "sensor": 1.12},
    "сильный ветер": {"wind": 1.15, "fire": 1.07, "projectile": 0.92},
    "песчаная буря": {"accuracy": 0.75, "earth": 1.10, "stealth": 1.10},
    "снег": {"water": 1.08, "speed": 0.92},
}

EVENT_TEMPLATES = (
    ("нападение нукенинов", "Отряд нукенинов замечен у торгового тракта. Если его не остановить, цены на оружие вырастут."),
    ("движение Акацуки", "Разведчики обнаружили следы Акацуки. Деревням требуется совместная разведка."),
    ("побег из тюрьмы", "Опасный преступник сбежал из тюрьмы и попал в Книгу Бинго."),
    ("дефицит лекарств", "После тяжёлых боёв госпиталям не хватает лекарств. Медики и травники получают особые задания."),
    ("караван чакрокристаллов", "Через регион проходит караван с чакрокристаллами. Его можно защищать или попытаться ограбить."),
    ("аномалия чакры", "Сенсорная сеть фиксирует неизвестную чакру. Возможно появление хвостатого зверя или сильного призыва."),
    ("след древнего клана", "Археологи нашли печать исчезнувшего клана. Открыта цепочка исследований."),
    ("пограничный конфликт", "Патрули двух деревень столкнулись на границе. Напряжение между странами растёт."),
    ("мировой босс", "В дикой области появился древний противник огромной силы. Деревням доступен совместный мировой рейд."),
    ("редкий странствующий шиноби", "Разведчики встретили редкого странствующего шиноби. Он предлагает особую тренировку и уникальную награду."),
    ("секретная миссия АНБУ", "Из штаба пришёл засекреченный приказ АНБУ. Детали открываются только участникам события."),
    ("нападение на караван", "На важный торговый караван напали наёмники. Защита маршрута влияет на снабжение деревень."),
)


def _default_weather() -> dict[str, str]:
    return {key: "ясно" for key in REGIONS}


def _default_supply() -> dict[str, int]:
    return {key: 100 for key in ("konoha", "suna", "kiri", "kumo", "iwa")}


def _default_sensors() -> dict[str, int]:
    return {key: 1 for key in ("konoha", "suna", "kiri", "kumo", "iwa")}


async def ensure_world(session: AsyncSession) -> WorldStateV60:
    state = await session.get(WorldStateV60, 1)
    if state is None:
        state = WorldStateV60(
            world_id=1,
            weather_by_region=_default_weather(),
            village_supply=_default_supply(),
            sensory_networks=_default_sensors(),
            routes={key: list(values) for key, values in ROUTES.items()},
            territories={key: {"owner": key if key in _default_supply() else "neutral", "stability": 100} for key in REGIONS},
            tensions={},
            village_projects={},
            trade_agreements=[],
            active_events=[],
            hidden_threats=[],
            reconstruction={},
        )
        session.add(state)
        await session.flush()
    return state


async def ensure_shinobi_state(session: AsyncSession, profile: NinjaProfile) -> ShinobiStateV60:
    row = await session.scalar(select(ShinobiStateV60).where(ShinobiStateV60.user_id == profile.user_id))
    if row is None:
        row = ShinobiStateV60(
            user_id=profile.user_id,
            location=profile.village if profile.village in REGIONS else "konoha",
            faction_reputation={profile.village: max(0, int(profile.reputation))},
            home_state={"тип": "комната шиноби", "уровень": 1, "трофеи": []},
            destiny_score={"герой": 0, "защитник": 0, "исследователь": 0, "преступник": 0, "наставник": 0},
            codex={},
            biography=[],
            profession_mastery={},
        )
        session.add(row)
        await session.flush()
    return row


def shortest_route(origin: str, destination: str, blocked: set[tuple[str, str]] | None = None) -> list[str]:
    origin = origin.casefold()
    destination = destination.casefold()
    if origin == destination:
        return [origin]
    blocked = blocked or set()
    queue: list[tuple[str, list[str]]] = [(origin, [origin])]
    seen = {origin}
    while queue:
        node, path = queue.pop(0)
        for nxt in ROUTES.get(node, ()):  # fallback works without NetworkX
            if (node, nxt) in blocked or (nxt, node) in blocked:
                continue
            if nxt == destination:
                return path + [nxt]
            if nxt not in seen:
                seen.add(nxt)
                queue.append((nxt, path + [nxt]))
    return []


def weather_effect(world: WorldStateV60, region: str, key: str) -> float:
    current = dict(world.weather_by_region or {}).get(region, "ясно")
    return float(WEATHER.get(current, {}).get(key, 1.0))


def world_text(world: WorldStateV60, region: str | None = None) -> str:
    region = region or "konoha"
    weather = dict(world.weather_by_region or {}).get(region, "ясно")
    supply = dict(world.village_supply or {}).get(region, 100)
    sensor = dict(world.sensory_networks or {}).get(region, 0)
    events = list(world.active_events or [])[-4:]
    event_lines = "\n".join(f"• {item.get('название', 'Событие')}: {item.get('описание', '')}" for item in events) or "• Крупных событий сейчас нет."
    return (
        "🌍 <b>Мир шиноби — версия 6.0</b>\n\n"
        f"Эпоха: <b>{world.epoch}</b>\n"
        f"День мира: <b>{world.day_number}</b> · Время: <b>{world.time_of_day}</b>\n"
        f"Регион: <b>{REGIONS.get(region, {}).get('name', region)}</b>\n"
        f"Погода: <b>{weather}</b>\n"
        f"Снабжение деревни: <b>{supply}%</b>\n"
        f"Уровень сенсорной сети: <b>{sensor}</b>\n\n"
        f"<b>Текущие события</b>\n{event_lines}"
    )


class ShinobiWorldV60:
    async def tick(self, session: AsyncSession, *, force_event: bool = False) -> WorldStateV60:
        world = await ensure_world(session)
        world.day_number += 1
        periods = ["рассвет", "день", "вечер", "ночь"]
        world.time_of_day = periods[world.day_number % len(periods)]
        weather = dict(world.weather_by_region or _default_weather())
        for region in REGIONS:
            if random.random() < 0.28:
                choices = list(WEATHER)
                if region == "suna":
                    choices += ["песчаная буря"] * 3
                if region in {"kiri", "ame"}:
                    choices += ["дождь", "туман"] * 2
                weather[region] = random.choice(choices)
        world.weather_by_region = weather

        events = [e for e in list(world.active_events or []) if int(e.get("осталось_дней", 1)) > 1]
        for e in events:
            e["осталось_дней"] = int(e.get("осталось_дней", 2)) - 1
        if force_event or random.random() < 0.42:
            title, description = random.choice(EVENT_TEMPLATES)
            region = random.choice(tuple(REGIONS))
            event = {
                "название": title,
                "описание": description,
                "регион": region,
                "опасность": random.randint(2, 9),
                "осталось_дней": random.randint(2, 5),
                "игроки_могут_предотвратить": True,
            }
            events.append(event)
            session.add(WorldChronicleV60(category="событие", title=title.capitalize(), text=description, region=region, data=event))
        world.active_events = events[-12:]

        # События влияют на снабжение и реконструкцию — механики связаны между собой.
        supply = dict(world.village_supply or _default_supply())
        for event in world.active_events:
            region = str(event.get("регион", ""))
            if region in supply and event.get("название") in {"нападение нукенинов", "дефицит лекарств", "пограничный конфликт"}:
                supply[region] = max(25, int(supply.get(region, 100)) - 3)
        world.village_supply = supply
        world.updated_at = utcnow()
        await session.flush()
        return world

    async def travel(self, session: AsyncSession, profile: NinjaProfile, destination: str) -> dict[str, Any]:
        destination = destination.casefold().strip()
        if destination not in REGIONS:
            raise ValueError("Неизвестная область мира шиноби.")
        state = await ensure_shinobi_state(session, profile)
        world = await ensure_world(session)
        blocked_pairs: set[tuple[str, str]] = set()
        for item in list(world.active_events or []):
            if item.get("название") == "пограничный конфликт":
                region = str(item.get("регион", ""))
                for nxt in ROUTES.get(region, ()):
                    blocked_pairs.add((region, nxt))
        route = shortest_route(state.location, destination, blocked_pairs)
        if not route:
            raise ValueError("Маршрут сейчас перекрыт войной, барьером или опасным событием.")
        steps = max(0, len(route) - 1)
        cost = steps * 4
        if profile.energy < cost:
            raise ValueError(f"Для пути требуется {cost} энергии.")
        profile.energy -= cost
        previous = state.location
        state.location = destination
        state.biography = list(state.biography or [])[-79:] + [{"дата": utcnow().isoformat(), "событие": f"Путь из {REGIONS.get(previous, {}).get('name', previous)} в {REGIONS[destination]['name']}"}]
        return {"route": route, "energy": cost, "destination": REGIONS[destination]["name"]}

    async def start_expedition(self, session: AsyncSession, profile: NinjaProfile, destination: str) -> ExpeditionV60:
        destination = destination.casefold().strip()
        if destination not in REGIONS:
            raise ValueError("Такой области нет на карте мира шиноби.")
        danger = int(REGIONS[destination]["danger"])
        energy_cost = 8 + danger * 2
        if profile.energy < energy_cost:
            raise ValueError(f"Для экспедиции требуется {energy_cost} энергии.")
        profile.energy -= energy_cost
        expedition = ExpeditionV60(
            leader_id=profile.user_id,
            destination=destination,
            status="в пути",
            members=[profile.user_id],
            supplies={"паёк": 3, "медицинский набор": 1, "кунаи": 6},
            danger=danger,
            ends_at=utcnow() + timedelta(minutes=max(5, danger * 4)),
        )
        session.add(expedition)
        await session.flush()
        return expedition

    async def resolve_expedition(self, session: AsyncSession, expedition: ExpeditionV60, profile: NinjaProfile) -> dict[str, Any]:
        if expedition.status == "завершена":
            return {"success": True, "text": "Экспедиция уже завершена."}
        danger = expedition.danger
        power = profile.level + profile.ninjutsu + profile.taijutsu + profile.genjutsu + profile.speed
        chance = max(0.2, min(0.92, 0.48 + (power - danger * 20) / 250.0))
        success = random.random() < chance
        discoveries = list(expedition.discoveries or [])
        if success:
            resource = random.choice(REGIONS[expedition.destination]["resources"])
            ryo = 450 * danger + random.randint(100, 600)
            profile.ryo += ryo
            profile.reputation += danger * 3
            discoveries.append({"находка": resource, "рё": ryo})
            text = f"Экспедиция успешна. Найдено: {resource}. Получено {ryo} рё."
        else:
            damage = min(profile.hp - 1 if profile.hp > 1 else 0, 8 + danger * 5)
            profile.hp = max(1, profile.hp - damage)
            profile.injuries = list(profile.injuries or []) + [{"тип": "травма после экспедиции", "тяжесть": min(5, max(1, danger // 2)), "получено": utcnow().isoformat()}]
            text = f"Экспедиция сорвалась. Получена травма, потеряно {damage} здоровья."
        expedition.status = "завершена"
        expedition.resolved_at = utcnow()
        expedition.discoveries = discoveries
        session.add(WorldChronicleV60(category="экспедиция", title=f"Экспедиция в {REGIONS[expedition.destination]['name']}", text=text, region=expedition.destination, actors=[profile.user_id]))
        return {"success": success, "text": text, "discoveries": discoveries}


shinobi_world_v60 = ShinobiWorldV60()
