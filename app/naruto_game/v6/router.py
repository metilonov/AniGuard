from __future__ import annotations

from typing import Any

from aiogram import F, Router
from aiogram.types import CallbackQuery, FSInputFile, Message
from sqlalchemy import select

from app.db import SessionFactory
from app.naruto_game.service import GameError, require_profile
from app.naruto_game.media import get_screen_media
from .catalog import FEATURES_V60, feature_summary
from .economy import regional_price
from .localization import element, rank, village
from .models import ExpeditionV60, ShinobiSquadV60, WorldChronicleV60
from .progression import choose_combat_style, destiny_event, sage_training, summon_contract, unlock_titles
from .social import CLAN_ROLES_RU
from .ui import back_v6, expedition_menu, features_menu, main_menu_v60, region_menu, style_menu, summon_menu
from .world import REGIONS, ensure_shinobi_state, ensure_world, shinobi_world_v60, world_text

router = Router(name="naruto-v6")

STYLE_NAME = {
    "balanced": "Сбалансированный",
    "assault": "Натиск",
    "guard": "Железная защита",
    "speed": "Молниеносный",
    "genjutsu": "Иллюзионист",
    "support": "Поддержка",
    "sensor": "Сенсор",
    "stealth": "Скрытный",
}


async def _answer_error(target: Message, exc: Exception) -> None:
    if isinstance(exc, (GameError, ValueError)):
        await target.answer(f"❌ {exc}")
    else:
        await target.answer("❌ Не удалось выполнить действие мира шиноби. Попробуйте ещё раз.")


async def _edit(callback: CallbackQuery, text: str, markup=None) -> None:
    if not callback.message:
        return
    try:
        await callback.message.edit_text(text, reply_markup=markup)
    except Exception:
        await callback.message.answer(text, reply_markup=markup)
    try:
        await callback.answer()
    except Exception:
        pass


@router.callback_query(F.data == "ng6:home")
async def v6_home(callback: CallbackQuery) -> None:
    if not callback.from_user:
        return
    async with SessionFactory() as session:
        profile = await require_profile(session, callback.from_user.id)
        state = await ensure_shinobi_state(session, profile)
        await session.commit()
    text = (
        "🍥 <b>AniGuard 6.1 — Мир шиноби</b>\n\n"
        f"Шиноби: <b>{profile.name}</b> · {rank(profile.ninja_rank)}\n"
        f"Деревня: <b>{village(profile.village)}</b>\n"
        f"Сейчас: <b>{REGIONS.get(state.location, {}).get('name', state.location)}</b>\n"
        f"Боевой стиль: <b>{STYLE_NAME.get(state.combat_style, 'Сбалансированный')}</b>\n"
        f"Путь судьбы: <b>{state.destiny_path}</b>\n\n"
        "Здесь собраны живой мир, войны деревень, экспедиции, скрытность, призывы, режим мудреца, судьба, кланы, экономика и история сервера."
    )
    await _edit(callback, text, main_menu_v60())


@router.callback_query(F.data == "ng6:world")
async def v6_world(callback: CallbackQuery) -> None:
    if not callback.from_user:
        return
    async with SessionFactory() as session:
        profile = await require_profile(session, callback.from_user.id)
        state = await ensure_shinobi_state(session, profile)
        world = await ensure_world(session)
    await _edit(callback, world_text(world, state.location), back_v6())


@router.callback_query(F.data == "ng6:travel")
async def v6_travel_menu(callback: CallbackQuery) -> None:
    await _edit(callback, "🗺 <b>Путешествие по миру шиноби</b>\n\nВыберите область. Переход расходует энергию, а войны и события могут перекрыть путь.", region_menu())


@router.callback_query(F.data.startswith("ng6:go:"))
async def v6_travel(callback: CallbackQuery) -> None:
    if not callback.from_user or not callback.message:
        return
    destination = callback.data.split(":", 2)[2]
    try:
        async with SessionFactory() as session:
            profile = await require_profile(session, callback.from_user.id)
            result = await shinobi_world_v60.travel(session, profile, destination)
            await session.commit()
        route_names = " → ".join(REGIONS.get(key, {}).get("name", key) for key in result["route"])
        await _edit(callback, f"🧭 <b>Путь завершён</b>\n\nМаршрут: {route_names}\nПотрачено энергии: {result['energy']}\nМесто прибытия: <b>{result['destination']}</b>", back_v6())
    except Exception as exc:
        await callback.answer(str(exc), show_alert=True)


@router.callback_query(F.data == "ng6:styles")
async def v6_styles(callback: CallbackQuery) -> None:
    await _edit(callback, "🥷 <b>Боевые стили шиноби</b>\n\nСтиль меняет урон, защиту, скорость и тактику. Выберите основной путь боя.", style_menu())


