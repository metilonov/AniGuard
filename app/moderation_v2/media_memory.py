from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .models import MediaFingerprint


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _distance(left: str, right: str) -> int:
    try:
        return (int(left, 16) ^ int(right, 16)).bit_count()
    except Exception:
        return 999


class MediaMemoryService:
    async def remember(
        self,
        session: AsyncSession,
        *,
        chat_id: int,
        user_id: int | None,
        phash: str | None,
        unsafe: bool = False,
        labels: list[str] | None = None,
    ) -> tuple[bool, bool]:
        if not phash:
            return False, False
        exact = await session.scalar(
            select(MediaFingerprint).where(
                MediaFingerprint.chat_id == chat_id,
                MediaFingerprint.phash == phash,
            )
        )
        if exact is not None:
            exact.hits += 1
            exact.last_seen_at = utcnow()
            exact.unsafe = bool(exact.unsafe or unsafe)
            if labels:
                exact.labels = sorted(set((exact.labels or []) + labels))
            return True, bool(exact.unsafe)

        candidates = (
            await session.scalars(
                select(MediaFingerprint)
                .where(MediaFingerprint.chat_id == chat_id)
                .order_by(MediaFingerprint.last_seen_at.desc())
                .limit(80)
            )
        ).all()
        near = [row for row in candidates if _distance(row.phash, phash) <= 6]
        inherited_unsafe = any(row.unsafe for row in near)
        session.add(
            MediaFingerprint(
                chat_id=chat_id,
                user_id=user_id,
                phash=phash,
                unsafe=bool(unsafe or inherited_unsafe),
                labels=list(labels or []),
            )
        )
        return bool(near), bool(unsafe or inherited_unsafe)


media_memory_service = MediaMemoryService()
