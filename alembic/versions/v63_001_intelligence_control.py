"""AniGuard 6.3 intelligence, control, growth analytics and retention.

Revision ID: v63_001
Revises: v62_001
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "v63_001"
down_revision: Union[str, None] = "v62_001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "smart_exceptions_v63",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("chat_id", sa.BigInteger(), nullable=False),
        sa.Column("kind", sa.String(length=24), nullable=False),
        sa.Column("value", sa.String(length=255), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("created_by", sa.BigInteger(), nullable=False),
        sa.Column("metadata_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["chat_id"], ["chats.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("chat_id", "kind", "value", name="uq_smart_exception_v63_chat_kind_value"),
    )
    op.create_index("ix_smart_exceptions_v63_chat_id", "smart_exceptions_v63", ["chat_id"])
    op.create_index("ix_smart_exceptions_v63_kind", "smart_exceptions_v63", ["kind"])
    op.create_index("ix_smart_exceptions_v63_value", "smart_exceptions_v63", ["value"])
    op.create_index("ix_smart_exceptions_v63_created_at", "smart_exceptions_v63", ["created_at"])

    op.create_table(
        "guest_growth_events_v63",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=True),
        sa.Column("chat_id", sa.BigInteger(), nullable=True),
        sa.Column("command", sa.String(length=48), nullable=False),
        sa.Column("outcome", sa.String(length=32), nullable=False),
        sa.Column("converted", sa.Boolean(), nullable=False),
        sa.Column("metadata_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    for name in ("user_id", "chat_id", "command", "outcome", "converted", "created_at"):
        op.create_index(f"ix_guest_growth_events_v63_{name}", "guest_growth_events_v63", [name])

    op.create_table(
        "daily_report_snapshots_v63",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("chat_id", sa.BigInteger(), nullable=False),
        sa.Column("period_date", sa.String(length=10), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["chat_id"], ["chats.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("chat_id", "period_date", name="uq_daily_report_v63_chat_date"),
    )
    op.create_index("ix_daily_report_snapshots_v63_chat_id", "daily_report_snapshots_v63", ["chat_id"])
    op.create_index("ix_daily_report_snapshots_v63_period_date", "daily_report_snapshots_v63", ["period_date"])
    op.create_index("ix_daily_report_snapshots_v63_created_at", "daily_report_snapshots_v63", ["created_at"])

    op.create_table(
        "referral_grants_v63",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("referrer_user_id", sa.BigInteger(), nullable=False),
        sa.Column("referred_chat_id", sa.BigInteger(), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("reward_days", sa.Integer(), nullable=False),
        sa.Column("qualified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("rewarded_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["referred_chat_id"], ["chats.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("referrer_user_id", "referred_chat_id", name="uq_referral_v63_referrer_chat"),
    )
    for name in ("referrer_user_id", "referred_chat_id", "status", "created_at"):
        op.create_index(f"ix_referral_grants_v63_{name}", "referral_grants_v63", [name])

    op.create_table(
        "retention_checkpoints_v63",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("chat_id", sa.BigInteger(), nullable=False),
        sa.Column("checkpoint", sa.String(length=24), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["chat_id"], ["chats.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("chat_id", "checkpoint", name="uq_retention_v63_chat_checkpoint"),
    )
    op.create_index("ix_retention_checkpoints_v63_chat_id", "retention_checkpoints_v63", ["chat_id"])
    op.create_index("ix_retention_checkpoints_v63_checkpoint", "retention_checkpoints_v63", ["checkpoint"])
    op.create_index("ix_retention_checkpoints_v63_created_at", "retention_checkpoints_v63", ["created_at"])

    op.create_table(
        "growth_notifications_v63",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("entity_type", sa.String(length=16), nullable=False),
        sa.Column("entity_id", sa.BigInteger(), nullable=False),
        sa.Column("kind", sa.String(length=48), nullable=False),
        sa.Column("dedupe_key", sa.String(length=64), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("entity_type", "entity_id", "kind", "dedupe_key", name="uq_growth_notification_v63"),
    )
    for name in ("entity_type", "entity_id", "kind", "dedupe_key", "created_at"):
        op.create_index(f"ix_growth_notifications_v63_{name}", "growth_notifications_v63", [name])

    op.create_table(
        "chat_activity_rewards_v63",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("chat_id", sa.BigInteger(), nullable=False),
        sa.Column("period_date", sa.String(length=10), nullable=False),
        sa.Column("active_users", sa.Integer(), nullable=False),
        sa.Column("messages", sa.Integer(), nullable=False),
        sa.Column("quality_score", sa.Float(), nullable=False),
        sa.Column("reward_amount", sa.Integer(), nullable=False),
        sa.Column("applied", sa.Boolean(), nullable=False),
        sa.Column("details", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["chat_id"], ["chats.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("chat_id", "period_date", name="uq_chat_activity_reward_v63_chat_date"),
    )
    op.create_index("ix_chat_activity_rewards_v63_chat_id", "chat_activity_rewards_v63", ["chat_id"])
    op.create_index("ix_chat_activity_rewards_v63_period_date", "chat_activity_rewards_v63", ["period_date"])
    op.create_index("ix_chat_activity_rewards_v63_created_at", "chat_activity_rewards_v63", ["created_at"])


def downgrade() -> None:
    for table in (
        "chat_activity_rewards_v63",
        "growth_notifications_v63",
        "retention_checkpoints_v63",
        "referral_grants_v63",
        "daily_report_snapshots_v63",
        "guest_growth_events_v63",
        "smart_exceptions_v63",
    ):
        op.drop_table(table)