@router.callback_query(F.data.startswith("ng6:style:"))
async def v6_set_style(callback: CallbackQuery) -> None:
    if not callback.from_user:
        return
    name = callback.data.split(":", 2)[2]
    try:
        async with SessionFactory() as session:
            profile = await require_profile(session, callback.from_user.id)
            state = await ensure_shinobi_state(session, profile)
            key = choose_combat_style(state, name)
            await session.commit()
        await _edit(callback, f"🥷 Новый боевой стиль: <b>{STYLE_NAME.get(key, name)}</b>.\n\nОн будет учитываться боевым движком 6.0.", style_menu())
    except Exception as exc:
        await callback.answer(str(exc), show_alert=True)


@router.callback_query(F.data == "ng6:expeditions")
async def v6_expedition_menu(callback: CallbackQuery) -> None:
    await _edit(callback, "🧭 <b>Экспедиции</b>\n\nОпасные области дают редкие материалы, тайные свитки и сюжетные открытия. Чем опаснее область, тем выше риск получить ранение.", expedition_menu())


@router.callback_query(F.data.startswith("ng6:expedition:"))
async def v6_start_expedition(callback: CallbackQuery) -> None:
    if not callback.from_user:
        return
    destination = callback.data.split(":", 2)[2]
    try:
        async with SessionFactory() as session:
            profile = await require_profile(session, callback.from_user.id)
            row = await shinobi_world_v60.start_expedition(session, profile, destination)
            await session.commit()
        await _edit(callback, f"🧭 Экспедиция #{row.id} отправилась в <b>{REGIONS[row.destination]['name']}</b>.\nОпасность: {row.danger}/10.\n\nВернитесь в раздел экспедиций позже — мир продолжает жить даже без вашего участия.", back_v6())
    except Exception as exc:
        await callback.answer(str(exc), show_alert=True)


@router.callback_query(F.data == "ng6:summons")
async def v6_summons(callback: CallbackQuery) -> None:
    await _edit(callback, "🐸 <b>Контракты призыва и режим мудреца</b>\n\nДля великих договоров нужно физически добраться до соответствующей скрытой области мира.", summon_menu())


@router.callback_query(F.data.startswith("ng6:summon:"))
async def v6_contract(callback: CallbackQuery) -> None:
    if not callback.from_user:
        return
    key = callback.data.split(":", 2)[2]
    try:
        async with SessionFactory() as session:
            profile = await require_profile(session, callback.from_user.id)
            state = await ensure_shinobi_state(session, profile)
            data = summon_contract(state, key, location=state.location)
            profile.summons = list(dict.fromkeys([*(profile.summons or []), key]))
            await session.commit()
        await _edit(callback, f"🐾 Заключён договор: <b>{data['name']}</b>.\nГлавное направление: {data['focus']}.\nДоверие призыва теперь развивается отдельно.", summon_menu())
    except Exception as exc:
        await callback.answer(str(exc), show_alert=True)


@router.callback_query(F.data == "ng6:sage")
async def v6_sage(callback: CallbackQuery) -> None:
    if not callback.from_user:
        return
    try:
        async with SessionFactory() as session:
            profile = await require_profile(session, callback.from_user.id)
            state = await ensure_shinobi_state(session, profile)
            result = sage_training(profile, state)
            await session.commit()
        warning = f"\n⚠️ {result['warning']}" if result.get("warning") else ""
        await _edit(callback, f"🌿 <b>Тренировка природной энергии</b>\n\nОсвоение режима мудреца: <b>{result['progress']}%</b>{warning}", summon_menu())
    except Exception as exc:
        await callback.answer(str(exc), show_alert=True)


@router.callback_query(F.data == "ng6:injuries")
async def v6_injuries(callback: CallbackQuery) -> None:
    if not callback.from_user:
        return
    async with SessionFactory() as session:
        profile = await require_profile(session, callback.from_user.id)
    rows = list(profile.injuries or [])
    body = "\n".join(f"• {row.get('тип', 'Ранение')} · тяжесть {row.get('тяжесть', 1)}/5" for row in rows[-8:]) or "• Серьёзных ранений нет."
    await _edit(callback, f"🩸 <b>Состояние после боёв</b>\n\n{body}\n\nМедицинское ниндзюцу, госпиталь и лечебные предметы снимают последствия.", back_v6())


