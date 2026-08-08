from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .models import OffenderMemory


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class OffenderMemoryService:
    decay_per_day = 7.5

    async def get(self, session: AsyncSession, chat_id: int, user_id: int) -> OffenderMemory:
        row = await session.scalar(
            select(OffenderMemory).where(
                OffenderMemory.chat_id == chat_id,
                OffenderMemory.user_id == user_id,
            )
        )
        if row is None:
            row = OffenderMemory(chat_id=chat_id, user_id=user_id)
            session.add(row)
            await session.flush()
        self._apply_decay(row)
        row.last_seen_at = utcnow()
        return row

    def _apply_decay(self, row: OffenderMemory) -> None:
        now = utcnow()
        updated = row.decay_updated_at or now
        if updated.tzinfo is None:
            updated = updated.replace(tzinfo=timezone.utc)
        days = max(0.0, (now - updated).total_seconds() / 86400)
        if days <= 0:
            return
        row.risk_points = max(0.0, float(row.risk_points or 0.0) - days * self.decay_per_day)
        row.trust_score = min(100.0, float(row.trust_score or 60.0) + days * 1.5)
        row.decay_updated_at = now

    async def record_clean(self, session: AsyncSession, chat_id: int, user_id: int) -> OffenderMemory:
        row = await self.get(session, chat_id, user_id)
        row.clean_messages += 1
        if row.clean_messages % 20 == 0:
            row.trust_score = min(100.0, row.trust_score + 1.0)
            row.risk_points = max(0.0, row.risk_points - 1.0)
        return row

    async def record_violation(
        self,
        session: AsyncSession,
        chat_id: int,
        user_id: int,
        score: float,
        *,
        severe: bool = False,
        tag: str | None = None,
    ) -> OffenderMemory:
        row = await self.get(session, chat_id, user_id)
        points = max(3.0, min(30.0, float(score) * 0.25))
        row.risk_points = min(100.0, row.risk_points + points)
        row.trust_score = max(0.0, row.trust_score - points * 0.45)
        row.violations += 1
        if severe:
            row.severe_violations += 1
        row.last_violation_at = utcnow()
        if tag:
            tags = dict(row.tags or {})
            tags[tag] = int(tags.get(tag, 0)) + 1
            row.tags = tags
        return row

    @staticmethod
    def history_risk(row: OffenderMemory) -> float:
        risk = float(row.risk_points or 0.0) * 0.55
        risk += min(16.0, int(row.violations or 0) * 2.0)
        risk += min(12.0, int(row.severe_violations or 0) * 4.0)
        risk += max(0.0, (50.0 - float(row.trust_score or 0.0)) * 0.2)
        return min(30.0, risk)


offender_memory_service = OffenderMemoryService()
