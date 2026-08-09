from __future__ import annotations

from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageOps

from .content import CARDS, CardDef
from .v6.localization import rarity as ru_rarity, tag as ru_tag

BASE_DIR = Path(__file__).resolve().parents[2]
UI_DIR = BASE_DIR / "assets" / "naruto_ui"
CACHE_DIR = Path("/tmp/aniguard_card_media")
CACHE_DIR.mkdir(parents=True, exist_ok=True)

FONT_REGULAR_CANDIDATES = (
    Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
    Path("/usr/share/fonts/dejavu/DejaVuSans.ttf"),
    Path("/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf"),
    Path("/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf"),
    Path("/system/fonts/NotoSans-Regular.ttf"),
)
FONT_BOLD_CANDIDATES = (
    Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
    Path("/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf"),
    Path("/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf"),
    Path("/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf"),
    Path("/system/fonts/NotoSans-Bold.ttf"),
)
CARD_SIZE = (900, 1200)

RARITY_STYLE: dict[str, tuple[tuple[int, int, int], str]] = {
    "B": ((94, 158, 214), "РЕДКАЯ"),
    "A": ((96, 202, 126), "ЭЛИТНАЯ"),
    "S": ((194, 101, 225), "ЭПИЧЕСКАЯ"),
    "SS": ((235, 145, 66), "ЛЕГЕНДАРНАЯ"),
    "SSS": ((231, 74, 84), "ВЫСШАЯ"),
    "Mythic": ((238, 202, 92), "МИФИЧЕСКАЯ"),
}

# Different in-project illustrations are used as the visual source for different characters.
CARD_ART_SOURCE: dict[str, str] = {
    "iruka": "profile.png",
    "kiba": "profile.png",
    "shikamaru": "mission.png",
    "sakura": "growth.png",
    "naruto_genin": "profile.png",
    "zabuza": "battle.png",
    "kakashi": "mission.png",
    "deidara": "battle.png",
    "sasori": "raid.png",
    "itachi": "battle.png",
    "pain": "raid.png",
    "naruto_sage": "growth.png",
    "obito": "battle.png",
    "madara": "raid.png",
    "hashirama": "world_map.png",
    "kaguya": "world_map.png",
}

def _card_initials(name: str) -> str:
    words = [part for part in name.replace("—", " ").replace("–", " ").replace("-", " ").split() if part]
    if len(words) >= 2:
        return (words[0][0] + words[1][0]).upper()
    return (name[:2] or "Ш").upper()



def _font(size: int, *, bold: bool = False):
    candidates = FONT_BOLD_CANDIDATES if bold else FONT_REGULAR_CANDIDATES
    for path in candidates:
        if not path.exists():
            continue
        try:
            return ImageFont.truetype(str(path), size)
        except Exception:
            continue
    # Pillow's default font is a last-resort fallback only. On normal Linux hosts
    # one of the Cyrillic-capable system fonts above is available.
    return ImageFont.load_default()


def _fit(path: Path, size: tuple[int, int]) -> Image.Image:
    image = Image.open(path).convert("RGB")
    return ImageOps.fit(image, size, method=Image.Resampling.LANCZOS, centering=(0.5, 0.48))


def _rarity(card: CardDef) -> tuple[tuple[int, int, int], str]:
    return RARITY_STYLE.get(card.rarity, ((150, 150, 150), card.rarity))


def card_power(card: CardDef, level: int, stars: int) -> int:
    base = int(card.hp * 0.25 + card.attack * 2 + card.defense * 1.4 + card.speed + card.chakra * 0.15)
    return int(base * (1 + max(0, level - 1) * 0.035) * (1 + max(0, stars - 1) * 0.09))


def card_detail_text(card: CardDef, row: Any) -> str:
    tags = " · ".join(ru_tag(x) for x in card.tags[:5]) or "без особенностей"
    power = card_power(card, int(row.level), int(row.stars))
    return (
        f"🎴 <b>{card.name}</b>\n"
        f"Редкость: <b>{ru_rarity(card.rarity)}</b>\n"
        f"⭐ Звёзды: <b>{row.stars}/6</b> · 📈 Уровень: <b>{row.level}</b>\n"
        f"❤️ Здоровье {card.hp} · ⚔️ Атака {card.attack} · 🛡 Защита {card.defense}\n"
        f"💨 Скорость {card.speed} · 🔵 Чакра {card.chakra}\n"
        f"💥 Сила: <b>{power:,}</b>\n"
        f"🧩 Копии: {row.copies} · Фрагменты: {row.fragments}\n"
        f"🏷 {tags}"
    )