@router.callback_query(F.data == "ng6:destiny")
async def v6_destiny(callback: CallbackQuery) -> None:
    if not callback.from_user:
        return
    async with SessionFactory() as session:
        profile = await require_profile(session, callback.from_user.id)
        state = await ensure_shinobi_state(session, profile)
        unlock_titles(profile, state)
        await session.commit()
    traits = ", ".join(state.hidden_traits or []) or "пока не раскрыты"
    await _edit(callback, f"🧬 <b>Судьба шиноби</b>\n\nПуть: <b>{state.destiny_path}</b>\nСкрытые особенности: {traits}\nРежим мудреца: {state.sage_progress}%\nДоверие призыва: {state.summon_trust}%\n\nСудьба формируется из всей истории решений, а не одной кнопки.", back_v6())


@router.callback_query(F.data == "ng6:biography")
async def v6_biography(callback: CallbackQuery) -> None:
    if not callback.from_user:
        return
    async with SessionFactory() as session:
        profile = await require_profile(session, callback.from_user.id)
        state = await ensure_shinobi_state(session, profile)
    rows = list(state.biography or [])[-10:]
    text = "\n".join(f"• {row.get('событие', '')}" for row in rows) or "• Личная хроника только начинается."
    await _edit(callback, f"📖 <b>Биография {profile.name}</b>\n\n{text}", back_v6())


@router.callback_query(F.data == "ng6:codex")
async def v6_codex(callback: CallbackQuery) -> None:
    if not callback.from_user:
        return
    async with SessionFactory() as session:
        profile = await require_profile(session, callback.from_user.id)
        state = await ensure_shinobi_state(session, profile)
    codex = dict(state.codex or {})
    if not codex:
        body = "• Пока нет раскрытых досье. Встречайте врагов, исследуйте руины и проводите разведку."
    else:
        body = "\n".join(f"• {row.get('название', key)} — открыто фактов: {len(row.get('факты', []))}" for key, row in list(codex.items())[-12:])
    await _edit(callback, f"📚 <b>Личная энциклопедия шиноби</b>\n\n{body}", back_v6())


@router.callback_query(F.data == "ng6:chronicle")
async def v6_chronicle(callback: CallbackQuery) -> None:
    async with SessionFactory() as session:
        rows = (await session.scalars(select(WorldChronicleV60).order_by(WorldChronicleV60.id.desc()).limit(10))).all()
    body = "\n".join(f"• <b>{row.title}</b> — {row.text[:180]}" for row in rows) or "• Хроника новой эпохи пока пуста."
    await _edit(callback, f"📰 <b>Хроника мира шиноби</b>\n\n{body}", back_v6())


@router.callback_query(F.data == "ng6:economy")
async def v6_economy(callback: CallbackQuery) -> None:
    if not callback.from_user:
        return
    async with SessionFactory() as session:
        profile = await require_profile(session, callback.from_user.id)
        world = await ensure_world(session)
        prices = [("Кунай", regional_price("kunai", profile.village, world)), ("Лечебная трава", regional_price("herb", profile.village, world)), ("Кристалл чакры", regional_price("chakra_crystal", profile.village, world))]
    body = "\n".join(f"• {name}: <b>{price} рё</b>" for name, price in prices)
    await _edit(callback, f"💰 <b>Живая экономика — {village(profile.village)}</b>\n\n{body}\n\nЦены зависят от ресурсов, снабжения, войн, караванов и торговых договоров.", back_v6())


@router.callback_query(F.data == "ng6:squad")
async def v6_squad(callback: CallbackQuery) -> None:
    if not callback.from_user:
        return
    async with SessionFactory() as session:
        squads = (await session.scalars(select(ShinobiSquadV60))).all()
        squad = next((row for row in squads if callback.from_user.id in (row.members or [])), None)
    if squad:
        text = f"👥 <b>{squad.name}</b>\nУчастников: {len(squad.members or [])}/4\nСвязь команды: {squad.bond_level}%\nКомбинации: {', '.join(squad.combo_techniques or []) or 'ещё не открыты'}"
    else:
        text = "👥 <b>Постоянная команда шиноби</b>\n\nУ вас пока нет команды. Команды до четырёх человек развивают совместимость и открывают комбинированные техники."
    await _edit(callback, text, back_v6())


@router.callback_query(F.data == "ng6:relations")
async def v6_relations(callback: CallbackQuery) -> None:
    await _edit(callback, "🤝 <b>Отношения мира шиноби</b>\n\nДружба, соперничество, доверие и вражда влияют на вмешательство союзников, совместные техники, персональные события и отношение персонажей мира.", back_v6())


@router.callback_query(F.data == "ng6:war")
async def v6_war(callback: CallbackQuery) -> None:
    roles = "\n".join(f"• {role}" for role in CLAN_ROLES_RU)
    await _edit(callback, "🏯 <b>Война и разведка 6.0</b>\n\nВойна строится на фронтах, снабжении, сенсорной сети, разведке, плене и восстановлении. Скрытность позволяет проникать через границы, а информация может быть неполной или ложной.\n\n<b>Роли клана</b>\n" + roles, back_v6())


