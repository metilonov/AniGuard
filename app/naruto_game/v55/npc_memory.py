from __future__ import annotations

import math
import re
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.naruto_game.v55_models import NPCSemanticMemory

settings = get_settings()


def _tokens(text: str) -> set[str]:
    return {part for part in re.findall(r"[A-Za-zА-Яа-яЁё0-9]{3,}", (text or "").casefold())}


class NPCMemoryServiceV2:
    def __init__(self) -> None:
        self._model: Any = None

    async def remember(
        self,
        session: AsyncSession,
        *,
        user_id: int,
        npc_key: str,
        text: str,
        importance: float = 0.5,
        tags: list[str] | None = None,
        meta: dict[str, Any] | None = None,
    ) -> NPCSemanticMemory:
        row = NPCSemanticMemory(
            user_id=user_id,
            npc_key=npc_key.casefold(),
            text=(text or "").strip()[:2500],
            importance=max(0.0, min(1.0, float(importance))),
            tags=list(tags or []),
            meta=dict(meta or {}),
        )
        session.add(row)
        await session.flush()
        return row

    async def _semantic_scores(self, query: str, texts: list[str]) -> list[float] | None:
        if not settings.intelligence_heavy_enabled or not texts:
            return None
        try:
            if self._model is None:
                from sentence_transformers import SentenceTransformer
                import asyncio
                self._model = await asyncio.to_thread(SentenceTransformer, settings.sentence_transformer_model)
            import asyncio
            vectors = await asyncio.to_thread(self._model.encode, [query, *texts], normalize_embeddings=True)
            query_vec = vectors[0]
            return [float(query_vec @ item) for item in vectors[1:]]
        except Exception:
            return None

    async def recall(self, session: AsyncSession, *, user_id: int, npc_key: str, query: str, limit: int = 5) -> list[NPCSemanticMemory]:
        rows = list((await session.scalars(
            select(NPCSemanticMemory)
            .where(NPCSemanticMemory.user_id == user_id, NPCSemanticMemory.npc_key == npc_key.casefold())
            .order_by(NPCSemanticMemory.created_at.desc())
            .limit(80)
        )).all())
        if not rows:
            return []
        semantic = await self._semantic_scores(query, [row.text for row in rows])
        if semantic is not None:
            ranked = sorted(zip(rows, semantic), key=lambda pair: pair[1] * 0.8 + pair[0].importance * 0.2, reverse=True)
            return [row for row, _ in ranked[: max(1, min(limit, 10))]]
        q = _tokens(query)
        ranked = []
        for row in rows:
            t = _tokens(row.text)
            overlap = len(q & t) / max(1, len(q | t))
            score = overlap * 0.75 + float(row.importance or 0) * 0.25
            ranked.append((score, row))
        ranked.sort(key=lambda item: item[0], reverse=True)
        return [row for _, row in ranked[: max(1, min(limit, 10))]]


npc_memory_service_v2 = NPCMemoryServiceV2()
