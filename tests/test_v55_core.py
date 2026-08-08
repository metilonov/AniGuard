from types import SimpleNamespace

from app.defaults import default_chat_settings
from app.moderation_v2.anti_raid import AntiRaidService
from app.moderation_v2.url_safety import url_safety_service
from app.naruto_game.v55.pvp import combat_power
from app.plugins.registry import plugin_registry


def test_v55_default_settings_enable_new_engine_and_antiraid():
    settings = default_chat_settings()
    assert settings["moderation_v2_enabled"] is True
    assert settings["anti_raid_v2_enabled"] is True
    assert settings["risk_warn_threshold"] < settings["risk_delete_threshold"] < settings["risk_mute_threshold"] < settings["risk_quarantine_threshold"]


def test_url_safety_scores_brand_spoof_and_suspicious_tld():
    result = url_safety_service.analyze("Заберите приз: https://telegram-login-support.xyz/account")
    assert result.score >= 35
    assert any("бренд" in reason or "подозр" in reason for reason in result.reasons)


def test_url_safety_honors_allowlist():
    result = url_safety_service.analyze("https://sub.youtube.com/watch?v=1", allowlist={"youtube.com"})
    assert result.score == 0


def test_url_safety_blocklist_is_high_risk():
    result = url_safety_service.analyze("https://bad.example.com/x", blocklist={"example.com"})
    assert result.score >= 80
    assert any("чёрном списке" in reason for reason in result.reasons)


def test_antiraid_v2_locks_on_join_burst():
    service = AntiRaidService()
    signal = service.observe_join(
        -100,
        4,
        {
            "anti_raid_v2_join_threshold": 4,
            "anti_raid_v2_window_seconds": 30,
            "anti_raid_v2_lock_threshold": 65,
            "anti_raid_v2_lock_seconds": 60,
        },
    )
    assert signal.lockdown is True
    assert signal.severity >= 65
    assert service.active_lockdown(-100) is True


def test_antiraid_v2_detects_coordinated_link_spam():
    service = AntiRaidService()
    settings = {
        "anti_raid_v2_message_window_seconds": 45,
        "anti_raid_v2_lock_threshold": 60,
        "anti_raid_v2_lock_seconds": 60,
    }
    signal = None
    for user_id in range(1, 5):
        signal = service.observe_message(-200, user_id, "одинаковый спам https://bad.xyz", has_link=True, settings=settings)
    assert signal is not None
    assert signal.lockdown is True
    assert any("координир" in reason for reason in signal.reasons)


def test_plugin_registry_exposes_full_v55_stack():
    health = plugin_registry.health()
    keys = {item["key"] for item in health["plugins"]}
    required = {
        "moderation-v2", "offender-memory", "anti-raid-v2", "media-memory",
        "url-safety", "worker-pool", "world-director", "live-world", "pvp-v2",
        "village-wars", "npc-memory-v2", "procedural-missions", "economy-v2",
        "lineage", "redis-runtime", "alembic", "sentry", "admin-analytics", "health",
    }
    assert required <= keys
    assert health["total"] >= len(required)


def test_pvp_v2_combat_power_uses_multiple_stats():
    profile = SimpleNamespace(
        level=10,
        ninjutsu=20,
        taijutsu=18,
        genjutsu=12,
        defense=15,
        speed=17,
        chakra_control=16,
        max_hp=220,
        max_chakra=180,
    )
    base = combat_power(profile)
    profile.ninjutsu += 10
    assert combat_power(profile) > base


def test_v55_models_are_registered_in_shared_metadata():
    from app.models import Base
    import app.moderation_v2.models  # noqa: F401
    import app.naruto_game.v55_models  # noqa: F401

    required = {
        "offender_memories", "moderation_risk_events", "raid_incidents", "media_fingerprints",
        "naruto_world_director", "naruto_village_wars_v55", "naruto_npc_semantic_memories",
        "naruto_lineages_v55", "naruto_pvp_ratings_v55",
    }
    assert required <= set(Base.metadata.tables)
