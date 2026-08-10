from __future__ import annotations

import json
import math
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from typing import Any, Iterable

from sqlalchemy import Integer, cast, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.defaults import default_chat_settings
from app.feature_services import create_backup_snapshot
from app.models import (
    BackupSnapshot,
    Chat,
    ChatActivityReward,
    DailyReportSnapshot,
    EntityAccessGrant,
    GuestGrowthEvent,
    GrowthNotificationState,
    Membership,
    ModerationLog,
    PremiumTrialGrant,
    ReferralGrant,
    RetentionCheckpoint,
    SecurityIncident,
    SmartException,
)
from app.moderation_v2.models import ModerationRiskEvent
from app.moderation_v4.models import ModerationPolicyV40, ModerationProfileV40
from app.naruto_game.v6.director import world_director_v60
from app.naruto_game.v6.models import WorldChronicleV60
from app.naruto_game.v6.world import ensure_world


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def as_utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _date_key(value: datetime | None = None) -> str:
    return (value or utcnow()).date().isoformat()


PROTECTION_PRESETS: dict[str, dict[str, Any]] = {
    "anime": {
        "label": "Аниме-чат",
        "settings": {
            "anti_flood_enabled": True,
            "duplicate_filter_enabled": True,
            "word_filter_enabled": True,
            "link_filter_enabled": True,
            "invite_link_filter_enabled": True,
            "captcha_enabled": True,
            "moderation_v4_enabled": True,
            "moderation_adaptive_enabled": True,
            "adaptive_protection_enabled": True,
            "smart_spam_enabled": True,
            "phishing_filter_enabled": True,
            "media_safety_filter_enabled": True,
            "moderation_protection_level": "усиленный",
        },
    },
    "game": {
        "label": "Игровой чат",
        "settings": {
            "anti_flood_enabled": True,
            "duplicate_filter_enabled": True,
            "command_flood_enabled": True,
            "link_filter_enabled": True,
            "captcha_enabled": True,
            "moderation_v4_enabled": True,
            "moderation_adaptive_enabled": True,
            "adaptive_protection_enabled": True,
            "moderation_protection_level": "обычный",
        },
    },
    "large": {
        "label": "Большое сообщество",
        "settings": {
            "anti_flood_enabled": True,
            "flood_limit": 5,
            "duplicate_filter_enabled": True,
            "mass_mentions_enabled": True,
            "link_filter_enabled": True,
            "invite_link_filter_enabled": True,
            "captcha_enabled": True,
            "coordinated_spam_enabled": True,
            "anti_raid_enabled": True,
            "anti_raid_auto_enabled": True,
            "anti_raid_v4_enabled": True,
            "moderation_v4_enabled": True,
            "moderation_adaptive_enabled": True,
            "adaptive_protection_enabled": True,
            "smart_spam_enabled": True,
            "phishing_filter_enabled": True,
            "moderation_protection_level": "усиленный",
        },
    },
    "private": {
        "label": "Приватная группа",
        "settings": {
            "anti_flood_enabled": True,
            "duplicate_filter_enabled": True,
            "link_filter_enabled": False,
            "captcha_enabled": False,
            "moderation_v4_enabled": True,
            "moderation_adaptive_enabled": True,
            "adaptive_protection_enabled": True,
            "moderation_protection_level": "обычный",
        },
    },
}


@dataclass(slots=True)
class ExceptionState:
    trusted_user: bool = False
    allowed_domains: set[str] | None = None
    allowed_phrases: list[str] | None = None
    trusted_bot: bool = False

    def __post_init__(self) -> None:
        if self.allowed_domains is None:
            self.allowed_domains = set()
        if self.allowed_phrases is None:
            self.allowed_phrases = []


async def get_exception_state(session: AsyncSession, *, chat_id: int, user_id: int, domains: Iterable[str], text: str, is_bot: bool = False) -> ExceptionState:
    rows = (await session.scalars(
        select(SmartException).where(
            SmartException.chat_id == chat_id,
            SmartException.enabled.is_(True),
        )
    )).all()
    domain_set = {str(x).casefold().removeprefix("www.") for x in domains if str(x).strip()}
    state = ExceptionState()
    for row in rows:
        kind = str(row.kind).casefold()
        value = str(row.value).strip()
        if kind == "user" and value == str(user_id):
            state.trusted_user = True
        elif kind == "bot" and is_bot and value == str(user_id):
            state.trusted_bot = True
        elif kind == "domain":
            candidate = value.casefold().removeprefix("www.")
            if candidate in domain_set:
                state.allowed_domains.add(candidate)
        elif kind == "phrase" and value and value.casefold() in (text or "").casefold():
            state.allowed_phrases.append(value)
    return state


