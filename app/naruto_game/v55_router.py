from __future__ import annotations

from aiogram import F, Router
from aiogram.filters import Command, CommandObject
from aiogram.types import Message

from app.db import SessionFactory
from app.integrations.runtime import integration_runtime

from .service import GameError, require_profile
from .v55.pvp import combat_power
from .v55.director import world_director_v2
from .v55.economy import economy_service_v2
from .v55.lineage import lineage_service
from .v55.missions import procedural_mission_service
from .v55.npc_memory import npc_memory_service_v2
from .v55.pvp import pvp_service_v2
from .v55.wars import village_war_service
from .v55.world import live_world_service

router = Router(name="naruto-v55")

VILLAGES = {"konoha", "suna", "kiri", "kumo", "iwa"}


async def _error(message: Message, exc: Exception) -> None:
    await message.answer(f"⚠️ {str(exc)[:500]}")


@router.message(Command("director"))
async def director_handler(message: Message) -> None:
    snapshot = await world_director_v2.snapshot()
    events = snapshot.get("events") or []
    event_lines = [f"• {event.get('title') or event.get('kind')}" for event in events[:5]] or ["• Спокойный период"]
    wars = snapshot.get("wars") or []
    war_lines = [f"• {war['attacker']} vs {war['defender']} — {war['score'][0]}:{war['score'][1]}" for war in wars[:5]] or ["• Активных войн нет"]
    await message.answer(
        "🌍 <b>Режиссёр мира шиноби 2.0</b>\n\n"
        f"Тик мира: <b>{snapshot.get('tick')}</b>\n"
        f"Эпоха: <b>{snapshot.get('epoch')}</b>\n"
        f"Напряжение: <b>{snapshot.get('tension')}%</b>\n\n"
        "<b>События</b>\n" + "\n".join(event_lines) + "\n\n"
        "<b>Войны</b>\n" + "\n".join(war_lines)
    )


@router.message(Command("route55"))
async def route_handler(message: Message, command: CommandObject) -> None:
    try:
        parts = (command.args or "").casefold().split()
        if len(parts) != 2 or any(part not in VILLAGES for part in parts):
            raise ValueError("Использование: /route55 konoha kiri")
        async with SessionFactory() as session:
            route = await live_world_service.route(session, parts[0], parts[1])
        if route.blocked:
            await message.answer("🗺 Безопасного маршрута сейчас нет.\n" + "\n".join(route.reasons))
            return
        await message.answer(f"🗺 <b>Маршрут</b>\n{' → '.join(route.route)}\nСтоимость пути: {route.cost}\n" + ("\n".join(route.reasons) if route.reasons else ""))
    except Exception as exc:
        await _error(message, exc)


@router.message(Command("mission55"))
async def mission55_handler(message: Message) -> None:
    try:
        async with SessionFactory() as session:
            profile = await require_profile(session, message.from_user.id)
            mission = await procedural_mission_service.generate(session, profile)
        await message.answer(
            f"📜 <b>Живая миссия {mission.rank}-ранга</b>\n\n"
            f"Заказчик: {mission.customer}\n"
            f"Цель: {mission.goal}\n"
            f"Место: {mission.place}\n"
            f"Осложнение: {mission.obstacle}\n"
            f"Поворот: {mission.twist}\n"
            f"Ключевой выбор: {mission.choice}\n\n"
            f"Награда: {mission.reward_ryo} рё\nЭнергия: -{mission.energy_cost}\nИдентификатор: <code>{mission.key}</code>"
        )
    except Exception as exc:
        await _error(message, exc)


@router.message(Command("match55"))
async def match55_handler(message: Message, command: CommandObject) -> None:
    try:
        parts = (command.args or "").casefold().split()
        queue_mode = bool(parts and parts[0] in {"queue", "очередь"})
        mode = (parts[1] if queue_mode and len(parts) > 1 else parts[0] if parts else "1v1")
        if mode not in {"1v1", "3v3", "clan"}:
            raise GameError("Режимы: 1v1, 3v3, clan. Для очереди: /match55 queue 3v3")
        async with SessionFactory() as session:
            profile = await require_profile(session, message.from_user.id)
            if queue_mode:
                queue_key = f"pvp:{mode}"
                await integration_runtime.queue_push(queue_key, str(profile.user_id), unique=True)
                opponent_id = await integration_runtime.queue_pop(queue_key, exclude=str(profile.user_id))
                if opponent_id is None:
                    size = await integration_runtime.queue_size(queue_key)
                    await message.answer(f"⏳ Вы в очереди боя игроков. Режим: {mode}. Сейчас ожидают: {size}.")
                    return
                await integration_runtime.queue_remove(queue_key, str(profile.user_id))
                opponent = await session.get(type(profile), int(opponent_id))
                if opponent is None:
                    await message.answer("⚔️ Соперник вышел из очереди. Попробуйте ещё раз.")
                    return
                my_rating = await pvp_service_v2.rating_row(session, profile.user_id, mode=mode, fallback=profile.arena_rating if mode == "1v1" else 1000)
                his_rating = await pvp_service_v2.rating_row(session, opponent.user_id, mode=mode, fallback=opponent.arena_rating if mode == "1v1" else 1000)
                await session.commit()
                await message.answer(
                    f"⚔️ <b>Пара найдена — {mode}</b>\n\n"
                    f"{profile.name} ({my_rating.rating:.0f}) vs {opponent.name} ({his_rating.rating:.0f})\n"
                    "Матч зарезервирован очередью Redis/runtime."
                )
                return
            candidates = await pvp_service_v2.matchmaking(session, profile, mode=mode)
            await session.commit()
        if not candidates:
            await message.answer("⚔️ Сейчас подходящих соперников нет.")
            return
        lines = [f"• <code>{item.user_id}</code> — рейтинг {item.rating}, сила {item.power}" for item in candidates]
        await message.answer(f"⚔️ <b>Бои игроков 2.0 — {mode}</b>\n\n" + "\n".join(lines) + f"\n\nОчередь: <code>/match55 queue {mode}</code>")
    except Exception as exc:
        await _error(message, exc)


