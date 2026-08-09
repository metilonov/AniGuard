"""AniGuard 6.0.1: security hardening and one-time premium invoice intents.

Revision ID: v601_001
Revises: v60_001
Create Date: 2026-08-09
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "v601_001"
down_revision: Union[str, None] = "v60_001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    if not inspector.has_table("premium_invoice_intents"):
        op.create_table(
            "premium_invoice_intents",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("invoice_payload", sa.String(length=128), nullable=False),
            sa.Column("user_id", sa.BigInteger(), nullable=False),
            sa.Column("chat_id", sa.BigInteger(), nullable=False),
            sa.Column("plan_code", sa.String(length=32), nullable=False),
            sa.Column("stars", sa.Integer(), nullable=False),
            sa.Column("status", sa.String(length=24), nullable=False, server_default="created"),
            sa.Column("telegram_payment_charge_id", sa.String(length=255), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("prechecked_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("paid_at", sa.DateTime(timezone=True), nullable=True),
            sa.UniqueConstraint("invoice_payload", name="uq_premium_invoice_intent_payload"),
            sa.UniqueConstraint("telegram_payment_charge_id", name="uq_premium_invoice_intent_charge"),
        )
        for column in ("invoice_payload", "user_id", "chat_id", "plan_code", "status", "created_at"):
            op.create_index(f"ix_premium_invoice_intents_{column}", "premium_invoice_intents", [column])


def downgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    if inspector.has_table("premium_invoice_intents"):
        op.drop_table("premium_invoice_intents")
