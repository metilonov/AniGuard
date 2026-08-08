"""AniGuard V5.5 moderation intelligence and living world tables.

Revision ID: v55_001
Revises: None
Create Date: 2026-08-08
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "v55_001"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "offender_memories",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("chat_id", sa.BigInteger(), nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("trust_score", sa.Float(), nullable=False, server_default="60"),
        sa.Column("risk_points", sa.Float(), nullable=False, server_default="0"),
        sa.Column("violations", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("severe_violations", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("clean_messages", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("last_violation_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("decay_updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("tags", sa.JSON(), nullable=False),
        sa.UniqueConstraint("chat_id", "user_id", name="uq_offender_memory_chat_user"),
    )
    op.create_index("ix_offender_memories_chat_id", "offender_memories", ["chat_id"])
    op.create_index("ix_offender_memories_user_id", "offender_memories", ["user_id"])

    op.create_table(
        "moderation_risk_events",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("chat_id", sa.BigInteger(), nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("message_id", sa.BigInteger(), nullable=True),
        sa.Column("risk_score", sa.Float(), nullable=False),
        sa.Column("action", sa.String(length=24), nullable=False),
        sa.Column("reasons", sa.JSON(), nullable=False),
        sa.Column("factors", sa.JSON(), nullable=False),
        sa.Column("text_preview", sa.Text(), nullable=False),
        sa.Column("false_positive", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    for column in ("chat_id", "user_id", "message_id", "risk_score", "action", "false_positive", "created_at"):
        op.create_index(f"ix_moderation_risk_events_{column}", "moderation_risk_events", [column])

    op.create_table(
        "raid_incidents",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("chat_id", sa.BigInteger(), nullable=False),
        sa.Column("severity", sa.Float(), nullable=False, server_default="0"),
        sa.Column("mode", sa.String(length=24), nullable=False, server_default="observe"),
        sa.Column("details", sa.JSON(), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_raid_incidents_chat_id", "raid_incidents", ["chat_id"])
    op.create_index("ix_raid_incidents_mode", "raid_incidents", ["mode"])
    op.create_index("ix_raid_incidents_started_at", "raid_incidents", ["started_at"])

    op.create_table(
        "media_fingerprints",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("chat_id", sa.BigInteger(), nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=True),
        sa.Column("phash", sa.String(length=64), nullable=False),
        sa.Column("unsafe", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("hits", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("labels", sa.JSON(), nullable=False),
        sa.Column("first_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("chat_id", "phash", name="uq_media_fingerprint_chat_hash"),
    )
    op.create_index("ix_media_fingerprints_chat_id", "media_fingerprints", ["chat_id"])
    op.create_index("ix_media_fingerprints_user_id", "media_fingerprints", ["user_id"])
    op.create_index("ix_media_fingerprints_phash", "media_fingerprints", ["phash"])
    op.create_index("ix_media_fingerprints_unsafe", "media_fingerprints", ["unsafe"])

    op.create_table(
        "naruto_world_director",
        sa.Column("world_id", sa.Integer(), primary_key=True),
        sa.Column("tick", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("epoch", sa.String(length=64), nullable=False),
        sa.Column("tension", sa.Float(), nullable=False, server_default="20"),
        sa.Column("active_events", sa.JSON(), nullable=False),
        sa.Column("territories", sa.JSON(), nullable=False),
        sa.Column("routes", sa.JSON(), nullable=False),
        sa.Column("economy", sa.JSON(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "naruto_village_wars_v55",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("attacker", sa.String(length=24), nullable=False),
        sa.Column("defender", sa.String(length=24), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("attacker_score", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("defender_score", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("fronts", sa.JSON(), nullable=False),
        sa.Column("logistics", sa.JSON(), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_naruto_village_wars_v55_attacker", "naruto_village_wars_v55", ["attacker"])
    op.create_index("ix_naruto_village_wars_v55_defender", "naruto_village_wars_v55", ["defender"])
    op.create_index("ix_naruto_village_wars_v55_status", "naruto_village_wars_v55", ["status"])

    op.create_table(
        "naruto_npc_semantic_memories",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("npc_key", sa.String(length=64), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("importance", sa.Float(), nullable=False, server_default="0.5"),
        sa.Column("tags", sa.JSON(), nullable=False),
        sa.Column("meta", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_naruto_npc_semantic_memories_user_id", "naruto_npc_semantic_memories", ["user_id"])
    op.create_index("ix_naruto_npc_semantic_memories_npc_key", "naruto_npc_semantic_memories", ["npc_key"])
    op.create_index("ix_naruto_npc_semantic_memories_importance", "naruto_npc_semantic_memories", ["importance"])
    op.create_index("ix_naruto_npc_semantic_memories_created_at", "naruto_npc_semantic_memories", ["created_at"])

    op.create_table(
        "naruto_pvp_ratings_v55",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("mode", sa.String(length=16), nullable=False, server_default="1v1"),
        sa.Column("rating", sa.Float(), nullable=False, server_default="1000"),
        sa.Column("wins", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("losses", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("matches", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("user_id", "mode", name="uq_naruto_pvp_rating_v55_user_mode"),
    )
    op.create_index("ix_naruto_pvp_ratings_v55_user_id", "naruto_pvp_ratings_v55", ["user_id"])
    op.create_index("ix_naruto_pvp_ratings_v55_mode", "naruto_pvp_ratings_v55", ["mode"])
    op.create_index("ix_naruto_pvp_ratings_v55_rating", "naruto_pvp_ratings_v55", ["rating"])

    op.create_table(
        "naruto_lineages_v55",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("dynasty_name", sa.String(length=64), nullable=False),
        sa.Column("ancestors", sa.JSON(), nullable=False),
        sa.Column("inherited_traits", sa.JSON(), nullable=False),
        sa.Column("latent_gene", sa.String(length=64), nullable=True),
        sa.Column("legacy_points", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("user_id", name="uq_naruto_lineage_v55_user"),
    )
    op.create_index("ix_naruto_lineages_v55_user_id", "naruto_lineages_v55", ["user_id"])


def downgrade() -> None:
    for table in [
        "naruto_lineages_v55",
        "naruto_pvp_ratings_v55",
        "naruto_npc_semantic_memories",
        "naruto_village_wars_v55",
        "naruto_world_director",
        "media_fingerprints",
        "raid_incidents",
        "moderation_risk_events",
        "offender_memories",
    ]:
        op.drop_table(table)
