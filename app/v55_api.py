from __future__ import annotations

import asyncio
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select, text

from app.config import get_settings
from app.db import SessionFactory
from app.integrations.runtime import integration_runtime
from app.moderation_v2.analytics import moderation_analytics
from app.moderation_v2.models import ModerationRiskEvent
from app.moderation_v2.offender_memory import offender_memory_service
from app.moderation_v2.sandbox import run_sandbox
from app.moderation_v2.worker import moderation_worker_pool
from app.naruto_game.v55.director import world_director_v2
from app.plugins import plugin_registry
from app.security import TelegramUser, current_telegram_user

router = APIRouter(prefix="/api")
settings = get_settings()


class SandboxRequest(BaseModel):
    text: str = Field(min_length=1, max_length=5000)
    blocked_words: list[str] = Field(default_factory=list, max_length=200)
    chat_id: int | None = None


class FalsePositiveRequest(BaseModel):
    value: bool = True


def ensure_owner(user: TelegramUser) -> None:
    if user.id not in settings.admin_ids:
        raise HTTPException(status_code=403, detail="Раздел доступен только владельцу AniGuard")


@router.get("/v55/health")
async def public_health() -> dict[str, Any]:
    db_ok = False
    try:
        async with SessionFactory() as session:
            await asyncio.wait_for(session.execute(text("SELECT 1")), timeout=2)
            db_ok = True
    except Exception:
        db_ok = False
    return {
        "status": "ok" if db_ok else "degraded",
        "version": "5.5.0",
        "database": db_ok,
        "runtime": bool(integration_runtime.started),
        "moderation_workers": len(moderation_worker_pool.tasks),
    }


@router.get("/admin/v55/health")
async def admin_health(user: TelegramUser = Depends(current_telegram_user)) -> dict[str, Any]:
    ensure_owner(user)
    runtime = await integration_runtime.health()
    plugins = plugin_registry.health()
    world = await world_director_v2.snapshot()
    return {
        "version": "5.5.0",
        "runtime": runtime,
        "worker_queue": {
            "size": moderation_worker_pool.queue.qsize(),
            "capacity": moderation_worker_pool.queue.maxsize,
            "workers": len(moderation_worker_pool.tasks),
        },
        "plugins": plugins,
        "world": {"tick": world["tick"], "tension": world["tension"], "active_events": len(world["events"]), "wars": len(world["wars"])},
    }


@router.get("/admin/v55/plugins")
async def plugins_status(user: TelegramUser = Depends(current_telegram_user)) -> dict[str, Any]:
    ensure_owner(user)
    return plugin_registry.health()


@router.get("/admin/v55/moderation-analytics")
async def analytics(
    chat_id: int | None = Query(default=None),
    hours: int = Query(default=24, ge=1, le=720),
    user: TelegramUser = Depends(current_telegram_user),
) -> dict[str, Any]:
    ensure_owner(user)
    async with SessionFactory() as session:
        return await moderation_analytics(session, chat_id=chat_id, hours=hours)


@router.post("/admin/v55/moderation-sandbox")
async def moderation_sandbox(
    payload: SandboxRequest,
    user: TelegramUser = Depends(current_telegram_user),
) -> dict[str, Any]:
    ensure_owner(user)
    async with SessionFactory() as session:
        result = await run_sandbox(
            session,
            text=payload.text,
            blocked_words=payload.blocked_words,
            chat_id=payload.chat_id or -1,
            user_id=-int(user.id),
            settings={
                "risk_warn_threshold": settings.risk_warn_threshold,
                "risk_delete_threshold": settings.risk_delete_threshold,
                "risk_mute_threshold": settings.risk_mute_threshold,
                "risk_quarantine_threshold": settings.risk_quarantine_threshold,
                "risk_mute_seconds": settings.risk_mute_seconds,
                "risk_quarantine_seconds": settings.risk_quarantine_seconds,
            },
        )
        await session.rollback()
        result["sandbox"] = True
        result["note"] = "Сообщение не удаляется и наказание не применяется."
        return result


@router.post("/admin/v55/risk-events/{event_id}/false-positive")
async def mark_false_positive(
    event_id: int,
    payload: FalsePositiveRequest,
    user: TelegramUser = Depends(current_telegram_user),
) -> dict[str, Any]:
    ensure_owner(user)
    async with SessionFactory() as session:
        event = await session.get(ModerationRiskEvent, event_id)
        if event is None:
            raise HTTPException(status_code=404, detail="Risk event не найден")
        changed = event.false_positive != payload.value
        event.false_positive = payload.value
        # False-positive feedback also repairs the user's decaying reputation so an
        # administrator correction is reflected in future risk calculations.
        if changed and payload.value:
            memory = await offender_memory_service.get(session, event.chat_id, event.user_id)
            memory.risk_points = max(0.0, float(memory.risk_points or 0.0) - 12.0)
            memory.trust_score = min(100.0, float(memory.trust_score or 0.0) + 6.0)
            tags = dict(memory.tags or {})
            tags["false_positive"] = int(tags.get("false_positive", 0)) + 1
            memory.tags = tags
        await session.commit()
        return {"id": event.id, "false_positive": event.false_positive, "reputation_repaired": bool(changed and payload.value)}


@router.get("/admin/v55/world")
async def world_status(user: TelegramUser = Depends(current_telegram_user)) -> dict[str, Any]:
    ensure_owner(user)
    return await world_director_v2.snapshot()


@router.post("/admin/v55/world/tick")
async def world_tick(user: TelegramUser = Depends(current_telegram_user)) -> dict[str, Any]:
    ensure_owner(user)
    acquired = await integration_runtime.acquire_lock("world-director-manual-tick", ttl=10)
    if not acquired:
        raise HTTPException(status_code=409, detail="Тик мира уже выполняется")
    try:
        return await world_director_v2.tick()
    finally:
        await integration_runtime.release_lock("world-director-manual-tick")
