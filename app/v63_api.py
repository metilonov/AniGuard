from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Body, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot import bot
from app.config import get_settings
from app.db import get_session
from app.feature_services import restore_backup_snapshot
from app.models import BackupSnapshot, ModerationLog, SecurityIncident
from app.moderation_v2.models import ModerationRiskEvent
from app.integrations.runtime import integration_runtime
from app.intelligence_control import (
    PROTECTION_PRESETS,
    add_smart_exception,
    apply_chat_activity_reward,
    apply_protection_preset,
    export_chat_settings,
    generate_daily_report,
    guest_conversion_dashboard,
    import_chat_settings,
    incident_center,
    list_smart_exceptions,
    protection_status,
    remove_smart_exception,
    set_raid_mode,
    system_health_payload,
    user_risk_summary,
    weekly_analytics_series,
    world_newspaper,
)
from app.monitoring import resource_monitor
from app.security import TelegramUser, current_telegram_user, enforce_rate_limit, ensure_owner_identity
from app.services import add_log, ensure_entity_available, full_permissions, require_chat_admin

router = APIRouter(prefix="/api/v63", tags=["AniGuard 6.3"])
settings = get_settings()


async def _chat_admin(chat_id: int, user: TelegramUser, session: AsyncSession) -> None:
    try:
        await ensure_entity_available(session, user_id=user.id, chat_id=chat_id)
        await require_chat_admin(bot, chat_id, user.id)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=403, detail="Нет доступа к управлению этой группой") from exc


@router.get("/features")
async def v63_features() -> dict[str, Any]:
    return {
        "version": "6.3.1",
        "name": "Intelligence & Control",
        "features": [
            "центр инцидентов", "объяснение решений", "адаптивная защита", "режим рейда",
            "репутация нарушителей", "умные исключения", "мастер настройки", "импорт/экспорт",
            "суточные отчёты", "недельная аналитика", "Guest-конверсия", "напоминания Premium Trial",
            "реферальная система", "отчёт через 24 часа", "состояние защиты", "здоровье AniGuard",
            "автоматические снимки и откат", "ежедневные события Naruto MMO", "Вестник мира шиноби",
            "награда миру шиноби за здоровую активность группы",
        ],
    }


@router.get("/chats/{chat_id}/control")
async def control_summary(chat_id: int, user: TelegramUser = Depends(current_telegram_user), session: AsyncSession = Depends(get_session)) -> dict[str, Any]:
    await _chat_admin(chat_id, user, session)
    await enforce_rate_limit(user.id, "v63-control", limit=60, window_seconds=60)
    daily = await generate_daily_report(session, chat_id=chat_id)
    return {
        "protection": await protection_status(session, chat_id=chat_id),
        "daily": daily.payload,
        "analytics": await weekly_analytics_series(session, chat_id=chat_id),
        "incidents": await incident_center(session, chat_id=chat_id, limit=12),
        "exceptions": await list_smart_exceptions(session, chat_id),
    }


@router.get("/chats/{chat_id}/incidents")
async def incidents(chat_id: int, limit: int = Query(default=30, ge=1, le=100), user: TelegramUser = Depends(current_telegram_user), session: AsyncSession = Depends(get_session)) -> dict[str, Any]:
    await _chat_admin(chat_id, user, session)
    return {"items": await incident_center(session, chat_id=chat_id, limit=limit)}