async def add_smart_exception(
    session: AsyncSession,
    *,
    chat_id: int,
    kind: str,
    value: str,
    created_by: int,
    metadata: dict[str, Any] | None = None,
) -> SmartException:
    kind = kind.casefold().strip()
    if kind not in {"user", "domain", "phrase", "bot"}:
        raise ValueError("Тип исключения: user, domain, phrase или bot")
    value = value.strip()
    if not value or len(value) > 255:
        raise ValueError("Некорректное значение исключения")
    if kind in {"user", "bot"}:
        value = str(int(value))
    if kind == "domain":
        value = value.casefold().removeprefix("https://").removeprefix("http://").split("/", 1)[0].removeprefix("www.")
    row = await session.scalar(select(SmartException).where(
        SmartException.chat_id == chat_id,
        SmartException.kind == kind,
        SmartException.value == value,
    ))
    if row is None:
        row = SmartException(chat_id=chat_id, kind=kind, value=value, created_by=created_by, metadata_json=metadata or {})
        session.add(row)
    else:
        row.enabled = True
        row.created_by = created_by
        row.metadata_json = metadata or row.metadata_json or {}
    await session.flush()
    return row


async def remove_smart_exception(session: AsyncSession, *, chat_id: int, exception_id: int) -> None:
    row = await session.get(SmartException, exception_id)
    if row is None or row.chat_id != chat_id:
        raise ValueError("Исключение не найдено")
    await session.delete(row)
    await session.flush()


async def list_smart_exceptions(session: AsyncSession, chat_id: int) -> list[dict[str, Any]]:
    rows = (await session.scalars(
        select(SmartException).where(SmartException.chat_id == chat_id).order_by(SmartException.id.desc())
    )).all()
    return [
        {"id": r.id, "kind": r.kind, "value": r.value, "enabled": r.enabled, "created_by": r.created_by, "created_at": r.created_at.isoformat()}
        for r in rows
    ]


async def record_guest_event(
    session: AsyncSession,
    *,
    user_id: int | None,
    chat_id: int | None,
    command: str,
    outcome: str = "shown",
    converted: bool = False,
    metadata: dict[str, Any] | None = None,
) -> GuestGrowthEvent:
    row = GuestGrowthEvent(
        user_id=user_id,
        chat_id=chat_id,
        command=(command or "unknown")[:48],
        outcome=(outcome or "shown")[:32],
        converted=bool(converted),
        metadata_json=metadata or {},
    )
    session.add(row)
    await session.flush()
    return row


async def mark_guest_conversion(session: AsyncSession, *, user_id: int | None, chat_id: int) -> None:
    if user_id:
        row = await session.scalar(
            select(GuestGrowthEvent)
            .where(GuestGrowthEvent.user_id == user_id, GuestGrowthEvent.converted.is_(False))
            .order_by(GuestGrowthEvent.id.desc()).limit(1)
        )
        if row:
            row.converted = True
            row.outcome = "installed"
            meta = dict(row.metadata_json or {})
            meta["installed_chat_id"] = chat_id
            row.metadata_json = meta
    await session.flush()


async def guest_conversion_dashboard(session: AsyncSession, *, days: int = 30) -> dict[str, Any]:
    since = utcnow() - timedelta(days=max(1, min(days, 365)))
    total = int(await session.scalar(select(func.count()).select_from(GuestGrowthEvent).where(GuestGrowthEvent.created_at >= since)) or 0)
    converted = int(await session.scalar(select(func.count()).select_from(GuestGrowthEvent).where(GuestGrowthEvent.created_at >= since, GuestGrowthEvent.converted.is_(True))) or 0)
    rows = (await session.execute(
        select(GuestGrowthEvent.command, func.count(GuestGrowthEvent.id), func.sum(cast(GuestGrowthEvent.converted, Integer)))
        .where(GuestGrowthEvent.created_at >= since)
        .group_by(GuestGrowthEvent.command)
        .order_by(func.count(GuestGrowthEvent.id).desc())
    )).all()
    commands = []
    for command, calls, conversions in rows:
        calls_i = int(calls or 0)
        conv_i = int(conversions or 0)
        commands.append({"command": command, "calls": calls_i, "conversions": conv_i, "conversion_percent": round(100 * conv_i / max(1, calls_i), 1)})
    return {
        "period_days": days,
        "guest_calls": total,
        "installations": converted,
        "conversion_percent": round(100 * converted / max(1, total), 1),
        "commands": commands,
    }


