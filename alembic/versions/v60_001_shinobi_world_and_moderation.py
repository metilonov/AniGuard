"""AniGuard 6.0: живой мир шиноби и Модерация 4.0.

Revision ID: v60_001
Revises: v55_001
Create Date: 2026-08-09
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "v60_001"
down_revision: Union[str, None] = "v55_001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _missing(name: str) -> bool:
    return not sa.inspect(op.get_bind()).has_table(name)


def upgrade() -> None:
    if _missing("naruto_shinobi_state_v60"):
        op.create_table(
            "naruto_shinobi_state_v60",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("user_id", sa.BigInteger(), nullable=False),
            sa.Column("location", sa.String(64), nullable=False, server_default="konoha"),
            sa.Column("combat_style", sa.String(32), nullable=False, server_default="balanced"),
            sa.Column("stealth_level", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("sensor_level", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("seal_mastery", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("sage_progress", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("summon_key", sa.String(32), nullable=True),
            sa.Column("summon_trust", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("destiny_path", sa.String(64), nullable=False, server_default="не определён"),
            sa.Column("destiny_score", sa.JSON(), nullable=False),
            sa.Column("faction_reputation", sa.JSON(), nullable=False),
            sa.Column("codex", sa.JSON(), nullable=False),
            sa.Column("biography", sa.JSON(), nullable=False),
            sa.Column("rival_user_id", sa.BigInteger(), nullable=True),
            sa.Column("disguise", sa.JSON(), nullable=False),
            sa.Column("prisoner_state", sa.JSON(), nullable=False),
            sa.Column("home_state", sa.JSON(), nullable=False),
            sa.Column("profession_mastery", sa.JSON(), nullable=False),
            sa.Column("poison_state", sa.JSON(), nullable=False),
            sa.Column("curse_state", sa.JSON(), nullable=False),
            sa.Column("hidden_traits", sa.JSON(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.UniqueConstraint("user_id", name="uq_naruto_shinobi_state_v60_user"),
        )
        op.create_index("ix_naruto_shinobi_state_v60_user_id", "naruto_shinobi_state_v60", ["user_id"])
        op.create_index("ix_naruto_shinobi_state_v60_rival_user_id", "naruto_shinobi_state_v60", ["rival_user_id"])

    if _missing("naruto_world_state_v60"):
        op.create_table(
            "naruto_world_state_v60",
            sa.Column("world_id", sa.Integer(), primary_key=True),
            sa.Column("epoch", sa.String(96), nullable=False),
            sa.Column("day_number", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("time_of_day", sa.String(24), nullable=False),
            sa.Column("weather_by_region", sa.JSON(), nullable=False),
            sa.Column("tensions", sa.JSON(), nullable=False),
            sa.Column("routes", sa.JSON(), nullable=False),
            sa.Column("territories", sa.JSON(), nullable=False),
            sa.Column("village_projects", sa.JSON(), nullable=False),
            sa.Column("village_supply", sa.JSON(), nullable=False),
            sa.Column("sensory_networks", sa.JSON(), nullable=False),
            sa.Column("trade_agreements", sa.JSON(), nullable=False),
            sa.Column("active_events", sa.JSON(), nullable=False),
            sa.Column("hidden_threats", sa.JSON(), nullable=False),
            sa.Column("reconstruction", sa.JSON(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        )

    if _missing("naruto_expeditions_v60"):
        op.create_table(
            "naruto_expeditions_v60",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("leader_id", sa.BigInteger(), nullable=False),
            sa.Column("destination", sa.String(64), nullable=False),
            sa.Column("status", sa.String(24), nullable=False),
            sa.Column("members", sa.JSON(), nullable=False),
            sa.Column("supplies", sa.JSON(), nullable=False),
            sa.Column("discoveries", sa.JSON(), nullable=False),
            sa.Column("danger", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("ends_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        )
        for col in ("leader_id", "destination", "status"):
            op.create_index(f"ix_naruto_expeditions_v60_{col}", "naruto_expeditions_v60", [col])

    if _missing("naruto_custom_techniques_v60"):
        op.create_table(
            "naruto_custom_techniques_v60",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("creator_id", sa.BigInteger(), nullable=False),
            sa.Column("name", sa.String(96), nullable=False),
            sa.Column("element", sa.String(24), nullable=True),
            sa.Column("kind", sa.String(32), nullable=False),
            sa.Column("range_type", sa.String(32), nullable=False),
            sa.Column("chakra_cost", sa.Integer(), nullable=False),
            sa.Column("power", sa.Integer(), nullable=False),
            sa.Column("accuracy", sa.Float(), nullable=False),
            sa.Column("cooldown", sa.Integer(), nullable=False),
            sa.Column("drawback", sa.String(128), nullable=False),
            sa.Column("effects", sa.JSON(), nullable=False),
            sa.Column("approved", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("mastery", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.UniqueConstraint("creator_id", "name", name="uq_naruto_custom_technique_v60_creator_name"),
        )
        op.create_index("ix_naruto_custom_techniques_v60_creator_id", "naruto_custom_techniques_v60", ["creator_id"])

    if _missing("naruto_squads_v60"):
        op.create_table(
            "naruto_squads_v60",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("name", sa.String(64), nullable=False),
            sa.Column("leader_id", sa.BigInteger(), nullable=False),
            sa.Column("members", sa.JSON(), nullable=False),
            sa.Column("village", sa.String(24), nullable=False),
            sa.Column("bond_level", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("teamwork_xp", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("combo_techniques", sa.JSON(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.UniqueConstraint("name", name="uq_naruto_squads_v60_name"),
        )
        op.create_index("ix_naruto_squads_v60_name", "naruto_squads_v60", ["name"])
        op.create_index("ix_naruto_squads_v60_leader_id", "naruto_squads_v60", ["leader_id"])

    if _missing("naruto_world_chronicle_v60"):
        op.create_table(
            "naruto_world_chronicle_v60",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("category", sa.String(32), nullable=False),
            sa.Column("title", sa.String(160), nullable=False),
            sa.Column("text", sa.Text(), nullable=False),
            sa.Column("region", sa.String(64), nullable=True),
            sa.Column("actors", sa.JSON(), nullable=False),
            sa.Column("data", sa.JSON(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )
        for col in ("category", "region", "created_at"):
            op.create_index(f"ix_naruto_world_chronicle_v60_{col}", "naruto_world_chronicle_v60", [col])

    if _missing("naruto_legendary_relics_v60"):
        op.create_table(
            "naruto_legendary_relics_v60",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("relic_key", sa.String(64), nullable=False),
            sa.Column("name", sa.String(96), nullable=False),
            sa.Column("owner_user_id", sa.BigInteger(), nullable=True),
            sa.Column("owner_clan_id", sa.Integer(), nullable=True),
            sa.Column("hidden_properties", sa.JSON(), nullable=False),
            sa.Column("revealed_properties", sa.JSON(), nullable=False),
            sa.Column("history", sa.JSON(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.UniqueConstraint("relic_key", name="uq_naruto_legendary_relic_v60_key"),
        )
        for col in ("relic_key", "owner_user_id", "owner_clan_id"):
            op.create_index(f"ix_naruto_legendary_relics_v60_{col}", "naruto_legendary_relics_v60", [col])

    if _missing("naruto_bijuu_state_v60"):
        op.create_table(
            "naruto_bijuu_state_v60",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("bijuu_key", sa.String(32), nullable=False),
            sa.Column("host_user_id", sa.BigInteger(), nullable=True),
            sa.Column("location", sa.String(64), nullable=False),
            sa.Column("trust", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("control", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("sealed", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("dormant_until", sa.DateTime(timezone=True), nullable=True),
            sa.Column("history", sa.JSON(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.UniqueConstraint("bijuu_key", name="uq_naruto_bijuu_state_v60_key"),
        )
        op.create_index("ix_naruto_bijuu_state_v60_bijuu_key", "naruto_bijuu_state_v60", ["bijuu_key"])
        op.create_index("ix_naruto_bijuu_state_v60_host_user_id", "naruto_bijuu_state_v60", ["host_user_id"])

    if _missing("naruto_server_firsts_v60"):
        op.create_table(
            "naruto_server_firsts_v60",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("achievement_key", sa.String(64), nullable=False),
            sa.Column("title", sa.String(128), nullable=False),
            sa.Column("user_id", sa.BigInteger(), nullable=False),
            sa.Column("data", sa.JSON(), nullable=False),
            sa.Column("achieved_at", sa.DateTime(timezone=True), nullable=False),
            sa.UniqueConstraint("achievement_key", name="uq_naruto_server_first_v60_key"),
        )
        op.create_index("ix_naruto_server_firsts_v60_achievement_key", "naruto_server_firsts_v60", ["achievement_key"])
        op.create_index("ix_naruto_server_firsts_v60_user_id", "naruto_server_firsts_v60", ["user_id"])
        op.create_index("ix_naruto_server_firsts_v60_achieved_at", "naruto_server_firsts_v60", ["achieved_at"])

    if _missing("moderation_profiles_v40"):
        op.create_table(
            "moderation_profiles_v40",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("chat_id", sa.BigInteger(), nullable=False),
            sa.Column("user_id", sa.BigInteger(), nullable=False),
            sa.Column("trust_score", sa.Float(), nullable=False, server_default="70"),
            sa.Column("risk_score", sa.Float(), nullable=False, server_default="0"),
            sa.Column("violations", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("clean_messages", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("coordinated_score", sa.Float(), nullable=False, server_default="0"),
            sa.Column("bot_likelihood", sa.Float(), nullable=False, server_default="0"),
            sa.Column("newcomer_until", sa.DateTime(timezone=True), nullable=True),
            sa.Column("last_violation_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("context_memory", sa.JSON(), nullable=False),
            sa.Column("tags", sa.JSON(), nullable=False),
            sa.UniqueConstraint("chat_id", "user_id", name="uq_moderation_profile_v40_chat_user"),
        )
        op.create_index("ix_moderation_profiles_v40_chat_id", "moderation_profiles_v40", ["chat_id"])
        op.create_index("ix_moderation_profiles_v40_user_id", "moderation_profiles_v40", ["user_id"])

    if _missing("moderation_appeals_v40"):
        op.create_table(
            "moderation_appeals_v40",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("chat_id", sa.BigInteger(), nullable=False),
            sa.Column("user_id", sa.BigInteger(), nullable=False),
            sa.Column("message_id", sa.BigInteger(), nullable=True),
            sa.Column("risk_event_id", sa.Integer(), nullable=True),
            sa.Column("status", sa.String(24), nullable=False),
            sa.Column("reason", sa.Text(), nullable=False),
            sa.Column("moderator_id", sa.BigInteger(), nullable=True),
            sa.Column("resolution", sa.Text(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        )
        for col in ("chat_id", "user_id", "message_id", "risk_event_id", "status", "moderator_id", "created_at"):
            op.create_index(f"ix_moderation_appeals_v40_{col}", "moderation_appeals_v40", [col])

    if _missing("moderation_filter_metrics_v40"):
        op.create_table(
            "moderation_filter_metrics_v40",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("chat_id", sa.BigInteger(), nullable=False),
            sa.Column("filter_key", sa.String(64), nullable=False),
            sa.Column("triggers", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("confirmed", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("false_positives", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("avg_score", sa.Float(), nullable=False, server_default="0"),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.UniqueConstraint("chat_id", "filter_key", name="uq_moderation_filter_metric_v40_chat_filter"),
        )
        op.create_index("ix_moderation_filter_metrics_v40_chat_id", "moderation_filter_metrics_v40", ["chat_id"])
        op.create_index("ix_moderation_filter_metrics_v40_filter_key", "moderation_filter_metrics_v40", ["filter_key"])

    if _missing("moderation_policies_v40"):
        op.create_table(
            "moderation_policies_v40",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("chat_id", sa.BigInteger(), nullable=False),
            sa.Column("protection_level", sa.String(24), nullable=False),
            sa.Column("shadow_mode", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("adaptive_enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("newcomer_hours", sa.Integer(), nullable=False, server_default="24"),
            sa.Column("thresholds", sa.JSON(), nullable=False),
            sa.Column("punishment_ladder", sa.JSON(), nullable=False),
            sa.Column("blocked_image_hashes", sa.JSON(), nullable=False),
            sa.Column("blocked_phrases", sa.JSON(), nullable=False),
            sa.Column("allowed_domains", sa.JSON(), nullable=False),
            sa.Column("blocked_domains", sa.JSON(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.UniqueConstraint("chat_id", name="uq_moderation_policy_v40_chat"),
        )
        op.create_index("ix_moderation_policies_v40_chat_id", "moderation_policies_v40", ["chat_id"])


def downgrade() -> None:
    for table in [
        "moderation_policies_v40",
        "moderation_filter_metrics_v40",
        "moderation_appeals_v40",
        "moderation_profiles_v40",
        "naruto_server_firsts_v60",
        "naruto_bijuu_state_v60",
        "naruto_legendary_relics_v60",
        "naruto_world_chronicle_v60",
        "naruto_squads_v60",
        "naruto_custom_techniques_v60",
        "naruto_expeditions_v60",
        "naruto_world_state_v60",
        "naruto_shinobi_state_v60",
    ]:
        if not _missing(table):
            op.drop_table(table)