@router.post("/chats/{chat_id}/incidents/{source}/{incident_id}/action")
async def incident_action(
    chat_id: int,
    source: str,
    incident_id: int,
    payload: dict[str, Any] = Body(...),
    user: TelegramUser = Depends(current_telegram_user),
    session: AsyncSession = Depends(get_session),
) -> dict[str, Any]:
    """Apply an explicit admin decision to an incident.

    Supported actions: false_positive, trust_user, undo, ban, resolve. Destructive
    actions still go through Telegram admin permission checks and are written to
    the moderation audit log.
    """
    await _chat_admin(chat_id, user, session)
    await enforce_rate_limit(user.id, "v63-incident-action", limit=20, window_seconds=60)
    action = str(payload.get("action") or "").casefold().strip()
    if action not in {"false_positive", "trust_user", "undo", "ban", "resolve"}:
        raise HTTPException(status_code=422, detail="Неизвестное действие с инцидентом")

    source = source.casefold().strip()
    target_user_id: int | None = None
    original_action = ""
    row: Any = None
    if source == "risk":
        row = await session.get(ModerationRiskEvent, incident_id)
        if row is None or row.chat_id != chat_id:
            raise HTTPException(status_code=404, detail="Инцидент не найден")
        target_user_id = int(row.user_id)
        original_action = str(row.action or "")
        if action == "false_positive":
            row.false_positive = True
    elif source == "log":
        row = await session.get(ModerationLog, incident_id)
        if row is None or row.chat_id != chat_id:
            raise HTTPException(status_code=404, detail="Инцидент не найден")
        target_user_id = int(row.target_id) if row.target_id is not None else None
        original_action = str(row.action or "")
    elif source == "security":
        row = await session.get(SecurityIncident, incident_id)
        if row is None or row.chat_id != chat_id:
            raise HTTPException(status_code=404, detail="Инцидент не найден")
        target_user_id = int(row.actor_id) if row.actor_id is not None else None
        original_action = str(row.kind or "")
        if action in {"resolve", "false_positive"}:
            row.status = "resolved"
            row.resolved_by = user.id
            from app.intelligence_control import utcnow
            row.resolved_at = utcnow()
    else:
        raise HTTPException(status_code=422, detail="Неизвестный источник инцидента")

    if action == "trust_user":
        if not target_user_id:
            raise HTTPException(status_code=422, detail="У инцидента нет пользователя")
        await add_smart_exception(
            session, chat_id=chat_id, kind="user", value=str(target_user_id),
            created_by=user.id, metadata={"source": source, "incident_id": incident_id},
        )
    elif action == "ban":
        if not target_user_id:
            raise HTTPException(status_code=422, detail="У инцидента нет пользователя")
        await bot.ban_chat_member(chat_id=chat_id, user_id=target_user_id)
    elif action == "undo":
        if not target_user_id:
            raise HTTPException(status_code=422, detail="У инцидента нет пользователя")
        lowered = original_action.casefold()
        if any(token in lowered for token in ("ban", "бан", "kick", "кик")):
            await bot.unban_chat_member(chat_id=chat_id, user_id=target_user_id, only_if_banned=True)
        elif any(token in lowered for token in ("mute", "мут", "restrict", "quarantine", "карантин")):
            await bot.restrict_chat_member(chat_id=chat_id, user_id=target_user_id, permissions=full_permissions())
        else:
            raise HTTPException(status_code=409, detail="Это действие нельзя автоматически отменить")

    await add_log(
        session, chat_id=chat_id, actor_id=user.id, target_id=target_user_id,
        action=f"incident_{action}", reason=f"Решение по инциденту {source}#{incident_id}",
        details={"source": source, "incident_id": incident_id, "original_action": original_action},
    )
    await session.commit()
    return {"ok": True, "action": action, "source": source, "incident_id": incident_id, "target_user_id": target_user_id}


@router.get("/chats/{chat_id}/protection")
async def protection(chat_id: int, user: TelegramUser = Depends(current_telegram_user), session: AsyncSession = Depends(get_session)) -> dict[str, Any]:
    await _chat_admin(chat_id, user, session)
    return await protection_status(session, chat_id=chat_id)


@router.post("/chats/{chat_id}/raid-mode")
async def raid_mode(chat_id: int, payload: dict[str, Any] = Body(default_factory=dict), user: TelegramUser = Depends(current_telegram_user), session: AsyncSession = Depends(get_session)) -> dict[str, Any]:
    await _chat_admin(chat_id, user, session)
    await enforce_rate_limit(user.id, "v63-raid", limit=12, window_seconds=60)
    result = await set_raid_mode(session, chat_id=chat_id, actor_id=user.id, enabled=bool(payload.get("enabled", True)), minutes=int(payload.get("minutes", 30)))
    await session.commit()
    return result