@router.message(Command("raidqueue55"))
async def raidqueue55_handler(message: Message, command: CommandObject) -> None:
    try:
        action = (command.args or "join").casefold().strip()
        user_id = str(message.from_user.id)
        if action in {"leave", "выход", "уйти"}:
            await integration_runtime.queue_remove("raid:global", user_id)
            await message.answer("👹 Вы вышли из очереди глобального рейда.")
            return
        async with SessionFactory() as session:
            await require_profile(session, message.from_user.id)
        size = await integration_runtime.queue_push("raid:global", user_id, unique=True)
        await message.answer(f"👹 Вы в очереди глобального рейда. Участников: {size}.\nВыход: /raidqueue55 leave")
    except Exception as exc:
        await _error(message, exc)


@router.message(Command("economy55"))
async def economy55_handler(message: Message, command: CommandObject) -> None:
    try:
        parts = (command.args or "").casefold().split()
        history_mode = bool(parts and parts[0] in {"history", "история"})
        item = (parts[1] if history_mode and len(parts) > 1 else parts[0] if parts else "kunai")
        async with SessionFactory() as session:
            profile = await require_profile(session, message.from_user.id)
            if history_mode:
                rows = await economy_service_v2.price_history(session, item, village=profile.village, limit=12)
                if not rows:
                    await message.answer(f"📈 Истории цены <code>{item}</code> пока нет.")
                    return
                lines = [f"• тик {row.get('tick')}: {row.get('price')} рё ({row.get('side')})" for row in rows]
                await message.answer(f"📈 <b>История цены — {item}</b>\n\n" + "\n".join(lines))
                return
            quote = await economy_service_v2.quote(session, item, profile.village)
        await message.answer(
            "💰 <b>Экономика 2.0</b>\n\n"
            f"Предмет: <code>{quote['item']}</code>\n"
            f"Деревня: {quote['village']}\n"
            f"Базовая цена: {quote['base']} рё\n"
            f"Текущая цена: <b>{quote['price']} рё</b>\n"
            f"Налог: {quote['tax_percent']}% | Фактор мира: {quote['world_factor']}\n"
            f"Источники ресурса: {quote['controlled_sources']} | Перекрытые пути: {quote['blocked_routes']}\n"
            f"Запасы: {quote['stock_index']} | Спрос: {quote['demand_index']}\n\n"
            f"История: <code>/economy55 history {quote['item']}</code>"
        )
    except Exception as exc:
        await _error(message, exc)


@router.message(Command("tax55"))
async def tax55_handler(message: Message, command: CommandObject) -> None:
    try:
        async with SessionFactory() as session:
            profile = await require_profile(session, message.from_user.id)
            if profile.ninja_rank != "kage":
                raise GameError("Менять налог деревни может только Каге.")
            raw = (command.args or "").strip().replace(",", ".")
            if not raw:
                quote = await economy_service_v2.quote(session, "kunai", profile.village)
                await message.answer(f"🏯 Налог {profile.village}: <b>{quote['tax_percent']}%</b>. Диапазон 0–5%.")
                return
            try:
                value = float(raw)
            except ValueError:
                raise GameError("Укажите размер налога от 0 до 5 процентов.")
            if value < 0 or value > 5:
                raise GameError("Налог можно установить только от 0 до 5%.")
            value = await economy_service_v2.set_tax(session, profile.village, value)
            await session.commit()
        await message.answer(f"🏯 Налог деревни {profile.village} установлен: <b>{value}%</b>.")
    except Exception as exc:
        await _error(message, exc)


@router.message(Command("lineage55"))
async def lineage55_handler(message: Message) -> None:
    try:
        async with SessionFactory() as session:
            profile = await require_profile(session, message.from_user.id)
            lineage = await lineage_service.ensure(session, profile)
            await session.commit()
        latent = lineage.latent_gene or "не раскрыт"
        await message.answer(
            "🧬 <b>Родословная</b>\n\n"
            f"Династия: {lineage.dynasty_name}\n"
            f"Наследуемые черты: {', '.join(lineage.inherited_traits or []) or 'нет'}\n"
            f"Скрытый ген: {latent}\n"
            f"Очки наследия: {lineage.legacy_points}\n\n"
            f"<b>Родословная</b>\n{lineage_service.tree_text(lineage)}"
        )
    except Exception as exc:
        await _error(message, exc)