def explain_moderation_decision(*, action: str, score: float | int | None, reasons: Iterable[str] | None, factors: dict[str, Any] | None = None) -> dict[str, Any]:
    score_value = max(0.0, min(100.0, float(score or 0)))
    action_labels = {
        "allow": "пропустить",
        "warn": "предупредить",
        "delete": "удалить",
        "mute": "удалить и выдать мут",
        "quarantine": "отправить в карантин",
        "ban": "заблокировать",
    }
    reason_list = [str(x).strip() for x in (reasons or []) if str(x).strip()][:8]
    factor_rows = sorted(((str(k), float(v)) for k, v in (factors or {}).items() if isinstance(v, (int, float))), key=lambda x: abs(x[1]), reverse=True)[:6]
    return {
        "risk_score": round(score_value, 1),
        "action": action,
        "action_ru": action_labels.get(action, action or "неизвестно"),
        "reasons": reason_list or ["решение сформировано совокупностью сигналов автомодерации"],
        "top_factors": [{"key": k, "weight": round(v, 3)} for k, v in factor_rows],
    }


async def incident_center(session: AsyncSession, *, chat_id: int, limit: int = 30) -> list[dict[str, Any]]:
    limit = max(1, min(int(limit), 100))
    risks = (await session.scalars(
        select(ModerationRiskEvent).where(ModerationRiskEvent.chat_id == chat_id).order_by(ModerationRiskEvent.id.desc()).limit(limit)
    )).all()
    logs = (await session.scalars(
        select(ModerationLog).where(ModerationLog.chat_id == chat_id).order_by(ModerationLog.id.desc()).limit(limit)
    )).all()
    security = (await session.scalars(
        select(SecurityIncident).where(SecurityIncident.chat_id == chat_id).order_by(SecurityIncident.id.desc()).limit(limit)
    )).all()
    rows: list[dict[str, Any]] = []
    for r in risks:
        rows.append({
            "source": "risk", "id": r.id, "created_at": r.created_at.isoformat(), "user_id": r.user_id,
            "message_id": r.message_id, "action": r.action, "risk_score": round(float(r.risk_score), 1),
            "reason": "; ".join(r.reasons or []), "explanation": explain_moderation_decision(action=r.action, score=r.risk_score, reasons=r.reasons, factors=r.factors),
            "false_positive": bool(r.false_positive),
        })
    for r in logs:
        details = dict(r.details or {})
        rows.append({
            "source": "log", "id": r.id, "created_at": r.created_at.isoformat(), "user_id": r.target_id,
            "message_id": details.get("message_id"), "action": r.action, "risk_score": details.get("risk_score"),
            "reason": r.reason or "", "actor_id": r.actor_id, "details": details,
        })
    for r in security:
        rows.append({
            "source": "security", "id": r.id, "created_at": r.created_at.isoformat(), "user_id": r.actor_id,
            "message_id": None, "action": r.kind, "risk_score": None, "reason": str((r.details or {}).get("reason") or r.kind),
            "severity": r.severity, "status": r.status, "details": r.details or {},
        })
    rows.sort(key=lambda item: item.get("created_at") or "", reverse=True)
    return rows[:limit]


async def user_risk_summary(session: AsyncSession, *, chat_id: int, user_id: int) -> dict[str, Any]:
    profile = await session.scalar(select(ModerationProfileV40).where(
        ModerationProfileV40.chat_id == chat_id, ModerationProfileV40.user_id == user_id
    ))
    since = utcnow() - timedelta(days=30)
    risk_count = int(await session.scalar(select(func.count()).select_from(ModerationRiskEvent).where(
        ModerationRiskEvent.chat_id == chat_id, ModerationRiskEvent.user_id == user_id, ModerationRiskEvent.created_at >= since
    )) or 0)
    severe = int(await session.scalar(select(func.count()).select_from(ModerationRiskEvent).where(
        ModerationRiskEvent.chat_id == chat_id, ModerationRiskEvent.user_id == user_id,
        ModerationRiskEvent.created_at >= since, ModerationRiskEvent.risk_score >= 75
    )) or 0)
    risk_score = float(profile.risk_score if profile else 0.0)
    trust = float(profile.trust_score if profile else 70.0)
    if risk_score >= 75 or severe >= 3:
        label = "высокий"
    elif risk_score >= 40 or risk_count >= 3:
        label = "средний"
    else:
        label = "низкий"
    return {
        "user_id": user_id, "risk": round(risk_score, 1), "trust": round(trust, 1), "level": label,
        "violations_30d": risk_count, "severe_30d": severe,
        "tags": dict(profile.tags or {}) if profile else {},
    }


