from __future__ import annotations

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup


def _kb(rows: list[list[tuple[str, str]]]) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=text, callback_data=data) for text, data in row] for row in rows])


def main_menu_v60() -> InlineKeyboardMarkup:
    return _kb([
        [("🌍 Мир шиноби", "ng6:world"), ("🗺 Путешествие", "ng6:travel")],
        [("⚔️ Путь боя", "ng6:battle"), ("🩸 Ранения", "ng6:injuries")],
        [("🥷 Стиль шиноби", "ng6:styles"), ("📜 Своя техника", "ng6:technique")],
        [("🧭 Экспедиции", "ng6:expeditions"), ("🏚 Тайные места", "ng6:dungeons")],
        [("🐸 Призыв и мудрец", "ng6:summons"), ("🧬 Судьба и род", "ng6:destiny")],
        [("👥 Команда шиноби", "ng6:squad"), ("🤝 Отношения", "ng6:relations")],
        [("🏯 Война и разведка", "ng6:war"), ("💰 Живая экономика", "ng6:economy")],
        [("📚 Энциклопедия", "ng6:codex"), ("📖 Биография", "ng6:biography")],
        [("📰 Хроника мира", "ng6:chronicle"), ("⚙️ Возможности 6.0", "ng6:features")],
        [("🏠 Главный центр", "ng:menu:home")],
    ])


def style_menu() -> InlineKeyboardMarkup:
    return _kb([
        [("⚖️ Сбалансированный", "ng6:style:сбалансированный"), ("🔥 Натиск", "ng6:style:натиск")],
        [("🛡 Железная защита", "ng6:style:защита"), ("⚡ Скорость", "ng6:style:скорость")],
        [("👁 Гендзюцу", "ng6:style:гендзюцу"), ("💚 Поддержка", "ng6:style:поддержка")],
        [("📡 Сенсор", "ng6:style:сенсор"), ("🌑 Скрытность", "ng6:style:скрытность")],
        [("⬅️ Мир шиноби 6.0", "ng6:home")],
    ])


def region_menu() -> InlineKeyboardMarkup:
    return _kb([
        [("🍃 Коноха", "ng6:go:konoha"), ("🏜 Сунагакуре", "ng6:go:suna")],
        [("🌊 Киригакуре", "ng6:go:kiri"), ("⚡ Кумогакуре", "ng6:go:kumo")],
        [("🪨 Ивагакуре", "ng6:go:iwa"), ("🌧 Амегакуре", "ng6:go:ame")],
        [("🌲 Лес Смерти", "ng6:go:forest_death"), ("🗿 Долина Завершения", "ng6:go:valley_end")],
        [("🐍 Лаборатория Орочимару", "ng6:go:orochimaru_lab")],
        [("☁️ Убежище Акацуки", "ng6:go:akatsuki_hideout")],
        [("⬅️ Мир шиноби 6.0", "ng6:home")],
    ])


def expedition_menu() -> InlineKeyboardMarkup:
    return _kb([
        [("🌲 Лес Смерти", "ng6:expedition:forest_death"), ("🌧 Амегакуре", "ng6:expedition:ame")],
        [("🐍 Лаборатория Орочимару", "ng6:expedition:orochimaru_lab")],
        [("☁️ Убежище Акацуки", "ng6:expedition:akatsuki_hideout")],
        [("👁 Храм Учиха", "ng6:expedition:uchiha_temple")],
        [("⬅️ Мир шиноби 6.0", "ng6:home")],
    ])


def summon_menu() -> InlineKeyboardMarkup:
    return _kb([
        [("🐸 Жабы Мьёбоку", "ng6:summon:toads"), ("🐍 Змеи Рьючи", "ng6:summon:snakes")],
        [("🐌 Слизни Шиккоцу", "ng6:summon:slugs"), ("🐕 Нинкены", "ng6:summon:ninken")],
        [("🦅 Ястребы", "ng6:summon:hawks")],
        [("🌿 Тренировка мудреца", "ng6:sage")],
        [("⬅️ Мир шиноби 6.0", "ng6:home")],
    ])


def back_v6() -> InlineKeyboardMarkup:
    return _kb([[("⬅️ Мир шиноби 6.0", "ng6:home")]])


def features_menu(page: int, total_pages: int) -> InlineKeyboardMarkup:
    rows: list[list[tuple[str, str]]] = []
    nav: list[tuple[str, str]] = []
    if page > 0:
        nav.append(("⬅️ Назад", f"ng6:features:{page - 1}"))
    if page + 1 < total_pages:
        nav.append(("Вперёд ➡️", f"ng6:features:{page + 1}"))
    if nav:
        rows.append(nav)
    rows.append([("🍥 Мир шиноби 6.0", "ng6:home")])
    return _kb(rows)