@router.message(Command("npcmemory55"))
async def npc_memory_handler(message: Message, command: CommandObject) -> None:
    try:
        raw = (command.args or "").strip()
        npc, sep, query = raw.partition(" ")
        if not sep or not query:
            raise ValueError("Выберите персонажа мира и задайте вопрос о его воспоминаниях.")
        async with SessionFactory() as session:
            await require_profile(session, message.from_user.id)
            memories = await npc_memory_service_v2.recall(session, user_id=message.from_user.id, npc_key=npc, query=query)
        if not memories:
            await message.answer("🧠 У этого персонажа мира пока нет важных воспоминаний о вас.")
            return
        lines = [f"• {row.text}" for row in memories]
        await message.answer(f"🧠 <b>Память персонажа мира: {npc}</b>\n\n" + "\n".join(lines))
    except Exception as exc:
        await _error(message, exc)


@router.message(Command("war55"))
async def war55_handler(message: Message, command: CommandObject) -> None:
    try:
        parts = (command.args or "").casefold().split()
        async with SessionFactory() as session:
            profile = await require_profile(session, message.from_user.id)
            if parts and parts[0] in {"start", "начать"}:
                if profile.ninja_rank != "kage":
                    raise GameError("Объявлять мобилизацию может только Каге.")
                if len(parts) < 2 or parts[1] not in VILLAGES:
                    raise GameError("Выберите деревню-противника в разделе войны.")
                war = await village_war_service.start(session, profile.village, parts[1])
                await session.commit()
                await message.answer(f"🏯 Мобилизация началась: <b>{war.attacker}</b> против <b>{war.defender}</b>. Война #{war.id}.")
                return
            if parts and parts[0] in {"fight", "бой", "contribute", "supply", "снабжение", "recon", "разведка"}:
                if len(parts) < 2 or not parts[1].isdigit():
                    raise GameError("Выберите действие войны: бой, снабжение или разведка.")
                action = parts[0]
                kind = "logistics" if action in {"supply", "снабжение"} else "recon" if action in {"recon", "разведка"} else "front"
                energy_cost = 8 if kind == "logistics" else 10 if kind == "recon" else 12
                if profile.energy < energy_cost:
                    raise GameError(f"Нужно минимум {energy_cost} энергии для этого действия.")
                result = await village_war_service.contribute(
                    session,
                    int(parts[1]),
                    profile.village,
                    power=combat_power(profile),
                    kind=kind,
                )
                profile.energy -= energy_cost
                if kind == "front":
                    profile.village_points += max(1, int(result.get("points", 0)) // 12)
                    profile.ryo += max(25, int(result.get("points", 0)) * 2)
                    text = (
                        f"⚔️ Вклад во фронт: +{result['points']} очков.\n"
                        f"Снабжение осталось: {result.get('logistics', 0)}\n"
                        f"Счёт: {result['attacker_score']} : {result['defender_score']}"
                    )
                elif kind == "logistics":
                    profile.village_points += 2
                    text = f"📦 Снабжение усилено на +{result.get('supply', 0)}. Запас: {result.get('logistics', 0)}."
                else:
                    profile.village_points += 2
                    text = f"🕵 Разведданные +{result.get('intel', 0)}. Уровень разведки: {result.get('intel_total', 0)}."
                await session.commit()
                await message.answer(text)
                return
            wars = await village_war_service.active(session)
        if not wars:
            await message.answer("🏯 Войны деревень сейчас не идут.")
            return
        lines = [f"• #{war.id} {war.attacker} vs {war.defender}: {war.attacker_score}:{war.defender_score} ({war.status})" for war in wars]
        await message.answer(
            "🏯 <b>Войны деревень</b>\n\n" + "\n".join(lines)
            + "\n\n⚔️ Бой на фронте\n📦 Снабжение фронта\n🕵 Разведка противника"
        )
    except Exception as exc:
        await _error(message, exc)


@router.message(Command("capture55"))
async def capture55_handler(message: Message, command: CommandObject) -> None:
    try:
        territory = (command.args or "").strip().casefold()
        if not territory:
            raise GameError("Выберите территорию для захвата на карте мира.")
        async with SessionFactory() as session:
            profile = await require_profile(session, message.from_user.id)
            result = await live_world_service.capture(session, territory, profile.village, power=combat_power(profile))
            await session.commit()
        if result["success"]:
            await message.answer(f"🗺 Территория <b>{territory}</b> перешла от {result['before']} к <b>{result['after']}</b>.")
        else:
            await message.answer(f"🗺 Захват {territory} провален. Опасность: {result['danger']}.")
    except Exception as exc:
        await _error(message, exc)


@router.message(F.text.regexp(r"(?i)^\s*Наруто,\s*(?:директор мира|мир v5\.5)\s*$"))
async def natural_director_handler(message: Message) -> None:
    await director_handler(message)