async def protection_status(session: AsyncSession, *, chat_id: int) -> dict[str, Any]:
    chat = await session.get(Chat, chat_id)
    if chat is None:
        raise ValueError("Группа не найдена")
    settings = default_chat_settings()
    settings.update(chat.settings or {})
    policy = await session.scalar(select(ModerationPolicyV40).where(ModerationPolicyV40.chat_id == chat_id))
    recent_since = utcnow() - timedelta(minutes=10)
    recent_risk = int(await session.scalar(select(func.count()).select_from(ModerationRiskEvent).where(
        ModerationRiskEvent.chat_id == chat_id, ModerationRiskEvent.created_at >= recent_since, ModerationRiskEvent.risk_score >= 55
    )) or 0)
    return {
        "active": bool(chat.is_active),
        "protection_level": policy.protection_level if policy else settings.get("moderation_protection_level", "обычный"),
        "adaptive": bool(policy.adaptive_enabled if policy else settings.get("moderation_adaptive_enabled", True)),
        "anti_spam": bool(settings.get("smart_spam_enabled") or settings.get("anti_flood_enabled")),
        "anti_raid": bool(settings.get("anti_raid_enabled") or settings.get("anti_raid_v4_enabled")),
        "nsfw": bool(settings.get("media_safety_filter_enabled")),
        "links": bool(settings.get("link_filter_enabled") or settings.get("phishing_filter_enabled")),
        "newcomers": bool(settings.get("captcha_enabled") or settings.get("auto_quarantine_enabled")),
        "raid_mode": bool(settings.get("raid_mode_v63_enabled")),
        "risk_last_10m": recent_risk,
        "adaptive_until": settings.get("adaptive_v63_until"),
    }


async def _ensure_policy(session: AsyncSession, chat_id: int) -> ModerationPolicyV40:
    row = await session.scalar(select(ModerationPolicyV40).where(ModerationPolicyV40.chat_id == chat_id))
    if row is None:
        row = ModerationPolicyV40(chat_id=chat_id, protection_level="обычный", shadow_mode=False, adaptive_enabled=True)
        session.add(row)
        await session.flush()
    return row


async def apply_protection_preset(session: AsyncSession, *, chat_id: int, preset: str, actor_id: int, make_snapshot: bool = True) -> dict[str, Any]:
    key = preset.casefold().strip()
    aliases = {"аниме": "anime", "игровой": "game", "игра": "game", "большой": "large", "сообщество": "large", "приватный": "private"}
    key = aliases.get(key, key)
    config = PROTECTION_PRESETS.get(key)
    if config is None:
        raise ValueError("Доступные профили: anime, game, large, private")
    chat = await session.get(Chat, chat_id)
    if chat is None:
        raise ValueError("Группа не найдена")
    snapshot = None
    if make_snapshot:
        snapshot = await create_backup_snapshot(session, chat_id=chat_id, created_by=actor_id, kind="before_v63_preset")
    values = default_chat_settings()
    values.update(chat.settings or {})
    values.update(config["settings"])
    values["v63_profile"] = key
    chat.settings = values
    policy = await _ensure_policy(session, chat_id)
    policy.protection_level = str(values.get("moderation_protection_level") or "обычный")
    policy.adaptive_enabled = bool(values.get("moderation_adaptive_enabled", True))
    await session.flush()
    return {"preset": key, "label": config["label"], "snapshot_id": snapshot.id if snapshot else None, "settings": config["settings"]}


async def export_chat_settings(session: AsyncSession, *, chat_id: int) -> dict[str, Any]:
    chat = await session.get(Chat, chat_id)
    if chat is None:
        raise ValueError("Группа не найдена")
    return {
        "format": "AniGuard-Settings",
        "version": "6.3.1",
        "source_chat_id": chat_id,
        "exported_at": utcnow().isoformat(),
        "settings": dict(chat.settings or {}),
    }


async def import_chat_settings(session: AsyncSession, *, chat_id: int, payload: dict[str, Any], actor_id: int) -> dict[str, Any]:
    if not isinstance(payload, dict) or payload.get("format") != "AniGuard-Settings":
        raise ValueError("Неверный формат настроек AniGuard")
    incoming = payload.get("settings")
    if not isinstance(incoming, dict):
        raise ValueError("В файле отсутствуют настройки")
    encoded = json.dumps(incoming, ensure_ascii=False, default=str)
    if len(encoded.encode("utf-8")) > 256_000:
        raise ValueError("Файл настроек слишком большой")
    chat = await session.get(Chat, chat_id)
    if chat is None:
        raise ValueError("Группа не найдена")
    snapshot = await create_backup_snapshot(session, chat_id=chat_id, created_by=actor_id, kind="before_v63_import")
    allowed = set(default_chat_settings()) | {
        "registration_completed", "owner_user_id", "response_style", "v63_profile", "naruto_village",
        "daily_reports_enabled", "weekly_reports_enabled", "backups_enabled", "backup_retention_count",
    }
    current = default_chat_settings()
    current.update(chat.settings or {})
    applied = 0
    for key, value in incoming.items():
        if key in allowed:
            current[key] = value
            applied += 1
    chat.settings = current
    policy = await _ensure_policy(session, chat_id)
    policy.protection_level = str(current.get("moderation_protection_level") or policy.protection_level)
    policy.adaptive_enabled = bool(current.get("moderation_adaptive_enabled", policy.adaptive_enabled))
    await session.flush()
    return {"applied": applied, "snapshot_id": snapshot.id}