@router.get("/chats/{chat_id}/risk/{target_user_id}")
async def risk(chat_id: int, target_user_id: int, user: TelegramUser = Depends(current_telegram_user), session: AsyncSession = Depends(get_session)) -> dict[str, Any]:
    await _chat_admin(chat_id, user, session)
    return await user_risk_summary(session, chat_id=chat_id, user_id=target_user_id)


@router.get("/chats/{chat_id}/exceptions")
async def exceptions(chat_id: int, user: TelegramUser = Depends(current_telegram_user), session: AsyncSession = Depends(get_session)) -> dict[str, Any]:
    await _chat_admin(chat_id, user, session)
    return {"items": await list_smart_exceptions(session, chat_id)}


@router.post("/chats/{chat_id}/exceptions", status_code=201)
async def create_exception(chat_id: int, payload: dict[str, Any] = Body(...), user: TelegramUser = Depends(current_telegram_user), session: AsyncSession = Depends(get_session)) -> dict[str, Any]:
    await _chat_admin(chat_id, user, session)
    row = await add_smart_exception(session, chat_id=chat_id, kind=str(payload.get("kind") or ""), value=str(payload.get("value") or ""), created_by=user.id, metadata=dict(payload.get("metadata") or {}))
    await session.commit()
    return {"id": row.id, "kind": row.kind, "value": row.value, "enabled": row.enabled}


@router.delete("/chats/{chat_id}/exceptions/{exception_id}", status_code=204)
async def delete_exception(chat_id: int, exception_id: int, user: TelegramUser = Depends(current_telegram_user), session: AsyncSession = Depends(get_session)) -> None:
    await _chat_admin(chat_id, user, session)
    await remove_smart_exception(session, chat_id=chat_id, exception_id=exception_id)
    await session.commit()


@router.get("/presets")
async def presets() -> dict[str, Any]:
    return {key: {"label": value["label"], "settings": value["settings"]} for key, value in PROTECTION_PRESETS.items()}


@router.post("/chats/{chat_id}/preset/{preset}")
async def preset_apply(chat_id: int, preset: str, user: TelegramUser = Depends(current_telegram_user), session: AsyncSession = Depends(get_session)) -> dict[str, Any]:
    await _chat_admin(chat_id, user, session)
    result = await apply_protection_preset(session, chat_id=chat_id, preset=preset, actor_id=user.id)
    await session.commit()
    return result


@router.get("/chats/{chat_id}/settings/export")
async def settings_export(chat_id: int, user: TelegramUser = Depends(current_telegram_user), session: AsyncSession = Depends(get_session)) -> dict[str, Any]:
    await _chat_admin(chat_id, user, session)
    return await export_chat_settings(session, chat_id=chat_id)


@router.post("/chats/{chat_id}/settings/import")
async def settings_import(chat_id: int, payload: dict[str, Any] = Body(...), user: TelegramUser = Depends(current_telegram_user), session: AsyncSession = Depends(get_session)) -> dict[str, Any]:
    await _chat_admin(chat_id, user, session)
    await enforce_rate_limit(user.id, "v63-import", limit=6, window_seconds=60)
    result = await import_chat_settings(session, chat_id=chat_id, payload=payload, actor_id=user.id)
    await session.commit()
    return result


@router.get("/chats/{chat_id}/daily")
async def daily(chat_id: int, user: TelegramUser = Depends(current_telegram_user), session: AsyncSession = Depends(get_session)) -> dict[str, Any]:
    await _chat_admin(chat_id, user, session)
    row = await generate_daily_report(session, chat_id=chat_id)
    await session.commit()
    return row.payload


