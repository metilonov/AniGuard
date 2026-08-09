from pathlib import Path
from types import SimpleNamespace

from app.naruto_game.card_media import _card_initials, card_detail_text
from app.naruto_game.content import CARDS
from app.naruto_game.v6.battle import HAND_SEALS, build_hand_seal_sequence, combine_elements, style_modifier
from app.naruto_game.v6.catalog import FEATURES_V60, feature_summary
from app.naruto_game.v6.localization import element, find_english_leaks, rank, rarity, tag, village
from app.naruto_game.v6.models import ShinobiStateV60
from app.naruto_game.v6.progression import choose_combat_style, destiny_event
from app.naruto_game.v6.world import REGIONS, shortest_route


def test_v60_catalog_has_exactly_110_features() -> None:
    assert len(FEATURES_V60) == 110
    assert [row.number for row in FEATURES_V60] == list(range(1, 111))
    assert feature_summary()["модерация"] >= 20


def test_v60_is_naruto_world_not_generic_rpg() -> None:
    titles = " ".join(row.title.casefold() for row in FEATURES_V60)
    for word in ("шиноби", "чакр", "каге", "биджу", "ниндзюцу"):
        assert word in titles
    for key in ("konoha", "suna", "kiri", "kumo", "iwa", "akatsuki_hideout", "orochimaru_lab"):
        assert key in REGIONS


def test_v60_main_buttons_are_russian() -> None:
    root = Path(__file__).resolve().parents[1]
    source = (root / "app/naruto_game/v6/ui.py").read_text(encoding="utf-8")
    for label in ("Мир шиноби", "Путешествие", "Путь боя", "Ранения", "Стиль шиноби", "Экспедиции", "Живая экономика", "Хроника мира"):
        assert label in source
    for forbidden in ('("BACK"', '("SHOP"', '("BATTLE"', '("WORLD"', '("CARDS"', '("PROFILE"'):
        assert forbidden not in source.upper()


def test_v60_localization_maps_visible_game_terms() -> None:
    assert village("konoha") == "Коноха"
    assert element("fire") == "Огонь"
    assert rank("genin") == "Генин"
    assert rarity("Mythic") == "Мифическая"
    assert tag("medical") == "Медик"
    assert find_english_leaks("Здоровье 100 · Чакра 80 · Уровень 12") == []


def test_v60_battle_uses_naruto_hand_seals_and_element_combo() -> None:
    seals = build_hand_seal_sequence("S", 60)
    assert 1 <= len(seals) <= 7
    assert all(item in HAND_SEALS for item in seals)
    combo = combine_elements("wind", "fire")
    assert combo and combo["name"] == "Огненный шторм"
    assert "Стиль:" in style_modifier("assault").notes[0]


def test_v60_destiny_and_style_progression() -> None:
    state = ShinobiStateV60(user_id=1, destiny_score={})
    assert choose_combat_style(state, "скрытность") == "stealth"
    for _ in range(12):
        destiny_event(state, category="герой")
    assert state.destiny_path == "Герой деревни"


def test_v60_world_routes_connect_great_villages() -> None:
    route = shortest_route("konoha", "kiri")
    assert route[0] == "konoha"
    assert route[-1] == "kiri"
    assert len(route) >= 2


def test_character_cards_have_russian_visible_labels() -> None:
    row = SimpleNamespace(level=10, stars=3, copies=2, fragments=40)
    for card in CARDS.values():
        text = card_detail_text(card, row)
        for label in ("Редкость", "Уровень", "Здоровье", "Атака", "Защита", "Скорость", "Чакра", "Сила"):
            assert label in text
        for forbidden in ("HP", "ATK", "DEF", "SPD", "CHK", "POWER", "LEVEL", "MYTHIC"):
            assert forbidden not in text.upper()
        initials = _card_initials(card.name)
        assert initials
        assert not any("A" <= ch <= "Z" for ch in initials)


def test_media_source_has_no_old_english_photo_labels() -> None:
    root = Path(__file__).resolve().parents[1]
    for rel in ("app/naruto_game/media.py", "app/naruto_game/card_media.py"):
        source = (root / rel).read_text(encoding="utf-8")
        # Internal dictionary keys are allowed; rendered string labels are not.
        for rendered in ('"HP"', '"CHAKRA"', '"ENERGY"', '"ATK"', '"DEF"', '"SPD"', '"POWER"', '"LEVEL"'):
            assert f"draw.text" not in ""  # documents the scope below
            bad_lines = [line for line in source.splitlines() if "draw.text" in line and rendered in line]
            assert not bad_lines


def test_detoxify_pin_is_installable_release() -> None:
    root = Path(__file__).resolve().parents[1]
    requirements = (root / "requirements-integrations.txt").read_text(encoding="utf-8")
    assert "detoxify==0.5.2" in requirements
    assert "detoxify>=0.5.3" not in requirements

from app.naruto_game.v6.systems import (
    advance_epoch,
    enemy_tactic,
    ensure_nine_bijuu_rows,
    fog_of_war,
    realtime_defense,
    tower_floor,
)
from app.naruto_game.v6.models import WorldStateV60


def test_v60_nine_bijuu_are_unique() -> None:
    rows = ensure_nine_bijuu_rows()
    assert len(rows) == 9
    assert len({row["ключ"] for row in rows}) == 9
    assert rows[-1]["имя"] == "Курама"


def test_v60_adaptive_enemy_counterplay() -> None:
    tactic = enemy_tactic(archetype="член акацуки", player_history={"замена": 4}, player_chakra_ratio=0.8)
    assert tactic["действие"] == "ловушка"
    assert "замены" in tactic["причина"]


def test_v60_tower_fog_and_defense_mechanics() -> None:
    floor = tower_floor(42, seed=1)
    assert floor["этаж"] == 42
    assert floor["ранг врагов"] == "A"
    fog = fog_of_war(relation="вражеская", scout_level=90)
    assert all(fog.values())
    defense = realtime_defense(defenders=8, response_minutes=5, sensor_level=3, fortification=4)
    assert defense["быстрый отклик"] is True
    assert defense["готовность"] > 0


def test_v60_world_epoch_progresses_from_tension() -> None:
    world = WorldStateV60(world_id=1)
    assert advance_epoch(world, tension=90, reconstruction=0) == "Эпоха великой войны шиноби"
    assert advance_epoch(world, tension=10, reconstruction=80) == "Эпоха восстановления"


def test_v60_strict_russian_ui_is_enabled_by_default() -> None:
    root = Path(__file__).resolve().parents[1]
    config_source = (root / "app/config.py").read_text(encoding="utf-8")
    env_example = (root / ".env.example").read_text(encoding="utf-8")
    assert 'russian_ui_strict: bool = Field(default=True, alias="RUSSIAN_UI_STRICT")' in config_source
    assert "RUSSIAN_UI_STRICT=true" in env_example


def test_v60_active_static_ui_has_no_old_visible_english_labels() -> None:
    root = Path(__file__).resolve().parents[1]
    sources = "\n".join(
        (root / rel).read_text(encoding="utf-8")
        for rel in (
            "app/static/index.html",
            "app/static/admin.html",
            "app/static/group_panel_6nav.html",
            "app/static/shinobi_world_v60.html",
            "app/static/app.js",
        )
    )
    forbidden = (
        "Risk-score", "Risk events", "Moderation Sandbox", "false positive",
        "Telegram Stars", "Mini App", "@username", "без username",
    )
    for label in forbidden:
        assert label not in sources