async def set_raid_mode(session: AsyncSession, *, chat_id: int, actor_id: int, enabled: bool, minutes: int = 30) -> dict[str, Any]:
    chat = await session.get(Chat, chat_id)
    if chat is None:
        raise ValueError("Группа не найдена")
    snapshot = await create_backup_snapshot(session, chat_id=chat_id, created_by=actor_id, kind="before_v63_raid")
    values = default_chat_settings()
    values.update(chat.settings or {})
    if enabled:
        until = utcnow() + timedelta(minutes=max(5, min(int(minutes), 240)))
        values.update({
            "raid_mode_v63_enabled": True,
            "raid_mode_v63_until": until.isoformat(),
            "anti_raid_enabled": True,
            "anti_raid_auto_enabled": True,
            "anti_raid_v4_enabled": True,
            "captcha_enabled": True,
            "link_filter_enabled": True,
            "links_newbie_hours": max(24, int(values.get("links_newbie_hours", 24))),
            "newcomer_media_filter_enabled": True,
            "auto_quarantine_enabled": True,
            "coordinated_spam_enabled": True,
            "moderation_protection_level": "максимальный",
        })
    else:
        values["raid_mode_v63_enabled"] = False
        values["raid_mode_v63_until"] = None
    chat.settings = values
    policy = await _ensure_policy(session, chat_id)
    if enabled:
        policy.protection_level = "максимальный"
    session.add(SecurityIncident(
        chat_id=chat_id, kind="raid_mode_v63", severity="critical" if enabled else "info",
        status="open" if enabled else "resolved", actor_id=actor_id,
        details={"enabled": enabled, "minutes": minutes, "snapshot_id": snapshot.id},
        resolved_at=None if enabled else utcnow(), resolved_by=None if enabled else actor_id,
    ))
    await session.flush()
    return {"enabled": enabled, "until": values.get("raid_mode_v63_until"), "snapshot_id": snapshot.id}


async def generate_daily_report(session: AsyncSession, *, chat_id: int, period: datetime | None = None) -> DailyReportSnapshot:
    end = period or utcnow()
    start = end - timedelta(days=1)
    key = start.date().isoformat()
    existing = await session.scalar(select(DailyReportSnapshot).where(DailyReportSnapshot.chat_id == chat_id, DailyReportSnapshot.period_date == key))
    if existing:
        return existing
    actions = int(await session.scalar(select(func.count()).select_from(ModerationLog).where(ModerationLog.chat_id == chat_id, ModerationLog.created_at >= start, ModerationLog.created_at < end)) or 0)
    deletes = int(await session.scalar(select(func.count()).select_from(ModerationLog).where(
        ModerationLog.chat_id == chat_id, ModerationLog.created_at >= start, ModerationLog.created_at < end,
        ModerationLog.action.like("%delete%")
    )) or 0)
    spam = int(await session.scalar(select(func.count()).select_from(ModerationRiskEvent).where(
        ModerationRiskEvent.chat_id == chat_id, ModerationRiskEvent.created_at >= start, ModerationRiskEvent.created_at < end, ModerationRiskEvent.risk_score >= 55
    )) or 0)
    blocked_links = int(await session.scalar(select(func.count()).select_from(ModerationLog).where(
        ModerationLog.chat_id == chat_id, ModerationLog.created_at >= start, ModerationLog.created_at < end,
        ModerationLog.action.in_(["newbie_link", "restricted_link", "phishing_link", "domain_whitelist"])
    )) or 0)
    new_members = int(await session.scalar(select(func.count()).select_from(Membership).where(
        Membership.chat_id == chat_id, Membership.joined_at >= start, Membership.joined_at < end
    )) or 0)
    active_users = int(await session.scalar(select(func.count()).select_from(Membership).where(
        Membership.chat_id == chat_id, Membership.last_seen_at >= start
    )) or 0)
    payload = {
        "period_start": start.isoformat(), "period_end": end.isoformat(),
        "moderation_actions": actions, "deleted_or_blocked": deletes, "spam_events": spam,
        "blocked_links": blocked_links, "new_members": new_members, "active_users": active_users,
    }
    row = DailyReportSnapshot(chat_id=chat_id, period_date=key, payload=payload)
    session.add(row)
    await session.flush()
    return row


