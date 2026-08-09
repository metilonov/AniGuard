from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.bot import bot
from app.moderation_v4.analytics import moderation_dashboard_v4
from app.security import TelegramUser, current_telegram_user, enforce_rate_limit
from app.services import ensure_entity_available, require_chat_admin
from app.naruto_game.v6.catalog import FEATURES_V60, feature_summary
from app.naruto_game.v6.world import ensure_world

router = APIRouter(prefix="/api/v6", tags=["AniGuard 6.0"])


@router.get("/features")
async def features() -> dict:
    return {
        "версия": "6.2.0",
        "всего": len(FEATURES_V60),
        "разделы": feature_summary(),
        "возможности": [
            {"номер": row.number, "название": row.title, "раздел": row.domain, "включено": row.enabled}
            for row in FEATURES_V60
        ],
    }


@router.get("/world")
async def world(
    user: TelegramUser = Depends(current_telegram_user),
    session: AsyncSession = Depends(get_session),
) -> dict:
    await enforce_rate_limit(user.id, "world-state", limit=60, window_seconds=60)
    row = await ensure_world(session)
    return {
        "эпоха": row.epoch,
        "день": row.day_number,
        "время_суток": row.time_of_day,
        "погода": row.weather_by_region,
        "события": row.active_events,
        "снабжение": row.village_supply,
        "сенсорные_сети": row.sensory_networks,
    }


@router.get("/moderation/{chat_id}")
async def moderation(
    chat_id: int,
    user: TelegramUser = Depends(current_telegram_user),
    session: AsyncSession = Depends(get_session),
) -> dict:
    # Нельзя читать аналитику чужой группы простым перебором chat_id.
    try:
        await ensure_entity_available(session, user_id=user.id, chat_id=chat_id)
        await require_chat_admin(bot, chat_id, user.id)
    except HTTPException:
        raise
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=403, detail="Нет доступа к панели модерации этой группы") from exc
    return await moderation_dashboard_v4(session, chat_id)
