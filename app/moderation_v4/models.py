from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import BigInteger, Boolean, DateTime, Float, Integer, JSON, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class ModerationProfileV40(Base):
    __tablename__ = "moderation_profiles_v40"
    __table_args__ = (UniqueConstraint("chat_id", "user_id", name="uq_moderation_profile_v40_chat_user"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    chat_id: Mapped[int] = mapped_column(BigInteger, index=True)
    user_id: Mapped[int] = mapped_column(BigInteger, index=True)
    trust_score: Mapped[float] = mapped_column(Float, default=70.0)
    risk_score: Mapped[float] = mapped_column(Float, default=0.0)
    violations: Mapped[int] = mapped_column(Integer, default=0)
    clean_messages: Mapped[int] = mapped_column(Integer, default=0)
    coordinated_score: Mapped[float] = mapped_column(Float, default=0.0)
    bot_likelihood: Mapped[float] = mapped_column(Float, default=0.0)
    newcomer_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_violation_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    context_memory: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    tags: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)


class ModerationAppealV40(Base):
    __tablename__ = "moderation_appeals_v40"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    chat_id: Mapped[int] = mapped_column(BigInteger, index=True)
    user_id: Mapped[int] = mapped_column(BigInteger, index=True)
    message_id: Mapped[int | None] = mapped_column(BigInteger, index=True)
    risk_event_id: Mapped[int | None] = mapped_column(Integer, index=True)
    status: Mapped[str] = mapped_column(String(24), default="ожидает", index=True)
    reason: Mapped[str] = mapped_column(Text, default="")
    moderator_id: Mapped[int | None] = mapped_column(BigInteger, index=True)
    resolution: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ModerationFilterMetricV40(Base):
    __tablename__ = "moderation_filter_metrics_v40"
    __table_args__ = (UniqueConstraint("chat_id", "filter_key", name="uq_moderation_filter_metric_v40_chat_filter"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    chat_id: Mapped[int] = mapped_column(BigInteger, index=True)
    filter_key: Mapped[str] = mapped_column(String(64), index=True)
    triggers: Mapped[int] = mapped_column(Integer, default=0)
    confirmed: Mapped[int] = mapped_column(Integer, default=0)
    false_positives: Mapped[int] = mapped_column(Integer, default=0)
    avg_score: Mapped[float] = mapped_column(Float, default=0.0)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class ModerationPolicyV40(Base):
    __tablename__ = "moderation_policies_v40"
    __table_args__ = (UniqueConstraint("chat_id", name="uq_moderation_policy_v40_chat"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    chat_id: Mapped[int] = mapped_column(BigInteger, index=True)
    protection_level: Mapped[str] = mapped_column(String(24), default="обычный")
    shadow_mode: Mapped[bool] = mapped_column(Boolean, default=False)
    adaptive_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    newcomer_hours: Mapped[int] = mapped_column(Integer, default=24)
    thresholds: Mapped[dict[str, float]] = mapped_column(JSON, default=dict)
    punishment_ladder: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    blocked_image_hashes: Mapped[list[str]] = mapped_column(JSON, default=list)
    blocked_phrases: Mapped[list[str]] = mapped_column(JSON, default=list)
    allowed_domains: Mapped[list[str]] = mapped_column(JSON, default=list)
    blocked_domains: Mapped[list[str]] = mapped_column(JSON, default=list)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
