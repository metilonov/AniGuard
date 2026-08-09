from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import BigInteger, Boolean, DateTime, Float, Integer, JSON, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class ShinobiStateV60(Base):
    __tablename__ = "naruto_shinobi_state_v60"
    __table_args__ = (UniqueConstraint("user_id", name="uq_naruto_shinobi_state_v60_user"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigInteger, index=True)
    location: Mapped[str] = mapped_column(String(64), default="konoha")
    combat_style: Mapped[str] = mapped_column(String(32), default="balanced")
    stealth_level: Mapped[int] = mapped_column(Integer, default=1)
    sensor_level: Mapped[int] = mapped_column(Integer, default=1)
    seal_mastery: Mapped[int] = mapped_column(Integer, default=1)
    sage_progress: Mapped[int] = mapped_column(Integer, default=0)
    summon_key: Mapped[str | None] = mapped_column(String(32))
    summon_trust: Mapped[int] = mapped_column(Integer, default=0)
    destiny_path: Mapped[str] = mapped_column(String(64), default="не определён")
    destiny_score: Mapped[dict[str, int]] = mapped_column(JSON, default=dict)
    faction_reputation: Mapped[dict[str, int]] = mapped_column(JSON, default=dict)
    codex: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    biography: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    rival_user_id: Mapped[int | None] = mapped_column(BigInteger, index=True)
    disguise: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    prisoner_state: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    home_state: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    profession_mastery: Mapped[dict[str, int]] = mapped_column(JSON, default=dict)
    poison_state: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    curse_state: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    hidden_traits: Mapped[list[str]] = mapped_column(JSON, default=list)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class WorldStateV60(Base):
    __tablename__ = "naruto_world_state_v60"

    world_id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    epoch: Mapped[str] = mapped_column(String(96), default="Эпоха скрытых деревень")
    day_number: Mapped[int] = mapped_column(Integer, default=1)
    time_of_day: Mapped[str] = mapped_column(String(24), default="день")
    weather_by_region: Mapped[dict[str, str]] = mapped_column(JSON, default=dict)
    tensions: Mapped[dict[str, float]] = mapped_column(JSON, default=dict)
    routes: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    territories: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    village_projects: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    village_supply: Mapped[dict[str, int]] = mapped_column(JSON, default=dict)
    sensory_networks: Mapped[dict[str, int]] = mapped_column(JSON, default=dict)
    trade_agreements: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    active_events: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    hidden_threats: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    reconstruction: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class ExpeditionV60(Base):
    __tablename__ = "naruto_expeditions_v60"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    leader_id: Mapped[int] = mapped_column(BigInteger, index=True)
    destination: Mapped[str] = mapped_column(String(64), index=True)
    status: Mapped[str] = mapped_column(String(24), default="подготовка", index=True)
    members: Mapped[list[int]] = mapped_column(JSON, default=list)
    supplies: Mapped[dict[str, int]] = mapped_column(JSON, default=dict)
    discoveries: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    danger: Mapped[int] = mapped_column(Integer, default=1)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    ends_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class CustomTechniqueV60(Base):
    __tablename__ = "naruto_custom_techniques_v60"
    __table_args__ = (UniqueConstraint("creator_id", "name", name="uq_naruto_custom_technique_v60_creator_name"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    creator_id: Mapped[int] = mapped_column(BigInteger, index=True)
    name: Mapped[str] = mapped_column(String(96))
    element: Mapped[str | None] = mapped_column(String(24))
    kind: Mapped[str] = mapped_column(String(32), default="ниндзюцу")
    range_type: Mapped[str] = mapped_column(String(32), default="средняя")
    chakra_cost: Mapped[int] = mapped_column(Integer, default=50)
    power: Mapped[int] = mapped_column(Integer, default=100)
    accuracy: Mapped[float] = mapped_column(Float, default=0.9)
    cooldown: Mapped[int] = mapped_column(Integer, default=1)
    drawback: Mapped[str] = mapped_column(String(128), default="нет")
    effects: Mapped[list[str]] = mapped_column(JSON, default=list)
    approved: Mapped[bool] = mapped_column(Boolean, default=True)
    mastery: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ShinobiSquadV60(Base):
    __tablename__ = "naruto_squads_v60"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    leader_id: Mapped[int] = mapped_column(BigInteger, index=True)
    members: Mapped[list[int]] = mapped_column(JSON, default=list)
    village: Mapped[str] = mapped_column(String(24), default="neutral")
    bond_level: Mapped[int] = mapped_column(Integer, default=1)
    teamwork_xp: Mapped[int] = mapped_column(Integer, default=0)
    combo_techniques: Mapped[list[str]] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class WorldChronicleV60(Base):
    __tablename__ = "naruto_world_chronicle_v60"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    category: Mapped[str] = mapped_column(String(32), index=True)
    title: Mapped[str] = mapped_column(String(160))
    text: Mapped[str] = mapped_column(Text)
    region: Mapped[str | None] = mapped_column(String(64), index=True)
    actors: Mapped[list[int]] = mapped_column(JSON, default=list)
    data: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)


class LegendaryRelicV60(Base):
    __tablename__ = "naruto_legendary_relics_v60"
    __table_args__ = (UniqueConstraint("relic_key", name="uq_naruto_legendary_relic_v60_key"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    relic_key: Mapped[str] = mapped_column(String(64), index=True)
    name: Mapped[str] = mapped_column(String(96))
    owner_user_id: Mapped[int | None] = mapped_column(BigInteger, index=True)
    owner_clan_id: Mapped[int | None] = mapped_column(Integer, index=True)
    hidden_properties: Mapped[list[str]] = mapped_column(JSON, default=list)
    revealed_properties: Mapped[list[str]] = mapped_column(JSON, default=list)
    history: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class BijuuStateV60(Base):
    __tablename__ = "naruto_bijuu_state_v60"
    __table_args__ = (UniqueConstraint("bijuu_key", name="uq_naruto_bijuu_state_v60_key"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    bijuu_key: Mapped[str] = mapped_column(String(32), index=True)
    host_user_id: Mapped[int | None] = mapped_column(BigInteger, index=True)
    location: Mapped[str] = mapped_column(String(64), default="неизвестно")
    trust: Mapped[int] = mapped_column(Integer, default=0)
    control: Mapped[int] = mapped_column(Integer, default=0)
    sealed: Mapped[bool] = mapped_column(Boolean, default=False)
    dormant_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    history: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class ServerFirstV60(Base):
    __tablename__ = "naruto_server_firsts_v60"
    __table_args__ = (UniqueConstraint("achievement_key", name="uq_naruto_server_first_v60_key"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    achievement_key: Mapped[str] = mapped_column(String(64), index=True)
    title: Mapped[str] = mapped_column(String(128))
    user_id: Mapped[int] = mapped_column(BigInteger, index=True)
    data: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    achieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
