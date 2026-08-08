from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import BigInteger, DateTime, Float, Integer, JSON, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class WorldDirectorState(Base):
    __tablename__ = "naruto_world_director"

    world_id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    tick: Mapped[int] = mapped_column(Integer, default=0)
    epoch: Mapped[str] = mapped_column(String(64), default="Эпоха пяти деревень")
    tension: Mapped[float] = mapped_column(Float, default=20.0)
    active_events: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    territories: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    routes: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    economy: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class VillageWarV55(Base):
    __tablename__ = "naruto_village_wars_v55"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    attacker: Mapped[str] = mapped_column(String(24), index=True)
    defender: Mapped[str] = mapped_column(String(24), index=True)
    status: Mapped[str] = mapped_column(String(24), default="mobilizing", index=True)
    attacker_score: Mapped[int] = mapped_column(Integer, default=0)
    defender_score: Mapped[int] = mapped_column(Integer, default=0)
    fronts: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    logistics: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    ends_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class NPCSemanticMemory(Base):
    __tablename__ = "naruto_npc_semantic_memories"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigInteger, index=True)
    npc_key: Mapped[str] = mapped_column(String(64), index=True)
    text: Mapped[str] = mapped_column(Text)
    importance: Mapped[float] = mapped_column(Float, default=0.5, index=True)
    tags: Mapped[list[str]] = mapped_column(JSON, default=list)
    meta: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)


class NinjaLineageV55(Base):
    __tablename__ = "naruto_lineages_v55"
    __table_args__ = (UniqueConstraint("user_id", name="uq_naruto_lineage_v55_user"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigInteger, index=True)
    dynasty_name: Mapped[str] = mapped_column(String(64), default="Безымянная ветвь")
    ancestors: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    inherited_traits: Mapped[list[str]] = mapped_column(JSON, default=list)
    latent_gene: Mapped[str | None] = mapped_column(String(64))
    legacy_points: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

class PvPRatingV55(Base):
    __tablename__ = "naruto_pvp_ratings_v55"
    __table_args__ = (UniqueConstraint("user_id", "mode", name="uq_naruto_pvp_rating_v55_user_mode"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigInteger, index=True)
    mode: Mapped[str] = mapped_column(String(16), index=True, default="1v1")
    rating: Mapped[float] = mapped_column(Float, default=1000.0, index=True)
    wins: Mapped[int] = mapped_column(Integer, default=0)
    losses: Mapped[int] = mapped_column(Integer, default=0)
    matches: Mapped[int] = mapped_column(Integer, default=0)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