async def weekly_analytics_series(session: AsyncSession, *, chat_id: int) -> dict[str, Any]:
    rows = (await session.scalars(
        select(DailyReportSnapshot).where(DailyReportSnapshot.chat_id == chat_id).order_by(DailyReportSnapshot.period_date.desc()).limit(7)
    )).all()
    rows = list(reversed(rows))
    return {
        "days": [r.period_date for r in rows],
        "moderation_actions": [int((r.payload or {}).get("moderation_actions", 0)) for r in rows],
        "spam_events": [int((r.payload or {}).get("spam_events", 0)) for r in rows],
        "blocked_links": [int((r.payload or {}).get("blocked_links", 0)) for r in rows],
        "new_members": [int((r.payload or {}).get("new_members", 0)) for r in rows],
        "active_users": [int((r.payload or {}).get("active_users", 0)) for r in rows],
    }


async def create_referral(session: AsyncSession, *, referrer_user_id: int, referred_chat_id: int) -> ReferralGrant:
    row = await session.scalar(select(ReferralGrant).where(
        ReferralGrant.referrer_user_id == referrer_user_id,
        ReferralGrant.referred_chat_id == referred_chat_id,
    ))
    if row is None:
        row = ReferralGrant(referrer_user_id=referrer_user_id, referred_chat_id=referred_chat_id, reward_days=3)
        session.add(row)
        await session.flush()
    return row


async def qualify_and_reward_referral(session: AsyncSession, *, row: ReferralGrant) -> bool:
    if row.rewarded_at is not None:
        return False
    chat = await session.get(Chat, row.referred_chat_id)
    if chat is None or not chat.is_active:
        return False
    age = utcnow() - (as_utc(chat.created_at) or utcnow())
    if age < timedelta(hours=24):
        return False
    active_users = int(await session.scalar(select(func.count()).select_from(Membership).where(
        Membership.chat_id == chat.id,
        Membership.last_seen_at >= utcnow() - timedelta(hours=24),
    )) or 0)
    messages = int(await session.scalar(select(func.coalesce(func.sum(Membership.message_count), 0)).where(Membership.chat_id == chat.id)) or 0)
    if active_users < 3 or messages < 20:
        return False
    chat_values = default_chat_settings()
    chat_values.update(chat.settings or {})
    if not chat_values.get("v63_referrals_enabled", True):
        return False
    grant = await session.scalar(select(EntityAccessGrant).where(
        EntityAccessGrant.entity_type == "user", EntityAccessGrant.entity_id == row.referrer_user_id
    ))
    if grant is None:
        grant = EntityAccessGrant(entity_type="user", entity_id=row.referrer_user_id, granted_by=0, premium_plan="referral_3d", is_lifetime=False)
        session.add(grant)
    if not grant.is_lifetime:
        current = as_utc(grant.premium_until)
        start = current if current and current > utcnow() else utcnow()
        grant.premium_until = start + timedelta(days=row.reward_days)
        grant.premium_plan = "referral_3d"
        grant.note = f"Реферальная награда за группу {chat.id}"
    row.status = "rewarded"
    row.qualified_at = row.qualified_at or utcnow()
    row.rewarded_at = utcnow()
    await session.flush()
    return True


async def world_newspaper(session: AsyncSession, *, limit: int = 8) -> dict[str, Any]:
    world = await ensure_world(session)
    chronicle = (await session.scalars(
        select(WorldChronicleV60).order_by(WorldChronicleV60.id.desc()).limit(max(1, min(limit, 20)))
    )).all()
    return {
        "day": world.day_number,
        "epoch": world.epoch,
        "headlines": [
            {"title": r.title, "text": r.text, "category": r.category, "region": r.region, "created_at": r.created_at.isoformat()}
            for r in chronicle
        ],
        "active_events": list(world.active_events or [])[-6:],
    }


async def apply_chat_activity_reward(session: AsyncSession, *, chat_id: int) -> ChatActivityReward:
    today = _date_key()
    existing = await session.scalar(select(ChatActivityReward).where(ChatActivityReward.chat_id == chat_id, ChatActivityReward.period_date == today))
    if existing:
        return existing
    chat = await session.get(Chat, chat_id)
    if chat is None:
        raise ValueError("Группа не найдена")
    active_users = int(await session.scalar(select(func.count()).select_from(Membership).where(
        Membership.chat_id == chat_id, Membership.last_seen_at >= utcnow() - timedelta(days=1)
    )) or 0)
    cumulative = int(await session.scalar(select(func.coalesce(func.sum(Membership.message_count), 0)).where(Membership.chat_id == chat_id)) or 0)
    previous = await session.scalar(select(ChatActivityReward).where(ChatActivityReward.chat_id == chat_id).order_by(ChatActivityReward.id.desc()).limit(1))
    previous_cumulative = int((previous.details or {}).get("cumulative_messages", 0)) if previous else max(0, cumulative - 1)
    messages = max(0, cumulative - previous_cumulative)
    bad = int(await session.scalar(select(func.count()).select_from(ModerationRiskEvent).where(
        ModerationRiskEvent.chat_id == chat_id, ModerationRiskEvent.created_at >= utcnow() - timedelta(days=1), ModerationRiskEvent.risk_score >= 55
    )) or 0)
    quality = max(0.25, min(1.0, 1.0 - bad / max(20, messages)))
    # Square-root scaling and a hard cap prevent reward farming by raw flood.
    reward = min(25, int(math.sqrt(max(0, messages)) * max(1, min(active_users, 20)) / 4 * quality))
    row = ChatActivityReward(
        chat_id=chat_id, period_date=today, active_users=active_users, messages=messages,
        quality_score=quality, reward_amount=reward, applied=False,
        details={"cumulative_messages": cumulative, "violations": bad},
    )
    session.add(row)
    if reward > 0:
        world = await ensure_world(session)
        village = str((chat.settings or {}).get("naruto_village") or "konoha")
        supply = dict(world.village_supply or {})
        if village in supply:
            supply[village] = min(9999, int(supply.get(village, 0)) + reward)
            world.village_supply = supply
            row.applied = True
            details = dict(row.details or {})
            details["village"] = village
            row.details = details
    await session.flush()
    return row


