from __future__ import annotations

import re
from typing import Any

VILLAGE_RU = {
    "konoha": "Коноха",
    "suna": "Сунагакуре",
    "kiri": "Киригакуре",
    "kumo": "Кумогакуре",
    "iwa": "Ивагакуре",
    "ame": "Амегакуре",
    "oto": "Отогакуре",
    "neutral": "Нейтральная территория",
}

ELEMENT_RU = {
    "fire": "Огонь",
    "water": "Вода",
    "lightning": "Молния",
    "wind": "Ветер",
    "earth": "Земля",
    "yin": "Инь",
    "yang": "Ян",
    "yin_yang": "Инь-Ян",
}

RANK_RU = {
    "academy": "Ученик Академии",
    "genin": "Генин",
    "chunin": "Чунин",
    "tokubetsu": "Токубецу-джонин",
    "jonin": "Джонин",
    "anbu": "АНБУ",
    "kage": "Каге",
    "nukenin": "Нукенин",
}

RARITY_RU = {
    "B": "Редкая",
    "A": "Элитная",
    "S": "Эпическая",
    "SS": "Легендарная",
    "SSS": "Высшая",
    "Mythic": "Мифическая",
    "common": "Обычная",
    "rare": "Редкая",
    "epic": "Эпическая",
    "legendary": "Легендарная",
    "mythic": "Мифическая",
}

STAT_RU = {
    "hp": "Здоровье",
    "max_hp": "Максимум здоровья",
    "chakra": "Чакра",
    "max_chakra": "Максимум чакры",
    "energy": "Энергия",
    "xp": "Опыт",
    "level": "Уровень",
    "attack": "Атака",
    "defense": "Защита",
    "speed": "Скорость",
    "accuracy": "Точность",
    "crit": "Критический удар",
    "ninjutsu": "Ниндзюцу",
    "taijutsu": "Тайдзюцу",
    "genjutsu": "Гендзюцу",
    "chakra_control": "Контроль чакры",
    "power": "Сила",
    "rating": "Рейтинг",
}

ACTION_RU = {
    "allow": "Разрешить",
    "warn": "Предупреждение",
    "delete": "Удаление",
    "mute": "Ограничение сообщений",
    "quarantine": "Карантин",
    "ban": "Блокировка",
    "observe": "Наблюдение",
    "lockdown": "Режим осады",
}

TAG_RU = {
    "konoha": "Коноха",
    "suna": "Суна",
    "kiri": "Кири",
    "kumo": "Кумо",
    "iwa": "Ива",
    "akatsuki": "Акацуки",
    "uchiha": "Учиха",
    "uzumaki": "Узумаки",
    "senju": "Сенджу",
    "otsutsuki": "Ооцуцуки",
    "nara": "Нара",
    "inuzuka": "Инузука",
    "teacher": "Наставник",
    "medical": "Медик",
    "team7": "Команда 7",
    "team10": "Команда 10",
    "nukenin": "Нукенин",
    "sharingan": "Шаринган",
    "rinnegan": "Риннеган",
    "sage": "Режим мудреца",
    "mokuton": "Мокутон",
    "legend": "Легенда",
    "divine": "Божественная сила",
}

STATUS_RU = {
    "active": "Активно",
    "completed": "Завершено",
    "failed": "Провалено",
    "mobilizing": "Мобилизация",
    "war": "Война",
    "peace": "Мир",
    "travelling": "В пути",
    "captured": "В плену",
    "injured": "Ранен",
    "healthy": "Здоров",
}

# Английские слова, которые не должны попадать в пользовательские тексты/картинки.
FORBIDDEN_USER_FACING = {
    "HP", "ATK", "DEF", "SPD", "CHK", "POWER", "LEVEL", "LV", "ENERGY", "XP",
    "CHAKRA", "RARE", "ELITE", "EPIC", "LEGENDARY", "SUPREME", "DIVINE", "MYTHIC",
    "BACK", "SHOP", "PLAYER", "ENEMY", "READY", "DAMAGE", "COOLDOWN", "MATCHMAKING",
    "RISK SCORE", "TOXICITY", "SPAM", "SCAM", "WARNING", "MUTE", "BAN", "ALLOWLIST",
    "BLOCKLIST", "FALSE POSITIVE", "WORLD DIRECTOR", "CARDS", "SUMMON", "COLLECTION",
}


def village(value: Any) -> str:
    key = str(value or "").casefold()
    return VILLAGE_RU.get(key, str(value or "Неизвестно"))


def element(value: Any) -> str:
    key = str(value or "").casefold()
    return ELEMENT_RU.get(key, str(value or "Не раскрыта"))


def rank(value: Any) -> str:
    key = str(value or "").casefold()
    return RANK_RU.get(key, str(value or "Шиноби"))


def rarity(value: Any) -> str:
    raw = str(value or "")
    return RARITY_RU.get(raw, RARITY_RU.get(raw.casefold(), raw or "Неизвестная"))


def tag(value: Any) -> str:
    key = str(value or "").casefold()
    return TAG_RU.get(key, str(value or ""))


def action(value: Any) -> str:
    key = str(value or "").casefold()
    return ACTION_RU.get(key, str(value or ""))


def status(value: Any) -> str:
    key = str(value or "").casefold()
    return STATUS_RU.get(key, str(value or ""))


def clean_user_text(value: Any) -> str:
    text = str(value or "")
    # Не допускаем утечки шаблонов/переменных вида {risk_score} в интерфейс.
    text = re.sub(r"\{[A-Za-z_][A-Za-z0-9_]*\}", "", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def find_english_leaks(text: str) -> list[str]:
    upper = str(text or "").upper()
    return sorted(token for token in FORBIDDEN_USER_FACING if re.search(rf"(?<![A-Z]){re.escape(token)}(?![A-Z])", upper))
