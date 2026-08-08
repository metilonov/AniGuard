from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from .models import ModerationRiskEvent, OffenderMemory, RaidIncident


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


async def moderation_analytics(session: AsyncSession, *, chat_id: int | None = None, hours: int = 24) -> dict[str, Any]:
    since = utcnow() - timedelta(hours=max(1, min(hours, 24 * 30)))
    conditions = [ModerationRiskEvent.created_at >= since]
    if chat_id is not None:
        conditions.append(ModerationRiskEvent.chat_id == chat_id)

    row = (
        await session.execute(
            select(
                func.count(ModerationRiskEvent.id),
                func.coalesce(func.avg(ModerationRiskEvent.risk_score), 0),
                func.coalesce(func.sum(case((ModerationRiskEvent.action == "warn", 1), else_=0)), 0),
                func.coalesce(func.sum(case((ModerationRiskEvent.action == "delete", 1), else_=0)), 0),
                func.coalesce(func.sum(case((ModerationRiskEvent.action == "mute", 1), else_=0)), 0),
                func.coalesce(func.sum(case((ModerationRiskEvent.action == "quarantine", 1), else_=0)), 0),
                func.coalesce(func.sum(case((ModerationRiskEvent.false_positive.is_(True), 1), else_=0)), 0),
            ).where(*conditions)
        )
    ).one()
    total, avg_score, warns, deletes, mutes, quarantines, false_positives = row

    top_query = (
        select(ModerationRiskEvent.user_id, func.count(ModerationRiskEvent.id).label("events"), func.max(ModerationRiskEvent.risk_score).label("max_risk"))
        .where(*conditions)
        .group_by(ModerationRiskEvent.user_id)
        .order_by(func.count(ModerationRiskEvent.id).desc())
        .limit(10)
    )
    top = [
        {"user_id": int(user_id), "events": int(events), "max_risk": round(float(max_risk or 0), 1)}
        for user_id, events, max_risk in (await session.execute(top_query)).all()
    ]

    memory_conditions = []
    if chat_id is not None:
        memory_conditions.append(OffenderMemory.chat_id == chat_id)
    risky = (
        await session.execute(
            select(OffenderMemory.user_id, OffenderMemory.trust_score, OffenderMemory.risk_points, OffenderMemory.violations)
            .where(*memory_conditions)
            .order_by(OffenderMemory.risk_points.desc())
            .limit(10)
        )
    ).all()

    raid_conditions = [RaidIncident.started_at >= since]
    if chat_id is not None:
        raid_conditions.append(RaidIncident.chat_id == chat_id)
    raids = int(await session.scalar(select(func.count(RaidIncident.id)).where(*raid_conditions)) or 0)

    recent_rows = (
        await session.scalars(
            select(ModerationRiskEvent)
            .where(*conditions)
            .order_by(ModerationRiskEvent.created_at.desc())
            .limit(20)
        )
    ).all()

    return {
        "window_hours": hours,
        "total_events": int(total or 0),
        "average_risk": round(float(avg_score or 0), 1),
        "actions": {
            "warn": int(warns or 0),
            "delete": int(deletes or 0),
            "mute": int(mutes or 0),
            "quarantine": int(quarantines or 0),
        },
        "false_positives": int(false_positives or 0),
        "raid_incidents": raids,
        "top_users": top,
        "recent_events": [
            {
                "id": int(row.id),
                "chat_id": int(row.chat_id),
                "user_id": int(row.user_id),
                "risk_score": round(float(row.risk_score or 0), 1),
                "action": row.action,
                "reasons": list(row.reasons or []),
                "false_positive": bool(row.false_positive),
                "created_at": row.created_at.isoformat() if row.created_at else None,
            }
            for row in recent_rows
        ],
        "offender_memory": [
            {
                "user_id": int(user_id),
                "trust": round(float(trust or 0), 1),
                "risk_points": round(float(risk or 0), 1),
                "violations": int(violations or 0),
            }
            for user_id, trust, risk, violations in risky
        ],
    }
