from pathlib import Path

from sqlalchemy import UniqueConstraint

from app.models import PremiumTrialGrant

ROOT = Path(__file__).resolve().parents[1]


def test_v62_version_and_aiogram_guest_support_floor():
    assert (ROOT / "VERSION").read_text("utf-8").strip() in {"6.2.0", "6.3.1"}
    requirements = (ROOT / "requirements.txt").read_text("utf-8")
    assert "aiogram==3.30.0" in requirements


def test_start_has_two_primary_growth_actions_and_startgroup_link():
    source = (ROOT / "app" / "bot.py").read_text("utf-8")
    assert "🛡 Добавить AniGuard в группу" in source
    assert "⚡ Попробовать AniGuard" in source
    assert "?startgroup=setup" in source


def test_guest_mode_is_wired_into_real_router():
    source = (ROOT / "app" / "bot.py").read_text("utf-8")
    assert "@router.guest_message()" in source
    assert "bot.answer_guest_query" in source
    assert 'allowed_updates.add("guest_message")' in source
    assert "TelegramBadRequest" in source
    assert "guest_bot_caller_user" in source
    assert "guest_status_handler" in source
    assert "analyze_guest_text" in source
    assert "supports_guest_queries" in source
    assert "🛡 Подключить AniGuard" in source
    assert "private_demo_analysis_handler" in source


def test_group_onboarding_checks_rights_after_five_seconds():
    source = (ROOT / "app" / "bot.py").read_text("utf-8")
    assert 'InlineKeyboardButton(text="Проверить права"' in source
    assert "await asyncio.sleep(5)" in source
    assert "await bot.delete_message(chat_id, onboarding_message_id)" in source
    assert "🛡 <b>Защита активирована</b>" in source
    assert 'callback_data=f"onboard_quick:{chat_id}"' in source


def test_one_time_trial_markers_are_present():
    source = (ROOT / "app" / "bot.py").read_text("utf-8")
    assert 'days=7' in source and 'trial_kind="chat_first_install"' in source
    assert 'days=14' in source and 'trial_kind="user_first_start"' in source
    assert 'plan="trial_group_7d"' in source
    assert 'plan="trial_user_14d"' in source


def test_trial_ledger_has_unique_entity_kind_constraint():
    constraints = [
        c for c in PremiumTrialGrant.__table__.constraints
        if isinstance(c, UniqueConstraint)
    ]
    assert any(
        {col.name for col in constraint.columns} == {"entity_type", "entity_id", "trial_kind"}
        for constraint in constraints
    )


def test_v62_migration_chains_from_security_release():
    migration = (ROOT / "alembic" / "versions" / "v62_001_guest_growth_trials.py").read_text("utf-8")
    assert 'revision: str = "v62_001"' in migration
    assert 'down_revision: Union[str, None] = "v601_001"' in migration
    assert '"premium_trial_grants"' in migration
    assert "SELECT 'chat', id, 'chat_first_install'" in migration
    assert "SELECT 'user', id, 'user_first_start'" in migration


def test_v61_visual_assets_are_preserved():
    images = sorted((ROOT / "assets" / "naruto_ui" / "v61").glob("*.png"))
    assert len(images) == 20


def test_trial_grant_is_idempotent_for_user_and_chat():
    import asyncio

    import pytest
    from sqlalchemy import func, select
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

    from app.growth import grant_trial_once
    from app.models import Base, Chat, EntityAccessGrant, PremiumTrialGrant

    pytest.importorskip("aiosqlite")

    async def scenario() -> None:
        engine = create_async_engine("sqlite+aiosqlite:///:memory:")
        Session = async_sessionmaker(engine, expire_on_commit=False)
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

        async with Session() as session:
            session.add(Chat(id=-100123, title="Тестовая группа", username=None))
            await session.flush()

            first_user = await grant_trial_once(
                session,
                entity_type="user",
                entity_id=111,
                days=14,
                trial_kind="user_first_start",
                plan="trial_user_14d",
            )
            second_user = await grant_trial_once(
                session,
                entity_type="user",
                entity_id=111,
                days=14,
                trial_kind="user_first_start",
                plan="trial_user_14d",
            )
            first_chat = await grant_trial_once(
                session,
                entity_type="chat",
                entity_id=-100123,
                days=7,
                trial_kind="chat_first_install",
                plan="trial_group_7d",
            )
            second_chat = await grant_trial_once(
                session,
                entity_type="chat",
                entity_id=-100123,
                days=7,
                trial_kind="chat_first_install",
                plan="trial_group_7d",
            )
            await session.commit()

            assert first_user.granted is True
            assert second_user.granted is False
            assert first_chat.granted is True
            assert second_chat.granted is False
            assert await session.scalar(select(func.count(PremiumTrialGrant.id))) == 2
            assert await session.scalar(select(func.count(EntityAccessGrant.id))) == 2
            chat = await session.get(Chat, -100123)
            assert chat is not None
            assert chat.premium_plan == "trial_group_7d"
            assert chat.premium_until is not None

        await engine.dispose()

    asyncio.run(scenario())


def test_guest_analyzer_detects_telegram_link_and_ad_signals():
    import asyncio
    from app.growth import analyze_guest_text

    result = asyncio.run(analyze_guest_text("КУПИТЬ КРИПТУ ДЕШЕВО ПЕРЕХОДИ t.me/example"))
    assert result.score >= 50
    assert "t.me" in result.domains
    assert any("реклам" in reason for reason in result.reasons)
    assert any("финансов" in reason or "крипто" in reason for reason in result.reasons)


def test_runtime_migration_backfills_historical_entities_as_consumed():
    source = (ROOT / "app" / "db.py").read_text("utf-8")
    assert 'trial_table_existed' in source
    assert "SELECT 'chat', id, 'chat_first_install'" in source
    assert "SELECT 'user', id, 'user_first_start'" in source
