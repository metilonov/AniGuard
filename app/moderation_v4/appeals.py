from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.moderation_v2.models import ModerationRiskEvent
from .models import ModerationAppealV40, ModerationFilterMetricV40, utcnow


async def create_appeal(session: AsyncSession, *, chat_id: int, user_id: int, message_id: int | None, risk_event_id: int | None, reason: str) -> ModerationAppealV40:
    row = ModerationAppealV40(chat_id=chat_id, user_id=user_id, message_id=message_id, risk_event_id=risk_event_id, reason=reason[:1200])
    session.add(row)
    await session.flush()
    return row


async def resolve_appeal(session: AsyncSession, appeal_id: int, *, moderator_id: int, accepted: bool, resolution: str) -> ModerationAppealV40:
    row = await session.get(ModerationAppealV40, appeal_id)
    if row is None:
        raise ValueError("Апелляция не найдена.")
    row.status = "принята" if accepted else "отклонена"
    row.moderator_id = moderator_id
    row.resolution = resolution[:1200]
    row.resolved_at = utcnow()
    if accepted and row.risk_event_id:
        event = await session.get(ModerationRiskEvent, row.risk_event_id)
        if event:
            event.false_positive = True
            for filter_key in (event.factors or {}):
                metric = await session.scalar(select(ModerationFilterMetricV40).where(ModerationFilterMetricV40.chat_id == row.chat_id, ModerationFilterMetricV40.filter_key == filter_key))
                if metric:
                    metric.false_positives += 1
    return row
