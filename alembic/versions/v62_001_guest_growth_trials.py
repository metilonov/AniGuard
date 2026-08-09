"""AniGuard 6.2 guest mode, onboarding and one-time trials.

Revision ID: v62_001
Revises: v601_001
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "v62_001"
down_revision: Union[str, None] = "v601_001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "premium_trial_grants",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("entity_type", sa.String(length=16), nullable=False),
        sa.Column("entity_id", sa.BigInteger(), nullable=False),
        sa.Column("trial_kind", sa.String(length=48), nullable=False),
        sa.Column("duration_days", sa.Integer(), nullable=False),
        sa.Column("premium_until", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("entity_type", "entity_id", "trial_kind", name="uq_premium_trial_entity_kind"),
    )
    op.create_index("ix_premium_trial_grants_entity_type", "premium_trial_grants", ["entity_type"])
    op.create_index("ix_premium_trial_grants_entity_id", "premium_trial_grants", ["entity_id"])
    op.create_index("ix_premium_trial_grants_trial_kind", "premium_trial_grants", ["trial_kind"])
    op.create_index("ix_premium_trial_grants_created_at", "premium_trial_grants", ["created_at"])

    # Existing entities have already had their first registration/install
    # before 6.2.  Mark the one-time trial as consumed without changing their
    # current Premium access. Fresh databases have no rows here.
    op.execute(sa.text(
        """
        INSERT INTO premium_trial_grants
            (entity_type, entity_id, trial_kind, duration_days, premium_until, created_at)
        SELECT 'chat', id, 'chat_first_install', 0, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP
        FROM chats
        """
    ))
    op.execute(sa.text(
        """
        INSERT INTO premium_trial_grants
            (entity_type, entity_id, trial_kind, duration_days, premium_until, created_at)
        SELECT 'user', id, 'user_first_start', 0, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP
        FROM users
        """
    ))


def downgrade() -> None:
    op.drop_index("ix_premium_trial_grants_created_at", table_name="premium_trial_grants")
    op.drop_index("ix_premium_trial_grants_trial_kind", table_name="premium_trial_grants")
    op.drop_index("ix_premium_trial_grants_entity_id", table_name="premium_trial_grants")
    op.drop_index("ix_premium_trial_grants_entity_type", table_name="premium_trial_grants")
    op.drop_table("premium_trial_grants")