async def system_health_payload(resource_state: dict[str, Any], integration_state: dict[str, Any] | None = None) -> dict[str, Any]:
    checks = {
        "runtime": "ok",
        "database": "ok",
        "resources": resource_state.get("status", "unknown"),
        "redis": "unknown",
        "moderation_models": "unknown",
    }
    if integration_state:
        checks.update({str(k): v for k, v in integration_state.items() if isinstance(v, (str, int, float, bool))})
    return {"version": "6.3.1", "checks": checks, "resources": resource_state, "updated_at": utcnow().isoformat()}


async def refresh_v63_automation(session: AsyncSession) -> list[dict[str, Any]]:
    """Advance 6.3 daily/retention/trial/adaptive/world workflows.

    This function only changes database state and emits one-shot events. Telegram
    delivery happens in the existing bot maintenance worker, keeping DB changes
    idempotent when Telegram is temporarily unavailable.
    """
    now = utcnow()
    events: list[dict[str, Any]] = []
    chats = (await session.scalars(select(Chat).where(Chat.is_active.is_(True)))).all()

    for chat in chats:
        values = default_chat_settings()
        values.update(chat.settings or {})

        # Adaptive protection: raise temporary level when risk bursts occur.
        if values.get("moderation_adaptive_enabled", True):
            recent = int(await session.scalar(select(func.count()).select_from(ModerationRiskEvent).where(
                ModerationRiskEvent.chat_id == chat.id,
                ModerationRiskEvent.created_at >= now - timedelta(minutes=5),
                ModerationRiskEvent.risk_score >= 55,
            )) or 0)
            adaptive_until_raw = values.get("adaptive_v63_until")
            adaptive_until = None
            if adaptive_until_raw:
                try:
                    adaptive_until = as_utc(datetime.fromisoformat(str(adaptive_until_raw).replace("Z", "+00:00")))
                except ValueError:
                    adaptive_until = None
            if recent >= 8 and (not adaptive_until or adaptive_until <= now):
                policy = await _ensure_policy(session, chat.id)
                values["adaptive_v63_previous_level"] = policy.protection_level
                policy.protection_level = "максимальный" if recent >= 16 else "усиленный"
                values["moderation_protection_level"] = policy.protection_level
                values["adaptive_v63_until"] = (now + timedelta(minutes=20)).isoformat()
                chat.settings = values
                events.append({"kind": "adaptive_protection_raised", "chat_id": chat.id, "level": policy.protection_level, "risk_events": recent})
            elif adaptive_until and adaptive_until <= now:
                policy = await _ensure_policy(session, chat.id)
                restored = str(values.get("adaptive_v63_previous_level") or "обычный")
                policy.protection_level = restored
                values["moderation_protection_level"] = restored
                values["adaptive_v63_until"] = None
                values["adaptive_v63_previous_level"] = None
                chat.settings = values
                events.append({"kind": "adaptive_protection_restored", "chat_id": chat.id, "level": restored})

        # Manual raid mode automatically ends.
        raid_until_raw = values.get("raid_mode_v63_until")
        if values.get("raid_mode_v63_enabled") and raid_until_raw:
            try:
                raid_until = as_utc(datetime.fromisoformat(str(raid_until_raw).replace("Z", "+00:00")))
            except ValueError:
                raid_until = None
            if raid_until and raid_until <= now:
                values["raid_mode_v63_enabled"] = False
                values["raid_mode_v63_until"] = None
                chat.settings = values
                events.append({"kind": "raid_mode_expired", "chat_id": chat.id})

        # One 24-hour installation value report.
        if (as_utc(chat.created_at) or now) <= now - timedelta(hours=24):
            checkpoint = await session.scalar(select(RetentionCheckpoint).where(
                RetentionCheckpoint.chat_id == chat.id, RetentionCheckpoint.checkpoint == "24h"
            ))
            if checkpoint is None:
                report = await generate_daily_report(session, chat_id=chat.id)
                checkpoint = RetentionCheckpoint(chat_id=chat.id, checkpoint="24h", payload=report.payload)
                session.add(checkpoint)
                await session.flush()
                events.append({"kind": "retention_24h", "chat_id": chat.id, "checkpoint_id": checkpoint.id, "payload": report.payload})

        # Daily report snapshot; notify only when enabled and after the first day.
        if values.get("daily_reports_enabled", True) and (as_utc(chat.created_at) or now) <= now - timedelta(hours=24):
            report = await generate_daily_report(session, chat_id=chat.id)
            notification = await session.scalar(select(GrowthNotificationState).where(
                GrowthNotificationState.entity_type == "chat",
                GrowthNotificationState.entity_id == chat.id,
                GrowthNotificationState.kind == "daily_report",
                GrowthNotificationState.dedupe_key == report.period_date,
            ))
            if notification is None:
                notification = GrowthNotificationState(entity_type="chat", entity_id=chat.id, kind="daily_report", dedupe_key=report.period_date, payload=report.payload)
                session.add(notification)
                events.append({"kind": "daily_report", "chat_id": chat.id, "payload": report.payload, "dedupe_key": report.period_date})

        # Activity reward once per day. The switch lets admins disable the
        # game-economy bridge without disabling moderation analytics.
        reward = None
        if values.get("v63_activity_rewards_enabled", True):
            reward = await apply_chat_activity_reward(session, chat_id=chat.id)
        if reward is not None and reward.reward_amount > 0:
            notify = await session.scalar(select(GrowthNotificationState).where(
                GrowthNotificationState.entity_type == "chat", GrowthNotificationState.entity_id == chat.id,
                GrowthNotificationState.kind == "activity_reward", GrowthNotificationState.dedupe_key == reward.period_date,
            ))
            if notify is None:
                session.add(GrowthNotificationState(entity_type="chat", entity_id=chat.id, kind="activity_reward", dedupe_key=reward.period_date, payload={"reward": reward.reward_amount, **(reward.details or {})}))
                events.append({"kind": "activity_reward", "chat_id": chat.id, "reward": reward.reward_amount, "details": reward.details or {}})

    # Trial reminders for both users and groups at 3d / 1d / expired.
    trials = (await session.scalars(select(PremiumTrialGrant).where(PremiumTrialGrant.duration_days > 0))).all()
    for trial in trials:
        until = as_utc(trial.premium_until)
        if until is None:
            continue
        seconds = (until - now).total_seconds()
        reminder = None
        if 0 < seconds <= 86400:
            reminder = "1d"
        elif 86400 < seconds <= 3 * 86400:
            reminder = "3d"
        elif -86400 <= seconds <= 0:
            reminder = "expired"
        if not reminder:
            continue
        dedupe = f"{trial.trial_kind}:{reminder}"
        state = await session.scalar(select(GrowthNotificationState).where(
            GrowthNotificationState.entity_type == trial.entity_type,
            GrowthNotificationState.entity_id == trial.entity_id,
            GrowthNotificationState.kind == "trial_reminder",
            GrowthNotificationState.dedupe_key == dedupe,
        ))
        if state is None:
            session.add(GrowthNotificationState(
                entity_type=trial.entity_type, entity_id=trial.entity_id, kind="trial_reminder", dedupe_key=dedupe,
                payload={"reminder": reminder, "until": until.isoformat(), "trial_kind": trial.trial_kind},
            ))
            events.append({"kind": "trial_reminder", "entity_type": trial.entity_type, "entity_id": trial.entity_id, "reminder": reminder, "until": until.isoformat()})

    # Referral qualification and payout.
    referrals = (await session.scalars(select(ReferralGrant).where(ReferralGrant.rewarded_at.is_(None)))).all()
    for row in referrals:
        if await qualify_and_reward_referral(session, row=row):
            events.append({"kind": "referral_reward", "user_id": row.referrer_user_id, "chat_id": row.referred_chat_id, "days": row.reward_days})

    # Advance the Shinobi world once per UTC day and build material for the newspaper.
    world_key = _date_key(now)
    world_tick = await session.scalar(select(GrowthNotificationState).where(
        GrowthNotificationState.entity_type == "system", GrowthNotificationState.entity_id == 1,
        GrowthNotificationState.kind == "world_tick", GrowthNotificationState.dedupe_key == world_key,
    ))
    if world_tick is None:
        result = await world_director_v60.advance(session, force_event=True)
        generated = list(result.get("generated") or [])
        session.add(GrowthNotificationState(entity_type="system", entity_id=1, kind="world_tick", dedupe_key=world_key, payload={"generated": generated}))

    await session.flush()
    return events
