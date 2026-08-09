from pathlib import Path

from app.naruto_game.font_runtime import cyrillic_font_path, ui_font

ROOT = Path(__file__).resolve().parents[1]


def test_v61_contains_exact_twenty_world_images():
    folder = ROOT / "assets" / "naruto_ui" / "v61"
    images = sorted(folder.glob("*.png"))
    assert len(images) == 20
    expected = {
        "profile.png", "inventory.png", "market.png", "mission.png", "techniques.png",
        "battle.png", "raid.png", "clan.png", "world.png", "cards.png",
        "hospital.png", "dojo.png", "ramen.png", "mission_board.png", "travel.png",
        "archive.png", "forge.png", "tournament.png", "relations.png", "treasury.png",
    }
    assert {x.name for x in images} == expected
    assert all(x.stat().st_size > 100_000 for x in images)


def test_v61_media_routes_use_new_world_images():
    source = (ROOT / "app" / "naruto_game" / "media.py").read_text("utf-8")
    for name in ("profile", "mission", "battle", "raid", "clan", "world", "cards", "market", "forge", "treasury", "ramen", "tournament"):
        assert f'v61/{name}.png' in source


def test_short_russian_naruto_command_is_registered():
    source = (ROOT / "app" / "naruto_game" / "v6" / "router.py").read_text("utf-8")
    assert "natural_v61_short_home" in source
    assert "наруто" in source.casefold()
    assert "Главная команда игры: <b>Наруто</b>" in source


def test_moderation_v60_russian_commands_are_present():
    source = (ROOT / "app" / "bot.py").read_text("utf-8")
    for phrase in (
        "Автомодерация 4.0",
        "Защита обычная",
        "Теневой режим вкл",
        "Адаптивная защита вкл",
        "Мод статистика",
        "Защита новичков 24",
        "Профиль риска",
        "Доверие участника",
    ):
        assert phrase in source


def test_cyrillic_font_is_available_and_distinct_glyphs():
    path = cyrillic_font_path(False)
    assert path is not None
    font = ui_font(28)
    masks = [(font.getmask(ch).size, bytes(font.getmask(ch))) for ch in "ЖБЯю"]
    assert len(set(masks)) >= 3
