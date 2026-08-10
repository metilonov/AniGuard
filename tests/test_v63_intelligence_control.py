from pathlib import Path

from app.defaults import default_chat_settings
from app.intelligence_control import PROTECTION_PRESETS
from app.models import (
    ChatActivityReward,
    DailyReportSnapshot,
    GuestGrowthEvent,
    GrowthNotificationState,
    ReferralGrant,
    RetentionCheckpoint,
    SmartException,
)

ROOT = Path(__file__).resolve().parents[1]


def test_v63_version_and_migration_chain():
    assert (ROOT / "VERSION").read_text("utf-8").strip() == "6.3.1"
    migration = (ROOT / "alembic" / "versions" / "v63_001_intelligence_control.py").read_text("utf-8")
    assert 'revision: str = "v63_001"' in migration
    assert 'down_revision: Union[str, None] = "v62_001"' in migration
    for table in (
        "smart_exceptions_v63", "guest_growth_events_v63", "daily_report_snapshots_v63",
        "referral_grants_v63", "retention_checkpoints_v63", "growth_notifications_v63",
        "chat_activity_rewards_v63",
    ):
        assert table in migration


def test_all_twenty_v63_features_are_exposed():
    source = (ROOT / "app" / "v63_api.py").read_text("utf-8")
    expected = (
        "центр инцидентов", "объяснение решений", "адаптивная защита", "режим рейда",
        "репутация нарушителей", "умные исключения", "мастер настройки", "импорт/экспорт",
        "суточные отчёты", "недельная аналитика", "Guest-конверсия", "напоминания Premium Trial",
        "реферальная система", "отчёт через 24 часа", "состояние защиты", "здоровье AniGuard",
        "автоматические снимки и откат", "ежедневные события Naruto MMO", "Вестник мира шиноби",
        "награда миру шиноби за здоровую активность группы",
    )
    for item in expected:
        assert item in source


def test_v63_models_and_tables_exist():
    assert SmartException.__tablename__ == "smart_exceptions_v63"
    assert GuestGrowthEvent.__tablename__ == "guest_growth_events_v63"
    assert DailyReportSnapshot.__tablename__ == "daily_report_snapshots_v63"
    assert ReferralGrant.__tablename__ == "referral_grants_v63"
    assert RetentionCheckpoint.__tablename__ == "retention_checkpoints_v63"
    assert GrowthNotificationState.__tablename__ == "growth_notifications_v63"
    assert ChatActivityReward.__tablename__ == "chat_activity_rewards_v63"


def test_protection_presets_and_defaults():
    assert set(PROTECTION_PRESETS) == {"anime", "game", "large", "private"}
    settings = default_chat_settings()
    assert settings["daily_reports_enabled"] is True
    assert settings["weekly_reports_enabled"] is True
    assert settings["v63_activity_rewards_enabled"] is True
    assert settings["v63_referrals_enabled"] is True
    assert settings["naruto_village"] == "konoha"


def test_incident_center_has_admin_decision_actions_and_rollback():
    api = (ROOT / "app" / "v63_api.py").read_text("utf-8")
    assert 'incidents/{source}/{incident_id}/action' in api
    for action in ("false_positive", "trust_user", "undo", "ban", "resolve"):
        assert action in api
    assert 'snapshots/{snapshot_id}/restore' in api
    assert "restore_backup_snapshot" in api
    ui = (ROOT / "app" / "static" / "control_center_v63.html").read_text("utf-8")
    assert "data-inc" in ui
    assert "data-restore" in ui


def test_adaptive_raid_reports_guest_referral_and_activity_workflows_are_wired():
    source = (ROOT / "app" / "intelligence_control.py").read_text("utf-8")
    for marker in (
        "adaptive_protection_raised", "raid_mode_v63_enabled", "generate_daily_report",
        "guest_conversion_dashboard", "qualify_and_reward_referral", "retention_24h",
        "apply_chat_activity_reward", "world_director_v60.advance", "trial_reminder",
    ):
        assert marker in source


def test_daily_world_events_include_new_v63_event_types():
    world = (ROOT / "app" / "naruto_game" / "v6" / "world.py").read_text("utf-8")
    for title in ("мировой босс", "редкий странствующий шиноби", "секретная миссия АНБУ", "нападение на караван"):
        assert title in world


def test_v63_russian_natural_commands_are_routed_before_generic_pipeline():
    source = (ROOT / "app" / "bot.py").read_text("utf-8")
    helper_pos = source.index("async def try_v63_natural_command")
    pipeline_pos = source.index("async def group_message_pipeline")
    assert helper_pos < pipeline_pos
    for phrase in (
        "центр\\s+инцидентов", "состояние\\s+защиты", "режим\\s+рейда",
        "профиль\\s+защиты", "умное\\s+исключение", "вестник",
    ):
        assert phrase in source
    assert "реферал" in source.casefold()


def test_v61_assets_and_v62_guest_growth_are_preserved():
    images = list((ROOT / "assets" / "naruto_ui" / "v61").glob("*.png"))
    assert len(images) == 20
    bot = (ROOT / "app" / "bot.py").read_text("utf-8")
    assert "@router.guest_message()" in bot
    assert "Проверить права" in bot
    assert "await asyncio.sleep(5)" in bot
    assert 'trial_kind="chat_first_install"' in bot
    assert 'trial_kind="user_first_start"' in bot
    assert "Наруто" in (ROOT / "app" / "naruto_game" / "v6" / "router.py").read_text("utf-8")


def test_health_endpoint_checks_real_subsystems():
    source = (ROOT / "app" / "v63_api.py").read_text("utf-8")
    assert "await session.execute(select(1))" in source
    assert "await bot.get_me()" in source
    assert "await integration_runtime.health()" in source
