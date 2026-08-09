from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.moderation_v2.models import ModerationRiskEvent
from .models import ModerationAppealV40, ModerationFilterMetricV40, ModerationProfileV40, ModerationPolicyV40


async def moderation_dashboard_v4(session: AsyncSession, chat_id: int) -> dict:
    event_count = int(await session.scalar(select(func.count(ModerationRiskEvent.id)).where(ModerationRiskEvent.chat_id == chat_id)) or 0)
    average = float(await session.scalar(select(func.coalesce(func.avg(ModerationRiskEvent.risk_score), 0)).where(ModerationRiskEvent.chat_id == chat_id)) or 0)
    profiles = int(await session.scalar(select(func.count(ModerationProfileV40.id)).where(ModerationProfileV40.chat_id == chat_id)) or 0)
    appeals = int(await session.scalar(select(func.count(ModerationAppealV40.id)).where(ModerationAppealV40.chat_id == chat_id, ModerationAppealV40.status == "ожидает")) or 0)
    policy = await session.scalar(select(ModerationPolicyV40).where(ModerationPolicyV40.chat_id == chat_id))
    metrics = (await session.scalars(select(ModerationFilterMetricV40).where(ModerationFilterMetricV40.chat_id == chat_id).order_by(ModerationFilterMetricV40.triggers.desc()).limit(8))).all()
    return {
        "событий": event_count,
        "средний_риск": round(average, 1),
        "профилей": profiles,
        "апелляций": appeals,
        "уровень_защиты": policy.protection_level if policy else "обычный",
        "теневой_режим": bool(policy.shadow_mode) if policy else False,
        "фильтры": [
            {
                "название": row.filter_key,
                "срабатываний": row.triggers,
                "ложных": row.false_positives,
                "точность": round(100 * (1 - row.false_positives / max(1, row.triggers)), 1),
            }
            for row in metrics
        ],
    }