@router.get("/chats/{chat_id}/analytics/week")
async def week(chat_id: int, user: TelegramUser = Depends(current_telegram_user), session: AsyncSession = Depends(get_session)) -> dict[str, Any]:
    await _chat_admin(chat_id, user, session)
    return await weekly_analytics_series(session, chat_id=chat_id)


@router.get("/chats/{chat_id}/activity-reward")
async def activity_reward(chat_id: int, user: TelegramUser = Depends(current_telegram_user), session: AsyncSession = Depends(get_session)) -> dict[str, Any]:
    await _chat_admin(chat_id, user, session)
    row = await apply_chat_activity_reward(session, chat_id=chat_id)
    await session.commit()
    return {"period_date": row.period_date, "active_users": row.active_users, "messages": row.messages, "quality_score": row.quality_score, "reward": row.reward_amount, "applied": row.applied, "details": row.details}


@router.get("/newspaper")
async def newspaper(user: TelegramUser = Depends(current_telegram_user), session: AsyncSession = Depends(get_session)) -> dict[str, Any]:
    await enforce_rate_limit(user.id, "v63-newspaper", limit=60, window_seconds=60)
    return await world_newspaper(session)


@router.get("/chats/{chat_id}/snapshots")
async def snapshots(chat_id: int, user: TelegramUser = Depends(current_telegram_user), session: AsyncSession = Depends(get_session)) -> dict[str, Any]:
    await _chat_admin(chat_id, user, session)
    rows = (await session.scalars(
        select(BackupSnapshot).where(BackupSnapshot.chat_id == chat_id).order_by(BackupSnapshot.id.desc()).limit(30)
    )).all()
    return {"items": [{"id": r.id, "kind": r.kind, "created_at": r.created_at.isoformat(), "restored_at": r.restored_at.isoformat() if r.restored_at else None} for r in rows]}


@router.post("/chats/{chat_id}/snapshots/{snapshot_id}/restore")
async def snapshot_restore(
    chat_id: int, snapshot_id: int, payload: dict[str, Any] = Body(default_factory=dict),
    user: TelegramUser = Depends(current_telegram_user), session: AsyncSession = Depends(get_session),
) -> dict[str, Any]:
    await _chat_admin(chat_id, user, session)
    if payload.get("confirm") is not True:
        raise HTTPException(status_code=409, detail="Для отката передайте confirm=true")
    row = await session.get(BackupSnapshot, snapshot_id)
    if row is None or row.chat_id != chat_id:
        raise HTTPException(status_code=404, detail="Резервная копия не найдена")
    try:
        restored = await restore_backup_snapshot(session, snapshot_id=snapshot_id, actor_id=user.id)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    await session.commit()
    return {"ok": True, "snapshot_id": restored.id, "restored_at": restored.restored_at.isoformat() if restored.restored_at else None}


@router.get("/admin/guest-conversion")
async def guest_conversion(days: int = Query(default=30, ge=1, le=365), user: TelegramUser = Depends(current_telegram_user), session: AsyncSession = Depends(get_session)) -> dict[str, Any]:
    ensure_owner_identity(user)
    return await guest_conversion_dashboard(session, days=days)


@router.get("/admin/health")
async def health(user: TelegramUser = Depends(current_telegram_user), session: AsyncSession = Depends(get_session)) -> dict[str, Any]:
    ensure_owner_identity(user)
    resource_state = await resource_monitor.snapshot()
    database_state = "ok"
    telegram_state = "ok"
    try:
        await session.execute(select(1))
    except Exception:
        database_state = "error"
    try:
        await bot.get_me()
    except Exception:
        telegram_state = "error"
    runtime_health = await integration_runtime.health()
    runtime = {
        "database": database_state,
        "telegram_api": telegram_state,
        "redis": "online" if runtime_health.get("redis_connected") else ("fallback" if not runtime_health.get("redis_configured") else "offline"),
        "scheduler": bool(runtime_health.get("scheduler")),
        "sentry": "configured" if settings.sentry_dsn else "off",
        "moderation_workers": settings.moderation_worker_count,
    }
    return await system_health_payload(resource_state, runtime)
