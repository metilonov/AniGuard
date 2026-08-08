from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import BigInteger, Boolean, DateTime, Float, Integer, JSON, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class OffenderMemory(Base):
    __tablename__ = "offender_memories"
    __table_args__ = (UniqueConstraint("chat_id", "user_id", name="uq_offender_memory_chat_user"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    chat_id: Mapped[int] = mapped_column(BigInteger, index=True)
    user_id: Mapped[int] = mapped_column(BigInteger, index=True)
    trust_score: Mapped[float] = mapped_column(Float, default=60.0)
    risk_points: Mapped[float] = mapped_column(Float, default=0.0)
    violations: Mapped[int] = mapped_column(Integer, default=0)
    severe_violations: Mapped[int] = mapped_column(Integer, default=0)
    clean_messages: Mapped[int] = mapped_column(Integer, default=0)
    last_violation_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    decay_updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    tags: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)


class ModerationRiskEvent(Base):
    __tablename__ = "moderation_risk_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    chat_id: Mapped[int] = mapped_column(BigInteger, index=True)
    user_id: Mapped[int] = mapped_column(BigInteger, index=True)
    message_id: Mapped[int | None] = mapped_column(BigInteger, index=True)
    risk_score: Mapped[float] = mapped_column(Float, index=True)
    action: Mapped[str] = mapped_column(String(24), index=True)
    reasons: Mapped[list[str]] = mapped_column(JSON, default=list)
    factors: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    text_preview: Mapped[str] = mapped_column(Text, default="")
    false_positive: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)


class RaidIncident(Base):
    __tablename__ = "raid_incidents"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    chat_id: Mapped[int] = mapped_column(BigInteger, index=True)
    severity: Mapped[float] = mapped_column(Float, default=0.0)
    mode: Mapped[str] = mapped_column(String(24), default="observe", index=True)
    details: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class MediaFingerprint(Base):
    __tablename__ = "media_fingerprints"
    __table_args__ = (UniqueConstraint("chat_id", "phash", name="uq_media_fingerprint_chat_hash"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    chat_id: Mapped[int] = mapped_column(BigInteger, index=True)
    user_id: Mapped[int | None] = mapped_column(BigInteger, index=True)
    phash: Mapped[str] = mapped_column(String(64), index=True)
    unsafe: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    hits: Mapped[int] = mapped_column(Integer, default=1)
    labels: Mapped[list[str]] = mapped_column(JSON, default=list)
    first_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