def render_character_card(card_key: str, row: Any) -> Path:
    card = CARDS.get(card_key)
    if card is None:
        raise KeyError(card_key)

    accent, rarity_label = _rarity(card)
    src = UI_DIR / CARD_ART_SOURCE.get(card.key, "cards.png")
    if not src.exists():
        src = UI_DIR / "cards.png"

    # Full portrait-oriented card canvas.
    background = _fit(src, CARD_SIZE)
    background = ImageEnhance.Contrast(background).enhance(1.07)
    background = ImageEnhance.Color(background).enhance(0.92)

    # Darkened/blurred lower area keeps text clean and readable.
    blurred = background.filter(ImageFilter.GaussianBlur(8))
    canvas = Image.blend(background, blurred, 0.12).convert("RGBA")
    draw = ImageDraw.Draw(canvas, "RGBA")

    # Rarity frame.
    draw.rounded_rectangle((20, 20, 880, 1180), radius=36, outline=(*accent, 255), width=10)
    draw.rounded_rectangle((38, 38, 862, 1162), radius=29, outline=(255, 245, 225, 120), width=2)

    # Top rarity ribbon and character name.
    draw.rounded_rectangle((58, 56, 842, 142), radius=24, fill=(8, 11, 18, 220), outline=(*accent, 220), width=3)
    draw.text((86, 80), rarity_label, font=_font(28, bold=True), fill=(*accent, 255))
    draw.text((814, 80), f"Редкость: {ru_rarity(card.rarity)}", font=_font(18, bold=True), fill=(238, 240, 245, 210), anchor="ra")

    # Portrait window: keeps original illustration visible while making each card distinct.
    draw.rounded_rectangle((72, 172, 828, 690), radius=34, outline=(*accent, 210), width=4)
    symbol = "ШИН"
    draw.ellipse((610, 458, 790, 638), fill=(8, 10, 18, 205), outline=(*accent, 235), width=5)
    draw.text((700, 501), symbol, font=_font(46, bold=True), fill=(255, 247, 229, 245), anchor="ma")

    # Character info plate.
    draw.rounded_rectangle((58, 715, 842, 1134), radius=30, fill=(9, 12, 20, 224), outline=(*accent, 170), width=3)
    name_size = 42 if len(card.name) <= 16 else 35 if len(card.name) <= 23 else 30
    draw.text((86, 742), card.name, font=_font(name_size, bold=True), fill=(255, 245, 225, 255))

    stars = "★" * max(1, min(6, int(row.stars))) + "☆" * max(0, 6 - int(row.stars))
    draw.text((88, 805), stars, font=_font(28, bold=True), fill=(246, 207, 91, 255))
    draw.text((812, 806), f"Уровень {int(row.level)}", font=_font(21, bold=True), fill=(*accent, 255), anchor="ra")
    power = card_power(card, int(row.level), int(row.stars))
    draw.text((812, 842), f"Сила {power:,}", font=_font(20, bold=True), fill=(238, 241, 246, 245), anchor="ra")

    stats = [
        ("Здоров.", card.hp, (214, 70, 79)),
        ("Атака", card.attack, (232, 132, 67)),
        ("Защита", card.defense, (92, 154, 230)),
        ("Скор.", card.speed, (99, 195, 129)),
        ("Чакра", card.chakra, (145, 99, 222)),
    ]
    x_positions = [88, 235, 382, 529, 676]
    for x, (label, value, color) in zip(x_positions, stats):
        draw.rounded_rectangle((x, 870, x + 116, 956), radius=18, fill=(26, 31, 43, 235), outline=(*color, 175), width=2)
        draw.text((x + 58, 882), label, font=_font(14, bold=True), fill=(*color, 255), anchor="ma")
        draw.text((x + 58, 916), str(value), font=_font(23, bold=True), fill=(250, 250, 252, 255), anchor="ma")

    tags = " • ".join(ru_tag(t) for t in card.tags[:4])
    draw.text((88, 988), tags, font=_font(18, bold=True), fill=(223, 226, 234, 235))
    draw.text((88, 1029), f"Копии {int(row.copies)}   |   Фрагменты {int(row.fragments)}", font=_font(20), fill=(229, 232, 239, 245))
    draw.text((88, 1070), f"Коллекционная карточка · {ru_rarity(card.rarity)}", font=_font(18), fill=(*accent, 245))

    out = CACHE_DIR / f"card_{card.key}_lv{int(row.level)}_s{int(row.stars)}_c{int(row.copies)}_f{int(row.fragments)}.png"
    if not out.exists():
        canvas.convert("RGB").save(out, format="PNG", optimize=True)
    return out
