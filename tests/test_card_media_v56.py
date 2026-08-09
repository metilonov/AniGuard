from pathlib import Path
from types import SimpleNamespace

from app.naruto_game.card_media import card_detail_text, render_character_card
from app.naruto_game.content import CARDS
from app.naruto_game.v6.localization import rarity as ru_rarity


def test_every_character_has_renderable_card() -> None:
    row = SimpleNamespace(level=10, stars=3, copies=2, fragments=40)
    for key, card in CARDS.items():
        path = render_character_card(key, row)
        assert path.exists()
        assert path.suffix == ".png"
        text = card_detail_text(card, row)
        assert card.name in text
        assert ru_rarity(card.rarity) in text
        assert "Уровень" in text
        assert "Сила" in text


def test_v56_screen_assets_exist() -> None:
    root = Path(__file__).resolve().parents[1] / "assets" / "naruto_ui" / "screens"
    required = {
        "hub_shinobi.png", "hub_activities.png", "hub_world.png", "hub_social.png",
        "hub_economy.png", "hub_growth.png", "cards_collection.png", "cards_summon.png",
        "cards_team.png", "cards_arena.png", "mission_prepare.png", "arena_match.png",
        "territory.png", "government.png", "newspaper.png", "raid_attack.png",
    }
    assert required <= {p.name for p in root.glob("*.png")}