@router.callback_query(F.data == "ng6:battle")
async def v6_battle(callback: CallbackQuery) -> None:
    await _edit(callback, "⚔️ <b>Боевой движок 6.1</b>\n\nУчитываются боевой стиль, стихии, погода, ручные печати, дистанция, скрытность, ранения, яды, призывы, запретные техники и командные комбинации. Сильнейшая техника не всегда является лучшим выбором.", back_v6())


@router.callback_query(F.data == "ng6:technique")
async def v6_technique(callback: CallbackQuery) -> None:
    await _edit(callback, "📜 <b>Собственные техники</b>\n\nС 35 уровня можно создавать технику из стихии, дальности, стоимости чакры, силы, точности, перезарядки и побочного эффекта. Баланс рассчитывается автоматически, поэтому нельзя создать бесконечную технику без цены.", back_v6())


@router.callback_query(F.data == "ng6:dungeons")
async def v6_dungeons(callback: CallbackQuery) -> None:
    await _edit(callback, "🏚 <b>Тайные места</b>\n\nЛаборатория Орочимару, убежища Акацуки, храм Учиха, Лес Смерти и скрытые области призыва содержат ловушки, этажи, боссов, проклятые предметы и записи древних кланов.", back_v6())


@router.callback_query(F.data.regexp(r"^ng6:features(?::\d+)?$"))
async def v6_features(callback: CallbackQuery) -> None:
    page_size = 10
    parts = (callback.data or "ng6:features").split(":")
    page = int(parts[2]) if len(parts) > 2 and parts[2].isdigit() else 0
    total_pages = max(1, (len(FEATURES_V60) + page_size - 1) // page_size)
    page = max(0, min(page, total_pages - 1))
    start = page * page_size
    rows = FEATURES_V60[start:start + page_size]
    body = "\n".join(f"<b>№{item.number}</b> · {item.title} — {item.domain}" for item in rows)
    summary = feature_summary()
    summary_text = " · ".join(f"{domain}: {count}" for domain, count in sorted(summary.items(), key=lambda item: (-item[1], item[0])))
    await _edit(
        callback,
        f"⚙️ <b>AniGuard 6.1 — 110 систем + визуальный пакет</b>\nСтраница {page + 1}/{total_pages}\n\n{body}\n\n<b>Разделы:</b> {summary_text}\n\nВсе надписи, кнопки и создаваемые изображения для пользователя русифицированы.",
        features_menu(page, total_pages),
    )


async def _send_v61_menu(message: Message) -> None:
    async with SessionFactory() as session:
        profile = await require_profile(session, message.from_user.id)
        state = await ensure_shinobi_state(session, profile)
        await session.commit()
    media_path, _ = await get_screen_media(message.from_user.id, "home")
    await message.answer_photo(
        FSInputFile(str(media_path)),
        caption=(
            "🍥 <b>AniGuard 6.1 — Мир шиноби</b>\n\n"
            f"{profile.name} · {rank(profile.ninja_rank)} · {village(profile.village)}\n"
            f"Текущее место: {REGIONS.get(state.location, {}).get('name', state.location)}\n"
            f"Боевой стиль: {STYLE_NAME.get(state.combat_style, 'Сбалансированный')}\n\n"
            "Главная команда игры: <b>Наруто</b>."
        ),
        reply_markup=main_menu_v60(),
    )


@router.message(F.text.regexp(r"(?i)^\s*наруто\s*[.!]?\s*$"))
async def natural_v61_short_home(message: Message) -> None:
    try:
        await _send_v61_menu(message)
    except Exception as exc:
        await _answer_error(message, exc)


# Естественные русские команды. Технические slash-команды не нужны для доступа к 6.0.
@router.message(F.text.regexp(r"(?i)^\s*Наруто,\s*(?:мир шиноби|мир 6|версия 6|центр 6)\s*$"))
async def natural_v6_home(message: Message) -> None:
    try:
        await _send_v61_menu(message)
    except Exception as exc:
        await _answer_error(message, exc)


@router.message(F.text.regexp(r"(?i)^\s*Наруто,\s*мир\s*$"))
async def natural_v6_world(message: Message) -> None:
    try:
        async with SessionFactory() as session:
            profile = await require_profile(session, message.from_user.id)
            state = await ensure_shinobi_state(session, profile)
            world = await ensure_world(session)
        await message.answer(world_text(world, state.location), reply_markup=main_menu_v60())
    except Exception as exc:
        await _answer_error(message, exc)
