from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from .engine import moderation_engine_v2
from .worker import moderation_worker_pool


async def run_sandbox(
    session: AsyncSession,
    *,
    text: str,
    blocked_words: list[str] | None = None,
    chat_id: int = 0,
    user_id: int = 0,
    settings: dict[str, Any] | None = None,
) -> dict[str, Any]:
    intel = await moderation_worker_pool.analyze(text, blocked_words=blocked_words or [])
    # Sandbox uses negative IDs and rolls back its event/memory writes in the API layer.
    decision = await moderation_engine_v2.evaluate(
        session,
        chat_id=chat_id,
        user_id=user_id,
        message_id=None,
        text=text,
        intelligence=intel,
        signals={},
        settings=settings or {},
    )
    return {
        "risk_score": decision.score,
        "action": decision.action,
        "reasons": decision.reasons,
        "factors": {key: round(float(value), 2) for key, value in decision.factors.items()},
        "intelligence": {
            "toxicity": round(float(intel.toxicity), 4),
            "semantic_spam": round(float(intel.semantic_spam), 4),
            "fuzzy_score": round(float(intel.fuzzy_score), 1),
            "domains": intel.domains,
            "language": intel.language,
            "ocr_text": intel.ocr_text[:1000],
        },
    }
